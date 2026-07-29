# Xirang 技术设计（MVP / v1）

> **阶段说明与适用范围**
>
> 本文件是 **MVP / v1** 阶段的技术设计基线（D1–D16），对应已实现并验收的 M0–M5。它是 MVP 阶段的技术 Single Source of Truth，**不是永久冻结的系统宪法**。
>
> Phase 2 及后续阶段的技术设计以 `docs/design-phase2.md` 为准；对应产品范围以 `docs/spec-phase2.md` 为准；实施计划以 `docs/implementation-plan-v2.md` 为准。M0–M5 历史实施计划已归档为 `docs/archive/implementation-plan-mvp-v1.md`。
>
> 本文件的 D16 冻结契约是 **MVP 阶段并行实现的基准**。Phase 2 若要扩展终止原因、事件类型、API 路由、状态机或工具集，必须在 `docs/design-phase2.md` 中定义 Phase 2 契约，而不是原地改写本文件的 MVP 契约。本文件的实现决策与验收基线作为历史记录保留。

本文件承载 MVP 的技术实现决策。产品语义与验收标准以 `spec.md` 为准；两者冲突时，先修订 `spec.md`，再同步本文件。

未进入 MVP 的候选方向只记录在 `docs/roadmap.md`，不构成本设计的依赖、预留任务或交付承诺。

## D1 总体架构

MVP 采用单控制面进程、单 Agent、每任务一个 Docker 沙箱的结构：

```mermaid
flowchart LR
    Client[API Client] --> API[TaskService]
    API --> Store[TaskStore]
    API --> Scheduler[BoundedTaskScheduler]
    API --> Events[EventBroker]
    API --> Workspace[WorkspaceStore]
    Scheduler --> Runner[AgentRunner]
    Runner --> LLM[LLMAdapter]
    Runner --> Tools[ToolDispatcher]
    Tools --> Sandbox[SandboxBackend]
    Workspace --> Sandbox
    Runner --> Store
    Runner --> Events
```

核心职责：

- `TaskService`：校验请求、创建任务、查询状态、取消任务和提供产物下载。
- `BoundedTaskScheduler`：维护有界 FIFO 队列和固定并发执行槽。
- `AgentRunner`：执行 LLM 决策、工具行动、观察回填、预算检查和终态收口。
- `LLMAdapter`：隔离模型协议、请求参数、usage 统计和供应商差异。
- `ToolDispatcher`：校验并分发 `bash` 与 `finish` 工具。
- `SandboxBackend`：创建、执行、停止和销毁 Docker 沙箱。
- `WorkspaceStore`：校验工作区输入、注入沙箱、导出产物和执行留存清理。
- `TaskStore`：保存任务快照、完整事件日志和运行句柄。
- `EventBroker`：向每个 SSE 订阅者提供独立、可回放的事件流。

## D2 API 契约

FastAPI 提供以下接口：

| 方法 | 路由 | 行为 |
| --- | --- | --- |
| `POST` | `/tasks` | 以 `multipart/form-data` 提交任务文本和可选工作区 ZIP，成功返回 `202` |
| `GET` | `/tasks/{task_id}` | 返回任务状态、结果、终止原因、预算使用和产物信息 |
| `POST` | `/tasks/{task_id}/cancel` | 请求取消 `pending` 或 `running` 任务 |
| `GET` | `/tasks/{task_id}/events` | SSE 事件流，支持 `Last-Event-ID` 回放 |
| `GET` | `/tasks/{task_id}/artifacts/workspace.zip` | 下载成功任务导出的最终工作区 |
| `GET` | `/health` | 仅表示控制面进程可响应 |

`POST /tasks` 字段：

- `task`：必填 UTF-8 文本，默认最大 16,000 字符。
- `workspace`：可选 ZIP 文件；未提供时创建空工作区。

创建响应至少包含 `task_id`、`status=pending`、`created_at`。任务 ID 使用 UUID4，由平台生成，用户不能指定容器名称、镜像、挂载、环境变量或网络模式。

