# Xirang 产品规格（Phase 2 · 草案）

> **文档状态：Proposed / Draft（第 2 轮设计产出，已按第 3 轮审计重写）。本文件尚未获批，尚未进入实现，当前不具备 SSOT 效力。**
>
> 本文件是 Phase 2 阶段的产品规格草案。它在 `spec.md`（MVP / v1）之上提议 Phase 2 的产品范围、语义与验收方向，**不覆盖、不删除 MVP 已验收的能力与结论**。
>
> **SSOT 生命周期（关键治理约束）**：
> - 本文件当前为 **Proposed**，**不是** Active SSOT。在获批前，唯一生效的产品 SSOT 仍是 `spec.md`（MVP / v1）。本文件与 `spec.md` **不构成两个并列权威**：前者是待批提案，后者是当前唯一生效契约。
> - 获批路径：逐节评审 → 未决问题（§9）裁定 → 移除 “Proposed/Draft” 标记、标注 **Active（Phase 2 · vX）** 与批准日期 → 同时在 `spec.md` 顶部把对应条目改为“已被 Phase 2 取代，见本文件” → 使**任一主题在任一时刻只有一个 Active 权威来源**。
> - 单一权威原则：Phase 2 某能力获批后，`spec.md` 中对应条目降级为 **MVP / v1 历史基线**（保留但不再是当前范围来源），Phase 2 spec 对应条款成为当前 Active。绝不允许两份文件对同一主题长期并列有效。
>
> 阶段权威关系（当前）：
> - **当前生效**产品 SSOT：`spec.md`（MVP / v1）
> - **当前生效**技术 SSOT：`docs/design.md`（MVP / v1）
> - MVP / v1 历史实施计划：`docs/archive/implementation-plan-mvp-v1.md`
> - **待批提案**（Proposed）：本文件、`docs/design-phase2.md`、`docs/implementation-plan-v2.md`
> - 证据基础：`campaign/REPORT.md`（真实多供应商 LLM 测试）、`docs/phase2-evidence-matrix.md`（竞品与论文证据分级）
> - 未批准候选：`docs/roadmap.md`

## 0. SSOT 生命周期（文档状态与晋级路径）

本文件与 `docs/design-phase2.md`、`docs/implementation-plan-v2.md` 当前均为 **Proposed / Draft**，**不是 Active SSOT**，不与 `spec.md`、`docs/design.md`（MVP / v1，当前唯一 Active SSOT）长期并列为两个权威来源。

```text
Draft ──(每项能力经契约升级流程逐项批准)──▶ Active（该能力部分）
```

晋级规则（避免“两个权威来源长期并列”）：

1. 当前唯一 Active 产品 SSOT 仍是 `spec.md`；唯一 Active 技术 SSOT 仍是 `docs/design.md`。本文件与 `design-phase2.md` 获批前只是提案，不约束实现。
2. **按能力逐项晋级，而非整文件一次性生效**：某能力完成契约升级流程并获批后，其条款晋级 Active，并标注批准日期、批准范围与对应实验证据；未获批条款仍为 Draft。
3. **晋级即合并去重**：一项能力晋级 Active 后，其规范性契约以 Phase 2 文件为准；`spec.md` / `docs/design.md` 中被取代的 MVP 条目只保留“历史基线 + 指向 Phase 2 条款”的引用，不再重复描述。
4. **终局收敛**：Phase 2 主体能力批准完成后执行一次文档整合，使 Phase 2 文件成为 Active 主 SSOT，MVP 文件降为历史基线存档。

> 在本文件条款仍为 Draft 期间，实现必须以 `spec.md` / `docs/design.md` 为准。

## 1. 阶段治理原则

1. MVP（M0–M5）已实现并验收，其能力边界、契约与验收结论作为**历史基线**保留。Phase 2 在其之上扩展，不回退、不覆盖历史结论。
2. `spec.md` / `docs/design.md` 描述的是 **MVP 阶段性实现选择**，不是永久系统宪法。Phase 2 可以突破 MVP 能力边界，但只能经契约升级流程，不能跳过。
3. **证据优先**：Phase 2 的每一项能力都必须承接真实实验（`campaign/REPORT.md`）或独立证据（`docs/phase2-evidence-matrix.md`）暴露的问题，而非因竞品具备或愿景驱动而引入。无证据的能力留在 roadmap 或 Experimental Track，不写成承诺。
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

