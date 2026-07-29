// 事件 schema 校验与类型化解析（ui-design §4.5：逐事件验证 task_id、
// 单调 event ID 与 payload schema；schema 错误必须可诊断，不静默吞掉）。

import {
  EVENT_TYPES,
  OBSERVATION_STATUSES,
  TASK_STATUSES,
  TERMINATION_REASONS,
  type AgentActionPayload,
  type BudgetUpdatedPayload,
  type ObservationStatus,
  type TaskCreatedPayload,
  type TaskEventDto,
  type TaskStatus,
  type TaskTerminalPayload,
  type TerminationReason,
  type ToolObservationPayload,
  type UsageDto,
} from "../xirang-api/types";

export class EventSchemaError extends Error {
  readonly eventId: number | null;
  constructor(message: string, eventId: number | null = null) {
    super(message);
    this.name = "EventSchemaError";
    this.eventId = eventId;
  }
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function requireString(obj: Record<string, unknown>, key: string): string {
  const value = obj[key];
  if (typeof value !== "string") throw new EventSchemaError(`payload.${key} 应为字符串`);
  return value;
}

function requireNumber(obj: Record<string, unknown>, key: string): number {
  const value = obj[key];
  if (typeof value !== "number" || !Number.isFinite(value)) {
    throw new EventSchemaError(`payload.${key} 应为数字`);
  }
  return value;
}

function requireBoolean(obj: Record<string, unknown>, key: string): boolean {
  const value = obj[key];
  if (typeof value !== "boolean") throw new EventSchemaError(`payload.${key} 应为布尔值`);
  return value;
}

function optionalString(obj: Record<string, unknown>, key: string): string | null {
  const value = obj[key];
  if (value === null || value === undefined) return null;
  if (typeof value !== "string") throw new EventSchemaError(`payload.${key} 应为字符串或 null`);
  return value;
}

function oneOf<T extends string>(value: string, allowed: readonly T[], what: string): T {
  if ((allowed as readonly string[]).includes(value)) return value as T;
  throw new EventSchemaError(`${what} 取值非法: ${value}`);
}

function parseUsage(value: unknown): UsageDto {
  if (!isRecord(value)) throw new EventSchemaError("usage 应为对象");
  return {
    iterations: requireNumber(value, "iterations"),
    prompt_tokens: requireNumber(value, "prompt_tokens"),
    completion_tokens: requireNumber(value, "completion_tokens"),
    elapsed_ms: requireNumber(value, "elapsed_ms"),
  };
}

/** 解析 SSE data 字段为类型化事件；schema 不符抛 EventSchemaError。 */
export function parseTaskEvent(
  eventId: number,
  type: string,
  data: string,
): TaskEventDto {
  const eventType = oneOf(type, EVENT_TYPES, "事件类型");
  let raw: unknown;
  try {
    raw = JSON.parse(data);
  } catch {
    throw new EventSchemaError("事件 data 不是合法 JSON", eventId);
  }
  if (!isRecord(raw)) throw new EventSchemaError("事件 data 应为 JSON 对象", eventId);
  const taskId = requireString(raw, "task_id");
  const timestamp = requireString(raw, "timestamp");
  const payload = raw.payload;
  if (!isRecord(payload)) throw new EventSchemaError("事件 payload 应为对象", eventId);

  switch (eventType) {
    case "task.created": {
      const p: TaskCreatedPayload = {
        task: requireString(payload, "task"),
        has_workspace: requireBoolean(payload, "has_workspace"),
      };
      return { event_id: eventId, task_id: taskId, type: eventType, timestamp, payload: p };
    }
    case "task.started":
    case "task.cancelling":
      return { event_id: eventId, task_id: taskId, type: eventType, timestamp, payload: {} };
    case "agent.action": {
      const p: AgentActionPayload = {
        iteration: requireNumber(payload, "iteration"),
        tool: requireString(payload, "tool"),
        arguments: requireString(payload, "arguments"),
        tool_call_id: optionalString(payload, "tool_call_id"),
        provider_tool_call_id: optionalString(payload, "provider_tool_call_id"),
      };
      return { event_id: eventId, task_id: taskId, type: eventType, timestamp, payload: p };
    }
    case "tool.observation": {
      const p: ToolObservationPayload = {
        tool_call_id: requireString(payload, "tool_call_id"),
        status: oneOf(
          requireString(payload, "status"),
          OBSERVATION_STATUSES,
          "observation.status",
        ) as ObservationStatus,
        exit_code:
          payload.exit_code === null || payload.exit_code === undefined
            ? null
            : requireNumber(payload, "exit_code"),
        truncated: requireBoolean(payload, "truncated"),
        content: requireString(payload, "content"),
      };
      return { event_id: eventId, task_id: taskId, type: eventType, timestamp, payload: p };
    }
    case "budget.updated": {
      const p: BudgetUpdatedPayload = parseUsage(payload);
      return { event_id: eventId, task_id: taskId, type: eventType, timestamp, payload: p };
    }
    case "task.terminal": {
      const p: TaskTerminalPayload = {
        status: oneOf(
          requireString(payload, "status"),
          TASK_STATUSES,
          "terminal.status",
        ) as TaskStatus,
        termination_reason: oneOf(
          requireString(payload, "termination_reason"),
          TERMINATION_REASONS,
          "terminal.termination_reason",
        ) as TerminationReason,
        final_message: optionalString(payload, "final_message"),
        usage: parseUsage(payload.usage),
        artifact_available: requireBoolean(payload, "artifact_available"),
      };
      return { event_id: eventId, task_id: taskId, type: eventType, timestamp, payload: p };
    }
  }
}
