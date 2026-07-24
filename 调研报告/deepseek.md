# 云端自主 Agent 平台（Cloud Agent Platform）——从零实现指南


## 一、核心闭环原理图

### 1.1 整体架构分层

```
┌─────────────────────────────────────────────────────────────────────────┐
│                        用户层 (User Interface)                          │
│                   提交自然语言任务 / SSE 流式推送                        │
└────────────────────────────────┬────────────────────────────────────┘
                                 ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                     控制面 (Control Plane / 宿主机)                     │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  │
│  │   API层     │  │  调度器     │  │  Agent Loop │  │  状态管理   │  │
│  │  (FastAPI)  │──│(Scheduler) │──│  (Runner)   │──│  (State)    │  │
│  └─────────────┘  └─────────────┘  └──────┬──────┘  └─────────────┘  │
│                                            │                          │
│                                     工具调用/结果回填                   │
└────────────────────────────────────────────┼────────────────────────────┘
                                             │ gRPC / REST / stdin/stdout
                                             ▼
┌─────────────────────────────────────────────────────────────────────────┐
│                      数据面 (Data Plane / 沙箱)                         │
│  ┌─────────────────────────────────────────────────────────────────┐   │
│  │               Docker Container / Firecracker microVM            │   │
│  │  ┌──────────────┐  ┌──────────────┐  ┌──────────────┐         │   │
│  │  │  Shell环境   │  │  文件系统    │  │  进程空间    │         │   │
│  │  └──────────────┘  └──────────────┘  └──────────────┘         │   │
│  └─────────────────────────────────────────────────────────────────┘   │
└─────────────────────────────────────────────────────────────────────────┘
```

### 1.2 Agent 核心运行闭环（Mermaid 流程图）

```mermaid
flowchart TD
    A[用户提交自然语言任务] --> B[创建沙箱环境]
    B --> C[初始化 Agent State]
    C --> D{进入 Agent Loop}
    
    D --> E[构建 LLM 请求消息]
    E --> F[调用 LLM 获取响应]
    
    F --> G{LLM 响应类型}
    G -->|Text/思考| H[记录到 History]
    G -->|Tool Call| I[解析 Tool Call]
    
    I --> J[分发到对应工具执行器]
    J --> K{工具执行结果}
    K -->|成功| L[回填 Tool Result 到 State]
    K -->|超时/失败| M[记录错误 + 可选重试/回滚]
    
    L --> N{任务是否完成?}
    M --> N
    H --> N
    
    N -->|否| D
    N -->|是| O[返回最终结果]
    O --> P[销毁沙箱]
```

### 1.3 三个核心问题的深入剖析

#### （1）状态机设计：State 的维护与上下文管理

Agent 的状态（State）是闭环中最核心的数据结构。参考 OpenDevin 的设计，State 包含以下核心字段：

```python
@dataclass
class AgentState:
    # 核心状态
    task: str                          # 原始任务描述
    iteration: int = 0                 # 当前迭代次数
    max_iterations: int = 100          # 最大步数预算
    
    # 历史记录：每一轮 (Action, Observation) 配对
    history: List[Tuple[Action, Observation]] = field(default_factory=list)
    
    # 待办列表（任务分解）
    todo_list: List[TodoItem] = field(default_factory=list)
    # TodoItem: {id, description, status: pending/in_progress/done/blocked}
    
    # 当前步骤的增量更新（用于流式推送）
    pending_actions: List[Action] = field(default_factory=list)
    
    # 元信息
    error: Optional[str] = None
    metrics: Metrics = field(default_factory=Metrics)  # token 消耗、耗时等
```

**关于超长上下文的处理策略**：

LLM 的上下文窗口有限，长任务必然面临上下文超限问题。实践中主要有三种策略：

1. **滑动窗口截断**：保留最近的 N 轮对话，丢弃最早的。缺点是可能丢失关键上下文。
2. **摘要压缩**：用 LLM 对历史对话生成摘要，替换原始内容。缺点是依赖 LLM，可能丢失细节。
3. **状态-上下文分离**：将“完整状态”存于外部存储，每轮只将当前需要的那部分裁剪进上下文。

