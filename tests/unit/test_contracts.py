"""M0 契约测试：Enum、常量与 design.md D6/D10/D12/D16 逐项一致。"""

from __future__ import annotations

import dataclasses

from xirang import contracts
from xirang.agent.prompt import SYSTEM_PROMPT_VERSION
from xirang.config import XirangConfig, load_config
from xirang.contracts import (
    EventType,
    Observation,
    ObservationStatus,
    TaskPhase,
    TaskStatus,
    TerminationReason,
)


class TestTaskStatus:
    def test_exact_values(self) -> None:
        assert {s.value for s in TaskStatus} == {
            "pending",
            "running",
            "succeeded",
            "failed",
            "limit_exceeded",
            "cancelled",
        }

    def test_no_internal_phase_leak(self) -> None:
        internal = {
            "queued",
            "preparing",
            "executing",
            "cancelling",
            "finalizing",
            "cleanup_pending",
        }
        assert internal.isdisjoint({s.value for s in TaskStatus})

    def test_status_and_phase_are_distinct_enums(self) -> None:
        assert TaskStatus is not TaskPhase
        assert not issubclass(TaskStatus, TaskPhase)
        assert not issubclass(TaskPhase, TaskStatus)


class TestTaskPhase:
    def test_exact_values(self) -> None:
        assert {p.value for p in TaskPhase} == {
            "queued",
            "preparing",
            "executing",
            "cancelling",
            "finalizing",
            "cleanup_pending",
        }


class TestTerminationReason:
    def test_exact_values_match_d16(self) -> None:
        assert {r.value for r in TerminationReason} == {
            "agent_finish",
            "iteration_budget",
            "token_budget",
            "time_budget",
            "dead_loop",
            "cancelled_by_user",
            "llm_error",
            "provider_protocol_error",
            "sandbox_error",
            "workspace_error",
            "cleanup_error",
            "internal_error",
        }


class TestEvents:
    def test_event_types_match_d10(self) -> None:
        assert {e.value for e in EventType} == {
            "task.created",
            "task.started",
            "agent.action",
            "tool.observation",
            "budget.updated",
            "task.cancelling",
            "task.terminal",
        }

    def test_observation_fields_match_d6(self) -> None:
        names = {f.name for f in dataclasses.fields(Observation)}
        assert names == {
            "tool_call_id",
            "status",
            "exit_code",
            "stdout",
            "stderr",
            "truncated",
            "duration_ms",
        }

    def test_observation_status_match_d6(self) -> None:
        assert {s.value for s in ObservationStatus} == {
            "ok",
            "error",
            "timed_out",
            "output_limit_exceeded",
            "cancelled",
        }

    def test_payload_required_fields_match_d16(self) -> None:
        expected = {
            contracts.TaskCreatedPayload: {"task", "has_workspace"},
            contracts.TaskStartedPayload: set(),
            contracts.AgentActionPayload: {
                "iteration",
                "tool",
                "arguments",
                "tool_call_id",
                "provider_tool_call_id",
            },
            contracts.ToolObservationPayload: {
                "tool_call_id",
                "status",
                "exit_code",
                "truncated",
                "content",
            },
            contracts.BudgetUpdatedPayload: {
                "iterations",
                "prompt_tokens",
                "completion_tokens",
                "elapsed_ms",
            },
            contracts.TaskCancellingPayload: set(),
            contracts.TaskTerminalPayload: {
                "status",
                "termination_reason",
                "final_message",
                "usage",
                "artifact_available",
            },
        }
        for cls, fields in expected.items():
            assert {f.name for f in dataclasses.fields(cls)} == fields, cls


class TestGate0Trace:
    """P-GATE0-1/§4：调用身份增量字段与版本化 trace，保持旧 payload 可读。"""

    def test_action_call_ids_default_null_for_old_payload(self) -> None:
        # 旧 fixture 不带调用 ID：以位置参数构造仍可读，两个 ID 均为 None。
        payload = contracts.AgentActionPayload(iteration=1, tool="bash", arguments="{}")
        assert payload.tool_call_id is None
        assert payload.provider_tool_call_id is None

    def test_action_carries_platform_and_provider_ids(self) -> None:
        payload = contracts.AgentActionPayload(
            iteration=1,
            tool="bash",
            arguments="{}",
            tool_call_id="tc_1",
            provider_tool_call_id="prov-abc",
        )
        assert payload.tool_call_id == "tc_1"
        assert payload.provider_tool_call_id == "prov-abc"

    def test_run_metadata_fields(self) -> None:
        names = {f.name for f in dataclasses.fields(contracts.RunMetadata)}
        assert names == {
            "harness_version",
            "system_prompt_version",
            "tool_schema_version",
            "provider_profile_id",
            "model",
        }

    def test_snapshot_run_metadata_defaults_none_for_old_snapshot(self) -> None:
        # 旧 snapshot 缺少 run_metadata：字段可选、默认 None，保持向后兼容读取。
        fields = {f.name: f for f in dataclasses.fields(contracts.TaskSnapshot)}
        assert "run_metadata" in fields
        assert fields["run_metadata"].default is None

    def test_run_metadata_excludes_credentials(self) -> None:
        # run_metadata 不得携带 base URL、Header 或凭据（§4.1）。
        names = {f.name for f in dataclasses.fields(contracts.RunMetadata)}
        forbidden = {"base_url", "api_key", "url", "authorization", "header", "headers", "key"}
        assert names.isdisjoint(forbidden)


