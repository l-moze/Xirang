# Xirang 第二轮开发计划（Phase 2.1）

> **状态：Active Execution Plan（2026-07-30）。**
>
> **目标**：在不回退 MVP 的前提下，先交付可审计 Trace、模型与 LLM transport 准入、受限 verifier、公开 Git 工作区来源、Agent Capability Core、任务执行会话与真实任务工作台，再决定是否进入 Browser/Desktop 生产化。
>
> **实施方式**：每个里程碑按“失败测试 → 最小实现 → 定向验证 → 全量回归 → 基线对比”推进。不得把通过 PoC、写入设计或 UI 可见误报为代码 available。

## 1. 权威输入与范围

- 产品契约：`docs/spec-phase2.md`
- 后端技术契约：`docs/design-phase2.md`
- UI 技术契约：`docs/ui-design-phase2.md`
- 已实现回归基线：`spec.md`、`docs/design.md`
- 证据：本地原始 `campaign/REPORT.md`、受版本控制的 `docs/phase2-evidence-matrix.md`；CI/新 clone 只依赖后者与 M6 脱敏 fixture

### 1.1 第二轮首批（Build now）

1. **M6 Gate 0 Trace**：`tool_call_id`、finish Observation、轨迹版本和可复现 fixture。
2. **M7 Provider/Model Profile**：按 provider/model 表达端点能力和基线准入。
3. **M7.1 工具协议与 ACI A/B（治本主线）**：同模型单变量 A/B 修正 prompt 表述、工具命名/schema、provider 侧格式；只把经证明正向且不回退 verified baseline 的因子写成默认。直接作用于真实成功率，排序先于 M7.5 兜底。
4. **M7R Responses Transport**：在 Provider Profile 下显式选择并冻结 Chat Completions / Responses；Responses 采用无状态 typed Items 重放，不做运行中 fallback。
5. **M7.5 供应商侧工具协议纠偏（M7.1 的兜底）**：把供应商 400 工具协议拒绝从“直接终止”改为有界结构化纠偏；只处理 M7.1 无法覆盖的残余拒绝，不重做错误分类，不放宽本地校验。
6. **M8 受限 verifier**：稳定候选快照、隔离验证、一次受限纠偏、失败关闭。
7. **M9 Git Workspace Source**：公开匿名 HTTPS clone、专用 fetch 沙箱、受控出口与工作区物化。
8. **M11 Agent Capability Core**：根项目指令、轻量 working plan、规范化 Model View、有界可恢复输出、action 边界 steering 和确定性 stuck detection；复用现有 cancel 与 M8 verifier，不引入工作流引擎。
9. **M10 Task Execution Session**：把任务、sandbox、Agent Loop、verifier、事件、结果与清理收敛为一个可查询的执行会话；保留简单 FIFO/并发，不引入复杂分布式调度。
10. **U0 UI 基座 PoC**：Agent Canvas 提取式复用和许可证/来源清单。
11. **U1 MVP 任务工作台**：REST/SSE Adapter、Normalized Store、三种工作区来源、任务创建/取消/时间线/产物。

### 1.2 首批完成后（Gated follow-up）

- **U2**：消费 M6-M11（含 M7R），显示按 ID 因果关系、执行会话、模型/transport 准入、working plan、steering、Git 来源诊断和三层完成状态。
- **Browser-1 / Desktop-1**：仅在单独安全评审后启动；不与 M6-M11 或 U0-U1 混在一个变更中。

### 1.3 本轮不做

多控制面 leader election、跨区域/跨云调度、自动扩缩容、复杂优先级/公平性/抢占、通用 checkpoint/暂停续跑、计划审批、抢占式或后台 steering、LLM 摘要/代码 RAG/长期记忆、HITL、多 Agent、Responses 服务端状态链/Conversations API/background mode/typed streaming/供应商原生托管工具、运行中 transport fallback、LiteLLM、自动模型路由、跨域认证、多租户、交互式 shell，以及私有 Git/SSH/凭据代理/远端写回。

## 2. 依赖与并行关系

```text
M6 Trace ──> M7 Profiles ──┬─> M7.1 ACI A/B（治本主线）─> M7R Responses ─> M7.5 Protocol Correction（兜底）─> M11 Agent Core ─┐
                           └─> M8 Verifier ─────> M9 Git Source ──────────────────────────────────────────────────────────┼─> M10 Session ─> U2

M9 Git Source ───────────────────────────> U1 MVP Workbench
U0 UI PoC ──────────────────────────────> U1 ──> U2

Browser-1/Desktop-1：等待首批完成 + 独立安全 gate
```

- M6 与 U0 可并行。
- M7 可在 M6 的 `RunMetadata` 结构冻结后开始。
- **M7.1 在 M7 后启动，是 Phase 2A 的治本主线**：它需要 M6 版本化 trace 做单变量归因、M7 profile 做逐模型分组，通过同模型 A/B 修正 prompt/命名/schema/provider 格式这一最直接影响成功率的因子。M7.1 排序先于 M7.5：先尽力用治本手段降低供应商 400 拒绝率，再由 M7.5 对残余拒绝做兜底纠偏。M7.1 只改动 bash-only 内部的 prompt/命名/schema/格式因子；文件编辑工具改变默认 preset 属 M11 gated 实验，不在 M7.1。
- M7R 在 M7.1 后落地：先冻结 transport、内部归一化结果和无状态 replay 契约，再继续修改 Adapter/Agent Loop；它可与 M8 并行，但不能与 M7.5 同时改写同一 LLM 错误路径。
- M7.5 在 M7R 后落地，作为 M7.1 的兜底：它直接复用 M7 的工具协议错误判别、M7R 的统一 Adapter 错误边界与 Gate 0 的“无 tool call 纠偏事件”槽位。M7.5 的 after 数字必须与 M7.1 的 after 数字分列，其收益随 M7.1 效果递减是预期结果。
- M8 在 M7 后启动：verifier 复用 M6 的调用 ID、版本化 trace 和任务预算，可与 M7.1/M7R/M7.5/M11 的设计和测试准备并行。
- M9 在 M8 之后接入：source preparation 必须在首个 LLM 调用前完成，并复用现有 sandbox/cleanup 不变量。
- M11 的代码合入在 M7.5 后启动，可与 M8/M9 并行：复用 M6 调用 ID、M7 profile、M7R transport-neutral Model View 边界和现有上下文/取消不变量；与 M8 的交叉 gate 在两者都完成后运行。M11 的文件工具 gated A/B 可复用 M7.1 的 A/B 方法与版本化归因。
- M10 在 M8/M9/M11 契约稳定后启动：统一任务阶段、计划、steering、事件、结果和清理投影，不改变现有 FIFO/并发语义。
- M9-0 出口 gate 可与 M6/U0 并行；未通过前不得实现任何宿主 clone 或临时放网替代路径。
- U1 不等待 M6-M11，但任务创建必须等待 M9 API 契约稳定；U2 再消费 Trace/Profile/Transport/Execution Session/Verifier/Agent Core 增量字段。

## 3. 通用开发门禁

每个里程碑都必须满足：

1. 新行为先有失败测试，契约枚举/序列化测试同步更新。
2. Phase 2 API 字段保持向后兼容；旧客户端忽略新增字段仍可工作。
3. 日志、事件、snapshot、fixture 不出现 API Key、Cookie、Desktop token 或完整敏感文件内容。
4. Fake 测试不替代 Docker 隔离测试；Docker 测试不替代真实 LLM 基线对比。
5. 使用统一回归入口：

```powershell
uv run python scripts/verify.py
uv run python scripts/verify.py --docker
```

6. 真实 LLM 只通过当前 `.env` 注入，不写入测试产物：

```powershell
uv run --env-file .env pytest tests/e2e -q
```

## 4. M6 - Gate 0 Trace

### 4.1 契约

**修改**

- `backend/xirang/contracts/events.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/agent/loop.py`
- `backend/xirang/tools/dispatcher.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/agent/prompt.py`
- `backend/xirang/tools/schemas.py`

**测试**

- `tests/unit/test_contracts.py`
- `tests/unit/test_agent_loop.py`
- `tests/unit/test_task_store.py`
- `tests/unit/test_routes.py`
- `tests/integration/test_sse.py`

**创建**

- `tests/fixtures/traces/README.md`
- `tests/fixtures/traces/schema-v1/`（脱敏、版本化的最小轨迹：bash、invalid、finish、no-tool-call）

实现规则：

