"""沙箱隔离配置集成测试（design D8，spec 安全边界/通用标准）。"""

from __future__ import annotations

import contextlib

import pytest

from xirang.contracts.exceptions import SandboxError
from xirang.contracts.status import ObservationStatus
from xirang.sandbox.backend import DockerSandboxBackend

pytestmark = pytest.mark.docker


class TestIsolation:
    async def test_runs_as_non_root_uid(self, backend: DockerSandboxBackend, sandbox: str) -> None:
        obs = await backend.exec(sandbox, "c1", "id -u; id -g")
        assert obs.stdout == "10001\n10001\n"

    async def test_root_filesystem_readonly(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        obs = await backend.exec(sandbox, "c1", "touch /etc/pwned")
        assert obs.status is ObservationStatus.ERROR
        assert obs.exit_code != 0

    async def test_workspace_and_tmp_writable(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        obs = await backend.exec(sandbox, "c1", "echo a > /workspace/a.txt && echo b > /tmp/b.txt")
        assert obs.status is ObservationStatus.OK

    async def test_workspace_tmpfs_size_enforced(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        # 32MiB 上限：写 64MiB 必须失败（自检兜底：无法限制容量则此测试失败）。
        obs = await backend.exec(sandbox, "c1", "dd if=/dev/zero of=/workspace/big bs=1M count=64")
        assert obs.status is ObservationStatus.ERROR
        assert obs.exit_code != 0

    async def test_no_network(self, backend: DockerSandboxBackend, sandbox: str) -> None:
        obs = await backend.exec(
            sandbox,
            "c1",
            "python3 -c \"import socket; socket.getaddrinfo('example.com', 443)\"",
        )
        assert obs.status is ObservationStatus.ERROR
        # 除 loopback 外无网络接口。
        interfaces = await backend.exec(sandbox, "c2", "ls /sys/class/net")
        assert interfaces.stdout.split() == ["lo"]

    async def test_pids_limit_enforced(self, backend: DockerSandboxBackend, sandbox: str) -> None:
        obs = await backend.exec(
            sandbox,
            "c1",
            'python3 -c "\nimport subprocess\nprocs = []\ntry:\n'
            "    for i in range(200):\n"
            "        procs.append(subprocess.Popen(['sleep', '30']))\n"
            "    print('no-limit')\n"
            "except (BlockingIOError, OSError):\n"
            "    print('blocked')\n"
            'for p in procs:\n    p.kill()\n"',
        )
        assert "blocked" in obs.stdout

    async def test_two_sandboxes_do_not_share_workspace(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        other = await backend.create("itest-task-b")
        try:
            await backend.exec(sandbox, "c1", "echo secret > /workspace/secret.txt")
            obs = await backend.exec(other, "c2", "cat /workspace/secret.txt")
            assert obs.status is ObservationStatus.ERROR
            assert "secret" not in obs.stdout
        finally:
            with contextlib.suppress(SandboxError):
                await backend.remove(other)
