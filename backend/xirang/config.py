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
    llm_max_retries: int = 3
    llm_retry_base_delay_seconds: float = 1.0
    # 能力开关：第三方兼容端点可能不支持这些参数；显式配置决定是否发送，
    # 不在运行时静默吞掉参数错误（D5）。
    llm_send_strict: bool = True
    llm_send_parallel_tool_calls: bool = True
    llm_send_store: bool = False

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

    凭据只存在于控制面进程环境，不写入代码或日志（D8/D10）。
    """
    import os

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

    return XirangConfig(
        llm_model=os.environ.get("XIRANG_LLM_MODEL", ""),
        llm_api_key=os.environ.get("XIRANG_LLM_API_KEY", ""),
        llm_base_url=os.environ.get("XIRANG_LLM_BASE_URL", ""),
        llm_send_strict=_bool("XIRANG_LLM_SEND_STRICT", True),
        llm_send_parallel_tool_calls=_bool("XIRANG_LLM_SEND_PARALLEL_TOOL_CALLS", True),
        llm_send_store=_bool("XIRANG_LLM_SEND_STORE", False),
    )


def validate_startup(config: XirangConfig) -> None:
    """启动自检：M2 校验 Docker 与沙箱镜像；工作区/调度部分由 M4 汇总。"""
    # 延迟导入避免 config（最内层）对 sandbox 包的静态依赖环。
    from xirang.sandbox.backend import validate_sandbox_environment

    validate_sandbox_environment(config)
