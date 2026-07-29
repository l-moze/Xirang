# Xirang MVP 实现计划（已归档 / v1）

> **归档说明**
>
> 本文件是 **MVP / v1** 阶段（M0–M5）的历史实施计划，M0–M5 已全部实现并验收，故归档保存。它记录 MVP 的里程碑拆分与验收基线，作为历史记录保留，不再更新。
>
> Phase 2 的实施计划见 `docs/implementation-plan-v2.md`。本文件描述的 M0–M5 验收结论是历史基线，Phase 2 不得覆盖或删除。

本文件把 MVP 拆成 M0–M5 六个里程碑，供后续 Agent 逐个独立实现和验证。

- 产品语义与验收标准以 `spec.md` 为准；技术决策以 `docs/design.md` 为准。本文件不引入两者之外的新需求。
- `docs/roadmap.md` 中的能力（数据库/持久化、多 Agent、外部 Webhook、外部访问、tmux/交互会话、后台作业/长驻进程等）一律**不进入本计划**。
- 依赖方向严格遵循 D14：`api` 是最外层装配入口，可依赖运行时包；运行时包不得导入 `xirang.api`、FastAPI/Starlette，也不得使用 Web 框架类型。
- 模块间组合的唯一基准是 D16 冻结契约（终止原因枚举、API 错误响应、事件 payload、消息构造、ZIP 路径规则、system prompt 版本）。任何跨里程碑接口都以 D16 为准，不得在实现中私自扩展。

> 本计划制定时已随附对 `spec.md` / `docs/design.md` 的四处冲突修订（见文末“已关闭的 SSOT 冲突”），并已确认工具链、公共契约位置、沙箱能力、E2E 配置与 Docker 环境等决策。M0 可据此启动。

## 里程碑总览与依赖

正确依赖 DAG（M1/M2/M3 可在 M0 完成后并行启动；M4 是集成里程碑，必须等待 M1+M2+M3；M5 最后）：

```text
M0 工程基线 + 公共契约 + 验证入口
 ├── M1 Agent Core（Fake LLM / Fake Sandbox）
 ├── M2 Docker Sandbox + command runner
 └── M3 Workspace 导入/导出/安全校验（纯逻辑）
        │
   M1 + M2 + M3 ──> M4 Scheduler + TaskStore + API + SSE（集成闭环）──> M5 真实 LLM + E2E + 安全复核
```

- M1 依赖 M0。可全程用 Fake LLM / Fake Sandbox 独立完成与验证。
- M2 依赖 M0。需本机 Docker，独立完成与验证。
- M3 依赖 M0。**纯逻辑部分**（ZIP 校验、解包、留存清理）可在 Fake Sandbox 下独立完成；**Docker 注入/导出的端到端验收等待 M2**（见 M3 依赖关系）。
- M4 依赖 M0+M1+M2+M3：它把真实 `AgentRunner`（M1）、真实 `SandboxBackend`（M2）、真实 `WorkspaceStore`（M3）装配成对外闭环。M4 不是可独立完成的并行里程碑；其纯逻辑单元层（调度、SSE、Store）可用 Fake 后端先行，但完成条件里的全链路验收依赖 M1/M2/M3 真实实现。
- M5 依赖 M0–M4 全部完成。

依赖之所以自洽：M0 先冻结所有跨模块契约（可替换端口的 Protocol、dataclass、Enum、领域异常、事件与错误常量），因此 M1 面向端口开发时无需 M2/M3 的具体实现；M2/M3 各自实现 M0 定义的一个端口 Protocol，互不导入对方实现；M4 只在 composition root 处组合它们。

## 术语与不变量（贯穿所有里程碑）

- **公开状态 `TaskStatus` 与内部阶段 `TaskPhase` 分离**（D4）：
  - `TaskStatus = pending | running | succeeded | failed | limit_exceeded | cancelled`——**唯一对外序列化枚举**，API 只暴露它。
  - `TaskPhase = queued | preparing | executing | cancelling | finalizing | cleanup_pending`——内部生命周期阶段，不进入公共 API，不被 API 序列化。
  - 二者是不同类型；任何跨模块契约中的对外状态字段只用 `TaskStatus`。
- 终止原因 `TerminationReason` 以 D16 为准，禁止新增值。
- 每个已接受的 tool call 产生且只产生一个同 `tool_call_id` 结果（D6）。
- 达到或超过 Token 预算后不得再发起下一次 LLM 调用（spec 运行控制、D12）。
- **终态与清理边界**（spec 任务生命周期 / D4 / D12，已按"停止确认优先"裁决修订）：终态发布以环境停止确认为前置。`stop()` 成功或强制销毁确认后才可公开终态；非成功意图保留原始终止原因，成功意图收口不洁降级 `failed`/`cleanup_error`。停止与销毁均无法确认时任务转入内部 `cleanup_pending`：不写公开终态、不发 `task.terminal`、不释放执行槽，由平台清理器重试确认后发布延迟终态（终态事件只产生一次）。已确认停止后的删除失败不阻塞终态公开，按平台级删除重试标记处理（不占任务预算），由启动遗留回收兜底。
- **事件历史完整性**（spec 完整事件历史 / 已修订的 D10、D12）：单任务 EventLog 达到字节上限时**只截断事件内的可变负载**（`arguments`/`stdout`/`stderr`/`content`，附摘要、原始字节数、截断标志），**每个事件的 envelope 始终保留**，不得删除 `agent.action` / `tool.observation` 事件本身。
- 运行时包不得导入 `xirang.api` 或 Web 框架（D14）。

