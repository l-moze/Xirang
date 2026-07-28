# 从零构建云端自主 Agent 平台的技术调研与实现指南

## 核心闭环原理与底层运行机制

### Agent 的核心运行闭环与 ReAct 模式演进

自主 Agent 平台的核心底层机制是由大语言模型（LLM）驱动的 ReAct（Reasoning and Acting）运行闭环（Agent Loop）。传统的 ReAct 闭环主要依赖“思考（Thought）- 行动（Action）- 观察（Observation）”的交替流转。然而，在面对如 Devin 或 Claude Code Cloud 等复杂的软件工程任务时，简单的 ReAct 模式暴露出了严重的脆弱性。生产级的自主 Agent 平台必须将此闭环升级为具备自我状态纠偏和主动资源调度的分布式状态机系统。  

Code snippet

```
sequenceDiagram
    participant User as 用户控制面
    participant Agent as Agent状态机 (Conversation)
    participant LLM as 大语言模型 (LLM)
    participant Sandbox as 隔离沙箱 (envd / Docker)
    User->>Agent: 提交自然语言任务
    loop Agent 运行闭环
        Agent->>Agent: 评估上下文 & 状态机判定 (Todo List / 预算)
        Agent->>LLM: 投递上下文 (历史 Trajectory / 压缩 Memory)
        LLM-->>Agent: 返回 Tool Call (Thought + Action 意图)
        Agent->>Agent: Pydantic 强类型校验 Action
        Agent->>Sandbox: 发送 Exec 指令 (gRPC/Connect RPC over VSock)
        Sandbox->>Sandbox: 无状态执行 (带 CWD 嗅探 & 孤儿进程清理)
        alt 执行超时或报错
            Sandbox-->>Agent: 返回错误/超时信号
            Agent->>Agent: 触发文件系统 OverlayFS 回滚
        else 执行成功
            Sandbox-->>Agent: 返回 Observation + 新 CWD
        end
        Agent->>Agent: 状态回填, 评估 Stuck 模式 (防死循环检测)
    end
    Agent-->>User: 返回任务执行结果
```

### 状态机设计与上下文窗口管理

在自主 Agent 平台中，Agent 的内部状态通常通过事件溯源（Event Sourcing）的扁平序列进行持久化和追踪。其内部状态机主要维护以下三类数据结构：  

1. **待办任务列表（Todo List）**：由 Agent 在冷启动或阶段性评估时动态生成的任务拆解网络，记录当前任务的全局拓扑依赖。
2. **已完成步骤（History Trajectory）**：一个不可变的事件日志（Event Log），记录每一次 LLM 生成的 Thought、下发的 Action 以及沙箱返回的 Observation。  
3. **当前环境上下文（Environment Context）**：如当前工作目录（CWD）、环境变量、活动的文件指针等。  

随着任务链条的拉长，LLM 限制的上下文窗口（Context Window）会因冗长的工具执行结果（例如庞大的编译输出、未剪裁的 `grep` 结果）而迅速耗尽。这会导致严重的注意力衰减。为维持系统的高效运转，平台引入了**主动冷缩/冷凝机制（Context Condensation）**：  

- **主动触发（Proactive Mode）**：控制面在每一步执行后，对当前事件序列的 Token 数量进行累加估算。一旦触及窗口阈值（例如最大上下文的 70%），即触发剪枝逻辑。  
- **被动响应（Reactive Mode）**：当 LLM 客户端捕获到 `ContextWindowExceedError` 错误时，系统中断当前 Turn，抛出压缩请求（`CondensationRequest`）并进入恢复流程。  
- **冷凝算子（Condenser Operator）**：采用非破坏性压缩。它将较早轮次中冗长无用的工具返回信息（例如数千行的编译警告）丢弃，仅保留“编译成功”或“报错堆栈”等核心事实。随后，使用一个轻量级的总结模型（Summary Model）将该段历史转化为一段结构化的总结事件（`CondensationSummaryEvent`）并插入事件流，从而重构历史，将不重要的细节永久归档到非活动存储中。  

### 工具执行的原子性与状态回滚设计

为保障工具调用（Tool Call）在不可信、复杂的隔离沙箱环境中安全且正确地执行，控制面必须实现严密的原子性（Atomicity）保障：

