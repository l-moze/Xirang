"""测试用 ZIP 构造器：可生成含恶意条目的归档（仅测试使用）。

zipfile 在写入时会规范化条目名并重写 flag 位，因此反斜杠、NUL 名字和
加密标志需要在写入后按 ZIP 头结构做二进制补丁。
"""

from __future__ import annotations

import zipfile
from dataclasses import dataclass
from pathlib import Path

_LOCAL_SIG = b"PK\x03\x04"
_CENTRAL_SIG = b"PK\x01\x02"


@dataclass(slots=True)
class ZipEntry:
    name: str
    data: bytes = b""
    is_dir: bool = False
    symlink_target: str | None = None
    encrypted: bool = False


def _patch_records(
    data: bytearray,
    target_name: bytes,
    *,
    set_encrypted: bool = False,
    new_name: bytes | None = None,
) -> None:
    """在本地与中央目录头中就地修改指定条目的名字/加密位。"""
    if new_name is not None and len(new_name) != len(target_name):
        raise ValueError("替换名必须与占位名字节长度一致")
    i = 0
    while i <= len(data) - 4:
        sig = bytes(data[i : i + 4])
        if sig == _LOCAL_SIG:
            name_len = int.from_bytes(data[i + 26 : i + 28], "little")
            name = bytes(data[i + 30 : i + 30 + name_len])
            if name == target_name:
                if set_encrypted:
                    data[i + 6] |= 0x1
                if new_name is not None:
                    data[i + 30 : i + 30 + name_len] = new_name
            i += 30 + name_len
        elif sig == _CENTRAL_SIG:
            name_len = int.from_bytes(data[i + 28 : i + 30], "little")
            name = bytes(data[i + 46 : i + 46 + name_len])
            if name == target_name:
                if set_encrypted:
                    data[i + 8] |= 0x1
                if new_name is not None:
                    data[i + 46 : i + 46 + name_len] = new_name
            i += 46 + name_len
        else:
            i += 1


def build_zip(path: Path, entries: list[ZipEntry]) -> Path:
    renames: list[tuple[bytes, bytes]] = []
    encrypted_names: list[bytes] = []
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as zf:
        for index, entry in enumerate(entries):
            real_bytes = entry.name.encode("utf-8")
            written = entry.name
            # zipfile 会篡改这类名字：先用同字节长度的占位名写入，之后补丁替换。
            if "\\" in entry.name or "\x00" in entry.name:
                written = f"p{index}".ljust(len(real_bytes), "_")
                if len(written.encode()) != len(real_bytes):
                    raise ValueError(f"无法为 {entry.name!r} 生成等长占位名")
                renames.append((written.encode(), real_bytes))
            info = zipfile.ZipInfo(written)
            info.compress_type = zipfile.ZIP_DEFLATED
            if entry.is_dir:
                info.external_attr = 0o40755 << 16
                zf.writestr(info, b"")
                continue
            if entry.symlink_target is not None:
                info.external_attr = 0o120777 << 16
                zf.writestr(info, entry.symlink_target.encode())
                continue
            info.external_attr = 0o644 << 16
            if entry.encrypted:
                encrypted_names.append(written.encode())
            zf.writestr(info, entry.data)

    if renames or encrypted_names:
        data = bytearray(path.read_bytes())
        for name in encrypted_names:
            _patch_records(data, name, set_encrypted=True)
        for placeholder, real in renames:
            _patch_records(data, placeholder, new_name=real)
        path.write_bytes(bytes(data))
    return path


def normal_project_zip(path: Path) -> Path:
    """一个正常的小项目：目录条目带合法尾随 /（D16 修订回归样本）。"""
    return build_zip(
        path,
        [
            ZipEntry("README.md", b"# demo\n"),
            ZipEntry("pkg/", is_dir=True),
            ZipEntry("pkg/__init__.py", b""),
            ZipEntry("pkg/main.py", b"print('hi')\n"),
            ZipEntry("data/nested/deep.txt", b"deep\n"),  # 无显式目录条目
        ],
    )
