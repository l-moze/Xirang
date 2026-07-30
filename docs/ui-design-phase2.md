# Xirang UI 技术设计（Phase 2 · 已批准目标契约）

> **状态：Active Target。UI-0/UI-1 Approved for Implementation；M10 Task Execution Session 与 UI-2、Browser/Desktop 投影受后端 gate 约束（2026-07-30）。**
>
> 本文件定义 Phase 2 用户工作台的产品投影、前端架构、开源复用边界、Desktop 交互和验证门槛。产品语义以 `docs/spec-phase2.md` 为准，后端协议与运行时语义以 `docs/design-phase2.md` 为准；本文件不得新增任务状态、终止原因、安全能力或后端已实现事实。
>
> `调研报告/` 下的竞品分析、交互规范和视觉规范是设计输入，不是当前契约。与本文件冲突时，以 Phase 2 spec/design 的已批准条款为准；旧材料中把 planning、steering、通用 HITL 写成“核心可用”的部分不再作为实现依据。
>
> **降级声明（对齐 `docs/design-phase2.md` P-ARCHIVE）**：`调研报告/Xirang用户入口-交互设计规范-2026-07.md`（2.0 版）、`…设计规范总纲-2026-07.md`、`…Claude-Design用户入口生成指令.md` 三份文档正文**仍把 steering/planning 表述为“第一类核心能力 / 必须画成可用主设计”**，该表述尚未按 P-ARCHIVE 承诺在原文降级。在其正文更新前，steering/planning/HITL 一律以本文件与 `docs/spec-phase2.md` §10 的 Experimental Track 裁定为准，**不得据调研报告把它们作为 UI-0/UI-1 的可用能力实现**。

## 1. 设计框架

本文件是交给前端实现者的**产品与技术设计简报**，不是逐像素线框稿。它负责冻结产品边界、核心体验、数据真相和验收结果；页面构图、视觉语言、组件组合、动效与具体交互手法由实现者在这些边界内设计并完善。

Phase 2 UI 是 Cloud Agent Platform 的任务工作台。第一版必须让用户顺畅完成以下闭环：

1. 创建任务，并能从本地最近任务索引回到仍可查询的任务。
2. 理解 Agent 当前在做什么、关键行动产生了什么结果，以及任务为何结束。
3. 在需要时查看文件、产物、命令输出与验证结果；后端不具备的能力必须诚实禁用。
4. 清楚区分平台终态、Agent `finish` 声明和 verifier 结果，不把“已收口”写成“客观正确”。
5. 在取消、断线、重连、错误和产物过期时获得明确反馈与下一步动作。

### 1.1 规范层级

| 层级 | 内容 | 实现要求 |
|---|---|---|
| **硬约束** | Phase 2 spec/design、API/SSE 契约、状态语义、安全与可访问性边界、当前 gate 范围 | 不得改变、绕过或用 UI 假装已实现 |
| **核心体验** | 信息优先级、关键任务闭环、错误恢复、长轨迹可读性 | 结果必须达到，具体表现形式可重新设计 |
| **参考模式** | 三栏、对话流、卡片、命令面板、竞品截图与本文件示例 | 只用于解释设计意图，不是组件清单或复刻要求 |
| **实现自由** | 布局、导航形式、视觉系统、组件库、微交互、动效和文案细化 | 由实现者决定，并用真实流程与截图验证 |

**解释规则**：凡未写入硬约束或 gate 的示例均为非规范性参考。实现者可以合并、替换或删除示例中的组件，只要核心任务闭环更清晰、真实后端契约不被改变，并通过 §11 的结果验收。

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

**选型裁定**：以 OpenHands Agent Canvas 的可复用组件和测试基础作为提取式二开上游，不要求沿用其页面构图或视觉风格；不采用 OpenHands Runtime、Agent Server、Socket.IO 协议、任务状态机、鉴权以及 OpenHands Git/MCP/Automation 领域模型。Xirang M9 Git source 由自有 REST/Workspace Adapter 实现，不构成对该上游领域模型的复用。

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

### 3.0 设计输入与创作自由

标杆对齐的对象是**体验品质**，不是页面形状。实现方案的北极星是：用户进入工作台后无需先理解平台内部结构，就能看清“我让它做什么、现在进行到哪里、刚发生了什么、我接下来能做什么”；长任务仍像一段有主次的执行叙事，而不是遥测仪表盘。

