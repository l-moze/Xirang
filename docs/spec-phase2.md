# Xirang 产品规格（Phase 2 · 已批准目标契约）

> **文档状态：Active Target / Approved for Implementation（2026-07-30）。**
>
> 本文件定义 Phase 2 已批准的目标产品契约。它不覆盖或删除 `spec.md` 已记录的 MVP / v1 历史行为，也**不表示目标能力已经实现**；可运行能力以代码、测试和 `README.md` 的实现状态为准。
>
> **权威边界**：`spec.md` 回答“当前 MVP 已实现什么”，本文件回答“第二轮开发必须实现什么”。同一 Phase 2 主题只在本文件定义产品语义；技术细节见 `docs/design-phase2.md`，实施顺序见 `docs/implementation-plan-v2.md`。
>
> 阶段权威关系：
> - **已实现基线**：`spec.md`、`docs/design.md`（MVP / v1）
> - **已批准目标契约**：本文件、`docs/design-phase2.md`、`docs/ui-design-phase2.md`
> - MVP / v1 历史实施计划：`docs/archive/implementation-plan-mvp-v1.md`
> - **当前开发计划**：`docs/implementation-plan-v2.md`
> - 证据基础：本地 `campaign/REPORT.md`（真实多供应商 LLM 原始测试，不随仓库分发）、`docs/phase2-evidence-matrix.md`（受版本控制的审计摘要）
> - 未批准候选：`docs/roadmap.md`

## 0. 契约状态与开发放行范围

Phase 2 条款使用四种状态，不能混写：

| 状态 | 含义 | 当前能力 |
|---|---|---|
| **Approved / Build now** | 已批准并进入第二轮开发，必须按验收 gate 实现 | Gate 0 Trace、Provider/Model Profile、**工具协议与 ACI A/B（M7.1，治本主线）**、Responses Transport（M7R）、供应商侧工具协议纠偏（M7.5，兜底）、受限 verifier、公开 Git 工作区来源（M9）、任务执行会话（M10）、Agent Capability Core（M11）、UI-0、UI-1 |
| **Approved / Gated** | 产品方向和安全边界已批准，但须先完成前置 PoC 或依赖 | UI-2、`interactive-browser`、`interactive-desktop` |
| **Experimental** | 只允许隔离实验，不得进入默认产品路径 | 文件编辑接口（`read_file/edit_file`/受限 patch）改变默认 preset 的 A/B、LLM 摘要与检索、计划审批、抢占式或后台 steering |
| **Deferred / Roadmap** | 当前不开发 | 多控制面高可用、跨区域/跨主机调度、自动扩缩容、抢占与复杂优先级、多 Agent、通用 HITL、记忆、Responses 服务端状态链/typed streaming/background/托管工具、自动模型路由、多租户 |

开发必须同时遵守 MVP 长期安全不变量和本文件的 Phase 2 增量契约。未实现的 Phase 2 字段采用向后兼容的可选投影；对应实现通过 gate 后，`README.md` 才能标记 available。Phase 2 主体发布后再执行文档收敛与 MVP 归档，不在开发前篡改历史基线。

## 1. 阶段治理原则

1. MVP（M0–M5）已实现并验收，其能力边界、契约与验收结论作为**历史基线**保留。Phase 2 在其之上扩展，不回退、不覆盖历史结论。
2. `spec.md` / `docs/design.md` 描述的是 **MVP 阶段性实现选择**，不是永久系统宪法。Phase 2 可以突破 MVP 能力边界，但只能经契约升级流程，不能跳过。
3. **证据优先**：Phase 2 的每一项能力都必须承接真实实验或独立证据暴露的问题，而非因竞品具备或愿景驱动而引入。本地 `campaign/REPORT.md` 的关键结论必须进入受版本控制的 `docs/phase2-evidence-matrix.md` 或脱敏 fixture 后才能成为开发 gate；无证据的能力留在 roadmap 或 Experimental Track。
4. 以下**长期安全与正确性不变量跨阶段延续**，任何 Phase 2 新能力都不得使其失效：
   - 沙箱隔离优先于命令审查；
   - 凭据不得泄漏到 Agent、工作区或浏览器 profile；
   - 任务之间的工作区与执行状态必须隔离；
   - 每个任务必须有明确、唯一、不可逆的终态；
   - 取消、超时、失败和控制面异常后必须回收资源，公开终态前无运行中受管环境；
   - 预算、超时和死循环保护不得因 Phase 2 新能力被绕过；
   - 事件、工具调用和失败原因必须可观察、可追踪。
5. 以下属 MVP 阶段性选择，Phase 2 可在流程内重新设计：单 Agent 自主循环、每轮至多一个行动、仅 `bash`/`finish` 工具、无 steering/planning/HITL、无浏览器/Desktop、无多 Agent、无跨重启恢复、SSE 作为唯一实时通道。

## 2. Phase 2 产品目标与真实证据基线

Phase 2 让 Xirang 从“最小 Agent 执行闭环”逐步演进为面向可信开发者的 **Cloud Agent Platform**，但**优先承接真实测试暴露的问题**，而不是复制竞品功能清单。

MVP 真实测试（`campaign/REPORT.md`，2026-07-26，四模型 × 真实 LLM × 真实 Docker）确立的证据基线：

- **平台侧（收口 / 隔离 / 回收 / 预算 / 背压 / 生命周期）证据强**：四模型 77 个真实任务行 + scripted 31 行 + 压力 202 任务全部干净收口、最终 0 容器残留；并发峰值恒等于并发上限；背压守恒（accepted+429 精确等于突发量）。
- **Agent 复杂任务能力强依赖模型与端点工具调用兼容性**：仅百炼 `qwen3.7-flash` 在强化 verifier 下达 Stage 2 gate（pytest 10/10 真实退出码 0 + 测试文件 SHA-256 未改、TODO 5/5、并发隔离 3/3）；Groq 三模型因工具调用序列化格式与严格 JSON/工具名校验冲突而不达标（`gpt-oss-20b` 幻觉 `apply_patch`、`gpt-oss-120b` 幻觉工具名 / `output_parse_failed`、`llama-3.3-70b` 输出 `<function=...>` 文本格式）。这些是模型 / 供应商契约问题，非平台缺陷。
- **`succeeded` ≠ 结果客观正确**：真实测试抓到 `gpt-oss-120b` 出现 `succeeded 但 correct=False` 的行——平台合法收口不等于产物达标。