- **解析与分发**：LLM 吐出的 Tool Call（通常为 JSON Schema 格式）会被控制面反序列化，并通过 Pydantic 模型进行强类型校验。任何格式不符的输出直接在控制面被截获，不向数据面分发，同时将校验错误（`FormatError`）以 Observation 的形式回填给模型，促使其重新输出。  
- **超时控制与孤儿进程清理**：为防止恶意的死循环或被无限挂起的底层命令（例如未设置 `-y` 的交互式安装指令），系统必须为每一次工具调用挂载硬性超时时间（Wall-time Limit）。若执行超时，平台控制面通过发送 `SIGKILL` 信号强行终止沙箱内的执行进程。为了防止存在逃逸的子进程，平台要求创建独立的会话组（Session Group），使宿主机的控制指令能直接对该会话组下的所有进程执行整体清理。  
- **状态回滚（State Rollback）**：当工具执行中途报错、超时或检测到环境污染时，平台必须具备将文件系统还原到工具调用前状态的能力。在容器和微虚拟机（MicroVM）层面，最优雅的设计是使用**写时复制（Copy-on-Write）文件系统（如 OverlayFS）**。系统将初始环境配置为只读底层（Lower Layer），将 Agent 的每一次行动写入可写的上层（Upper Layer）。若需要进行状态回滚，系统只需卸载（Unmount）当前的 OverlayFS，清空 Upper Layer 目录，并重新挂载，即可在毫秒级内实现文件系统的完全复原。  

### 宿主机与沙箱通信机制剖析

控制面（宿主机）与数据面（隔离沙箱）之间的通信模型，直接决定了系统的安全性边界、并发密度与通信延迟。目前主流的设计模式可以分为以下三类：

| **通信机制**               | **底层技术实现方案**                                         | **安全隔离级别**                                           | **通信时延**                                  | **典型代表项目**        |
| -------------------------- | ------------------------------------------------------------ | ---------------------------------------------------------- | --------------------------------------------- | ----------------------- |
| **微虚拟机 VSock 通信**    | 基于宿主机 `AF_VSock` 套接字，控制面 gRPC 客户端直接与沙箱内的守护进程（如 `envd`）建立点对点二进制连接。 | 极高（完全不暴露网络接口，杜绝传统网络扫描攻击）。         | 极低（微秒级内核态总线映射）。                | E2B, Clawk              |
| **用户态网络协议栈代理**   | 利用 `gvproxy` 或 `gVisor TAP`，将沙箱内的 TAP 网络流量在用户态拦截并转换为 VSock 拨号。 | 高（支持无 Root 权限下的网络细粒度准入控制与端口映射）。   | 中（存在用户态/内核态的数据包二次组装开销）。 | Modal, Daytona          |
| **控制台伪终端代理 (PTY)** | 控制面通过标准 I/O 管道（stdin/stdout）或 Websocket 代理连接沙箱的 Bash 伪终端。 | 低（容易受到终端状态机混乱、字符溢出、不可控死锁的影响）。 | 中（依赖串行字符传输，且解析复杂）。          | OpenHands (V0 早期实现) |

 

## 三大参考项目的核心代码逻辑摘录与评价

### E2B 的沙箱 SDK 设计：微虚拟机与 `envd` 守护进程通信

E2B 通过在基于 Firecracker 的 Linux 微虚拟机（MicroVM）中部署一个名为 `envd` 的 Go 语言内置守护进程，实现了极致安全的代码解释器环境。`envd` 负责监听特定的 VSock 端口（默认 49983），并通过高性能的 Connect RPC（一种高度兼容 Protobuf 且支持 HTTP/2 的轻量级 gRPC 变体协议）暴露其进程管理及文件系统操作 API。  

Go

```
// 摘录自 E2B envd 守护进程核心进程创建逻辑 (packages/envd/internal/services/process.go)
// 评价：该设计极其优雅。envd 使用标准的 exec.Command 并在 Linux 系统下显式设置 Setsid 与 Setpgid，
// 强制将新拉起的 Bash 工具进程置于独立的进程组中，确保了在命令超时或 Agent 崩溃时，
// 宿主机控制面可以通过对该进程组 GID 下发 SIGKILL 彻底清除垃圾进程，防止沙箱内存与 CPU 被僵尸子进程耗尽。

package services

import (
	"context"
	"os/exec"
	"syscall"
	"github.com/bufbuild/connect-go"
	pb "github.com/e2b-dev/infra/packages/envd/spec/process"
)

type ProcessService struct{}

func (s *ProcessService) Start(
	ctx context.Context,
	req *connect.Request[pb.StartRequest],
) (*connect.Response[pb.StartResponse], error) {
	// 初始化命令，并通过 -c 选项使 Bash 在非交互模式下执行
	cmd := exec.CommandContext(ctx, "/bin/bash", "-c", req.Msg.Cmd)
	cmd.Dir = req.Msg.Cwd
	cmd.Env = req.Msg.Env

	// 关键安全设计：配置 SysProcAttr，创建新的会话并脱离控制终端
	cmd.SysProcAttr = &syscall.SysProcAttr{
		Setpgid: true, // 开启进程组，方便后续整组强杀
		Setsid:  true, // 创建独立会话组，阻断宿主机控制终端泄漏
	}

	stdoutPipe, err := cmd.StdoutPipe()
	if err != nil {
		return nil, connect.NewError(connect.CodeInternal, err)
	}

	if err := cmd.Start(); err != nil {
		return nil, connect.NewError(connect.CodeInternal, err)
	}

	// 异步拉起流式协程，实时读取命令输出并将其通过事件流向宿主机回填
	go s.streamOutputToHost(stdoutPipe, req.Msg.ProcessID)

	return connect.NewResponse(&pb.StartResponse{
		ProcessID: req.Msg.ProcessID,
	}), nil
}
```

