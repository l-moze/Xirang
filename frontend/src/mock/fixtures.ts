// 标杆状态包的 Xirang domain fixtures。
//
// 这些是真实协议形状的对象（与 backend/xirang/contracts 一一对应），
// 通过 domain/projection 的同一套 reducer 生成投影——状态包渲染的是真实
// 代码路径，不是为截图特制的组件。
//
// 只在开发构建中被引用（App 的状态包路由动态 import），不进生产 bundle。

import { applyEvent, applySnapshot, emptyProjection, type TaskProjection } from "../domain/projection";
import type {
  ObservationStatus,
  TaskEventDto,
  TaskSnapshotDto,
  TaskStatus,
  TerminationReason,
  UsageDto,
} from "../xirang-api/types";

const BASE_TIME = Date.parse("2026-07-29T09:12:04Z");

function at(offsetSeconds: number): string {
  return new Date(BASE_TIME + offsetSeconds * 1000).toISOString();
}

export class EventBuilder {
  private nextId = 1;
  private seconds = 0;
  readonly events: TaskEventDto[] = [];

  constructor(readonly taskId: string) {}

  private push<T>(type: TaskEventDto["type"], payload: T, gapSeconds = 3): TaskEventDto {
    this.seconds += gapSeconds;
    const event: TaskEventDto<T> = {
      event_id: this.nextId++,
      task_id: this.taskId,
      type,
      timestamp: at(this.seconds),
      payload,
    };
    this.events.push(event as TaskEventDto);
    return event as TaskEventDto;
  }

  /** 制造事件 ID 缺口：模拟服务端事件日志裁剪或重放缺口。 */
  skipIds(count: number): this {
    this.nextId += count;
    return this;
  }

  created(task: string, hasWorkspace = false): this {
    this.push("task.created", { task, has_workspace: hasWorkspace }, 0);
    return this;
  }

  started(): this {
    this.push("task.started", {}, 2);
    return this;
  }

  action(iteration: number, tool: string, argumentsText: string): this {
    this.push("agent.action", { iteration, tool, arguments: argumentsText }, 2);
    return this;
  }

  observation(
    toolCallId: string,
    content: string,
    status: ObservationStatus = "ok",
    exitCode: number | null = 0,
    truncated = false,
  ): this {
    this.push(
      "tool.observation",
      { tool_call_id: toolCallId, status, exit_code: exitCode, truncated, content },
      2,
    );
    return this;
  }

  budget(usage: UsageDto): this {
    this.push("budget.updated", usage, 0);
    return this;
  }

  cancelling(): this {
    this.push("task.cancelling", {}, 1);
    return this;
  }

  terminal(
    status: TaskStatus,
    reason: TerminationReason,
    finalMessage: string | null,
    usage: UsageDto,
    artifactAvailable: boolean,
  ): this {
    this.push(
      "task.terminal",
      {
        status,
        termination_reason: reason,
        final_message: finalMessage,
        usage,
        artifact_available: artifactAvailable,
      },
      2,
    );
    return this;
  }

  /** 一个完整的 bash 因果组（MVP 事件：action 无 tool_call_id，顺序配对）。 */
  bash(
    iteration: number,
    command: string,
    output: string,
    options: {
      status?: ObservationStatus;
      exitCode?: number | null;
      truncated?: boolean;
      usage?: UsageDto;
    } = {},
  ): this {
    this.action(iteration, "bash", JSON.stringify({ command }));
    this.observation(
      `call_${iteration}`,
      output,
      options.status ?? "ok",
      options.exitCode ?? 0,
      options.truncated ?? false,
    );
    if (options.usage) this.budget(options.usage);
    return this;
  }

  finish(iteration: number, result: string): this {
    this.action(iteration, "finish", JSON.stringify({ result }));
    return this;
  }
}

export function usage(
  iterations: number,
  promptTokens: number,
  completionTokens: number,
  elapsedMs: number,
): UsageDto {
  return {
    iterations,
    prompt_tokens: promptTokens,
    completion_tokens: completionTokens,
    elapsed_ms: elapsedMs,
  };
}

export function snapshot(
  taskId: string,
  status: TaskStatus,
  options: {
    reason?: TerminationReason | null;
    finalMessage?: string | null;
    error?: string | null;
    usage?: UsageDto;
    artifactAvailable?: boolean;
    terminationPending?: boolean;
    lastEventId?: number;
    startedOffset?: number;
    finishedOffset?: number | null;
  } = {},
): TaskSnapshotDto {
  return {
    task_id: taskId,
    status,
    created_at: at(0),
    started_at: options.startedOffset === undefined ? at(2) : at(options.startedOffset),
    finished_at:
      options.finishedOffset === undefined
        ? null
        : options.finishedOffset === null
          ? null
          : at(options.finishedOffset),
    final_message: options.finalMessage ?? null,
    termination_reason: options.reason ?? null,
    error: options.error ?? null,
    usage: options.usage ?? usage(0, 0, 0, 0),
    artifact_available: options.artifactAvailable ?? false,
    termination_pending: options.terminationPending ?? false,
    last_event_id: options.lastEventId ?? 0,
  };
}

/** 用真实 reducer 构造投影：事件按 ID 应用，缺口/冲突照常被记录。 */
export function buildProjection(
  taskId: string,
  events: TaskEventDto[],
  snap: TaskSnapshotDto | null,
): TaskProjection {
  const projection = emptyProjection(taskId);
  for (const event of events) applyEvent(projection, event);
  if (snap) applySnapshot(projection, snap);
  return projection;
}