- `AgentActionPayload.tool_call_id: str | None` 和 `provider_tool_call_id: str | None` 为增量字段。
- 平台 `tool_call_id` 在任务内唯一，用于事件配对；provider ID 原样保留，只用于 LLM tool-result 协议。
- `bash`、无效 tool call 和 `finish` 均获得平台 ID；provider ID 缺失/空值或同一响应内重复时，记录 Action/错误 Observation 后按 `provider_protocol_error` 失败，不执行工具、不伪造回填 ID、不再调用 LLM。跨轮重复允许原样保留，事件仍由平台 ID 区分。
- `NoToolCall` 的两个 ID 均为 `null`，不生成伪 Observation。
- 每个非空 ID 恰有一个同 ID `tool.observation`；未配置 verifier 的 `finish` 生成 `finish_accepted` Observation。
- `TaskSnapshot` 增加 `run_metadata`：`harness_version`、`system_prompt_version`、`tool_schema_version`、`provider_profile_id`、`model`。不包含 base URL、Header 或凭据。
- 旧 snapshot/event fixture 缺少新增字段时仍可读取；新 fixture 必须带版本。
- `campaign/` 是当前工作区的本地原始证据且被 `.gitignore` 排除；提交到 `tests/fixtures/traces/` 的 fixture 必须脱敏、自包含，不得让 CI 或新 clone 依赖本地 campaign 目录。

### 4.2 测试顺序

1. 在 `test_contracts.py` 写新增字段与旧 payload 兼容测试。
2. 在 `test_agent_loop.py` 覆盖 bash、invalid、finish、no-tool-call 四条轨迹。
3. 覆盖供应商 ID 缺失、跨轮重复和畸形值：平台 ID 仍唯一，provider ID 只用于协议回填。
4. 写失败断言：重复 Observation、缺 Observation 或错平台 ID 不能通过轨迹校验。
5. 更新 SSE/route 序列化测试，确认新增字段不改变已有七事件顺序语义。
6. 运行：

```powershell
uv run pytest tests/unit/test_contracts.py tests/unit/test_agent_loop.py tests/unit/test_routes.py -q
uv run pytest tests/integration/test_sse.py -q
```

### 4.3 Exit gate

- 接受的 tool call 按 ID 配对率 100%。
- `finish` 不再成为无 Observation 的例外。
- campaign 轨迹检查不再用相邻 `event_id` 推断因果。
- MVP 全量回归通过。

## 5. M7 - Provider/Model Profile

### 5.1 文件

**创建**

- `backend/xirang/llm/profiles.py`
- `tests/unit/test_llm_profiles.py`

**修改**

- `backend/xirang/config.py`
- `backend/xirang/llm/adapter.py`
- `backend/xirang/api/app.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/api/routes.py`
- `.env.example`
- `tests/unit/test_llm_adapter.py`
- `tests/unit/test_routes.py`

### 5.2 最小设计

- `ProviderProfile` 只描述端点能力、`supported_transports/default_transport`、Responses 字段子集和按错误类别的重试策略；鉴权字段是环境变量引用，不保存密钥。
- `ModelProfile` 包含 `provider_id`、模型名、`admission`、已验证场景、证据日期、harness/tool schema 版本和失败指纹。
- `qwen3.7-flash` 只在“百炼 + 固定 campaign 基线”下标 `verified_baseline`；未知模型默认 `experimental`。
- 首批仍由控制面启动配置选择一个活动 provider/model profile；`POST /tasks` 不增加逐任务选模/transport 字段，registry 不承担路由。M7 先冻结字段，M7R 再实现 Responses adapter。
- 429/5xx 可按 provider 策略重试；400 tool protocol、401 和本地 schema 错误不得盲目重试。
- **退避与并发反放大**（对现有 `retry.py` 的增量，不改分类）：供应商返回 `Retry-After` 时优先遵守服务器指令；指数退避叠加随机抖动（jitter），避免并发任务重试对齐形成 thundering herd；退避等待继续计入全局墙钟预算，取消优先。不引入无限重试。
- **上下文溢出分类分离**：当前 `retry.py:category_of` 把所有 `BadRequestError` 归入 `TOOL_PROTOCOL`，会把 `context_length_exceeded` / prompt-too-long 误判为工具协议错误直接 `llm_error` 终止。M7 新增独立识别：从供应商错误体（code/message）判定上下文溢出 → 归入新的 `CONTEXT_OVERFLOW` 类别（不重试、不进工具协议纠偏），供 M11 冷凝在 Agent Loop 层接管重试。**M11 落地前的降级行为**：`CONTEXT_OVERFLOW` 直接按既有 `limit_exceeded` 收口（无冷凝则无法重试），不得回退成 `TOOL_PROTOCOL` 或 `llm_error`；M11 落地后再由冷凝接管一次重试。判别不到明确标识时 fail-closed 按既有 `llm_error` 收口，不猜测。
- 任务 snapshot/API 公开 profile ID、model、admission 和证据版本，不公开 key/base URL。
- 不实现自动选模、自动降级或跨 provider 路由。

### 5.3 验证

```powershell
uv run pytest tests/unit/test_llm_profiles.py tests/unit/test_llm_adapter.py tests/unit/test_routes.py -q
uv run mypy backend
```

真实基线：

- 百炼 verified 场景保持 Stage 2 门槛。
- Groq 三模型仍显示 experimental；429 与工具协议失败分开统计。
- Profile 改动不得改变凭据扫描结果。
- `retry.py` 单测新增：`Retry-After` 优先于指数退避；退避含 jitter；`context_length_exceeded` 类 400 归入 `CONTEXT_OVERFLOW` 而非 `TOOL_PROTOCOL`，且不重试、不进工具协议纠偏路径。

## 5A. M7.1 - 工具协议与 ACI A/B（治本主线）

对应 `docs/spec-phase2.md` §6「工具协议兼容性」与 `docs/design-phase2.md` P-RUNTIME-1。M7.1 是 Phase 2A 直接作用于真实成功率的**治本主线**：用同模型单变量 A/B 定位并修正工具调用兼容性根因，排序先于 M7.5 兜底。

**触发证据**：`docs/phase2-evidence-matrix.md` §3.1/§3.2——四模型失败指纹互不相同（`apply_patch` 幻觉、畸形工具名 `name=finish`、`<function=>` 文本格式）；2026-07-30 五模型复测 25 次中 13 次失败、13/13 为供应商 400 工具协议拒绝。SWE-agent ACI（E-HARNESS-001）证明工具接口显著影响成功率；REPORT §7quater 指出 prompt 1.0→1.1 的收益未用 A/B 单独证明。

### 5A.1 文件

**可能创建**

- `backend/xirang/agent/aci_experiments.py`（A/B 因子注册与冻结，可并入 `prompt.py`/`profiles.py`，不新建通用框架）
- `tests/unit/test_aci_ab.py`
- `tests/e2e/test_aci_ab.py`

**修改**

- `backend/xirang/agent/prompt.py`
- `backend/xirang/tools/schemas.py`
- `backend/xirang/llm/profiles.py`
- `backend/xirang/config.py`
- `tests/unit/test_agent_loop.py`
- `tests/unit/test_llm_profiles.py`

### 5A.2 最小设计

- A/B 因子严格限于**不改变平台安全、预算、终态、工具授权语义**的三类：system prompt 表述（工具用法、禁伪工具标记）、工具命名与 schema、provider 侧请求格式（strict/tool_choice/parallel_tool_calls 组合）。
- 每个因子取值绑定 M6 版本化 trace（`system_prompt_version`、`tool_schema_version`）与 M7 `ModelProfile`，可复用 M11 的 `tool_preset_id + tool_schema_version` 冻结机制记录维度；但 M7.1 首批只在 **bash-only 内部**做 prompt/命名/schema/格式 A/B。
- **文件编辑工具（`read_file/edit_file`/受限 patch）改变默认 preset 不在 M7.1**，属 M11 的 gated 实验（§6.7）；M7.1 与其共用 A/B 方法和版本化归因，但不在 M7.1 默认路径引入编辑工具。
- **Prompt Cache 受控变量（design P1 第 6 条）**：A/B 因子必须落在 system prompt 动态后缀或集中的工具 schema 块；稳定前缀（身份、平台安全规则、工具授权语义）和工具排序在整个 A/B 期间冻结。token 度量区分 `cache_creation` 与 `cache_read`（或供应商等价字段），不能只报总 token——否则不同因子的成本不可比，污染归因。
- 同模型、同负载、单变量：一次实验只改一个因子；结果按 provider/model/prompt/schema 版本归因。
- 只有经 A/B 证明正向、且不回退 `qwen3.7-flash` verified baseline 正确率的因子才写成默认；无数据前不私改核心提示、不放宽平台本地校验。

