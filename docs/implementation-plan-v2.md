# Xirang 第二轮开发计划（Phase 2.1）

> **状态：Active Execution Plan（2026-07-29）。**
>
> **目标**：在不回退 MVP 的前提下，先交付可审计 Trace、模型准入、受限 verifier、公开 Git 工作区来源与真实任务工作台，再决定是否进入 Browser/Desktop 生产化。
>
> **实施方式**：每个里程碑按“失败测试 → 最小实现 → 定向验证 → 全量回归 → 基线对比”推进。不得把通过 PoC、写入设计或 UI 可见误报为代码 available。

## 1. 权威输入与范围

- 产品契约：`docs/spec-phase2.md`
- 后端技术契约：`docs/design-phase2.md`
- UI 技术契约：`docs/ui-design-phase2.md`
- 已实现回归基线：`spec.md`、`docs/design.md`
- 证据：本地原始 `campaign/REPORT.md`、受版本控制的 `docs/phase2-evidence-matrix.md`；CI/新 clone 只依赖后者与 M6 脱敏 fixture

### 1.1 第二轮首批（Build now）

1. **M6 Gate 0 Trace**：`tool_call_id`、finish Observation、轨迹版本和可复现 fixture。
2. **M7 Provider/Model Profile**：按 provider/model 表达端点能力和基线准入。
3. **M8 受限 verifier**：稳定候选快照、隔离验证、一次受限纠偏、失败关闭。
4. **M9 Git Workspace Source**：公开匿名 HTTPS clone、专用 fetch 沙箱、受控出口与工作区物化。
5. **U0 UI 基座 PoC**：Agent Canvas 提取式复用和许可证/来源清单。
6. **U1 MVP 任务工作台**：REST/SSE Adapter、Normalized Store、三种工作区来源、任务创建/取消/时间线/产物。

### 1.2 首批完成后（Gated follow-up）

- **U2**：消费 M6-M9，显示按 ID 因果关系、模型准入、Git 来源诊断和三层完成状态。
- **Browser-1 / Desktop-1**：仅在单独安全评审后启动；不与 M6-M9 或 U0-U1 混在一个变更中。

### 1.3 本轮不做

Phase 2B 持久化/Worker 租约、planning、steering、HITL、多 Agent、记忆、Responses API、LiteLLM、自动模型路由、跨域认证、多租户、交互式 shell，以及私有 Git/SSH/凭据代理/远端写回。

## 2. 依赖与并行关系

```text
M6 Trace ───────┬──> M8 Verifier ───────> U2 三层状态
                └──> M7 Profiles ───────> U2 模型可见性

M9 Git Source ───────────────┬──────────> U2 来源诊断
                             └──────────> U1 MVP Workbench
U0 UI PoC ──────────────────────────────> U1 ──> U2

Browser-1/Desktop-1：等待首批完成 + 独立安全 gate
```

- M6 与 U0 可并行。
- M7 可在 M6 的 `RunMetadata` 结构冻结后开始。
- M8 必须复用 M6 的调用 ID 和事件版本，不得另建第二套 trace。
- M9-0 出口 gate 可与 M6/U0 并行；未通过前不得实现任何宿主 clone 或临时放网替代路径。
- U1 不等待 M6-M8，但任务创建必须等待 M9 API 契约稳定；U2 再消费 Trace/Profile/Verifier 增量字段。

## 3. 通用开发门禁

每个里程碑都必须满足：

1. 新行为先有失败测试，契约枚举/序列化测试同步更新。
2. Phase 2 API 字段保持向后兼容；旧客户端忽略新增字段仍可工作。
3. 日志、事件、snapshot、fixture 不出现 API Key、Cookie、Desktop token 或完整敏感文件内容。
4. Fake 测试不替代 Docker 隔离测试；Docker 测试不替代真实 LLM 基线对比。
5. 使用统一回归入口：

```powershell
uv run python scripts/verify.py
uv run python scripts/verify.py --docker
```