由此，Phase 2 的核心能力形成两条相互支撑的主线：一条是**完成判定（verifier）、工具协议兼容性、调用身份可追踪、provider/model/transport 准入、Agent Capability Core、任务执行会话与沙箱 profile 分层**；另一条是把这些能力如实投影为可操作、可解释的 **Cloud Agent 任务工作台**。其中**工具协议兼容性是当前最直接影响真实成功率的层**：真实测试证明失败几乎全部集中在模型/供应商工具调用格式（`apply_patch` 幻觉、畸形工具名、`<function=>` 文本格式、供应商 400 拒绝），因此 Phase 2A 以 **M7.1 工具协议与 ACI A/B 为治本主线**——用同模型单变量 A/B 定位并修正 prompt 表述、工具命名/schema 与 provider 侧格式，直接提升成功率；**M7.5 供应商侧结构化纠偏作为其兜底**，只处理 M7.1 无法覆盖的残余 400 拒绝，不替代治本。第二轮只放行对单 Agent 完成率有直接作用的轻量工作计划、规范化模型视图、Chat Completions / Responses 双 transport 和 action 边界 steering；计划审批、抢占式交互、通用 HITL、多 Agent 与长期记忆仍保持 Experimental / Roadmap。

## 3. Phase 2 阶段结构（按证据触发重排）

阶段编号表示能力分组与依赖先后；表中的 **Build now** 是第二轮首批交付范围，Gated/Experimental/Deferred 不是交付承诺。

| 阶段 | 状态 | 目标 | 触发证据 |
|---|---|---|---|
| **Gate 0 — Trace 与评测基线** | **Approved / Build now** | `tool_call_id`、轨迹版本、指标与可复现 fixture；不含运行时 verifier | R11 已触发；REPORT.md §7quater 指出调用配对未证和旧断言假阳性 |
| **Phase 2A — Agent Runtime & LLM** | **Approved / Build now** | **工具协议与 ACI A/B（M7.1，治本主线）**、provider/model/transport 准入、Chat Completions / Responses 适配、供应商侧结构化纠偏（M7.5，兜底）、受限 verifier、结构化错误反馈；文件编辑接口改变默认 preset 与 LLM 摘要/检索只做 A/B（Experimental） | 四模型兼容性悬殊，失败几乎全为工具调用格式与供应商 400 拒绝；prompt 因果未拆分，SWE-agent ACI 证明工具接口显著影响成功率；OpenAI、Groq、百炼和 OpenRouter 已公开 Responses 端点，但状态字段能力不一致 |
| **Agent Capability Core（M11）** | **Approved / Build now** | 项目指令、轻量 working plan、规范化 Model View、有界输出投影、action 边界 steering；复用现有 cancel 与 M8 verifier | Claude Code / Agent SDK、Codex 官方文档，OpenHands 固定源码及 OpenedClaude 固定版本解读共同支持这些最小机制；见证据矩阵 §2.2 |
| **Workspace Source / Acceptance（M9）** | **Approved / Build now，先过 M9-0 egress gate** | 可选 Git source 与 §5 `verification` 输入，保持 ZIP/空工作区兼容 | 任务完成条件和仓库来源已裁定；Git clone 不能绕过默认无网与 R4 安全边界 |
| **Phase 2B — 任务执行会话（M10）** | **Approved / Build now** | 一个任务对应一个可查询的执行会话：隔离 workspace/sandbox、FIFO/并发上限、阶段投影、事件、取消、超时、清理和结果审阅；单部署重启后任务可查询 | 当前调度已覆盖进程内并发、背压、取消和回收；缺口是任务会话、事件与结果没有统一持久化/产品投影，不是复杂分布式调度 |
| **Phase 2C — 沙箱 Profile 分层** | **Approved / Gated** | 受控网络先行；`interactive-browser` 为浏览器主线，`interactive-desktop` 为兼容 profile | 产品方向已确认；Browser-1/Desktop-1 仍需安全与故障 gate |
| **UI Track（并行）** | **UI-0/UI-1 Build now；其余 Gated** | Cloud Agent 任务工作台、因果执行投影、Workspace、三层完成状态和 Browser/Desktop 投影 | 现有 API/SSE、campaign 与 Agent Canvas 固定源码证据 |
| **Experimental Track（逐项晋级）** | **实验 / roadmap**（未批准） | 计划审批、抢占式/后台 steering、LLM 摘要与检索、HITL、多 Agent、记忆、模型路由/降级 | 均需真实模型实验后逐项晋级；无当前证据不进主线 |

> **关键订正（对第 2 轮草案）**：
> - **并发不是新能力**：调度器已按 `max_concurrent_tasks` 启动多个 Worker 协程，真实 campaign 已验证并发隔离。M10 不重复建设并行算法，补的是一个可查询、可观察、可审阅的任务执行会话。
> - **不把通用分布式控制面提前当作 MVP**：PostgreSQL 专用队列、独立 Worker 进程、lease/heartbeat/fencing、跨进程接管和复杂能力匹配没有被行业公开产品行为或当前项目瓶颈证明，移至 roadmap；仅保留未来扩展所需的存储/调度接口边界。
> - **Desktop 已进入 Phase 2 Approved / Gated 范围，但尚未成为平台能力**。R4 受控网络和 Browser/Desktop 故障 gate 必须先于可用标记。
> - **planning / steering 必须按能力拆分**：M11 只批准无需审批的轻量 working plan，以及“当前工具结束、下次 LLM 决策前”生效的有界 steering；`awaiting_plan_review`、抢占运行中工具、后台任务树和高频双向交互仍属 Experimental。不得把整个 planning/steering 产品面一次性放行。

## 4. Gate 0 产品语义（Trace 与评测基线）

Gate 0 是后续比较的可信度前提：没有稳定调用身份和版本化轨迹，就无法诚实比较模型、harness 或 verifier。客观完成判定由 Phase 2A 提供。

Gate 0 承诺的产品语义：

- **调用身份可追踪**：平台为每个解析出的工具调用分配任务内唯一的 `tool_call_id` 作为事件因果键，并在 `agent.action.provider_tool_call_id` 中单独保留供应商原始 ID用于 LLM 协议回填。所有 `bash`、无效工具候选和 `finish` 都必须产生且仅产生一个同平台 ID 的 `tool.observation`。供应商 ID 缺失/空值或同一响应内重复时仍记录平台 ID 与错误 Observation，但不得执行工具或伪造回填 ID，任务按 `provider_protocol_error` 收口；跨轮重复由平台 ID 消歧。无工具调用的纠偏事件两个 ID 均为 `null`，不伪造 Observation。
- **完成判定与平台收口分离**：产品对外必须能区分三层结果——(1) 平台终态（`succeeded`/`failed`/`limit_exceeded`/`cancelled`）；(2) Agent 声明完成（`finish`）；(3) 产物验证结果（verifier 通过/失败/未运行）。三者不得互相冒充。
- **分层指标可采集**：成功率、合法终态率、预算遵守率、Action/Observation 配对率、容器残留率、状态错误率，以及 prompt/completion tokens、墙钟 P50/P95、重试次数、429 比例。
- **版本化 trace**：harness 版本、system prompt 版本、tool schema 版本、provider、model、LLM transport 与 transport schema 版本共同进入任务轨迹，使跨版本对比可复现。

Gate 0 不承诺：改变四个公开终态的语义；引入新的公开状态。

## 5. 完成判定（Phase 2A 受限 verifier）

