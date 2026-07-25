"""领域异常层级，映射到终止原因（design D16；与 Web 框架无关）。"""

from __future__ import annotations

from xirang.contracts.status import TerminationReason


class XirangError(Exception):
    """领域异常基类；子类通过 termination_reason 映射到 D16 终止原因。"""

    termination_reason: TerminationReason = TerminationReason.INTERNAL_ERROR


class WorkspaceError(XirangError):
    termination_reason = TerminationReason.WORKSPACE_ERROR


class SandboxError(XirangError):
    termination_reason = TerminationReason.SANDBOX_ERROR


class LLMError(XirangError):
    termination_reason = TerminationReason.LLM_ERROR


class ProviderProtocolError(XirangError):
    termination_reason = TerminationReason.PROVIDER_PROTOCOL_ERROR


class CleanupError(XirangError):
    termination_reason = TerminationReason.CLEANUP_ERROR


class InternalError(XirangError):
    termination_reason = TerminationReason.INTERNAL_ERROR
