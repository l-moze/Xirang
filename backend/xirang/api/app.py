"""composition root：装配具体适配器并注入运行时（design D13/D14）。

运行时对象在此创建并单向注入；运行时包不反向导入本模块。
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from xirang.api.errors import API_ERROR_HTTP_STATUS, error_response
from xirang.api.routes import ApiError, build_router
from xirang.config import XirangConfig
from xirang.contracts.exceptions import XirangError
from xirang.contracts.ports import LLMAdapter, SandboxBackend
from xirang.events.broker import EventBroker
from xirang.scheduler.scheduler import BoundedTaskScheduler
from xirang.store.memory_store import MemoryTaskStore
from xirang.workspace.retention import purge_all_staging, purge_expired_artifacts
from xirang.workspace.store import LocalWorkspaceStore


@dataclass(slots=True)
class AppComponents:
    """全部运行时组件；由 `build_components` 创建、`create_app` 装配。"""

    config: XirangConfig
    store: MemoryTaskStore
    broker: EventBroker
    workspace: LocalWorkspaceStore
    sandbox: SandboxBackend
    scheduler: BoundedTaskScheduler
    staging_root: Path
    artifacts_root: Path


def build_components(
    config: XirangConfig,
    *,
    llm_provider: Callable[[str], LLMAdapter],
    sandbox: SandboxBackend,
    staging_root: Path,
    artifacts_root: Path,
) -> AppComponents:
    store = MemoryTaskStore(config, clock=time.monotonic)
    broker = EventBroker(config, store)
    workspace = LocalWorkspaceStore(
        config, sandbox, staging_root=staging_root, artifacts_root=artifacts_root
    )

    async def _periodic_artifact_purge() -> None:
        # D7：产物过期由启动与定时清理共同保证。
        await asyncio.to_thread(
            purge_expired_artifacts,
            artifacts_root,
            config.artifact_retention_seconds,
            time.time(),
        )

    scheduler = BoundedTaskScheduler(
        config,
        llm_provider=llm_provider,
        sandbox=sandbox,
        workspace=workspace,
        store=store,
        events=broker,
        periodic_cleanup=_periodic_artifact_purge,
    )
    return AppComponents(
        config=config,
        store=store,
        broker=broker,
        workspace=workspace,
        sandbox=sandbox,
        scheduler=scheduler,
        staging_root=staging_root,
        artifacts_root=artifacts_root,
    )


def create_app(components: AppComponents, *, validate_environment: bool = False) -> FastAPI:
    """创建 FastAPI 应用；启动/关闭生命周期按 D13 执行。"""

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        # D13 启动顺序：自检 → 遗留容器回收 → 过期暂存/产物清理 → 启动 Worker。
        if validate_environment:
            from xirang.config import validate_startup

            validate_startup(components.config)
        remove_managed = getattr(components.sandbox, "remove_managed", None)
        if remove_managed is not None:
            await remove_managed()
        purge_all_staging(components.staging_root)
        purge_expired_artifacts(
            components.artifacts_root,
            components.config.artifact_retention_seconds,
            time.time(),
        )
        components.scheduler.start()
        try:
            yield
        finally:
            await components.scheduler.shutdown()
            components.broker.close_all()

    app = FastAPI(title="Xirang", lifespan=lifespan)
    app.include_router(
        build_router(
            config=components.config,
            scheduler=components.scheduler,
            store=components.store,
            workspace=components.workspace,
            broker=components.broker,
        )
    )

    @app.exception_handler(ApiError)
    async def handle_api_error(_: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=API_ERROR_HTTP_STATUS[exc.code],
            content=error_response(exc.code, exc.message),
        )

    @app.exception_handler(XirangError)
    async def handle_domain_error(_: Request, exc: XirangError) -> JSONResponse:
        return JSONResponse(
            status_code=API_ERROR_HTTP_STATUS["internal_error"],
            content=error_response("internal_error", str(exc)),
        )

    _ = (handle_api_error, handle_domain_error)  # 注册即用途

    return app


def build_default_app() -> FastAPI:
    """真实环境装配（Docker 沙箱 + 本地目录）；LLM 适配器由 M5 提供。

    在 M5 落地前调用会抛出 NotImplementedError；测试与开发环境请使用
    `build_components` 注入 Fake LLM。
    """

    from xirang.config import load_config
    from xirang.llm.adapter import OpenAIChatAdapter
    from xirang.llm.profiles import resolve_active_profile
    from xirang.sandbox.backend import DockerSandboxBackend

    config = load_config()
    if not config.llm_model or not config.llm_api_key:
        raise RuntimeError("缺少 LLM 配置：请设置 XIRANG_LLM_MODEL 与 XIRANG_LLM_API_KEY 环境变量")
    # M7 P-PROVIDER：组合根从启动配置解析唯一活动 provider/model profile 并注入
    # 全部 Worker（经 config + adapter）；registry 只描述能力与准入，不做路由或
    # 自动降级，`POST /tasks` 也不接受逐任务选模字段。
    active_profile = resolve_active_profile(
        provider_profile_id=config.llm_provider_profile_id, model=config.llm_model
    )
    # 单适配器实例在任务间共享（AsyncOpenAI 客户端线程安全、无任务状态）。
    adapter = OpenAIChatAdapter(config, profile=active_profile.provider)

    def _llm(task_id: str) -> LLMAdapter:
        return adapter

    components = build_components(
        config,
        llm_provider=_llm,
        sandbox=DockerSandboxBackend(config),
        staging_root=Path("var/staging"),
        artifacts_root=Path("var/artifacts"),
    )
    return create_app(components, validate_environment=True)
