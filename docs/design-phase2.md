# Xirang 技术设计（Phase 2 · 已批准目标契约）

> **状态：Active Target / Approved for Implementation（2026-07-30）。**
>
> 本文件是 Phase 2 已批准目标行为的技术 SSOT。`docs/design.md` 继续记录已实现的 MVP / v1 技术基线；本文件不表示目标能力已经落地。分项开发状态和放行范围见 `docs/spec-phase2.md` §0。
>
> 本文件在 `docs/design.md`（MVP / v1 技术基线，D1–D16）之上定义 Phase 2 目标技术设计。产品语义以 `docs/spec-phase2.md` 为准；两者冲突时先修订 `docs/spec-phase2.md`，再同步本文件。
>
> MVP 的 D16 冻结契约是已实现历史基线。Phase 2 不原地改写它；新增契约以本文件 “P-*” 编号定义，并在实现计划和测试中记录迁移。Phase 2 发布后再统一归档/收敛，不在开发前把 MVP 文档改成未实现行为。
>
> 引用记法：MVP 契约用 `Dxx`，Phase 2 契约用 `Pxx`。
>
> **重写说明（第 2 轮修订）**：本文件已按真实实验证据（`campaign/REPORT.md`）重构。此前把 Phase 2 写成“前端 + planning/steering 扩展”的版本被推翻——真正的 Phase 2 承接的是 campaign 暴露的 Agent Runtime / LLM 兼容 / 完成判定 / 可靠性 / 沙箱扩展问题。后续证据只放行 M11 的轻量 working plan 与 action 边界 steering；计划审批、抢占式/后台 steering 和 HITL 仍留在独立实验轨。

## P1 设计约束与兼容原则

1. **证据驱动**：每项 Phase 2 契约必须指向具体证据（触发条件、失败指纹、基线数字）。`campaign/REPORT.md` 是本地原始材料；可移植的开发 gate 必须落到 `docs/phase2-evidence-matrix.md` 或 M6 脱敏 fixture。无证据的能力留在实验轨或 roadmap。
2. **不回退 MVP 契约**：Phase 2 新增以“在 MVP 契约上追加”为主；确需取代既有 D 条目时按 §0 逐项晋级并同步 `docs/design.md`，不修改既有枚举值语义使 MVP 客户端解析失效。
3. **可观察性优先**：任何新能力先落到事件流成为可回放、可审计的事件，再谈 UI 与自动化。
4. **安全不变量延续**：见 `docs/spec-phase2.md` §1 第 4 条。所有用户命令通道（steering、后续 approval）都是**不可信提案通道**，enforcement point 仍在 ToolDispatcher → SandboxBackend → Docker/OS。verifier 的反馈同样是不可信输入，不得提权。
5. **失败方向公理（fail-closed / fail-open）**：每个组件的失败必须有明确、统一的方向裁决——**涉及安全、凭据、用户数据、终态正确性的失败一律 fail-closed**（未知即拒绝：未知工具、未识别错误类别、判别器缺失、egress 配置缺失、verifier 结果不确定、恢复审计不一致都收口为拒绝/失败，不猜测放行）；**仅涉及非关键外部配置/服务的失败可 fail-open**（如可观察性后端、非关键远程配置不可达时用本地默认，不阻塞核心循环）。核心 Agent 循环与终态判定永远不因外围服务降级被阻塞，也永远不因外围服务降级被放宽安全。该公理是后续每个 gate（M7 重试、M8 verifier、M9 egress、M10 清理）失败分支的统一裁决依据，不逐条重述。
6. **Prompt Cache 稳定性优先**：已准入 Provider（百炼、OpenAI）支持 prompt caching，缓存键对 system prompt 前缀、工具定义顺序和请求头的字节级变化敏感。契约要求：(a) system prompt 分**稳定前缀**（身份、平台安全规则、工具授权语义）与**动态后缀**（任务、项目指令、预算、working plan、steering），A/B 与运行时改动只作用于动态后缀，不在会话/任务内翻转稳定前缀；(b) 工具定义在单次 Run 内**稳定排序并冻结**（绑定 `tool_preset_id + tool_schema_version`），不每轮重排；(c) 影响缓存键的请求字段（如 transport/beta 类开关）在 Run 创建时冻结，运行中不切换（延续 M7R 的 transport 冻结）。缓存失效直接放大 token 成本，也会污染 M7.1 A/B 的 token 归因，因此它同时是成本约束和度量正确性约束。
7. **分项状态**：Gate 0 Trace、Provider/Model Profile、**工具协议与 ACI A/B（M7.1，治本主线）**、Responses Transport（M7R）、供应商侧工具协议纠偏（M7.5，兜底）、任务执行会话（M10）、受限 verifier、公开 Git 工作区来源（M9）、Agent Capability Core（M11）、UI-0/UI-1 进入首批开发；M10 与 M8/M9/M11 共享任务阶段、事件和结果投影，不引入复杂分布式调度前置。M9 必须先通过 clone egress gate。**治本/兜底顺序**：M7.1 用同模型 A/B 定位并修正工具调用兼容性根因（prompt 表述、工具命名与 schema、provider 侧格式），是直接作用于真实成功率的主线；M7.5 只是在根因未能覆盖的供应商 400 拒绝上追加有界纠偏兜底，不得替代 M7.1 的治本地位。文件编辑接口（`read_file/edit_file`/受限 patch）改变默认 preset 仍是 M11 的 gated 实验，不在 M7.1 范围。Browser/Desktop 为已批准但 gated；LLM 摘要与检索、计划审批、抢占式/后台 steering 只允许实验；HITL、服务端 Responses 会话和模型路由继续留 roadmap。

---

## Gate 0 — Trace 与评测基线

Gate 0 补齐调用身份、版本化轨迹和可复现评测 fixture。运行时 verifier 属 Phase 2A，不是 Gate 0 的交付物；两者按 `docs/implementation-plan-v2.md` 分开验收。

### P-GATE0-1 Action/Observation 调用身份

**证据**：`campaign/REPORT.md` §4、§7quater、§11 第 3 项——`agent.action` 事件当前不含 `tool_call_id`（见 `backend/xirang/contracts/events.py` `AgentActionPayload`），campaign 只能证明 Observation ID 非空/唯一/数量匹配，**无法证明"有且只有一个同 ID Observation"**，也不支持并行调用、恢复、事件插入。D6/D10 已规定同一 tool_call_id 的 Action↔Observation 配对，但 action payload 侧尚未携带该 ID——本契约变更的目标是补齐 D6/D10 已假定的 action 端 ID 字段。

**契约变更（在 action 事件补齐 D6/D10 已假定的 tool_call_id）**：

- `AgentActionPayload` 以向后兼容方式追加 `tool_call_id: str | null` 与 `provider_tool_call_id: str | null`。前者由平台生成并保证任务内唯一，是事件因果键；后者原样保留供应商 ID，仅用于构造供应商要求的 tool result。无 tool call 的纠偏事件两者均为 `null`。
- 供应商 ID 缺失、空值或在同一 assistant 响应内重复时，不得执行工具，也不得伪造可回填的供应商 ID：平台仍为每个候选生成唯一 ID 并记录 Action/错误 Observation，随后按 `provider_protocol_error` 失败收口，不再调用 LLM。供应商 ID 只是在不同轮次重复时可以原样保留，由平台 ID 消除事件歧义。
- 每个非空 `tool_call_id` 必须有且只有一个同 ID `tool.observation`。`finish` 未配置 verifier 时产生 `finish_accepted` Observation；配置 verifier 时产生该候选快照的验证 Observation。无 tool call 的纠偏事件不生成 Observation。
- Action 与 Observation 通过 `tool_call_id` **显式关联**，不再依赖事件相邻顺序；事件顺序只用于回放，不作为因果键。
- 这是对 OpenAI / Anthropic 官方工具协议的对齐（工具请求与结果通过调用 ID 关联）。
- **迁移**：MVP payload 没有该字段，Phase 2 客户端必须容忍 `null`/缺失；Phase 2 实现和新事件 fixture 必须按 ID 配对。历史 MVP 文档不原地改写。

### P-VERIFY Phase 2A 受限 verifier（区分平台终态 / Agent 声明 / 产物验证）

**证据**：`campaign/REPORT.md` §4、§7quater §379——`gpt-oss-120b` 出现 `succeeded 但 correct=False`（声明提及 2 条 < 权威 4 条）；`succeeded` 可能对应错误产物。MVP 只靠 UI 提示"成功≠正确"，未在系统内解决 Agent 过早 `finish`。当前 campaign verifier 仅覆盖 pytest 退出码 + SHA-256 + TODO 计数，属于单一维度的"对错判定"，缺乏分层、多轴和过程诊断能力。

**用户裁定（已确认）**：允许 verifier 在验证失败后以结构化反馈继续驱动 Agent 纠偏，但**严格受限**。

**目标契约**：

#### P-VERIFY-1 分层验证策略

verifier 不应一视同仁地运行所有检查。引入四级分层，按成本和粒度递增：

| 层级 | 延迟目标 | 内容 | 失败行为 |
|------|---------|------|---------|
| **L0 · 结构检查** | P95 < 5s | `code-repair` 对新增/修改的 `.py` 文件用受信 runner 做 `ast.parse`；`artifact` 检查显式相对路径存在。第一版不接收通用 schema | 阻断后续层级，立即反馈 |
| **L1 · 语义断言** | P95 < 60s | **测试套件实跑**：pytest 退出码 + 初始工作区 `protected_paths` SHA-256 未改；**内容断言**：文件存在/SHA-256/有上限的精确文本；**diff 分析**：变更范围是否在 `expected_change_scope` 内 | 结构化反馈给 Agent |
| **L2 · 深度分析** | P95 < 5min | 静态分析（lint、类型检查、安全扫描——工具须是语言感知的）；性能基准回归（若任务声明基线）；集成/端到端测试；跨任务一致性校验 | 记录诊断，不强制阻断（可配置） |
| **L3 · 人工复核信号** | — | 生成人类可读的变更摘要；标记高风险变更（安全敏感路径、核心模块变更）；提供"建议人工复核"信号 | 不阻止自动收口，仅发事件 |

**设计约束**：
- 时间目标为 **P95 上限**，非精确截止。单次超时不触发降级，连续 P95 漂移才调整分层。
- L0 的 Python 语法检查只覆盖相对初始快照新增或修改的 `.py` 文件；删除文件和非 Python 文件不由该 step 猜测语义。第一版 API 不接收 JSON/YAML/TOML Schema。
- L1 中的 diff-analyzer 仅在任务声明了 `expected_change_scope`（允许修改的文件列表）时生效；未声明时跳过此检查。
- L0 失败 → 短路，不执行 L1/L2（节省资源与 Agent 纠偏成本）。
- L1/L2 同层 verifier 可并行运行，各自有独立超时与资源限额。
- L3 不进入自动纠偏循环——即使 L3 发出高危信号，若 L0/L1 通过，任务仍可正常收口，但事件流必须携带 L3 信号供用户决策。
- 第二轮首批只实现 L0 + L1。L2/L3 不预建插件或事件，待真实需求触发后再扩展。