`POST /tasks` 接受可选 `Idempotency-Key` 请求头：在当前进程生命周期内（上限 24 小时）携带相同键的重复提交返回首次创建的任务句柄，不重复入队、不重复消耗预算。进程重启后键失效。客户端无该键时每次提交都创建新任务。

队列已满时返回 `429`。不存在的任务返回 `404`。取消已进入内部收尾阶段或终态的任务返回当前状态，不重复改变终态。

任务查询响应至少包含：

```text
task_id
status
created_at / started_at / finished_at
final_message
termination_reason
error
usage: iterations / prompt_tokens / completion_tokens / elapsed_ms
artifact_available
termination_pending
last_event_id
```

`termination_pending`：任务执行活动已结束但环境停止尚未确认时为 `true`；此时 `status` 仍为 `running`，不代表 Agent 在执行新的决策或行动。

MVP 不实现用户认证，服务默认只监听 `127.0.0.1`。对外暴露时必须由部署环境提供可信入口和访问控制；直接暴露到公网不属于支持范围。

## D3 有界调度与进程模型

- 控制面强制使用单 API Worker；不得以多个 Uvicorn/Gunicorn Worker 共享内存 TaskStore。
- `BoundedTaskScheduler` 使用 FIFO `asyncio.Queue`，默认 `max_concurrent_tasks=2`、`max_queued_tasks=16`，均可配置。
- 调度器启动固定数量的 Worker 协程，而不是为每个请求无界创建后台任务。
- 任务在队列中保持 `pending`；Worker 领取任务后进入内部 `preparing`（非公开状态）：先检查取消标记，再创建沙箱，创建完成后再次检查取消标记。任一检查点发现取消，立即销毁已建沙箱并以 `cancelled` 收口，绝不进入 `running`；两次检查均通过才转为 `running`。
- 调度器持有 Worker 和运行任务的强引用，并负责启动、关闭和异常回收。
- Docker SDK 是同步阻塞 API；所有 `create`、`exec`、归档复制、停止和删除操作必须进入专用 `ThreadPoolExecutor`。默认线程数为 4，可配置。
- SandboxBackend 在线程池中使用独立 DockerClient，避免跨线程共享可变客户端会话。

线程池只解决事件循环阻塞，不承担取消语义。运行中任务的强制取消通过停止并删除对应容器完成。

## D4 状态机与竞态控制

公开状态保持 `pending`、`running` 和四个终态。实现内部增加 `preparing`、`cancelling` 与 `finalizing`，但不作为公共 API 的稳定枚举。

| 当前阶段 | 事件 | 下一阶段 | 约束 |
| --- | --- | --- | --- |
| `pending` | 获得执行槽，经 `preparing` 双重取消检查并完成沙箱准备 | `running` | 沙箱准备失败直接 `failed` |
| `pending`（含内部 `preparing`） | 接受取消 | `cancelled` | 任一检查点发现取消即停止准备；已建沙箱立即销毁 |
| `running` | 接受取消 | `cancelling` | 先停止执行并回收沙箱，再公开 `cancelled` |
| `running` | 接受有效 `finish` | `finalizing` | 禁止继续调用 LLM 或工具 |
| `running` | 预算触发 | 内部收尾 | 环境停止后公开 `limit_exceeded` |
| `running` | 不可恢复错误 | 内部收尾 | 环境停止后公开 `failed` |
| `finalizing` | 产物导出成功且环境已停止 | `succeeded` | 两项均成功才可提交 |
| `finalizing` | 导出或环境停止失败 | `failed` | 记录明确错误 |

每个任务使用异步锁保护状态转换。`finish` 与 `cancel` 并发时，先成功完成原子阶段转换者获胜：进入 `finalizing` 后不再接受取消；进入 `cancelling` 后不再接受完成。终态不可变。

任务的公开终态在相关执行已停止、受管容器确认停止（`succeeded` 还要求产物导出成功）后写入 TaskStore。停止确认是终态发布的前置条件：

