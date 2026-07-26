"""BoundedTaskScheduler：有界 FIFO 调度与固定并发执行槽（design D3/D4/D13）。

具体应用服务（无 Protocol）。终态安全约束（D4"停止确认优先"）：
环境停止未确认（CleanupPending）时不释放执行槽，由本调度器的清理循环
重试确认后发布延迟终态；容器删除失败登记平台级重试标记，不阻塞终态。
"""

from __future__ import annotations

import asyncio
import contextlib
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

from xirang.agent.loop import AgentRunner, AgentRunResult, CleanupPending
from xirang.config import XirangConfig
from xirang.contracts.events import (
    Event,
    EventType,
    TaskCancellingPayload,
    TaskCreatedPayload,
    TaskTerminalPayload,
    Usage,
)
from xirang.contracts.exceptions import XirangError
from xirang.contracts.ports import (
    EventSink,
    LLMAdapter,
    SandboxBackend,
    TaskSnapshot,
    TaskStore,
    WorkspaceStore,
)
from xirang.contracts.status import TaskStatus, TerminationReason

_TERMINAL_STATUSES = frozenset(
    {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.LIMIT_EXCEEDED,
        TaskStatus.CANCELLED,
    }
)


class QueueFull(Exception):
    """排队任务数已满（API 层映射为 429/queue_full）。"""


class UnknownTask(Exception):
    """任务不存在或记录已淘汰（API 层映射为 404/task_not_found）。"""


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(slots=True)
class _TaskEntry:
    """调度器持有的任务强引用与竞态控制点。"""

    task_id: str
    task_text: str
    created_at: str
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    next_event_id: int = 1
    cancel_flag: bool = False
    terminal_published: bool = False
    picked: bool = False
    runner: AgentRunner | None = None
    sandbox_id: str | None = None
    done: asyncio.Event = field(default_factory=asyncio.Event)

    def allocate_event_id(self) -> int:
        value = self.next_event_id
        self.next_event_id += 1
        return value