**阶段编号只表示能力分组与依赖先后，不表示交付承诺。** 每项能力都需真实场景、基线、实验指标和进入正式规格的条件。

| 阶段 | 状态 | 目标 | 触发证据 |
|---|---|---|---|
| **Gate 0 — 证据与可追踪** | **拟议范围（本轮待批准）** | 调用身份（`tool_call_id` 纳入 action 事件）、任务 verifier、分层指标、版本化 trace、可复现基线 | R11 已触发（正在比较模型与 harness）；REPORT.md §7quater 指出 Action/Observation 一一映射未证、旧断言假阳性 |
| **Phase 2A — Agent Runtime & LLM** | **拟议范围（本轮待批准）** | provider/model 准入清单、工具协议与命名 A/B、工具错误结构化反馈、完成判定（verifier-gated）、上下文测量 | R7 部分触发（四模型兼容性悬殊、0/8 pytest 失败）；REPORT.md §5/§7bis 工具界面失败 |
| **Phase 2B — 可靠性与调度** | **实验候选**（原型/设计先行，未批准） | 持久 TaskStore/EventLog、Worker 租约、重启恢复、资源感知调度、容量基准 | R1 属明确扩展边界；REPORT.md 误读订正：并发已实现，缺的是资源调度/租约/恢复 |
| **Phase 2C — 沙箱 Profile 分层** | **拟议产品范围，实施受 PoC gate 约束** | R4 受控网络出口先行 → `headless-browser` → `interactive-browser`（浏览器主线，无桌面，CDP 优先）→ `interactive-desktop`（兼容 profile，仅非浏览器 GUI）；共享 Chrome 会话、用户观察/接管/归还 | 用户已确认 browser-session（CDP）为浏览器主线、桌面降级为兼容 profile；具体 CDP transport、超时和资源方案须由原型与故障测试决定 |
| **UI Track（并行）** | **拟议产品范围，实施受 UI gate 约束** | Cloud Agent 任务工作台：任务创建与控制、因果时间线、Workspace 多视图、三层完成状态、模型/预算/网络/Desktop 可见性 | 现有 API/SSE、真实 campaign、Devin 观测和 OpenHands Agent Canvas 源码共同提供输入 |
| **Experimental Track（逐项晋级）** | **实验 / roadmap**（未批准） | planning、steering、HITL、多 Agent、记忆、计划/steering 摘要、模型路由/降级 | 均需真实模型实验后逐项晋级；无当前证据不进主线 |

> **关键订正（对第 2 轮草案）**：
> - **并发不是新能力**：调度器已按 `max_concurrent_tasks` 启动多 Worker（`backend/xirang/scheduler/scheduler.py:121`），真实 campaign 已验证并发隔离。Phase 2B 要做的是**资源感知调度、公平性、优先级、租约、尾延迟**，不是重复实现并行。
> - **Desktop 已进入 Phase 2 拟议产品范围，但实现尚未通过 PoC gate**。这意味着必须设计和验证，不意味着当前代码已支持。R4 受控网络必须先于浏览器/Desktop 可用。
> - **planning / steering 降级为 Experimental Track**：它们不是本轮拟议承诺，须各自用真实模型实验晋级。第 2 轮把它们写成“核心可用”是误判，已收回。

## 4. Gate 0 产品语义（证据与可追踪，本轮拟议主体之一）

Gate 0 是后续所有阶段的可信度前提：没有可追踪的调用身份和客观的完成判定，就无法诚实比较模型、harness 或任何新能力。

Gate 0 承诺的产品语义：

- **调用身份可追踪**：每个已接受并执行的工具调用，其 `agent.action` 事件与对应 `tool.observation` 事件通过稳定的 `tool_call_id` 关联，而非依赖事件相邻顺序。这是可观察性契约变更，须同步修订 `spec.md` / `docs/design.md`（技术细节见 `design-phase2.md` P-GATE0）。
- **完成判定与平台收口分离**：产品对外必须能区分三层结果——(1) 平台终态（`succeeded`/`failed`/`limit_exceeded`/`cancelled`）；(2) Agent 声明完成（`finish`）；(3) 产物验证结果（verifier 通过/失败/未运行）。三者不得互相冒充。
- **可选、受限的任务 verifier**（见 §5）。
- **分层指标可采集**：成功率、合法终态率、预算遵守率、Action/Observation 配对率、容器残留率、状态错误率，以及 prompt/completion tokens、墙钟 P50/P95、重试次数、429 比例。
- **版本化 trace**：harness 版本、system prompt 版本、tool schema 版本、provider、model 版本共同进入任务轨迹，使跨版本对比可复现。