#### P-VERIFY-2 多轴验证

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

第二轮首批覆盖**正确性**；任务声明 `expected_change_scope` 时同时覆盖**变更可控性**。质量门禁不在首批注册，避免没有需求时制造空扩展点。

#### P-VERIFY-3 精细化反馈结构

纠偏反馈不能仅告知“你错了”。pytest runner 使用内置 `--junitxml` 生成机器可读结果，再用 XML 解析器提取 test/file/line/message；人类日志只作截断后的诊断附件，不用正则解析终端文本生成核心判定。

```text
粗糙反馈（不可接受）：
  "验证失败：pytest 退出码=1，2 个测试失败"

精细反馈（第一版目标，字段来自 JUnit XML、退出码和工作区 diff）：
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
- 失败字段直接来自 JUnit XML；缺失字段保持 `null`，不得从堆栈文本猜测。
- `changed_files` 和 `unchanged_files_sha256` 来自对产物工作区的 diff 分析（对比初始工作区快照），帮助 Agent 判断变更范围是否符合预期。
- **禁止在 verifier 输出中嵌入 LLM 推断**（如"可能未生效"、"建议修改 X"）。verifier 的职责是报告事实，不是诊断根因。根因分析留给 Agent 自身（它拥有完整上下文和推理能力）。
- 若未来需要智能诊断，以独立 L3 信号（`diagnostic_hint` 事件，显式标注 `source=llm` 与 `confidence`）附加到事件流，不与 verifier 核心输出耦合。

#### P-VERIFY-4 最小 Verifier Pipeline

任务只声明受支持的 profile 与断言，平台据此构造固定 pipeline；首批不接受用户自定义 step 或任意命令。

```text
Verifier Pipeline 示例（代码修复任务）：
  L0: python-syntax-check → 新增/修改的 .py 文件语法合法吗？
  L1: pytest-runner     → 测试通过？SHA-256 未改？
  L1: diff-analyzer     → 变更在 expected_change_scope 内？

Pipeline 特性：
  - 短路：L0 失败则不再跑 L1
  - 顺序：首批顺序执行，避免并行写入/聚合竞态
  - 独立预算：每个 verifier 有独立的超时/资源限额
  - 固定构造：profile 决定 step；`expected_change_scope` 存在时加入 diff-analyzer
  - 故障模式：verifier 超时或崩溃 → 标记为 `verifier_error`，允许一次平台级重试；仍失败则整个 pipeline 为 `error`
  - 结果聚合：所有已声明且适用的 verifier 均 `passed` 才能通过；任一 `failed` 则整体 `failed`；任一最终 `verifier_error` 则整体 `error`
  - 无跳过：首批 pipeline 在入队前验证前置条件；运行时缺失按 `error`，不产生成功性 skipped
```

代码修复第一版 pipeline 为 `[L0: python-syntax-check, L1: pytest-runner, L1: diff-analyzer?]`；`diff-analyzer` 仅在声明 `expected_change_scope` 时启用。artifact pipeline 为 `[L0/L1: artifact-assertion]`，只处理显式存在性/SHA-256/精确文本断言。首批顺序执行，不预建并行调度。

#### P-VERIFY-5 执行过程分析（延期，不参与首批）

除产物验证外，平台应支持对 Agent **执行过程**的事后分析。这与 verifier pipeline **分离**——过程分析在任务终态后离线运行，输出分析报告，不产生 `verification` 事件，不参与纠偏循环。

**分离原因**：
- 过程分析涉及的指标（效率、资源利用、行为模式）依赖完整事件历史和统计基线，计算成本远高于 L0/L1 verifier。
- "有效产出"、"超常规行为"等概念需要跨任务统计分布才能定义合理阈值，无法在单任务实时运行中判定。
- 将过程分析耦合进 verifier pipeline 会拖慢纠偏反馈延迟（Verifier 的 P-VERIFY-6“时效性”要求）。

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

**实施策略**：`ExecutionAnalysis` 整体延期，不进入第二轮首批。先让 verifier 的确定性、隔离性和失败关闭跑通，再根据真实轨迹决定是否建设离线分析。

#### P-VERIFY-6 Verifier 自身可靠性

verifier 本身是运行在隔离沙箱中的代码，其可靠性必须得到保证：

| 属性 | 含义 | 校验方式 |
|------|------|---------|
| 确定性 | 同一产物两次运行 verifier 结果一致 | 回归测试；若 verifier 包含非确定性组件（如 LLM），必须显式声明并降级为 L3 信号 |
| 幂等性 | 同一任务的同一快照，重跑 verifier 产生相同的 `passed/failed` 判定和等价的 failure 输出（时间戳、耗时字段允许差异） | 集成测试：对固定 fixture 产物连跑 3 次，断言 `passed` 一致、failures 数组深度相等 |
| 隔离性 | verifier 不会被 Agent 产物污染或逃逸 | 独立沙箱运行，无共享文件系统，网络关闭 |
| 时效性 | verifier 执行时间可预测 | 每层有独立超时，超时后视为 `verifier_error`，不作为 `passed` 或 `failed` |
| 可调试性 | 能区分“产物有问题”和“verifier 自身坏了” | `verification.completed.outcome=failed` 与 `outcome=error` 明确分离；error 携带截断后的超时/资源/沙箱诊断 |
| 版本兼容性 | verifier 升级后，历史基线可复现 | verifier 版本纳入版本化轨迹（P-GATE0-3），已归档基线的 verifier 版本保持可用 |

#### P-VERIFY-7 任务类型与 Verifier 映射

下表记录长期候选映射。第二轮首批只开放 `code-repair` 与 `artifact`，用户不能覆盖 pipeline：

| 任务类型 | 预置 Verifier Pipeline | 各 Verifier 前置条件 |
|---------|----------------------|---------------------|
| 代码修复 | `[python-syntax-check, pytest-runner, diff-analyzer?]` | 要求初始工作区、可发现测试和非空 `protected_paths`；声明 `expected_change_scope` 时加入 diff-analyzer |
| 文件生成 | `[artifact-assertion]` | 要求非空 `expected_artifacts`；每项至少包含路径，SHA-256/有上限精确文本可选；只给路径表示存在性断言 |
| 数据分析 | `[schema-check, numeric-range]` | `numeric-range` 要求任务声明 `expected_range`（字段名 + 最小值/最大值）；`reproducibility` 暂不进入第一版（需要多次运行对比，成本高） |
| 配置修改 | `[schema-check, diff-analyzer]` | `diff-analyzer` 要求任务声明 `expected_change_scope`（允许修改的文件列表） |
| 文档生成 | `[format-check]` | `link-validity` 暂不进入第一版（需要网络出口，依赖 R4 受控网络就绪） |
| 重构 | `[pytest-runner, diff-analyzer]` | `pytest-runner` 要求工作区含测试套件（前后行为对比）；`behavioral-equivalence` 暂不进入第一版（需要多次运行 + 结果 diff，实现复杂度高） |
| 通用（默认） | 不注册 | 第一版不自动推断 verifier；未显式声明时沿用 MVP 收口语义 |
| 自定义 | 延期 | 首批不允许用户选择任意 step 或命令 |

**前置条件执行规则**：
- API 在入队前检查 profile 的静态前置条件，缺失则返回 `invalid_request`。
- 只能在运行时发现的前置条件缺失使 pipeline 为 `error`，不得跳过后成功收口。
- 前置条件检查本身计入 verifier L0（语法结构层），失败延迟 < 1s。

第二轮首批只实现**代码修复**和**显式断言的通用任务**两个 profile。其余表项是后续候选，不要求首批注册空实现；`reproducibility`、`link-validity`、`behavioral-equivalence` 不实现。

---

#### 通用约束（继承上述所有子条款）

- **三层结果分离**（不新增 `TaskStatus`）：平台终态、Agent `finish` 声明、`verification` 结果分别保存和展示。
- **事件**：新增 `verification.started` 与 `verification.completed`。完成事件至少携带 `attempt`、`candidate_digest`、`pipeline_id`、`pipeline_version`、`outcome`（`passed|failed|error`）、逐 step 结果、耗时和截断后的结构化摘要。任务快照增加同结构的最新 `verification` 投影。
- **终止原因**：新增 `verification_failed` 和 `verification_error`。前者表示产物确定未通过且纠偏耗尽；后者表示验证基础设施无法给出确定结论。两者均映射公开状态 `failed`，不新增公开状态。
- **稳定候选**：`finish` 后由 WorkspaceStore 冻结只读候选快照并计算 digest，再复制到独立 verifier 沙箱；原任务工作区在验证期间不执行工具。失败后恢复 Agent 循环，下一次 `finish` 产生新 digest；通过时最终 `workspace.zip` 必须从该已验证候选生成，不能重新导出一个未绑定 digest 的工作区。
- **工具协议闭合**：每个 `finish.tool_call_id` 产生一个 `tool.observation`。通过/未配置时 Observation 为 `ok`；验证失败或基础设施错误为 `error`。只有确定的验证失败可作为下一轮 LLM 的结构化反馈，`verification_error` 不要求 Agent 修复平台故障。
- **受限纠偏**：默认 `max_verify_retries=1`、`verify_retry_token_cap=20_000`；纠偏同时计入原任务迭代/token/墙钟预算，并继续受 dead-loop 指纹约束。独立纠偏次数/token cap 耗尽且最后结果为确定失败时收口 `failed/verification_failed`；原任务 iteration/token/time 预算先耗尽时仍按对应 `limit_exceeded` 原因收口。
- **失败关闭**：只有所有适用 step 都通过时整体通过；`failed`、`error`、全部 skipped 或结果缺失都不能成功收口。verifier 基础设施允许一次不消耗 LLM 预算的平台级重试，仍错误则 `failed/verification_error`。
- **默认关闭 / 显式启用**：未声明 verifier 的任务保持 MVP 收口语义，但仍为 `finish` 生成同 ID 的接受 Observation。
- **隔离**：verifier 在独立、网络关闭、无凭据、资源受限的沙箱中运行，绝不在控制面宿主执行 Agent 产物代码；验证副本产生的缓存或修改不得回写候选快照。

### P-TASK 任务输入 / 输出契约（P-VERIFY 的上游）

**职责**：P-VERIFY 定义验证行为，本节统一定义任务如何提交工作区来源和 `verification` 声明，避免在 API、verifier 与 UI 中出现三套字段。产品语义见 `docs/spec-phase2.md` §12。

#### P-TASK-1 输入契约

`POST /tasks` 保持 multipart，请求在现有 `task` + 可选 `workspace` 之上增加两个可选 JSON form 字段：

- **`workspace_source`**：当前只注册 `{"type":"git","url":"...","ref":null,"depth":1}`；与上传 `workspace` 互斥。未提供两者时为空工作区，上传 ZIP 继续走既有路径。
- **`verification`**：直接使用 P-VERIFY 的 `code-repair` 或 `artifact` schema，不再增加 `acceptance.verifier`、独立 `expected_content` 等别名。精确文本位于 `expected_artifacts[].content_equals`。
- **`environment`**：只记录为 Deferred 方向，第一版 API 不接受空占位字段。

校验规则：
- 声明块全部可选；缺省行为与 MVP 完全一致，不破坏既有契约。
- API 在入队前做静态校验（workspace 与 source 同时提供、未知 verifier profile、profile 前置条件缺失、路径越出工作区、`git` 来源格式非法）→ `invalid_request`，复用 P-VERIFY 既有的前置条件执行规则。
- 声明字段是**不可信任务输入**：只能收窄验收范围，不能提权、不能改平台安全策略、不能引用工作区外路径（延续「工作区内 `SPEC.md`/`WORKFLOW.md` 属不可信输入」原则）。
- 第一版 `git` 只接受公开匿名 HTTPS URL；拒绝 userinfo、query、fragment、IP literal、非 443 端口、非 allowlist 主机以及 `file://`、`ssh://`、git/scp 风格地址。`ref` 只接受完整 commit ID 或通过 `git check-ref-format` 的单一 branch/tag 名，`depth` 范围为 1–50。