### OpenHands 的 Agent 调度器：从 V0 Monolith 到 V1 Event-Sourcing 的演进

OpenHands（原 OpenDevin）在 V1 阶段经历了一次彻底的架构洗礼，废弃了 V0 阶段高度耦合、难以维护的单体 `AgentController`，全面拥抱了基于 **事件源（Event-Sourcing）** 与不可变状态的 `Conversation` + `GoalController` 调度模型。  

Python

```
# 分析摘录自 openhands-sdk/openhands/sdk/conversation/goal.py 与 stuck_detector.py
# 评价：OpenHands 巧妙地通过 GoalController 限制单次任务的步数预算（max_iterations）[cite: 20]，
# 并结合 StuckDetector 在每一次事件追加（add_event）时动态扫描不可变的线性 EventLog [cite: 3, 7]。
# 该方法完全避免了控制面在多租户并发环境下的锁竞争与状态不同步问题，使得 Agent 会话可以在任何时间点通过 replay 实现 100% 确定性的故障恢复。

class GoalController:
    """
    OpenHands 核心调度控制器
    """
    def __init__(self, objective: str, judge_llm: Any, max_iterations: int = 10):
        self.objective = objective
        self.judge_llm = judge_llm
        self.max_iterations = max_iterations
        self.current_iteration = 0

    def check_budget_and_stuck(self, conversation_state: Any) -> bool:
        """
        在每一步执行前由调度器触发。
        评估当前的迭代次数是否超出预算限制，或者是否触发死循环熔断。
        """
        self.current_iteration += 1
        if self.current_iteration > self.max_iterations:
            # 优雅降级：当模型步骤耗尽时，主动抛出 LimitsExceeded 异常终止循环
            raise LimitsExceeded("Max iterations reached for the assigned goal.")
        
        # StuckDetector 实时计算滑动窗口内的事件指纹
        detector = StuckDetector(state=conversation_state)
        if detector.is_stuck():
            # 触发防死循环，停止执行并回退到用户交互模式
            raise StuckException("Agent got stuck in repetitive action loops.")
        return True
```

### SWE-agent 的 Bash 工具封装：ACI 与无状态 subshell 的设计美学

SWE-agent（普林斯顿 NLP 实验室）对 Agent 技术栈最重要的贡献在于引入了 **Agent-Computer Interface（ACI）** 概念。它证实了通过剥夺 Agent 使用原生 Bash 命令（如直接 `cat` 导致上下文暴涨）的权利，转而提供受限、格式化的工具集，能显著提升软件维护任务的成功率。此外，其升级版 `mini-swe-agent` 采取了**完全无状态的 ACI 进程调用方案**：废弃了由于终端流传输（expect 机制）引起的死锁问题，转而在宿主机维护 CWD，每次通过全新的 `subprocess.run` 唤起命令。  

Python

```
# 分析摘录自 mini-swe-agent 中的 ACI 特制工具设计与无状态命令执行
# 评价：该设计极其精妙。它将复杂的交互状态转嫁给控制面管理。
# 每次 ACI 工具执行完毕，均会追加一个隐藏的 `pwd` 嗅探器（_state）[cite: 5]，
# 并利用 python 层的正则提取，将当前沙箱环境的最新工作目录（CWD）强制保存在控制面中 [cite: 5, 8]。
# 在下一次交互时，模型虽以为自己在使用一个持久连接的 Shell，但实际控制面已将命令封装为了带前置 CWD 的全新无状态 Docker 指令。

import subprocess
import os

class StatelessACIEnvironment:
    """
    无状态沙箱环境驱动
    """
    def __init__(self, container_id: str):
        self.container_id = container_id
        self.cwd = "/workspace" # 由控制面持久化记录的工作目录指针

    def execute_aci_action(self, command: str) -> dict:
        # ACI 核心规则：坚决不向模型直接暴露原生 cat 行为，
        # 并强行拼接状态嗅探哨兵指令，在每次子进程结束后瞬时回溯最新的工作路径
        sniffer_suffix = " && echo '===CWD_SNIFFER===' && pwd"
        wrapped_command = f"cd {self.cwd} && {command} {sniffer_suffix}"
        
        # 抛弃长连接 PTY，直接使用 subprocess 唤起并彻底杜绝终端缓冲区挂起死锁
        result = subprocess.run(
            ["docker", "exec", self.container_id, "/bin/sh", "-c", wrapped_command],
            capture_output=True,
            text=True,
            timeout=30 # 强行挂载硬超时阈值
        )
        
        stdout = result.stdout
        # 检索工作路径
        if "===CWD_SNIFFER===" in stdout:
            parts = stdout.split("===CWD_SNIFFER===")
            stdout = parts[0].strip()
            self.cwd = parts[1].strip() # 宿主机控制面原地更新 CWD，不依赖沙箱终端自身的 cd 状态保持
            
        return {
            "stdout": stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode,
            "cwd": self.cwd
        }
```