MVP 阶段推荐采用 **“滑动窗口 + 硬截断”** ：当消息总 token 数超过阈值（如 80% 窗口大小）时，从 history 中删除最早的非关键消息（保留 system prompt 和最近 5 轮完整对话）。

#### （2）工具执行的原子性：Tool Call 的完整生命周期

LLM 返回 Tool Call 后，系统的处理流程如下：

**Step 1: 解析与分发**
- 从 LLM 响应中提取 `tool_calls` 字段
- 每个 tool_call 包含：`name`（工具名）、`arguments`（JSON 参数）、`tool_call_id`（唯一标识）

**Step 2: 执行与超时控制**
- 每个工具执行都带超时（如 30 秒）
- 使用 `asyncio.wait_for` 或 `timeout` 上下文管理

**Step 3: 结果回填**
- 成功：将 stdout/stderr/returncode 封装为 ToolResult，通过 `tool_call_id` 回填
- 超时：返回超时错误消息，同样用 tool_call_id 回填
- 失败：返回异常信息

**Step 4: 状态一致性保证**

关键原则：**Action 与 Observation 必须一一配对**。如果某个工具调用因异常未执行，用 `not_executed` 占位填充，确保 history 中的配对不丢失。

关于状态回滚：在 MVP 阶段，**不建议实现复杂的回滚机制**。更务实的做法是：
- 每个工具执行前记录当前 State 的 checkpoint（深拷贝）
- 如果工具执行失败，可以选择：
  - 将错误信息作为 Observation 返回给 LLM，让 LLM 自己决定下一步（推荐）
  - 回滚到 checkpoint（需要工具本身是幂等的）

#### （3）沙箱通信机制：控制面与数据面的通信

宿主机（控制面）与沙箱（数据面）的通信有几种主流方案：

| 方案                  | 特点                         | 适用场景                           |
| --------------------- | ---------------------------- | ---------------------------------- |
| **gRPC**              | 高性能、类型安全、支持双向流 | 生产级系统，如 AgentBox、OpenShell |
| **REST API**          | 简单直接、易调试             | MVP 阶段、对外 API                 |
| **stdin/stdout 代理** | 极简、无额外依赖             | 本地开发、最小原型                 |
| **Unix Socket**       | 低延迟、本机通信             | 宿主机与同机沙箱通信               |

**MVP 推荐方案**：先用 **subprocess + stdin/stdout** 或 **Docker SDK 的 exec** 接口。Docker SDK 本身提供了在容器内执行命令的 API，无需额外搭建通信层。

生产环境建议演进到 **gRPC**：在沙箱内运行一个轻量级 gRPC server（如 `grpc_exec`），宿主机通过 gRPC 调用执行命令、读写文件。


## 二、三大参考项目的核心代码逻辑摘录与评价

### 2.1 E2B —— 沙箱即服务（Sandbox as a Service）

**项目定位**：E2B 提供基于 Firecracker microVM 的安全隔离沙箱，让 AI Agent 安全执行代码。它把 Agent 放在沙箱外面，沙箱只负责执行。

**设计精髓**：

1. **Sandbox 是“有生命的运行对象”** ：每个 Sandbox 拥有独立的文件系统、进程空间、环境变量和网络规则。它不是一次函数调用，而是一个具备生命周期和资源属性的运行实例。

2. **Template 机制**：Template 定义 Sandbox 启动时的基础环境（类似 Docker Image 与 Container 的关系），Tags 管理版本。这使环境可复现、可回滚。

3. **Code Interpreter SDK**：沙箱内运行 Jupyter 服务器，LLM 生成的代码在 Jupyter 内核中执行，变量和状态在多次执行间保持。

**代码层面的关键洞察**：

```python
# E2B 的使用模式——Agent 在外部驱动沙箱
from e2b_code_interpreter import Sandbox

# 创建沙箱（可获得一个隔离的 Linux 环境）
sandbox = Sandbox(template="code-interpreter-v1")

# 执行代码（状态在多次调用间保持）
result = sandbox.run_code("x = 10")
result = sandbox.run_code("print(x)")  # 能访问到 x

# 执行 Shell 命令
output = sandbox.commands.run("ls -la")

# 文件操作
sandbox.files.write("script.py", "print('hello')")
content = sandbox.files.read("script.py")

sandbox.close()  # 销毁沙箱
```

