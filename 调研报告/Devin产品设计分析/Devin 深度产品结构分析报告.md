# **Devin 深度产品结构分析报告**

## **一、执行摘要**

Devin（由 Cognition AI 开发）代表了软件工程领域从“代码补完助手”（Copilot）向“完全自律型 AI 软件工程师”（Agent）的范式转移 \[cite: 1, 2, 3\]。产品在交互设计上抛弃了传统 AI 聊天框单向输出的局限，构建了一个集自然语言对话、云端虚拟环境（IDE、Terminal、Browser）与状态追踪于一体的“ Agent 原生 IDE ”交互体系 \[cite: 1, 4\]。  
本报告结合 Devin 最新版的 UI 视觉架构，深度拆解其“推理-行动-观察-修正”（Reason-Act-Observe-Correct）的认知循环交互细节 \[cite: 8, 10\]。通过对工作空间侧边栏（Workspace Tab Picker）\[cite: 1 (Page 10)\]、自动化配置面板（Automations & Triage）\[cite: 1 (Page 4, 5)\]、模型融合配置器（Devin Fusion Harness） (Page 4)\] 以及全新的代码审查看板（Devin Review） (Page 8)\] 的全面解构，揭示了 Devin 在实现“自律型 AI”时在“高透明度”与“可控人机边界”之间的交互平衡艺术。

## **二、UI 布局与视觉设计**

### **2.1 整体布局**

Devin 的 Web 端及桌面端（app.devin.ai）采用了非对称的双主面板网格布局，并在底部配有跨时空的状态时间轴控制条 \[cite: 1, 2, 3\]。

* **左侧面板（35% \- 40% 屏幕宽度）**：用户与 Agent 进行自然语言交互的主阵地 \[cite: 1, 4, 6\]。除了常驻的会话信息流，全新的导航栏将 Organization 选择器（例如组织空间 l-mozev \[cite: 1 (Page 1)\]）置于左侧最上方，并常驻“Recent 会话列表”、“+ New session（新建会话）”与“Automations（自动化控制台）”入口 \[cite: 1 (Page 1)\]。  
* **右侧面板（60% \- 65% 屏幕宽度）**：Agent 原生工作空间 \[cite: 1, 2, 3\]。右侧包含了 Agent 运行时的全要素虚拟环境。在最新的 UI 架构中，右侧采用了高度紧凑的**垂直工作空间标签选择器（Workspace Tab Picker）** \[cite: 1 (Page 10)\]。该选择器通过一列极简的垂直 icon，提供给用户一键切换至不同微环境的通道 \[cite: 1 (Page 10)\]：  
  * **Repository 标识**：显示当前正在工作的代码仓库（如 Doti）\[cite: 1 (Page 10)\]。  
  * **Search**：直接启动 Devin Search 语义检索 \[cite: 1 (Page 10)\]。  
  * **Desktop**：用于展现 Computer Use（计算机操作）桌面及 Chromium 虚拟浏览器画面 (Page 10)\]。  
  * **Editor**：云端集成 IDE 代码编辑器 \[cite: 1, 1 (Page 10)\]。  
  * **Changes**：当前变更的文件差分（Diff）视图 (Page 10)\]。  
  * **Shell**：实时 Linux 命令终端与流式日志 \[cite: 1, 1 (Page 10)\]。  
  * **Debug**：调试日志和故障归因卡片 \[cite: 1, 1 (Page 10)\]。  
  * **Agents、Tasks、Pull requests、Attachments**：查看子 Agent 状态、微任务看板、GitHub 待合并 PR 和已上传的附件 \[cite: 1 (Page 10)\]。  
* **底部控制条**：跨全宽的进度控制条为交互式时间轴（Timelapse Bar）\[cite: 7, 8\]。用户可像播放视频一样，通过拖动时间轴滑块（Scrubbing）或点击快照点（Snapshots），无损地将虚拟环境、Shell 输出和编辑器状态退回到历史任意节点。

