"""M4 安全收口测试：并发、异常与资源清理路径（spec 状态机 / D4 终态安全）。"""

from __future__ import annotations

import asyncio

import pytest

from tests.fixtures.fake_llm import bash_response, finish_response
from tests.fixtures.fake_sandbox import BlockUntilStop
from tests.unit.test_scheduler import SchedulerHarness
from xirang.contracts.events import Event, EventType
from xirang.contracts.exceptions import SandboxError
from xirang.contracts.status import TaskStatus, TerminationReason
from xirang.scheduler.scheduler import QueueFull


class TestConcurrentSubmission:
    async def test_burst_submits_respect_queue_cap(self) -> None:
        # Worker 未启动：全部提交进入队列，超过上限的必须被拒绝——
        # 并发提交不得因检查-入队间的 await 窗口突破 max_queued_tasks。
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=2)
        harness.scheduler._accepting = True  # noqa: SLF001 - 不启动 Worker 的受控场景
        results = await asyncio.gather(
            *(harness.scheduler.submit(f"t{i}", None) for i in range(8)),
            return_exceptions=True,
        )
        accepted = [r for r in results if not isinstance(r, BaseException)]
        rejected = [r for r in results if isinstance(r, QueueFull)]
        assert len(accepted) == 2
        assert len(rejected) == 6
        unexpected = [
            r for r in results if isinstance(r, BaseException) and not isinstance(r, QueueFull)
        ]
        assert unexpected == []

    async def test_submit_rollback_cleans_staging_on_store_failure(self) -> None:
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=4)
        harness.scheduler._accepting = True  # noqa: SLF001

        original_append = harness.store.append_event
        fail_once = {"armed": True}

        async def flaky_append(event: Event) -> None:
            if fail_once["armed"] and event.type is EventType.TASK_CREATED:
                fail_once["armed"] = False
                raise RuntimeError("store write failed")
            await original_append(event)

        harness.store.append_event = flaky_append  # type: ignore[method-assign]
        with pytest.raises(RuntimeError):
            await harness.scheduler.submit("doomed", None)
        # 回滚：暂存已清理、无任务残留、队列容量已释放。
        assert len(harness.workspace.cleaned) == 1
        staged_id = harness.workspace.staged[0][0]
        assert harness.workspace.cleaned == [staged_id]
        snapshot = await harness.scheduler.submit("ok", None)
        assert snapshot.status is TaskStatus.PENDING


class TestPrepareFailureRaces:
    async def test_prepare_failure_with_cancel_flag_publishes_cancelled(self) -> None:
        # 注入阶段被取消且注入随后失败：用户意图（取消）优先于失败原因。
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=2)
        harness.workspace.inject_gate = asyncio.Event()
        harness.workspace.inject_error = SandboxError("inject broken")
        harness.scheduler.start()
        try:
            snapshot = await harness.scheduler.submit("prep", None)
            await harness.workspace.inject_started.wait()
            await harness.scheduler.cancel(snapshot.task_id)  # picked、无 runner → 置标记
            harness.workspace.inject_gate.set()
            await harness.scheduler.wait_task(snapshot.task_id)
            final = await harness.scheduler.get(snapshot.task_id)
            assert final.status is TaskStatus.CANCELLED
            assert final.termination_reason is TerminationReason.CANCELLED_BY_USER
            assert harness.sandbox.removed  # 已建沙箱销毁
            assert harness.llms == []
        finally:
            await harness.scheduler.shutdown()

    async def test_worker_unexpected_exception_removes_sandbox(self) -> None:
        # llm_provider 抛非领域异常：任务 internal_error 收口，沙箱不泄漏。
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=2)

        def broken_provider(task_id: str) -> object:
            raise RuntimeError("provider exploded")

        harness.scheduler._llm_provider = broken_provider  # type: ignore[assignment]  # noqa: SLF001
        harness.scheduler.start()
        try:
            snapshot = await harness.scheduler.submit("boom", None)
            await harness.scheduler.wait_task(snapshot.task_id)
            final = await harness.scheduler.get(snapshot.task_id)
            assert final.status is TaskStatus.FAILED
            assert final.termination_reason is TerminationReason.INTERNAL_ERROR
            assert harness.sandbox.removed  # 已建沙箱被兜底销毁
        finally:
            await harness.scheduler.shutdown()


