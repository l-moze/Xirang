"""AgentRunner × DockerSandboxBackend 衔接测试（M1↔M2，Fake LLM）。

验证真实容器生命周期下：正常闭环、取消竞态与终态前停止确认。
"""

from __future__ import annotations

import asyncio

import pytest

from tests.fixtures.fake_llm import FakeLLMAdapter, bash_response, finish_response
from tests.fixtures.fake_runtime import FakeWorkspaceStore, MemoryTaskStore, RecordingEventSink
from tests.integration.test_sandbox_cleanup import container_status
from xirang.agent.loop import AgentRunner
from xirang.config import XirangConfig
from xirang.contracts.events import EventType, ToolObservationPayload
from xirang.contracts.ports import LLMResult
from xirang.contracts.status import ObservationStatus, TaskStatus, TerminationReason
from xirang.sandbox.backend import DockerSandboxBackend

pytestmark = pytest.mark.docker


def make_runner(
    backend: DockerSandboxBackend,
    config: XirangConfig,
    script: list[LLMResult],
) -> tuple[AgentRunner, RecordingEventSink]:
    sink = RecordingEventSink()
    runner = AgentRunner(
        config=config,
        llm=FakeLLMAdapter(script),
        sandbox=backend,
        workspace=FakeWorkspaceStore(),
        store=MemoryTaskStore(),
        events=sink,
    )
    return runner, sink


class TestAgentDockerLoop:
    async def test_full_loop_in_real_container(
        self, backend: DockerSandboxBackend, sandbox: str, docker_config: XirangConfig
    ) -> None:
        runner, sink = make_runner(
            backend,
            docker_config,
            [
                bash_response("echo xirang > hello.txt", call_id="c1"),
                bash_response("cat hello.txt", call_id="c2"),
                finish_response("created hello.txt"),
            ],
        )
        result = await runner.run("itest-agent", "create hello.txt", sandbox)
        assert result.status is TaskStatus.SUCCEEDED
        assert result.termination_reason is TerminationReason.AGENT_FINISH
        observations = [
            e.payload for e in sink.events if isinstance(e.payload, ToolObservationPayload)
        ]
        # 观察按平台 ID 配对（tc_N），不使用供应商原始 ID；finish 也产生同 ID
        # 的 finish_accepted Observation（P-GATE0-1）。
        assert [o.tool_call_id for o in observations] == ["tc_1", "tc_2", "tc_3"]
        assert "xirang" in observations[1].content
        assert observations[2].content == "finish_accepted"
        # 终态公开前环境已确认停止。
        assert container_status(sandbox) == "exited"

    async def test_cancel_during_real_exec(
        self, backend: DockerSandboxBackend, sandbox: str, docker_config: XirangConfig
    ) -> None:
        runner, sink = make_runner(
            backend, docker_config, [bash_response("sleep 60", call_id="c1")]
        )
        run_task = asyncio.create_task(runner.run("itest-cancel", "sleep", sandbox))
        # 等待 exec 真正进入容器执行。
        await asyncio.sleep(1.5)
        assert await runner.cancel() is True
        result = await asyncio.wait_for(run_task, timeout=30)
        assert result.status is TaskStatus.CANCELLED
        assert result.termination_reason is TerminationReason.CANCELLED_BY_USER
        observations = [
            e.payload for e in sink.events if isinstance(e.payload, ToolObservationPayload)
        ]
        # 取消回填的 Observation 也用平台 ID（tc_1），不用供应商原始 ID。
        assert [o.tool_call_id for o in observations] == ["tc_1"]
        assert observations[0].status is ObservationStatus.CANCELLED
        assert EventType.TASK_CANCELLING in [e.type for e in sink.events]
        # 取消收口后容器已确认停止（可能已被销毁）。
        assert container_status(sandbox) in (None, "exited")
