"""AgentRunner 闭环测试（design D4/D6/D12、spec 成功标准 3）。"""

from __future__ import annotations

import asyncio
import json

import pytest

from tests.fixtures.fake_llm import (
    BlockingLLMAdapter,
    bash_response,
    finish_response,
    text_response,
    tool_call,
)
from tests.fixtures.fake_llm import response as llm_response
from tests.fixtures.fake_runtime import FakeWorkspaceStore
from tests.fixtures.fake_sandbox import BlockUntilStop, FakeSandboxBackend, ok_observation
from tests.unit.harness import Harness, make_harness
from xirang.agent.loop import AgentRunResult, CleanupPending
from xirang.contracts.events import EventType, ToolObservationPayload
from xirang.contracts.exceptions import (
    LLMError,
    ProviderProtocolError,
    SandboxError,
    WorkspaceError,
)
from xirang.contracts.status import ObservationStatus, TaskStatus, TerminationReason


def observation_events(harness: Harness) -> list[ToolObservationPayload]:
    return [
        e.payload
        for e in harness.sink.events
        if e.type is EventType.TOOL_OBSERVATION and isinstance(e.payload, ToolObservationPayload)
    ]


class TestHappyPath:
    async def test_bash_then_finish_succeeds(self) -> None:
        harness = make_harness(
            [bash_response("echo hi", call_id="c1"), finish_response("all done")]
        )
        result = await harness.run("write hello")
        assert result.status is TaskStatus.SUCCEEDED
        assert result.termination_reason is TerminationReason.AGENT_FINISH
        assert result.final_message == "all done"
        assert result.artifact_available is True
        assert harness.workspace.exported == [(harness.task_id, harness.sandbox_id)]
        assert harness.sandbox.exec_log == [(harness.sandbox_id, "c1", "echo hi")]
        assert harness.sandbox.stopped  # 终态公开前环境已停止

    async def test_event_trace_and_pairing(self) -> None:
        harness = make_harness([bash_response("echo hi", call_id="c1"), finish_response("done")])
        await harness.run()
        types = [e.type for e in harness.sink.events]
        assert types == [
            EventType.TASK_STARTED,
            EventType.BUDGET_UPDATED,
            EventType.AGENT_ACTION,
            EventType.TOOL_OBSERVATION,
            EventType.BUDGET_UPDATED,
            EventType.AGENT_ACTION,
            EventType.TASK_TERMINAL,
        ]
        ids = [e.event_id for e in harness.sink.events]
        assert ids == sorted(ids) and len(set(ids)) == len(ids)
        # 每个已接受 bash 恰好一个同 ID Observation；finish 不产生 Observation。
        obs = observation_events(harness)
        assert [o.tool_call_id for o in obs] == ["c1"]
        # 事件同时写入 TaskStore 的事件日志。
        assert [e.event_id for e in harness.store.events] == ids

    async def test_terminal_snapshot_saved(self) -> None:
        harness = make_harness([finish_response("done")])
        await harness.run()
        snapshot = await harness.store.get(harness.task_id)
        assert snapshot is not None
        assert snapshot.status is TaskStatus.SUCCEEDED
        assert snapshot.termination_reason is TerminationReason.AGENT_FINISH
        assert snapshot.final_message == "done"
        assert snapshot.artifact_available is True
        assert snapshot.finished_at is not None
        assert snapshot.usage.iterations == 1

    async def test_observation_feeds_next_context(self) -> None:
        harness = make_harness([bash_response("cat a.txt", call_id="c1"), finish_response("done")])
        harness.sandbox.program(ok_observation("_", stdout="file-content"))
        await harness.run()
        second_call = harness.llm.calls[1]
        tool_messages = [m for m in second_call if m.get("role") == "tool"]
        assert len(tool_messages) == 1
        assert tool_messages[0]["tool_call_id"] == "c1"
        assert "file-content" in str(tool_messages[0]["content"])


