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
from xirang.agent.loop import AgentRunner, AgentRunResult, CleanupPending
from xirang.agent.state import TaskState
from xirang.contracts.events import AgentActionPayload, EventType, ToolObservationPayload
from xirang.contracts.exceptions import (
    LLMError,
    ProviderProtocolError,
    SandboxError,
    ToolProtocolRejection,
    WorkspaceError,
)
from xirang.contracts.ports import LLMResult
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
        # 执行使用平台 ID（tc_1），不使用供应商原始 ID。
        assert harness.sandbox.exec_log == [(harness.sandbox_id, "tc_1", "echo hi")]
        assert harness.sandbox.stopped  # 终态公开前环境已停止

    async def test_event_trace_and_pairing(self) -> None:
        harness = make_harness([bash_response("echo hi", call_id="c1"), finish_response("done")])
        await harness.run()
        types = [e.type for e in harness.sink.events]
        # finish 现在产生 finish_accepted Observation：事件类型集合不变，
        # 但 finish 不再是无 Observation 的例外。
        assert types == [
            EventType.TASK_STARTED,
            EventType.BUDGET_UPDATED,
            EventType.AGENT_ACTION,
            EventType.TOOL_OBSERVATION,
            EventType.BUDGET_UPDATED,
            EventType.AGENT_ACTION,
            EventType.TOOL_OBSERVATION,
            EventType.TASK_TERMINAL,
        ]
        ids = [e.event_id for e in harness.sink.events]
        assert ids == sorted(ids) and len(set(ids)) == len(ids)
        # 每个非空平台 tool_call_id 恰好一个同 ID Observation（bash + finish）；
        # 按平台 ID 显式配对，不依赖相邻 event_id。
        obs = observation_events(harness)
        assert [o.tool_call_id for o in obs] == ["tc_1", "tc_2"]
        actions = [
            e.payload
            for e in harness.sink.events
            if e.type is EventType.AGENT_ACTION and isinstance(e.payload, AgentActionPayload)
        ]
        assert [a.tool_call_id for a in actions] == ["tc_1", "tc_2"]
        assert [a.provider_tool_call_id for a in actions] == ["c1", "call_finish"]
        # 每个 Action 平台 ID 恰有一个同 ID Observation：配对率 100%。
        assert {o.tool_call_id for o in obs} == {a.tool_call_id for a in actions}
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
        # 错误 Observation 以平台 ID 配对；随后 finish 产生 finish_accepted Observation。
        assert [o.tool_call_id for o in obs] == ["tc_1", "tc_2"]
        assert obs[0].status is ObservationStatus.ERROR
        assert obs[1].status is ObservationStatus.OK  # finish_accepted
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
        obs = observation_events(harness)
        # 未知工具的错误 Observation + finish 的 finish_accepted Observation。
        assert obs[0].status is ObservationStatus.ERROR
        assert [o.tool_call_id for o in obs] == ["tc_1", "tc_2"]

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
        # 两个非法候选各获平台 ID 与错误 Observation；供应商 ID（m1/m2）合法互异，
        # 原样保留供协议回填。第三个 Observation 是 finish 的 finish_accepted。
        assert [o.tool_call_id for o in observation_events(harness)] == ["tc_1", "tc_2", "tc_3"]

    async def test_no_tool_call_appends_corrective_message(self) -> None:
        harness = make_harness([text_response("thinking..."), finish_response("ok")])
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
        second_call = harness.llm.calls[1]
        assert any(
            m.get("role") == "user" and "no tool call" in str(m.get("content")) for m in second_call
        )
        # �accepted 无 tool call 的纠偏事件不生成 Observation；唯一 Observation 来自
        # finish 的 finish_accepted。
        obs = observation_events(harness)
        assert [o.content for o in obs] == ["finish_accepted"]


def _raw_tool_call(name: str, arguments: str, call_id: object | None) -> dict[str, object]:
    call: dict[str, object] = {
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }
    if call_id is not None:
        call["id"] = call_id
    return call


def action_events(harness: Harness) -> list[AgentActionPayload]:
    return [
        e.payload
        for e in harness.sink.events
        if e.type is EventType.AGENT_ACTION and isinstance(e.payload, AgentActionPayload)
    ]