**借鉴价值**：E2B 展示了如何将“执行环境”作为一等公民抽象出来。对我们构建 MVP 的启示是：**把沙箱的生命周期管理与 Agent 逻辑解耦**，沙箱负责“执行什么”，Agent 负责“什么时候执行”。

### 2.2 OpenDevin（现 OpenHands）—— Agent 调度与状态管理

**项目定位**：OpenDevin 是一个开源的 AI 软件工程 Agent 系统，核心是 Agent 控制器（AgentController）和事件流（EventStream）架构。

**设计精髓**：

1. **Agent 抽象**：每个 Agent 实现 `step()` 方法，接收 `State` 输入，输出 `Action`。这种设计使 Agent 可插拔、可组合。

2. **EventStream 事件驱动**：所有 Action 和 Observation 都通过 EventStream 发布，支持异步处理和多人协作。

3. **迭代预算与 Delegation**：通过 `max_iterations` 控制 Agent 步数上限。支持 Agent 将子任务委托给其他 Agent（`AgentDelegateAction`）。

**代码层面的关键洞察**：

```python
# OpenDevin 的 Agent 控制器核心循环（简化版）
class AgentController:
    def __init__(self, agent: Agent, event_stream: EventStream, max_iterations: int):
        self.agent = agent
        self.event_stream = event_stream
        self.state = State(max_iterations=max_iterations)
        self.agent_task = asyncio.create_task(self._start_step_loop())
    
    async def _start_step_loop(self):
        while True:
            try:
                await self._step()
            except asyncio.CancelledError:
                break
            except Exception as e:
                await self.report_error(f"Unexpected error: {e}")
    
    async def _step(self):
        # 1. 更新迭代计数
        self.state.iteration += 1
        
        # 2. 检查是否超限
        if self.state.iteration >= self.max_iterations:
            await self.set_agent_state_to(AgentState.STOPPED)
            return
        
        # 3. 调用 Agent 的 step 方法
        action = await self.agent.step(self.state)
        
        # 4. 执行 Action（在沙箱中）
        observation = await self._execute_action(action)
        
        # 5. 记录历史
        self.state.history.append((action, observation))
        
        # 6. 如果 Agent 主动结束，退出循环
        if isinstance(action, AgentFinishAction):
            await self.set_agent_state_to(AgentState.FINISHED)
```

**借鉴价值**：OpenDevin 的 **State + Action + Observation** 三元组设计是 Agent 闭环的黄金标准。对我们构建 MVP 的启示是：**用统一的数据结构描述每一轮交互**，便于调试、回放和状态恢复。

### 2.3 SWE-agent / mini-swe-agent —— “单一工具”的极简哲学

**项目定位**：SWE-agent 专注于软件工程任务（如修复 GitHub Issue），通过极简的工具设计实现高效自动化。mini-swe-agent 更是将核心代码压缩到 100 行左右。

**设计精髓**：

1. **只有一把武器：bash**：mini-swe-agent 放弃了所有自定义工具（读文件、写文件、搜索、浏览器），把复杂生态压缩成唯一的 `bash` 工具。

2. **工具即 Bash 脚本**：SWE-agent 没有 Python 插件系统，工具就是 `tools/<bundle>/bin/` 下的 Bash 脚本。

3. **严格的格式校验**：如果 LLM 的响应没有 tool_calls 或格式错误，系统返回 `FormatError` 并指导模型纠正。

**代码层面的关键洞察**：

```python
# mini-swe-agent 的唯一工具定义
BASH_TOOL = {
    "type": "function",
    "function": {
        "name": "bash",
        "description": "Execute a bash command",
        "parameters": {
            "type": "object",
            "properties": {
                "command": {
                    "type": "string",
                    "description": "The bash command to execute",
                }
            },
            "required": ["command"],
        },
    },
}

# 工具解析（严格校验）
def _parse_actions(self, response) -> list[dict]:
    tool_calls = response.choices[0].message.tool_calls or []
    
    if not tool_calls:
        return [{"error": "每条回复必须至少有一个工具调用"}]
    
    for tc in tool_calls:
        if tc.function.name != "bash":
            return [{"error": f"不支持工具: {tc.function.name}"}]
        
        try:
            args = json.loads(tc.function.arguments)
        except json.JSONDecodeError:
            return [{"error": "参数格式错误"}]
        
        if "command" not in args:
            return [{"error": "缺少 command 参数"}]
    
    return [{"command": args["command"], "tool_call_id": tc.id}]
```

