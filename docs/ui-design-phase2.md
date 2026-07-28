# Xirang UI 技术设计（Phase 2 · 草案）

> **状态：Proposed / Draft。**
>
> 本文件定义 Phase 2 用户工作台的产品投影、前端架构、开源复用边界、Desktop 交互和验证门槛。产品语义以 `docs/spec-phase2.md` 为准，后端协议与运行时语义以 `docs/design-phase2.md` 为准；本文件不得新增任务状态、终止原因、安全能力或后端已实现事实。
>
> `调研报告/` 下的竞品分析、交互规范和视觉规范是设计输入，不是当前契约。与本文件冲突时，以 Phase 2 spec/design 的已批准条款为准；旧材料中把 planning、steering、通用 HITL 写成“核心可用”的部分不再作为实现依据。

## 1. 设计结论

Phase 2 UI 不是聊天框外壳，也不是被动展示日志的“薄客户端”。它是 Cloud Agent Platform 的**任务控制工作台**，承担五项一等职责：

1. 创建、取消、恢复观察任务，并诚实呈现平台生命周期。
2. 把 Agent 行动、工具观察、预算、模型错误和 verifier 结果组织为可追踪的因果时间线。
3. 提供 Files、Diff、Terminal、Browser、Artifacts 等同一任务工作区视图（Browser 视图主渲 `interactive-browser` 的 CDP 画面，兼容 `interactive-desktop` 时切 KasmVNC transport）。
4. 呈现 Agent 与用户对同一 Chrome 会话的观察、接管和归还控制权。
5. 暴露模型准入、网络授权、资源预算、连接状态和失败指纹，不用“成功”掩盖产物未通过验证。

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

**选型裁定**：以 OpenHands Agent Canvas 的布局、组件和测试基础作为提取式二开上游；不采用 OpenHands Runtime、Agent Server、Socket.IO 协议、任务状态机、鉴权、Git/MCP/Automation 领域模型。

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

### 3.1 桌面工作台

`>= 1280px` 使用三栏工作台：

```text
┌──────────────┬─────────────────────────────┬──────────────────────────────┐
│ Tasks        │ Execution                   │ Workspace                    │
│              │                             │                              │
│ New task     │ Prompt / system notices     │ Files  Diff  Terminal        │
│ Recent local │ Action + Observation groups │ Browser  Artifacts   │
│ task handles │ Verifier / final result     │                              │
└──────────────┴─────────────────────────────┴──────────────────────────────┘
```

- **左栏**：新建任务、当前 task handle、仅本地保存的最近任务索引。索引不是后端历史，不得暗示跨设备、跨控制面或重启可靠。
- **中栏**：任务说明、平台通知、按 `tool_call_id` 聚合的执行时间线、Agent `finish`、verifier 和最终收口。
- **右栏**：`Files / Diff / Terminal / Browser-Desktop / Artifacts` Tabs。右栏可以调整宽度，不允许出现卡片套卡片。
- **顶部状态带**：平台生命周期、Agent 完成声明、verifier、provider/model 准入、预算、SSE、Desktop、网络状态并列显示。

顶部不得用一个绿色 `Success` 合并所有结果。至少分开：

| 维度 | 示例 |
|---|---|
| 平台生命周期 | `running` / `succeeded` / `failed` / `limit_exceeded` / `cancelled` |
| Agent 声明 | 未声明 / 已调用 `finish` |
| Verifier | 未配置 / 排队 / 运行 / 通过 / 失败 / 错误 |
| 模型准入 | Verified / Experimental / Blocked |
| 网络 | Off / Policy pending / Restricted / Denied |

### 3.2 响应式

- `1024–1279px`：左栏收为可开合导航，Execution 与 Workspace 双栏。
- `768–1023px`：Execution 为主，Workspace 作为右侧抽屉；状态带允许两行，不隐藏关键状态。
- `<768px`：单栏，顶端状态摘要 + Timeline；Workspace 通过底部 Tabs 进入。Desktop 接管时进入全屏模式，退出入口始终可见。
- 所有固定工具栏、Tab、状态格和 Desktop 控制条使用稳定尺寸，动态文本换行或截断，不得推动主布局跳动。

### 3.3 关键流程

第一版必须完整设计并测试：

