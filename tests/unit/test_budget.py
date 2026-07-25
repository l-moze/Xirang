"""预算跟踪与终止路径测试（design D12）。"""

from __future__ import annotations

from tests.fixtures.fake_llm import bash_response, finish_response
from tests.unit.harness import FakeClock, make_harness
from xirang.agent.budget import BudgetTracker
from xirang.config import XirangConfig
from xirang.contracts.status import TaskStatus, TerminationReason


class TestBudgetTracker:
    def make(self, **overrides: int) -> tuple[BudgetTracker, FakeClock]:
        from dataclasses import replace

        clock = FakeClock()
        config = replace(XirangConfig(), **overrides)  # type: ignore[arg-type]
        return BudgetTracker(config, clock), clock

    def test_iteration_budget(self) -> None:
        tracker, _ = self.make(iteration_budget=2)
        tracker.record_llm_usage(1, 1)
        assert tracker.check_before_llm_call() is None
        tracker.record_llm_usage(1, 1)
        assert tracker.check_before_llm_call() is TerminationReason.ITERATION_BUDGET

    def test_token_soft_limit_blocks_next_call(self) -> None:
        tracker, _ = self.make(token_soft_limit=100)
        tracker.record_llm_usage(60, 39)
        assert tracker.check_before_llm_call() is None
        tracker.record_llm_usage(1, 0)  # 累计恰好达到 100
        assert tracker.check_before_llm_call() is TerminationReason.TOKEN_BUDGET

    def test_time_budget_respects_cleanup_reserve(self) -> None:
        tracker, clock = self.make(global_time_budget_seconds=100, cleanup_reserve_seconds=30)
        clock.advance(69)
        assert tracker.check_before_llm_call() is None
        assert tracker.check_before_tool_call() is None
        clock.advance(1)  # 到达活动截止时间（100 - 30）
        assert tracker.check_before_llm_call() is TerminationReason.TIME_BUDGET
        assert tracker.check_before_tool_call() is TerminationReason.TIME_BUDGET

    def test_usage_accumulates(self) -> None:
        tracker, clock = self.make()
        tracker.record_llm_usage(10, 5)
        clock.advance(2)
        usage = tracker.usage()
        assert usage.iterations == 1
        assert usage.prompt_tokens == 10
        assert usage.completion_tokens == 5
        assert usage.elapsed_ms == 2000


class TestRunnerBudgetPaths:
    async def test_token_budget_stops_further_llm_calls(self) -> None:
        # 第一次调用即耗尽 Token；之后不得再发起 LLM 调用。
        harness = make_harness(
            [bash_response("ls", prompt_tokens=150, completion_tokens=60)],
            token_soft_limit=200,
        )
        result = await harness.run()
        assert result.status is TaskStatus.LIMIT_EXCEEDED
        assert result.termination_reason is TerminationReason.TOKEN_BUDGET
        assert harness.llm.call_count == 1

    async def test_iteration_budget_terminates(self) -> None:
        harness = make_harness(
            [bash_response("ls", call_id=f"c{i}") for i in range(3)],
            iteration_budget=3,
            dead_loop_threshold=99,
        )
        result = await harness.run()
        assert result.status is TaskStatus.LIMIT_EXCEEDED
        assert result.termination_reason is TerminationReason.ITERATION_BUDGET
        assert harness.llm.call_count == 3

    async def test_time_budget_before_llm_call(self) -> None:
        # 活动预算为 0（全局预算全部留给清理）：第一轮就应按 time_budget 终止。
        harness = make_harness(
            [bash_response("ls")], global_time_budget_seconds=30, cleanup_reserve_seconds=30
        )
        result = await harness.run()
        assert result.status is TaskStatus.LIMIT_EXCEEDED
        assert result.termination_reason is TerminationReason.TIME_BUDGET
        assert harness.llm.call_count == 0

    async def test_budget_not_exceeded_allows_finish(self) -> None:
        harness = make_harness([finish_response("done")])
        result = await harness.run()
        assert result.status is TaskStatus.SUCCEEDED
