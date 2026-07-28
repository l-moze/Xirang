# Xirang 技术设计（Phase 2 · 草案）

> **状态：Proposed / Draft（第 2 轮设计产出）。尚未进入实现，非 Active SSOT。**
>
> 本文件与 `docs/spec-phase2.md`、`docs/implementation-plan-v2.md` 当前均为提案。**当前唯一 Active 技术 SSOT 仍是 `docs/design.md`**；本文件在获批前不约束实现。文档状态机与逐项晋级、合并去重、终局收敛规则见 `docs/spec-phase2.md` §0（SSOT 生命周期）——本文件遵循同一规则，不与 `docs/design.md` 长期并列为两个权威来源。
>
> 本文件在 `docs/design.md`（MVP / v1 技术基线，D1–D16）之上定义 Phase 2 的技术设计草案。产品语义以 `docs/spec-phase2.md` 为准；两者冲突时先修订 `docs/spec-phase2.md`，再同步本文件。
>
> MVP 的 D16 冻结契约（终止原因、API 错误响应、事件 payload、消息构造、ZIP 规则、system prompt 版本）是 **MVP 并行实现基准**。Phase 2 **不原地改写**它；Phase 2 的新契约以本文件 “P-*” 编号定义，并显式声明与 MVP 契约的兼容/取代关系。凡取代 MVP 契约的条款（如把 `tool_call_id` 纳入 `agent.action`），须按 §0 晋级规则同步 `docs/design.md` 对应 D 条目，不长期并列。
>
> 引用记法：MVP 契约用 `Dxx`，Phase 2 契约用 `Pxx`。
>
> **重写说明（第 2 轮修订）**：本文件已按真实实验证据（`campaign/REPORT.md`）重构。此前把 Phase 2 写成“前端 + planning/steering 扩展”的版本被推翻——真正的 Phase 2 承接的是 campaign 暴露的 Agent Runtime / LLM 兼容 / 完成判定 / 可靠性 / 沙箱扩展问题；planning/steering/HITL 降级为独立实验轨。

## P1 设计约束与兼容原则

1. **证据驱动**：每项 Phase 2 契约必须指向 `campaign/REPORT.md` 或 `docs/phase2-evidence-matrix.md` 中的具体证据（触发条件、失败指纹、基线数字）；无证据的能力留在实验轨或 roadmap，不写成契约。
2. **不回退 MVP 契约**：Phase 2 新增以“在 MVP 契约上追加”为主；确需取代既有 D 条目时按 §0 逐项晋级并同步 `docs/design.md`，不修改既有枚举值语义使 MVP 客户端解析失效。
3. **可观察性优先**：任何新能力先落到事件流成为可回放、可审计的事件，再谈 UI 与自动化。
4. **安全不变量延续**：见 `docs/spec-phase2.md` §1.3。所有用户命令通道（steering、后续 approval）都是**不可信提案通道**，enforcement point 仍在 ToolDispatcher → SandboxBackend → Docker/OS。verifier 的反馈同样是不可信输入，不得提权。
5. **实验先行**：steering、planning、HITL、Desktop、浏览器、上下文压缩、模型路由的关键参数，在写死契约前必须有对应实验轨数据支撑（§P-EXP）。

---

## Gate 0 — 证据、Trace 与完成判定（其他一切的前置）

Gate 0 是 Phase 2 所有后续工作的准入门槛。它不引入用户可见新功能，而是补齐“可信度量”的地基：没有它，2A 的模型准入、完成判定和 A/B 都无法可信度量。对应 `campaign/REPORT.md` §7quater / §11 明确列出的三个硬缺口。

### P-GATE0-1 Action/Observation 调用身份（取代 D16 的相邻配对）

**证据**：`campaign/REPORT.md` §4、§7quater、§11 第 3 项——`agent.action` 事件当前不含 `tool_call_id`（见 `backend/xirang/contracts/events.py` `AgentActionPayload`），campaign 只能证明 Observation ID 非空/唯一/数量匹配，**无法证明“有且只有一个同 ID Observation”**，也不支持并行调用、恢复、事件插入。MVP 的“按相邻 `event_id` 配对”是脆弱的隐式约定。

**契约变更（取代 D16 相邻配对规则）**：

- `AgentActionPayload` 追加 `tool_call_id: str`（有效 `bash`/`finish` 均携带；无 tool call 的纠偏轮次为 `null` 并显式标注）。
- Action 与 Observation 通过 `tool_call_id` **显式关联**，不再依赖事件相邻顺序。
- 这是对 OpenAI / Anthropic 官方工具协议的对齐（工具请求与结果通过调用 ID 关联）。
- **晋级动作**：此项获批即同步修订 `docs/design.md` D6/D10/D16 的配对描述，`spec.md` 成功标准中“每次工具行动均有对应观察结果”的验收改为按 ID 一一映射。前端“按相邻 `event_id` 配对”的设计（`调研报告/` 三份规范）随之作废，改为按 `tool_call_id`。

### P-GATE0-2 Verifier-gated completion（区分平台终态 / Agent 声明 / 产物验证）

**证据**：`campaign/REPORT.md` §4、§7quater §379——`gpt-oss-120b` 出现 `succeeded 但 correct=False`（声明提及 2 条 < 权威 4 条）；`succeeded` 可能对应错误产物。MVP 只靠 UI 提示"成功≠正确"，未在系统内解决 Agent 过早 `finish`。当前 campaign verifier 仅覆盖 pytest 退出码 + SHA-256 + TODO 计数，属于单一维度的"对错判定"，缺乏分层、多轴和过程诊断能力。

**用户裁定（已确认）**：允许 verifier 在验证失败后以结构化反馈继续驱动 Agent 纠偏，但**严格受限**。

**契约草案**：

#### P-GATE0-2a 分层验证策略

verifier 不应一视同仁地运行所有检查。引入四级分层，按成本和粒度递增：

| 层级 | 延迟目标 | 内容 | 失败行为 |
|------|---------|------|---------|
| **L0 · 语法结构** | P95 < 5s | **语法完整性**：产物文件语法合法（如 `python -c "import ast; ast.parse(...)"`）；JSON/YAML/TOML 格式校验（依据任务声明的 schema）；**文件存在性**：任务声明的 `expected_artifacts` 全部存在、路径合法 | 阻断后续层级，立即反馈 |
| **L1 · 语义断言** | P95 < 60s | **测试套件实跑**：pytest 退出码 + 被测试文件 SHA-256 未改；**内容断言**：正则/精确匹配任务声明的 `expected_content`；**diff 分析**：变更范围是否在 `expected_change_scope` 内（仅当任务声明时生效） | 结构化反馈给 Agent |
| **L2 · 深度分析** | P95 < 5min | 静态分析（lint、类型检查、安全扫描——工具须是语言感知的）；性能基准回归（若任务声明基线）；集成/端到端测试；跨任务一致性校验 | 记录诊断，不强制阻断（可配置） |
| **L3 · 人工复核信号** | — | 生成人类可读的变更摘要；标记高风险变更（安全敏感路径、核心模块变更）；提供"建议人工复核"信号 | 不阻止自动收口，仅发事件 |

**设计约束**：
- 时间目标为 **P95 上限**，非精确截止。单次超时不触发降级，连续 P95 漂移才调整分层。
- L0 中的 schema 校验依赖**任务声明携带的 schema 定义**（如 JSON Schema、预期的 artifact 文件清单）；未声明时 L0 只检查文件存在性与基本语法。
- L1 中的 diff-analyzer 仅在任务声明了 `expected_change_scope`（允许修改的文件列表）时生效；未声明时跳过此检查。
- L0 失败 → 短路，不执行 L1/L2（节省资源与 Agent 纠偏成本）。
- L1/L2 同层 verifier 可并行运行，各自有独立超时与资源限额。
- L3 不进入自动纠偏循环——即使 L3 发出高危信号，若 L0/L1 通过，任务仍可正常收口，但事件流必须携带 L3 信号供用户决策。
- Gate 0 第一版实现 L0 + L1；L2/L3 接口预留，按任务类型证据逐项激活。