Gate 0 不承诺：改变四个公开终态的语义；引入新的公开状态。

## 5. 完成判定（verifier-gated completion，Phase 2A 核心）

真实测试证明 `succeeded` 可能对应错误产物，且 Agent 可能过早 `finish`。这比“执行前计划”更直接影响真实成功率，因此列为 Phase 2A 核心。

**已裁定（第 3 轮）：允许 verifier 在验证失败后结构化反馈继续驱动 Agent 纠偏，但严格受限。** 第一版语义：

- **可选、受限的任务 verifier**：任务可声明一个受限 verifier（如“pytest 在独立沙箱实跑退出码为 0”“产物文件存在且内容匹配”）。verifier 在与不可信命令**权限隔离**的独立验证环境中运行，绝不在控制面宿主执行 Agent 产物代码。
- **`finish` 后验证**：Agent 提交 `finish` 后，若任务声明了 verifier，则运行 verifier；验证通过才进入成功收口，验证失败则把**结构化验证结果**（失败项、期望 vs 实际、退出码）作为观察反馈给 Agent。
- **严格受限的纠偏**：验证失败驱动的额外纠偏回合有**独立、明确上限**（最大纠偏次数 + 额外 token 上限），且**计入任务级预算**（迭代 / token / 时间预算），不得绕过既有熔断。达到纠偏上限仍未通过，任务按诚实结果收口（见下）。
- **终态语义**：verifier 通过 → 成功意图收口。verifier 失败且纠偏耗尽 → 任务以能区分“Agent 声明完成但验证未通过”的诚实结果收口（具体终止原因与状态映射由 `design-phase2.md` P-VERIFY 定义并同步 spec/design）。
- **可观察**：verifier 的运行、结果、每次纠偏都进入事件流，可回放、可审计。

第一版不承诺：为任意任务自动推断 verifier；把 verifier 结果当作客观正确性的完整保证（它是准入门槛与纠偏信号，不是真理裁决）；无限纠偏。

> **架构纵深**：上述产品语义的技术实现必须以分层验证（L0→L3）、多轴评估（正确性/完整性/副作用/安全性/性能/可维护性）、可组合 pipeline 和精细化纠偏反馈为基础——详见 `docs/design-phase2.md` P-GATE0-2a~2g。第一版只实现 L0+L1 与正确性/完整性两轴，其余层和轴预留接口、按任务类型证据逐项激活。这项架构要求源于对 campaign verifier 的审计：当前仅覆盖 pytest 退出码 + SHA-256 + TODO 计数的单一"对错判定"，缺乏分层、多轴和过程诊断能力，不足以作为 Phase 2 的可信度地基。

## 6. Phase 2A — Agent Runtime & LLM 产品语义

承接 REPORT.md 的工具界面与供应商兼容性发现。Phase 2A 承诺的产品语义：

- **Provider / Model 准入清单**：平台维护显式的模型准入状态。**已裁定（第 3 轮）：仅百炼 `qwen3.7-flash` 标记为“已验证（Verified）”**（唯一在强化 verifier 下达 Stage 2 gate 的模型）；其余模型（Groq 三模型、OpenRouter 等）标记为“实验（Experimental）”，可运行但不承诺复杂任务能力。准入状态、已验证场景、失败指纹对用户可见。
- **工具协议兼容性**：针对 REPORT.md 暴露的工具调用格式失败（`apply_patch` 幻觉、畸形工具名、`<function=>` 文本格式），Phase 2A 对 system prompt、工具命名、工具 schema、是否提供受限 patch 工具、provider 侧格式兼容进行**同模型 A/B 实验**，用证据决定干预，而非直接放宽平台校验或私改核心提示。
- **工具错误结构化反馈**：工具调用被供应商拒绝（如 `tool_use_failed`）或参数非法时，反馈给 Agent 的观察必须结构化、可用于纠偏（区分“供应商在请求进入平台前拒绝”与“平台本地校验拒绝”两类）。
- **错误分类分离**：`429`（供应商负载/限流）与模型能力错误必须分离统计，不得把限流当作模型不达标（REPORT.md §7quater 证明节流前后成功率差异显著）。
- **不引入**：LiteLLM、复杂多模型路由、自动降级——这些进 Experimental Track，先解决已证明的兼容性问题，不预先引入编排框架（对齐 roadmap R7 触发条件）。

