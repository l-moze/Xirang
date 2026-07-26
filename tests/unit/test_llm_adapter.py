"""OpenAIChatAdapter 单元测试（design D5）：usage 校验、重试分类、能力开关、消息构造。

用 stub client 模拟 openai 响应，不依赖网络或真实凭据。
"""

from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import httpx
import pytest
from openai import APITimeoutError, AuthenticationError, InternalServerError, RateLimitError

from xirang.config import XirangConfig, load_config
from xirang.contracts.exceptions import LLMError, ProviderProtocolError
from xirang.llm.adapter import OpenAIChatAdapter
from xirang.tools.schemas import TOOL_SCHEMAS

_REQUEST = httpx.Request("POST", "https://api.test/v1/chat/completions")


def _rate_limit(message: str) -> RateLimitError:
    return RateLimitError(message, response=httpx.Response(429, request=_REQUEST), body=None)


def _server_error(message: str) -> InternalServerError:
    return InternalServerError(message, response=httpx.Response(500, request=_REQUEST), body=None)


def _auth_error(message: str) -> AuthenticationError:
    return AuthenticationError(message, response=httpx.Response(401, request=_REQUEST), body=None)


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


def make_adapter(script: list[Any], **overrides: Any) -> tuple[OpenAIChatAdapter, _StubClient]:
    config = replace(XirangConfig(), llm_model="test-model", llm_retry_base_delay_seconds=0.0)
    config = replace(config, **overrides)
    client = _StubClient(script)
    adapter = OpenAIChatAdapter(config, client=client)  # type: ignore[arg-type]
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