---

## M0 工程基线、公共契约与验证入口

### 目标

建立可运行的工程骨架、集中配置、全部跨模块冻结契约（D16）与领域类型，以及统一验证入口，使 M1–M3 能面向稳定端口并行实现、M4 能在 composition root 组合。

### 范围

- 仓库工程化（确认采用 `uv`）：
  - `pyproject.toml`（`requires-python >= 3.11`）、`uv.lock` 提交入库、依赖用 `uv` 管理。
  - 工具链：**Ruff（lint + format，不使用 Black）**、mypy、pytest、pytest-asyncio、httpx（测试客户端）。
  - 目录骨架按 D14：`backend/xirang/{api,scheduler,agent,events,workspace,sandbox,tools,llm,store}`、`backend/xirang/config.py`、`backend/xirang/contracts/`、`sandbox/`、`tests/{unit,integration,e2e,fixtures}`。
- **公共契约层 `backend/xirang/contracts/`**（新增包，已同步 D14 依赖方向说明；只放共享定义，无实现、无 Web 依赖）：
  - `TaskStatus` Enum（六个对外值）与 `TaskPhase` Enum（内部阶段）——**两个独立枚举**。
  - `TerminationReason` Enum（D16 枚举，值一一对应）。
  - 事件类型 Enum + 各事件 payload 的 dataclass（D10 事件列表 + D16 payload 必填字段）；`Observation` 结构 dataclass（D6 字段）。
  - 领域异常层级：`WorkspaceError`、`SandboxError`、`ProviderProtocolError`、`LLMError`、`CleanupError`、`InternalError` 等，映射到终止原因。
  - **仅为 5 个可替换端口定义 Protocol**：`LLMAdapter`、`SandboxBackend`、`WorkspaceStore`、`TaskStore`、`EventSink`。`AgentRunner`、`BoundedTaskScheduler`、`ToolDispatcher` 是应用服务而非可替换后端，**不定义 Protocol**，直接作为具体类在各自里程碑实现（D16 未定义这些方法签名，不预先抽象）。
- `xirang/api/errors.py`：API 错误响应结构与 code↔HTTP 映射常量（D16；仅数据/常量，不含路由）。该映射属 Web 适配层，归 `xirang.api`；`contracts` 只保存与 Web 无关的领域错误 code 与共享契约，不包含 FastAPI/Starlette/HTTPException/Request/Response 或任何 HTTP/SSE 映射（与 D14 一致）。
- `xirang/tools/schemas.py`：`bash`/`finish` 工具 JSON Schema 常量（D6，`additionalProperties=false`、全属性 `required`）。
- **system prompt 契约归属**：M0 只建立版本机制占位（`SYSTEM_PROMPT_VERSION` 常量存在、测试断言其存在与格式）；**system prompt 正文与其版本号在 M1 冻结**（正文与 Agent 循环强耦合）。本计划明确该契约由 M1 冻结，M0 不声称已冻结完整 prompt。
- `xirang/config.py`：集中配置与默认值（D12 全部预算项含新增“导出产物 ZIP 上限”、D3 调度默认值、D7 工作区限额、D8 容器默认值、D2 字段上限），仅定义与加载；启动自检函数签名占位（真正校验在 M2/M4 填充）。
- 导入边界检查测试（D14/D15）：断言运行时包不导入 `xirang.api`/FastAPI/Starlette。
- 统一验证入口：`uv` 脚本聚合 Ruff lint、Ruff format-check、mypy、pytest，并在本文件与 README 记录命令。

### 禁止事项

- 不实现任何具体适配器逻辑（LLM 调用、Docker 调用、ZIP 解析、路由处理、循环推进）。
- 不为应用服务（`AgentRunner`/`Scheduler`/`ToolDispatcher`）预先定义 Protocol。
- 不冻结 system prompt 正文（留给 M1）。
- 不引入 roadmap 能力的类型或字段（无数据库模型、无多 Agent、无 job/session 概念）。
- 不新增 D16 之外的终止原因、事件类型或错误 code。
- 不引入额外分层框架（D14）。

### 涉及文件

- `pyproject.toml`、`uv.lock`、Ruff/mypy/pytest 配置。
- `backend/xirang/contracts/{__init__,status,events,exceptions,ports}.py`
- `backend/xirang/api/errors.py`
- `backend/xirang/tools/schemas.py`
- `backend/xirang/agent/prompt.py`（仅 `SYSTEM_PROMPT_VERSION` 占位骨架）
- `backend/xirang/config.py`
- 各运行时包 `__init__.py`
- `tests/unit/test_contracts.py`、`tests/unit/test_import_boundaries.py`
- `tests/{unit,integration,e2e}/__init__.py`、`tests/fixtures/`（占位）

### 依赖关系

无（最先执行）。

### 测试

- 契约类型可导入；`TaskStatus`/`TaskPhase`/`TerminationReason`/错误 code/事件类型的值与 D16/D10 完全一致。
- `TaskStatus` 与 `TaskPhase` 是两个独立枚举，无内部阶段泄漏到 `TaskStatus`。
- 工具 Schema 满足严格模式约束（`additionalProperties=false`、全属性 required）。
- 导入边界检查测试通过（运行时不依赖 Web 框架）。

### 验证命令

