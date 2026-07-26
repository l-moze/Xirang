"""可编程 Fake Sandbox（实现 M0 `SandboxBackend` 端口，仅测试使用）。"""

from __future__ import annotations

import asyncio
import io
import tarfile
from collections import deque
from dataclasses import dataclass
from pathlib import Path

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
        self.remove_error: Exception | None = None  # 设置后 remove() 同样失败
        self.injected: list[tuple[str, list[str]]] = []
        self.workspace_files: dict[str, bytes] = {}  # get_workspace 的导出内容
        self.export_error: Exception | None = None  # 设置后 get_workspace 失败
        self.create_gate: asyncio.Event | None = None  # 设置后 create 阻塞直到放行
        self.create_started = asyncio.Event()
        self.managed_purged = 0
        self._stop_event = asyncio.Event()

    def program(self, *items: Observation | Exception | BlockUntilStop) -> None:
        self._script.extend(items)

    async def create(self, task_id: str) -> str:
        self.created.append(task_id)
        self.create_started.set()
        if self.create_gate is not None:
            await self.create_gate.wait()
        return f"sandbox-{task_id}"

    async def remove_managed(self) -> int:
        """记录启动遗留回收调用（D13）。"""
        self.managed_purged += 1
        return 0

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
        if self.remove_error is not None:
            raise self.remove_error
        self._stop_event.set()  # 强制销毁同样解除阻塞中的 exec

    async def put_workspace(self, sandbox_id: str, tar_path: Path) -> None:
        """记录注入的成员名，模拟复制进 /workspace。"""
        with tarfile.open(tar_path) as tar:
            names = [m.name for m in tar.getmembers()]
        self.injected.append((sandbox_id, names))

    async def get_workspace(self, sandbox_id: str, tar_path: Path) -> None:
        """按 `workspace_files` 生成带 workspace/ 前缀的导出 tar。"""
        if self.export_error is not None:
            raise self.export_error
        with tarfile.open(tar_path, "w") as tar:
            root = tarfile.TarInfo("workspace")
            root.type = tarfile.DIRTYPE
            tar.addfile(root)
            for name, data in self.workspace_files.items():
                info = tarfile.TarInfo(f"workspace/{name}")
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
