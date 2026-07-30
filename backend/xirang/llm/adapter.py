"""OpenAI Chat Completions 兼容协议的 LLMAdapter 实现（design D5/D16）。

- `openai.AsyncOpenAI` + `chat.completions.create`；默认 n=1；
  parallel_tool_calls / store / strict 由能力开关显式决定是否发送。
- 每次调用必须返回 usage；缺失以 provider_protocol_error 失败（无法兑现
  Token 预算语义）。usage 不做 profile 开关，避免绕过预算不变量。
- 重试按活动 `ProviderProfile` 的按类别策略执行（Phase 2 P-PROVIDER）：
  429/5xx/连接中断有限指数退避；认证、被供应商拒绝的请求/工具协议与本地
  schema 错误不重试，直接按平台错误收口。
- 能力开关（strict / parallel_tool_calls / store）的默认值来自 profile 并可经
  环境变量显式覆盖后进入 config；`tool_choice` 与重试策略直接取自 profile。
- 无论端点是否声明 strict，均由 AgentRunner/ToolDispatcher 本地再做 JSON
  解析 + Schema + 业务校验，本适配器只负责协议与 usage。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from openai import AsyncOpenAI

from xirang.config import XirangConfig
from xirang.contracts.exceptions import ProviderProtocolError
from xirang.contracts.ports import LLMResult
from xirang.llm.capabilities import apply_capabilities, strip_strict_from_tools
from xirang.llm.profiles import ProviderProfile, get_provider_profile
from xirang.llm.retry import classify, with_retry


class OpenAIChatAdapter:
    """调用 chat.completions.create；本地强制 usage 校验与按 profile 有限重试。"""

    def __init__(
        self,
        config: XirangConfig,
        *,
        client: AsyncOpenAI | None = None,
        profile: ProviderProfile | None = None,
    ) -> None:
        self._config = config
        self._model = config.llm_model
        # 组合根可直接注入已解析的活动 profile；否则按启动配置查表（未注册即失败）。
        self._profile = profile or get_provider_profile(config.llm_provider_profile_id)
        self._client = client or AsyncOpenAI(
            api_key=config.llm_api_key,
            base_url=config.llm_base_url or None,
            timeout=config.llm_call_timeout_seconds,
            max_retries=0,  # 重试由本适配器按 profile 分类控制，不用 SDK 内置重试
        )

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> LLMResult:
        request = apply_capabilities(
            {
                "model": self._model,
                "messages": list(messages),
                # 每轮至多一个行动（D6）；零工具调用由 AgentRunner 按规则 4 纠偏，
                # 因此用 auto 而非 required，保留该一等路径与端点兼容性。
                "tools": strip_strict_from_tools(tools, self._config.llm_send_strict),
                "tool_choice": self._profile.tool_choice,
                "n": 1,
            },
            self._config,
        )

        async def _call() -> Any:
            return await self._client.chat.completions.create(**request)

        try:
            completion = await with_retry(
                _call,
                policy=self._profile.retry,
                max_retries=self._config.llm_max_retries,
                base_delay=self._config.llm_retry_base_delay_seconds,
            )
        except ProviderProtocolError:
            raise
        except Exception as exc:  # noqa: BLE001 - 统一转换为领域 LLMError
            raise classify(exc) from exc
        return self._build_result(completion)

    def _build_result(self, completion: Any) -> LLMResult:
        if not getattr(completion, "choices", None):
            raise ProviderProtocolError("模型响应缺少 choices")
        message = completion.choices[0].message
        usage = getattr(completion, "usage", None)
        if usage is None:
            raise ProviderProtocolError("模型响应缺少 usage，无法兑现 Token 预算语义")
        prompt_tokens = getattr(usage, "prompt_tokens", None)
        completion_tokens = getattr(usage, "completion_tokens", None)
        if prompt_tokens is None or completion_tokens is None:
            raise ProviderProtocolError("模型 usage 缺少 token 计数字段")

        tool_calls = None
        if message.tool_calls:
            tool_calls = [
                {
                    "id": tc.id,
                    "type": "function",
                    "function": {
                        "name": tc.function.name,
                        "arguments": tc.function.arguments,
                    },
                }
                for tc in message.tool_calls
            ]
        result_message: dict[str, Any] = {"role": "assistant", "content": message.content}
        if tool_calls is not None:
            result_message["tool_calls"] = tool_calls
        return LLMResult(
            message=result_message,
            prompt_tokens=int(prompt_tokens),
            completion_tokens=int(completion_tokens),
        )
