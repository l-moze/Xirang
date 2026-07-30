# Xirang（息壤）

## 项目简介

Xirang 是一个 Cloud Agent Platform 项目。用户提交自然语言任务后，平台在云端隔离环境中运行自主 Agent；Agent 通过 LLM 推理和工具调用持续执行任务，并在结束时返回结果。

## 项目目标

- 建立清晰、可控的 Agent 执行闭环。
- 支持任务编排、隔离执行、LLM 集成与工具调用。
- 为后续能力扩展保留稳定的产品边界。

## 当前阶段

M0 基盘、M1 Agent Core、M2 Docker 沙箱、M3 Workspace、M4 平台闭环（调度/API/SSE/生命周期）与 M5 真实 LLM 接入已落地并完成验证。MVP / v1 是当前已实现基线；Phase 2 目标契约已批准，第二轮首批开发范围为 Gate 0 Trace、Provider/Model Profile、Responses Transport（M7R）、供应商侧工具协议纠偏（M7.5）、受限 verifier、公开 Git 工作区来源（M9）、任务执行会话（M10）、Agent Capability Core（M11）与 UI-0/UI-1。批准目标不等于代码已经支持。

- 当前 Active 产品规格：[spec.md](./spec.md)（MVP / v1）。
- 当前 Active 技术设计：[docs/design.md](./docs/design.md)（MVP / v1）。
- Phase 2 已批准目标产品与技术设计：[docs/spec-phase2.md](./docs/spec-phase2.md)、[docs/design-phase2.md](./docs/design-phase2.md)。
- Phase 2 UI 设计：[docs/ui-design-phase2.md](./docs/ui-design-phase2.md)，采用 OpenHands Agent Canvas 提取式二开，不采用 OpenHands Runtime。
- Phase 2 Active 实施计划：[docs/implementation-plan-v2.md](./docs/implementation-plan-v2.md)。
- 可审计证据矩阵：[docs/phase2-evidence-matrix.md](./docs/phase2-evidence-matrix.md)，属于设计依据，不是规范性契约。`campaign/` 中的原始模型结果是本地材料且不随仓库分发；开发门禁不得只依赖该目录。
- Desktop-0 Webtop 真实 Docker 准入实验：[docs/desktop0-webtop-experiment-2026-07-28.md](./docs/desktop0-webtop-experiment-2026-07-28.md)，记录功能基线、生产 gate 失败与资源数据。

Phase 2 条款按 `docs/spec-phase2.md` §0 区分 Build now、Gated、Experimental 和 Deferred。只有通过对应实现 gate 的能力才能在本 README 标记 available；M10 仅包含单部署任务会话持久化/投影和有限重启语义，PostgreSQL 专用队列、独立 Worker、lease/fencing、Browser/Desktop、planning、steering、HITL 和多租户不在首批。

## 仓库结构

```text
.
├── README.md       # 项目入口
├── AGENTS.md       # AI Agent 协作规范
├── spec.md         # Active 产品规格（MVP / v1）
├── docs/
│   ├── design.md                    # Active 技术设计（MVP / v1）
│   ├── spec-phase2.md               # Phase 2 已批准目标产品契约
│   ├── design-phase2.md             # Phase 2 已批准目标技术契约
│   ├── ui-design-phase2.md          # Phase 2 UI 目标契约与 gates
│   ├── implementation-plan-v2.md    # 第二轮 Active 实施计划
│   ├── phase2-evidence-matrix.md    # 论文/竞品/源码/实验证据
│   ├── desktop0-webtop-experiment-2026-07-28.md
│   │                                  # Desktop-0 固定镜像准入实验
│   ├── archive/
│   │   └── implementation-plan-mvp-v1.md
│   └── roadmap.md                   # 尚未进入 Phase 2 契约的候选
└── 调研报告/       # 前期技术调研与交叉审计
```

## 开发与验证

项目使用 [uv](https://docs.astral.sh/uv/) 管理依赖（Python ≥ 3.11）：

```bash
uv sync --locked
```

统一验证入口（跨平台，聚合 Ruff lint、Ruff format 检查、mypy、单元测试与非 Docker 集成测试；加 `--docker` 追加 Docker 集成测试，Docker 不可用时显式失败而不是跳过）：

```bash
uv run python scripts/verify.py
uv run python scripts/verify.py --docker
```

等价的单条命令：

```bash
uv run ruff check backend tests
uv run ruff format --check backend tests
uv run mypy backend
uv run pytest tests/unit -q
```

Docker 集成测试（需本机 Docker Desktop 与已构建的沙箱镜像）：

```bash
docker build -t xirang-sandbox:dev sandbox/
uv run pytest tests/integration -q -m docker
```

真实 LLM E2E（显式启用，不进入默认验证）：

```bash
cp .env.example .env
# 编辑 .env，只替换所选 Provider 的 API Key
uv run --env-file .env pytest tests/e2e -q
```

PowerShell 可使用：

```powershell
Copy-Item .env.example .env
# 编辑 .env 后直接运行：
uv run --env-file .env pytest tests/e2e -q
```

`.env` 已被 `.gitignore` 排除。当前已实现的 adapter 仍使用 OpenAI Chat
Completions；OpenRouter 和 Groq 的兼容根地址分别为
`https://openrouter.ai/api/v1` 与 `https://api.groq.com/openai/v1`，不要把
`/responses` 路径填入 `XIRANG_LLM_BASE_URL`。M7R 是尚待实现和验收的
Phase 2 目标；通过对应 gate 前不得把 Responses 标记 available。真实 API Key
不应提交、写入日志或发到协作消息中。

## 后续方向

第二轮开发按 `docs/implementation-plan-v2.md` 的 M6 Trace、M7 Provider/Model Profile、M7R Responses Transport、M7.5 Protocol Correction、M8 Verifier、M9 Git Workspace Source、M10 Task Execution Session、M11 Agent Capability Core 与 UI-0/UI-1 推进；复杂分布式调度仍在 roadmap，Browser/Desktop 仍等待独立安全 gate。当前可运行行为仍以 `spec.md` / `docs/design.md` 为准；Phase 2 能力只有在实现并通过对应 gate 后才能在本 README 标记 available。