Devin、Claude Code Desktop、Codex CLI 与 OpenHands Agent Canvas 只提供设计输入，不构成逐项对标清单：

| 参考对象 | 值得研究的问题 | 不应直接复制的内容 |
|---|---|---|
| Devin | 长任务如何导航、状态如何降噪、产物如何回到上下文 | 固定栏目、菜单结构、persona、商业入口和品牌视觉 |
| Claude Code Desktop | Agent 叙述与工具证据如何形成阅读节奏 | 固定气泡样式、输入框结构和桌面应用布局 |
| Codex CLI | 高密度轨迹如何保持清晰，错误与状态如何简洁表达 | 终端视觉本身和 CLI 信息密度 |
| Agent Canvas | 可复用组件、可调整面板与测试基础 | OpenHands 页面结构、store、协议和领域模型 |

Xirang 对齐以下共同品质，证据来源见 §14：

| 标杆品质 | 在 Xirang 中的结果 | 应避免的反例 |
|---|---|---|
| 安静而聚焦 | 执行叙事是默认焦点，二级遥测和低频控制按需出现 | 多组状态、按钮和面板同权常驻，形成“驾驶舱” |
| 脉络可读 | 任务意图、当前行动、最近结果、错误与终态形成连续阅读节奏 | 把所有事件渲染成相同权重的卡片或日志行 |
| 证据就近 | 从行动、错误或结果自然进入相关文件、输出和产物，并能回到原阅读位置 | 让用户在无上下文的固定 Tab 之间猜测证据位置 |
| 状态与恢复清楚 | 系统状态变化及时可见；失败说明问题、影响和真实下一步动作 | 无限加载、只显示内部错误码，或给出无效重试按钮 |
| 细节一致 | 排版、间距、控件状态、动效和响应式行为形成统一产品语言 | 用装饰效果弥补层级不足，或把移动端当作桌面版压缩 |

执行优先级采用 **MUST / SHOULD / MAY**：

- **MUST**：遵守 §1.1 硬约束，完成 §3.3 的任务闭环、§3.4 的状态覆盖和 §3.5 的标杆状态包，并通过 §11 的结果评审。
- **SHOULD**：首屏只有一个明确视觉焦点；二级信息采用渐进披露，通常不超过“摘要 → 详情”两层；证据入口靠近触发它的行动或结果。偏离时在设计说明中解释收益。
- **MAY**：自由决定布局、导航、视觉系统、组件库、微交互和动效，只要前两级要求仍成立。

实现者应先基于真实 Xirang 数据完成一版产品概念，再决定提取哪些上游组件。**复用是降低工程成本的手段，不是视觉目标；参考产品用于校准体验方向，不用于像素相似度评分。**

在不违反 §1.1 硬约束的前提下，以下内容均可自由设计：

- 单栏、双栏、三栏、抽屉、分屏或路由式布局；
- 信息放置、导航形式、面板开合和长轨迹浏览方式；
- 配色、字体、密度、图标、动效、空白态与微交互；
- 是否提供命令面板，以及命令面板的结构；
- Agent Canvas 组件的提取、改写或替换比例。

创作自由不包括虚构后端能力、改变状态语义、隐藏关键错误、弱化安全边界或绕过可访问性要求。

### 3.1 核心信息架构

工作台需要承载三个**逻辑区域**，但不规定它们必须对应三个固定栏位：

1. **任务入口与导航**：创建任务、恢复最近任务、识别当前任务。
2. **执行叙事**：展示任务进展、Action/Observation 因果关系、错误和完成结果，是默认视觉焦点。
3. **工作上下文**：按需查看 Files、Diff、Terminal、Browser/Desktop 和 Artifacts。

实现者可以用分栏、抽屉、路由、覆盖层或组合布局表达这些区域。验收关注用户能否稳定完成任务，而不是区域是否处于指定坐标。

#### 3.1.1 任务入口与导航

核心要求：

