"""API 全链路测试（design D2/D13/D16；Fake LLM + Fake Sandbox + 真实其余组件）。"""

from __future__ import annotations

import asyncio
import io
import zipfile
from pathlib import Path

import pytest

from tests.fixtures.api_harness import ApiHarness, running_client
from tests.fixtures.fake_llm import bash_response, finish_response
from tests.fixtures.fake_sandbox import BlockUntilStop
from tests.fixtures.zip_builder import ZipEntry, build_zip

__all__ = ["ApiHarness", "running_client"]


@pytest.fixture
def harness(tmp_path: Path) -> ApiHarness:
    return ApiHarness(tmp_path)


class TestFullLoop:
    async def test_submit_run_query_download(self, harness: ApiHarness, tmp_path: Path) -> None:
        harness.queue_script(
            [bash_response("echo xirang > hello.txt", call_id="c1"), finish_response("done")]
        )
        harness.sandbox.workspace_files = {"hello.txt": b"xirang\n"}
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "write hello"})
            assert created.status_code == 202
            body = created.json()
            task_id = body["task_id"]
            assert body["status"] == "pending"

            final = await harness.wait_terminal(client, task_id)
            assert final["status"] == "succeeded"
            assert final["termination_reason"] == "agent_finish"
            assert final["artifact_available"] is True
            assert final["termination_pending"] is False
            usage = final["usage"]
            assert isinstance(usage, dict) and usage["iterations"] == 2

            artifact = await client.get(f"/tasks/{task_id}/artifacts/workspace.zip")
            assert artifact.status_code == 200
            with zipfile.ZipFile(io.BytesIO(artifact.content)) as zf:
                assert zf.read("hello.txt") == b"xirang\n"

    async def test_workspace_upload_injected(self, harness: ApiHarness, tmp_path: Path) -> None:
        archive = build_zip(tmp_path / "up.zip", [ZipEntry("src/app.py", b"print('hi')\n")])
        async with running_client(harness) as client:
            created = await client.post(
                "/tasks",
                data={"task": "use workspace"},
                files={"workspace": ("ws.zip", archive.read_bytes(), "application/zip")},
            )
            assert created.status_code == 202
            task_id = created.json()["task_id"]
            await harness.wait_terminal(client, task_id)
            assert harness.sandbox.injected
            names = harness.sandbox.injected[0][1]
            assert any("app.py" in name for name in names)