### 5A.3 测试顺序

1. `test_llm_profiles.py`：因子取值随 profile/版本冻结，未选择时使用当前默认（prompt 1.1、现有 schema）。
2. `test_agent_loop.py`：同一 scripted tool loop 在不同因子取值下产生可归因的版本化 trace，不改变平台 Action/Observation 语义。
3. `test_aci_ab.py`（unit）：因子注册、单变量约束（一次只变一个）、版本绑定断言。
4. 运行：

```powershell
uv run pytest tests/unit/test_aci_ab.py tests/unit/test_agent_loop.py tests/unit/test_llm_profiles.py -q
uv run mypy backend
```

5. 真实模型 gate：固定任务集（复用 M8 强化 verifier），至少覆盖 `qwen3.7-flash`（verified baseline）与 Groq `gpt-oss-20b`/`gpt-oss-120b`/`llama-3.3-70b`。对每个改动因子给出 before/after 客观 verifier 正确率、供应商 400 协议拒绝率、tokens 与墙钟 P50/P95，按错误类别分开统计。

```powershell
uv run --env-file .env pytest tests/e2e/test_aci_ab.py -q
```

### 5A.4 Exit gate

- 每个 A/B 因子都有同模型、单变量、版本化归因的 before/after 数字；prompt 1.1 的收益被单独证明或证伪（关闭 §7 缺口“prompt 1.1 收益未单独证明”“prompt 因果未拆分”）。
- 写入默认的因子不回退 `qwen3.7-flash` verified baseline 正确率；供应商 400 协议拒绝率按模型记录，作为 M7.5 兜底收益的分母基线。
- 收益为零或负的因子如实记录并不写入默认，不因结果不佳而放宽平台校验或私改核心提示。
- M7.1 与 M7.5 的 after 数字分列：M7.1 报告“根因修正后 400 拒绝率”，M7.5 报告“残余拒绝的兜底纠偏成功率”，不互相掩盖。

## 5C. M7R - Responses Transport

对应 `docs/spec-phase2.md` §6「双 transport 准入」与 `docs/design-phase2.md` P-LLM-TRANSPORT。M7R 只增加协议适配和准入，不改变任务状态机、工具权限或调度算法。

### 5C.1 文件

**修改**

- `backend/xirang/config.py`
- `backend/xirang/contracts/events.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/llm/profiles.py`
- `backend/xirang/llm/adapter.py`
- `backend/xirang/agent/context.py`
- `backend/xirang/agent/loop.py`
- `backend/xirang/api/app.py`
- `backend/xirang/api/routes.py`
- `.env.example`
- `tests/unit/test_contracts.py`
- `tests/unit/test_llm_profiles.py`
- `tests/unit/test_llm_adapter.py`
- `tests/unit/test_agent_loop.py`
- `tests/unit/test_routes.py`
- `tests/unit/test_trace_fixtures.py`
- `tests/e2e/conftest.py`
- `tests/e2e/test_real_llm.py`

### 5C.2 最小设计

- 新增 `LLMTransport(chat_completions, responses)`；`XIRANG_LLM_TRANSPORT` 可显式选择，未设置时使用 Provider Profile 默认值。活动 transport 不在 profile 支持集合时，composition root 启动失败关闭。
- 首批内置 profile 默认保持 `chat_completions`，避免未实现能力改变现有部署；通用 `openai-compat` 只允许 Chat。OpenAI、Groq、百炼、OpenRouter 的 Responses 能力分别登记，不能由 base URL 推断。
- LLM 端口改为 transport-neutral request/result：Agent Loop 只读取规范化文本、tool calls 和 usage；Chat/Responses serializer 分别装配协议。需要跨轮回放的 Responses Items 作为事务附件与 EventLog/Model View 高水位绑定，不建立第二套历史。
- Responses 首版固定 `manual_items`：完整 typed Items 重放，不使用 `previous_response_id`、Conversations 或 `store: true`。OpenAI/百炼按 profile 发送 `store: false`；Groq/OpenRouter 省略不需要或不支持的状态字段。
- Responses `function_call.call_id` 只作为 `provider_tool_call_id`；平台继续用 `tc_N` 配对事件，工具结果 serializer 使用供应商 ID生成 `function_call_output.call_id`。
- `input_tokens/output_tokens` 归一化到既有 usage；缺失 usage、缺失/畸形/同响应重复 call ID、未知必要 Item 或无法闭合 replay 事务时按 `provider_protocol_error` 失败关闭。
- provider retry 必须复用完全相同的 Model View Snapshot、transport 和请求体。任何 Responses 400/404/超时不得触发当前 Run 的 Chat fallback。
- `RunMetadata`、Provider projection、snapshot 和 trace 增加可选 `llm_transport`、`transport_schema_version`；不记录 base URL、凭据或完整请求体。
- 首版非流式；Responses typed streaming、background、服务端状态链、encrypted reasoning 专用参数、供应商原生托管工具和自动 capability discovery 不实现。

### 5C.3 测试顺序

1. `test_llm_profiles.py`：支持集合、默认 transport、通用 compat 只允许 Chat；不支持的显式 transport 启动失败，不回退。
2. `test_llm_adapter.py`：Chat 与 Responses request serializer 独立；Responses typed output、usage、文本与 tool call 归一化；OpenAI/百炼/Groq/OpenRouter 字段子集逐项断言。
3. `test_agent_loop.py`：同一 scripted `bash -> observation -> finish` 在两种 transport 下产生等价平台 Action/Observation；Responses 工具结果按供应商 `call_id` 回填而事件仍按 `tc_N` 配对。
4. `test_contracts.py` / `test_routes.py` / trace fixture：新增 metadata 字段向后兼容，旧 fixture 可读，新 fixture 记录 transport/schema 版本。
5. 失败注入：缺失/空/非字符串/同响应重复 `call_id`、缺失 usage、未知 Item、404/400、429/5xx retry；断言没有任何 Chat fallback 或重复逻辑调用。
6. 运行：

```powershell
uv run pytest tests/unit/test_llm_profiles.py tests/unit/test_llm_adapter.py tests/unit/test_agent_loop.py tests/unit/test_contracts.py tests/unit/test_routes.py tests/unit/test_trace_fixtures.py -q
uv run python scripts/verify.py --docker
```

7. 真实端点 gate：任何标记 `responses` 可用的内置 profile 都必须用显式凭据运行同一最小工具循环和至少一个多步任务；记录正确率、协议错误、tokens、墙钟与费用。没有对应凭据或未通过的 profile 保持未准入，不因官方文档存在而标记 verified。

### 5C.4 Exit gate

- Chat 与 Responses 对相同 scripted tool loop 产生等价的平台事件、终态和预算行为。
- Responses `function_call` / `function_call_output` 使用供应商 `call_id` 闭合；平台 ID 仍保持任务内唯一和一一配对。
- 同一次逻辑调用的 retry 输入、transport 和 Model View Snapshot 不变；Responses 失败绝不触发 Chat fallback。
- Groq 不发送其官方列为不支持的字段；OpenRouter 不发送 `store: true` 或非空 `previous_response_id`；百炼/OpenAI 只发送 profile 已验证字段；未知 compat 默认仍走 Chat。
- RunMetadata、snapshot、trace 和真实端点报告能按 provider/model/transport/schema 版本归因，且无凭据进入事件或 fixture。
- 每个声明支持 Responses 的内置 profile 都有独立真实端点证据；Chat 的 verified baseline 不自动继承给 Responses。

## 5D. M7.5 - 供应商侧工具协议纠偏（M7.1 的兜底）

对应 `docs/spec-phase2.md` §6「工具错误结构化反馈」与 `design-phase2.md` P-RUNTIME-3。该语义在产品规格里一直是 Build now（§3 Phase 2A 行），但设计文档误标实验轨且计划缺里程碑，本节补齐。**M7.5 是 M7.1 治本主线的兜底**：只处理 M7.1 的 prompt/命名/schema/格式 A/B 无法覆盖的残余供应商 400 拒绝，收益随 M7.1 效果递减是预期结果；其 after 数字必须与 M7.1 分列，不互相掩盖。

**触发证据（2026-07-30 五模型复测，M7 profile 下）**：多步 pytest 修复任务 × 5 次重复，25 次中失败 13 次，**13/13 全为供应商侧 400 工具协议拒绝**，平台纠偏机会 0 次。before 基线：`qwen3.7-flash` 5/5、`ling-3.0-flash:free` 5/5、`gpt-oss-20b` 2/5、`gpt-oss-120b` 0/5、`llama-3.3-70b-versatile` 0/5。

