"""ZIP 安全校验与解包（design D7 / D16 ZIP 路径规则）。

任何校验失败都以 `WorkspaceError` 拒绝，且必须发生在创建沙箱之前
（由调用方保证顺序；本模块不接触沙箱）。
"""

from __future__ import annotations

import re
import stat
import zipfile
from dataclasses import dataclass
from pathlib import Path

from xirang.contracts.exceptions import WorkspaceError

_DRIVE_RE = re.compile(r"^[A-Za-z]:")
_MAX_SEGMENT_BYTES = 255
_CHUNK = 1024 * 1024


@dataclass(frozen=True, slots=True)
class UnpackLimits:
    """D7 解压限额。"""

    max_files: int
    max_total_bytes: int
    max_file_bytes: int


def normalize_entry_name(name: str, *, is_dir: bool) -> str:
    """按 D16 规则校验并规范化条目名；返回相对 POSIX 路径（不带尾随 /）。"""
    if not name:
        raise WorkspaceError("ZIP 条目名为空")
    if "\x00" in name:
        raise WorkspaceError(f"ZIP 条目名包含 NUL 字符: {name!r}")
    if "\\" in name:
        raise WorkspaceError(f"ZIP 条目名包含反斜杠: {name!r}")
    if _DRIVE_RE.match(name):
        raise WorkspaceError(f"ZIP 条目名包含盘符: {name!r}")
    if name.startswith("/"):
        # 同时覆盖绝对路径与 // 形式的 UNC 前缀。
        raise WorkspaceError(f"ZIP 条目名是绝对路径: {name!r}")
    core = name
    if core.endswith("/"):
        if not is_dir:
            raise WorkspaceError(f"普通文件条目不得以 / 结尾: {name!r}")
        core = core[:-1]  # 目录条目允许单个尾随 /
    if not core or core.endswith("/"):
        raise WorkspaceError(f"ZIP 条目名包含空路径段: {name!r}")
    segments = core.split("/")
    for segment in segments:
        if segment == "":
            raise WorkspaceError(f"ZIP 条目名包含中间空段: {name!r}")
        if segment in (".", ".."):
            raise WorkspaceError(f"ZIP 条目名包含路径穿越段: {name!r}")
        if len(segment.encode("utf-8")) > _MAX_SEGMENT_BYTES:
            raise WorkspaceError(f"ZIP 条目单段超过 {_MAX_SEGMENT_BYTES} 字节: {name!r}")
    return "/".join(segments)


def _entry_is_symlink(info: zipfile.ZipInfo) -> bool:
    return stat.S_ISLNK(info.external_attr >> 16)


def _entry_is_encrypted(info: zipfile.ZipInfo) -> bool:
    return bool(info.flag_bits & 0x1)


def _check_destination(dest_dir: Path, relative: str) -> Path:
    """规范化后再次校验目录穿越：目标必须落在 dest_dir 之内。"""
    target = dest_dir.joinpath(*relative.split("/"))
    resolved_root = dest_dir.resolve()
    resolved_target = target.resolve()
    if resolved_target != resolved_root and resolved_root not in resolved_target.parents:
        raise WorkspaceError(f"ZIP 条目解析后逃逸目标目录: {relative!r}")
    return target


def validate_and_unpack(zip_path: Path, dest_dir: Path, limits: UnpackLimits) -> None:
    """校验并把 ZIP 安全解包到 dest_dir；任何失败抛 WorkspaceError。

    不信任 ZIP 头部声明的大小：解压时按实际字节计数执行单文件与总量限额。
    非事务性：失败时 dest_dir 可能已写出部分文件，调用方（Store）负责
    清理整个暂存目录；不要绕过 `LocalWorkspaceStore.stage` 单独使用。
    """
    try:
        archive = zipfile.ZipFile(zip_path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise WorkspaceError(f"无法读取 ZIP 归档: {exc}") from exc
    with archive:
        infos = archive.infolist()
        if len(infos) > limits.max_files:
            raise WorkspaceError(f"ZIP 条目数超过上限 {limits.max_files}")
        seen: set[str] = set()
        file_paths: set[str] = set()
        implicit_dirs: set[str] = set()
        plan: list[tuple[zipfile.ZipInfo, str, bool]] = []
        for info in infos:
            if _entry_is_encrypted(info):
                raise WorkspaceError(f"ZIP 包含加密条目: {info.filename!r}")
            if _entry_is_symlink(info):
                raise WorkspaceError(f"ZIP 包含符号链接条目: {info.filename!r}")
            is_dir = info.is_dir()
            relative = normalize_entry_name(info.filename, is_dir=is_dir)
            if relative in seen:
                raise WorkspaceError(f"ZIP 包含重复条目: {relative!r}")
            seen.add(relative)
            if is_dir:
                implicit_dirs.add(relative)
            else:
                file_paths.add(relative)
                parts = relative.split("/")
                for i in range(1, len(parts)):
                    implicit_dirs.add("/".join(parts[:i]))
            plan.append((info, relative, is_dir))
        conflicts = file_paths & implicit_dirs
        if conflicts:
            raise WorkspaceError(f"ZIP 中路径同时是文件和目录: {sorted(conflicts)[:3]!r}")

        total_bytes = 0
        for info, relative, is_dir in plan:
            target = _check_destination(dest_dir, relative)
            if is_dir:
                try:
                    target.mkdir(parents=True, exist_ok=True)
                except OSError as exc:
                    raise WorkspaceError(f"创建解包目录失败: {relative!r}: {exc}") from exc
                continue
            try:
                target.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise WorkspaceError(f"创建解包目录失败: {relative!r}: {exc}") from exc
            # 逻辑重复已在上方拒绝；此处若目标已存在，说明发生了文件系统级
            # 路径碰撞（如大小写不敏感卷上的 a.txt/A.txt），显式拒绝而不是
            # 静默覆盖合并。
            if target.exists() or target.is_symlink():
                raise WorkspaceError(f"解包目标路径碰撞: {relative!r}")
            file_bytes = 0
            try:
                with archive.open(info) as src, target.open("wb") as dst:
                    while True:
                        chunk = src.read(_CHUNK)
                        if not chunk:
                            break
                        file_bytes += len(chunk)
                        total_bytes += len(chunk)
                        if file_bytes > limits.max_file_bytes:
                            raise WorkspaceError(
                                f"ZIP 单文件解压超过上限 {limits.max_file_bytes}: {relative!r}"
                            )
                        if total_bytes > limits.max_total_bytes:
                            raise WorkspaceError(f"ZIP 解压总量超过上限 {limits.max_total_bytes}")
                        dst.write(chunk)
            except zipfile.BadZipFile as exc:
                raise WorkspaceError(f"ZIP 条目损坏: {relative!r}: {exc}") from exc
            except OSError as exc:
                raise WorkspaceError(f"写入解包文件失败: {relative!r}: {exc}") from exc