class TestInvalidResponses:
    async def test_illegal_json_gets_error_observation_then_recovers(self) -> None:
        harness = make_harness(
            [
                llm_response([tool_call("bash", "{broken", "bad1")]),
                finish_response("recovered"),
            ]
        )
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
        obs = observation_events(harness)
        assert [o.tool_call_id for o in obs] == ["bad1"]
        assert obs[0].status is ObservationStatus.ERROR
        assert harness.sandbox.exec_log == []  # 未经校验不进入沙箱

    async def test_unknown_tool_not_executed(self) -> None:
        harness = make_harness(
            [
                llm_response([tool_call("deploy", "{}", "bad1")]),
                finish_response("ok"),
            ]
        )
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
        assert harness.sandbox.exec_log == []
        assert observation_events(harness)[0].status is ObservationStatus.ERROR

    async def test_multiple_tool_calls_none_executed_all_answered(self) -> None:
        harness = make_harness(
            [
                llm_response(
                    [
                        tool_call("bash", json.dumps({"command": "ls"}), "m1"),
                        tool_call("bash", json.dumps({"command": "pwd"}), "m2"),
                    ]
                ),
                finish_response("ok"),
            ]
        )
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
        assert harness.sandbox.exec_log == []
        assert [o.tool_call_id for o in observation_events(harness)] == ["m1", "m2"]

    async def test_no_tool_call_appends_corrective_message(self) -> None:
        harness = make_harness([text_response("thinking..."), finish_response("ok")])
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
        second_call = harness.llm.calls[1]
        assert any(
            m.get("role") == "user" and "no tool call" in str(m.get("content")) for m in second_call
        )
        assert observation_events(harness) == []


class TestErrors:
    async def test_llm_error_fails_task(self) -> None:
        harness = make_harness([LLMError("provider down")])
        result = await harness.run()
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.LLM_ERROR
        assert result.error == "provider down"

    async def test_provider_protocol_error(self) -> None:
        harness = make_harness([ProviderProtocolError("usage missing")])
        result = await harness.run()
        assert result.termination_reason is TerminationReason.PROVIDER_PROTOCOL_ERROR

    async def test_sandbox_error_fails_task(self) -> None:
        harness = make_harness([bash_response("ls")])
        harness.sandbox.program(SandboxError("exec channel broken"))
        result = await harness.run()
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.SANDBOX_ERROR

    async def test_unexpected_error_is_internal(self) -> None:
        harness = make_harness([RuntimeError("boom")])
        result = await harness.run()
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.INTERNAL_ERROR

    async def test_export_failure_fails_after_finish(self) -> None:
        harness = make_harness(
            [finish_response("done")],
            workspace=FakeWorkspaceStore(export_error=WorkspaceError("zip too large")),
        )
        result = await harness.run()
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.WORKSPACE_ERROR
        assert result.artifact_available is False

    async def test_tool_error_observation_allows_correction(self) -> None:
        harness = make_harness([bash_response("pytest", call_id="c1"), finish_response("fixed")])
        harness.sandbox.program(
            ok_observation("_", exit_code=1, stderr="1 failed", status=ObservationStatus.ERROR)
        )
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED  # 单命令失败不结束任务
        assert observation_events(harness)[0].exit_code == 1


class TestCancellation:
    async def test_cancel_during_llm_request_stops_waiting_and_closes_task(self) -> None:
        llm = BlockingLLMAdapter(finish_response("never returned"))
        harness = make_harness([], llm=llm)
        run_task = asyncio.create_task(harness.run())
        await llm.started.wait()

        assert await harness.runner.cancel() is True
        result = await asyncio.wait_for(run_task, timeout=1)

        assert result.status is TaskStatus.CANCELLED
        assert result.termination_reason is TerminationReason.CANCELLED_BY_USER
        assert llm.calls == 1
        assert llm.cancelled is True

    async def test_outer_cancellation_during_llm_request_cleans_up_request(self) -> None:
        llm = BlockingLLMAdapter(finish_response("never returned"))
        harness = make_harness([], llm=llm)
        run_task = asyncio.create_task(harness.run())
        await llm.started.wait()

        run_task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await run_task

        assert llm.calls == 1
        assert llm.cancelled is True

    async def test_cancel_during_exec_records_cancelled_observation(self) -> None:
        sandbox = FakeSandboxBackend()
        sandbox.program(BlockUntilStop())
        harness = make_harness([bash_response("sleep 100", call_id="c1")], sandbox=sandbox)
        run_task = asyncio.create_task(harness.run())
        while not sandbox.exec_log:
            await asyncio.sleep(0)
        assert await harness.runner.cancel() is True
        result = await run_task
        assert result.status is TaskStatus.CANCELLED
        assert result.termination_reason is TerminationReason.CANCELLED_BY_USER
        obs = observation_events(harness)
        assert [o.tool_call_id for o in obs] == ["c1"]
        assert obs[0].status is ObservationStatus.CANCELLED
        assert harness.llm.call_count == 1  # 取消后不再执行新行动
        assert EventType.TASK_CANCELLING in [e.type for e in harness.sink.events]
        assert harness.sandbox.stopped

    async def test_cancel_after_terminal_rejected(self) -> None:
        harness = make_harness([finish_response("done")])
        await harness.run()
        assert await harness.runner.cancel() is False
        snapshot = await harness.store.get(harness.task_id)
        assert snapshot is not None and snapshot.status is TaskStatus.SUCCEEDED

    async def test_cancel_before_run_starts_loop_exits_immediately(self) -> None:
        sandbox = FakeSandboxBackend()
        sandbox.program(BlockUntilStop())
        harness = make_harness(
            [bash_response("sleep 100", call_id="c1"), bash_response("ls", call_id="c2")],
            sandbox=sandbox,
        )
        run_task = asyncio.create_task(harness.run())
        while not sandbox.exec_log:
            await asyncio.sleep(0)
        await harness.runner.cancel()
        result = await run_task
        assert result.status is TaskStatus.CANCELLED
        assert harness.llm.call_count == 1

    async def test_repeated_cancel_single_terminal(self) -> None:
        sandbox = FakeSandboxBackend()
        sandbox.program(BlockUntilStop())
        harness = make_harness([bash_response("sleep 1", call_id="c1")], sandbox=sandbox)
        run_task = asyncio.create_task(harness.run())
        while not sandbox.exec_log:
            await asyncio.sleep(0)
        first = await harness.runner.cancel()
        second = await harness.runner.cancel()
        assert (first, second) == (True, False)
        result = await run_task
        assert result.status is TaskStatus.CANCELLED
        terminal_events = [e for e in harness.sink.events if e.type is EventType.TASK_TERMINAL]
        assert len(terminal_events) == 1


