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
    ProviderProtocolViolation,
    ToolDispatcher,
)
from xirang.tools.schemas import BASH_COMMAND_MAX_CHARS, FINISH_RESULT_MAX_CHARS


def make_dispatcher() -> ToolDispatcher:
    return ToolDispatcher(FakeSandboxBackend())


def parse_calls(calls: list[dict[str, object]], dispatcher: ToolDispatcher | None = None) -> object:
    dispatcher = dispatcher or make_dispatcher()
    return dispatcher.parse({"role": "assistant", "content": None, "tool_calls": calls})


class TestValidCalls:
    def test_valid_bash(self) -> None:
        parsed = parse_calls([tool_call("bash", json.dumps({"command": "ls"}), "id1")])
        assert isinstance(parsed, BashAction)
        # 平台 ID 由平台生成、任务内唯一；供应商 ID 原样保留供协议回填。
        assert parsed.tool_call_id == "tc_1"
        assert parsed.provider_tool_call_id == "id1"
        assert parsed.command == "ls"

    def test_valid_finish(self) -> None:
        parsed = parse_calls([tool_call("finish", json.dumps({"result": "done"}), "id2")])
        assert isinstance(parsed, FinishAction)
        assert parsed.tool_call_id == "tc_1"
        assert parsed.provider_tool_call_id == "id2"
        assert parsed.result == "done"

    def test_platform_ids_unique_across_turns(self) -> None:
        dispatcher = make_dispatcher()
        first = parse_calls([tool_call("bash", json.dumps({"command": "ls"}), "dup")], dispatcher)
        second = parse_calls([tool_call("bash", json.dumps({"command": "pwd"}), "dup")], dispatcher)
        assert isinstance(first, BashAction) and isinstance(second, BashAction)
        # 供应商跨轮重复被原样保留，平台 ID 仍消歧。
        assert first.provider_tool_call_id == second.provider_tool_call_id == "dup"
        assert first.tool_call_id != second.tool_call_id
        assert (first.tool_call_id, second.tool_call_id) == ("tc_1", "tc_2")


class TestProviderProtocol:
    def test_missing_provider_id_is_protocol_violation(self) -> None:
        call = tool_call("bash", json.dumps({"command": "ls"}))
        del call["id"]
        parsed = parse_calls([call])
        assert isinstance(parsed, ProviderProtocolViolation)
        # 平台仍为候选生成唯一 ID；不伪造回填供应商 ID。
        assert parsed.calls[0].tool_call_id == "tc_1"
        assert parsed.calls[0].provider_tool_call_id is None
        assert "missing" in parsed.error.lower() or "empty" in parsed.error.lower()

    def test_empty_provider_id_is_protocol_violation(self) -> None:
        parsed = parse_calls([tool_call("bash", json.dumps({"command": "ls"}), "")])
        assert isinstance(parsed, ProviderProtocolViolation)
        # 空串与缺失/畸形一样属不可用供应商 ID，统一记为 None（不伪造回填 ID）。
        assert parsed.calls[0].provider_tool_call_id is None

    def test_whitespace_provider_id_is_protocol_violation(self) -> None:
        parsed = parse_calls([tool_call("bash", json.dumps({"command": "ls"}), "   ")])
        assert isinstance(parsed, ProviderProtocolViolation)
        assert parsed.calls[0].provider_tool_call_id is None

    def test_malformed_non_string_provider_id_is_protocol_violation(self) -> None:
        call = tool_call("bash", json.dumps({"command": "ls"}))
        call["id"] = 12345  # type: ignore[assignment]
        parsed = parse_calls([call])
        assert isinstance(parsed, ProviderProtocolViolation)
        assert parsed.calls[0].provider_tool_call_id is None

    def test_same_response_duplicate_provider_id_is_protocol_violation(self) -> None:
        parsed = parse_calls(
            [
                tool_call("bash", json.dumps({"command": "ls"}), "same"),
                tool_call("bash", json.dumps({"command": "pwd"}), "same"),
            ]
        )
        assert isinstance(parsed, ProviderProtocolViolation)
        assert "duplicate" in parsed.error.lower()
        assert {c.tool_call_id for c in parsed.calls} == {"tc_1", "tc_2"}


class TestInvalidCalls:
    def test_illegal_json(self) -> None:
        parsed = parse_calls([tool_call("bash", "{not json", "id1")])
        assert isinstance(parsed, InvalidResponse)
        assert parsed.calls[0].tool_call_id == "tc_1"
        assert parsed.calls[0].provider_tool_call_id == "id1"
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
        # 平台 ID 由平台生成、任务内唯一；供应商 ID（合法且互异）原样保留供协议回填。
        assert {c.tool_call_id for c in parsed.calls} == {"tc_1", "tc_2"}
        assert {c.provider_tool_call_id for c in parsed.calls} == {"id1", "id2"}
        assert all("single-action" in c.error for c in parsed.calls)
