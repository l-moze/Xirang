"""API upload staging tests: temporary files must not survive upload failures."""

from __future__ import annotations

from pathlib import Path

import pytest

from xirang.api.routes import _spool_upload
from xirang.config import XirangConfig


class _FailingUpload:
    async def read(self, _: int) -> bytes:
        raise OSError("client disconnected")


async def test_spool_upload_removes_file_on_non_api_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))

    with pytest.raises(OSError, match="client disconnected"):
        await _spool_upload(_FailingUpload(), XirangConfig())  # type: ignore[arg-type]

    assert list(tmp_path.glob("xirang-upload-*.zip")) == []