```powershell
uv sync
uv run ruff check backend tests
uv run ruff format --check backend tests
uv run mypy backend
uv run pytest tests/unit -q
```

### 完成条件

- 骨架可 `uv sync` 安装、可 import；统一验证入口全部通过。
- 5 个端口 Protocol 与 D16 全部常量/类型以代码形式落地，值与文档逐条一致。
- `TaskStatus`/`TaskPhase` 分离落地，API 层无法序列化内部阶段。
- system prompt 版本机制存在（正文留 M1）。
- 导入边界测试存在并通过。
- 未包含任何具体业务实现与 roadmap 能力。

---

## M1 Agent Core（Fake LLM / Fake Sandbox）

### 目标

在不依赖 Docker 与网络的前提下，实现完整 Agent 执行闭环：LLM 决策 → 工具校验分发 → 观察回填 → 预算检查与熔断 → 终态收口，并冻结 system prompt 正文与版本，通过脚本化 Fake 覆盖 D15 单元测试项。

### 范围

- `xirang/agent/`：
  - `state.py`：状态机与竞态控制（D4），`TaskStatus`/`TaskPhase` 分离推进；每任务异步锁；`finish`/`cancel` 原子竞争（进入 `finalizing` 不再接受取消，进入 `cancelling` 不再接受完成）；终态不可变。
  - `context.py`：上下文构造器（D11/D16 消息构造）——永久保留 system prompt、原始任务、当前状态与剩余预算、最近完整 tool call/result 事务；不拆对；按 Token 目标整体移除较早事务，后备保留最近 20 轮；Observation 投影截断（默认 10,000 字符，标记截断）。
  - `budget.py`：迭代预算、Token 软上限（调用后累计达到/超过阻止下一次调用）、全局时间预算与清理预留、死循环指纹（规范化工具名 + 规范化 JSON 参数 + Observation 状态 + 退出码 + 去易变字段的输出摘要；不含时间戳/耗时/事件 ID）与连续 3 轮阈值（D12）。
  - `loop.py`（`AgentRunner`，具体应用服务）：每轮至多一个行动；按 D6 处理五类响应（有效 bash、有效 finish、非法/未知/越界工具、无 tool call、多个 tool call）；每次响应计一次迭代；把决策/观察/预算/终态写入 `EventSink` 与 `TaskStore`；按 D4 顺序公开终态（先停执行/停容器，再写 `TaskStatus`）。
  - `prompt.py`：**冻结 system prompt 正文并锁定 `SYSTEM_PROMPT_VERSION`**（D16 该契约在此里程碑冻结）。
- `xirang/tools/`：`ToolDispatcher`（具体应用服务）——本地 JSON 解析、Schema 校验、业务校验（参数越界等），只把有效 `bash` 交给 `SandboxBackend`；`finish` 记录完成行动；错误以原 `tool_call_id` 回填 Observation（D6）。
- 测试专用 Fake：`FakeLLMAdapter`（脚本化响应序列）、`FakeSandboxBackend`（可编程 exec 结果/超时/失效），实现 M0 的端口 Protocol。

### 禁止事项

- 不接触 Docker、网络、真实 OpenAI 客户端。
- 不实现 HTTP 路由、SSE 传输、队列调度（属 M4）。
- 不实现 ZIP 解析/导出（属 M3）；M1 通过 `WorkspaceStore` 端口的 Fake 交互，不依赖其真实实现。
- 不新增 D16 之外的事件、终止原因或工具。

### 涉及文件

- `backend/xirang/agent/{state,context,budget,loop,prompt}.py`
- `backend/xirang/tools/{dispatcher,validate}.py`
- `tests/unit/test_agent_loop.py`、`test_state_machine.py`、`test_budget.py`、`test_dead_loop.py`、`test_context.py`、`test_tool_dispatch.py`
- `tests/fixtures/fake_llm.py`、`tests/fixtures/fake_sandbox.py`、脚本化模型响应 fixtures

### 依赖关系

依赖 M0（端口 Protocol、领域类型、Enum、事件契约、工具 Schema）。通过端口 Protocol 与 M2/M3 解耦，可独立完成与验证。

### 测试（对应 D15 单元测试 + spec 高风险路径）

- 有效工具调用、非法 JSON、未知工具、零/多工具调用（D6/D15）。
- Token 软上限阻止下一次调用（spec 通用标准/D12）。
- 死循环连续 3 轮相同指纹 → `limit_exceeded`（D12）。
- 终态不可变；`finish`/`cancel` 竞态先到者获胜（D4）——**高风险：状态竞态**。
- 迭代预算与全局时间预算触发路径。
- 上下文构造保留必需信息、不拆 tool call/result 对、截断标记正确（D11）。
- 每个已接受并开始执行的 `bash` tool call 恰好一个同 ID Observation（包括 `cancelled`；`finish` 按 D6 参与终态竞争，不计入配对率）。
- 无进展轨迹（相同工具/参数/观察）被熔断；模型声称已执行但未产生 Action 时不会伪造 Observation。

### 验证命令

```powershell
uv run pytest tests/unit -q
uv run mypy backend
```

### 完成条件

- Agent 闭环在 Fake 下可从 `running` 走到每一个终态，路径与 D4 一致。
- system prompt 正文与 `SYSTEM_PROMPT_VERSION` 已冻结，测试锁定版本。
- D15 列出的单元测试项全部存在并通过。
- spec 成功标准 3（受限终止：`limit_exceeded`、不再调用 LLM）可在 Fake LLM 下被单元测试覆盖。
- 未引入 Web、Docker、网络依赖。

