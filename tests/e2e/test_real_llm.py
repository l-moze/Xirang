"""spec 成功标准 1/2：真实 LLM 端到端演示（显式启用，需 Docker + 凭据）。

缺少 XIRANG_E2E=1 或凭据时 skip（见 conftest.real_llm_config）。这些测试
真实调用模型与网络，不进默认 CI。
"""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import docker
import pytest

from tests.e2e.conftest import real_llm_config
from tests.fixtures.api_harness import ApiHarness, running_client
from tests.fixtures.projects import buggy_pytest_project_zip, todo_repo_zip
from xirang.config import XirangConfig
from xirang.contracts.events import EventType
from xirang.contracts.ports import LLMAdapter
from xirang.llm.adapter import OpenAIChatAdapter
from xirang.sandbox.backend import DockerSandboxBackend

pytestmark = pytest.mark.docker


def _assert_succeeded(final: dict[str, object]) -> None:
    diagnostic = {key: final.get(key) for key in ("status", "termination_reason", "error", "usage")}
    assert final["status"] == "succeeded", diagnostic


def _real_harness(
    tmp_path: Path, backend: DockerSandboxBackend, docker_config: XirangConfig
) -> ApiHarness:
    config = real_llm_config()  # 未启用/缺凭据 → skip

    def _provide(task_id: str) -> LLMAdapter:
        return OpenAIChatAdapter(config)

    return ApiHarness(
        tmp_path,
        sandbox=backend,
        llm_provider=_provide,
        llm_model=config.llm_model,
        llm_api_key=config.llm_api_key,
        llm_base_url=config.llm_base_url,
        sandbox_instance_id=docker_config.sandbox_instance_id,
        global_time_budget_seconds=180,
        iteration_budget=20,
    )


def _assert_no_managed_containers(instance_id: str) -> None:
    api = docker.from_env()
    try:
        remaining = api.containers.list(
            all=True, filters={"label": f"xirang.instance={instance_id}"}
        )
        assert remaining == []
    finally:
        api.close()


class TestRealLLMSuccessCriteria:
    async def test_basic_hello_file_task(
        self, backend: DockerSandboxBackend, docker_config: XirangConfig, tmp_path: Path
    ) -> None:
        harness = _real_harness(tmp_path, backend, docker_config)
        task = (
            "Create a file named hello.txt in the working directory containing "
            "exactly the text 'Hello, Xirang!' and then finish, reporting what you did."
        )
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": task})
            assert created.status_code == 202
            task_id = created.json()["task_id"]
            final = await harness.wait_terminal(client, task_id)
            _assert_succeeded(final)
            artifact = await client.get(f"/tasks/{task_id}/artifacts/workspace.zip")
            assert artifact.status_code == 200
            with zipfile.ZipFile(io.BytesIO(artifact.content)) as zf:
                assert "hello.txt" in zf.namelist()
                assert b"Hello, Xirang!" in zf.read("hello.txt")
        _assert_no_managed_containers(docker_config.sandbox_instance_id)

    async def test_multistep_pytest_fix(
        self, backend: DockerSandboxBackend, docker_config: XirangConfig, tmp_path: Path
    ) -> None:
        harness = _real_harness(tmp_path, backend, docker_config)
        zip_bytes = buggy_pytest_project_zip()
        task = (
            "This is a Python project with a failing pytest suite. Run the tests, "
            "diagnose the failure, fix the source so all tests pass, then finish "
            "with a summary. Do not edit the test files."
        )
        async with running_client(harness) as client:
            created = await client.post(
                "/tasks",
                data={"task": task},
                files={"workspace": ("project.zip", zip_bytes, "application/zip")},
            )
            assert created.status_code == 202
            task_id = created.json()["task_id"]
            final = await harness.wait_terminal(client, task_id)
            _assert_succeeded(final)
            artifact = await client.get(f"/tasks/{task_id}/artifacts/workspace.zip")
            assert artifact.status_code == 200
            # 导出项目中 add 已修复为加法（测试期望的行为）。
            with zipfile.ZipFile(io.BytesIO(artifact.content)) as zf:
                calc = zf.read("calc.py").decode("utf-8")
                assert "a + b" in calc
        _assert_no_managed_containers(docker_config.sandbox_instance_id)

    async def test_repo_todo_report(
        self, backend: DockerSandboxBackend, docker_config: XirangConfig, tmp_path: Path
    ) -> None:
        harness = _real_harness(tmp_path, backend, docker_config)
        zip_bytes, todo_count = todo_repo_zip()
        task = (
            "This repository contains TODO comments scattered across its source "
            "files. Search the whole repo for TODO markers, then write a file named "
            "TODO_REPORT.md in the working directory that lists, for each TODO, the "
            "file path it appears in and the text of the TODO. Then finish with a "
            "short summary of how many TODOs you found."
        )
        async with running_client(harness) as client:
            created = await client.post(
                "/tasks",
                data={"task": task},
                files={"workspace": ("repo.zip", zip_bytes, "application/zip")},
            )
            assert created.status_code == 202
            task_id = created.json()["task_id"]
            final = await harness.wait_terminal(client, task_id)
            _assert_succeeded(final)
            artifact = await client.get(f"/tasks/{task_id}/artifacts/workspace.zip")
            assert artifact.status_code == 200
            with zipfile.ZipFile(io.BytesIO(artifact.content)) as zf:
                assert "TODO_REPORT.md" in zf.namelist()
                report = zf.read("TODO_REPORT.md").decode("utf-8")
            # 报告须覆盖仓库中每个含 TODO 的源文件（客观正确性，独立于 succeeded）。
            for todo_file in ("core.py", "utils.py", "notes.txt"):
                assert todo_file in report, (todo_file, report)
        # Action/Observation 轨迹：多轮真实工具执行，每个 bash 行动配一个观察。
        events = await harness.components.store.get_events(task_id)
        actions = [e for e in events if e.type is EventType.AGENT_ACTION]
        observations = [e for e in events if e.type is EventType.TOOL_OBSERVATION]
        bash_actions = [e for e in actions if getattr(e.payload, "tool", None) == "bash"]
        assert len(bash_actions) >= 2  # 多轮命令执行（查找 + 写报告至少两步）
        bash_ids = {e.payload.tool_call_id for e in observations}  # type: ignore[union-attr]
        assert len(bash_ids) >= len(bash_actions)  # 每个已执行 bash 都有对应观察
        _assert_no_managed_containers(docker_config.sandbox_instance_id)
