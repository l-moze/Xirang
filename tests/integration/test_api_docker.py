"""API × Docker 全链路验收（真实 AgentRunner+DockerSandbox+LocalWorkspace，Fake LLM）。"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import docker
import pytest

from tests.fixtures.fake_llm import bash_response, finish_response
from tests.integration.test_api_lifecycle import ApiHarness, running_client
from xirang.config import XirangConfig
from xirang.sandbox.backend import DockerSandboxBackend

pytestmark = pytest.mark.docker


class DockerApiHarness(ApiHarness):
    def __init__(self, tmp_path: Path, backend: DockerSandboxBackend) -> None:
        super().__init__(tmp_path)
        # 用真实 Docker 后端替换 Fake（组件在父类构造后重建）。
        from xirang.api.app import build_components

        self.docker_backend = backend
        self.components = build_components(
            self.config,
            llm_provider=self._provide_llm,
            sandbox=backend,
            staging_root=tmp_path / "staging",
            artifacts_root=tmp_path / "artifacts",
        )


class TestFullStack:
    async def test_hello_task_end_to_end(
        self, backend: DockerSandboxBackend, docker_config: XirangConfig, tmp_path: Path
    ) -> None:
        harness = DockerApiHarness(tmp_path, backend)
        harness.queue_script(
            [
                bash_response("echo xirang-full-stack > hello.txt", call_id="c1"),
                bash_response("cat hello.txt", call_id="c2"),
                finish_response("created hello.txt"),
            ]
        )
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "create hello.txt"})
            assert created.status_code == 202
            task_id = created.json()["task_id"]
            final = await harness.wait_terminal(client, task_id)
            assert final["status"] == "succeeded"
            assert final["artifact_available"] is True
            artifact = await client.get(f"/tasks/{task_id}/artifacts/workspace.zip")
            assert artifact.status_code == 200
            with zipfile.ZipFile(io.BytesIO(artifact.content)) as zf:
                assert zf.read("hello.txt") == b"xirang-full-stack\n"
        # 关闭后无残留受管容器（spec 通用标准）。
        client_api = docker.from_env()
        leftovers = client_api.containers.list(
            all=True,
            filters={"label": [f"xirang.instance={docker_config.sandbox_instance_id}"]},
        )
        assert leftovers == []
