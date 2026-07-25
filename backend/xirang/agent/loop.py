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
from xirang.agent.prompt import SYSTEM_PROMPT
from xirang.agent.state import TaskState
from xirang.config import XirangConfig
from xirang.contracts.events import (
    AgentActionPayload,
    BudgetUpdatedPayload,
    Event,
    EventPayload,
    EventType,
    Observation,
    TaskCancellingPayload,
    TaskStartedPayload,
    TaskTerminalPayload,
    ToolObservationPayload,
)
from xirang.contracts.exceptions import SandboxError, XirangError
from xirang.contracts.ports import (
    EventSink,
    LLMAdapter,
    SandboxBackend,
    TaskSnapshot,
    TaskStore,
    WorkspaceStore,
)
from xirang.contracts.status import ObservationStatus, TaskStatus, TerminationReason
from xirang.tools.dispatcher import (
    BashAction,
    FinishAction,
    InvalidResponse,
    NoToolCall,
    ToolDispatcher,
)
from xirang.tools.schemas import TOOL_SCHEMAS

_CORRECTIVE_MESSAGE = (
    "Your last response contained no tool call. Plain text never completes "
    "the task. Respond with exactly one tool call: `bash` to act, or "
    "`finish` to submit the final result."
)


def _default_now() -> str:
    return datetime.now(UTC).isoformat()


