"""M1 Agent Core 单元测试的共享 harness。"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace

from tests.fixtures.fake_llm import FakeLLMAdapter
from tests.fixtures.fake_runtime import FakeWorkspaceStore, MemoryTaskStore, RecordingEventSink
from tests.fixtures.fake_sandbox import FakeSandboxBackend
from xirang.agent.loop import AgentRunner, AgentRunOutcome
from xirang.config import XirangConfig
from xirang.contracts.ports import LLMAdapter, LLMResult


class FakeClock:
    """可手动推进的单调时钟。"""

    def __init__(self) -> None:
        self.value = 0.0

    def __call__(self) -> float:
        return self.value

    def advance(self, seconds: float) -> None:
        self.value += seconds


@dataclass(slots=True)
class Harness:
    runner: AgentRunner
    llm: FakeLLMAdapter
    sandbox: FakeSandboxBackend
    workspace: FakeWorkspaceStore
    store: MemoryTaskStore
    sink: RecordingEventSink
    clock: FakeClock
    task_id: str = "task-1"
    sandbox_id: str = field(default="sandbox-task-1")

    async def run(self, task_text: str = "do the thing") -> AgentRunOutcome:
        return await self.runner.run(self.task_id, task_text, self.sandbox_id)


def make_harness(
    script: Sequence[LLMResult | Exception],
    config: XirangConfig | None = None,
    workspace: FakeWorkspaceStore | None = None,
    sandbox: FakeSandboxBackend | None = None,
    llm: LLMAdapter | None = None,
    **config_overrides: object,
) -> Harness:
    cfg = config or XirangConfig()
    if config_overrides:
        cfg = replace(cfg, **config_overrides)  # type: ignore[arg-type]
    llm = llm or FakeLLMAdapter(script)
    box = sandbox or FakeSandboxBackend()
    ws = workspace or FakeWorkspaceStore()
    store = MemoryTaskStore()
    sink = RecordingEventSink()
    clock = FakeClock()
    runner = AgentRunner(
        config=cfg,
        llm=llm,
        sandbox=box,
        workspace=ws,
        store=store,
        events=sink,
        clock=clock,
        now=lambda: "2026-07-25T00:00:00+00:00",
    )
    return Harness(
        runner=runner, llm=llm, sandbox=box, workspace=ws, store=store, sink=sink, clock=clock
    )