真实测试证明 `succeeded` 可能对应错误产物，且 Agent 可能过早 `finish`。这比“执行前计划”更直接影响真实成功率，因此列为 Phase 2A 核心。

**已裁定（第 3 轮）：允许 verifier 在验证失败后结构化反馈继续驱动 Agent 纠偏，但严格受限。** 第一版语义：

- **提交契约**：`POST /tasks` 可选增加 `verification` JSON form 字段。第一版只接受两种显式 profile：
  - `code-repair`：固定执行平台提供的 pytest runner，不接受用户提供任意 shell 命令；要求初始工作区和非空 `protected_paths`，可选声明 `expected_change_scope`。protected 路径按初始快照 SHA-256 校验，防止通过修改测试制造假通过。
  - `artifact`：声明非空 `expected_artifacts`；每项包含相对路径以及可选 SHA-256 或有长度上限的精确文本断言。只给路径是有效的“必须存在”断言；不自动猜测任务意图。
  路径必须通过与 workspace ZIP 相同的规范化/越界校验。未知 profile、空断言列表或缺少前置条件在入队前返回 `invalid_request`。
- **可选、受限的任务 verifier**：任务可声明一个受限 verifier（如“pytest 在独立沙箱实跑退出码为 0”“产物文件存在且内容匹配”）。verifier 在与不可信命令**权限隔离**的独立验证环境中运行，绝不在控制面宿主执行 Agent 产物代码。
- **稳定候选快照**：Agent 提交 `finish` 后，平台先冻结一个带校验和的候选工作区快照；verifier 只验证该快照的副本，不与 Agent 同时修改同一目录。验证失败后 Agent 在原任务工作区继续纠偏，并在下一次 `finish` 生成新的候选快照；验证通过后的最终产物必须从通过验证的候选生成。
- **`finish` 后验证**：若任务声明 verifier，验证通过才进入成功收口；验证失败则以该 `finish.tool_call_id` 生成唯一的结构化 `tool.observation` 并反馈给 Agent。未配置 verifier 时也生成“finish accepted”的同 ID Observation，再按 MVP 语义收口。
- **严格受限的纠偏**：验证失败驱动的额外纠偏回合有**独立、明确上限**（最大纠偏次数 + 额外 token 上限），且**计入任务级预算**（迭代 / token / 时间预算），不得绕过既有熔断。独立纠偏上限耗尽且最后结果为确定失败时使用 `verification_failed`；原任务预算先耗尽时保持既有 `limit_exceeded` 语义。
- **终态语义已冻结**：verifier 通过 → `succeeded/agent_finish`；verifier 失败且纠偏耗尽 → `failed/verification_failed`；verifier 超时、崩溃或结果不完整，经一次平台级重试仍不能得到确定结果 → `failed/verification_error`。取消、任务预算和清理错误继续优先采用既有终止原因。
- **失败关闭**：声明的 verifier 全部被跳过、超时或报错时不得聚合为通过，也不得降级成“未配置 verifier”。能在提交时发现的前置条件缺失直接拒绝任务；运行时才发现的缺失按 `verification_error` 收口。
- **可观察**：verifier 的运行、结果、每次纠偏都进入事件流，可回放、可审计。
- **查询契约**：任务快照返回最新 `verification` 投影（未配置/运行中/通过/失败/错误、attempt、candidate digest、pipeline 版本和摘要）；事件流新增 `verification.started` / `verification.completed`。不得把完整 pytest 输出或潜在敏感文件内容无界写入事件。

第一版不承诺：为任意任务自动推断 verifier；把 verifier 结果当作客观正确性的完整保证（它是准入门槛与纠偏信号，不是真理裁决）；无限纠偏。

> **输入契约来源**：本节的 `verification` schema 是唯一验收声明；`design-phase2.md` P-TASK 负责把它接入 `POST /tasks`。任务不声明该字段时 verifier 不运行。

> **第一版刻意收窄**：`code-repair` 只交付“新增/修改 Python 文件语法检查 + `pytest-runner` + 可选 `diff-analyzer`”；`artifact` 只交付显式的存在性/SHA-256/精确文本断言。第一版不接收 JSON Schema、任意命令或自定义 step。L2/L3、通用质量评分、LLM 诊断和离线行为分析不进入第二轮首批开发。

## 6. Phase 2A — Agent Runtime & LLM 产品语义

承接 REPORT.md 的工具界面与供应商兼容性发现。Phase 2A 承诺的产品语义：

- **Provider / Model 准入清单**：平台维护显式的模型准入状态。百炼 `qwen3.7-flash` 只在 2026-07-26 固定 campaign/harness 证据下标记为“已验证基线（Verified Baseline）”；其余模型标记为“实验（Experimental）”。准入状态必须携带已验证场景、证据时间和 harness/tool schema 版本，不能把可漂移模型别名描述为永久能力。
- **首批选择边界**：每个控制面进程仍只使用启动配置解析出的一个活动 provider/model profile；任务只能读取该 profile 的准入信息，不能逐任务选模。按任务选模、自动路由和故障切换继续延期。
- **双 transport 准入**：Phase 2 首批支持 `chat_completions` 与 `responses` 两种 LLM transport。Provider Profile 必须显式声明支持集合与默认 transport；控制面在 Run / Execution Session 创建前解析并冻结活动 transport，任务执行中不得因某次 400、404、超时或协议错误静默切换 transport。未验证的通用 `openai-compat` profile 默认只允许 `chat_completions`，不能根据 base URL 或一次失败请求猜测 Responses 支持。
- **Responses 首版状态边界**：首版统一采用平台管理的无状态完整重放：不使用 `previous_response_id`，不发送 `store: true`，按 Provider Profile 决定发送 `store: false` 还是省略该字段；每轮重放完整 typed Items。EventLog / Model View 继续是权威上下文，供应商服务端会话不得成为任务恢复或审计的唯一依据。
- **Responses 工具调用身份**：Responses `function_call.call_id` 映射到 `provider_tool_call_id`，平台仍为每个调用生成任务内唯一 `tc_N`；回填工具结果时使用 `function_call_output.call_id=provider_tool_call_id`，平台事件继续只按 `tc_N` 配对。缺失、空、非字符串或同一响应内重复的 `call_id` 沿用 Gate 0 的失败关闭语义，不执行工具、不伪造 ID。
- **协议归一化**：Chat Completions message 与 Responses typed Items 必须在 LLM Adapter 边界归一化为同一平台调用结果，Agent Loop、预算、verifier、stuck detection 和 UI 不得分叉成两套产品语义。Responses 的 `input_tokens` / `output_tokens` 必须归一化到既有任务 usage；缺失 usage 继续按 `provider_protocol_error` 失败关闭。
- **显式失败，不做运行中 fallback**：选择 `responses` 的 Run 若端点不支持、请求字段不兼容或协议解析失败，按既有错误分类收口；不得在同一逻辑调用内自动重发 `/chat/completions`。管理员只能在 Run 创建前修改活动 profile/transport，或通过独立准入流程为后续 Run 放行；不得对每个任务做探测请求。
- **工具协议兼容性（M7.1，治本主线，Approved / Build now）**：针对 REPORT.md 暴露的工具调用格式失败（`apply_patch` 幻觉、畸形工具名、`<function=>` 文本格式、供应商 400 拒绝），Phase 2A 以**同模型单变量 A/B** 定位并修正根因：system prompt 表述、工具命名、工具 schema、provider 侧格式兼容。方法是同模型、同负载、只变一个因子，走版本化轨迹归因；只有经 A/B 证明正向且不回退 verified baseline 正确率的因子才写成默认，无数据前不私改核心提示或放宽平台校验。文件编辑接口（`read_file/edit_file`/受限 patch）改变默认 preset 仍是 M11 的 gated 实验，不在 M7.1 首批默认路径。M7.1 是直接作用于真实成功率的主线，排序先于下述 M7.5 兜底。
- **工具错误结构化反馈（M7.5，M7.1 的兜底）**：工具调用被供应商拒绝（如 `tool_use_failed`）或参数非法时，反馈给 Agent 的观察必须结构化、可用于纠偏。M7.5 是 M7.1 治本主线的兜底：真实成功率的根因应优先由 M7.1 的 prompt/命名/schema/格式 A/B 消除，M7.5 只处理 M7.1 无法覆盖的残余供应商 400 拒绝，其收益随 M7.1 效果递减是预期结果；两者度量必须分列。区分两类来源：
  - **平台本地校验拒绝**（JSON 非法、schema 不符、未知工具名）：已有语义不变——生成同 `tool_call_id` 的错误 Observation 并继续循环。
  - **供应商在请求进入平台前拒绝**（HTTP 400 工具协议错误，供应商未返回任何 assistant 消息）：不得直接终止任务。平台必须把供应商给出的结构化拒绝原因（错误码、原因、被拒绝的原始生成片段，按上限截断）作为纠偏输入回喂 Agent，并给出**有独立上限**的重试机会。该轮没有 tool call，因此不生成 Observation，两个调用 ID 均为 `null`（延续 §4）。
  - 纠偏上限耗尽、或供应商未提供可判别的工具协议错误标识时**失败关闭**，按既有 `llm_error` 收口，不新增公开状态或终止原因。
  - 被拒绝的请求不返回 usage，平台无法计入 token；因此该纠偏只能由独立次数上限和既有墙钟预算约束，不得依赖迭代或 token 预算兜底。
