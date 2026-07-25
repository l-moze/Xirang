"""任务级预算与死循环熔断（design D12）。

迭代预算、Token 软上限（调用完成后累计达到或超过即阻止下一次调用）、
全局时间预算与清理预留，以及行动/观察指纹的连续重复检测。
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Callable

from xirang.config import XirangConfig
from xirang.contracts.events import Observation, Usage
from xirang.contracts.status import TerminationReason


class BudgetTracker:
    """跟踪单任务的迭代、Token 与墙钟消耗，并给出调用前预算判定。"""

    def __init__(self, config: XirangConfig, clock: Callable[[], float]) -> None:
        self._config = config
        self._clock = clock
        self._start = clock()
        self.iterations = 0
        self.prompt_tokens = 0
        self.completion_tokens = 0

    @property
    def total_tokens(self) -> int:
        return self.prompt_tokens + self.completion_tokens

    def elapsed_ms(self) -> int:
        return int((self._clock() - self._start) * 1000)

    def _active_deadline_passed(self) -> bool:
        active_budget = (
            self._config.global_time_budget_seconds - self._config.cleanup_reserve_seconds
        )
        return (self._clock() - self._start) >= active_budget

    def check_before_llm_call(self) -> TerminationReason | None:
        """下一次 LLM 调用前的预算判定；返回 None 表示允许调用。"""
        if self.iterations >= self._config.iteration_budget:
            return TerminationReason.ITERATION_BUDGET
        if self.total_tokens >= self._config.token_soft_limit:
            return TerminationReason.TOKEN_BUDGET
        if self._active_deadline_passed():
            return TerminationReason.TIME_BUDGET
        return None

    def check_before_tool_call(self) -> TerminationReason | None:
        """工具执行前的判定：到达活动截止时间即不再发起新的工具调用。"""
        if self._active_deadline_passed():
            return TerminationReason.TIME_BUDGET
        return None

    def record_llm_usage(self, prompt_tokens: int, completion_tokens: int) -> None:
        """每次 LLM 响应计一次迭代，并立即累计服务端返回的 usage。"""
        self.iterations += 1
        self.prompt_tokens += prompt_tokens
        self.completion_tokens += completion_tokens

    def usage(self) -> Usage:
        return Usage(
            iterations=self.iterations,
            prompt_tokens=self.prompt_tokens,
            completion_tokens=self.completion_tokens,
            elapsed_ms=self.elapsed_ms(),
        )

    def remaining_summary(self) -> str:
        """供上下文构造器使用的剩余预算描述。"""
        remaining_s = max(
            0,
            self._config.global_time_budget_seconds - int(self._clock() - self._start),
        )
        return (
            f"iterations: {self.iterations}/{self._config.iteration_budget}, "
            f"tokens: {self.total_tokens}/{self._config.token_soft_limit}, "
            f"remaining time: {remaining_s}s"
        )


def action_fingerprint(tool: str, raw_arguments: str, observation: Observation | None) -> str:
    """死循环指纹：规范化工具名 + 规范化 JSON 参数 + Observation 状态、
    退出码与去易变字段的输出摘要；时间戳、耗时、事件 ID 不进入指纹。"""
    try:
        normalized_args = json.dumps(
            json.loads(raw_arguments), sort_keys=True, separators=(",", ":"), ensure_ascii=False
        )
    except (ValueError, TypeError):
        normalized_args = raw_arguments
    parts = [tool.strip().lower(), normalized_args]
    if observation is not None:
        output_digest = hashlib.sha256(
            (observation.stdout + "\x00" + observation.stderr).encode("utf-8")
        ).hexdigest()
        parts += [observation.status.value, str(observation.exit_code), output_digest]
    return hashlib.sha256("\x1f".join(parts).encode("utf-8")).hexdigest()


class DeadLoopDetector:
    """连续 N 轮相同指纹即熔断（默认阈值 3，D12）。"""

    def __init__(self, threshold: int) -> None:
        self._threshold = threshold
        self._last: str | None = None
        self._streak = 0

    def record(self, fingerprint: str) -> bool:
        """记录一轮指纹；返回 True 表示已达连续重复阈值。"""
        if fingerprint == self._last:
            self._streak += 1
        else:
            self._last = fingerprint
            self._streak = 1
        return self._streak >= self._threshold