| 页面区域 | 空间分配 | 包含组件 / 视图 | 动态响应与切换逻辑 | 设计背后的产品逻辑 |
| :---- | :---- | :---- | :---- | :---- |
| **左侧面板** | 35% \- 40% | Organization (l-mozev) \[cite: 1 (Page 1)\]、会话列表、+New session、Automations \[cite: 1 (Page 1)\]。 | 保持常驻，左下角集成全局设置与账号管理。 | 保证最高层级意图（Intent）的稳定性，使用户随时可调整大方向 \[cite: 6, 7\]。 |
| **右侧面板** | 60% \- 65% | 由 Workspace Tab Picker（Search/Desktop/Editor/Changes/Shell/Debug/Tasks/PRs）驱动的多视图 \[cite: 1 (Page 10)\]。 | 伴随 Agent 的行为自动切换高亮 tab；用户也可以随时点击 icon 进行强制手动切换。 | 实时透出 Agent 的操作上下文（Context），消除“黑盒”不安感，降低监督成本 \[cite: 1, 6, 8\]。 |
| **底部控制条** | 底部常驻 | 播放/暂停、Timelapse 控制轴、历史快照恢复按钮。 | 拖动时，右侧工作空间同步回退到对应步骤下的 Docker 容器快照状态。 | 提供非破坏性的历史审查能力，为“时间旅行式调试与回滚”提供 UI 支撑。 |

### **2.2 核心 UI 组件**

#### **1\. 新建会话准备区（Session Initiation Dashboard）**

在点击 "+ New session" 后，Devin 会展现一个集成式的自愿引导配置页 \[cite: 1 (Page 2)\]。主工作区顶部为自然语言 Prompt 框 \[cite: 1 (Page 2)\]。下方一字排开 Devin 自律执行所需的“全栈资产配置入口” \[cite: 1 (Page 2)\]：

* **Repositories（代码库）**、**Codebase files（特定代码文件）** \[cite: 1 (Page 2)\]。  
* **Skills（自定义技能）**、**Playbooks（复用剧本）** \[cite: 1 (Page 2)\]。  
* **Secrets（全局环境变量密钥，支持 OTP 令牌）** (Page 2)\]。

#### **2\. 云端蓝图虚拟机配置（Virtual Environment Picker）**

用户在启动任务前，可通过 "Virtual environment" 下拉菜单，直接指定 Agent 的底层物理环境 \[cite: 1 (Page 3)\]。目前已全面支持 **Ubuntu（Hosted）** 与 **Windows** 两大宿主系统 (Page 3)\]。该面板下方还附带了“Notable Repositories（常用代码库）”和 “Manage MCP connectors（管理 Model Context Protocol 连接器）”的直达管理按键 (Page 3)\]。

#### **3\. 极速模型选择与混合架构面板（Model Selector & Fusion Harness）**

最新的模型选择器集成了 **Capability 档位选择** (Page 4)\]。用户可以选择的能力等级包括 Lite、Standard、Normal 和 Ultra \[cite: 1 (Page 4)\]，核心模型支持 **SWE 1.7** 系列 (Page 4)\]。特别的是，UI 额外集成了 **"Fusion Preview" 开关** \[cite: 1 (Page 4)\]。该开关用于启动 Devin Fusion 模型混合路由机制，通过一个 Frontier 核心模型和一个高性价比的 Sidekick（助手）模型并行跑任务，实现智能表现不滑坡的前提下降低 35% 的 ACU 消耗。

### **2.3 视觉设计语言**

Devin 默认采用极客感十足的深色底稿（Dark mode）。 在最新的自动化与安全审计视图中，视觉层级进一步通过语义化色彩进行严密划分 \[cite: 1 (Page 5)\]：

* **高风险/漏洞（🔴 红色）**：在自动化安全扫描面板中，检测出来的系统漏洞（如 Arbitrary file write outside storage roots（任意文件越权写入）、SSRF probe public（SSRF 内网探针）、Exposed debug endpoint（暴露调试端点））均采用红色标签进行强警示高亮 \[cite: 1 (Page 5, 6)\]。  
* **正在运行/中度风险（🟡 黄色）**：在宏任务步骤、或者执行中的 PR 门槛上，以亮黄色呼吸动效呈现。  
* **安全/合规（🟢 绿色）**：代表构建通过、测试完成、或者高置信度（High Confidence）状态。

## **三、交互流程与操作路径**

### **3.1 任务启动流程**

\[输入自然语言/斜杠指令\] \-\> \[选择代码仓库与 MCP 连接器\] \-\>  
                                                                  │  
                                                                  ▼  
 \<- \[展示 High/Medium/Low 置信度评估\] \<- \[代码库全局依赖拓扑扫描\]

