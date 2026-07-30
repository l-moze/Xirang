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


class ToolProtocolRejection(LLMError):
    """供应商在请求进入平台前拒绝了工具调用（Phase 2 P-RUNTIME-3）。

    `LLMError` 的子类：终止原因仍是 `llm_error`，不新增公开状态或终止原因，
    既有 `except LLMError` 收口路径行为不变。附加字段只保存**已截断**的供应商
    结构化拒绝详情，供 Agent 纠偏使用；不含凭据、Header 或 base URL。
    """

    def __init__(
        self,
        message: str,
        *,
        provider_code: str | None = None,
        provider_message: str | None = None,
        failed_generation: str | None = None,
    ) -> None:
        super().__init__(message)
        self.provider_code = provider_code
        self.provider_message = provider_message
        self.failed_generation = failed_generation


class ProviderProtocolError(XirangError):
    termination_reason = TerminationReason.PROVIDER_PROTOCOL_ERROR


class CleanupError(XirangError):
    termination_reason = TerminationReason.CLEANUP_ERROR


class InternalError(XirangError):
    termination_reason = TerminationReason.INTERNAL_ERROR