6. 真实 LLM 只通过当前 `.env` 注入，不写入测试产物：

```powershell
uv run --env-file .env pytest tests/e2e -q
```

## 4. M6 - Gate 0 Trace

### 4.1 契约

**修改**

- `backend/xirang/contracts/events.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/agent/loop.py`
- `backend/xirang/tools/dispatcher.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/agent/prompt.py`
- `backend/xirang/tools/schemas.py`

**测试**

- `tests/unit/test_contracts.py`
- `tests/unit/test_agent_loop.py`
- `tests/unit/test_task_store.py`
- `tests/unit/test_routes.py`
- `tests/integration/test_sse.py`

**创建**

- `tests/fixtures/traces/README.md`
- `tests/fixtures/traces/schema-v1/`（脱敏、版本化的最小轨迹：bash、invalid、finish、no-tool-call）

实现规则：

- `AgentActionPayload.tool_call_id: str | None` 和 `provider_tool_call_id: str | None` 为增量字段。
- 平台 `tool_call_id` 在任务内唯一，用于事件配对；provider ID 原样保留，只用于 LLM tool-result 协议。
- `bash`、无效 tool call 和 `finish` 均获得平台 ID；provider ID 缺失/空值或同一响应内重复时，记录 Action/错误 Observation 后按 `provider_protocol_error` 失败，不执行工具、不伪造回填 ID、不再调用 LLM。跨轮重复允许原样保留，事件仍由平台 ID 区分。
- `NoToolCall` 的两个 ID 均为 `null`，不生成伪 Observation。
- 每个非空 ID 恰有一个同 ID `tool.observation`；未配置 verifier 的 `finish` 生成 `finish_accepted` Observation。
- `TaskSnapshot` 增加 `run_metadata`：`harness_version`、`system_prompt_version`、`tool_schema_version`、`provider_profile_id`、`model`。不包含 base URL、Header 或凭据。
- 旧 snapshot/event fixture 缺少新增字段时仍可读取；新 fixture 必须带版本。
- `campaign/` 是当前工作区的本地原始证据且被 `.gitignore` 排除；提交到 `tests/fixtures/traces/` 的 fixture 必须脱敏、自包含，不得让 CI 或新 clone 依赖本地 campaign 目录。

### 4.2 测试顺序

1. 在 `test_contracts.py` 写新增字段与旧 payload 兼容测试。
2. 在 `test_agent_loop.py` 覆盖 bash、invalid、finish、no-tool-call 四条轨迹。
3. 覆盖供应商 ID 缺失、跨轮重复和畸形值：平台 ID 仍唯一，provider ID 只用于协议回填。
4. 写失败断言：重复 Observation、缺 Observation 或错平台 ID 不能通过轨迹校验。
5. 更新 SSE/route 序列化测试，确认新增字段不改变已有七事件顺序语义。
6. 运行：

```powershell
uv run pytest tests/unit/test_contracts.py tests/unit/test_agent_loop.py tests/unit/test_routes.py -q
uv run pytest tests/integration/test_sse.py -q
```

### 4.3 Exit gate

- 接受的 tool call 按 ID 配对率 100%。
- `finish` 不再成为无 Observation 的例外。
- campaign 轨迹检查不再用相邻 `event_id` 推断因果。
- MVP 全量回归通过。

## 5. M7 - Provider/Model Profile

### 5.1 文件

**创建**

- `backend/xirang/llm/profiles.py`
- `tests/unit/test_llm_profiles.py`

**修改**

- `backend/xirang/config.py`
- `backend/xirang/llm/adapter.py`
- `backend/xirang/api/app.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/api/routes.py`
- `.env.example`
- `tests/unit/test_llm_adapter.py`
- `tests/unit/test_routes.py`

### 5.2 最小设计

