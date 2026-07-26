"""容器标签、停止确认与清理幂等集成测试（design D8/D9/D13）。"""

from __future__ import annotations

from dataclasses import replace

import docker
import pytest

from xirang.config import XirangConfig
from xirang.sandbox.backend import (
    INSTANCE_LABEL,
    MANAGED_LABEL,
    TASK_ID_LABEL,
    DockerSandboxBackend,
)

pytestmark = pytest.mark.docker


def container_status(sandbox_id: str) -> str | None:
    client = docker.from_env()
    try:
        return str(client.containers.get(sandbox_id).status)
    except docker.errors.NotFound:
        return None


class TestLabelsAndLifecycle:
    async def test_managed_labels_present(
        self, backend: DockerSandboxBackend, sandbox: str, docker_config: XirangConfig
    ) -> None:
        client = docker.from_env()
        labels = client.containers.get(sandbox).labels
        assert labels[MANAGED_LABEL] == "true"
        assert labels[TASK_ID_LABEL] == "itest-task"
        assert labels[INSTANCE_LABEL] == docker_config.sandbox_instance_id

    async def test_stop_confirms_container_stopped(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        assert container_status(sandbox) == "running"
        await backend.stop(sandbox)
        # stop() 成功返回 = 容器已确认停止（强契约，M1 审计闭合项）。
        assert container_status(sandbox) == "exited"

    async def test_stop_is_idempotent(self, backend: DockerSandboxBackend, sandbox: str) -> None:
        await backend.stop(sandbox)
        await backend.stop(sandbox)  # 已停止不报错
        await backend.remove(sandbox)
        await backend.stop(sandbox)  # 已删除视为已停止

    async def test_stop_unknown_container_is_confirmed_stopped(
        self, backend: DockerSandboxBackend
    ) -> None:
        await backend.stop("deadbeef" * 8)

    async def test_remove_is_idempotent_and_confirmed(
        self, backend: DockerSandboxBackend, sandbox: str
    ) -> None:
        await backend.remove(sandbox)
        assert container_status(sandbox) is None
        await backend.remove(sandbox)  # 再次删除不报错
        await backend.remove("deadbeef" * 8)

    async def test_remove_managed_purges_leftovers(self, backend: DockerSandboxBackend) -> None:
        leftover = await backend.create("itest-leftover")
        removed = await backend.remove_managed()
        assert removed >= 1
        assert container_status(leftover) is None

    async def test_remove_managed_includes_previous_instance(
        self, backend: DockerSandboxBackend, docker_config: XirangConfig
    ) -> None:
        legacy_backend = DockerSandboxBackend(
            replace(docker_config, sandbox_instance_id="xirang-legacy-instance")
        )
        leftover = await legacy_backend.create("itest-legacy-leftover")
        try:
            removed = await backend.remove_managed()
            assert removed >= 1
            assert container_status(leftover) is None
        finally:
            await legacy_backend.remove(leftover)
