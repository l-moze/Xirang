"""工作区导出与 Store 契约测试（design D7/D12，Fake Sandbox，无 Docker）。"""

from __future__ import annotations

import io
import tarfile
import zipfile
from pathlib import Path

import pytest

from tests.fixtures.fake_sandbox import FakeSandboxBackend
from tests.fixtures.zip_builder import normal_project_zip
from xirang.config import XirangConfig
from xirang.contracts.exceptions import SandboxError, WorkspaceError
from xirang.workspace.export import pack_workspace_tar_to_zip
from xirang.workspace.store import LocalWorkspaceStore


def make_store(
    tmp_path: Path, sandbox: FakeSandboxBackend | None = None
) -> tuple[LocalWorkspaceStore, FakeSandboxBackend]:
    box = sandbox or FakeSandboxBackend()
    store = LocalWorkspaceStore(
        XirangConfig(),
        box,
        staging_root=tmp_path / "staging",
        artifacts_root=tmp_path / "artifacts",
    )
    return store, box


def write_workspace_tar(path: Path, files: dict[str, bytes]) -> Path:
    with tarfile.open(path, "w") as tar:
        root = tarfile.TarInfo("workspace")
        root.type = tarfile.DIRTYPE
        tar.addfile(root)
        for name, data in files.items():
            info = tarfile.TarInfo(f"workspace/{name}")
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return path


class TestPackTarToZip:
    def test_pack_strips_workspace_prefix(self, tmp_path: Path) -> None:
        tar = write_workspace_tar(tmp_path / "w.tar", {"a.txt": b"A", "d/b.txt": b"B"})
        zip_path = tmp_path / "out.zip"
        pack_workspace_tar_to_zip(tar, zip_path, 10 * 1024 * 1024)
        with zipfile.ZipFile(zip_path) as zf:
            assert sorted(zf.namelist()) == ["a.txt", "d/b.txt"]
            assert zf.read("a.txt") == b"A"

    def test_pack_skips_symlink_members(self, tmp_path: Path) -> None:
        tar_path = tmp_path / "w.tar"
        with tarfile.open(tar_path, "w") as tar:
            info = tarfile.TarInfo("workspace/link")
            info.type = tarfile.SYMTYPE
            info.linkname = "/etc/passwd"
            tar.addfile(info)
            reg = tarfile.TarInfo("workspace/ok.txt")
            reg.size = 2
            tar.addfile(reg, io.BytesIO(b"ok"))
        zip_path = tmp_path / "out.zip"
        pack_workspace_tar_to_zip(tar_path, zip_path, 10 * 1024 * 1024)
        with zipfile.ZipFile(zip_path) as zf:
            assert zf.namelist() == ["ok.txt"]

    def test_pack_size_limit_fails_as_workspace_error(self, tmp_path: Path) -> None:
        import os

        tar = write_workspace_tar(tmp_path / "w.tar", {"rand.bin": os.urandom(300_000)})
        zip_path = tmp_path / "out.zip"
        with pytest.raises(WorkspaceError, match="上限"):
            pack_workspace_tar_to_zip(tar, zip_path, 100_000)
        assert not zip_path.exists()  # 超限产物不残留

    def test_pack_deflates_file_entries(self, tmp_path: Path) -> None:
        # 回归：显式 ZipInfo 默认 STORED，产物必须实际压缩。
        tar = write_workspace_tar(tmp_path / "w.tar", {"rep.txt": b"xirang " * 20_000})
        zip_path = tmp_path / "out.zip"
        pack_workspace_tar_to_zip(tar, zip_path, 10 * 1024 * 1024)
        with zipfile.ZipFile(zip_path) as zf:
            info = zf.getinfo("rep.txt")
            assert info.compress_type == zipfile.ZIP_DEFLATED
            assert info.compress_size < info.file_size


