"""Provider / Model Profile registry 测试（Phase 2 P-PROVIDER / M7）。

覆盖：未知模型默认 experimental、未注册 profile 失败关闭、profile 与投影不含
凭据或 base URL、按错误类别划分的重试上限、控制面配置只选一个活动 profile、
准入结论绑定证据日期与轨迹版本。
"""

from __future__ import annotations

import dataclasses
import json
import re

import pytest

from xirang.config import XirangConfig, load_config
from xirang.contracts.ports import ProviderProfileProjection
from xirang.llm.profiles import (
    DEFAULT_PROVIDER_PROFILE_ID,
    MODEL_PROFILES,
    PROVIDER_PROFILES,
    LLMErrorCategory,
    ModelAdmission,
    ModelProfile,
    ProviderProfile,
    RetryPolicy,
    UnknownProviderProfile,
    get_model_profile,
    get_provider_profile,
    resolve_active_profile,
)

_URL_LIKE = re.compile(r"https?://")
_SECRET_FIELD_NAMES = {
    "api_key",
    "key",
    "token",
    "secret",
    "base_url",
    "url",
    "headers",
    "header",
    "authorization",
}


class TestAdmissionRegistry:
    def test_admission_values(self) -> None:
        assert {a.value for a in ModelAdmission} == {
            "verified_baseline",
            "experimental",
            "incompatible",
        }

    def test_only_bailian_qwen_is_verified_baseline(self) -> None:
        # 只有 2026-07-26 固定 campaign 证据下的百炼 qwen3.7-flash 达 Stage 2 gate。
        verified = {
            key
            for key, profile in MODEL_PROFILES.items()
            if profile.admission is ModelAdmission.VERIFIED_BASELINE
        }
        assert verified == {("bailian", "qwen3.7-flash")}

    def test_verified_baseline_binds_fixed_evidence(self) -> None:
        profile = MODEL_PROFILES[("bailian", "qwen3.7-flash")]
        assert profile.evidence_date == "2026-07-26"
        assert profile.evidence_harness_version
        assert profile.evidence_tool_schema_version
        assert profile.verified_scenarios

    def test_groq_models_are_experimental_with_failure_fingerprints(self) -> None:
        for model in ("openai/gpt-oss-20b", "openai/gpt-oss-120b", "llama-3.3-70b-versatile"):
            profile = MODEL_PROFILES[("groq", model)]
            assert profile.admission is ModelAdmission.EXPERIMENTAL
            assert profile.failure_fingerprints, model

    def test_admission_claims_carry_evidence(self) -> None:
        # 任何已验证场景或失败指纹都必须绑定证据日期与轨迹版本，
        # 不得把可漂移模型别名描述为永久能力。
        for profile in MODEL_PROFILES.values():
            if profile.verified_scenarios or profile.failure_fingerprints:
                assert profile.evidence_date, profile.model
                assert profile.evidence_harness_version, profile.model
                assert profile.evidence_tool_schema_version, profile.model

    def test_verified_baseline_requires_scenarios(self) -> None:
        for profile in MODEL_PROFILES.values():
            if profile.admission is ModelAdmission.VERIFIED_BASELINE:
                assert profile.verified_scenarios, profile.model

    def test_registered_model_key_matches_profile_fields(self) -> None:
        for (provider_id, model), profile in MODEL_PROFILES.items():
            assert profile.provider_id == provider_id
            assert profile.model == model
            assert provider_id in PROVIDER_PROFILES


class TestUnknownModel:
    def test_unknown_model_defaults_to_experimental(self) -> None:
        profile = get_model_profile("groq", "brand-new-model")
        assert profile.admission is ModelAdmission.EXPERIMENTAL
        assert profile.verified_scenarios == ()
        assert profile.failure_fingerprints == ()
        assert profile.evidence_date is None

    def test_admission_does_not_transfer_across_providers(self) -> None:
        # 准入绑定 (provider, model)：同名模型换端点不继承已验证基线。
        assert get_model_profile("groq", "qwen3.7-flash").admission is ModelAdmission.EXPERIMENTAL

    def test_empty_model_is_experimental(self) -> None:
        profile = get_model_profile(DEFAULT_PROVIDER_PROFILE_ID, "")
        assert profile.admission is ModelAdmission.EXPERIMENTAL
        assert profile.model == ""


