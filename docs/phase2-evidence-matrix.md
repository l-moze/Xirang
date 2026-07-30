# 息壤 Phase 2 可审计证据矩阵（Auditable Evidence Matrix）

> 状态：**Audited Reference（更新至 2026-07-30），证据参考资料，非规范性契约。**
>
> 本文件把 Phase 2 规划涉及的实质性主张按证据等级分类，供团队判断“哪些可以安全地据以设计”。它不替代 MVP 已实现基线，也不替代 Phase 2 已批准目标契约。实现范围和状态以 `docs/spec-phase2.md` §0 为准；本文件本身不构成产品承诺。
>
> 编制日期：2026-07-27。所有行均标注来源文件与（尽可能的）章节/行号。
>
> **可移植性边界**：`campaign/REPORT.md` 与原始运行目录被 `.gitignore` 排除，只存在于当前工作区。它们可作为本次审计的原始来源，但不能作为新 clone/CI 的唯一门禁输入；第二轮 M6 必须把必要轨迹脱敏后固化到受版本控制的 fixture。仓库内不存在的日志、镜像或命令不得标为“直接观测已通过”。

---

## 第 1 节 · 证据分级图例（Evidence Tier Legend）

| 标签 | 含义 | 判定标准 |
| --- | --- | --- |
| `直接观测` | 本仓库自有代码 / 测试 / campaign 运行验证 | 由我们自己的 `campaign/` 真实运行、离线回归或对报告代码的核查得到 |
| `上游源码核实` | 固定提交的官方开源仓库源码、包元数据和许可证 | 可证明上游在该提交的具体实现边界；不能证明其未来版本，也不能自动生成 Xirang 产品契约 |
| `固定版本源码映射解读` | 第三方对可取得的发布包/source map 做逐文件解析，并固定分析版本与报告提交 | 可作为内部机制和测试假设的高价值补充；不得把工具数量、私有开关、函数名或未公开行为写成厂商官方稳定事实，关键结论仍需官方文档、开源源码或 Xirang A/B 交叉验证 |
| `上游制品核实` | 官方镜像仓库的 OCI manifest、config、history 与不可变 digest | 可证明该镜像制品在审计时的架构、默认用户、构建历史与体积边界；不能替代漏洞扫描或 Xirang 运行验证 |
| `官方声明` | 供应商官方文档 / 公告 | 来自 arXiv 官方元数据、Cognition/Devin 官方 blog/docs、NVD 等一手权威来源 |
| `多源交叉验证` | ≥2 个**独立**来源一致 | 两个及以上互不派生的来源得出相同结论 |
| `单源推测` | 仅一个来源，或属推断 | 单份报告、单条二手引用，或基于证据的工程外推（不等于已证事实） |
| `尚未验证` | 已断言但未收集证据 | 报告或计划提到，但没有实测 / 一手证据支撑 |

**去重铁律（用户强制要求）：** 重复文件**不构成**独立佐证。`调研报告/Devin产品设计分析/Devin 深度产品结构分析报告.md` 曾有一份逐字节相同的副本（md5 均为 `7457494e205c59e8478f1b7db26324cc`），该副本已于 2026-07-28 删除；正本全文按**单一来源**计，绝不计作两次交叉验证。

---

## 第 2 节 · 平台能力证据（来源：`campaign/REPORT.md`）

以下均为我们自己的真实多供应商 campaign 运行结果，故基准等级为 `直接观测`。关键区分：**"平台收口" 与 "Agent 完成任务" 是两条独立曲线**。

| 主张 | 等级 | 来源位置 | Phase 2 参考含义 |
| --- | --- | --- | --- |
| 平台对 4 个模型全部 **77/77 真实任务干净收口**，观察到的 run 最终 `post_leak=0` | `直接观测` | `campaign/REPORT.md` §1、§7bis(L217-231)、§9(L422-426) | 收口/资源回收语义在真实多供应商负载下成立，是 Phase 2 可依赖的平台基线 |
| **收口 ≠ 完成**：无论模型成败/限流/取消，任务全部进合法终态并回收资源；客观正确率单独随模型能力分化 | `直接观测` | §1(L54-56)、§4(L135-137)、§7bis(L242-244) | 平台指标与 Agent 能力指标须分开度量，勿混淆 |
| 压力测试：scripted×真实 Docker，**6 场景 202 任务全部干净收口、结束残留全 0**、`all_passed=True` | `直接观测` | §7ter(L308-317) | 调度/有界队列/沙箱生命周期在受控高负载下无泄漏窗口 |
| **容器峰值恒等于并发上限**（并发 3/4/6→峰值 3/4/6），0.2s 高频采样验证，`max_concurrent_tasks` 为硬约束 | `直接观测` | §7ter(L318-322)、§9(L423-425) | 并发上限是可信硬边界，无超额创建 |
| **背压守恒**：60 突发提交 = 7 接纳 + 53 拒绝（`accepted+429==burst`），有界队列不超额不丢任务 | `直接观测` | §7ter(L313)、§10(L442-443) | 背压语义确定，可作为 Phase 2 队列行为基准 |
| 取消风暴（30 任务同时取消）、负载下关闭（D13）均全部收口、0 残留 | `直接观测` | §7ter(L314-315,L325-327) | 取消/关闭兜底清理在高负载下生效 |
| 离线确定性基线：**153 unit + 85 非 Docker 集成 + 33 Docker 集成全绿**；ruff/format 通过 | `直接观测` | §1(L46-48)、§8(L408) | 可无网络重跑的可证伪平台契约保证 |
| scripted×真实 Docker 语义矩阵 **31/31 收口、31/31 正确、0 残留**（覆盖熔断/预算/超时/背压/取消/导入导出） | `直接观测` | §8(L410-414) | 平台侧确定性语义与供应商可用性解耦 |
| 隔离不变量由 33 项 Docker 集成测试覆盖（非 root、只读根、network=none、内存/CPU/pids/tmpfs 限额、启动探针） | `直接观测` | §9(L427-428) | Phase 2 安全隔离的既有测试覆盖面 |
| **任务会话边界**：现有压力与 Docker 证据已覆盖单控制面进程内的 FIFO/有界队列、并发上限、取消、关闭和资源回收；任务引用、事件序号和清理账本仍在内存，未覆盖重启后的任务查询、事件续读和结果/清理对账 | `代码审计 + 尚未验证` | `backend/xirang/scheduler/scheduler.py`：`asyncio.Queue`、`_entries`、`next_event_id`、`_deletion_retries` 全为进程内状态；现有 campaign §7ter/§10 | 证明复杂调度不是当前缺口；触发 M10 Task Execution Session。M10 前不得声称有权威持久任务历史或跨重启恢复；Worker lease/fencing 仍属 roadmap |
| 凭据卫生：全键值扫描确认产物/JSON/事件/报告无完整 key 明文；`.env`、`campaign/` 均被 `.gitignore` 排除 | `直接观测` | §9(L429-433)、报告开头(L9-10) | 凭据处理达标，可延续到 Phase 2 |
| **未发现平台实现缺陷**（Blocker/High/Medium 均为"无"）；未为任何失败放宽安全约束或改核心契约 | `直接观测` | §1(L63)、§6(L184-194) | 现有 MVP 平台契约在本轮范围内无需返工 |

### 2.1 行业任务执行形态核对（2026-07-30）

以下只记录厂商公开的产品行为，不推断其私有调度实现：