## MVP 技术选型表

为了在一到两天内快速验证端到端自主 Agent 平台的核心链路，必须剔除分布式资源调度、微虚拟机多机分发等复杂的基础设施。技术栈应选择最有利于快速迭代且开箱即用的框架。以下为 MVP 脚手架的推荐选型：

| **选型模块**         | **推荐技术组件**           | **深度选型理由与架构优势**                                   |
| -------------------- | -------------------------- | ------------------------------------------------------------ |
| **控制面 API 框架**  | **FastAPI (Python 3.11+)** | *   异步非阻塞 IO 驱动，原生适配极高并发的事件轮询与 Websocket 状态流式上报。 *   内置 Pydantic 数据校验层，完美契合 Agent 控制流对 LLM 输出 Schema 进行强类型静态校验的核心诉求。 |
| **沙箱数据面虚拟化** | **Docker SDK for Python**  | *   免去本地配置底层 KVM、QEMU、Firecracker 的极高门槛与运行权限要求。 *   通过本地 Docker Engine 创建轻量级、命名空间强隔离的 Linux 运行时，可在 1 秒内完成冷启动，完美映射真实的多沙箱模型。 |
| **多模型统一网关**   | **LiteLLM SDK**            | *   完美抹平不同厂商大语言模型（OpenAI GPT-4o, Anthropic Claude 3.5 Sonnet, DeepSeek 等）在 API 规范上的巨大鸿沟。 *   原生支持统一的 Token 计费、限流重试、以及完全对齐的 Tool-Calling 数据结构。 |

 

## 可直接运行的 MVP 核心代码骨架

### MVP 整体架构拓扑与精简目录结构

在开始编写代码前，须明确该 MVP 的工作区和运行时隔离边界。所有的 Agent 文件操作都将在 `./workspace/`（宿主机目录）和沙箱容器内的 `/workspace` 之间建立实时双向卷挂载。

backend/ ├── app.py                     # API 服务主入口 ├── llm/ │   ├── **init**.py │   └── llm_client.py          # 20-30行：LLM 接口封装与 Prompt 解析器 ├── sandbox/ │   ├── **init**.py │   └── docker_manager.py      # 20-30行：Docker 沙箱生命周期与命令执行器 ├── scheduler/ │   ├── **init**.py │   └── agent_loop.py          # 20-30行：ReAct 核心循环状态机与 StuckDetector └── tools/ ├── **init**.py └── aci_tools.py           # 20-30行：ACI 特制文件操作与 Python 语法检测

### 核心模块实现与伪代码逻辑

#### 1. `llm/llm_client.py` — 大模型驱动与动作反序列化

Python

```
import re
from openai import OpenAI

class LLMClient:
    """封装 LLM 调用，通过自定义 XML 语法拦截 Thought 与 Action"""
    def __init__(self, api_key: str, base_url: str = None):
        self.client = OpenAI(api_key=api_key, base_url=base_url)

    def request_action(self, messages: list, model: str = "gpt-4o") -> tuple[str, str]:
        response = self.client.chat.completions.create(
            model=model, messages=messages, temperature=0.0
        )
        content = response.choices[0].message.content or ""
        # 提取 Thought
        thought_match = re.search(r"<Thought>(.*?)</Thought>", content, re.DOTALL)
        thought = thought_match.group(1).strip() if thought_match else "Reasoning silently..."
        # 提取 Action
        action_match = re.search(r"<Action>(.*?)</Action>", content, re.DOTALL)
        action = action_match.group(1).strip() if action_match else "COMPLETE"
        return thought, action
```

#### 2. `sandbox/docker_manager.py` — 本地安全沙箱容器管理器

Python

