"""DockerSandboxBackend：`SandboxBackend` 端口的真实实现（design D3/D8/D9）。

停止语义（M1 审计闭合项）：`stop()` 成功返回当且仅当容器已确认停止；
`remove()` 成功返回当且仅当容器已确认不存在。任何无法确认的状态都以
`SandboxError` 上抛，绝不静默假设成功。
"""

from __future__ import annotations

import contextlib
import json
import time
from pathlib import Path
from typing import Any

from docker.errors import DockerException, ImageNotFound, NotFound
from requests.exceptions import RequestException

from xirang.config import XirangConfig
from xirang.contracts.events import Observation
from xirang.contracts.exceptions import SandboxError
from xirang.contracts.status import ObservationStatus
from xirang.sandbox.docker_client import ThreadLocalDockerClients
from xirang.sandbox.pool import SandboxThreadPool

MANAGED_LABEL = "xirang.managed"
TASK_ID_LABEL = "xirang.task_id"
INSTANCE_LABEL = "xirang.instance"

_CHUNK_BYTES = 1024 * 1024
_RUNNER_ARGV_PREFIX = ["python3", "/opt/xirang/command_runner.py"]
# reload 后视为"已停止"的容器状态；running/paused/restarting 都不算。
_STOPPED_STATUSES = frozenset({"exited", "dead", "created", "removing"})

_VALID_OBSERVATION_STATUSES = {s.value for s in ObservationStatus}


def _container_options(config: XirangConfig, labels: dict[str, str]) -> dict[str, Any]:
    """返回任务容器与启动探针共用的强制隔离参数。"""
    return {
        "detach": True,
        "user": f"{config.sandbox_uid}:{config.sandbox_gid}",
        "read_only": True,
        "cap_drop": ["ALL"],
        "security_opt": ["no-new-privileges"],
        "network_mode": "none",
        "mem_limit": config.sandbox_memory_bytes,
        "nano_cpus": int(config.sandbox_cpus * 1_000_000_000),
        "pids_limit": config.sandbox_pids_limit,
        "tmpfs": {
            "/workspace": (
                f"size={config.sandbox_workspace_tmpfs_bytes},"
                f"uid={config.sandbox_uid},gid={config.sandbox_gid}"
            ),
            "/tmp": f"size={config.sandbox_tmp_tmpfs_bytes}",
        },
        "init": True,
        "working_dir": "/workspace",
        "labels": labels,
    }


