"""暂存与产物留存清理（design D7/D13）。

M3 只提供幂等清理函数；启动时机与定时调度由 M4 装配。
"""

from __future__ import annotations

import shutil
from pathlib import Path


def purge_all_staging(staging_root: Path) -> int:
    """删除全部任务暂存目录（服务启动清理）；返回删除的目录数。"""
    if not staging_root.is_dir():
        return 0
    removed = 0
    for child in staging_root.iterdir():
        if child.is_dir():
            shutil.rmtree(child)
            removed += 1
    return removed


def purge_expired_artifacts(artifacts_root: Path, retention_seconds: int, now_ts: float) -> int:
    """删除超过保留期的产物目录（按目录修改时间）；幂等，返回删除数。"""
    if not artifacts_root.is_dir():
        return 0
    removed = 0
    cutoff = now_ts - retention_seconds
    for child in artifacts_root.iterdir():
        if not child.is_dir():
            continue
        try:
            mtime = child.stat().st_mtime
        except OSError:
            continue
        if mtime < cutoff:
            shutil.rmtree(child)
            removed += 1
    return removed
