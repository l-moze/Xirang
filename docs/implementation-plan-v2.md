# Xirang 实施计划（Phase 2 · v2 · 草案）

> **文档状态：Proposed / Draft（第 2 轮设计产出）。尚未进入实现，非 Active SSOT。**
>
> 本文件与 `docs/spec-phase2.md`、`docs/design-phase2.md` 当前均为提案。**当前唯一 Active 实施基线仍是 `docs/archive/implementation-plan-mvp-v1.md`（已完成的 M0–M5）**。文档状态机与逐项晋级规则见 `docs/spec-phase2.md` §0。
>
> 阶段权威关系：
> - MVP / v1 产品契约：`spec.md`；技术设计：`docs/design.md`；历史实施计划：`docs/archive/implementation-plan-mvp-v1.md`
> - Phase 2 产品契约：`docs/spec-phase2.md`；技术设计：`docs/design-phase2.md`；实施计划：本文件
> - 竞品与论文证据：`docs/phase2-evidence-matrix.md`
> - 未批准候选：`docs/roadmap.md`
>
> **每一项 Phase 2 能力进入实现前都必须完成契约升级流程**（调研与实验 → 产品范围裁定 → 修订 spec-phase2 → 同步 design-phase2 → 更新本文件 → 实现、测试与基线对比）。阶段编号只表示能力分组与大致先后，**不构成交付承诺，不构成时间承诺**。

## 1. 本计划的定位（对齐审计再结构化）

第 2 轮初版曾把 Phase 2 误写成“前端 + planning/steering 功能扩展”，未承接 `campaign/REPORT.md` 暴露的真实问题。本计划据审计判定重写，遵循的阶段结构是：

```text
Gate 0  证据与追踪：调用身份(tool_call_id) + verifier + 指标 + 基线 + 版本化
   │      （不产出用户能力，是后续所有阶段的前置门槛）
   ▼
2A  Agent Runtime & LLM：provider/model 准入、工具协议、错误反馈、
   │  完成判定(verifier-gated)、上下文 A/B
   ▼
2B  Reliability & Scheduling：持久 TaskStore/EventLog、Worker 租约、
   │  重启恢复、资源感知调度、容量基准
   ▼
2C  Sandbox Profiles：受控网络(R4)、headless-browser、interactive-browser
   │  （浏览器主线，Chrome+CDP，无桌面）、interactive-desktop（兼容）原型与生命周期(R5)

UI Track（与上并行）：Cloud Agent 任务工作台 + Desktop 交互
Experimental Track（逐项用真实模型晋级）：planning、steering、HITL、多 Agent、记忆
```

关键原则：

- **Gate 0 是硬门槛**：调用身份、verifier、指标、版本化未就绪前，2A 的“完成判定”和轨迹级评测无法可信开展。
- **UI 是并行 track，不是架构阶段**：前端不阻塞、也不被阻塞于 Runtime/Reliability；它消费既有 + 逐步增补的契约。
- **实验能力独立晋级**：planning、steering、HITL、多 Agent、记忆各自需要真实模型证据，不打包进版本号。

## 2. MVP 与 Phase 2 的边界

### 2.1 保留为历史基线（不改动）

- `spec.md`、`docs/design.md`：已加 MVP / v1 阶段说明，作为历史基线保留。
- `docs/archive/implementation-plan-mvp-v1.md`：M0–M5 历史实施计划，已归档。
- **MVP 回归基线**（Phase 2 任何改动不得使其回退）：
  - 离线确定性：153 单元 + 85 非 Docker 集成 + 33 Docker 集成通过；Ruff / format 通过；`uv run mypy backend` 通过（40 源文件，本机 `.venv` 已修复）。
  - 真实负载证据（`campaign/REPORT.md`）：四模型 77 行真实任务 + scripted 31 行 + 压力 202 任务，全部平台干净收口、最终 0 残留。

> **REPORT.md 待同步**：`campaign/REPORT.md` §1/§8 记载“mypy 无法验证（`.venv` 指向不存在的解释器）”，为执笔时状态；现 `.venv` 已修复，`uv run mypy backend` 返回 `Success: no issues found in 40 source files`。该记述应在后续同步为“已修复”。（`campaign/` 已 `.gitignore` 排除，属研究产物，非规范文件。）

### 2.2 已误读并订正的边界

- **“多任务并行”不是 Phase 2 新能力**：`scheduler.py:121` 已按 `max_concurrent_tasks` 启动多个 Worker，`campaign` 压力测试已验证并发隔离（峰值恒等于并发上限、0 残留）。Phase 2B 要设计的是**资源感知调度、公平性、优先级、租约、尾延迟**，不是重复实现“并行”。