#### P-GATE0-2b 多轴验证

产物验证不应只回答"对不对"，应从多个维度评估。每个维度必须可操作——即能映射到具体的 verifier 实现：

```text
正确性轴     ← pytest 退出码 + SHA-256（已有 campaign 证据，可操作）
变更可控性轴 ← diff 分析：变更范围是否在 expected_change_scope 内？（需任务声明）
质量门禁轴   ← lint + type check + security scan（可配置开关，工具须语言感知）
```

**不独立成轴、降级为 L3 信号或事后分析**：
- "完整性"：折叠进正确性轴——通过 `expected_artifacts` 断言所有产出物存在且内容匹配。若不声明 `expected_artifacts`，完整性自动跳过。
- "性能"：需要任务声明基线（如"响应时间 < 100ms"）+ 基准测试框架。不可自动推断，也不适合 L1 实时运行。
- "可维护性"：代码风格由 lint 覆盖（归入质量门禁轴）；注释质量和结构合理性无法自动化评估。

Gate 0 第一版必须覆盖**正确性**和**变更可控性**两轴；**质量门禁**预留接口（lint/type-check/security-scan verifier 类型已注册，按任务类型激活）。默认无对应轴声明的任务不额外运行检查。

#### P-GATE0-2c 精细化反馈结构

纠偏反馈不能仅告知"你错了"，必须提供 pytest 原生输出中已有的精确信息，使 Agent 在下一轮直接定位问题，避免重新探索浪费迭代与 token：

```text
粗糙反馈（不可接受）：
  "验证失败：pytest 退出码=1，2 个测试失败"

精细反馈（第一版目标，全部来自 pytest --tb=short 原生输出）：
  {
    "verifier": "pytest-runner",
    "passed": false,
    "exit_code": 1,
    "failures": [
      {
        "test": "tests/test_pricing.py::test_calculate_discount",
        "message": "AssertionError: assert 100.0 == 85.0",
        "file": "tests/test_pricing.py",
        "line": 42
      }
    ],
    "summary": "2/16 failed (pricing module)",
    "changed_files": ["src/pricing.py"],
    "unchanged_files_sha256": { "src/core.py": "abc123..." }
  }
```

**契约约束**：
- 所有失败字段（`test`、`message`、`file`、`line`）直接来自 pytest 的 `--tb=short` 输出，不做二次推断或增强。
- `changed_files` 和 `unchanged_files_sha256` 来自对产物工作区的 diff 分析（对比初始工作区快照），帮助 Agent 判断变更范围是否符合预期。
- **禁止在 verifier 输出中嵌入 LLM 推断**（如"可能未生效"、"建议修改 X"）。verifier 的职责是报告事实，不是诊断根因。根因分析留给 Agent 自身（它拥有完整上下文和推理能力）。
- 若未来需要智能诊断，以独立 L3 信号（`diagnostic_hint` 事件，显式标注 `source=llm` 与 `confidence`）附加到事件流，不与 verifier 核心输出耦合。

#### P-GATE0-2d 可组合 Verifier Pipeline

verifier 不应是单体。任务声明一个 verifier pipeline，平台按序/并行执行：

```text
Verifier Pipeline 示例（代码修复任务）：
  L0: schema-check      → .py 文件语法合法？
  L1: pytest-runner     → 测试通过？SHA-256 未改？
  L1: diff-analyzer     → 变更在 expected_change_scope 内？
  L2: quality-gate      → lint + type-check + security-scan（语言感知，可配置）

Pipeline 特性：
  - 短路：L0 失败则不再跑 L1/L2
  - 并行：同层 verifier 可并行运行
  - 独立预算：每个 verifier 有独立的超时/资源限额
  - 可选声明：任务按需声明参与 pipeline 的 verifier 集合，不是全或无
  - 故障模式：verifier 超时 → 标记为 `verifier_error`，pipeline 继续（该 step 不计入 passed 也不计入 failed）；verifier 自身崩溃 → 同上
  - 结果聚合：`verification.passed` = pipeline 中所有**声明且未跳过**的 verifier 均返回 `passed`；任一 `failed` 则整体 `failed`；`verifier_error` 不影响总体判定但必须可见
  - 跳过语义：前置条件不满足 → `verifier.skipped`（含跳过原因），不参与 `passed/failed` 判定
```

Gate 0 第一版 pipeline 最小实现为 `[L0: schema-check, L1: pytest-runner]` 顺序执行；并行调度、更多 verifier 类型的接入点预留接口。

#### P-GATE0-2e 执行过程分析（离线模块，不参与纠偏循环）

除产物验证外，平台应支持对 Agent **执行过程**的事后分析。这与 verifier pipeline **分离**——过程分析在任务终态后离线运行，输出分析报告，不产生 `verification` 事件，不参与纠偏循环。

**分离原因**：
- 过程分析涉及的指标（效率、资源利用、行为模式）依赖完整事件历史和统计基线，计算成本远高于 L0/L1 verifier。
- "有效产出"、"超常规行为"等概念需要跨任务统计分布才能定义合理阈值，无法在单任务实时运行中判定。
- 将过程分析耦合进 verifier pipeline 会拖慢纠偏反馈延迟（Verifier 的 P-GATE0-2f "时效性"要求）。

**第一版分析维度**：

```text
事后分析报告（ExecutionAnalysis，独立事件类型 execution.analyzed）：
├── 安全信号（与现有安全不变量对齐，可实时检测）
│   ├── 删除了工作区原本存在的文件（对比初始快照）
│   ├── 执行了与任务声明的工具集不匹配的命令
│   └── 产生了超常规数量/体积的输出文件（阈值基于 baseline 统计）
├── 行为特征（事后统计，不实时）
│   ├── 连续重复的命令调用次数（相同工具+相同参数）
│   ├── 单文件被修改的轮次分布
│   ├── 迭代深度 vs 任务复杂度的相关性
│   └── 命令失败后的恢复模式（立即重试 vs 改变策略）
└── 资源足迹（事后汇总）
    ├── 总迭代数 / 有效命令数（退出码=0 的命令占比）
    ├── prompt + completion tokens 分阶段分布
    └── 墙钟时间各阶段占比（LLM 调用 / 命令执行 / 空闲）
```

**实施策略**：Gate 0 第一版仅实现**安全信号**（对齐现有安全不变量，轻量实时检测）；其余分析维度在 2A 的上下文 A/B 实验中逐步接入，作为离线分析脚本而非平台实时组件。

#### P-GATE0-2f Verifier 自身可靠性

verifier 本身是运行在隔离沙箱中的代码，其可靠性必须得到保证：

| 属性 | 含义 | 校验方式 |
|------|------|---------|
| 确定性 | 同一产物两次运行 verifier 结果一致 | 回归测试；若 verifier 包含非确定性组件（如 LLM），必须显式声明并降级为 L3 信号 |
| 幂等性 | 同一任务的同一快照，重跑 verifier 产生相同的 `passed/failed` 判定和等价的 failure 输出（时间戳、耗时字段允许差异） | 集成测试：对固定 fixture 产物连跑 3 次，断言 `passed` 一致、failures 数组深度相等 |
| 隔离性 | verifier 不会被 Agent 产物污染或逃逸 | 独立沙箱运行，无共享文件系统，网络关闭 |
| 时效性 | verifier 执行时间可预测 | 每层有独立超时，超时后视为 `verifier_error`，不作为 `passed` 或 `failed` |
| 可调试性 | 能区分"产物有问题"和"verifier 自身坏了" | `verifier_error` vs `verification.failed` 是两个不同事件类型；`verifier_error` 必须携带诊断信息（超时原因/资源耗尽/沙箱异常） |
| 版本兼容性 | verifier 升级后，历史基线可复现 | verifier 版本纳入版本化轨迹（P-GATE0-3），已归档基线的 verifier 版本保持可用 |