@dataclass(frozen=True, slots=True)
class AgentRunResult:
    """一次任务执行的终态结果。"""

    status: TaskStatus
    termination_reason: TerminationReason
    final_message: str | None
    error: str | None
    artifact_available: bool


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
    ) -> None:
        self._config = config
        self._llm = llm
        self._sandbox = sandbox
        self._workspace = workspace
        self._store = store
        self._events = events
        self._clock = clock
        self._now = now
        self._next_event_id = first_event_id
        self._dispatcher = ToolDispatcher(sandbox)
        self._context = ContextBuilder(config)
        self._budget = BudgetTracker(config, clock)  # run() 开始时重建以对齐起始时刻
        self._state: TaskState | None = None
        self._task_id: str | None = None
        self._sandbox_id: str | None = None
        self._sandbox_stopped = False
        self._created_at: str | None = None
        self._started_at: str | None = None

    async def cancel(self) -> bool:
        """请求取消；接受时记录取消事件并请求停止沙箱执行。"""
        state = self._state
        if state is None:
            return False
        accepted = await state.request_cancel()
        if accepted:
            await self._emit(EventType.TASK_CANCELLING, TaskCancellingPayload())
            # 尽力请求停止；失败不在此升级——终态路径会重试并在仍失败时
            # 以 cleanup_error 收口，绝不把"停止失败"当成"已停止"。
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
    ) -> AgentRunResult:
        """执行任务直至终态；沙箱由调用方创建并传入。"""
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

    async def _loop(self, task_text: str) -> AgentRunResult:
        assert self._state is not None
        state = self._state
        budget = self._budget
        dead_loop = DeadLoopDetector(self._config.dead_loop_threshold)
        transactions: list[Transaction] = []

        while True:
            if state.cancel_requested:
                return await self._terminal_cancelled()

            blocked = budget.check_before_llm_call()
            if blocked is not None:
                return await self._terminal(TaskStatus.LIMIT_EXCEEDED, blocked, None, None)

            messages = self._context.build(
                SYSTEM_PROMPT, task_text, budget.remaining_summary(), transactions
            )
            result = await self._llm.complete(messages, TOOL_SCHEMAS)
            budget.record_llm_usage(result.prompt_tokens, result.completion_tokens)
            await self._emit_budget()

            if state.cancel_requested:
                return await self._terminal_cancelled()

            assistant_message = dict(result.message)
            parsed = self._dispatcher.parse(assistant_message)

            if isinstance(parsed, NoToolCall):
                await self._emit_action("none", parsed.content)
                transactions.append(
                    Transaction(
                        messages=[
                            assistant_message,
                            {"role": "user", "content": _CORRECTIVE_MESSAGE},
                        ]
                    )
                )
                continue

            if isinstance(parsed, InvalidResponse):
                transaction = Transaction(messages=[assistant_message])
                fingerprint_parts: list[str] = []
                for call in parsed.calls:
                    await self._emit_action(call.tool, call.raw_arguments)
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
                    transaction.messages.append(
                        {
                            "role": "tool",
                            "tool_call_id": call.tool_call_id,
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
                await self._emit_action("finish", parsed.raw_arguments)
                if not await state.begin_finalize():
                    # 与取消的竞争中失败：取消先到者获胜。
                    return await self._terminal_cancelled()
                return await self._finalize_success(parsed.result)

            # 有效 bash 行动
            action: BashAction = parsed
            blocked = budget.check_before_tool_call()
            if blocked is not None:
                return await self._terminal(TaskStatus.LIMIT_EXCEEDED, blocked, None, None)
            await self._emit_action("bash", action.raw_arguments)
            observation = await self._exec_with_cancel(action)
            await self._emit_observation(observation)
            if observation.status is ObservationStatus.CANCELLED:
                return await self._terminal_cancelled()
            transactions.append(
                Transaction(
                    messages=[
                        assistant_message,
                        {
                            "role": "tool",
                            "tool_call_id": action.tool_call_id,
                            "content": self._context.project_observation(observation),
                        },
                    ]
                )
            )
            if dead_loop.record(action_fingerprint("bash", action.raw_arguments, observation)):
                return await self._terminal(
                    TaskStatus.LIMIT_EXCEEDED, TerminationReason.DEAD_LOOP, None, None
                )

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
            # 取消先到：请求停止沙箱；只有停止确认成功才继续等待执行退出。
            try:
                await self._stop_sandbox()
            except XirangError as exc:
                # 无法确认执行已停止：不得无限等待，也不得伪造 Observation，
                # 按平台错误收口（终态路径会再次尝试停止并升级 cleanup_error）。
                exec_task.cancel()
                with contextlib.suppress(asyncio.CancelledError, SandboxError):
                    await exec_task
                raise SandboxError(f"cannot confirm sandbox stopped after cancel: {exc}") from exc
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

    async def _finalize_success(self, final_message: str) -> AgentRunResult:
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

    async def _terminal_cancelled(self) -> AgentRunResult:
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
    ) -> AgentRunResult:
        """公开终态：环境确认停止后才写终态；停止失败升级为 cleanup_error。"""
        assert self._state is not None
        try:
            await self._stop_sandbox()
        except XirangError as exc:
            # 不得在无法确认环境已停止时公开原终态：按平台清理失败收口，
            # 保留原始终止信息供诊断。真实环境的强制销毁与兜底重试属 M2/M4。
            stop_error = f"sandbox stop failed: {exc}"
            error = (
                f"{error}; {stop_error}"
                if error
                else (f"original termination was {status.value}/{reason.value}; {stop_error}")
            )
            status = TaskStatus.FAILED
            reason = TerminationReason.CLEANUP_ERROR
            final_message = None
        await self._state.set_terminal(status, reason)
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

    # ---- 事件与快照 ---------------------------------------------------

    async def _emit(self, event_type: EventType, payload: EventPayload) -> None:
        assert self._task_id is not None
        event = Event(
            event_id=self._next_event_id,
            task_id=self._task_id,
            type=event_type,
            timestamp=self._now(),
            payload=payload,
        )
        self._next_event_id += 1
        await self._store.append_event(event)
        await self._events.emit(event)

    async def _emit_action(self, tool: str, arguments: str) -> None:
        limit = self._config.observation_projection_max_chars
        await self._emit(
            EventType.AGENT_ACTION,
            AgentActionPayload(
                iteration=self._budget.iterations,
                tool=tool,
                arguments=arguments[:limit],
            ),
        )

    async def _emit_observation(self, observation: Observation) -> None:
        content = self._context.project_observation(observation)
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
                last_event_id=self._next_event_id - 1,
            )
        )
