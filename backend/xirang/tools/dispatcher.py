"""ToolDispatcher：解析 LLM 响应中的工具调用并分发（design D6）。

按 D6 处理五类响应：有效 bash、有效 finish、非法/未知/越界工具、
无 tool call、多个 tool call；只有有效 `bash` 才交给 SandboxBackend。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from xirang.contracts.events import Observation
from xirang.contracts.ports import SandboxBackend
from xirang.tools.validate import KNOWN_TOOLS, validate_tool_arguments


@dataclass(frozen=True, slots=True)
class BashAction:
    """一个通过校验、可执行的 bash 行动。"""

    tool_call_id: str
    command: str
    raw_arguments: str


@dataclass(frozen=True, slots=True)
class FinishAction:
    """一个通过校验的完成行动（终止请求，不进入沙箱）。"""

    tool_call_id: str
    result: str
    raw_arguments: str


@dataclass(frozen=True, slots=True)
class InvalidCall:
    """一个被拒绝的 tool call，以原 tool_call_id 回填错误 Observation。"""

    tool_call_id: str
    tool: str
    raw_arguments: str
    error: str


@dataclass(frozen=True, slots=True)
class InvalidResponse:
    """非法响应：未知工具、非法参数或违反单行动约束（每个 call 一条错误）。"""

    calls: tuple[InvalidCall, ...]


@dataclass(frozen=True, slots=True)
class NoToolCall:
    """模型未返回 tool call：需要追加控制面纠偏消息。"""

    content: str


ParsedResponse = BashAction | FinishAction | InvalidResponse | NoToolCall


class ToolDispatcher:
    """校验并分发 `bash` 与 `finish` 工具（具体应用服务，无 Protocol）。"""

    def __init__(self, sandbox: SandboxBackend) -> None:
        self._sandbox = sandbox

    def parse(self, message: Mapping[str, Any]) -> ParsedResponse:
        """把一条 assistant 消息解析为 D6 五类响应之一。"""
        raw_calls = message.get("tool_calls") or []
        if not raw_calls:
            return NoToolCall(content=str(message.get("content") or ""))
        if len(raw_calls) > 1:
            error = (
                "single-action constraint violated: exactly one tool call is "
                f"allowed per turn, got {len(raw_calls)}; none were executed"
            )
            return InvalidResponse(
                calls=tuple(
                    InvalidCall(
                        tool_call_id=self._call_id(call, index),
                        tool=self._call_tool(call),
                        raw_arguments=self._call_arguments(call),
                        error=error,
                    )
                    for index, call in enumerate(raw_calls)
                )
            )
        call = raw_calls[0]
        tool_call_id = self._call_id(call, 0)
        tool = self._call_tool(call)
        raw_arguments = self._call_arguments(call)
        if tool not in KNOWN_TOOLS:
            return InvalidResponse(
                calls=(
                    InvalidCall(
                        tool_call_id=tool_call_id,
                        tool=tool,
                        raw_arguments=raw_arguments,
                        error=f"unknown tool `{tool}`; only `bash` and `finish` exist",
                    ),
                )
            )
        parsed_value, parse_error = validate_tool_arguments(tool, raw_arguments)
        if parse_error is not None or parsed_value is None:
            return InvalidResponse(
                calls=(
                    InvalidCall(
                        tool_call_id=tool_call_id,
                        tool=tool,
                        raw_arguments=raw_arguments,
                        error=parse_error or "invalid arguments",
                    ),
                )
            )
        if tool == "bash":
            return BashAction(
                tool_call_id=tool_call_id, command=parsed_value, raw_arguments=raw_arguments
            )
        return FinishAction(
            tool_call_id=tool_call_id, result=parsed_value, raw_arguments=raw_arguments
        )

    async def execute_bash(self, sandbox_id: str, action: BashAction) -> Observation:
        """把一个有效 bash 行动交给沙箱执行。"""
        return await self._sandbox.exec(sandbox_id, action.tool_call_id, action.command)

    @staticmethod
    def _call_id(call: Mapping[str, Any], index: int) -> str:
        value = call.get("id")
        return value if isinstance(value, str) and value else f"missing_id_{index}"

    @staticmethod
    def _call_tool(call: Mapping[str, Any]) -> str:
        function = call.get("function")
        if isinstance(function, Mapping):
            name = function.get("name")
            if isinstance(name, str):
                return name
        return ""

    @staticmethod
    def _call_arguments(call: Mapping[str, Any]) -> str:
        function = call.get("function")
        if isinstance(function, Mapping):
            arguments = function.get("arguments")
            if isinstance(arguments, str):
                return arguments
        return ""
