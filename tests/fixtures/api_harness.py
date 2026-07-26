"""API 全链路测试共享 harness（集成与 E2E 复用）。

组合根装配真实 store/broker/scheduler/workspace；沙箱与 LLM 由调用方注入
（Fake 或真实）。放在 fixtures 下使 integration 与 e2e 都能稳定导入。
"""

from __future__ import annotations

from collections import deque
from collections.abc import AsyncIterator, Callable, Sequence
from contextlib import asynccontextmanager
from dataclasses import replace
from pathlib import Path

import httpx
from tests.fixtures.fake_llm import FakeLLMAdapter, finish_response
from tests.fixtures.fake_sandbox import FakeSandboxBackend

from xirang.api.app import AppComponents, build_components, create_app
from xirang.config import XirangConfig
from xirang.contracts.ports import LLMAdapter, LLMResult, SandboxBackend


class ApiHarness:
    """内存/Fake 后端的 API harness；子类可替换沙箱或 LLM provider。"""

    def __init__(
        self,
        tmp_path: Path,
        *,
        sandbox: SandboxBackend | None = None,
        llm_provider: Callable[[str], LLMAdapter] | None = None,
        **config_overrides: object,
    ) -> None:
        base = replace(
            XirangConfig(),
            cleanup_retry_interval_seconds=0.01,
            shutdown_timeout_seconds=2.0,
            max_concurrent_tasks=1,
            max_queued_tasks=2,
        )
        self.config = replace(base, **config_overrides)  # type: ignore[arg-type]
        self.sandbox = sandbox if sandbox is not None else FakeSandboxBackend()
        self._scripts: deque[Sequence[LLMResult | Exception]] = deque()
        self.scripted_llms: list[FakeLLMAdapter] = []
        self._llm_provider = llm_provider or self._provide_scripted_llm
        self.components: AppComponents = build_components(
            self.config,
            llm_provider=self._llm_provider,
            sandbox=self.sandbox,
            staging_root=tmp_path / "staging",
            artifacts_root=tmp_path / "artifacts",
        )

    def _provide_scripted_llm(self, task_id: str) -> LLMAdapter:
        script = self._scripts.popleft() if self._scripts else [finish_response("done")]
        adapter = FakeLLMAdapter(script)
        self.scripted_llms.append(adapter)
        return adapter

    def last_llm_call_count(self) -> int:
        """最近一个脚本化 LLM 的调用次数（受限终止用例断言）。"""
        return self.scripted_llms[-1].call_count if self.scripted_llms else 0

    def queue_script(self, script: Sequence[LLMResult | Exception]) -> None:
        self._scripts.append(script)

    async def wait_terminal(self, client: httpx.AsyncClient, task_id: str) -> dict[str, object]:
        await self.components.scheduler.wait_task(task_id)
        response = await client.get(f"/tasks/{task_id}")
        assert response.status_code == 200
        return dict(response.json())


@asynccontextmanager
async def running_client(harness: ApiHarness) -> AsyncIterator[httpx.AsyncClient]:
    app = create_app(harness.components)
    async with app.router.lifespan_context(app):
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
            yield client
