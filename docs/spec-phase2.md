# Xirang 产品规格（Phase 2 · 已批准目标契约）

> **文档状态：Active Target / Approved for Implementation（2026-07-29）。**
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
| **Approved / Build now** | 已批准并进入第二轮开发，必须按验收 gate 实现 | Gate 0 Trace、Provider/Model Profile、受限 verifier、公开 Git 工作区来源（M9）、UI-0、UI-1 |
| **Approved / Gated** | 产品方向和安全边界已批准，但须先完成前置 PoC 或依赖 | UI-2、`interactive-browser`、`interactive-desktop` |
| **Experimental** | 只允许隔离实验，不得进入默认产品路径 | 工具协议 A/B、上下文 A/B、planning、steering |
| **Deferred / Roadmap** | 当前不开发 | Phase 2B 持久化、多 Agent、通用 HITL、记忆、自动模型路由、多租户 |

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

由此，Phase 2 的核心能力形成两条相互支撑的主线：一条是**完成判定（verifier）、工具协议兼容性、调用身份可追踪、provider/model 准入、可靠性与调度、沙箱 profile 分层**；另一条是把这些能力如实投影为可操作、可解释的 **Cloud Agent 任务工作台**。planning、steering、通用 HITL 仍保持 Experimental Track，不因 UI 可表达就自动晋级。

## 3. Phase 2 阶段结构（按证据触发重排）

阶段编号表示能力分组与依赖先后；表中的 **Build now** 是第二轮首批交付范围，Gated/Experimental/Deferred 不是交付承诺。

| 阶段 | 状态 | 目标 | 触发证据 |
|---|---|---|---|
| **Gate 0 — Trace 与评测基线** | **Approved / Build now** | `tool_call_id`、轨迹版本、指标与可复现 fixture；不含运行时 verifier | R11 已触发；REPORT.md §7quater 指出调用配对未证和旧断言假阳性 |
| **Phase 2A — Agent Runtime & LLM** | **Approved / Build now** | provider/model 准入、受限 verifier、结构化错误反馈；工具协议与上下文只做 A/B | 四模型兼容性悬殊，且存在 `succeeded` 但产物错误 |
| **Workspace Source / Acceptance（M9）** | **Approved / Build now，先过 M9-0 egress gate** | 可选 Git source 与 §5 `verification` 输入，保持 ZIP/空工作区兼容 | 任务完成条件和仓库来源已裁定；Git clone 不能绕过默认无网与 R4 安全边界 |
| **Phase 2B — 可靠性与调度** | **Deferred / Roadmap** | 持久 TaskStore/EventLog、Worker 租约、重启恢复、资源感知调度 | 当前没有重启丢失影响真实用户的证据；并发已实现 |
| **Phase 2C — 沙箱 Profile 分层** | **Approved / Gated** | 受控网络先行；`interactive-browser` 为浏览器主线，`interactive-desktop` 为兼容 profile | 产品方向已确认；Browser-1/Desktop-1 仍需安全与故障 gate |
| **UI Track（并行）** | **UI-0/UI-1 Build now；其余 Gated** | Cloud Agent 任务工作台、因果执行投影、Workspace、三层完成状态和 Browser/Desktop 投影 | 现有 API/SSE、campaign 与 Agent Canvas 固定源码证据 |
| **Experimental Track（逐项晋级）** | **实验 / roadmap**（未批准） | planning、steering、HITL、多 Agent、记忆、计划/steering 摘要、模型路由/降级 | 均需真实模型实验后逐项晋级；无当前证据不进主线 |

> **关键订正（对第 2 轮草案）**：
> - **并发不是新能力**：调度器已按 `max_concurrent_tasks` 启动多 Worker（`backend/xirang/scheduler/scheduler.py:121`），真实 campaign 已验证并发隔离。Phase 2B 要做的是**资源感知调度、公平性、优先级、租约、尾延迟**，不是重复实现并行。
> - **Desktop 已进入 Phase 2 Approved / Gated 范围，但尚未成为平台能力**。R4 受控网络和 Browser/Desktop 故障 gate 必须先于可用标记。
> - **planning / steering 为 Experimental Track**：它们不是本轮承诺，须各自用真实模型实验晋级。第 2 轮把它们写成“核心可用”是误判，已收回。