- `ProviderProfile` 只描述端点能力和按错误类别的重试策略；鉴权字段是环境变量引用，不保存密钥。
- `ModelProfile` 包含 `provider_id`、模型名、`admission`、已验证场景、证据日期、harness/tool schema 版本和失败指纹。
- `qwen3.7-flash` 只在“百炼 + 固定 campaign 基线”下标 `verified_baseline`；未知模型默认 `experimental`。
- 首批仍由控制面启动配置选择一个活动 provider/model profile；`POST /tasks` 不增加逐任务选模字段，registry 不承担路由。
- 429/5xx 可按 provider 策略重试；400 tool protocol、401 和本地 schema 错误不得盲目重试。
- 任务 snapshot/API 公开 profile ID、model、admission 和证据版本，不公开 key/base URL。
- 不实现自动选模、自动降级或跨 provider 路由。

### 5.3 验证

```powershell
uv run pytest tests/unit/test_llm_profiles.py tests/unit/test_llm_adapter.py tests/unit/test_routes.py -q
uv run mypy backend
```

真实基线：

- 百炼 verified 场景保持 Stage 2 门槛。
- Groq 三模型仍显示 experimental；429 与工具协议失败分开统计。
- Profile 改动不得改变凭据扫描结果。

## 6. M8 - 受限 Verifier

### 6.1 API 与领域契约

**创建**

- `backend/xirang/contracts/verification.py`
- `backend/xirang/verifier/__init__.py`
- `backend/xirang/verifier/pipeline.py`
- `backend/xirang/verifier/runners.py`
- `tests/unit/test_verifier_pipeline.py`

**修改**

- `backend/xirang/contracts/events.py`
- `backend/xirang/contracts/status.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/api/errors.py`
- `backend/xirang/agent/loop.py`
- `backend/xirang/agent/context.py`
- `backend/xirang/config.py`
- `backend/xirang/api/app.py`

提交字段 `verification` 只接受：

```json
{
  "profile": "code-repair",
  "protected_paths": ["tests/"],
  "expected_change_scope": ["src/"]
}
```

或：

```json
{
  "profile": "artifact",
  "expected_artifacts": [
    {"path": "REPORT.md", "sha256": null, "content_equals": null}
  ]
}
```

约束：

- 不接受任意 verifier shell command。
- `code-repair` 要求初始工作区、可发现测试和非空 `protected_paths`；protected 路径与初始快照 SHA-256 比较。
- 路径必须是规范化的 workspace 相对路径。
- artifact 精确文本断言有独立长度上限；只给 path 且两个可选值为 `null` 是有效的存在性断言。
- 空 pipeline、未知 profile、空 `expected_artifacts` 或不满足静态前置条件在入队前返回 `invalid_request`。

### 6.2 候选快照与隔离执行

**创建**

- `sandbox/verifier/Dockerfile`
- `tests/integration/test_verifier_docker.py`
- `tests/integration/test_verifier_lifecycle.py`

**修改**

- `backend/xirang/sandbox/backend.py`
- `backend/xirang/sandbox/docker_client.py`
- `backend/xirang/workspace/store.py`
- `tests/fixtures/fake_runtime.py`
- `tests/fixtures/fake_sandbox.py`

实现顺序：

1. `finish` 后从任务沙箱冻结候选 tar，校验路径/大小并计算 SHA-256。
2. 创建独立 verifier 沙箱，网络关闭、无凭据、非 root、只读根、资源/输出/超时受限。
3. 把候选副本注入 verifier 沙箱；运行固定 runner。
4. 删除 verifier 沙箱和候选暂存；清理失败进入既有受管重试账本。
5. 验证产生的 `__pycache__`、缓存和文件修改不得回写 Agent 工作区或最终 artifact；通过时直接从已验证候选生成 `workspace.zip`，不能重新导出未绑定 digest 的工作区。

### 6.3 Pipeline 与收口