## 7. Phase 2B/2C 产品方向

Phase 2B 仍是证据触发的实验候选；Phase 2C 的浏览器/Desktop 产品方向已由用户确认，规范性目标在本节定义，技术方案仍须通过 PoC gate 后才能进入实现。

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
- **CDP 端点不裸暴露**：Chrome 的远程调试端口仅监听 `127.0.0.1`，必须经控制面的 CDP Broker 中转（鉴权、审计、会话锁、下载策略、PII 过滤）；CDP 等价于浏览器级 root，不得直接暴露容器端口。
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
- 以 `tool_call_id` 组织 Action/Observation 因果时间线，不依赖相邻事件；事件缺口、重复、冲突和 schema 错误必须可诊断。
- 如实呈现三层结果分离：平台终态 / Agent 声明完成 / verifier 结果。明确“`succeeded` ≠ 结果客观正确”。
- 提供 `Files / Diff / Terminal / Browser / Artifacts` 工作区视图；Browser 视图以 CDP screencast 渲染 `interactive-browser` 会话，交互式 Terminal 仍受独立后端契约约束。
- 对 `interactive-browser`（及兼容的 `interactive-desktop`）显示连接状态、当前控制者、接管/归还、网络策略与断线状态；浏览器/Desktop 画面不得冒充 verifier。
- 诚实边界：不虚构后端不具备的任务列表、持久历史、跨重启恢复、账户/RBAC、交互式 shell、planning、steering 或通用 HITL。
- 实时通道：SSE + `Last-Event-ID`（见下）。

技术选型与复用边界以 `docs/ui-design-phase2.md` 为准：第一版锁定 React 19 / React Router 7 / Zustand / TanStack Query / Monaco / xterm.js / Vitest / Playwright，并从固定提交的 OpenHands Agent Canvas **提取式二开**工作台布局与低耦合 UI island。不得采用其 Runtime、Agent Server、Socket.IO、任务状态机或 Automation 领域模型。

`调研报告/` 下的前端设计规范继续作为视觉、组件与交互输入；其中 steering/planning/HITL 的“核心可用”表述由本规格明确降级为 Experimental Track，不再作为待确认问题。

**实时通道裁定**：MVP 的 SSE + `Last-Event-ID` 继续使用。任何交互式命令（未来 steering/approval）第一版采用“SSE 事件流 + 独立幂等 HTTP 命令接口”，不因竞品使用 WebSocket 而替换；仅当延迟/双向低延迟/断线恢复复杂度经实验证明为真实瓶颈时才评估 WebSocket。

## 9. 本轮待确认问题（材料不足，需人工裁定）

第 3 轮已裁定三点（verifier 受限纠偏 = 允许；首批 Verified 仅百炼 qwen3.7-flash；Desktop 允许接管 + 默认无网络受控白名单）。剩余待裁定：

1. **完成判定的终态映射**：verifier 失败且纠偏耗尽时，任务应收口为哪个公开状态与终止原因？是复用既有 `failed`，还是需要能区分“平台 OK 但产物未通过验证”的新终止原因（后者是 D16 契约变更）？
2. **纠偏预算默认值**：verifier 驱动的最大纠偏次数与额外 token 上限的默认值取多少？是否随任务类型可配置？
3. **Gate 0 契约变更范围**：`tool_call_id` 纳入 `agent.action` 事件是 D16 事件 payload 变更。确认走“先改 `spec.md`/`docs/design.md` 再改实现”的正式流程，且作为 Phase 2 首个晋级 Active 的能力，对吗？
4. **Desktop 断线所有权**：用户在 `user_control` 时断线，控制权保持、进入超时回收，还是必须由管理员/用户显式归还？不得静默自动交还 Agent。
5. **Desktop 预算**：用户接管期间任务墙钟预算是否继续计算？在裁定前默认按“继续计算”设计实验，但不进入实现默认值。
6. **Phase 2 版本与时间**：Gate 0 / 2A / UI Track / Desktop PoC 是否有明确版本切分与时间目标，还是按能力就绪推进？
7. **HITL 真实场景**：是否已有确定的、需审批的真实操作场景（如创建 PR、外部部署）可用于启动 HITL 实验？（默认：暂无，保留 roadmap 与 Experimental Track。）
