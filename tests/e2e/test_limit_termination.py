"""spec 成功标准 3：受限终止（脚本化模型，需 Docker，不需网络）。

可控测试模型持续返回重复行动 → 死循环熔断 → limit_exceeded；
不再发起额外 LLM 调用；结束后无残留受管容器。
"""

from __future__ import annotations

from pathlib import Path

import docker
import pytest

from tests.fixtures.api_harness import ApiHarness, running_client
from tests.fixtures.fake_llm import bash_response
from xirang.config import XirangConfig
from xirang.sandbox.backend import DockerSandboxBackend

pytestmark = pytest.mark.docker


class TestLimitTermination:
    async def test_dead_loop_terminates_limit_exceeded(
        self, backend: DockerSandboxBackend, docker_config: XirangConfig, tmp_path: Path
    ) -> None:
        harness = ApiHarness(
            tmp_path,
            sandbox=backend,
            command_timeout_seconds=docker_config.command_timeout_seconds,
            sandbox_workspace_tmpfs_bytes=docker_config.sandbox_workspace_tmpfs_bytes,
            sandbox_tmp_tmpfs_bytes=docker_config.sandbox_tmp_tmpfs_bytes,
            sandbox_instance_id=docker_config.sandbox_instance_id,
        )
        # 模型持续重复同一行动：真实 Docker 执行相同命令、相同观察 →
        # 连续 3 轮相同指纹触发死循环熔断。
        harness.queue_script([bash_response("echo loop", call_id=f"c{i}") for i in range(10)])
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "loop forever"})
            task_id = created.json()["task_id"]
            final = await harness.wait_terminal(client, task_id)
            assert final["status"] == "limit_exceeded"
            assert final["termination_reason"] == "dead_loop"
            # 熔断后不再发起额外 LLM 调用：调用次数等于熔断阈值轮数（3）。
            assert harness.last_llm_call_count() == harness.config.dead_loop_threshold
        # 结束后无残留受管容器。
        api = docker.from_env()
        try:
            remaining = api.containers.list(
                all=True,
                filters={"label": f"xirang.instance={docker_config.sandbox_instance_id}"},
            )
            assert remaining == []
        finally:
            api.close()
