"""FastAPI 路由与序列化（design D2/D16）。

只在本包内出现 Web 框架类型；运行时对象通过 composition root 注入。
"""

from __future__ import annotations

import contextlib
import dataclasses
import json
import tempfile
from enum import Enum
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, Form, Header, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from xirang.config import XirangConfig
from xirang.contracts.events import Event
from xirang.contracts.exceptions import WorkspaceError
from xirang.contracts.ports import ProviderProfileProjection, TaskSnapshot
from xirang.contracts.workspace_source import (
    GitWorkspaceSource,
    WorkspaceSourceError,
    parse_workspace_source,
)
from xirang.events.broker import EventBroker, SubscriptionClosed
from xirang.scheduler.scheduler import BoundedTaskScheduler, QueueFull, UnknownTask
from xirang.store.memory_store import MemoryTaskStore
from xirang.workspace.store import LocalWorkspaceStore

_WORKSPACE_FILE = File(None, alias="workspace")
_IDEMPOTENCY_HEADER = Header(None, alias="Idempotency-Key")
_LAST_EVENT_ID_HEADER = Header(None, alias="Last-Event-ID")


class ApiError(Exception):
    """携带 D16 错误 code 的 API 异常；由全局异常处理器渲染。"""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


def snapshot_to_dict(snapshot: TaskSnapshot) -> dict[str, Any]:
    """D2 任务查询响应；只序列化公开 TaskStatus，不暴露内部阶段。"""
    return {
        "task_id": snapshot.task_id,
        "status": snapshot.status.value,
        "created_at": snapshot.created_at,
        "started_at": snapshot.started_at,
        "finished_at": snapshot.finished_at,
        "final_message": snapshot.final_message,
        "termination_reason": (
            snapshot.termination_reason.value if snapshot.termination_reason else None
        ),
        "error": snapshot.error,
        "usage": {
            "iterations": snapshot.usage.iterations,
            "prompt_tokens": snapshot.usage.prompt_tokens,
            "completion_tokens": snapshot.usage.completion_tokens,
            "elapsed_ms": snapshot.usage.elapsed_ms,
        },
        "artifact_available": snapshot.artifact_available,
        "termination_pending": snapshot.termination_pending,
        "last_event_id": snapshot.last_event_id,
        # 版本化轨迹元数据（P-GATE0-1）；旧 snapshot 缺失时为 null。
        # 只含版本标识，不含 base URL、Header 或凭据。
        "run_metadata": (
            dataclasses.asdict(snapshot.run_metadata) if snapshot.run_metadata is not None else None
        ),
        # 活动 provider/model profile 的准入投影（P-PROVIDER）；旧 snapshot 缺失时
        # 为 null。只含 profile ID、model、准入与证据版本，不含 key / base URL。
        "provider_profile": _provider_profile_to_dict(snapshot.provider_profile),
    }


def _provider_profile_to_dict(
    projection: ProviderProfileProjection | None,
) -> dict[str, Any] | None:
    if projection is None:
        return None
    data = dataclasses.asdict(projection)
    data["verified_scenarios"] = list(projection.verified_scenarios)
    return data


def _jsonable(value: Any) -> Any:
    if isinstance(value, Enum):
        return value.value
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {k: _jsonable(v) for k, v in dataclasses.asdict(value).items()}
    if isinstance(value, dict):
        return {k: _jsonable(v) for k, v in value.items()}
    return value


def event_to_sse(event: Event) -> str:
    """SSE 帧：id 携带 event_id，供 Last-Event-ID 重连回放。"""
    data = json.dumps(
        {
            "task_id": event.task_id,
            "type": event.type.value,
            "timestamp": event.timestamp,
            "payload": _jsonable(event.payload),
        },
        ensure_ascii=False,
    )
    return f"id: {event.event_id}\nevent: {event.type.value}\ndata: {data}\n\n"