#### P-GATE0-2g 任务类型与 Verifier 映射

不同任务类型适合不同的 verifier 组合。平台提供预置 profile，用户可声明覆盖。每个 verifier 声明其前置条件，条件不满足时跳过而非报错：

| 任务类型 | 预置 Verifier Pipeline | 各 Verifier 前置条件 |
|---------|----------------------|---------------------|
| 代码修复 | `[schema-check, pytest-runner, diff-analyzer]` | `pytest-runner` 要求工作区含可发现测试；`diff-analyzer` 要求任务有初始工作区快照 |
| 文件生成 | `[schema-check, content-assertion]` | `content-assertion` 要求任务声明 `expected_artifacts`（文件名 + 内容断言正则） |
| 数据分析 | `[schema-check, numeric-range]` | `numeric-range` 要求任务声明 `expected_range`（字段名 + 最小值/最大值）；`reproducibility` 暂不进入第一版（需要多次运行对比，成本高） |
| 配置修改 | `[schema-check, diff-analyzer]` | `diff-analyzer` 要求任务声明 `expected_change_scope`（允许修改的文件列表） |
| 文档生成 | `[format-check]` | `link-validity` 暂不进入第一版（需要网络出口，依赖 R4 受控网络就绪） |
| 重构 | `[pytest-runner, diff-analyzer]` | `pytest-runner` 要求工作区含测试套件（前后行为对比）；`behavioral-equivalence` 暂不进入第一版（需要多次运行 + 结果 diff，实现复杂度高） |
| 通用（默认） | `[schema-check]` | 无额外前置条件 |
| 自定义 | 用户指定 pipeline | 从注册的 verifier 类型中选择组合，运行时校验前置条件 |

**前置条件执行规则**：
- 每个 verifier 在运行前检查其 `requires` 条件；条件不满足时跳过该 verifier，记录 `verifier.skipped` 事件（含跳过原因），不视为 `verification.failed`。
- 若 pipeline 中所有 verifier 均被跳过，任务按"未配置 verifier"收口（三层结果分离中 verifier 状态为 `not_configured`）。
- 前置条件检查本身计入 verifier L0（语法结构层），失败延迟 < 1s。

Gate 0 第一版实现**代码修复**和**通用**两个 profile；其余 profile 的 verifier 实现按需接入。`reproducibility`、`link-validity`、`behavioral-equivalence` 明确标记为"第一版不实现"，待各自前置条件（网络出口、测试套件标准、多次运行框架）就绪后再评估。

---

#### 通用约束（继承上述所有子条款）

- **三层结果分离**（新增可观察语义，不改 `TaskStatus` 枚举）：
  1. 平台终态（`TaskStatus`，D4，不变）；
  2. Agent 声明完成（`finish` 行动，已有）；
  3. 产物验证结果（新增 `verification` 事件与快照字段：`verifier`、`passed`、`command`、`exit_code`、`detail_summary`、`layer`、`axis_results`）。
- **受限纠偏回合**：`finish` 后若 verifier 失败，把结构化失败反馈（按 P-GATE0-2c 格式）作为 Observation 注入，允许 Agent 再纠偏——但**受独立上限约束**：`max_verify_retries`（默认 1，可配置小值）与 `verify_retry_token_cap`；这些回合**照常计入迭代/token 预算**（延续 D12，不新增免费预算）。达到 verify 重试上限仍失败：任务按既定语义收口，`verification.passed=false` 如实公开，不伪装成功。
- **默认关闭 / 显式启用**：verifier 与其纠偏回合是 opt-in（按任务类型或提交参数），默认行为与 MVP 一致，避免给所有任务强加成本。
- **verifier 在独立受限沙箱运行**，绝不在控制面宿主执行 Agent 产物代码。
- **未决**：verifier 失败驱动纠偏是否可能与死循环熔断（D12）交互产生额外循环——须在 P-EXP 用脚本化 Fake 验证纠偏回合受 `max_verify_retries` 与死循环指纹双重约束。

### P-GATE0-3 轨迹指标、基线与版本化（R11 提升为 Gate）

**证据**：`docs/roadmap.md` R11 触发条件“比较不同 harness/模型版本”**已触发**（campaign 已在比较 4 模型 × harness）。REPORT.md §11 第 2 项定义了 Stage 2 gate 的量化门槛。

**契约草案**：

- **版本化轨迹**：每条任务轨迹记录 `system_prompt_version`、`harness_version`、`tool_schema_version`、`provider`、`model`、`provider_profile_id`，进入 matrix.json 与可查询快照，使 A/B 可归因（解决 REPORT §7quater “prompt 因果未拆分”）。
- **Gate 指标**（延续 `前沿技术深度调研-落实.md` §4.4）：客观正确率、终态唯一率、SSE 完整率、Action/Observation 按 ID 配对率、容器残留率、token（prompt/completion）、墙钟 P50/P95、重试次数、429 比例。
- **Stage 2 准入门槛**（REPORT §11）：≥3 个多步代码任务，每候选模型 ≥5 次独立重复，客观正确率 ≥80%，终态唯一/SSE 完整/配对率 100%，最终容器残留 0，每个失败有可分类 termination reason。
- **verifier 强化基线固化**：pytest 独立沙箱实跑 + 测试文件 SHA-256；TODO 按权威清单核对完整路径+文本+数量；并发逐任务唯一产物校验（REPORT §7quater）。旧的假阳性断言（子串匹配、同行匹配）不作为准入数字。

---

## Phase 2A — Agent Runtime & LLM（Gate 0 之上的第一批产品能力）

对应 REPORT.md 最强证据集：模型/供应商工具调用兼容性差异（同平台下 20b/120b/llama/qwen 客观正确率 40%/0%/0%/达标）。这是当前最影响真实成功率的层，优先于任何前端或 planning。

### P-RUNTIME-1 工具协议与 Agent-Computer Interface A/B

**证据**：REPORT §5.1/§5bis/§7bis——`gpt-oss-20b` 幻觉 `apply_patch` heredoc 破坏 JSON（8/8 pytest 失败）；`gpt-oss-120b` 幻觉工具 `commentary`、畸形工具名 `name=finish`；`llama-3.3-70b` 输出 `<function=...>` 文本格式。system prompt 已从 1.0.0 升 1.1.0（明确工具名、禁 `apply_patch`），但**prompt 因果未用 A/B 拆分**。

**设计对象（A/B，不预设结论）**：

- system prompt 表述（工具用法、禁伪工具标记）；
- 工具命名与 schema（是否提供受限 `patch`/文件编辑工具以匹配模型习惯，vs 坚持单 `bash`）；
- provider 侧格式兼容（strict/tool_choice 组合对不同端点的接受度）。
- 参考 SWE-agent ACI 研究：Agent-Computer Interface 本身显著影响软件任务表现（证据矩阵登记为多源）。
- **方法**：同模型、同负载、只变一个因子，走 P-GATE0-3 版本化轨迹归因。不在无 A/B 数据时把任一 prompt/工具改动写成契约。

### P-RUNTIME-2 完成判定接入

P-GATE0-2 的 verifier-gated completion 在此落地为 runtime 行为：`finish` → verifier → （失败且未达上限）结构化反馈纠偏 → 收口。与 D6 的 `finish` 终态竞争、D4 状态机、D12 预算的交互在 P-EXP 验证后冻结。