class TestRootPrefix:
    """导出 tar 根前缀必须显式约束，不得静默丢文件（审计 P2）。"""

    def _tar_with_names(self, path: Path, names: dict[str, bytes]) -> Path:
        with tarfile.open(path, "w") as tar:
            for name, data in names.items():
                info = tarfile.TarInfo(name)
                info.size = len(data)
                tar.addfile(info, io.BytesIO(data))
        return path

    def test_dot_prefix_accepted(self, tmp_path: Path) -> None:
        tar = self._tar_with_names(tmp_path / "w.tar", {"./a.txt": b"A", "./d/b.txt": b"B"})
        zip_path = tmp_path / "out.zip"
        pack_workspace_tar_to_zip(tar, zip_path, 10 * 1024 * 1024)
        with zipfile.ZipFile(zip_path) as zf:
            assert sorted(zf.namelist()) == ["a.txt", "d/b.txt"]

    def test_bare_root_member_rejected_not_dropped(self, tmp_path: Path) -> None:
        tar = self._tar_with_names(tmp_path / "w.tar", {"file.txt": b"X"})
        with pytest.raises(WorkspaceError, match="根前缀"):
            pack_workspace_tar_to_zip(tar, tmp_path / "out.zip", 10 * 1024 * 1024)

    def test_unexpected_root_prefix_rejected(self, tmp_path: Path) -> None:
        tar = self._tar_with_names(tmp_path / "w.tar", {"other/file.txt": b"X"})
        with pytest.raises(WorkspaceError, match="根前缀"):
            pack_workspace_tar_to_zip(tar, tmp_path / "out.zip", 10 * 1024 * 1024)

    def test_mixed_roots_producing_duplicate_rejected(self, tmp_path: Path) -> None:
        # `.` 与 `workspace` 双根映射到同一路径：显式失败且不残留半成品。
        tar = self._tar_with_names(tmp_path / "w.tar", {"./a.txt": b"1", "workspace/a.txt": b"2"})
        out = tmp_path / "out.zip"
        with pytest.raises(WorkspaceError, match="重复"):
            pack_workspace_tar_to_zip(tar, out, 10 * 1024 * 1024)
        assert not out.exists()

    def test_intermediate_empty_path_segment_rejected(self, tmp_path: Path) -> None:
        tar = self._tar_with_names(tmp_path / "w.tar", {"workspace//a.txt": b"X"})
        with pytest.raises(WorkspaceError, match="空段"):
            pack_workspace_tar_to_zip(tar, tmp_path / "out.zip", 10 * 1024 * 1024)

    @pytest.mark.parametrize(
        "names",
        [
            {"workspace/a": b"file", "workspace/a/b.txt": b"child"},
            {"workspace/a/b.txt": b"child", "workspace/a": b"file"},
        ],
    )
    def test_file_directory_conflict_rejected(
        self, tmp_path: Path, names: dict[str, bytes]
    ) -> None:
        tar = self._tar_with_names(tmp_path / "w.tar", names)
        out = tmp_path / "out.zip"
        with pytest.raises(WorkspaceError, match="文件和目录"):
            pack_workspace_tar_to_zip(tar, out, 10 * 1024 * 1024)
        assert not out.exists()


class TestExportAtomicity:
    """产物可见性与本次导出结果绑定（审计 P1）。"""

    async def test_failed_reexport_removes_stale_artifact(self, tmp_path: Path) -> None:
        store, box = make_store(tmp_path)
        await store.stage("task-1", None)
        box.workspace_files = {"v1.txt": b"first"}
        first = await store.export("task-1", "sb-1")
        assert first.is_file()

        box.export_error = SandboxError("exec channel died")
        with pytest.raises(SandboxError):
            await store.export("task-1", "sb-1")
        # 本次失败：旧产物一并移除，查询不到"看似可用"的过期产物。
        assert store.artifact_path("task-1") is None

    async def test_pack_failure_removes_stale_artifact_and_tmp(self, tmp_path: Path) -> None:
        from dataclasses import replace as dc_replace

        box = FakeSandboxBackend()
        store = LocalWorkspaceStore(
            dc_replace(XirangConfig(), artifact_zip_max_bytes=100),
            box,
            staging_root=tmp_path / "staging",
            artifacts_root=tmp_path / "artifacts",
        )
        artifact_dir = tmp_path / "artifacts" / "task-1"
        artifact_dir.mkdir(parents=True)
        (artifact_dir / "workspace.zip").write_bytes(b"stale")
        import os

        box.workspace_files = {"big.bin": os.urandom(4096)}
        with pytest.raises(WorkspaceError, match="上限"):
            await store.export("task-1", "sb-1")
        assert store.artifact_path("task-1") is None
        assert list(artifact_dir.glob("*.tmp")) == []  # 临时文件不残留

    async def test_successful_reexport_replaces_artifact(self, tmp_path: Path) -> None:
        store, box = make_store(tmp_path)
        box.workspace_files = {"r.txt": b"v1"}
        await store.export("task-1", "sb-1")
        box.workspace_files = {"r.txt": b"v2"}
        artifact = await store.export("task-1", "sb-1")
        with zipfile.ZipFile(artifact) as zf:
            assert zf.read("r.txt") == b"v2"