class DockerSandboxBackend:
    """每任务一个容器；所有 Docker 调用经专用线程池（D3）。"""

    def __init__(
        self,
        config: XirangConfig,
        *,
        pool: SandboxThreadPool | None = None,
        clients: ThreadLocalDockerClients | None = None,
    ) -> None:
        self._config = config
        self._pool = pool or SandboxThreadPool(config.docker_thread_pool_size)
        # HTTP 超时必须大于单命令超时 + Runner 宽限，否则正常命令会被误判断线。
        self._clients = clients or ThreadLocalDockerClients(
            timeout_seconds=config.command_timeout_seconds + 60
        )

    # ---- 生命周期 -----------------------------------------------------

    async def create(self, task_id: str) -> str:
        config = self._config

        def _create() -> str:
            client = self._clients.get()
            container = client.containers.run(
                config.sandbox_image,
                command=["sleep", "infinity"],
                **_container_options(
                    config,
                    {
                        MANAGED_LABEL: "true",
                        TASK_ID_LABEL: task_id,
                        INSTANCE_LABEL: config.sandbox_instance_id,
                    },
                ),
            )
            return str(container.id)

        try:
            return await self._pool.run(_create)
        except (DockerException, RequestException) as exc:
            raise SandboxError(f"failed to create sandbox for task {task_id}: {exc}") from exc

    async def exec(self, sandbox_id: str, tool_call_id: str, command: str) -> Observation:
        """经 command_runner 执行单命令（D9）。

        Runner 自身失败、exec 通道断线或信封不可解析都视为不可信状态：
        立即销毁容器并抛 `SandboxError`（不读容器内文件作为结果）。
        """
        config = self._config
        argv = [
            *_RUNNER_ARGV_PREFIX,
            "--timeout",
            str(config.command_timeout_seconds),
            "--output-limit",
            str(config.command_output_limit_bytes),
            "--",
            command,
        ]

        def _exec() -> tuple[int | None, bytes, bytes]:
            client = self._clients.get()
            container = client.containers.get(sandbox_id)
            exit_code, output = container.exec_run(argv, demux=True)
            stdout, stderr = output
            return exit_code, stdout or b"", stderr or b""

        try:
            exit_code, stdout, stderr = await self._pool.run(_exec)
        except (DockerException, RequestException) as exc:
            await self._destroy_after_failure(sandbox_id)
            raise SandboxError(f"sandbox exec channel failed: {exc}") from exc
        if exit_code != 0:
            await self._destroy_after_failure(sandbox_id)
            raise SandboxError(
                f"command runner failed with exit code {exit_code}: "
                f"{stderr.decode('utf-8', errors='replace')[:2000]}"
            )
        try:
            envelope = json.loads(stdout.decode("utf-8"))
            return self._observation_from_envelope(tool_call_id, envelope)
        except (ValueError, KeyError, TypeError) as exc:
            await self._destroy_after_failure(sandbox_id)
            raise SandboxError(f"command runner envelope is not parseable: {exc}") from exc

    async def stop(self, sandbox_id: str) -> None:
        """停止容器；成功返回 = 容器已确认停止（幂等；不存在视为已停止）。"""
        config = self._config

        def _stop() -> None:
            client = self._clients.get()
            try:
                container = client.containers.get(sandbox_id)
            except NotFound:
                return  # 已删除 ⇒ 必然已停止
            container.stop(timeout=config.sandbox_stop_timeout_seconds)
            container.reload()
            if container.status not in _STOPPED_STATUSES:
                raise SandboxError(
                    f"container {sandbox_id[:12]} still `{container.status}` after stop"
                )

        try:
            await self._pool.run(_stop)
        except SandboxError:
            raise
        except NotFound:
            return
        except (DockerException, RequestException) as exc:
            raise SandboxError(f"cannot confirm sandbox stopped: {exc}") from exc

    async def remove(self, sandbox_id: str) -> None:
        """强制删除容器；成功返回 = 容器已确认不存在（幂等）。"""

        def _remove() -> None:
            client = self._clients.get()
            try:
                container = client.containers.get(sandbox_id)
            except NotFound:
                return
            try:
                container.remove(force=True)
            except NotFound:
                return
            try:
                client.containers.get(sandbox_id)
            except NotFound:
                return
            raise SandboxError(f"container {sandbox_id[:12]} still exists after remove")

        try:
            await self._pool.run(_remove)
        except SandboxError:
            raise
        except (DockerException, RequestException) as exc:
            raise SandboxError(f"cannot confirm sandbox removed: {exc}") from exc

    async def put_workspace(self, sandbox_id: str, tar_path: Path) -> None:
        """经 exec 通道把 tar 流式注入 /workspace（D7）。

        Docker 归档 API 不支持只读 rootfs 容器且不覆盖 tmpfs 挂载，
        因此以容器内 `tar -x` 读 stdin 的方式注入；以沙箱用户身份解包，
        注入内容天然归属 uid 10001。传输受总限期约束；任何失败都销毁
        容器（终止容器内 tar exec，不留残余通道）。
        """
        transfer_deadline_s = self._config.workspace_transfer_timeout_seconds

        def _put() -> None:
            deadline = time.monotonic() + transfer_deadline_s
            client = self._clients.get()
            exec_id = client.api.exec_create(
                sandbox_id,
                ["tar", "-xf", "-", "-C", "/workspace"],
                stdin=True,
                stdout=True,
                stderr=True,
            )["Id"]
            sock = client.api.exec_start(exec_id, socket=True)
            try:
                raw = getattr(sock, "_sock", sock)
                with contextlib.suppress(AttributeError, OSError, ValueError):
                    raw.settimeout(30.0)  # 单次写入卡死不占线程超过 30 秒
                with tar_path.open("rb") as src:
                    while chunk := src.read(_CHUNK_BYTES):
                        if time.monotonic() > deadline:
                            raise SandboxError("workspace inject transfer timed out")
                        raw.sendall(chunk)
            finally:
                sock.close()  # 关闭 stdin，容器内 tar 收到 EOF 后退出
            exit_code = self._wait_exec_exit(client, exec_id)
            if exit_code != 0:
                raise SandboxError(f"inject tar exited with {exit_code}")

        try:
            await self._pool.run(_put)
        except SandboxError:
            await self._destroy_after_failure(sandbox_id)
            raise
        except (DockerException, RequestException, OSError) as exc:
            await self._destroy_after_failure(sandbox_id)
            raise SandboxError(f"failed to inject workspace: {exc}") from exc

    async def get_workspace(self, sandbox_id: str, tar_path: Path) -> None:
        """经 exec 通道把 /workspace 打为 tar 流式导出（D7）。

        归档 API 不含 tmpfs 内容，因此以容器内 `tar -c` 写 stdout 导出；
        tar 体量受 /workspace tmpfs 上限约束。传输受总限期约束；任何
        失败都销毁容器（终止容器内 tar exec，不留残余通道）。
        """
        cap = self._config.sandbox_workspace_tmpfs_bytes + 64 * 1024 * 1024
        transfer_deadline_s = self._config.workspace_transfer_timeout_seconds

        def _get() -> None:
            deadline = time.monotonic() + transfer_deadline_s
            client = self._clients.get()
            exec_id = client.api.exec_create(
                sandbox_id,
                ["tar", "-cf", "-", "-C", "/workspace", "."],
                stdout=True,
                stderr=True,
            )["Id"]
            stream = client.api.exec_start(exec_id, stream=True, demux=True)
            total = 0
            stderr_tail = b""
            with tar_path.open("wb") as out:
                for stdout_chunk, stderr_chunk in stream:
                    if time.monotonic() > deadline:
                        raise SandboxError("workspace export transfer timed out")
                    if stderr_chunk:
                        stderr_tail = (stderr_tail + stderr_chunk)[-2000:]
                    if not stdout_chunk:
                        continue
                    total += len(stdout_chunk)
                    if total > cap:
                        raise SandboxError("workspace tar exceeds tmpfs capacity bound")
                    out.write(stdout_chunk)
            exit_code = self._wait_exec_exit(client, exec_id)
            if exit_code != 0:
                raise SandboxError(
                    f"export tar exited with {exit_code}: "
                    f"{stderr_tail.decode('utf-8', errors='replace')}"
                )

        try:
            await self._pool.run(_get)
        except SandboxError:
            await self._destroy_after_failure(sandbox_id)
            raise
        except (DockerException, RequestException, OSError) as exc:
            await self._destroy_after_failure(sandbox_id)
            raise SandboxError(f"failed to export workspace: {exc}") from exc

    @staticmethod
    def _wait_exec_exit(client: Any, exec_id: str, timeout_seconds: float = 60.0) -> int:
        """轮询 exec 直至退出并返回退出码；超时视为通道不可信。"""
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            state = client.api.exec_inspect(exec_id)
            if not state.get("Running", False):
                exit_code = state.get("ExitCode")
                return int(exit_code) if exit_code is not None else -1
            time.sleep(0.05)
        raise SandboxError("workspace exec did not finish in time")

    async def remove_managed(self) -> int:
        """删除全部受管容器（单控制面启动遗留回收，幂等）；返回删除数。"""

        def _purge() -> int:
            client = self._clients.get()
            containers = client.containers.list(
                all=True,
                filters={"label": [f"{MANAGED_LABEL}=true"]},
            )
            removed = 0
            for container in containers:
                try:
                    container.remove(force=True)
                    removed += 1
                except NotFound:
                    continue
            return removed

        try:
            return await self._pool.run(_purge)
        except (DockerException, RequestException) as exc:
            raise SandboxError(f"failed to purge managed containers: {exc}") from exc

    # ---- 内部 ----------------------------------------------------------

    async def _destroy_after_failure(self, sandbox_id: str) -> None:
        """exec 不可信后的尽力销毁；失败不掩盖原始错误（调用方仍会抛出）。"""
        with contextlib.suppress(SandboxError):
            await self.remove(sandbox_id)

    def _observation_from_envelope(
        self, tool_call_id: str, envelope: dict[str, Any]
    ) -> Observation:
        status = envelope["status"]
        if status not in _VALID_OBSERVATION_STATUSES:
            raise ValueError(f"unknown observation status `{status}`")
        exit_code = envelope["exit_code"]
        if exit_code is not None and not isinstance(exit_code, int):
            raise ValueError("exit_code must be int or null")
        return Observation(
            tool_call_id=tool_call_id,
            status=ObservationStatus(status),
            exit_code=exit_code,
            stdout=str(envelope["stdout"]),
            stderr=str(envelope["stderr"]),
            truncated=bool(envelope["truncated"]),
            duration_ms=int(envelope["duration_ms"]),
        )


