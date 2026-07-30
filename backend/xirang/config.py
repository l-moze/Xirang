"""集中配置与默认值（design D2/D3/D5/D7/D8/D10/D11/D12）。

M0 仅定义与加载默认值；启动自检的真实校验由 M2/M4 填充。
"""

from __future__ import annotations

from dataclasses import dataclass

MIB = 1024 * 1024


@dataclass(frozen=True, slots=True)
class XirangConfig:
    """MVP 全部已确定的默认配置值。"""

    # D2 API
    host: str = "127.0.0.1"
    task_text_max_chars: int = 16_000
    idempotency_key_ttl_seconds: int = 24 * 3600

    # D3 调度与线程池
    max_concurrent_tasks: int = 2
    max_queued_tasks: int = 16
    docker_thread_pool_size: int = 4
    cleanup_retry_interval_seconds: float = 5.0
    shutdown_timeout_seconds: float = 20.0

    # D5 LLM
    llm_model: str = ""
    llm_api_key: str = ""
    llm_base_url: str = ""
    llm_call_timeout_seconds: int = 120
    # 部署级重试上限：只能收紧活动 ProviderProfile 的按类别策略，不能放宽
    # （Phase 2 P-PROVIDER）。
    llm_max_retries: int = 3
    llm_retry_base_delay_seconds: float = 1.0
    # 能力开关：第三方兼容端点可能不支持这些参数；显式配置决定是否发送，
    # 不在运行时静默吞掉参数错误（D5）。默认值来自活动 ProviderProfile，
    # 环境变量可显式覆盖（P-PROVIDER）。
    llm_send_strict: bool = True
    llm_send_parallel_tool_calls: bool = True
    llm_send_store: bool = False
    # P-PROVIDER：每个控制面进程只解析一个活动 provider profile；模型名仍由
    # llm_model 提供，registry 不做逐任务选模或路由。默认值与
    # xirang.llm.profiles.DEFAULT_PROVIDER_PROFILE_ID 一致（有同步测试）。
    llm_provider_profile_id: str = "openai-compat"
    # P-RUNTIME-3：供应商侧工具协议拒绝（如 400 tool_use_failed）的独立纠偏上限。
    # 被拒请求不返回 usage、迭代计数不递增，因此迭代/token 预算无法约束该循环；
    # 墙钟预算与取消优先继续生效，上限耗尽按既有 llm_error 收口。
    tool_protocol_max_corrections: int = 2

    # D7 工作区
    workspace_zip_max_bytes: int = 20 * MIB
    workspace_unpacked_max_bytes: int = 100 * MIB
    workspace_max_files: int = 10_000
    workspace_single_file_max_bytes: int = 20 * MIB
    workspace_transfer_timeout_seconds: int = 120
    artifact_retention_seconds: int = 24 * 3600
    # P-TASK-1A Git 来源：部署级精确主机 allowlist。空 = 未配置合格出口，
    # 带 workspace_source=git 的请求一律 503 workspace_source_unavailable。
    # 真实 clone 需 M9-0 出口 gate 与 fetch 沙箱，本版本不实现。
    git_source_allowed_hosts: tuple[str, ...] = ()

    # D8 容器
    sandbox_image: str = "xirang-sandbox:dev"
    sandbox_instance_id: str = "xirang-default"
    sandbox_stop_timeout_seconds: int = 10
    sandbox_uid: int = 10_001
    sandbox_gid: int = 10_001
    sandbox_memory_bytes: int = 512 * MIB
    sandbox_cpus: float = 1.0
    sandbox_pids_limit: int = 128
    sandbox_workspace_tmpfs_bytes: int = 256 * MIB
    sandbox_tmp_tmpfs_bytes: int = 64 * MIB

    # D10 事件与 SSE
    subscriber_queue_max_events: int = 100
    sse_heartbeat_seconds: int = 15

    # D11 上下文
    observation_eventlog_max_bytes: int = 64 * 1024
    context_fallback_max_rounds: int = 20
    context_token_target: int = 100_000

    # D12 预算与熔断
    iteration_budget: int = 50
    token_soft_limit: int = 200_000
    global_time_budget_seconds: int = 600
    cleanup_reserve_seconds: int = 30
    command_timeout_seconds: int = 30
    command_output_limit_bytes: int = 64 * 1024
    observation_projection_max_chars: int = 10_000
    dead_loop_threshold: int = 3
    finished_task_retention_seconds: int = 24 * 3600
    finished_task_max_count: int = 1_000
    eventlog_max_bytes: int = 4 * MIB
    artifact_zip_max_bytes: int = 100 * MIB


def load_config() -> XirangConfig:
    """加载配置：LLM 凭据从环境读取，其余用已确定的默认值（D5）。

    凭据只存在于控制面进程环境，不写入代码或日志（D8/D10）。活动
    provider profile 由 `XIRANG_LLM_PROVIDER_PROFILE` 选择：未注册 ID 直接失败
    关闭，不静默回退默认 profile（P-PROVIDER）。
    """
    import os

    # 延迟导入避免 config（最内层）对 llm 包的静态依赖，与 validate_startup 一致。
    from xirang.llm.profiles import DEFAULT_PROVIDER_PROFILE_ID, get_provider_profile

    def _bool(name: str, default: bool) -> bool:
        raw = os.environ.get(name)
        if raw is None:
            return default
        value = raw.strip().lower()
        if value in {"1", "true", "yes", "on"}:
            return True
        if value in {"0", "false", "no", "off"}:
            return False
        raise ValueError(f"{name} must be a boolean value")

    selected = os.environ.get("XIRANG_LLM_PROVIDER_PROFILE", "").strip()
    profile = get_provider_profile(selected or DEFAULT_PROVIDER_PROFILE_ID)

    return XirangConfig(
        llm_model=os.environ.get("XIRANG_LLM_MODEL", ""),
        # 鉴权与端点地址按 profile 声明的环境变量引用读取，值不进入 profile。
        llm_api_key=os.environ.get(profile.api_key_env, ""),
        llm_base_url=os.environ.get(profile.base_url_env, ""),
        llm_provider_profile_id=profile.profile_id,
        llm_send_strict=_bool("XIRANG_LLM_SEND_STRICT", profile.send_strict),
        llm_send_parallel_tool_calls=_bool(
            "XIRANG_LLM_SEND_PARALLEL_TOOL_CALLS", profile.send_parallel_tool_calls
        ),
        llm_send_store=_bool("XIRANG_LLM_SEND_STORE", profile.send_store),
    )


def validate_startup(config: XirangConfig) -> None:
    """启动自检：M2 校验 Docker 与沙箱镜像；工作区/调度部分由 M4 汇总。"""
    # 延迟导入避免 config（最内层）对 sandbox 包的静态依赖环。
    from xirang.sandbox.backend import validate_sandbox_environment

    validate_sandbox_environment(config)