class TestStoreContract:
    async def test_stage_inject_export_roundtrip(self, tmp_path: Path) -> None:
        store, box = make_store(tmp_path)
        archive = normal_project_zip(tmp_path / "up.zip")
        await store.stage("task-1", archive)
        await store.inject("task-1", "sb-1")
        assert box.injected and box.injected[0][0] == "sb-1"
        names = box.injected[0][1]
        assert any("README.md" in n for n in names)
        # 注入归档用后即删，不滞留暂存目录（回归：inject.tar 清理）。
        assert not (tmp_path / "staging" / "task-1" / "inject.tar").exists()

        box.workspace_files = {"result.txt": b"done"}
        artifact = await store.export("task-1", "sb-1")
        assert artifact.is_file()
        with zipfile.ZipFile(artifact) as zf:
            assert zf.read("result.txt") == b"done"
        assert store.artifact_path("task-1") == artifact

    async def test_stage_none_creates_empty_workspace(self, tmp_path: Path) -> None:
        store, box = make_store(tmp_path)
        await store.stage("task-1", None)
        await store.inject("task-1", "sb-1")
        assert box.injected == []  # 空工作区不注入

    async def test_stage_rejects_oversized_archive_before_sandbox(self, tmp_path: Path) -> None:
        store, box = make_store(tmp_path)
        big = tmp_path / "big.zip"
        big.write_bytes(b"\0" * (21 * 1024 * 1024))
        with pytest.raises(WorkspaceError, match="上限"):
            await store.stage("task-1", big)
        # 校验失败发生在创建沙箱之前：无任何沙箱交互，暂存不残留。
        assert box.created == [] and box.injected == []
        assert not (tmp_path / "staging" / "task-1").exists()

    async def test_stage_failure_cleans_partial_staging(self, tmp_path: Path) -> None:
        from tests.fixtures.zip_builder import ZipEntry, build_zip

        store, _ = make_store(tmp_path)
        evil = build_zip(
            tmp_path / "evil.zip",
            [ZipEntry("ok.txt", b"x"), ZipEntry("../escape.txt", b"x")],
        )
        with pytest.raises(WorkspaceError):
            await store.stage("task-1", evil)
        assert not (tmp_path / "staging" / "task-1").exists()
        assert not (tmp_path / "escape.txt").exists()

    async def test_inject_without_stage_fails(self, tmp_path: Path) -> None:
        store, _ = make_store(tmp_path)
        with pytest.raises(WorkspaceError, match="暂存"):
            await store.inject("task-1", "sb-1")

    async def test_duplicate_stage_rejected(self, tmp_path: Path) -> None:
        store, _ = make_store(tmp_path)
        await store.stage("task-1", None)
        with pytest.raises(WorkspaceError, match="已暂存"):
            await store.stage("task-1", None)

    async def test_cleanup_idempotent(self, tmp_path: Path) -> None:
        store, _ = make_store(tmp_path)
        await store.stage("task-1", None)
        await store.cleanup("task-1")
        await store.cleanup("task-1")
        assert not (tmp_path / "staging" / "task-1").exists()

    async def test_malicious_task_id_rejected(self, tmp_path: Path) -> None:
        store, _ = make_store(tmp_path)
        with pytest.raises(WorkspaceError, match="任务 ID"):
            await store.stage("../evil", None)

    async def test_artifact_path_absent_before_export(self, tmp_path: Path) -> None:
        store, _ = make_store(tmp_path)
        assert store.artifact_path("task-1") is None
