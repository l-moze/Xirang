"""LLM 端点能力开关（design D5）。

第三方兼容端点可能不支持 strict / parallel_tool_calls / store。适配器
通过显式能力配置决定是否发送这些参数，不在运行时静默吞掉参数错误。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from xirang.config import XirangConfig


def apply_capabilities(request: dict[str, Any], config: XirangConfig) -> dict[str, Any]:
    """按能力配置决定请求中是否携带 parallel_tool_calls / store（D5）。

    默认关闭 parallel_tool_calls（每轮至多一个行动，D6）；官方端点关闭 store。
    仅在配置声明端点支持时才发送对应参数，避免不兼容端点报参数错误。
    """
    if config.llm_send_parallel_tool_calls:
        request["parallel_tool_calls"] = False
    if config.llm_send_store:
        request["store"] = False
    return request


def strip_strict_from_tools(
    tools: Sequence[Mapping[str, Any]], send_strict: bool
) -> list[dict[str, Any]]:
    """按能力返回工具 Schema：不支持 strict 的端点剥离 function.strict 字段。

    无论是否发送 strict，平台都在本地再做 JSON 解析 + Schema + 业务校验，
    因此剥离 strict 不放松任何安全约束（D5）。
    """
    result: list[dict[str, Any]] = []
    for tool in tools:
        copy = {k: (dict(v) if isinstance(v, Mapping) else v) for k, v in tool.items()}
        function = copy.get("function")
        if isinstance(function, dict) and not send_strict:
            function.pop("strict", None)
        result.append(copy)
    return result
