# Xirang 后续扩展候选

本文件记录 MVP 之外的候选方向，便于保存调研结论和未来讨论上下文。

本文件不是产品规格、技术设计或开发计划，不构成承诺、依赖或验收依据。MVP 已实现基线见 `spec.md` / `docs/design.md`；Phase 2 已批准目标见 `docs/spec-phase2.md` / `docs/design-phase2.md` / `docs/ui-design-phase2.md`。本文件不重复维护已进入这些契约的能力。

## 候选能力进入主线的条件

任何候选能力进入实现前，必须依次满足：

1. 有明确用户场景或已验证的运行瓶颈，而不是仅因参考项目采用。
2. 说明它对现有任务输入输出、状态机、安全边界和运维成本的影响。
3. 先修订对应阶段的产品规格，明确产品行为与验收标准。
4. 再修订对应阶段的技术设计，确定协议、迁移、失败语义和测试策略。
5. 最后拆分开发任务并实施，不得从本文件直接推导代码需求。

## R1 持久化与耐久执行

> **范围边界（2026-07-30）**：Phase 2 M10 只批准单部署 Task Execution Session、简单 FIFO/并发、阶段/事件/结果投影、取消/清理和有限重启语义。以下分布式所有权、复杂恢复与 checkpoint 能力仍是候选，不得从本节直接推导实现。

后续候选内容：

- PostgreSQL 专用队列/EventLog、独立 Worker 进程、原子 claim、lease/heartbeat/fencing 和跨进程故障接管。
- Task/Run/Attempt 多层执行历史、自动基础设施重试、能力匹配和分布式 Reconciler。
- 多控制面实例的 leader election、高可用与跨区域一致性。
- 跨主机/跨云 Worker 和远程 SandboxBackend 的资源放置。
- 自动扩缩容、预热池、镜像/快照缓存和成本感知容量调度。
- 持久队列上的租户公平性、复杂优先级、抢占和 SLA。
- 逐行动工作区 checkpoint、暂停/恢复和任意 LLM/命令中间点续跑。
- 权限隔离的可信执行结果通道增强，支撑 exec 断线后在不重跑整个执行会话的情况下恢复确定结果。
- 对外副作用的幂等协议与业务级 exactly-once。

触发条件：M10 单部署 gate 已稳定，并实际出现多进程/多主机容量、控制面可用性、任务中间恢复或多租户 SLA 的明确需求与可量化瓶颈。

## R2 多 Agent 编排

候选内容：

- Manager-Specialist 的 Agent-as-tool 模式。
- 编码、测试、审查等阶段之间的 Handoff。
- 子任务预算、父子事件关联和失败传播。
- 多 Agent 共享或隔离工作区的冲突处理。

触发条件：单 Agent 在明确评测集上受到上下文或专业分工限制，并且拆分后的收益能够量化。

## R3 外部任务系统与交付自动化

> **范围迁移说明**：公开匿名 HTTPS 仓库作为任务工作区来源已经进入 Phase 2 M9；本节不再重复维护只读 clone，保留外部任务系统、私有仓库和写回交付能力。

候选内容：

- Linear、Jira 或 GitHub Issue Webhook。
- 私有仓库接入、远端分支管理、提交写回和 PR 创建。
- 外部 CI 状态回填和代码审查流程。
- 项目级工作流文件。

工作区内的 `SPEC.md`、`WORKFLOW.md` 或类似文件始终属于不可信任务输入，不能覆盖平台控制面的安全策略和产品规则。

触发条件：核心任务 API 已稳定，并出现明确的外部工作流集成需求。

## R4 受控外部访问与工具代理

> **范围迁移说明**：公开匿名 Git clone 的最小受控出口已进入 Phase 2 M9 Build now；Browser/Desktop 所需出口已进入 Approved / Gated 契约。前者只允许专用 fetch 沙箱经 HTTPS proxy 访问精确 allowlist，后者须在 Browser-1 立项时冻结真实目标域、下载类型与凭据场景。本节保留私有 Git、通用 HTTP/MCP/云服务工具代理和更广泛授权模型。

候选内容：

- 控制面托管的通用 HTTP、私有 Git、包管理或云服务工具。
- MCP 工具代理和细粒度凭据授权。
- 域名、方法、流量、数据类型和调用预算策略。
- 沙箱到工具代理的身份验证与 mTLS。
- capability 声明、参数级授权、人工审批和不可信数据的信息流约束。

原则：真实凭据继续保留在控制面，沙箱不获得可复用密钥。是否启用外部访问必须作为显式产品能力进入规格，不能通过放开 Docker 网络临时实现。

触发条件：离线工作区无法覆盖已经确认的目标任务。

## R5 强隔离与托管沙箱

> **范围迁移说明**：浏览器/桌面沙箱能力已经进入 Phase 2 **Approved / Gated** 产品设计——`interactive-browser`（浏览器主线，Chrome + CDP，无桌面）与兼容 profile `interactive-desktop`（KasmVNC + 轻量 WM，仅用于浏览器以外 GUI）。它们尚未实现，必须通过 Browser/Desktop gate 后才能标记 available。本节只保留更后续的强隔离、远程化和性能扩展候选。