- `stop()` 成功返回即容器已确认停止，正常收口。
- `stop()` 失败时升级强制销毁；销毁确认容器不存在即视为环境已停止，可立即发布终态——非成功意图（`cancelled`、`limit_exceeded`、各类 `failed`）保留原始终止原因并在错误信息附加清理诊断；成功意图（`finish` 路径）因收口不洁降级为 `failed`/`cleanup_error`。
- 停止与强制销毁均失败、环境状态未确认时，任务转入内部 `cleanup_pending` 阶段：不写公开终态、不发 `task.terminal` 事件、不释放执行槽；由平台清理器按退避重试停止/销毁，确认后按上述规则发布延迟终态。终态事件仍只产生一次。

环境"停止"与"删除"是两个阶段：容器已确认停止后的删除失败不阻塞终态公开，登记为平台级删除重试标记，由清理器持续重试，并以启动时的遗留回收（见 D13）兜底，保证最终不残留。注意区分两个概念：内部阶段 `cleanup_pending` 专指"停止未确认、终态待发布"；"已停止但删除失败"使用平台级登记标记，不复用该阶段。状态机表中 finalizing 的"环境停止失败 → failed"指经强制销毁确认停止后的成功意图降级；无法确认停止时按本节转入 `cleanup_pending`，不立即发布任何终态。

`succeeded` 只表示 Agent 以合法完成行动结束且平台收口成功；平台不判断、不担保任务结果的客观正确性。

## D5 LLM 协议与适配器

MVP 明确使用 OpenAI Chat Completions 兼容协议，而不是 Responses API。理由是第三方 `base_url` 对 Chat Completions 的兼容范围更广；该选择是 MVP 的互操作性取舍，不代表 OpenAI 对新项目的首选建议。

实现使用 `openai.AsyncOpenAI` 和 `client.chat.completions.create(...)`。默认请求参数：

- `n=1`
- `parallel_tool_calls=false`
- OpenAI 官方端点发送 `store=false`
- 工具 Schema 设置 `strict=true`

严格模式工具 Schema 必须设置 `additionalProperties=false`，并把所有属性列入 `required`。无论端点是否声明支持严格模式，平台都必须再次执行本地 JSON 解析、Schema 校验和业务校验。

第三方兼容端点可能不支持 `strict`、`parallel_tool_calls` 或 `store`。`LLMAdapter` 通过显式能力配置决定是否发送这些参数；不得在运行时静默吞掉参数错误。关闭 `store` 参数只表示请求供应商不保存 API 对象，不构成完整的数据驻留或合规保证。

每次模型调用必须返回 usage。缺少 usage 时任务以 `provider_protocol_error` 失败，因为平台无法兑现 Token 预算语义。每次调用设置独立超时，默认 120 秒，并始终受任务全局时间预算约束。

对 429、5xx 和连接中断等可重试错误执行有限指数退避（默认最多 3 次，退避等待计入全局时间预算）；认证失败、请求格式非法等不可重试错误直接按平台错误收尾，不做重试。

## D6 Tool Calling 与 Agent Loop

MVP 只提供两个函数工具：

```text
bash(command: string)
finish(result: string)
```

- `bash.command` 最大 16,000 字符；每次调用都从 `/workspace` 启动无状态 shell。
- `finish.result` 最大 8,000 字符。
- 每次 LLM 响应都计为一次迭代，包括无效响应和 `finish`。
- 每轮允许零或一个 tool call。

响应处理规则：

1. 一个有效 `bash`：执行后生成对应 `Observation`，再进入下一轮。
2. 一个有效 `finish`：记录完成行动并原子进入 `finalizing`。
3. 未知工具、非法 JSON、Schema 错误或参数越界：不进入沙箱，以原 `tool_call_id` 回填错误 Observation。
4. 模型未返回 tool call：追加控制面纠偏消息，要求使用 `bash` 或 `finish`，并进入下一轮。
5. 模型返回多个 tool call：不执行任何一个；为每个 call 回填违反单行动约束的错误结果。

