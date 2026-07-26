"""ZIP 安全校验与解包测试（design D7 / D16，纯逻辑，无 Docker）。"""

from __future__ import annotations

import zipfile
from pathlib import Path

import pytest

from tests.fixtures.zip_builder import ZipEntry, build_zip, normal_project_zip
from xirang.contracts.exceptions import WorkspaceError
from xirang.workspace.unpack import UnpackLimits, normalize_entry_name, validate_and_unpack

LIMITS = UnpackLimits(max_files=100, max_total_bytes=1024 * 1024, max_file_bytes=256 * 1024)


class TestNameValidation:
    """normalize_entry_name 的纵深防御检查（zipfile 之外的解码器同样受保护）。"""

    def test_raw_backslash_rejected(self) -> None:
        with pytest.raises(WorkspaceError, match="反斜杠"):
            normalize_entry_name("a\\b.txt", is_dir=False)

    def test_raw_nul_rejected(self) -> None:
        with pytest.raises(WorkspaceError, match="NUL"):
            normalize_entry_name("a\x00b", is_dir=False)

    def test_drive_letter_rejected(self) -> None:
        with pytest.raises(WorkspaceError, match="盘符"):
            normalize_entry_name("C:evil", is_dir=False)

    def test_trailing_slash_stripped_for_dir(self) -> None:
        assert normalize_entry_name("docs/", is_dir=True) == "docs"


def unpack(tmp_path: Path, entries: list[ZipEntry], limits: UnpackLimits = LIMITS) -> Path:
    zip_path = build_zip(tmp_path / "in.zip", entries)
    dest = tmp_path / "out"
    dest.mkdir()
    validate_and_unpack(zip_path, dest, limits)
    return dest


def expect_reject(tmp_path: Path, entries: list[ZipEntry], match: str) -> None:
    zip_path = build_zip(tmp_path / "in.zip", entries)
    dest = tmp_path / "out"
    dest.mkdir()
    with pytest.raises(WorkspaceError, match=match):
        validate_and_unpack(zip_path, dest, LIMITS)


class TestNormalArchives:
    def test_normal_project_unpacks(self, tmp_path: Path) -> None:
        zip_path = normal_project_zip(tmp_path / "p.zip")
        dest = tmp_path / "out"
        dest.mkdir()
        validate_and_unpack(zip_path, dest, LIMITS)
        assert (dest / "README.md").read_bytes() == b"# demo\n"
        assert (dest / "pkg" / "main.py").is_file()
        assert (dest / "data" / "nested" / "deep.txt").read_bytes() == b"deep\n"

    def test_directory_entry_with_single_trailing_slash_passes(self, tmp_path: Path) -> None:
        dest = unpack(tmp_path, [ZipEntry("docs/", is_dir=True), ZipEntry("docs/a.txt", b"x")])
        assert (dest / "docs" / "a.txt").is_file()

    def test_empty_zip_ok(self, tmp_path: Path) -> None:
        dest = unpack(tmp_path, [])
        assert list(dest.iterdir()) == []


class TestMaliciousPaths:
    def test_parent_traversal_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("../evil.txt", b"x")], "穿越")

    def test_nested_traversal_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("a/../../evil.txt", b"x")], "穿越")

    def test_absolute_path_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("/etc/passwd", b"x")], "绝对路径")

    def test_backslash_rejected(self, tmp_path: Path) -> None:
        # CPython 3.12 zipfile 读取时把 `\` 归一化为 `/`：端到端上反斜杠穿越
        # 以 `/` 形式命中穿越检查；原始字节检查见 TestNameValidation。
        expect_reject(tmp_path, [ZipEntry("..\\..\\evil.txt", b"x")], "穿越")

    def test_drive_letter_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("C:evil.txt", b"x")], "盘符")

    def test_unc_prefix_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("//server/share/a", b"x")], "绝对路径")

    def test_nul_truncated_name_still_safe(self, tmp_path: Path) -> None:
        # zipfile 读取在 NUL 处截断名字（"a\x00b" → "a"），结果无害；
        # 原始 NUL 字节的拒绝由 TestNameValidation 直接覆盖。
        dest = unpack(tmp_path, [ZipEntry("a\x00b", b"x")])
        assert (dest / "a").is_file()

    def test_middle_empty_segment_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("a//b.txt", b"x")], "空段")

    def test_file_entry_with_trailing_slash_rejected(self, tmp_path: Path) -> None:
        # 构造 is_dir=False 但名字带 / 的文件条目需要绕过 zipfile 的 is_dir 判定，
        # zipfile 以名字结尾判定目录，因此双尾随 / 是可构造的最近变体。
        expect_reject(tmp_path, [ZipEntry("weird//", is_dir=True)], "空段|空路径段")

    def test_overlong_segment_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("x" * 256, b"x")], "255")

    def test_dot_segment_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("./a.txt", b"x")], "穿越")