### P-RUNTIME-3 错误反馈质量

**证据**：REPORT §7——平台已把 400/401/429/404 正确分类为领域错误并干净收口（77/77）。Phase 2A 不重做分类，而是提升**反馈给 Agent 的可纠偏性**：畸形工具调用、未知工具、schema 错误的 Observation 是否包含足以让模型自纠的结构化提示（对齐 D6 规则 3/4/5，评估是否需要更明确的纠偏文案）。属实验轨，A/B 度量纠偏成功率。

### P-PROVIDER Provider / Model Profile（正式设计对象）

**证据**：REPORT §7/§7bis——当前配置是单组全局布尔能力开关（`backend/xirang/config.py` `llm_send_strict`/`llm_send_parallel_tool_calls`/`llm_send_store`），适配器只有单一 Chat Completions 路径（`backend/xirang/llm/adapter.py`）。四个模型能力/兼容性悬殊，单组全局开关无法表达“按模型准入”。对应 roadmap **R7 部分触发**。

**契约草案（解决已证明的问题，不引入 LiteLLM / 复杂路由）**：

- `ProviderProfile`：base_url、鉴权、端点能力（strict、parallel_tool_calls、usage 保证、tool_choice 支持、上下文窗口、重试策略、TPM/RPM 负载边界如 Groq 免费层 TPM=8000）。
- `ModelProfile`：模型名、所属 provider、准入状态（**已验证 / 实验 / 不兼容**）、已验证场景集、已知失败指纹、推荐/默认标记。
- **准入清单（用户裁定，已确认）**：**仅百炼 `qwen3.7-flash` 标 `已验证`**（Stage 2 gate 达标：pytest 10/10 真实退出码 + 测试文件未改、TODO 5/5、并发 3/3）；Groq `gpt-oss-20b`/`gpt-oss-120b`/`llama-3.3-70b` 标 `实验`（工具调用格式与 Groq 严格校验不兼容，非平台缺陷）。准入状态变更须有 verifier 强化证据。
- **429 与模型错误分离**：profile 显式区分供应商负载边界（可重试、可节流缓解）与模型能力/契约不兼容（重试无用），避免把 429 当模型能力（REPORT §7quater 明确要求）。
- **不做**：LiteLLM、自动多模型路由、自动降级——这些进实验轨/roadmap R7，先解决“按模型准入 + 能力声明”这一已证明的问题。

---

## Phase 2B — 可靠性与调度（实验/设计候选，未批准）

对应 roadmap **R1**。REPORT 证据显示这尚未成为线上故障，但属明确扩展边界，且是 steering 持久化、多任务、重启恢复的共同前置。**先做架构设计与原型，不急于实现。**

### P-RELIABILITY-1 并发能力的正确认识（订正误读）

**证据**：`backend/xirang/scheduler/scheduler.py:121` 已按 `max_concurrent_tasks` 启动多个 Worker 协程；REPORT §7ter/§10 压力测试已验证并发隔离（60 任务×并发 6，容器峰值恒等于并发上限，0 残留）；campaign 并发 3/3 逐任务产物隔离通过。

**结论**：“多任务并行”**不是 Phase 2 要新增的能力**（此前草案误列为 2C）。Phase 2 在可靠性层要设计的是：**资源感知调度、公平性、优先级、租约、尾延迟**，而非重复实现并行。

### P-RELIABILITY-2 持久化与恢复（R1）

**证据**：`_TaskEntry`、事件序号（`next_event_id`）、runner 引用、待清理集合（`_deletion_retries`）全部驻留调度器内存（`scheduler.py:61-111`）。内存 TaskStore 重启即丢。这也是 **steering 的前置**：谁分配全局单调事件序号、Worker 分离后命令如何路由、command inbox 如何持久化、重启后 received 未 consumed 的 steering 如何恢复——按当前内存架构直接加 `/steer` 会强化单控制面耦合，未来拆 Worker/多控制面时被迫重写。

**设计对象（原型先行）**：持久 TaskStore / EventLog、Worker 租约与所有权、重启恢复、事件序号分配的可持久来源、命令 inbox 持久化。**在架构设计与原型完成前，steering 不落地实现**（见 spec-phase2 与 P-EXP）。

### P-RELIABILITY-3 资源感知调度与容量基准

资源感知调度、优先级、公平性、租约、尾延迟的容量基准。延续 REPORT §7ter 压力测试框架（scripted 模型 × 真实 Docker，后台高频采样容器峰值）。

---

## Phase 2C — Sandbox Profiles（产品方向已确认，实现受 PoC gate 约束）

对应 **R4（受控访问）+ Desktop 原型**。用户已确认最小 Linux Desktop、共享 Chrome 会话和用户接管进入 Phase 2 产品方向；这不表示当前实现已具备该能力。**R4 必须先于浏览器/Desktop 可用**：网络出口、DNS/IP 防绕过、下载限制、凭据代理是浏览器与 Desktop 的前置。

### P-SANDBOX-1 四层 profile 拆分（浏览器主线改为无桌面 CDP）

此前草案把 Desktop 与浏览器打包进单一 “2B”，且把 `interactive-desktop`（KasmVNC 桌面）当作浏览器场景主线。**本轮订正**：浏览器场景主线改为 `interactive-browser`（无桌面、CDP 优先，对标 Devin Devbox 的协议优先 + 视觉兜底），`interactive-desktop`（KasmVNC + 轻量 WM 桌面）降级为兼容 profile，仅用于浏览器以外的真实 Linux GUI 程序。四个独立层次，各自独立立项、独立资源成本：

| profile | 内容 | 状态 | 前置 |
|---|---|---|---|
| `headless-code` | 现有最小命令沙箱（D8） | **已实现**（MVP） | — |
| `headless-browser` | 脚本化浏览器自动化，无显示通道、无接管 | 原型候选 | R4 受控网络 |
| `interactive-browser` | **浏览器生产主线**：仅 Chrome + CDP 出口，无桌面/WM/VNC；Agent 走 CDP/DOM/扩展，用户观察走 CDP screencast | **Phase 2 产品目标，PoC gated**（CDP 管线已实验验证，见下 P-SANDBOX-3） | R4 + Browser 原型 |
| `interactive-desktop` | 兼容 profile：基础 Linux + KasmVNC + 轻量 WM + Chrome，仅非浏览器 GUI | 兼容候选，PoC gated | R4 + Desktop 原型 |

**桌面 profile 不应默认承担浏览器任务的资源成本**（`docs/spec-phase2.md` §7.2）：浏览器任务默认走 `interactive-browser`，只有必须浏览器以外真实 GUI 或整屏捕获的任务才用 `interactive-desktop`。

### P-SANDBOX-2 R4 受控网络（浏览器前置）

进入 `headless-browser`/`interactive-browser`/`interactive-desktop` 前必须先设计并原型验证：网络出口网关、DNS/IP 防绕过（云元数据/宿主/私网不可达）、下载类型与体积限制、凭据代理（真实凭据留控制面，沙箱不获可复用密钥）。

**用户裁定（已确认）**：浏览器任务**默认无网络**，通过**受控出口白名单**开放特定目标。

### P-SANDBOX-3 Xirang 自建镜像技术栈

本节定义两条自建镜像技术栈：**`interactive-browser`（浏览器生产主线，CDP 优先，无桌面）**和 **`interactive-desktop`（兼容 profile，KasmVNC + 轻量 WM，仅用于浏览器以外的真实 GUI 程序）**。两者共享同一 Chrome sandbox 方案与安全不变量。

#### P-SANDBOX-3A `interactive-browser` 镜像技术栈（浏览器生产主线，已实验验证）