class TestExceptions:
    def test_domain_errors_map_to_termination_reasons(self) -> None:
        mapping = {
            contracts.WorkspaceError: TerminationReason.WORKSPACE_ERROR,
            contracts.SandboxError: TerminationReason.SANDBOX_ERROR,
            contracts.LLMError: TerminationReason.LLM_ERROR,
            contracts.ToolProtocolRejection: TerminationReason.LLM_ERROR,
            contracts.ProviderProtocolError: TerminationReason.PROVIDER_PROTOCOL_ERROR,
            contracts.CleanupError: TerminationReason.CLEANUP_ERROR,
            contracts.InternalError: TerminationReason.INTERNAL_ERROR,
        }
        for exc, reason in mapping.items():
            assert issubclass(exc, contracts.XirangError)
            assert exc.termination_reason is reason

    def test_tool_protocol_rejection_is_llm_error_subclass(self) -> None:
        # M7.5：新异常必须落在既有 LLMError 之下，不新增公开状态或终止原因，
        # 旧的 `except LLMError` 收口路径行为不变。
        assert issubclass(contracts.ToolProtocolRejection, contracts.LLMError)
        rejection = contracts.ToolProtocolRejection(
            "tool_protocol: rejected",
            provider_code="tool_use_failed",
            provider_message="Tool call validation failed",
            failed_generation="<function=bash ...>",
        )
        assert rejection.provider_code == "tool_use_failed"
        assert rejection.termination_reason is TerminationReason.LLM_ERROR


class TestPorts:
    def test_five_ports_importable(self) -> None:
        assert contracts.LLMAdapter
        assert contracts.SandboxBackend
        assert contracts.WorkspaceStore
        assert contracts.TaskStore
        assert contracts.EventSink


class TestPromptVersion:
    def test_version_exists_and_is_semver(self) -> None:
        parts = SYSTEM_PROMPT_VERSION.split(".")
        assert len(parts) == 3
        assert all(p.isdigit() for p in parts)


class TestConfigDefaults:
    def test_defaults_match_design(self) -> None:
        c: XirangConfig = load_config()
        mib = 1024 * 1024
        # D3
        assert c.max_concurrent_tasks == 2
        assert c.max_queued_tasks == 16
        assert c.docker_thread_pool_size == 4
        # D2
        assert c.host == "127.0.0.1"
        assert c.task_text_max_chars == 16_000
        # D5
        assert c.llm_call_timeout_seconds == 120
        assert c.llm_max_retries == 3
        # D7
        assert c.workspace_zip_max_bytes == 20 * mib
        assert c.workspace_unpacked_max_bytes == 100 * mib
        assert c.workspace_max_files == 10_000
        assert c.workspace_single_file_max_bytes == 20 * mib
        # D8
        assert c.sandbox_uid == 10_001 and c.sandbox_gid == 10_001
        assert c.sandbox_memory_bytes == 512 * mib
        assert c.sandbox_cpus == 1.0
        assert c.sandbox_pids_limit == 128
        assert c.sandbox_workspace_tmpfs_bytes == 256 * mib
        assert c.sandbox_tmp_tmpfs_bytes == 64 * mib
        # D10/D11
        assert c.subscriber_queue_max_events == 100
        assert c.sse_heartbeat_seconds == 15
        assert c.observation_eventlog_max_bytes == 64 * 1024
        assert c.context_fallback_max_rounds == 20
        # D12
        assert c.iteration_budget == 50
        assert c.token_soft_limit == 200_000
        assert c.global_time_budget_seconds == 600
        assert c.cleanup_reserve_seconds == 30
        assert c.command_timeout_seconds == 30
        assert c.command_output_limit_bytes == 64 * 1024
        assert c.observation_projection_max_chars == 10_000
        assert c.dead_loop_threshold == 3
        assert c.finished_task_retention_seconds == 24 * 3600
        assert c.finished_task_max_count == 1_000
        assert c.eventlog_max_bytes == 4 * mib
        assert c.artifact_zip_max_bytes == 100 * mib
