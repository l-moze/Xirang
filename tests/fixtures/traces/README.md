# 版本化轨迹 fixture（Phase 2 M6 / Gate 0）

本目录保存**脱敏、自包含、版本化**的最小任务轨迹，用于回归验证平台
`tool_call_id` 因果配对、`finish_accepted` Observation 与版本化 `run_metadata`
（`docs/implementation-plan-v2.md` §4、`docs/design-phase2.md` P-GATE0-1）。

## 约束

- **脱敏**：不得包含任何 API Key、Cookie、Desktop/Broker token、真实 base URL、
  Header 或完整敏感文件内容。命令、参数与 Observation 均为构造的最小示例。
- **自包含**：CI 与新 clone 只依赖本目录，不得依赖本地 `campaign/`（后者被
  `.gitignore` 排除、不随仓库分发）。
- **版本化**：每个 fixture 必带 `schema_version` 与 `run_metadata`
  （`harness_version` / `system_prompt_version` / `tool_schema_version` /
  `provider_profile_id` / `model`）。旧的、缺少这些字段的 MVP 轨迹按可选投影
  读取，不在此目录内维护。

## 配对不变量（每个 fixture 都必须满足）

1. 每个非空平台 `tool_call_id` 恰好对应一个同 ID `tool.observation`；配对靠
   平台 ID，不靠相邻 `event_id`。
2. `agent.action.provider_tool_call_id` 原样保留供应商 ID，仅用于 LLM 协议
   回填；跨轮重复允许，同一响应内重复或缺失属协议违规。
3. `finish` 产生 `finish_accepted` Observation（未配置 verifier 时），不再是
   无 Observation 的例外。
4. 无 tool call 的纠偏事件两个 ID 均为 `null`，不生成 Observation。

## schema-v1 轨迹

`schema-v1/` 覆盖五条最小轨迹：

| 文件 | 轨迹 | 要点 |
|---|---|---|
| `bash.json` | bash → finish | bash 与 finish 各有一个同平台 ID 的 Observation |
| `bash-cancelled.json` | bash Action → cancel → cancelled Observation | 用运行时真实可产生的非相邻事件证明配对不依赖相邻 `event_id` |
| `invalid.json` | 非法工具调用 → finish | 无效候选获得平台 ID 与错误 Observation，不进入沙箱 |
| `finish.json` | 直接 finish | finish 产生 `finish_accepted` Observation |
| `no-tool-call.json` | 纯文本 → finish | 纯文本纠偏事件两个 ID 均为 null、无 Observation |
