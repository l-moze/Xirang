"""测试用内存 TaskStore、事件收集器与 Fake WorkspaceStore（M0 端口）。"""

from __future__ import annotations

import asyncio
from pathlib import Path

from xirang.contracts.events import Event
from xirang.contracts.exceptions import WorkspaceError
from xirang.contracts.ports import TaskSnapshot


class MemoryTaskStore:
    """保存任务快照与事件日志的最小内存实现。"""

    def __init__(self) -> None:
        self.snapshots: list[TaskSnapshot] = []
        self.events: list[Event] = []

    async def save(self, snapshot: TaskSnapshot) -> None:
        self.snapshots.append(snapshot)

    async def get(self, task_id: str) -> TaskSnapshot | None:
        for snapshot in reversed(self.snapshots):
            if snapshot.task_id == task_id:
                return snapshot
        return None

    async def append_event(self, event: Event) -> None:
        self.events.append(event)

    async def get_events(self, task_id: str, after_event_id: int | None = None) -> list[Event]:
        return [
            e
            for e in self.events
            if e.task_id == task_id and (after_event_id is None or e.event_id > after_event_id)
        ]


class RecordingEventSink:
    """按序记录全部事件的 EventSink。"""

    def __init__(self) -> None:
        self.events: list[Event] = []

    async def emit(self, event: Event) -> None:
        self.events.append(event)


class FakeWorkspaceStore:
    """可编程导出结果的 WorkspaceStore Fake。"""

    def __init__(self, export_error: WorkspaceError | None = None) -> None:
        self.export_error = export_error
        self.inject_error: Exception | None = None
        self.staged: list[tuple[str, Path | None]] = []
        self.injected: list[tuple[str, str]] = []
        self.inject_started = asyncio.Event()
        self.inject_gate: asyncio.Event | None = None
        self.exported: list[tuple[str, str]] = []
        self.cleaned: list[str] = []

    async def stage(self, task_id: str, archive_path: Path | None) -> None:
        self.staged.append((task_id, archive_path))

    async def inject(self, task_id: str, sandbox_id: str) -> None:
        self.inject_started.set()
        if self.inject_gate is not None:
            await self.inject_gate.wait()
        if self.inject_error is not None:
            raise self.inject_error
        self.injected.append((task_id, sandbox_id))

    async def export(self, task_id: str, sandbox_id: str) -> Path:
        if self.export_error is not None:
            raise self.export_error
        self.exported.append((task_id, sandbox_id))
        return Path(f"artifacts/{task_id}/workspace.zip")

    async def cleanup(self, task_id: str) -> None:
        self.cleaned.append(task_id)