## 4. Gate 0 产品语义（Trace 与评测基线）

Gate 0 是后续比较的可信度前提：没有稳定调用身份和版本化轨迹，就无法诚实比较模型、harness 或 verifier。客观完成判定由 Phase 2A 提供。

Gate 0 承诺的产品语义：

- **调用身份可追踪**：平台为每个解析出的工具调用分配任务内唯一的 `tool_call_id` 作为事件因果键，并在 `agent.action.provider_tool_call_id` 中单独保留供应商原始 ID用于 LLM 协议回填。所有 `bash`、无效工具候选和 `finish` 都必须产生且仅产生一个同平台 ID 的 `tool.observation`。供应商 ID 缺失/空值或同一响应内重复时仍记录平台 ID 与错误 Observation，但不得执行工具或伪造回填 ID，任务按 `provider_protocol_error` 收口；跨轮重复由平台 ID 消歧。无工具调用的纠偏事件两个 ID 均为 `null`，不伪造 Observation。
- **完成判定与平台收口分离**：产品对外必须能区分三层结果——(1) 平台终态（`succeeded`/`failed`/`limit_exceeded`/`cancelled`）；(2) Agent 声明完成（`finish`）；(3) 产物验证结果（verifier 通过/失败/未运行）。三者不得互相冒充。
- **分层指标可采集**：成功率、合法终态率、预算遵守率、Action/Observation 配对率、容器残留率、状态错误率，以及 prompt/completion tokens、墙钟 P50/P95、重试次数、429 比例。
- **版本化 trace**：harness 版本、system prompt 版本、tool schema 版本、provider、model 版本共同进入任务轨迹，使跨版本对比可复现。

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
- **工具协议兼容性**：针对 REPORT.md 暴露的工具调用格式失败（`apply_patch` 幻觉、畸形工具名、`<function=>` 文本格式），Phase 2A 对 system prompt、工具命名、工具 schema、是否提供受限 patch 工具、provider 侧格式兼容进行**同模型 A/B 实验**，用证据决定干预，而非直接放宽平台校验或私改核心提示。
- **工具错误结构化反馈**：工具调用被供应商拒绝（如 `tool_use_failed`）或参数非法时，反馈给 Agent 的观察必须结构化、可用于纠偏（区分“供应商在请求进入平台前拒绝”与“平台本地校验拒绝”两类）。
- **错误分类分离**：`429`（供应商负载/限流）与模型能力错误必须分离统计，不得把限流当作模型不达标（REPORT.md §7quater 证明节流前后成功率差异显著）。
- **不引入**：LiteLLM、复杂多模型路由、自动降级——这些进 Experimental Track，先解决已证明的兼容性问题，不预先引入编排框架（对齐 roadmap R7 触发条件）。

## 7. Phase 2B/2C 产品方向

Phase 2B 已延期到 roadmap；Phase 2C 的浏览器/Desktop 产品方向已确认，规范性目标在本节定义，技术方案仍须通过独立 gate 后才能进入平台实现。

### 7.1 可靠性与调度（Phase 2B，对应 roadmap R1）

方向：持久 TaskStore/EventLog、Worker 租约、控制面重启后对“received 但未 consumed”状态的恢复、资源感知调度（公平性/优先级/租约/尾延迟）、容量基准。触发：内存状态丢失影响真实任务，或需跨进程/跨节点运行。**注意**：这是在“并发已实现”之上补可靠性与资源治理，不是重新实现并行。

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
- 诚实边界：不虚构后端不具备的任务列表、持久历史、跨重启恢复、账户/RBAC、交互式 shell、planning、steering 或通用 HITL。
- 实时通道：SSE + `Last-Event-ID`（见下）。