- 新任务入口在空白态和已有任务状态下都容易找到。
- 本地最近任务索引以 `task_id` 为 key，但主文案使用创建任务时自然语言指令的首句或前 50-80 字符，并同时表达状态和相对时间。
- 本地标题缺失时显示“未命名任务”，不得把 UUID 直接作为列表正文；UUID 只在复制链接或诊断场景出现。
- UI-0/UI-1 阶段最近任务索引只是非权威导航记录。任务被后端留存淘汰时显示“已淘汰”，不得假设 M10 尚未实现的持久历史；M10 通过后，U2 才可消费后端权威 Execution Session、phase、结果和清理查询，不得继续把本地索引冒充服务端历史。
- 搜索、分组、重命名、收藏和快捷入口均为可选增强；只有数据来源和行为契约真实时才能提供。

导航位于侧栏、顶部、命令面板还是独立页面，由实现者根据整体方案决定。

#### 3.1.2 执行叙事

执行区是默认视觉焦点，但不强制采用聊天气泡或传统时间线。它必须做到：

- 显示用户提交的原始任务说明。
- 把 Action 与 Observation 组织成可理解的因果组，突出行动目的、结果和错误；原始输出按需查看。
- 让长轨迹能够折叠、浏览并跳到工具错误、Agent `finish`、平台终态以及可用时的 verifier 失败/错误。
- 对平台警告、连接降级和错误使用清晰且可操作的提示，不让内部日志淹没主要进展。
- 保留原始事件的诊断入口，不因视觉归组删除或改写证据。

UI-0/UI-1 的默认执行形态冻结为**单阶段折叠 + 连续执行转录**，而不是工具卡片墙或黑色 Terminal 面板：

- 一个连续工作阶段只有一个外层折叠摘要，文案优先表达阶段耗时，例如“执行了 1 分 48 秒”；不在摘要行堆叠命令数量、工具类别、成功徽章和退出码。
- 展开后用一根低对比度细竖线串起命令、文件读取、平台提示、工具结果和协议中真实存在的 Agent 叙述。命令使用等宽弱化文本，其他事件使用普通正文；每条命令不再单独包卡、加背景或重复状态头。
- 已完成阶段默认折叠，当前阶段默认展开。用户手动折叠当前阶段后不得因新事件强制重新展开，只显示确定性的新记录数量并允许回到末尾。
- 错误只提高错误行及附近结果的视觉权重，并按需展开局部原始输出；不得把整个阶段染成错误卡。长 stdout/stderr 局部截断并提供完整输出入口，不挤占主叙事。
- 思考时长、阶段目的和进展说明只有协议中存在对应事件或 Agent 叙述时才能显示；前端不得生成、推测或暴露隐藏推理。

Agent 叙述、阶段摘要、关键帧导航和产物入口都是可选表现手法；工具卡不再是 UI-0/UI-1 默认形态，只可用于确有对象边界的异常、产物或诊断详情。UI 只能展示协议中真实存在的叙述或确定性归纳，不能额外调用模型生成“进展”，也不能把前端归纳冒充服务端事件。

UI-0/UI-1 没有 steering 或 Ask persona 契约。任务运行期间不得呈现可发送追问、纠正或追加指令的可用控件；任务创建入口和终态后的新任务入口可以持续可达。运行控制收进执行区底部的单一轻量提示条：默认显示“任务执行中”和“终止”，触发后在原位置切换为“返回 / 终止”的内联确认，不新增独立控制卡或大型确认模态。请求提交后显示“正在安全停止”，禁用重复操作；若确认期间任务已自然进入终态，以服务端 snapshot 为准，不再伪造或维持待确认状态。

#### 3.1.3 工作上下文

Files、Diff、Terminal、Browser/Desktop 与 Artifacts 是能力视图，不是必须同时出现的固定导航项。实现需要满足：

- 当前行动、错误或完成结果能够自然到达相关证据与产物。
- 用户能识别当前查看的对象、数据来源、更新时间和可用性。
- 未获批或后端尚不支持的能力显示明确禁用态，且不下发不存在的请求。
- 从执行叙事进入上下文、再返回原位置时不丢失阅读进度。
- Browser/Desktop 接管时，控制权、连接和只读状态必须清楚，不与 verifier 结果混淆。

是否使用固定 Tab、动态 Tab、内嵌预览、分屏或独立页面由实现者决定；文档不预设唯一的“正确”面板结构。

#### 3.1.4 状态信息优先级

