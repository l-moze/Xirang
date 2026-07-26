"""根级共享 fixtures：Docker 沙箱后端与配置（integration 与 e2e 共用）。

需要本机 Docker 与已构建的沙箱镜像；不可用时按 `XIRANG_REQUIRE_DOCKER`
决定 skip（默认）或 fail（显式要求 Docker 的复核运行）。
"""

from __future__ import annotations

import contextlib
import os
from collections.abc import AsyncIterator
from dataclasses import replace

import pytest

from xirang.config import MIB, XirangConfig
from xirang.contracts.exceptions import SandboxError
from xirang.sandbox.backend import DockerSandboxBackend, validate_sandbox_environment


@pytest.fixture(scope="session")
def docker_config() -> XirangConfig:
    # 缩短单命令超时、收小 tmpfs，让超时/容量用例快速可验证。
    return replace(
        XirangConfig(),
        command_timeout_seconds=10,
        sandbox_workspace_tmpfs_bytes=32 * MIB,
        sandbox_tmp_tmpfs_bytes=8 * MIB,
        sandbox_instance_id="xirang-itest",
    )


@pytest.fixture(scope="session")
def backend(docker_config: XirangConfig) -> DockerSandboxBackend:
    try:
        validate_sandbox_environment(docker_config)
    except SandboxError as exc:
        if os.environ.get("XIRANG_REQUIRE_DOCKER") == "1":
            pytest.fail(f"XIRANG_REQUIRE_DOCKER=1 但 Docker 环境不可用：{exc}")
        pytest.skip(f"Docker 环境不可用：{exc}")
    return DockerSandboxBackend(docker_config)


@pytest.fixture
async def sandbox(backend: DockerSandboxBackend) -> AsyncIterator[str]:
    sandbox_id = await backend.create("itest-task")
    yield sandbox_id
    with contextlib.suppress(SandboxError):
        await backend.remove(sandbox_id)