生产浏览器主线为无头浏览器沙箱：**容器内仅 Chrome + 一个 CDP 出口，无桌面环境、无窗口管理器、无远程桌面服务、无 nginx、无 s6**。Agent 通过 CDP/DOM/Accessibility/扩展做协议级控制；用户观察/接管由 Xirang 前端经 CDP `Page.startScreencast` 渲染。此架构对标 Devin Devbox 的"协议优先、视觉兜底"（默认无头虚拟显示，非桌面环境）。

**已实验验证（2026-07-28，全硬化下运行时证据）**：Ubuntu 24.04 + Google Chrome 150（官方 .deb）+ `--headless=new`，在 `read_only=true + cap_drop=ALL + no-new-privileges + 自定义 seccomp + /config 卷 + internal bridge` 下：

| 组件 | 方案 | 说明 |
|------|------|------|
| **基础镜像** | Ubuntu 24.04 或 Debian 12-slim | 均已验证。Ubuntu 用 Google Chrome 官方 .deb（自带 `/opt/google/chrome/chrome-sandbox` SUID helper，绕开 snap 转换包）；Debian 用仓库 `chromium` + `chromium-sandbox` |
| **浏览器** | Google Chrome 150 / Chromium 150 | `--headless=new`（已支持扩展，最轻）或 Xvfb + headed（扩展兼容最好、反 headless 指纹、留视觉兜底），二选一为待冻结自由参数 |
| **显示/控制** | CDP（Chrome DevTools Protocol） | Agent 走 CDP/DOM/扩展；人看走 `Page.startScreencast`；无 X server（headless）或仅 Xvfb（headed），无 WM、无 VNC |
| **进程模型** | tini（PID 1，uid 10001）→ Chrome | 全 uid 10001，0 root 常驻进程 |

**验证结果**：
- CDP `/json/version` 返回 HTTP 200（Chrome 150，Protocol 1.3），`webSocketDebuggerUrl` 可用。
- Chrome sandbox 完整：15 进程 **0 个 standalone `--no-sandbox`**；sandboxed renderer 确认在独立 user+pid namespace（`user:[4026534118]` ≠ init 的 `user:[4026531837]`）。
- 完整 CDP 会话跑通：target 创建 → WebSocket 升级(101) → `Page.navigate` → `Page.captureScreenshot` 产出真实 PNG（6619 字节，magic `89504e47`，780×493）——"给人看"的渲染管线成立。
- 资源：**177 MiB / 25 PIDs**（比 KasmVNC 桌面栈的 206 MiB/114 PIDs 更省，且无桌面栈固定开销）。

**CDP 安全约束（硬要求）**：Chrome 远程调试端口仅监听 `127.0.0.1`，前置控制面 CDP Broker 负责鉴权、审计、会话锁（Agent 干活时人只读）、下载策略（`Browser.setDownloadBehavior`）、PII 过滤（cookie/header/密码字段不裸推前端）。CDP 等价于浏览器级 root，不得直接暴露容器端口。

**实现踩坑记录**：新版 Chrome `/json/new` 需 PUT 非 GET（Chrome 111+）；CDP HTTP 服务器只认 HTTP/1.1（HTTP/1.0 请求被拒，报 `Cannot handle request with protocol: HTTP/1.0`）。

**待处理 gap（非阻塞）**：`--headless=new` vs Xvfb+headed 的最终选择需按扩展兼容性与视觉兜底需求冻结；CDP Broker 的鉴权/审计/会话锁模型属实现待定项；多任务并发内存峰值未压测。

#### P-SANDBOX-3B `interactive-desktop` 镜像技术栈（兼容 profile，非浏览器 GUI）

**用途**：仅用于浏览器**以外**的真实 Linux GUI 程序（需窗口管理的桌面应用、整屏捕获场景）。不作为浏览器任务默认路径——浏览器任务走 `interactive-browser`。

**Webtop 准入结论（三份独立证据收敛）**：三轮实验（两轮 Xirang 直接测试 + 一轮第三方独立复验）一致判定 Webtop 通过功能基线但**未通过生产安全兼容 gate**。10 个 Xirang 安全不变量中 6 个硬性失败，且根因是架构性的（s6-overlay 强制 root init、Chrome wrapper 强制 `--no-sandbox`、Selkies 后端 `file_transfers` 不可关闭、master token 落日志），已于当日新构建的 digest（Ubuntu 26.04 + Chromium 150.0.7871.181）上复验确认无一修复。Webtop 的编排层模式（Docker internal network 出口阻断、named volume 持久化/隔离/清理、sudo 禁用）可借鉴，但镜像本体不进入生产依赖。完整证据见 `docs/desktop0-webtop-experiment-2026-07-28.md`。

**已实验验证的兼容 profile 技术栈（2026-07-28，debian:12-slim + KasmVNC 1.4.0 + Chromium 150 + openbox，8/8 安全不变量全部同时通过），非最终锁定。** 实验详情见 `docs/desktop0-webtop-experiment-2026-07-28.md` §6。此外已验证 Hyprland 不可用于无 GPU 沙箱（aquamarine 后端无 headless 路径，直接 headless 与嵌套 weston 两种方式均崩溃）。