### 5D.1 文件

**修改**

- `backend/xirang/contracts/exceptions.py`
- `backend/xirang/llm/retry.py`
- `backend/xirang/llm/adapter.py`
- `backend/xirang/agent/loop.py`
- `backend/xirang/config.py`
- `tests/unit/test_contracts.py`
- `tests/unit/test_llm_adapter.py`
- `tests/unit/test_agent_loop.py`

### 5D.2 最小设计

- 新增 `ToolProtocolRejection(LLMError)`，携带截断后的供应商错误码、原因与被拒生成片段。它**继承 `LLMError`**，`termination_reason` 仍是 `llm_error`：不新增公开状态或终止原因，旧的 `except LLMError` 路径行为不变。
- 判别器只认可明确的工具协议错误标识（如 `code=tool_use_failed`）。标识缺失、认证/权限、429 与未识别错误一律沿用 M7 的 `LLMErrorCategory` 与既有收口，不猜测、不重试。
- Agent Loop 把拒绝详情作为**有界 user 角色纠偏消息**注入下一轮，复用 Gate 0「无 tool call 纠偏事件」槽位：`agent.action` 两个 ID 均为 `null`，不生成 Observation，不伪造 assistant 消息。
- 独立上限 `tool_protocol_max_corrections`（默认 2）。被拒请求无 usage、`iterations` 不递增，故迭代/token 预算无法约束该循环；墙钟预算与取消优先继续生效，上限耗尽退回既有 `llm_error`。
- 不放宽平台本地校验，不改错误分类，不引入新工具或新编辑接口（后者属 M11 的文件工具 gated A/B）。**M7.5 处理的是 M7.1 已尽力后的残余拒绝**：其 before 分母应取 M7.1 落地后的 400 拒绝率，不是 M7.1 之前的原始数字。

### 5D.3 测试顺序

1. `test_contracts.py`：`ToolProtocolRejection` 仍映射 `llm_error`，是 `LLMError` 子类。
2. `test_llm_adapter.py`：带 `tool_use_failed` 的 400 提取出结构化字段；无判别器的 400 仍是普通 `LLMError`；两者都不重试。
3. `test_agent_loop.py`：拒绝 → 纠偏 → 下一轮成功；连续拒绝耗尽上限 → `failed/llm_error`；纠偏事件两个 ID 为 `null` 且不产生 Observation；纠偏消息含截断后的拒绝原因；墙钟预算耗尽时取消优先。
4. 运行：

```powershell
uv run pytest tests/unit/test_contracts.py tests/unit/test_llm_adapter.py tests/unit/test_agent_loop.py -q
uv run python scripts/verify.py --docker
```

### 5D.4 Exit gate

- 供应商侧工具协议拒绝不再直接终止任务；上限耗尽后终止原因与 before 完全一致。
- 纠偏轮次可观察、有界，且不含完整 `failed_generation` 或凭据。
- 用同一五模型 × 5 次重复给出 after 数字，并按错误类别分开统计。**收益为零也必须如实记录**，不得因结果不佳而放宽平台校验或改核心提示（后者是 M7.1 的治本 A/B 对象）。
- M7.5 的 after 数字与 M7.1 分列：以 M7.1 落地后的 400 拒绝率为分母，只统计“残余拒绝的兜底纠偏成功率”，不与 M7.1 的治本收益混算。

## 6. M11 - Agent Capability Core

M11 的目标是提升单 Agent 在长任务中的方向保持、上下文完整性、错误恢复和用户可控性。它只扩展现有 `AgentRunner + ContextBuilder + ToolDispatcher`，不新增 Agent OS、通用工作流 DAG、多 Agent 编排或第二套历史存储。

### 6.1 文件边界与分片顺序

**可能创建**

- `backend/xirang/agent/model_view.py`
- `backend/xirang/tools/presets.py`
- `backend/xirang/store/output_store.py`
- `tests/unit/test_model_view.py`
- `tests/unit/test_project_instructions.py`
- `tests/unit/test_working_plan.py`
- `tests/unit/test_steering.py`
- `tests/unit/test_tool_output_store.py`
- `tests/unit/test_stuck_detection.py`
- `tests/e2e/test_agent_capability_core.py`

**修改**

- `backend/xirang/agent/context.py`
- `backend/xirang/agent/loop.py`
- `backend/xirang/agent/budget.py`
- `backend/xirang/agent/state.py`
- `backend/xirang/agent/prompt.py`
- `backend/xirang/tools/schemas.py`
- `backend/xirang/tools/dispatcher.py`
- `backend/xirang/contracts/events.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/store/memory_store.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/llm/profiles.py`
- `backend/xirang/config.py`
- `tests/unit/test_context.py`
- `tests/unit/test_agent_loop.py`
- `tests/unit/test_dead_loop.py`
- `tests/unit/test_tool_dispatch.py`
- `tests/unit/test_tool_schemas.py`
- `tests/unit/test_routes.py`
- `tests/integration/test_sse.py`
- `tests/integration/test_agent_docker.py`

实现按以下独立分片合入，每片必须先通过定向测试：

1. 项目指令与 `ModelViewSnapshot`。
2. 完整性验证、确定性冷凝和有界输出。
3. `update_plan` 与计划投影。
4. action 边界 steering 和 finish/cancel 竞态。
5. stuck detection 与静态 `ToolPreset`。
6. 文件工具 gated A/B；未通过真实模型 gate 不改变默认 preset。

### 6.2 项目指令、版本与 Model View 快照

- 工作区物化后、首个 LLM 调用前只读取根目录一个项目指令文件：优先 `AGENTS.md`，缺失时回退 `CLAUDE.md`。这是 Xirang 为兼容 Codex/Claude 生态定义的固定顺序，不宣称任一上游原生读取另一方文件。记录相对来源、SHA-256、原始字节数和截断状态，不记录宿主绝对路径。
- 项目指令按不可信 workspace 输入处理，只能影响 Agent 工作方式；system prompt 中的平台安全、工具授权、预算、网络和终态规则保持更高优先级。symlink、越界、超限和读取失败必须确定性处理并进入受限诊断。
- 每次 LLM 调用前生成不可变 `ModelViewSnapshot`。至少记录 `event_high_watermark`、项目指令 digest、working plan revision、已应用 steering ID、`tool_preset_id`、`tool_schema_version`、view digest、估算 token 和完整/冷凝/移除事务计数。
- EventLog / Action / Observation 仍是唯一权威历史；Model View 只从高水位以内的历史派生，不单独维护可漂移的消息账本。同一次 provider 有限重试必须复用同一快照；在途请求期间到达的 steering 只进入下一次快照。
- `RunMetadata`、Task snapshot 和 trace 以向后兼容可选字段记录 model-view/preset 版本。M7 `ModelProfile` 的准入证据同时绑定已验证 `tool_preset_id`，未知组合默认 experimental。
- **Prompt Cache 稳定性（design P1 第 6 条）**：Model View 的稳定前缀（system prompt 身份/安全规则/工具授权、冻结的工具定义与排序）在会话/任务内保持字节级稳定，动态后缀（任务、项目指令、预算、working plan、steering、事务）追加在后；provider 有限重试复用同一快照即天然保持缓存键稳定。冷凝删除旧事务会失效其后缓存前缀（Provider 无 `cache_edits`），这是可接受代价但应尽量少触发、每次到位。

### 6.3 完整性验证、冷凝与输出恢复

- `ModelViewValidator` 在每次 LLM 调用前验证：每个非空平台 Action ID 恰有一个 Observation、Observation 唯一、tool result 不孤立、同一响应/事务没有被拆开。失败时不得继续调用 LLM，记录结构化内部错误并按既有终止原因失败关闭。
- 与 M10 的恢复交叉 gate：发现已持久化 Action 无 Observation 时，不恢复旧 LLM 或 shell 进程；先写入有界 synthetic interrupted/cancelled Observation 闭合因果链，再如实失败。snapshot 的事件高水位不得领先 EventLog。
- 上下文超目标时先把较旧、可重现工具结果替换为 typed stub，保留工具名、平台/provider ID、状态、exit code、stdout/stderr 原始字节数、digest、截断标记和可选 `output_ref`；仍超限才整组移除最旧事务。system/task/project instructions、预算、当前计划、已应用 steering 和最新完整事务不得拆分。
- **主动 + 被动两种触发**：正常按每轮估算 token 超目标主动冷凝；此外接收 M7 分类出的 `CONTEXT_OVERFLOW`（供应商 `context_length_exceeded` 类 400）作为被动触发，冷凝后以相同不可变输入重试一次，第二层仍超限则按 `limit_exceeded` 收口，不反复重试、不误判为模型能力失败。Provider 无 Anthropic 私有 `cache_edits`，冷凝任何旧事务都会失效其后缓存前缀，故第二层整组移除尽量一次到位。
- stdout/stderr 分别使用独立 head+tail 额度，公开原始字节数、遗漏字节数、digest 和截断状态；不得继续由 stdout 抢占全部投影额度。
- 在 sandbox hard limit 内但超过事件/Model View 上限的原始输出，可写入 task-scoped opaque `output_ref`。读取只允许当前 Task/Execution Session，采用固定 offset/limit、累计读取预算和终态留存期；引用不可包含宿主路径，随 M10 Session 清理。达到 sandbox hard limit 仍按既有 `output_limit_exceeded` 收口。
- 第二轮不调用 LLM 生成摘要，不做 repo map、向量检索、跨会话记忆或任意 checkpoint/rewind。