def validate_sandbox_environment(config: XirangConfig) -> None:
    """启动自检（D8/D13）：真实创建探针并验证镜像与隔离参数。"""
    import docker

    client: Any = None
    probe: Any = None
    try:
        client = docker.from_env(timeout=30)
        client.ping()
        client.images.get(config.sandbox_image)
    except ImageNotFound as exc:
        raise SandboxError(
            f"sandbox image `{config.sandbox_image}` not found; build it from sandbox/ first"
        ) from exc
    except (DockerException, RequestException) as exc:
        raise SandboxError(f"Docker daemon is not reachable: {exc}") from exc

    probe_command = [
        "sh",
        "-c",
        (
            "test -f /opt/xirang/command_runner.py && "
            f'test "$(id -u)" = "{config.sandbox_uid}" && '
            "touch /workspace/.xirang-probe && "
            "! touch /.xirang-root-write-probe"
        ),
    ]
    try:
        probe = client.containers.run(
            config.sandbox_image,
            command=probe_command,
            **_container_options(
                config,
                {
                    MANAGED_LABEL: "true",
                    TASK_ID_LABEL: "startup-probe",
                    INSTANCE_LABEL: config.sandbox_instance_id,
                },
            ),
        )
        probe.reload()
        host = probe.attrs["HostConfig"]
        tmpfs = host.get("Tmpfs") or {}
        expected_nano_cpus = int(config.sandbox_cpus * 1_000_000_000)
        constraints_ok = (
            host.get("ReadonlyRootfs") is True
            and host.get("NetworkMode") == "none"
            and host.get("Memory") == config.sandbox_memory_bytes
            and host.get("NanoCpus") == expected_nano_cpus
            and host.get("PidsLimit") == config.sandbox_pids_limit
            and f"size={config.sandbox_workspace_tmpfs_bytes}" in tmpfs.get("/workspace", "")
            and f"size={config.sandbox_tmp_tmpfs_bytes}" in tmpfs.get("/tmp", "")
        )
        result = probe.wait(timeout=30)
        if int(result.get("StatusCode", -1)) != 0 or not constraints_ok:
            logs = probe.logs(stdout=True, stderr=True).decode("utf-8", errors="replace")[:1000]
            raise SandboxError(f"sandbox startup probe failed isolation checks: {logs}")
    except SandboxError:
        raise
    except (DockerException, RequestException, KeyError, TypeError, ValueError) as exc:
        raise SandboxError(f"sandbox startup probe failed: {exc}") from exc
    finally:
        if probe is not None:
            with contextlib.suppress(DockerException, RequestException):
                probe.remove(force=True)