用户在任务主视图中应能快速回答三个问题：

1. **任务现在处于什么状态？** 来源是平台生命周期与终态。
2. **Agent 进行到哪里？** 来源是 iteration/预算进度和 `finish` 声明。
3. **结果是否经过验证？** 来源是 verifier 的未配置、运行中、通过、失败或错误。

这三项是一级信息，但不要求固定为顶部横条、徽章或三个并列控件。实现者可以根据布局选择合适表达，只要三层语义不合并、首屏可理解且不会形成八字段“驾驶舱”。

provider/model 与准入状态、token/墙钟预算细节、SSE、Browser/Desktop 连接和网络策略属于二级信息，应按需查看。连接降级、预算耗尽等会改变用户判断或下一步动作的异常需要主动提示。Desktop 接管画面的专用控制状态仍按 §7.4 执行。

### 3.2 响应式结果

不冻结具体断点和栏位变化，只冻结以下结果：

- 桌面宽屏可同时利用执行叙事与工作上下文，但主要任务不被辅助面板挤压。
- 窄屏和移动端仍能完成创建、观察、取消、查看终态与下载产物；辅助内容可转为抽屉、路由或全屏视图。
- Browser/Desktop 接管在空间不足时可全屏，但退出、控制权和连接状态始终可达。
- 动态文本、长路径、长模型名和错误信息不得造成重叠、水平溢出或关键操作离屏。
- 键盘、焦点顺序和屏幕阅读器语义在布局变化后保持完整。

实现者根据真实内容选择断点，并用 §11 要求的桌面/移动截图和交互测试证明结果。

### 3.3 关键流程与阶段边界

#### UI-0/UI-1 必须完成

1. 首次进入时能理解产品用途并直接创建任务；工作区来源为互斥的空工作区、ZIP、公开 HTTPS Git。
2. 创建重试复用同一 `Idempotency-Key`；Git source 不可用时显示能力边界，不静默换用宿主或浏览器 clone。
3. 从 `pending` 到 `running` 再到终态持续观察真实 SSE 进展，并能取消允许取消的任务。
4. SSE 断线、重连、snapshot 对账和轮询降级都有明确但不过度打扰的反馈。
5. 用户能理解 provider、工具协议、沙箱、清理和产物错误，并获得与真实后端行为一致的下一步动作。
6. 成功终态能查看并下载仍在留存期内的产物；过期、不可用和下载失败有独立状态。
7. UI-0/UI-1 的最近任务入口使用本地非权威索引，不冒充平台任务列表或持久历史；U2 只有在 M10 后才能显示后端权威任务会话、phase、结果和清理状态。

UI-0/UI-1 不提供 planning、steering、Ask persona、通用 HITL、交互式 shell 或 Browser/Desktop 可用入口。

#### UI-2 与后续 gate

- UI-2 增加按 `tool_call_id` 的因果投影、provider/model 准入和 verifier 三层完成组合。
- M10 通过后，UI-2 增加 Execution Session、当前 phase、排队/开始/终态时间、取消/清理和有限恢复摘要；宿主、数据库、Docker socket 和内部凭据永不进入 UI。
- Browser/Desktop 只有在各自 gate 通过后才开放观察与接管交互。
- 后续能力进入 Active 契约前，设计稿可以探索，但生产 UI 不得呈现为可用功能。

### 3.4 关键页面状态

实现必须覆盖以下状态，但表现形式由实现者决定：

- **首次/空白**：给出明确任务入口和工作区来源选择，而不是只显示“暂无任务”；示例任务和引导文案可按整体视觉方案设计。
- **加载**：保持布局稳定，区分正在读取与确实为空，不用无限 spinner 掩盖失败。
- **运行**：突出当前进展、可取消性和最近关键结果，原始日志按需查看。
- **连接降级**：说明实时性受影响以及系统正在重连或轮询，不把连接问题伪装成任务失败。
- **能力不可用**：说明缺失的是部署能力、阶段 gate 还是当前任务状态，不显示看似可点击但无行为的控件。
- **错误**：使用用户可理解的摘要、保留诊断细节，并提供重试、返回或创建新任务等真实可行动作。
- **终态**：同时说明平台收口、Agent `finish` 和 verifier 状态；产物入口与保留期清楚可见。