技术选型与复用边界以 `docs/ui-design-phase2.md` 为准：第一版锁定 React 19 / React Router 7 / Zustand / TanStack Query / Monaco / xterm.js / Vitest / Playwright，并根据 Xirang 产品概念，从固定提交的 OpenHands Agent Canvas **选择性提取**低耦合 UI island 与布局基础件，不要求继承其页面构图。不得采用其 Runtime、Agent Server、Socket.IO、任务状态机或 Automation 领域模型。

`调研报告/` 下的前端设计规范继续作为视觉、组件与交互输入；其中 steering/planning/HITL 的“核心可用”表述由本规格明确降级为 Experimental Track，不再作为待确认问题。

**实时通道裁定**：MVP 的 SSE + `Last-Event-ID` 继续使用。任何交互式命令（未来 steering/approval）第一版采用“SSE 事件流 + 独立幂等 HTTP 命令接口”，不因竞品使用 WebSocket 而替换；仅当延迟/双向低延迟/断线恢复复杂度经实验证明为真实瓶颈时才评估 WebSocket。

## 9. 已冻结默认值与后续 gate 问题

第二轮首批开发采用以下默认值：

1. verifier 最多驱动 **1 次**额外纠偏；额外调用仍受原任务迭代/token/墙钟预算约束，并增加 `verify_retry_token_cap=20_000` 的更小上限。该值是可配置的实验默认，不是长期计费承诺。
2. 用户接管 Browser/Desktop 时墙钟预算继续计算，不提供免费暂停。
3. 第一版保持单一可信用户、控制面同源 UI、终态 artifact-backed Files/Editor 只读；运行中工作区读取、权威 Diff、跨域认证、多租户和用户直接编辑工作区延期。
4. Browser/Desktop 用户断线不得把控制权静默交还 Agent。Browser-1/Desktop-1 必须先验证“同用户重连或任务取消/租约到期”的恢复策略；该问题不阻塞 Gate 0、2A、UI-0 或 UI-1。
5. 首批受控出口目标域、凭据代理和下载类型由 Browser-1 单独立项，不在无真实场景时预设白名单。

planning、steering、HITL 和 Phase 2B 的问题只在对应实验/阶段启动前裁定，不再阻塞第二轮首批开发。

## 10. Phase 2 能力裁定（截至 2026-07-29）

基于 `campaign/REPORT.md` 真实证据与四层沙箱结构，对候选能力逐项裁定其是否进入 Phase 2 实现范围。**原则不变：必须有已验证的运行瓶颈或明确用户场景，不因参考项目采用或临时点名而晋级。**

| 能力 | 裁定 | 依据 |
|------|------|------|
| **Provider/Model 准入清单** | **晋级 Phase 2A 首批实现** | R7 部分触发；77 行真实测试，仅 `qwen3.7-flash` 达 Stage 2 gate；当前 `config.py` 单组全局布尔无法表达按模型准入 |
| **调用身份与版本化 trace** | **晋级 Gate 0 首批实现** | Action/Observation 关联缺少 action 侧 ID，A/B 缺少 harness/schema/provider 版本维度 |
| **受限 verifier** | **晋级 Phase 2A 首批实现** | 真实存在 `succeeded` 但产物错误；失败反馈、预算与失败关闭语义已冻结 |
| **UI-0 / UI-1 工作台** | **晋级并行首批实现** | 现有 REST/SSE 足以交付真实 MVP 工作台；Agent Canvas 提取边界已有固定源码证据 |
| 工具协议 A/B（含受限 patch 工具） | **维持 Phase 2A 实验对象**（非契约） | REPORT §5/§7bis 强证据（工具界面失败），但结论是「先 A/B 定 prompt/命名/schema 因果」，§7quater 指出 prompt 因果未拆分 |
| Responses API 适配器 | **维持 roadmap R7** | 单 Chat Completions 对四模型协议装配全通过，无「无法满足」硬缺口 |
| 外部工具代理（MCP / R4） | **维持 roadmap R4** | 无「离线工作区无法覆盖」证据；且它是浏览器 profile 的前置，须先做受控网络出口设计（见 §7.2、`design-phase2.md` P-SANDBOX-2） |
| 记忆（R6） | **维持 roadmap R6 + Experimental Track** | 零证据；长上下文场景受供应商配额限制尚未测到，谈不上「稳定丢失关键事实」 |
| Planning | **维持 Experimental Track**（可观察投影可先行） | 无证据；强制确认 `awaiting_plan_review` 无授权 |
| Steering | **维持 Experimental Track，被 Phase 2B 硬卡** | 依赖 P-RELIABILITY-2 持久化/命令路由架构，该层未获批 |
| HITL | **维持 Experimental Track，已裁定暂缓** | 无确定的需审批真实场景 |

