"""exec 断线与 Runner 失效处理集成测试（design D9）。"""

from __future__ import annotations

import asyncio

import pytest

from tests.integration.test_sandbox_cleanup import container_status
from xirang.contracts.exceptions import SandboxError
from xirang.sandbox.backend import DockerSandboxBackend

pytestmark = pytest.mark.docker


class TestExecDisconnect:
    async def test_exec_on_removed_container_raises_sandbox_error(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        await backend.remove(sandbox)
        with pytest.raises(SandboxError):
            await backend.exec(sandbox, "c1", "echo hi")

    async def test_container_killed_mid_exec_destroys_and_raises(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        exec_task = asyncio.create_task(backend.exec(sandbox, "c1", "sleep 8"))
        await asyncio.sleep(1.0)  # 让 exec 真正开始
        await backend.remove(sandbox)  # 模拟容器在 exec 中途消失/断线
        with pytest.raises(SandboxError):
            await exec_task
        assert container_status(sandbox) is None  # 容器已销毁，无残留

    async def test_runner_killed_mid_exec_is_platform_error(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        # 命令杀死自己的父进程（Runner）：Runner 非零退出 → 平台错误并销毁容器。
        with pytest.raises(SandboxError):
            await backend.exec(sandbox, "c1", "kill -9 $PPID; sleep 2")
        assert container_status(sandbox) is None