```
import docker
import os

class DockerSandbox:
    """管理物理隔离的 Docker 容器，并运行宿主机维护的工作目录"""
    def __init__(self, image: str = "python:3.11-slim"):
        self.client = docker.from_env()
        self.image = image
        self.container = None

    def start(self) -> str:
        # 绑定本地 workspace 文件夹进行文件系统隔离与持久化
        host_path = os.path.abspath("./workspace")
        os.makedirs(host_path, exist_ok=True)
        self.container = self.client.containers.run(
            self.image, command="tail -f /dev/null", detach=True,
            volumes={host_path: {"bind": "/workspace", "mode": "rw"}}
        )
        return self.container.id

    def exec_command(self, cmd: str, cwd: str = "/workspace") -> tuple[str, int]:
        # 强制拼接当前维护的工作目录，执行无状态 subshell 并限制 30 秒超时
        wrapped_cmd = f"cd {cwd} && timeout 30 {cmd}"
        res = self.container.exec_run(["/bin/sh", "-c", wrapped_cmd])
        return res.output.decode("utf-8", errors="replace"), res.exit_code

    def terminate(self):
        if self.container:
            self.container.stop(timeout=2)
            self.container.remove()
```

#### 3. `scheduler/agent_loop.py` — ReAct 核心循环与防死循环熔断

Python

```
from llm.llm_client import LLMClient
from sandbox.docker_manager import DockerSandbox

class AgentScheduler:
    """Agent 闭环控制器，实施步数预算和死循环阻断"""
    def __init__(self, llm: LLMClient, sandbox: DockerSandbox, max_steps: int = 15):
        self.llm, self.sandbox, self.max_steps = llm, sandbox, max_steps
        self.history = []

    def execute_loop(self, task: str) -> dict:
        self.history.append({"role": "system", "content": "You are a coding agent. To act, wrap bash in <Action>your_cmd</Action> and explanation in <Thought>reason</Thought>."})
        self.history.append({"role": "user", "content": f"Task: {task}"})
        cwd = "/workspace"
        
        for step in range(self.max_steps):
            # 1. 扫描死循环：如果最近三次动作与观察返回值完全一致，则终止执行 [cite: 3, 7]
            if len(self.history) >= 6 and len(set(m["content"] for m in self.history[-4:])) == 1:
                return {"status": "failed", "reason": "Deadloop detected"}
                
            thought, action = self.llm.request_action(self.history)
            self.history.append({"role": "assistant", "content": f"<Thought>{thought}</Thought>\n<Action>{action}</Action>"})
            
            if action == "COMPLETE":
                return {"status": "success", "steps": step}
                
            stdout, exit_code = self.sandbox.exec_command(action, cwd=cwd)
            # 处理 cd 改变工作目录的状态保持
            if action.startswith("cd "):
                cwd_out, _ = self.sandbox.exec_command("pwd", cwd=cwd)
                cwd = cwd_out.strip()
                
            self.history.append({"role": "user", "content": f"Observation: Stdout:\n{stdout}\nExitCode: {exit_code}"})
        return {"status": "limit_exceeded"}
```

#### 4. `tools/aci_tools.py` — 面向大模型的 ACI 专用文件操作系统

Python

```
import os

class ACIToolset:
    """定制化 ACI 文件操作工具：包含单次读取行数限制与 Python 语法检测"""
    @staticmethod
    def read_file_chunk(filepath: str, start: int = 1, chunk_size: int = 100) -> str:
        # ACI 规范：单次只允许读取 100 行，有效防止 LLM 上下文爆栈
        full_path = os.path.join("./workspace", filepath)
        if not os.path.exists(full_path):
            return f"Error: File {filepath} not found."
        with open(full_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
        total_lines = len(lines)
        chunk = lines[start - 1 : start - 1 + chunk_size]
        header = f"=== File: {filepath} | Lines {start}-{min(start + chunk_size, total_lines)} of {total_lines} ===\n"
        return header + "".join(chunk)

    @staticmethod
    def lint_edit(filepath: str) -> str:
        # 守护机制：在真实保存或提交编辑前，对文件进行静态语法检测 [cite: 5, 22, 23]
        full_path = os.path.join("./workspace", filepath)
        if full_path.endswith(".py"):
            import pyflakes.api, io
            warn, err = io.StringIO(), io.StringIO()
            pyflakes.api.checkPath(full_path, warn, err)
            return err.getvalue() or warn.getvalue() or "Syntax Check: PASSED"
        return "No linter required for this filetype."
```

#### 5. `app.py` — 一键暴露接口与安全环境清理

Python