**结论**：第二轮首批开发范围是 **Gate 0 Trace + Provider/Model Profile + 受限 verifier + 公开 Git 工作区来源（M9）+ UI-0/UI-1**。M9 必须先通过 clone egress gate；Browser/Desktop 保持已批准但 gated，Phase 2B 与 Experimental Track 不进入首批。Responses API、通用外部工具、记忆、steering、HITL 和自动模型路由继续延期。

## 11. 基础设施审计裁定（第 4 轮，2026-07-28）

一轮"常识性与最佳实践"审计提出 8 项候选。逐项裁定归属，原则不变：真缺口按依赖关系落到正确阶段，触发未到者不因竞品有而预先引入。

| 审计项 | 裁定 | 归属 / 理由 |
|------|------|------|
| **工作区版本历史 + Checkpoint** | **真缺口，拆分处理** | MVP 的 `/workspace` 已跨命令持续，缺的是平台可信 diff/历史/回退与跨重启恢复。M8 只实现 verifier 所需初始/候选快照；通用逐行动历史和耐久 checkpoint 留 Phase 2B，且不得信任 Agent 可写 `.git` 作为平台账本 |
| **CDP Broker token 生成/轮换/过期** | **真空白，已补** | 不依赖任何前置。已补入 `design-phase2.md` P-SANDBOX-6：task 作用域 bearer token、随 `control_epoch` 轮换、断线/取消失效、不落 URL/日志/profile |
| **成本估算可见性** | **纳入候选（轻量，可进 UI Track）** | 贴合已有 usage payload：按 provider/model 公开定价给 `cost_estimate` 估算（非精确计费），帮用户判断"值不值得跑"。作为 UI Track 可选增强，不阻塞首批 |
| **任务元数据（task_name/tags/摘要）** | **纳入候选（轻量，前端本地索引）** | UUID4 不可读，用户难在大量任务中检索。可选 `task_name`/`tags`/`created_at`/摘要，优先做前端本地索引，不改后端任务契约 |
| **verifier 沙箱外部凭据（私有 PyPI 等）** | **维持 roadmap R4** | 属受控网络出口 + 凭据代理范畴，触发未到；与外部工具代理同批 |
| **健康检查 / Prometheus / 告警 / 分布式 tracing** | **维持 roadmap（R1/2B 触发）** | 合理运维需求，但单控制面尚未出现运维瓶颈；现在引入 Prometheus 属预先引入框架，违反"不预先引入编排框架"。trace context 传播可在 Gate 0 版本化 trace 中预留字段 |
| **环境声明（预装依赖保证可复现）** | **维持 roadmap 候选** | 合理但触发未到；当前 Agent 自行 `pip install`，未出现"非确定性依赖影响真实任务"证据 |
| **工作区行为护栏（禁删 .git / 禁改无关文件 / 无关命令）** | **部分已存在，其余不做** | 连续无效命令熔断 MVP 已有。文件级白名单与“沙箱即防线、不做命令白名单”冲突，不引入；平台可信 snapshot/manifest 位于 Agent 不可写边界，Agent 可写 `.git` 不作为审计账本 |

**一句话**：8 项里，1 项（版本历史/Checkpoint）是真缺口但依赖 Phase 2B、已正确落位；1 项（Broker token）是真空白已补；2 项（成本/元数据）轻量纳入候选；其余 4 项触发未到或与既定安全语义冲突，维持 roadmap，不预先引入。这里讨论的平台版本历史不等于 §12 已批准的 Git 工作区来源。