### 6.4 轻量 Working Plan

- 新增受控 `update_plan` 工具，步骤只有 `text` 与 `pending / in_progress / completed`；步骤数、单步文本和总文本有上限，最多一个 `in_progress`。
- 每次更新生成正常 Action/Observation 因果对和计划事件，revision 单调递增；非法状态、重复 `in_progress` 或超限输入以同 ID 错误 Observation 拒绝，不部分写入。
- 当前计划进入下一次 Model View、M10 恢复扫描和 U2 投影，但不改变公开 `TaskStatus`、不阻塞执行、不要求用户批准，也不能替代 verifier outcome。
- 不增加 DAG、依赖图、优先级、子任务、Agent handoff 或 `awaiting_plan_review`。

### 6.5 Action-boundary Steering 与终态竞态

- `POST /tasks/{id}/steer` 使用独立幂等键接收有界文本；任务只在当前工具完成、下一次 LLM 调用前应用。SSE 对每条 steering 发出 `received`，并最终收口为 `applied` 或 `rejected`。
- Steering 只在内部 phase 为 `running` 且尚未进入 finalizing 时接受；queued/preparing 以 `not_running` 拒绝，cancelling/finalizing/terminal 按当前状态拒绝。它不抢占运行中的命令、不改变工具权限、不创建后台任务，其文本计入原任务 token/墙钟预算。
- Steering 接受与 `begin_finalize` 必须在同一状态锁内原子裁决：若 steering 已 accepted 而在途 LLM 返回 `finish`，该 finish 以同 ID `finish_deferred_due_to_steering` Observation 闭合且不冻结候选，随后应用 steering 进入下一轮；`begin_finalize` 已成功后到达的 steering 以 `rejected/finalizing` 收口。
- 现有 cancel 保持立即 interrupt：取消 LLM/工具、补齐未完成 Observation 并进入既有取消终态。steer × cancel × finish 任意竞态只能得到一个平台终态，且每个 accepted steering 都有最终状态。
- 继续使用 HTTP 命令 + SSE 投影，不新增 WebSocket、pause/resume、后台 steering 或高频双向协议。

### 6.6 确定性 Stuck Detection

- 在现有连续相同指纹上增加：重复错误类别、A-B 交替、连续未知/被拒工具、连续无 tool call、重复读取相同 digest 和重复 stale-edit 拒绝。所有模式只使用事件/工具结果的确定性指纹，不调用 critic 或 side LLM。
- 第一次命中只注入一次结构化“读取最新错误并改变策略”纠偏；下一个窗口再次命中则沿用既有 `limit_exceeded/dead_loop`。阈值、窗口和纠偏次数进入 harness 版本与 fixture。
- 模式必须能区分“重复但有进展”与“状态未变化”；合法的重试、verifier 一次纠偏和 provider 协议纠偏不能被提前误杀。

### 6.7 静态 Tool Preset 与文件工具 A/B

- 不建设通用工具 registry、hooks/plugins 或 MCP。实现静态、稳定排序的 `ToolPreset`；每个 run 在首个 LLM 调用前冻结 `tool_preset_id + tool_schema_version`，运行中不得热改工具集合。
- 默认 preset 是现有 `bash + finish` 加 M11 的 `update_plan`。未知/禁用工具继续 fail-closed，并形成同平台 ID 的错误 Observation。
- 文件工具只进入逐模型 gated A/B：至少比较默认 preset 与 `bash + finish + update_plan + read_file/edit_file`，必要时另测受限 patch；单次实验只改变工具因子，固定 provider/model/harness/prompt/schema/preset 和任务集。**该 A/B 复用 M7.1 的单变量方法与版本化归因**（M7.1 处理 bash-only 内部的 prompt/命名/schema/格式，本节处理是否引入文件编辑工具这一 preset 因子）；两者都不得在无 A/B 数据时改变默认路径。
- `read_file` 返回范围、内容、SHA-256 和文件状态；`edit_file` 至少校验 workspace 相对路径、symlink/越界、大小上限、`old_string != new_string`、旧内容存在且默认唯一，以及 `expected_sha256` 与最近 read state 一致。过时写入必须拒绝并要求重新读取；新建、整文件覆写和无条件 patch 不自动批准。
- 只有客观 verifier 正确率不回退、路径安全负向测试全过、协议失败/无效循环可分类且调用或 tokens 有可解释收益，才能另行修订产品规格改变默认 preset。

### 6.8 测试顺序与真实模型 Gate

定向单元测试：

```powershell
uv run pytest tests/unit/test_project_instructions.py tests/unit/test_model_view.py tests/unit/test_context.py tests/unit/test_working_plan.py tests/unit/test_steering.py tests/unit/test_tool_output_store.py tests/unit/test_stuck_detection.py tests/unit/test_agent_loop.py tests/unit/test_tool_dispatch.py tests/unit/test_tool_schemas.py tests/unit/test_routes.py -q
uv run mypy backend
```

Docker / 集成交叉矩阵：

```powershell
uv run pytest tests/integration/test_agent_docker.py tests/integration/test_sse.py -q
uv run python scripts/verify.py --docker
```

至少覆盖：

1. `AGENTS.md`、仅 `CLAUDE.md`、二者并存、超限、symlink 和无文件六类项目指令输入。
2. provider 重试 view digest 不变；新 steering 只出现在下一快照；裁剪前后 tool call/result 和响应事务不拆分。
2a. `CONTEXT_OVERFLOW` 被动触发一次冷凝并以相同不可变输入重试；冷凝到第二层仍超限时按 `limit_exceeded` 收口，不反复重试、不误判为模型能力失败。
3. dangling Action、重复 Observation、孤立 tool result 和 snapshot 高水位超前均在 LLM 调用前失败关闭。
4. stdout/stderr 双向超限、UTF-8 边界、opaque `output_ref` 分页、越权读取、终态清理和凭据扫描。
5. plan 合法更新、非法原子拒绝、恢复 revision、计划未完成时 finish 仍由 verifier 决定。
6. steer 在 LLM、工具和 finish 各边界到达；重复幂等键；steer × cancel × finish 竞态；SSE 重连不重复应用。
7. 重复 action/error、A-B、无 tool call 和有进展重试的正负样本。
8. 默认 preset 稳定排序且不含文件工具；文件工具 A/B 的 path/symlink/stale-write/唯一匹配负向矩阵。

真实模型 gate 复用固定任务集，对 verified baseline 和 experimental 模型分别记录：客观 verifier 正确率、首次成功率、LLM 调用数、provider 协议拒绝、dead-loop、tokens、墙钟 P50/P95、steering applied 延迟和残留率。M11 不要求所有模型同样受益，但默认 preset 不得让 verified baseline 正确率回退。

### 6.9 Exit gate

- 每次 LLM 调用都有可重放、可审计的不可变 Model View 快照；有限重试不发生输入漂移。
- Action/Observation/response transaction 在正常运行、冷凝和 M10 恢复审计中保持完整；任何不一致都在再次调用 LLM 前失败关闭。
- 项目指令、working plan 和 steering 能稳定进入下一次决策，但均不能覆盖平台安全、预算、工具授权或 verifier。
- 工具输出保持有界且可恢复；事件不含宿主路径或无界原始输出，Session 清理后引用不可用。
- 每条 accepted steering 最终 applied/rejected；finish/cancel/steer 竞态终态唯一，SSE 重连不重复应用。
- stuck detection 对已知循环只允许一次策略纠偏，之后确定性收口；合法有进展任务不被误杀。
- 默认产品路径不开放文件编辑；文件工具只有完成逐模型 A/B 和安全 gate 后才能另行晋级。
- 与 M8 组合时，`finish → candidate → verifier → 至多一次纠偏 → 收口` 不被计划、steering 或冷凝绕过。

