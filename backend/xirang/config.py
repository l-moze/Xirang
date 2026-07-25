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

    # D5 LLM
    llm_call_timeout_seconds: int = 120
    llm_max_retries: int = 3

    # D7 工作区
    workspace_zip_max_bytes: int = 20 * MIB
    workspace_unpacked_max_bytes: int = 100 * MIB
    workspace_max_files: int = 10_000
    workspace_single_file_max_bytes: int = 20 * MIB

    # D8 容器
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
    """加载配置。M0 仅返回默认值；环境覆盖机制随实现里程碑落地。"""
    return XirangConfig()


def validate_startup(config: XirangConfig) -> None:
    """启动自检占位：真实校验（Docker、镜像、tmpfs 限制等）由 M2/M4 填充。"""
    raise NotImplementedError("启动自检在 M2/M4 实现")
