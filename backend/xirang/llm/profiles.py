"""Provider / Model Profile registry（Phase 2 P-PROVIDER，实施计划 §5）。

**证据**：`campaign/REPORT.md` §7/§7bis 与 `docs/phase2-evidence-matrix.md` §3——
四个模型在同一 Chat Completions 装配下兼容性悬殊（百炼 `qwen3.7-flash` 达
Stage 2 gate，Groq 三模型因工具调用序列化格式失败），而当前配置只有一组全局
布尔能力开关，无法表达“按 provider/model 准入”。

**边界（P-PROVIDER“不做”清单）**：本模块只做端点能力描述与准入记录。
不做自动选模、跨 provider 路由、自动降级，也不引入 LiteLLM；registry 是能力
描述，不是路由器。每个控制面进程只解析一个活动 profile。

**凭据不变量**：`ProviderProfile` 只保存鉴权与端点的**环境变量引用**，
API Key 与 base URL 的值只存在于控制面进程环境，不进入 profile、事件、日志或
任务快照（延续 D5/D8 与 spec-phase2 §1 第 4 条）。

**不做 profile 开关的项**：usage 必须存在是 Token 预算不变量（D5），
不提供 profile 级开关，避免用 provider profile 绕过预算语义。
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum

from xirang.contracts.ports import ProviderProfileProjection


class ModelAdmission(StrEnum):
    """模型准入状态（spec-phase2 §6）。

    `verified_baseline` 只能由固定证据基线授予；未登记模型默认 `experimental`；
    `incompatible` 保留给已证明无法满足工具协议的模型（当前无成员）。
    """

    VERIFIED_BASELINE = "verified_baseline"
    EXPERIMENTAL = "experimental"
    INCOMPATIBLE = "incompatible"


class LLMErrorCategory(StrEnum):
    """LLM 调用错误类别（spec-phase2 §6：429 与模型能力错误必须分离）。

    分离的目的是不把供应商限流当作模型不达标（REPORT §7quater），并让重试策略
    只作用于确实可能因重试而成功的类别。
    """

    RATE_LIMIT = "rate_limit"  # 429：供应商负载边界，可有限重试
    SERVER_ERROR = "server_error"  # 5xx / 连接中断 / 超时：可有限重试
    AUTH = "auth"  # 401/403：凭据或权限问题，重试无用
    TOOL_PROTOCOL = "tool_protocol"  # 400：请求/工具协议被供应商拒绝，重试无用
    LOCAL_SCHEMA = "local_schema"  # 平台本地协议/schema 校验失败，重试无用
    UNKNOWN = "unknown"  # 未识别：不盲目重试


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    """按错误类别划分的有限重试上限。

    只有供应商负载边界（429）与服务端/连接错误有次数字段；认证、工具协议、
    本地 schema 与未识别错误没有对应字段——“不盲目重试”是结构约束，
    不是可配置开关。
    """

    rate_limit_max_retries: int
    server_error_max_retries: int

    def max_retries_for(self, category: LLMErrorCategory) -> int:
        """该错误类别允许的重试次数；不可重试类别恒为 0。"""
        if category is LLMErrorCategory.RATE_LIMIT:
            return self.rate_limit_max_retries
        if category is LLMErrorCategory.SERVER_ERROR:
            return self.server_error_max_retries
        return 0


@dataclass(frozen=True, slots=True)
class ProviderProfile:
    """一个 OpenAI Chat Completions 兼容端点的稳定能力声明。

    `api_key_env` / `base_url_env` 是环境变量名（引用），不是值。
    """

    profile_id: str
    api_key_env: str
    base_url_env: str
    send_strict: bool
    send_parallel_tool_calls: bool
    send_store: bool
    tool_choice: str
    retry: RetryPolicy


@dataclass(frozen=True, slots=True)
class ModelProfile:
    """一个 `(provider_id, model)` 组合的准入记录。

    准入结论必须绑定证据日期与轨迹版本：模型别名可能漂移，任何
    `verified_baseline` 都不表示永久能力（spec-phase2 §6）。
    """

    provider_id: str
    model: str
    admission: ModelAdmission
    verified_scenarios: tuple[str, ...] = ()
    evidence_date: str | None = None
    evidence_harness_version: str | None = None
    evidence_tool_schema_version: str | None = None
    failure_fingerprints: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class ActiveProfile:
    """控制面启动配置解析出的唯一活动 provider + model profile。"""

    provider: ProviderProfile
    model: ModelProfile

    def to_projection(self) -> ProviderProfileProjection:
        """向任务快照/API 公开的准入投影：只含 ID、模型、准入与证据版本。"""
        return ProviderProfileProjection(
            profile_id=self.provider.profile_id,
            model=self.model.model or None,
            admission=self.model.admission.value,
            verified_scenarios=self.model.verified_scenarios,
            evidence_date=self.model.evidence_date,
            evidence_harness_version=self.model.evidence_harness_version,
            evidence_tool_schema_version=self.model.evidence_tool_schema_version,
        )


class UnknownProviderProfile(ValueError):
    """活动 provider profile ID 未注册：启动失败关闭，不静默回退默认 profile。"""


_API_KEY_ENV = "XIRANG_LLM_API_KEY"
_BASE_URL_ENV = "XIRANG_LLM_BASE_URL"

# D5 基线重试上限：429 与 5xx/连接中断各自最多 3 次有界退避重试。
# 四个 profile 当前共用同一基线——REPORT §7quater 只证明 429 必须与模型能力
# 错误分离，没有给出 per-provider 次数差异证据，不预先编造差异。
_BASELINE_RETRY = RetryPolicy(rate_limit_max_retries=3, server_error_max_retries=3)

DEFAULT_PROVIDER_PROFILE_ID = "openai-compat"


def _openai_compatible(profile_id: str) -> ProviderProfile:
    """OpenAI Chat Completions 兼容端点的已观测可接受参数组合。

    REPORT §7 的 L1 探针在 Groq 端点上对 `strict`、`parallel_tool_calls`、
    `tool_choice=auto`、`n=1` 显式返回 accepted；百炼与 OpenRouter 的真实运行也
    在同一组合下完成。未观测到端点差异，因此共用一组能力值；出现差异证据后再
    按 profile 分化。
    """
    return ProviderProfile(
        profile_id=profile_id,
        api_key_env=_API_KEY_ENV,
        base_url_env=_BASE_URL_ENV,
        send_strict=True,
        send_parallel_tool_calls=True,
        send_store=False,
        tool_choice="auto",
        retry=_BASELINE_RETRY,
    )


PROVIDER_PROFILES: Mapping[str, ProviderProfile] = {
    # 供应商中立默认：未显式选择时使用，行为等于 MVP D5 默认值。
    DEFAULT_PROVIDER_PROFILE_ID: _openai_compatible(DEFAULT_PROVIDER_PROFILE_ID),
    "openrouter": _openai_compatible("openrouter"),
    "groq": _openai_compatible("groq"),
    "bailian": _openai_compatible("bailian"),
}

# 固定 campaign 基线日期（`docs/phase2-evidence-matrix.md` §3.1，快照
# 20260726T144558Z / 144849Z / 151551Z / 152303Z / 152907Z）。
_CAMPAIGN_EVIDENCE_DATE = "2026-07-26"
# 该基线的轨迹版本标签（P-GATE0-3）。注意：harness 版本标签自 M6 引入起为
# 1.0.0 且未随 M6 的调用身份改动递增，因此这两个字段只标识证据基线所对应的
# 版本标签，不证明当前 harness 行为与证据时点逐项一致。
_CAMPAIGN_HARNESS_VERSION = "1.0.0"
_CAMPAIGN_TOOL_SCHEMA_VERSION = "1.0.0"

MODEL_PROFILES: Mapping[tuple[str, str], ModelProfile] = {
    ("bailian", "qwen3.7-flash"): ModelProfile(
        provider_id="bailian",
        model="qwen3.7-flash",
        admission=ModelAdmission.VERIFIED_BASELINE,
        verified_scenarios=(
            "code-repair pytest real exit 0: 10/10",
            "protected test files sha256 unchanged",
            "todo authoritative checklist: 5/5",
            "concurrent artifact isolation: 3/3",
        ),
        evidence_date=_CAMPAIGN_EVIDENCE_DATE,
        evidence_harness_version=_CAMPAIGN_HARNESS_VERSION,
        evidence_tool_schema_version=_CAMPAIGN_TOOL_SCHEMA_VERSION,
    ),
    ("groq", "openai/gpt-oss-20b"): ModelProfile(
        provider_id="groq",
        model="openai/gpt-oss-20b",
        admission=ModelAdmission.EXPERIMENTAL,
        evidence_date=_CAMPAIGN_EVIDENCE_DATE,
        evidence_harness_version=_CAMPAIGN_HARNESS_VERSION,
        evidence_tool_schema_version=_CAMPAIGN_TOOL_SCHEMA_VERSION,
        failure_fingerprints=(
            "hallucinated apply_patch heredoc breaks tool JSON arguments (400 tool_use_failed)",
        ),
    ),
    ("groq", "openai/gpt-oss-120b"): ModelProfile(
        provider_id="groq",
        model="openai/gpt-oss-120b",
        admission=ModelAdmission.EXPERIMENTAL,
        evidence_date=_CAMPAIGN_EVIDENCE_DATE,
        evidence_harness_version=_CAMPAIGN_HARNESS_VERSION,
        evidence_tool_schema_version=_CAMPAIGN_TOOL_SCHEMA_VERSION,
        failure_fingerprints=(
            "output_parse_failed",
            "hallucinated tool name commentary",
            "malformed tool name name=finish",
        ),
    ),
    ("groq", "llama-3.3-70b-versatile"): ModelProfile(
        provider_id="groq",
        model="llama-3.3-70b-versatile",
        admission=ModelAdmission.EXPERIMENTAL,
        evidence_date=_CAMPAIGN_EVIDENCE_DATE,
        evidence_harness_version=_CAMPAIGN_HARNESS_VERSION,
        evidence_tool_schema_version=_CAMPAIGN_TOOL_SCHEMA_VERSION,
        failure_fingerprints=("tool call emitted as <function=...> text instead of tool_calls",),
    ),
}


def get_provider_profile(profile_id: str) -> ProviderProfile:
    """按 ID 取 provider profile；未注册即失败关闭。"""
    profile = PROVIDER_PROFILES.get(profile_id)
    if profile is None:
        known = ", ".join(sorted(PROVIDER_PROFILES))
        raise UnknownProviderProfile(f"未注册的 provider profile {profile_id!r}；已注册: {known}")
    return profile


def get_model_profile(provider_id: str, model: str) -> ModelProfile:
    """按 `(provider_id, model)` 取准入记录；未登记模型默认 `experimental`。

    准入只能由证据授予，不由缺省推断；同名模型换 provider 不继承准入。
    """
    registered = MODEL_PROFILES.get((provider_id, model))
    if registered is not None:
        return registered
    return ModelProfile(provider_id=provider_id, model=model, admission=ModelAdmission.EXPERIMENTAL)


def resolve_active_profile(*, provider_profile_id: str, model: str) -> ActiveProfile:
    """解析控制面唯一活动 profile（P-PROVIDER 首批装配）。

    未注册 profile ID 抛 `UnknownProviderProfile`；未登记模型降级 `experimental`。
    本函数是纯查表，不做路由、不做降级选择。
    """
    provider = get_provider_profile(provider_profile_id)
    return ActiveProfile(provider=provider, model=get_model_profile(provider.profile_id, model))
