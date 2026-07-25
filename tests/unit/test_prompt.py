"""system prompt 冻结测试（design D16，M1 冻结正文与版本）。"""

from __future__ import annotations

from xirang.agent.prompt import SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION


class TestSystemPrompt:
    def test_version_is_frozen(self) -> None:
        assert SYSTEM_PROMPT_VERSION == "1.0.0"

    def test_prompt_mentions_both_tools_and_constraints(self) -> None:
        assert "bash" in SYSTEM_PROMPT
        assert "finish" in SYSTEM_PROMPT
        assert "/workspace" in SYSTEM_PROMPT
        assert "one tool call" in SYSTEM_PROMPT
