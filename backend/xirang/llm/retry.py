"""LLM 调用错误分类与有限指数退避（design D5）。

可重试：429、5xx、连接中断；不可重试：认证失败、请求格式非法等。
退避等待计入全局时间预算（由 AgentRunner 的 budget 约束整体墙钟）。
"""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from openai import (
    APIConnectionError,
    APITimeoutError,
    AuthenticationError,
    BadRequestError,
    InternalServerError,
    PermissionDeniedError,
    RateLimitError,
)

from xirang.contracts.exceptions import LLMError, ProviderProtocolError

_T = TypeVar("_T")

# 可重试：限流、服务端错误、连接中断、超时（有界退避后重试）。
_RETRYABLE = (RateLimitError, InternalServerError, APIConnectionError, APITimeoutError)
# 不可重试：认证/权限/请求格式，重试无意义，直接按平台错误收口。
_FATAL = (AuthenticationError, PermissionDeniedError, BadRequestError)


def classify(exc: Exception) -> LLMError:
    """把 openai 异常映射到领域错误（终止原因由异常类型决定）。

    认证/权限/请求格式 → llm_error（不可重试平台错误）；
    其余未识别异常同样按 llm_error 收口，绝不静默吞掉。
    """
    return LLMError(str(exc))


def is_retryable(exc: Exception) -> bool:
    return isinstance(exc, _RETRYABLE)


def is_fatal(exc: Exception) -> bool:
    return isinstance(exc, _FATAL)


async def with_retry(
    call: Callable[[], Awaitable[_T]],
    *,
    max_retries: int,
    base_delay: float,
    sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
) -> _T:
    """有限指数退避执行 call；不可重试错误立即抛出。

    重试次数用尽后抛出最后一次异常。调用方（适配器）负责把 openai 异常
    转换为领域 LLMError；此处只决定重试与否与退避时长。
    """
    attempt = 0
    while True:
        try:
            return await call()
        except Exception as exc:  # noqa: BLE001 - 分类后决定重试或上抛
            if isinstance(exc, ProviderProtocolError):
                raise
            if is_fatal(exc) or not is_retryable(exc) or attempt >= max_retries:
                raise
            await sleep(base_delay * (2**attempt))
            attempt += 1