class BoundedTaskScheduler:
    """FIFO 队列 + 固定 Worker 协程 + cleanup_pending 清理循环。"""

    def __init__(
        self,
        config: XirangConfig,
        *,
        llm_provider: Callable[[str], LLMAdapter],
        sandbox: SandboxBackend,
        workspace: WorkspaceStore,
        store: TaskStore,
        events: EventSink,
        periodic_cleanup: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        self._config = config
        self._llm_provider = llm_provider
        self._sandbox = sandbox
        self._workspace = workspace
        self._store = store
        self._events = events
        self._periodic_cleanup = periodic_cleanup
        self._queue: asyncio.Queue[_TaskEntry | None] = asyncio.Queue(
            maxsize=config.max_queued_tasks
        )
        self._submit_lock = asyncio.Lock()
        self._entries: dict[str, _TaskEntry] = {}
        self._workers: list[asyncio.Task[None]] = []
        self._cleaner: asyncio.Task[None] | None = None
        self._deletion_retries: set[str] = set()
        self._accepting = False
        self._stopping = False

    # ---- 生命周期 -------------------------------------------------------

    def start(self) -> None:
        """启动固定数量 Worker 与平台清理循环（D13 步骤 4）。"""
        self._accepting = True
        self._stopping = False
        for index in range(self._config.max_concurrent_tasks):
            self._workers.append(asyncio.create_task(self._worker(), name=f"xirang-worker-{index}"))
        self._cleaner = asyncio.create_task(self._cleanup_loop(), name="xirang-cleaner")

    async def shutdown(self) -> None:
        """D13 关闭顺序：停收新任务 → 取消排队 → 取消运行 → 回收资源。"""
        self._accepting = False
        self._stopping = True
        # 取消尚未开始的排队任务。
        for entry in list(self._entries.values()):
            async with entry.lock:
                if not entry.picked and not entry.terminal_published:
                    entry.cancel_flag = True
                    await self._publish_terminal_locked(
                        entry, TaskStatus.CANCELLED, TerminationReason.CANCELLED_BY_USER, None
                    )
                    entry.done.set()
                elif entry.runner is not None and not entry.terminal_published:
                    await entry.runner.cancel()
        timeout = self._config.shutdown_timeout_seconds
        pending_done = [e.done.wait() for e in self._entries.values()]
        if pending_done:
            with contextlib.suppress(TimeoutError):
                await asyncio.wait_for(asyncio.gather(*pending_done), timeout)
        for worker in self._workers:
            worker.cancel()
        if self._cleaner is not None:
            self._cleaner.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await asyncio.gather(*self._workers, return_exceptions=True)
            if self._cleaner is not None:
                await self._cleaner
        # 关闭超时后的强制删除兜底（幂等）：包含被取消 Worker 尚未来得及
        # 登记删除重试的容器，避免进程关闭后遗留运行环境。
        sandbox_ids = self._deletion_retries | {
            entry.sandbox_id for entry in self._entries.values() if entry.sandbox_id is not None
        }
        removed: set[str] = set()
        for sandbox_id in sandbox_ids:
            with contextlib.suppress(XirangError):
                await self._sandbox.remove(sandbox_id)
                self._deletion_retries.discard(sandbox_id)
                removed.add(sandbox_id)
        # 强删成功即证明环境已确认停止：对仍处 cleanup_pending 的任务发布延迟
        # 终态，避免 Worker 被取消后任务永久停留在 running/termination_pending。
        for entry in list(self._entries.values()):
            runner = entry.runner
            if runner is None or entry.terminal_published:
                continue
            if entry.sandbox_id is not None and entry.sandbox_id not in removed:
                continue  # 环境未确认停止：不发布终态（停止确认优先）
            if not runner.has_pending_termination:
                continue
            async with entry.lock:
                if entry.terminal_published:
                    continue
                with contextlib.suppress(Exception):
                    result = await runner.publish_pending_after_external_stop()
                    if result is not None:
                        entry.terminal_published = True
                        entry.done.set()

    # ---- 提交与取消 -----------------------------------------------------

    async def submit(self, task_text: str, workspace_zip: Path | None) -> TaskSnapshot:
        """接收任务：暂存校验（失败在建沙箱前拒绝）→ 快照 → 事件 → 入队。"""
        async with self._submit_lock:
            if not self._accepting:
                raise QueueFull("服务正在关闭，不再接收任务")
            if self._queue.full():
                raise QueueFull(f"排队任务数已达上限 {self._config.max_queued_tasks}")
            task_id = str(uuid.uuid4())
            await self._workspace.stage(task_id, workspace_zip)  # WorkspaceError → API 400
            entry = _TaskEntry(task_id=task_id, task_text=task_text, created_at=_utc_now())
            try:
                self._entries[task_id] = entry
                snapshot = _pending_snapshot(entry)
                await self._store.save(snapshot)
                event = Event(
                    event_id=entry.allocate_event_id(),
                    task_id=task_id,
                    type=EventType.TASK_CREATED,
                    timestamp=entry.created_at,
                    payload=TaskCreatedPayload(
                        task=task_text, has_workspace=workspace_zip is not None
                    ),
                )
                await self._store.append_event(event)
                with contextlib.suppress(Exception):
                    await self._events.emit(event)  # 广播尽力而为（可凭日志回放）
                self._queue.put_nowait(entry)
            except BaseException:
                # 已暂存但未入队：回滚任务记录并清理暂存，不留孤儿目录。
                self._entries.pop(task_id, None)
                with contextlib.suppress(Exception):
                    await self._workspace.cleanup(task_id)
                raise
            return snapshot

    async def cancel(self, task_id: str) -> TaskSnapshot:
        """请求取消；返回请求后的当前快照（终态任务原样返回，D2）。"""
        entry = self._entries.get(task_id)
        if entry is None:
            snapshot = await self._store.get(task_id)
            if snapshot is None:
                raise UnknownTask(task_id)
            return snapshot
        async with entry.lock:
            if entry.terminal_published:
                pass  # 终态不可变，原样返回
            elif entry.runner is not None:
                await entry.runner.cancel()
            elif not entry.picked:
                # 仍在队列中：无资源需要回收，立即公开 cancelled。
                entry.cancel_flag = True
                await self._emit_entry_event(
                    entry, EventType.TASK_CANCELLING, TaskCancellingPayload()
                )
                await self._publish_terminal_locked(
                    entry, TaskStatus.CANCELLED, TerminationReason.CANCELLED_BY_USER, None
                )
                entry.done.set()
            else:
                # preparing 阶段：置标记，由 Worker 的两个检查点收口。
                if not entry.cancel_flag:
                    entry.cancel_flag = True
                    await self._emit_entry_event(
                        entry, EventType.TASK_CANCELLING, TaskCancellingPayload()
                    )
        snapshot = await self._store.get(task_id)
        assert snapshot is not None
        return snapshot

    async def get(self, task_id: str) -> TaskSnapshot:
        snapshot = await self._store.get(task_id)
        if snapshot is None:
            raise UnknownTask(task_id)
        return snapshot

    async def wait_task(self, task_id: str) -> None:
        """等待任务收口（测试与关闭路径使用）。"""
        entry = self._entries.get(task_id)
        if entry is not None:
            await entry.done.wait()

    # ---- Worker ---------------------------------------------------------

    async def _worker(self) -> None:
        while True:
            entry = await self._queue.get()
            if entry is None:
                return
            try:
                await self._run_entry(entry)
            except Exception as exc:  # noqa: BLE001 - Worker 不因单任务异常退出
                await self._fail_entry_safely(entry, exc)
            finally:
                entry.done.set()

    async def _run_entry(self, entry: _TaskEntry) -> None:
        async with entry.lock:
            entry.picked = True
            if entry.terminal_published:
                return  # 队列中已被取消收口
            if entry.cancel_flag:
                await self._publish_terminal_locked(
                    entry, TaskStatus.CANCELLED, TerminationReason.CANCELLED_BY_USER, None
                )
                return
        # preparing 检查点 1 通过：创建沙箱并注入工作区。
        sandbox_id: str | None = None
        try:
            sandbox_id = await self._sandbox.create(entry.task_id)
            entry.sandbox_id = sandbox_id
            await self._workspace.inject(entry.task_id, sandbox_id)
        except XirangError as exc:
            if sandbox_id is not None:
                with contextlib.suppress(XirangError):
                    await self._sandbox.remove(sandbox_id)
            async with entry.lock:
                if entry.cancel_flag:
                    # 取消已请求且任务从未运行：用户意图优先于准备失败原因。
                    await self._publish_terminal_locked(
                        entry, TaskStatus.CANCELLED, TerminationReason.CANCELLED_BY_USER, None
                    )
                else:
                    await self._publish_terminal_locked(
                        entry, TaskStatus.FAILED, exc.termination_reason, str(exc)
                    )
            return
        try:
            async with entry.lock:
                if entry.cancel_flag:
                    # preparing 检查点 2：已建沙箱立即销毁，绝不进入 running。
                    with contextlib.suppress(XirangError):
                        await self._sandbox.remove(sandbox_id)
                    await self._publish_terminal_locked(
                        entry, TaskStatus.CANCELLED, TerminationReason.CANCELLED_BY_USER, None
                    )
                    return
                runner = AgentRunner(
                    config=self._config,
                    llm=self._llm_provider(entry.task_id),
                    sandbox=self._sandbox,
                    workspace=self._workspace,
                    store=self._store,
                    events=self._events,
                    event_ids=entry.allocate_event_id,
                )
                entry.runner = runner
            outcome = await runner.run(
                entry.task_id, entry.task_text, sandbox_id, created_at=entry.created_at
            )
        except BaseException:
            # 非预期异常（含 Worker 被取消）：尽力销毁已建沙箱后再上抛，
            # 不把运行中容器留给兜底清扫之外的路径。
            with contextlib.suppress(XirangError):
                await self._sandbox.remove(sandbox_id)
            raise
        resolved: AgentRunResult | None
        if isinstance(outcome, CleanupPending):
            # 停止确认优先：环境未确认前不释放执行槽（本协程即执行槽）。
            resolved = await self._resolve_until_confirmed(runner)
        else:
            resolved = outcome
        if resolved is not None:
            entry.terminal_published = True
        # 终态已发布（或关闭中放弃等待）：删除容器，失败登记平台级重试。
        try:
            await self._sandbox.remove(sandbox_id)
        except XirangError:
            self._deletion_retries.add(sandbox_id)
        await self._workspace.cleanup(entry.task_id)

    async def _resolve_until_confirmed(self, runner: AgentRunner) -> AgentRunResult | None:
        """cleanup_pending 清理循环：确认停止后发布延迟终态。"""
        while True:
            if self._stopping:
                outcome = await runner.resolve_pending_termination()
                return outcome if isinstance(outcome, AgentRunResult) else None
            await asyncio.sleep(self._config.cleanup_retry_interval_seconds)
            outcome = await runner.resolve_pending_termination()
            if isinstance(outcome, AgentRunResult):
                return outcome

    async def _fail_entry_safely(self, entry: _TaskEntry, exc: Exception) -> None:
        """Worker 内未捕获异常的兜底收口（不应发生）。"""
        with contextlib.suppress(Exception):
            async with entry.lock:
                if not entry.terminal_published:
                    await self._publish_terminal_locked(
                        entry,
                        TaskStatus.FAILED,
                        TerminationReason.INTERNAL_ERROR,
                        f"scheduler worker failure: {exc}",
                    )

    # ---- 平台清理循环 ---------------------------------------------------

    async def _cleanup_loop(self) -> None:
        """删除重试、留存淘汰与产物过期清理（不占任务预算，D7/D12/D13）。"""
        while True:
            await asyncio.sleep(self._config.cleanup_retry_interval_seconds)
            for sandbox_id in list(self._deletion_retries):
                with contextlib.suppress(XirangError):
                    await self._sandbox.remove(sandbox_id)
                    self._deletion_retries.discard(sandbox_id)
            purge = getattr(self._store, "purge_expired", None)
            if purge is not None:
                with contextlib.suppress(Exception):
                    await purge()
            if self._periodic_cleanup is not None:
                with contextlib.suppress(Exception):
                    await self._periodic_cleanup()

    @property
    def deletion_retries(self) -> set[str]:
        return set(self._deletion_retries)

    # ---- 终态与事件辅助 -------------------------------------------------

    async def _emit_entry_event(
        self, entry: _TaskEntry, event_type: EventType, payload: TaskCancellingPayload
    ) -> None:
        event = Event(
            event_id=entry.allocate_event_id(),
            task_id=entry.task_id,
            type=event_type,
            timestamp=_utc_now(),
            payload=payload,
        )
        await self._store.append_event(event)
        with contextlib.suppress(Exception):
            await self._events.emit(event)  # 广播尽力而为（可凭日志回放）

    async def _publish_terminal_locked(
        self,
        entry: _TaskEntry,
        status: TaskStatus,
        reason: TerminationReason,
        error: str | None,
    ) -> None:
        """无 Runner 路径（排队取消/准备失败）的终态发布；须持有 entry.lock。"""
        assert status in _TERMINAL_STATUSES
        entry.terminal_published = True
        usage = Usage(iterations=0, prompt_tokens=0, completion_tokens=0, elapsed_ms=0)
        event = Event(
            event_id=entry.allocate_event_id(),
            task_id=entry.task_id,
            type=EventType.TASK_TERMINAL,
            timestamp=_utc_now(),
            payload=TaskTerminalPayload(
                status=status,
                termination_reason=reason,
                final_message=None,
                usage=usage,
                artifact_available=False,
            ),
        )
        await self._store.append_event(event)
        with contextlib.suppress(Exception):
            await self._events.emit(event)  # 广播尽力而为（可凭日志回放）
        await self._store.save(
            TaskSnapshot(
                task_id=entry.task_id,
                status=status,
                created_at=entry.created_at,
                started_at=None,
                finished_at=_utc_now(),
                final_message=None,
                termination_reason=reason,
                error=error,
                usage=usage,
                artifact_available=False,
                last_event_id=entry.next_event_id - 1,
            )
        )
        await self._workspace.cleanup(entry.task_id)


def _pending_snapshot(entry: _TaskEntry) -> TaskSnapshot:
    return TaskSnapshot(
        task_id=entry.task_id,
        status=TaskStatus.PENDING,
        created_at=entry.created_at,
        started_at=None,
        finished_at=None,
        final_message=None,
        termination_reason=None,
        error=None,
        usage=Usage(iterations=0, prompt_tokens=0, completion_tokens=0, elapsed_ms=0),
        artifact_available=False,
        last_event_id=None,
    )