### 3.5 实现者交付方式

前端实现不以复刻本文件示意为目标。进入 UI-0 实现时，应：

1. 使用 Xirang mock domain objects 先完成一套连贯的产品概念，不先受上游页面结构限制。
2. 提交同一视觉系统下的**标杆状态包**：首次/空白、短任务运行、长轨迹运行、连接降级或工具错误、成功终态与失败终态。UI-2 启动时再增加 verifier 失败和 verifier 错误，不在 UI-0/UI-1 假装该能力已可用。
3. 状态包先覆盖桌面视口；首次/空白、长轨迹、错误和终态还要给出窄屏版本。长轨迹使用至少 50 个 Action/Observation 组或等价的 500 事件 fixture，不能只用三条理想数据证明布局。
4. 对照 §11 逐项说明布局与信息层级如何支持核心流程、采用了哪些标杆品质，以及有意舍弃了哪些参考模式；比较体验结果，不比较像素相似度。
5. 状态包通过方向评审后，再决定提取、改写或替换 Agent Canvas 组件，不以复用比例评价质量。
6. 用真实尺寸截图、键盘流程与关键状态测试迭代；发现体验问题时允许调整页面结构，不需要先修改契约性技术章节。

设计说明应简短记录关键取舍。状态包是评审共同语言，不是新的线框规范；避免把色值、像素尺寸和竞品组件清单重新写成刚性要求。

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
  execution: ExecutionProjection | null;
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
4. 每 15s（`sse_heartbeat_seconds`）收到一次 `: heartbeat` 注释帧；据此判活，超过约 2× 心跳无任何帧即判定连接疑似断开并进入重连，在任务状态呈现中同步显示。
5. SSE 持续失败时降级为 snapshot 轮询，但页面必须显示“实时连接已断开”。
6. 轮询不得伪造缺失事件；恢复 SSE 后仍按 ID 对账。

客户端不得：

- 因收到 `finish` 就本地写 `succeeded`。
- 因取消按钮返回 200 就本地写 `cancelled`（该 200 携带权威快照，以快照对账，见 §4.3）。
- 因 Desktop 画面停止变化就判断任务完成。
- 依赖**到达顺序**配对 action 与 observation；MVP 事件须先按 `event_id` 升序归一再依 D6 契约关联（§5.1），Phase 2 事件按 `tool_call_id`。

## 5. 执行投影与完成状态

### 5.1 Action/Observation 因果投影

`agent.action` 与 `tool.observation` 的因果关系是硬约束；因果投影不能因为采用连续转录而消失。UI-0/UI-1 默认把完成的 Action/Observation 组投影为阶段竖线下的相邻转录行，展开诊断时仍能识别行动、结果与关联来源；卡片、树或独立分组只用于异常诊断等确有对象边界的场景。最终体验必须让行动摘要、结果、错误和原始输出形成清楚的信息层级，长输出默认不淹没主流程。

- **长轨迹导航**：用户必须能快速定位工具错误、Agent `finish`、平台终态以及可用时的 verifier 失败/错误。可以使用关键帧、筛选、目录、概览或其他等价方案；导航标记只能由现有事件/快照确定性派生，不能猜测“重要”行动。
- **摘要真实性**：阶段摘要可以归组多个连续工具调用，但只能使用已有 Agent 叙述或确定性事件信息，不额外调用模型生成，也不把前端归纳冒充服务端事件。
- **配对按来源分层（已裁定 2026-07-29）**：Phase 2 事件（M6 起）按 `tool_call_id` 关联，`provenance=tool_call_id`。UI-1 消费 M6 前的 MVP 事件时 `agent.action` 无 `tool_call_id`——依 D6 顺序契约（有效 `bash` 的 action 紧邻其唯一 observation；`finish`/`none` 无 observation；一轮多 tool call 时每个 action 紧邻其 `status=error` observation）做**确定性顺序配对**，`provenance=ordinal`。前提是先按 `event_id` 升序归一，绝不依赖到达顺序；配对卡片标注 provenance，与 ID 配对在审计上可区分。事件一旦带 `tool_call_id`（M6 后）即以 ID 为唯一键并忽略顺序，回归 `docs/design-phase2.md` P-UI-2 目标语义。
- 此条**显式覆盖** `调研报告/…设计规范总纲` §2.4"必须按相邻 `event_id` 顺序配对、不得假设外键"：`tool_call_id` 是目标态唯一因果键，顺序配对仅为消费未升级 MVP 事件的过渡兼容层，不是长期契约。
- M6 前的 MVP `tool="finish"`、`tool="none"` 是合法的无 observation action（§4.4）；M6 起只有 `none` 保持无 Observation，`finish` 必须按 ID 闭合。未执行成功的模型响应、平台解析错误、provider 拒绝和本地 schema 拒绝使用不同错误卡。
- stdout/stderr 是不可信文本，默认转义，长输出折叠和虚拟化。
- 原始事件仍可按 `event_id` 进入诊断视图；因果投影不能删除证据。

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

