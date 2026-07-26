"""BoundedTaskScheduler 测试（design D3/D4/D13 + 终态安全前置验收）。"""

from __future__ import annotations

import asyncio
import time
from collections import deque
from collections.abc import AsyncIterator, Sequence
from dataclasses import replace

import pytest

from tests.fixtures.fake_llm import FakeLLMAdapter, bash_response, finish_response
from tests.fixtures.fake_runtime import FakeWorkspaceStore
from tests.fixtures.fake_sandbox import BlockUntilStop, FakeSandboxBackend
from xirang.config import XirangConfig
from xirang.contracts.events import EventType
from xirang.contracts.exceptions import SandboxError
from xirang.contracts.ports import LLMAdapter, LLMResult
from xirang.contracts.status import TaskStatus, TerminationReason
from xirang.events.broker import EventBroker
from xirang.scheduler.scheduler import BoundedTaskScheduler, QueueFull, UnknownTask
from xirang.store.memory_store import MemoryTaskStore


class SchedulerHarness:
    def __init__(self, **config_overrides: object) -> None:
        base = replace(
            XirangConfig(),
            cleanup_retry_interval_seconds=0.01,
            shutdown_timeout_seconds=2.0,
        )
        self.config = replace(base, **config_overrides)  # type: ignore[arg-type]
        self.store = MemoryTaskStore(self.config, clock=time.monotonic)
        self.broker = EventBroker(self.config, self.store)
        self.sandbox = FakeSandboxBackend()
        self.workspace = FakeWorkspaceStore()
        self._scripts: deque[Sequence[LLMResult | Exception]] = deque()
        self.llms: list[FakeLLMAdapter] = []
        self.scheduler = BoundedTaskScheduler(
            self.config,
            llm_provider=self._provide_llm,
            sandbox=self.sandbox,
            workspace=self.workspace,
            store=self.store,
            events=self.broker,
        )

    def _provide_llm(self, task_id: str) -> LLMAdapter:
        script = self._scripts.popleft() if self._scripts else [finish_response("done")]
        adapter = FakeLLMAdapter(script)
        self.llms.append(adapter)
        return adapter

    def queue_script(self, script: Sequence[LLMResult | Exception]) -> None:
        self._scripts.append(script)


@pytest.fixture
async def harness() -> AsyncIterator[SchedulerHarness]:
    h = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=2)
    h.scheduler.start()
    yield h
    await h.scheduler.shutdown()


class TestHappyPath:
    async def test_submit_runs_to_succeeded(self, harness: SchedulerHarness) -> None:
        harness.queue_script([bash_response("echo hi", call_id="c1"), finish_response("ok")])
        snapshot = await harness.scheduler.submit("do it", None)
        assert snapshot.status is TaskStatus.PENDING
        await harness.scheduler.wait_task(snapshot.task_id)
        final = await harness.scheduler.get(snapshot.task_id)
        assert final.status is TaskStatus.SUCCEEDED
        assert final.termination_reason is TerminationReason.AGENT_FINISH
        # 容器已删除、暂存已清理。
        assert harness.sandbox.removed
        assert snapshot.task_id in harness.workspace.cleaned
        # 事件序列以 task.created 开始、task.terminal 结束，ID 每任务单调。
        events = await harness.store.get_events(snapshot.task_id)
        assert events[0].type is EventType.TASK_CREATED
        assert events[-1].type is EventType.TASK_TERMINAL
        ids = [e.event_id for e in events]
        assert ids == list(range(1, len(ids) + 1))

    async def test_prepare_failure_fails_task(self, harness: SchedulerHarness) -> None:
        harness.workspace.inject_error = SandboxError("inject broken")  # type: ignore[attr-defined]
        snapshot = await harness.scheduler.submit("t", None)
        await harness.scheduler.wait_task(snapshot.task_id)
        final = await harness.scheduler.get(snapshot.task_id)
        assert final.status is TaskStatus.FAILED
        assert final.termination_reason is TerminationReason.SANDBOX_ERROR