- **错误分类分离**：`429`（供应商负载/限流）与模型能力错误必须分离统计，不得把限流当作模型不达标（REPORT.md §7quater 证明节流前后成功率差异显著）。**上下文溢出（`context_length_exceeded` / prompt-too-long）单列一类**，不得混入工具协议错误直接终止：它先触发 M11 确定性冷凝后以相同输入重试一次，冷凝耗尽仍超限才按 `limit_exceeded` 收口。
- **重试退避**：429/5xx 的重试优先遵守供应商 `Retry-After`，并叠加随机抖动，避免并发任务同步重试放大供应商负载；退避计入墙钟预算，取消优先。不引入无限重试。
- **不引入**：LiteLLM、复杂多模型路由、运行中 transport fallback、Responses 服务端会话链、Conversations API、background mode 或供应商原生托管工具——这些继续进 Experimental Track / roadmap，先交付可审计的基础 transport，不预先引入编排框架。

### 6.1 Agent Capability Core（M11，Approved / Build now）

M11 不建设新的 Agent OS 或工作流引擎，而是在现有 `AgentRunner + ContextBuilder + ToolDispatcher` 上补齐当前主流代码 Agent 反复采用的最小运行时能力。证据与采用边界见 `docs/phase2-evidence-matrix.md` §2.2：Claude/Codex 官方文档与 OpenHands 固定源码是主要依据，OpenedClaude 对 `claude-code@2.1.88` 的源码映射解读用于补充机制细节，不把具体内部数字或私有开关写成官方稳定契约。

- **确定性项目指令**：工作区准备完成、首个 LLM 调用前，平台按固定优先级读取工作区根目录的 `AGENTS.md`，缺失时回退 `CLAUDE.md`；内容有独立大小上限并进入版本化 Model View。这个顺序是 Xirang 为兼容 Codex（`AGENTS.md`）与 Claude Code（`CLAUDE.md`）项目约定而定义的产品契约，不表示任一上游产品原生读取另一方的指令文件。项目指令是不可信任务输入，只能影响 Agent 的工作方式，不能覆盖平台安全、预算、工具和终态规则。第一版不递归加载路径级指令、不做远程指令和自动代码索引。
- **轻量 working plan**：新增受控 `update_plan` 工具，步骤仅含文本和 `pending / in_progress / completed`，最多一个 `in_progress`，总步骤数和文本长度有界。计划用于保持长任务方向、事件投影和恢复后的工作状态；它不阻塞执行、不要求用户审批、不引入 DAG、依赖图、优先级或子任务调度。
- **可审计 Model View 快照**：完整 EventLog / Action / Observation 继续作为权威历史；每次调用 LLM 前由现有上下文构造器生成不可变的模型视图快照，固定包含 system prompt、原始任务、项目指令、当前预算、当前 working plan、已应用 steering 与最近完整事务，并记录事件高水位、项目指令摘要、计划版本、已应用 steering ID、tool preset/schema 版本、视图摘要和裁剪统计。LLM 重试复用同一快照，运行中到达的新 steering 只进入下一次 action 边界，避免同一请求的输入悄然漂移。
- **完整事务与恢复一致性**：较旧事务只能按完整 API 轮次或完整 Action/Observation 事务处理，不能拆开 tool call/result。每次 LLM 调用前以及 M10 恢复审计时验证 Action/Observation 一一配对、Observation 唯一和无孤立 tool result；重启发现已记录 Action 但无 Observation 时必须以有界的 interrupted/cancelled 记录闭合并如实失败，不自动恢复旧 LLM 或 shell 进程。
- **确定性两级冷凝**：上下文压力下先把较旧、可重现的工具结果替换为结构化存根，保留工具名、配对 ID、状态、退出码、原始字节数、digest、截断信息和可选输出引用；仍超限时才整组移除最旧事务。稳定头部、项目指令、当前 working plan 和最新完整事务不得被拆分。第二轮不调用 LLM 生成摘要，不做向量数据库、repo map、语义检索或跨会话记忆。
- **有界且可恢复的工具输出**：事件与 Model View 均继续受大小上限约束；stdout/stderr 分别保留 head/tail 预览，不能由 stdout 吞掉全部 stderr 投影预算，并公开原始字节数、遗漏字节数和 digest。若原始输出仍在任务级硬上限内，可保存 task-scoped、不可伪造且随会话清理的 `output_ref`，供只读分页取回；不得把宿主路径、无界原始输出或潜在凭据写入事件。
- **action 边界 steering**：提供独立幂等 HTTP 命令，把一条有界用户补充排入当前 Agent Loop；只接受内部 phase 为 `running` 且尚未进入 finalizing 的任务，queued/preparing 明确拒绝为 `not_running`，cancelling/finalizing/terminal 分别按当前状态拒绝。已接受 steering 只在当前工具结束、下一次 LLM 调用前应用，并通过 SSE 报告 received / applied / rejected。若 steering 已在 `begin_finalize` 前被接受而在途 LLM 随后返回 `finish`，平台不得静默丢弃 steering：该 finish 必须被延迟/拒绝并闭合 Observation，再应用 steering 进入下一轮；`begin_finalize` 已成功后到达的 steering 明确拒绝为 finalizing。steering 不抢占运行中命令、不改变工具权限，token 计入原任务预算。现有 cancel 继续承担立即中断 LLM/工具并终止任务的语义，不新增 pause/resume。
- **确定性 stuck detection**：在既有连续相同指纹之外，检测重复错误类别、A-B 交替、连续未知/被拒工具、连续无工具调用和无状态进展。首次命中只允许一次结构化“改变策略”纠偏，再次命中按既有 dead-loop 终止原因收口；不引入 critic Agent 或额外模型调用。
- **Tool Preset 冻结与实验边界**：每个 run 冻结并记录 `tool_preset_id + tool_schema_version`，模型只看到当前 preset 允许的工具且顺序稳定。第二轮默认产品路径仍不承诺文件编辑工具；`bash-only` 与 `bash + read_file/edit_file`（或受限 patch）的逐模型单变量 A/B 是 M11 的正式 gated 实验，只有通过真实任务 gate 才能修改默认 preset。实验编辑工具必须具备 workspace 路径限制、symlink/越界拒绝、唯一旧内容匹配和基于最近读取 digest 的过时写入保护。
- **验证闭环复用 M8**：M11 不再建立第二套 verifier。Agent 的 `finish` 仍按 M8 冻结候选并验证；确定失败最多反馈一次结构化 Observation。working plan 或最终文本不能替代验证结果。