1. 创建空工作区任务。
2. 上传 ZIP 并创建任务，网络重试复用同一 `Idempotency-Key`。
3. pending → running → terminal 的实时观察。
4. SSE 断线、重连、事件回放和 snapshot 对账。
5. 取消排队任务、运行任务和 `termination_pending`。
6. `succeeded` 但 verifier 失败。
7. provider 429、工具协议错误、沙箱错误和清理重试。
8. Desktop 连接、用户接管、用户断线、归还 Agent、任务终止。
9. 产物可用、不可用、过期与下载失败。

planning、steering、通用 HITL 只显示在实验构建或 feature flag 中；没有 Active 后端契约时，生产工作台不得渲染可操作入口。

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
- 不引入 Redux、前端工作流引擎或 AG-UI，除非 PoC 指标证明当前结构无法满足需求。

### 4.3 Xirang UI Adapter

Adapter 必须把协议细节隔离在单一边界：

- `createTask(input, idempotencyKey)`
- `getTaskSnapshot(taskId)`
- `subscribeTaskEvents(taskId, lastEventId)`
- `cancelTask(taskId)`
- `downloadArtifact(taskId, artifactId)`
- `getWorkspaceView(taskId, path)`，仅在后端契约存在后启用
- `createBrowserSession(taskId)`，`interactive-browser` task（主线，返回经 Broker 中转的 CDP 会话句柄，不含裸 CDP 端点）
- `createDesktopSession(taskId)`，仅 `interactive-desktop` 兼容 task 可用
- `requestHandover(taskId, expectedEpoch)` / `returnControl(taskId, expectedEpoch)`，两个 profile 共用（browser 走 CDP `Input.dispatch*`，desktop 走 KasmVNC）

Adapter 输出领域对象，不向组件暴露 Axios/Fetch/EventSource/Socket 实例或 OpenHands 类型。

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

`ToolCallProjection` 以 `tool_call_id` 为主键，分别保存 action 与 observation。状态为：

- `action_only`
- `complete`
- `observation_without_action`
- `conflict`

后两者必须作为协议/恢复异常可见，不能静默丢弃或按相邻事件猜测。

### 4.5 Snapshot + SSE 对账

首次打开任务：

1. 读取 snapshot，记录 `snapshot.last_event_id`。
2. 以该 ID 建立 SSE；若服务端要求从 0 回放，则客户端按 event ID 去重。
3. 逐事件验证 `task_id`、单调 event ID 和 payload schema。
4. 相同 ID、相同内容视为重复；相同 ID、不同内容视为冲突，停止增量应用并触发全量 resync。
5. 检测到 event ID 缺口时进入 `resyncing`，重新取 snapshot，再从服务端可回放位置恢复。
6. 每次 `task.terminal` 后再取一次 snapshot；只有 snapshot 与事件终态一致，UI 才停止重连。

重连：

1. 使用最后**已验证应用**的 event ID，而不是最后收到但未解析的 ID。
2. 指数退避加随机抖动；浏览器 online 事件可提前触发一次重连。
3. SSE 持续失败时降级为 snapshot 轮询，但页面必须显示“实时连接已断开”。
4. 轮询不得伪造缺失事件；恢复 SSE 后仍按 ID 对账。

客户端不得：

- 因收到 `finish` 就本地写 `succeeded`。
- 因取消按钮返回 200 就本地写 `cancelled`。
- 因 Desktop 画面停止变化就判断任务完成。
- 按相邻 `event_id` 绑定 action 与 observation。

## 5. 时间线与完成状态

### 5.1 因果分组

每个工具调用渲染为一个可折叠组：

```text
Iteration 7
  Action      bash: pytest -q
  Observation exit=1 · 2 failed, 14 passed
  Verifier    不适用
```

- action 与 observation 按 `tool_call_id` 关联。
- 未执行成功的模型响应、平台解析错误、provider 拒绝和本地 schema 拒绝使用不同错误卡。
- stdout/stderr 是不可信文本，默认转义，长输出折叠和虚拟化。
- 时间线原始事件仍可按审计模式查看；分组视图不能删除证据。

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

优先复用 Agent Canvas 的文件树、编辑器壳和 diff 表现层，但数据源、路径权限和加载语义由 Xirang API 定义。

- 文件路径始终相对任务 workspace。
- 不允许 UI 构造宿主绝对路径。
- 大文件、二进制文件、路径不存在和任务已回收都需独立状态。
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

