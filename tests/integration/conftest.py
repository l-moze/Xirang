"""Docker 集成测试局部 fixtures（`docker_config`/`backend` 提升至根 conftest）。"""

from __future__ import annotations

import contextlib
from collections.abc import AsyncIterator

import pytest

from xirang.contracts.exceptions import SandboxError
from xirang.sandbox.backend import DockerSandboxBackend


@pytest.fixture
async def sandbox(backend: DockerSandboxBackend) -> AsyncIterator[str]:
    sandbox_id = await backend.create("itest-task")
    yield sandbox_id
    with contextlib.suppress(SandboxError):
        await backend.remove(sandbox_id)