class TestStopFailure:
    """停止确认优先（D4 裁决）：环境确认停止后才发布终态。"""

    async def test_success_intent_with_dirty_stop_degrades_to_cleanup_error(self) -> None:
        harness = make_harness([finish_response("done")])
        harness.sandbox.stop_error = SandboxError("docker stop failed")
        result = await harness.run()
        assert isinstance(result, AgentRunResult)
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.CLEANUP_ERROR
        assert result.final_message is None
        assert result.error is not None and "docker stop failed" in result.error
        # 终态公开前已通过强制销毁确认环境停止。
        assert harness.sandbox.removed == [harness.sandbox_id]
        assert "force-destroyed" in result.error

    async def test_non_success_intent_keeps_original_reason_after_destroy(self) -> None:
        # 非成功意图（limit_exceeded/token_budget）经强制销毁确认后保留原始原因。
        harness = make_harness(
            [bash_response("ls", prompt_tokens=300, completion_tokens=0)],
            token_soft_limit=100,
        )
        harness.sandbox.stop_error = SandboxError("stop broken")
        result = await harness.run()
        assert isinstance(result, AgentRunResult)
        assert result.status is TaskStatus.LIMIT_EXCEEDED
        assert result.termination_reason is TerminationReason.TOKEN_BUDGET
        assert result.error is not None and "stop broken" in result.error
        assert harness.sandbox.removed == [harness.sandbox_id]

    async def test_cancel_stop_fails_destroy_confirms_cancelled(self) -> None:
        # stop 失败但强制销毁确认停止：保留 cancelled Observation 与 cancelled 终态。
        sandbox = FakeSandboxBackend()
        sandbox.program(BlockUntilStop())
        sandbox.stop_error = SandboxError("stop rejected")
        harness = make_harness([bash_response("sleep 100", call_id="c1")], sandbox=sandbox)
        run_task = asyncio.create_task(harness.run())
        while not sandbox.exec_log:
            await asyncio.sleep(0)
        assert await harness.runner.cancel() is True
        result = await asyncio.wait_for(run_task, timeout=2)
        assert isinstance(result, AgentRunResult)
        assert result.status is TaskStatus.CANCELLED
        obs = observation_events(harness)
        assert [o.tool_call_id for o in obs] == ["c1"]
        assert obs[0].status is ObservationStatus.CANCELLED
        assert sandbox.removed  # 环境经强制销毁确认停止

    async def test_cancel_event_broadcast_failure_does_not_block_stop(self) -> None:
        # 广播尽力而为（D10）：sink 故障不阻断取消、不阻断停止请求；
        # EventLog（TaskStore）仍完整记录 task.cancelling。
        sandbox = FakeSandboxBackend()
        sandbox.program(BlockUntilStop())
        harness = make_harness([bash_response("sleep 100", call_id="c1")], sandbox=sandbox)
        run_task = asyncio.create_task(harness.run())
        while not sandbox.exec_log:
            await asyncio.sleep(0)

        async def failing_emit(event: object) -> None:
            raise RuntimeError("event sink down")

        harness.sink.emit = failing_emit  # type: ignore[method-assign]
        assert await harness.runner.cancel() is True  # 广播失败不上抛
        assert sandbox.stopped  # 停止请求仍然发出
        result = await asyncio.wait_for(run_task, timeout=2)
        assert isinstance(result, AgentRunResult)
        assert result.status is TaskStatus.CANCELLED
        # EventLog 是强制步骤：取消与终态事件都已入日志。
        types = [e.type for e in harness.store.events]
        assert EventType.TASK_CANCELLING in types
        assert EventType.TASK_TERMINAL in types


