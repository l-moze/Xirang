"""五个可替换端口的最小 Protocol（design D14）。

只覆盖 spec/design 已要求的行为；`AgentRunner`、`BoundedTaskScheduler`、
`ToolDispatcher` 是应用服务，不在此定义 Protocol。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from xirang.contracts.events import Event, Observation, RunMetadata, Usage
from xirang.contracts.status import TaskStatus, TerminationReason


@dataclass(frozen=True, slots=True)
class LLMResult:
    """一次模型调用结果：原始 assistant 消息与本次 usage（D5：usage 必须存在）。"""

    message: Mapping[str, Any]
    prompt_tokens: int
    completion_tokens: int


@dataclass(frozen=True, slots=True)
class ProviderProfileProjection:
    """活动 provider/model profile 的公开投影（Phase 2 P-PROVIDER）。

    只公开稳定 profile ID、模型名、准入状态与准入证据版本；不含 API Key、
    Header 或 base URL。准入结论绑定证据日期与轨迹版本，不表示永久能力。
    """

    profile_id: str
    model: str | None
    admission: str
    verified_scenarios: tuple[str, ...]
    evidence_date: str | None
    evidence_harness_version: str | None
    evidence_tool_schema_version: str | None


@dataclass(frozen=True, slots=True)
class TaskSnapshot:
    """任务快照，字段对应 D2 任务查询响应。"""

    task_id: str
    status: TaskStatus
    created_at: str
    started_at: str | None
    finished_at: str | None
    final_message: str | None
    termination_reason: TerminationReason | None
    error: str | None
    usage: Usage
    artifact_available: bool
    last_event_id: int | None
    # 执行活动已结束但环境停止尚未确认（D2/D4）；此时 status 仍为 running。
    termination_pending: bool = False
    # 版本化轨迹元数据（Phase 2 P-GATE0-1）；旧 snapshot 缺失时为 None。
    run_metadata: RunMetadata | None = None
    # 活动 provider/model profile 的准入投影（Phase 2 P-PROVIDER）；
    # 旧 snapshot 与无 Runner 的排队/准备失败快照缺失时为 None。
    provider_profile: ProviderProfileProjection | None = None


@runtime_checkable
class LLMAdapter(Protocol):
    """隔离模型协议与 usage 统计（D1/D5）。"""

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> LLMResult: ...


@runtime_checkable
class SandboxBackend(Protocol):
    """创建、执行、停止和销毁任务沙箱，并提供工作区归档通道（D1/D7/D8/D9）。"""

    async def create(self, task_id: str) -> str: ...

    async def exec(self, sandbox_id: str, tool_call_id: str, command: str) -> Observation: ...

    async def stop(self, sandbox_id: str) -> None: ...

    async def remove(self, sandbox_id: str) -> None: ...

    async def put_workspace(self, sandbox_id: str, tar_path: Path) -> None:
        """把 tar 归档内容复制进沙箱 /workspace（注入，D7）。"""
        ...

    async def get_workspace(self, sandbox_id: str, tar_path: Path) -> None:
        """把沙箱 /workspace 完整导出为 tar 归档写入 tar_path（导出，D7）。"""
        ...


@runtime_checkable
class WorkspaceStore(Protocol):
    """校验工作区输入、注入沙箱、导出产物和留存清理（D1/D7）。"""

    async def stage(self, task_id: str, archive_path: Path | None) -> None: ...

    async def inject(self, task_id: str, sandbox_id: str) -> None: ...

    async def export(self, task_id: str, sandbox_id: str) -> Path: ...

    async def cleanup(self, task_id: str) -> None: ...


@runtime_checkable
class TaskStore(Protocol):
    """保存任务快照与完整事件日志（D1/D10）。"""

    async def save(self, snapshot: TaskSnapshot) -> None: ...

    async def get(self, task_id: str) -> TaskSnapshot | None: ...

    async def append_event(self, event: Event) -> None: ...

    async def get_events(self, task_id: str, after_event_id: int | None = None) -> list[Event]: ...


@runtime_checkable
class EventSink(Protocol):
    """接收任务事件（D1/D10：先写日志再广播由实现负责）。"""

    async def emit(self, event: Event) -> None: ...