- 新事件：`verification.started`、`verification.completed`。
- 新终止原因：`verification_failed`、`verification_error`，均映射 `failed`。
- code-repair：`python-syntax-check -> pytest-runner --junitxml -> diff-analyzer?`；语法检查只解析相对初始快照新增/修改的 `.py` 文件，核心测试判定解析 JUnit XML，不正则解析人类终端输出。
- artifact：显式文件存在/SHA-256/精确文本断言。
- 所有适用 step 通过才通过；failed/error/全部 skipped 均失败关闭。
- 基础设施 error 可平台级重试一次，不消耗 LLM token；仍错误则 `verification_error`。
- 确定 failed 且剩余预算允许时，按同一 finish ID 形成结构化 Observation，最多驱动一次 LLM 纠偏。
- `max_verify_retries=1`、`verify_retry_token_cap=20_000`，并同时受原任务预算和 dead-loop 约束。
- 独立纠偏次数/token cap 耗尽且最后结果确定失败 -> `verification_failed`；原任务 iteration/token/time 预算先耗尽 -> 对应 `limit_exceeded`。
- 取消优先；墙钟预算在 verifier 和纠偏期间继续计算。

### 6.4 故障注入

至少覆盖：

- verifier pass、failed、timeout、crash、malformed output、all skipped。
- finish 后验证失败 -> 一次纠偏 -> pass。
- finish 后验证失败 -> 纠偏耗尽 -> `failed/verification_failed`。
- verifier error 重试仍失败 -> `failed/verification_error`，不再调用 LLM。
- verifier 运行中 cancel/time budget/cleanup failure。
- 受保护测试被修改、路径越界、输出截断、候选 digest 不一致。
- 并发任务候选、verifier 容器和结果不串线。

运行：

```powershell
uv run pytest tests/unit/test_verifier_pipeline.py tests/unit/test_agent_loop.py -q
uv run pytest tests/integration/test_verifier_docker.py tests/integration/test_verifier_lifecycle.py -q -m docker
```

### 6.5 Exit gate

- verifier 不在宿主执行 Agent 代码。
- 任何不确定验证结果都不能进入 `succeeded`。
- 每个 finish 有一个同 ID Observation；每个候选结果绑定 digest 和 pipeline version。
- 纠偏次数、额外 token、总墙钟均有硬上限。
- 任一终态后 verifier 容器/暂存/卷最终为 0 残留。

## 7. M9 - Git Workspace Source

### 7.1 M9-0 受控出口 gate

先完成威胁模型与可执行基准，未通过不得进入 M9-1：

- clone 不在宿主或主任务沙箱执行；主任务与 verifier 继续 `network=none`。
- fetch 沙箱只能经 internal Docker network 访问配置的 HTTPS proxy，没有直连公网默认路由。
- proxy 对初始目标和每次重定向执行精确 host allowlist、DNS 重解析、私有/保留/metadata IP 拒绝和字节上限；用本地恶意 fixture 覆盖 DNS rebinding、redirect 和 IP literal 绕过。
- 确认一个可复现、按 digest 固定的 fetch 镜像和一个部署级 proxy 实现；Xirang 首批只实现 proxy 契约/适配，不手写通用转发代理。
- 没有合格 proxy/allowlist 的部署必须保留 ZIP/空工作区能力，并对 Git 请求返回 `503 workspace_source_unavailable`。

### 7.2 文件与契约

**创建**

- `backend/xirang/contracts/workspace_source.py`
- `backend/xirang/workspace/git_source.py`
- `sandbox/git-fetch/Dockerfile`
- `tests/unit/test_git_source.py`
- `tests/integration/test_git_source_docker.py`
- `tests/integration/test_git_source_egress.py`

**修改**

- `backend/xirang/config.py`
- `backend/xirang/contracts/ports.py`
- `backend/xirang/api/errors.py`
- `backend/xirang/api/routes.py`
- `backend/xirang/api/app.py`
- `backend/xirang/scheduler/scheduler.py`
- `backend/xirang/workspace/store.py`
- `backend/xirang/workspace/export.py`
- `.env.example`
- `tests/unit/test_contracts.py`
- `tests/unit/test_routes.py`
- `tests/unit/test_scheduler.py`
- `tests/integration/test_workspace_export.py`

实现规则：