候选内容：

- gVisor、Kata Containers、Firecracker 或托管沙箱服务。
- 远程 SandboxBackend 和跨主机资源调度。
- 沙箱镜像模板、预热池和快照启动。
- 网络出口网关和宿主级审计。
- 生产多租户下的沙箱等级选择与按风险路由。
- 跨主机预热、镜像缓存、快照恢复和容量调度。

触发条件：Browser/Desktop PoC 证明 Docker profile 的能力或隔离边界不足，或生产多租户、跨主机吞吐与尾延迟要求已经出现。

## R6 高级上下文与记忆

候选内容：

- 结构化摘要和上下文冷凝。
- 任务阶段检查点和长期记忆。
- 事件检索、代码索引和语义检索。
- 面向不同模型上下文窗口的动态投影。
- 跨会话记忆的知识更新、删除、隔离、来源追踪和拒答策略。

触发条件：现有有界上下文在评测中稳定丢失关键事实，且摘要或检索能证明改善结果。

## R7 LLM 编排层升级

> **范围迁移说明（2026-07-30）**：基础 Chat Completions / Responses 双 transport、Provider Profile 显式准入、无状态 typed Items 重放和 Run 内禁止 fallback 已进入 Phase 2 **M7R / Approved Build now**，见 `docs/spec-phase2.md` §6、`docs/design-phase2.md` P-LLM-TRANSPORT 与 `docs/implementation-plan-v2.md` §5A。下列内容只保留 M7R 之外的编排升级，不再把“Responses API 专用适配器”整体留作未来候选。

候选内容：

- Responses typed streaming、`previous_response_id` / Conversations API、background mode、encrypted reasoning 专用字段与供应商原生托管工具。
- OpenAI Agents SDK、LangGraph 或其他状态机框架。
- LiteLLM 或独立模型网关。
- 多模型/多 transport 自动路由、运行时降级、统一计费和供应商故障切换。

触发条件：M7R 的显式单 transport 配置已无法满足经真实任务证明的状态延续、流式处理、托管工具或运维需求，并且新增编排层能在正确率、成本、延迟或可靠性上给出可复现收益。

## R8 产品界面与治理

> **范围迁移说明**：基础 Cloud Agent 任务工作台的 UI-0/UI-1 已进入 Phase 2 **Approved / Build now**，见 `docs/ui-design-phase2.md`。首批包括任务创建、实时执行时间线、只读 Terminal、Artifacts 和终态 artifact-backed Files/Editor；运行中工作区读取与权威 Diff 尚无后端契约，不得因 UI 壳已提取而视为可用。

候选内容：

- 用户、组织、配额、审计和权限。
- 人工审批、暂停和恢复。
- 指标、告警、成本分析和运营报表。
- 跨任务/跨项目的持久历史、搜索、共享与运营看板。

触发条件：Phase 2 基础工作台通过 UI gate，并出现多用户治理、跨任务运营或合规需求。

## R9 交互式会话能力

候选内容：

- 容器内 tmux 常驻会话：detached 模式创建，控制面不经 PTY，以 `send-keys`/`capture-pane` 轮询驱动。
- 独立 `shell` 工具，覆盖交互式 REPL、必须 TTY 的安装与调试程序。
- 会话级输出限量、哨兵完成检测与 alternate screen 降级策略。

原则：默认命令执行保持 D9 的无状态 runner；交互能力只能以独立工具叠加引入，不得替换默认路径。

触发条件：出现必须交互式 TTY 才能完成的真实任务类型，且 D9 无状态 runner 无法覆盖。

## R10 后台作业与长驻进程

候选内容：

- Runner 的 `start`/`logs`/`stop` 作业子命令（setsid 脱离进程组、pidfile 与 logfile 管理）。
- 作业数量与日志体积预算、system prompt 用法说明与完整测试矩阵。
- 典型场景：在任务内启动本地服务，随后经 loopback 执行集成验证（`network_mode=none` 下 loopback 可用）。

原则：默认命令执行保持单命令无状态模式；作业能力以 Runner 子命令叠加引入，不改变既有超时、输出限量与清理语义。

触发条件：代表性任务集中出现必须长驻进程才能完成的工作流，且单命令组合（前台运行 + 超时控制）无法覆盖。

## R11 轨迹级可靠性与回放评测

> **范围迁移说明**：任务内唯一 `tool_call_id`、finish Observation、版本化最小 trace 和脱敏 fixture 已进入 Phase 2 M6 Gate 0。本节只保留更长期、更大规模的回放评测、方差分析和跨版本治理，不重复 M6 的首批契约。

候选内容：

- 按轨迹长度、故障次数、输出规模和取消时机扩展的长期运行评测集。
- 跨任务/跨版本的轨迹回放、状态不变量检查和重复运行方差报告。
- Harness、system prompt、模型版本和工具 schema 的持续 A/B 治理。
- 以任务效用、预算遵守、状态正确、资源回收和安全结果组成的多维指标，而非只看最终文本。

触发条件：M6 最小 trace 已稳定，现有 fixture 无法覆盖长轨迹、跨版本回归或方差决策；进入实现前先定义扩大后的数据集、成本和阈值。