### 11.1 第二轮基础性审计裁定（2026-07-29）

第二轮审计从基础设施工程视角提出 7 项。任务输入契约已统一落到 §5/§12 与 `design-phase2.md` P-TASK，避免 verifier、API 与 UI 各自发明字段。

| 审计项 | 裁定 | 归属 / 理由 |
|------|------|------|
| **任务定义契约**（`expected_artifacts` / verifier 声明 / `protected_paths`） | **真缺口，已落地** | 是 §5 受限 verifier 的**前置输入契约**，且是 `succeeded` 但产物错误的结构性根因之一。见 §12.1 与 P-TASK-1，进第二轮首批 |
| **工作区初始化 git clone 源** | **真缺口，已落地** | 沙箱已预装 git 但设计未定义如何使用；真实场景多为 clone 仓库。见 §12.1 与 P-TASK-1，进首批；私有仓库依赖 R4，未接入前只支持匿名来源 |
| **结构化产出**（manifest / 变更摘要 / diff / 操作清单） | **真缺口，分层落地** | M8 可复用可信初始/候选快照生成 manifest 与摘要；完整文本 diff 需独立读取/敏感数据契约，逐行动 history/checkpoint 随 Phase 2B |
| **工作区版本管控** | **重复项，已存在** | 与上一轮裁定的同一能力，已写入 `design-phase2.md` P-RELIABILITY-4，不重复新增条款；平台账本不信任 Agent 可写 `.git` |
| **Provider health 探针 + 任务创建时 key 预检** | **纳入候选（轻量部分）** | 创建时预检 key/配额可避免运行到超时才失败，轻量合理，作 P-PROVIDER 后续增强；但**可配置降级策略 = 自动模型路由，§10 已裁定延期**，不纳入 |
| **用户可读诊断**（`diagnosis_summary` / `suggested_action`） | **纳入候选（轻量）** | `llm_error` 等 termination_reason 对终端用户不可读。补面向用户的诊断摘要与建议动作，贴合已有终止原因，不改公开状态；作 UI Track/Gate 0 可选增强 |
| **工具系统可扩展性**（registry / versioning / capability） | **维持延期** | 合理架构预留，但工具协议 A/B（是否加受限 patch 工具）结论未出；在未知需求上先建注册框架属预先抽象，违反"不预先引入框架"。等 A/B 结论再定接口 |

**一句话**：任务契约和 git 源已批准，结构化产出按 snapshot 原语、文本 diff、耐久 history 分层；health 预检与可读诊断仍是候选，工具 registry 等 A/B 结论后再定。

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

- manifest 与初始/候选摘要复用 M8 可信 snapshot/diff 原语；完整文本 diff 需要独立读取与敏感数据契约，逐行动 history/checkpoint 随 Phase 2B。
- 不把完整测试输出或潜在敏感文件内容无界写入事件（延续 §5 查询契约约束）。

### 12.3 边界与状态

- 已批准：Git source 作为可选来源、§5 `verification` 声明；两者都不改变 ZIP/空工作区的默认兼容路径。
- 已裁定的第一版 Git 边界：只接受公开、匿名、HTTPS 来源；主任务沙箱继续无网，clone 由短生命周期 fetch 沙箱经配置的受控出口完成；任务内可保留 `.git` 供 Agent 使用，但平台不信任它，verifier 副本和最终 `workspace.zip` 均排除 `.git`。
- M9-0 必须先证明：URL/重定向/DNS-IP 防绕过、出口 allowlist、大小/超时/取消、fetch 沙箱清理和无宿主执行。未配置合格出口时，该部署明确报告 Git source 不可用，不得降级为宿主 clone 或给主任务沙箱放网。
- 未配置合格出口时，同步返回 `503 workspace_source_unavailable`；请求已入队后的 clone/checkout/资源校验失败以任务 `failed/workspace_error` 收口，取消优先。两类错误不得在 UI 或指标中混为一类。
- 不承诺：自动推断验收声明、把 Git 作为默认来源、第一版环境声明、完整文本 diff 或耐久 history。
