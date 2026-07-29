"""workspace_source 输入契约校验（Phase 2 P-TASK-1）。"""

from __future__ import annotations

import json

import pytest

from xirang.contracts.workspace_source import (
    WorkspaceSourceError,
    parse_workspace_source,
)


def _raw(**fields: object) -> str:
    return json.dumps(fields)


class TestParseValid:
    def test_minimal_git_source(self) -> None:
        source = parse_workspace_source(_raw(type="git", url="https://github.com/octo/repo"))
        assert source.host == "github.com"
        assert source.ref is None
        assert source.depth == 1

    def test_full_fields(self) -> None:
        source = parse_workspace_source(
            _raw(
                type="git",
                url="https://github.com/octo/repo.git",
                ref="main",
                depth=50,
            )
        )
        assert source.ref == "main"
        assert source.depth == 50

    def test_commit_id_ref(self) -> None:
        commit = "a" * 40
        source = parse_workspace_source(
            _raw(type="git", url="https://github.com/octo/repo", ref=commit)
        )
        assert source.ref == commit


class TestParseInvalid:
    @pytest.mark.parametrize(
        "raw",
        [
            "not json",
            '"just a string"',
            _raw(type="svn", url="https://github.com/octo/repo"),
            _raw(type="git", url="https://github.com/octo/repo", alias="x"),
            _raw(type="git"),
            _raw(type="git", url=""),
            _raw(type="git", url="http://github.com/octo/repo"),
            _raw(type="git", url="ssh://git@github.com/octo/repo"),
            _raw(type="git", url="git@github.com:octo/repo.git"),
            _raw(type="git", url="file:///tmp/repo"),
            _raw(type="git", url="https://user:pw@github.com/octo/repo"),
            _raw(type="git", url="https://github.com/octo/repo?token=abc"),
            _raw(type="git", url="https://github.com/octo/repo#readme"),
            _raw(type="git", url="https://github.com:8443/octo/repo"),
            _raw(type="git", url="https://127.0.0.1/octo/repo"),
            _raw(type="git", url="https://[::1]/octo/repo"),
            _raw(type="git", url="https://169.254.169.254/latest/meta-data"),
        ],
    )
    def test_rejected(self, raw: str) -> None:
        with pytest.raises(WorkspaceSourceError):
            parse_workspace_source(raw)

    @pytest.mark.parametrize(
        "ref",
        [
            "",
            "   ",
            "-f",
            "refs/heads/a:refs/heads/b",
            "a..b",
            "a b",
            "@{1}",
            "@",
            "/main",
            "main/",
            "main.",
        ],
    )
    def test_bad_ref(self, ref: str) -> None:
        with pytest.raises(WorkspaceSourceError):
            parse_workspace_source(_raw(type="git", url="https://github.com/octo/repo", ref=ref))

    @pytest.mark.parametrize("depth", [0, 51, -1, "1", 1.5, True])
    def test_bad_depth(self, depth: object) -> None:
        with pytest.raises(WorkspaceSourceError):
            parse_workspace_source(
                _raw(type="git", url="https://github.com/octo/repo", depth=depth)
            )

    @pytest.mark.parametrize("ref", ["main", "feature/x-y_z", "v1.2.3", "refs/heads/main"])
    def test_good_ref(self, ref: str) -> None:
        source = parse_workspace_source(
            _raw(type="git", url="https://github.com/octo/repo", ref=ref)
        )
        assert source.ref == ref