`interactive-desktop` 仅用于浏览器以外的真实 GUI 程序，不是浏览器任务的默认路径。其 UX 与上述 §7.1–7.6 共用同一显示/控制状态机（`connecting/…/disconnected`、`agent_control/…/returning_control`、`control_epoch`、控制条、令牌分离），差异仅在显示 transport：`interactive-desktop` 用 KasmVNC（WebRTC + WebSocket）实时桌面流渲染整屏，而非 CDP screencast 的浏览器 viewport。KasmVNC 的 DLP 作为文件传输/剪贴板 enforcement 第一道防线，控制面代理为第二道。只有必须真实 GUI 或整屏捕获的任务才走此 profile。

## 8. Sandbox 镜像在 UI 中的投影

### 8.1 `interactive-browser` 主线镜像（生产候选）

浏览器生产主线镜像为 Xirang 自建最小镜像：仅 Chrome + CDP 出口，无桌面/WM/VNC/nginx/s6。已验证的两条基础镜像路径——`ubuntu:24.04` + Google 官方 Chrome `.deb`（`sandbox/browser/` 骨架即用此路径），或 `debian:12-slim` + 仓库 `chromium` + `chromium-sandbox`。Chrome sandbox 经自定义 seccomp（放行 `clone/clone3/unshare/setns`）+ SUID helper 在全硬化下恢复，全进程 0 个 `--no-sandbox`。Browser-0 功能基线已用运行时证据验证（CDP `/json/version` HTTP 200、真实 PNG 截图、177 MiB/25 PIDs）。CDP 端点仅监听 `127.0.0.1`，UI 经控制面 CDP Broker 中转渲染 `Page.startScreencast`，不直接暴露容器端口。

### 8.2 `interactive-desktop` 兼容镜像

兼容 profile 镜像为 Xirang 自建 `debian:12-slim` + KasmVNC 1.4.0 + Chromium 150 + openbox（Desktop-0 已 8/8 通过安全不变量：非 root、只读根、`cap_drop=ALL`、Chrome sandbox、0 root 进程、令牌不落日志、卷隔离、默认拒网）。仅用于浏览器以外 GUI。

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
| Auth/Git/MCP/Automation | 不采用 | 未来按 Xirang spec 独立设计 |

## 10. 质量约束

### 10.1 性能

PoC 目标：

- 本地控制面可用时，任务页骨架 P75 小于 1.5s。
- 500 个事件完成首次规范化与折叠渲染 P95 小于 250ms。
- 增量事件 reducer P95 小于 8ms，不因单事件触发全量列表重算。
- 2,000 个事件时仍保持主线程可操作；时间线使用虚拟化。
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
- 至少 70% 的候选复用组件可在 Xirang mock domain objects 下独立渲染。

停止/调整：

- 若解除领域耦合的改动超过相同组件自建成本，保留视觉参考并重写该组件。
- 不为提高复用率改变 Xirang 后端契约。

### Gate UI-1：真实 MVP 任务工作台

通过：

- 连接真实 Xirang API，覆盖创建、六状态、七事件、取消、SSE 重连、产物下载。
- 事件重复、乱序、缺口、schema 错误和 snapshot 冲突故障注入均有确定行为。
- 与当前 API/CLI 对同一任务的终态、usage、最后 event ID 一致。

### Gate UI-2：Gate 0 与 verifier

通过：

- Action/Observation 100% 按 `tool_call_id` 投影；异常配对不被隐藏。
- 平台终态、Agent finish、verifier 三层组合测试全覆盖。
- 四模型 campaign 失败指纹可在 UI 中区分模型、供应商、平台和沙箱层。

### Gate Browser-0：`interactive-browser` 功能基线（浏览器主线，已验证 2026-07-28）

对象为 Xirang 自建 `interactive-browser` 镜像（Chrome + 可选 Xvfb + CDP 出口，无桌面/WM/VNC，`sandbox/browser/`）。以下已在全硬化容器（`read_only` + `cap_drop=ALL` + `no-new-privileges` + 自定义 seccomp + `/config` volume + internal bridge）上用运行时证据验证：

