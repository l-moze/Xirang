"""OpenAIChatAdapter 单元测试（design D5 + Phase 2 P-PROVIDER）。

覆盖 usage 校验、按错误类别的重试分类、活动 profile 驱动的重试上限与
tool_choice、能力开关和消息构造。用 stub client 模拟 openai 响应，
不依赖网络或真实凭据。
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import httpx
import pytest
from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    PermissionDeniedError,
    RateLimitError,
)

from xirang.config import XirangConfig, load_config
from xirang.contracts.exceptions import LLMError, ProviderProtocolError, ToolProtocolRejection
from xirang.llm.adapter import OpenAIChatAdapter
from xirang.llm.profiles import (
    DEFAULT_PROVIDER_PROFILE_ID,
    LLMErrorCategory,
    ProviderProfile,
    RetryPolicy,
    UnknownProviderProfile,
    get_provider_profile,
)
from xirang.llm.retry import FAILED_GENERATION_MAX_CHARS, category_of, classify
from xirang.tools.schemas import TOOL_SCHEMAS

_REQUEST = httpx.Request("POST", "https://api.test/v1/chat/completions")


def _rate_limit(message: str) -> RateLimitError:
    return RateLimitError(message, response=httpx.Response(429, request=_REQUEST), body=None)


def _server_error(message: str) -> InternalServerError:
    return InternalServerError(message, response=httpx.Response(500, request=_REQUEST), body=None)


def _auth_error(message: str) -> AuthenticationError:
    return AuthenticationError(message, response=httpx.Response(401, request=_REQUEST), body=None)


def _permission_denied(message: str) -> PermissionDeniedError:
    return PermissionDeniedError(message, response=httpx.Response(403, request=_REQUEST), body=None)


def _bad_request(message: str) -> BadRequestError:
    """无工具协议判别器的 400：请求本身非法，不进入纠偏路径。"""
    return BadRequestError(message, response=httpx.Response(400, request=_REQUEST), body=None)


def _tool_use_failed(
    message: str = "Tool call validation failed: tool call validation failed",
    *,
    generation: str = '<function=bash {"command": "ls"}>',
) -> BadRequestError:
    """Groq 形态的供应商侧工具协议拒绝：400 + `tool_use_failed` + failed_generation。"""
    body = {
        "error": {
            "message": message,
            "type": "invalid_request_error",
            "code": "tool_use_failed",
            "failed_generation": generation,
        }
    }
    return BadRequestError(
        f"Error code: 400 - {body}",
        response=httpx.Response(400, request=_REQUEST),
        body=body,
    )


def _connection_error() -> APIConnectionError:
    return APIConnectionError(request=_REQUEST)


def _timeout() -> APITimeoutError:
    return APITimeoutError(request=_REQUEST)


class _Fn:
    def __init__(self, name: str, arguments: str) -> None:
        self.name = name
        self.arguments = arguments


class _ToolCall:
    def __init__(self, call_id: str, name: str, arguments: str) -> None:
        self.id = call_id
        self.function = _Fn(name, arguments)


class _Message:
    def __init__(self, content: str | None, tool_calls: list[_ToolCall] | None) -> None:
        self.content = content
        self.tool_calls = tool_calls


class _Choice:
    def __init__(self, message: _Message) -> None:
        self.message = message


class _Usage:
    def __init__(self, prompt_tokens: int, completion_tokens: int) -> None:
        self.prompt_tokens = prompt_tokens
        self.completion_tokens = completion_tokens


class _Completion:
    def __init__(self, message: _Message, usage: _Usage | None) -> None:
        self.choices = [_Choice(message)]
        self.usage = usage


class _StubCompletions:
    def __init__(self, script: list[Any]) -> None:
        self._script = script
        self.requests: list[dict[str, Any]] = []

    async def create(self, **kwargs: Any) -> Any:
        self.requests.append(kwargs)
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class _StubChat:
    def __init__(self, completions: _StubCompletions) -> None:
        self.completions = completions


class _StubClient:
    """最小 AsyncOpenAI 替身：只暴露 chat.completions.create。"""

    def __init__(self, script: list[Any]) -> None:
        self.completions = _StubCompletions(script)
        self.chat = _StubChat(self.completions)


def make_adapter(
    script: list[Any],
    *,
    profile: ProviderProfile | None = None,
    **overrides: Any,
) -> tuple[OpenAIChatAdapter, _StubClient]:
    config = replace(XirangConfig(), llm_model="test-model", llm_retry_base_delay_seconds=0.0)
    config = replace(config, **overrides)
    client = _StubClient(script)
    adapter = OpenAIChatAdapter(config, client=client, profile=profile)  # type: ignore[arg-type]
    return adapter, client


def bash_completion(command: str) -> _Completion:
    tc = _ToolCall("call_1", "bash", json.dumps({"command": command}))
    return _Completion(_Message(None, [tc]), _Usage(100, 20))


_MESSAGES = [{"role": "user", "content": "do it"}]


class TestEnvironmentCapabilities:
    def test_load_config_reads_provider_capability_switches(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("XIRANG_LLM_SEND_STRICT", "false")
        monkeypatch.setenv("XIRANG_LLM_SEND_PARALLEL_TOOL_CALLS", "0")
        monkeypatch.setenv("XIRANG_LLM_SEND_STORE", "yes")

        config = load_config()

        assert config.llm_send_strict is False
        assert config.llm_send_parallel_tool_calls is False
        assert config.llm_send_store is True

    def test_load_config_rejects_ambiguous_boolean(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XIRANG_LLM_SEND_STRICT", "sometimes")
        with pytest.raises(ValueError, match="XIRANG_LLM_SEND_STRICT"):
            load_config()


class TestUsageEnforcement:
    async def test_missing_usage_raises_provider_protocol_error(self) -> None:
        completion = _Completion(_Message("hi", None), usage=None)
        adapter, _ = make_adapter([completion])
        with pytest.raises(ProviderProtocolError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)

    async def test_missing_choices_raises_provider_protocol_error(self) -> None:
        empty = _Completion(_Message(None, None), _Usage(1, 1))
        empty.choices = []
        adapter, _ = make_adapter([empty])
        with pytest.raises(ProviderProtocolError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)

    async def test_usage_returned_in_result(self) -> None:
        adapter, _ = make_adapter([bash_completion("ls")])
        result = await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert result.prompt_tokens == 100
        assert result.completion_tokens == 20
        assert result.message["tool_calls"][0]["function"]["name"] == "bash"


class TestRetryClassification:
    async def test_rate_limit_retried_then_succeeds(self) -> None:
        adapter, client = make_adapter([_rate_limit("slow down"), bash_completion("ls")])
        result = await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert result.completion_tokens == 20
        assert len(client.completions.requests) == 2  # 重试了一次

    async def test_server_error_retried(self) -> None:
        adapter, client = make_adapter([_server_error("boom"), bash_completion("ls")])
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(client.completions.requests) == 2

    async def test_timeout_retried(self) -> None:
        adapter, client = make_adapter([_timeout(), bash_completion("ls")])
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(client.completions.requests) == 2

    async def test_auth_error_not_retried(self) -> None:
        adapter, client = make_adapter([_auth_error("bad key")])
        with pytest.raises(LLMError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(client.completions.requests) == 1  # 认证失败不重试

    async def test_retries_exhausted_raises_llm_error(self) -> None:
        adapter, client = make_adapter(
            [_rate_limit("slow") for _ in range(5)],
            llm_max_retries=2,
        )
        with pytest.raises(LLMError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(client.completions.requests) == 3  # 首次 + 2 次重试


class TestCapabilityToggles:
    async def test_strict_sent_keeps_tool_strict_field(self) -> None:
        adapter, client = make_adapter([bash_completion("ls")], llm_send_strict=True)
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        tools = client.completions.requests[0]["tools"]
        assert tools[0]["function"].get("strict") is True

    async def test_strict_disabled_strips_field(self) -> None:
        adapter, client = make_adapter([bash_completion("ls")], llm_send_strict=False)
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        tools = client.completions.requests[0]["tools"]
        assert "strict" not in tools[0]["function"]

    async def test_parallel_tool_calls_sent_false_when_enabled(self) -> None:
        adapter, client = make_adapter([bash_completion("ls")], llm_send_parallel_tool_calls=True)
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert client.completions.requests[0]["parallel_tool_calls"] is False

    async def test_parallel_tool_calls_omitted_when_disabled(self) -> None:
        adapter, client = make_adapter([bash_completion("ls")], llm_send_parallel_tool_calls=False)
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert "parallel_tool_calls" not in client.completions.requests[0]

    async def test_store_sent_false_when_enabled(self) -> None:
        adapter, client = make_adapter([bash_completion("ls")], llm_send_store=True)
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert client.completions.requests[0]["store"] is False

    async def test_store_omitted_by_default(self) -> None:
        adapter, client = make_adapter([bash_completion("ls")])
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert "store" not in client.completions.requests[0]


class TestRequestShape:
    async def test_request_carries_model_messages_n(self) -> None:
        adapter, client = make_adapter([bash_completion("ls")])
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        req = client.completions.requests[0]
        assert req["model"] == "test-model"
        assert req["messages"] == _MESSAGES
        assert req["n"] == 1
        assert req["tool_choice"] == "auto"


class TestErrorCategory:
    """P-PROVIDER：429（供应商负载）必须与模型能力/契约错误分开分类。"""

    @pytest.mark.parametrize(
        ("exc", "category"),
        [
            (_rate_limit("slow down"), LLMErrorCategory.RATE_LIMIT),
            (_server_error("boom"), LLMErrorCategory.SERVER_ERROR),
            (_connection_error(), LLMErrorCategory.SERVER_ERROR),
            (_timeout(), LLMErrorCategory.SERVER_ERROR),
            (_auth_error("bad key"), LLMErrorCategory.AUTH),
            (_permission_denied("no access"), LLMErrorCategory.AUTH),
            (_bad_request("tool_use_failed"), LLMErrorCategory.TOOL_PROTOCOL),
            (ProviderProtocolError("usage missing"), LLMErrorCategory.LOCAL_SCHEMA),
            (RuntimeError("unexpected"), LLMErrorCategory.UNKNOWN),
        ],
    )
    def test_category_of(self, exc: Exception, category: LLMErrorCategory) -> None:
        assert category_of(exc) is category

    def test_classify_keeps_category_in_message(self) -> None:
        error = classify(_rate_limit("slow down"))
        assert isinstance(error, LLMError)
        assert str(error).startswith("rate_limit:")
        assert str(classify(_bad_request("tool_use_failed"))).startswith("tool_protocol:")


class TestProfileDrivenRetry:
    async def test_tool_protocol_rejection_not_retried(self) -> None:
        adapter, client = make_adapter([_bad_request("tool_use_failed")])
        with pytest.raises(LLMError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(client.completions.requests) == 1

    async def test_local_schema_error_not_retried(self) -> None:
        # 平台本地协议/schema 错误由平台自身判定，重试无用且不改判定。
        adapter, client = make_adapter([ProviderProtocolError("usage missing")])
        with pytest.raises(ProviderProtocolError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(client.completions.requests) == 1

    async def test_profile_policy_bounds_rate_limit_retries(self) -> None:
        # 端点策略声明 429 不重试时，即使部署上限更宽也不重试。
        profile = replace(
            get_provider_profile(DEFAULT_PROVIDER_PROFILE_ID),
            retry=RetryPolicy(rate_limit_max_retries=0, server_error_max_retries=3),
        )
        adapter, client = make_adapter(
            [_rate_limit("slow"), bash_completion("ls")], profile=profile, llm_max_retries=5
        )
        with pytest.raises(LLMError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(client.completions.requests) == 1

    async def test_deployment_ceiling_cannot_exceed_profile_policy(self) -> None:
        # 部署级 llm_max_retries 只能收紧 profile 策略，不能放宽。
        adapter, client = make_adapter(
            [_rate_limit("slow") for _ in range(9)],
            llm_max_retries=8,
        )
        with pytest.raises(LLMError):
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        policy = get_provider_profile(DEFAULT_PROVIDER_PROFILE_ID).retry
        assert len(client.completions.requests) == 1 + policy.rate_limit_max_retries

    async def test_tool_choice_comes_from_active_profile(self) -> None:
        profile = replace(get_provider_profile(DEFAULT_PROVIDER_PROFILE_ID), tool_choice="none")
        adapter, client = make_adapter([bash_completion("ls")], profile=profile)
        await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert client.completions.requests[0]["tool_choice"] == "none"

    def test_unknown_profile_in_config_fails_closed(self) -> None:
        with pytest.raises(UnknownProviderProfile):
            make_adapter([], llm_provider_profile_id="does-not-exist")

    def test_adapter_does_not_expose_credentials(self) -> None:
        adapter, _ = make_adapter([], llm_api_key="sk-not-a-real-key")
        assert isinstance(adapter, OpenAIChatAdapter)
        # profile 只引用鉴权环境变量名，不携带密钥或 base URL 值。
        profile = get_provider_profile(DEFAULT_PROVIDER_PROFILE_ID)
        assert profile.api_key_env == "XIRANG_LLM_API_KEY"
        assert isinstance(profile, ProviderProfile)


class TestToolProtocolRejection:
    """M7.5：供应商侧工具协议拒绝转成结构化可纠偏错误，但仍不重试。"""

    async def test_tool_use_failed_becomes_structured_rejection(self) -> None:
        adapter, client = make_adapter([_tool_use_failed()])
        with pytest.raises(ToolProtocolRejection) as excinfo:
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        rejection = excinfo.value
        assert rejection.provider_code == "tool_use_failed"
        assert "Tool call validation failed" in (rejection.provider_message or "")
        assert "<function=bash" in (rejection.failed_generation or "")
        assert len(client.completions.requests) == 1  # 判别为工具协议错误仍不重试

    async def test_rejection_still_closes_as_llm_error(self) -> None:
        # 继承 LLMError：旧的 except LLMError 路径与终止原因不变。
        adapter, _ = make_adapter([_tool_use_failed()])
        with pytest.raises(LLMError) as excinfo:
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert str(excinfo.value).startswith("tool_protocol:")

    async def test_failed_generation_is_truncated(self) -> None:
        adapter, _ = make_adapter(
            [_tool_use_failed(generation="x" * (FAILED_GENERATION_MAX_CHARS + 500))]
        )
        with pytest.raises(ToolProtocolRejection) as excinfo:
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert len(excinfo.value.failed_generation or "") <= FAILED_GENERATION_MAX_CHARS

    async def test_bad_request_without_discriminator_is_not_correctable(self) -> None:
        # 无 tool_use_failed 判别器时不猜测：仍是普通 LLMError，行为与 M7 一致。
        adapter, client = make_adapter([_bad_request("model does not exist")])
        with pytest.raises(LLMError) as excinfo:
            await adapter.complete(_MESSAGES, TOOL_SCHEMAS)
        assert not isinstance(excinfo.value, ToolProtocolRejection)
        assert len(client.completions.requests) == 1

    def test_rejection_category_is_tool_protocol(self) -> None:
        assert category_of(_tool_use_failed()) is LLMErrorCategory.TOOL_PROTOCOL
        assert category_of(classify(_tool_use_failed())) is LLMErrorCategory.TOOL_PROTOCOL