class TestBroadcastFailure:
    async def test_broker_failure_does_not_block_terminal(self) -> None:
        # 广播故障：任务仍完整收口，EventLog 完整（订阅者可重连回放）。
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=2)

        async def failing_emit(event: Event) -> None:
            raise RuntimeError("broker down")

        harness.broker.emit = failing_emit  # type: ignore[method-assign]
        harness.scheduler.start()
        try:
            harness.queue_script([bash_response("echo hi", call_id="c1"), finish_response("done")])
            snapshot = await harness.scheduler.submit("t", None)
            await harness.scheduler.wait_task(snapshot.task_id)
            final = await harness.scheduler.get(snapshot.task_id)
            assert final.status is TaskStatus.SUCCEEDED
            types = [e.type for e in await harness.store.get_events(snapshot.task_id)]
            assert types[0] is EventType.TASK_CREATED
            assert types[-1] is EventType.TASK_TERMINAL
            assert EventType.TOOL_OBSERVATION in types
        finally:
            await harness.scheduler.shutdown()


class TestShutdownWithBlockedTask:
    async def test_shutdown_force_removes_unconfirmed_sandbox(self) -> None:
        # 关闭时任务仍阻塞且 stop/remove 失败：关闭兜底在环境恢复后强删。
        harness = SchedulerHarness(max_concurrent_tasks=1, max_queued_tasks=2)
        harness.scheduler.start()
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        snapshot = await harness.scheduler.submit("stuck", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        harness.sandbox.stop_error = SandboxError("stop broken")
        harness.sandbox.remove_error = SandboxError("remove broken")
        await harness.scheduler.cancel(snapshot.task_id)
        await asyncio.sleep(0.05)  # 进入 cleanup_pending
        pending = await harness.scheduler.get(snapshot.task_id)
        assert pending.termination_pending is True
        # 关闭前环境恢复：关闭路径完成确认与回收。
        harness.sandbox.stop_error = None
        harness.sandbox.remove_error = None
        await harness.scheduler.shutdown()
        final = await harness.scheduler.get(snapshot.task_id)
        assert final.status is TaskStatus.FAILED  # 延迟终态在关闭中发布
        assert harness.sandbox.removed

    async def test_shutdown_publishes_deferred_terminal_after_force_remove(self) -> None:
        # 缺陷 1 隔离：resolve 循环全程休眠（大间隔）无法自愈；关闭时 stop 仍
        # 失败但强删成功——延迟终态必须由关闭路径发布，任务不得停在 running。
        harness = SchedulerHarness(
            max_concurrent_tasks=1,
            max_queued_tasks=2,
            cleanup_retry_interval_seconds=1000.0,  # resolve 循环整测期间不触发
            shutdown_timeout_seconds=0.05,
        )
        harness.scheduler.start()
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        snapshot = await harness.scheduler.submit("stuck", None)
        while not harness.sandbox.exec_log:
            await asyncio.sleep(0)
        harness.sandbox.stop_error = SandboxError("stop broken")
        harness.sandbox.remove_error = SandboxError("remove broken")
        await harness.scheduler.cancel(snapshot.task_id)
        await asyncio.sleep(0.05)  # exec 因 stop 失败抛错，Runner 转入 cleanup_pending
        pending = await harness.scheduler.get(snapshot.task_id)
        assert pending.termination_pending is True
        assert pending.status is TaskStatus.RUNNING
        # 关闭时 stop 仍不可用，但强删可用：环境经强删确认停止。
        harness.sandbox.remove_error = None
        await harness.scheduler.shutdown()
        final = await harness.scheduler.get(snapshot.task_id)
        # 取消期间 stop 与强制销毁双失败、子进程停止无法确认：按 D6 属平台错误，
        # 运行期即定为 failed/sandbox_error；延迟只改"何时发布"，不改"发布什么"。
        # 关闭时强删确认停止后，该延迟终态被发布，任务不再停留在 running。
        assert final.status is TaskStatus.FAILED
        assert final.termination_reason is TerminationReason.SANDBOX_ERROR
        assert final.termination_pending is False
        assert harness.sandbox.removed