UI-0 可以评估 Agent Canvas/xterm.js 的提取成本，但 UI-1 默认**不提供独立 Terminal 面板**。工具命令与输出由 §3.1.2 的连续执行转录承载，数据来自事件投影；查看完整 stdout/stderr 是局部诊断展开，不应切换到一块大面积黑色终端模拟器。

- 不把 Agent Canvas 当前 terminal 描述为交互式 shell，也不为了“技术感”使用纯黑背景、命令卡片或终端 chrome。
- 只有当长输出浏览、复制和定位需求经 UI-1 真实轨迹证明无法由局部展开满足时，才可评估只读原始输出视图；它仍是诊断视图，不是默认执行叙事。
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
| 工作台布局与 resize | 按产品概念选择性提取 | 替换路由和领域状态；不继承固定页面构图 |
| 执行投影组件 | 选择性提取消息、工具卡、空态 | 按 Xirang 事件重建因果分组 |
| Files / Monaco / Diff | 复用表现层 | Xirang 文件 API、权限、回收态 |
| xterm.js | 复用只读终端壳 | 事件投影；交互 PTY 另立契约 |
| Browser 面板 | 复用 chrome bar/空态/截图组件 | 三态区分：headless 静态证据 / interactive-browser CDP screencast（主线）/ interactive-desktop KasmVNC transport |
| 导航、面板与图标基础件 | 按产品概念选择性提取 | Xirang IA、文案、可访问性 |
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
- 2,000 个事件时仍保持主线程可操作；长轨迹呈现使用虚拟化或等价的增量渲染。订阅队列上限（默认 100）意味着积压超限即被后端断流，事件应用与渲染必须让消费速率稳定高于事件产出速率。
- SSE 重连不重复渲染、不重复提示、不创建新任务。
- Desktop 输入到画面反馈的交互延迟需单独记录 P50/P95；阈值由 PoC 基线后裁定。

### 10.2 可访问性

- WCAG 2.2 AA。
- 全流程可键盘操作；焦点状态不依赖颜色。
- 执行投影只在完整 action/observation 组完成或关键终态时播报，不逐 token 播报。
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

以下量表用于判断是否达到标杆品质，不用于要求竞品外观。每项都必须成立，不以总分让视觉亮点抵消严重的可用性问题：

| 维度 | 通过问题 |
|---|---|
| 方向感 | 不看说明文档，用户能否识别当前任务、当前状态、最近关键结果和可用的下一步动作？ |
| 信息层级 | 主任务是否稳定占据视觉焦点，二级遥测是否按需出现，长轨迹是否避免退化为同权卡片墙？ |
| 证据可达 | 用户能否从行动或结果到达相关输出、文件和产物，理解其来源与可用性，并返回原阅读位置？ |
| 错误恢复 | 错误是否用可理解语言说明问题和影响，并只提供后端真实支持的恢复动作？ |
| 完成度 | 排版、间距、控件状态、焦点、动效和响应式是否一致；真实长文案下是否仍无重叠、溢出和跳动？ |

### Gate UI-0：设计概念与上游可提取性

范围：基于 Xirang mock domain objects 完成一套连贯的工作台产品概念，并从固定提交验证工作台壳、执行投影、Files、Diff、只读 Terminal、Browser screenshot 等 UI island 的提取边界。布局和视觉方案由实现者提出，不以复刻 Agent Canvas 或竞品为目标。

通过：