**借鉴价值**：SWE-agent 证明了 **“少即是多”** 。对 MVP 而言，与其实现 10 个半成品工具，不如把 1 个 `bash` 工具做到极致。任何操作（读文件、写文件、搜索、安装依赖）都可以通过 bash 命令完成——关键是**在 Prompt 中教会模型如何使用这些命令**。


## 三、MVP 技术选型表

| 层级         | 技术选型                       | 选择理由                                                     |
| ------------ | ------------------------------ | ------------------------------------------------------------ |
| **Web 框架** | FastAPI                        | 异步支持好、自动生成 API 文档、轻量级，适合 Agent Loop 的异步 IO 密集场景 |
| **沙箱方案** | Docker SDK for Python          | MVP 阶段最直接的隔离方案。Docker SDK 提供 `containers.run()`、`exec_run()` 等 API，无需额外搭建通信层 |
| **LLM 调用** | OpenAI SDK / Anthropic SDK     | 直接调用官方 SDK，不引入 LangChain 等抽象层，保持对 Tool Call 的完全控制 |
| **流式推送** | FastAPI + SSE                  | 实时推送 Agent 每一步的执行状态给前端                        |
| **状态存储** | 内存（MVP）/ Redis（生产）     | MVP 阶段用 Python dict 存状态，简单快速                      |
| **任务队列** | 无（同步执行）/ Celery（生产） | MVP 阶段直接 HTTP 请求处理，不引入额外组件                   |
| **前端**     | 无（纯 API）/ 简单 HTML        | MVP 聚焦后端核心逻辑，可用 curl 或 Postman 测试              |


## 四、可直接运行的 MVP 核心代码骨架

### 4.1 项目目录结构

```
cloud-agent-platform/
├── backend/
│   ├── __init__.py
│   ├── main.py                 # FastAPI 入口
│   ├── config.py               # 配置管理
│   │
│   ├── agent/
│   │   ├── __init__.py
│   │   ├── loop.py             # Agent 核心闭环 (Agent Loop)
│   │   ├── state.py            # 状态定义与管理
│   │   └── history.py          # 上下文窗口管理
│   │
│   ├── sandbox/
│   │   ├── __init__.py
│   │   ├── manager.py          # 沙箱创建/销毁 (Docker)
│   │   └── executor.py         # 命令执行封装
│   │
│   ├── tools/
│   │   ├── __init__.py
│   │   ├── registry.py         # 工具注册表
│   │   ├── bash.py             # Bash 工具实现
│   │   └── files.py            # 文件操作工具 (可选)
│   │
│   ├── llm/
│   │   ├── __init__.py
│   │   └── client.py           # LLM 调用封装 (OpenAI/Anthropic)
│   │
│   └── api/
│       ├── __init__.py
│       └── routes.py           # API 路由定义
│
├── requirements.txt
├── Dockerfile                   # (可选) 用于部署控制面
└── README.md
```

### 4.2 核心代码片段

#### （1）`agent/state.py` —— 状态管理

