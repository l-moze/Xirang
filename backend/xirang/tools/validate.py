"""bash / finish 参数的本地 JSON 解析、Schema 与业务校验（design D5/D6）。

无论端点是否声明严格模式，平台都在本地再次校验；校验失败的请求不进入沙箱。
"""

from __future__ import annotations

import json

from xirang.tools.schemas import BASH_COMMAND_MAX_CHARS, FINISH_RESULT_MAX_CHARS

KNOWN_TOOLS = frozenset({"bash", "finish"})

_FIELD_BY_TOOL = {"bash": "command", "finish": "result"}
_LIMIT_BY_TOOL = {"bash": BASH_COMMAND_MAX_CHARS, "finish": FINISH_RESULT_MAX_CHARS}


def validate_tool_arguments(tool: str, raw_arguments: str) -> tuple[str | None, str | None]:
    """校验已知工具的参数，返回 (值, 错误)；恰好一个为 None。"""
    field = _FIELD_BY_TOOL[tool]
    limit = _LIMIT_BY_TOOL[tool]
    try:
        data = json.loads(raw_arguments)
    except ValueError:
        return None, f"invalid JSON in tool arguments for `{tool}`"
    if not isinstance(data, dict):
        return None, f"arguments for `{tool}` must be a JSON object"
    if set(data.keys()) != {field}:
        return None, f"arguments for `{tool}` must contain exactly one key `{field}`"
    value = data[field]
    if not isinstance(value, str):
        return None, f"`{field}` must be a string"
    if len(value) > limit:
        return None, f"`{field}` exceeds the maximum of {limit} characters"
    return value, None
