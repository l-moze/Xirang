# Xirang UI 技术设计（Phase 2 · 已批准目标契约）

> **状态：Active Target。UI-0/UI-1 Approved for Implementation；UI-2 与 Browser/Desktop 投影受后端 gate 约束。**
>
> 本文件定义 Phase 2 用户工作台的产品投影、前端架构、开源复用边界、Desktop 交互和验证门槛。产品语义以 `docs/spec-phase2.md` 为准，后端协议与运行时语义以 `docs/design-phase2.md` 为准；本文件不得新增任务状态、终止原因、安全能力或后端已实现事实。
>
> `调研报告/` 下的竞品分析、交互规范和视觉规范是设计输入，不是当前契约。与本文件冲突时，以 Phase 2 spec/design 的已批准条款为准；旧材料中把 planning、steering、通用 HITL 写成“核心可用”的部分不再作为实现依据。
>
> **降级声明（对齐 `docs/design-phase2.md` P-ARCHIVE）**：`调研报告/Xirang用户入口-交互设计规范-2026-07.md`（2.0 版）、`…设计规范总纲-2026-07.md`、`…Claude-Design用户入口生成指令.md` 三份文档正文**仍把 steering/planning 表述为“第一类核心能力 / 必须画成可用主设计”**，该表述尚未按 P-ARCHIVE 承诺在原文降级。在其正文更新前，steering/planning/HITL 一律以本文件与 `docs/spec-phase2.md` §10 的 Experimental Track 裁定为准，**不得据调研报告把它们作为 UI-0/UI-1 的可用能力实现**。

## 1. 设计结论

Phase 2 UI 是 Cloud Agent Platform 的**对话协作工作台**——用户与 Agent 在对话中共同完成任务，不是提交任务后被动观察。它承担五项一等职责：

1. 提供常驻对话输入与工作区分类/会话历史导航，左侧按工作区分组、含状态点缀；不出现 UUID 列表。
2. 中央对话流为骨干，承载 Agent 叙述、可折叠工具卡、内嵌警告、产物卡与三层完成投影；事件时间线作为对话节点的附件，不是独立视图。
3. 右栏按当前对话上下文动态呈现相关产物（文件、diff、Browser/Desktop 画面、verifier 结果），不预置 5 个工具箱 Tab。
4. Browser/Desktop 接管模式沿用 P-SANDBOX-4 的控制权状态机（agent_control / user_control / `control_epoch`），前端只读 + 输入按钮的清晰遮罩。
5. 顶部**不**开 8 字段状态带；状态用小徽章点缀对话节点，异常用 alert bar；元信息（连接、预算、模型准入）通过 `Cmd+K` 命令面板查询，不常驻视野。

实现路线采用：

```text
Xirang REST + SSE + Browser/Desktop session API
                    |
       Xirang UI Adapter / Reconciler
                    |
          Normalized Xirang UI Store
                    |
 OpenHands Agent Canvas 派生工作台 + Xirang 自有视图
```

**选型裁定**：以 OpenHands Agent Canvas 的布局、组件和测试基础作为提取式二开上游；不采用 OpenHands Runtime、Agent Server、Socket.IO 协议、任务状态机、鉴权以及 OpenHands Git/MCP/Automation 领域模型。Xirang M9 Git source 由自有 REST/Workspace Adapter 实现，不构成对该上游领域模型的复用。

## 2. 证据与选型

### 2.1 证据等级

| 等级 | 含义 | 可支持的决策 |
|---|---|---|
| 本仓直接观测 | Xirang 代码、测试、campaign、HAR 或磁盘产物 | 可定义当前缺口、基线和验收 |
| 上游源码核实 | 固定提交的官方仓库源码、包清单、许可证 | 可定义可复用边界和 PoC 输入 |
| 上游制品核实 | 官方镜像仓库的 OCI manifest、config、history 与不可变 digest | 可定义镜像候选的真实构建、安全和体积边界 |
| 官方文档/声明 | 项目官方文档、README、发布说明 | 可说明公开能力，仍需源码或 PoC 验证适配 |
| 多源产品观测 | 多份独立截图、HAR、竞品分析一致 | 可影响 IA，不可直接生成后端契约 |
| 单源推测 | 单份报告或工程推断 | 只能保留为候选 |

### 2.2 候选比较

| 候选 | 优势 | 与 Xirang 的主要错位 | 结论 |
|---|---|---|---|
| OpenHands Agent Canvas | 编码 Agent 工作台形态完整；已有 conversation、files、diff、terminal、browser、sidebar；React 组件可导出；MIT | 默认依赖 OpenHands Agent Server、Socket.IO、ACP/Automation 数据模型；Browser 当前是截图视图，Terminal 当前只读 | **选为 UI 上游，提取式复用** |
| AG-UI + CopilotKit/assistant-ui | SSE/工具事件与 React 组件成熟，适合对话型 Agent | Xirang 的异步 task、终态、产物、Desktop、verifier 仍需大量自定义映射；通用 HITL 不是当前主线 | 保留为协议兼容实验，不作为第一版基座 |
| Chainlit/Gradio | PoC 快、Python 同栈 | 难以自然承载多面板 IDE、Desktop、长事件时间线和精确工作台交互 | 只适合内部演示 |
| LibreChat/Open WebUI/LobeChat | 会话、账号和聊天体验成熟 | 聊天协议会压扁 Xirang 任务生命周期；部分许可证或品牌边界不适合深度白标 | 不作为正式工作台 |
| 完整 OpenHands 部署 | 功能最接近目标 | 引入第二套 runtime、任务模型、队列、鉴权与升级链 | 明确拒绝 |

### 2.3 Agent Canvas 固定证据

本轮源码核实基线：

