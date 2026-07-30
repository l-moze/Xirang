"""E2E 显式启用与凭据判定（design D15 / implementation-plan M5、M7）。

真实 LLM E2E 必须显式启用，不进默认 CI，不产生默认网络/费用依赖：
- `XIRANG_E2E=1` 启用开关
- `XIRANG_LLM_API_KEY` / `XIRANG_LLM_MODEL` 凭据（`XIRANG_LLM_BASE_URL` 可选）
- `XIRANG_LLM_PROVIDER_PROFILE` 可选：选择活动 provider profile（M7），
  未设置时用默认 profile，行为与 M7 前一致

缺少启用标志或凭据时 skip（不 fail，也不读取环境中的其他 API Key）。
"""

from __future__ import annotations

import os
from dataclasses import replace

import pytest

from xirang.config import XirangConfig


def _e2e_enabled() -> bool:
    return os.environ.get("XIRANG_E2E") == "1"


def real_llm_config() -> XirangConfig:
    """从 XIRANG_ 前缀环境变量构造真实 LLM 配置；缺凭据时 skip。"""
    if not _e2e_enabled():
        pytest.skip("真实 LLM E2E 未启用（设置 XIRANG_E2E=1 且提供凭据后运行）")
    api_key = os.environ.get("XIRANG_LLM_API_KEY")
    model = os.environ.get("XIRANG_LLM_MODEL")
    if not api_key or not model:
        pytest.skip("缺少 XIRANG_LLM_API_KEY / XIRANG_LLM_MODEL；E2E skip 而非 fail")
    defaults = XirangConfig()
    return replace(
        defaults,
        llm_api_key=api_key,
        llm_model=model,
        llm_base_url=os.environ.get("XIRANG_LLM_BASE_URL", ""),
        # 真实基线在所选活动 profile 下运行（M7 P-PROVIDER）；未选择时用默认 profile。
        llm_provider_profile_id=(
            os.environ.get("XIRANG_LLM_PROVIDER_PROFILE", "").strip()
            or defaults.llm_provider_profile_id
        ),
    )