- 不启动 OpenHands Agent Server 也能构建和运行。
- bundle 中不包含 OpenHands Socket.IO/Automation 运行路径。
- 许可证清单完整。
- 使用 mock 数据覆盖首次/空白、运行、长轨迹、错误和终态；用户能识别主任务、当前状态、关键结果与下一步动作。
- 至少一种 Action/Observation 投影、Files 与 Diff 可独立渲染；Terminal 与 Browser 逐项记录“提取”“改写”或“暂不采用”的结论，不以复用率作为质量目标。
- 桌面与移动截图无文本重叠、关键操作离屏或不可理解的布局跳动；核心流程可用键盘完成，焦点清楚。
- 视觉系统在排版、间距、层级、控件状态和空白/错误态上保持一致，形成可继续扩展的产品语言；不以“像某个竞品”作为通过依据。
- 提交 §3.5 标杆状态包和简短设计说明，逐项回答上述五个评审问题，并解释信息层级、响应式策略、上游取舍和与参考模式的主要差异。

停止/调整：

- 若解除领域耦合的改动超过相同组件自建成本，保留视觉参考并重写该组件。
- 不为提高复用率改变 Xirang 后端契约。
- 若产品概念无法用真实 domain objects 表达，先区分是设计问题还是后端契约缺口；不得用前端假数据把缺口伪装成能力。

### Gate UI-1：真实 MVP 任务工作台

通过：

- 连接真实 Xirang API，覆盖空/ZIP/Git 创建、六状态、七个 MVP 事件、取消、SSE 重连、产物下载。
- 首次进入满足 §3.4 的空白态结果；最近任务以本地可读标题、状态和相对时间呈现，不以 UUID 作为列表正文。
- 主视图能回答 §3.1.4 的三个问题，其他运行元信息按需查看；长轨迹能快速定位工具错误、Agent `finish` 和平台终态。MVP 未配置 verifier 时明确显示“未配置”。
- 执行区采用 §3.1.2 的单阶段连续转录：阶段摘要按耗时折叠，命令/读取/结果沿细竖线排列，无逐命令卡片墙或黑色 Terminal 面板；当前阶段被用户折叠后，新事件不会强制展开。
- 运行控制只在底部轻量提示条中提供“终止”，内联确认、重复请求禁用，并正确呈现 `termination_pending` 与确认期间自然终态竞态；不另设终止控制卡或大型模态。
- 成功终态可从 `workspace.zip` 打开只读 Files/Editor；运行中 Files 和 Diff 明确禁用，不发出后端不存在的请求。
- 事件重复、乱序、缺口、schema 错误和 snapshot 冲突故障注入均有确定行为。
- 与当前 API/CLI 对同一任务的终态、usage、最后 event ID 一致。
- 不展示 planning、steering、Ask persona、通用 HITL、交互式 shell 或 Browser/Desktop 可用入口。

### Gate UI-2：Gate 0、M10 与 verifier

通过：

- Action/Observation 100% 按 `tool_call_id` 投影；异常配对不被隐藏。
- 平台终态、Agent finish、verifier 三层组合测试全覆盖。
- verifier 失败/错误均可从长轨迹导航快速定位到对应完成节点。
- Execution Session、当前 phase、排队/开始/终态时间、取消/清理和有限恢复摘要与后端 snapshot/SSE 一致；控制面重启后的对账不得生成重复任务、重复行动卡片或假成功。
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
- Nielsen Norman Group，Ten Usability Heuristics（状态可见、用户控制、错误恢复、简约设计）：<https://www.nngroup.com/articles/ten-usability-heuristics/>
- Nielsen Norman Group，Progressive Disclosure（主次任务与按需披露）：<https://www.nngroup.com/articles/progressive-disclosure/>
- W3C，Web Content Accessibility Guidelines 2.2：<https://www.w3.org/TR/WCAG22/>
- OpenHands Agent Canvas 文档：<https://docs.openhands.dev/openhands/usage/agent-canvas>
- OpenHands 主仓：<https://github.com/OpenHands/OpenHands>
- Agent Canvas 独立仓库（Beta / 发布与历史证据）：<https://github.com/OpenHands/agent-canvas>
- OpenDevin legacy sandbox package：<https://github.com/orgs/OpenDevin/packages/container/package/sandbox>