class TestProviderProfileResolution:
    def test_default_profile_registered_and_matches_config_default(self) -> None:
        assert DEFAULT_PROVIDER_PROFILE_ID in PROVIDER_PROFILES
        assert XirangConfig().llm_provider_profile_id == DEFAULT_PROVIDER_PROFILE_ID

    def test_registered_profile_ids_match_keys(self) -> None:
        for profile_id, profile in PROVIDER_PROFILES.items():
            assert profile.profile_id == profile_id

    def test_unknown_profile_fails_closed(self) -> None:
        # 未注册 profile 直接失败，不静默回退默认 profile。
        with pytest.raises(UnknownProviderProfile):
            get_provider_profile("does-not-exist")

    def test_resolve_active_profile_pairs_provider_and_model(self) -> None:
        active = resolve_active_profile(provider_profile_id="bailian", model="qwen3.7-flash")
        assert active.provider.profile_id == "bailian"
        assert active.model.admission is ModelAdmission.VERIFIED_BASELINE

    def test_resolve_unknown_profile_raises(self) -> None:
        with pytest.raises(UnknownProviderProfile):
            resolve_active_profile(provider_profile_id="nope", model="qwen3.7-flash")

    def test_resolve_unknown_model_is_experimental(self) -> None:
        active = resolve_active_profile(provider_profile_id="groq", model="unregistered")
        assert active.model.admission is ModelAdmission.EXPERIMENTAL