```python
from dataclasses import dataclass, field
from typing import List, Tuple, Optional, Any
from enum import Enum


class TodoStatus(Enum):
    PENDING = "pending"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    BLOCKED = "blocked"


@dataclass
class TodoItem:
    id: str
    description: str
    status: TodoStatus = TodoStatus.PENDING


@dataclass
class Action:
    """Agent 执行的动作"""
    type: str  # "bash", "write_file", "read_file", "finish"
    params: dict
    tool_call_id: Optional[str] = None


@dataclass
class Observation:
    """动作执行后的观察结果"""
    type: str  # "bash_output", "file_content", "error", "finish"
    content: str
    tool_call_id: Optional[str] = None
    metadata: dict = field(default_factory=dict)


@dataclass
class AgentState:
    """Agent 的完整状态"""
    task: str
    iteration: int = 0
    max_iterations: int = 50
    
    # 历史记录: (Action, Observation) 配对
    history: List[Tuple[Action, Observation]] = field(default_factory=list)
    
    # 待办列表
    todo_list: List[TodoItem] = field(default_factory=list)
    
    # 错误信息
    error: Optional[str] = None
    
    # 是否完成
    finished: bool = False
    
    # Token 统计 (粗略)
    total_tokens: int = 0
    
    def add_step(self, action: Action, observation: Observation):
        """添加一步到历史"""
        self.history.append((action, observation))
        self.iteration += 1
    
    def get_recent_history(self, max_pairs: int = 20) -> List[Tuple[Action, Observation]]:
        """获取最近的 N 轮历史（用于上下文窗口管理）"""
        return self.history[-max_pairs:]
    
    def to_messages(self) -> List[dict]:
        """将 State 转换为 LLM 的消息格式"""
        messages = [
            {"role": "system", "content": self._build_system_prompt()}
        ]
        
        for action, observation in self.get_recent_history():
            # 将 Action 转为 assistant 消息
            messages.append({
                "role": "assistant",
                "content": None,
                "tool_calls": [{
                    "id": action.tool_call_id or f"call_{len(messages)}",
                    "type": "function",
                    "function": {
                        "name": action.type,
                        "arguments": json.dumps(action.params)
                    }
                }]
            })
            # 将 Observation 转为 tool 消息
            messages.append({
                "role": "tool",
                "tool_call_id": observation.tool_call_id or f"call_{len(messages)}",
                "content": observation.content[:10000]  # 截断过长输出
            })
        
        return messages
    
    def _build_system_prompt(self) -> str:
        return """你是一个自主 AI Agent，通过执行命令来完成用户任务。
        
可用工具:
- bash: 执行任意 bash 命令。参数: {"command": "命令字符串"}
- finish: 任务完成时调用。参数: {"result": "最终结果描述"}

规则:
1. 每步只能调用一个工具
2. 任务完成后必须调用 finish
3. 命令输出超过 10000 字符会被截断
"""
```

#### （2）`sandbox/manager.py` —— 沙箱管理（Docker）

```python
import docker
import uuid
from typing import Optional


class SandboxManager:
    """Docker 沙箱管理器"""
    
    def __init__(self, image: str = "python:3.11-slim"):
        self.client = docker.from_env()
        self.image = image
        self._containers: dict = {}  # session_id -> container
    
    def create_sandbox(self, session_id: Optional[str] = None) -> str:
        """创建一个新的沙箱容器"""
        if session_id is None:
            session_id = f"agent-{uuid.uuid4().hex[:8]}"
        
        container = self.client.containers.run(
            image=self.image,
            command="tail -f /dev/null",  # 保持容器运行
            detach=True,
            name=session_id,
            remove=False,
            working_dir="/workspace",
            mem_limit="512m",
            network_mode="bridge",
        )
        
        self._containers[session_id] = container
        return session_id
    
    def exec_command(self, session_id: str, command: str, timeout: int = 30) -> dict:
        """在沙箱中执行命令"""
        container = self._containers.get(session_id)
        if not container:
            raise ValueError(f"Sandbox {session_id} not found")
        
        # 使用 Docker exec API 执行命令
        exec_result = container.exec_run(
            cmd=["bash", "-c", command],
            timeout=timeout,
            demux=False,  # 合并 stdout/stderr
        )
        
        return {
            "exit_code": exec_result.exit_code,
            "output": exec_result.output.decode("utf-8", errors="ignore"),
        }
    
    def write_file(self, session_id: str, path: str, content: str):
        """向沙箱写入文件"""
        container = self._containers.get(session_id)
        if not container:
            raise ValueError(f"Sandbox {session_id} not found")
        
        # 使用 tar 流写入文件
        import io
        import tarfile
        
        tar_stream = io.BytesIO()
        with tarfile.open(fileobj=tar_stream, mode="w") as tar:
            data = content.encode("utf-8")
            tarinfo = tarfile.TarInfo(name=path.lstrip("/"))
            tarinfo.size = len(data)
            tar.addfile(tarinfo, io.BytesIO(data))
        
        tar_stream.seek(0)
        container.put_archive("/", tar_stream)
    
    def read_file(self, session_id: str, path: str) -> str:
        """从沙箱读取文件"""
        container = self._containers.get(session_id)
        if not container:
            raise ValueError(f"Sandbox {session_id} not found")
        
        result = container.exec_run(
            cmd=["cat", path],
            demux=False,
        )
        return result.output.decode("utf-8", errors="ignore")
    
    def destroy_sandbox(self, session_id: str):
        """销毁沙箱"""
        container = self._containers.pop(session_id, None)
        if container:
            container.stop(timeout=5)
            container.remove()
```