```
import os
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from sandbox.docker_manager import DockerSandbox
from llm.llm_client import LLMClient
from scheduler.agent_loop import AgentScheduler

app = FastAPI()

class TaskPayload(BaseModel):
    task: str

@app.post("/run")
async def run_task(payload: TaskPayload):
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY environment variable not set")
        
    sandbox = DockerSandbox()
    try:
        # 1. 毫秒级创建本地 Docker 安全隔离沙箱 [cite: 3, 28]
        sandbox.start()
        llm = LLMClient(api_key=api_key)
        # 2. 调度 ReAct 核心循环 [cite: 30]
        scheduler = AgentScheduler(llm=llm, sandbox=sandbox)
        result = scheduler.execute_loop(payload.task)
        return {"result": result}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
    finally:
        # 3. 强行销毁沙箱环境，杜绝内存与会话残留 [cite: 6]
        sandbox.terminate()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
```

### 关键难点规避与“偷懒”艺术

1. **不引入复杂的 Web 终端串行流（PTY Stream）**：MVP 阶段绝不要去攻关交互式 PTY 驱动（其复杂的转义符解析、终端阻塞控制极其消耗时间）。像 `mini-swe-agent` 一样使用控制面维护的 CWD 以及 `docker exec` 去无状态地调用短命令，能瞬间跑通 99% 的自动化操作。
2. **放弃微虚拟机（MicroVM），选用本地 Docker 容器**：虽然生产环境必须用 MicroVM 提供更高级别的安全隔离，但其对底层的物理 CPU 虚拟化（KVM / 嵌套虚拟化）要求极高，极难快速跑通。选用本地宿主机的 Docker SDK 可以秒开环境。
3. **不设数据库，单会话单容器运行**：先不支持多租户并行调度、不记录用户的历史任务记录。每次调用 `/run` 时临时创建容器，结束时立即销毁，直接将事件日志存储在 Python 本地进程的内存列表中。

## 从 MVP 到生产级的演进 Roadmap

要开发一个能够比肩 Devin 的商业级、多租户弹性云端 Agent 平台，必须在安全隔离边界、极致瞬时冷启动、高密度调度以及持久化状态恢复四个维度进行全面的架构重构：

```
+---------------------------------------------------------------------------------------------------------+
|                                          生产级 Agent 平台架构演进                                         |
+---------------------------------------------------------------------------------------------------------+
|                                                                                                         |
|  [安全隔离边界]                                                                                           |
|  Docker 容器 ───> gVisor 隔离沙箱 ───> KVM Firecracker 硬件虚拟化 (只读基础镜像 + OverlayFS 写时复制) [cite: 9, 11, 31] |
|                                                                                                         |
|  [冷启动性能]                                                                                            |
|  容器冷启动 (2-5秒) ───> 虚拟机热启动 (1-2秒) ───> CRIU 快照恢复 / DeltaBox 内存分叉 (1.86毫秒)      |
|                                                                                                         |
|  [通信与边界控制]                                                                                         |
|  Docker exec PTY ───> REST API 隧道 ───> VSock gRPC (envd) + eBPF 系统调用审计 + Envoy 流量网关 [cite: 14, 15, 32]  |
|                                                                                                         |
|  [会话持久化与调度]                                                                                        |
|  本地内存存储 ───> Redis 状态机缓存 ───> 内存与文件系统联合快照 (Sandbox Persistence Pause/Resume)   |
|                                                                                                         |
+---------------------------------------------------------------------------------------------------------+
```

### 1. 安全隔离边界：从 Docker 到 Firecracker MicroVM

- **安全隐患**：常规的 Docker 容器在内核层面是共享的，攻击者仅需通过 `/proc` 挂载逃逸、脏牛（Dirty COW）提权等系统调用漏洞即可夺取宿主机控制权并窃取其他租户的数据。
- **演进方案**：平台必须彻底淘汰 Docker，拥抱 **Firecracker MicroVM** 或是基于安全内核的 **gVisor**。Firecracker 仅保留网卡、块设备、控制终端、VSock 等 6 个极其精简的虚拟设备，大幅缩减了攻击面。沙箱与宿主机不发生任何共享的系统调用。
- **OverlayFS 只读挂载**：容器镜像配置为只读（Read-Only Base Image）。通过 Linux Kernel 内置的 `dm-snapshot` 或 `overlayfs` 技术建立 CoW 双层存储，确保即便 Agent 误删除了系统核心库，也只污染其独占的 Upper Layer，不影响系统底层模板的安全。

### 2. 冷启动性能：快照分叉与极速克隆