#### P-TASK-1A M9 Git 获取边界

```text
Control Plane
  -> GitFetchBackend
  -> ephemeral non-root fetch sandbox
  -> internal-only Docker network
  -> configured HTTPS egress proxy
  -> allowlisted public Git host

main task sandbox: network=none
verifier sandbox:  network=none
```

- **禁止宿主 clone**：控制面只编排 fetch 沙箱和搬运已校验的工作树，不在宿主执行 Git，也不把网络临时开放给主任务沙箱。
- **出口失败关闭**：部署必须同时配置 Git HTTPS proxy 和非空的精确主机 allowlist。缺少配置时，带 `workspace_source=git` 的请求在入队前返回 `503 workspace_source_unavailable`；ZIP/空工作区不受影响。出口代理必须在每次连接和重定向后重新解析目标并拒绝 loopback、link-local、RFC1918、保留地址、云元数据地址和 DNS rebinding；fetch 沙箱没有绕过代理的默认路由。
- **fetch 沙箱**：镜像按 digest 固定，非 root、只读根、capabilities 全删、无控制面/LLM/仓库凭据，独立 CPU/内存/PID/磁盘/输出/墙钟上限。取消、超时、进程崩溃和控制面关闭都进入与任务沙箱相同的幂等清理与重试账本。
- **Git 进程**：使用 argv 调用，不经过 shell；隔离 HOME/system/global config 和 template，禁 hooks、submodule、LFS smudge 与交互式凭据提示，不获取 tags。用户输入不得成为 refspec 或命令选项。
- **资源边界**：网络传输和 clone 墙钟均有硬上限；checkout 后重新应用 D7 的文件数、总字节、单文件与路径校验，第一版拒绝 symlink。任何超限或来源获取失败在任务启动前收口为 `failed/workspace_error`，不得调用 LLM。
- **`.git` 边界**：clone 后的 `.git` 可随工作树注入主任务沙箱，供 Agent 做本地 `status/diff`；它是不可信任务数据，不参与平台初始/候选 digest、protected path 判断或结构化 diff。复制到 verifier 和导出最终 `workspace.zip` 前必须剥离 `.git`，并有路径穿越/替换竞态测试。
- **可观察性**：事件和日志只记录 source 类型、规范化 host、阶段、耗时、字节数和错误类别，不记录 URL userinfo/header/proxy 凭据。Git 获取发生在 `task.started` 与首个 LLM 调用之前；取消仍优先于工作区错误。
- **私有仓库**：凭据代理、SSH、token 和私有 Git host 不属于 M9，继续由 roadmap R4 晋级；不得借 M9 环境变量把长期凭据注入 fetch 或主任务沙箱。

API 错误表在 MVP D16 基础上增量增加：

| HTTP | code | 场景 |
|---|---|---|
| 503 | `workspace_source_unavailable` | 请求了已批准的 Git source，但当前部署未配置通过 M9-0 的 proxy/allowlist |

输入本身非法仍使用 `400 invalid_request`；请求已入队后的 clone、checkout、资源校验或清理失败进入任务终态，不折叠成同步 503。

#### P-TASK-2 输出契约

产物在现有 ZIP 之上可补充**结构化产出投影**：

- 变更摘要（文件数、增删行数）、文件清单与 SHA-256、测试结果摘要。
- 事件与快照复用 P-VERIFY 的截断约束：不把完整测试输出或潜在敏感文件内容无界写入事件。
- 最终文件 manifest 与初始/候选变更摘要可复用 M8 的可信 snapshot/diff 原语，并由 M10 持久绑定到 Execution Session，不依赖 Agent 可写 `.git`。完整文本 diff 还需要大小、二进制、敏感内容和读取 API 契约；逐行动 history、回退和任意中间点 checkpoint 继续留 roadmap。
- 敏感数据边界延续 P-SANDBOX：浏览器 profile、凭据、控制 token 不进入产物导出。

**范围**：`verification` 进入 M8 首批；`workspace_source=git` 进入 M9 首批，但 M9-0 必须先关闭上述 clone egress gate；`environment`、完整文本 diff 与逐行动 history 不进入首批。

### P-GATE0-3 轨迹指标、基线与版本化（R11 提升为 Gate）

**证据**：`docs/roadmap.md` R11 触发条件“比较不同 harness/模型版本”**已触发**（campaign 已在比较 4 模型 × harness）。REPORT.md §11 第 2 项定义了 Stage 2 gate 的量化门槛。

**目标契约**：

- **版本化轨迹**：每条任务轨迹记录 `system_prompt_version`、`harness_version`、`tool_schema_version`、`provider`、`model`、`provider_profile_id`、`llm_transport`、`transport_schema_version`，进入 matrix.json 与可查询快照，使 A/B 可归因（解决 REPORT §7quater “prompt 因果未拆分”）。
- **Gate 指标**（延续 `前沿技术深度调研-落实.md` §4.4）：客观正确率、终态唯一率、SSE 完整率、Action/Observation 按 ID 配对率、容器残留率、token（prompt/completion）、墙钟 P50/P95、重试次数、429 比例。
- **Stage 2 准入门槛**（REPORT §11）：≥3 个多步代码任务，每候选模型 ≥5 次独立重复，客观正确率 ≥80%，终态唯一/SSE 完整/配对率 100%，最终容器残留 0，每个失败有可分类 termination reason。
- **verifier 强化基线固化**：pytest 独立沙箱实跑 + 测试文件 SHA-256；TODO 按权威清单核对完整路径+文本+数量；并发逐任务唯一产物校验（REPORT §7quater）。旧的假阳性断言（子串匹配、同行匹配）不作为准入数字。

---

## Phase 2A — Agent Runtime & LLM（Gate 0 之上的第一批产品能力）

对应 REPORT.md 最强证据集：模型/供应商工具调用兼容性差异（同平台下 20b/120b/llama/qwen 客观正确率 40%/0%/0%/达标）。这是当前最影响真实成功率的层，优先于任何前端或 planning。

### P-RUNTIME-1 工具协议与 Agent-Computer Interface A/B（M7.1，Approved / Build now，治本主线）

**证据**：REPORT §5.1/§5bis/§7bis——`gpt-oss-20b` 幻觉 `apply_patch` heredoc 破坏 JSON（8/8 pytest 失败）；`gpt-oss-120b` 幻觉工具 `commentary`、畸形工具名 `name=finish`；`llama-3.3-70b` 输出 `<function=...>` 文本格式。2026-07-30 五模型复测进一步定位：25 次重复中 13 次失败，13/13 全为供应商侧 400 工具协议拒绝（`docs/phase2-evidence-matrix.md` §3.1/§3.2）。system prompt 已从 1.0.0 升 1.1.0（明确工具名、禁 `apply_patch`），但 **prompt 因果未用 A/B 拆分**（§7 缺口“prompt 因果未拆分”“prompt 1.1 收益未单独证明”）。工具接口本身显著影响软件任务表现有 SWE-agent ACI 研究支撑（证据矩阵登记为多源，E-HARNESS-001）。

**状态订正（本轮）**：本条此前标为 Experimental 且不进首批。但它是**唯一同时具备论文证据（SWE-agent ACI）与四模型真实实测双重指向的根因干预**，直接作用于当前最影响真实成功率的层。按“证据优先 + 先解决成功率”，本条提升为 **Approved / Build now**，作为 Phase 2A 的**治本主线（M7.1）**，排序先于 M7.5 供应商侧兜底纠偏。M7.5 只在 M7.1 无法覆盖的残余供应商 400 拒绝上追加有界纠偏，不替代本条。

**范围界定**：M7.1 的 A/B 只允许改动“不改变平台安全、预算、终态和工具授权语义”的因子——system prompt 表述、工具命名与 schema、provider 侧请求格式。**文件编辑工具（`read_file/edit_file`/受限 patch）改变默认 preset 仍是 M11 的 gated 实验**（P-AGENT-CORE-6A），不在 M7.1 首批；M7.1 可复用 M11 的 `tool_preset_id + tool_schema_version` 冻结机制记录实验维度，但 M7.1 先落地的是 bash-only 内部的 prompt/命名/schema/格式 A/B。

**设计对象（A/B，不预设结论）**：

- system prompt 表述（工具用法、禁伪工具标记）；
- 工具命名与 schema（比较 `bash-only` 与 `bash + read_file/edit_file` 或受限 `patch`；文件编辑候选必须带最近读取 digest、唯一旧内容匹配、workspace 路径和 symlink/越界保护——该候选归 M11 gated 实验执行，不在 M7.1 默认路径）；
- provider 侧格式兼容（strict/tool_choice 组合对不同端点的接受度）。
- 参考 SWE-agent ACI 研究：Agent-Computer Interface 本身显著影响软件任务表现（证据矩阵登记为多源）。
- **方法**：同模型、同负载、只变一个因子，走 P-GATE0-3 版本化轨迹归因。首批只允许把经 A/B 证明有正向收益且不回退 verified baseline 正确率的因子写成默认；无 A/B 数据前不把任一 prompt/工具改动写成契约。
- **Prompt Cache 受控变量（延续 P1 第 6 条）**：A/B 因子必须落在 system prompt 的**动态后缀**或集中的工具 schema 块，稳定前缀（身份、平台安全规则、工具授权语义）与工具排序在整个 A/B 期间冻结。否则每改一个因子就整段缓存失效，不同因子的 token 成本不可比，污染下条"tokens 归因"门槛。token 度量必须区分 `cache_creation` 与 `cache_read`（或供应商等价字段），不能只报总 token。
- **交付门槛**：至少覆盖百炼 `qwen3.7-flash`（verified baseline）与 Groq 三实验模型；对每个改动因子给出 before/after 客观 verifier 正确率、供应商 400 协议拒绝率、tokens（区分缓存创建/命中）与墙钟，按错误类别分开统计。收益为零的因子不写入默认，但必须如实记录。

### P-RUNTIME-2 完成判定接入