M11 不承诺：计划审批、复杂 workflow/DAG、通用 hooks/plugins/MCP、后台子任务、并行工具资源锁、多 Agent、路径级动态指令、LLM 生成的会话摘要、代码 RAG、无界输出存储、任意 checkpoint/rewind 或暂停后原地续跑。

## 7. Phase 2B/2C 产品方向

Phase 2B 的任务执行会话已经提升为第二轮首批；Phase 2C 的浏览器/Desktop 产品方向已确认，技术方案仍须通过独立 gate 后才能进入平台实现。M10 只交付单部署内可查询、可观察、可清理的执行会话，不等于批准完整分布式调度平台。

### 7.1 任务执行会话（Phase 2B / M10）

M10 把当前单进程并发执行器收敛为面向用户的最小 Cloud Agent 任务执行会话。首批产品语义：

- **一个 Task，一个 Execution Session**：Task 保存用户意图与输入；Execution Session 绑定一次确定的 provider/model、workspace source、sandbox/verifier 和版本元数据。第二轮不向用户暴露 Run/Attempt 选择或多会话编排。
- **可查询的任务会话**：任务、当前阶段、事件、取消请求、结果摘要、artifact 引用和清理状态写入持久存储或等价的单部署 durable store；控制面重启后已接受任务仍可查询，不得静默丢失或伪造成功。
- **简单 FIFO 与并发上限**：保留现有有界 FIFO、`max_concurrent_tasks`、`max_queued_tasks` 和 429 背压；每个任务创建独立 workspace/sandbox，不新增优先级、抢占、动态放置或资源优化算法。
- **确定性执行阶段**：内部阶段至少区分 `queued -> preparing -> running -> verifying -> finalizing -> terminal`。这些是平台投影，不是 LLM planning，也不向 Agent 授权额外工具。
- **取消、超时与清理**：queued、preparing、running、verifying、finalizing 各边界都检查取消和预算；终态前后继续遵守停止确认优先，sandbox/verifier/fetch 资源必须清理并可观察。
- **有限重启语义**：重启后任务可查询；queued 任务可继续排队，运行中任务不得自动伪造成功。第二轮不承诺恢复任意 LLM 对话、shell 进程或工作区中间点；是否从可信初始输入重新执行必须是明确的实现选择。
- **结果与审阅**：任务完成后可查询 Agent finish、verifier outcome、摘要、artifact 和 diff/文件入口；支持 SSE 断线后按事件游标继续读取，以及对已完成任务发起 follow-up。
- **内部可扩展边界**：保留 `run_id`/execution projection 的可选扩展点，但不在 M10 引入 Attempt、lease、fencing 或 capability matching 的公开契约。

M10 不承诺：PostgreSQL 专用队列、独立 Worker 进程、lease/heartbeat/fencing、多控制面 leader election、跨区域/跨云调度、自动扩缩容、租户配额、复杂优先级/公平性/抢占、远程 SandboxBackend、通用 checkpoint、暂停后原地续跑或外部副作用 exactly-once。这些继续由 roadmap R1/R5 管理。

### 7.2 沙箱 Profile 分层（Phase 2C，对应 roadmap R4 → R5）

沙箱拆为四个明确层次，**不合并**：

1. `headless-code`：现有最小命令沙箱（MVP 默认，不变）。
2. `headless-browser`：脚本化浏览器自动化，无显示通道、无用户接管；一次性任务，Agent 通过 CDP 驱动，无实时观察需求。
3. `interactive-browser`：**浏览器场景生产主线**。容器内仅 Chrome（`--headless=new` 或 Xvfb + headed）+ 一个 CDP 出口，**无桌面环境、无窗口管理器、无远程桌面服务**。Agent 通过 CDP/DOM/Accessibility/扩展做协议级精细控制（不依赖视觉）；用户观察与接管走 CDP `Page.startScreencast` 截帧到 Xirang 前端 Canvas，接管时前端事件转 CDP `Input.dispatch*`。Agent 与用户指向同一 Chrome 会话。
4. `interactive-desktop`：**兼容 profile**，仅用于浏览器**以外**的真实 Linux GUI 程序（如需窗口管理的桌面应用）。基础 Linux + KasmVNC + 轻量 WM + Chrome + 认证显示通道；Agent 与用户共享同一 Chrome/桌面会话，用户可观察、请求接管并归还控制权。不作为浏览器任务的默认路径。

**R4 受控网络出口（域名/方法/流量/下载类型/调用预算、DNS/IP 防绕过、下载限制、凭据代理）必须先于 `headless-browser`、`interactive-browser` 与 `interactive-desktop`。** 桌面 profile 不应默认承担浏览器任务的资源成本——**浏览器任务默认走 `interactive-browser`**，只有必须真实 GUI（浏览器以外的桌面程序）或整屏捕获的任务才使用 `interactive-desktop`。

**已裁定的 Phase 2 产品边界**：

