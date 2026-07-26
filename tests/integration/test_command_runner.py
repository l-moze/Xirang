"""command_runner 行为集成测试（design D9/D12）。"""

from __future__ import annotations

import pytest

from xirang.contracts.status import ObservationStatus
from xirang.sandbox.backend import DockerSandboxBackend

pytestmark = pytest.mark.docker


class TestRunnerEnvelope:
    async def test_ok_command(self, backend: DockerSandboxBackend, sandbox: str) -> None:
        obs = await backend.exec(sandbox, "c1", "echo hello")
        assert obs.tool_call_id == "c1"
        assert obs.status is ObservationStatus.OK
        assert obs.exit_code == 0
        assert obs.stdout == "hello\n"
        assert obs.truncated is False
        assert obs.duration_ms >= 0

    async def test_nonzero_exit_is_error_observation(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        obs = await backend.exec(sandbox, "c1", "echo oops >&2; exit 7")
        assert obs.status is ObservationStatus.ERROR
        assert obs.exit_code == 7
        assert "oops" in obs.stderr

    async def test_timeout_kills_process_group(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        obs = await backend.exec(sandbox, "c1", "sleep 60")
        assert obs.status is ObservationStatus.TIMED_OUT
        assert obs.exit_code is None
        assert obs.duration_ms >= 10_000  # command_timeout_seconds=10
        # 超时后容器仍可用（单命令超时不结束任务，D12）。
        follow_up = await backend.exec(sandbox, "c2", "echo alive")
        assert follow_up.status is ObservationStatus.OK

    async def test_output_limit_truncates_and_terminates(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        obs = await backend.exec(sandbox, "c1", "yes xirang")
        assert obs.status is ObservationStatus.OUTPUT_LIMIT_EXCEEDED
        assert obs.truncated is True
        assert len(obs.stdout.encode()) + len(obs.stderr.encode()) <= 64 * 1024

    async def test_background_stragglers_are_reaped(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        obs = await backend.exec(sandbox, "c1", "sleep 300 & echo spawned")
        assert obs.status is ObservationStatus.OK
        # 进程组终止后不残留后台进程。
        check = await backend.exec(sandbox, "c2", "pgrep -f 'sleep 300' || echo none")
        assert "none" in check.stdout

    async def test_shell_is_stateless_and_cwd_is_workspace(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        await backend.exec(sandbox, "c1", "cd /tmp && export MARKER=1")
        obs = await backend.exec(sandbox, "c2", "pwd && echo v=${MARKER:-unset}")
        assert obs.stdout == "/workspace\nv=unset\n"