## 7. M10 - Task Execution Session

M10 不重做现有 FIFO、固定并发、背压、取消和资源回收。它把一个任务涉及的 workspace、sandbox、Agent Loop、verifier、事件、结果和清理收敛为单部署内可查询、可观察、可审阅的执行会话。

> 里程碑编号沿用既有 M10；实际开发依赖以 §2 为准，在 M8/M9/M11 契约稳定后实施。本节位置不表示它先于 M8/M9。

### 7.1 会话契约与存储

**可能创建**

- `backend/xirang/contracts/execution.py`
- `backend/xirang/store/durable_store.py`
- `tests/unit/test_execution_contracts.py`
- `tests/integration/test_task_session_restart.py`

**修改**

- `backend/xirang/contracts/events.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/config.py`
- `backend/xirang/store/memory_store.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/api/app.py`
- `backend/xirang/scheduler/scheduler.py`
- `tests/unit/test_scheduler.py`

实现规则：

- 新增向后兼容的 `ExecutionProjection` 和内部 `ExecutionPhase`；公开 `TaskStatus` 保持不变。
- 一个 Task 只有一个当前 Execution Session。Session 冻结 provider/model profile、workspace source、sandbox/verifier、版本元数据和预算；第二轮不提供历史 Run/Attempt 选择 API。
- 存储必须覆盖任务输入、当前状态/phase、取消意图、事件游标、结果摘要、verification/artifact 引用和清理状态。首批不锁定 PostgreSQL，沿现有 port 选择单部署 durable store。
- 任务、Session、`task.created` 和队列可见性不得出现半创建；MemoryTaskStore 只能用于测试或明确开发模式。
- snapshot/API 新增可选 `execution`：可选 `run_id`、phase、queued_at、started_at、terminal_at、cancel/cleanup 摘要和 artifact/verification availability；不公开数据库、宿主、Docker socket 或代理细节。

### 7.2 简单调度与生命周期

- 保留 `asyncio.Queue` 有界 FIFO、`max_concurrent_tasks`、`max_queued_tasks` 和队列满 429；不增加优先级、抢占、动态资源放置或 capability matching。
- 每个任务使用独立 workspace 和 sandbox；并行任务不得共享可写状态。
- 内部阶段固定为：

```text
queued
  -> preparing
  -> running
  -> verifying
  -> finalizing
  -> cleanup
  -> terminal
```

- `preparing` 包含 M9 source materialization 和 sandbox setup；`running` 只表示 Agent Loop；`verifying` 由 M8 提供；`finalizing` 生成摘要、diff/manifest 与 artifact 引用。
- queued、preparing、running、verifying、finalizing 和 cleanup 各边界检查取消、预算和超时。停止未确认时继续遵守 MVP“停止确认优先”。
- 阶段变化、取消、超时、清理和结果事件进入同一 EventLog；SSE 按 `Last-Event-ID` 继续，不因重连重复执行行动。

### 7.3 重启与恢复边界

- 控制面重启后已接受任务必须可查询；queued 任务可以恢复排队。
- 重启时处于 running/verifying/finalizing 的任务不得伪造成功。第二轮不恢复任意 LLM 对话、shell 进程或未冻结工作区中间点。
- 是否从可信初始输入重新执行必须由实现明确配置并留下事件；默认不得静默自动重跑。用户取消、provider 协议错误、模型能力错误和确定性 verifier failed 不重跑整个任务。
- 启动扫描非终态任务、未完成清理、终态/artifact 不一致和孤儿容器；清理操作幂等，最终仍要求零受管资源残留。

### 7.4 结果与审阅

- Session 统一关联 Agent finish、verification outcome、结果摘要、workspace artifact、manifest 和 diff/文件读取入口。
- 完成后允许用户基于同一任务上下文发起 follow-up；第一版可创建新的 Task/Session 并显式关联父任务，不承诺原地恢复旧进程。
- 基础指标至少包含 queue depth、queue wait、各 phase duration、取消/超时、清理结果、终态和 artifact availability；Prometheus/Tracing 后端不作为首批硬依赖。

### 7.5 故障注入与验证

至少覆盖：

1. 10 个任务、并发上限 2：最多 2 个 running，其余 queued，全部最终收口。
2. 100+ 突发任务 accepted+429 守恒，FIFO 基线不倒退。
3. queued/preparing/running/verifying/finalizing/cleanup 各阶段取消，终态唯一且最终 0 资源残留。
4. SSE 断线后按事件游标续读，不重复 Action/Observation。
5. 控制面在 queued 和 running 任务存在时重启：任务仍可查询，queued 恢复；running 不出现假成功或隐式重复执行。
6. Docker create/exec/remove 失败、artifact 写入失败和 cleanup 重试；最终状态与资源状态一致。
7. snapshot、事件和日志不含凭据、代理配置、Docker socket 或完整敏感输出。

```powershell
uv run pytest tests/unit/test_execution_contracts.py tests/unit/test_scheduler.py tests/unit/test_routes.py -q
uv run pytest tests/integration/test_task_session_restart.py tests/integration/test_agent_docker.py tests/integration/test_sse.py -q
uv run python scripts/verify.py --docker
```

### 7.6 Exit gate

- 一个 Task 对应一个权威 Execution Session；phase、事件、结果和清理状态可查询。
- FIFO、并发上限、429、取消和停止确认优先语义不回退。
- 重启后任务不静默丢失；运行中任务不产生假成功或隐式重复执行。
- SSE 可续读，Action/Observation 因果关系不因持久化变化而破坏。
- 结果摘要、verification、artifact 和 diff/文件入口能被 U1/U2 消费。
- Docker/Verifier/Fetch 故障矩阵后最终受管资源为 0。

## 8. M8 - 受限 Verifier

### 8.1 API 与领域契约

**创建**

- `backend/xirang/contracts/verification.py`
- `backend/xirang/verifier/__init__.py`
- `backend/xirang/verifier/pipeline.py`
- `backend/xirang/verifier/runners.py`
- `tests/unit/test_verifier_pipeline.py`

**修改**

- `backend/xirang/contracts/events.py`
- `backend/xirang/contracts/status.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/api/errors.py`
- `backend/xirang/agent/loop.py`
- `backend/xirang/agent/context.py`
- `backend/xirang/config.py`
- `backend/xirang/api/app.py`

提交字段 `verification` 只接受：

```json
{
  "profile": "code-repair",
  "protected_paths": ["tests/"],
  "expected_change_scope": ["src/"]
}
```

或：

```json
{
  "profile": "artifact",
  "expected_artifacts": [
    {"path": "REPORT.md", "sha256": null, "content_equals": null}
  ]
}
```

约束：

- 不接受任意 verifier shell command。
- `code-repair` 要求初始工作区、可发现测试和非空 `protected_paths`；protected 路径与初始快照 SHA-256 比较。
- 路径必须是规范化的 workspace 相对路径。
- artifact 精确文本断言有独立长度上限；只给 path 且两个可选值为 `null` 是有效的存在性断言。
- 空 pipeline、未知 profile、空 `expected_artifacts` 或不满足静态前置条件在入队前返回 `invalid_request`。

### 8.2 候选快照与隔离执行

**创建**

- `sandbox/verifier/Dockerfile`
- `tests/integration/test_verifier_docker.py`
- `tests/integration/test_verifier_lifecycle.py`

**修改**

- `backend/xirang/sandbox/backend.py`
- `backend/xirang/sandbox/docker_client.py`
- `backend/xirang/workspace/store.py`
- `tests/fixtures/fake_runtime.py`
- `tests/fixtures/fake_sandbox.py`

实现顺序：

1. `finish` 后从任务沙箱冻结候选 tar，校验路径/大小并计算 SHA-256。
2. 创建独立 verifier 沙箱，网络关闭、无凭据、非 root、只读根、资源/输出/超时受限。
3. 把候选副本注入 verifier 沙箱；运行固定 runner。
4. 删除 verifier 沙箱和候选暂存；清理失败沿用 MVP 平台级重试与停止确认优先，M10 后续把清理状态纳入 Execution Session 持久投影。
5. 验证产生的 `__pycache__`、缓存和文件修改不得回写 Agent 工作区或最终 artifact；通过时直接从已验证候选生成 `workspace.zip`，不能重新导出未绑定 digest 的工作区。

### 8.3 Pipeline 与收口