P-VERIFY 在此落地为 runtime 行为：`finish` → 冻结候选 → verifier → （确定失败且未达上限）结构化反馈纠偏 → 收口。取消优先；预算耗尽按既有 `limit_exceeded` 收口；验证失败与验证基础设施错误按 P-VERIFY 的冻结映射收口。

### P-RUNTIME-3 错误反馈质量（M7.5，Approved / Build now，M7.1 的兜底）

**证据**：REPORT §7——平台已把 400/401/429/404 正确分类为领域错误并干净收口（77/77）。**2026-07-30 用 M7 profile 的五模型复测**（多步 pytest 修复任务 × 5 次重复，Groq 加 30s 节流）进一步定位：25 次重复中 13 次失败，**13/13 全部是供应商侧 400 工具协议拒绝**，且平台给 Agent 的纠偏机会为 **0 次**（`gpt-oss-120b` 0/5 与 `llama-3.3-70b` 0/5 全部由此产生；`qwen3.7-flash` 与 `ling-3.0-flash:free` 均 5/5）。

**状态订正**：本条此前标为“实验轨”，与 `docs/spec-phase2.md` §6 已承诺的“工具错误结构化反馈”冲突。按治理规则以产品规格为准，本条提升为 **Approved / Build now**，范围严格限于下述两类来源的可纠偏性，**不重做错误分类**，也不放宽平台本地校验。

**与 M7.1 的从属关系**：M7.5 是 M7.1 治本主线的**兜底**，不是替代。真实成功率的根因是工具调用兼容性，应优先由 M7.1 的 prompt/命名/schema/格式 A/B 消除；M7.5 只在 M7.1 已尽力后仍出现的供应商 400 拒绝上，把“直接终止”改为有界结构化纠偏。**M7.5 的收益天然受 M7.1 影响**：若 M7.1 已把某模型的 400 拒绝率降到接近 0，M7.5 在该模型上收益趋零，这是预期结果而非缺陷；两者度量必须分列，不得用 M7.5 的兜底数字掩盖 M7.1 的治本效果或反之。

**目标契约**：

- **两类来源分别处理**：
  - **平台本地校验拒绝**（JSON 非法、schema 不符、未知工具名）：延续 D6 规则 3/4/5 与 Gate 0 语义——同 `tool_call_id` 的错误 Observation + 继续循环。本条不改变该路径。
  - **供应商侧拒绝**（HTTP 400 工具协议错误，供应商未返回 assistant 消息）：不得直接终止任务。适配器必须保留供应商结构化拒绝详情（错误码、原因、被拒绝的原始生成片段），Agent Loop 把它作为**有界 user 角色纠偏消息**注入下一轮，复用 Gate 0 的“无 tool call 纠偏事件”槽位：`agent.action` 的两个调用 ID 均为 `null`，不生成 Observation。
- **判别器与失败关闭**：只有能从供应商响应中判定“工具协议错误”（如 `code=tool_use_failed`）时才进入纠偏路径；判别器缺失、认证/权限、限流和未识别错误一律沿用 M7 的类别与既有 `llm_error` 收口，不猜测。
- **预算**：新增独立上限 `tool_protocol_max_corrections`（§9 默认 2）。被拒绝的请求无 usage，`iterations` 不递增，因此迭代/token 预算无法约束该循环；墙钟预算与取消优先继续生效，上限耗尽后按既有 `llm_error` 终止，**不新增公开状态或终止原因**。
- **可观察**：纠偏轮次进入事件流，携带截断后的供应商错误码与原因；不得把完整 `failed_generation` 无界写入事件（延续 P-VERIFY 的截断约束）。
- **度量**：用与证据同构的五模型 × 5 次重复对比纠偏前后成功率，并按错误类别分开统计。收益为零的模型不构成回退理由，但必须如实记录。

### P-PROVIDER Provider / Model Profile（正式设计对象）

**证据**：REPORT §7/§7bis——当前配置是单组全局布尔能力开关（`backend/xirang/config.py` `llm_send_strict`/`llm_send_parallel_tool_calls`/`llm_send_store`），适配器只有单一 Chat Completions 路径（`backend/xirang/llm/adapter.py`）。四个模型能力/兼容性悬殊，单组全局开关无法表达“按模型准入”。2026-07-30 官方文档复核进一步确认 OpenAI、Groq、百炼和 OpenRouter 均提供 Responses 端点，但状态与字段能力不同；对应 roadmap **R7 的 Profile 与基础 transport 部分已触发**，证据见 `docs/phase2-evidence-matrix.md` §3.4。

**目标契约（解决已证明的问题，不引入 LiteLLM / 复杂路由）**：

- `ProviderProfile`：稳定 ID、base URL 模式、鉴权方式引用、`supported_transports`、`default_transport`、Responses 是否发送 `store: false`、端点能力（strict、parallel tool calls、usage、tool_choice）和按错误类别区分的重试策略。API Key 仍只来自控制面环境，不进入 profile 序列化、事件或日志。
- `ModelProfile`：模型名、所属 provider、准入状态（**已验证基线 / 实验 / 不兼容**）、已验证场景集、已知失败指纹、证据时间、harness/tool schema 版本、已验证 `tool_preset_id` 和推荐标记。模型别名可能漂移，准入结论必须绑定测试时间与轨迹版本，不能宣称永久能力。
- **准入清单（用户裁定，已确认）**：百炼 `qwen3.7-flash` 在 2026-07-26 的固定 campaign/harness 基线上标 `已验证基线`（Stage 2 gate 达标：pytest 10/10 真实退出码 + 测试文件未改、TODO 5/5、并发 3/3）；Groq `gpt-oss-20b`/`gpt-oss-120b`/`llama-3.3-70b` 标 `实验`。准入状态变更须有 verifier 强化证据。
- **首批装配**：composition root 从启动配置解析一个活动 `ProviderProfile + ModelProfile + LLMTransport` 并注入全部 Worker。任务快照记录该解析结果，但 `POST /tasks` 不增加逐任务 provider/model/transport 选择字段。多 profile 注册表是能力描述，不是自动路由器。
- **429 与模型错误分离**：profile 显式区分供应商负载边界（可重试、可节流缓解）与模型能力/契约不兼容（重试无用），避免把 429 当模型能力（REPORT §7quater 明确要求）。
- **重试退避与并发反放大**：Xirang 是 `max_concurrent_tasks` 并发平台，多个任务同时撞 429 会同步退避、同步重试，形成 thundering herd。重试策略必须：(a) 供应商返回 `Retry-After`（或等价）时**优先遵守服务器指令**，而非纯 `base_delay * 2^attempt`；(b) 指数退避叠加**随机抖动（jitter）**，避免并发任务重试对齐；(c) 退避等待继续计入全局墙钟预算，取消优先。这些是对现有 `RetryPolicy` 的增量，不改变错误分类，不引入无限重试（与墙钟硬预算冲突的 UNATTENDED 无限重试明确不采用）。
- **上下文溢出单列分类**：供应商返回的 `context_length_exceeded` / prompt-too-long 类 400 **不得**被归入工具协议错误路径（那会把可恢复的上下文压力直接判死为 `llm_error`）。它必须单独识别为上下文容量错误：优先触发 M11 的确定性冷凝（P-AGENT-CORE-3A）后以相同不可变输入重试一次；冷凝后仍超限则按既有 `limit_exceeded` 语义收口，不伪装成模型能力失败。判别不到明确标识时按 fail-closed 收口，不猜测重试。
- **不做**：LiteLLM、自动多模型路由、自动降级——这些进实验轨/roadmap R7，先解决“按模型准入 + 能力声明”这一已证明的问题。

---

### P-LLM-TRANSPORT Chat Completions / Responses（M7R，Approved / Build now）

**目标**：在不改变 Agent Loop、EventLog、预算和工具执行产品语义的前提下，为已准入 Provider 增加 Responses transport。M7R 是一个小型协议适配层，不是通用模型网关，也不引入运行中路由。

#### P-LLM-TRANSPORT-1 选择与冻结

- 新增 `LLMTransport = chat_completions | responses`。启动配置可显式选择 transport；未显式选择时使用活动 Provider Profile 的 `default_transport`。为保持现有部署行为，首批内置 profile 默认仍为 `chat_completions`，选择 `responses` 必须显式配置。
- composition root 在接受任务前验证活动 transport 属于 `supported_transports`；不支持则启动失败关闭，不发送探测请求，不静默回退。通用 `openai-compat` profile 默认只声明 `chat_completions`；只有建立独立 profile 并通过准入 gate 后才能放行 Responses。
- Run / Execution Session 创建时冻结 `provider_profile_id + model + llm_transport + transport_schema_version`。同一次逻辑调用的有限重试复用相同 Model View Snapshot、transport 与序列化请求；运行中收到 400、404、超时或协议错误不得改发另一端点。
- `RunMetadata`、`ProviderProfileProjection`、Task snapshot 与版本化 trace 以向后兼容字段公开 transport 和 transport schema 版本，不公开 base URL、请求 Header 或凭据。

#### P-LLM-TRANSPORT-2 内部调用契约

- `AgentRunner` 不消费 OpenAI SDK 的 Chat message 或 Responses output 对象。LLM 端口归一化为平台内部调用契约：请求由 `instructions + Model View typed transactions + tools` 构成；结果至少包含 `output_text`、零个或多个规范化 tool call（`provider_call_id/name/arguments`）、usage、transport、可选 `provider_response_id` 与下一轮所需的 provider replay items。
- provider replay items 只是某个权威 EventLog 事务的 transport 附件，用于无损构造下一次请求；它不能成为第二套独立历史，不能改写平台 Action/Observation，也不能脱离 EventLog 单独决定恢复结果。M10 持久化时必须与事务、事件高水位和 transport schema 版本绑定。
- `OpenAIChatAdapter` 负责 Chat message 与内部事务之间的序列化；`OpenAIResponsesAdapter` 负责 Responses typed Items。两者必须返回同一内部 `LLMResult`，错误分类与重试继续复用 P-PROVIDER，不在 Agent Loop 中增加 `if responses` 分支。

#### P-LLM-TRANSPORT-3 Responses 序列化

- 请求使用 `/responses` 的 `input` typed Items；Chat 的 externally tagged function schema 与 Responses 的 internally tagged function schema 使用各自 serializer，不能复用同一原始 request dict。首版沿用一次返回一个逻辑 generation、平台每轮至多一个行动的既有约束。
- 响应从 `response.output` 解析 `message`、`function_call` 及继续推理所需的其他返回 Items；所有返回 Items 按原顺序挂接到当前模型事务。`response.output_text` 只作为文本便利投影，不能代替 typed output 解析。
- `function_call.call_id` 原样进入 `provider_tool_call_id`，平台继续生成任务内唯一 `tc_N`。工具完成后 serializer 生成 `function_call_output`，其 `call_id` 必须使用供应商 ID；事件 Action/Observation 仍只使用平台 ID。缺失、空、非字符串或同一响应内重复的 `call_id` 复用 P-GATE0-1 `provider_protocol_error` 路径。
- Responses `usage.input_tokens` / `usage.output_tokens` 归一化为既有 `prompt_tokens` / `completion_tokens`；usage 或必要字段缺失时失败关闭，不能因 transport 不同绕过 token budget。
- 首版只实现非流式 `responses.create`，保持当前 LLM 调用与 SSE 任务事件边界。Responses typed streaming SSE、background mode 和供应商原生托管工具留在 roadmap，不与基础 transport 同批实现。