class TestDeferredTermination:
    """双失败：终态延迟发布，任务保持非终态，清理确认后才公开（裁决核心）。"""

    async def test_double_failure_defers_terminal(self) -> None:
        harness = make_harness([finish_response("done")])
        harness.sandbox.stop_error = SandboxError("stop broken")
        harness.sandbox.remove_error = SandboxError("remove broken")
        outcome = await harness.run()
        assert isinstance(outcome, CleanupPending)
        # 成功意图收口不洁：延迟意图为 failed/cleanup_error。
        assert outcome.intended_status is TaskStatus.FAILED
        assert outcome.intended_reason is TerminationReason.CLEANUP_ERROR
        assert outcome.error is not None and "unconfirmed" in outcome.error
        # 不发布终态事件；公开快照保持 running + termination_pending。
        assert EventType.TASK_TERMINAL not in [e.type for e in harness.sink.events]
        snapshot = await harness.store.get(harness.task_id)
        assert snapshot is not None
        assert snapshot.status is TaskStatus.RUNNING
        assert snapshot.termination_pending is True
        assert snapshot.finished_at is None

    async def test_resolve_publishes_deferred_terminal_once_confirmed(self) -> None:
        harness = make_harness([finish_response("done")])
        harness.sandbox.stop_error = SandboxError("stop broken")
        harness.sandbox.remove_error = SandboxError("remove broken")
        outcome = await harness.run()
        assert isinstance(outcome, CleanupPending)

        # 清理器重试但环境仍未确认：保持 pending，不发终态。
        still_pending = await harness.runner.resolve_pending_termination()
        assert isinstance(still_pending, CleanupPending)
        assert EventType.TASK_TERMINAL not in [e.type for e in harness.sink.events]

        # 环境恢复可停止：确认后发布延迟终态，终态事件只产生一次。
        harness.sandbox.stop_error = None
        harness.sandbox.remove_error = None
        result = await harness.runner.resolve_pending_termination()
        assert isinstance(result, AgentRunResult)
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.CLEANUP_ERROR
        terminal_events = [e for e in harness.sink.events if e.type is EventType.TASK_TERMINAL]
        assert len(terminal_events) == 1
        snapshot = await harness.store.get(harness.task_id)
        assert snapshot is not None
        assert snapshot.status is TaskStatus.FAILED
        assert snapshot.termination_pending is False

    async def test_cancel_double_failure_defers_then_publishes_original_reason(self) -> None:
        # 取消 + 双失败：不挂起、不伪造 Observation；确认后保留原始 sandbox_error。
        sandbox = FakeSandboxBackend()
        sandbox.program(BlockUntilStop())
        sandbox.stop_error = SandboxError("stop rejected")
        sandbox.remove_error = SandboxError("remove rejected")
        harness = make_harness([bash_response("sleep 100", call_id="c1")], sandbox=sandbox)
        run_task = asyncio.create_task(harness.run())
        while not sandbox.exec_log:
            await asyncio.sleep(0)
        assert await harness.runner.cancel() is True
        outcome = await asyncio.wait_for(run_task, timeout=2)
        assert isinstance(outcome, CleanupPending)
        assert outcome.intended_status is TaskStatus.FAILED
        assert outcome.intended_reason is TerminationReason.SANDBOX_ERROR
        assert observation_events(harness) == []  # 无法确认结果时不伪造 Observation
        assert EventType.TASK_TERMINAL not in [e.type for e in harness.sink.events]

        sandbox.stop_error = None
        sandbox.remove_error = None
        result = await harness.runner.resolve_pending_termination()
        assert isinstance(result, AgentRunResult)
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.SANDBOX_ERROR

    async def test_cancel_rejected_during_cleanup_pending(self) -> None:
        harness = make_harness([finish_response("done")])
        harness.sandbox.stop_error = SandboxError("stop broken")
        harness.sandbox.remove_error = SandboxError("remove broken")
        outcome = await harness.run()
        assert isinstance(outcome, CleanupPending)
        # 执行活动已结束，cleanup_pending 阶段不再接受取消。
        assert await harness.runner.cancel() is False

    async def test_resolve_without_pending_is_an_error(self) -> None:
        harness = make_harness([finish_response("done")])
        result = await harness.run()
        assert isinstance(result, AgentRunResult)
        with pytest.raises(RuntimeError):
            await harness.runner.resolve_pending_termination()