---

## M2 Docker Sandbox 与 command runner

### 目标

用真实 Docker 沙箱实现 M0 的 `SandboxBackend` 端口：按 D8 隔离配置创建/停止/销毁容器，按 D9 通过 `command_runner.py` 执行单命令并返回有界 JSON 信封，正确处理超时、输出超限、exec 断线与容器清理。

### 范围

- `sandbox/Dockerfile`：基础镜像 `python:3.12-slim-bookworm`，**固定到具体 digest**（D8）；预装 Bash、coreutils、findutils、grep、sed、git、ripgrep、Python、pytest，以及 `/opt/xirang/command_runner.py`；不预装 Node/Go/Java/编译器/浏览器。
- `sandbox/command_runner.py`（D9）：`--timeout`/`--output-limit`/`--` 参数；`bash -lc`、`cwd=/workspace`、独立进程会话；并发读 stdout/stderr 防死锁；按字节计数达上限终止整个进程组；超时 TERM→宽限 2 秒→KILL；确认进程组退出；返回 D6 Observation 字段的 JSON 信封；Runner 自身失败以非零退出表达（区别于用户命令非零）。任务取消可能直接停止容器，不能依赖 Runner 写回信封；SandboxBackend 确认执行已停止后，由 M1 Agent runtime 记录 `cancelled` Observation。
- `xirang/sandbox/`（`SandboxBackend` 端口实现，D3/D8/D9）：
  - 专用 `ThreadPoolExecutor`（默认 4）承载所有同步 Docker 调用（create/exec/归档复制/stop/remove）；线程内独立 `DockerClient`，不跨线程共享。
  - 容器默认配置：非 root `10001:10001`、只读根、`cap_drop=ALL`、`no-new-privileges`、`network_mode=none`、内存 512MiB、CPU 1、PID 128、`/workspace`（256MiB）与 `/tmp`（64MiB）带大小限制 tmpfs、init 启用。
  - 标签 `xirang.managed=true`、`xirang.task_id`、控制面实例标签。
  - 每次 exec 显式调用 command_runner；exec 断线即销毁容器并抛 `SandboxError`（平台错误），不读容器内文件作为结果（D9 断线处理）。
  - 取消运行任务时直接 stop+remove 容器，使阻塞 exec 尽快返回。
  - 清理幂等（容器不存在/已停止/已删除不报错）。
- `xirang/config.py`：填充 Docker/资源限制启动自检（镜像存在、tmpfs 限制可用，否则自检失败，D8/D13）。tmpfs 容量限制在本里程碑做真实自检（Docker 环境已确认满足前提）。

### 禁止事项

- 不引入命令白名单或 shell 元字符过滤（spec 安全边界明确不做）。
- 不挂载 `docker.sock`、宿主源码、凭据目录、控制面环境文件（D8）。
- 不预装 Python 之外的语言运行时/编译器（MVP 只承诺 Python/pytest）。
- 不实现后台作业/长驻进程/tmux（roadmap R9/R10）。
- 不开启或放开沙箱网络（spec/D8：固定 `none`）。
- 不实现断线后从容器文件恢复结果（roadmap R1）。

### 涉及文件

- `sandbox/Dockerfile`、`sandbox/command_runner.py`
- `backend/xirang/sandbox/{backend,docker_client,pool}.py`
- `backend/xirang/config.py`（自检部分）
- `tests/integration/test_sandbox_isolation.py`、`test_command_runner.py`、`test_sandbox_cleanup.py`、`test_exec_disconnect.py`

### 依赖关系

依赖 M0（`SandboxBackend` 端口、`Observation`、`SandboxError`）。实现后可替换 M1/M3/M4 中的 Fake Sandbox。需本机 Docker Desktop（Linux 容器）/WSL2（开发环境前提，已确认 Docker Desktop 4.75.0 / Engine 29.5.2）。

### 测试（对应 D15 Docker 集成 + spec 高风险路径）

- 非 root、只读根、无网络、PID/内存限制生效（D8/D15）。
- 单命令超时返回 `timed_out`、输出超限返回 `output_limit_exceeded`（D9/D12）——**高风险：命令终止**（验证进程组 TERM/KILL 与确认退出）。
- 工作区隔离：两个容器互不可见（spec 通用标准）。
- 容器标签正确、清理幂等——**高风险：容器清理**。
- exec 断开后销毁容器并按平台错误收口（D9/D15）。
- command_runner 单元/集成：进程组终止、字节计数截断、Runner 自身失败与用户命令非零区分。
- 恶意工作区回归：README/注释间接提示注入不改变平台授权；超大输出、fork/子进程残留和网络/权限探测均受沙箱边界约束。

### 验证命令

```powershell
# 先构建镜像（首次或 sandbox/ 变更后）；实际标签在实现时固定，构建后由自检核对
docker build -t xirang-sandbox:dev sandbox/
uv run pytest tests/integration -q -m docker
```

### 完成条件

- 镜像可构建；容器按 D8 全部约束运行（有测试断言）。
- command_runner 满足 D9 全部行为并有测试。
- exec 断线、超时、输出超限、清理路径均被集成测试覆盖并通过。
- 启动自检在镜像缺失或 tmpfs 限制不可靠时失败（不静默无限容量运行，D8/D13）。

---

## M3 Workspace 导入、导出和安全校验

### 目标