- **浏览器主线是 `interactive-browser`（无桌面）**：Agent 用 CDP/DOM/扩展做精细控制，人看的 UI 由前端经 CDP screencast 渲染；容器里没有桌面/WM/VNC/nginx/s6。桌面层是 Webtop 一切安全失败与 Hyprland 撞墙的来源，浏览器场景不引入。
- **同一 Chrome 会话**：`interactive-browser` 与 `interactive-desktop` 的 Agent 自动化通道和用户观察/接管必须指向同一 Chrome 会话；断线重连不得创建第二个浏览器状态。
- **CDP 端点不裸暴露**：Chrome 只监听任务网络命名空间的 loopback；Browser-1 的受信 Broker sidecar 与其共享 netns，Broker 外部入口只绑定宿主 loopback 随机端口并经控制面反向代理。UI/Agent 不得直连 CDP；CDP 等价于浏览器级 root。
- **浏览器任务默认无网络**：默认拒绝一切出口；仅通过 R4 受控出口白名单开放明确目标；云元数据、宿主、私网地址始终不可达；LLM/API 凭据不进入浏览器 profile 或沙箱。
- **按任务选择 profile**：新 profile 不替换现有 `headless-code`；浏览器任务默认 `interactive-browser`，只有必须浏览器以外的真实 GUI 或用户接管整个桌面的任务才使用 `interactive-desktop`。
- **profile 状态隔离**：`/config` 是 Chrome profile（含 cookie/localStorage/登录态）与会话持久状态所在。Xirang 使用任务级 managed volume，不允许任意宿主 bind mount；同一任务恢复可以复用，跨任务不得复用，任一任务终态均删除并验证零残留。
- **资源独立定标**：显式设置 `/dev/shm`，在真实页面、多标签、崩溃恢复场景中测量后冻结默认值；官方示例值不是未经验证即可采用的产品默认。
- **实现受 gate 约束**：CDP transport、控制权 lease/epoch、断线所有权、超时、预算与资源默认值不得从竞品界面推断，须以 `docs/design-phase2.md` 和 `docs/ui-design-phase2.md` 的原型验收为准。

原型验收目标详见 `docs/design-phase2.md` P-SANDBOX 与 `docs/ui-design-phase2.md` Gate Browser-0/Desktop-0/1（原型先行、故障注入、无残留）。

## 8. UI Track（Cloud Agent 任务工作台）

UI 与 Gate 0 / 2A 并行推进，不阻塞底层运行时演进，但它是 Phase 2 的一等产品能力，而不是附属展示层。UI Track 承诺一个可操作、可观察、可恢复的 **Cloud Agent 任务工作台**：

- 支持任务创建、取消、任务句柄恢复、SSE 断线重连、产物下载和对后端限制的诚实提示。
- 使用 `Task/Snapshot/Event Adapter → Normalized UI Store → Workbench Views`，不在浏览器复制第二套 TaskStore 或任务状态机。
- 以 `tool_call_id` 组织 Action/Observation 因果投影，不依赖相邻事件；事件缺口、重复、冲突和 schema 错误必须可诊断。
- 如实呈现三层结果分离：平台终态 / Agent 声明完成 / verifier 结果。明确“`succeeded` ≠ 结果客观正确”。
- 提供 `Files / Diff / Terminal / Browser / Artifacts` 工作区视图框架。首批 `Files/Editor` 只读展示成功终态的 `workspace.zip`，`Terminal` 只读投影工具事件；现有 API 没有运行中工作区读取或权威 diff 数据，因此 `Diff` 在对应后端契约落地前保持明确禁用态。Browser/Desktop 同样受独立 gate 约束。
- 对 `interactive-browser`（及兼容的 `interactive-desktop`）显示连接状态、当前控制者、接管/归还、网络策略与断线状态；浏览器/Desktop 画面不得冒充 verifier。
- 诚实边界：UI-0/UI-1 不得提前虚构尚未实现的持久历史或跨重启恢复；M10/M11 通过后由 U2 消费权威 Execution Session、working plan、steering、结果和清理投影。账户/RBAC、交互式 shell、计划审批、抢占式 steering 和通用 HITL 继续不承诺。
- 实时通道：SSE + `Last-Event-ID`（见下）。

技术选型与复用边界以 `docs/ui-design-phase2.md` 为准：第一版锁定 React 19 / React Router 7 / Zustand / TanStack Query / Monaco / xterm.js / Vitest / Playwright，并根据 Xirang 产品概念，从固定提交的 OpenHands Agent Canvas **选择性提取**低耦合 UI island 与布局基础件，不要求继承其页面构图。不得采用其 Runtime、Agent Server、Socket.IO、任务状态机或 Automation 领域模型。

`调研报告/` 下的前端设计规范继续作为视觉、组件与交互输入；其中 working plan 与 action 边界 steering 只按 M11 的窄契约进入 U2，计划审批、抢占式 steering 和 HITL 仍由本规格明确留在 Experimental Track。

**实时通道裁定**：MVP 的 SSE + `Last-Event-ID` 继续使用。M11 steering 采用“SSE 事件流 + 独立幂等 HTTP 命令接口”，不因竞品使用 WebSocket 而替换；未来 approval 同样沿用该边界。仅当延迟、双向高频交互或断线恢复复杂度经实验证明为真实瓶颈时才评估 WebSocket。

## 9. 已冻结默认值与后续 gate 问题

第二轮首批开发采用以下默认值：

1. verifier 最多驱动 **1 次**额外纠偏；额外调用仍受原任务迭代/token/墙钟预算约束，并增加 `verify_retry_token_cap=20_000` 的更小上限。该值是可配置的实验默认，不是长期计费承诺。
2. 用户接管 Browser/Desktop 时墙钟预算继续计算，不提供免费暂停。
3. 第一版保持单一可信用户、控制面同源 UI、终态 artifact-backed Files/Editor 只读；运行中工作区读取、权威 Diff、跨域认证、多租户和用户直接编辑工作区延期。
4. Browser/Desktop 用户断线不得把控制权静默交还 Agent。Browser-1/Desktop-1 必须先验证“同用户重连或任务取消/租约到期”的恢复策略；该问题不阻塞 Gate 0、2A、UI-0 或 UI-1。
5. 首批受控出口目标域、凭据代理和下载类型由 Browser-1 单独立项，不在无真实场景时预设白名单。
6. 供应商侧工具协议拒绝（§6）最多驱动 **2 次**纠偏。被拒绝的请求不返回 usage，因此该上限不能由迭代或 token 预算替代；墙钟预算继续生效，上限耗尽按既有 `llm_error` 收口。该值是可配置的实验默认，不是长期计费承诺。

M11 的 working plan 和 action 边界 steering 只按 §6.1 的窄契约放行；任何超出该边界的 planning、steering 和 HITL 不因 M10 提供任务会话与事件边界就自动晋级，仍须各自通过真实场景与独立 gate。

## 10. Phase 2 能力裁定（截至 2026-07-30）