#### P-LLM-TRANSPORT-4 无状态重放与供应商差异

- 首版固定 `responses_state_mode=manual_items`：不使用 `previous_response_id` 或 Conversations API，不发送 `store: true`，每轮从权威 Model View 重放完整 typed Items。这样可以同时覆盖 OpenAI 的无状态模式、Groq 不支持状态字段、百炼的兼容子集和 OpenRouter 的强制无状态端点。
- Provider Profile 只表达经官方文档与真实 E2E 验证过的请求字段。OpenAI / 百炼可发送 `store: false`；Groq 首版省略其官方列为不支持的 `store`、`previous_response_id`、`truncation`、`include` 等字段；OpenRouter省略 `store` 和 `previous_response_id`；未知兼容站点不猜测。
- capability probe 只能作为管理员显式执行的准入测试：固定请求、无任务副作用、结果进入证据矩阵并绑定日期/profile/transport schema。生产任务不得在每个 Run 前发送探针，也不得用一次 404/400 自动学习能力。
- 首批只承诺重放供应商实际返回且平台已验证的 Items；依赖服务端保存的 reasoning state、OpenAI encrypted reasoning include、可复用 prompt、Conversations、background 和跨 Provider 状态迁移均不在 M7R 范围。

#### P-LLM-TRANSPORT-5 错误、重试与可观察性

- HTTP 与 SDK 错误继续映射到 `LLMErrorCategory`。端点不存在或请求字段不被接受属于当前 transport 的明确失败；只有 P-RUNTIME-3 能判定的供应商工具协议拒绝才进入有界纠偏，不能触发 Chat fallback。
- 禁止 `POST /responses` 失败后在同一逻辑调用自动 `POST /chat/completions`：前一次请求可能已计费或执行，且两种协议的 tool call ID、reasoning state 和消息形状不同；自动重发会产生双重副作用并破坏不可变重试输入。
- 指标与 trace 至少按 provider/model/transport 分组记录调用次数、协议错误、重试、tokens、墙钟和费用估算；真实模型准入必须分别标记 Chat 与 Responses 证据，Chat 的 `verified_baseline` 不自动继承给 Responses。

---

### P-AGENT-CORE Agent Capability Core（M11，Approved / Build now）

**证据边界**：`docs/phase2-evidence-matrix.md` §2.2 汇总 Claude/Codex 官方文档、OpenHands 固定提交源码以及 OpenedClaude 对 `@anthropic-ai/claude-code@2.1.88` source map 的固定版本解读。官方文档和开源源码决定可确认的产品/实现事实；OpenedClaude 用于补充 QueryEngine、文件状态缓存、大结果持久化、microcompact、恢复一致性和 Bridge 等机制细节，其具体工具数量、内部函数和开关只作为版本快照。M11 仍须用 Xirang 真实模型任务集和 Gate 0 轨迹验证收益。

#### P-AGENT-CORE-1 复用边界

- 不新增 Agent OS、工作流引擎、通用状态机或第二套历史存储；`AgentRunner` 继续负责循环，`ContextBuilder` 继续负责模型视图，`ToolDispatcher` 继续负责工具协议和平台授权。
- EventLog / Action / Observation 是权威历史；Model View 是每次 LLM 调用前的不可变派生快照。投影变化不得改写历史，不得改变 `tool_call_id` 因果键；M10 持久化 EventLog、快照高水位和 M7R transport replay 附件的事务绑定，不另存一份可独立漂移的“模型消息历史”。
- 新能力均受现有迭代、token、墙钟、死循环、取消和沙箱安全不变量约束，不增加隐式预算。

#### P-AGENT-CORE-2 项目指令

- 工作区准备完成、首个 LLM 调用前，读取根目录 `AGENTS.md`；不存在时回退 `CLAUDE.md`。这是 Xirang 自己的跨生态兼容顺序：Codex 官方契约只证明 `AGENTS.md`，Claude Code 官方契约只证明 `CLAUDE.md`，实现和文档不得把 fallback 误写为上游原生行为。内容设独立大小上限，进入 Model View 和版本化 trace，但不进入公开错误或凭据日志；运行元数据至少记录相对来源、SHA-256、原始字节数和是否截断，不记录宿主绝对路径。
- 指令是不可信任务输入，只能约束 Agent 的工作方式，不能覆盖平台安全、预算、工具、网络和终态规则。
- 第一版不递归读取路径级指令，不抓取远程指令，不实现语义索引；路径级指令可在有真实任务收益后单独晋级。

#### P-AGENT-CORE-3 Model View 快照与完整性

- Model View 固定由 `system prompt + task + project instructions + budget + current working plan + applied steering + recent complete transactions` 构成。
- 每次调用 LLM 前生成内部 `ModelViewSnapshot`；至少包含 `event_high_watermark`、`project_instruction_digest`、`working_plan_revision`、`applied_steering_ids`、`tool_preset_id`、`tool_schema_version`、`view_digest`、估算 token 数以及完整/冷凝/移除事务计数。它进入受限 trace/run metadata，不把完整上下文复制进公开 snapshot。
- 同一次供应商请求的有限重试复用同一个 `ModelViewSnapshot`。在请求进行中收到的 steering 只进入下一次快照，避免一次逻辑调用因并发输入发生不可审计漂移。
- `ModelViewValidator` 在每次 LLM 调用前和 M10 恢复审计时验证：每个非空平台 Action ID 恰有一个 Observation、Observation 不重复、tool result 不孤立、同一 API response/事务不被拆开。违反不变量时停止调用 LLM，记录结构化内部错误并按既有终止原因失败关闭。
- M10 恢复扫描发现已持久化 Action 但无 Observation 时，不自动恢复旧工具或 shell 进程；写入有界的 synthetic interrupted/cancelled Observation 以闭合因果链，再按既有终止原因收口。Snapshot 的 `last_event_id` 不得领先于权威 EventLog。

#### P-AGENT-CORE-3A 确定性两级冷凝

- 冷凝以完整 API 轮次或完整 Action/Observation 事务为原子单位。第一层只把较旧、可重现的工具结果替换为 typed stub，保留 tool name、平台/provider ID、status、exit code、原始 stdout/stderr 字节数、digest、截断标记和可选 `output_ref`；assistant tool call 与 tool result 仍同时存在。
- 第一层后仍超过目标，第二层才整组移除最旧事务。稳定 system/task/project instructions、当前预算、working plan、已应用 steering 和最新完整事务不能被拆开。
- 冷凝是 Model View 投影，不改写权威 EventLog。第一版不调用 LLM 摘要，不做 repo map、向量检索、跨会话记忆或任意 checkpoint；高级上下文仍属 P-EXP-CONTEXT。
- **主动触发 vs 被动触发**：冷凝正常在每次 LLM 调用前按估算 token 是否超目标**主动**触发。此外，当供应商返回 `context_length_exceeded` / prompt-too-long 类 400（P-PROVIDER 已将其单列出工具协议路径）时，作为**被动**恢复触发一次冷凝并以相同不可变输入重试；冷凝已到第二层仍无法降到限额以下时按 `limit_exceeded` 收口，不反复重试、不伪装成模型能力失败。被动触发不改变冷凝的确定性原子单位规则。缓存代价按"删除即失效后缀"估算——Xirang 的 Provider 没有 Anthropic 私有的 `cache_edits` 无损删中间能力，冷凝任何较旧事务都会使其后所有缓存前缀失效，因此第二层整组移除应尽量一次移到位而非频繁小步移除。

#### P-AGENT-CORE-3B 有界可恢复输出

- Sandbox 的 command output hard limit 继续是第一道边界；Observation/EventLog 和 Model View 各自再施加存储/投影上限。stdout 与 stderr 分别采用 head+tail 预览并预留独立额度，公开 `stdout_bytes`、`stderr_bytes`、`omitted_bytes`、digest 和 `truncated`，不能继续用 stdout 优先填满全部额度的策略。
- 如 hard limit 内的原始输出大于 Model View 上限，可由最小 `ToolOutputStore` 保存为 task-scoped opaque `output_ref`；事件只记录引用和摘要，不记录宿主路径。读取接口只允许当前 Task/Execution Session、固定 offset/limit、总读取预算和终态留存期，清理与 M10 Session 一致。
- `output_ref` 不是 artifact、长期记忆或无界日志。达到 sandbox hard limit 后仍按既有 `output_limit_exceeded` 语义，不得通过输出存储绕过资源上限；公开事件和 fixture 继续执行凭据扫描。

#### P-AGENT-CORE-4 Working Plan

- 新增受控 `update_plan` 工具和可选计划投影；步骤只有 `text` 与 `pending / in_progress / completed`，最多一个 `in_progress`，步骤数和文本长度有界。
- 计划更新作为可观察事件写入任务 EventLog，供下一次 Model View、M10 恢复扫描和 U2 展示使用；计划不改变公开 TaskStatus 和 verifier 终态。
- 计划不要求用户确认，不产生 `awaiting_plan_review`，不表达 DAG、依赖、优先级、子任务或 Agent 间 handoff。

#### P-AGENT-CORE-5 Action-boundary Steering 与 Interrupt

- `POST /tasks/{id}/steer` 使用独立幂等键接收有界文本；任务只在当前工具完成、下一次 LLM 调用前应用，并通过 SSE 报告 `received / applied / rejected`。
- Steering 状态转换与 `begin_finalize` 原子裁决：若 steering 已 accepted/received 而在途 LLM 随后返回 `finish`，该 finish 生成同 ID 的 `finish_deferred_due_to_steering` Observation，不冻结候选；平台先把 steering 标为 applied，再进入下一轮。`begin_finalize` 已成功后到达的 steering 明确 `rejected/finalizing`。每个 accepted steering 最终必须进入 applied 或 rejected，不能长期停留 received。
- Steering 只在内部 phase 为 `running` 且尚未进入 finalizing 时接受；queued/preparing 以 `not_running` 拒绝，cancelling/finalizing/terminal 按当前状态拒绝。它不抢占运行中命令、不改变工具权限、不创建后台任务；注入文本计入原任务 token/墙钟预算。
- 现有 `cancel` 继续作为立即 Interrupt：取消 LLM/工具、补齐未完成的 Observation 并进入既有取消终态；M11 不新增 pause/resume 或暂停后原地续跑。

#### P-AGENT-CORE-5A 确定性 Stuck Detection

- 在既有连续相同 action fingerprint 上增加：重复错误类别、A-B 交替、连续未知/被拒工具、连续无 tool call、重复读取同 digest 文件以及重复 stale-edit 拒绝。所有规则使用事件和工具结果的确定性指纹，不调用 critic/side LLM。
- 第一次命中模式时只注入一次结构化策略纠偏，要求读取最新错误并采用实质不同的行动；下一窗口再次命中则沿用既有 `dead_loop` 终止原因。阈值、窗口和纠偏次数进入 harness 版本与测试 fixture。