def build_router(
    *,
    config: XirangConfig,
    scheduler: BoundedTaskScheduler,
    store: MemoryTaskStore,
    workspace: LocalWorkspaceStore,
    broker: EventBroker,
) -> APIRouter:
    router = APIRouter()

    @router.post("/tasks", status_code=202)
    async def create_task(
        task: str = Form(...),
        workspace_zip: UploadFile | None = _WORKSPACE_FILE,
        workspace_source: str | None = Form(None),
        idempotency_key: str | None = _IDEMPOTENCY_HEADER,
    ) -> dict[str, Any]:
        if not task.strip():
            raise ApiError("invalid_request", "task 文本不能为空")
        if len(task) > config.task_text_max_chars:
            raise ApiError(
                "invalid_request", f"task 文本超过 {config.task_text_max_chars} 字符上限"
            )
        # P-TASK-1：Git 来源与 ZIP 上传互斥；格式非法在入队前 400，
        # 部署无合格出口时失败关闭为 503，不静默降级为宿主 clone 或空工作区。
        _resolve_git_source(config, workspace_zip, workspace_source)

        async def submit_once() -> dict[str, Any]:
            if idempotency_key:
                existing = await store.get_idempotent_task(idempotency_key)
                if existing is not None:
                    existing_snapshot = await store.get(existing)
                    if existing_snapshot is not None:
                        return {
                            "task_id": existing_snapshot.task_id,
                            "status": existing_snapshot.status.value,
                            "created_at": existing_snapshot.created_at,
                        }
            upload_path: Path | None = None
            try:
                if workspace_zip is not None:
                    upload_path = await _spool_upload(workspace_zip, config)
                snapshot = await scheduler.submit(task, upload_path)
            except QueueFull as exc:
                raise ApiError("queue_full", str(exc)) from exc
            except WorkspaceError as exc:
                raise ApiError("invalid_request", f"工作区 ZIP 校验失败: {exc}") from exc
            finally:
                if upload_path is not None:
                    with contextlib.suppress(OSError):
                        upload_path.unlink(missing_ok=True)
            if idempotency_key:
                await store.remember_idempotency(idempotency_key, snapshot.task_id)
            return {
                "task_id": snapshot.task_id,
                "status": snapshot.status.value,
                "created_at": snapshot.created_at,
            }

        if idempotency_key:
            # 同键提交经 Store 的按键锁串行化：并发重复提交返回首个句柄，
            # 不重复入队（D2）；不同键互不阻塞。
            async with store.idempotency_guard(idempotency_key):
                return await submit_once()
        return await submit_once()

    @router.get("/tasks/{task_id}")
    async def get_task(task_id: str) -> dict[str, Any]:
        try:
            snapshot = await scheduler.get(task_id)
        except UnknownTask as exc:
            raise ApiError("task_not_found", f"任务 {task_id} 不存在或记录已淘汰") from exc
        return snapshot_to_dict(snapshot)

    @router.post("/tasks/{task_id}/cancel")
    async def cancel_task(task_id: str) -> dict[str, Any]:
        try:
            snapshot = await scheduler.cancel(task_id)
        except UnknownTask as exc:
            raise ApiError("task_not_found", f"任务 {task_id} 不存在或记录已淘汰") from exc
        return snapshot_to_dict(snapshot)

    @router.get("/tasks/{task_id}/events")
    async def task_events(
        task_id: str,
        last_event_id: str | None = _LAST_EVENT_ID_HEADER,
    ) -> StreamingResponse:
        try:
            await scheduler.get(task_id)
        except UnknownTask as exc:
            raise ApiError("task_not_found", f"任务 {task_id} 不存在或记录已淘汰") from exc
        after: int | None = None
        if last_event_id:
            try:
                after = int(last_event_id)
            except ValueError as exc:
                raise ApiError("invalid_request", "Last-Event-ID 必须是整数") from exc
        subscription = await broker.subscribe(task_id, after)

        async def stream() -> Any:
            try:
                while True:
                    try:
                        event = await subscription.receive(
                            timeout=float(config.sse_heartbeat_seconds)
                        )
                    except SubscriptionClosed:
                        return
                    if event is None:
                        yield ": heartbeat\n\n"  # 心跳不写 EventLog（D10）
                        continue
                    yield event_to_sse(event)
            finally:
                subscription.close()

        return StreamingResponse(stream(), media_type="text/event-stream")

    @router.get("/tasks/{task_id}/artifacts/workspace.zip")
    async def download_artifact(task_id: str) -> FileResponse:
        try:
            snapshot = await scheduler.get(task_id)
        except UnknownTask as exc:
            raise ApiError("task_not_found", f"任务 {task_id} 不存在或记录已淘汰") from exc
        artifact = workspace.artifact_path(task_id)
        if not snapshot.artifact_available or artifact is None:
            raise ApiError("invalid_state", "任务当前没有可下载的工作区产物")
        return FileResponse(artifact, media_type="application/zip", filename="workspace.zip")

    @router.get("/health")
    async def health() -> dict[str, str]:
        return {"status": "ok"}

    return router


def _resolve_git_source(
    config: XirangConfig,
    workspace_zip: UploadFile | None,
    workspace_source: str | None,
) -> GitWorkspaceSource | None:
    """P-TASK-1 入队前校验：互斥、格式、allowlist 与出口能力失败关闭。"""
    if workspace_source is None:
        return None
    if workspace_zip is not None:
        raise ApiError("invalid_request", "workspace ZIP 上传与 workspace_source 互斥，只能二选一")
    try:
        source = parse_workspace_source(workspace_source)
    except WorkspaceSourceError as exc:
        raise ApiError("invalid_request", f"workspace_source 校验失败: {exc}") from exc
    if not config.git_source_allowed_hosts:
        raise ApiError(
            "workspace_source_unavailable",
            "当前部署未配置通过 M9-0 验收的 Git 受控出口，公开 Git 工作区来源不可用；"
            "可改用空工作区或 ZIP 上传",
        )
    if source.host not in config.git_source_allowed_hosts:
        raise ApiError(
            "invalid_request",
            f"主机 {source.host} 不在部署 Git 来源 allowlist 内",
        )
    # allowlist 已配置但 fetch 沙箱/受控代理属 M9-1，本版本仍无合格出口。
    raise ApiError(
        "workspace_source_unavailable",
        "当前部署未配置通过 M9-0 验收的 Git 受控出口，公开 Git 工作区来源不可用；"
        "可改用空工作区或 ZIP 上传",
    )


async def _spool_upload(upload: UploadFile, config: XirangConfig) -> Path:
    """把上传 ZIP 流式写入带大小上限的暂存文件（D7），不整包读入内存。"""
    handle = tempfile.NamedTemporaryFile(  # noqa: SIM115 - 生命周期跨 await，下方 with 管理
        prefix="xirang-upload-", suffix=".zip", delete=False
    )
    path = Path(handle.name)
    total = 0
    try:
        with handle:
            while chunk := await upload.read(1024 * 1024):
                total += len(chunk)
                if total > config.workspace_zip_max_bytes:
                    raise ApiError(
                        "invalid_request",
                        f"上传 ZIP 超过 {config.workspace_zip_max_bytes} 字节上限",
                    )
                handle.write(chunk)
    except BaseException:
        with contextlib.suppress(OSError):
            path.unlink(missing_ok=True)
        raise
    return path