- `POST /tasks` 新增可选 JSON form 字段 `workspace_source`，只接受 P-TASK 的 `type/url/ref/depth`；与 `workspace` ZIP 互斥。不得增加 `repo_url` 等第二套别名。
- URL 只允许公开匿名 HTTPS、443、精确 allowlist host；拒绝 userinfo/query/fragment/IP literal/自定义端口和所有本地协议。`depth` 为 1–50；`ref` 是完整 commit ID 或经 `git check-ref-format` 验证的单一 branch/tag，不接受 refspec/前导选项。
- 配置至少包含固定 fetch image digest、HTTPS proxy、host allowlist、transfer bytes、checkout bytes/files/single-file、CPU/内存/PID 和 120s 墙钟上限；proxy/allowlist 未配置时功能失败关闭。
- Git 子进程只用 argv；使用隔离 HOME/config/template，禁 hooks、submodule、LFS smudge、tags 和交互式凭据。任何用户值都不能进入 shell、Git config key 或 refspec。
- fetch 在 `task.started` 和首个 LLM 调用前完成；checkout 后复用 D7 路径/大小规则并拒绝 symlink，再注入主任务沙箱。错误收口 `failed/workspace_error`，取消优先且不调用 LLM。
- `.git` 只在主任务工作树中保留，平台快照/diff/protected path、verifier 副本和最终 `workspace.zip` 必须排除；导出器不得跟随 `.git` 替换出来的 symlink。
- `task.created`/snapshot 只记录 source 类型和规范化 host，不记录完整 URL、proxy header 或凭据。
- 同一 `Idempotency-Key` 保持 MVP“返回首个任务句柄”语义；客户端重试必须复用完全相同的 task/source/verification 输入，平台不因此二次 clone。

### 7.3 测试与故障注入

使用本地 bare Git repo、HTTPS endpoint 和 deny/allow proxy fixture，不依赖公网：

1. 空工作区、ZIP 与 Git 三条兼容路径；ZIP+Git、畸形 JSON 和非法 URL 入队前拒绝。
2. branch/tag/commit、depth 边界、未知 ref、超时、传输超限、checkout 超限、symlink、损坏 pack。
3. userinfo、query、custom port、IP literal、localhost、RFC1918、metadata、DNS rebinding、跨 host redirect、proxy 绕过全部拒绝。
4. pending clone 取消、控制面 shutdown、fetch 进程崩溃、Docker 404 和清理重试；终态后 fetch 容器/网络/暂存为 0。
5. 证明主任务和 verifier 无网、控制面宿主没有 Git 子进程、日志/事件无 proxy/URL 凭据。
6. 证明 Agent 任务内可运行本地 `git status/diff`，但 verifier 和 artifact 都没有 `.git`；平台摘要不随 Agent 篡改 `.git` 改变。
7. 端到端 Git source + `code-repair` verifier，确认 clone 只发生一次且失败前不调用 LLM。

```powershell
uv run pytest tests/unit/test_git_source.py tests/unit/test_routes.py tests/unit/test_scheduler.py -q
uv run pytest tests/integration/test_git_source_docker.py tests/integration/test_git_source_egress.py tests/integration/test_workspace_export.py -q -m docker
```

### 7.4 Exit gate

- M9-0 全部负向网络测试通过；不存在宿主 clone、直连公网或主任务放网路径。
- 公开 Git source、ZIP、空工作区以及与 M8 verifier 的组合测试全绿。
- clone 失败/取消/超限不调用 LLM，终态唯一，最终资源和暂存 0 残留。
- `.git` 的任务内保留与 verifier/artifact 排除均有磁盘级断言。
- 与 ZIP 基线比较准备阶段墙钟 P50/P95、传输字节和失败分类；不只报告 clone 成功。

## 8. U0 - UI 基座 PoC

### 8.1 文件

**创建**