| 公开行为 | 等级 | 官方来源 | 对 Xirang 的约束 |
| --- | --- | --- | --- |
| Claude Code 的核心循环是收集上下文、采取行动、验证结果；用户可中断和补充信息 | `官方文档` | [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works) | M8 verifier、事件与用户可见结果优先于复杂调度算法 |
| Claude Code 云端每个 session 使用独立环境，可后台持续并让多个 session 独立并行；公开文档没有披露 lease/fencing 等内部实现 | `官方文档` | [Claude Code on the web](https://code.claude.com/docs/en/claude-code-on-the-web)、[Security](https://code.claude.com/docs/en/security) | M10 对齐“一个任务一个隔离 Execution Session、后台可查询、可审阅”，不得把未公开的分布式机制冒充竞品设计 |
| Codex Cloud 为任务创建容器、checkout 仓库、执行 setup、运行 Agent Loop，最后展示结果与 diff；支持独立云环境和并行委派 | `官方文档` | [Cloud environments](https://learn.chatgpt.com/docs/environments/cloud-environment.md)、[Codex cloud](https://developers.openai.com/codex/cloud) | M10 需要统一环境、日志、结果和审阅入口；不要求第二轮先实现通用工作流引擎 |
| GitHub Copilot cloud agent 在独立 ephemeral development environment 中后台完成单仓库/单分支任务，执行测试并进入 PR review 流程 | `官方文档` | [About GitHub Copilot cloud agent](https://docs.github.com/en/copilot/concepts/coding-agent/coding-agent) | 保持任务边界简单、隔离、可验证、可审阅，并设置明确超时；复杂多资源调度继续延期 |

**归纳（项目决策，不是厂商内部事实）**：三家公开行为共同支持 `Task -> isolated Execution Session -> Agent Loop -> verification/result -> review/follow-up`。因此 M10 只建设单部署 Task Execution Session；PostgreSQL 专用队列、独立 Worker、lease/heartbeat/fencing、跨进程接管和复杂能力匹配留在 roadmap，直到 Xirang 出现相应瓶颈。

### 2.2 Agent Harness 能力核对（2026-07-30）

本节回答“哪些机制能直接提升当前单 Agent 完成率”。证据按来源分层：Claude/Codex 官方文档证明公开产品语义；OpenHands 固定提交 `421601e47322df382233b5775a49ad13b6b8fa16` 证明开源实现；OpenedClaude 固定提交 `a52d83b77961a2c5e2df60ba26f951bd2a0d7e40` 基于 `@anthropic-ai/claude-code@2.1.88` source map，提供 Claude Code 内部机制的版本化深度解读。后者不是 Anthropic 官方源码，但其机制细节会被认真用于 Xirang 设计和 A/B 假设。

| 能力 / 机制 | 等级 | 在线证据 | 对 Xirang 的裁定 |
| --- | --- | --- | --- |
| Claude Code 的公开 Agent 循环是收集上下文、采取行动、验证结果；工具结果进入后续决策，用户可以中断或补充信息 | `官方文档` | [How Claude Code works](https://code.claude.com/docs/en/how-claude-code-works.md)、[Agent loop](https://code.claude.com/docs/en/agent-sdk/agent-loop.md) | M11 继续保持简单自主循环；增强点放在 Model View、工具反馈、steering 和 verifier，不建设复杂调度算法 |
| Claude Code 把 `CLAUDE.md` 当模型上下文而非强制安全配置；根项目指令和稳定规则在 compaction 后重新注入，路径级规则按需加载 | `官方文档` | [Memory](https://code.claude.com/docs/en/memory.md)、[Context window](https://code.claude.com/docs/en/context-window.md) | M11 首批只加载根项目指令并记录 digest/截断；平台安全规则保持独立。路径级动态规则和自动记忆继续延期 |
| Codex 自动加载分层 `AGENTS.md`，更接近 cwd 的指令优先；支持自动/手动 compaction、运行中 steer 和立即 interrupt | `官方文档` | [AGENTS.md](https://learn.chatgpt.com/docs/agent-configuration/agents-md)、[Prompting: steering and queuing](https://learn.chatgpt.com/docs/prompting#steering-and-queuing)、[Codex App Server](https://developers.openai.com/codex/app-server)（`turn/steer`、`turn/interrupt`、`thread/compact/start`） | Xirang 采用根 `AGENTS.md`、缺失时回退根 `CLAUDE.md` 的自有兼容顺序；不声称 Codex 原生读取 `CLAUDE.md` 或 Claude Code 原生读取 `AGENTS.md`。M11 使用独立 HTTP steer + SSE 状态，cancel 保持立即 interrupt，不引入 pause/resume |
| OpenHands Model View 显式维护 Observation 唯一、Action/Observation 配对、同一 LLM response batch 原子性和 tool loop 原子性 | `上游源码核实` | [observation_uniqueness.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-sdk/openhands/sdk/context/view/properties/observation_uniqueness.py)、[tool_call_matching.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-sdk/openhands/sdk/context/view/properties/tool_call_matching.py)、[batch_atomicity.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-sdk/openhands/sdk/context/view/properties/batch_atomicity.py)、[tool_loop_atomicity.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-sdk/openhands/sdk/context/view/properties/tool_loop_atomicity.py) | M11 增加 `ModelViewSnapshot + ModelViewValidator`，在 LLM 调用前和 M10 恢复审计时验证完整性；Xirang 当前单 action 只实现所需不变量，不复制整套 condenser |
| OpenHands 默认、GPT-5、Gemini preset 使用不同文件工具形状：FileEditor、ApplyPatch、Read/Write/Edit/ListDirectory | `上游源码核实` | [default.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-tools/openhands/tools/preset/default.py)、[gpt5.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-tools/openhands/tools/preset/gpt5.py)、[gemini.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-tools/openhands/tools/preset/gemini.py) | 工具 schema 必须绑定 provider/model/preset 版本；先做 `bash-only` 与最小文件工具 preset 的逐模型 A/B，不把 `apply_patch` 幻觉直接解释为应全局开放该工具 |
| OpenHands StuckDetector 覆盖重复 action/observation、重复 action/error、Agent monologue 和 A-B 交替循环 | `上游源码核实` | [stuck_detector.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-sdk/openhands/sdk/conversation/stuck_detector.py) | M11 在现有连续指纹上补重复错误、交替模式和无进展检测；保持确定性，只允许一次策略纠偏，不调用 critic Agent |
| Claude Code QueryEngine 区分会话级状态与每轮 `query()`，每轮使用不可变快照；工具池在发送给模型前过滤并稳定排序 | `固定版本源码映射解读` | [QueryEngine](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/01-query-engine.md)、[Tool System](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/02-tool-system.md)、[免责声明](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/DISCLAIMER_CN.md) | M11 为每次 LLM 调用记录 event watermark、plan/steering/preset 版本和 view digest；同一次 provider 重试复用快照，运行中配置不改变工具集合 |
| Claude Code 文件工具共享 FileStateCache：Read 记录状态，Edit 校验旧内容唯一性和过时写入；大工具结果写入磁盘并返回预览与可再次读取的路径 | `固定版本源码映射解读` | [Tool System §11-13](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/02-tool-system.md) | 文件工具实验至少实现 path/symlink/digest/stale-write 保护；M11 增加 task-scoped opaque `output_ref` 和 stdout/stderr head+tail 预览，但仍受 sandbox hard limit 与清理策略约束 |
| Claude Code microcompact 先清理旧工具结果，再按完整 API 轮次压缩；压缩逻辑显式保护 tool pair 和 response batch 不变量 | `固定版本源码映射解读` | [Compact System](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/11-compact-system.md) | M11 采用“typed stub → 整事务移除”的确定性两级冷凝；LLM 摘要、repo map、RAG 和跨会话记忆仍属 Experimental/R6 |
| Claude Code append-only transcript 恢复时检查链、孤立工具结果和 interrupted turn；Bridge 使用 SSE/POST、投递状态和冲突裁决处理远程会话 | `固定版本源码映射解读` | [Session Persistence](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/09-session-persistence.md)、[Bridge System](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/13-bridge-system.md) | M10/M11 增加 EventLog/snapshot 高水位对账、dangling Action 合成闭合和 steering received→applied/rejected 终态；单部署第二轮仍不引入 worker epoch/lease/fencing |
| Claude Code withRetry 按错误码分策略（429 遵守 Retry-After、上下文溢出缩 max_tokens 重试、前台/后台分层），并将 prompt-too-long 单列为可恢复错误而非直接失败 | `固定版本源码映射解读` | [QueryEngine §7](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/01-query-engine.md)、[Services/API §3](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/15-services-api-layer.md) | M7 重试增量：遵守 `Retry-After` + 抖动防并发放大；`context_length_exceeded` 单列 `CONTEXT_OVERFLOW`（不进工具协议路径），交 M11 冷凝接管重试。Xirang 墙钟硬预算下不采用无限重试 |
| Claude Code prompt cache 键对 system prompt 前缀、工具排序和 beta header 字节敏感；用锁存 + 分区稳定排序 + 动态边界保持缓存稳定，单次翻转成本 ×12 | `固定版本源码映射解读` | [Services/API §5](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/15-services-api-layer.md)、[Tool System §8](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/02-tool-system.md)、[Context Assembly](https://github.com/openedclaude/claude-reviews-claude/blob/a52d83b77961a2c5e2df60ba26f951bd2a0d7e40/architecture/zh-CN/10-context-assembly.md) | 百炼/OpenAI 支持 prompt caching：design P1 加"稳定前缀/动态后缀 + 工具冻结排序 + transport 冻结"公理；M7.1 A/B 因子只动动态后缀并区分缓存创建/命中 token，否则污染归因。Anthropic 私有 `cache_edits` 无损删中间不可用，冷凝按删除即失效后缀估算 |

**采用结论**：第二轮真正需要加强的是单 Agent Harness，而不是调度复杂度。Build now 包含根项目指令、working plan、可审计 Model View、完整性验证、确定性两级冷凝、有界可恢复输出、action 边界 steering、stuck detection 和 M8 verifier 闭环；模型专用文件工具作为正式 gated A/B。此外吸收三项贯穿性工程约束：prompt cache 稳定性（稳定前缀/动态后缀 + 工具冻结排序，进 design P1 与 M7.1 A/B 受控变量）、重试遵守 `Retry-After` + 抖动的并发反放大、上下文溢出单列 `CONTEXT_OVERFLOW` 交冷凝接管。通用 hooks/plugins/MCP、多 Agent、并行工具、LLM 摘要、长期记忆、无限重试和复杂恢复不因上游存在而自动进入范围。

**审计更正记录（同一主题记录 both 版本 + 标注更正）：**

| 早先过强结论 | 更正后结论 | 等级 | 来源 |
| --- | --- | --- | --- |
| "所有失败均为模型/供应商问题" | **被本轮证据推翻**：首轮 L2/L3 的两个失败实为 `sandbox_error: No such container`，根因是 campaign 固定复用 `xirang-campaign` 实例标签导致跨 run 互相清理容器——**确定的测试基础设施缺陷**，非模型错误 | `直接观测`（更正） | §1(L16-30)、§5ter(L263-282)、§7quater(L353-356) |
| 早期 Agent 正确率 20/25、15/27、4/12、4/13 | **已从 Stage 2 准入证据中剔除**：旧判据会假阳性（pytest 只查 `"a+b"` 子串、TODO 只查文件名/强制同行匹配）；仅保留为历史矩阵观测 | `直接观测`（更正） | §1(L33-38)、§4(L118-119)、§7quater(L338-341)、§11(L456-458) |
| "首轮 401 = 凭据失效、真实测试被阻断" | **误判**：真因是 `.env` 解析 fixture 多截取 1 个字符（56→57）；修正后直连 Groq `/models` 得 HTTP 200 | `直接观测`（更正） | §2(L67-77) |
| 瞬时 `containers_leaked=1` 疑似平台竞态 | 经压力测试**反证**：平台自身任何压力均不产生残留；瞬时 leaked 仅在外部资源枯竭（17 外部容器+8.3GB 内存）时出现且不可复现，最终 `post_leak=0` | `直接观测`（更正） | §6bis/§5ter(L263-282)、§7ter(L329-332) |
| `mypy` 因 `.venv` 指向失效解释器无法验证 | `.venv` 已修复；2026-07-27 复核 `uv run mypy backend` 返回 `Success: no issues found in 40 source files` | `直接观测`（更正） | 本地验证记录；`docs/implementation-plan-v2.md` §2.1 |

---

## 第 3 节 · 模型 / 供应商兼容性证据（Stage 2 强化 verifier）

均为 `直接观测`（我们自己的真实端点运行）。强化 verifier = pytest 在独立受限 Docker 沙箱实跑取真实退出码 + 测试文件 SHA-256 未改；TODO 按权威清单核对完整路径+文本+数量；并发逐任务唯一产物隔离。

### 3.1 四模型 Stage 2 强化 verifier 实测（磁盘核实，Groq 加 30s 节流分离 TPM）

| 模型 | 端点 | pytest 真 exit0 | TODO 权威清单 | 平台收口 | 结论 | 等级 |
| --- | --- | --- | --- | --- | --- | --- |
| `qwen3.7-flash` | 阿里云百炼 | **10/10** | **5/5** | 干净 | ✅ 达 Stage 2 gate（唯一达标候选） | `直接观测` |
| `openai/gpt-oss-20b` | Groq | **2/5** | **4/5** | 干净 | ❌ pytest `apply_patch` 稳定复现 | `直接观测` |
| `openai/gpt-oss-120b` | Groq | **0/5** | **0/5** | 干净 | ❌ tool_use_failed / output_parse_failed | `直接观测` |
| `llama-3.3-70b-versatile` | Groq | **0/5** | **0/5** | 干净 | ❌ `<function=…>` 文本格式全被拒 | `直接观测` |

来源：`campaign/REPORT.md` §7quater(L360-370)、§11 Stage 2 表(L479-487)。快照：百炼 `20260726T144558Z`/`20260726T144849Z`、Groq `20260726T151551Z`/`152303Z`/`152907Z`。并发产物隔离（百炼）3/3 无串扰。全部 10/10 平台收口、`post_leak=0`。

### 3.2 工具接口失败指纹（每模型独立、互不相同 → 属模型/供应商契约层差异，非平台统一 bug）

| 失败指纹 | 出现模型 | 现象 | 分类 | 等级 | 来源 |
| --- | --- | --- | --- | --- | --- |
| `apply_patch` heredoc 破坏 JSON 工具参数 | `gpt-oss-20b` | `400 tool_use_failed`，`failed_generation` 内含 `apply_patch <<'PATCH'…` 多行文本，Groq 严格 JSON 校验拒绝；pytest 8/8 稳定复现 | 模型能力/供应商契约（**非平台缺陷**，平台归类不可重试 `llm_error` 干净收口） | `直接观测` | §5.1(L143-160)、§3(L98) |
| `output_parse_failed` / 幻觉工具 `commentary` / 畸形工具名 `name=finish` | `gpt-oss-120b` | 三种不同格式错误 | 模型能力 | `直接观测` | §5bis(L247-251)、§7bis(L226) |
| `<function=bash{…}</function>` 文本格式 | `llama-3.3-70b` | 模型把工具调用写成文本而非结构化 tool_calls，被 Groq 拒；hello 3/5 首轮即 iters=0；L4 cancel 2/2 执行前即 llm_error | 模型/供应商契约 | `直接观测` | §5bis(L252-256)、§7bis(L227) |
| `429 rate_limit_exceeded`（TPM=8000） | Groq 免费层通用 | `Limit 8000, Used 6946…`；多轮/并发累计 token 触发 | **供应商负载边界**（非模型能力）；gpt-oss-20b 首轮 0/10 中 7/10 是 429，加节流后升 6/10 | `直接观测` | §5.2(L162-171)、§7quater(L373-375) |
| `sandbox_error: 404 No such container` | `qwen3.7-flash`（百炼） | exec 通道容器已消失；仅在本机 17 外部容器+8.3GB 内存压力下出现，压力缓解后 6/6 干净重跑 | 测试基础设施实例标签互扰（外部 Docker 负载为放大因素），非 Agent/LLM 失败 | `直接观测` | §5ter(L263-282) |

### 3.3 端点协议与错误分类结论

| 主张 | 等级 | 来源 |
| --- | --- | --- |
| Groq OpenAI 兼容端点 `tool_choice=auto`/`n=1`/strict/parallel_tool_calls 均被接受（L1 探针两组合 `accepted=true`） | `直接观测` | §7(L200-201)、§3(L96) |
| 真实 200 响应稳定返回 `prompt_tokens`/`completion_tokens`，Token 预算语义可兑现 | `直接观测` | §7(L202-203) |
| 错误分类符合 design D5：`401`→不可重试；`429`→可重试；`400 tool_use_failed`→不可重试 | `直接观测` | §7(L204-206) |
| "更强/更大" ≠ "更可用"：Groq 内 120b(33%)、llama-70b(31%) 在最简单 hello 任务上均低于 20b，根因是工具调用序列化格式兼容性而非推理能力 | `直接观测` | §7bis(L219-220,L233-236) |
| `campaign/_env.py` 支持 groq/openrouter/bailian 三 provider，无需改码即可切换模型重跑分层矩阵 | `直接观测` | §7bis 模型切换机制(L284-294) |

### 3.4 Responses transport 官方兼容矩阵（2026-07-30）

本节只记录供应商公开协议事实；“因此 Xirang 采用何种状态与 fallback 策略”是我方工程裁定，已进入 `docs/spec-phase2.md` §6 与 `docs/design-phase2.md` P-LLM-TRANSPORT。官方文档证明端点和字段存在，不替代 Xirang 真实工具循环准入测试。

| Provider | 官方协议事实 | 等级与来源 | 对 Xirang 的约束 |
| --- | --- | --- | --- |
| OpenAI | 官方将 Responses 描述为 Chat Completions 的演进，并推荐新项目使用；输入/输出是 typed Items，`function_call` 与 `function_call_output` 通过 `call_id` 关联；可用 `store: false`，也可用 `previous_response_id` 链接响应，但后者不继承上一轮顶层 `instructions`；Responses streaming 使用 typed SSE | `官方声明`：[Migrate to the Responses API](https://developers.openai.com/api/docs/guides/migrate-to-responses)、[Create a response](https://developers.openai.com/api/reference/resources/responses/methods/create) | Chat 与 Responses 不能共用原始序列化器；首版采用 `store:false + manual_items`，每轮显式重发稳定 instructions，不依赖服务端状态 |
| Groq | 提供 `POST https://api.groq.com/openai/v1/responses`，当前标 beta，支持 function calling；官方列出不支持 `previous_response_id`、`store`、`truncation`、`include`、`safety_identifier`、`prompt_cache_key` 和 reusable prompt | `官方声明`：[Groq Responses API](https://console.groq.com/docs/responses-api) | Responses 请求必须省略不支持字段并完整重放 typed Items；不能用 OpenAI 的状态链或 encrypted reasoning include 作为通用基线 |
| 阿里云百炼 | 提供 `/compatible-mode/v1/responses`，文档展示 function calling、streaming、`previous_response_id` 与 `store`；支持模型表包含 `qwen3.7-flash`。官方同时说明只处理文档列出的参数，未列出的 OpenAI 参数可能被忽略，且 `background` 等能力不支持 | `官方声明`：[OpenAI 兼容 Responses API](https://help.aliyun.com/zh/model-studio/openai-compatible-responses/)、[通过 OpenAI Responses 调用千问](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-responses) | 只发送百炼文档明确支持的参数子集；即使支持服务端状态，M7R 仍使用无状态手工重放，区域/模型组合须独立 E2E |
| OpenRouter | 提供 `https://openrouter.ai/api/v1/responses`，支持 typed Items、reasoning、tool calling 与 streaming；官方明确该端点**仅无状态**，请求设置 `store:true` 或非空 `previous_response_id` 会返回 400；工具结果通过 `function_call_output.call_id` 配对 | `官方声明`：[Responses overview](https://openrouter.ai/docs/api_reference/responses/overview)、[Tool calling](https://openrouter.ai/docs/api_reference/responses/tool-calling)、[Error handling](https://openrouter.ai/docs/api_reference/responses/error-handling) | 必须完整重放上下文并省略状态字段；400 不能被解释成“自动改发 Chat”的信号 |
| 未验证 `openai-compat` | “兼容 OpenAI”不能证明实现了 `/responses`、typed Items 或同一字段子集 | `我方保守裁定`（由上述供应商差异归纳） | 默认只允许 `chat_completions`；Responses 只能通过显式 Provider Profile、管理员准入和真实端点 gate 放行 |

**共同结论（项目决策）**：基础 Responses transport 已具备明确行业与官方协议依据，但各站点状态能力不一致。Phase 2 M7R 因此选择 `Provider Profile 显式声明 + Run 前冻结 transport + manual typed Items replay + 禁止同 Run fallback`，而不是引入 LiteLLM、动态探测或自动路由。真实准入结果必须按 provider/model/transport/transport schema 分开记录，Chat 证据不得自动继承给 Responses。

---

## 第 4 节 · 研究 / 论文支撑的约束（来源：`调研报告/前沿技术深度调研-落实.md`）

**分级原则：** 论文本身的实验/方法结论按 `官方声明`（arXiv 官方元数据已于 2026-07-25 逐项核对）；论文→息壤 D-ID/R-ID 的映射属工程推论（原文 E4），按 `单源推测`（不能写成论文已证事实）。

| 证据 ID | 论文（arXiv） | 论文结论（`官方声明`） | 息壤落点映射（`单源推测`/推论） | 来源行 |
| --- | --- | --- | --- | --- |
| E-HARNESS-001 | SWE-agent 2405.15793 | ACI 设计影响 SWE Agent 表现 | 工具 schema/观察编码/编辑接口须版本化并测试 → MVP D6/D15 | L46 |
| E-HARNESS-002 | ReAct 2210.03629 | 推理-行动-观察交错执行 | 每个有效行动绑定真实观察；finish 为显式协议事件 → MVP D6/D16 | L47 |
| E-HARNESS-003 | Self-Correction 2310.01798 | 无新增外部信息时自我纠错不稳定 | 重试需新环境证据；无进展应熔断 → MVP D12/D15 | L48 |
| E-HARNESS-004 | Agentless 2407.01489 | 阶段化简单流程可作复杂 Agent 有效基线 | 不因"更自主"引入 planner/critic/多 Agent → **Roadmap R2** | L49 |
| E-SCHED-001 | Autellix 2502.13965 | Agent 是含多轮 LLM/工具/等待的有状态程序 | 记录任务级排队/LLM/工具/沙箱/总耗时 → MVP D12/D15 | L50 |
| E-SEC-001 | AgentDojo 2406.13352 | 任务效用与注入防御需联合评测 | 恶意仓库任务同测成功率/越权率/误拒率 → MVP D15/M5 | L51 |
| E-SEC-002 | InjecAgent 2403.02691 | 工具 Agent 受外部内容间接注入影响 | 仓库/注释/工具输出均不可信；模型提议≠授权 → MVP D8/D15 | L52 |
| E-SEC-003 | IsolateGPT 2403.04960 | 工具执行需隔离与策略中介 | API/runtime/sandbox 分层；执行器独立校验 → MVP D14/D15 | L53 |
| E-SEC-004 | CaMeL 2503.18813 | 控制逻辑/不可信数据/能力授权应分离 | 网络/凭据/外部副作用需 capability 模型 → **Roadmap R4/R5** | L54 |
| E-CONTEXT-001 | Lost in the Middle 2307.03172 | 长上下文信息利用不均匀 | 完整事件日志与模型工作上下文分离；关键状态置顶 → MVP D11/D15 | L55 |
| E-CONTEXT-002 | MemGPT 2310.08560 | 有限上下文可视为分层状态管理 | 借鉴状态/工作视图分离，不引入 MVP 持久记忆 → **Roadmap R6** | L56 |
| E-CONTEXT-003 | LongMemEval 2410.10813 | 长期记忆需多能力评测 | 未来记忆需测隔离/删除/来源追踪 → **Roadmap R6** | L57 |
| E-PLATFORM-001 | OpenHands 2407.16741 | controller/事件流/runtime/sandbox 分层形态 | 支撑 D1/D10/D14 边界方向 → MVP D1/D14/D15 | L58 |
| E-PLATFORM-002 | AIOS 2403.16971 | Agent 平台需资源/上下文/工具/访问控制抽象 | 保持单 Agent；完整 Agent OS 延后 → **Roadmap R2/R8** | L59 |
| E-PLATFORM-003 | ToolSandbox 2408.04682 / τ-bench 2406.12045 | 工具能力应在有状态完整轨迹上评估 | Mock 单测外须有真实进程/故障/竞态/轨迹测试 → MVP D15/M1/M4/M5 | L60 |
| E-PLATFORM-004 | SWE-bench 2310.06770 | 软件基准衡量任务能力，不覆盖平台安全/状态正确性 | 作补充 fixture/回归集，非唯一验收 → P1 M5/roadmap | L61 |

**注：** 该文件第 8 节明确"论文支持有限结论，不替代息壤自己的 Docker/状态机/故障注入/端到端测试；没有把论文成功率直接转译为验收阈值"（L125-127）——因此上表映射一律为推论，不得升格为 `直接观测`。

---

## 第 5 节 · OpenHands Agent Canvas UI 源码证据

### 5.1 固定源码快照

本轮对 UI 二开候选做了源码级核实，避免只依据产品截图或项目 README 做选型：

| 主张 | 等级 | 固定证据 | 对 Xirang 的含义 |
| --- | --- | --- | --- |
| 审计 checkout 的 remote 为 `OpenHands/OpenHands.git`，固定提交为 [`d743ebbc459b6d884377836cad51527fa731e763`](https://github.com/OpenHands/OpenHands/commit/d743ebbc459b6d884377836cad51527fa731e763)，提交时间 `2026-07-27T09:43:58-04:00` | `上游源码核实` | 本地只读 checkout 的 `git remote -v`、`git rev-parse HEAD`、`git show -s` | 后续 PoC 必须记录上游提交，不跟随浮动 `main` |
| 包元数据为 `@openhands/agent-canvas@1.6.1`、MIT，并导出 `browser`、`conversation`、`files`、`settings`、`sidebar`、`terminal` 等组件入口 | `上游源码核实` | `package.json:2-5,194-230` | 适合按 UI island 提取；复制或修改代码须保留 MIT 版权与来源清单 |
| UI 技术栈含 React 19、React Router 7、Zustand、TanStack Query、Monaco、xterm.js、Lucide、Vitest、Playwright | `上游源码核实` | 固定提交 `package.json` dependencies/devDependencies | 可作为兼容 PoC 栈输入，不代表 Xirang 必须继承全部依赖 |
| Browser 读取 `url` / `screenshotSrc` 并渲染 `BrowserSnapshot` | `上游源码核实` | `src/components/features/browser/browser.tsx:1-19` | 只能复用 Browser 截图外壳，不能宣称已有可交互 Desktop |
| Terminal 明确设置 `disableStdin: true` | `上游源码核实` | `src/hooks/use-terminal.ts:107` | 当前是只读轨迹视图；交互 PTY 必须另立 Xirang 后端契约 |
| Conversation 使用 WebSocket context，包依赖 `socket.io-client`，并与 OpenHands service/store 交织 | `上游源码核实` | `src/contexts/conversation-websocket-context.tsx:14,75-114`；`package.json:64` | 不复用 transport 与业务 store；Xirang 自研 REST/SSE Adapter 和 Normalized Store |

### 5.2 官方仓库状态与迁移信息

| 主张 | 等级 | 来源 | 审计结论 |
| --- | --- | --- | --- |
| 独立 `OpenHands/agent-canvas` 仓库当前公开标记为 Beta，并于 2026-07-24 发布 `v1.6.1` | `官方声明` | [仓库](https://github.com/OpenHands/agent-canvas)与 [v1.6.1 Release](https://github.com/OpenHands/agent-canvas/releases/tag/v1.6.1) | 不能把“已归档”写成无条件事实；升级时须实时核验仓库状态 |
| OpenHands 官方迁移议题说明 Agent Canvas 正并入 `OpenHands/OpenHands`，目标是让主仓成为旗舰入口 | `官方声明` | [`OpenHands/OpenHands#15405`](https://github.com/OpenHands/OpenHands/issues/15405) | 本轮持续跟踪固定主仓提交；独立仓库保留为发布、文档和历史证据 |
| 官方 README 将 Agent Canvas 定位为可连接 OpenHands Cloud、本地 OpenHands、任意 ACP Agent 或自定义 Agent Server 的通用 UI | `官方声明` | [`OpenHands/agent-canvas` README](https://github.com/OpenHands/agent-canvas#readme) | 证明其 UI 具有可适配意图，但 Xirang 仍必须用 UI-0 PoC 证明真实解耦成本 |

### 5.3 对早期调研结论的范围订正

`调研报告/用户入口竞品调研与方案建议-2026-07.md` 早期排除了 OpenHands，针对的是**完整 Agent 平台部署**：其 Runtime、Agent Server、任务模型、鉴权和升级链会与 Xirang 重叠。该结论仍成立，但不能外推为“OpenHands 的任何 UI 代码都不可复用”。

据固定源码，Phase 2 的工程裁定是：

1. 采用 Agent Canvas 的布局、Timeline 表现层、Files、Diff、只读 Terminal、Browser screenshot 外壳和测试基础作为**提取式 UI 上游**。
2. 自研 Xirang REST/SSE Adapter、Normalized Store、事件对账、三层完成状态和 Desktop 控制。
3. 不采用 OpenHands Runtime、Agent Server、Socket.IO transport、TaskStore、鉴权以及 OpenHands Git/MCP/Automation 领域模型；Xirang M9 Git source 是独立的平台契约。
4. 该裁定仍受 `docs/ui-design-phase2.md` 的 UI-0 gate 约束；若解除耦合成本高于重写，则保留交互参考并自研对应组件。

### 5.4 旧 `ghcr.io/opendevin/sandbox` 制品核实（已拒绝）

用户指定 `ghcr.io/opendevin/sandbox` 作为 Desktop 镜像候选后，本轮直接查询 GHCR Registry API 与 OCI manifest/config/history。结论与早期摘要中的“当前 OpenHands 轻量非 root Python 3.11 + Node 22 镜像”不一致，必须单独记录：

| 主张 | 等级 | 固定证据 | 对 Xirang 的含义 |
| --- | --- | --- | --- |
| `main` 在 2026-07-27 解析为 manifest-list digest `sha256:da9321f4a9ded38a30dc1ab16310fe72edd0c1a493c5cfd2ec5cd1b9e47af01c`，含 `linux/amd64` 与 `linux/arm64` | `上游制品核实` | GHCR Registry `HEAD /v2/opendevin/sandbox/manifests/main`；`docker buildx imagetools inspect` | 记录该 digest 只为保证历史结论可复核；它不再进入 PoC 或部署 |
| amd64 子 manifest 为 `sha256:2010cbfee2736c7ce86bbea7fb7c2917b6ea017e67981de49efaca122fe0a7ee`；OCI config 创建于 `2024-08-07T17:02:44Z`，标签为 Ubuntu 22.04，`Config.User` 为空，默认命令为 `/bin/bash` | `上游制品核实` | GHCR OCI config `sha256:56b44767e36c8ada98f1edd8d7fdbaba16e61b8785e0b2e164128e56505e3b69` | 空 `Config.User` 证明早期“默认非 root”主张错误，并构成拒绝该候选的证据之一 |
| OCI history 安装 Ubuntu `python3`、Miniforge、JupyterLab、Notebook、BrowserGym、Docker SDK 等；未见 Node.js 22 安装记录 | `上游制品核实` | 同一 OCI config 的 history | “基于 `nikolaik/python-nodejs:python3.11-nodejs22`”与“预装 Node.js 22”不适用于该 digest；所需版本必须在派生镜像中显式声明并验证 |
| amd64 manifest 的压缩层合计约 `1.09 GiB`，尚未包含 Xirang 的 Desktop/Chrome 派生层 | `上游制品核实` | 子 manifest 各 layer size 求和 | 该制品不是“最小 Linux + Chrome”意义上的轻量基座；必须把镜像体积、冷拉取、冷/热启动与内存成本列为 Desktop-0 准入指标 |
| GitHub Packages 页面显示该 OpenDevin 命名空间制品最后发布于 2024-08-07，累计下载量约 33 万 | `官方声明` | [OpenDevin sandbox package](https://github.com/orgs/OpenDevin/packages/container/package/sandbox) | 下载量不等于当前维护性或安全性；不得把它表述为当前 OpenHands Runtime 的默认镜像 |

**工程裁定（2026-07-28 订正）**：该旧制品已从 Desktop-0 候选中移除，只保留为历史对照。原因不是单纯“版本号旧”，而是其最后发布、默认身份、依赖构成和缺失 Desktop 组件均不符合当前目标；继续派生没有成本优势。早期“快照式启动提升 3.6 倍”的说法未在该制品中得到一手证据，不能作为 Xirang 预期收益。

### 5.5 当前 OpenHands Agent Server / Desktop 源码核实

OpenHands 当前运行时已经从旧 `opendevin/sandbox` 制品演进到独立 [`OpenHands/software-agent-sdk`](https://github.com/OpenHands/software-agent-sdk)。本轮固定审计提交为 [`421601e47322df382233b5775a49ad13b6b8fa16`](https://github.com/OpenHands/software-agent-sdk/commit/421601e47322df382233b5775a49ad13b6b8fa16)（2026-07-27）。

| 主张 | 等级 | 固定证据 | 对 Xirang 的含义 |
| --- | --- | --- | --- |
| Agent Server Dockerfile 提供 `binary`/`source`、`minimal`/完整 Desktop 等多 target，默认基座为 Python 3.13 + Node.js 22 | `上游源码核实` | [固定 Dockerfile](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-agent-server/openhands/agent_server/docker/Dockerfile) | 多 target 与预烘焙思路可借鉴，但镜像职责仍是完整 Agent Runtime |
| 镜像创建 UID/GID 10001 的 `openhands` 用户，同时安装 `sudo` 并授予 `NOPASSWD:ALL` | `上游源码核实` | 同一 Dockerfile 的 user/sudo 构建段 | “最终 USER 非 root”不等于最小权限；不能直接继承为 Xirang 安全边界 |
| 完整 target 加入 OpenVSCode、Docker Engine/containerd、Compose、GitHub CLI、TigerVNC、XFCE、noVNC 与 Chromium，并设置含 `--no-sandbox` 的 `CHROMIUM_FLAGS` | `上游源码核实` | 同一 Dockerfile 的完整 Desktop target | 远超“基础 Linux + Chrome”，同时引入 DinD、IDE 和运行时耦合；直接复用成本与攻击面过大 |
| Desktop service 以 TigerVNC `-SecurityTypes None` 启动本地 VNC，由 noVNC 监听 `0.0.0.0`；Docker workspace 可把 VNC/Agent Server/VSCode 端口发布到宿主 | `上游源码核实` | [desktop_service.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-agent-server/openhands/agent_server/desktop_service.py)、[workspace.py](https://github.com/OpenHands/software-agent-sdk/blob/421601e47322df382233b5775a49ad13b6b8fa16/openhands-workspace/openhands/workspace/docker/workspace.py) | 该显示服务自身不是 Xirang 的认证边界；不得直接发布端口，生命周期也须接入 Xirang 资源账本 |
| Docker workspace 使用 `--rm`/stop 管生命周期，但没有 Xirang 当前强制的只读根、`cap_drop=ALL`、`no-new-privileges`、默认断网及资源限额组合 | `上游源码核实` | 同一 `workspace.py` | OpenHands 的威胁模型和运行边界不能无条件替换 Xirang `SandboxBackend` |
| Browser tool 支持允许域、动作超时、storage state 和 rrweb 记录；非 root 时配置 Chromium sandbox，VNC 开启时切为可见浏览器 | `上游源码核实` | [browser_use](https://github.com/OpenHands/software-agent-sdk/tree/421601e47322df382233b5775a49ad13b6b8fa16/openhands-tools/openhands/tools/browser_use) | 可提取浏览器工具反馈、录制与共享可见会话的测试方法，不采用整个 Agent Server 镜像 |

**工程裁定**：当前 OpenHands 是重要的实现参考，但 `ghcr.io/openhands/agent-server` 不进入 Xirang Desktop 镜像候选。可复用范围限于 Dockerfile 多 target 思路、Browser tool/录制模式、Desktop readiness 与故障测试；Runtime、ACP、DinD、OpenVSCode、sudo、端口暴露和生命周期模型均不继承。

### 5.6 LinuxServer Webtop `ubuntu-xfce` 制品核实

本轮按用户要求复核 LinuxServer 官方 [`docker-webtop`](https://github.com/linuxserver/docker-webtop) 与 OCI 制品。官方 README 审计快照固定在 [`3303cbfde7cc2d85cff9695c87455ff448417fd6`](https://github.com/linuxserver/docker-webtop/commit/3303cbfde7cc2d85cff9695c87455ff448417fd6)；镜像证据独立固定到下表 digest，不以仓库 `master` 代替制品证据。

| 主张 | 等级 | 固定证据 | 对 Xirang 的含义 |
| --- | --- | --- | --- |
| 初次查询时 `ubuntu-xfce` 解析为 index `sha256:95a9c44...`、amd64 `sha256:4a1afe9e...`、arm64 `sha256:58cee2d9...`，revision 为 `a2f7716de9d51add315a5657b12fec89aa7651d5` | `上游制品核实` | 首次 `docker buildx imagetools inspect` 与 OCI config `sha256:d24315bc...` | 作为同日历史对照保留，证明浮动 tag 不能承担可复现性 |
| 继续核验时同一 tag 已更新为 index `sha256:6a62904004f685b3a3eaeecfe022939c9349628c728f698f792ed4670009f8c6`、amd64 `sha256:70b923d988f0f5a2e55a29706222ae5dcf6c9d9d78b2cc37d277d8612397d008`、arm64 `sha256:7a0d95933fd6affa4fad6a423171469255a56247eb24e0a443b59583fca21a4a` | `上游制品核实` | 第二次 `docker buildx imagetools inspect` | 下一轮 Desktop-0 固定新 index/platform digest；arm64 只核实 manifest，未运行 |
| 新 amd64 config 创建于 2026-07-28，revision `071a4128260bcbf588d1b55d7a19003047aba09a`，18 层合计 1,192,706,927 bytes（约 1.111 GiB）；OCI env 未设置 `PIXELFLUX_WAYLAND` | `上游制品核实` | `imagetools --format '{{json .Image}}'` 与 platform manifest | `ubuntu-xfce` 当前具体制品不是默认 Wayland；显示栈必须显式配置并检查实际进程 |
| OCI config 未声明 `User`，入口为 `/init`，声明 `/config` volume，公开 3000/3001，默认 `START_DOCKER=true` | `上游制品核实` | 同一 OCI config | 与 Xirang 当前全程 UID 10001、只读根和默认断网不能直接兼容；必须单独验证 root bootstrap 与可写目录 |
| 新旧构建历史均安装 Docker Engine/containerd/Compose、terminal 与 sudo，并将 `abc` 加入 sudo/docker 组 | `上游制品核实` | 两个 OCI history | 它不是最小生产镜像；关闭 DinD 不会消除镜像中的组件和攻击面 |
| 官方文档明确默认无认证、GUI terminal 可免密 sudo，并提供 `HARDEN_DESKTOP`、`DISABLE_SUDO`、`DISABLE_TERMINALS`、sharing/clipboard/file-transfer 等开关 | `官方声明` | [Webtop Security](https://docs.linuxserver.io/images/docker-webtop/#security) | 硬化开关使功能 PoC 可控，但属于应用层配置，不能替代容器隔离和 Xirang 鉴权 |
| 官方 Volume Mappings 把 `/config` 定义为 `abc` 用户的 home directory，PUID/PGID 用于协调挂载卷权限；官方 Compose/CLI 示例使用 1 GiB `/dev/shm` | `官方声明` | [Volume Mappings](https://docs.linuxserver.io/images/docker-webtop/#volume-mappings-v)、[User / Group Identifiers](https://docs.linuxserver.io/images/docker-webtop/#user-group-identifiers)、官方 README `3303cbf` L460-509/L528-544 | `/config` 是 profile/cookie/下载/用户文件的完整状态面；Xirang 必须显式使用 task-scoped managed volume，不能依赖匿名卷或任意宿主 bind mount；shm 须做容量矩阵 |
| 官方通用文档声明 `SELKIES_FILE_TRANSFERS=""` 或 `none` 可禁用传输，并称 Wayland 已成为默认 | `官方声明` | [Selkies settings](https://docs.linuxserver.io/images/docker-webtop/#options-in-all-selkies-based-gui-containers)、[Hardware Acceleration & Wayland](https://docs.linuxserver.io/images/docker-webtop/#hardware-acceleration-wayland)；README `3303cbf` L116-131/L417 | 新 digest 实测仍拒绝 `none`；具体 `ubuntu-xfce` OCI config/源码也未默认 Wayland。通用文档不能覆盖 tag 级制品证据 |
| 当前 `ubuntu-xfce@071a412` 引用 `baseimage-selkies:ubunturesolute@6d044063`；hardening 写空传输值、隐藏 Files，并无条件删除 nginx `/files` 路由；`/config/ssl` 生成 10 年自签名私钥 | `上游源码核实` | 两个官方仓库固定 checkout：Webtop `071a412`、Selkies base `6d044063` | 需要同时测试配置解析与真实路由；`/config` 是敏感 profile，禁止整体导出，必须任务级销毁 |
| 官方文档把 `seccomp=unconfined` 仅列为旧内核兼容手段，并警告其削弱关键隔离层 | `官方声明` | 同一官方文档 Security 章节 | Xirang 禁止以兼容为由采用该配置；失败应停止候选而不是降级安全 |

**工程裁定**：Webtop `ubuntu-xfce` 曾作为 Desktop-0 功能 PoC 对照，静态制品核实即已判定不进入生产基础镜像。静态制品核实之后的真实 Docker 结果见 §5.7；该结果已把浏览器生产主线收敛到 `interactive-browser`（Chrome + CDP，无桌面），`interactive-desktop`（KasmVNC + openbox）为兼容 profile。功能通过不能抵消安全 gate 失败。

### 5.7 Desktop-0 Webtop 真实 Docker 准入实验

完整命令边界、错误文本、资源环境与 gate 判定见 [`desktop0-webtop-experiment-2026-07-28.md`](./desktop0-webtop-experiment-2026-07-28.md)。下表只保留影响设计裁定的摘要：

| 结果 | 等级 | 证据 | 工程含义 |
| --- | --- | --- | --- |
| 初始 amd64 digest 冷拉取 589.8s；同日更新 digest 在只有 2 层命中缓存时仍拉取 617.4s | `直接观测` | 两次 `docker pull` 完整终态和计时 | Desktop 节点必须预拉取；tag 解析/镜像拉取不得进入任务启动路径 |
| 上游可写根 + internal network 下约 4.30s ready，容器内 HTTPS 200；公网 DNS/访问失败 | `直接观测` | `StartedAt`/Selkies readiness 日志、容器内 curl | Webtop 可作为功能/显示基线，默认无出口可以通过独立 internal network 验证 |
| 新 digest 中显式 `none` 和 HARDEN 自动 0-byte 值都被 Selkies 回退为 `['upload','download']`；同时 nginx `/files` 路由不存在且 HTTPS 请求为 404 | `直接观测` | 两个容器的环境文件、Selkies settings/警告、nginx config 与 curl | 下载 HTTP 路由关闭，但 Selkies 后端传输能力未关闭；安全 gate 失败，且证实不能只看 UI 或单层配置 |
| Chromium wrapper 实际追加 `--no-sandbox`；绕过 wrapper 启动报 `No usable sandbox`，`chromium-sandbox` 未安装 | `直接观测` | 镜像内 wrapper、`docker top` 参数、Chromium stderr、dpkg 状态 | 原样浏览器违反 Xirang sandbox 不变量；出现 `--no-sandbox` 必须硬失败 |
| UID 10001 严格轨退出 100；只读根轨退出 126；即使 `/run:exec,suid` 可启动 s6，nginx/Selkies 仍因写 `/etc`/`/usr/share` 失败且 PUID/PGID 被忽略 | `直接观测` | 三组递进容器终态与日志 | Webtop 不能直接使用当前 `_container_options()`；生产主线不应靠放宽 UID/只读根/capability 迁就上游 |
| 旧 digest X11 中限制分辨率使空闲内存 875.1 → 228.5 MiB；Chromium 空白页 637.7 MiB/229 PIDs。新 digest/1 GiB shm 无 Chrome时，X11 稳定快照 541.7 MiB/125 PIDs，显式 Wayland 197.5 MiB/99 PIDs | `直接观测` | 实际 Xvfb/Labwc/Xwayland 进程与 `docker stats` | digest/显示栈差异足以使旧资源值失效；Wayland 值有前景但必须用真实页面和重复样本验证 |
| 显式 task-scoped `/config` volume owner 为 10001:10001；同任务重启 marker/SSL key 保留，第二任务独立卷不可见 marker | `直接观测` | 两个命名卷、三个容器生命周期中的 inspect/stat | managed volume 可实现恢复与隔离；`/config/ssl/cert.key` 证明该卷不得整体导出或跨任务复用 |
| 补测删除 2 容器、2 卷、1 internal network 用时 1.87s，label 下 0 残留 | `直接观测` | 精确资源名删除和三类 label 查询 | 实验清理通过；平台仍需实现 volume ledger 和所有终态清理 |
| 256/512/1024 MiB shm × 1/1.5/2 GiB memory × 真实页面/多标签/崩溃恢复 | `尚未验证` | `docs/desktop0-webtop-experiment-2026-07-28.md` §3.7 | 官方 1 GiB 示例和本轮空闲值都不足以冻结生产默认 |
| **`interactive-browser` Browser-0 功能 PoC**：PID 1=tini(uid 10001)、0 root 进程、CDP `/json/version` HTTP 200、全进程 0 个 standalone `--no-sandbox`、renderer 在独立 user+pid namespace、真实 PNG 截图、177 MiB/25 PIDs | `直接观测`（功能）+ `尚未验证`（生产 seccomp） | `sandbox/browser/` 骨架与运行记录；其 seccomp 文件明确为 `defaultAction: SCMP_ACT_ALLOW` | 证明 Chrome 自身 sandbox 与 CDP screenshot 路径可行；不能证明容器 seccomp 最小权限，也不能把 screenshot 外推为持续 screencast/Broker 已实现 |
| **自建 `interactive-desktop` 8/8 与 51/206 MiB 数字** | `尚未验证` | 原引用 `docs/desktop0-webtop-experiment-2026-07-28.md` §6 实际只记录 Webtop 新 digest；仓库无 KasmVNC 自建镜像、命令、日志或结果 | KasmVNC+openbox 保留为候选方向；Desktop-0 必须重新构建并归档证据，旧数字不得作基线 |
| **Chrome production seccomp**：从 Docker 默认拒绝式 profile 精确增加 Chrome 必要规则 | `尚未验证` | 当前 `sandbox/browser/xirang-chrome-seccomp.json` 默认允许全部 syscall，四个 syscall 列表在该默认动作下不构成白名单 | 这是 Browser/Desktop 共同的安全 gate；需正向启动和危险 namespace/非预期 syscall 负向测试后才能冻结 |

**工程裁定（2026-07-29 最终审计）**：Webtop 保留为已证实不兼容生产边界的功能/性能对照。浏览器产品方向仍是 `interactive-browser`（Chrome + CDP，无桌面），但现有证据只放行功能 PoC，不放行 production seccomp、Broker 或平台集成。`interactive-desktop` 继续以 KasmVNC + openbox 为候选兼容 profile，Desktop-0 回到待复现。镜像方向可以裁定，安全 gate 不能靠未归档数字晋级。

---

## 第 6 节 · Devin 竞品主张（逐条标注等级）

**去重前提再次声明：** `Devin 深度产品结构分析报告.md` 曾有一份逐字节相同的副本（md5 `7457494e…`），该副本已于 2026-07-28 删除；正本下称"结构报告(7457)"，**按单一来源计**。其余可用的独立来源为：`…报告-gpt.md`(md5 `6a48…`)、`Devin AI 深度研究.md`(md5 `b2bf…`)、`Devin技术深度研究.md`(md5 `3517…`)、`深度研究报告-tavily.md`(md5 `3017…`)、`UI 截图.md`(md5 `98df…`，截图源)。

**UI 分级原则（用户强制）：** 有截图/HAR 页码佐证（结构报告(7457)中 `[cite: 1 (Page N)]` 指向 `UI 截图.pdf`）的界面元素 = `直接观测`（对 Devin Web UI 的观测）；单份报告的 UI/架构推测 = `单源推测`。

| Devin 主张 | 等级 | 来源位置 | 备注 |
| --- | --- | --- | --- |
| 右侧 Workspace Tab Picker（Search/Desktop/Editor/Changes/Shell/Debug/Tasks/PRs 垂直图标切换） | `直接观测` | 结构报告(7457) §2.1(L15-23) 多处 `[cite: 1 (Page 10)]`；`UI 截图.md` | 有截图页码佐证的 UI 元素 |
| 底部 Timelapse Bar / 快照拖动回滚、`/revert <step>` | `直接观测`(UI) + `单源推测`(容器快照机制) | 结构报告(7457) §2.1(L24)、§3.2(L75) | UI 存在有截图支撑；"回退到 Docker 容器快照"的底层机制无佐证，属推测 |
| New session 配置区（Repositories/Codebase/Skills/Playbooks/Secrets）、Virtual environment 下拉(Ubuntu/Windows)、MCP connectors | `直接观测` | 结构报告(7457) §2.2(L34-44)，`[cite: 1 (Page 2,3)]`；`UI 截图.md` | 截图页码佐证 |
| Automations & Triage 低代码控制台（Triggers: Slack/GitHub Webhook/Linear/Schedule；模版 Fix CI/Fix Sentry/Weekly Changelog/Security scan） | `直接观测`(UI 面板) | 结构报告(7457) §3.4(L85-95)，`[cite: 1 (Page 4,5)]` | 面板本身有截图；后台多 Agent"母子会话"行为描述为推断 |
| 三/多栏布局 + "Following/自动切换工作区" + 可编辑规划 + 非流式对话 + 自动 PR 交付 | `多源交叉验证` | 结构报告(7457) §2-3；`…报告-gpt.md` §2.1-3.3(L11-51) | 两份**独立**报告一致描述同一交互范式 |
| Devin Fusion：Frontier + Sidekick 双轨，降本 35%(–41%)，81% 代码改动由 sidekick 完成，剥夺主代理写权限 | `官方声明`（Cognition blog，单一原始来源） | `Devin技术深度研究.md` L17-25、L89(cognition.com/blog/devin-fusion) | 多份二手报告转述但**同源**，不构成独立交叉验证 |
| Agentic MapReduce 五阶段（Plan/Shard/Map/Reduce/Verify）；50 漏洞基准 72% 召回、单次成本 $90.23 | `官方声明`（Cognition blog） | `Devin技术深度研究.md` L29-38、L88(devin.ai/blog) | 同上，单一官方原始来源 |
| Devin 初始 SWE-bench 无干预解决率 13.86% | `官方声明`（Cognition 2024-03） | `Devin AI 深度研究.md` L47；`Devin技术深度研究.md` L5 | 两报告均引 Cognition 官方，原始来源同一 |
| Devin 2.0 = Agent-Native IDE + Interactive Planning（放弃盲目全自治） | `多源交叉验证` | `Devin技术深度研究.md` L14-15；`Devin AI 深度研究.md`（Devin 3.0 交互规划）；Medium takafumi.endo | 官方方向+多份独立解读一致 |
| Brain(无状态云) + Devbox(隔离执行) 架构、单租户 VPC 部署 | `单源推测`（二手转述官方 docs） | `深度研究报告-tavily.md` §B-1(L32-34) | 仅 tavily 报告转述，未见一手 docs 全文 |
| SWE-bench Pro 脚手架差距：固定脚手架 GPT-5.4 59.1% vs 厂商聚合 Claude Opus 4.8 69.2%（差 10~20pp） | `单源推测` | `Devin AI 深度研究.md` L70(morphllm.com/swe-bench-pro) | 单一二手榜单来源 |
| Upwork 演示造假 5 大缺陷（预设任务/需求遗漏/自造 bug/陈旧写法/效率夸大） | `单源推测`（单一第三方批评：Internet of Bugs 视频） | `Devin AI 深度研究.md` L52-58 | 重要反面信号但单源，需批判性看待 |
| Cognition 估值 102 亿美元、内部工程师 1:5 管理 Devin、贡献 25%~50% PR、8 次 Pivot | `单源推测`（访谈转述） | `Devin技术深度研究.md` L7、L48 | 单一访谈来源（Lenny's Podcast 转述） |
| ACP(Agent Client Protocol) / Devin Desktop / "Spaces" 自动继承上下文 | `单源推测` | 结构报告(7457) §4.3(L128-129)、§5.2(L142) | 仅结构报告(7457) 一处描述，无独立佐证 |
| 开源生态对标项目（OpenHands 82k stars、SWE-agent mini 65% Verified、Devika、Agentless 等） | `多源交叉验证`（Devin 分析报告之间）/ 部分 `官方声明`（arXiv） | `Devin AI 深度研究.md` L50-53；`Devin技术深度研究.md` L24-27；与第 4 节 arXiv 交叉 | OpenHands/SWE-agent 与本仓 E-PLATFORM-001/E-HARNESS-001 论文一致 |

---

## 第 7 节 · 开放证据缺口（已断言但 `尚未验证`）

以下条目在报告/研究中被提及或隐含，但**没有一手证据支撑**，Phase 2 决策前应视为未闭合缺口。

| 缺口 | 等级 | 来源 / 说明 |
| --- | --- | --- |
| **prompt 因果未拆分**：百炼唯一实例标签修复与 system prompt 1.1 同时上线，改善只能归因"组合修复"，缺同模型同负载 A/B | `尚未验证` | `campaign/REPORT.md` §1(L40-44)、§7quater(L387-388)、§11(L492-493) |
| **Action/Observation 跨事件一一映射未证**：`agent.action` 事件当前不含 `tool_call_id`，只证明了 Observation ID 非空/唯一/数量匹配；如需宣称须先改事件契约(spec/design) | `尚未验证` | §4(L127-129)、§7quater(L391-394)、§11(L463-465) |
| **真实长上下文裁剪多轮表现未观测**：本轮未触发长上下文丢失场景（Lost-in-the-Middle 现象在息壤中未实测） | `尚未验证` | §10 未测更大边界(L449-450) |
| **真实 Token 预算触发未达**：本轮单任务未达 200k 软上限，预算熔断在真实大任务上未被真实触发 | `尚未验证` | §10(L450) |
| **>5 高并发真实负载未测**：真实模型仅验证到 n=3 并发；>5 需更高供应商配额补测 | `尚未验证` | §10(L439,L450) |
| **Xirang 集成式 UI / Browser/Desktop 平台能力未构建**：Agent Canvas 已完成源码选型；`interactive-browser` 只有功能 PoC，production seccomp 未过；`interactive-desktop` Desktop-0 缺可复现证据；Adapter、事件对账、CDP Broker、共享 Chrome、接管 epoch、受控出口和平台故障回收均未实现 | `尚未验证` | 第 5 节源码/运行证据；`docs/ui-design-phase2.md` Gate UI-0/Browser-0/1/Desktop-0/1 |
| **prompt 1.1 收益未单独证明**：加入 `bash`/`finish` 精确工具名与禁 `apply_patch` 引导，收益需按模型重跑验证 | `尚未验证` | §11(L466-468) |
| **usage 缺失路径回归**：本轮所有成功调用均带 usage，`gpt-oss-20b` 未观察到 usage 缺失；缺失路径(应报 `provider_protocol_error`)仍建议保留长期监控 | `尚未验证` | §6 Low/观察(L191) |
| "多 Agent 失控烧掉 47,000+ 美元" | `尚未验证`（已被审计判定无出处） | `调研报告/审计-交叉复核.md` §一(L73) |

---

## 附录 · 审计决策 / 交叉核实登记（来源：`调研报告/审计-交叉复核.md`）

供追溯，非规范性。

| 事项 | 等级 | 来源 |
| --- | --- | --- |
| 三份调研报告(chatgpt/deepseek/gemini)代码骨架均不可运行（旧版 `openai.ChatCompletion`、`exec_run` 无 timeout 参、不可 await 的 async generator） | `直接观测`（我们逐份核查代码） | §一 1-3(L20-62)、§五 R4(L124) |
| 三份报告**共同结论**（核心闭环、FastAPI+Docker SDK+官方 LLM SDK+单 bash 工具、上下文滑窗、MVP 不做回滚） | `多源交叉验证`（3 份独立报告） | §二(L81-89) |
| CVE-2026-5843 更正：真实存在但为 macOS Docker Desktop **Model Runner** 漏洞（4.56.0 起、4.71.0 前修复），**非通用容器逃逸**；由 NVD 复核 | `官方声明`（NVD）/ `多源交叉验证` | §一 1(L73)、§七(L153)、§九(L183) |
| "Docker 默认隔离不足"方向成立但不能由该 CVE 支撑；命令白名单方案与"自主任意 bash"产品语义冲突，采"沙箱即防线" | `多源交叉验证`（审计裁定 + 业界 E2B/OpenHands 共识） | §一 2(L74)、§三 C2(L95) |
| **历史 MVP 裁定**：当时尚未逐供应商核实 Responses 端点，因此 MVP 坚持 Chat Completions；“第三方兼容端点默认缺失”不能继续作为当前事实。2026-07-30 已由本文件 §3.4 的 OpenAI/Groq/百炼/OpenRouter 官方矩阵取代，基础 Responses transport 已晋级 Phase 2 M7R | `历史审计记录 + 当前官方复核` | §七(L154-156)；本文件 §3.4 |
| 无官方 kill exec API（moby/moby#9098）；命令超时采沙箱内 runner(独立进程组+TERM/KILL+输出限量) | `官方声明`（moby issue） | §七(L157)、§八(L166) |
| 四轮复核落地：succeeded≠客观正确、清理两阶段拆分、`preparing` 阶段+取消双检查、结果文件化因同 UID 伪造风险删除(改 exec 断开即销毁)、后台作业移入 roadmap R10、D16 冻结契约 | `直接观测`（我方决策记录） | §九(L174-183) |

---

*本文件仅为证据参考。任何据此的范围或契约变更，须遵循 `docs/spec-phase2.md` §0 的逐项晋级流程；在对应条款晋级 Active 前，当前实现仍受 `spec.md` 与 `docs/design.md` 约束。*
