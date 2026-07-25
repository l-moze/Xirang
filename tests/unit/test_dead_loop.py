"""死循环指纹与熔断测试（design D12）。"""

from __future__ import annotations

import json

from tests.fixtures.fake_llm import bash_response, text_response
from tests.fixtures.fake_sandbox import ok_observation
from tests.unit.harness import make_harness
from xirang.agent.budget import DeadLoopDetector, action_fingerprint
from xirang.contracts.status import TaskStatus, TerminationReason


class TestFingerprint:
    def test_same_action_same_observation_same_fingerprint(self) -> None:
        obs1 = ok_observation("id1", stdout="out")
        obs2 = ok_observation("id2", stdout="out")  # tool_call_id/耗时不进入指纹
        args_a = '{"command": "ls"}'
        args_b = '{ "command" : "ls" }'  # JSON 规范化后等价
        assert action_fingerprint("bash", args_a, obs1) == action_fingerprint("bash", args_b, obs2)

    def test_different_output_different_fingerprint(self) -> None:
        args = json.dumps({"command": "ls"})
        assert action_fingerprint("bash", args, ok_observation("i", stdout="a")) != (
            action_fingerprint("bash", args, ok_observation("i", stdout="b"))
        )

    def test_different_exit_code_different_fingerprint(self) -> None:
        args = json.dumps({"command": "ls"})
        assert action_fingerprint("bash", args, ok_observation("i", exit_code=0)) != (
            action_fingerprint("bash", args, ok_observation("i", exit_code=1))
        )


class TestDetector:
    def test_triggers_on_threshold(self) -> None:
        detector = DeadLoopDetector(3)
        assert detector.record("f") is False
        assert detector.record("f") is False
        assert detector.record("f") is True

    def test_streak_resets_on_change(self) -> None:
        detector = DeadLoopDetector(3)
        detector.record("a")
        detector.record("a")
        detector.record("b")
        assert detector.record("b") is False
        assert detector.record("b") is True


class TestRunnerDeadLoop:
    async def test_three_identical_rounds_trigger_dead_loop(self) -> None:
        harness = make_harness([bash_response("ls", call_id=f"c{i}") for i in range(3)])
        result = await harness.run()
        assert result.status is TaskStatus.LIMIT_EXCEEDED
        assert result.termination_reason is TerminationReason.DEAD_LOOP
        assert harness.llm.call_count == 3

    async def test_varying_commands_do_not_trigger(self) -> None:
        harness = make_harness(
            [bash_response(f"ls {i}", call_id=f"c{i}") for i in range(4)],
            iteration_budget=4,
        )
        result = await harness.run()
        assert result.termination_reason is TerminationReason.ITERATION_BUDGET

    async def test_no_progress_invalid_responses_trigger(self) -> None:
        # 相同的非法响应也构成无进展轨迹，被熔断而不是无限纠偏。
        harness = make_harness([bash_response("ls", call_id="same_id") for _ in range(3)])
        harness.sandbox.program()  # 默认回显：相同命令 → 相同观察
        result = await harness.run()
        assert result.termination_reason is TerminationReason.DEAD_LOOP

    async def test_text_only_rounds_hit_iteration_budget_not_fake_observation(self) -> None:
        # 模型只说不做时：不伪造 Observation，由迭代预算兜底。
        harness = make_harness(
            [text_response("我已经完成了") for _ in range(3)], iteration_budget=3
        )
        result = await harness.run()
        assert result.termination_reason is TerminationReason.ITERATION_BUDGET
        observation_events = [e for e in harness.sink.events if e.type.value == "tool.observation"]
        assert observation_events == []
