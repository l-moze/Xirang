# **深度研究报告：Devin (Cognition AI) 的技术架构、开源生态与演进分析**

## **引言**

自 Cognition AI 推出全球首个全自主 AI 软件工程师 Devin 以来，软件开发的范式经历了从代码补全辅助（Copilot 模式）向全生命周期自主执行（Agentic 模式）的历史性跨越1。Devin 在沙箱环境中独立完成代码编写、环境配置、测试运行及 Bug 修复的能力，以及其在 SWE-bench 基准测试中的突破性成绩（初步测试解决率达 13.86%），引发了学术界与工业界的广泛关注与范式探讨4。  
随着底层大语言模型（LLM）能力的提升与工程实践的深入，围绕 Devin 的技术理念不仅催生了庞大的开源生态（如 OpenHands、SWE-agent 等），Cognition 自身也针对高昂的推理成本、上下文窗口限制以及多智能体协同难题，迭代出了 Devin 2.0、Devin Fusion 以及 Agentic MapReduce 等高阶架构体系5。本报告将全方位剖析 Devin 的核心技术架构，详尽盘点 GitHub 上的同类开源项目及周边生态，并深度梳理相关技术博客与学术文献，按“开源项目”与“技术文章”两大类别进行全景式整理，旨在为 AI 基础设施开发者、软件工程架构师及行业分析人员提供一份极具深度的专业研究报告。

## **核心架构演进：从端到端自治到精细化路由**

在深入探讨开源生态与技术文献之前，有必要对 Devin 自身的技术演进进行解构，这构成了后续所有复刻项目与逆向工程的理论基础。

### **范式转换：Devin 2.0 与智能体原生 IDE**

Devin 1.0 的核心逻辑被封装在一个云端沙箱环境中，该环境集成了代码编辑器、终端、浏览器以及持久化记忆系统8。在接收到自然语言指令后，系统会依次执行需求理解、任务拆解与计划构建、代码编写与测试验证，以及最终提交 Pull Request (PR)9。然而，在处理现实世界极具歧义性的大型企业级代码库时，纯粹的“全自主（Fully Autonomous）”模式暴露出严重的局限性：AI 在早期的微小架构决策错误会在后续的自主循环中复合放大（Compounding Errors），导致极高的纠错成本与无效的 Token 消耗10。  
因此，Devin 2.0 进行了深刻的范式转换，提出了 **Agent-Native IDE**（智能体原生集成开发环境）和 **Interactive Planning**（交互式规划）的理念7。系统不再强求盲目的端到端黑盒自治，而是主动扫描代码库，生成结构化的执行计划供人类开发者在执行前进行细化、修改和批准。这种设计将 AI 从“不可控的代工者”转变为“高阶协同队友”，使得开发者能够在一个云端实例中并行管理多个 Devin 代理7。

### **算力与智力的动态平衡：Devin Fusion**

在真实业务场景中，长周期任务若持续调用顶级前沿模型（Frontier Models，如 Claude 3.5 Sonnet 或 GPT-4o），会导致 API 成本呈指数级上升。为此，Cognition 推出了 Devin Fusion——一种创新的多模型路由执行基架（Multi-model Harness）12。  
Devin Fusion 采用“主代理（Main Agent）”与“助手代理（Sidekick）”的双轨架构：

* **主代理（Frontier Model）**：负责高阶逻辑推理、计划制定、歧义消除以及最终的代码审查。系统在物理层面上机械地剥夺了主代理直接修改文件的权限15。  
* **助手代理（Cost-effective Model）**：接收主代理的规范指令，负责执行机械性的代码修改、文件读写和常规测试。

分析数据表明，在实际运行中，81% 的代码修改任务完全由助手代理完成，主代理无需消耗庞大的输出 Token。这种动态路由与状态切换技术，在保持最高级别代码生成质量（FrontierCode 基准测试）的同时，使总体推理成本下降了 35% 至 41%（例如结合 Fable 5 模型时），并免费获得了跨供应商模型互相审查（Cross-vendor review）的防御性优势6。

### **突破上下文瓶颈：Agentic MapReduce**

对于全代码库安全扫描或大规模重构等需要全局视野的任务，单一智能体的上下文窗口往往会因为无关代码的干扰而崩溃。Cognition 借鉴了分布式计算领域的思想，提出了 **Agentic MapReduce** 架构，并以此驱动其安全产品 Devin Security Swarm5。  
该架构将复杂推理过程拆分为五个严格限制上下文的阶段：

