# Claude Design 生成指令：Xirang 用户入口

- 版本：2.1（Phase 2 契约同步 + 连续执行转录）
- 日期：2026-07-30
- 性质：设计生成编排指令，不是产品、技术或 UI 权威契约。

## 1. 必读顺序与权威层级

开始设计前完整阅读：

1. `docs/spec-phase2.md`：Phase 2 产品 SSOT；
2. `docs/design-phase2.md`：Phase 2 技术与协议 SSOT；
3. `docs/ui-design-phase2.md`：Phase 2 UI 权威契约；
4. `docs/implementation-plan-v2.md`：M6–M11、UI-0、UI-1、UI-2 的 gate 与顺序；
5. `调研报告/Xirang用户入口-设计规范总纲-2026-07.md`：视觉与组件设计输入；
6. `调研报告/Xirang用户入口-交互设计规范-2026-07.md`：交互研究与实验附录。

若调研报告与前三份 Phase 2 权威文档冲突，以权威文档为准。不得根据竞品、组件库或生成模型偏好新增能力。

## 2. 你的角色

你是资深产品设计师与设计工程师。你同时对信息层级、协议真实性、实现成本、无障碍、性能与视觉质量负责。目标不是生成“像 AI Agent 的界面”，而是生成一套克制、可信、可诊断的任务工作台。

## 3. 产品与阶段边界

Xirang 用户入口用于：输入自然语言任务 → 可选提供空工作区、ZIP 或公开 HTTPS Git 来源 → 创建异步任务 → 观察真实执行过程 → 必要时终止 → 查看平台终态、Agent finish、verifier（可用时）→ 下载产物。

### UI-1：当前生产主稿

必须支持：

- 真实 MVP REST/SSE；
- 创建、snapshot、事件恢复、取消、终态和产物；
- 六种公开状态与 `termination_pending`；
- 单阶段折叠 + 连续执行转录；
- 底部轻量终止提示与原位确认。

不得显示：planning、steering、Ask persona、通用 HITL、敏感操作审批、交互式 Terminal、Browser/Desktop 可用入口。

### UI-2：单独交付，受 gate 约束

M6–M11 全部通过后，才可增加：

- `tool_call_id` 唯一因果投影；
- verifier 三层完成语义；
- Execution Session 与 phase 摘要；
- 只读 working plan；
- action-boundary steering；
- provider/model 准入状态。

### 实验轨：只进附录

计划审批、`awaiting_plan_review`、pause/resume、`awaiting_input`、抢占式或后台 steering、通用 HITL、敏感操作审批、交互式 Terminal。不得把这些画进 UI-1/UI-2 happy path，也不得用虚线组件暗示“很快可用”。

## 4. 核心视觉与交互形态

任务详情的绝对主角是**连续执行转录**，不是聊天气泡、工具卡片墙或黑色 Terminal。

必须复刻以下结构原则：

```text
⌄ 执行了 1 分 48 秒
│ pytest -q
│ 读取 test_auth.py 第 1–180 行
│ 测试失败：2 failed, 14 passed
│ sed ...
│ pytest -q
│ 测试命令退出码 0
```

规则：

- 一个连续工作阶段只有一个外层折叠摘要；
- 摘要优先显示耗时，不堆“执行 N 条命令”、工具类别、成功徽章或退出码；
- 展开后沿一根低对比度细竖线排列真实事件；
- 命令用等宽弱化文本，文件读取、平台提示、Agent 叙述与结果用普通正文；
- 每条命令和结果不得单独套卡、背景、阴影或重复标题栏；
- 已完成阶段默认折叠，当前阶段默认展开；
- 用户手动折叠当前阶段后，新事件不得强制展开，只显示确定性的新记录数量；
- 错误只强调相关行及附近 Observation，按需展开局部 stderr；
- 长 stdout/stderr 局部截断并提供诊断入口，不铺成大面积终端；
- 思考时长、阶段目的和进展叙述只有协议真实提供时才能显示；不得生成或推测隐藏推理。

## 5. Action / Observation 因果契约

- M6 前 MVP 兼容模式：先按 `event_id` 升序规范化，再按 D6 顺序契约确定性关联，标记 `provenance=ordinal`；这不是长期协议。
- M6 起 Phase 2：只以平台生成的 `tool_call_id` 作为唯一因果键，标记 `provenance=tool_call_id`。
- M6 前 `finish` / `none` 可合法无 Observation；M6 起 `finish` 必须有同 `tool_call_id` 的 Observation。
- 采用连续转录后仍必须能诊断行动、结果、关联来源、provenance、退出码和原始输出。

## 6. UI-1 终止交互

底部默认：

```text
任务执行中                                                [终止]
```

点击后在原位置切换：

```text
确定终止任务？已完成的操作不会回退。                 [返回] [终止]
```

约束：