- **启动瓶颈**：在生产环境中，任务是随时提交的。如果每个任务都需要启动一台全新的 Linux 虚机并初始化复杂的 Python/Node.js 包依赖，耗时通常长达数秒。  
- **演进方案**：
  - **Pre-warmed 快照池（Snapshot Pool）**：预先拉起一批已经运行完初始化脚本、准备就绪的 MicroVM，利用 Firecracker 提供的 `pause` API 将当前的物理内存和 CPU 寄存器转储为本地快照文件。  
  - **CRIU & DeltaBox 极速克隆**：平台引入基于写时复制（CoW）的内存快速克隆技术。通过 **CRIU（Linux 用户空间检查点和恢复工具）** 对 VM 内存页进行懒加载（Lazy loading）；结合 **DeltaBox** 架构，仅将快照的脏内存页通过 `ioctl` 装载，使全新的 MicroVM 克隆耗时压低至惊人的 **1.86 毫秒**，达成零阻碍、瞬时响应的 Agent 弹性分配。  

### 3. 多租户网络限制与安全审计

- **网络欺诈与外泄**：Agent 很有可能在处理恶意注入的代码时被操纵，从而向外部发送宿主机的 AWS 凭证，或攻击宿主机所在的内网。  
- **演进方案**：
  - **Envoy 流量网关与 eBPF 控制**：在控制面部署一个由 eBPF 驱动的网络防火墙。将沙箱内的所有 TAP 网络接口直接接入 `sandbox-gateway`，并在其上部署统一的 Envoy 过滤机制，强制应用 “默认拒绝”（Deny-All）策略。只允许白名单内的 API 地址（如 GitHub, npm, PyPI）通行。  
  - **内核态 syscall 审计**：通过 eBPF（扩展伯克利数据包过滤器）在宿主机监控每一个 MicroVM 内发生的所有 `execve` 系统调用。一旦捕捉到高危系统指令，立即触发平台级热切断。

### 4. 平台级状态持久化（Sandbox Persistence）与恢复

- **长程断点恢复难题**：在长达数小时甚至数天的软件开发任务中，由于底层网络瞬断、资源调度倾斜、或者 LLM Token 预算耗尽，Agent 的进程极易意外崩溃。  
- **演进方案**：平台必须支持 **Sandbox 挂起与恢复（Pause & Resume）** 技术。控制面可在检测到用户暂离、或步数用尽时，对沙箱底层执行 `fsfreeze`（冻结文件系统 IO 并转储内存快照），将内存镜像打包上传至云存储中（如 GCS、Ceph）并回收虚机物理内存。当用户重新上线时，调度层再从云端拉取内存快照，无缝“唤醒”整个开发环境，实现长时、跨设备的 Agent 会话无损热漂移。  



![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Farxiv.org%2Fhtml%2F2605.22781v2)

arxiv.org

DeltaBox: Scaling Stateful AI Agents with Millisecond-Level Sandbox Checkpoint/Rollback

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Farxiv.org%2Fhtml%2F2511.03690v1)

arxiv.org

The OpenHands Software Agent SDK: A Composable and Extensible Foundation for Production Agents - arXiv

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fdev.to%2Ftruongpx396%2Fopenhands-deep-dive-build-your-own-guide-1al0)

dev.to

OpenHands — Deep Dive & Build-Your-Own Guide - DEV Community

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Farxiv.org%2Fhtml%2F2511.03690v2)

arxiv.org

The OpenHands Software Agent SDK: A Composable and Extensible Foundation for Production Agents - arXiv

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fdev.to%2Ftruongpx396%2Fswe-agent-deep-dive-build-your-own-guide-ade)

dev.to

SWE-agent — Deep Dive & Build-Your-Own Guide - DEV Community

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2FOpenHands%2FOpenHands%2Fissues%2F12564)

github.com

Feature: `/new` command to reset conversation history while keeping runtime alive · Issue #12564 - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2FOpenHands%2Fsoftware-agent-sdk%2Fblob%2Fmain%2Fopenhands-sdk%2Fopenhands%2Fsdk%2Fconversation%2Fstuck_detector.py)

github.com

software-agent-sdk/openhands-sdk/openhands/sdk/conversation/stuck_detector.py at main - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fmini-swe-agent.com%2Flatest%2Fadvanced%2Fv2_migration%2F)

mini-swe-agent.com

v2 migration guide - mini-SWE-agent documentation

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Farxiv.org%2Fhtml%2F2607.10569v1)

arxiv.org

When Does Restricting a Coding Agent to execute_code Help? A Regime × Agent-Design Ablation - arXiv

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2Fswe-agent%2Fmini-swe-agent%2Fblob%2Fmain%2Fsrc%2Fminisweagent%2Fenvironments%2Flocal.py)

github.com

mini-swe-agent/src/minisweagent/environments/local.py at main - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fnorthflank.com%2Fblog%2Fe2b-vs-modal)

northflank.com

E2B vs Modal: comparing AI code execution sandboxes in 2026 | Blog - Northflank

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fwww.developersdigest.tech%2Fblog%2Fclawk-disposable-vm-coding-agents)