class TestNoCredentialLeak:
    def test_provider_profile_only_references_auth_env_vars(self) -> None:
        names = {f.name for f in dataclasses.fields(ProviderProfile)}
        assert names.isdisjoint(_SECRET_FIELD_NAMES)
        for profile in PROVIDER_PROFILES.values():
            payload = json.dumps(dataclasses.asdict(profile), ensure_ascii=False)
            assert not _URL_LIKE.search(payload), profile.profile_id
            assert profile.api_key_env == "XIRANG_LLM_API_KEY"
            assert profile.base_url_env == "XIRANG_LLM_BASE_URL"

    def test_profile_does_not_capture_env_values(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XIRANG_LLM_API_KEY", "sk-not-a-real-key")
        monkeypatch.setenv("XIRANG_LLM_BASE_URL", "https://provider.invalid/v1")
        payload = json.dumps(dataclasses.asdict(get_provider_profile("groq")), ensure_ascii=False)
        assert "sk-not-a-real-key" not in payload
        assert "provider.invalid" not in payload

    def test_projection_exposes_admission_without_credentials(self) -> None:
        names = {f.name for f in dataclasses.fields(ProviderProfileProjection)}
        assert names.isdisjoint(_SECRET_FIELD_NAMES | {"api_key_env", "base_url_env"})
        projection = resolve_active_profile(
            provider_profile_id="bailian", model="qwen3.7-flash"
        ).to_projection()
        assert projection.profile_id == "bailian"
        assert projection.model == "qwen3.7-flash"
        assert projection.admission == ModelAdmission.VERIFIED_BASELINE.value
        assert projection.evidence_date == "2026-07-26"
        payload = json.dumps(dataclasses.asdict(projection), ensure_ascii=False)
        assert not _URL_LIKE.search(payload)

    def test_projection_of_unknown_model(self) -> None:
        projection = resolve_active_profile(
            provider_profile_id=DEFAULT_PROVIDER_PROFILE_ID, model=""
        ).to_projection()
        assert projection.admission == ModelAdmission.EXPERIMENTAL.value
        assert projection.model is None
        assert projection.verified_scenarios == ()
        assert projection.evidence_date is None


class TestRetryPolicy:
    def test_policy_has_no_knob_for_non_retryable_categories(self) -> None:
        # “不盲目重试”是结构约束：认证/工具协议/本地 schema 没有可配次数。
        names = {f.name for f in dataclasses.fields(RetryPolicy)}
        assert names == {"rate_limit_max_retries", "server_error_max_retries"}

    def test_rate_limit_and_server_error_are_retryable(self) -> None:
        for profile in PROVIDER_PROFILES.values():
            policy = profile.retry
            assert policy.max_retries_for(LLMErrorCategory.RATE_LIMIT) > 0
            assert policy.max_retries_for(LLMErrorCategory.SERVER_ERROR) > 0

    @pytest.mark.parametrize(
        "category",
        [
            LLMErrorCategory.AUTH,
            LLMErrorCategory.TOOL_PROTOCOL,
            LLMErrorCategory.LOCAL_SCHEMA,
            LLMErrorCategory.UNKNOWN,
        ],
    )
    def test_non_retryable_categories_get_zero_retries(self, category: LLMErrorCategory) -> None:
        for profile in PROVIDER_PROFILES.values():
            assert profile.retry.max_retries_for(category) == 0, profile.profile_id

    def test_error_categories_separate_load_from_model_capability(self) -> None:
        # 429（供应商负载边界）与模型能力/契约错误必须是不同类别。
        assert {c.value for c in LLMErrorCategory} == {
            "rate_limit",
            "server_error",
            "auth",
            "tool_protocol",
            "local_schema",
            "unknown",
        }


class TestControlPlaneSelection:
    def test_env_selects_single_active_profile(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XIRANG_LLM_PROVIDER_PROFILE", "groq")
        assert load_config().llm_provider_profile_id == "groq"

    def test_unknown_env_profile_fails_startup(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XIRANG_LLM_PROVIDER_PROFILE", "nope")
        with pytest.raises(UnknownProviderProfile):
            load_config()

    def test_blank_env_profile_uses_default(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setenv("XIRANG_LLM_PROVIDER_PROFILE", "  ")
        assert load_config().llm_provider_profile_id == DEFAULT_PROVIDER_PROFILE_ID

    def test_capability_defaults_come_from_active_profile(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("XIRANG_LLM_PROVIDER_PROFILE", "bailian")
        for name in (
            "XIRANG_LLM_SEND_STRICT",
            "XIRANG_LLM_SEND_PARALLEL_TOOL_CALLS",
            "XIRANG_LLM_SEND_STORE",
        ):
            monkeypatch.delenv(name, raising=False)
        config = load_config()
        profile = get_provider_profile("bailian")
        assert config.llm_send_strict is profile.send_strict
        assert config.llm_send_parallel_tool_calls is profile.send_parallel_tool_calls
        assert config.llm_send_store is profile.send_store

    def test_env_can_override_profile_capability_default(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("XIRANG_LLM_SEND_STRICT", "false")
        assert load_config().llm_send_strict is False

    def test_credentials_read_through_profile_env_reference(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setenv("XIRANG_LLM_PROVIDER_PROFILE", "openrouter")
        monkeypatch.setenv("XIRANG_LLM_API_KEY", "sk-not-a-real-key")
        monkeypatch.setenv("XIRANG_LLM_BASE_URL", "https://provider.invalid/v1")
        config = load_config()
        assert config.llm_api_key == "sk-not-a-real-key"
        assert config.llm_base_url == "https://provider.invalid/v1"

    def test_registry_is_not_a_router(self) -> None:
        # 首批只做能力描述与准入记录：不提供自动选模、路由或降级入口。
        from xirang.llm import profiles

        exported = {name for name in vars(profiles) if not name.startswith("_")}
        assert exported.isdisjoint(
            {"route", "select_model", "pick_model", "fallback", "failover", "next_profile"}
        )

    def test_model_profile_is_immutable(self) -> None:
        profile = get_model_profile("bailian", "qwen3.7-flash")
        with pytest.raises(dataclasses.FrozenInstanceError):
            profile.admission = ModelAdmission.EXPERIMENTAL  # type: ignore[misc]
        assert isinstance(profile, ModelProfile)