> 1. **意图输入**：用户通过输入框提交 Prompt，或使用 /plan、/review、/think-hard 等斜杠指令。  
> 2. **环境配置**：通过 OS Blueprints 模块配置虚拟机（Ubuntu/Windows） (Page 3)\]，并利用 Connections 面板一键授权关联的 MCP 连接器（如 Jira、Sentry、Datadog 等） (Page 3)\]。  
> 3. **置信度评估与规划**：Devin 收到指令后自发调用 Devin Search 扫描代码库 \[cite: 3, 4, 6\]，计算当前任务成功的置信度并用 🟢/🟡/🔴 指示灯标注，并在 Detailed Plan 面板中生成带代码引用的任务清单草案。

### **3.2 任务执行中的交互**

> 1. **观察与干预（Keep in Loop）**：在自律执行（Reason-Act-Observe-Correct 认知循环）时 \[cite: 8, 10\]，Workspace Tab Picker 会根据 Agent 执行的动作动态切换高亮 \[cite: 1, 8, 1 (Page 10)\]。若 Devin 正在测试前端 UI，右侧 Desktop 面板高亮，用户可点击 Interactive Browser 进入桌面进行诸如人工解算验证码（CAPTCHA）、扫码双因子登录（MFA）等物理接管。  
> 2. **异常中断（Bring You In）**：一旦 Devin 连续失败或遇到无法自动绕过的安全漏洞 \[cite: 1, 4\]，Progress 栏会弹出报错卡片 \[cite: 1, 10, 11\]。例如在执行 Security scan 时遇到危险的越权行为，Devin 会自动挂起，将详细的 Chained Attack Paths（链式攻击路径）整理出来，等待用户审核 \[cite: 1, 4\]。  
> 3. **时间线跳转（Rewind）**：在任何时候，用户若认为 Devin 在某一步做错了，可以直接在底部的 Timelapse Bar 上向左拖曳滑块，或者通过输入 /revert \<step\> 指令，无损地将整个会话、修改过的文件系统和 Docker 容器回滚到历史对应的那个状态，并能添加提示语（Hint）重新分叉运行。

### **3.3 任务完成与交付（全新的 Devin Review 看板）**

在最新版本中，Devin 极大地强化了任务完成后的 Review 交互。它不仅是在 GitHub 上自动提交一个 PR 链接 \[cite: 6, 18, 1 (Page 9)\]，还提供了一个全功能的代码审查看板（**Devin Review Panel**），用户在会话窗口点击橙色 “Review” 按钮即可一键进入：

* **智能 Diff 视图（Smart Diff View）**：Devin Review 通过高级算法，自动将所有被改动的文件按照“逻辑关联度”进行组合展现，而非生硬地按字母表排序。例如，它会自动识别到你修改了 API 路由，并将关联的 routes/api/document/... 和 /app/api/media/... 放在一起进行 Diff \[cite: 1 (Page 7)\]。同时，其具备“复制与移动检测”（Copy and move detection）能力，防止因文件重命名导致 Diff 显示为整页删除加整页新增的极差体验。  
* **代码合规与审阅标记**：每一段变更的代码旁都带有类似 GitHub 的 Inline 交互栏，同时配有 Mark as viewed（标记为已读）勾选框，极大提升了大体量 PR 人工审计的效率 \[cite: 1 (Page 8)\]。  
* **一体化审查操作**：审阅页顶部集成了 PR 的基本信息（如 Doti \#6: security hardening \[cite: 1 (Page 8)\]），并直接提供 **"Merge"（合并）**、**"Refresh"（刷新）** 等 PR 工作流动作，用户不需要跳转回 GitHub 网站即可直接在 Devin Review 界面内一键完成代码合规审计、跑通 CI 以及最终合并分支的操作 (Page 8)\]。

### **3.4 多任务管理（Automations & Triage 深度自动化控制台）**

在 app.devin.ai 侧边栏的 "Automations" 控制台中，多 Agent 并行及后台自动化任务得到了图形化（Low-code）的重塑 \[cite: 1 (Page 1, 4)\]：

