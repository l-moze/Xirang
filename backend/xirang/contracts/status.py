"""任务公开状态、内部阶段与终止原因（spec 任务生命周期 / design D4、D16）。"""

from __future__ import annotations

from enum import StrEnum


class TaskStatus(StrEnum):
    """公开任务状态，唯一对外序列化枚举（spec 任务生命周期）。"""

    PENDING = "pending"
    RUNNING = "running"
    SUCCEEDED = "succeeded"
    FAILED = "failed"
    LIMIT_EXCEEDED = "limit_exceeded"
    CANCELLED = "cancelled"


class TaskPhase(StrEnum):
    """内部生命周期阶段（D4），不进入公共 API 契约。"""

    QUEUED = "queued"
    PREPARING = "preparing"
    EXECUTING = "executing"
    CANCELLING = "cancelling"
    FINALIZING = "finalizing"
    CLEANUP_PENDING = "cleanup_pending"


class TerminationReason(StrEnum):
    """终止原因（D16 冻结契约，禁止新增值）。"""

    AGENT_FINISH = "agent_finish"
    ITERATION_BUDGET = "iteration_budget"
    TOKEN_BUDGET = "token_budget"
    TIME_BUDGET = "time_budget"
    DEAD_LOOP = "dead_loop"
    CANCELLED_BY_USER = "cancelled_by_user"
    LLM_ERROR = "llm_error"
    PROVIDER_PROTOCOL_ERROR = "provider_protocol_error"
    SANDBOX_ERROR = "sandbox_error"
    WORKSPACE_ERROR = "workspace_error"
    CLEANUP_ERROR = "cleanup_error"
    INTERNAL_ERROR = "internal_error"


class ObservationStatus(StrEnum):
    """bash Observation 状态（D6）。"""

    OK = "ok"
    ERROR = "error"
    TIMED_OUT = "timed_out"
    OUTPUT_LIMIT_EXCEEDED = "output_limit_exceeded"
    CANCELLED = "cancelled"