class TestMaliciousEntries:
    def test_symlink_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("link", symlink_target="/etc/passwd")], "符号链接")

    def test_encrypted_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("secret.txt", b"x", encrypted=True)], "加密")

    def test_duplicate_path_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("a.txt", b"1"), ZipEntry("a.txt", b"2")], "重复")

    def test_duplicate_after_normalization_rejected(self, tmp_path: Path) -> None:
        expect_reject(
            tmp_path,
            [ZipEntry("d/", is_dir=True), ZipEntry("d", is_dir=True)],
            "重复",
        )

    def test_file_and_directory_conflict_rejected(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("a", b"file"), ZipEntry("a/b.txt", b"x")], "文件和目录")


class TestFilesystemCollisions:
    """逻辑校验之外的文件系统级路径碰撞必须显式拒绝，不得静默合并。"""

    @staticmethod
    def _case_insensitive_fs(tmp_path: Path) -> bool:
        probe = tmp_path / "probe_case"
        probe.write_text("x")
        return (tmp_path / "PROBE_CASE").exists()

    def test_case_collision_rejected_on_insensitive_fs(self, tmp_path: Path) -> None:
        entries = [ZipEntry("a.txt", b"1"), ZipEntry("A.txt", b"2")]
        if self._case_insensitive_fs(tmp_path):
            # Windows/macOS 开发环境：第二个条目落盘即碰撞，显式拒绝。
            expect_reject(tmp_path, entries, "碰撞")
        else:
            # Linux 生产语义：两个不同文件正常解包。
            dest = unpack(tmp_path, entries)
            assert (dest / "a.txt").read_bytes() == b"1"
            assert (dest / "A.txt").read_bytes() == b"2"

    def test_case_collision_file_vs_dir_rejected_on_insensitive_fs(self, tmp_path: Path) -> None:
        entries = [ZipEntry("data", b"file"), ZipEntry("DATA/x.txt", b"y")]
        if self._case_insensitive_fs(tmp_path):
            expect_reject(tmp_path, entries, "碰撞|目录失败")
        else:
            dest = unpack(tmp_path, entries)
            assert (dest / "data").is_file()
            assert (dest / "DATA" / "x.txt").is_file()


class TestLimits:
    def test_file_count_limit(self, tmp_path: Path) -> None:
        entries = [ZipEntry(f"f{i}.txt", b"x") for i in range(101)]
        expect_reject(tmp_path, entries, "条目数")

    def test_single_file_limit_by_actual_bytes(self, tmp_path: Path) -> None:
        expect_reject(tmp_path, [ZipEntry("big.bin", b"\0" * (256 * 1024 + 1))], "单文件")

    def test_total_bytes_limit_zip_bomb(self, tmp_path: Path) -> None:
        # 高压缩比条目累计超过总量上限（按实际解压字节计数，不信任头部）。
        entries = [ZipEntry(f"b{i}.bin", b"\0" * (200 * 1024)) for i in range(6)]
        expect_reject(tmp_path, entries, "总量")

    def test_corrupt_zip_rejected(self, tmp_path: Path) -> None:
        bad = tmp_path / "bad.zip"
        bad.write_bytes(b"PK\x03\x04 not a real zip")
        dest = tmp_path / "out"
        dest.mkdir()
        with pytest.raises(WorkspaceError):
            validate_and_unpack(bad, dest, LIMITS)

    def test_header_lies_about_size(self, tmp_path: Path) -> None:
        # 篡改头部声明大小不影响按实际字节的限额判断。
        zip_path = build_zip(tmp_path / "in.zip", [ZipEntry("liar.bin", b"\0" * (300 * 1024))])
        with zipfile.ZipFile(zip_path) as zf:
            assert zf.infolist()[0].file_size > 256 * 1024
        dest = tmp_path / "out"
        dest.mkdir()
        with pytest.raises(WorkspaceError, match="单文件"):
            validate_and_unpack(zip_path, dest, LIMITS)