> 1. **Automation 触发与配置**： 用户在新建自动化时，可以指定 Triggers（触发条件，支持 Slack 消息、GitHub Webhook、Linear 状态变更、定时 Schedule），并选定 Agent Definition。在 Advanced 设置中，支持勾选 "Allow auto-start of child sessions"（允许自动启动子会话）\[cite: 1 (Page 4)\]。这代表着“Manager Agent 协同机制”，即母 Devin 自动接收外部通知并决定是否孵化出数个并行的子 Devin 容器去分头查 bug，完成后向母 Agent 汇报汇总。  
> 2. **开箱即用自动化模版（Out-of-the-box Templates）**： Automations 提供了丰富的预设模版，使得企业可以一键布设全天候不掉线的 AI 工程师 \[cite: 1 (Page 5)\]：  
   * Triage Bug Reports (Slack) / Triage Support Requests (Slack)：自动监控 Slack 报错频道，智能排重并唤醒子 Devin 进行排查，最后在 Slack Thread 中 @ 对应代码负责人。  
   * Fix Sentry Errors Daily：每日拉取 Sentry 报警日志，自动定位故障代码并修好 \[cite: 1 (Page 5)\]。  
   * Fix CI Failures：当 GitHub Actions 的 CI 测试报错时，自动在 PR 下创建临时 Session，查错并 push 修复 commit。  
   * Weekly Changelog：定时扫描本周所有 commits，生成结构化架构更新日志 \[cite: 1 (Page 5)\]。  
   * Security scan at Doti：对目标仓库自动定时进行漏洞扫描、验证、并出具 Remediation PR（修复建议 PR）\[cite: 1 (Page 5), S\_S30\]。

## **四、信息架构与内容设计**

### **4.1 导航结构**

最新版的会话（Session）在左侧导航栏中支持了**折叠文件夹管理（Collapsible Folders）** \[cite: 1 (Page 1), S\_S48\]。用户可将会话进行分类收纳，长按或点击三点菜单即可触发高频上下文动作 \[cite: 1 (Page 1)\]。

 app.devin.ai (Dashboard)  
 ├── Organization Selector (l-mozev) \[ (Page 1)\]  
 ├── Collapsible Session Folders (会话分类收纳夹)  
 │    ├── Security scan of Doti (Active Session) \[ (Page 1)\]  
 │    └── Refactor duplicated code in DOD (Archived) \[ (Page 1)\]  
 ├── Automations Controller (自动化监控与消耗分析)  
 └── Settings & Library (组织资产库)  
      ├── Connections (MCP Marketplace: Slack, GitHub, Linear, Playwright...) \[ (Page 3)\]  
      ├── Playbooks (Procedure/Specifications/Advice/Forbidden Actions)  
      └── Devin Knowledge (Trigger Description / System Knowledge)

在 Session 会话列表的右键/三点菜单中，提供了极强的导航穿透动作 \[cite: 1 (Page 1)\]：

* **Pin session** / **Archive session**：进行会话的置顶或快速归档 \[cite: 1 (Page 1)\]。  
* **Go to new ask**：直接跳转到 Ask 模式（纯 codebase 探索 Q\&A 模式，不消耗虚拟机 ACU 资源） (Page 1)\]。  
* **Go to Wiki**：一键穿透到当前 Session 所属仓库的 **Devin Wiki** 面板，查看自动生成的系统架构关系拓扑图 \[cite: 2, 3, 4, 1 (Page 1)\]。

### **4.2 内容呈现策略与 MCP 标准化**

在最新架构中，Devin 全面支持了 **Model Context Protocol（MCP）**。由于支持了这一 AI 领域的 USB-C 标准接口，Devin 的信息呈现策略彻底摆脱了“黑盒猜测”。  
通过 MCP 连接器（如 Figma、Postgres、Notion、Datadog 等） (Page 3)\]，Devin 在运行时的 Progress 与 Debug 面板中，可以直接贴出第三方数据源的结构化遥测卡片。  
当 security scan 运行时，内容呈现不是一堆杂乱的控制台输出，而是标准的 CWE ID 列表与完整的 Chained Attack Paths（可追溯的漏洞逻辑漏洞链条）。这大大降低了非安全专家对 AI 代码的审核负担。

### **4.3 上下文管理**

Devin 的本地端与云端通过 Agent Client Protocol（ACP）进行无缝的环境上下文共享。  
在 Devin Desktop 中，引入了全新的 **"Spaces"（工作空间/看板视图）** 概念。一个 Space 会自动组合与当前项目关联的所有 local 终端会话（Cascade 或是 Devin Local）、云端 Devin Cloud 会话、Git PR、相关文档、以及持久化 Secrets。当你在同一个 Space 里开辟新 Agent 会话时，它会**自动继承（Auto-inherit）** 该 Space 已经习得的所有历史细节与上下文信息，实现了无缝人机协作。