class TestValidation:
    async def test_empty_task_rejected(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            response = await client.post("/tasks", data={"task": "   "})
            assert response.status_code == 400
            assert response.json()["error"]["code"] == "invalid_request"

    async def test_oversized_task_rejected(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            response = await client.post("/tasks", data={"task": "x" * 16_001})
            assert response.status_code == 400

    async def test_malicious_zip_rejected_before_sandbox(
        self, harness: ApiHarness, tmp_path: Path
    ) -> None:
        evil = build_zip(tmp_path / "evil.zip", [ZipEntry("../escape.txt", b"x")])
        async with running_client(harness) as client:
            response = await client.post(
                "/tasks",
                data={"task": "evil"},
                files={"workspace": ("evil.zip", evil.read_bytes(), "application/zip")},
            )
            assert response.status_code == 400
            assert response.json()["error"]["code"] == "invalid_request"
            assert harness.sandbox.created == []  # 校验失败在创建沙箱之前

    async def test_unknown_task_404(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            response = await client.get("/tasks/none")
            assert response.status_code == 404
            assert response.json()["error"]["code"] == "task_not_found"
            cancel = await client.post("/tasks/none/cancel")
            assert cancel.status_code == 404

    async def test_artifact_unavailable_409(self, harness: ApiHarness) -> None:
        from xirang.contracts.exceptions import SandboxError

        harness.sandbox.export_error = SandboxError("export channel broken")
        harness.queue_script([finish_response("tried to finish")])
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "t"})
            task_id = created.json()["task_id"]
            snapshot = await harness.wait_terminal(client, task_id)
            assert snapshot["status"] == "failed"
            assert snapshot["artifact_available"] is False
            response = await client.get(f"/tasks/{task_id}/artifacts/workspace.zip")
            assert response.status_code == 409
            assert response.json()["error"]["code"] == "invalid_state"


class TestWorkspaceSourceApi:
    """P-TASK-1：workspace_source 入队前校验与失败关闭。"""

    async def test_git_source_unavailable_503(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            response = await client.post(
                "/tasks",
                data={
                    "task": "clone and fix",
                    "workspace_source": '{"type":"git","url":"https://github.com/octo/repo"}',
                },
            )
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "workspace_source_unavailable"

    async def test_git_source_and_zip_mutually_exclusive(
        self, harness: ApiHarness, tmp_path: Path
    ) -> None:
        archive = build_zip(tmp_path / "ws.zip", [ZipEntry("a.txt", b"a")])
        async with running_client(harness) as client:
            response = await client.post(
                "/tasks",
                data={
                    "task": "t",
                    "workspace_source": '{"type":"git","url":"https://github.com/octo/repo"}',
                },
                files={"workspace": ("ws.zip", archive.read_bytes(), "application/zip")},
            )
            assert response.status_code == 400
            assert response.json()["error"]["code"] == "invalid_request"

    async def test_git_source_invalid_url_400(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            response = await client.post(
                "/tasks",
                data={
                    "task": "t",
                    "workspace_source": '{"type":"git","url":"ssh://git@github.com/octo/repo"}',
                },
            )
            assert response.status_code == 400
            assert response.json()["error"]["code"] == "invalid_request"
            assert harness.sandbox.created == []  # 入队前拒绝，未创建沙箱

    async def test_git_source_host_not_in_allowlist_400(self, tmp_path: Path) -> None:
        harness = ApiHarness(tmp_path, git_source_allowed_hosts=("github.com",))
        async with running_client(harness) as client:
            response = await client.post(
                "/tasks",
                data={
                    "task": "t",
                    "workspace_source": '{"type":"git","url":"https://gitlab.com/octo/repo"}',
                },
            )
            assert response.status_code == 400
            assert response.json()["error"]["code"] == "invalid_request"

    async def test_git_source_allowlisted_but_no_egress_503(self, tmp_path: Path) -> None:
        # allowlist 已配置但 fetch 沙箱/受控代理属 M9-1：仍失败关闭为 503。
        harness = ApiHarness(tmp_path, git_source_allowed_hosts=("github.com",))
        async with running_client(harness) as client:
            response = await client.post(
                "/tasks",
                data={
                    "task": "t",
                    "workspace_source": '{"type":"git","url":"https://github.com/octo/repo","ref":"main","depth":5}',
                },
            )
            assert response.status_code == 503
            assert response.json()["error"]["code"] == "workspace_source_unavailable"


class TestBackpressureAndCancel:
    async def test_queue_full_429(self, harness: ApiHarness) -> None:
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        async with running_client(harness) as client:
            first = await client.post("/tasks", data={"task": "block"})
            task_id = first.json()["task_id"]
            while not harness.sandbox.exec_log:
                await asyncio.sleep(0)
            assert (await client.post("/tasks", data={"task": "q1"})).status_code == 202
            assert (await client.post("/tasks", data={"task": "q2"})).status_code == 202
            full = await client.post("/tasks", data={"task": "q3"})
            assert full.status_code == 429
            assert full.json()["error"]["code"] == "queue_full"
            await client.post(f"/tasks/{task_id}/cancel")

    async def test_cancel_running_then_terminal_immutable(self, harness: ApiHarness) -> None:
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "cancel me"})
            task_id = created.json()["task_id"]
            while not harness.sandbox.exec_log:
                await asyncio.sleep(0)
            cancel = await client.post(f"/tasks/{task_id}/cancel")
            assert cancel.status_code == 200
            final = await harness.wait_terminal(client, task_id)
            assert final["status"] == "cancelled"
            again = await client.post(f"/tasks/{task_id}/cancel")
            assert again.status_code == 200
            assert again.json()["status"] == "cancelled"  # 终态不可变

    async def test_idempotency_key_dedupes(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            headers = {"Idempotency-Key": "abc"}
            first = await client.post("/tasks", data={"task": "t"}, headers=headers)
            second = await client.post("/tasks", data={"task": "t"}, headers=headers)
            assert first.json()["task_id"] == second.json()["task_id"]

    async def test_concurrent_same_idempotency_key_single_task(self, harness: ApiHarness) -> None:
        # 同键并发提交：按键锁串行化，只创建一个任务（D2）。
        async with running_client(harness) as client:
            headers = {"Idempotency-Key": "race"}
            responses = await asyncio.gather(
                *(client.post("/tasks", data={"task": "t"}, headers=headers) for _ in range(5))
            )
            assert all(r.status_code == 202 for r in responses)
            task_ids = {r.json()["task_id"] for r in responses}
            assert len(task_ids) == 1

    async def test_concurrent_idempotency_key_creates_one_task(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            headers = {"Idempotency-Key": "concurrent"}
            first, second = await asyncio.gather(
                client.post("/tasks", data={"task": "t"}, headers=headers),
                client.post("/tasks", data={"task": "t"}, headers=headers),
            )
            assert first.status_code == second.status_code == 202
            assert first.json()["task_id"] == second.json()["task_id"]
            assert len(harness.sandbox.created) == 1


class TestSseEndpoint:
    async def test_stream_replays_and_ends_after_terminal(self, harness: ApiHarness) -> None:
        harness.queue_script([bash_response("echo hi", call_id="c1"), finish_response("done")])
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "t"})
            task_id = created.json()["task_id"]
            await harness.components.scheduler.wait_task(task_id)
            frames: list[str] = []
            async with client.stream("GET", f"/tasks/{task_id}/events") as response:
                assert response.status_code == 200
                async for line in response.aiter_lines():
                    frames.append(line)
            events = [line for line in frames if line.startswith("event: ")]
            assert events[0] == "event: task.created"
            assert events[-1] == "event: task.terminal"
            assert "event: agent.action" in events
            assert "event: tool.observation" in events

    async def test_last_event_id_resume(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "t"})
            task_id = created.json()["task_id"]
            await harness.components.scheduler.wait_task(task_id)
            async with client.stream(
                "GET", f"/tasks/{task_id}/events", headers={"Last-Event-ID": "2"}
            ) as response:
                ids = [
                    int(line.removeprefix("id: "))
                    async for line in response.aiter_lines()
                    if line.startswith("id: ")
                ]
            assert ids and all(i > 2 for i in ids)
            assert ids == sorted(ids)

    async def test_sse_unknown_task_404(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            response = await client.get("/tasks/none/events")
            assert response.status_code == 404


class TestLifecycle:
    async def test_startup_purges_leftovers(self, harness: ApiHarness, tmp_path: Path) -> None:
        stale_staging = tmp_path / "staging" / "stale-task"
        stale_staging.mkdir(parents=True)
        async with running_client(harness):
            assert harness.sandbox.managed_purged == 1  # 遗留容器回收（D13）
            assert not stale_staging.exists()  # 过期暂存清理

    async def test_shutdown_cancels_running_task(self, harness: ApiHarness) -> None:
        harness.sandbox.program(BlockUntilStop())
        harness.queue_script([bash_response("block", call_id="c1")])
        async with running_client(harness) as client:
            created = await client.post("/tasks", data={"task": "long"})
            task_id = created.json()["task_id"]
            while not harness.sandbox.exec_log:
                await asyncio.sleep(0)
        # lifespan 退出即 D13 关闭：运行任务取消收口。
        snapshot = await harness.components.store.get(task_id)
        assert snapshot is not None
        assert snapshot.status.value == "cancelled"

    async def test_health(self, harness: ApiHarness) -> None:
        async with running_client(harness) as client:
            response = await client.get("/health")
            assert response.status_code == 200
            assert response.json() == {"status": "ok"}