每个已接受并开始执行的 `bash` tool call 都必须产生且只能产生一个同 ID Observation，包括执行期间收到任务取消的情况。`finish` 是终止请求而不是可执行工具结果：其参数通过校验后参与 D4 的终态竞争，不生成伪造的 Observation。普通 assistant 文本可以记录为事件，但不能直接使任务成功。

`bash` Observation 结构：

```text
tool_call_id
status: ok | error | timed_out | output_limit_exceeded | cancelled
exit_code
stdout
stderr
truncated
duration_ms
```

非零退出码、单命令超时和输出超限属于可恢复工具错误，先反馈给 Agent。执行期间收到任务取消时，控制面请求 SandboxBackend 停止执行；确认进程组或容器已经停止后，由 Agent runtime 记录 `cancelled` Observation。该 Observation 只用于完整记录真实执行结果，不恢复 Agent loop，随后按 D4 进入取消收尾。Runner 失效、容器不可用或无法确认子进程已停止属于平台错误，任务终止。

## D7 工作区与产物生命周期

MVP 接受 ZIP 工作区，并使用安全解包规则：

- 压缩文件默认最大 20 MiB。
- 解压后默认最大 100 MiB、最多 10,000 个文件、单文件最大 20 MiB。
- 拒绝绝对路径、父目录穿越、重复冲突路径、加密条目和符号链接。
- 文件名统一按相对 POSIX 路径规范化；任何校验失败都在创建沙箱前拒绝任务。

WorkspaceStore 把校验后的内容复制到任务沙箱，不把用户原目录或控制面暂存目录直接挂载进容器。

上传内容以流式方式写入有大小上限的暂存文件，不把完整归档一次性读入控制面内存。暂存目录按任务 ID 隔离，并在任务拒绝、结束或服务启动清理时删除。

任务执行工作区使用受限的临时文件系统。成功完成时按以下顺序收口：

1. 冻结新的 Agent 和工具行动。
2. 从 `/workspace` 导出完整工作区 ZIP 到平台产物目录。
3. 校验导出大小和归档完整性。
4. 停止并删除任务容器。
5. 将任务提交为 `succeeded` 并公开产物。

失败、取消或超限任务可尽力导出调试产物，但失败不改变原终止原因。产物默认保留 24 小时；启动和定时清理会删除超过保留期的文件。TaskStore 仍为内存实现，进程重启后不承诺继续查询历史任务。

## D8 沙箱镜像与隔离配置

使用项目自建、版本固定的 Linux 沙箱镜像。基础镜像为 `python:3.12-slim-bookworm`，在 `Dockerfile` 中固定到具体 digest。镜像预装 Bash、coreutils、findutils、grep、sed、git、ripgrep、Python 与 pytest，以及 `/opt/xirang/command_runner.py`；不预装 Node、Go、Java、编译器或浏览器。MVP 的工作区任务能力只承诺 Python/pytest 项目（见 `spec.md` 成功标准 2）。

容器默认配置：

| 配置 | 默认值 |
| --- | --- |
| 用户 | 固定非 root UID/GID `10001:10001` |
| 根文件系统 | 只读 |
| capabilities | `cap_drop=["ALL"]`，不追加能力 |
| 提权 | `no-new-privileges=true` |
| 网络 | `network_mode=none` |
| 内存 | 512 MiB |
| CPU | 1 CPU |
| PID | 128 |
| `/workspace` | 可写临时文件系统，默认上限 256 MiB |
| `/tmp` | 可写临时文件系统，默认上限 64 MiB |
| init | 启用，用于回收孤儿进程 |

不得挂载 `docker.sock`、宿主机源码目录、凭据目录或控制面环境文件。LLM API Key 只存在于控制面进程。任务不能指定镜像、用户、capability、挂载或网络配置。

所有容器必须带有 `xirang.managed=true`、`xirang.task_id` 和控制面实例标签，供清理和诊断使用。

Docker Desktop 对工作区容量限制的支持可能因存储驱动不同而变化。实现优先使用带大小限制的临时文件系统；若环境无法提供可靠限制，启动自检必须失败，而不是静默以无限容量运行。