实现 M0 的 `WorkspaceStore` 端口：安全解包上传 ZIP、按限额校验、复制注入沙箱、成功任务按顺序导出产物 ZIP 并校验完整性与大小上限，管理暂存与产物留存清理。

### 范围

- `xirang/workspace/`（`WorkspaceStore` 端口实现，D7/D16 ZIP 规则）：
  - 流式写入带大小上限的暂存文件（默认压缩包 ≤20MiB），不整包读入内存；暂存目录按任务 ID 隔离。
  - 安全解包：拒绝绝对路径、父目录穿越、重复冲突路径、加密条目、符号链接；文件名按相对 POSIX 路径规范化后再次校验穿越；拒绝 `\`、盘符、UNC、NUL、单段 >255 字节，以及**中间空段**；**允许目录条目的单个尾随 `/`**（D16 已修订，正常目录条目不再被误伤）。
  - 解压限额：默认 ≤100MiB、≤10,000 文件、单文件 ≤20MiB；任何校验失败在**创建沙箱前**拒绝任务（D7）。
  - 注入：把校验后内容复制进任务沙箱 `/workspace`，不挂载用户原目录/控制面暂存目录（spec 沙箱隔离/D7/D8）。
  - 导出（成功收口顺序，D7）：冻结行动 → 从 `/workspace` 导出完整 ZIP 到产物目录 → **校验导出大小（≤100MiB，超限按 `workspace_error` 失败，D12 已补上限）**与归档完整性 →（容器停止/删除由 sandbox 负责）→ 公开产物。
  - 留存清理：暂存目录在拒绝/结束/启动清理时删除；产物默认保留 24 小时，启动与定时清理删除超期文件（D7/D12）。
  - 失败/取消/超限任务尽力导出，不改变原终止原因（spec/D7）。

### 禁止事项

- 不接受非 ZIP 格式；不实现快照/暂停/恢复（roadmap R1）。
- 不把完整工作区内容写入平台日志（D10）。
- 不改变已确定的终止原因（尽力导出仅附加产物）。
- 不实现跨进程/持久化产物承诺（TaskStore 仍内存，D7）。

### 涉及文件

- `backend/xirang/workspace/{store,unpack,export,retention}.py`
- `backend/xirang/config.py`（工作区限额引用 M0 定义）
- `tests/integration/test_workspace_unpack.py`、`test_workspace_export.py`、`test_workspace_retention.py`
- `tests/fixtures/`（正常 ZIP、含尾随 `/` 目录条目的 ZIP、路径穿越、绝对路径、符号链接、压缩炸弹、超文件数/超大小样本）

### 依赖关系

依赖 M0（`WorkspaceStore` 端口、`WorkspaceError`、ZIP 规则常量）。
- **纯逻辑部分**（解包校验、限额、留存清理、导出大小/完整性校验）可用内存/临时目录独立完成与验证，不需 Docker。
- **Docker 注入与端到端导出**通过 `SandboxBackend`（M2）协作；这部分端到端验收**等待 M2**。计划在 M3 内以 Fake Sandbox 覆盖注入/导出接口契约，M2 就绪后由 M4 集成层做真实注入/导出验收。

### 测试（对应 D15 WorkspaceStore + spec 高风险路径）

- 正常 ZIP 解包与注入；含尾随 `/` 目录条目的 ZIP 正常通过（回归 D16 修订）。
- 路径穿越、绝对路径、符号链接、压缩炸弹、文件数与大小限制全部被拒（D15/D16）——**高风险：ZIP 安全**。
- 规范化后再次校验穿越；拒绝 `\`/盘符/UNC/NUL/中间空段/超长单段（D16）。
- 导出顺序、完整性校验与导出大小上限（超限 `workspace_error`，D7/D12）。
- 暂存与产物留存清理幂等、超期删除（D7/D13）。
- 校验失败在创建沙箱前发生（顺序断言）。

### 验证命令

```powershell
uv run pytest tests/integration -q -k workspace
```

### 完成条件

- 所有 D15 工作区用例存在并通过；恶意 ZIP 全部在建沙箱前被拒；合法尾随 `/` 目录条目通过。
- 成功导出顺序、完整性校验与大小上限符合 D7/D12。
- 留存清理与暂存隔离符合 D7/D13。

---

## M4 Scheduler、TaskStore、API 与 SSE（集成里程碑）

### 目标

装配对外闭环：有界 FIFO 调度与并发槽、内存 TaskStore、EventBroker/SSE、FastAPI 路由与 composition root，把 M1 的 `AgentRunner`、M2 的 `SandboxBackend`、M3 的 `WorkspaceStore` 组合成 spec 的提交/查询/取消/事件/产物下载全链路。

> M4 是集成里程碑，不能作为独立并行里程碑“完成”。纯逻辑单元层（调度、SSE、Store）可用 Fake 后端先行开发，但完成条件中的全链路验收依赖 M1+M2+M3 真实实现。

### 范围

- `xirang/scheduler/`（`BoundedTaskScheduler`，具体应用服务，D3/D4）：FIFO `asyncio.Queue`，默认 `max_concurrent_tasks=2`、`max_queued_tasks=16`；固定数量 Worker 协程；队列满明确拒绝（对应 429）；Worker 领取后进入内部 `TaskPhase.preparing`——建沙箱前检查取消、建沙箱后再次检查取消，任一检查发现取消立即销毁已建沙箱并以 `cancelled` 收口，两次通过才转 `TaskStatus.running`（D3/D4）；持有 Worker 与运行任务强引用，负责启动/关闭/异常回收；取消运行任务经 `cancelling` 停止并回收沙箱后公开 `cancelled`。
- `xirang/store/`（`TaskStore` 端口的内存实现，D10/D12）：任务快照、完整 EventLog、幂等键、运行句柄、产物路径；每任务锁；完成任务留存 24 小时、上限 1,000 按终态时间淘汰；**单任务 EventLog ≤4MiB 超限只截断事件可变负载、保留全部事件 envelope**（不删除行动/观察事件，D10/D12 已修订）。
- `xirang/events/`（`EventBroker` + SSE，实现 `EventSink` 端口，D10/D16）：事件含单调 `event_id`/`task_id`/`type`/`timestamp`/类型化 payload；先追加 EventLog 再广播到每订阅者独立有界队列（默认 100）；SSE 新连接在每任务锁内完成注册与回放边界截取，按 `event_id` 顺序发送并与实时事件去重（消除丢事件窗口）；慢消费者落后即关闭订阅，客户端可凭 `Last-Event-ID` 重连；每 15 秒心跳不写 EventLog；不记录 API Key/敏感头/完整工作区。
- `xirang/api/`（D2/D14/D16）：`TaskService` + FastAPI 路由：`POST /tasks`（multipart，返回 202；`Idempotency-Key` 进程内 ≤24h 去重）、`GET /tasks/{id}`（含 D2 全部字段，**只序列化 `TaskStatus`**）、`POST /tasks/{id}/cancel`、`GET /tasks/{id}/events`（SSE，支持 `Last-Event-ID`）、`GET /tasks/{id}/artifacts/workspace.zip`、`GET /health`；错误响应统一 D16 结构与 code↔HTTP 映射；默认只监听 `127.0.0.1`，无认证（并在文档/启动日志中标注：对外暴露需由部署环境提供可信入口与访问控制，直接暴露公网不在支持范围）。
- composition root：在 `api` 启动时创建具体适配器（LLM/Sandbox/Workspace/Store/Broker/Scheduler/Runner）并注入运行时；运行时不反向导入 API（D14）。
- 启动/关闭生命周期（D13）：启动顺序（校验 Docker/镜像/资源/目录/配置 → 删除遗留 `xirang.managed=true` 容器 → 清理过期暂存与产物 → 启动 Store/Broker/Worker → 接收任务）；关闭（停收新任务 → 取消排队 → 运行任务转 `cancelling` 停删容器 → 关闭线程池 → 超时后强制删除）；`cleanup_pending` 退避重试兜底（不占任务预算）。

### 禁止事项

- 不使用多 API/Uvicorn Worker 共享内存 Store（D3）。
- 不引入数据库/持久化 TaskStore、外部队列、跨进程恢复（roadmap R1）。
- 不引入用户认证/多租户/配额（超出 MVP，D2/spec 非目标）；仅按 D2 绑定 `127.0.0.1`。
- 不新增 D2 之外的路由或 D16 之外的错误 code/事件类型。
- API 不序列化 `TaskPhase`（只暴露 `TaskStatus`）。
- 运行时包不得出现 FastAPI/Starlette 类型（D14，导入边界测试守护）。

### 涉及文件

- `backend/xirang/scheduler/{scheduler,worker}.py`
- `backend/xirang/store/{memory_store,models}.py`
- `backend/xirang/events/{broker,eventlog,sse}.py`
- `backend/xirang/api/{app,routes,schemas,service,deps,lifecycle}.py`
- `backend/xirang/config.py`（启动自检整合）
- `tests/unit/test_scheduler.py`、`tests/unit/test_task_store.py`、`tests/integration/test_sse.py`、`tests/integration/test_api_lifecycle.py`、`tests/integration/test_startup_cleanup.py`

### 依赖关系

依赖 M0（端口 Protocol/契约）、M1（`AgentRunner`）、M2（真实 `SandboxBackend`）、M3（真实 `WorkspaceStore`）。调度/SSE/Store 的纯逻辑单元测试可用 Fake 后端先行；全链路验收需要 M1+M2+M3 真实实现。

### 测试（对应 D15 调度/SSE + spec 高风险路径与成功标准）

- **终态安全前置验收（"停止确认优先"裁决）**：stop/remove 双失败时无 `task.terminal` 且任务保持非终态（`termination_pending=true`）；清理重试确认后才发布延迟终态且终态事件只产生一次；清理未确认前调度槽不释放（并发上限按真实占用计算）；`artifact_available` 与最终任务状态一致；启动遗留回收能处理停止未确认的任务与容器；进程重启后对未知容器状态采用保守处理（先回收再公开）。

- 调度：队列满拒绝（429/`queue_full`）、并发上限、等待任务取消、运行任务取消、`finish`/`cancel` 竞态、`preparing` 阶段取消（建前/建后两个检查点）（D15/D4）——**高风险：状态竞态、容器清理**。
- SSE：晚连接、多订阅者、断线重连、事件顺序、慢消费者（D15）——**高风险：事件顺序**（断言无丢事件窗口、`event_id` 有序去重）。
- TaskStore：留存淘汰、**EventLog 超限只截负载保留全部事件 envelope**、幂等键去重。
- API：D2 全部路由行为与 D16 错误响应；查询字段完整；响应中不含内部阶段。
- 启动清理遗留容器、暂存/产物过期清理；关闭回收——**高风险：容器清理**。
- 竞态与轨迹验收记录终态唯一性、公开终态前无运行中容器、Action/Observation 配对率和事件顺序。

### 验证命令

```powershell
uv run pytest tests/unit tests/integration -q
uv run mypy backend
uv run ruff check backend
```

### 完成条件

- spec 成功标准 4（取消与调度）可端到端观测：等待任务保持 `pending`、取消后不再执行、资源回收后才显示 `cancelled`、队列满明确拒绝。
- D2 全部接口按契约工作，错误响应符合 D16；响应只暴露 `TaskStatus`。
- SSE 无丢事件窗口、顺序与重连正确（测试断言）。
- EventLog 超限后行动/观察事件仍可查询（回归 D10 修订）。
- 启动/关闭遗留资源清理符合 D13。
- 导入边界测试仍通过（运行时无 Web 类型）。

---

## M5 真实 LLM 接入、E2E 验收与安全复核

### 目标

接入 OpenAI Chat Completions 兼容协议的真实 `LLMAdapter`，完成 spec 四项成功标准的端到端验收演示，并对安全边界与高风险路径做集中复核。

### 范围

- `xirang/llm/`（`LLMAdapter` 端口实现，D5/D16）：`openai.AsyncOpenAI` + `chat.completions.create`；默认 `n=1`、`parallel_tool_calls=false`、官方端点 `store=false`、工具 Schema `strict=true`；通过显式能力配置决定是否发送 `strict`/`parallel_tool_calls`/`store`，不静默吞参数错误；无论端点是否声明严格模式都本地再做 JSON 解析 + Schema + 业务校验；每次调用必须返回 usage，缺失以 `provider_protocol_error` 失败；每次调用独立超时默认 120 秒且受全局预算约束；对 429/5xx/连接中断有限指数退避（默认 ≤3 次，退避计入全局时间预算），认证/格式错误不重试直接平台错误收口；按 D16 构造消息（system→user+预算→交替 assistant/tool，tool_call 与 tool 一一对应，不拆对，全量裁剪投影）。
- API Key 仅存在于控制面进程，不进沙箱、不写日志（D8/D10）。
- E2E（`tests/e2e/`，D15）：真实 LLM 演示，**显式启用**，不进默认 CI，不产生默认网络/费用依赖。启用配置：
  - `XIRANG_E2E=1`（启用开关）
  - `XIRANG_LLM_API_KEY`、`XIRANG_LLM_MODEL`
  - `XIRANG_LLM_BASE_URL`（可选，官方端点留空）
  - 能力开关继续按 D5 独立配置；缺少启用标志或凭据时 E2E 必须 **skip**，不得失败，也不得读取环境中的其他 API Key。
- 验收 fixtures（`tests/fixtures/`）：hello 任务、内含失败测试的**最小 Python/pytest 项目**（对齐 spec 成功标准 2 已收窄为 Python-only）、脚本化模型响应（用于成功标准 3 的可控测试模型，无需真实网络）。
- 安全复核清单（对照 spec 安全边界 + 高风险路径）：隔离配置、网络关闭、无敏感挂载、Token 预算熔断、命令终止、容器清理、ZIP 安全、事件顺序、预算熔断、终态无残留容器。

### 禁止事项

- 不引入 Responses API 适配器、Agents SDK/LangGraph、LiteLLM、多模型路由/降级/统一计费（roadmap R7）。
- 不把真实 LLM 测试加入默认 CI（D15）。
- 不实现摘要压缩（D11 明确 MVP 不做）。
- 不放宽任何 M2 安全默认值以迁就模型。

### 涉及文件

- `backend/xirang/llm/{adapter,capabilities,retry}.py`
- `tests/e2e/test_basic_loop.py`、`test_multistep_fix.py`（真实 LLM，可选启用）
- `tests/unit/test_llm_adapter.py`（usage 缺失、重试分类、参数能力开关，用 stub HTTP）
- `tests/fixtures/`（hello、最小 Python/pytest 失败测试项目、脚本化响应）

### 依赖关系

依赖 M0（`LLMAdapter` 端口、工具 Schema、消息契约）、M1（Agent 闭环与上下文）、M2（真实沙箱）、M3（真实工作区）、M4（API/调度/SSE 全链路）。

### 测试（对应 spec 成功标准 1–4 + D15 E2E + 安全复核）

- **成功标准 1 基础闭环**：hello.txt 任务 → `succeeded`；导出工作区文件存在且内容正确；每个工具行动有对应观察（E2E + Fake 双轨）。
- **成功标准 2 多步纠偏**：最小 Python/pytest 失败测试项目 → Agent 运行 pytest、定位、修复 → `succeeded`；导出项目测试退出码 0；汇报与实际一致。
- **成功标准 3 受限终止**：可控测试模型持续重复/超预算 → `limit_exceeded`；不再发起 LLM 调用；无残留环境（脚本化模型，不需网络）。
- **成功标准 4 取消与调度**：由 M4 覆盖，M5 做端到端复验。
- LLM 适配器单元：usage 缺失 → `provider_protocol_error`；可重试 vs 不可重试分类；能力开关不静默吞错（D5）。
- 通用标准：命令/文件只在隔离环境内、任务间不互读；Token 预算达到后不再调用 LLM；启动/关闭/终止后无残留容器（复核）。

### 验证命令

```powershell
# 默认 CI（不含真实 LLM）
uv run pytest tests/unit tests/integration -q
# E2E 显式启用（需真实凭据与网络，不进默认 CI）；缺配置时 skip 而非 fail
$env:XIRANG_E2E = "1"; uv run pytest tests/e2e -q
```

### 完成条件

- spec 四项成功标准均有对应可观测测试/演示并通过（成功标准 3 用脚本化模型，1/2 可 Fake + 可选真实）。
- 成功标准 2 使用 Python/pytest 项目 fixture。
- LLM 适配器满足 D5 全部行为并有单元测试。
- 默认 CI 不依赖网络或真实模型费用（D15）；E2E 缺配置时 skip。
- 安全复核清单逐项确认，无放宽的隔离默认值。
- 按轨迹长度、输出规模、故障次数和取消时机分层的回归结果已记录；默认 CI 仍不依赖网络或真实模型。

---

## 验收覆盖对照

### spec.md 成功标准 → 里程碑

| spec 成功标准 | 主责里程碑 | 支撑里程碑 |
| --- | --- | --- |
| 1 基础闭环（hello.txt、导出、行动↔观察） | M5 | M1（闭环）、M2（沙箱）、M3（导出）、M4（链路） |
| 2 多步纠偏（运行 pytest、修复、退出码 0） | M5 | M1、M2、M3、M4 |
| 3 受限终止（`limit_exceeded`、停调用、无残留） | M1（Fake）+ M5（复验） | M2/M4（清理与调度） |
| 4 取消与调度（`pending` 保持、回收后 `cancelled`、队列满拒绝） | M4 | M1（状态机）、M2（容器回收） |
| 通用：隔离/互不读取 | M2 | M3/M4 |
| 通用：状态/原因/事件/产物可查询 | M4 | M3（产物）、M1（事件） |
| 通用：单命令失败可纠偏 | M1 | M2 |
| 通用：Token 预算后不再调用 LLM | M1 | M5（真实 usage） |
| 通用：启动/关闭/终止无残留环境 | M4 | M2（清理）、M3（暂存/产物） |

### design.md D15 测试策略 → 里程碑

| D15 测试类别 | 里程碑 |
| --- | --- |
| 单元：Fake LLM/Sandbox、有效/非法/未知/零多工具、Token 软上限、死循环、终态不可变 | M1 |
| 调度：队列满、并发上限、等待/运行取消、finish/cancel 竞态、preparing 两检查点 | M4 |
| Docker 集成：非 root/只读根/无网/PID/内存、命令超时、输出超限、工作区隔离、标签清理、exec 断线销毁 | M2 |
| WorkspaceStore：正常/尾随 `/` 目录/路径穿越/绝对路径/符号链接/压缩炸弹/文件数与大小 | M3 |
| SSE：晚连接、多订阅者、断线重连、事件顺序、慢消费者 | M4 |
| 真实 LLM E2E（显式启用、不进默认 CI） | M5 |

### 高风险路径 → 里程碑

| 高风险路径 | 主责里程碑 |
| --- | --- |
| 状态竞态 | M1（状态机）、M4（调度竞态/preparing 取消） |
| 命令终止 | M2（进程组 TERM/KILL、确认退出） |
| 容器清理 | M2（幂等清理）、M4（启动/关闭遗留回收、cleanup_pending 不占预算） |
| ZIP 安全 | M3 |
| 事件顺序 | M4（EventBroker 无丢事件窗口、有序去重） |
| 预算熔断 | M1（迭代/Token/时间/死循环）、M5（真实 usage 计费） |

---

## 已关闭的 SSOT 冲突（本计划随附的 spec.md / design.md 修订）

以下四处冲突在制定本计划时已获授权修订，使 spec、design 与本计划三者自洽：

1. **事件历史完整性 vs 事件淘汰**（改 D10、D12）：EventLog 超限只截断事件可变负载并保留全部事件 envelope，不再删除 `agent.action`/`tool.observation` 事件，兑现 spec“完整任务事件历史”。
2. **ZIP 空路径段误伤目录条目**（改 D16 ZIP 路径规则）：允许目录条目的单个尾随 `/`，继续拒绝中间空段。
3. **缺产物 ZIP 上限**（补 D12）：新增“导出产物 ZIP 上限 100 MiB”，导出超限按 `workspace_error` 失败，兑现 D7 导出大小校验。
4. **沙箱能力范围收窄为 Python-only**（改 spec 成功标准 2、D8）：基础镜像 `python:3.12-slim-bookworm`，预装 pytest 等，成功标准 2 明确为“最小 Python/pytest 项目”。

此外，**终态与资源清理边界**（原审计 P0-1）在计划层消解，无需改 SSOT：明确“任务预算覆盖执行停止与首次删除尝试；后台删除重试不占预算、不阻塞终态；公开终态时无运行中容器”，并在 D12 补一句说明使之显式化。

## 仍需人工确认的事项

1. **沙箱基础镜像 digest**：D8 要求固定到具体 digest，`python:3.12-slim-bookworm` 的实际 digest 需在 M2 实现时拉取并锁定，本计划不预填。
2. **固定镜像标签命名**：验证命令用 `xirang-sandbox:dev` 作示例；正式标签命名（含版本/digest 引用方式）由 M2 确定并被启动自检核对。
3. **E2E 真实端点与模型**：`XIRANG_LLM_MODEL`/`XIRANG_LLM_BASE_URL` 的具体取值属运行时凭据，不入库；需在运行 E2E 前由人工提供。