- 新事件：`verification.started`、`verification.completed`。
- M8 先产生 `verification.started/completed` 事件；M10 后续将其投影为 Execution Session 的 `verifying` phase。verification 自身的 `attempt` 只表示 verifier 重试计数，不得解释为 Worker Attempt。
- 新终止原因：`verification_failed`、`verification_error`，均映射 `failed`。
- code-repair：`python-syntax-check -> pytest-runner --junitxml -> diff-analyzer?`；语法检查只解析相对初始快照新增/修改的 `.py` 文件，核心测试判定解析 JUnit XML，不正则解析人类终端输出。
- artifact：显式文件存在/SHA-256/精确文本断言。
- 所有适用 step 通过才通过；failed/error/全部 skipped 均失败关闭。
- 基础设施 error 可平台级重试一次，不消耗 LLM token；仍错误则 `verification_error`。
- 确定 failed 且剩余预算允许时，按同一 finish ID 形成结构化 Observation，最多驱动一次 LLM 纠偏。
- `max_verify_retries=1`、`verify_retry_token_cap=20_000`，并同时受原任务预算和 dead-loop 约束。
- 独立纠偏次数/token cap 耗尽且最后结果确定失败 -> `verification_failed`；原任务 iteration/token/time 预算先耗尽 -> 对应 `limit_exceeded`。
- 取消优先；墙钟预算在 verifier 和纠偏期间继续计算。

### 8.4 故障注入

至少覆盖：

- verifier pass、failed、timeout、crash、malformed output、all skipped。
- finish 后验证失败 -> 一次纠偏 -> pass。
- finish 后验证失败 -> 纠偏耗尽 -> `failed/verification_failed`。
- verifier error 重试仍失败 -> `failed/verification_error`，不再调用 LLM。
- verifier 运行中 cancel/time budget/cleanup failure。
- control plane 在 `verifying` phase 重启：任务不得假成功；未绑定 candidate digest 的 verifier 输出不得成为权威结果，也不得静默重复调用 LLM。
- 受保护测试被修改、路径越界、输出截断、候选 digest 不一致。
- 并发任务候选、verifier 容器和结果不串线。

运行：

```powershell
uv run pytest tests/unit/test_verifier_pipeline.py tests/unit/test_agent_loop.py -q
uv run pytest tests/integration/test_verifier_docker.py tests/integration/test_verifier_lifecycle.py -q -m docker
```

### 8.5 Exit gate

- verifier 不在宿主执行 Agent 代码。
- 任何不确定验证结果都不能进入 `succeeded`。
- 每个 finish 有一个同 ID Observation；每个候选结果绑定 digest 和 pipeline version。
- 纠偏次数、额外 token、总墙钟均有硬上限。
- 任一终态后 verifier 容器/暂存/卷最终为 0 残留。

## 9. M9 - Git Workspace Source

### 9.1 M9-0 受控出口 gate

先完成威胁模型与可执行基准，未通过不得进入 M9-1：

- clone 不在宿主或主任务沙箱执行；主任务与 verifier 继续 `network=none`。
- fetch 沙箱只能经 internal Docker network 访问配置的 HTTPS proxy，没有直连公网默认路由。
- proxy 对初始目标和每次重定向执行精确 host allowlist、DNS 重解析、私有/保留/metadata IP 拒绝和字节上限；用本地恶意 fixture 覆盖 DNS rebinding、redirect 和 IP literal 绕过。
- 确认一个可复现、按 digest 固定的 fetch 镜像和一个部署级 proxy 实现；Xirang 首批只实现 proxy 契约/适配，不手写通用转发代理。
- 没有合格 proxy/allowlist 的部署必须保留 ZIP/空工作区能力，并对 Git 请求返回 `503 workspace_source_unavailable`。

### 9.2 文件与契约

**创建**

- `backend/xirang/contracts/workspace_source.py`
- `backend/xirang/workspace/git_source.py`
- `sandbox/git-fetch/Dockerfile`
- `tests/unit/test_git_source.py`
- `tests/integration/test_git_source_docker.py`
- `tests/integration/test_git_source_egress.py`

**修改**

- `backend/xirang/config.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/api/errors.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/api/app.py`
- `backend/xirang/scheduler/scheduler.py`
- `backend/xirang/workspace/store.py`
- `backend/xirang/workspace/export.py`
- `.env.example`
- `tests/unit/test_contracts.py`
- `tests/unit/test_routes.py`
- `tests/unit/test_scheduler.py`
- `tests/integration/test_workspace_export.py`

实现规则：

- `POST /tasks` 新增可选 JSON form 字段 `workspace_source`，只接受 P-TASK 的 `type/url/ref/depth`；与 `workspace` ZIP 互斥。不得增加 `repo_url` 等第二套别名。
- URL 只允许公开匿名 HTTPS、443、精确 allowlist host；拒绝 userinfo/query/fragment/IP literal/自定义端口和所有本地协议。`depth` 为 1–50；`ref` 是完整 commit ID 或经 `git check-ref-format` 验证的单一 branch/tag，不接受 refspec/前导选项。
- 配置至少包含固定 fetch image digest、HTTPS proxy、host allowlist、transfer bytes、checkout bytes/files/single-file、CPU/内存/PID 和 120s 墙钟上限；proxy/allowlist 未配置时功能失败关闭。
- Git 子进程只用 argv；使用隔离 HOME/config/template，禁 hooks、submodule、LFS smudge、tags 和交互式凭据。任何用户值都不能进入 shell、Git config key 或 refspec。
- fetch 在 `task.started` 和首个 LLM 调用前完成；M10 后续将该边界投影为 `preparing` phase。checkout 后复用 D7 路径/大小规则并拒绝 symlink，再注入主任务沙箱。错误收口 `failed/workspace_error`，取消优先且不调用 LLM。
- `.git` 只在主任务工作树中保留，平台快照/diff/protected path、verifier 副本和最终 `workspace.zip` 必须排除；导出器不得跟随 `.git` 替换出来的 symlink。
- `task.created`/snapshot 只记录 source 类型和规范化 host，不记录完整 URL、proxy header 或凭据。
- 同一 `Idempotency-Key` 保持 MVP“返回首个任务句柄”语义；客户端重试必须复用完全相同的 task/source/verification 输入，平台不因此创建第二 Task。M10 的 durable store 必须在单部署边界内保持该不变量；分布式唯一约束留 roadmap。

### 9.3 测试与故障注入

使用本地 bare Git repo、HTTPS endpoint 和 deny/allow proxy fixture，不依赖公网：

1. 空工作区、ZIP 与 Git 三条兼容路径；ZIP+Git、畸形 JSON 和非法 URL 入队前拒绝。
2. branch/tag/commit、depth 边界、未知 ref、超时、传输超限、checkout 超限、symlink、损坏 pack。
3. userinfo、query、custom port、IP literal、localhost、RFC1918、metadata、DNS rebinding、跨 host redirect、proxy 绕过全部拒绝。
4. pending clone 取消、控制面 shutdown、fetch 进程崩溃、Docker 404 和清理重试；终态后 fetch 容器/网络/暂存为 0。
5. 证明主任务和 verifier 无网、控制面宿主没有 Git 子进程、日志/事件无 proxy/URL 凭据。
6. 证明 Agent 任务内可运行本地 `git status/diff`，但 verifier 和 artifact 都没有 `.git`；平台摘要不随 Agent 篡改 `.git` 改变。
7. 端到端 Git source + `code-repair` verifier，确认 clone 只发生一次且失败前不调用 LLM。

```powershell
uv run pytest tests/unit/test_git_source.py tests/unit/test_routes.py tests/unit/test_scheduler.py -q
uv run pytest tests/integration/test_git_source_docker.py tests/integration/test_git_source_egress.py tests/integration/test_workspace_export.py -q -m docker
```

### 9.4 Exit gate

- M9-0 全部负向网络测试通过；不存在宿主 clone、直连公网或主任务放网路径。
- 公开 Git source、ZIP、空工作区以及与 M8 verifier 的组合测试全绿。
- clone 失败/取消/超限不调用 LLM，终态唯一，最终资源和暂存 0 残留。
- `.git` 的任务内保留与 verifier/artifact 排除均有磁盘级断言。
- 与 ZIP 基线比较准备阶段墙钟 P50/P95、传输字节和失败分类；不只报告 clone 成功。

## 10. U0 - UI 基座 PoC

### 10.1 文件

**创建**

- `frontend/package.json`
- `frontend/pnpm-lock.yaml`
- `frontend/tsconfig.json`
- `frontend/vite.config.ts`
- `frontend/src/app/`
- `frontend/src/domain/`
- `frontend/src/upstream/agent-canvas/`
- `frontend/src/upstream/agent-canvas/UPSTREAM.md`
- `frontend/THIRD_PARTY_NOTICES.md`
- `frontend/tests/`