## 3. Gate 0 — 证据与追踪（硬门槛，先于 2A 完成判定）

### 3.1 目标

建立可信的完成判定与轨迹级评测所需的最小基础设施。Gate 0 不产出用户可见能力。

### 3.2 范围

1. **调用身份（契约变更，最高优先）**：`agent.action` 事件 envelope 增加 `tool_call_id`，使 Action↔Observation 一一映射不再依赖“相邻 `event_id`”推断。
   - 证据：`events.py:60` 的 `AgentActionPayload` 当前无 `tool_call_id`；`campaign/REPORT.md` §7quater 明确“跨事件一一映射未证，须先改契约”。
   - 这是 D16 事件 payload 变更，走 Phase 2 契约新增流程（见 `design-phase2.md` P-GATE0），不在研究脚本层偷做。
2. **Verifier 框架**：把 `campaign/matrix.py` 的强化 verifier 沉淀为可复用、可审计的评测层。架构设计要求详见 `design-phase2.md` P-GATE0-2a~2g，核心要点：
   - **分层验证（L0→L3）**：语法完整性（P95<5s）→ 语义断言（P95<60s）→ 深度分析（P95<5min）→ 人工复核信号。L0 失败短路后续，时间目标为 P95 上限。
   - **多轴验证**：正确性（pytest）+ 变更可控性（diff 分析），质量门禁预留接口。模糊轴（完整性/性能/可维护性）拆入可操作维度或降级为 L3/事后分析。
   - **精细化反馈**：反馈全部来自 pytest `--tb=short` 原生输出（test name / file / line / message），不做 LLM 推断或根因猜测。`diagnosis_hint` 等智能信号留作独立 L3 实验事件。
   - **可组合 pipeline**：声明式组合，同层并行、短路、独立预算、故障模式（`verifier_error` vs `verification.failed`）、结果聚合、前置条件跳过。
   - **执行过程分析**：从 verifier pipeline 分离为独立离线模块（`ExecutionAnalysis`），任务终态后运行。第一版仅实现安全信号（删除原文件检测等），其余行为特征和资源足迹在 2A 实验中接入。
   - **任务类型映射**：预置 7 种 profile，每个 verifier 声明前置条件（`requires`），条件不满足时跳过而非报错。第一版实现代码修复 + 通用。
   - **Verifier 可靠性**：确定性、幂等性、隔离性、时效性、可调试性、版本兼容性——六项属性完整校验。
   - **Gate 0 第一版范围**：实现 L0+L1，正确性+变更可控性两轴，`[schema-check, pytest-runner]` 最小 pipeline，安全信号诊断。
3. **指标与版本化**：轨迹级指标（成功率、终态唯一率、Action/Observation 配对率、容器残留率、token/wall P50/P95、429 比例）与维度版本化（harness / system prompt 版本 / tool schema / provider / model 版本共同进入轨迹）。

### 3.3 验收基线

- `tool_call_id` 纳入 `agent.action` 后，campaign 能声称“每个已接受 bash Action 有且只有一个同 ID Observation”（此前只能证明 Observation ID 非空/唯一/数量匹配）。
- verifier 与指标可对任意 provider/model 重复运行、产出可比较的分层报告。verifier 架构满足 `design-phase2.md` P-GATE0-2a~2g 的分层、多轴、pipeline、精细化反馈和过程诊断要求，Gate 0 第一版至少交付 L0+L1、正确性+完整性两轴、`[schema-check, pytest-runner]` pipeline 和安全信号诊断。
- MVP 回归基线全绿。

## 4. Phase 2A — Agent Runtime & LLM

### 4.1 目标

解决 `campaign` 已证明的 Agent 运行时与 LLM 兼容问题：provider/model 准入、工具协议与界面、错误反馈、verifier-gated 完成判定、上下文 A/B。

### 4.2 前置证据（均来自 `campaign/REPORT.md`）

- 完成判定缺口：`succeeded` 可能对应错误产物（§4、§7quater：gpt-oss-120b `succeeded 但 correct=False`）。
- 工具界面失败：gpt-oss-20b 幻觉 `apply_patch`（8/8 pytest 失败）；120b `commentary`/`name=finish` 畸形；llama `<function=...>` 文本格式（§5、§5bis、§7bis）。
- provider 兼容悬殊：仅百炼 `qwen3.7-flash` 达 Stage 2 gate；Groq 三模型工具调用格式不兼容（§7quater、§11）。
- 单组全局布尔能力开关不足：`config.py:29`（`llm_send_strict`/`parallel`/`store`）+ 单 Chat Completions 路径 `adapter.py:26`。