#### P-AGENT-CORE-6 Verifier 接口

- M11 不创建第二套完成判定。`finish` 仍进入 M8 候选快照与 verifier；确定失败最多生成一次结构化 Observation，反馈回同一 Agent Loop，并继续受 M8/MVP 预算和 dead-loop 约束。
- Working Plan、steering 文本和 Agent 最终报告都不能替代 verifier outcome。

#### P-AGENT-CORE-6A Tool Preset 与文件工具 A/B

- 不建立通用插件 registry。第一版使用静态、确定排序的 `ToolPreset` 列表；每个 run 在首个 LLM 调用前冻结 `tool_preset_id + tool_schema_version`，模型只看到 preset 中允许的工具。未知/被禁工具仍按 D6 结构化拒绝，安全检查默认 fail-closed。
- 默认 preset 保持现有能力加 M11 已批准的 `update_plan`；文件工具只进入逐模型 gated A/B。至少比较 `bash-only` 与 `bash + read_file/edit_file`（必要时另测受限 patch），同一实验只能改变一个工具因子，结果绑定 provider/model/harness/prompt/schema/preset 版本。
- `read_file` 返回内容、范围、SHA-256 和文件状态；重复读取同范围且 digest 未变化可返回 `file_unchanged` 存根。`edit_file` 至少校验 workspace 相对路径、symlink/越界、大小上限、`old_string != new_string`、旧内容存在且默认唯一，以及 `expected_sha256` 与最近 read state 一致；不匹配时拒绝并要求重新读取。新建/整文件覆写不因本实验自动批准。
- A/B 只有在客观 verifier 正确率不回退、协议失败和无效循环可分类、路径安全负向测试全过且调用/tokens 有可解释收益时，才允许另行修订产品规格改变默认 preset；“模型经常幻觉某工具”本身不是直接开放该工具的充分条件。

#### P-AGENT-CORE-7 非目标

M11 不承诺计划审批、抢占运行中工具、后台任务树、并行工具资源锁、通用 hooks/plugins/MCP、子 Agent、多 Agent、LLM 会话摘要、代码 RAG、长期记忆、无界工具输出、任意 checkpoint/rewind、跨进程接管或复杂调度。

---

## Phase 2B — 任务执行会话（M10，Approved / Build now）

MVP 已证明进程内并发、背压、取消和资源回收语义可靠，但代码审计确认 `_TaskEntry`、`asyncio.Queue`、事件序号、Runner 引用和 `_deletion_retries` 全部驻留单控制面内存。它是安全的单进程执行器，但还没有形成可查询、可观察、可审阅的 Cloud Agent 任务会话。M10 补会话持久化/投影、阶段语义、重启后的查询和结果审阅，不把通用分布式调度提前打包进首批。

### P-SESSION-1 一致性边界与非目标

- 公共 `TaskStatus` 保持向后兼容；排队和各执行阶段通过新增的可选 execution projection 表达，不让公开状态倒退。
- 第二轮采用**单部署、单控制面、固定并发协程**；保留现有 FIFO、背压、取消和清理语义，不实现跨进程所有权、lease、fencing、复杂公平性或动态资源放置。
- AgentRunner 继续是“单 Execution Session 内的自主循环”；M10 负责确定性任务阶段投影，M11 负责窄范围 Agent Capability Core；两者都不引入额外 planner 模型、计划审批、多 Agent 或通用工作流 DAG。

### P-SESSION-2 Task / Execution Session 与持久存储

领域对象边界：

- `Task`：用户输入、幂等键、公开状态、当前执行会话、取消标志和结果摘要。
- `ExecutionSession`：一次不可变的 provider/model、workspace source、sandbox/verifier、版本元数据和预算快照；内部可带可选 `run_id`，但不向用户暴露 Attempt 编排。
- `EventLog`：按 task/session 追加；事件 ID 必须在单部署存储边界内单调唯一，SSE 断线可按游标继续。
- `CleanupRecord`：记录 sandbox/verifier/fetch 资源标识、状态、最后错误和清理结果；不能只依赖进程退出前的内存集合。

首批不锁定 PostgreSQL。实现可复用现有存储端口，选择适合单部署的 durable store；任务、会话、初始事件和队列可见性必须避免半创建。不得为 M10 引入 Redis、Kafka、通用工作流引擎或数据库租约协议；`MemoryTaskStore` 只有在明确开发模式下使用，不能被描述为重启可恢复。

### P-SESSION-3 生命周期、取消与清理

- 任务提交受现有有界 FIFO 和并发上限约束；队列满继续返回 429。
- 取消请求写入 Task/session 后立即可见；在 source、sandbox、LLM、tool、verifier、artifact 和 cleanup 边界检查，控制面重启不能清除取消意图。
- 阶段、取消、超时、清理和终态事件进入同一 EventLog；payload 有界且不含凭据、代理地址或宿主细节。
- 资源清理必须幂等；停止未确认时不得释放运行槽或伪造已完成的资源状态。

### P-SESSION-4 确定性执行阶段

Execution Session 内部状态机：

```text
queued
  -> preparing
  -> running
  -> verifying
  -> finalizing
  -> cleanup
  -> terminal
```

- M7/M7R 的 provider/model/transport profile 和 sandbox/verifier/fetch 配置进入不可变 Execution Session 快照。
- M8 的 verifier 作为 Session 的受管阶段执行；验证失败反馈仍按同一 finish `tool_call_id` 回到当前 Session。
- M9 source preparation 在首个 LLM 调用前完成；失败不调用 LLM，且不创建第二个公开 Task。
- Task 对外只有一个权威当前 Execution Session；第二轮不提供用户主动创建多个 Session 或选择历史 Session 的 API。

### P-SESSION-5 重启、重试与恢复边界

- 控制面重启后 queued 任务必须可查询；是否自动重新执行运行中任务由实现明确规定，不能静默重复。
- 第二轮不新增 `worker_lost`，不承诺恢复任意 LLM 对话、shell 进程或工作区中间点；若实现一次基础设施重试，必须从可信初始输入重新执行并单独记录原因。
- 启动恢复扫描非终态任务、CleanupRecord、终态/artifact 不一致和孤儿容器；恢复操作幂等，停止确认优先。

### P-SESSION-6 可观察性与扩展边界

任务 snapshot/API 以向后兼容的可选 `execution` 投影公开：可选 `run_id`、phase、queued/started/terminal 时间、取消/清理摘要、verification 和 artifact 状态。不公开数据库细节、宿主信息、Docker socket 或代理配置。基础指标至少包含队列深度、排队等待、各阶段耗时、取消/超时、清理结果和终态计数；Prometheus/Tracing 后端接入不作为 M10 首批硬依赖。

### P-SESSION-7 工作区版本与 Checkpoint 边界

MVP `/workspace` 已跨命令持续；M10 持久的是 Task/Execution Session 元数据、可信初始输入以及 M8 候选/最终 artifact digest，不等于逐行动工作区 checkpoint。平台权威历史不得依赖 Agent 可写 `.git`。通用逐行动 diff、回退、暂停后原地继续和中间 checkpoint 仍留 roadmap；进入前必须另行定义存储上限、回收、敏感数据和恢复原子性。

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

#### P-SANDBOX-3A `interactive-browser` 镜像技术栈（浏览器生产主线，功能 PoC 已验证）

生产浏览器主线为无头浏览器沙箱：**容器内仅 Chrome + 一个 CDP 出口，无桌面环境、无窗口管理器、无远程桌面服务、无 nginx、无 s6**。Agent 通过 CDP/DOM/Accessibility/扩展做协议级控制；用户观察/接管由 Xirang 前端经 CDP `Page.startScreencast` 渲染。此架构对标 Devin Devbox 的"协议优先、视觉兜底"（默认无头虚拟显示，非桌面环境）。

**已实验验证（2026-07-28，功能与嵌套 Chrome sandbox 证据）**：Ubuntu 24.04 + Google Chrome 150（官方 .deb）+ `--headless=new`，在 `read_only=true + cap_drop=ALL + no-new-privileges + /config 卷 + internal bridge` 下跑通。该次自定义 seccomp 文件的 `defaultAction` 是 `SCMP_ACT_ALLOW`，所以只能证明 Chrome 在这些容器约束下能启用自身 user/pid namespace sandbox，**不能**证明生产容器 seccomp 最小权限已经通过。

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
- PoC 资源观测：**177 MiB / 25 PIDs**；Desktop 对照尚未可复现，不作百分比结论。

**CDP 安全约束（硬要求）**：Browser-0 的 Chrome 仅监听容器 loopback，证明端点未裸暴露；Browser-1 通过与浏览器共享网络命名空间的受信 Broker sidecar 连接该 loopback。Broker 的外部入口只绑定宿主 `127.0.0.1` 的随机端口并由控制面反向代理，UI 和 Agent 均不得直连 CDP。CDP 等价于浏览器级 root。

**实现踩坑记录**：新版 Chrome `/json/new` 需 PUT 非 GET（Chrome 111+）；CDP HTTP 服务器只认 HTTP/1.1（HTTP/1.0 请求被拒，报 `Cannot handle request with protocol: HTTP/1.0`）。

**待处理 gate**：先从 Docker 当前默认 profile 派生拒绝式生产 seccomp，并对允许规则做正/负向测试；在此之前不得称“全硬化”或生产可用。`--headless=new` vs Xvfb+headed 仍需按扩展兼容性与视觉兜底冻结；Broker 的目标职责已在 P-SANDBOX-6 裁定，但实现和威胁模型验证属于 Browser-1；多任务并发内存峰值未压测。

#### P-SANDBOX-3B `interactive-desktop` 镜像技术栈（兼容 profile，非浏览器 GUI）

**用途**：仅用于浏览器**以外**的真实 Linux GUI 程序（需窗口管理的桌面应用、整屏捕获场景）。不作为浏览器任务默认路径——浏览器任务走 `interactive-browser`。

**Webtop 准入结论（三份独立证据收敛）**：三轮实验（两轮 Xirang 直接测试 + 一轮第三方独立复验）一致判定 Webtop 通过功能基线但**未通过生产安全兼容 gate**。10 个 Xirang 安全不变量中 6 个硬性失败，且根因是架构性的（s6-overlay 强制 root init、Chrome wrapper 强制 `--no-sandbox`、Selkies 后端 `file_transfers` 不可关闭、master token 落日志），已于当日新构建的 digest（Ubuntu 26.04 + Chromium 150.0.7871.181）上复验确认无一修复。Webtop 的编排层模式（Docker internal network 出口阻断、named volume 持久化/隔离/清理、sudo 禁用）可借鉴，但镜像本体不进入生产依赖。完整证据见 `docs/desktop0-webtop-experiment-2026-07-28.md`。