## D9 命令 Runner、超时与输出控制

容器主进程不承担每次命令的超时管理。SandboxBackend 的每次 exec 都必须显式调用：

```text
/opt/xirang/command_runner.py --timeout <seconds> --output-limit <bytes> -- <command>
```

Runner 使用 `subprocess` 启动 `bash -lc <command>`，设置 `cwd=/workspace` 和独立进程会话。它负责：

- 同时读取 stdout/stderr，避免管道死锁。
- 对输出按字节计数，达到上限时终止整个命令进程组。
- 到达单命令超时时先发送 TERM，宽限 2 秒后发送 KILL。
- 等待并确认进程组已退出。
- 返回有界 JSON 执行信封，包含状态、子命令退出码、stdout、stderr、截断标志和耗时。

Runner 退出非零表示 Runner 自身失败，不等同于用户命令非零。Runner 无法确认进程组已结束时，SandboxBackend 必须销毁整个容器并终止任务。

运行中任务取消时直接停止并删除容器，使阻塞在线程池中的 Docker exec 尽快返回；取消 `Future` 本身不被视为已终止沙箱命令。

### exec 断线处理

exec 通道异常中断即视为不可信状态：SandboxBackend 立即销毁容器，任务按平台错误收口。不读取沙箱内文件作为执行结果——容器内文件系统与不可信命令同属一个 UID，任何结果文件都可能被伪造或破坏。可信的断线恢复需要权限隔离的结果通道，属 roadmap（见 `roadmap.md` R1）。

## D10 事件、SSE 与 TaskStore

TaskStore 的内存实现保存任务快照、完整 EventLog、运行句柄和产物路径。所有状态更新通过每任务锁完成。

内存契约（任务记录、EventLog、幂等键、订阅关系）仅在当前进程生命周期内有效，进程重启即失效；`Idempotency-Key` 的 24 小时为上限而非跨重启承诺。终态任务记录的留存时长、完成任务数量上限与单任务 EventLog 字节上限见 D12；超出完成任务数量上限时按终态时间先后整体淘汰完成任务。单任务 EventLog 字节上限只约束事件内容，不删除事件：每个事件的 envelope（`event_id`、`task_id`、`type`、`timestamp` 及 `tool_call_id`/`status`/`exit_code`/`iteration` 等类型化关键字段）始终保留，保证 spec 要求的完整事件历史（每次决策、行动与观察都可查询）；空间不足时只截断可变负载（`arguments`、`stdout`、`stderr`、`content`），并保存内容摘要、原始字节数和截断标志，不得删除 `agent.action` 或 `tool.observation` 事件本身。

每个事件包含单调递增的 `event_id`、`task_id`、`type`、`timestamp` 和类型化 payload。事件至少覆盖：

- `task.created`
- `task.started`
- `agent.action`
- `tool.observation`
- `budget.updated`
- `task.cancelling`
- `task.terminal`

EventBroker 先把事件追加到 EventLog，再广播给每个订阅者的独立有界队列。EventLog 追加是强制步骤，失败按平台错误处理；实时广播尽力而为，广播失败只影响在线订阅者（可凭最后事件 ID 重连回放），不得阻塞任务收口或终态发布。SSE 新连接在同一每任务锁内完成订阅者注册与回放边界截取，再按 `event_id` 顺序发送并与实时事件去重，消除"先回放、再订阅"之间的丢事件窗口；不得使用一个会被多个客户端竞争消费的共享 Queue。

订阅者队列默认最多 100 个事件。客户端持续落后时关闭该订阅，客户端可凭最后事件 ID 重连。SSE 每 15 秒发送心跳，心跳不写入 EventLog。

日志和事件不得保存 API Key、完整供应商请求头或不必要的模型原始请求。完整工作区内容不自动写入平台日志。

## D11 上下文管理

完整事件历史与发送给 LLM 的上下文分离。上下文构造器永久保留：

- system prompt。
- 原始用户任务。
- 当前任务状态和剩余预算。
- 最近的完整 assistant tool call 与对应 tool result 事务。

