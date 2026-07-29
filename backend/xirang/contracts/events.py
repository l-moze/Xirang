"""事件类型、事件 payload、Observation 与 Usage（design D6、D10、D16）。"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

from xirang.contracts.status import ObservationStatus, TaskStatus, TerminationReason


class EventType(StrEnum):
    """事件类型（D10 事件列表）。"""

    TASK_CREATED = "task.created"
    TASK_STARTED = "task.started"
    AGENT_ACTION = "agent.action"
    TOOL_OBSERVATION = "tool.observation"
    BUDGET_UPDATED = "budget.updated"
    TASK_CANCELLING = "task.cancelling"
    TASK_TERMINAL = "task.terminal"


@dataclass(frozen=True, slots=True)
class Usage:
    """任务预算使用情况（D2 usage 字段）。"""

    iterations: int
    prompt_tokens: int
    completion_tokens: int
    elapsed_ms: int


@dataclass(frozen=True, slots=True)
class RunMetadata:
    """版本化任务轨迹元数据（Phase 2 P-GATE0-1/P-GATE0-3）。

    使跨 harness / prompt / schema / provider / model 版本的 A/B 可复现。
    只记录版本标识，不含 base URL、Header 或凭据。可选投影：旧 snapshot 缺少
    该字段时按 `null` 读取。
    """

    harness_version: str
    system_prompt_version: str
    tool_schema_version: str
    provider_profile_id: str | None
    model: str | None


@dataclass(frozen=True, slots=True)
class Observation:
    """bash 命令观察结果（D6 Observation 结构）。"""

    tool_call_id: str
    status: ObservationStatus
    exit_code: int | None
    stdout: str
    stderr: str
    truncated: bool
    duration_ms: int


@dataclass(frozen=True, slots=True)
class TaskCreatedPayload:
    """`task.created` payload（D16）。"""

    task: str
    has_workspace: bool


@dataclass(frozen=True, slots=True)
class TaskStartedPayload:
    """`task.started` payload（D16：无必填字段）。"""


@dataclass(frozen=True, slots=True)
class AgentActionPayload:
    """`agent.action` payload（D16 + Phase 2 P-GATE0-1）。

    `tool_call_id` 由平台生成、任务内唯一，是事件因果键；
    `provider_tool_call_id` 原样保留供应商 ID，仅用于构造供应商要求的 tool
    result。两者为向后兼容的可选增量字段：无 tool call 的纠偏事件均为 `null`，
    缺少该字段的旧 payload 仍可读取。
    """

    iteration: int
    tool: str
    arguments: str
    tool_call_id: str | None = None
    provider_tool_call_id: str | None = None


@dataclass(frozen=True, slots=True)
class ToolObservationPayload:
    """`tool.observation` payload（D16）。"""

    tool_call_id: str
    status: ObservationStatus
    exit_code: int | None
    truncated: bool
    content: str


@dataclass(frozen=True, slots=True)
class BudgetUpdatedPayload:
    """`budget.updated` payload（D16）。"""

    iterations: int
    prompt_tokens: int
    completion_tokens: int
    elapsed_ms: int


@dataclass(frozen=True, slots=True)
class TaskCancellingPayload:
    """`task.cancelling` payload（D16：无必填字段）。"""


@dataclass(frozen=True, slots=True)
class TaskTerminalPayload:
    """`task.terminal` payload（D16）。"""

    status: TaskStatus
    termination_reason: TerminationReason
    final_message: str | None
    usage: Usage
    artifact_available: bool


EventPayload = (
    TaskCreatedPayload
    | TaskStartedPayload
    | AgentActionPayload
    | ToolObservationPayload
    | BudgetUpdatedPayload
    | TaskCancellingPayload
    | TaskTerminalPayload
)


@dataclass(frozen=True, slots=True)
class Event:
    """事件信封（D10：单调递增 event_id、task_id、type、timestamp、类型化 payload）。"""

    event_id: int
    task_id: str
    type: EventType
    timestamp: str
    payload: EventPayload
