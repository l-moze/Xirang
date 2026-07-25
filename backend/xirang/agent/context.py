"""LLM 上下文构造器（design D11 / D16 消息构造）。

永久保留 system prompt、原始任务与当前预算状态、最近完整的 tool call/result
事务；不拆对；按上下文 Token 目标整体移除较早事务，后备保留最近 20 轮；
Observation 投影按字符上限截断并显式标记。
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

from xirang.config import XirangConfig
from xirang.contracts.events import Observation


@dataclass(slots=True)
class Transaction:
    """一轮完整事务：assistant 消息与其配对的 tool 结果（或纠偏消息）。"""

    messages: list[dict[str, Any]] = field(default_factory=list)


def _estimate_tokens(messages: Sequence[dict[str, Any]]) -> int:
    # 无可靠 tokenizer 时的保守估计：按字符数 / 4 折算。
    total_chars = sum(
        len(str(m.get("content") or "")) + len(str(m.get("tool_calls") or "")) for m in messages
    )
    return total_chars // 4


class ContextBuilder:
    def __init__(self, config: XirangConfig) -> None:
        self._config = config

    def project_observation(self, observation: Observation) -> str:
        """把 Observation 投影为 tool 消息内容：stdout/stderr 合计限长并标记截断。"""
        limit = self._config.observation_projection_max_chars
        stdout = observation.stdout
        stderr = observation.stderr
        original_len = len(stdout) + len(stderr)
        projected_truncated = original_len > limit
        if projected_truncated:
            stdout = stdout[:limit]
            stderr = stderr[: max(0, limit - len(stdout))]
        truncated = observation.truncated or projected_truncated
        text = (
            f"status: {observation.status.value}\n"
            f"exit_code: {observation.exit_code}\n"
            f"stdout:\n{stdout}\n"
            f"stderr:\n{stderr}"
        )
        if truncated:
            text += f"\n[output truncated; original size {original_len} chars]"
        return text

    def build(
        self,
        system_prompt: str,
        task_text: str,
        budget_summary: str,
        transactions: Sequence[Transaction],
    ) -> list[dict[str, Any]]:
        """构造全量裁剪投影的消息序列：system → user(任务+预算) → 事务序列。"""
        head: list[dict[str, Any]] = [
            {"role": "system", "content": system_prompt},
            {
                "role": "user",
                "content": f"Task:\n{task_text}\n\nBudget: {budget_summary}",
            },
        ]
        kept = list(transactions[-self._config.context_fallback_max_rounds :])
        while len(kept) > 1:
            messages = head + [m for t in kept for m in t.messages]
            if _estimate_tokens(messages) <= self._config.context_token_target:
                break
            kept.pop(0)  # 整体移除最早事务，不拆 tool call/result 对
        return head + [m for t in kept for m in t.messages]
