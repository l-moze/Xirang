"""bash / finish 工具的严格 JSON Schema（design D5/D6）。

严格模式要求：additionalProperties=false，全部属性列入 required。
"""

from __future__ import annotations

from typing import Any

BASH_COMMAND_MAX_CHARS = 16_000
FINISH_RESULT_MAX_CHARS = 8_000

BASH_TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "在任务沙箱的 /workspace 中以无状态 shell 执行一条命令。",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": f"要执行的 shell 命令，最大 {BASH_COMMAND_MAX_CHARS} 字符。",
                },
            },
            "required": ["command"],
            "additionalProperties": False,
        },
    },
}

FINISH_TOOL_SCHEMA: dict[str, Any] = {
    "type": "function",
    "function": {
        "name": "finish",
        "description": "以最终说明提交任务完成；只有该行动能使任务成功。",
        "strict": True,
        "parameters": {
            "type": "object",
            "properties": {
                "result": {
                    "type": "string",
                    "description": f"任务最终说明，最大 {FINISH_RESULT_MAX_CHARS} 字符。",
                },
            },
            "required": ["result"],
            "additionalProperties": False,
        },
    },
}

TOOL_SCHEMAS: list[dict[str, Any]] = [BASH_TOOL_SCHEMA, FINISH_TOOL_SCHEMA]