### 4.3 范围（每项独立立项、逐项晋级）

- **Verifier-gated completion（裁定：允许但严格受限）**：`finish` 后可选任务级 verifier；验证失败把**结构化结果**反馈给 Agent 继续纠偏；受**独立、封顶的纠偏回合数与额外 token 上限**约束（不无限重试）；事件与状态明确区分“平台终态 / Agent 声明完成 / 产物验证结果”三层。语义与预算见 `design-phase2.md` P-VERIFY / `spec-phase2.md`。
- **工具协议与界面 A/B**：对 system prompt、工具命名、工具 schema、是否提供受限 patch 工具、provider 侧格式兼容做**同模型 A/B**（隔离 prompt 1.1 与实例标签修复的混淆因果，§7quater 明确未拆分）。
- **Provider/Model Profile（正式设计对象）**：`ProviderProfile` + `ModelProfile`（strict/parallel/usage/tool_choice/上下文/重试能力）；模型准入状态与已验证场景；429 与模型错误分离；**不自动引入 LiteLLM 或复杂路由**（roadmap R7），先解决已证明问题。
  - **准入清单（裁定）**：仅百炼 `qwen3.7-flash` 标 **已验证（verified）**；Groq 三模型及其余标 **实验（experimental）**。
- **上下文 A/B**：只做测量与 A/B（对齐 roadmap R6：无长任务丢事实证据前不引入摘要压缩）。

### 4.4 明确不做

- 不引入 LiteLLM / 多模型自动路由 / 自动降级（R7，无证据）。
- 不引入上下文摘要压缩（R6，无“稳定丢事实”证据）。
- 不放宽任何工具校验或安全约束以迁就不兼容模型。

### 4.5 验收基线

- verifier-gated completion 在 Fake 与真实模型双轨下：纠偏回合与额外 token 严格封顶；三层状态可区分；不把模型侧失败伪装成 succeeded。
- Provider Profile 下，准入清单如实反映 campaign 证据；错误分类（401/429/400 tool_use_failed/404）与 D5 一致。
- MVP 回归基线全绿。

## 5. Phase 2B — Reliability & Scheduling

### 5.1 目标

解决单控制面内存耦合，为 steering、长任务、多控制面奠定可恢复基础。

### 5.2 前置证据

- 状态驻留调度器内存：`scheduler.py:61` `_TaskEntry`（事件序号 `next_event_id`、runner、cleanup 状态）。当前 steering 若直接加 `/steer`，未解决“API 如何找到任务所有者、Worker 分离后命令路由、command inbox 持久化、谁分配全局单调事件序号、重启后 received 未 consumed 命令恢复”——会强化单控制面耦合，未来拆 Worker/多控制面被迫重写。
- 对应 roadmap R1（持久化与耐久执行）。

### 5.3 范围

持久 TaskStore / EventLog、Worker 租约与所有权、重启恢复、资源感知调度（公平性/优先级/尾延迟）、容量基准。**Steering 的命令路由与 command inbox 持久化依赖本阶段**，因此 steering 的“实际生效实现”不早于此基础（实验可先在单控制面 Fake 下开展，见 Experimental Track）。

### 5.4 验收基线

- 控制面重启后，运行中任务与未消费命令的恢复语义明确、有测试。
- 资源感知调度在压力测试下的容量/尾延迟基准可复现（延续 `campaign/stress.py` 方法）。

## 6. Phase 2C — Sandbox Profiles

### 6.1 目标

把“沙箱”从单一无头命令镜像扩展为分层 profile，受控引入网络与浏览器/Desktop。

### 6.2 四层 profile（拆分，纠正 Desktop 错误合并）

| profile | 内容 | 依赖 |
|---|---|---|
| `headless-code` | 现有最小命令沙箱（默认，D8） | 已实现 |
| `headless-browser` | 脚本化浏览器自动化，无显示通道、无用户接管；一次性任务 | R4 受控网络先行 |
| `interactive-browser` | **浏览器生产主线**：仅 Chrome + CDP 出口，无桌面/WM/VNC；Agent 走 CDP/DOM/扩展，用户观察/接管走 CDP screencast/`Input.dispatch*`；共享同一 Chrome 会话 | R4 先行 + Browser PoC（Browser-0 已验证） |
| `interactive-desktop` | **兼容 profile**，仅浏览器以外真实 GUI 程序：基础 Linux + KasmVNC + 轻量 WM + Chrome + 认证显示通道；共享 Chrome/桌面；用户观察/接管/归还 | R4 先行 + Desktop PoC |