## **五、核心产品机制**

### **5.1 任务规划机制**

Devin 2.2+ 版本中引入了 **"Plan Mode"（宏微双层规划）**。  
在动手写代码前，Devin 将自动进入 Detailed Plan 构建状态，该状态下 Devin CLI/IDE 中会显示只读操作自动通过、写入/执行命令需要 Prompt 提示确认的控制结构。  
宏微双层规划（Megaplan）在 UI 上以树状折叠清单的形式展示，支持用户在 “Wait for my approval” 模式下，直接修改、删除任意规划步骤，直至点击 Approve 后才开放容器的写入权限，防止 Agent 脱缰。

### **5.2 工具调用与协同**

* **三位一体共享环境（Shared Virtual Machine）**：Shell 日志、IDE 代码、桌面（Desktop）画面通过云端单容器实例实时同步 \[cite: 1, 13\]。  
* **ACP（Agent Client Protocol）开放架构**：在 Devin Desktop（原名 Windsurf）中，Agent Command Center 不仅允许调用官方的 Devin Local（由 Rust 重写，较 Cascade 节省 30% 流量）或 Devin Cloud，还支持通过 ACP 协议加载任意第三方兼容 Agent，如 Codex CLI、Claude Agent、OpenCode、Junie 等，让开发者用统一的 Kanban 与 Space 视图来编排各种大模型 Agent 军团。

### **5.3 自主迭代与反思**

* **Self-Reflection（自我修正）机制**：在执行自动化 CI/CD 或日常修复时，Devin 遇到 Exit Code 不为 0 的异常，会自动在 IDE 内部启动 Deno 2.x/Python 等热重载编译器对代码进行逐行审查，并重新在 Shell 中生成修正指令进行验证 \[cite: 1, 5, 11\]。  
* **熔断与 ACU 监控看板**：为了防范循环死锁引起的 Token 账单暴涨，Automations 面板中集成了 "Consumption Tab"（消耗图表与自动充值阈值配置），在账单即将超限前自动暂停 Session 运行并通知用户。

### **5.4 人机协作边界**

最新版 Devin 确立了四重极具可控感的防线：

> 1. **Wait for my Approval（闸门机制）**：默认 30 秒自动运行，复杂任务则强制开启，直到用户确认才开始消耗 ACU。  
> 2. **Takeover & Handback（接管与归还）**：在 IDE 的 Terminal 或 Browser 中，用户可随时点击 Takeover 挂起 Devin，此时你可以像在本地 VS Code 里一样，用 Cmd+K 或 Cmd+I 呼出行内 AI 辅助亲自修改某行，完毕后一键 Handback 给云端 Agent 继续干活。  
> 3. **Bypass Mode & Autonomous Mode（运行权限级分档）**：  
   * *Normal Mode*：只读命令自动，写/执行需审批。  
   * *Accept Edits Mode*：IDE 内部文件修改自动，外部写和 Shell 需要审批。  
   * *Bypass Mode*：不作任何提示，完全全自动通过。  
   * *Autonomous Mode*：在 OS 级安全沙箱内完全放开 Shell/网络 Fetch 的自动运行，确保安全隔离。  
> 4. **Security Swarm & Vulnerability Remediation（安全防御守门人）**：所有由 Agent 生成的代码变更在开出 PR 前，都会自动在 Devin Review 平台经过深度安全机制和漏洞分析扫描（非简单的正则匹配，而是基于业务上下文的逻辑分析），绝不让未审计的漏洞代码污染 main 分支 \[cite: 4, 5, 20\]。

### **5.5 独特差异化设计**

