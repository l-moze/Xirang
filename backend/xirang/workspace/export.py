"""导出打包：容器 /workspace tar → 产物 ZIP（design D7/D12）。"""

from __future__ import annotations

import contextlib
import tarfile
import zipfile
from pathlib import Path

from xirang.contracts.exceptions import WorkspaceError
from xirang.workspace.unpack import normalize_entry_name

_CHUNK = 1024 * 1024


def _relative_member_name(member_name: str) -> str | None:
    """剥离导出 tar 的顶层前缀；根目录本身返回 None。

    只接受 `.`（tar -C /workspace .）或 `workspace`（归档 API 形态）作为
    根前缀；其他形态说明后端产出的归档不符合契约，显式失败而不是静默
    丢文件或错误重解释路径。
    """
    raw_parts = member_name.split("/")
    # 允许根目录条目的单个尾随 `/`，但不把中间空段静默归一化。
    # 例如 `workspace//file.txt` 必须拒绝，否则异常归档会被重解释为
    # `workspace/file.txt`，与入站 D16 路径规则不一致。
    if any(not part for part in raw_parts[:-1]):
        raise WorkspaceError(f"导出 tar 路径包含空段: {member_name!r}")
    parts = raw_parts[:-1] if raw_parts and raw_parts[-1] == "" else raw_parts
    if not parts:
        return None
    if parts[0] not in (".", "workspace"):
        raise WorkspaceError(f"导出 tar 根前缀异常: {member_name!r}")
    rel = "/".join(parts[1:])
    return rel or None


def pack_workspace_tar_to_zip(tar_path: Path, zip_path: Path, max_zip_bytes: int) -> None:
    """把 /workspace 的 tar 归档转写为产物 ZIP，并校验大小与完整性。

    只收录普通文件与目录；符号链接、设备等特殊成员以及名称不安全的
    成员被跳过（沙箱内容不可信，产物 ZIP 必须可被安全解压）。
    超过导出上限按 `workspace_error` 失败（D12）。
    """
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    seen: set[str] = set()
    file_paths: set[str] = set()
    implicit_dirs: set[str] = set()
    try:
        with (
            tarfile.open(tar_path) as tar,
            zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf,
        ):
            for member in tar:
                rel = _relative_member_name(member.name)
                if rel is None:
                    continue
                try:
                    rel = normalize_entry_name(rel, is_dir=member.isdir())
                except WorkspaceError:
                    continue  # 沙箱内的异常命名不进入产物
                if not (member.isdir() or member.isreg()):
                    continue
                # 双根前缀（./ 与 workspace/）或异常归档可能产生重名条目：
                # 显式失败，不写出含重复路径的产物 ZIP。
                if rel in seen:
                    raise WorkspaceError(f"导出归档包含重复路径: {rel!r}")
                seen.add(rel)
                parts = rel.split("/")
                parents = {"/".join(parts[:index]) for index in range(1, len(parts))}
                if parents & file_paths or (not member.isdir() and rel in implicit_dirs):
                    raise WorkspaceError(f"导出归档中路径同时是文件和目录: {rel!r}")
                if member.isdir():
                    if rel in file_paths:
                        raise WorkspaceError(f"导出归档中路径同时是文件和目录: {rel!r}")
                    implicit_dirs.add(rel)
                    zf.writestr(zipfile.ZipInfo(rel + "/"), b"")
                    continue
                file_paths.add(rel)
                implicit_dirs.update(parents)
                src = tar.extractfile(member)
                if src is None:
                    continue
                # 显式 ZipInfo 的 compress_type 默认 STORED，必须手动指定，
                # 否则 ZipFile 构造参数中的 DEFLATED 会被静默忽略。
                entry = zipfile.ZipInfo(rel)
                entry.compress_type = zipfile.ZIP_DEFLATED
                with src, zf.open(entry, "w") as dst:
                    while True:
                        chunk = src.read(_CHUNK)
                        if not chunk:
                            break
                        dst.write(chunk)
    except WorkspaceError:
        with contextlib.suppress(OSError):
            zip_path.unlink(missing_ok=True)
        raise
    except (tarfile.TarError, OSError) as exc:
        with contextlib.suppress(OSError):
            zip_path.unlink(missing_ok=True)
        raise WorkspaceError(f"导出打包失败: {exc}") from exc

    size = zip_path.stat().st_size
    if size > max_zip_bytes:
        with contextlib.suppress(OSError):
            zip_path.unlink()
        raise WorkspaceError(f"导出产物 ZIP {size} 字节超过上限 {max_zip_bytes}")
    try:
        with zipfile.ZipFile(zip_path) as zf:
            bad = zf.testzip()
            if bad is not None:
                raise WorkspaceError(f"导出产物 ZIP 完整性校验失败: {bad!r}")
    except (zipfile.BadZipFile, OSError) as exc:
        raise WorkspaceError(f"导出产物 ZIP 无法验证: {exc}") from exc