- **R4（受控网络出口、DNS/IP 防绕过、下载限制、凭据代理）必须先于后三层**。`docs/spec-phase2.md` §7.2 明确桌面 profile 不应默认承担浏览器任务的资源成本——**浏览器任务默认走 `interactive-browser`**；只有必须真实 GUI（浏览器以外）或整屏捕获才用 `interactive-desktop`。

### 6.3 已裁定产品边界与技术前置

- **Desktop 已进入 Phase 2 产品方向，代码仍未实现**：允许用户接管；默认无网络；受控出口白名单；Agent 与用户共享同一 Chrome session/profile；断线重连不得创建第二浏览器状态。
- **Browser-0（`interactive-browser` 主线）已用运行时证据验证**（2026-07-28，`sandbox/browser/` 自建镜像）：全硬化下 PID 1 = tini(uid 10001)、0 root 进程、CDP `/json/version` HTTP 200、standalone `--no-sandbox` = 0、真实 PNG 截图、177 MiB/25 PIDs。
- **Desktop-0（`interactive-desktop` 兼容 profile）自建镜像 8/8 通过**（debian:12-slim + KasmVNC 1.4.0 + Chromium 150 + openbox）：空闲 ~51 MiB/9 PIDs、Chromium 空白页 206 MiB/114 PIDs。完整结果见 `docs/desktop0-webtop-experiment-2026-07-28.md`。
- **Webtop 已被拒为生产基座**（仅作历史/性能对照）：6/10 安全不变量硬失败（`none` 回退 `upload,download`、master token 落日志、Chromium wrapper 强制 `--no-sandbox`、s6/root bootstrap 与只读根/UID 10001/capability 冲突）。其编排层模式（internal network 出口阻断、named volume 生命周期、sudo 禁用）可借鉴。
- `/config` 按官方 Volume Mappings 是完整用户 home。实现 task-scoped managed volume：显式 mount、PUID/PGID 权限、资源账本、同任务恢复、跨任务隔离、任一终态删除；禁止任意宿主 bind mount 和跨任务浏览器 profile 复用，禁止把 `/config/ssl/cert.key` 随产物导出。实验已通过卷语义与 1.87s 零残留清理，但尚未接入平台代码。
- **浏览器生产主线为 `interactive-browser`**（Xirang 自建最小镜像：仅 Chrome + CDP，无桌面/WM/VNC）；`interactive-desktop`（自建 KasmVNC + openbox）为兼容 profile，仅用于浏览器以外 GUI。两者均须通过非 root、只读根、`cap_drop=ALL`、`no-new-privileges`、日志脱敏、SBOM/漏洞、体积、启动、资源和清理 gate。不得以 privileged、Docker socket 或 `seccomp=unconfined` 换取兼容。
- **Chrome sandbox 方案已定并已验证**（非待过 gate）：自定义 seccomp 放行 `clone/clone3/unshare/setns` + SUID helper，在全硬化（只读根 + `cap_drop=ALL` + `no-new-privileges`）下全进程 0 个 `--no-sandbox`。两个 profile 共用。
- 两个 profile 均不复用 MVP 512 MiB/128 PIDs 默认：`interactive-browser` Browser-0 实测 177 MiB/25 PIDs、`interactive-desktop` Chromium 空白页 206 MiB/114 PIDs（对照 Webtop 空白页 637.7 MiB/229 PIDs）。下一轮执行 container memory 1/1.5/2 GiB、384/512 PIDs、`/dev/shm` 256/512/1024 MiB × 真实网页/多标签容量矩阵，`interactive-browser` 另测 `--headless=new` vs Xvfb+headed，之后才冻结默认值。
- 旧 `ghcr.io/opendevin/sandbox` 仅保留为历史对照；最新 OpenHands Agent Server 仅作 Desktop/浏览器实现参考，不作为 Xirang 镜像依赖。
- 显示与控制令牌分离；控制权使用单调 `control_epoch`；只有 `user_control` 接受输入。
- 原型验收方案见 `design-phase2.md` P-SANDBOX 与 `ui-design-phase2.md` Gate Browser-0/1（主线）、Desktop-0/1（兼容）。

### 6.4 验收基线

