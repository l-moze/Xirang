# 核心运行闭环（Agent Loop）原理

Agent 平台的核心是一个循环：接收用户任务，依次调用 LLM（如 OpenAI/Claude）生成下一步 Action，解析 Action 后触发工具或命令执行，将结果反馈给 Agent 状态，直到任务完成。整个过程类似 ReAct 模式，但更关注内部状态管理和上下文控制。内部维护 **State** 包含待办任务列表（Todo）、已完成步骤、以及历史对话/操作等；每次迭代根据当前 State 构建 prompt 提示模型。由于上下文会不断增长，需要定期**总结与截断**历史（如只保留最近若干步或抽象摘要）以避免超长上下文导致模型“注意力稀释”。每步由 LLM 决定下一行动，如调用工具（RUN Command）、写文件、读取文件等。当返回“Finish”信号时结束循环。

工具执行具有原子性：当 LLM 返回工具调用（如 `"RUN: ls -la"`）时，系统通过解析指令，进入隔离沙箱执行该命令。如果命令正常完成，则将输出作为 Observation 写回 State；若超时或失败，可捕获异常，将错误信息记录到 State 中，并根据需要回滚（如撤销文件改动）或重试。宿主机与沙箱的通信常见方式包括：基于 REST/gRPC 的 API（如调用容器中的 HTTP 接口）、或通过 SSH/STDIN-STDOUT 转发命令。OpenDevin 实现中采用 Docker 容器作为 Linux 沙箱，通过 SSH 协议执行命令并获取返回。整体流程如下： 

```mermaid
flowchart LR
    U[用户提交自然语言任务] --> Start[启动 Agent 会话]
    Start --> LLM[调用 LLM 思考下一步]
    LLM --> Action{解析 LLM 输出}
    Action -->|工具调用| Execute[在隔离环境执行工具]
    Action -->|加入历史| Skip[仅更新状态/内部日志]
    Execute --> Result[获取工具执行结果]
    Result --> Update[回写结果到状态（Observation）]
    Update --> Continue{任务完成?}
    Skip --> Continue
    Continue -->|否| LLM
    Continue -->|是| End[结束 Agent，会话关闭]
```

*图：Agent Loop 运行流程（用户任务→LLM→工具执行→状态更新，循环往复）*

# 参考开源项目分析

- **E2B（云端沙箱 SDK）**：E2B 提供可编程接口创建隔离容器执行代码。其 Python SDK 允许开发者使用 `Sandbox.create()` 启动一个安全沙箱，并通过 `sandbox.commands.run("...")` 执行 Shell 命令。例如：  
  ```python
  with Sandbox.create() as sandbox:
      result = sandbox.commands.run('echo "Hello from E2B!"')
  ```  
  这体现了**沙箱即微型虚拟机**的理念：SDK 封装了容器/VM 创建、命令执行、结果收集等细节。针对代码解释器场景，E2B 还提供 `run_code(code, language)` 接口，可在沙箱内启动多种语言环境执行脚本。E2B 设计了异步的回调（`on_stdout/on_result`）机制收集输出，确保工具执行原子且可撤销。总体来看，E2B 的精髓在于：将底层容器管理封装成简易 API，自动处理网络隔离、环境配置等细节，同时对执行结果及超时错误提供清晰接口。

- **OpenDevin（Agent 调度器）**：OpenDevin 是开源的「Devin」同类项目，采用 FastAPI + Docker 构建。其后端对每个用户任务启动一个 Docker 容器沙箱，并通过 SSH 协议在其中执行 Agent 的命令；容器挂载了用户指定的工作目录以供读写。论文指出 OpenDevin 使用事件流(Event Stream)架构协调多个组件，支持**多 Agent 协作**（Multi-agent Delegation）。在代码层面，OpenDevin 提供一个 AgentHub 框架，用户可实现不同策略的 Agent（Planner、Monologue 等），每个 Agent 在 `step(state)` 返回一个 Action。OpenDevin 并无公开专门的“调度模块”源码，但从设计上其 Scheduler 需要管理并发 Agent 会话和预算（如同时最多多少容器、每步预算等）。例如，后台可能使用异步队列或线程池来控制并发执行，用户每交互一次就将任务分配到可用 Agent 上执行，再收集反馈给前端。目前已知，OpenDevin 核心借鉴了 Devin 实验的思路：使用 Docker 隔离执行环境，并结合前端聊天 UI 管理多个任务状态。通过采用 FastAPI 和 Uvicorn 等标准组件，它实现了高并发请求处理与后端 Agent 协同调度。