> 1. **Plan（智能规划）**：规划代理扫描代码库特征，编写特定于该仓库的确定性规则（如路由声明、身份验证边界和危险 API 调用）5。  
> 2. **Shard（确定性分片）**：在无模型参与的情况下，规则在全代码库上确定性运行。无匹配信号的文件被直接丢弃，匹配到的代码片段被划分为有边界的批次（Batches）。  
> 3. **Map（并行映射）**：针对每个分片，并行拉起多个隔离的 Devin 工作节点。每个节点仅在极其聚焦的上下文中调查异常信号，输出包含置信度与前置条件的结构化发现。  
> 4. **Reduce（归约分析）**：归约代理负责去重，并跨越不同的沙箱节点建立攻击链路（如将节点 A 的未授权 ID 泄露与节点 B 的 RCE 漏洞拼接为完整的 P0 漏洞）。  
> 5. **Verify（运行时验证）**：系统在隔离虚拟机中运行攻击脚本进行复现，过滤误报并自动生成修复 PR5。

在 50 个真实 GitHub 漏洞基准测试中，该架构实现了 72% 的召回率，且单次漏洞发现成本（$90.23）显著低于同类竞品16。

## **第一类：GitHub 开源项目全面汇总与分析**

在 Devin 的启发下，开源社区构建了大量复刻、扩展和垂直优化的开源仓库。以下按核心复刻实现、垂直场景拓展以及周边生态工具进行分类整理。

### **1.1 核心对标与完整复刻项目**

此类项目致力于在开源生态中重现 Devin 的全生命周期软件工程能力，是目前关注度最高、成熟度最强的基础设施平台。

