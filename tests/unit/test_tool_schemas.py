"""严格工具 Schema 测试（design D5/D6）。"""

from __future__ import annotations

from typing import Any

import pytest

from xirang.tools.schemas import (
    BASH_COMMAND_MAX_CHARS,
    BASH_TOOL_SCHEMA,
    FINISH_RESULT_MAX_CHARS,
    FINISH_TOOL_SCHEMA,
    TOOL_SCHEMAS,
)


@pytest.mark.parametrize("schema", TOOL_SCHEMAS, ids=["bash", "finish"])
class TestStrictSchema:
    def test_strict_true(self, schema: dict[str, Any]) -> None:
        assert schema["function"]["strict"] is True

    def test_additional_properties_false(self, schema: dict[str, Any]) -> None:
        assert schema["function"]["parameters"]["additionalProperties"] is False

    def test_all_properties_required(self, schema: dict[str, Any]) -> None:
        params = schema["function"]["parameters"]
        assert set(params["required"]) == set(params["properties"].keys())
        assert params["required"], "工具至少有一个参数"


class TestToolShapes:
    def test_only_bash_and_finish(self) -> None:
        assert [s["function"]["name"] for s in TOOL_SCHEMAS] == ["bash", "finish"]

    def test_bash_single_command_param(self) -> None:
        props = BASH_TOOL_SCHEMA["function"]["parameters"]["properties"]
        assert set(props.keys()) == {"command"}
        assert props["command"]["type"] == "string"

    def test_finish_single_result_param(self) -> None:
        props = FINISH_TOOL_SCHEMA["function"]["parameters"]["properties"]
        assert set(props.keys()) == {"result"}
        assert props["result"]["type"] == "string"

    def test_limits_match_d6(self) -> None:
        assert BASH_COMMAND_MAX_CHARS == 16_000
        assert FINISH_RESULT_MAX_CHARS == 8_000
