"""任务状态机与竞态控制（design D4）。

`TaskStatus`（对外）与 `TaskPhase`（内部）分离推进；每任务一把异步锁；
`finish` 与 `cancel` 原子竞争：进入 `finalizing` 不再接受取消，进入
`cancelling` 不再接受完成；终态不可变。
"""

from __future__ import annotations

import asyncio

from xirang.contracts.status import TaskPhase, TaskStatus, TerminationReason

_TERMINAL_STATUSES = frozenset(
    {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.LIMIT_EXCEEDED,
        TaskStatus.CANCELLED,
    }
)


class TaskState:
    """单个任务的状态与阶段，所有转换都在同一把异步锁内完成。"""

    def __init__(self, task_id: str) -> None:
        self.task_id = task_id
        self.status: TaskStatus = TaskStatus.PENDING
        self.phase: TaskPhase = TaskPhase.QUEUED
        self.termination_reason: TerminationReason | None = None
        self._lock = asyncio.Lock()
        self._cancel_event = asyncio.Event()

    @property
    def is_terminal(self) -> bool:
        return self.status in _TERMINAL_STATUSES

    @property
    def cancel_requested(self) -> bool:
        return self._cancel_event.is_set()

    async def wait_cancel(self) -> None:
        """挂起直到收到取消请求（用于 exec 期间的取消监听）。"""
        await self._cancel_event.wait()

    async def start(self) -> None:
        """queued -> executing；对外从 pending 转 running。"""
        async with self._lock:
            if self.phase is not TaskPhase.QUEUED or self.is_terminal:
                raise RuntimeError(f"任务 {self.task_id} 不能从 {self.phase} 启动")
            self.phase = TaskPhase.EXECUTING
            self.status = TaskStatus.RUNNING

    async def request_cancel(self) -> bool:
        """请求取消。已进入 finalizing、cleanup_pending 或终态时拒绝；重复取消不重复生效。"""
        async with self._lock:
            if self.is_terminal or self.phase in (
                TaskPhase.FINALIZING,
                TaskPhase.CLEANUP_PENDING,
            ):
                return False
            if self.phase is TaskPhase.CANCELLING:
                return False
            self.phase = TaskPhase.CANCELLING
            self._cancel_event.set()
            return True

    async def enter_cleanup_pending(self) -> None:
        """停止与强制销毁均未确认：转入内部清理阶段，终态延迟发布（D4）。"""
        async with self._lock:
            if self.is_terminal:
                raise RuntimeError(f"任务 {self.task_id} 已终态，不能进入 cleanup_pending")
            self.phase = TaskPhase.CLEANUP_PENDING

    async def begin_finalize(self) -> bool:
        """接受有效 finish 后进入 finalizing；已在取消或终态时拒绝。"""
        async with self._lock:
            if self.phase is not TaskPhase.EXECUTING or self.is_terminal:
                return False
            self.phase = TaskPhase.FINALIZING
            return True

    async def set_terminal(self, status: TaskStatus, reason: TerminationReason) -> bool:
        """写入终态；终态只能写入一次，之后不可变。"""
        if status not in _TERMINAL_STATUSES:
            raise ValueError(f"{status} 不是终态")
        async with self._lock:
            if self.is_terminal:
                return False
            self.status = status
            self.termination_reason = reason
            return True
