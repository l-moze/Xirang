"""ToolDispatcher 解析与校验测试（design D6）。"""

from __future__ import annotations

import json

from tests.fixtures.fake_llm import tool_call
from tests.fixtures.fake_sandbox import FakeSandboxBackend
from xirang.tools.dispatcher import (
    BashAction,
    FinishAction,
    InvalidResponse,
    NoToolCall,
    ToolDispatcher,
)
from xirang.tools.schemas import BASH_COMMAND_MAX_CHARS, FINISH_RESULT_MAX_CHARS


def make_dispatcher() -> ToolDispatcher:
    return ToolDispatcher(FakeSandboxBackend())


def parse_calls(calls: list[dict[str, object]]) -> object:
    return make_dispatcher().parse({"role": "assistant", "content": None, "tool_calls": calls})


class TestValidCalls:
    def test_valid_bash(self) -> None:
        parsed = parse_calls([tool_call("bash", json.dumps({"command": "ls"}), "id1")])
        assert isinstance(parsed, BashAction)
        assert parsed.tool_call_id == "id1"
        assert parsed.command == "ls"

    def test_valid_finish(self) -> None:
        parsed = parse_calls([tool_call("finish", json.dumps({"result": "done"}), "id2")])
        assert isinstance(parsed, FinishAction)
        assert parsed.result == "done"


class TestInvalidCalls:
    def test_illegal_json(self) -> None:
        parsed = parse_calls([tool_call("bash", "{not json", "id1")])
        assert isinstance(parsed, InvalidResponse)
        assert parsed.calls[0].tool_call_id == "id1"
        assert "JSON" in parsed.calls[0].error

    def test_unknown_tool(self) -> None:
        parsed = parse_calls([tool_call("rm_rf", "{}", "id1")])
        assert isinstance(parsed, InvalidResponse)
        assert "unknown tool" in parsed.calls[0].error

    def test_non_object_arguments(self) -> None:
        parsed = parse_calls([tool_call("bash", '"ls"', "id1")])
        assert isinstance(parsed, InvalidResponse)

    def test_extra_keys_rejected(self) -> None:
        parsed = parse_calls([tool_call("bash", json.dumps({"command": "ls", "cwd": "/"}), "id1")])
        assert isinstance(parsed, InvalidResponse)

    def test_missing_key_rejected(self) -> None:
        parsed = parse_calls([tool_call("bash", "{}", "id1")])
        assert isinstance(parsed, InvalidResponse)

    def test_non_string_value_rejected(self) -> None:
        parsed = parse_calls([tool_call("finish", json.dumps({"result": 1}), "id1")])
        assert isinstance(parsed, InvalidResponse)

    def test_bash_over_length(self) -> None:
        long = "x" * (BASH_COMMAND_MAX_CHARS + 1)
        parsed = parse_calls([tool_call("bash", json.dumps({"command": long}), "id1")])
        assert isinstance(parsed, InvalidResponse)
        assert "maximum" in parsed.calls[0].error

    def test_finish_over_length(self) -> None:
        long = "x" * (FINISH_RESULT_MAX_CHARS + 1)
        parsed = parse_calls([tool_call("finish", json.dumps({"result": long}), "id1")])
        assert isinstance(parsed, InvalidResponse)


class TestCardinality:
    def test_zero_tool_calls(self) -> None:
        parsed = make_dispatcher().parse({"role": "assistant", "content": "I did it"})
        assert isinstance(parsed, NoToolCall)
        assert parsed.content == "I did it"

    def test_multiple_tool_calls_none_executed(self) -> None:
        parsed = parse_calls(
            [
                tool_call("bash", json.dumps({"command": "ls"}), "id1"),
                tool_call("finish", json.dumps({"result": "done"}), "id2"),
            ]
        )
        assert isinstance(parsed, InvalidResponse)
        assert len(parsed.calls) == 2
        assert {c.tool_call_id for c in parsed.calls} == {"id1", "id2"}
        assert all("single-action" in c.error for c in parsed.calls)

    def test_missing_call_id_gets_placeholder(self) -> None:
        call = tool_call("bash", json.dumps({"command": "ls"}))
        del call["id"]
        parsed = parse_calls([call])
        assert isinstance(parsed, BashAction)
        assert parsed.tool_call_id == "missing_id_0"
