"""暂存与产物留存清理测试（design D7/D13，纯逻辑）。"""

from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

import pytest

from xirang.workspace.retention import purge_all_staging, purge_expired_artifacts


class TestStagingPurge:
    def test_purges_all_task_dirs(self, tmp_path: Path) -> None:
        for task in ("t1", "t2"):
            (tmp_path / task / "content").mkdir(parents=True)
        assert purge_all_staging(tmp_path) == 2
        assert list(tmp_path.iterdir()) == []

    def test_idempotent_and_missing_root(self, tmp_path: Path) -> None:
        assert purge_all_staging(tmp_path) == 0
        assert purge_all_staging(tmp_path / "missing") == 0

    def test_delete_failure_is_not_reported_as_success(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        (tmp_path / "task").mkdir()

        def fail_delete(path: Path) -> None:
            raise OSError(f"cannot delete {path}")

        monkeypatch.setattr(shutil, "rmtree", fail_delete)
        with pytest.raises(OSError, match="cannot delete"):
            purge_all_staging(tmp_path)


class TestArtifactRetention:
    def test_removes_only_expired(self, tmp_path: Path) -> None:
        old = tmp_path / "old-task"
        fresh = tmp_path / "fresh-task"
        for d in (old, fresh):
            d.mkdir()
            (d / "workspace.zip").write_bytes(b"PK")
        expired_ts = time.time() - 25 * 3600
        os.utime(old, (expired_ts, expired_ts))
        removed = purge_expired_artifacts(tmp_path, 24 * 3600, time.time())
        assert removed == 1
        assert not old.exists()
        assert fresh.exists()

    def test_idempotent(self, tmp_path: Path) -> None:
        assert purge_expired_artifacts(tmp_path, 3600, time.time()) == 0
        assert purge_expired_artifacts(tmp_path / "missing", 3600, time.time()) == 0

    def test_delete_failure_is_not_reported_as_success(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        expired = tmp_path / "expired"
        expired.mkdir()
        old = time.time() - 7200
        os.utime(expired, (old, old))

        def fail_delete(path: Path) -> None:
            raise OSError(f"cannot delete {path}")

        monkeypatch.setattr(shutil, "rmtree", fail_delete)
        with pytest.raises(OSError, match="cannot delete"):
            purge_expired_artifacts(tmp_path, 3600, time.time())