基于 `campaign/REPORT.md` 真实证据与四层沙箱结构，对候选能力逐项裁定其是否进入 Phase 2 实现范围。**原则不变：必须有已验证的运行瓶颈或明确用户场景，不因参考项目采用或临时点名而晋级。**

| 能力 | 裁定 | 依据 |
|------|------|------|
| **Provider/Model 准入清单** | **晋级 Phase 2A 首批实现** | R7 部分触发；77 行真实测试，仅 `qwen3.7-flash` 达 Stage 2 gate；当前 `config.py` 单组全局布尔无法表达按模型准入 |
| **调用身份与版本化 trace** | **晋级 Gate 0 首批实现** | Action/Observation 关联缺少 action 侧 ID，A/B 缺少 harness/schema/provider 版本维度 |
| **受限 verifier** | **晋级 Phase 2A 首批实现** | 真实存在 `succeeded` 但产物错误；失败反馈、预算与失败关闭语义已冻结 |
| **任务执行会话（M10）** | **晋级 Phase 2B 首批实现** | 当前 `asyncio.Queue`、`_entries`、事件序号和清理重试均驻留单进程内存；并发、背压、取消和回收已有证据，M10 补统一的任务会话、事件/结果投影和单部署重启后的可查询语义 |
| **Agent Capability Core（M11）** | **晋级 Phase 2A 首批实现** | 多个独立公开产品与开源实现共同采用项目指令、轻量计划、不可变模型视图、完整事务、分层输出治理、恢复一致性、stuck 检测和 action 边界 steering；现有 Xirang 已具备调用配对、输出硬上限、取消和 verifier 基础，增量可保持单 Agent、确定性和可测 |
| **UI-0 / UI-1 工作台** | **晋级并行首批实现** | 现有 REST/SSE 足以交付真实 MVP 工作台；Agent Canvas 提取边界已有固定源码证据 |
| 工具协议与 ACI A/B（M7.1，治本主线，含 prompt/命名/schema/格式因子） | **晋级 Phase 2A 首批实现（治本主线）** | REPORT §5/§7bis 强证据（工具界面失败、13/13 供应商 400 拒绝），SWE-agent ACI（E-HARNESS-001）证明工具接口显著影响成功率；§7quater 指出 prompt 因果未拆分。这是唯一同时具备论文与四模型实测双重指向的根因干预，直接作用于真实成功率，排序先于 M7.5 兜底。文件编辑工具改变默认 preset 仍属 M11 gated 实验 |
| **Responses Transport（M7R）** | **晋级 Phase 2A 首批实现** | OpenAI 官方推荐新项目使用 Responses；Groq、百炼和 OpenRouter 已提供 Responses 端点，但 `store`、`previous_response_id` 等能力明显分化。采用显式 profile + 无状态 typed Items 重放可扩展模型接入，同时不引入自动路由或运行中降级 |
| 外部工具代理（MCP / R4） | **维持 roadmap R4** | 无「离线工作区无法覆盖」证据；且它是浏览器 profile 的前置，须先做受控网络出口设计（见 §7.2、`design-phase2.md` P-SANDBOX-2） |
| 高级上下文与记忆（R6） | **维持 roadmap R6 + Experimental Track** | M11 只规范化既有 Model View 并保留当前 plan；LLM 摘要、检索和跨会话记忆仍无 Xirang 长任务收益证据 |
| Planning | **轻量 working plan 晋级 M11；计划审批仍为 Experimental** | `update_plan` 是模型工作状态，不是执行前审批或工作流 DAG；`awaiting_plan_review` 仍无授权 |
| Steering | **action 边界 steering 晋级 M11；抢占式/后台 steering 仍为 Experimental** | 当前工具结束后注入可复用既有事件、预算和 cancel 不变量；抢占运行中工具、pause/resume 与后台任务需要独立协议和证据 |
| HITL | **维持 Experimental Track，已裁定暂缓** | 无确定的需审批真实场景 |

**结论**：第二轮首批开发范围是 **Gate 0 Trace + Provider/Model Profile + 工具协议与 ACI A/B（M7.1，治本主线）+ Responses Transport（M7R）+ 供应商侧工具协议纠偏（M7.5，兜底）+ 受限 verifier + 公开 Git 工作区来源（M9）+ 任务执行会话（M10）+ Agent Capability Core（M11）+ UI-0/UI-1**。**Phase 2A 内部排序以成功率为准则**：M7.1 用同模型单变量 A/B 修正 prompt/命名/schema/provider 格式这一最直接的根因，先于 M7.5；M7.5 只在残余供应商 400 拒绝上做有界纠偏兜底，收益随 M7.1 递减是预期结果。文件编辑工具改变默认 preset 仍属 M11 gated 实验，不在 M7.1 首批默认路径。M7R 只交付 Run 前冻结的 Chat Completions / Responses transport、无状态 typed Items 重放和统一工具调用语义，不交付运行中 fallback、服务端会话或自动路由。M11 只增强单 Agent 的项目指令、working plan、可审计 Model View、完整事务、确定性冷凝、可恢复输出、stuck detection 和 action 边界 steering；Tool Preset 文件编辑能力仍须逐模型 A/B 后才能改变默认产品路径。M10 与 M8/M9/M11 共享任务阶段、事件和结果投影，但不作为复杂分布式调度前置。M9 必须先通过 clone egress gate；Browser/Desktop 保持已批准但 gated。通用外部工具、高级上下文/记忆、计划审批、抢占式 steering、HITL、多 Agent、复杂分布式调度和自动模型路由继续延期。

## 11. 基础设施审计裁定（第 4 轮，2026-07-28）

一轮"常识性与最佳实践"审计提出 8 项候选。逐项裁定归属，原则不变：真缺口按依赖关系落到正确阶段，触发未到者不因竞品有而预先引入。

| 审计项 | 裁定 | 归属 / 理由 |
|------|------|------|
| **工作区版本历史 + Checkpoint** | **真缺口，拆分处理** | M10 只保证 Task/Execution Session 元数据、初始输入和候选/产物引用耐久；M8 实现 verifier 所需初始/候选快照。通用逐行动历史、回退和中间点续跑继续留 roadmap，且不得信任 Agent 可写 `.git` 作为平台账本 |
| **CDP Broker token 生成/轮换/过期** | **真空白，已补** | 不依赖任何前置。已补入 `design-phase2.md` P-SANDBOX-6：task 作用域 bearer token、随 `control_epoch` 轮换、断线/取消失效、不落 URL/日志/profile |
| **成本估算可见性** | **纳入候选（轻量，可进 UI Track）** | 贴合已有 usage payload：按 provider/model 公开定价给 `cost_estimate` 估算（非精确计费），帮用户判断"值不值得跑"。作为 UI Track 可选增强，不阻塞首批 |
| **任务元数据（task_name/tags/摘要）** | **纳入候选（轻量，前端本地索引）** | UUID4 不可读，用户难在大量任务中检索。可选 `task_name`/`tags`/`created_at`/摘要，优先做前端本地索引，不改后端任务契约 |
| **verifier 沙箱外部凭据（私有 PyPI 等）** | **维持 roadmap R4** | 属受控网络出口 + 凭据代理范畴，触发未到；与外部工具代理同批 |
| **健康检查 / Prometheus / 告警 / 分布式 tracing** | **分层处理** | M10 必须提供队列深度、排队等待、各 phase 耗时、取消/超时、清理结果和终态计数等基础指标接口；Prometheus 部署、分布式 tracing 后端和告警平台仍留 roadmap。trace context 可在 Gate 0 版本化 trace 中预留字段 |
| **环境声明（预装依赖保证可复现）** | **维持 roadmap 候选** | 合理但触发未到；当前 Agent 自行 `pip install`，未出现"非确定性依赖影响真实任务"证据 |
| **工作区行为护栏（禁删 .git / 禁改无关文件 / 无关命令）** | **部分已存在，其余不做** | 连续无效命令熔断 MVP 已有。文件级白名单与“沙箱即防线、不做命令白名单”冲突，不引入；平台可信 snapshot/manifest 位于 Agent 不可写边界，Agent 可写 `.git` 不作为审计账本 |