#### （3）`agent/loop.py` —— Agent 核心闭环

```python
import asyncio
import json
from typing import Optional

from .state import AgentState, Action, Observation
from ..sandbox.manager import SandboxManager
from ..llm.client import LLMClient
from ..tools.registry import ToolRegistry


class AgentLoop:
    """Agent 核心执行闭环"""
    
    def __init__(
        self,
        llm_client: LLMClient,
        sandbox_manager: SandboxManager,
        tool_registry: ToolRegistry,
        max_iterations: int = 50,
    ):
        self.llm = llm_client
        self.sandbox = sandbox_manager
        self.tools = tool_registry
        self.max_iterations = max_iterations
    
    async def run(self, task: str, session_id: Optional[str] = None) -> dict:
        """执行 Agent 闭环"""
        # 1. 创建沙箱
        if session_id is None:
            session_id = self.sandbox.create_sandbox()
        else:
            # 确保沙箱存在（实际应检查）
            pass
        
        # 2. 初始化 State
        state = AgentState(
            task=task,
            max_iterations=self.max_iterations,
        )
        
        # 3. 进入 Agent Loop
        try:
            while not state.finished and state.iteration < state.max_iterations:
                # 3.1 构建消息并调用 LLM
                messages = state.to_messages()
                response = await self.llm.chat(
                    messages=messages,
                    tools=self.tools.get_tool_definitions(),
                )
                
                # 3.2 解析 LLM 响应
                action = self._parse_response(response)
                
                # 3.3 执行 Action（在沙箱中）
                observation = await self._execute_action(
                    session_id, action, state
                )
                
                # 3.4 记录历史
                state.add_step(action, observation)
                
                # 3.5 流式推送（通过回调或 SSE）
                if self.on_step:
                    await self.on_step(action, observation, state)
                
                # 3.6 检查是否完成
                if action.type == "finish":
                    state.finished = True
                    return {
                        "status": "success",
                        "result": action.params.get("result", "Task completed"),
                        "iterations": state.iteration,
                        "history": state.history,
                    }
            
            # 超出迭代次数
            return {
                "status": "timeout",
                "result": f"Exceeded max iterations ({self.max_iterations})",
                "iterations": state.iteration,
                "history": state.history,
            }
            
        except Exception as e:
            return {
                "status": "error",
                "result": str(e),
                "iterations": state.iteration,
                "history": state.history,
            }
        finally:
            # 4. 销毁沙箱
            self.sandbox.destroy_sandbox(session_id)
    
    def _parse_response(self, response: dict) -> Action:
        """解析 LLM 响应为 Action"""
        # 检查是否有 tool_calls
        choice = response.get("choices", [{}])[0]
        message = choice.get("message", {})
        tool_calls = message.get("tool_calls", [])
        
        if not tool_calls:
            # 没有 tool_call -> 作为思考处理，继续循环
            return Action(
                type="think",
                params={"content": message.get("content", "")},
                tool_call_id=None,
            )
        
        # 取第一个 tool_call
        tc = tool_calls[0]
        func = tc.get("function", {})
        name = func.get("name", "")
        args = json.loads(func.get("arguments", "{}"))
        
        return Action(
            type=name,
            params=args,
            tool_call_id=tc.get("id"),
        )
    
    async def _execute_action(
        self, 
        session_id: str, 
        action: Action,
        state: AgentState,
    ) -> Observation:
        """执行 Action 并返回 Observation"""
        try:
            if action.type == "bash":
                result = self.sandbox.exec_command(
                    session_id, 
                    action.params.get("command", ""),
                    timeout=30,
                )
                return Observation(
                    type="bash_output",
                    content=result["output"][:10000],  # 截断
                    tool_call_id=action.tool_call_id,
                    metadata={"exit_code": result["exit_code"]},
                )
            
            elif action.type == "finish":
                return Observation(
                    type="finish",
                    content=action.params.get("result", "Task completed"),
                    tool_call_id=action.tool_call_id,
                )
            
            elif action.type == "think":
                # 思考不需要执行
                return Observation(
                    type="think",
                    content=action.params.get("content", ""),
                    tool_call_id=action.tool_call_id,
                )
            
            else:
                return Observation(
                    type="error",
                    content=f"Unknown action type: {action.type}",
                    tool_call_id=action.tool_call_id,
                )
                
        except TimeoutError:
            return Observation(
                type="error",
                content=f"Command timed out after 30 seconds",
                tool_call_id=action.tool_call_id,
            )
        except Exception as e:
            return Observation(
                type="error",
                content=f"Execution error: {str(e)}",
                tool_call_id=action.tool_call_id,
            )
    
    async def on_step(self, action: Action, observation: Observation, state: AgentState):
        """每一步的回调（用于 SSE 推送）"""
        pass  # 由外部实现
```

