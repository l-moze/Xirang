"""上下文构造器测试（design D11 / D16 消息构造）。"""

from __future__ import annotations

from dataclasses import replace

from tests.fixtures.fake_sandbox import ok_observation
from xirang.agent.context import ContextBuilder, Transaction
from xirang.config import XirangConfig


def make_transaction(index: int, content_size: int = 10) -> Transaction:
    call_id = f"call_{index}"
    return Transaction(
        messages=[
            {
                "role": "assistant",
                "content": None,
                "tool_calls": [
                    {
                        "id": call_id,
                        "type": "function",
                        "function": {"name": "bash", "arguments": f'{{"command": "cmd {index}"}}'},
                    }
                ],
            },
            {"role": "tool", "tool_call_id": call_id, "content": "x" * content_size},
        ]
    )


class TestBuild:
    def test_permanent_head_and_order(self) -> None:
        builder = ContextBuilder(XirangConfig())
        messages = builder.build("SYSTEM", "my task", "budget line", [make_transaction(1)])
        assert messages[0] == {"role": "system", "content": "SYSTEM"}
        assert messages[1]["role"] == "user"
        assert "my task" in messages[1]["content"]
        assert "budget line" in messages[1]["content"]
        assert messages[2]["role"] == "assistant"
        assert messages[3]["role"] == "tool"

    def test_pairs_never_split_when_trimming(self) -> None:
        config = replace(XirangConfig(), context_token_target=1)
        builder = ContextBuilder(config)
        transactions = [make_transaction(i, content_size=2000) for i in range(5)]
        messages = builder.build("S", "task", "b", transactions)
        # 超预算时整体移除较早事务，但至少保留最近一轮完整事务。
        tool_ids = [m["tool_call_id"] for m in messages if m.get("role") == "tool"]
        assert tool_ids == ["call_4"]
        assistant_calls = [
            c["id"]
            for m in messages
            if m.get("role") == "assistant"
            for c in m.get("tool_calls", [])
        ]
        assert assistant_calls == ["call_4"]

    def test_trim_drops_oldest_first(self) -> None:
        # 每轮约 2000 字符 ≈ 500 token；目标 1200 token 应保留最近两轮左右。
        config = replace(XirangConfig(), context_token_target=1200)
        builder = ContextBuilder(config)
        transactions = [make_transaction(i, content_size=2000) for i in range(5)]
        messages = builder.build("S", "task", "b", transactions)
        tool_ids = [m["tool_call_id"] for m in messages if m.get("role") == "tool"]
        assert tool_ids[-1] == "call_4"
        assert "call_0" not in tool_ids

    def test_fallback_keeps_last_20_rounds(self) -> None:
        builder = ContextBuilder(XirangConfig())
        transactions = [make_transaction(i) for i in range(30)]
        messages = builder.build("S", "task", "b", transactions)
        tool_ids = [m["tool_call_id"] for m in messages if m.get("role") == "tool"]
        assert len(tool_ids) == 20
        assert tool_ids[0] == "call_10"
        assert tool_ids[-1] == "call_29"


class TestObservationProjection:
    def test_projection_truncates_and_marks(self) -> None:
        config = XirangConfig()
        builder = ContextBuilder(config)
        big = "x" * (config.observation_projection_max_chars + 500)
        projected = builder.project_observation(ok_observation("id", stdout=big))
        assert "output truncated" in projected
        assert len(projected) < len(big) + 200

    def test_projection_preserves_small_output(self) -> None:
        builder = ContextBuilder(XirangConfig())
        projected = builder.project_observation(
            ok_observation("id", stdout="hello", stderr="warn", exit_code=0)
        )
        assert "hello" in projected
        assert "warn" in projected
        assert "exit_code: 0" in projected
        assert "truncated" not in projected

    def test_projection_marks_upstream_truncation(self) -> None:
        builder = ContextBuilder(XirangConfig())
        projected = builder.project_observation(
            ok_observation("id", stdout="short", truncated=True)
        )
        assert "output truncated" in projected