- `frontend/package.json`
- `frontend/pnpm-lock.yaml`
- `frontend/tsconfig.json`
- `frontend/vite.config.ts`
- `frontend/src/app/`
- `frontend/src/domain/`
- `frontend/src/upstream/agent-canvas/`
- `frontend/src/upstream/agent-canvas/UPSTREAM.md`
- `frontend/THIRD_PARTY_NOTICES.md`
- `frontend/tests/`

固定上游：`OpenHands/OpenHands@d743ebbc459b6d884377836cad51527fa731e763`、`@openhands/agent-canvas@1.6.1`。

### 8.2 PoC 规则

- 用 Xirang mock domain objects 完成一套工作台产品概念，并验证至少一种 Action/Observation 投影、Files 和 Diff 的提取或改写路径。
- 在接入真实 API 前，按 `docs/ui-design-phase2.md` §3.5 提交标杆状态包，并通过其 §11 的方向感、信息层级、证据可达、错误恢复与完成度评审；对齐体验品质，不以竞品像素相似度验收。
- Terminal 与 Browser 逐项决定提取或参考重写，不追求复用比例。
- 移除 OpenHands Agent Server、Socket.IO、Automation、ACP、鉴权、TaskStore 和 Git/MCP 领域依赖。
- 上游组件只消费 Xirang mock domain objects，不直接请求 API。
- 每个复制文件记录原路径、commit、MIT 声明和本地改动。

验证：

```powershell
pnpm --dir frontend install --frozen-lockfile
pnpm --dir frontend run typecheck
pnpm --dir frontend run test
pnpm --dir frontend run build
```

Exit gate：无 OpenHands 服务也能构建、测试和渲染；bundle 不含 Socket.IO/Automation 运行路径；许可证清单完整。

## 9. U1 - 真实 MVP 任务工作台

### 9.1 模块

- `frontend/src/xirang-api/`：REST、SSE、artifact 客户端。
- `frontend/src/domain/`：Task/Event/Usage 实体、reducer、schema 校验。
- `frontend/src/features/task-create/`
- `frontend/src/features/task-timeline/`
- `frontend/src/features/task-status/`
- `frontend/src/features/workspace/`
- `frontend/src/features/workspace/zip-worker.ts`：artifact ZIP 目录索引与按需解压，不在主线程展开整包。
- `frontend/src/features/artifacts/`

### 9.2 行为

- 第一版同源部署、单一可信用户；成功终态从 `workspace.zip` 按需展示只读 Files/Editor。ZIP 在 Web Worker 中先索引再按需解压，文本预览默认不超过 1 MiB，HTML/SVG 不作为 DOM 执行。运行中 Files 和 Diff 显示带原因禁用态，不新增未设计的容器读取 API。
- TanStack Query 管 snapshot；Zustand 管当前任务实时投影与局部 UI 状态。
- 初始 snapshot -> SSE；按 `Last-Event-ID` 重连；重复按 ID+内容去重。
- event ID 缺口或同 ID 内容冲突触发 resync，不猜测事件。
- M6 前的历史事件缺少 `tool_call_id` 时，按 `event_id` 升序依 D6 顺序契约做确定性配对并标 `provenance=ordinal`（见 `ui-design-phase2.md` §5.1 裁决），不依赖到达顺序猜测；M6 后带 `tool_call_id` 的事件以 ID 为唯一键。
- `task.terminal` 后二次 snapshot 对账，只有一致后停止重连。
- 支持任务创建；工作区来源以分段控件三选一：空工作区、ZIP 上传、公开 HTTPS Git。Git 表单只含 URL/ref/depth，并明确展示匿名/allowlist 边界；`workspace_source_unavailable` 和 clone 后 `workspace_error` 是不同状态。
- 支持 Idempotency-Key、取消、六状态、七个 MVP 事件、`termination_pending`、预算、产物下载与过期。
- 本地最近任务句柄只存导航索引，不冒充后端持久历史。
- UI 不显示 planning、steering、HITL、交互式 shell 或 Desktop 可用按钮。

### 9.3 测试