- 容器以 uid 10001 启动、PID 1 = tini，全进程 uid 10001，0 root 常驻进程。
- CDP `/json/version` 返回 HTTP 200；远程调试端口仅监听 `127.0.0.1`，不直接暴露容器端口，经控制面 CDP Broker 中转。
- Chrome sandbox 完整：全进程 0 个 standalone `--no-sandbox`；sandboxed renderer 在独立 user+pid namespace。
- 完整 CDP 会话跑通：target WebSocket 升级（HTTP 101）→ `Page.navigate` → `Page.captureScreenshot` 产出真实 PNG——用户观察的 screencast/screenshot 渲染管线成立。
- 默认无网络（internal bridge），公网 IP/DNS 不可达。
- 显式 named volume 挂 `/config`，marker 持久化/跨容器复用/跨任务隔离/终态清理 0 残留（登录态落此卷）。
- 资源基线 177 MiB / 25 PIDs。

### Gate Browser-1：CDP Broker、接管与故障（后续阶段）

通过：

- CDP Broker 鉴权、审计、会话锁（Agent 干活时用户默认只读）、下载策略（`Browser.setDownloadBehavior`）、PII 过滤（cookie/header/密码字段不裸推前端）。
- Agent 自动化与用户观察指向同一 Chrome 会话；控制权 `control_epoch` 状态机，过期输入被拒。
- 用户断线重连回原会话，不创建第二个 Chrome 状态；断线不静默自动归还控制权。
- 浏览器崩溃、CDP 断线、控制面重启、用户断线、任务超时和取消故障注入后无残留容器/Chrome/会话/令牌。
- 并发任务 cookie/cache/download/profile 完全隔离。
- `--headless=new` vs Xvfb+headed 的扩展兼容性与资源对比后冻结默认值。

### Gate Desktop-0：显示与共享会话（兼容 profile）

通过：

- 固定 Webtop index/platform digest 的功能兼容轨已有可复核报告；另行产出固定 digest 的 Xirang 自维护最小生产候选，二者结果不得混报。
- 生产候选通过非 root、只读根、`cap_drop=ALL`、`no-new-privileges`、Chrome sandbox、禁 DinD/宿主 Docker socket 和最小可写目录检查。
- 生产候选日志、事件、容器 inspect 和前端存储均不出现真实 Desktop/control token；禁用 file transfer/clipboard/sharing/command 时负向请求不可达。
- Agent 自动化与用户观察指向同一 Chrome profile/session。
- 显示断线重连不创建第二个浏览器状态。
- `/config` 使用显式 task-scoped managed volume；同任务恢复保持 volume identity，跨任务不可见，任何终态删除后 0 残留。匿名卷不计入通过证据。
- 默认无网；受控出口只允许批准目标。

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

## 13. 明确拒绝与未决问题

明确拒绝：

- 完整 fork 并部署 OpenHands Agent Canvas 产品栈。
- 用 OpenHands Socket.IO 或 Agent Server 替换 Xirang SSE/控制面。
- 为复用 UI 而复制第二套任务状态机。
- 把 Browser screenshot 伪装成可交互 Desktop。
- 把只读 xterm 伪装成用户 shell。
- 在后端契约不存在时展示 planning、steering、HITL 的可用按钮。

实现前仍需用户裁定：

1. 用户在 `user_control` 状态断线后的所有权与超时策略。
2. Desktop 接管是否暂停 Agent 的任务墙钟预算；默认建议**不暂停**，但不能在未裁定前实现。
3. 第一批受控出口目标域、下载类型和凭据代理场景。
4. Files/Editor 是否只读，还是 Phase 2 后续允许用户直接修改 workspace。
5. 前端是否与控制面同源部署；若跨域，需要独立认证、CORS 和 CSRF 契约。

## 14. 资料索引

- Xirang 真实运行：`campaign/REPORT.md`
- Phase 2 证据：`docs/phase2-evidence-matrix.md`
- 产品与技术：`docs/spec-phase2.md`、`docs/design-phase2.md`
- UI 调研：`调研报告/用户入口竞品调研与方案建议-2026-07.md`
- 交互/视觉输入：`调研报告/Xirang用户入口-交互设计规范-2026-07.md`、`调研报告/Xirang用户入口-设计规范总纲-2026-07.md`
- Devin 观测：`调研报告/Devin产品设计分析/`
- OpenHands Agent Canvas 文档：<https://docs.openhands.dev/openhands/usage/agent-canvas>
- OpenHands 主仓：<https://github.com/OpenHands/OpenHands>
- Agent Canvas 独立仓库（Beta / 发布与历史证据）：<https://github.com/OpenHands/agent-canvas>
- OpenDevin legacy sandbox package：<https://github.com/orgs/OpenDevin/packages/container/package/sandbox>
