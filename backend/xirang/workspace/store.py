"""LocalWorkspaceStore：`WorkspaceStore` 端口的真实实现（design D7）。

暂存目录按任务 ID 隔离；校验失败在创建沙箱之前发生（stage 不接触沙箱）；
注入/导出经 `SandboxBackend` 归档通道完成，不把宿主目录挂载进容器。
"""

from __future__ import annotations

import asyncio
import contextlib
import os
import re
import shutil
import tarfile
from pathlib import Path

from xirang.config import XirangConfig
from xirang.contracts.exceptions import WorkspaceError
from xirang.contracts.ports import SandboxBackend
from xirang.workspace.export import pack_workspace_tar_to_zip
from xirang.workspace.unpack import UnpackLimits, validate_and_unpack

_TASK_ID_RE = re.compile(r"^[A-Za-z0-9_-]+$")

ARTIFACT_NAME = "workspace.zip"


class LocalWorkspaceStore:
    """基于本地目录的暂存与产物管理，每任务一个隔离子目录。"""

    def __init__(
        self,
        config: XirangConfig,
        sandbox: SandboxBackend,
        *,
        staging_root: Path,
        artifacts_root: Path,
    ) -> None:
        self._config = config
        self._sandbox = sandbox
        self._staging_root = staging_root
        self._artifacts_root = artifacts_root
        staging_root.mkdir(parents=True, exist_ok=True)
        artifacts_root.mkdir(parents=True, exist_ok=True)

    # ---- 端口实现 ------------------------------------------------------

    async def stage(self, task_id: str, archive_path: Path | None) -> None:
        """校验并解包上传 ZIP 到任务暂存目录；未提供归档时建立空工作区。"""
        content_dir = self._content_dir(task_id)
        if content_dir.exists():
            raise WorkspaceError(f"任务 {task_id} 的工作区已暂存")
        try:
            content_dir.mkdir(parents=True)
            if archive_path is None:
                return
            size = archive_path.stat().st_size
            if size > self._config.workspace_zip_max_bytes:
                raise WorkspaceError(
                    f"上传 ZIP {size} 字节超过上限 {self._config.workspace_zip_max_bytes}"
                )
            limits = UnpackLimits(
                max_files=self._config.workspace_max_files,
                max_total_bytes=self._config.workspace_unpacked_max_bytes,
                max_file_bytes=self._config.workspace_single_file_max_bytes,
            )
            await asyncio.to_thread(validate_and_unpack, archive_path, content_dir, limits)
        except WorkspaceError:
            await self.cleanup(task_id)
            raise
        except OSError as exc:
            await self.cleanup(task_id)
            raise WorkspaceError(f"暂存工作区失败: {exc}") from exc

    async def inject(self, task_id: str, sandbox_id: str) -> None:
        """把已暂存内容复制进沙箱 /workspace（空工作区为 no-op）。"""
        content_dir = self._content_dir(task_id)
        if not content_dir.is_dir():
            raise WorkspaceError(f"任务 {task_id} 没有已暂存的工作区")
        if not any(content_dir.iterdir()):
            return
        tar_path = self._staging_dir(task_id) / "inject.tar"
        uid, gid = self._config.sandbox_uid, self._config.sandbox_gid

        def _build_tar() -> None:
            def _owned(info: tarfile.TarInfo) -> tarfile.TarInfo:
                info.uid, info.gid = uid, gid
                info.uname = info.gname = ""
                return info

            with tarfile.open(tar_path, "w") as tar:
                for child in sorted(content_dir.iterdir()):
                    tar.add(child, arcname=child.name, filter=_owned)

        try:
            await asyncio.to_thread(_build_tar)
            await self._sandbox.put_workspace(sandbox_id, tar_path)
        except (tarfile.TarError, OSError) as exc:
            raise WorkspaceError(f"构建注入归档失败: {exc}") from exc
        finally:
            # 注入归档最大可达解压上限（100MiB），不能滞留到任务结束。
            await asyncio.to_thread(_unlink_quiet, tar_path)

    async def export(self, task_id: str, sandbox_id: str) -> Path:
        """从沙箱导出 /workspace，校验大小与完整性后原子落为产物 ZIP。

        产物可见性与本次导出结果绑定：写入唯一临时文件、校验通过后
        原子替换正式产物；本次失败时临时文件与既有旧产物一并移除，
        避免"本次失败但仍能查询到旧产物"的状态混淆。
        """
        artifact_dir = self._artifacts_root / self._safe_task_id(task_id)
        artifact_dir.mkdir(parents=True, exist_ok=True)
        tar_path = artifact_dir / "export.tar.tmp"
        zip_tmp = artifact_dir / (ARTIFACT_NAME + ".tmp")
        zip_path = artifact_dir / ARTIFACT_NAME
        try:
            await self._sandbox.get_workspace(sandbox_id, tar_path)
            await asyncio.to_thread(
                pack_workspace_tar_to_zip,
                tar_path,
                zip_tmp,
                self._config.artifact_zip_max_bytes,
            )
            await asyncio.to_thread(os.replace, zip_tmp, zip_path)
            return zip_path
        except BaseException:
            await asyncio.to_thread(_unlink_quiet, zip_tmp)
            await asyncio.to_thread(_unlink_quiet, zip_path)
            raise
        finally:
            await asyncio.to_thread(_unlink_quiet, tar_path)

    async def cleanup(self, task_id: str) -> None:
        """删除任务暂存目录（幂等；产物按留存策略另行清理）。"""
        staging_dir = self._staging_dir(task_id)
        await asyncio.to_thread(shutil.rmtree, staging_dir, True)

    # ---- 查询辅助 ------------------------------------------------------

    def artifact_path(self, task_id: str) -> Path | None:
        """成功导出的产物路径；不存在返回 None。"""
        path = self._artifacts_root / self._safe_task_id(task_id) / ARTIFACT_NAME
        return path if path.is_file() else None

    # ---- 内部 ----------------------------------------------------------

    @staticmethod
    def _safe_task_id(task_id: str) -> str:
        if not _TASK_ID_RE.match(task_id):
            raise WorkspaceError(f"非法任务 ID: {task_id!r}")
        return task_id

    def _staging_dir(self, task_id: str) -> Path:
        return self._staging_root / self._safe_task_id(task_id)

    def _content_dir(self, task_id: str) -> Path:
        return self._staging_dir(task_id) / "content"


def _unlink_quiet(path: Path) -> None:
    with contextlib.suppress(OSError):
        path.unlink(missing_ok=True)