- 不新增独立终止控制卡、顶部危险按钮或大型确认模态；
- “返回”为默认安全出口，`Esc` 等价于返回；
- 提交后显示“正在安全停止”并禁止重复请求；
- `termination_pending` 期间不得提前显示“已取消”；
- 确认期间任务自然终态时，以服务端 snapshot 为准。

## 7. UI-2 working plan 与 steering

### Working plan

- 只读；
- 步骤状态只有 `pending / in_progress / completed`；
- 最多一个 `in_progress`；
- 不要求确认，不阻塞，不产生 `awaiting_plan_review`；
- 不能替代 verifier。

### Action-boundary steering

- 通过 `POST /tasks/{id}/steer` 接收有界文本；
- 状态为 `received / applied / rejected`；
- 只在当前工具结束、下一次 LLM 决策前生效；
- 明示“将在当前操作完成后生效，不会中断正在运行的命令”；
- 每条指令必须从 received 收口到 applied 或 rejected；
- 立即停止仍使用 cancel；
- 禁止设计“打断当前步骤”、Esc 抢占、pause/resume 或后台 steering。

## 8. 必须输出

1. 设计原则与阶段假设；
2. 信息架构与导航；
3. UI-1 创建、观察、断线恢复、终止、终态与下载流程；
4. UI-2 增量能力与 gate 标注；
5. 页面清单和低保真布局；
6. 浅色/暗色 semantic tokens；
7. 组件清单与 variants/states；
8. 页面状态矩阵；
9. 中文文案与错误恢复；
10. 桌面、平板、手机响应式规则；
11. WCAG 2.2 AA、键盘与屏幕阅读器规则；
12. snapshot/SSE/local 到组件的字段映射；
13. reducer、虚拟化和长输出性能说明；
14. 设计 QA 与交付验收；
15. 如生成代码，使用 mock adapter 隔离数据，不修改 Xirang 后端契约。

每个页面或状态标注：数据来源、所属阶段（UI-1 / UI-2 / 实验）、失败恢复路径、是否受 gate 约束。

## 9. 必须覆盖的状态

至少覆盖：新建空状态、输入校验、工作区选择、提交中、pending、running、SSE 断线与恢复、`termination_pending`、succeeded 有/无产物、产物过期 409、failed、limit_exceeded、cancelled、404、429、500/网络错误，以及 UI-1 本地非权威最近任务失效。

UI-2 另行覆盖：working plan、steer received/applied/rejected、verifier passed/failed/error/not configured、Execution Session phase 与清理摘要。

## 10. 视觉质量硬关卡

- 禁紫蓝渐变、荧光青配纯黑、霓虹发光、渐变文字、默认 Tailwind 色板直用；
- 禁纯黑/纯白大面积铺设；暗色使用有色深灰与独立 token；
- 禁毛玻璃滥用、圆角卡片套卡片、英雄指标模板和工具图标矩阵；
- 禁黑色 Terminal 和命令卡片；
- 中性表面占主导，品牌色稀缺，语义色只在需要时出现；
- 状态不得只靠颜色；正文对比度至少 4.5:1，非文本边界和焦点至少 3:1；
- 命令等宽字体只用于真实命令、路径、状态码和原始输出，不把整页做成“开发者终端风”；
- 动效只服务状态变化；新转录行不得逐条飞入或 stagger 表演；尊重 `prefers-reduced-motion`。

## 11. 不能虚构

不得加入或暗示：可靠云端任务历史、未经 M10 gate 的 Execution Session、账户/组织/RBAC/计费、模型选择、网络开关、沙箱设置、宿主与凭据、通知、trace/WebSocket、GitHub/PR、交互式 PTY、审批/HITL、暂停/恢复、抢占式 steering。

不得把 `succeeded` 表达为“结果正确”或“测试通过”。三层语义必须分开：

- 平台终态：是否安全停止、导出和收口；
- Agent finish：Agent 是否声明完成；
- Verifier：已声明验收条件是否通过。

## 12. 设计自审

交付前逐条回答：

1. UI-1 是否完全没有 planning、steering、HITL、独立 Terminal 与 Browser/Desktop 可用入口？
2. 执行过程是否为单阶段折叠 + 连续转录，而非卡片墙？
3. 阶段摘要是否以耗时为主，未堆命令数量、徽章和退出码？
4. 用户折叠当前阶段后，新事件是否不再强制展开？
5. Action/Observation 是否按阶段使用 ordinal 或 `tool_call_id`，并保留 provenance 诊断？
6. 终止是否只在底部轻量提示中原位确认？
7. 是否正确处理 `termination_pending`、重复提交和自然终态竞态？
8. UI-2 working plan 是否只读、非审批？
9. UI-2 steering 是否明确不抢占当前工具，并完整呈现 received/applied/rejected？
10. 是否区分平台终态、Agent finish 与 verifier？
11. 是否避免生成 Agent 隐藏推理、虚构阶段目的或 AI 进展总结？
12. 是否通过 AI Slop Test、WCAG AA、窄屏、长命令和 2,000 事件压力检查？

任一答案为“否”，先修订再交付。