- `headless-browser`、`interactive-browser`（Browser-0 已过、Browser-1 待过）与 `interactive-desktop`（Desktop-0 已过、Desktop-1 待过）各自通过原型验收后，才允许在产品和 README 中标记为 available；失败时保留设计目标与证据，不伪装成交付。
- 安全不变量延续：非 root、禁特权/提权、不挂载宿主敏感路径、任务间独立 profile、凭据不进沙箱/浏览器 profile。
- 节点预拉取固定 digest；镜像冷拉取和容器冷/热启动分别计量。Webtop 本机首次拉取 589.8s，不能进入任务关键路径。
- 禁用能力必须用负向请求/端点/进程参数验证；环境变量、隐藏 UI 或“secure/hardened”日志不是充分证据。

## 7. UI Track（Cloud Agent 任务工作台）

UI 与底层阶段并行，但作为 Phase 2 一等产品能力交付。完整设计见 `docs/ui-design-phase2.md`。

### 7.1 UI-0：Agent Canvas 提取式 PoC

- 固定 `OpenHands/OpenHands@d743ebbc459b6d884377836cad51527fa731e763` 与 `@openhands/agent-canvas@1.6.1` 作为审计快照。
- 建立 React 19 / React Router 7 / Zustand / TanStack Query / Monaco / xterm.js / Lucide / Vitest / Playwright workspace。
- 提取工作台壳、Timeline 表现层、Files、Diff、只读 Terminal、Browser screenshot 等低耦合 UI island。
- 在没有 OpenHands Agent Server、Socket.IO、Automation runtime 的条件下构建、测试和渲染。
- 记录每个复用文件的来源、MIT 许可、上游提交和本地修改。

**Gate**：至少 70% 候选 UI island 可由 Xirang mock domain objects 独立驱动；若某组件解除耦合成本高于自建，保留交互参考并重写，不改变 Xirang 契约迁就上游。

### 7.2 UI-1：Adapter、Store 与真实 MVP 工作台

- 实现 `Task/Snapshot/Event Adapter` 和 `Normalized Xirang UI Store`。
- 实现 snapshot + SSE 对账：Last-Event-ID、去重、缺口检测、冲突 resync、终态后二次 snapshot。
- 交付任务创建、取消、因果时间线、Budget、Files/Diff/只读 Terminal、Artifacts 和本地非权威最近任务索引。
- 用真实 API 覆盖六状态、七事件、`termination_pending`、队列满、断线和产物过期。

**Gate**：UI 与 API/CLI 对同一任务的终态、usage、last event ID 一致；重复、乱序、缺口、schema 错误故障注入不产生假终态或重复卡片。

### 7.3 UI-2：Gate 0、verifier 与模型可见性

- 按 `tool_call_id` 组织 Action/Observation，不再按事件相邻关系推断。
- 同屏分离平台终态、Agent finish、verifier 状态。
- 显示 provider/model 准入、429、工具协议错误、平台错误和沙箱错误的不同层级。
- 使用四模型 campaign 轨迹作为 UI fixture。

**Gate**：Action/Observation 配对不变量和三层完成状态组合测试全覆盖。

### 7.4 Browser-0/1 与 Desktop-0/1：显示、接管与资源验证

- **主线 `interactive-browser`**（Browser-0 已用运行时证据验证，Browser-1 待过）：构建自建最小镜像（仅 Chrome + CDP，无桌面）；Agent 走 CDP/DOM，用户观察走 CDP `Page.startScreencast` 渲染到前端 Canvas，接管走 CDP `Input.dispatch*`；CDP 端口仅监听 `127.0.0.1`，经控制面 CDP Broker（鉴权/审计/会话锁/下载策略/PII 过滤）中转。
- **兼容 `interactive-desktop`**（Desktop-0 自建镜像 8/8 已过，Desktop-1 待过）：仅用于浏览器以外 GUI，显示 transport 为 KasmVNC；记录派生 digest、许可证、SBOM 与漏洞扫描，验证默认运行身份为非 root。
- 验证同一 Chrome session/profile、显示/会话重连、控制 epoch、用户接管/归还、默认拒网和受控出口。
- 注入浏览器崩溃、显示/CDP 断线、用户断线、控制面重启、取消和超时。
- 记录镜像体积、冷/热启动、内存、CPU、显示带宽、P50/P95 输入反馈和单位任务成本。

**Gate**：无跨任务状态、无过期输入、无残留容器/Chrome/显示服务/令牌；未通过时工作台可保留只读 Browser evidence，但不得标记为可用。