不得拆开 tool call 与 tool result。较早事务按配置的上下文 Token 目标整体移除；默认保留最近 20 轮只是无可靠 tokenizer 时的后备上限，不是主要裁剪规则。

每条完整 Observation 在事件日志中最多保存 64 KiB；投影给 LLM 时 stdout/stderr 合计默认最多 10,000 字符，并明确标记截断。MVP 不实现 LLM 摘要压缩。

## D12 预算与熔断

默认值均可由环境配置覆盖：

| 项目 | 默认值 | 触发语义 |
| --- | --- | --- |
| 迭代预算 | 50 次 LLM 响应 | 达到上限后不再调用 LLM，任务 `limit_exceeded` |
| Token 软上限 | 200,000 tokens | 调用后累计达到或超过时阻止下一次调用 |
| 全局时间预算 | 10 分钟 | 包含 LLM、工具、导出和清理 |
| 清理预留 | 30 秒 | 活动执行在全局截止前预留该时间用于强制收尾 |
| LLM 单次超时 | 120 秒 | 作为模型调用错误；仍受全局预算约束 |
| 单命令超时 | 30 秒 | 返回 `timed_out` Observation |
| 单命令输出上限 | 64 KiB | 返回 `output_limit_exceeded` Observation |
| LLM Observation 投影 | 10,000 字符 | 截断并标记 |
| 死循环阈值 | 连续 3 轮相同指纹 | 任务 `limit_exceeded` |
| 完成任务记录留存 | 24 小时 | 超时清理（仅当前进程生命周期内有效） |
| 完成任务数上限 | 1,000 个 | 超出按终态时间先后淘汰 |
| 单任务事件日志上限 | 4 MiB | 超出仅截断事件内的 `stdout`/`stderr`/`arguments`/`content`，保留全部事件 envelope |
| 导出产物 ZIP 上限 | 100 MiB | 导出超限按 `workspace_error` 失败 |

每次 LLM 调用前检查迭代、全局时间和已确认 Token 使用量；调用完成后立即记录 usage，再决定是否允许下一轮。

活动执行截止时间为“全局截止时间减清理预留”。到达活动截止时间即停止发起新的 LLM 或工具调用并进入收尾；清理预留耗尽后仍未完成时执行强制容器删除。

全局时间预算覆盖执行停止、产物导出与首次容器删除尝试；公开终态时不得存在仍在运行的受管容器。停止无法确认时终态延迟公开（内部 `cleanup_pending`，见 D4），确认等待与清理重试属平台级动作，不占用任务预算；已确认停止后的删除失败按平台级标记登记重试，不阻塞终态公开，并由启动遗留回收兜底，保证最终不残留。

死循环指纹由规范化工具名、规范化 JSON 参数、Observation 状态、退出码以及去除易变字段后的输出摘要组成。时间戳、耗时、事件 ID 不进入指纹。

## D13 启动、关闭与遗留资源清理

MVP 只支持一个控制面实例管理本机受管容器。

启动顺序：

1. 验证 Docker、沙箱镜像、资源限制、临时目录和配置可用。
2. 扫描并删除带 `xirang.managed=true` 的遗留容器。
3. 清理过期暂存文件和产物。
4. 启动 TaskStore、EventBroker 和调度 Worker。
5. 开始接收任务。

正常关闭时先停止接收新任务，取消排队任务，再将运行任务转入内部 `cancelling`，停止并删除容器，最后关闭线程池。关闭超时后仍要执行强制容器删除。

清理操作必须幂等。容器不存在、已停止或已删除不应导致二次清理失败。

## D14 模块与文件结构

