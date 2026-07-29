"""Playwright UI-1 测试服务器：真实 FastAPI/store/broker/scheduler/workspace + Fake 边界端口。"""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "backend"))

import uvicorn

from tests.fixtures.fake_llm import bash_response, finish_response
from tests.fixtures.fake_sandbox import FakeSandboxBackend
from xirang.api.app import build_components, create_app
from xirang.config import XirangConfig
from xirang.contracts.exceptions import LLMError
from xirang.contracts.ports import LLMResult


class ScenarioLLM:
    """按任务文本驱动确定性生命周期，不替换任何 REST/SSE 实现。"""

    def __init__(self) -> None:
        self.step = 0

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> LLMResult:
        del tools
        task = next(
            (str(message.get("content", "")) for message in messages if message.get("role") == "user"),
            "",
        )
        if "E2E 取消" in task:
            await asyncio.Event().wait()
        if "E2E 失败" in task:
            raise LLMError("E2E scripted provider failure")
        if self.step == 0 and "E2E 成功" in task:
            self.step += 1
            return bash_response("python -m pytest -q", call_id="e2e-call-1")
        self.step += 1
        return finish_response("E2E 脚本任务已完成，产物已导出。", call_id="e2e-finish")


def build_app():
    root = Path(tempfile.mkdtemp(prefix="xirang-playwright-"))
    sandbox = FakeSandboxBackend()
    sandbox.workspace_files = {
        "README.md": b"# Xirang E2E\n\nReal API artifact.\n",
        "src/result.py": b"def answer() -> int:\n    return 42\n",
        "report.svg": b'<svg><script>alert("must-not-run")</script><text>E2E</text></svg>\n',
        "data.bin": b"\x00\x01\x02\x03",
    }
    components = build_components(
        XirangConfig(
            cleanup_retry_interval_seconds=0.01,
            shutdown_timeout_seconds=2.0,
            max_concurrent_tasks=2,
            max_queued_tasks=8,
            git_source_allowed_hosts=("github.com",),
        ),
        llm_provider=lambda _task_id: ScenarioLLM(),
        sandbox=sandbox,
        staging_root=root / "staging",
        artifacts_root=root / "artifacts",
    )
    return create_app(components)


app = build_app()

if __name__ == "__main__":
    uvicorn.run(
        app,
        host="127.0.0.1",
        port=int(os.environ.get("XIRANG_E2E_API_PORT", "18787")),
        log_level="warning",
    )
