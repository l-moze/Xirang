"""任务状态机与竞态控制测试（design D4）。"""

from __future__ import annotations

import pytest

from xirang.agent.state import TaskState
from xirang.contracts.status import TaskPhase, TaskStatus, TerminationReason


async def started_state() -> TaskState:
    state = TaskState("t1")
    await state.start()
    return state


class TestTransitions:
    async def test_start_moves_to_running(self) -> None:
        state = await started_state()
        assert state.status is TaskStatus.RUNNING
        assert state.phase is TaskPhase.EXECUTING

    async def test_start_twice_rejected(self) -> None:
        state = await started_state()
        with pytest.raises(RuntimeError):
            await state.start()


class TestFinishCancelRace:
    async def test_finalize_then_cancel_rejected(self) -> None:
        state = await started_state()
        assert await state.begin_finalize() is True
        assert await state.request_cancel() is False
        assert state.cancel_requested is False

    async def test_cancel_then_finalize_rejected(self) -> None:
        state = await started_state()
        assert await state.request_cancel() is True
        assert await state.begin_finalize() is False

    async def test_cancel_is_idempotent(self) -> None:
        state = await started_state()
        assert await state.request_cancel() is True
        assert await state.request_cancel() is False
        assert state.cancel_requested is True


class TestTerminal:
    async def test_terminal_immutable(self) -> None:
        state = await started_state()
        assert await state.set_terminal(TaskStatus.CANCELLED, TerminationReason.CANCELLED_BY_USER)
        assert not await state.set_terminal(TaskStatus.SUCCEEDED, TerminationReason.AGENT_FINISH)
        assert state.status is TaskStatus.CANCELLED
        assert state.termination_reason is TerminationReason.CANCELLED_BY_USER

    async def test_terminal_rejects_non_terminal_status(self) -> None:
        state = await started_state()
        with pytest.raises(ValueError):
            await state.set_terminal(TaskStatus.RUNNING, TerminationReason.AGENT_FINISH)

    async def test_no_cancel_after_terminal(self) -> None:
        state = await started_state()
        await state.set_terminal(TaskStatus.FAILED, TerminationReason.INTERNAL_ERROR)
        assert await state.request_cancel() is False
