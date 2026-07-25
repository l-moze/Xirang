"""可编程 Fake Sandbox（实现 M0 `SandboxBackend` 端口，仅测试使用）。"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass

from xirang.contracts.events import Observation
from xirang.contracts.exceptions import SandboxError
from xirang.contracts.status import ObservationStatus


@dataclass(frozen=True, slots=True)
class BlockUntilStop:
    """脚本项：exec 挂起直到 stop() 被调用，然后抛出 SandboxError。"""


def ok_observation(
    tool_call_id: str,
    stdout: str = "",
    stderr: str = "",
    exit_code: int = 0,
    status: ObservationStatus = ObservationStatus.OK,
    truncated: bool = False,
) -> Observation:
    return Observation(
        tool_call_id=tool_call_id,
        status=status,
        exit_code=exit_code,
        stdout=stdout,
        stderr=stderr,
        truncated=truncated,
        duration_ms=1,
    )


class FakeSandboxBackend:
    """按脚本返回 exec 结果；缺省回显命令。记录全部生命周期调用。"""

    def __init__(self) -> None:
        # 脚本项：Observation 模板（tool_call_id 会被替换）、异常或 BlockUntilStop。
        self._script: deque[Observation | Exception | BlockUntilStop] = deque()
        self.created: list[str] = []
        self.stopped: list[str] = []
        self.removed: list[str] = []
        self.exec_log: list[tuple[str, str, str]] = []
        self.stop_error: Exception | None = None  # 设置后 stop() 失败且不解除阻塞
        self._stop_event = asyncio.Event()

    def program(self, *items: Observation | Exception | BlockUntilStop) -> None:
        self._script.extend(items)

    async def create(self, task_id: str) -> str:
        self.created.append(task_id)
        return f"sandbox-{task_id}"

    async def exec(self, sandbox_id: str, tool_call_id: str, command: str) -> Observation:
        self.exec_log.append((sandbox_id, tool_call_id, command))
        if not self._script:
            return ok_observation(tool_call_id, stdout=f"ran: {command}")
        item = self._script.popleft()
        if isinstance(item, BlockUntilStop):
            await self._stop_event.wait()
            raise SandboxError("sandbox stopped while command was running")
        if isinstance(item, Exception):
            raise item
        return Observation(
            tool_call_id=tool_call_id,
            status=item.status,
            exit_code=item.exit_code,
            stdout=item.stdout,
            stderr=item.stderr,
            truncated=item.truncated,
            duration_ms=item.duration_ms,
        )

    async def stop(self, sandbox_id: str) -> None:
        self.stopped.append(sandbox_id)
        if self.stop_error is not None:
            raise self.stop_error
        self._stop_event.set()

    async def remove(self, sandbox_id: str) -> None:
        self.removed.append(sandbox_id)