class TestGate0Trace:
    """M6 P-GATE0-1：平台/供应商双 ID、finish_accepted、供应商协议错误收口。"""

    async def test_finish_produces_finish_accepted_observation(self) -> None:
        harness = make_harness([finish_response("done", call_id="fin")])
        await harness.run()
        obs = observation_events(harness)
        # 未配置 verifier 时 finish 生成同 ID 的 finish_accepted Observation。
        assert len(obs) == 1
        assert obs[0].status is ObservationStatus.OK
        actions = action_events(harness)
        assert [a.tool for a in actions] == ["finish"]
        # 该 finish Observation 的平台 ID 与 finish Action 的平台 ID 相同。
        assert obs[0].tool_call_id == actions[0].tool_call_id
        assert actions[0].provider_tool_call_id == "fin"

    async def test_finish_cancel_race_still_closes_action_observation_pair(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        entered_finalize = asyncio.Event()
        release_finalize = asyncio.Event()
        original_begin_finalize = TaskState.begin_finalize

        async def gated_begin_finalize(state: TaskState) -> bool:
            entered_finalize.set()
            await release_finalize.wait()
            return await original_begin_finalize(state)

        monkeypatch.setattr(TaskState, "begin_finalize", gated_begin_finalize)
        harness = make_harness([finish_response("done", call_id="fin")])
        run_task = asyncio.create_task(harness.run())
        await entered_finalize.wait()

        assert await harness.runner.cancel() is True
        release_finalize.set()
        result = await run_task

        assert result.status is TaskStatus.CANCELLED
        actions = action_events(harness)
        obs = observation_events(harness)
        assert [a.tool_call_id for a in actions] == ["tc_1"]
        assert [o.tool_call_id for o in obs] == ["tc_1"]
        assert obs[0].status is ObservationStatus.CANCELLED

    async def test_time_budget_rejects_bash_with_paired_observation(self) -> None:
        harness = make_harness(
            [bash_response("echo too-late", call_id="late")],
            global_time_budget_seconds=10,
            cleanup_reserve_seconds=1,
        )
        original_complete = harness.llm.complete

        async def complete_and_expire(*args: object, **kwargs: object) -> LLMResult:
            result = await original_complete(*args, **kwargs)  # type: ignore[arg-type]
            harness.clock.advance(9)
            return result

        harness.llm.complete = complete_and_expire  # type: ignore[method-assign]
        result = await harness.run()

        assert result.status is TaskStatus.LIMIT_EXCEEDED
        assert result.termination_reason is TerminationReason.TIME_BUDGET
        assert harness.sandbox.exec_log == []
        actions = action_events(harness)
        obs = observation_events(harness)
        assert [a.tool_call_id for a in actions] == ["tc_1"]
        assert [o.tool_call_id for o in obs] == ["tc_1"]
        assert obs[0].status is ObservationStatus.ERROR
        assert "time_budget" in obs[0].content

    async def test_cancel_after_bash_action_does_not_start_tool(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        action_emitted = asyncio.Event()
        release_action = asyncio.Event()
        harness = make_harness([bash_response("echo must-not-run", call_id="cancel-race")])
        original_emit_action = harness.runner._emit_action

        async def gated_emit_action(
            tool: str,
            raw_arguments: str,
            tool_call_id: str | None,
            provider_tool_call_id: str | None,
        ) -> None:
            await original_emit_action(tool, raw_arguments, tool_call_id, provider_tool_call_id)
            if tool == "bash":
                action_emitted.set()
                await release_action.wait()

        monkeypatch.setattr(harness.runner, "_emit_action", gated_emit_action)
        run_task = asyncio.create_task(harness.run())
        await action_emitted.wait()

        assert await harness.runner.cancel() is True
        release_action.set()
        result = await run_task

        assert result.status is TaskStatus.CANCELLED
        assert result.termination_reason is TerminationReason.CANCELLED_BY_USER
        assert harness.sandbox.exec_log == []
        actions = action_events(harness)
        obs = observation_events(harness)
        assert [a.tool_call_id for a in actions] == ["tc_1"]
        assert [o.tool_call_id for o in obs] == ["tc_1"]
        assert obs[0].status is ObservationStatus.CANCELLED
        event_types = [event.type for event in harness.sink.events]
        assert (
            event_types.index(EventType.AGENT_ACTION)
            < event_types.index(EventType.TASK_CANCELLING)
            < event_types.index(EventType.TOOL_OBSERVATION)
        )

    async def test_no_tool_call_has_null_ids_and_no_observation(self) -> None:
        harness = make_harness([text_response("thinking..."), finish_response("ok")])
        await harness.run()
        actions = action_events(harness)
        none_action = next(a for a in actions if a.tool == "none")
        # 无工具调用的纠偏事件两个 ID 均为 null，不生成伪 Observation。
        assert none_action.tool_call_id is None
        assert none_action.provider_tool_call_id is None

    async def test_pairing_rate_100_percent_by_platform_id(self) -> None:
        harness = make_harness(
            [
                bash_response("echo a", call_id="p1"),
                bash_response("echo b", call_id="p2"),
                finish_response("done", call_id="pf"),
            ]
        )
        await harness.run()
        actions = [a for a in action_events(harness) if a.tool_call_id is not None]
        obs = observation_events(harness)
        action_ids = [a.tool_call_id for a in actions]
        obs_ids = [o.tool_call_id for o in obs]
        # 每个非空平台 ID 恰有一个同 ID Observation：无重复、无缺失。
        assert len(action_ids) == len(set(action_ids))
        assert sorted(action_ids) == sorted(obs_ids)
        # 平台 ID 任务内唯一且顺序生成。
        assert action_ids == ["tc_1", "tc_2", "tc_3"]

    async def test_missing_provider_id_closes_provider_protocol_error(self) -> None:
        harness = make_harness(
            [llm_response([_raw_tool_call("bash", json.dumps({"command": "ls"}), None)])]
        )
        result = await harness.run()
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.PROVIDER_PROTOCOL_ERROR
        # 记录 Action 与错误 Observation，但不执行工具、不伪造供应商 ID。
        assert harness.sandbox.exec_log == []
        actions = action_events(harness)
        assert actions and actions[0].tool_call_id == "tc_1"
        assert actions[0].provider_tool_call_id is None
        obs = observation_events(harness)
        assert [o.tool_call_id for o in obs] == ["tc_1"]
        assert obs[0].status is ObservationStatus.ERROR
        # 收口后不再调用 LLM。
        assert harness.llm.call_count == 1

    async def test_empty_provider_id_closes_provider_protocol_error(self) -> None:
        harness = make_harness(
            [llm_response([_raw_tool_call("bash", json.dumps({"command": "ls"}), "")])]
        )
        result = await harness.run()
        assert result.termination_reason is TerminationReason.PROVIDER_PROTOCOL_ERROR
        assert harness.sandbox.exec_log == []

    async def test_malformed_provider_id_closes_provider_protocol_error(self) -> None:
        harness = make_harness(
            [llm_response([_raw_tool_call("bash", json.dumps({"command": "ls"}), 123)])]
        )
        result = await harness.run()
        assert result.termination_reason is TerminationReason.PROVIDER_PROTOCOL_ERROR
        actions = action_events(harness)
        assert actions[0].provider_tool_call_id is None

    async def test_same_response_duplicate_provider_id_closes_error(self) -> None:
        harness = make_harness(
            [
                llm_response(
                    [
                        _raw_tool_call("bash", json.dumps({"command": "ls"}), "dup"),
                        _raw_tool_call("bash", json.dumps({"command": "pwd"}), "dup"),
                    ]
                )
            ]
        )
        result = await harness.run()
        assert result.termination_reason is TerminationReason.PROVIDER_PROTOCOL_ERROR
        assert harness.sandbox.exec_log == []
        # 每个候选仍获得唯一平台 ID 与同 ID 错误 Observation。
        obs = observation_events(harness)
        assert {o.tool_call_id for o in obs} == {"tc_1", "tc_2"}
        assert all(o.status is ObservationStatus.ERROR for o in obs)

    async def test_cross_turn_duplicate_provider_id_allowed(self) -> None:
        # 跨轮重复的供应商 ID 允许原样保留，平台 ID 仍消歧。
        harness = make_harness(
            [
                bash_response("echo a", call_id="dup"),
                bash_response("echo b", call_id="dup"),
                finish_response("done"),
            ]
        )
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
        actions = [a for a in action_events(harness) if a.tool == "bash"]
        assert [a.provider_tool_call_id for a in actions] == ["dup", "dup"]
        assert [a.tool_call_id for a in actions] == ["tc_1", "tc_2"]

    async def test_run_metadata_on_snapshot(self) -> None:
        harness = make_harness([finish_response("done")])
        await harness.run()
        snapshot = await harness.store.get(harness.task_id)
        assert snapshot is not None and snapshot.run_metadata is not None
        meta = snapshot.run_metadata
        # 版本化轨迹字段齐全，且不含 base URL / Header / 凭据。
        assert meta.harness_version
        assert meta.system_prompt_version
        assert meta.tool_schema_version
        assert not hasattr(meta, "base_url")
        assert not hasattr(meta, "api_key")

    async def test_active_provider_profile_recorded_on_snapshot(self) -> None:
        # M7 P-PROVIDER：活动 profile 进入 run_metadata.provider_profile_id，
        # 准入状态与证据版本进入同一快照的 provider_profile 投影。
        harness = make_harness(
            [finish_response("done")],
            llm_provider_profile_id="bailian",
            llm_model="qwen3.7-flash",
        )
        await harness.run()
        snapshot = await harness.store.get(harness.task_id)
        assert snapshot is not None and snapshot.run_metadata is not None
        assert snapshot.run_metadata.provider_profile_id == "bailian"
        assert snapshot.run_metadata.model == "qwen3.7-flash"
        profile = snapshot.provider_profile
        assert profile is not None
        assert profile.profile_id == snapshot.run_metadata.provider_profile_id
        assert profile.model == "qwen3.7-flash"
        assert profile.admission == "verified_baseline"
        assert profile.evidence_date == "2026-07-26"
        assert profile.verified_scenarios

    async def test_unknown_model_recorded_as_experimental(self) -> None:
        harness = make_harness([finish_response("done")], llm_model="mystery-model")
        await harness.run()
        snapshot = await harness.store.get(harness.task_id)
        assert snapshot is not None and snapshot.provider_profile is not None
        assert snapshot.provider_profile.admission == "experimental"
        assert snapshot.provider_profile.verified_scenarios == ()
        assert snapshot.provider_profile.evidence_date is None


class TestToolProtocolCorrection:
    """M7.5：供应商侧工具协议拒绝进入有界纠偏，而不是直接终止任务。"""

    @staticmethod
    def _rejection(generation: str = '<function=bash {"command": "ls"}>') -> ToolProtocolRejection:
        return ToolProtocolRejection(
            "tool_protocol: Error code: 400 - tool_use_failed",
            provider_code="tool_use_failed",
            provider_message="Tool call validation failed",
            failed_generation=generation,
        )

    async def test_rejection_then_success(self) -> None:
        harness = make_harness([self._rejection(), finish_response("done")])
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
        assert harness.llm.call_count == 2

    async def test_corrective_message_carries_provider_reason(self) -> None:
        harness = make_harness([self._rejection(), finish_response("done")])
        await harness.run()
        corrective = [m for m in harness.llm.calls[-1] if m["role"] == "user"][-1]
        content = str(corrective["content"])
        assert "tool_use_failed" in content
        assert "<function=bash" in content
        # 不伪造 assistant 消息：被拒绝的那一轮没有任何 assistant 内容进入上下文。
        assert all(m["role"] != "assistant" for m in harness.llm.calls[-1])

    async def test_corrective_detail_is_bounded(self) -> None:
        harness = make_harness(
            [self._rejection("y" * 50_000), finish_response("done")],
            observation_projection_max_chars=200,
        )
        await harness.run()
        corrective = [m for m in harness.llm.calls[-1] if m["role"] == "user"][-1]
        assert str(corrective["content"]).count("y") <= 200

    async def test_correction_event_has_null_ids_and_no_observation(self) -> None:
        harness = make_harness([self._rejection(), finish_response("done")])
        await harness.run()
        rejected = [a for a in action_events(harness) if a.tool == "none"]
        assert len(rejected) == 1
        assert rejected[0].tool_call_id is None
        assert rejected[0].provider_tool_call_id is None
        # 该轮没有 tool call：唯一 Observation 来自 finish。
        assert [o.content for o in observation_events(harness)] == ["finish_accepted"]

    async def test_cap_exhausted_keeps_llm_error_closure(self) -> None:
        harness = make_harness(
            [self._rejection(), self._rejection(), self._rejection()],
            tool_protocol_max_corrections=2,
        )
        result = await harness.run()
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.LLM_ERROR
        assert harness.llm.call_count == 3  # 首次 + 2 次纠偏

    async def test_zero_cap_preserves_pre_m7_5_behaviour(self) -> None:
        harness = make_harness([self._rejection()], tool_protocol_max_corrections=0)
        result = await harness.run()
        assert result.termination_reason is TerminationReason.LLM_ERROR
        assert harness.llm.call_count == 1

    async def test_cancel_wins_over_correction(self) -> None:
        # 取消与供应商拒绝同时到达：取消优先，不再发起纠偏调用。
        rejection = self._rejection()

        class _RejectAfterCancel:
            def __init__(self) -> None:
                self.runner: AgentRunner | None = None
                self.call_count = 0

            async def complete(self, messages: object, tools: object) -> LLMResult:
                self.call_count += 1
                assert self.runner is not None
                await self.runner.cancel()
                raise rejection

        adapter = _RejectAfterCancel()
        harness = make_harness([], llm=adapter)  # type: ignore[arg-type]
        adapter.runner = harness.runner
        result = await harness.run()
        assert result.status is TaskStatus.CANCELLED
        assert result.termination_reason is TerminationReason.CANCELLED_BY_USER
        assert adapter.call_count == 1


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
        # cancelled Observation 以平台 ID 配对，不使用供应商原始 ID。
        assert [o.tool_call_id for o in obs] == ["tc_1"]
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
        assert [o.tool_call_id for o in obs] == ["tc_1"]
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
