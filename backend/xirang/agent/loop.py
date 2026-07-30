"""AgentRunner：LLM 决策 → 工具行动 → 观察回填 → 预算与熔断 → 终态收口。

具体应用服务（design D1/D4/D6/D12），面向 M0 端口 Protocol 实现，
不依赖 Docker、网络或 Web 框架。
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime

from xirang.agent.budget import BudgetTracker, DeadLoopDetector, action_fingerprint
from xirang.agent.context import ContextBuilder, Transaction
from xirang.agent.prompt import SYSTEM_PROMPT, SYSTEM_PROMPT_VERSION
from xirang.agent.state import TaskState
from xirang.config import XirangConfig
from xirang.contracts.events import (
    AgentActionPayload,
    BudgetUpdatedPayload,
    Event,
    EventPayload,
    EventType,
    Observation,
    RunMetadata,
    TaskCancellingPayload,
    TaskStartedPayload,
    TaskTerminalPayload,
    ToolObservationPayload,
)
from xirang.contracts.exceptions import SandboxError, ToolProtocolRejection, XirangError
from xirang.contracts.ports import (
    EventSink,
    LLMAdapter,
    LLMResult,
    SandboxBackend,
    TaskSnapshot,
    TaskStore,
    WorkspaceStore,
)
from xirang.contracts.status import ObservationStatus, TaskStatus, TerminationReason
from xirang.llm.profiles import resolve_active_profile
from xirang.tools.dispatcher import (
    BashAction,
    FinishAction,
    InvalidResponse,
    NoToolCall,
    ProviderProtocolViolation,
    ToolDispatcher,
)
from xirang.tools.schemas import TOOL_SCHEMA_VERSION, TOOL_SCHEMAS

# harness 版本随 Agent 循环行为契约变化递增；进入版本化轨迹（P-GATE0-3）。
HARNESS_VERSION = "1.0.0"

_CORRECTIVE_MESSAGE = (
    "Your last response contained no tool call. Plain text never completes "
    "the task. Respond with exactly one tool call: `bash` to act, or "
    "`finish` to submit the final result."
)

# 供应商在请求进入平台前拒绝工具调用时的纠偏文案（P-RUNTIME-3）。该轮没有
# assistant 消息、没有 tool call，因此只注入一条有界 user 纠偏消息。
_TOOL_PROTOCOL_CORRECTIVE_MESSAGE = (
    "The model provider rejected your last tool call before it reached the "
    "platform, so no tool ran and no result exists. Emit exactly one tool call "
    "through the structured tool_calls protocol, with the tool name exactly "
    "`bash` or `finish`. Never write a tool call as plain text, as an "
    "XML-like tag, or under any other tool name. Provider rejection detail:"
)

# finish 未配置 verifier 时的接受 Observation 内容（P-GATE0-1）。
_FINISH_ACCEPTED_CONTENT = "finish_accepted"
_FINISH_CANCELLED_CONTENT = "finish_cancelled"


def _default_now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True, slots=True)
class AgentRunResult:
    """一次任务执行的已公开终态结果。"""

    status: TaskStatus
    termination_reason: TerminationReason
    final_message: str | None
    error: str | None
    artifact_available: bool


@dataclass(frozen=True, slots=True)
class CleanupPending:
    """停止与强制销毁均未确认：终态延迟发布（D4"停止确认优先"）。

    任务保持非终态（公开 status 仍为 running、termination_pending=true），
    由平台清理器调用 `resolve_pending_termination()` 重试确认后发布。
    """

    intended_status: TaskStatus
    intended_reason: TerminationReason
    final_message: str | None
    error: str | None
    artifact_available: bool


AgentRunOutcome = AgentRunResult | CleanupPending


class AgentRunner:
    """单任务、单次使用的 Agent 执行器；并发取消通过 `cancel()` 进入。"""

    def __init__(
        self,
        *,
        config: XirangConfig,
        llm: LLMAdapter,
        sandbox: SandboxBackend,
        workspace: WorkspaceStore,
        store: TaskStore,
        events: EventSink,
        clock: Callable[[], float] = time.monotonic,
        now: Callable[[], str] = _default_now,
        first_event_id: int = 1,
        event_ids: Callable[[], int] | None = None,
    ) -> None:
        self._config = config
        self._llm = llm
        self._sandbox = sandbox
        self._workspace = workspace
        self._store = store
        self._events = events
        self._clock = clock
        self._now = now
        # 事件 ID 每任务单调（M4 装配决策）：默认内部计数器；组合根注入
        # 任务级分配器后，task.created、Runner 与取消路径共用一个序列。
        self._next_event_id = first_event_id
        self._event_ids = event_ids or self._default_event_id
        self._last_event_id: int | None = None
        self._dispatcher = ToolDispatcher(sandbox)
        self._context = ContextBuilder(config)
        self._budget = BudgetTracker(config, clock)  # run() 开始时重建以对齐起始时刻
        self._state: TaskState | None = None
        self._task_id: str | None = None
        self._sandbox_id: str | None = None
        self._sandbox_stopped = False
        self._created_at: str | None = None
        self._started_at: str | None = None
        self._pending: CleanupPending | None = None
        self._precancelled = False
        # 版本化轨迹元数据（P-GATE0-1/3）：只含版本标识，不含 base URL 或凭据。
        # 活动 provider/model profile 由启动配置解析（M7 P-PROVIDER）：每个控制面
        # 进程只有一个活动 profile，任务只读取其准入信息，不逐任务选模。
        active_profile = resolve_active_profile(
            provider_profile_id=config.llm_provider_profile_id, model=config.llm_model
        )
        self._run_metadata = RunMetadata(
            harness_version=HARNESS_VERSION,
            system_prompt_version=SYSTEM_PROMPT_VERSION,
            tool_schema_version=TOOL_SCHEMA_VERSION,
            provider_profile_id=active_profile.provider.profile_id,
            model=config.llm_model or None,
        )
        # 准入投影：准入状态与证据版本随任务记录，使 succeeded 不被解读为
        # 模型永久达标（spec-phase2 §6）。
        self._provider_profile = active_profile.to_projection()

    async def cancel(self) -> bool:
        """请求取消；接受时记录取消事件并请求停止沙箱执行。

        run() 尚未启动时登记预取消（返回 True），run() 启动后立即生效，
        消除调度器"分配 Runner 之后、run 启动之前"的取消丢失窗口。
        """
        state = self._state
        if state is None:
            self._precancelled = True
            return True
        accepted = await state.request_cancel()
        if accepted:
            try:
                await self._emit(EventType.TASK_CANCELLING, TaskCancellingPayload())
            finally:
                # 事件写入失败不得阻断资源停止请求；停止失败不在此升级——
                # 终态路径会重试、强制销毁，仍无法确认时转入 cleanup_pending。
                with contextlib.suppress(XirangError):
                    await self._stop_sandbox()
        return accepted

    async def run(
        self,
        task_id: str,
        task_text: str,
        sandbox_id: str,
        *,
        created_at: str | None = None,
    ) -> AgentRunOutcome:
        """执行任务直至公开终态或转入延迟终态；沙箱由调用方创建并传入。"""
        if self._state is not None:
            raise RuntimeError("AgentRunner 是单任务单次使用的")
        self._task_id = task_id
        self._sandbox_id = sandbox_id
        self._state = TaskState(task_id)
        self._started_at = self._now()
        self._created_at = created_at or self._started_at
        budget = BudgetTracker(self._config, self._clock)
        self._budget = budget
        await self._state.start()
        await self._emit(EventType.TASK_STARTED, TaskStartedPayload())
        if self._precancelled:
            await self._state.request_cancel()
            await self._emit(EventType.TASK_CANCELLING, TaskCancellingPayload())
        await self._save_snapshot(TaskStatus.RUNNING, None, None, None, False)
        try:
            return await self._loop(task_text)
        except XirangError as exc:
            return await self._terminal(TaskStatus.FAILED, exc.termination_reason, None, str(exc))
        except asyncio.CancelledError:
            raise
        except Exception as exc:  # noqa: BLE001 - 未分类错误统一收口为 internal_error
            return await self._terminal(
                TaskStatus.FAILED, TerminationReason.INTERNAL_ERROR, None, str(exc)
            )

    # ---- 主循环 -------------------------------------------------------

    async def _loop(self, task_text: str) -> AgentRunOutcome:
        assert self._state is not None
        state = self._state
        budget = self._budget
        dead_loop = DeadLoopDetector(self._config.dead_loop_threshold)
        transactions: list[Transaction] = []
        # 供应商侧工具协议拒绝的纠偏计数（任务级总量，P-RUNTIME-3）。
        protocol_corrections = 0

        while True:
            if state.cancel_requested:
                return await self._terminal_cancelled()

            blocked = budget.check_before_llm_call()
            if blocked is not None:
                return await self._terminal(TaskStatus.LIMIT_EXCEEDED, blocked, None, None)

            messages = self._context.build(
                SYSTEM_PROMPT, task_text, budget.remaining_summary(), transactions
            )
            try:
                result = await self._complete_with_cancel(messages)
            except ToolProtocolRejection as rejection:
                # 供应商在请求进入平台前拒绝了工具调用：没有 assistant 消息、没有
                # tool call，也没有 usage。复用 Gate 0 的“无 tool call 纠偏事件”
                # 槽位（两个 ID 均为 null、不生成 Observation），把结构化拒绝原因
                # 回喂模型；取消优先，上限耗尽按既有 llm_error 收口。
                if state.cancel_requested:
                    return await self._terminal_cancelled()
                if protocol_corrections >= self._config.tool_protocol_max_corrections:
                    raise
                protocol_corrections += 1
                detail = self._project_rejection(rejection)
                await self._emit_action("none", detail, None, None)
                transactions.append(
                    Transaction(
                        messages=[
                            {
                                "role": "user",
                                "content": f"{_TOOL_PROTOCOL_CORRECTIVE_MESSAGE}\n{detail}",
                            }
                        ]
                    )
                )
                continue
            if result is None:
                return await self._terminal_cancelled()
            budget.record_llm_usage(result.prompt_tokens, result.completion_tokens)
            await self._emit_budget()

            if state.cancel_requested:
                return await self._terminal_cancelled()

            assistant_message = dict(result.message)
            parsed = self._dispatcher.parse(assistant_message)

            if isinstance(parsed, NoToolCall):
                # 无 tool call 的纠偏事件：两个 ID 均为 null，不生成 Observation。
                await self._emit_action("none", parsed.content, None, None)
                transactions.append(
                    Transaction(
                        messages=[
                            assistant_message,
                            {"role": "user", "content": _CORRECTIVE_MESSAGE},
                        ]
                    )
                )
                continue

            if isinstance(parsed, ProviderProtocolViolation):
                # 供应商 ID 缺失/空/畸形/同响应重复：记录 Action 与错误 Observation
                # 后按 provider_protocol_error 收口，不执行工具、不伪造回填 ID、
                # 不再调用 LLM（P-GATE0-1）。
                for call in parsed.calls:
                    await self._emit_action(
                        call.tool,
                        call.raw_arguments,
                        call.tool_call_id,
                        call.provider_tool_call_id,
                    )
                    await self._emit_observation(
                        Observation(
                            tool_call_id=call.tool_call_id,
                            status=ObservationStatus.ERROR,
                            exit_code=None,
                            stdout="",
                            stderr=call.error,
                            truncated=False,
                            duration_ms=0,
                        )
                    )
                return await self._terminal(
                    TaskStatus.FAILED,
                    TerminationReason.PROVIDER_PROTOCOL_ERROR,
                    None,
                    parsed.error,
                )

            if isinstance(parsed, InvalidResponse):
                transaction = Transaction(messages=[assistant_message])
                fingerprint_parts: list[str] = []
                for call in parsed.calls:
                    await self._emit_action(
                        call.tool,
                        call.raw_arguments,
                        call.tool_call_id,
                        call.provider_tool_call_id,
                    )
                    observation = Observation(
                        tool_call_id=call.tool_call_id,
                        status=ObservationStatus.ERROR,
                        exit_code=None,
                        stdout="",
                        stderr=call.error,
                        truncated=False,
                        duration_ms=0,
                    )
                    await self._emit_observation(observation)
                    # tool result 按供应商协议用供应商原始 ID 与 assistant 消息配对。
                    transaction.messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.provider_tool_call_id,
                            "content": self._context.project_observation(observation),
                        }
                    )
                    fingerprint_parts.append(
                        action_fingerprint(call.tool, call.raw_arguments, observation)
                    )
                transactions.append(transaction)
                if dead_loop.record("\x1f".join(fingerprint_parts)):
                    return await self._terminal(
                        TaskStatus.LIMIT_EXCEEDED, TerminationReason.DEAD_LOOP, None, None
                    )
                continue

            if isinstance(parsed, FinishAction):
                await self._emit_action(
                    "finish",
                    parsed.raw_arguments,
                    parsed.tool_call_id,
                    parsed.provider_tool_call_id,
                )
                if not await state.begin_finalize():
                    # 与取消的竞争中失败：取消先到者获胜。
                    # Action 已进入事件流，仍须以同平台 ID 的 Observation 闭合因果对。
                    await self._emit_observation(
                        Observation(
                            tool_call_id=parsed.tool_call_id,
                            status=ObservationStatus.CANCELLED,
                            exit_code=None,
                            stdout="",
                            stderr="",
                            truncated=False,
                            duration_ms=0,
                        ),
                        content=_FINISH_CANCELLED_CONTENT,
                    )
                    return await self._terminal_cancelled()
                # 未配置 verifier 时 finish 也产生同 ID 的接受 Observation：
                # finish 不再是无 Observation 的例外（P-GATE0-1）。
                await self._emit_observation(
                    Observation(
                        tool_call_id=parsed.tool_call_id,
                        status=ObservationStatus.OK,
                        exit_code=None,
                        stdout="",
                        stderr="",
                        truncated=False,
                        duration_ms=0,
                    ),
                    content=_FINISH_ACCEPTED_CONTENT,
                )
                return await self._finalize_success(parsed.result)

            # 有效 bash 行动
            action: BashAction = parsed
            await self._emit_action(
                "bash", action.raw_arguments, action.tool_call_id, action.provider_tool_call_id
            )
            if state.cancel_requested:
                # Action 记录与工具启动之间仍可能收到取消。取消优先，禁止再启动命令；
                # 已记录的 Action 以同平台 ID 的 cancelled Observation 闭合。
                await self._emit_observation(
                    Observation(
                        tool_call_id=action.tool_call_id,
                        status=ObservationStatus.CANCELLED,
                        exit_code=None,
                        stdout="",
                        stderr="",
                        truncated=False,
                        duration_ms=0,
                    )
                )
                return await self._terminal_cancelled()
            blocked = budget.check_before_tool_call()
            if blocked is not None:
                # LLM 已产生合法 bash；即使任务预算阻止执行，也要记录同 ID 的
                # 拒绝 Observation，保持 Gate 0 Action/Observation 一对一不变量。
                await self._emit_observation(
                    Observation(
                        tool_call_id=action.tool_call_id,
                        status=ObservationStatus.ERROR,
                        exit_code=None,
                        stdout="",
                        stderr=f"tool not executed: {blocked.value}",
                        truncated=False,
                        duration_ms=0,
                    )
                )
                return await self._terminal(TaskStatus.LIMIT_EXCEEDED, blocked, None, None)
            observation = await self._exec_with_cancel(action)
            await self._emit_observation(observation)
            if observation.status is ObservationStatus.CANCELLED:
                return await self._terminal_cancelled()
            transactions.append(
                Transaction(
                    messages=[
                        assistant_message,
                        {
                            # tool result 用供应商原始 ID 与 assistant 消息配对。
                            "role": "tool",
                            "tool_call_id": action.provider_tool_call_id,
                            "content": self._context.project_observation(observation),
                        },
                    ]
                )
            )
            if dead_loop.record(action_fingerprint("bash", action.raw_arguments, observation)):
                return await self._terminal(
                    TaskStatus.LIMIT_EXCEEDED, TerminationReason.DEAD_LOOP, None, None
                )

    def _project_rejection(self, rejection: ToolProtocolRejection) -> str:
        """把供应商拒绝详情投影为有界纠偏文本（不含凭据，不含无界回显输出）。"""
        parts = [f"code: {rejection.provider_code}"]
        if rejection.provider_message:
            parts.append(f"reason: {rejection.provider_message}")
        if rejection.failed_generation:
            parts.append(f"rejected_output: {rejection.failed_generation}")
        return "\n".join(parts)[: self._config.observation_projection_max_chars]

    async def _complete_with_cancel(self, messages: list[dict[str, object]]) -> LLMResult | None:
        """等待 LLM 时同步观察取消，避免慢供应商请求拖住任务收口。"""
        assert self._state is not None
        llm_task = asyncio.ensure_future(self._llm.complete(messages, TOOL_SCHEMAS))
        cancel_task = asyncio.ensure_future(self._state.wait_cancel())
        try:
            done, _ = await asyncio.wait(
                {llm_task, cancel_task}, return_when=asyncio.FIRST_COMPLETED
            )
        except asyncio.CancelledError:
            llm_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await llm_task
            raise
        finally:
            cancel_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await cancel_task
        if llm_task in done:
            return llm_task.result()

        llm_task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await llm_task
        return None

    async def _exec_with_cancel(self, action: BashAction) -> Observation:
        """执行 bash；执行期间收到取消时停止沙箱并回填 cancelled Observation。"""
        assert self._state is not None and self._sandbox_id is not None
        exec_task = asyncio.ensure_future(self._dispatcher.execute_bash(self._sandbox_id, action))
        cancel_task = asyncio.ensure_future(self._state.wait_cancel())
        try:
            done, _ = await asyncio.wait(
                {exec_task, cancel_task}, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            cancel_task.cancel()
        if exec_task in done:
            try:
                # 执行已真实完成，如实记录结果；取消由主循环在下一步收口。
                return exec_task.result()
            except SandboxError:
                if not self._state.cancel_requested:
                    raise
                # 取消触发的容器停止导致执行失败：走 cancelled 回填。
        else:
            # 取消先到：请求停止沙箱；停止失败则升级强制销毁（D9）。
            # 只有环境确认停止后才等待执行退出并记录 cancelled。
            try:
                await self._stop_sandbox()
            except XirangError as stop_exc:
                try:
                    await self._force_destroy()
                except XirangError as destroy_exc:
                    # 无法确认执行已停止：不得无限等待，也不得伪造 Observation，
                    # 按平台错误收口（终态路径会再次尝试并升级 cleanup_error）。
                    exec_task.cancel()
                    with contextlib.suppress(asyncio.CancelledError, SandboxError):
                        await exec_task
                    raise SandboxError(
                        f"cannot confirm sandbox stopped after cancel: "
                        f"stop failed ({stop_exc}), destroy failed ({destroy_exc})"
                    ) from destroy_exc
            # 容器被停止导致的执行失败是取消路径的预期结果。
            with contextlib.suppress(SandboxError):
                await exec_task
        return Observation(
            tool_call_id=action.tool_call_id,
            status=ObservationStatus.CANCELLED,
            exit_code=None,
            stdout="",
            stderr="",
            truncated=False,
            duration_ms=0,
        )

    # ---- 终态收口 -----------------------------------------------------

    async def _finalize_success(self, final_message: str) -> AgentRunOutcome:
        """finalizing：导出产物后交由终态路径停止环境；两项均成功才提交 succeeded。"""
        assert self._task_id is not None and self._sandbox_id is not None
        try:
            await self._workspace.export(self._task_id, self._sandbox_id)
        except XirangError as exc:
            return await self._terminal(TaskStatus.FAILED, exc.termination_reason, None, str(exc))
        return await self._terminal(
            TaskStatus.SUCCEEDED,
            TerminationReason.AGENT_FINISH,
            final_message,
            None,
            artifact_available=True,
        )

    async def _terminal_cancelled(self) -> AgentRunOutcome:
        return await self._terminal(
            TaskStatus.CANCELLED, TerminationReason.CANCELLED_BY_USER, None, None
        )

    async def _terminal(
        self,
        status: TaskStatus,
        reason: TerminationReason,
        final_message: str | None,
        error: str | None,
        *,
        artifact_available: bool = False,
    ) -> AgentRunOutcome:
        """按"停止确认优先"收口（D4）：环境确认停止后才发布公开终态。

        - stop 成功：正常发布。
        - stop 失败、强制销毁确认：立即发布——非成功意图保留原始终止原因
          并附加清理诊断；成功意图因收口不洁降级 failed/cleanup_error。
        - 双失败、状态未确认：转入内部 cleanup_pending，不写终态、不发
          task.terminal，返回 CleanupPending 交平台清理器重试确认。
        """
        assert self._state is not None
        try:
            await self._stop_sandbox()
        except XirangError as stop_exc:
            try:
                await self._force_destroy()
            except XirangError as destroy_exc:
                return await self._defer_termination(
                    status,
                    reason,
                    final_message,
                    error,
                    artifact_available,
                    stop_exc,
                    destroy_exc,
                )
            diag = f"sandbox stop failed ({stop_exc}); container force-destroyed"
            status, reason, final_message, error = self._dirty_stop_policy(
                status, reason, final_message, error, diag
            )
        return await self._publish_terminal(
            status, reason, final_message, error, artifact_available
        )

    @staticmethod
    def _dirty_stop_policy(
        status: TaskStatus,
        reason: TerminationReason,
        final_message: str | None,
        error: str | None,
        diag: str,
    ) -> tuple[TaskStatus, TerminationReason, str | None, str | None]:
        """停止异常但环境已确认停止时的发布语义（D4）。"""
        if status is TaskStatus.SUCCEEDED:
            # 成功是质量承诺：收口不洁降级 cleanup_error，原始意图入诊断。
            merged = f"original termination was {status.value}/{reason.value}; {diag}"
            merged = f"{error}; {merged}" if error else merged
            return TaskStatus.FAILED, TerminationReason.CLEANUP_ERROR, None, merged
        # 非成功意图保留原始终止原因，信息量优先。
        return status, reason, final_message, f"{error}; {diag}" if error else diag

    async def _defer_termination(
        self,
        status: TaskStatus,
        reason: TerminationReason,
        final_message: str | None,
        error: str | None,
        artifact_available: bool,
        stop_exc: XirangError,
        destroy_exc: XirangError,
    ) -> CleanupPending:
        """双失败：环境状态未确认，终态延迟发布（不伪装成已终止）。"""
        assert self._state is not None
        diag = (
            f"sandbox stop failed ({stop_exc}); force destroy failed ({destroy_exc}): "
            "environment state unconfirmed, termination deferred to platform cleanup"
        )
        if status is TaskStatus.SUCCEEDED:
            diag = f"original termination was {status.value}/{reason.value}; {diag}"
            status, reason, final_message = (
                TaskStatus.FAILED,
                TerminationReason.CLEANUP_ERROR,
                None,
            )
        error = f"{error}; {diag}" if error else diag
        pending = CleanupPending(
            intended_status=status,
            intended_reason=reason,
            final_message=final_message,
            error=error,
            artifact_available=artifact_available,
        )
        self._pending = pending
        await self._state.enter_cleanup_pending()
        # 公开状态保持 running + termination_pending，不写终态、不发终态事件。
        await self._save_snapshot(
            TaskStatus.RUNNING,
            None,
            None,
            error,
            artifact_available,
            termination_pending=True,
        )
        return pending

    @property
    def has_pending_termination(self) -> bool:
        """是否存在待确认的延迟终态（关闭路径对账用）。"""
        return self._pending is not None

    async def resolve_pending_termination(self) -> AgentRunOutcome:
        """平台清理器重试入口：环境停止确认后发布延迟终态。"""
        pending = self._pending
        if pending is None:
            raise RuntimeError("没有待确认的延迟终态")
        try:
            await self._stop_sandbox()
        except XirangError:
            try:
                await self._force_destroy()
            except XirangError:
                return pending  # 仍未确认：保持 cleanup_pending
        self._pending = None
        return await self._publish_terminal(
            pending.intended_status,
            pending.intended_reason,
            pending.final_message,
            pending.error,
            pending.artifact_available,
        )

    async def publish_pending_after_external_stop(self) -> AgentRunResult | None:
        """环境已由外部（关闭兜底强删）确认停止后发布延迟终态。

        关闭路径强删容器成功即证明环境已停止，此时不应再让任务停留在
        cleanup_pending。仅在确有待确认延迟终态时发布，且只发布一次。
        """
        pending = self._pending
        if pending is None:
            return None
        self._sandbox_stopped = True
        self._pending = None
        return await self._publish_terminal(
            pending.intended_status,
            pending.intended_reason,
            pending.final_message,
            pending.error,
            pending.artifact_available,
        )

    async def _publish_terminal(
        self,
        status: TaskStatus,
        reason: TerminationReason,
        final_message: str | None,
        error: str | None,
        artifact_available: bool,
    ) -> AgentRunResult:
        """环境已确认停止后的终态发布：写状态、发唯一终态事件、存快照。"""
        assert self._state is not None
        if not await self._state.set_terminal(status, reason):
            # 终态已被并发路径写入：不重复发布终态事件与快照（写入者负责发布）。
            assert self._state.termination_reason is not None
            return AgentRunResult(
                status=self._state.status,
                termination_reason=self._state.termination_reason,
                final_message=None,
                error=error,
                artifact_available=artifact_available,
            )
        await self._emit(
            EventType.TASK_TERMINAL,
            TaskTerminalPayload(
                status=status,
                termination_reason=reason,
                final_message=final_message,
                usage=self._budget.usage(),
                artifact_available=artifact_available,
            ),
        )
        await self._save_snapshot(status, reason, final_message, error, artifact_available)
        return AgentRunResult(
            status=status,
            termination_reason=reason,
            final_message=final_message,
            error=error,
            artifact_available=artifact_available,
        )

    async def _stop_sandbox(self) -> None:
        """请求停止沙箱；只有 stop 成功返回才视为已停止（幂等）。"""
        if self._sandbox_id is None or self._sandbox_stopped:
            return
        await self._sandbox.stop(self._sandbox_id)
        self._sandbox_stopped = True

    async def _force_destroy(self) -> None:
        """停止失败后的升级手段：强制销毁容器（D9/D12），成功即视为已停止。"""
        assert self._sandbox_id is not None
        await self._sandbox.remove(self._sandbox_id)
        self._sandbox_stopped = True

    # ---- 事件与快照 ---------------------------------------------------

    def _default_event_id(self) -> int:
        value = self._next_event_id
        self._next_event_id += 1
        return value

    async def _emit(self, event_type: EventType, payload: EventPayload) -> None:
        assert self._task_id is not None
        event_id = self._event_ids()
        event = Event(
            event_id=event_id,
            task_id=self._task_id,
            type=event_type,
            timestamp=self._now(),
            payload=payload,
        )
        self._last_event_id = event_id
        # EventLog 追加是强制的（失败为平台错误）；广播尽力而为——
        # 实时订阅者丢失可凭 EventLog 与 Last-Event-ID 重连回放（D10）。
        await self._store.append_event(event)
        with contextlib.suppress(Exception):
            await self._events.emit(event)

    async def _emit_action(
        self,
        tool: str,
        arguments: str,
        tool_call_id: str | None = None,
        provider_tool_call_id: str | None = None,
    ) -> None:
        limit = self._config.observation_projection_max_chars
        await self._emit(
            EventType.AGENT_ACTION,
            AgentActionPayload(
                iteration=self._budget.iterations,
                tool=tool,
                arguments=arguments[:limit],
                tool_call_id=tool_call_id,
                provider_tool_call_id=provider_tool_call_id,
            ),
        )

    async def _emit_observation(
        self, observation: Observation, *, content: str | None = None
    ) -> None:
        # finish_accepted 等平台生成的 Observation 直接给定 content；bash/错误
        # Observation 走投影截断。
        content = content if content is not None else self._context.project_observation(observation)
        await self._emit(
            EventType.TOOL_OBSERVATION,
            ToolObservationPayload(
                tool_call_id=observation.tool_call_id,
                status=observation.status,
                exit_code=observation.exit_code,
                truncated=observation.truncated,
                content=content,
            ),
        )

    async def _emit_budget(self) -> None:
        usage = self._budget.usage()
        await self._emit(
            EventType.BUDGET_UPDATED,
            BudgetUpdatedPayload(
                iterations=usage.iterations,
                prompt_tokens=usage.prompt_tokens,
                completion_tokens=usage.completion_tokens,
                elapsed_ms=usage.elapsed_ms,
            ),
        )

    async def _save_snapshot(
        self,
        status: TaskStatus,
        reason: TerminationReason | None,
        final_message: str | None,
        error: str | None,
        artifact_available: bool,
        *,
        termination_pending: bool = False,
    ) -> None:
        assert self._task_id is not None
        finished = status is not TaskStatus.RUNNING
        await self._store.save(
            TaskSnapshot(
                task_id=self._task_id,
                status=status,
                created_at=self._created_at or "",
                started_at=self._started_at,
                finished_at=self._now() if finished else None,
                final_message=final_message,
                termination_reason=reason,
                error=error,
                usage=self._budget.usage(),
                artifact_available=artifact_available,
                last_event_id=self._last_event_id,
                termination_pending=termination_pending,
                run_metadata=self._run_metadata,
                provider_profile=self._provider_profile,
            )
        )
