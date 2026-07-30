"""LLM 调用错误分类与按 profile 的有限退避重试（design D5 + Phase 2 P-PROVIDER）。

错误先按 `LLMErrorCategory` 分类，再由活动 `ProviderProfile` 的 `RetryPolicy`
决定重试上限：429（供应商负载边界）与 5xx/连接中断可有限重试；认证、被供应商
拒绝的请求/工具协议、平台本地协议校验与未识别错误一律不重试——重试无用，且会
把限流与模型能力错误混为一类（spec-phase2 §6）。

退避等待计入全局时间预算（由 AgentRunner 的 budget 约束整体墙钟）。
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any, TypeVar

from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    PermissionDeniedError,
    RateLimitError,
)

from xirang.contracts.exceptions import LLMError, ProviderProtocolError, ToolProtocolRejection
from xirang.llm.profiles import LLMErrorCategory, RetryPolicy

_T = TypeVar("_T")

# 被拒生成片段只用于纠偏提示：按上限截断，避免把供应商回显的整段输出无界带入
# 异常、事件与模型上下文（延续 P-VERIFY 的截断约束）。
FAILED_GENERATION_MAX_CHARS = 2_000

# 供应商侧“工具调用被拒”的判别器：只认明确标识，不从自由文本猜测。
# 判别失败时按普通 llm_error 失败关闭，不进入纠偏路径（P-RUNTIME-3）。
_TOOL_PROTOCOL_CODES = frozenset({"tool_use_failed"})


def category_of(exc: Exception) -> LLMErrorCategory:
    """把 openai / 平台异常映射到错误类别（P-PROVIDER：负载与能力错误分离）。"""
    if isinstance(exc, ToolProtocolRejection):
        return LLMErrorCategory.TOOL_PROTOCOL
    if isinstance(exc, ProviderProtocolError):
        return LLMErrorCategory.LOCAL_SCHEMA
    if isinstance(exc, RateLimitError):
        return LLMErrorCategory.RATE_LIMIT
    if isinstance(exc, InternalServerError | APIConnectionError | APITimeoutError):
        return LLMErrorCategory.SERVER_ERROR
    if isinstance(exc, AuthenticationError | PermissionDeniedError):
        return LLMErrorCategory.AUTH
    if isinstance(exc, BadRequestError):
        return LLMErrorCategory.TOOL_PROTOCOL
    return LLMErrorCategory.UNKNOWN


def _error_payload(exc: Exception) -> dict[str, Any] | None:
    """取供应商错误体；兼容 `{"error": {...}}` 与扁平 `{...}` 两种形态。"""
    body = getattr(exc, "body", None)
    if not isinstance(body, dict):
        return None
    inner = body.get("error")
    return inner if isinstance(inner, dict) else body


def _tool_protocol_rejection(exc: Exception, message: str) -> ToolProtocolRejection | None:
    """能判定为供应商侧工具协议拒绝时构造可纠偏错误，否则返回 None。"""
    payload = _error_payload(exc)
    if payload is None:
        return None
    code = payload.get("code")
    if not isinstance(code, str) or code not in _TOOL_PROTOCOL_CODES:
        return None
    provider_message = payload.get("message")
    generation = payload.get("failed_generation")
    return ToolProtocolRejection(
        message,
        provider_code=code,
        provider_message=provider_message if isinstance(provider_message, str) else None,
        failed_generation=(
            generation[:FAILED_GENERATION_MAX_CHARS] if isinstance(generation, str) else None
        ),
    )


def classify(exc: Exception) -> LLMError:
    """把异常转换为领域 LLMError，并在消息前缀保留错误类别。

    终止原因仍是 `llm_error`（不新增公开状态）；类别前缀使 429 与模型能力/契约
    错误在终态 error 文本与日志中可分开统计（spec-phase2 §6）。可判定的供应商侧
    工具协议拒绝额外返回 `ToolProtocolRejection`，携带结构化纠偏详情。
    """
    category = category_of(exc)
    message = f"{category.value}: {exc}"
    if category is LLMErrorCategory.TOOL_PROTOCOL:
        rejection = _tool_protocol_rejection(exc, message)
        if rejection is not None:
            return rejection
    return LLMError(message)


async def with_retry(
    call: Callable[[], Awaitable[_T]],
    *,
    policy: RetryPolicy,
    max_retries: int,
    base_delay: float,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> _T:
    """按错误类别的有限指数退避执行 call；不可重试类别立即上抛。

    `max_retries` 是部署级上限，只能收紧 profile 策略（取较小值），不能放宽。
    重试次数用尽后抛出最后一次异常；调用方（适配器）负责把 openai 异常转换为
    领域 LLMError，此处只决定重试与否与退避时长。
    """
    attempt = 0
    while True:
        try:
            return await call()
        except Exception as exc:  # noqa: BLE001 - 分类后决定重试或上抛
            allowed = min(policy.max_retries_for(category_of(exc)), max_retries)
            if attempt >= allowed:
                raise
            await sleep(base_delay * (2**attempt))
            attempt += 1