> 1. **Workspace Tab Picker 驱动的“ Agent 原生 IDE 体验”** \[cite: 1 (Page 10)\]：区别于 Cursor 等对话框浮于侧边的“Copilot IDE”，Devin 的 UI 设计中完全将 Agent 作为主体。整个右侧大面板是由 Agent 的思考活动直接驱动的，不需要人类实时盯着去复制粘贴代码 \[cite: 1, 6, 8\]。  
> 2. **Devin Review 看板与 GitHub/GitLab 闭环** (Page 8)\]：绝大多数 AI 工具只负责将 PR 丢到 GitHub 上就撒手不管了。Devin 提供了全栈的 Devin Review，支持智能 Diff、漏洞详细攻击路径追踪、以及直接在看板中进行 Merge (Page 8)\]，将最后的质量合规卡点收口在自家高保真看板内。  
> 3. **Low-Code 自动化控制台（Automations & Triage）** \[cite: 1 (Page 4)\]：Devin 彻底把 Agent 的应用场景拓宽到了“异步后台机器人集群”。其 Automations 面板允许配置触发器、子会话自动代理等，让 Devin 能全天候监控 Slack、Jira、Datadog 并自动开 PR 修复 CI。

## **六、可借鉴的设计模式总结**

针对复杂自律型 AI Agent 产品开发，从 Devin 最新版的 UI 中可提炼出以下六项可复用的交互设计模式：

> 1. **进度驱动型多面板响应布局模式（Progress-Driven Adaptive Layout Pattern）**： AI 运行时的状态应当作为 UI 布局的控制器，根据 Agent 当前调用的 Tool 类型（Shell / Editor / Browser），在右侧 Workspace Tab Picker 中自动平滑切换焦点视图，实现“所见即 Agent 所做” \[cite: 1, 3, 4, 1 (Page 10)\]。  
> 2. **双重闸门式人机治理节点模式（Dual-Checkpoint Governance Pattern）**： 通过设立 Plan Checkpoint（动手前批准步骤）与 PR/Deliverable Checkpoint（合并前代码 Review 看板），将非确定性的模型生成过程转化为确定性的“审批-执行-验收”工业级流水线，极大降低生产环境风险 (Page 8)\]。  
> 3. **可逆时间旅行控制模式（Time-Travel Rewind State Pattern）**： 记录 Agent 运行过程中每个步骤的环境快照（Container Snapshot），在 UI 底部提供 Timelapse 时间轴滑块或支持 /revert 命令行指令，允许人类随时回滚代码和内存状态并重新分叉运行。  
> 4. **MCP 标准化连接器接入模式（MCP-Standardized Connections Pattern）**： 不针对各种 SaaS 工具编写孤立的适配代码，而是全面拥抱 Model Context Protocol，在 UI 中提供标准化的 Connections Dashboard（如 Sentry、Postgres、Linear 等一键授权安装），实现生态的高效扩展 (Page 3)\]。  
> 5. **一体化代码审查与安全自动化模式（Remediation-Aware Review Pattern）**： 在代码审查（PR Review）界面中，不仅仅是展现代码增删红绿 diff，而是利用 AI 将 diff 进行“语义聚类”（Smart Diff Grouping），同时把检测到的漏洞以详细 Chained Attack Path 以及可一键合并的修复建议（Remediation Diff）形式直接附着在变更代码旁，实现“发现即修复”的极速交互。  
> 6. **异步后台多 Agent 协同流式配置模式（Asynchronous Multi-Agent Automation Pattern）**： 在 Automations 界面中，通过“Triggers \+ Instructions \+ Sub-Session Autostart”的规则表单 \[cite: 1 (Page 4)\]，让用户将 AI 任务部署为全天候后台监听器。同时使用 "Consumption Track" 机制可视化呈现各机器人的算力 ACU 消耗进度，赋予企业可视、可控的算力账单治理能力。

## **七、附录：交互流程图与信息架构图**

### **7.1 新版 Devin 端到端任务执行交互流程表**

