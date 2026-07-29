"""API 错误响应结构与 code↔HTTP 状态码映射（design D16）。

该映射属 Web 适配层，只在 `xirang.api` 中定义；M0 仅落地数据/常量，不含路由。
"""

from __future__ import annotations

from typing import Any

API_ERROR_HTTP_STATUS: dict[str, int] = {
    "invalid_request": 400,
    "task_not_found": 404,
    "invalid_state": 409,
    "queue_full": 429,
    "internal_error": 500,
    # P-TASK-1A：部署未配置合格 Git 受控出口时的失败关闭响应。
    "workspace_source_unavailable": 503,
}


def error_response(code: str, message: str) -> dict[str, Any]:
    """D16 统一错误响应结构：{"error": {"code": ..., "message": ...}}。"""
    if code not in API_ERROR_HTTP_STATUS:
        raise ValueError(f"未知 API 错误 code: {code}")
    return {"error": {"code": code, "message": message}}