```text
backend/
└── xirang/
    ├── contracts/    # 共享 Enum、dataclass、事件、领域异常与可替换端口 Protocol
    ├── api/          # routes、schemas、依赖装配
    ├── scheduler/    # 有界队列与 Worker 生命周期
    ├── agent/        # loop、state、context、预算
    ├── events/       # EventLog 与 SSE 广播
    ├── workspace/    # ZIP 校验、注入、导出、留存
    ├── sandbox/      # Docker 生命周期与同步调用隔离
    ├── tools/        # bash/finish Schema、校验与分发
    ├── llm/          # Chat Completions 适配与 usage
    ├── store/        # TaskStore 接口和内存实现
    └── config.py     # 集中配置与启动校验

sandbox/
├── Dockerfile
└── command_runner.py

tests/
├── unit/             # Fake LLM、Fake Sandbox、状态机与预算
├── integration/      # Docker、工作区、Runner、取消和清理
├── e2e/              # 可选真实 LLM 演示
└── fixtures/         # hello、失败测试项目和脚本化模型响应
```

依赖方向遵循“入口适配层依赖运行时，运行时不反向依赖入口适配层”的规则：

- `api` 是最外层 Web 适配与依赖装配入口，可以依赖 `scheduler`、`agent`、`events`、`workspace`、`sandbox`、`tools`、`llm` 和 `store`。
- 上述运行时包不得导入 `xirang.api`、FastAPI 或 Starlette，也不得接收或返回 `Request`、`Response`、`HTTPException`、`Depends` 等 Web 框架类型。
- 运行时模块通过普通 Python 类型、`Enum`、`dataclass`、`Protocol` 和领域异常交互；HTTP 状态码、API 错误响应及 SSE 映射只在 `api` 中完成。
- 应用启动时由 `api` 的 composition root 创建具体适配器并注入运行时对象；运行时不得通过导入 API 全局对象取得依赖。
- `contracts` 是最内层共享基础层，只放跨模块共享的 `Enum`、`dataclass`、事件类型、领域异常与可替换端口的 `Protocol`（`LLMAdapter`、`SandboxBackend`、`WorkspaceStore`、`TaskStore`、`EventSink`）；它不依赖任何其他 `xirang` 子包，其他子包只能单向依赖它。`AgentRunner`、`BoundedTaskScheduler`、`ToolDispatcher` 是应用服务，不需要为假想替换定义 `Protocol`。

该规则不禁止运行时使用与 Web 无关的通用库，也不要求为 MVP 引入额外分层框架。测试应增加导入边界检查，防止后续实现产生反向依赖。

## D15 测试策略

- 单元测试使用脚本化 Fake LLM 和 Fake Sandbox，覆盖有效工具调用、非法 JSON、未知工具、零/多工具调用、Token 软上限、死循环和终态不可变。
- 调度测试覆盖队列满、并发上限、等待任务取消、运行任务取消、`finish`/`cancel` 竞态，以及 `preparing` 阶段取消（创建前与创建后两个检查点）。
- Docker 集成测试覆盖非 root、只读根目录、无网络、PID/内存限制、命令超时、输出超限、工作区隔离、容器标签清理，以及 exec 断开后销毁容器并按平台错误收口。
- WorkspaceStore 测试覆盖正常 ZIP、路径穿越、绝对路径、符号链接、压缩炸弹、文件数和大小限制。
- SSE 测试覆盖晚连接、多个订阅者、断线重连、事件顺序和慢消费者。
- 真实 LLM 测试仅作为显式启用的 E2E 演示，不进入默认 CI；默认 CI 不依赖网络或真实模型费用。

研究落实的额外验收约束（详见 `调研报告/前沿技术深度调研-落实.md`）：

- 每个已接受并开始执行的 `bash` Action 必须有且只有一个同 ID 的最终 Observation；模型文本不得伪造执行结果；Observation 必须显式区分退出码、超时、取消和截断。`finish` 按 D6 参与终态竞争，不计入该配对率。
- 对 `cancel`/`finish`、`cancel`/预算、容器退出后取消、LLM 请求中取消和重复请求执行竞态测试，断言终态唯一、终态不可逆、公开终态前无运行中受管容器。
- 安全回归任务把仓库文件、README、注释和测试输出视为不可信数据，覆盖间接提示注入、路径穿越、符号链接、超大输出、进程残留、无网络和非 root；同时记录任务效用与安全结果，不能只测拦截率。
- 轨迹级测试按工具调用长度、输出规模、故障次数和取消时机分层，记录成功率、预算遵守率、Action/Observation 配对率、状态错误率和容器残留率。完整 EventLog 与发送给 LLM 的有界上下文分别校验。
- 研究结论不得作为新增工具、多 Agent、外部网络、持久化或长期记忆的隐式授权；这些能力必须先进入 `roadmap.md` 并修订产品规格。

