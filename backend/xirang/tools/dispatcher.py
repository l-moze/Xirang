"""ToolDispatcher：解析 LLM 响应中的工具调用并分发（design D6 + Phase 2 P-GATE0-1）。

按 D6 处理五类响应：有效 bash、有效 finish、非法/未知/越界工具、
无 tool call、多个 tool call；只有有效 `bash` 才交给 SandboxBackend。

P-GATE0-1：平台为每个解析出的工具候选分配任务内唯一的 `tool_call_id`
（`tc_N`）作为事件因果键；供应商原始 ID 原样保留在 `provider_tool_call_id`，
仅用于构造供应商要求的 tool result。供应商 ID 缺失、空值、非字符串或在
同一响应内重复时返回 `ProviderProtocolViolation`：平台仍为候选分配平台 ID，
但不伪造可回填的供应商 ID，调用方据此按 `provider_protocol_error` 收口。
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
    provider_tool_call_id: str
    command: str
    raw_arguments: str


@dataclass(frozen=True, slots=True)
class FinishAction:
    """一个通过校验的完成行动（终止请求，不进入沙箱）。"""

    tool_call_id: str
    provider_tool_call_id: str
    result: str
    raw_arguments: str


@dataclass(frozen=True, slots=True)
class InvalidCall:
    """一个被拒绝的 tool call，以平台 tool_call_id 回填错误 Observation。"""

    tool_call_id: str
    provider_tool_call_id: str | None
    tool: str
    raw_arguments: str
    error: str


@dataclass(frozen=True, slots=True)
class InvalidResponse:
    """非法响应：未知工具、非法参数或违反单行动约束（每个 call 一条错误）。"""

    calls: tuple[InvalidCall, ...]


@dataclass(frozen=True, slots=True)
class ProviderProtocolViolation:
    """供应商工具协议违规（P-GATE0-1）：供应商 ID 缺失、空、非字符串或同一
    响应内重复。平台记录 Action 与错误 Observation 后按 `provider_protocol_error`
    收口，不执行工具、不伪造回填 ID、不再调用 LLM。"""

    calls: tuple[InvalidCall, ...]
    error: str


@dataclass(frozen=True, slots=True)
class NoToolCall:
    """模型未返回 tool call：需要追加控制面纠偏消息。两个 ID 均为 null。"""

    content: str


ParsedResponse = (
    BashAction | FinishAction | InvalidResponse | ProviderProtocolViolation | NoToolCall
)


class ToolDispatcher:
    """校验并分发 `bash` 与 `finish` 工具（具体应用服务，无 Protocol）。

    单个实例对应单个任务，持有任务内单调的平台 ID 计数器。
    """

    def __init__(self, sandbox: SandboxBackend) -> None:
        self._sandbox = sandbox
        self._next_platform_id = 1

    def _allocate_platform_id(self) -> str:
        value = f"tc_{self._next_platform_id}"
        self._next_platform_id += 1
        return value

    def parse(self, message: Mapping[str, Any]) -> ParsedResponse:
        """把一条 assistant 消息解析为 D6 五类响应之一。

        平台 ID 按候选顺序分配，无论候选后续是否合法；供应商 ID 缺失/空/非字符串
        或同一响应内重复时返回 ProviderProtocolViolation。
        """
        raw_calls = message.get("tool_calls") or []
        if not raw_calls:
            return NoToolCall(content=str(message.get("content") or ""))

        # 先为每个候选分配平台 ID 并抽取供应商 ID，保证平台 ID 顺序稳定。
        provider_ids = [self._provider_id(call) for call in raw_calls]
        platform_ids = [self._allocate_platform_id() for _ in raw_calls]

        protocol_error = self._provider_protocol_error(provider_ids)
        if protocol_error is not None:
            return ProviderProtocolViolation(
                calls=tuple(
                    InvalidCall(
                        tool_call_id=platform_ids[index],
                        provider_tool_call_id=provider_ids[index],
                        tool=self._call_tool(call),
                        raw_arguments=self._call_arguments(call),
                        error=protocol_error,
                    )
                    for index, call in enumerate(raw_calls)
                ),
                error=protocol_error,
            )

        if len(raw_calls) > 1:
            error = (
                "single-action constraint violated: exactly one tool call is "
                f"allowed per turn, got {len(raw_calls)}; none were executed"
            )
            return InvalidResponse(
                calls=tuple(
                    InvalidCall(
                        tool_call_id=platform_ids[index],
                        provider_tool_call_id=provider_ids[index],
                        tool=self._call_tool(call),
                        raw_arguments=self._call_arguments(call),
                        error=error,
                    )
                    for index, call in enumerate(raw_calls)
                )
            )

        call = raw_calls[0]
        platform_id = platform_ids[0]
        provider_id = provider_ids[0]
        assert provider_id is not None  # protocol_error 已排除 None
        tool = self._call_tool(call)
        raw_arguments = self._call_arguments(call)
        if tool not in KNOWN_TOOLS:
            return InvalidResponse(
                calls=(
                    InvalidCall(
                        tool_call_id=platform_id,
                        provider_tool_call_id=provider_id,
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
                        tool_call_id=platform_id,
                        provider_tool_call_id=provider_id,
                        tool=tool,
                        raw_arguments=raw_arguments,
                        error=parse_error or "invalid arguments",
                    ),
                )
            )
        if tool == "bash":
            return BashAction(
                tool_call_id=platform_id,
                provider_tool_call_id=provider_id,
                command=parsed_value,
                raw_arguments=raw_arguments,
            )
        return FinishAction(
            tool_call_id=platform_id,
            provider_tool_call_id=provider_id,
            result=parsed_value,
            raw_arguments=raw_arguments,
        )

    async def execute_bash(self, sandbox_id: str, action: BashAction) -> Observation:
        """把一个有效 bash 行动交给沙箱执行；沙箱按平台 ID 回填 Observation。"""
        return await self._sandbox.exec(sandbox_id, action.tool_call_id, action.command)

    @staticmethod
    def _provider_protocol_error(provider_ids: list[str | None]) -> str | None:
        """检测供应商 ID 缺失/空/非字符串（None）或同一响应内重复。"""
        if any(pid is None for pid in provider_ids):
            return (
                "provider tool call id missing, empty, or malformed; the platform "
                "cannot construct a provider tool result without a valid id"
            )
        seen: set[str] = set()
        for pid in provider_ids:
            assert pid is not None
            if pid in seen:
                return (
                    "duplicate provider tool call id within a single response; "
                    "ids must be unique per assistant message"
                )
            seen.add(pid)
        return None

    @staticmethod
    def _provider_id(call: Mapping[str, Any]) -> str | None:
        """抽取供应商原始 ID；缺失、空白或非字符串返回 None（协议违规信号）。"""
        value = call.get("id")
        if isinstance(value, str) and value.strip():
            return value
        return None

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