- **SWE-agent（Bash 工具封装）**：SWE-agent 是斯坦福/普林斯顿开源的自动修复 GitHub Issue 工具。它采用**配置驱动**设计：通过 YAML 定义 Agent 交互流程和可用工具（如 `diff_state`、`search`、`submit` 等模块）。这些工具在后台通常只是调用简单的 Bash 脚本或命令来执行任务，如获取代码差异、运行测试、提交 PR 等。SWE-agent 的 README 指出，其优势在于「让语言模型自动调用工具以修复代码问题」，并通过**自由流(free-flowing)设计**给予 LLM 足够灵活性。核心思路是：Agent 每步让 LLM 输出下一动作，若指向工具（如 `RUN: test_suite.sh`），框架即用 `subprocess` 调用相应脚本。这个简单 Bash+YAML 的接口使得开发者只需编写脚本，LLM 通过配置文件学习如何使用，极大提高了工程效率。其配置方式可参考官网文档[0]，展现了如何编写工具接口的 YAML。总之，SWE-agent 的**设计精髓**在于利用标准 Shell/Bash 工具完成复杂任务，将工具调用完全交由 LLM 控制，实现开源顶级的 SWE-Bench 结果。

# MVP 技术选型

| 组件         | 技术方案       | 原因                                                                 |
|--------------|----------------|----------------------------------------------------------------------|
| Web 框架      | FastAPI        | 轻量高效，支持异步请求；OpenDevin 等项目已成功使用。          |
| 容器运行      | Docker（Python SDK） | Docker 广泛流行，易于隔离环境；可通过 Docker SDK 控制容器生命周期（创建、执行、销毁）。       |
| LLM 服务      | OpenAI GPT / Anthropic Claude | 接口成熟、效果优异；开源替代如 Ollama Claude 3 可用。                    |
| 后端调度      | Python asyncio 或 Celery | 简单场景下可用 async/线程池实现；更复杂时引入 Celery 任务队列。               |
| 数据存储/缓存 | SQLite / Redis  | MVP 可先用本地文件或简单内存存储；生产环境可换成持久化数据库或缓存。               |

FastAPI 与 Docker SDK 搭配能够快速搭建一个轻量 HTTP 服务（用于任务提交、状态查询）和容器管理模块。FastAPI 性能优异且易部署（官方文档推荐基于 Uvicorn 的 Docker 镜像），Docker SDK 则可用 Python 直接创建/控制容器。使用 OpenAI/Claude API 调用 LLM，因其接口标准化，能快速集成到服务中。

# MVP 核心代码骨架

以下为建议的项目目录结构（以 `backend/` 为例）及关键文件伪代码片段：

```
backend/
├─ scheduler/
│   └ agent_loop.py      # Agent 循环逻辑
├─ sandbox/
│   └ sandbox_manager.py  # 容器创建/执行/销毁管理
├─ tools/
│   └ shell_tool.py       # 调用 Shell 命令示例
└─ llm/
    └ llm_client.py     # LLM 调用接口
```