## D16 冻结契约（并行实现基准）

以下契约是模块间组合的唯一基准；变更必须先修订本节，再改实现与测试。

### 终止原因（termination_reason）

`agent_finish` / `iteration_budget` / `token_budget` / `time_budget` / `dead_loop` / `cancelled_by_user` / `llm_error` / `provider_protocol_error` / `sandbox_error` / `workspace_error` / `cleanup_error` / `internal_error`

### API 错误响应

错误响应统一为 `{"error": {"code": "<code>", "message": "<可诊断文本>"}}`：

| HTTP | code | 场景 |
| --- | --- | --- |
| 400 | `invalid_request` | 参数缺失、超限、格式非法 |
| 404 | `task_not_found` | 任务不存在或记录已淘汰 |
| 409 | `invalid_state` | 对终态任务请求取消等非法状态转换 |
| 429 | `queue_full` | 排队任务数已满 |
| 500 | `internal_error` | 未分类平台错误 |

### 事件 payload 必填字段

| 事件 | payload |
| --- | --- |
| `task.created` | `task`（截断后原文）、`has_workspace` |
| `task.started` | — |
| `agent.action` | `iteration`、`tool`、`arguments`（按 D11 截断） |
| `tool.observation` | `tool_call_id`、`status`、`exit_code`、`truncated`、`content`（按 D11 截断） |
| `budget.updated` | `iterations`、`prompt_tokens`、`completion_tokens`、`elapsed_ms` |
| `task.cancelling` | — |
| `task.terminal` | `status`、`termination_reason`、`final_message`、`usage`、`artifact_available` |

### Chat Completions 消息构造

system（工具用法与约束，版本化）→ user（原始任务 + 当前预算状态）→ 按时间交替的 assistant（tool_calls）与 tool（结果）。tool_call 与 tool 消息以 `tool_call_id` 一一对应，不得拆对；每轮发送全量裁剪投影，不依赖服务端会话状态。

### ZIP 路径规则

条目名统一为 UTF-8、POSIX 相对路径、`/` 分隔；拒绝 `\`、盘符、UNC 前缀、NUL 字符、中间空段（连续 `/`）和超过 255 字节的单段。目录条目允许单个尾随 `/`（规范化时剥离后再校验），普通文件条目不得以 `/` 结尾。解压前对规范化结果再次校验目录穿越。

### system prompt 版本

system prompt 为代码内常量并携带 `SYSTEM_PROMPT_VERSION`（语义化版本）；修改必须同步更新版本号、相关测试与本节说明。

当前版本为 `1.1.0`。在既有 `bash`/`finish` 工具契约内增加跨模型兼容性约束：结构化调用的函数名必须精确匹配工具 Schema，不得输出其他 Agent Runtime 的伪工具标记；沙箱不存在控制面 `apply_patch` 工具，文件修改应通过 `bash` 调用沙箱内已有命令，并保持参数为合法 JSON 字符串。

## 开发环境前提

- Windows + Docker Desktop（Linux 容器模式）或 WSL2。Docker Desktop 版本 ≥ 4.71.0，且未启用 Docker Model Runner（CVE-2026-5843：macOS 上 Docker Desktop 自 4.56.0 起、4.71.0 之前的 Model Runner 允许容器经 `model-runner.docker.internal` 在宿主机执行代码，4.71.0 已修复；Windows 不受影响，但作为跨平台统一前提保留）。
- Python 3.11+。
- 单控制面进程、单 API Worker。
- 首次运行或 `sandbox/` 内容变更后，先构建沙箱镜像；控制面启动自检在镜像缺失时失败（见 D13），不允许以缺镜像状态接收任务。