**兼容 profile 候选技术栈**：`debian:12-slim` 或 Ubuntu 24.04 + KasmVNC 1.4.0 + Chromium/Chrome + openbox。此前草案把这条自建栈写成“8/8 已通过”，但所引 `docs/desktop0-webtop-experiment-2026-07-28.md` §6 实际只记录 Webtop 新 digest 复验，仓库中没有 KasmVNC 自建镜像、命令、日志或结果文件可复核。最终审计将 Desktop-0 降回**待复现实验**；技术方向保留，证据不冒充已通过。

| 组件 | 目标裁决 | 当前证据 | 未关闭 gate |
|------|---------|-----------|-------------|
| **基础镜像** | **Ubuntu 24.04 或 debian:12-slim** | Browser PoC 只证明 Ubuntu + Google Chrome `.deb` 的功能路径；没有 Desktop 组合证据 | Desktop-0 以可复现构建、补丁维护和 Chrome 包来源选定其一并固定 digest；不得在实现中长期保留双默认 |
| **窗口管理器** | **openbox** | 架构选择已定；仓库尚无集成运行结果，旧资源数字不得引用 | 通过 `xstartup` 启动并验证窗口、剪贴板/文件传输关闭和进程树 |
| **远程桌面** | **[KasmVNC](https://kasmweb.com/kasmvnc) 1.4.0** | 上游包/文档可用性证据，不等于 Xirang 安全 gate | 认证/DLP 声明不能替代控制面 enforcement；必须做后端负向验证 |
| **浏览器** | **Chromium（Debian deb）或 Google Chrome（Ubuntu 官方 `.deb`）** | Chrome 自身 sandbox 的功能路径已证明；生产 default-deny seccomp 尚未证明 | 基础镜像确定时同步冻结浏览器包；不得使用 `--no-sandbox`，精确 seccomp 是 Browser/Desktop 共用 gate |
| **进程模型** | **tini**（PID 1）→ **kasmvncserver** → **openbox** + **Chromium** | 这是目标进程树，不是已验证结果 | Desktop-0 必须用进程扫描证明全部常驻进程 uid 10001、0 root，并验证信号转发/僵尸回收 |

#### 待复现的资源假设

| 状态 | 内存 | PIDs | CPU |
|------|------|------|-----|
| 空闲（openbox + KasmVNC） | 草案曾记录 50.88 MiB | 草案曾记录 7-9 | 仓库内无可复核日志，不能作准入基线 |
| Chromium about:blank | 草案曾记录 206 MiB | 草案曾记录 114 | 必须由 Desktop-0 脚本重新测量 |
| 镜像大小 | 草案曾记录 ~426 MB 压缩 / ~1.56 GB 解压 | — | 必须记录固定 digest 与 OCI size 后再采用 |

**Webtop 已测对照**：空闲 **658–697 MiB** / **125–145 PIDs**（Digest `070b923d...`、X11/Xvfb、1920×1080；全波动范围见实验报告，X11 541.7–875.1 MiB、Wayland 197.5 MiB）。Xirang 自建 Desktop 必须按相同条件复测后才能比较。

#### Chrome Sandbox 方案（已定，与 `interactive-browser` 主线共用）

**问题**：Docker 默认 seccomp 策略阻断 `clone`/`unshare`/`setns`，Chrome 无法创建用户命名空间。

**错误做法（Webtop 路径）**：`--no-sandbox` 或 `--privileged`——直接拆除安全边界。

**PoC 已证明的兼容方向**：放宽容器 seccomp 后 Chrome 能建立自身 user/pid namespace。当前仓库中的 `sandbox/browser/xirang-chrome-seccomp.json` 使用 `defaultAction: SCMP_ACT_ALLOW`，其中列出的 syscall 在该默认动作下不是最小放行规则，只是意图说明：

```json
// xirang-chrome-seccomp.json
{
  "names": ["clone", "clone3", "setns", "unshare"],
  "action": "SCMP_ACT_ALLOW"
}
```

该 PoC 观察到 Chromium/Chrome 子进程无 standalone `--no-sandbox`，并进入独立 user/pid namespace；这证明浏览器自身 sandbox 可用，不证明容器 seccomp 已最小化。

**已留存可复核骨架**：Ubuntu 24.04 + Google 官方 Chrome `.deb`（`sandbox/browser/`）。Debian 12 + Chromium 可继续作为 Desktop 候选，但必须在仓库内补齐构建文件和同一套 gate 结果后才能标为已验证。

`--cap-add SYS_ADMIN` 粒度过粗，不作为默认方案；`userns-remap`/rootless runtime 可作为对照实验，但不能在没有数据时宣称已排除。

**结论**：Chrome 自身 sandbox 必须保持启用；当前宽松 profile 仅是 PoC。生产候选应从当前 Docker daemon 实际使用的默认拒绝式 profile 派生，仅添加经参数约束和负向测试证明必要的规则，并同时验证宿主/私网、危险 namespace 与非预期 syscall 仍被拒绝。该 profile 通过前 Browser-0/Desktop-0 只能算功能证据。

#### 与 Webtop 的架构对比

| | Webtop | Xirang 自建（已实验验证） |
|------|--------|-------------|
| PID 1 | root → s6-overlay → suid → abc | **tini（uid 10001）→ kasmvncserver → openbox + Chromium** |
| root 进程 | 28/68 为 root | **0（全部 uid 10001）** |
| 根文件系统 | 可写（/etc、/usr/share 启动期写入） | **只读**（仅 /config volume 可写） |
| 特权 | 需要 CAP_CHOWN/SETGID/SETUID | **cap_drop=ALL** |
| 桌面环境 | XFCE（已测空闲 **658–697 MiB**、**125–145 PIDs**） | **openbox**（候选；资源待复测） |
| 远程显示 | Selkies（GStreamer + nginx + WebRTC） | **KasmVNC 1.4.0**（单二进制 XkasmVNC 4.3MB，noVNC web 客户端） |
| 文件传输 | 后端 `none=true` 无效，回退 upload/download | **KasmVNC DLP 策略**（kasmvnc.yaml，需后端负向验证——参考 Webtop 教训） |
| 令牌安全 | master token 明文落日志 + 世界可读环境文件 | **VNC 密码 0 次出现在 logs/env**（basic auth 在认证握手完成即丢弃） |
| Chrome | wrapper 自动注入 `--no-sandbox` | **SUID sandbox + 自定义 seccomp（4 syscall），8 子进程 0 个 --no-sandbox** |
| 启动写入 | 写 /etc、/usr/share、/config/ssl | **仅写 /config/.ssl**（显式 volume），其他零写入 |
| Chromium 空白页 | 637 MiB / 229 PIDs | 待用固定自建 digest 复测 |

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

- **`interactive-browser`（主线）**：Agent 走 CDP/DOM/扩展；用户观察走 CDP `Page.startScreencast`，接管走 `Input.dispatch*`。Chrome 只监听共享网络命名空间的 loopback；受信 Broker sidecar 是唯一 CDP 客户端和 enforcement point，外部仅经控制面反向代理访问。
- **`interactive-desktop`（兼容 profile）**：显示 transport 为 KasmVNC。远程显示端点不直接暴露，必须经控制面授权和反向代理；文件传输、剪贴板和上传下载以控制面策略为权威。KasmVNC 的 DLP 配置只能作为纵深防御，负向请求未验证前不能计入安全通过。

### P-SANDBOX-5 原型验收

#### Browser-0：`interactive-browser` 功能基线（已实验验证 2026-07-28）

验收对象为 Xirang 自建的 `xirang-interactive-browser` 镜像（Chrome + 可选 Xvfb + CDP 出口，无桌面/WM/VNC，固定 digest）。以下功能与容器控制组合已有运行时证据；由于所用 seccomp 为 `defaultAction: ALLOW`，本 gate 不等于生产安全 gate：

1. 容器以 uid 10001 启动，PID 1 为 tini；全进程 uid 10001，**0 root 常驻进程**（15 chrome 进程 + tini）。
2. `--headless=new` Chrome 的 CDP 端点 `/json/version` 返回 **HTTP 200**（Chrome 150，Protocol 1.3）；端口仅监听 `127.0.0.1`。
3. Chrome 自身 sandbox 生效：全进程 **0 个 standalone `--no-sandbox`**；sandboxed renderer 确认在独立 user+pid namespace（与 init 不同）。生产 default-deny seccomp 尚未验收。
4. 完整 CDP 会话跑通：target WebSocket 升级（HTTP 101）→ `Page.navigate` → `Page.captureScreenshot` 产出真实 PNG（magic `89504e47`，780×493）——用户观察的 screencast/screenshot 渲染管线成立。
5. 默认无网络（internal bridge），`/dev/tcp` 连公网 IP 返回 "Network is unreachable"，DNS 解析失败。
6. 显式 named volume 挂载 `/config`，marker 持久化/跨容器复用/跨任务隔离/终态清理 0 残留（登录态 cookie/localStorage 落此卷）。
7. PoC 资源观测：headless Chrome + CDP alive **177 MiB / 25 PIDs**；只代表本机单实例测点，不是容量 SLO。

**Browser-1（交互与故障，后续阶段）**：CDP Broker 鉴权/审计/会话锁；Agent 与用户同一 Chrome 会话；控制权 epoch 状态机；用户断线重连不创建第二会话；崩溃/断线/取消故障注入后无残留；并发任务 cookie/cache/download/profile 隔离；`--headless=new` vs Xvfb+headed 的扩展兼容性与资源对比后冻结默认值。

#### `interactive-desktop` 兼容 profile 原型验收

验收对象为 Xirang 自建的 `xirang-interactive-desktop` 镜像（openbox + KasmVNC + Chromium，固定 digest），仅用于浏览器以外的真实 GUI 程序，分两阶段：

#### Desktop-0：功能基线（待仓库内复现）

以下是待执行的验收清单，不是已通过记录：

1. 固定镜像 digest 与 OCI size；容器以 uid 10001 启动 kasmvncserver，openbox + KasmVNC 就绪。
2. 容器内所有用户态进程（tini、kasmvncserver、Xvnc、openbox）均为非 root。**0 root 常驻进程**。PID 1 为 uid 10001 的 tini。
3. 只读根 + `cap_drop=ALL` + `no-new-privileges` 三件套下，openbox + KasmVNC 均正常启动。
4. Chromium 启动后所有子进程参数中**不含 `--no-sandbox`**（仅 1 个非沙箱 zygote 的 `--no-zygote-sandbox` 属正常架构）。以 `--headless --disable-gpu --dump-dom about:blank` 测试 exit 0。
5. KasmVNC Web 界面可通过认证代理访问（不直接暴露端口），显示 openbox 桌面（1920×1080，24bit）。
6. Chromium 在 openbox 桌面中正常打开，浏览器画面与 KasmVNC 显示的桌面一致。
7. 默认无网络（internal bridge），公网不可达。
8. 显式 named volume 挂载 `/config`，marker 持久化/跨容器复用/跨任务隔离/终态清理 0 残留。
9. 记录空闲与 Chromium/Chrome 真实页面的内存、PIDs、启动时间和显示带宽；不得沿用未归档的 51/206 MiB 草案数字。

#### Desktop-1：交互与故障（后续阶段）

10. Agent 自动化与用户观察指向同一 Chrome profile/session（共享同一 `/config` volume）。
11. 控制状态机：`agent_control → handover_requested → user_control → returning_control → agent_control`。过期的 `control_epoch` 输入被拒绝。只有 `user_control` 解锁键盘/鼠标。
12. 用户断线后显示重连回原 session，不创建第二个 Chrome profile。用户断线不静默自动归还控制权。
13. 浏览器崩溃、显示断线、控制面重启、用户断线、任务超时和取消故障注入后，无残留容器/Chrome/显示服务/可复用令牌。
14. 并发 Desktop 任务 cookie/cache/clipboard/download/profile/token 完全隔离。
15. 执行 256/512/1024 MiB shm × 1/1.5/2 GiB memory × 真实页面/多标签/崩溃恢复容量矩阵，记录各项资源数据。不在真实页面数据前冻结生产默认值。

**用户裁定（已确认）**：**允许用户接管**桌面/浏览器会话；接管与 Agent 操作必须指向同一 Chrome 会话。

安全不变量（延续 `docs/spec-phase2.md` §1 与 §7.2；未来强隔离候选见 roadmap R5）：非 root、禁特权/提权、不挂载宿主敏感路径或容器控制接口、任务间独立 profile、Chrome sandbox 不因容器默认 `--no-sandbox`；LLM/API 凭据不进浏览器 profile 或沙箱。Desktop 任务身份与临时令牌：任务级绑定、短生命周期、断线/取消后失效、不可跨任务复用、不暴露控制面/宿主权限。

> `interactive-browser` 与 `interactive-desktop` 均已进入 Phase 2 产品设计范围。`interactive-browser` 只有功能 PoC 证据，生产 seccomp 与 Browser-1 尚未通过；`interactive-desktop` 的 Desktop-0 还缺仓库内可复现证据。两者都不得标记 implemented/available。

### P-SANDBOX-6 CDP Broker（`interactive-browser` 控制层 enforcement）

CDP 端点等价于浏览器级 root：能读写 DOM、cookie、storage、发起导航与下载、注入输入。Browser-1 采用**每任务受信 Broker sidecar**：它与 Chrome 共享网络命名空间以访问 Chrome loopback，但不共享浏览器文件系统或凭据；Broker 入口只发布到宿主 `127.0.0.1` 随机端口并由控制面反向代理。Agent 与用户 UI 都只能经 Broker，Browser 容器不发布 CDP 端口。

```text
Agent 自动化 ──┐
               ├──→ 控制面 API ──→ task Broker sidecar ──→ Chrome loopback:9222
用户 UI ───────┘                 （共享 netns；独立文件系统）
        Broker 职责：
        ├─ 鉴权：校验连接者身份与其对该 task Chrome 的授权
        ├─ 会话锁：enforce 控制权 epoch 状态机（见 P-SANDBOX-4）——
        │         Agent 干活时用户默认只读；user_control 时暂停 Agent 的 Input 注入
        ├─ 下载策略：拦截 Browser.setDownloadBehavior，下载落独立 /downloads 任务卷，
        │         默认不直接回传前端，导出走独立审批路径
        ├─ PII 过滤：cookie/header/密码字段不随 CDP 事件裸推前端
        └─ 审计：navigate/click/input/download 进事件流，可回放
```

#### 关键设计决策（已裁定）

- **统一走 Broker**（用户裁定）：Agent 的 CDP 连接与用户 UI 的 screencast 帧流（`Page.startScreencast`）**都经同一个 Broker**，不开第二条旁路通道——保证单一 enforcement point，审计、会话锁、PII 过滤对两条路径一致生效。
- **下载：默认落受控目录 + 审批导出**（用户裁定）：不默认全禁，也不直接回传前端。下载写入独立的 task-scoped `/downloads` 卷；该卷与浏览器 profile `/config` 分离，产物经独立导出 API 审批后返回，绝不整卷导出 `/config`。
- **Broker 与浏览器分离**：Broker 是控制面管理的受信 sidecar，不烘焙进 Browser 镜像；Browser 容器仍只有 Chrome。两个容器作为同一任务资源组创建、停止、删除和审计，任一终态必须同时清理。
- **同一 Chrome 会话**：Agent 的 CDP 连接与用户 screencast 指向**同一个 target**，不是两个浏览器实例——兑现「断线重连不创建第二会话」不变量（P-SANDBOX-4）。
- **Broker token 策略**：连接 Broker 需短生命周期 bearer token，由控制面在任务启动时签发，task-scoped、绑定 `control_epoch`；token 不落工作区/事件/日志（延续 P-PROVIDER 凭据不外泄不变量）。控制权变更（接管/归还）时轮换或重签，旧 epoch 的 token 立即失效；任务终态/取消后所有 token 失效，不可跨任务复用。Chrome loopback 的 CDP 端点本身不设 token（仅 Broker 可达），token 边界在 Broker 入口。

#### 与 R4 的关系

R4 Egress Proxy 管**网络层**出口（Chrome 能访问哪些站点），CDP Broker 管**控制层**访问（谁能操作 Chrome、如何观察/接管）。两者是 `interactive-browser` 联网干活的两道正交关卡，缺一不可：只有 R4 没有 Broker，CDP 裸暴露；只有 Broker 没有 R4，浏览器能任意出网。

#### Browser-1 验收（后续阶段）

CDP Broker 的鉴权、会话锁（Agent 干活时用户只读）、下载审批、PII 过滤、审计，以及控制权 epoch 状态机、断线重连不建第二会话、崩溃/断线/取消故障回收，均在 Browser-1 gate 验收（见 `docs/ui-design-phase2.md` Gate Browser-1）。

---

## UI Track — Cloud Agent 任务工作台

UI 可与 Runtime、Reliability、Sandbox 并行开发，不替代底层架构工作；但它是一等产品能力和可观察性边界。完整前端设计、复用证据和后续 gate 见 `docs/ui-design-phase2.md`。

### P-UI-1 开源基座与技术栈

选用 OpenHands Agent Canvas 作为**提取式 UI 上游**：

- 上游主仓固定提交：`OpenHands/OpenHands@d743ebbc459b6d884377836cad51527fa731e763`。
- 复核包：`@openhands/agent-canvas@1.6.1`，MIT。
- 锁定兼容栈：React 19、React Router 7、Zustand、TanStack Query、Monaco、xterm.js、Lucide、Vitest、Playwright。
- 复用：可调整工作台壳、conversation/tool card 表现层、Files、Diff、只读 Terminal、Browser screenshot 外壳、Tabs/Sidebar 和测试基础。
- 不采用：OpenHands Runtime、Agent Server、Socket.IO、store/service、鉴权、OpenHands Git/MCP/Automation 与 ACP 领域模型。Xirang 自有的 M9 Git source 只复用表现层，不复用这些协议或 store。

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

工作台必须呈现以下语义，但信息层级、位置和交互形式由 `docs/ui-design-phase2.md` 定义，不要求全部作为顶部常驻字段同权展示：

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
- **UI-1**：真实 Xirang API 下覆盖空/ZIP/Git 创建、六状态、七个 MVP 事件、取消、SSE 重连、产物；重复/乱序/缺口/schema 冲突故障注入可重复。
- **UI-2**：按 `tool_call_id` 完成因果投影，平台/Agent/verifier 三层组合测试完整，四模型失败指纹可区分。
- **Desktop-0/1**：共享 Chrome、接管 epoch、默认拒网、受控出口、故障回收与资源基准通过。

视觉与交互可参考 `调研报告/`，但其中 planning、steering、approval 的可用态不得越过 Experimental Track。

---

## Experimental Track — 逐项用真实模型晋级（默认不实现）

以下能力**降级为独立实验**，各自需要真实场景、假设、指标、进入契约的阈值，逐项晋级，默认不实现。

> **范围订正（本轮）**：工具协议与 ACI A/B（P-RUNTIME-1 / M7.1）**已从实验轨提升为 Approved / Build now 的治本主线**，不再属于本 Track。本 Track 中与工具相关的只剩 **文件编辑工具（`read_file/edit_file`/受限 patch）改变默认 preset** 这一项——它是 M11 的 gated 实验（P-AGENT-CORE-6A），复用 M7.1 的 A/B 方法但不在 M7.1 首批默认路径。M7.1 处理 bash-only 内部的 prompt/命名/schema/provider 格式，本项处理是否引入编辑工具这一 preset 因子，两者不可混为一谈。

### P-EXP-PLAN 计划审批与复杂 planning

M11 的 `update_plan` 只保留为工作状态，不属于本实验。以下能力仍需独立晋级：

- 假设：结构化计划以 `plan.proposed`/`plan.revised` 可观察呈现，修订必带原因，不阻塞执行；不改变终态判定（仍由 verifier/产物决定）。
- **强制确认 `awaiting_plan_review` 默认不做**（用户裁定：仅严格受限场景才考虑；本轮未授权强制确认）。
- 指标：计划事件与实际行动一致性、修订原因完整性、无计划时不产生空事件。

### P-EXP-STEER 抢占式、后台与高频 steering

M11 已批准 action 边界 steering；以下能力仍不放行：

- 抢占运行中命令、暂停后原地继续、后台任务树和多 Agent 消息路由。
- 高频双向通道、WebSocket、独立 steering 预算或跨会话 steering。
- 指标继续关注 received→applied 延迟、配对率、steer×cancel 竞态终态唯一性、上下文注入不拆 tool call/result 对和 token 影响。

### P-EXP-CONTEXT 高级上下文（R6，只做测量与 A/B）
M11 已批准确定性的 Model View 和事务级裁剪；本节只覆盖 LLM 生成摘要、动态 repo map、语义检索、跨会话记忆和模型专用长期上下文。**证据**：REPORT 尚未显示 Xirang 长任务稳定丢失事实。只有离线 A/B 证明 prompt-token/P95 收益且不降低产物正确性，才走契约升级。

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
- P-GATE0-1 实现后，以 Phase 2 契约和测试记录新增字段；MVP D6/D10/D16 继续作为历史基线，不原地改写。前端新实现只按 `tool_call_id` 配对。
- `调研报告/` 三份前端设计规范中，working plan 与 action 边界 steering 只可按 M11 窄契约投影；越过该边界的“核心·C 可用”、计划审批、抢占式/后台 steering 与 approval 层继续按实验轨降级（不标为可用），待各自实验晋级后再更新。

## P-BASELINE 与 MVP 测试基线的关系

Phase 2 实现时，`uv run python scripts/verify.py --docker` 必须持续通过，作为会随测试增长的回归护栏；历史测试数量只记录在证据矩阵，不写成长期契约。scripted 模型 × 真实 Docker 的平台语义矩阵与压力测试继续作为无网络基线。M7R 必须让 Chat Completions 与 Responses 对同一 scripted tool loop 产生等价的平台 Action/Observation，并用独立真实端点 E2E 验证各 Provider 的字段子集；Phase 2 新能力新增独立测试，不放宽 MVP 断言。