#### （4）`llm/client.py` —— LLM 调用封装

```python
import os
from typing import List, Optional
from openai import AsyncOpenAI


class LLMClient:
    """LLM 客户端封装（支持 OpenAI/Anthropic 兼容接口）"""
    
    def __init__(
        self,
        model: str = "gpt-4o",
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.model = model
        self.client = AsyncOpenAI(
            api_key=api_key or os.getenv("OPENAI_API_KEY"),
            base_url=base_url or os.getenv("OPENAI_BASE_URL"),
        )
    
    async def chat(
        self,
        messages: List[dict],
        tools: Optional[List[dict]] = None,
        temperature: float = 0.3,
    ) -> dict:
        """调用 LLM"""
        params = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        
        if tools:
            params["tools"] = tools
            params["tool_choice"] = "auto"
        
        response = await self.client.chat.completions.create(**params)
        
        # 转换为统一格式
        choice = response.choices[0]
        message = choice.message
        
        result = {
            "choices": [{
                "message": {
                    "content": message.content,
                    "tool_calls": [
                        {
                            "id": tc.id,
                            "type": "function",
                            "function": {
                                "name": tc.function.name,
                                "arguments": tc.function.arguments,
                            }
                        }
                        for tc in (message.tool_calls or [])
                    ]
                }
            }]
        }
        
        # 记录 token 消耗
        if hasattr(response, "usage"):
            pass  # 可用于状态统计
        
        return result
```

#### （5）`tools/registry.py` —— 工具注册表

```python
from typing import List, Dict


class ToolRegistry:
    """工具注册表 - 管理 Agent 可用的所有工具"""
    
    def __init__(self):
        self._tools: Dict[str, dict] = {}
        self._register_default_tools()
    
    def _register_default_tools(self):
        """注册默认工具"""
        self.register({
            "type": "function",
            "function": {
                "name": "bash",
                "description": "Execute a bash command in the sandbox environment",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "command": {
                            "type": "string",
                            "description": "The bash command to execute",
                        }
                    },
                    "required": ["command"],
                },
            },
        })
        
        self.register({
            "type": "function",
            "function": {
                "name": "finish",
                "description": "Call this when the task is completed",
                "parameters": {
                    "type": "object",
                    "properties": {
                        "result": {
                            "type": "string",
                            "description": "Final result description",
                        }
                    },
                    "required": ["result"],
                },
            },
        })
    
    def register(self, tool_def: dict):
        """注册一个工具"""
        name = tool_def["function"]["name"]
        self._tools[name] = tool_def
    
    def get_tool_definitions(self) -> List[dict]:
        """获取所有工具定义（用于 LLM 调用）"""
        return list(self._tools.values())
    
    def get_tool(self, name: str) -> dict:
        """获取特定工具定义"""
        return self._tools.get(name)
```

#### （6）`main.py` —— FastAPI 入口

