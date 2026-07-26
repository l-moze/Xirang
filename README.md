# Xirang（息壤）

## 项目简介

Xirang 是一个 Cloud Agent Platform 项目。用户提交自然语言任务后，平台在云端隔离环境中运行自主 Agent；Agent 通过 LLM 推理和工具调用持续执行任务，并在结束时返回结果。

## 项目目标

- 建立清晰、可控的 Agent 执行闭环。
- 支持任务编排、隔离执行、LLM 集成与工具调用。
- 为后续能力扩展保留稳定的产品边界。

## 当前阶段

M0 基盘、M1 Agent Core、M2 Docker 沙箱、M3 Workspace、M4 平台闭环（调度/API/SSE/生命周期）与 M5 真实 LLM 接入已落地并完成验证。已建立产品规格、MVP 技术设计、后续扩展边界和 Agent 协作规范。

[spec.md](./spec.md) 是当前项目唯一的产品规格；技术调研用于提供参考，不替代产品规格。

技术实现决策（协议、选型、模块拆分、预算默认值）以 [docs/design.md](./docs/design.md) 为准；它与 spec.md 冲突时，先修订 spec.md 再同步设计文档。

后续扩展候选统一记录在 [docs/roadmap.md](./docs/roadmap.md)；该文件不构成当前需求、设计决策或开发计划。

## 仓库结构

```text
.
├── README.md       # 项目入口
├── AGENTS.md       # AI Agent 协作规范
├── spec.md         # 产品规格
├── docs/
│   ├── design.md   # 技术设计（MVP 实现决策）
│   └── roadmap.md  # 后续扩展候选（非当前承诺）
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

`.env` 已被 `.gitignore` 排除。OpenRouter 和 Groq 使用 OpenAI Chat
Completions 兼容根地址（分别为 `https://openrouter.ai/api/v1` 与
`https://api.groq.com/openai/v1`），不要把 `/responses` 路径填入
`XIRANG_LLM_BASE_URL`。真实 API Key 不应提交、写入日志或发到协作消息中。

## 后续方向

后续工作将围绕最小 Agent 闭环、沙箱与隔离执行、LLM 与工具接入、任务调度和可扩展性逐步推进。具体范围以 `spec.md` 为准。