| 组件 | 首选方向 | 已验证方案 | 待确认 |
|------|---------|-----------|--------|
| **基础镜像** | **Ubuntu 24.04 或 debian:12-slim** | 两者均已验证可行：`debian:12-slim` + 仓库 `chromium` .deb；`ubuntu:24.04` + Google 官方 Chrome .deb（2026-07-28 实测全硬化下 Chrome sandbox 全绿） | Ubuntu 仓库的 chromium-browser 是 snap 过渡包，容器内不可用——绕开该包（用 Google 官方 .deb 或 Debian chromium .deb）即可，非硬伤。版本选型按运维偏好 |
| **窗口管理器** | **openbox** | openbox（< 2MB，X11 stacking WM） | 已确定。Hyprland 不可用（KasmVNC 是 X11 服务器且 Debian 12 未打包）。openbox 通过 `xstartup` 脚本由 KasmVNC 启动，极轻量 |
| **远程桌面** | **[KasmVNC](https://kasmweb.com/kasmvnc) 1.4.0** | KasmVNC 1.4.0 bookworm .deb | 已确定。单二进制 XkasmVNC（4.3MB），noVNC web 客户端，内置 basic auth，DLP 策略通过 `kasmvnc.yaml` 配置 |
| **浏览器** | **Chromium（Debian deb）或 Google Chrome（Ubuntu 官方 .deb）** | 两条渠道均验证：SUID sandbox helper + 自定义 seccomp（放行 `clone/clone3/unshare/setns`）在全硬化下 sandbox 全绿 | sandbox 方案已定（seccomp 白名单，与 `interactive-browser` 主线共用同一 profile）。`--cap-add SYS_ADMIN` 子集、userns-remap 等替代仍可作后续优化对比，但非阻塞项 |
| **进程模型** | **tini**（PID 1）→ **kasmvncserver** → **openbox** + **Chromium** | 全 uid 10001，0 root 进程 | 已确定。tini 只做信号转发和僵尸回收，与 Webtop 的 s6 root 进程树形成根本对比 |

#### 实验验证的资源基线

| 状态 | 内存 | PIDs | CPU |
|------|------|------|-----|
| 空闲（openbox + KasmVNC） | **50.88 MiB** | 7-9 | — |
| Chromium about:blank | **206 MiB** | 114 | — |
| 镜像大小 | ~426 MB 压缩 / ~1.56 GB 解压 | — | — |

**对比 Webtop**：空闲 697 MiB / 145 PIDs（Xirang 自建仅为其 7.3%）；Chromium 空白页 637 MiB / 229 PIDs（Xirang 自建仅为其 32.3%）。

#### Chrome Sandbox 方案（已定，与 `interactive-browser` 主线共用）

**问题**：Docker 默认 seccomp 策略阻断 `clone`/`unshare`/`setns`，Chrome 无法创建用户命名空间。

**错误做法（Webtop 路径）**：`--no-sandbox` 或 `--privileged`——直接拆除安全边界。

**已验证的一种可行路径**：自定义 seccomp profile，仅添加 Chrome sandbox 必需的 syscall：

```json
// xirang-chrome-seccomp.json
{
  "names": ["clone", "clone3", "setns", "unshare"],
  "action": "SCMP_ACT_ALLOW"
}
```

搭配 SUID sandbox helper（`chmod 4755 /usr/lib/chromium/chromium-sandbox`），已在 `read_only=true + cap_drop=ALL + no-new-privileges` 叠加下验证通过（8 个 chromium 子进程全部无 `--no-sandbox`，DOM 正常渲染）。

**已验证的两条基础镜像路径**（sandbox helper 均就位、seccomp 方案均通过）：
- Debian 12 apt 源 `chromium` + `chromium-sandbox` 包（SUID helper `/usr/lib/chromium/chrome-sandbox`）。
- Ubuntu 24.04 + Google 官方 Chrome `.deb`（自带 SUID helper `/opt/google/chrome/chrome-sandbox`，不碰 snap）。`interactive-browser` 主线骨架即用此路径（`sandbox/browser/`）。

**曾考虑、已排除的替代**：`--cap-add SYS_ADMIN`（capability 粒度过粗）、`userns-remap`（增加 Docker daemon 配置复杂度且与只读根/cap_drop 叠加收益不明）——seccomp 增量放行四个 syscall 是最小、最贴合安全不变量的方案。

**结论**：seccomp 增量放行 `clone/clone3/unshare/setns` + SUID helper 为**已定生产路径**，`interactive-browser` 与 `interactive-desktop` 两个 profile 共用。骨架 profile 用 `defaultAction: ALLOW` 仅为 PoC；生产应基于 Docker 默认拒绝式 profile 增量放行这四个 syscall。

#### 与 Webtop 的架构对比

| | Webtop | Xirang 自建（已实验验证） |
|------|--------|-------------|
| PID 1 | root → s6-overlay → suid → abc | **tini（uid 10001）→ kasmvncserver → openbox + Chromium** |
| root 进程 | 28/68 为 root | **0（全部 uid 10001）** |
| 根文件系统 | 可写（/etc、/usr/share 启动期写入） | **只读**（仅 /config volume 可写） |
| 特权 | 需要 CAP_CHOWN/SETGID/SETUID | **cap_drop=ALL** |
| 桌面环境 | XFCE（~500MB，空闲 697 MiB 起，145 PIDs） | **openbox**（< 2MB，含 KasmVNC 空闲 **51 MiB，9 PIDs**） |
| 远程显示 | Selkies（GStreamer + nginx + WebRTC） | **KasmVNC 1.4.0**（单二进制 XkasmVNC 4.3MB，noVNC web 客户端） |
| 文件传输 | 后端 `none=true` 无效，回退 upload/download | **KasmVNC DLP 策略**（kasmvnc.yaml，需后端负向验证——参考 Webtop 教训） |
| 令牌安全 | master token 明文落日志 + 世界可读环境文件 | **VNC 密码 0 次出现在 logs/env**（basic auth 在认证握手完成即丢弃） |
| Chrome | wrapper 自动注入 `--no-sandbox` | **SUID sandbox + 自定义 seccomp（4 syscall），8 子进程 0 个 --no-sandbox** |
| 启动写入 | 写 /etc、/usr/share、/config/ssl | **仅写 /config/.ssl**（显式 volume），其他零写入 |
| Chromium 空白页 | 637 MiB / 229 PIDs | **206 MiB / 114 PIDs**（仅为 Webtop 的 32%/50%） |

#### 生产镜像约束

- 基础镜像、平台子 manifest 与派生镜像均按 digest 固定；浮动 tag 只用于发现更新。
- 必须满足：进程全非 root、只读根、最小可写目录（仅 /config volume）、`cap_drop=ALL`、`no-new-privileges`、资源限额、任务级生命周期。
- 不引入 Docker Engine/DinD、宿主 Docker socket、OpenHands Runtime/Agent Server、凭据或宿主敏感挂载。
- 记录 SBOM、漏洞扫描、支持架构（linux/amd64 优先）、镜像体积、冷拉取、冷/热启动、空闲/活动内存、显示带宽、单位任务成本、回滚 digest。
- `/config` 是完整 XDG home directory（含 openbox 配置、KasmVNC 状态、Chromium profile），仅绑定一个 task-scoped Desktop session。同任务恢复保持 volume identity，跨任务始终新建，任何终态删除并验证 0 残留。产品产物（报告、下载）走独立导出路径。
- `/dev/shm` 与 container memory 为独立准入维度：执行 256/512/1024 MiB shm × 1/1.5/2 GiB memory 容量矩阵，在真实页面、多标签、崩溃恢复场景中测量后冻结默认值。

#### 实验已确认的 gap（非阻塞，生产化前处理）

1. **KasmVNC DLP 文件传输后端验证**：本实验未验证 KasmVNC `kasmvnc.yaml` DLP 段是否能**真正关闭**后端传输（而非仅隐藏 UI 按钮）。Webtop 的教训是 `SELKIES_FILE_TRANSFERS=none` 只隐藏按钮，后端仍开放。KasmVNC 使用同样模式，必须以负向请求验证传输端点不可达后才标记为 pass。
2. **dbus session bus 缺失**：当前有无害报错。生产可加轻量 dbus（`dbus-x11`）或忽略。
3. **冷启动就绪时间**：未计时。`kasmvncserver` 从启动到 Web 界面可访问的延迟需要在后续实验中记录 P50/P95。
4. **并发多实例内存曲线**：未压测。需在同一 Docker host 上启动 3-6 个并发 Desktop 实例，观察内存叠加是否线性。
5. **镜像瘦身**：1.56 GB 解压 / 426 MB 压缩。通过多阶段构建去除 chromium 无关资源（locales、测试组件）和 apt 缓存，有较大优化空间。

### P-SANDBOX-4 Browser/Desktop session、显示与控制

`interactive-browser` session 与 `task_id`、sandbox instance、Chrome process/profile 一一绑定。Agent 自动化、CDP screencast 和用户接管必须指向同一 Chrome 会话，不允许“自动化浏览器”和“用户看到的浏览器”各自维护状态。`interactive-desktop` 兼容 profile 沿用同一会话绑定规则，只是显示 transport 从 CDP screencast 换成 KasmVNC 桌面流。

显示状态机：

```text
connecting -> connected -> reconnecting -> disconnected
                                    \----> terminated
```

控制状态机：

```text
agent_control -> handover_requested -> user_control
       ^                                  |
       +-------- returning_control <------+

任一非终态状态 --任务结束/取消--> terminated
```

控制协议要求：

- 显示与控制令牌分离，均为短生命周期、任务作用域，不得带宿主或控制面管理权限。
- 每次控制权变更生成单调 `control_epoch`；输入、接管和归还命令携带预期 epoch，过期请求必须拒绝。
- 只有 `user_control` 接受键盘、鼠标、剪贴板和窗口输入。
- `handover_requested` 等待 Agent 到达可交接点；不得在工具动作中途静默抢占。
- 取消优先于交接；任务终止后令牌、显示流和输入通道全部失效。
- Desktop session 与一个 task-scoped home/profile volume 一一绑定；同任务恢复沿用 volume ID，跨任务始终新建，任务终态清理必须删除该卷。
- 用户断线不得静默自动归还 Agent。断线所有权、空闲超时与管理员回收策略是实现前未决项。

显示 transport 按 profile 区分：

- **`interactive-browser`（主线）**：Agent 走 CDP/DOM/扩展；用户观察走 CDP `Page.startScreencast` 截帧到前端 Canvas，接管走 CDP `Input.dispatch*`。Chrome 远程调试端口仅监听 `127.0.0.1`，不直接暴露容器端口，必须经控制面的 **CDP Broker** 中转——Broker 负责鉴权、审计、会话锁（Agent 干活时用户默认只读）、下载策略（`Browser.setDownloadBehavior`）和 PII 过滤（cookie/header/密码字段不裸推前端）。CDP 等价于浏览器级 root，是文件传输/下载/剪贴板 enforcement 的唯一 enforcement point。
- **`interactive-desktop`（兼容 profile）**：显示 transport 为 KasmVNC（WebRTC + WebSocket，单二进制部署，内置 DLP）。远程显示端点不直接暴露容器端口，必须经控制面授权和反向代理。KasmVNC 的 DLP 功能作为文件传输/剪贴板 enforcement 的第一道防线，控制面代理作为第二道（双重保障）。

### P-SANDBOX-5 原型验收

#### Browser-0：`interactive-browser` 功能基线（已实验验证 2026-07-28）

验收对象为 Xirang 自建的 `xirang-interactive-browser` 镜像（Chrome + 可选 Xvfb + CDP 出口，无桌面/WM/VNC，固定 digest）。以下各项已在全硬化容器（`read_only=true` + `cap_drop=ALL` + `no-new-privileges` + 自定义 seccomp + `/config` volume + internal bridge）上用运行时证据验证：

1. 容器以 uid 10001 启动，PID 1 为 tini；全进程 uid 10001，**0 root 常驻进程**（15 chrome 进程 + tini）。
2. `--headless=new` Chrome 的 CDP 端点 `/json/version` 返回 **HTTP 200**（Chrome 150，Protocol 1.3）；端口仅监听 `127.0.0.1`。
3. Chrome sandbox 完整：全进程 **0 个 standalone `--no-sandbox`**；sandboxed renderer 确认在独立 user+pid namespace（与 init 不同）。自定义 seccomp（放行 `clone/clone3/unshare/setns`）恢复 userns sandbox，Docker 默认 profile 会 block。
4. 完整 CDP 会话跑通：target WebSocket 升级（HTTP 101）→ `Page.navigate` → `Page.captureScreenshot` 产出真实 PNG（magic `89504e47`，780×493）——用户观察的 screencast/screenshot 渲染管线成立。
5. 默认无网络（internal bridge），`/dev/tcp` 连公网 IP 返回 "Network is unreachable"，DNS 解析失败。
6. 显式 named volume 挂载 `/config`，marker 持久化/跨容器复用/跨任务隔离/终态清理 0 残留（登录态 cookie/localStorage 落此卷）。
7. 资源基线：全硬化 headless Chrome + CDP alive **177 MiB / 25 PIDs**（较桌面 profile 的 206 MiB/114 PIDs 更省，且无桌面栈固定开销）。

**Browser-1（交互与故障，后续阶段）**：CDP Broker 鉴权/审计/会话锁；Agent 与用户同一 Chrome 会话；控制权 epoch 状态机；用户断线重连不创建第二会话；崩溃/断线/取消故障注入后无残留；并发任务 cookie/cache/download/profile 隔离；`--headless=new` vs Xvfb+headed 的扩展兼容性与资源对比后冻结默认值。

#### `interactive-desktop` 兼容 profile 原型验收

验收对象为 Xirang 自建的 `xirang-interactive-desktop` 镜像（openbox + KasmVNC + Chromium，固定 digest），仅用于浏览器以外的真实 GUI 程序，分两阶段：

#### Desktop-0：功能基线（已实验验证 8/8 通过）

1. 冷拉取镜像（~426 MB 压缩），容器以 uid 10001 启动 kasmvncserver，openbox + KasmVNC 就绪。
2. 容器内所有用户态进程（tini、kasmvncserver、Xvnc、openbox）均为非 root。**0 root 常驻进程**。PID 1 为 uid 10001 的 tini。
3. 只读根 + `cap_drop=ALL` + `no-new-privileges` 三件套下，openbox + KasmVNC 均正常启动。
4. Chromium 启动后所有子进程参数中**不含 `--no-sandbox`**（仅 1 个非沙箱 zygote 的 `--no-zygote-sandbox` 属正常架构）。以 `--headless --disable-gpu --dump-dom about:blank` 测试 exit 0。
5. KasmVNC Web 界面可通过认证代理访问（不直接暴露端口），显示 openbox 桌面（1920×1080，24bit）。
6. Chromium 在 openbox 桌面中正常打开，浏览器画面与 KasmVNC 显示的桌面一致。
7. 默认无网络（internal bridge），公网不可达。
8. 显式 named volume 挂载 `/config`，marker 持久化/跨容器复用/跨任务隔离/终态清理 0 残留。
9. 空闲资源基线：~51 MiB / 9 PIDs；Chromium 空白页：~206 MiB / 114 PIDs。

#### Desktop-1：交互与故障（后续阶段）

10. Agent 自动化与用户观察指向同一 Chrome profile/session（共享同一 `/config` volume）。
11. 控制状态机：`agent_control → handover_requested → user_control → returning_control → agent_control`。过期的 `control_epoch` 输入被拒绝。只有 `user_control` 解锁键盘/鼠标。
12. 用户断线后显示重连回原 session，不创建第二个 Chrome profile。用户断线不静默自动归还控制权。
13. 浏览器崩溃、显示断线、控制面重启、用户断线、任务超时和取消故障注入后，无残留容器/Chrome/显示服务/可复用令牌。
14. 并发 Desktop 任务 cookie/cache/clipboard/download/profile/token 完全隔离。
15. 执行 256/512/1024 MiB shm × 1/1.5/2 GiB memory × 真实页面/多标签/崩溃恢复容量矩阵，记录各项资源数据。不在真实页面数据前冻结生产默认值。

**用户裁定（已确认）**：**允许用户接管**桌面/浏览器会话；接管与 Agent 操作必须指向同一 Chrome 会话。

安全不变量（延续 `docs/spec-phase2.md` §1 与 §7.2；未来强隔离候选见 roadmap R5）：非 root、禁特权/提权、不挂载宿主敏感路径或容器控制接口、任务间独立 profile、Chrome sandbox 不因容器默认 `--no-sandbox`；LLM/API 凭据不进浏览器 profile 或沙箱。Desktop 任务身份与临时令牌：任务级绑定、短生命周期、断线/取消后失效、不可跨任务复用、不暴露控制面/宿主权限。

> `interactive-browser` 与 `interactive-desktop` 均已进入 Phase 2 产品设计范围。`interactive-browser` 的 Browser-0 功能基线已用运行时证据验证，但 Browser-1（CDP Broker、控制权、故障回收）与 `docs/ui-design-phase2.md` 的 Browser gates 通过后才能标记为 implemented/available；`interactive-desktop` 兼容 profile 同理受 Desktop gates 约束。

---

## UI Track — Cloud Agent 任务工作台

UI 可与 Runtime、Reliability、Sandbox 并行开发，不替代底层架构工作；但它是一等产品能力和可观察性边界。完整前端设计、复用证据、PoC gate 和未决问题见 `docs/ui-design-phase2.md`。

### P-UI-1 开源基座与技术栈

选用 OpenHands Agent Canvas 作为**提取式 UI 上游**：

- 上游主仓固定提交：`OpenHands/OpenHands@d743ebbc459b6d884377836cad51527fa731e763`。
- 复核包：`@openhands/agent-canvas@1.6.1`，MIT。
- 锁定兼容栈：React 19、React Router 7、Zustand、TanStack Query、Monaco、xterm.js、Lucide、Vitest、Playwright。
- 复用：可调整工作台壳、conversation/tool card 表现层、Files、Diff、只读 Terminal、Browser screenshot 外壳、Tabs/Sidebar 和测试基础。
- 不采用：OpenHands Runtime、Agent Server、Socket.IO、store/service、鉴权、Git、MCP、Automation 与 ACP 任务模型。

Agent Canvas 当前 Browser 只渲染 `screenshotSrc`，Terminal 设置 `disableStdin: true`。因此这两个组件只能作为表现层输入，不能被描述为现成交互式 Desktop/Terminal。

### P-UI-2 Adapter 与 Normalized Store

```text
Xirang REST/SSE/Desktop API
          |
Task/Snapshot/Event Adapter
          |
Normalized Xirang UI Store
          |
Timeline / Workspace / Desktop / Artifacts
```

- Adapter 封装创建、snapshot、SSE、取消、产物和 Desktop session/控制命令，不向组件暴露 transport 实例。
- TanStack Query 管理服务端 snapshot/资源查询；Zustand 管理当前任务的规范化实时投影与局部 UI 状态。
- UI store 不是 TaskStore，不生成服务端终态，不持有跨重启权威历史。
- `tool_call_id` 是 Action/Observation 的唯一主关联键；`observation_without_action`、冲突或缺口必须可见。

### P-UI-3 Snapshot/SSE 对账

1. 首次取 snapshot 并记录 `last_event_id`。
2. 以最后已应用事件 ID 建立 SSE，重复事件按 ID+内容去重。
3. 相同 ID 内容冲突或 event ID 缺口触发 resync，不猜测缺失事件。
4. 重连使用最后**成功校验并应用**的 ID；持续失败时可退化 snapshot 轮询，但显示实时连接降级。
5. `task.terminal` 后再次取 snapshot；事件终态与 snapshot 一致后才停止重连。
6. 取消响应、Agent `finish`、Desktop 断流都不得在本地写入平台终态。

### P-UI-4 三层完成状态与模型可见性

工作台顶部和终态卡同时呈现：

- 平台生命周期。
- Agent `finish` 声明。
- verifier 状态。
- provider/model 准入状态与失败层级。
- iterations/tokens/time 预算。
- SSE、Desktop 和网络状态。

`succeeded` + 未配置 verifier 只能显示“平台已收口，未配置验证”，不得显示“结果正确”。

### P-UI-5 Desktop 投影

UI 消费 P-SANDBOX-4 的显示状态、控制状态与 `control_epoch`：

- 只有 `user_control` 解锁输入。
- 接管、归还、断线和过期 epoch 有独立可见状态。
- 重连连接原 Desktop session，不创建第二 Chrome profile。
- Desktop 画面、截图和 DOM 是观察证据，不是 verifier。

### P-UI-6 PoC gates

- **UI-0**：不启动 OpenHands Agent Server 即可运行提取的 UI islands；bundle 不包含 OpenHands Socket.IO/Automation 路径；许可证清单完整。
- **UI-1**：真实 Xirang API 下覆盖创建、六状态、七事件、取消、SSE 重连、产物；重复/乱序/缺口/schema 冲突故障注入可重复。
- **UI-2**：按 `tool_call_id` 完成因果投影，平台/Agent/verifier 三层组合测试完整，四模型失败指纹可区分。
- **Desktop-0/1**：共享 Chrome、接管 epoch、默认拒网、受控出口、故障回收与资源基准通过。

视觉与交互可参考 `调研报告/`，但其中 planning、steering、approval 的可用态不得越过 Experimental Track。

---

## Experimental Track — 逐项用真实模型晋级（默认不实现）

以下能力**降级为独立实验**，各自需要真实场景、假设、指标、进入契约的阈值，逐项晋级，默认不实现。

### P-EXP-PLAN 可观察执行前计划
- 假设：结构化计划以 `plan.proposed`/`plan.revised` 可观察呈现，修订必带原因，不阻塞执行；不改变终态判定（仍由 verifier/产物决定）。
- **强制确认 `awaiting_plan_review` 默认不做**（用户裁定：仅严格受限场景才考虑；本轮未授权强制确认）。
- 指标：计划事件与实际行动一致性、修订原因完整性、无计划时不产生空事件。

### P-EXP-STEER 受控 steering
- **前置：P-RELIABILITY-2 的持久化/命令路由架构设计与原型**（否则强化单控制面耦合，见证据）。
- 假设：steering 在“当前工具结束、下次决策前”生效，不中断运行中命令，取消优先。
- 命令通道：独立幂等 HTTP（`POST /tasks/{id}/steer`）+ SSE 回报 received/applied/rejected；不引入 WebSocket（除非高频交互延迟经测量成为真实瓶颈）。
- 指标：received→applied 迭代延迟、配对率、steer×cancel 竞态终态唯一性、上下文注入不拆 tool call/result 对、token 预算影响。
- 计费：注入 token 计入既有预算，不新增独立预算（除非实验证明必要）。

### P-EXP-CONTEXT 高级上下文（R6，只做测量与 A/B）
**证据**：REPORT 未显示长任务丢失事实；roadmap R6 未触发。**只做测量与 A/B，不直接加摘要压缩**（订正此前草案直接引入摘要）。仅当离线 A/B 证明 prompt-token/P95 收益且不降低产物正确性，才走契约升级。

### P-EXP-HITL Approval / HITL（roadmap，暂不实现）
保留为后半阶段安全实验。契约要素见 spec-phase2。进入前须有确定的真实审批场景（PR 创建/外部消息/发布部署/删除远程资源/授权第三方/高成本不可逆操作）。**用户裁定：暂无确定场景，保留 roadmap。**

### P-EXP-MULTIAGENT / PR / WIKI / PLAYBOOK / MEMORY（roadmap R2/R3/R6）
未满足触发条件，继续留在 roadmap，不打包进任何 Phase 2 阶段编号。

### R9/R10 交互式 Shell / 后台作业
**订正遗漏**：此前完全遗漏。纳入**复杂任务基准**评估——当代表性任务集出现必须交互式 TTY 或长驻进程才能完成的工作流时，再按 roadmap R9/R10 触发条件立项。

---

## P-ARCHIVE 归档与同步方案

- `docs/implementation-plan.md` 已归档为 `docs/archive/implementation-plan-mvp-v1.md`（本轮已执行，纯 rename）。
- `spec.md` / `docs/design.md` 已加“MVP / v1 阶段说明 + Phase 2 链接”（本轮已执行）。
- `sandbox/README.md` 对旧路径的引用已修正为归档路径（本轮已执行）。
- Gate 0 的 P-GATE0-1（`tool_call_id`）获批时，同步修订 `docs/design.md` D6/D10/D16 与 `spec.md` 成功标准的配对描述，并作废前端设计文档的相邻配对方案（§0 晋级规则）。
- `调研报告/` 三份前端设计规范中越过 SOT 的 steering/planning“核心·C 可用”与 approval 层，按实验轨状态同步降级（不标为可用），待各自实验晋级后再更新。

## P-BASELINE 与 MVP 测试基线的关系

Phase 2 实现时，MVP 确定性基线必须持续通过，作为回归护栏：**153 单元 + 85 非 Docker 集成 + 33 Docker 集成，Ruff/format/mypy 干净**（第 0 轮实测；注：`campaign/REPORT.md` §8 记录的 152/mypy 失败为其执笔时状态，`.venv` 已修复、mypy 现通过，REPORT 待同步订正——见证据矩阵）。scripted 模型 × 真实 Docker 的平台语义矩阵 31/31、压力测试 202 任务 0 残留同样作为可无网络重跑的基线。Phase 2 新能力新增独立测试，不修改 MVP 既有断言语义；Gate 0 取代性变更（`tool_call_id`）按晋级规则同步修订对应测试。
