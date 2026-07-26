"""Workspace × Docker Sandbox 端到端测试（M3↔M2 衔接，需 Docker）。"""

from __future__ import annotations

import zipfile
from dataclasses import replace
from pathlib import Path

import pytest

from tests.fixtures.fake_llm import FakeLLMAdapter, bash_response, finish_response
from tests.fixtures.fake_runtime import MemoryTaskStore, RecordingEventSink
from tests.fixtures.zip_builder import ZipEntry, build_zip
from xirang.agent.loop import AgentRunner
from xirang.config import XirangConfig
from xirang.contracts.status import ObservationStatus, TaskStatus, TerminationReason
from xirang.sandbox.backend import DockerSandboxBackend
from xirang.workspace.store import LocalWorkspaceStore

pytestmark = pytest.mark.docker


@pytest.fixture
def store(
    docker_config: XirangConfig, backend: DockerSandboxBackend, tmp_path: Path
) -> LocalWorkspaceStore:
    return LocalWorkspaceStore(
        docker_config,
        backend,
        staging_root=tmp_path / "staging",
        artifacts_root=tmp_path / "artifacts",
    )


class TestTransferFailureCleanup:
    """归档传输失败必须销毁容器，不留残余 exec/容器（审计 P1/P2）。"""

    async def test_put_on_stopped_container_destroys(
        self,
        store: LocalWorkspaceStore,
        backend: DockerSandboxBackend,
        sandbox: str,
        tmp_path: Path,
    ) -> None:
        from tests.integration.test_sandbox_cleanup import container_status
        from xirang.contracts.exceptions import SandboxError

        build_zip(tmp_path / "up.zip", [ZipEntry("a.txt", b"x")])
        await store.stage("itest-task", tmp_path / "up.zip")
        await backend.stop(sandbox)
        with pytest.raises(SandboxError):
            await store.inject("itest-task", sandbox)
        assert container_status(sandbox) is None  # 传输失败 → 容器已销毁

    async def test_get_on_stopped_container_destroys_and_no_stale_artifact(
        self,
        store: LocalWorkspaceStore,
        backend: DockerSandboxBackend,
        sandbox: str,
    ) -> None:
        from tests.integration.test_sandbox_cleanup import container_status
        from xirang.contracts.exceptions import SandboxError

        await store.stage("itest-task", None)
        await backend.stop(sandbox)
        with pytest.raises(SandboxError):
            await store.export("itest-task", sandbox)
        assert container_status(sandbox) is None
        assert store.artifact_path("itest-task") is None


class TestInjectExportRoundtrip:
    async def test_inject_visible_and_writable_in_container(
        self,
        store: LocalWorkspaceStore,
        backend: DockerSandboxBackend,
        sandbox: str,
        tmp_path: Path,
    ) -> None:
        build_zip(
            tmp_path / "up.zip",
            [ZipEntry("src/", is_dir=True), ZipEntry("src/app.py", b"print('injected')\n")],
        )
        await store.stage("itest-task", tmp_path / "up.zip")
        await store.inject("itest-task", sandbox)
        obs = await backend.exec(sandbox, "c1", "python3 src/app.py")
        assert obs.status is ObservationStatus.OK
        assert obs.stdout == "injected\n"
        # 注入内容对沙箱用户可写（uid 10001 属主）。
        obs = await backend.exec(sandbox, "c2", "echo more >> src/app.py && cat src/app.py")
        assert obs.status is ObservationStatus.OK

    async def test_export_contains_agent_changes(
        self,
        store: LocalWorkspaceStore,
        backend: DockerSandboxBackend,
        sandbox: str,
    ) -> None:
        await store.stage("itest-task", None)
        await backend.exec(sandbox, "c1", "mkdir -p out && echo result > out/r.txt")
        artifact = await store.export("itest-task", sandbox)
        with zipfile.ZipFile(artifact) as zf:
            assert "out/r.txt" in zf.namelist()
            assert zf.read("out/r.txt") == b"result\n"

    async def test_symlink_created_by_agent_not_exported(
        self,
        store: LocalWorkspaceStore,
        backend: DockerSandboxBackend,
        sandbox: str,
    ) -> None:
        await store.stage("itest-task", None)
        await backend.exec(sandbox, "c1", "ln -s /etc/passwd leak && echo safe > safe.txt")
        artifact = await store.export("itest-task", sandbox)
        with zipfile.ZipFile(artifact) as zf:
            assert "safe.txt" in zf.namelist()
            assert "leak" not in zf.namelist()


class TestAgentWorkspaceLoop:
    async def test_full_loop_with_real_export(
        self,
        docker_config: XirangConfig,
        backend: DockerSandboxBackend,
        sandbox: str,
        store: LocalWorkspaceStore,
    ) -> None:
        await store.stage("itest-agent", None)
        runner = AgentRunner(
            config=docker_config,
            llm=FakeLLMAdapter(
                [
                    bash_response("echo xirang > hello.txt", call_id="c1"),
                    finish_response("wrote hello.txt"),
                ]
            ),
            sandbox=backend,
            workspace=store,
            store=MemoryTaskStore(),
            events=RecordingEventSink(),
        )
        result = await runner.run("itest-agent", "write hello.txt", sandbox)
        assert result.status is TaskStatus.SUCCEEDED
        assert result.artifact_available is True
        artifact = store.artifact_path("itest-agent")
        assert artifact is not None
        with zipfile.ZipFile(artifact) as zf:
            assert zf.read("hello.txt") == b"xirang\n"

    async def test_export_over_limit_fails_with_workspace_error(
        self,
        docker_config: XirangConfig,
        backend: DockerSandboxBackend,
        sandbox: str,
        tmp_path: Path,
    ) -> None:
        # 导出上限压到 64KiB：Agent 生成 1MiB 随机数据后 finish → 导出超限
        # → 任务 failed/workspace_error，产物不可用（D7/D12 与 M1 收口一致）。
        small_cap = replace(docker_config, artifact_zip_max_bytes=64 * 1024)
        store = LocalWorkspaceStore(
            small_cap,
            backend,
            staging_root=tmp_path / "s2",
            artifacts_root=tmp_path / "a2",
        )
        await store.stage("itest-big", None)
        runner = AgentRunner(
            config=small_cap,
            llm=FakeLLMAdapter(
                [
                    bash_response("head -c 1048576 /dev/urandom > big.bin", call_id="c1"),
                    finish_response("made big file"),
                ]
            ),
            sandbox=backend,
            workspace=store,
            store=MemoryTaskStore(),
            events=RecordingEventSink(),
        )
        result = await runner.run("itest-big", "make big file", sandbox)
        assert result.status is TaskStatus.FAILED
        assert result.termination_reason is TerminationReason.WORKSPACE_ERROR
        assert result.artifact_available is False
        assert store.artifact_path("itest-big") is None