**scheduler/agent_loop.py**（核心循环示例）：  
```python
from llm.llm_client import LLMClient
from sandbox.sandbox_manager import SandboxManager

def agent_loop(task_description):
    state = { "todo": [task_description], "history": [] }
    llm = LLMClient()
    sandbox = SandboxManager()

    # 启动隔离容器执行环境
    container = sandbox.create_container(image="ubuntu:latest", mounts={})
    while True:
        prompt = build_prompt(state)  # 根据 state 构造 LLM 提示
        response = llm.call(prompt)   # 调用 LLM 获取行动建议
        action = parse_action(response)  
        
        if action["type"] == "FINISH":
            break  # 任务完成，退出循环

        if action["type"] == "TOOL":
            cmd = action["command"]
            try:
                output = sandbox.exec(container, cmd, timeout=60)
                state["history"].append(f"工具输出: {output}")
            except Exception as err:
                state["history"].append(f"工具失败: {err}")
                # 可选：State 回滚或记录异常
        else:
            # LLM 其他思考或信息性回答
            state["history"].append(response)
    sandbox.destroy(container)
    print("任务完成")
```

**sandbox/sandbox_manager.py**（容器管理示例）：  
```python
import docker

class SandboxManager:
    def __init__(self):
        self.client = docker.from_env()

    def create_container(self, image, mounts):
        # 创建并启动容器（以ubuntu为例），挂载工作目录
        container = self.client.containers.run(
            image,
            command="sleep infinity",  # 保持容器运行
            detach=True,
            tty=True,
            volumes=mounts  # 如 {'/host/path': {'bind': '/workspace', 'mode': 'rw'}}
        )
        return container

    def exec(self, container, command, timeout=30):
        # 在容器内执行命令
        result = container.exec_run(cmd=command, workdir="/workspace", tty=False, timeout=timeout)
        if result.exit_code != 0:
            raise RuntimeError(f"命令执行失败: {result.exit_code}")
        return result.output.decode()

    def destroy(self, container):
        container.kill()
        container.remove()
```

**llm/llm_client.py**（LLM 调用示例）：  
```python
import openai

class LLMClient:
    def __init__(self, api_key=None):
        openai.api_key = api_key or "YOUR_API_KEY"

    def call(self, prompt):
        response = openai.ChatCompletion.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}]
        )
        return response.choices[0].message.content
```

以上代码省略了错误处理和并发细节，仅演示核心流程。对于 MVP，可“偷懒”之处包括：**不支持多租户**（单用户环境）、**跳过复杂权限控制**、**初版只执行 Python/基础 Shell**、**本地文件即沙箱，不使用网络资源** 等。这些简化能够让开发者在 1-2 天内跑通 end-to-end Demo，后续再逐步完善。

# 从 MVP 到生产级的演进 Roadmap

1. **可扩展并发**：引入任务队列（如 Celery/Kafka）以支持并发 Agent 会话；采用 Kubernetes 等编排多容器沙箱，实现水平扩展。  
2. **多租户隔离**：为不同用户或组织引入隔离机制，包括独立资源配额、鉴权、审计日志等。  
3. **状态持久化**：将 Agent 状态、会话历史存储至数据库（或矢量数据库）中，支持中断恢复和回溯。集成向量检索/记忆库，实现长期历史检索。  
4. **健壮监控**：完善日志（LLM调用、工具输出、错误栈）、指标（延迟、资源利用）及报警，便于运维。  
5. **安全审计**：强化沙箱安全（系统调用限制、网络隔离）、对 LLM 结果做 sanity check，防止越权操作。  
6. **高级功能**：加入上下文摘要和检索模块（如将历史 conversation 压缩后存入嵌入索引，在新问题时检索补充）；优化 prompt 工程与工具链，提升效率。  
7. **用户界面和体验**：开发前端可视化界面，支持实时查看 Agent 执行过程、编辑上下文、人工干预等。  
8. **评估与安全准则**：集成类似 SWE-Bench 的测试集来评估 Agent 表现，设置费用与调用配额限制，确保系统可控。

通过以上渐进式改进，系统将从验证核心逻辑的 MVP 演进为具备生产级并发、安全和易维护的云端 Agent 平台。每一步都可依据实际需求优先级拆解，并配合实际监控数据调整方向。