固定上游：`OpenHands/OpenHands@d743ebbc459b6d884377836cad51527fa731e763`、`@openhands/agent-canvas@1.6.1`。

### 10.2 PoC 规则

- 用 Xirang mock domain objects 完成一套工作台产品概念，并验证至少一种 Action/Observation 投影、Files 和 Diff 的提取或改写路径。
- 在接入真实 API 前，按 `docs/ui-design-phase2.md` §3.5 提交标杆状态包，并通过其 §11 的方向感、信息层级、证据可达、错误恢复与完成度评审；对齐体验品质，不以竞品像素相似度验收。
- Terminal 与 Browser 逐项决定提取或参考重写，不追求复用比例。
- 移除 OpenHands Agent Server、Socket.IO、Automation、ACP、鉴权、TaskStore 和 Git/MCP 领域依赖。
- 上游组件只消费 Xirang mock domain objects，不直接请求 API。
- 每个复制文件记录原路径、commit、MIT 声明和本地改动。

验证：

```powershell
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend run typecheck
pnpm --dir frontend run test
pnpm --dir frontend run build
```

Exit gate：无 OpenHands 服务也能构建、测试和渲染；bundle 不含 Socket.IO/Automation 运行路径；许可证清单完整。

## 11. U1 - 真实 MVP 任务工作台

### 11.1 模块

- `frontend/src/xirang-api/`：REST、SSE、artifact 客户端。
- `frontend/src/domain/`：Task/Event/Usage 实体、reducer、schema 校验。
- `frontend/src/features/task-create/`
- `frontend/src/features/task-timeline/`
- `frontend/src/features/task-status/`
- `frontend/src/features/workspace/`
- `frontend/src/features/workspace/zip-worker.ts`：artifact ZIP 目录索引与按需解压，不在主线程展开整包。
- `frontend/src/features/artifacts/`

### 11.2 行为

- 第一版同源部署、单一可信用户；成功终态从 `workspace.zip` 按需展示只读 Files/Editor。ZIP 在 Web Worker 中先索引再按需解压，文本预览默认不超过 1 MiB，HTML/SVG 不作为 DOM 执行。运行中 Files 和 Diff 显示带原因禁用态，不新增未设计的容器读取 API。
- TanStack Query 管 snapshot；Zustand 管当前任务实时投影与局部 UI 状态。
- 初始 snapshot -> SSE；按 `Last-Event-ID` 重连；重复按 ID+内容去重。
- event ID 缺口或同 ID 内容冲突触发 resync，不猜测事件。
- M6 前的历史事件缺少 `tool_call_id` 时，按 `event_id` 升序依 D6 顺序契约做确定性配对并标 `provenance=ordinal`（见 `ui-design-phase2.md` §5.1 裁决），不依赖到达顺序猜测；M6 后带 `tool_call_id` 的事件以 ID 为唯一键。
- `task.terminal` 后二次 snapshot 对账，只有一致后停止重连。
- 支持任务创建；工作区来源以分段控件三选一：空工作区、ZIP 上传、公开 HTTPS Git。Git 表单只含 URL/ref/depth，并明确展示匿名/allowlist 边界；`workspace_source_unavailable` 和 clone 后 `workspace_error` 是不同状态。
- 支持 Idempotency-Key、取消、六状态、七个 MVP 事件、`termination_pending`、预算、产物下载与过期。
- 本地最近任务句柄只存导航索引，不冒充后端持久历史。
- UI 不显示 planning、steering、HITL、交互式 shell 或 Desktop 可用按钮。

### 11.3 测试

- Adapter contract tests：真实 API fixture 与异常 schema。
- Task create tests：空/ZIP/Git 三种互斥来源、字段校验、同 key 重试、503 capability unavailable 和异步 clone failure。
- Reducer tests：重复、乱序、缺口、冲突、终态后迟到事件。
- ZIP worker tests：路径清单、1 MiB 文本预览上限、二进制元数据、HTML/SVG 不执行、损坏 ZIP 和 worker 取消。
- Playwright：创建任务、取消 pending/running、SSE 断线重连、终态、产物下载失败。
- Playwright：成功产物的只读文件树/文本预览、大文件与二进制状态；运行中 Files/Diff 不发请求且明确不可用。
- 桌面/移动视口截图；无文本重叠、无卡片嵌套，关键状态与操作在布局变化后仍清楚可达。

```powershell
pnpm --dir frontend run typecheck
pnpm --dir frontend run test
pnpm --dir frontend run build
pnpm --dir frontend exec playwright test
```

Exit gate：UI 与 API/CLI 对同一任务的终态、usage、artifact availability 和 last event ID 一致；故障注入不产生假终态或重复行动卡片。

## 12. U2 - Phase 2 增量投影（首批后）

前置：M6、M7、M7.1、M7R、M7.5、M8、M9、M10、M11 全部通过。

- 按 `tool_call_id` 投影 Action/Observation，缺失/重复/冲突单独显示。
- 清楚分离平台终态、Agent finish、verifier outcome，不要求三者采用固定布局。
- 显示 `verified_baseline/experimental/incompatible` 及证据版本。
- 显示当前 `llm_transport` 与 transport schema 版本；不得把 Chat 的准入证据显示成 Responses 已验证。
- 显示 Execution Session、当前内部 phase、排队/启动/终态时间、取消/清理和有限恢复摘要；不得显示宿主、数据库或 Docker 内部细节。
- 使用四模型 campaign 的脱敏轨迹 fixture。
- 增加两个 Phase 2 verification 事件，不能继续按“七事件”硬编码。
- 显示 Git source 准备阶段、受控出口不可用、clone/checkout/资源校验失败的用户可读诊断，但不显示 proxy 或凭据细节。

Exit gate：三层结果组合、verifier error、model admission 和 ID 配对 contract tests 全覆盖。

## 13. Browser/Desktop 后续放行条件

Browser-0 与 Desktop-0 是镜像/管线 PoC 证据，不是平台能力。启动 Browser-1/Desktop-1 前必须单独批准：

1. 每任务 Broker sidecar、宿主 loopback 随机端口和控制面反向代理的威胁模型。
2. 从 Docker 当前默认拒绝式 seccomp 派生生产 profile，并以正/负向测试关闭当前 `SCMP_ACT_ALLOW` PoC 缺口。
3. 受控出口真实目标域、DNS/IP 防绕过、凭据代理和下载类型。
4. `/config` profile 与独立 `/downloads` 卷的导出/清理策略。
5. 断线不静默交还 Agent；同用户重连、租约到期和取消语义。
6. Browser/Broker/Desktop 资源组的原子停止、删除和故障注入。
7. 真实网页、多标签和并发下的 P50/P95、内存、PIDs、`/dev/shm`、带宽与单位任务成本。
8. Desktop-0 自建镜像、固定 digest、运行命令和结果文件进入仓库，替代不可复核的“8/8 已通过”草案。

Webtop 只作功能/性能反例；旧 OpenDevin sandbox 和完整 OpenHands Runtime 均不进入依赖。

## 14. 第二轮发布门禁

第二轮首批只有同时满足以下条件才可标记完成：

- M6/M7/M7.1/M7R/M7.5/M8/M9/M10/M11/U0/U1 各自 Exit gate 全部通过。
- `uv run python scripts/verify.py --docker` 全绿。
- 百炼真实模型基线不低于既有 Stage 2 门槛；失败样本按模型/供应商/平台/沙箱/verifier 分类。
- **M7.1 治本 A/B 与 M7.5 兜底纠偏的 after 数字分列**：M7.1 报告根因修正后的供应商 400 拒绝率与正确率变化，M7.5 以 M7.1 落地后的拒绝率为分母报告残余拒绝的兜底成功率，不互相掩盖。
- 与基线比较客观正确率、LLM 调用数、tokens、墙钟 P50/P95、429、终态唯一率和残留率，不只报告“测试通过”。
- 全仓凭据扫描无命中；事件、日志、前端 fixture 和截图不含真实凭据。
- README 只把实际通过 gate 的能力标记 available；其余继续标 gated/experimental/deferred。

建议提交边界：M6、M7、M7.1、M7R、M7.5、M8、M9、M10、M11、U0、U1 各一个聚焦提交；M7.1 治本 A/B 与 M7.5 兜底纠偏分属不同提交，M7R 不与 M7.5 的纠偏策略或 M11 上下文改造混在同一提交，M11 内部按 §6.1 的六个可验证分片落地，文件工具 A/B 不与默认 preset 变更混在同一提交。U2 和 Browser/Desktop 单独提交。提交信息使用中文。