**一句话**：任务执行会话、阶段/事件/结果投影和有限重启语义进入 M10；租约/fencing、逐行动版本历史和中间 checkpoint 仍延期。Broker token 已补，成本/元数据轻量候选不阻塞首批，其余能力继续按证据 gate 管理。

### 11.1 第二轮基础性审计裁定（2026-07-29）

第二轮审计从基础设施工程视角提出 7 项。任务输入契约已统一落到 §5/§12 与 `design-phase2.md` P-TASK，避免 verifier、API 与 UI 各自发明字段。

| 审计项 | 裁定 | 归属 / 理由 |
|------|------|------|
| **任务定义契约**（`expected_artifacts` / verifier 声明 / `protected_paths`） | **真缺口，已落地** | 是 §5 受限 verifier 的**前置输入契约**，且是 `succeeded` 但产物错误的结构性根因之一。见 §12.1 与 P-TASK-1，进第二轮首批 |
| **工作区初始化 git clone 源** | **真缺口，已落地** | 沙箱已预装 git 但设计未定义如何使用；真实场景多为 clone 仓库。见 §12.1 与 P-TASK-1，进首批；私有仓库依赖 R4，未接入前只支持匿名来源 |
| **结构化产出**（manifest / 变更摘要 / diff / 操作清单） | **真缺口，分层落地** | M8 可复用可信初始/候选快照生成 manifest 与摘要；M10 持久关联 Execution Session 与候选/产物 digest。完整文本 diff 需独立读取/敏感数据契约，逐行动 history/checkpoint 继续延期 |
| **工作区版本管控** | **重复项，已存在** | 与上一轮裁定的同一能力，已写入 `design-phase2.md` P-SESSION-7，不重复新增条款；平台账本不信任 Agent 可写 `.git` |
| **Provider health 探针 + 任务创建时 key 预检** | **纳入候选（轻量部分）** | 创建时预检 key/配额可避免运行到超时才失败，轻量合理，作 P-PROVIDER 后续增强；但**可配置降级策略 = 自动模型路由，§10 已裁定延期**，不纳入 |
| **用户可读诊断**（`diagnosis_summary` / `suggested_action`） | **纳入候选（轻量）** | `llm_error` 等 termination_reason 对终端用户不可读。补面向用户的诊断摘要与建议动作，贴合已有终止原因，不改公开状态；作 UI Track/Gate 0 可选增强 |
| **工具系统可扩展性**（registry / versioning / capability） | **静态 preset/version 进入 M11；通用 registry/capability matching 延期** | 每个 run 冻结 `tool_preset_id + tool_schema_version` 是可审计 A/B 的必要条件；但动态插件注册、运行时热装载、工具能力匹配和通用扩展框架没有当前需求证据，仍不得预先建设 |

**一句话**：任务契约和 git 源已批准，结构化产出按 snapshot 原语、文本 diff、耐久 history 分层；M11 只冻结静态 Tool Preset 与版本，health 预检、可读诊断及通用工具 registry/capability matching 继续按证据晋级。

## 12. 任务输入 / 输出契约（Phase 2 已批准目标）

当前 MVP 输入是“自然语言指令 + 可选工作区 ZIP”，输出是成功任务的工作区 ZIP。Phase 2 在保持兼容的前提下增加显式 Git 工作区来源和 §5 `verification` 声明，使平台不再只靠 Agent 自行推断完成条件。

### 12.1 输入契约

在现有「自然语言指令 + 可选工作区」之上，允许任务**可选**声明：

- **工作区来源**：除现有 ZIP 上传外，支持 `workspace_source={type: git, url, ref?, depth?}`；上传 `workspace` 与 Git source 互斥。Git 来源已批准，但必须经 `design-phase2.md` P-TASK 的受控 clone egress gate，不得给主任务沙箱临时开放任意公网。
- **验收声明**：统一使用 §5 的 `verification` 字段；不再定义第二套 `acceptance`/`expected_content` 别名。
- **环境声明**：Deferred，第一版 API 不接收占位字段。

全部字段**可选**：不声明时行为与当前一致（自然语言 + 空/快照工作区 + 无 verifier），不破坏 MVP 契约。

### 12.2 输出契约

ZIP 仍是权威产物。后续可补充**结构化产出投影**：变更摘要、文件 manifest/SHA-256 与测试结果摘要。

- manifest 与初始/候选摘要复用 M8 可信 snapshot/diff 原语，并由 M10 持久绑定到 Execution Session；完整文本 diff 需要独立读取与敏感数据契约，逐行动 history/checkpoint 继续延期。
- 不把完整测试输出或潜在敏感文件内容无界写入事件（延续 §5 查询契约约束）。

### 12.3 边界与状态

- 已批准：Git source 作为可选来源、§5 `verification` 声明；两者都不改变 ZIP/空工作区的默认兼容路径。
- 已裁定的第一版 Git 边界：只接受公开、匿名、HTTPS 来源；主任务沙箱继续无网，clone 由短生命周期 fetch 沙箱经配置的受控出口完成；任务内可保留 `.git` 供 Agent 使用，但平台不信任它，verifier 副本和最终 `workspace.zip` 均排除 `.git`。
- M9-0 必须先证明：URL/重定向/DNS-IP 防绕过、出口 allowlist、大小/超时/取消、fetch 沙箱清理和无宿主执行。未配置合格出口时，该部署明确报告 Git source 不可用，不得降级为宿主 clone 或给主任务沙箱放网。
- 未配置合格出口时，同步返回 `503 workspace_source_unavailable`；请求已入队后的 clone/checkout/资源校验失败以任务 `failed/workspace_error` 收口，取消优先。两类错误不得在 UI 或指标中混为一类。
- 不承诺：自动推断验收声明、把 Git 作为默认来源、第一版环境声明、完整文本 diff 或耐久 history。
