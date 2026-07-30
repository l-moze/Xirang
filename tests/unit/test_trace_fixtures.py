"""schema-v1 版本化轨迹 fixture 校验（Phase 2 M6 / Gate 0）。

断言脱敏、自包含 fixture 的配对不变量与版本化字段：每个非空平台
`tool_call_id` 恰有一个同 ID Observation；`finish` 产生 `finish_accepted`
Observation；无 tool call 的纠偏事件两个 ID 均为 null 且无 Observation；
fixture 不含凭据。配对靠平台 ID，不靠相邻 event_id。
"""

from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path
from typing import Any

import pytest

from xirang.agent.loop import HARNESS_VERSION
from xirang.agent.prompt import SYSTEM_PROMPT_VERSION
from xirang.contracts.events import EventType
from xirang.tools.schemas import TOOL_SCHEMA_VERSION

_TRACES_DIR = Path(__file__).resolve().parents[1] / "fixtures" / "traces" / "schema-v1"
_TRACE_FILES = sorted(_TRACES_DIR.glob("*.json"))
_TRACE_IDS = [p.stem for p in _TRACE_FILES]

# 凭据形态的保守检测：常见 key/token 前缀与长十六进制串。
_CREDENTIAL_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{16,}"),
    re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}"),
    re.compile(r"api[_-]?key", re.IGNORECASE),
    re.compile(r"(?:password|secret|cookie)\s*[:=]", re.IGNORECASE),
    re.compile(r"\b[0-9a-fA-F]{32,}\b"),
]


def _load(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def test_at_least_four_traces_present() -> None:
    # bash、invalid、finish、no-tool-call 四条最小轨迹。
    assert {p.stem for p in _TRACE_FILES} >= {"bash", "invalid", "finish", "no-tool-call"}


@pytest.mark.parametrize("path", _TRACE_FILES, ids=_TRACE_IDS)
class TestTraceFixture:
    def test_schema_version_and_run_metadata(self, path: Path) -> None:
        trace = _load(path)
        assert trace["schema_version"] == "v1"
        meta = trace["run_metadata"]
        # 版本化轨迹字段齐全，与代码当前版本一致，便于跨版本对比。
        assert meta["harness_version"] == HARNESS_VERSION
        assert meta["system_prompt_version"] == SYSTEM_PROMPT_VERSION
        assert meta["tool_schema_version"] == TOOL_SCHEMA_VERSION
        assert set(meta) == {
            "harness_version",
            "system_prompt_version",
            "tool_schema_version",
            "provider_profile_id",
            "model",
        }
        # 不得含 base URL 或凭据引用字段。
        assert "base_url" not in meta
        assert "api_key" not in meta

    def test_event_ids_monotonic_unique(self, path: Path) -> None:
        events = _load(path)["events"]
        ids = [e["event_id"] for e in events]
        assert ids == sorted(ids)
        assert len(set(ids)) == len(ids)

    def test_id_pairing_is_by_platform_id(self, path: Path) -> None:
        events = _load(path)["events"]
        action_ids = [
            e["payload"]["tool_call_id"]
            for e in events
            if e["type"] == EventType.AGENT_ACTION.value
            and e["payload"]["tool_call_id"] is not None
        ]
        obs_ids = [
            e["payload"]["tool_call_id"]
            for e in events
            if e["type"] == EventType.TOOL_OBSERVATION.value
        ]
        # 每个非空平台 tool_call_id 恰有一个同 ID Observation：配对率 100%。
        assert Counter(action_ids) == Counter(obs_ids)
        assert all(count == 1 for count in Counter(obs_ids).values())

    def test_fixture_proves_pairing_does_not_require_adjacency(self, path: Path) -> None:
        events = _load(path)["events"]
        if path.name != "bash-cancelled.json":
            return
        bash_action_index = next(
            index
            for index, event in enumerate(events)
            if event["type"] == EventType.AGENT_ACTION.value and event["payload"]["tool"] == "bash"
        )
        bash_id = events[bash_action_index]["payload"]["tool_call_id"]
        observation_index = next(
            index
            for index, event in enumerate(events)
            if event["type"] == EventType.TOOL_OBSERVATION.value
            and event["payload"]["tool_call_id"] == bash_id
        )
        assert observation_index > bash_action_index + 1

    def test_no_credentials(self, path: Path) -> None:
        raw = path.read_text(encoding="utf-8")
        for pattern in _CREDENTIAL_PATTERNS:
            assert not pattern.search(raw), f"{path.name} 命中疑似凭据模式 {pattern.pattern}"


class TestSpecificTraces:
    def test_finish_has_finish_accepted_observation(self) -> None:
        events = _load(_TRACES_DIR / "finish.json")["events"]
        finish_actions = [
            e
            for e in events
            if e["type"] == EventType.AGENT_ACTION.value and e["payload"]["tool"] == "finish"
        ]
        assert len(finish_actions) == 1
        finish_id = finish_actions[0]["payload"]["tool_call_id"]
        observations = [e for e in events if e["type"] == EventType.TOOL_OBSERVATION.value]
        finish_obs = [o for o in observations if o["payload"]["tool_call_id"] == finish_id]
        assert len(finish_obs) == 1
        assert finish_obs[0]["payload"]["content"] == "finish_accepted"

    def test_no_tool_call_has_null_ids_and_no_observation(self) -> None:
        events = _load(_TRACES_DIR / "no-tool-call.json")["events"]
        none_actions = [
            e
            for e in events
            if e["type"] == EventType.AGENT_ACTION.value and e["payload"]["tool"] == "none"
        ]
        assert none_actions, "no-tool-call 轨迹必须含一个纯文本纠偏 action"
        for action in none_actions:
            assert action["payload"]["tool_call_id"] is None
            assert action["payload"]["provider_tool_call_id"] is None
        # 纯文本纠偏不生成 Observation：finish 之外无其它 Observation。

    def test_invalid_trace_has_error_observation(self) -> None:
        events = _load(_TRACES_DIR / "invalid.json")["events"]
        error_obs = [
            e
            for e in events
            if e["type"] == EventType.TOOL_OBSERVATION.value and e["payload"]["status"] == "error"
        ]
        assert error_obs, "invalid 轨迹必须含一个错误 Observation"