```python
from fastapi import FastAPI, BackgroundTasks
from fastapi.responses import StreamingResponse
import json
import asyncio

from .agent.loop import AgentLoop
from .agent.state import AgentState
from .sandbox.manager import SandboxManager
from .llm.client import LLMClient
from .tools.registry import ToolRegistry

app = FastAPI(title="Cloud Agent Platform")

# 全局依赖
llm_client = LLMClient()
sandbox_manager = SandboxManager()
tool_registry = ToolRegistry()


@app.post("/agent/run")
async def run_agent(task: str):
    """同步执行 Agent（等待完成）"""
    loop = AgentLoop(llm_client, sandbox_manager, tool_registry)
    result = await loop.run(task)
    return result


@app.post("/agent/stream")
async def stream_agent(task: str):
    """流式执行 Agent（SSE 推送每一步）"""
    
    async def event_generator():
        loop = AgentLoop(llm_client, sandbox_manager, tool_registry)
        
        # 注入回调
        async def on_step(action, observation, state):
            yield f"data: {json.dumps({
                'type': 'step',
                'action': {'type': action.type, 'params': action.params},
                'observation': {'type': observation.type, 'content': observation.content[:500]},
                'iteration': state.iteration,
            })}\n\n"
        
        loop.on_step = on_step
        
        # 执行
        result = await loop.run(task)
        yield f"data: {json.dumps({
            'type': 'done',
            'result': result,
        })}\n\n"
    
    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@app.get("/health")
async def health():
    return {"status": "ok"}
```


## 五、从 MVP 到生产级的演进 Roadmap

### Phase 1: MVP（1-2 天）✅

| 能力       | 实现方式               |
| ---------- | ---------------------- |
| Agent Loop | 单线程同步执行         |
| 沙箱       | Docker SDK（本地）     |
| 状态管理   | 内存 dict              |
| 工具       | 仅 `bash` + `finish`   |
| 上下文管理 | 简单截断（最近 20 轮） |
| 多租户     | 不支持                 |
| 持久化     | 不支持                 |

### Phase 2: 生产就绪（1-2 周）

| 能力           | 演进方案                                                   |
| -------------- | ---------------------------------------------------------- |
| **沙箱**       | 从 Docker 本地模式迁移到 E2B / Firecracker，实现硬件级隔离 |
| **通信**       | 从 Docker exec 迁移到 gRPC（沙箱内运行 gRPC server）       |
| **状态持久化** | 引入 Redis 存储 State，支持断点恢复                        |
| **任务队列**   | 引入 Celery / Temporal，支持异步执行和重试                 |
| **上下文管理** | 实现智能摘要压缩（LLM 生成摘要）                           |
| **多工具**     | 扩展工具集：文件读写、代码搜索、浏览器等                   |

### Phase 3: 规模化（1 个月）

| 能力                 | 演进方案                                            |
| -------------------- | --------------------------------------------------- |
| **多 Agent 并发**    | 实现 Agent Scheduler，支持 round-robin / 优先级调度 |
| **Agent Delegation** | 支持主 Agent 将子任务委托给专用 Agent               |
| **步骤预算**         | 引入 token 预算和步骤预算，防止失控                 |
| **多租户隔离**       | 每个租户独立命名空间、资源配额                      |
| **可观测性**         | 接入 OpenTelemetry，记录完整执行轨迹                |
| **模板管理**         | 实现 Template 机制（类似 E2B），预置不同任务的环境  |

### Phase 4: 企业级（持续迭代）

- **沙箱池化**：预热沙箱池，冷启动 < 150ms
- **Checkpoint/Restore**：支持沙箱状态快照与恢复
- **安全策略**：网络访问控制、命令白名单、资源限制
- **混合调度**：融合 K8s + 云函数，弹性扩缩容


## 关键参考资源

1. **E2B 官方仓库**：https://github.com/e2b-dev/code-interpreter
2. **OpenDevin (OpenHands)**：https://github.com/OpenHands/OpenHands
3. **SWE-agent**：https://github.com/SWE-agent/SWE-agent
4. **mini-swe-agent**：核心 < 100 行 Python，极佳的学习范本
5. **AgentBox**：gRPC 沙箱参考实现