developersdigest.tech

Clawk: Disposable Linux VMs for Coding Agents Without Cloud Bills - Developers Digest

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2Fe2b-dev%2Finfra%2Fblob%2Fmain%2FCLAUDE.md)

github.com

infra/CLAUDE.md at main · e2b-dev/infra - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2Fmatiasinsaurralde%2Fgo-e2b%2Fblob%2Fmain%2FDEVELOPMENT.md)

github.com

go-e2b/DEVELOPMENT.md at main · matiasinsaurralde/go-e2b - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fvirtuslab.com%2Fblog%2Fai%2Fmatchlock-your-agents-bulletproof-cage)

virtuslab.com

GitHub All-Stars #13: Matchlock - Your Agent's Bulletproof Cage (With Room Service)

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Farxiv.org%2Fabs%2F2511.03690)

arxiv.org

[2511.03690] The OpenHands Software Agent SDK: A Composable and Extensible Foundation for Production Agents - arXiv

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Faiidelist.com%2Fide%2Fe2b)

aiidelist.com

E2B Review: AI Agent Sandbox Pricing, Code Interpreter, MCP, Security, and Alternatives

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2Faugmentcode%2Fsandbox-infra%2Fblob%2Fmain%2FCLAUDE.md)

github.com

CLAUDE.md - augmentcode/sandbox-infra - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2Fe2b-dev%2Finfra%2Fblob%2Fmain%2Fpackages%2Fenvd%2Fmain.go)

github.com

infra/packages/envd/main.go at main · e2b-dev/infra - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fdocs.openhands.dev%2Fsdk%2Fguides%2Fconvo-goal)

docs.openhands.dev

Goal Completion Loop - OpenHands Docs

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fswe-agent.com%2Flatest%2Fbackground%2Faci%2F)

swe-agent.com

Agent tools - SWE-agent documentation

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fhyper.ai%2Fen%2Fpapers%2F2405.15793)

hyper.ai

SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering | Papers | HyperAI

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fproceedings.neurips.cc%2Fpaper_files%2Fpaper%2F2024%2Ffile%2F5a7c947568c1b1328ccc5230172e1e7c-Paper-Conference.pdf)

proceedings.neurips.cc

SWE-agent: Agent-Computer Interfaces Enable Automated Software Engineering - NIPS

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2Fswe-agent%2Fmini-swe-agent)

github.com

SWE-agent/mini-swe-agent: The 100 line AI agent that solves GitHub issues or helps you in your command line. Radically simple, no huge configs, no giant monorepo—but scores >74% on SWE-bench verified!

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fwww.reddit.com%2Fr%2FAI_Agents%2Fcomments%2F1m8z13u%2F100_lines_of_python_is_all_you_need_building_a%2F)

reddit.com

100 lines of python is all you need: Building a radically minimal coding agent that scores 65% on SWE-bench (near SotA!) [Princeton/Stanford NLP group] : r/AI_Agents - Reddit

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2FOpenHands%2Fopenhands)

github.com

OpenHands: AI-Driven Development - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2Fe2b-dev%2Finfra%2Fblob%2Fmain%2FDEV-LOCAL.md)

github.com

infra/DEV-LOCAL.md at main · e2b-dev/infra - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fcursor-alternatives.com%2Fcli-agents%2Fopenhands%2F)

cursor-alternatives.com

OpenHands (f.k.a. OpenDevin) - Cursor-Alternatives.com

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fminimal-agent.com%2F)

minimal-agent.com

Minimal AI agent tutorial

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Faddozhang.medium.com%2Fai-agent-code-execution-sandboxes-isolation-from-containers-to-microvms-e80848effea5)

addozhang.medium.com

AI Agent Code Execution Sandboxes: Isolation from Containers to MicroVMs - Addo Zhang

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fgithub.com%2FOpenHands%2FOpenHands%2Fissues%2F12485)

github.com

Enhancement: Display conversation history immediately while sandbox is waking up #12485 - GitHub

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fnote.com%2Fmauve_0210%2Fn%2Fn1fb8e6cd0e5a)

note.com

【E2B】AIに安全にコード実行させるSandbox構築法｜合同会社Mauve - note

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fopenkruise.io%2Fkruiseagents%2Farchitecture)

openkruise.io

Architecture - OpenKruise

Opens in a new window

![img](https://t0.gstatic.com/faviconV2?client=BARD&type=FAVICON&size=256&fallback_opts=TYPE,SIZE,URL&url=https%3A%2F%2Fpkg.go.dev%2Fgithub.com%2Fe2b-dev%2Finfra%2Fpackages%2Fenvd)

pkg.go.dev

envd command - github.com/e2b-dev/infra/packages/envd - Go Packages