## 8. Experimental Track（逐项用真实模型晋级）

planning、steering、HITL、多 Agent、记忆——每项独立实验、独立晋级，不打包进版本号。

- **planning**：可观察、可编辑的执行前计划（不强制确认）先做；`awaiting_plan_review` 强制确认为**待实验**，仅在裁定的场景（高歧义/高风险/高成本/用户显式要求）证明必要后才纳入。
- **steering**：受控第一版语义（不打断当前工具、下次决策前生效、进事件流与上下文、取消优先、终态拒绝、不绕过安全边界）。实验可在单控制面 Fake 下先验证竞态/幂等/上下文计费；**实际生效实现的命令路由/持久化依赖 Phase 2B**。
- **HITL**：暂不进入第一批（裁定）。先确定真实场景与完整审批契约（见 `spec-phase2.md`）再作为实验。
- **多 Agent / 记忆**：留 roadmap（R2 / R6），无“单 Agent 是瓶颈”“稳定丢事实”的本地证据前不进入。

## 9. 前端技术栈与上游决策

本轮已完成源码级选型：采用 React 19 技术栈，并以 OpenHands Agent Canvas 作为提取式 UI 上游。该决策仍受 UI-0 gate 约束，不等于采用完整 OpenHands 产品栈。

- Agent Canvas 提供布局、组件和测试基础。
- Xirang 自研 REST/SSE Adapter、Normalized Store、事件对账、三层完成状态、Desktop 接管与网络投影。
- AG-UI / CopilotKit 保留为未来协议兼容实验；LibreChat / Chainlit / Gradio 只保留演示候选。
- 上游升级按固定提交、许可证清单、视觉回归、contract tests 和安全审查执行，不自动同步 OpenHands 业务功能。

## 10. 必须停下来询问、不得自行假定的事项

已裁定（本轮）：verifier 失败后允许受限纠偏；首批仅百炼 `qwen3.7-flash` 为 verified；Desktop 允许接管 + 默认无网络 + 受控出口白名单（仅定原型目标）。

仍需裁定（进入相关实现前）：

1. 强制计划确认的具体触发场景与语义（预算冻结/过期/重确认/重启恢复）。
2. HITL 首批真实场景（PR/外部消息/部署/删除/第三方授权/高成本不可逆）中哪些优先。
3. Phase 2 是否引入多租户/账户，何时引入。
4. `headless-browser`、`interactive-browser` 与 `interactive-desktop` 的受控出口白名单具体目标域与凭据代理策略。
5. 用户在 `user_control` 时断线后的所有权、空闲超时与管理员回收策略。
6. Desktop 接管期间墙钟预算是否继续计算。
7. Phase 2 是否需要明确版本切分与时间目标，还是按能力就绪推进。
8. 执行前计划投影方式（纯前端从 `agent.action` 推断 vs 后端新增只读 `plan.projected` 事件）。

## 11. 变更摘要（第 2 轮·重写）

- **治理**：归档 `implementation-plan.md → archive/implementation-plan-mvp-v1.md`；`spec.md` / `design.md` 加 MVP/v1 阶段说明与 Phase 2 链接（非破坏性）；修复 `sandbox/README.md` 对旧路径的失效引用；建立 SSOT 生命周期（Proposed → 逐项 Active → 终局收敛），杜绝两个权威长期并列。
- **重写**：据审计判定，把阶段结构从“2A 前端 + 2B-2D 功能包”改为 `Gate 0 → 2A Runtime → 2B Reliability → 2C Sandbox + UI/Experimental 并行`。
- **承接真实证据**：Gate 0（tool_call_id + verifier + 指标 + 版本化）、verifier-gated completion、工具协议 A/B、Provider/Model Profile、准入清单（仅 qwen3.7-flash verified）。
- **订正**：并发已实现（Phase 2B 做资源感知调度而非重复并行）；沙箱拆为 headless-code/headless-browser/interactive-browser（浏览器主线，Chrome+CDP，无桌面）/interactive-desktop（兼容 profile，仅浏览器以外 GUI）四层且 R4 先行；planning/steering/HITL/摘要/Desktop 预热池/模型路由仍为实验。
- **UI 落地路线**：新增 Agent Canvas 提取式 PoC、Xirang Adapter/Store、SSE 对账、三层完成状态和 Desktop UI gates；不采用 OpenHands Runtime。
- **裁定落地**：verifier 受限纠偏、准入清单、Desktop 接管 + 默认无网 + 受控出口白名单 + 共享 Chrome session。