| 阶段步骤 | 系统/Agent 行为 | 界面 UI 响应 | 用户干预与确认通道 |
| :---- | :---- | :---- | :---- |
| **1\. 意图配置** | 接收 Prompt，自动引导扫描关联 Repo 代码结构 \[cite: 3, 4, 6\] | 进入 app.devin.ai 新会话大厅，展示 Repositories/Playbooks/Secrets 状态 \[cite: 1 (Page 2)\] | 切换 Windows/Ubuntu 虚拟环境，授权 Jira/Slack 等 MCP 链接器 (Page 3)\]。 |
| **2\. 规划批准** | 计算置信度指示灯，生成宏微双层 Megaplan 树状折叠规划清单 | 弹出带有 Approve 按钮的 Detailed Plan 页面 \[cite: 1 (Page 8), S\_S42\] | 拖拽、编辑步骤，或勾选 Wait for my approval 强锁自律机制。 |
| **3\. 智能路由** | 启动 Devin Fusion 动态路由，调度 Sidekick 跑基础任务、Frontier 跑复杂核心模块 | 在 Progress 中流式显示混合模型 ACU 的节省状况 | 随时可通过 Capabiliy 菜单重新切换单模型档位（Ultra/Standard 等） \[cite: 1 (Page 4)\]。 |
| **4\. 工具自律协同** | 启动 Shell/IDE 执行代码编写，遇到 UI 渲染任务则调用 Computer Use 桌面 | Workspace Tab Picker 自动高亮 Shell/Editor/Desktop/Changes 的对应图标 \[cite: 1 (Page 10)\] | 点击 Takeover 挂起 Agent 进行本地端/云端接管，或使用 Interactive Browser 协助通过人机校验。 |
| **5\. 安全防御审计** | 触发 Security Swarm 扫描，针对越权或 SSRF 漏洞出具逻辑链说明 | 扫描卡片红字高亮警告（Arbitrary write / SSRF 等），显示 CWE ID \[cite: 1 (Page 5)\] | 拖拽 Timelapse Bar 回滚历史 Snapshot 快照以调整 Prompt 避开风险。 |
| **6\. 合规交付** | 启动 GitHub Action 进行 CI 测试，测试完毕自动向 GitHub 推送 PR \[cite: 6, 18\] | 在 Devin Review Panel 中生成智能 Diff 页面，呈现 PR 基本信息、Bugs、Commits 等 (Page 8)\] | 在 Devin Review 看板内直接标记 Viewed、回复 Discussion 或一键点击 "Merge" 合并 PR (Page 8)\]。 |

### **7.2 模块信息架构拓扑表**

| 架构层级 | 模块入口 | 核心子组件 / 内容 | 交互与上下文关联机制 |
| :---- | :---- | :---- | :---- |
| **1\. 组织与自动化资产层** | Settings & Connections \[cite: 1 (Page 1)\] | Secrets (含 OTP 令牌), MCP Marketplace (Slack, Jira, Datadog, Stripe, Figma...) (Page 3), S\_R11\] | 跨 Session 共享的安全凭证与符合 MCP 标准的数据源卡片，无缝接入 Agent 提示上下文。 |
|  | Library | Devin Knowledge (触发词规则), Playbooks (Procedure/Specifications/Forbidden) | 通过 @Playbook 宏或自然语言模糊命中，在会话中主动改写 Agent 的执行约束条件。 |
|  | Automations Controller \[cite: 1 (Page 4)\] | Triage Bug Reports, Fix CI Failures 等定时/Webhook 触发模版 \[cite: 1 (Page 5), S\_S1\] | 配置 Triggers、Notifications，支持子会话自动并行授权 \[cite: 1 (Page 4)\]。 |
| **2\. 代码认知与 Space 层** | Codespaces (Spaces) | Local Cascade sessions, cloud Devin sessions, PRs, Context Config | 按特定 Project 进行物理/云端隔离组装，内部 Agent 自动共享上下文认知，无需二次解释需求。 |
|  | DeepWiki & Search | Devin Search (带代码引用), Devin Wiki (自动分析依赖树并生成架构图) | 毫秒级语义检索，与右侧 Workspace Tab Picker 的 “Search” tab 强联动 \[cite: 1 (Page 10), S\_S42\]。 |
| **3\. 会话与运行层** | Session Area \[cite: 1 (Page 10)\] | Dialogue Stream, Workspace Tab Picker (Search/Desktop/Editor/Changes/Shell/Debug/Tasks/PRs) \[cite: 1 (Page 10)\] | 根据 Reason-Act-Observe-Correct 运行时行为自动流式切换右侧高亮视图 \[cite: 1, 8, 10\]。 |
|  | Timelapse Bar \[cite: 7, 8\] | Control Slider (环境回滚指针), Version Snapshots | 在进度条任意拖拽重置容器快照状态，提供无损回溯机制。 |
| **4\. 代码审查交付层** | Devin Review Panel (Page 8)\] | Changes Tab (Smart Diff & Copy-Move detection), Bugs, Commits, Discussion (Page 8)\] | 独立审阅主页（支持 devinreview.com url 快速替换），直接在一屏内完成 Marked as Viewed 勾选及 GitHub 一键 Merge (Page 8)\]。 |

#### **引用的著作**

> 1. UI 截图.pdf