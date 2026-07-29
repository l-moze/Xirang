"""任务工作区来源声明（Phase 2 P-TASK-1 输入契约）。

第一版只注册 `{"type": "git", "url", "ref?", "depth?"}`。本模块只做入队前的
静态校验：URL 形态、ref/depth 合法性与字段白名单。真实 clone 由 M9 的受控
fetch 沙箱完成；部署未配置合格出口时由 API 层返回
`503 workspace_source_unavailable`，本模块不参与能力判定。
"""

from __future__ import annotations

import ipaddress
import json
import re
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

_ALLOWED_KEYS = {"type", "url", "ref", "depth"}
_COMMIT_HEX = re.compile(r"[0-9a-fA-F]{40}")
# git check-ref-format 的保守子集：拒绝 refspec、前导选项与控制字符。
_REF_FORBIDDEN = re.compile(r"[\x00-\x20~^:?*\[\\]")
_DEPTH_MIN = 1
_DEPTH_MAX = 50


class WorkspaceSourceError(ValueError):
    """workspace_source 声明非法；API 层映射为 invalid_request。"""


@dataclass(frozen=True, slots=True)
class GitWorkspaceSource:
    """校验通过的公开匿名 HTTPS Git 来源。"""

    url: str
    host: str
    ref: str | None
    depth: int


def _validate_ref(ref: Any) -> str | None:
    if ref is None:
        return None
    if not isinstance(ref, str) or not ref.strip():
        raise WorkspaceSourceError("ref 必须是非空字符串或 null")
    value = ref.strip()
    if _COMMIT_HEX.fullmatch(value):
        return value
    if (
        value.startswith("-")
        or ":" in value  # refspec
        or ".." in value
        or value.startswith("/")
        or value.endswith("/")
        or value.endswith(".")
        or "@{" in value
        or value == "@"
        or _REF_FORBIDDEN.search(value)
    ):
        raise WorkspaceSourceError(
            "ref 只接受完整 commit ID 或单一 branch/tag 名，不接受 refspec 或前导选项"
        )
    return value


def _validate_depth(depth: Any) -> int:
    if depth is None:
        return 1
    if isinstance(depth, bool) or not isinstance(depth, int):
        raise WorkspaceSourceError("depth 必须是 1-50 的整数")
    if not (_DEPTH_MIN <= depth <= _DEPTH_MAX):
        raise WorkspaceSourceError("depth 必须在 1-50 之间")
    return depth


def _validate_url(url: Any) -> tuple[str, str]:
    if not isinstance(url, str) or not url.strip():
        raise WorkspaceSourceError("url 必须是非空字符串")
    value = url.strip()
    try:
        parts = urlsplit(value)
    except ValueError as exc:
        raise WorkspaceSourceError(f"url 无法解析: {exc}") from exc
    if parts.scheme.lower() != "https":
        raise WorkspaceSourceError("只接受公开匿名 HTTPS Git URL")
    if parts.username is not None or parts.password is not None:
        raise WorkspaceSourceError("url 不得携带 userinfo 凭据")
    if parts.query or parts.fragment:
        raise WorkspaceSourceError("url 不得携带 query 或 fragment")
    host = parts.hostname
    if not host:
        raise WorkspaceSourceError("url 缺少主机名")
    try:
        port = parts.port
    except ValueError as exc:
        raise WorkspaceSourceError("url 端口非法") from exc
    if port not in (None, 443):
        raise WorkspaceSourceError("url 只接受 443 端口")
    try:
        ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        raise WorkspaceSourceError("url 不接受 IP literal 主机")
    return value, host


def parse_workspace_source(raw: str) -> GitWorkspaceSource:
    """解析并校验 `workspace_source` JSON form 字段。"""
    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise WorkspaceSourceError("workspace_source 必须是合法 JSON") from exc
    if not isinstance(data, dict):
        raise WorkspaceSourceError("workspace_source 必须是 JSON 对象")
    unknown = set(data) - _ALLOWED_KEYS
    if unknown:
        raise WorkspaceSourceError(f"workspace_source 含未知字段: {', '.join(sorted(unknown))}")
    if data.get("type") != "git":
        raise WorkspaceSourceError('workspace_source.type 当前只注册 "git"')
    url, host = _validate_url(data.get("url"))
    ref = _validate_ref(data.get("ref"))
    depth = _validate_depth(data.get("depth"))
    return GitWorkspaceSource(url=url, host=host, ref=ref, depth=depth)