class TestBackpressure:
    async def test_queue_full_rejected(self, harness: SchedulerHarness) -> None:
        # 占住唯一执行槽，再填满队列（上限 2）。
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("sleep 100", call_id="c1")])
        running = await harness.scheduler.submit("runner", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        q1 = await harness.scheduler.submit("q1", None)
        q2 = await harness.scheduler.submit("q2", None)
        with pytest.raises(QueueFull):
            await harness.scheduler.submit("q3", None)
        # 等待任务保持 pending；运行任务为 running（spec 成功标准 4）。
        assert (await harness.scheduler.get(q1.task_id)).status is TaskStatus.PENDING
        assert (await harness.scheduler.get(q2.task_id)).status is TaskStatus.PENDING
        assert (await harness.scheduler.get(running.task_id)).status is TaskStatus.RUNNING
        await harness.scheduler.cancel(running.task_id)

    async def test_concurrency_limit_one_at_a_time(self, harness: SchedulerHarness) -> None:
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        harness.queue_script([finish_response("second done")])
        first = await harness.scheduler.submit("first", None)
        second = await harness.scheduler.submit("second", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        assert (await harness.scheduler.get(second.task_id)).status is TaskStatus.PENDING
        assert len(harness.llms) == 1  # 第二个任务未启动
        await harness.scheduler.cancel(first.task_id)
        await harness.scheduler.wait_task(second.task_id)
        assert (await harness.scheduler.get(second.task_id)).status is TaskStatus.SUCCEEDED

    async def test_concurrent_submissions_cannot_exceed_queue_limit(self) -> None:
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=1)
        harness.scheduler.start()
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        running = await harness.scheduler.submit("running", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)

        results = await asyncio.gather(
            harness.scheduler.submit("queued-a", None),
            harness.scheduler.submit("queued-b", None),
            return_exceptions=True,
        )
        assert sum(isinstance(result, QueueFull) for result in results) == 1
        await harness.scheduler.cancel(running.task_id)
        await harness.scheduler.shutdown()


class TestCancellation:
    async def test_cancel_queued_task_immediately_cancelled(
        self, harness: SchedulerHarness
    ) -> None:
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        first = await harness.scheduler.submit("first", None)
        queued = await harness.scheduler.submit("queued", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        result = await harness.scheduler.cancel(queued.task_id)
        assert result.status is TaskStatus.CANCELLED
        assert result.termination_reason is TerminationReason.CANCELLED_BY_USER
        events = await harness.store.get_events(queued.task_id)
        assert [e.type for e in events] == [
            EventType.TASK_CREATED,
            EventType.TASK_CANCELLING,
            EventType.TASK_TERMINAL,
        ]
        await harness.scheduler.cancel(first.task_id)
        await harness.scheduler.wait_task(first.task_id)
        # 被取消的排队任务从未启动：无 LLM、无沙箱。
        assert len(harness.llms) == 1
        assert harness.sandbox.created == [first.task_id]

    async def test_cancel_during_preparing_after_create(self, harness: SchedulerHarness) -> None:
        # preparing 检查点 2：沙箱已建、取消到达 → 销毁沙箱、绝不进入 running。
        harness.sandbox.create_gate = asyncio.Event()
        snapshot = await harness.scheduler.submit("prep", None)
        await harness.sandbox.create_started.wait()
        cancel_result = await harness.scheduler.cancel(snapshot.task_id)
        assert cancel_result.status is TaskStatus.PENDING  # 尚未收口
        repeated = await harness.scheduler.cancel(snapshot.task_id)
        assert repeated.status is TaskStatus.PENDING
        harness.sandbox.create_gate.set()
        await harness.scheduler.wait_task(snapshot.task_id)
        final = await harness.scheduler.get(snapshot.task_id)
        assert final.status is TaskStatus.CANCELLED
        assert final.started_at is None  # 从未进入 running
        assert harness.sandbox.removed  # 已建沙箱被销毁
        assert harness.llms == []  # LLM 从未被调用
        events = await harness.store.get_events(snapshot.task_id)
        assert [e.type for e in events] == [
            EventType.TASK_CREATED,
            EventType.TASK_CANCELLING,
            EventType.TASK_TERMINAL,
        ]

    async def test_cancel_running_task(self, harness: SchedulerHarness) -> None:
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        snapshot = await harness.scheduler.submit("run", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        await harness.scheduler.cancel(snapshot.task_id)
        await harness.scheduler.wait_task(snapshot.task_id)
        final = await harness.scheduler.get(snapshot.task_id)
        assert final.status is TaskStatus.CANCELLED

    async def test_cancel_terminal_task_returns_current(self, harness: SchedulerHarness) -> None:
        snapshot = await harness.scheduler.submit("quick", None)
        await harness.scheduler.wait_task(snapshot.task_id)
        result = await harness.scheduler.cancel(snapshot.task_id)
        assert result.status is TaskStatus.SUCCEEDED  # 终态不可变，原样返回

    async def test_cancel_unknown_task(self, harness: SchedulerHarness) -> None:
        with pytest.raises(UnknownTask):
            await harness.scheduler.cancel("no-such-task")


class TestCleanupPendingSlotHold:
    async def test_slot_not_released_until_stop_confirmed(self, harness: SchedulerHarness) -> None:
        # 任务 1：取消 + stop/remove 双失败 → cleanup_pending，槽被占住。
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        harness.queue_script([finish_response("second")])
        first = await harness.scheduler.submit("first", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        harness.sandbox.stop_error = SandboxError("stop broken")
        harness.sandbox.remove_error = SandboxError("remove broken")
        await harness.scheduler.cancel(first.task_id)
        second = await harness.scheduler.submit("second", None)
        await asyncio.sleep(0.1)  # 留出多轮清理重试
        first_snapshot = await harness.scheduler.get(first.task_id)
        assert first_snapshot.status is TaskStatus.RUNNING  # 终态延迟
        assert first_snapshot.termination_pending is True
        assert (await harness.scheduler.get(second.task_id)).status is TaskStatus.PENDING
        assert len(harness.llms) == 1  # 槽未释放，第二个任务未启动

        # 环境恢复：清理确认 → 发布延迟终态 → 槽释放 → 第二个任务执行。
        harness.sandbox.stop_error = None
        harness.sandbox.remove_error = None
        await harness.scheduler.wait_task(first.task_id)
        await harness.scheduler.wait_task(second.task_id)
        first_final = await harness.scheduler.get(first.task_id)
        assert first_final.status is TaskStatus.FAILED
        assert first_final.termination_reason is TerminationReason.SANDBOX_ERROR
        assert first_final.termination_pending is False
        assert (await harness.scheduler.get(second.task_id)).status is TaskStatus.SUCCEEDED
        # 终态事件只产生一次。
        terminals = [
            e
            for e in await harness.store.get_events(first.task_id)
            if e.type is EventType.TASK_TERMINAL
        ]
        assert len(terminals) == 1


class TestDeletionRetry:
    async def test_remove_failure_registered_and_retried(self, harness: SchedulerHarness) -> None:
        harness.sandbox.remove_error = SandboxError("remove busy")
        snapshot = await harness.scheduler.submit("t", None)
        await harness.scheduler.wait_task(snapshot.task_id)
        final = await harness.scheduler.get(snapshot.task_id)
        assert final.status is TaskStatus.SUCCEEDED  # 删除失败不阻塞终态（D4）
        assert harness.scheduler.deletion_retries
        harness.sandbox.remove_error = None
        for _ in range(100):
            if not harness.scheduler.deletion_retries:
                break
            await asyncio.sleep(0.02)
        assert not harness.scheduler.deletion_retries  # 清理循环最终删除


class TestShutdown:
    async def test_shutdown_cancels_queued_and_running(self) -> None:
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=4)
        harness.scheduler.start()
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        running = await harness.scheduler.submit("running", None)
        queued = await harness.scheduler.submit("queued", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        await harness.scheduler.shutdown()
        assert (await harness.scheduler.get(running.task_id)).status is TaskStatus.CANCELLED
        assert (await harness.scheduler.get(queued.task_id)).status is TaskStatus.CANCELLED
        with pytest.raises(QueueFull):
            await harness.scheduler.submit("late", None)

    async def test_shutdown_timeout_force_removes_preparing_sandbox(self) -> None:
        harness = SchedulerHarness(
            max_concurrent_tasks=1,
            max_queued_tasks=1,
            shutdown_timeout_seconds=0.01,
        )
        harness.workspace.inject_gate = asyncio.Event()
        harness.scheduler.start()
        submitted = await harness.scheduler.submit("preparing", None)
        await harness.workspace.inject_started.wait()

        await harness.scheduler.shutdown()

        sandbox_id = f"sandbox-{submitted.task_id}"
        assert sandbox_id in harness.sandbox.removed