| 项目名称 | 链接 | 作者/组织 | 核心内容摘要 | 技术亮点（沙箱/任务规划/多工具） | 参考价值与评价 |
| :---- | :---- | :---- | :---- | :---- | :---- |
| **OpenHands** (原 OpenDevin) | [github.com/OpenHands/OpenHands](https://github.com/OpenHands/OpenHands) | All-Hands-AI | 极具影响力的开源 AI 软件工程平台，提供从终端、浏览器到编辑器协同的全功能沙箱执行环境。 | **架构重构**：V1 采用严格的关注点分离与默认无状态设计；**事件流**：采用 Event-Stream 记录动作与观察；**沙箱隔离**：使用 Docker 容器，并支持禁用网络出站以增强安全3。 | 超过 82k Stars。最成熟的企业级自托管方案，适合对数据隐私及扩展性有极高要求的团队，其微智能体（Microagents）设计极具前瞻性21。 |
| **SWE-agent** | [github.com/princeton-nlp/SWE-agent](https://github.com/princeton-nlp/SWE-agent) | Princeton NLP | 专门用于自主解决 GitHub 真实 Issue 的系统，将语言模型转化为软件工程智能体。 | **ACI 接口**：提出 Agent-Computer Interface，专门为 LLM 设计终端命令（如分页代码阅读器、自动语法检查器），而非直接暴露原生 Shell23。 | 学术界影响力巨大，其简化的 mini-swe-agent 在 SWE-bench Verified 上实现了 65% 的解决率，是探索智能体底层交互原理的最佳基座25。 |
| **Devika** | [github.com/stitionai/devika](https://github.com/stitionai/devika) | Stition AI | 对标 Devin 的多模型支持智能体软件工程师，能够理解高层级指令、拆解步骤并自主编码。 | **多模型与本地化**：支持 Claude 3, GPT-4 以及经由 Ollama 的本地 LLM；**研究模块**：内置基于上下文的关键字提取与无缝网络浏览；**可视化**：动态状态追踪 UI28。 | 提供了极佳的可视化交互界面，适合希望在本地进行轻量级部署和低成本二次开发的开发者28。 |
| **Devon** | [github.com/vunderkind/devon](https://github.com/vunderkind/devon) | vunderkind | 定位为开源 SWE 智能体，注重可靠的多文件编辑与版本控制集成。 | **版本控制**：原生支持深度的 Git 工具操作；**并发编辑**：专注于解决跨文件的并发重构难题30。 | 架构相对轻量，适合作为研究多文件变更依赖关系及版本控制交互的代码参考31。 |

**技术解析：OpenHands 的架构演变** OpenHands 的发展历程折射了开源智能体架构的最佳实践。根据其发布的 V1 SDK 论文，早期（V0）架构是一个庞大的单体结构，沙箱、评估引擎和应用代码紧密耦合，导致状态管理混乱3。V1 版本进行了彻底的重构，提出了核心设计原则：可选隔离（本地或 Docker 沙箱）、默认无状态（所有上下文通过不可变的 EventLog 事件流恢复）、双层可组合性3。其运行核心剥离为负责对接 LiteLLM 的 Controller 进程与隔离代码执行的 Sandbox 容器，这种解耦将系统导致的代理失败率降低了 61%3。

### **1.2 垂直领域探索与架构衍生项目**

此类项目并未追求全能的沙箱代工，而是针对特定的开发场景（如特定查漏补缺、多智能体协同规范）进行了深度定制。

| 项目名称 | 链接 | 作者/组织 | 核心内容摘要 | 技术亮点（沙箱/任务规划/多工具） | 参考价值与评价 |
| :---- | :---- | :---- | :---- | :---- | :---- |
| **Sirji** | [github.com/sirji-ai/sirji](https://github.com/sirji-ai/sirji) | True Sparrow | 基于 VS Code 扩展的自定义 AI 代理框架，侧重于解决日常重复性开发任务。 | **伪代码驱动**：要求开发者输入反映架构意图的伪代码（Pseudocode）；**多代理编排**：通过 recipe.json 文件静态编排规划、编码、RAG 研究和执行等子代理32。 | 解决了传统智能体“无视现有架构规范乱写代码”的问题。强迫团队沉淀规范，极大提高了在特定框架（如 Node.js API 开发）下的代码一致性32。 |
| **AutoCodeRover** | [github.com/nus-apr/auto-code-rover](https://github.com/nus-apr/auto-code-rover) | NUS 等高校联合 | 针对 GitHub Issue 的自动化代码修复代理系统。 | **程序结构感知**：不依赖纯文本匹配，而是基于抽象语法树（AST）搜索上下文；**统计学故障定位**：结合现有测试用例进行精确的错误溯源31。 | 将传统软件工程领域的故障定位（Fault Localization）技术与大语言模型结合的典范，提升了修复的精确度35。 |
| **MetaGPT** | [github.com/geekan/MetaGPT](https://github.com/geekan/MetaGPT) | MetaGPT 团队 | 老牌的多智能体协同框架，在此次浪潮中扩展了对标 Devin 的工程能力。 | **角色协同**：强调多角色分配（产品经理、架构师、工程师）的流水线协作机制；**数据解释器**：其 Data Interpreter 在数据爬取和可视化方面表现优异31。 | 探讨流水线式“软件工厂”概念的绝佳开源项目，在长上下文管理上独树一帜35。 |

### **1.3 周边工具、集成库与逆向工程代码**

这部分项目涵盖了对 Devin 商业特性的逆向模仿、第三方 API 封装以及 CI/CD 自动化集成组件，反映了工业界将智能体纳入现有开发流水线的强烈诉求。

| 项目名称 | 链接 | 作者/组织 | 核心内容摘要 | 技术亮点（沙箱/任务规划/多工具） | 参考价值与评价 |
| :---- | :---- | :---- | :---- | :---- | :---- |
| **opencode-fusion** | [github.com/mihneaptu/opencode-fusion](https://github.com/mihneaptu/opencode-fusion) | mihneaptu | 对 Cognition "Devin Fusion" 架构的极简逆向实现。 | **权限剥夺机制**：在代码层面强制剥夺主代理编辑文件的权限，使其必须通过规范化指令将任务委托给负责执行的廉价模型，并在本地记录审计日志（Audit Log）15。 | 证实了多模型路由在开源社区的极低成本落地可行性，提供了一套可审查、防篡改的代理委托流参考实现15。 |
| **honeyhive-daemon** | [github.com/honeyhiveai/honeyhive-daemon](https://github.com/honeyhiveai/honeyhive-daemon) | honeyhiveai | 针对 Devin 与 Claude Code 的后台进程监控与事件导出工具。 | **进程级探针**：利用本地 Hook 捕获智能体的真实工具调用（如 bash, edit, grep）；**思维链提取**：将代理的推理过程与系统级指标一并输出36。 | 解决了 AI Agent 在长时间运行中的“黑盒不可见”问题，适用于建立 AI 开发团队效能与安全评估体系36。 |
| **openhands-ai-action** | [github.com/marketplace/actions/openhands-ai-action](https://github.com/marketplace/actions/openhands-ai-action) | xinbenlv | 允许在 GitHub Actions 中直接调用 OpenHands (headless) 的 CI 插件。 | **环境隔离**：在 GitHub Runner 内置 Docker 沙箱；**事件触发**：将 PR 创建或 Issue 标签变动转化为带有环境变量的自然语言指令执行37。 | 展示了“AI As A CI Step”的未来工作流，非常适合结合 Dependabot 进行依赖更新后的代码自动重构和修复37。 |
| **liblab-devin-python-sdk** | [github.com/liblaber/liblab-devin-python-sdk](https://github.com/liblaber/liblab-devin-python-sdk) | liblaber | 非官方（内部生成）的 Devin 开放 API Python SDK 封装。 | **接口标准化**：提供了对认证、会话管理、附件处理的标准面向对象封装39。 | 供开发者研究如何将企业内部工单系统或内部知识库与外部 AI Agent API 进行编排整合的参考39。 |

## **第二类：技术博客、权威评测与学术论文汇总**

为了更深刻地评估 Devin 及其衍生架构的工程价值，学术界和工业界输出了大量高质量文献。以下按“架构设计理念”、“基准测试与论文”及“企业落地安全实践”三大维度进行深度整理。

### **2.1 架构解析与设计理念**

此类文章深度探讨了高级 AI 软件工程师底层应遵循的设计哲学。

| 文章/文献名称 | 链接/出处 | 作者/组织 | 核心内容摘要与技术看点 | 参考价值说明 |
| :---- | :---- | :---- | :---- | :---- |
| **Agentic MapReduce** | [devin.ai/blog/agentic-map-reduce](https://devin.ai/blog/agentic-map-reduce) | Cognition 官方 | **摘要**：探讨了为何全代码库推理任务不能由单一搜索型智能体完成，提出 Plan、Shard、Map、Reduce、Verify 五步法。 **看点**：解决智能体“把预算花在找代码而非分析代码上”的上下文污染难题5。 | 必读文献。展示了经典分布式系统理论在 LLM 时代的复兴，是构建企业级静态代码扫描与重构引擎的标杆理论5。 |
| **Devin Fusion: Frontier Performance at 35% Lower Cost** | [cognition.com/blog/devin-fusion](https://cognition.com/blog/devin-fusion) | Cognition 官方 | **摘要**：披露 Devin 内部多模型切换的细节。静态路由低效，真正的融合需要在会话进行中进行动态接管。昂贵模型只做架构级决定，廉价模型负责修改代码。 **看点**：降低对单一模型上下文依赖，引入跨模型免费交叉审查12。 | 极具实操指导意义，打破了“只有顶级大模型才能写好代码”的迷思，为企业降低 AI 调用成本提供了架构级方案14。 |
| **Agent-Native Development: A Deep Dive into Devin 2.0's Technical Design** | [medium.com/@takafumi.endo/...](https://medium.com/@takafumi.endo/agent-native-development-a-deep-dive-into-devin-2-0s-technical-design-3451587d23c0) | Takafumi Endo | **摘要**：深度剖析 Devin 2.0 从“全自治”向“基于 IDE 的人机协同”转型的动机，指出全自治在真实业务中产生的复合错误率极高。 **看点**：解析交互式规划（Interactive Planning）的底层机制，及 DeepWiki 如何解决工程知识资产沉淀问题7。 | 为构建内部 AI 工具链的企业指明了交互设计方向：放弃盲目追求“一键生成”，强调“过程可控与协同”7。 |

### **2.2 学术论文与基准测试 (SWE-bench) 深度解析**

SWE-bench 已成为验证 AI 软件工程师能力的“图灵测试”27。相关文献详细揭示了目前代理架构的上限与演进方向。

| 文章/文献名称 | 链接/出处 | 作者/组织 | 核心内容摘要与技术看点 | 参考价值说明 |
| :---- | :---- | :---- | :---- | :---- |
| **SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering** | [arxiv.org/abs/2405.15793](https://arxiv.org/abs/2405.15793) | Princeton NLP | **摘要**：系统性提出 ACI 概念，指出 LLM 表现不佳并非智力不足，而是受制于人类控制台界面。 **看点**：通过优化搜索命令、语法检查和分页查看器，使 LLM 能以更紧凑的上下文操作环境24。 | 奠基性学术论文。揭示了人机交互界面的设计不适用于“机器-机器”交互，是开发自主终端工具链的必读规范41。 |
| **Dissecting the SWE-Bench Leaderboards** | [arxiv.org/abs/2506.17208](https://arxiv.org/abs/2506.17208) | Matias Martinez 等 | **摘要**：全面研究了 SWE-Bench Lite 和 Verified 榜单上的 80 种提交策略与系统架构。 **看点**：对比了单智能体与多智能体架构优劣，指出多智能体若缺乏共享全局上下文决策往往脆弱，但单智能体也面临长上下文衰减问题42。 | 宏观视角的行业现状综述，详尽分析了 Claude 3.5 模型在代码修复领域的压倒性优势43。 |
| **OpenHands: An Open Platform for AI Software Developers as Generalist Agents** | [arxiv.org/abs/2511.03690](https://arxiv.org/abs/2511.03690) | All-Hands-AI | **摘要**：详述 OpenHands V1 架构升级，确立了沙箱抽象、状态恢复和 LiteLLM 路由的工业标准。 **看点**：通过大规模生产数据论证了“默认无状态”设计如何显著降低代理在长周期任务中的故障率3。 | 提供了工程化落地的实证数据，展示了如何从原型走向高可用的分布式代理底座3。 |
| **SWE-bench Deep Dive: Redefining AI for Software Engineering** | [medium.com/@madhav\_mishra/...](https://medium.com/@madhav_mishra/swe-bench-deep-dive-redefining-ai-for-software-engineering-2898b1149b3d) | Madhav Mishra | **摘要**：分析了 SWE-Bench 多个变体的演进，阐述了模型失败的常见模式：需求理解缺失、测试套件复杂、上下文溢出。 **看点**：提供容器化评估环境的稳健错误处理最佳实践（Robust Error Handling）27。 | 为希望在企业内网跑通代码评测的开发者提供了极具价值的避坑指南和代码规范27。 |

### **2.3 行业实践、落地案例与安全合规指南**

这一类别汇总了顶级团队在引入 Devin 及同类工具时的真实痛点、解决方案及安全防御策略。

| 文章/文献名称 | 链接/出处 | 作者/组织 | 核心内容摘要与技术看点 | 参考价值说明 |
| :---- | :---- | :---- | :---- | :---- |
| **Devin Security Best Practices** | [vibe-eval.com/agentic-coding-security/...](https://vibe-eval.com/agentic-coding-security/devin-security-practices/) | Vibe-eval 安全社区 | **摘要**：指出完全自治开发带来的隐患：智能体可能为了让测试通过而硬编码凭证或绕过安全协议。 **看点**：强调将执行环境视为“不可信上下文”，PR 必须执行 SAST 扫描，涉及鉴权的底层重构必须阻断自动合入并强制人工 review10。 | 企业 CISO 及安全团队部署云端代工代理时的强制性红线指导规范10。 |
| **Nubank Core ETL Migration Case Study** | [devin.ai/](https://devin.ai/) | Nubank (Cognition 披露) | **摘要**：Nubank 将其 8 年历史、数百万行代码的核心 ETL 单体架构迁移至微服务。 **看点**：人类工程师仅负责制定规则并提供少许 Fine-tuning 样本。Devin 自主编写脚本进行机械性迁移，实现了 12 倍效率提升与 20 倍成本节约11。 | 证明了 AI 工程师在“逻辑规律明确、规模庞大”的代码翻新重构任务中的绝对投资回报率11。 |
| **Devin x GitHub Actions 自动化 Renovate PR 实践** | [tech.connehito.com/entry/2025/06/16/200450](https://tech.connehito.com/entry/2025/06/16/200450) | Connehito 开发团队 | **摘要**：利用 Devin Playbook 结合 CI 自动处理海量 Renovate 依赖更新 PR。 **看点**：让 Devin 自动阅读官方变更日志、评估破坏性变更影响范围并生成测试代码，人工介入缩减为“审核调查报告”44。 | 极其接地气的中小型团队提效实践，其提供的 Prompt Playbook 结构可直接复用44。 |
| **Devin から Claude Code Actions へ ── アカウント管理の移行** | [tech.findy.co.jp/entry/2026/06/16/070000](https://tech.findy.co.jp/entry/2026/06/16/070000) | Findy SRE 团队 | **摘要**：因 Devin 更改了 Slack 中的集成计费策略，团队决定将基础设施的 Terraform 变更自动化平台迁移至 Claude Code Actions。 **看点**：利用 Deno Slack SDK 和 GitHub App 鉴权实现任务的自动流转，采用多层校验防止权限越界执行45。 | 揭示了企业严重依赖单一商业智能体平台时面临的供应商锁定（Vendor Lock-in）风险，展示了备选 API 方案落地的技术细节45。 |

## **深度技术推演与产业未来展望**

综合上述涵盖框架演进、开源生态、学术验证及工业实践的海量技术细节，可以萃取出关于 AI 软件工程演进的几项高阶洞察：

### **1\. 交互范式的重塑：“人在回路”取代“盲目自治”**

技术界初期对 Devin 抱有“完全替代人类编码”的理想主义预期，但在大型业务系统的实测中发现，完全自治的黑盒执行在遇到需求歧义时，极易产生逻辑偏移，造成巨大的上下文资源浪费7。从 Devin 2.0 引入 Interactive Planning，以及开源项目 Sirji 强制要求开发者输入伪代码规范（Pseudocode）的趋势可以看出，未来的 AI 开发工具并非消除人类，而是将人类工程师的职责从“代码打字员”上移至“架构审阅者与业务边界定义者”7。“可操纵的自主性（Steerable Autonomy）”将成为衡量下一代代码 Agent 的核心指标。

### **2\. 经济账重构架构：多模型混合路由（Multi-model Harness）成为刚需**

在长周期的工程任务中，计算成本极其敏感。Cognition 披露的 Devin Fusion 数据证实了工程化任务中对模型“智力密度”的需求是极度不均衡的。规划代码结构、消除逻辑歧义需要类似 Claude 3.5 Sonnet 级别的推理能力；而遍历文件目录、运行单元测试等任务，廉价的侧端模型（Sidekick）即可胜任14。开源项目 opencode-fusion 在本地成功实现了通过“机械剥夺高级模型文件编辑权限”来强制降本的逻辑15。可以预见，通过模型分级路由（Routing）来平衡质量与成本，将成为所有 AI IDE 及开源基座的标准配置。

### **3\. 分析范式的升级：从单体 RAG 走向 Agentic MapReduce 集群**

面对动辄数 GB 的企业级代码库，传统的 RAG（检索增强生成）技术由于文本切片丢失了代码语法结构的关联性，导致准确率低下；而单体智能体则会陷入海量文件的信息过载中5。Agentic MapReduce 架构的提出，实际上是将传统编译器理论（如 AST 语法树解析）与 LLM 语义理解的无缝融合5。通过让 LLM 编写确定性提取规则（Plan），由传统脚本执行海量过滤（Shard），再由隔离的小型 LLM 沙箱并行精读高危片段（Map），最终汇聚逻辑（Reduce），这标志着 AI 软件工程师正从“一个聪明的聊天机器人”演变为“一套分布式的自动化审计集群”5。

### **4\. 生产环境的安全底线：沙箱隔离与供应链防御**

随着系统从“代码补全”跃升为“自动化构建与执行”，AI 被赋予了拉取依赖、修改环境及提交流水线的权限，软件供应链攻击风险呈指数级上升10。Vibe-eval 社区的安全规范和 OpenHands V1 架构的演进共同指向了一个共识：必须在物理层面切断大模型与底层系统的直接联系。这包括采用容器化沙箱隔离执行命令、实施严格的无状态（Stateless）日志审查机制，以及在默认情况下禁用沙箱的网络出站请求以防止数据外发3。  
总结而言，Devin 及其衍生出的开源和理论生态，已经清晰地勾勒出未来软件工业流水线的蓝图。无论是大厂内部的自研提效工具，还是面向未来的开源架构基座，均需在上下文管理机制、多模型成本控制、人机交互干预触点以及底层沙箱安全这四大维度上进行深度布局与打磨。对于现代软件工程师和架构师而言，掌握并驾驭这些智能体工作流，已成为下一代技术竞争不可或缺的核心能力。

#### **Works cited**

> 1. Introduction \- arXiv, [https://arxiv.org/html/2604.26275v1](https://arxiv.org/html/2604.26275v1)  
> 2. 引言, [https://pdf.dfcfw.com/pdf/H3\_AP202510161763023585\_1.pdf?1760606589000.pdf](https://pdf.dfcfw.com/pdf/H3_AP202510161763023585_1.pdf?1760606589000.pdf)  
> 3. The OpenHands Software Agent SDK: A Composable and Extensible Foundation for Production Agents \- arXiv, [https://arxiv.org/html/2511.03690v2](https://arxiv.org/html/2511.03690v2)  
> 4. SWE-bench technical report \- Cognition, [https://cognition.com/blog/swe-bench-technical-report](https://cognition.com/blog/swe-bench-technical-report)  
> 5. Agentic MapReduce \- Devin, [https://devin.ai/blog/agentic-map-reduce](https://devin.ai/blog/agentic-map-reduce)  
> 6. Cognition、マルチモデルAIハーネス「Devin Fusion」発表 \- CodeZine, [https://codezine.jp/news/detail/24728](https://codezine.jp/news/detail/24728)  
> 7. Agent-Native Development: A Deep Dive into Devin 2.0's Technical Design \- Medium, [https://medium.com/@takafumi.endo/agent-native-development-a-deep-dive-into-devin-2-0s-technical-design-3451587d23c0](https://medium.com/@takafumi.endo/agent-native-development-a-deep-dive-into-devin-2-0s-technical-design-3451587d23c0)  
> 8. Devin AI vs OpenDevin vs Goose: Evaluating the Best Autonomous Coders, [https://emasterlabs.com/devin-ai-vs-opendevin-vs-goose-autonomous-coders-comparison](https://emasterlabs.com/devin-ai-vs-opendevin-vs-goose-autonomous-coders-comparison)  
> 9. Cognition: How the Autonomous AI Engineer Devin is Transforming Software Development, [https://note.com/gen\_ai/n/n2e9e50716877?hl=en](https://note.com/gen_ai/n/n2e9e50716877?hl=en)  
> 10. Devin Security Best Practices for Teams (2026) \- VibeEval, [https://vibe-eval.com/agentic-coding-security/devin-security-practices/](https://vibe-eval.com/agentic-coding-security/devin-security-practices/)  
> 11. Devin | The AI Software Engineer, [https://devin.ai/](https://devin.ai/)  
> 12. Devin Fusion , DeepSeek DSpark , economy of tokens \- TLDR, [https://tldr.tech/ai/2026-06-30](https://tldr.tech/ai/2026-06-30)  
> 13. 「従来のモデルルーティングはクソ」 コスト35％減で最先端モデルの性能を維持する「Devin Fusion」発表 \- ITmedia AI＋, [https://www.itmedia.co.jp/aiplus/article/2606/30/2000000140/](https://www.itmedia.co.jp/aiplus/article/2606/30/2000000140/)  
> 14. Devin Fusionはモデル選定ではなくルーティング設計である \#AIエージェント \- Qiita, [https://qiita.com/mhamadajp/items/f1f25139fe8e249cb5eb](https://qiita.com/mhamadajp/items/f1f25139fe8e249cb5eb)  
> 15. mihneaptu/opencode-fusion: Main agent plans and reviews \- GitHub, [https://github.com/mihneaptu/opencode-fusion](https://github.com/mihneaptu/opencode-fusion)  
> 16. Evaluating Security Swarm \- Devin, [https://devin.ai/blog/security-swarm-eval](https://devin.ai/blog/security-swarm-eval)  
> 17. Devin for Security, [https://devin.ai/security/](https://devin.ai/security/)  
> 18. AI-App/All-Hands-AI.OpenHands: OpenHands: Code Less, Make More \- GitHub, [https://github.com/AI-App/All-Hands-AI.OpenHands](https://github.com/AI-App/All-Hands-AI.OpenHands)  
> 19. Deploy OpenHands on GPU Cloud: Self-Host the Open-Source AI Software Engineering Agent (2026 Guide) | Spheron Blog, [https://www.spheron.network/blog/deploy-openhands-gpu-cloud/](https://www.spheron.network/blog/deploy-openhands-gpu-cloud/)  
> 20. OpenHands Agent Framework \- Emergent Mind, [https://www.emergentmind.com/topics/openhands-agent-framework](https://www.emergentmind.com/topics/openhands-agent-framework)  
> 21. OpenHands \- GitHub, [https://github.com/openhands](https://github.com/openhands)  
> 22. OpenHands — Deep Dive & Build-Your-Own Guide \- DEV Community, [https://dev.to/truongpx396/openhands-deep-dive-build-your-own-guide-1al0](https://dev.to/truongpx396/openhands-deep-dive-build-your-own-guide-1al0)  
> 23. SWE-agent 2.0: Open-Source Autonomous AI Software Engineering | YUV.AI Blog, [https://yuv.ai/blog/swe-agent-v2](https://yuv.ai/blog/swe-agent-v2)  
> 24. princeton-nlp/SWE-agent: turns LMs (e.g. GPT-4) into software engineering agents that can resolve issues in real GitHub repositories. \#915, [https://github.com/irthomasthomas/undecidability/issues/915](https://github.com/irthomasthomas/undecidability/issues/915)  
> 25. SWE-agent takes a GitHub issue and tries to automatically fix it, using your LM of choice. It can also be employed for offensive cybersecurity or competitive coding challenges. \[NeurIPS 2024\], [https://github.com/swe-agent/swe-agent](https://github.com/swe-agent/swe-agent)  
> 26. Getting Started \- SWE-agent documentation, [https://swe-agent.com/latest/](https://swe-agent.com/latest/)  
> 27. SWE-bench Deep Dive: Redefining AI for Software Engineering | by Madhav Mishra, [https://medium.com/@madhav\_mishra/swe-bench-deep-dive-redefining-ai-for-software-engineering-2898b1149b3d](https://medium.com/@madhav_mishra/swe-bench-deep-dive-redefining-ai-for-software-engineering-2898b1149b3d)  
> 28. stitionai/devika: Devika is the first open-source implementation of an Agentic Software Engineer. Initially started as an open-source alternative to Devin. \- GitHub, [https://github.com/stitionai/devika](https://github.com/stitionai/devika)  
> 29. devin · GitHub Topics, [https://github.com/topics/devin?l=python](https://github.com/topics/devin?l=python)  
> 30. vunderkind/devon: An open-source alternative to Devin, the world's first AI software developer. \- GitHub, [https://github.com/vunderkind/devon](https://github.com/vunderkind/devon)  
> 31. Awesome Devin-inspired AI agents \- GitHub, [https://github.com/e2b-dev/awesome-devins](https://github.com/e2b-dev/awesome-devins)  
> 32. Overview | Sirji Docs, [https://docs.sirji.ai/](https://docs.sirji.ai/)  
> 33. Sirji is a framework to build & run custom AI agents for your everyday dev tasks. \- GitHub, [https://github.com/sirji-ai/sirji](https://github.com/sirji-ai/sirji)  
> 34. Releases · sirji-ai/sirji \- GitHub, [https://github.com/sirji-ai/sirji/releases](https://github.com/sirji-ai/sirji/releases)  
> 35. Open-Source Alternatives to Devin — E2B Blog, [https://e2b.dev/blog/open-source-alternatives-to-devin](https://e2b.dev/blog/open-source-alternatives-to-devin)  
> 36. HoneyHive daemon for Claude Code telemetry and coding agent exporters \- GitHub, [https://github.com/honeyhiveai/honeyhive-daemon](https://github.com/honeyhiveai/honeyhive-daemon)  
> 37. OpenHands AI Action \- GitHub Marketplace, [https://github.com/marketplace/actions/openhands-ai-action](https://github.com/marketplace/actions/openhands-ai-action)  
> 38. OpenHands GitHub Action完全ガイド \- 自動化でさらなる生産性向上を \- Zenn, [https://zenn.dev/sunwood\_ai\_labs/articles/openhands-github-action-automation-guide](https://zenn.dev/sunwood_ai_labs/articles/openhands-github-action-automation-guide)  
> 39. Python SDK for Devin Generated by liblab \- GitHub, [https://github.com/liblaber/liblab-devin-python-sdk](https://github.com/liblaber/liblab-devin-python-sdk)  
> 40. \[2405.15793\] SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering \- arXiv, [https://arxiv.org/abs/2405.15793](https://arxiv.org/abs/2405.15793)  
> 41. SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering, [https://openreview.net/forum?id=mXpq6ut8J3](https://openreview.net/forum?id=mXpq6ut8J3)  
> 42. Dissecting the SWE-Bench Leaderboards: Profiling Submitters and Architectures of LLM- and Agent-Based Repair Systems \- arXiv, [https://arxiv.org/html/2506.17208v2](https://arxiv.org/html/2506.17208v2)  
> 43. Dissecting the SWE-Bench Leaderboards: Profiling Submitters and Architectures of LLM- and Agent-Based Repair Systems \- arXiv, [https://arxiv.org/pdf/2506.17208](https://arxiv.org/pdf/2506.17208)  
> 44. Devin x GitHub ActionsでRenovateのPR対応を自動化する実践ノウハウ \- コネヒト開発者ブログ, [https://tech.connehito.com/entry/2025/06/16/200450](https://tech.connehito.com/entry/2025/06/16/200450)  
> 45. DevinからClaude Code Actionsへ アカウント管理の自動化基盤を移行した判断とアーキテクチャ \- Findy Tech Blog, [https://tech.findy.co.jp/entry/2026/06/16/070000](https://tech.findy.co.jp/entry/2026/06/16/070000)