- Adapter contract tests：真实 API fixture 与异常 schema。
- Task create tests：空/ZIP/Git 三种互斥来源、字段校验、同 key 重试、503 capability unavailable 和异步 clone failure。
- Reducer tests：重复、乱序、缺口、冲突、终态后迟到事件。
- ZIP worker tests：路径清单、1 MiB 文本预览上限、二进制元数据、HTML/SVG 不执行、损坏 ZIP 和 worker 取消。
- Playwright：创建任务、取消 pending/running、SSE 断线重连、终态、产物下载失败。
- Playwright：成功产物的只读文件树/文本预览、大文件与二进制状态；运行中 Files/Diff 不发请求且明确不可用。
- 桌面/移动视口截图；无文本重叠、无卡片嵌套，关键状态与操作在布局变化后仍清楚可达。

```powershell
pnpm --dir frontend run typecheck
pnpm --dir frontend run test
pnpm --dir frontend run build
pnpm --dir frontend exec playwright test
```

Exit gate：UI 与 API/CLI 对同一任务的终态、usage、artifact availability 和 last event ID 一致；故障注入不产生假终态或重复行动卡片。

## 10. U2 - Phase 2 增量投影（首批后）

前置：M6、M7、M8、M9 全部通过。

- 按 `tool_call_id` 投影 Action/Observation，缺失/重复/冲突单独显示。
- 清楚分离平台终态、Agent finish、verifier outcome，不要求三者采用固定布局。
- 显示 `verified_baseline/experimental/incompatible` 及证据版本。
- 使用四模型 campaign 的脱敏轨迹 fixture。
- 增加两个 Phase 2 verification 事件，不能继续按“七事件”硬编码。
- 显示 Git source 准备阶段、受控出口不可用、clone/checkout/资源校验失败的用户可读诊断，但不显示 proxy 或凭据细节。

Exit gate：三层结果组合、verifier error、model admission 和 ID 配对 contract tests 全覆盖。

## 11. Browser/Desktop 后续放行条件

Browser-0 与 Desktop-0 是镜像/管线 PoC 证据，不是平台能力。启动 Browser-1/Desktop-1 前必须单独批准：

1. 每任务 Broker sidecar、宿主 loopback 随机端口和控制面反向代理的威胁模型。
2. 从 Docker 当前默认拒绝式 seccomp 派生生产 profile，并以正/负向测试关闭当前 `SCMP_ACT_ALLOW` PoC 缺口。
3. 受控出口真实目标域、DNS/IP 防绕过、凭据代理和下载类型。
4. `/config` profile 与独立 `/downloads` 卷的导出/清理策略。
5. 断线不静默交还 Agent；同用户重连、租约到期和取消语义。
6. Browser/Broker/Desktop 资源组的原子停止、删除和故障注入。
7. 真实网页、多标签和并发下的 P50/P95、内存、PIDs、`/dev/shm`、带宽与单位任务成本。
8. Desktop-0 自建镜像、固定 digest、运行命令和结果文件进入仓库，替代不可复核的“8/8 已通过”草案。

Webtop 只作功能/性能反例；旧 OpenDevin sandbox 和完整 OpenHands Runtime 均不进入依赖。

## 12. 第二轮发布门禁

第二轮首批只有同时满足以下条件才可标记完成：

- M6/M7/M8/M9/U0/U1 各自 Exit gate 全部通过。
- `uv run python scripts/verify.py --docker` 全绿。
- 百炼真实模型基线不低于既有 Stage 2 门槛；失败样本按模型/供应商/平台/沙箱/verifier 分类。
- 与基线比较客观正确率、LLM 调用数、tokens、墙钟 P50/P95、429、终态唯一率和残留率，不只报告“测试通过”。
- 全仓凭据扫描无命中；事件、日志、前端 fixture 和截图不含真实凭据。
- README 只把实际通过 gate 的能力标记 available；其余继续标 gated/experimental/deferred。

建议提交边界：M6、M7、M8、M9、U0、U1 各一个聚焦提交；U2 和 Browser/Desktop 单独提交。提交信息使用中文。
