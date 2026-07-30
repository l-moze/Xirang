<p align="center">
  <img src="./assets/readme/hero.svg" width="100%" alt="Xirang：在隔离沙箱中运行可观察、可取消、有预算边界的自主 Agent">
</p>

Xirang（息壤）是一个 Cloud Agent Platform。用户提交自然语言任务和可选工作区后，平台为任务创建独立 Docker 沙箱，驱动 Agent 在“决策 → 行动 → 观察”闭环中持续执行，并通过 Web 工作台呈现实时轨迹、终态和工作区产物。

> 当前仓库面向可信提交者和单控制面实例，用于验证自主 Agent 的执行闭环、隔离边界与产品体验；它不是生产级多租户服务。

## 真实工作台

<p align="center">
  <img src="./frontend/tests/e2e/screenshots/state-pack/success-terminal-desktop.png" width="100%" alt="Xirang 工作台展示任务状态、Agent 行动、命令输出和完成结果">
</p>

工作台直接消费 Xirang 的 REST、SSE 与 artifact 契约，不维护第二套任务状态机。它支持创建任务、观察 Action/Observation 轨迹、取消执行、断线重连、终态对账，以及浏览成功任务导出的只读文件；桌面与窄屏状态均有 Playwright 截图测试。

## Xirang 关注什么

Xirang 的重点不是让 Agent “看起来正在工作”，而是让一次自主执行具有可核对的因果链和明确的资源边界。

- **执行事实来自事件**：每次有效或无效行动都形成记录，并与唯一观察结果配对；SSE 只是 EventLog 的实时投影，可按 `Last-Event-ID` 重放。
- **隔离优先于命令猜测**：Agent 生成的命令被视为不可信负载。平台依靠任务级容器、非 root、只读根文件系统、资源限额、默认断网和确定性清理建立边界，而不是维护脆弱的命令关键词黑名单。
- **完成语义不混写**：平台终态、Agent 的 `finish` 声明和结果是否客观正确是三个不同层次。当前 `succeeded` 只表示合法收口完成；在 verifier 通过独立 gate 前，平台不会把它描述为“结果已验证”。
- **失败必须可诊断**：取消、预算耗尽、模型错误、供应商协议错误、沙箱错误、工作区错误和清理错误具有独立终止原因，不以模糊的通用失败掩盖。

## 当前支持范围

**MVP 已验收**

- **单 Agent 执行闭环**：每轮至多一个行动；当前工具集为 `bash` 与 `finish`。
- **Docker 任务沙箱**：每任务独立环境；默认无网络；命令与工作区均受资源限制。
- **调度与生命周期**：单控制面、有界 FIFO、固定并发、取消、预算终止与清理重试。
- **工作区**：支持空目录或 ZIP；成功任务导出 `workspace.zip`，运行中不提供工作区读取。
- **REST / SSE**：提供任务创建、查询、取消、事件回放与 artifact 下载。

**已接入的 Phase 2 增量**

- **UI-0/UI-1 工作台**：实时投影轨迹与终态，并浏览成功任务产物；最近任务索引仅存浏览器本地。
- **M6 可审计 Trace**：记录调用身份和版本元数据，不改变 MVP 公开状态机。
- **M7 Provider / Model Profile**：启动时冻结一个 profile，不做逐任务选模、自动路由或静默降级。
- **M7.5 供应商协议纠偏**：只处理可明确识别的工具协议拒绝；有界重试且失败关闭。

**尚未进入可运行路径**

- **公开 Git 工作区**：当前只有 URL/ref/depth 的失败关闭式输入校验；真实 clone 尚未通过 M9 出口 gate。
- **结果 verifier**：M8 是已批准目标；当前 `succeeded` 不代表结果客观正确。
- **持久执行会话**：任务与事件仍保存在进程内存中，控制面重启后不可恢复。
- **Browser / Desktop**：只有 PoC 和 gated 设计，工作台明确显示不可用。

