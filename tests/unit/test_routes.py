"""API 序列化与任务创建契约测试（design D2/D16 + Phase 2 P-GATE0-1/P-PROVIDER）。

覆盖上传暂存清理、任务快照的向后兼容投影（版本化轨迹与 provider/model 准入）、
响应不泄漏凭据或 base URL，以及 `POST /tasks` 不接受逐任务选模字段。
"""

from __future__ import annotations

import inspect
import json
import re
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from xirang.api.routes import _spool_upload, build_router, snapshot_to_dict
from xirang.config import XirangConfig
from xirang.contracts.events import RunMetadata, Usage
from xirang.contracts.ports import TaskSnapshot
from xirang.contracts.status import TaskStatus, TerminationReason
from xirang.llm.profiles import resolve_active_profile

_MVP_RESPONSE_KEYS = {
    "task_id",
    "status",
    "created_at",
    "started_at",
    "finished_at",
    "final_message",
    "termination_reason",
    "error",
    "usage",
    "artifact_available",
    "termination_pending",
    "last_event_id",
}

# 凭据/端点地址泄漏的保守检测：响应不得出现 key 形态、Bearer、
# api_key/base_url 字段名或任何 URL。
_CREDENTIAL_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9]{8,}"),
    re.compile(r"Bearer\s"),
    re.compile(r"api[_-]?key", re.IGNORECASE),
    re.compile(r"base[_-]?url", re.IGNORECASE),
    re.compile(r"https?://"),
]


class _FailingUpload:
    async def read(self, _: int) -> bytes:
        raise OSError("client disconnected")


async def test_spool_upload_removes_file_on_non_api_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    with pytest.raises(OSError, match="client disconnected"):
        await _spool_upload(_FailingUpload(), XirangConfig())  # type: ignore[arg-type]

    assert list(tmp_path.glob("xirang-upload-*.zip")) == []


def _snapshot(**overrides: Any) -> TaskSnapshot:
    base = TaskSnapshot(
        task_id="task-1",
        status=TaskStatus.SUCCEEDED,
        created_at="2026-07-30T00:00:00+00:00",
        started_at="2026-07-30T00:00:01+00:00",
        finished_at="2026-07-30T00:00:09+00:00",
        final_message="done",
        termination_reason=TerminationReason.AGENT_FINISH,
        error=None,
        usage=Usage(iterations=2, prompt_tokens=10, completion_tokens=3, elapsed_ms=42),
        artifact_available=True,
        last_event_id=8,
    )
    return replace(base, **overrides)


def _verified_snapshot() -> TaskSnapshot:
    active = resolve_active_profile(provider_profile_id="bailian", model="qwen3.7-flash")
    return _snapshot(
        run_metadata=RunMetadata(
            harness_version="1.0.0",
            system_prompt_version="1.1.0",
            tool_schema_version="1.0.0",
            provider_profile_id=active.provider.profile_id,
            model=active.model.model,
        ),
        provider_profile=active.to_projection(),
    )


class TestSnapshotProviderProfileProjection:
    def test_projection_exposes_profile_admission_and_evidence(self) -> None:
        body = snapshot_to_dict(_verified_snapshot())
        projection = body["provider_profile"]
        assert projection["profile_id"] == "bailian"
        assert projection["model"] == "qwen3.7-flash"
        assert projection["admission"] == "verified_baseline"
        assert projection["evidence_date"] == "2026-07-26"
        assert projection["evidence_harness_version"]
        assert projection["evidence_tool_schema_version"]
        assert isinstance(projection["verified_scenarios"], list)
        assert projection["verified_scenarios"]

    def test_projection_agrees_with_versioned_trace(self) -> None:
        body = snapshot_to_dict(_verified_snapshot())
        assert body["run_metadata"]["provider_profile_id"] == body["provider_profile"]["profile_id"]
        assert body["run_metadata"]["model"] == body["provider_profile"]["model"]

    def test_experimental_projection_has_no_evidence(self) -> None:
        active = resolve_active_profile(provider_profile_id="groq", model="unregistered-model")
        body = snapshot_to_dict(_snapshot(provider_profile=active.to_projection()))
        projection = body["provider_profile"]
        assert projection["admission"] == "experimental"
        assert projection["verified_scenarios"] == []
        assert projection["evidence_date"] is None

    def test_old_snapshot_without_phase2_fields_stays_null(self) -> None:
        # 旧 snapshot 缺少 Phase 2 字段：以 null 投影，不阻断查询。
        body = snapshot_to_dict(_snapshot())
        assert body["provider_profile"] is None
        assert body["run_metadata"] is None

    def test_new_fields_are_additive_for_old_clients(self) -> None:
        body = snapshot_to_dict(_verified_snapshot())
        assert set(body) >= _MVP_RESPONSE_KEYS
        assert set(body) - _MVP_RESPONSE_KEYS == {"run_metadata", "provider_profile"}

    def test_response_is_json_serializable_without_credentials(self) -> None:
        payload = json.dumps(snapshot_to_dict(_verified_snapshot()), ensure_ascii=False)
        for pattern in _CREDENTIAL_PATTERNS:
            assert not pattern.search(payload), pattern.pattern


class TestTaskCreationContract:
    def test_create_task_accepts_no_per_task_model_selection(self) -> None:
        # 首批仍由控制面启动配置选择唯一活动 profile：POST /tasks 不接受
        # provider/model/profile 字段（P-PROVIDER 首批装配边界）。
        router = build_router(
            config=XirangConfig(),
            scheduler=None,  # type: ignore[arg-type]
            store=None,  # type: ignore[arg-type]
            workspace=None,  # type: ignore[arg-type]
            broker=None,  # type: ignore[arg-type]
        )
        endpoints = [
            route.endpoint  # type: ignore[attr-defined]
            for route in router.routes
            if getattr(route, "path", None) == "/tasks"
            and "POST" in getattr(route, "methods", set())
        ]
        assert len(endpoints) == 1
        params = set(inspect.signature(endpoints[0]).parameters)
        assert params == {"task", "workspace_zip", "workspace_source", "idempotency_key"}