- 上游：[`OpenHands/OpenHands`](https://github.com/OpenHands/OpenHands)
- 固定提交：`d743ebbc459b6d884377836cad51527fa731e763`
- 提交时间：`2026-07-27T09:43:58-04:00`
- 包：`@openhands/agent-canvas` `1.6.1`
- 许可证：MIT
- 关键依赖：React `19.2.5`、React Router `7.17.0`、Zustand `5.0.12`、TanStack Query `5.100.9`、Monaco `0.55.1`、xterm.js `6.0.0`、Lucide、Vitest、Playwright
- 独立仓库 [`OpenHands/agent-canvas`](https://github.com/OpenHands/agent-canvas) 当前仍公开标记为 Beta，并于 2026-07-24 发布 `v1.6.1`。官方迁移议题说明 Agent Canvas 正并入 `OpenHands/OpenHands` 主仓，目标是让主仓成为旗舰入口；因此本轮源码固定与持续跟踪以主仓提交为准，独立仓库只作为发布、文档和历史证据。仓库是否归档必须在后续升级审计时实时核验，不在本文件中预设。

源码直接证明的边界：

- 包导出 `browser`、`conversation`、`files`、`settings`、`sidebar`、`terminal` 等组件入口，适合组件级提取。
- Browser 面板从 store 读取 `url` 与 `screenshotSrc`，核心内容是 `BrowserSnapshot`，不能据此宣称具备可交互 Desktop。
- Terminal 初始化明确设置 `disableStdin: true`，当前是只读轨迹视图，不能直接作为交互式 shell。
- 上游 conversation WebSocket、Agent Server client 和 OpenHands store 与 Xirang 契约耦合，不可原样接入。

因此第一版采用**提取式二开**，不是长期维护一个完整 OpenHands 产品 fork：

1. 复用独立、可测试、低领域耦合的组件和布局。
2. 将上游 store/service/provider 替换为 Xirang Adapter。
3. 对含 OpenHands 领域语义的组件只借鉴视觉和交互，不直接复制业务逻辑。
4. 所有复制或修改的 MIT 代码保留版权与许可证声明，并记录来源文件、上游提交和本地改动。

## 3. 信息架构

### 3.0 设计参考与产品坐标

本文件定义信息架构的**模型与约束**（要做什么、不能做什么），但**不限定视觉执行的天花板**。实现的视觉与交互质量必须以以下三个生产级产品为最低标杆——**不要求像素级复刻，但要求同级别的完成度与精致度**。如果实现达不到这些产品的体验水准，视为未通过 UI gate。

#### 生产级标杆（实现质量底线）

| 产品 | 借鉴维度 | 可获取性 |
|------|---------|---------|
| **Devin**（devin.ai） | 左侧会话历史 + 工作区分类、hover/右键会话操作菜单、`Cmd+K` 命令面板四区结构、Agent/Ask 双 persona 切换、内嵌对话流的子任务卡与警告条、右侧动态产物面板（非固定 Tab）、Upgrade 入口 | 已采集截图 4 张归档；`调研报告/Devin产品设计分析/` 有分析 |
| **Claude Code Desktop**（Anthropic） | 对话流为主干、工具调用作为对话内可展开卡片、底部常驻输入框、Agent 叙述优先于工具日志、终端式简洁审美 | 桌面应用可直接安装体验 |
| **OpenAI Codex CLI** | 命令行对话式 Agent 交互、工具卡片折叠/展开节奏、错误与状态的极简呈现 | 开源，`github.com/openai/codex` |

#### 提取式二开策略（不是从零造轮子）

本项目的 UI 实现遵循**"能提取就不重写"**原则：

1. **布局与组件骨架**：从 OpenHands Agent Canvas（MIT，§2.3 已固定提交）提取工作台壳、Timeline 卡片壳、Files/Diff 编辑器壳、xterm.js 终端壳、Browser 截图壳、Sidebar/Tabs/Icons。提取后替换领域状态为 Xirang Adapter。
2. **对话流交互模式**：参照 Claude Code Desktop / Codex CLI 的对话节奏——Agent 叙述 + 可折叠工具卡 + 底部常驻输入。如果 Agent Canvas 的 conversation 组件可以适配此模式则提取，否则参照其视觉重写。
3. **会话管理与命令面板**：参照 Devin 的 `Cmd+K` 四区结构和会话右键菜单。这些是 Devin 的成熟设计模式，不是 Devin 的专有代码——交互模式不受版权保护。
4. **视觉系统**：从 Agent Canvas 的 design-system 提取 token、基础控件和图标；参照 Devin/Claude Code 的配色、间距和排版精致度校准。**不允许交付比这三个产品更粗糙的视觉。**

#### 借鉴的是交互模式，不是视觉抄袭

| 借鉴原则 | 含义 |
|---------|------|
| 对话是主干，时间线是附件 | 中央不再是事件日志可视图，而是对话流；事件折叠进对话气泡 |
| 右栏是上下文画布，不是工具箱 | 不预置 5 个 Tab，根据当前对话自动展示相关产物（文件/diff/截图） |
| 顶部不堆状态 | 状态用小图标点缀在对话节点上，不开 8 字段状态带 |
| 命令面板是入口 | `Cmd+K` 同时承担"开新会话""搜历史""跳到产物"等高频动作 |
| Agent 叙述优先 | 每个 Agent 节点必须含人话叙述；工具日志是叙述的附件不是替代 |
| 输入框永远在 | 空白态、运行态、终态后都可见；用户可中途追问 |

#### 给实现者的自由度

本文件**不限定**以下维度——实现者应参照上述三个产品的最佳实践自行决定：

- 具体配色方案（深色/浅色/自动切换必须支持，但色值由实现者定）
- 字体族与排版尺度（参照 Devin/Claude Code 的精致度即可）
- 动效曲线与过渡时长（参照上述产品的手感）
- 具体组件库选择（Agent Canvas 的组件是推荐起点，但实现者可以用任何 MIT/Apache 组件替代，只要质量达标）
- 图标集（Lucide 是 Agent Canvas 的默认，可替换为同等质量的图标集）

**唯一硬约束**：实现的完成度不得低于上述三个产品中任何一个。如果 UI gate 评审时发现"看起来像 demo 而不是产品"，视为未通过。

### 3.1 三栏对话协作工作台

`>= 1280px` 的桌面布局采用 Claude/Codex 范式——**中央对话流为主干，左栏会话历史 + 工作区导航，右栏上下文产物**。左/右两栏视觉权重远低于中央，用户进入即在对话里。

```text
┌──────────────┬─────────────────────────────┬──────────────────────────────┐
│ Workspaces   │  Conversation                │  Context                       │
│              │                             │                               │
│ [k-moze  ▾]  │  Xirang                      │  Debug  PR #6  Changes  Desktop│
│ + New        │  Agent / Ask                 │  ─────                         │
│              │  ─────────────────────────   │  test-report.md                │
│ ▸ Automations│  [工具卡片：bash: pytest]   │                               │
│   Security   │  [bash 结果折叠卡]          │  ## Test report                │
│   Review     │  [子任务卡：PR #6 11 passed]│  Branch: .../xirang/pull/6     │
│   Wiki       │  [⚠ 用量超额 inline 警告]   │  How tested: ...                │
│              │  [产物卡：test-report.md]    │                               │
│ Recent       │                             │  ## Result summary             │
│              │  ─────────────────────────   │  ┌─ # ─ Test ─ Pass ─┐         │
│ • 修复 pricing│  Ask Xirang to...           │  │ 1 │ Home cleanup   │         │
│   ⏱ PR ready │  [Agent / Ask] [Normal ▾]   │  │ 2 │ GET /api/...    │         │
│              │                             │  │ ...            │         │
│ • Refactor   │                             │  └────────────────┘         │
│   ✕ limited  │                             │                               │
│              │                             │  1. Home workbench cleanup     │
│ • 数据分析    │                             │  ...                           │
│   ✓ passed   │                             │                               │
│              │                             │                               │
│ ⚙ Upgrade    │                             │                               │
└──────────────┴─────────────────────────────┴──────────────────────────────┘
```

#### 3.1.1 左栏：会话历史 + 工作区分类

**不只是一个 UUID 列表，是按工作区分组的会话目录。**

- 顶部：**Workspace switcher**（下拉切换，类似 Devin 的 `k-moze ▾`）。当前工作区名称 + 折叠图标。
- 主导航（按 Enter/点击进入对应分类视图）：
  - `+ New session`（高亮——这是最高频动作）
  - `Automations`、`Security`、`Review`、`Wiki`：按用途分类的会话过滤视图（Devin 的设计）
  - 不分类时全部按时间倒序
- Recent：当前工作区的最近会话列表，**每条都有人类可读的标题与状态指示**：
  - 标题 = 任务前 50-80 字符（从 `agent.action` 事件流中自动抽取或取任务前一句话）
  - 状态指示用**最小化图形**，不是字段卡：
    - ⏱ 等待中（灰色圆）
    - ✓ 已通过（绿勾）
    - ✕ 失败（红叉）
    - ⤴ PR ready（绿箭头）
    - ⚠ 受限（橙点）
  - 时间戳（`2h ago`、`5h ago`），不用精确时间
- 底部：`Upgrade` 按钮（升级模型配额/带宽提示，Devin 模式）。

**会话的右键/长按菜单**（从 Devin 借鉴）：
```
📁 Folder        — 加入分类
✏ Rename        — 改标题
🔗 Copy link     — 复制会话 URL
👁 Hide from team
📅 Schedule Xirang
🔍 Analyze session
```

**会话摘要机制**（必须解决评审中识别的"UUID 对用户零意义"问题）：
- 任务提交时**自动生成标题**：取自然语言前 50-80 字符作为默认标题
- 用户可重命名（右键 → Rename）
- 终态后标题冻结；不再用 UUID 作可读标识

**会话 ID 与本地句柄的关系**：底层仍用 UUID4（`task_id`），但 UI 永远显示用户标题，仅在 hover/复制链接/DevTools 层级暴露 UUID。本地最近任务索引以 UUID 作 key，但渲染时**必须**用标题。

#### 3.1.2 中央：对话协作（核心交互）

**不是事件日志视图，是对话流。** 这是与原设计最大的范式差异。

对话节点从用户输入开始，按时间向下展开，每个节点可以是：

| 节点类型 | 触发者 | 视觉 | 来源 |
|----------|--------|------|------|
| **用户消息** | 用户输入框 | 右侧气泡，无边框 | `user` message |
| **Agent 消息** | LLM 输出的自然语言叙述 | 左侧气泡，带 persona 头像 | 从 LLM 响应中抽取/重组叙述部分 |
| **工具卡片** | Agent 调用 bash/finish | 折叠卡片，可展开看输入输出 | `agent.action` + `tool.observation` |
| **子任务卡** | 后端 sandbox 阶段切换 | 状态色块 + 进度（11/11 passed） | verifier / sandbox state events |
| **产物卡** | Agent 产出文件 | 预览缩略图 + "在右栏打开" | 文件/产物事件 |
| **内嵌警告** | 用量超额/工具错误/沙箱异常 | 橙色窄条，inline 在对话流 | 平台警告事件 |
| **完成信号** | Agent `finish` 或 verifier | 状态徽章 + 终态解释 | 三层完成投影（§5.2） |

**关键设计原则**：

1. **Agent 消息 ≠ 工具日志**：每个 Agent 节点必须含**人话叙述**——"我先跑一下测试，看看哪里不对"，而不是"bash: pytest -q executed"。工具卡片是叙述的附件，不是叙述的替代。
2. **状态徽章点缀对话节点**：`✓ 完成`、`⏱ 运行中`、`⚠ 受限`、`✕ 失败`等状态用小徽章贴在对应节点上，不开独立状态带。
3. **视觉权重金字塔**：用户消息 > Agent 叙述 > 工具卡片 > 输出明细。默认折叠工具明细，用户按需展开。
4. **底部常驻输入框**：跨所有运行状态可见。"Ask Xirang to..." 是 placeholder，发送后输入框不消失，可以**在中途追问、纠正方向、追加指令**（这是监控面板模型完全做不到的）。

**输入框组件**：

```
┌───────────────────────────────────────────────────────────────┐
│ Ask Xirang to...                                              │
│ [Agent / Ask] [Normal ▾]                       🎤  →  │
└───────────────────────────────────────────────────────────────┘
```

- 左侧 persona 切换（`Agent` 自动跑完整闭环 / `Ask` 只回答问题不执行）——借鉴 Devin
- 模式选择器（`Normal` / 自定义模式如 `Browser takeover` / `Read-only`）
- 右侧：语音输入（可选）+ 发送

#### 3.1.3 右栏：上下文产物（动态画布，不是工具箱）

**不是 5 个互斥 Tab，是按当前对话上下文自动出现的预览面板。**

- 默认状态：未选产物时**隐藏**或折叠为窄条（占 < 100px）。右栏不抢视觉权重。
- 触发条件：
  - 对话流出现"产物卡"被点击 → 该文件在右栏打开
  - 对话流进入 Browser/Desktop 模式 → 右栏展开该画面（CDP screencast 或 KasmVNC）
  - verifier 跑出结果 → 右栏展开 test report / diff
- 顶部 Tab 是**当前会话相关的活动产物**，不是固定的全集：
  - 例 1（代码修复）：`Debug / PR #6 / Changes / Desktop`
  - 例 2（浏览器任务）：`Browser / Network / Console / Screenshots`
  - 例 3（数据分析）：`Output.csv / Chart / Notebook`
- 用户可以**关闭任何 Tab**（不再展开某个产物）而不影响其他会话
- 同时只能打开**一个主要内容**，但可以保留多个**摘要卡片**（如 screenshot 缩略图）

**关键反例**（不允许）：右栏不允许出现"Folders / Diff / Terminal / Browser / Artifacts"这种**工具箱式全 Tab 列表**——用户每次都不知道该看哪个 Tab。

#### 3.1.4 顶部状态带：取消

**当前设计**的"8 字段状态带"是评审中识别的最严重问题——典型的飞机驾驶舱。**改为：**

- 顶部**不放**常驻状态栏
- 状态用**点缀式**呈现：
  - 当前会话名 + 状态徽章（⏱ running / ✓ done / ✕ failed）放在中央对话流顶部
  - 用量超额、模型切换等异常情况 → **顶部 alert bar**（只在异常时出现，正常状态不显示）
  - SSE 连接状态在 DevTools / `Cmd+K` 命令面板内查询，不进 UI 视野
- 网络/预算/Provider 准入等元信息 → `Cmd+K` 内嵌查询命令，不常驻

**例外**：Desktop 接管模式（`interactive-browser` / `interactive-desktop`）下，右栏是 Browser 画面，**无顶部状态带**——浏览器画面本身就是主交互面。

### 3.2 响应式

- `1024–1279px`：左栏收为可开合导航，Conversation 与 Context 双栏；Cmd+K 仍是主入口。
- `768–1023px`：Conversation 为主，Context 作为右侧抽屉；输入框与对话区占满。
- `<768px`：单栏 + 顶部 hamburger 抽屉（可切换左/右栏）；Desktop 接管时进入全屏模式，退出入口始终可见。
- 所有固定工具栏、Tab、状态格使用稳定尺寸，动态文本换行或截断，不得推动主布局跳动。

### 3.3 命令面板（`Cmd+K`）

借鉴 Devin 的 Cmd+K 设计——**一个快捷键承担所有高频入口动作**：

```
┌─────────────────────────────────────────────────────────┐
│ 🔍 Type a command or search...        ⌘K              │
├─────────────────────────────────────────────────────────┤
│  Start session with a prompt...                          │
│  Search sessions...                                      │
├─────────────────────────────────────────────────────────┤
│  Actions                  │  Navigation                   │
│  📋 Copy                 │  ➡️ Go to new session         │
│  📌 Pin session           │  ➡️ Go to new ask             │
│  🗄 Archive session       │  ➡️ Go to all sessions         │
│                           │  ➡️ Go to Wiki                 │
└─────────────────────────────────────────────────────────┘
                            ↑ ↑ Navigate   ⏎ Select
```

设计约束：
- `Cmd+K` 全局可触发，无论页面/焦点位置
- 输入框模糊匹配：命令名、会话标题、最近动作
- 单条命令可带二级确认（如"Archive 7 天前的会话"）
- 与 SSE/Snapshot 系统解耦——可作为退化查询入口使用

### 3.4 关键流程

第一版必须完整设计并测试：

1. **新对话空白状态**——首次打开看到引导输入（见 §3.5）。
2. **从空工作区、ZIP 上传或公开 HTTPS Git 三种互斥来源创建会话**，网络重试复用同一 `Idempotency-Key`；Git 未配置受控出口时显示后端返回的能力不可用，不静默改用宿主或浏览器 clone。
3. **对话中追问**——任务运行中用户追加"等等，先别动 config.json"（这是监控面板模型完全做不到的）。
4. **pending → running → terminal 的实时观察**——对话流按 SSE 增量更新。
5. **SSE 断线、重连、事件回放和 snapshot 对账**——对话流显示"实时连接已断开"banner，按 §4.5 行为。
6. **取消运行中对话**——输入框变为"已取消，可继续追问"。
7. **`succeeded` 但 verifier 失败**——对话流中显示 verifier 失败卡片 + 终态徽章。
8. **provider 429、工具协议错误、沙箱错误和清理重试**——inline 警告嵌入对话流。
9. **Desktop 连接、用户接管、用户断线、归还 Agent、任务终止**——右栏主显示 Browser/Desktop 画面。
10. **产物可用、不可用、过期与下载失败**——右栏产物 Tab 显示可用性徽章。

planning、steering、通用 HITL 只显示在实验构建或 feature flag 中；没有 Active 后端契约时，生产工作台不得渲染可操作入口。

### 3.5 空白与引导态

首次进入（无任务）的页面不是"暂无任务"四个字——是一个**引导式对话入口**：

```
┌────────────────────────────────────────────────┐
│                                                │
│       Ask Xirang to build features,             │
│       fix bugs, or work on your code            │
│                                                │
│   [Agent / Ask] [Normal ▾]                      │
│                                                │
│   或拖拽 ZIP / 粘贴 Git URL                     │
│                                                │
│   ─── Recent ───                                │
│   (empty)                                       │
│                                                │
│   提示：                                       │
│   "修复 src/pricing.py 的折扣逻辑..."            │
│   "分析这个日志文件并写一份总结..."              │
│                                                │
└────────────────────────────────────────────────┘
```

要点：
- 输入框**永远在**——空白态、运行态、终态后都可见
- 给 2-3 个示例 prompt 引导用户
- 不展示技术细节（endpoint、状态、token）

## 4. 前端架构

### 4.1 模块边界

```text
src/
  app/                 Router、页面壳、错误边界
  xirang-api/          REST、SSE、Desktop transport 客户端
  domain/              规范化实体、状态投影、reducer
  features/
    task-create/
    task-timeline/
    task-status/
    workspace/
    verifier/
    desktop/
    artifacts/
  upstream/
    agent-canvas/       提取的 UI islands 与来源清单
  design-system/       token、基础控件、图标、可访问性
  tests/
```

依赖方向固定为：

```text
pages/features -> domain -> xirang-api
pages/features -> upstream/design-system
upstream       -X-> xirang-api
```

上游组件不得直接请求 Xirang API，也不得拥有任务状态机。

### 4.2 技术栈

Phase 2 UI PoC 锁定以下兼容栈，版本在建立前端 workspace 时写入 lockfile：

- React 19
- React Router 7
- Zustand
- TanStack Query
- Monaco
- xterm.js
- Lucide
- Vitest + Testing Library
- Playwright

原则：

- TanStack Query 负责 snapshot、files、artifacts 等服务端查询缓存。
- Zustand 只承载当前任务的规范化实时投影和局部 UI 状态。
- SSE event log 是服务端事实流；浏览器 store 不是第二个 TaskStore。
- **SSE transport 不使用浏览器原生 `EventSource`**：后端从 HTTP `Last-Event-ID` 头读取重连位点（`backend/xirang/api/routes.py`），而原生 `EventSource` 既不能设置自定义请求头，也只会带“最后收到”的 `id:` 而非“最后已验证应用”的 ID（§4.5）。改用可自控 header 与重连时机的 fetch-stream SSE（`fetch` + `ReadableStream`，或等价的 fetch-event-source 实现），并自行处理 `: heartbeat` 注释帧。
- 不引入 Redux、前端工作流引擎或 AG-UI，除非 PoC 指标证明当前结构无法满足需求。

### 4.3 Xirang UI Adapter

Adapter 必须把协议细节隔离在单一边界：

- `createTask(input, idempotencyKey)`：`input` 只允许空工作区、ZIP 或 `workspace_source=git` 三选一；Git 字段与 P-TASK 完全一致，不在 UI 发明别名
- `getTaskSnapshot(taskId)`
- `subscribeTaskEvents(taskId, lastEventId)`
- `cancelTask(taskId)`，对终态任务后端返回 `200` + 当前快照（幂等，非错误）；Adapter 以该快照为权威真相返回，不本地推断 `cancelled`
- `downloadArtifact(taskId, artifactId)`，快照 `artifact_available=true` 不保证可下载：产物按 `artifact_retention_seconds`（默认 24h）过期后仍返回 `invalid_state`(409)，须作为一等错误态
- `getWorkspaceView(taskId, path)`，仅在后端契约存在后启用
- `createBrowserSession(taskId)`，`interactive-browser` task（主线，返回经 Broker 中转的 CDP 会话句柄，不含裸 CDP 端点）
- `createDesktopSession(taskId)`，仅 `interactive-desktop` 兼容 task 可用
- `requestHandover(taskId, expectedEpoch)` / `returnControl(taskId, expectedEpoch)`，两个 profile 共用（browser 走 CDP `Input.dispatch*`，desktop 走 KasmVNC）

Adapter 输出领域对象，不向组件暴露 Axios/Fetch/EventSource/Socket 实例或 OpenHands 类型。

**错误领域模型**：Adapter 把后端五个错误 code（`invalid_request` 400 / `task_not_found` 404 / `invalid_state` 409 / `queue_full` 429 / `internal_error` 500）映射为可判别的领域错误，组件据此分流而不解析 HTTP 细节。其中 `task_not_found` 必须能区分“从未存在”与“曾存在、已被后端留存淘汰”两种语义：后者用于把本地最近任务索引降级为“已淘汰”（§3.1），而不是当作请求非法或临时故障。

### 4.4 Normalized UI Store

最小状态结构：

```ts
type TaskProjection = {
  taskId: string;
  snapshot: TaskSnapshot | null;
  eventsById: Map<number, TaskEvent>;
  orderedEventIds: number[];
  toolCalls: Map<string, ToolCallProjection>;
  verification: VerificationProjection;
  connection: EventConnectionState;
  desktop: DesktopProjection | null;
  reconciliation: {
    lastAppliedEventId: number;
    snapshotLastEventId: number | null;
    gapDetected: boolean;
    resyncing: boolean;
  };
};
```

`ToolCallProjection` 保存一次工具调用的 action 与 observation。**关联键按来源分层**：

- **Phase 2 事件（M6 起，`agent.action` 携带 `tool_call_id`）**：以 `tool_call_id` 为唯一主键关联，`provenance=tool_call_id`。
- **MVP 事件（M6 前，`agent.action` 无 `tool_call_id`）**：按 `event_id` 升序归一后依 D6 顺序契约关联，`provenance=ordinal`（详见 §5.1）；以 `(taskId, iteration, 迭代内序号)` 合成稳定本地键入 store，不占用 `tool_call_id` 命名空间。

配对状态为：

- `action_only`
- `complete`
- `observation_without_action`
- `conflict`

**区分“合法无观察”与“异常无配对”**：仅 M6 前的 MVP `tool="finish"` 与 `tool="none"` 按 D6 没有 observation，是合法 `action_only`；M6 起的 `finish` 必须有同 `tool_call_id` 的 `finish_accepted` 或 verifier Observation，缺失即异常。`observation_without_action`、`conflict` 以及 Phase 2 `finish` 缺 Observation 必须可见，不能静默丢弃或按相邻事件猜测。

### 4.5 Snapshot + SSE 对账

首次打开任务：

1. 读取 snapshot，记录 `snapshot.last_event_id`。
2. 以该 ID 建立 SSE；若服务端要求从 0 回放，则客户端按 event ID 去重。
3. 逐事件验证 `task_id`、单调 event ID 和 payload schema。
4. 相同 ID、相同内容视为重复；相同 ID、不同内容视为冲突，停止增量应用并触发全量 resync。
5. 检测到 event ID 缺口时进入 `resyncing`，重新取 snapshot，再从服务端可回放位置恢复。
6. 每次 `task.terminal` 后再取一次 snapshot；只有 snapshot 与事件终态一致，UI 才停止重连。

重连：

1. 使用最后**已验证应用**的 event ID（经 `Last-Event-ID` 头传入），而不是最后收到但未解析的 ID。这要求 fetch-stream SSE，不能用原生 `EventSource`（§4.2）。
2. 指数退避加随机抖动；浏览器 online 事件可提前触发一次重连。
3. **服务端会因慢消费主动断流**：订阅队列积压超过 `subscriber_queue_max_events`（默认 100）时后端关闭该订阅（`backend/xirang/events/broker.py`）。这不是网络故障，而是前端 reducer/渲染跟不上事件速率的信号；被断流后凭最后已应用 ID 重连即可无缝续读（另见 §10.1）。
4. 每 15s（`sse_heartbeat_seconds`）收到一次 `: heartbeat` 注释帧；据此判活，超过约 2× 心跳无任何帧即判定连接疑似断开并进入重连，状态带同步显示。
5. SSE 持续失败时降级为 snapshot 轮询，但页面必须显示“实时连接已断开”。
6. 轮询不得伪造缺失事件；恢复 SSE 后仍按 ID 对账。

客户端不得：

- 因收到 `finish` 就本地写 `succeeded`。
- 因取消按钮返回 200 就本地写 `cancelled`（该 200 携带权威快照，以快照对账，见 §4.3）。
- 因 Desktop 画面停止变化就判断任务完成。
- 依赖**到达顺序**配对 action 与 observation；MVP 事件须先按 `event_id` 升序归一再依 D6 契约关联（§5.1），Phase 2 事件按 `tool_call_id`。

## 5. 对话节点与完成状态

> 本节取代 §3.1 评审前的"时间线"叙述：渲染目标从事件流的时间线列表改为对话流中的节点卡片，配对逻辑不变（§4.4），视觉呈现改为嵌入对话气泡。具体节点类型已在 §3.1.2 列出。

### 5.1 工具卡片与因果配对

工具卡片（`agent.action` + `tool.observation` 渲染为可折叠节点）必须按配对来源分层：

```text
[Agent 叙述] "我先跑一下测试看看哪里不对"
  └─ [工具卡片] bash: pytest -q
       Action:      command="pytest -q"
       Observation: exit=1 · 2 failed, 14 passed
       默认折叠输出明细，hover 标题展开
```

- **配对按来源分层（已裁定 2026-07-29）**：Phase 2 事件（M6 起）按 `tool_call_id` 关联，`provenance=tool_call_id`。UI-1 消费 M6 前的 MVP 事件时 `agent.action` 无 `tool_call_id`——依 D6 顺序契约（有效 `bash` 的 action 紧邻其唯一 observation；`finish`/`none` 无 observation；一轮多 tool call 时每个 action 紧邻其 `status=error` observation）做**确定性顺序配对**，`provenance=ordinal`。前提是先按 `event_id` 升序归一，绝不依赖到达顺序；配对卡片标注 provenance，与 ID 配对在审计上可区分。事件一旦带 `tool_call_id`（M6 后）即以 ID 为唯一键并忽略顺序，回归 `docs/design-phase2.md` P-UI-2 目标语义。
- 此条**显式覆盖** `调研报告/…设计规范总纲` §2.4"必须按相邻 `event_id` 顺序配对、不得假设外键"：`tool_call_id` 是目标态唯一因果键，顺序配对仅为消费未升级 MVP 事件的过渡兼容层，不是长期契约。
- M6 前的 MVP `tool="finish"`、`tool="none"` 是合法的无 observation action（§4.4）；M6 起只有 `none` 保持无 Observation，`finish` 必须按 ID 闭合。未执行成功的模型响应、平台解析错误、provider 拒绝和本地 schema 拒绝使用不同错误卡。
- stdout/stderr 是不可信文本，默认转义，长输出折叠和虚拟化。
- 原始事件仍可按 `event_id` 审计模式查看（Cmd+K 命令面板触发"显示原始事件"）；配对卡片不能删除证据。

### 5.2 三层完成投影

| 层 | 来源 | UI 文义 |
|---|---|---|
| 平台终态 | task snapshot / `task.terminal` | 平台是否合法停止、导出和收口 |
| Agent 完成声明 | `finish` action | Agent 是否认为任务完成 |
| Verifier | verification 事件/快照 | 已声明的客观条件是否通过 |

典型组合：

- `succeeded` + Agent finish + verifier passed：显示“平台已收口，验证通过”。
- `succeeded` + Agent finish + verifier not configured：显示“平台已收口，未配置验证”，不得写“任务正确完成”。
- 非成功终态 + verifier failed：以平台终态为主，verifier 作为诊断。
- verifier failed 后继续纠偏：保持 `running`，展示纠偏次数和独立预算。

## 6. Workspace 视图

### 6.1 Files / Diff

优先复用 Agent Canvas 的文件树、编辑器壳和 diff 表现层，但数据源、路径权限和加载语义由 Xirang API 定义。当前 MVP 只有成功终态的 `workspace.zip`，没有运行中工作区读取或权威 diff API，因此首批边界是：

- 文件路径始终相对任务 workspace。
- 不允许 UI 构造宿主绝对路径。
- `Files/Editor` 在 artifact available 后按需读取最终 ZIP；大文件不自动展开，二进制文件只显示元数据，路径不存在和任务已回收有独立状态。
- ZIP 索引与解压在 Web Worker 中完成，先读目录、按需解压单文件；文本预览默认上限 1 MiB，禁止把 HTML/SVG 当可执行 DOM 注入，释放不再使用的 Blob URL。服务端 100 MiB artifact 上限不等于浏览器应一次性解压 100 MiB。
- 运行中 Files 与 Diff 显示“后端能力未启用”的禁用态，不轮询容器、不从相邻事件猜文件变化，也不使用浏览器本地上传副本生成“权威 diff”。
- M8 内部的初始/候选 manifest 只服务 verifier；将其开放为通用 workspace/diff API 需要独立契约和 gate。
- Editor 默认只读；可编辑工作区属于新的产品能力，未获批前不得通过前端绕过 Agent。

### 6.2 Terminal

第一阶段复用 xterm.js 只读呈现工具命令与输出，数据来自事件投影。

- 不把 Agent Canvas 当前 terminal 描述为交互式 shell。
- 用户可交互 Terminal 依赖独立 PTY/会话契约、输入授权、审计、预算和清理，仍按 roadmap R9 晋级。
- Terminal 输入框在后端能力不存在时不得显示为可用。

### 6.3 Browser / Desktop

浏览器场景的主线是 `interactive-browser`：Browser 视图以 CDP `Page.startScreencast` 帧流渲染到前端 Canvas，用户接管时前端事件转 CDP `Input.dispatch*`（见 §7 Interactive Browser UX）。三种呈现必须在 UI 上明确区分，避免用户把静态证据误认为正在操作的实时会话：

- `headless-browser`：一次性脚本化任务，仅截图、URL、DOM/动作证据视图，无实时观察/接管。
- `interactive-browser`（**主线**）：CDP screencast 实时画面 + 接管；无桌面/WM/VNC。
- `interactive-desktop`（兼容 profile）：KasmVNC 实时显示 transport，仅用于浏览器以外的真实 GUI（见 §7bis）。

## 7. Interactive Browser UX（浏览器主线）

### 7.1 产品边界

Phase 2 的浏览器主线是 `interactive-browser`，实现必须通过 Sandbox/Browser PoC gate（Browser-0 已用运行时证据验证，见 §11）。目标环境是：

- 容器内仅 Chrome/Chromium + 一个 CDP 出口，**无桌面环境、无窗口管理器、无远程桌面服务**。
- Agent 通过 CDP/DOM/Accessibility/扩展做协议级精细控制（不依赖视觉）。
- 用户观察走 CDP `Page.startScreencast` 帧流渲染到前端 Canvas；接管时前端键鼠事件转 CDP `Input.dispatch*`。
- Agent 与用户共享**同一 Chrome session/profile、cookie、tab 和下载目录**。
- 默认无网络；网络只经受控出口策略开启。

Chrome 远程调试端口仅监听 `127.0.0.1`，不直接暴露容器端口——所有显示与控制请求必须经控制面的 **CDP Broker** 中转（鉴权、审计、会话锁、下载策略、PII 过滤）。CDP 等价于浏览器级 root，是文件传输/下载/剪贴板 enforcement 的唯一 enforcement point。

### 7.2 显示状态

```text
connecting -> connected -> reconnecting -> disconnected
                                    \----> terminated
```

显示断线只影响用户观察，不自动改变 Agent 控制权或任务终态。重连必须连接原 session，不得创建第二个 Chrome profile。

### 7.3 控制状态

```text
agent_control
    |
    v
handover_requested
    |
    v
user_control
    |
    v
returning_control
    |
    +--------> agent_control

任一非终态状态 --任务结束/取消--> terminated
```

规则：

- 只有 `user_control` 时，UI 才发送键盘、鼠标、剪贴板或窗口控制输入。
- `handover_requested` 必须等 Agent 到达可交接点；不得在半个点击、下载写入或浏览器导航中静默抢占。
- 每次控制权变更携带单调 `control_epoch`。过期 epoch 的输入和归还请求必须被拒绝。
- 用户断线不得静默自动归还控制权。断线后的所有权、空闲超时和管理员回收策略在实现前仍需产品裁定。
- 任务取消优先于任何交接；终态后所有输入令牌失效。

### 7.4 控制条

Desktop 顶部固定显示：

- 观察连接状态。
- 当前控制者：Agent / 用户 / 交接中。
- 请求接管或归还按钮。
- 网络状态和策略摘要。
- 分辨率/延迟降级提示。
- 退出全屏按钮。

输入区域必须显示清晰的只读遮罩；不能仅用按钮颜色暗示是否可操作。

### 7.5 Session 与令牌

- Browser session 与 `task_id`、sandbox instance 和 Chrome profile 一一绑定；CDP 端点经 Broker 中转，不直接暴露。
- 显示令牌与控制令牌分离，均为短生命周期、单任务作用域。
- 控制令牌绑定 `control_epoch`，不得访问宿主、控制面管理 API 或其他任务。
- 令牌不得进入 URL query、workspace、浏览器 profile、事件文本或下载产物。
- Browser session 生命周期不得长于任务清理生命周期。

### 7.6 网络与证据

- 默认 `network=off`。
- 开启后显示 `restricted`，并可查看允许目标、剩余额度和拒绝记录。
- 私网、宿主、容器控制接口、云元数据和未授权域名不可达。
- 浏览器截图、URL、DOM 摘要、下载产物和用户输入事件记录来源时间与 `control_epoch`。
- 浏览器画面（CDP screencast）是观察证据，不是 verifier 结果。

### 7bis. Interactive Desktop UX（兼容 profile）

`interactive-desktop` 仅用于浏览器以外的真实 GUI 程序，不是浏览器任务的默认路径。其 UX 与上述 §7.1–7.6 共用同一显示/控制状态机（`connecting/…/disconnected`、`agent_control/…/returning_control`、`control_epoch`、控制条、令牌分离），差异仅在显示 transport：`interactive-desktop` 用 KasmVNC（WebSocket + noVNC）实时桌面流渲染整屏，而非 CDP screencast 的浏览器 viewport。KasmVNC 的 DLP 作为文件传输/剪贴板 enforcement 第一道防线，控制面代理为第二道。只有必须真实 GUI 或整屏捕获的任务才走此 profile。

## 8. Sandbox 镜像在 UI 中的投影

### 8.1 `interactive-browser` 主线镜像（生产候选）

浏览器生产主线镜像为 Xirang 自建最小镜像：仅 Chrome + CDP 出口，无桌面/WM/VNC/nginx/s6。仓库内可复核骨架是 `ubuntu:24.04` + Google 官方 Chrome `.deb`。Browser-0 已观察 CDP `/json/version`、真实 PNG、177 MiB/25 PIDs、容器 loopback 和 Chrome 自身 sandbox；但所用 seccomp 是 `defaultAction: ALLOW` 的 PoC，生产 default-deny profile 尚未过 gate。Browser-1 才引入每任务 Broker sidecar、控制面反向代理与 `Page.startScreencast`；UI 不得把这些能力描述为已实现。

### 8.2 `interactive-desktop` 兼容镜像

兼容 profile 候选为 Xirang 自建 `debian:12-slim` 或 Ubuntu 24.04 + KasmVNC 1.4.0 + Chromium/Chrome + openbox，仅用于浏览器以外 GUI。此前“Desktop-0 8/8 已通过”的引用没有仓库内镜像和结果证据，已撤回；UI 只能显示 planned/gated，直到 Desktop-0 可重复运行。

### 8.3 Webtop（已被拒的历史对照）

`lscr.io/linuxserver/webtop:ubuntu-xfce` 曾作为功能 PoC 对照，已判定**不进入生产**：三轮独立证据一致，6/10 安全不变量硬失败（Selkies 后端 `file_transfers` 回退 `upload,download`、master token 落启动日志、Chromium wrapper 强制 `--no-sandbox`、s6/root bootstrap 与只读根 + UID 10001 + capability 冲突），根因架构性、无一修复。其编排层模式（internal network 出口阻断、named volume 生命周期、sudo 禁用）可借鉴。UI 只把它标为历史对照，不得展示为可选生产镜像。官方文档将 `/config` 定义为完整 home directory，UI 不得把它表现成无敏感状态的普通“配置目录”。

2026-07-28 的两轮真实运行实验已完成（`docs/desktop0-webtop-experiment-2026-07-28.md`）。当前 digest 中显式 Wayland 可用，空闲快照约 197.5 MiB/99 PIDs；显式任务卷同任务恢复、跨任务隔离和 1.87s 清理通过。但直接生产 gate 失败：显式 `none` 与 HARDEN 空值都被 Selkies 回退为 `upload,download`，master token 会写入启动日志，Chromium wrapper 强制 `--no-sandbox`，s6/root bootstrap 也不能兼容 UID 10001 + 只读根边界。官方通用文档、具体 tag、固定 digest 和主机运行结果必须分开显示。

PoC 约束据此收紧：

1. 固定 OCI index 与目标平台子 manifest，不依赖浮动 `ubuntu-xfce` tag。
2. 功能兼容轨设置 `HARDEN_DESKTOP=true`、`START_DOCKER=false` 并请求关闭 sharing/collaboration、clipboard、file transfer、audio、microphone、gamepad 和 Selkies command；每项必须经负向请求验证，不能因控件隐藏就显示为“已禁用”。
3. 生产主线输出 Xirang 自维护最小镜像的固定 digest；Webtop 保留为功能/性能对照，不再作为默认生产基座。
4. 不采用 privileged、Docker socket、`seccomp=unconfined`、`--no-sandbox`，不引入 OpenHands Agent Server/ACP/OpenVSCode 或宿主敏感挂载。
5. 记录基础/平台子 manifest digest、生产候选 digest、SBOM、漏洞扫描、支持架构、镜像体积、冷拉取、冷/热启动、空闲/活动内存、显示带宽和单位任务成本。
6. Webtop 的 root bootstrap/写入模型已证明不兼容；不得为了保留上游 UI 栈降低沙箱边界。任何后续重派生实验必须重新通过全部 gate，不能继承“功能轨通过”的结论。
7. Desktop profile 状态来自平台 volume ledger，至少区分 `creating / mounted / restored / deleting / deleted / cleanup_failed`。仅容器 ready 或存在 Docker 匿名卷时，不显示“profile 已隔离/可恢复”。
8. `/config` 仅绑定一个 task-scoped Desktop session；同任务恢复保持 volume identity，跨任务始终新建。UI 不展示 cookie、token 或完整 home 内容，用户产物通过独立导出 API 返回。
9. `/config/ssl/cert.key`、浏览器 cookie/storage、控制 token 和内部日志属于禁止导出的敏感 profile 数据；Files/Artifacts 只能展示 workspace 导出清单，不能浏览整个 `/config`。

旧 `ghcr.io/opendevin/sandbox` 只保留在证据矩阵中作为被拒绝的历史对照。最新 OpenHands Agent Server 只提供 Browser/Desktop 代码和测试思路，不进入运行时依赖。

UI 只显示 profile、镜像版本短标识和健康状态，不暴露宿主镜像路径或内部 registry 凭据。安全能力使用 `requested / verified / failed` 三态：只有运行时负向验证通过才显示为 `verified`；镜像名称、环境变量或 `Secure Mode` 日志均不是充分证据。

## 9. 复用与自研矩阵

| 能力 | Agent Canvas 复用方式 | Xirang 工作 |
|---|---|---|
| 三栏/可调整工作台 | 提取布局与 resize 交互 | 替换路由和领域状态 |
| Conversation/Timeline 外观 | 提取消息、工具卡、空态 | 按 Xirang 事件重建因果分组 |
| Files / Monaco / Diff | 复用表现层 | Xirang 文件 API、权限、回收态 |
| xterm.js | 复用只读终端壳 | 事件投影；交互 PTY 另立契约 |
| Browser 面板 | 复用 chrome bar/空态/截图组件 | 三态区分：headless 静态证据 / interactive-browser CDP screencast（主线）/ interactive-desktop KasmVNC transport |
| Sidebar / Tabs / Icons | 直接或轻度改造 | Xirang IA、文案、可访问性 |
| REST/SSE | 不复用 | Xirang Adapter、Last-Event-ID、重连 |
| Store | 不复用业务 store | Normalized UI Store、reconciliation |
| 状态与终态 | 不复用 | 平台/Agent/verifier 三层投影 |
| Browser/Desktop 接管 | 不复用 | Browser session（CDP）与 Desktop session、lease/epoch、输入授权 |
| OpenHands Auth/Git/MCP/Automation 领域模型 | 不采用 | Git source 使用 Xirang M9 自有契约；其余未来按 Xirang spec 独立设计 |

## 10. 质量约束

### 10.1 性能

PoC 目标（增量 reducer 与虚拟化不只关乎流畅，更是**不被服务端因慢消费主动断流**的硬约束，见 §4.5）：

- 本地控制面可用时，任务页骨架 P75 小于 1.5s。
- 500 个事件完成首次规范化与折叠渲染 P95 小于 250ms。
- 增量事件 reducer P95 小于 8ms，不因单事件触发全量列表重算。
- 2,000 个事件时仍保持主线程可操作；时间线使用虚拟化。订阅队列上限（默认 100）意味着积压超限即被后端断流，虚拟化与增量应用必须让消费速率稳定高于事件产出速率。
- SSE 重连不重复渲染、不重复提示、不创建新任务。
- Desktop 输入到画面反馈的交互延迟需单独记录 P50/P95；阈值由 PoC 基线后裁定。

### 10.2 可访问性

- WCAG 2.2 AA。
- 全流程可键盘操作；焦点状态不依赖颜色。
- 时间线只在完整 action/observation 组完成或关键终态时播报，不逐 token 播报。
- Desktop 接管前后均有文本状态、焦点管理和屏幕阅读器提示。
- `prefers-reduced-motion` 下移除位移、缩放和非必要完成动效。

### 10.3 安全

- 所有任务文本、文件名、diff、stdout/stderr、网页标题均按不可信内容渲染。
- Markdown 禁止任意 HTML，链接和资源协议使用 allowlist。
- API Key、Desktop token、受控出口凭据不得进入前端持久存储。
- localStorage 只保存非权威 task handle、布局偏好和主题；提供一键清除。
- 前端不得直接连接 Docker、Chrome DevTools 或容器显示端口。

### 10.4 可观察性

记录但不包含敏感 payload：

- 页面与 Adapter 版本。
- snapshot 请求延迟和失败率。
- SSE 首连、重连、缺口和冲突次数。
- reducer/schema 拒绝次数。
- Desktop 显示连接、控制交接延迟和过期 epoch 拒绝数。
- 产物下载结果。

## 11. PoC 与实施 Gate

### Gate UI-0：上游可提取性

范围：从固定提交提取工作台壳、Timeline 示例、Files、Diff、只读 Terminal、Browser screenshot 六个 UI island。

通过：

- 不启动 OpenHands Agent Server 也能构建和运行。
- bundle 中不包含 OpenHands Socket.IO/Automation 运行路径。
- 许可证清单完整。
- 工作台壳、至少一种 Timeline tool card、Files 与 Diff 可由 Xirang mock domain objects 独立渲染；Terminal 与 Browser 逐项记录“复用”或“参考后重写”的结论，不以复用率作为质量目标。

停止/调整：

- 若解除领域耦合的改动超过相同组件自建成本，保留视觉参考并重写该组件。
- 不为提高复用率改变 Xirang 后端契约。

### Gate UI-1：真实 MVP 任务工作台

通过：

- 连接真实 Xirang API，覆盖空/ZIP/Git 创建、六状态、七个 MVP 事件、取消、SSE 重连、产物下载。
- 成功终态可从 `workspace.zip` 打开只读 Files/Editor；运行中 Files 和 Diff 明确禁用，不发出后端不存在的请求。
- 事件重复、乱序、缺口、schema 错误和 snapshot 冲突故障注入均有确定行为。
- 与当前 API/CLI 对同一任务的终态、usage、最后 event ID 一致。

### Gate UI-2：Gate 0 与 verifier

通过：

- Action/Observation 100% 按 `tool_call_id` 投影；异常配对不被隐藏。
- 平台终态、Agent finish、verifier 三层组合测试全覆盖。
- 四模型 campaign 失败指纹可在 UI 中区分模型、供应商、平台和沙箱层。

### Gate Browser-0：`interactive-browser` 功能 PoC（浏览器主线，部分通过 2026-07-28）

对象为 Xirang 自建 `interactive-browser` 镜像（Chrome + 可选 Xvfb + CDP 出口，无桌面/WM/VNC，`sandbox/browser/`）。以下是功能证据，不是完整生产安全证据：

- 容器以 uid 10001 启动、PID 1 = tini，全进程 uid 10001，0 root 常驻进程。
- CDP `/json/version` 返回 HTTP 200；Browser-0 中远程调试端口仅监听容器 loopback，未暴露到宿主或外部网络。CDP Broker 尚未实现，属于 Browser-1。
- Chrome 自身 sandbox 生效：全进程 0 个 standalone `--no-sandbox`；sandboxed renderer 在独立 user+pid namespace。生产 default-deny seccomp 仍须正/负向验证。
- 完整 CDP 会话跑通：target WebSocket 升级（HTTP 101）→ `Page.navigate` → `Page.captureScreenshot` 产出真实 PNG——用户观察的 screencast/screenshot 渲染管线成立。
- 默认无网络（internal bridge），公网 IP/DNS 不可达。
- 显式 named volume 挂 `/config`，marker 持久化/跨容器复用/跨任务隔离/终态清理 0 残留（登录态落此卷）。
- 本机单实例资源测点 177 MiB / 25 PIDs，不作为生产 SLO。

### Gate Browser-1：CDP Broker、接管与故障（后续阶段）

通过：

- CDP Broker 鉴权、审计、会话锁（Agent 干活时用户默认只读）、下载策略（`Browser.setDownloadBehavior`）、PII 过滤（cookie/header/密码字段不裸推前端）。
- Agent 自动化与用户观察指向同一 Chrome 会话；控制权 `control_epoch` 状态机，过期输入被拒。
- 用户断线重连回原会话，不创建第二个 Chrome 状态；断线不静默自动归还控制权。
- 浏览器崩溃、CDP 断线、控制面重启、用户断线、任务超时和取消故障注入后无残留容器/Chrome/会话/令牌。
- 并发任务 cookie/cache/download/profile 完全隔离。
- `--headless=new` vs Xvfb+headed 的扩展兼容性与资源对比后冻结默认值。
- 从 Docker 当前默认 profile 派生生产 default-deny seccomp；证明 Chrome 可运行，同时危险 namespace、非预期 syscall、宿主/私网访问仍被拒绝。

### Gate Desktop-0：最小桌面功能基线（待复现）

先在仓库内补齐自建 `KasmVNC + openbox + Chromium/Chrome` 镜像、固定 digest、运行脚本和结果文件，再逐项验证 uid 10001、0 root 常驻进程、只读根、`cap_drop=ALL`、`no-new-privileges`、Chrome sandbox、生产 seccomp、默认拒网、task-scoped `/config` 卷隔离与零残留。Webtop 只保留为功能/资源反例，不进入生产依赖。

Desktop-0 只证明最小镜像可运行，**没有证明**控制面代理、同一会话接管、断线恢复、DLP 后端关闭或平台生命周期集成；这些全部属于 Desktop-1，不能在 UI 标为 available。

### Gate Desktop-1：接管、故障与资源

通过：

- 控制状态机、epoch、防过期输入和取消竞态测试通过。
- 浏览器崩溃、显示断线、控制面重启、用户断线、任务超时和取消后无残留。
- 并发任务 cookie、cache、clipboard、download、profile、token 完全隔离。
- 记录冷/热启动、镜像体积、空闲/活动内存、CPU、`/dev/shm`、显示带宽、P95 交互延迟和单位任务成本。
- 运行 1/1.5/2 GiB、384/512 PIDs、shm 256/512/1024 MiB × 真实页面/多标签容量矩阵，并分别覆盖该 tag 默认 X11 与显式 Wayland；不得复用 MVP 的 512 MiB/128 PIDs 默认值。

Desktop-0/1 未通过时，Phase 2 UI 仍可交付任务工作台和只读 Browser evidence，但不得把 Desktop 标为可用。

## 12. 上游维护策略

- `docs/phase2-evidence-matrix.md` 记录每次采用的上游提交、包版本和许可证。
- `upstream/agent-canvas/UPSTREAM.md` 在实际建前端时记录来源文件、原始路径、提交、修改原因和本地测试。
- 每次升级先跑视觉回归、组件测试和 Adapter contract tests，再决定合并。
- 安全修复可单独 cherry-pick；不自动同步 OpenHands 业务功能。
- 每季度检查归档仓库指向、主仓目录、npm 包和许可证是否变化。

## 13. 明确拒绝与后续 gate

明确拒绝：

- 完整 fork 并部署 OpenHands Agent Canvas 产品栈。
- 用 OpenHands Socket.IO 或 Agent Server 替换 Xirang SSE/控制面。
- 为复用 UI 而复制第二套任务状态机。
- 把 Browser screenshot 伪装成可交互 Desktop。
- 把只读 xterm 伪装成用户 shell。
- 在后端契约不存在时展示 planning、steering、HITL 的可用按钮。

首批已冻结：终态 artifact-backed Files/Editor 只读，运行中 Files/权威 Diff 禁用；前端与控制面同源部署；单一可信用户；Desktop 接管期间墙钟预算继续计算。

后续 gate：

1. `user_control` 断线时绝不静默交还 Agent；Browser-1/Desktop-1 验证同用户重连以及取消/租约到期策略后再冻结超时值。
2. 第一批受控出口目标域、下载类型和凭据代理须由真实 Browser 场景驱动。
3. 用户直接修改 workspace、跨域部署、认证/RBAC 和多租户延期，进入前先升级产品契约。

## 14. 资料索引

- Xirang 真实运行：本地原始 `campaign/REPORT.md`；可移植结论见 `docs/phase2-evidence-matrix.md` 与 M6 脱敏 fixture
- Phase 2 证据：`docs/phase2-evidence-matrix.md`
- 产品与技术：`docs/spec-phase2.md`、`docs/design-phase2.md`
- UI 调研：`调研报告/用户入口竞品调研与方案建议-2026-07.md`
- 交互/视觉输入：`调研报告/Xirang用户入口-交互设计规范-2026-07.md`、`调研报告/Xirang用户入口-设计规范总纲-2026-07.md`
- Devin 观测：`调研报告/Devin产品设计分析/`
- OpenHands Agent Canvas 文档：<https://docs.openhands.dev/openhands/usage/agent-canvas>
- OpenHands 主仓：<https://github.com/OpenHands/OpenHands>
- Agent Canvas 独立仓库（Beta / 发布与历史证据）：<https://github.com/OpenHands/agent-canvas>
- OpenDevin legacy sandbox package：<https://github.com/orgs/OpenDevin/packages/container/package/sandbox>