Responses Transport、Agent Capability Core、steering、计划审批、HITL、多 Agent、长期记忆和生产级多租户也尚未进入当前可运行路径。完整状态以 [Phase 2 产品规格 §0](./docs/spec-phase2.md#0-契约状态与开发放行范围) 与 [实施计划](./docs/implementation-plan-v2.md) 为准。

## 一次任务如何运行

```mermaid
flowchart LR
    User[自然语言任务<br/>+ 可选工作区] --> API[Task API]
    API --> Queue[有界 FIFO 调度]
    Queue --> Sandbox[任务级 Docker 沙箱]
    Sandbox --> Decide[LLM 决策]
    Decide --> Action[工具行动]
    Action --> Observe[观察结果]
    Observe -->|继续| Decide
    Observe -->|finish / cancel / limit / error| Finalize[收口与清理]
    Finalize --> Result[终态 + 事件 + workspace.zip]
    API -. SSE / REST .-> Workbench[Web 工作台]
    Result -.-> Workbench
```

1. `POST /tasks` 校验任务和工作区，写入 `pending` 快照并进入有界队列。
2. Worker 获得执行槽，准备工作区与沙箱；准备完成后任务进入 `running`。
3. Agent 调用 LLM 产生一个行动，平台校验并执行，再把唯一观察结果反馈给下一轮。
4. Agent `finish`、用户取消、预算触发或不可恢复错误会停止新的决策并进入收口。
5. 平台确认执行环境停止后才公开终态；成功路径还要求工作区导出完成。

## 快速开始

前置条件：Python 3.11+、[uv](https://docs.astral.sh/uv/)、Docker Desktop、Node.js 与 pnpm。

### 1. 安装依赖并构建沙箱

```bash
uv sync --locked
pnpm --dir frontend install --frozen-lockfile
docker build -t xirang-sandbox:dev sandbox/
```

### 2. 配置 LLM

```bash
cp .env.example .env
# 只替换所选 Provider 的 API Key、模型和兼容 API 根地址
```

PowerShell：

```powershell
Copy-Item .env.example .env
```

`.env.example` 默认给出 OpenRouter 配置，也提供 Groq 示例。可选的 `XIRANG_LLM_PROVIDER_PROFILE` 注册值为 `openai-compat`、`openrouter`、`groq` 和 `bailian`；当前 adapter 只使用 OpenAI Chat Completions 兼容协议，不要把 `/responses` 填入 `XIRANG_LLM_BASE_URL`。

`.env` 已由 `.gitignore` 排除。不要提交 API Key，也不要把真实凭据写入日志、测试夹具或协作消息。

### 3. 启动控制面与工作台

分别启动两个终端：

```bash
uv run --env-file .env uvicorn xirang.api.app:build_default_app --factory --host 127.0.0.1 --port 8787
```

```bash
pnpm --dir frontend dev
```

打开 `http://127.0.0.1:5173`，提交一个任务：

```text
在空工作区创建 fizzbuzz.py，实现 1–100 的 FizzBuzz，并用 python 运行验证输出。
```

控制面默认只监听 `127.0.0.1` 且不提供认证。不要直接暴露到公网；外部部署必须由可信入口补充访问控制。

## 最小 API 闭环

只使用控制面时，可以直接通过 HTTP 创建任务。`Idempotency-Key` 在当前进程生命周期内避免客户端重试造成重复入队。

```bash
curl -sS -X POST http://127.0.0.1:8787/tasks \
  -H "Idempotency-Key: readme-demo-001" \
  -F "task=在空工作区创建 hello.txt，写入 hello from Xirang，然后调用 finish。"
```

响应会包含 `task_id`、`status` 和 `created_at`。把下面的 `<task_id>` 替换为实际值：

```bash
# 查询权威快照
curl -sS http://127.0.0.1:8787/tasks/<task_id>

# 订阅事件；断线后可携带 Last-Event-ID 继续回放
curl -N http://127.0.0.1:8787/tasks/<task_id>/events
curl -N -H "Last-Event-ID: 3" http://127.0.0.1:8787/tasks/<task_id>/events

# 仅当 status=succeeded 且 artifact_available=true 时下载
curl -OJ http://127.0.0.1:8787/tasks/<task_id>/artifacts/workspace.zip
```

主要接口：

- `POST /tasks`：提交任务文本和可选工作区 ZIP。
- `GET /tasks/{task_id}`：查询状态、终止原因、预算使用和产物信息。
- `GET /tasks/{task_id}/events`：订阅并回放 SSE 事件。
- `POST /tasks/{task_id}/cancel`：取消等待中或运行中的任务。
- `GET /tasks/{task_id}/artifacts/workspace.zip`：下载成功任务的最终工作区。
- `GET /health`：检查控制面进程是否可响应。

完整字段和错误契约由 [MVP 技术设计 D2/D16](./docs/design.md#d2-api-契约) 负责。

## 项目阶段与权威文档

MVP / v1 的 M0–M5 是已实现并验收的产品基线。仓库已接入部分 Phase 2 代码增量，但 Phase 2 目标文档本身不代表功能已经实现；每项能力只有通过对应 exit gate 后才能标记为可用。

| 权威文档 | 负责回答 |
| --- | --- |
| [MVP 产品规格](./spec.md) | 当前已验收的产品语义与边界 |
| [MVP 技术设计](./docs/design.md) | 当前已实现的架构与冻结契约 |
| [Phase 2 产品规格](./docs/spec-phase2.md) | 已批准的目标产品行为 |
| [Phase 2 技术设计](./docs/design-phase2.md) | 已批准的目标技术契约 |
| [Phase 2 UI 设计](./docs/ui-design-phase2.md) | 工作台体验、投影与安全 gate |
| [Phase 2 实施计划](./docs/implementation-plan-v2.md) | 开发顺序、依赖与 exit gate |
| [证据矩阵](./docs/phase2-evidence-matrix.md) | 论文、竞品、源码和实验依据 |
| [Desktop-0 实验](./docs/desktop0-webtop-experiment-2026-07-28.md) | Webtop 功能证据、生产 gate 失败与资源数据 |
| [Roadmap](./docs/roadmap.md) | 尚未进入批准契约的候选方向 |

同一主题出现跨阶段差异时，MVP 文档记录已实现历史行为，Phase 2 文档记录已批准目标行为，不视为冲突。行为与文档发生差异时，先以对应阶段产品规格裁定，再同步技术设计、实施计划、实现和测试。

## 验证

统一验证入口会运行 Ruff lint、Ruff format、mypy、单元测试与非 Docker 集成测试：

```bash
uv run python scripts/verify.py
```

追加 Docker 集成测试：

```bash
uv run python scripts/verify.py --docker
```

前端验证：

```bash
pnpm --dir frontend run typecheck
pnpm --dir frontend run test
pnpm --dir frontend run build
pnpm --dir frontend exec playwright test
```

真实 LLM E2E 需要显式启用，不进入默认验证：

```bash
uv run --env-file .env pytest tests/e2e -q
```

## 仓库结构

```text
backend/xirang/   FastAPI 控制面、Agent Loop、调度、沙箱与工作区
frontend/         React 任务工作台、领域投影与前端测试
sandbox/          任务沙箱与 Browser-0 PoC 镜像
tests/            单元、集成、真实 LLM E2E 与版本化轨迹夹具
scripts/          跨平台验证入口
docs/             MVP / Phase 2 设计、实施计划与证据
```
