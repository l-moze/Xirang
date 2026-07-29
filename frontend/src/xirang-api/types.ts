// Xirang REST/SSE 协议 DTO（与 backend/xirang/contracts 对齐，D16/P-TASK）。
// 只描述后端真实存在的字段；未实现的 Phase 2 字段不在此虚构。

export const TASK_STATUSES = [
  "pending",
  "running",
  "succeeded",
  "failed",
  "limit_exceeded",
  "cancelled",
] as const;
export type TaskStatus = (typeof TASK_STATUSES)[number];

export const TERMINAL_STATUSES: ReadonlySet<TaskStatus> = new Set([
  "succeeded",
  "failed",
  "limit_exceeded",
  "cancelled",
]);

export const TERMINATION_REASONS = [
  "agent_finish",
  "iteration_budget",
  "token_budget",
  "time_budget",
  "dead_loop",
  "cancelled_by_user",
  "llm_error",
  "provider_protocol_error",
  "sandbox_error",
  "workspace_error",
  "cleanup_error",
  "internal_error",
] as const;
export type TerminationReason = (typeof TERMINATION_REASONS)[number];

export const OBSERVATION_STATUSES = [
  "ok",
  "error",
  "timed_out",
  "output_limit_exceeded",
  "cancelled",
] as const;
export type ObservationStatus = (typeof OBSERVATION_STATUSES)[number];

export const EVENT_TYPES = [
  "task.created",
  "task.started",
  "agent.action",
  "tool.observation",
  "budget.updated",
  "task.cancelling",
  "task.terminal",
] as const;
export type EventType = (typeof EVENT_TYPES)[number];

export interface UsageDto {
  iterations: number;
  prompt_tokens: number;
  completion_tokens: number;
  elapsed_ms: number;
}

export interface TaskSnapshotDto {
  task_id: string;
  status: TaskStatus;
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  final_message: string | null;
  termination_reason: TerminationReason | null;
  error: string | null;
  usage: UsageDto;
  artifact_available: boolean;
  termination_pending: boolean;
  last_event_id: number;
}

export interface CreateTaskResponseDto {
  task_id: string;
  status: TaskStatus;
  created_at: string;
}

// ---- 事件 payload（D16；M6 前 agent.action 无 tool_call_id） ----

export interface TaskCreatedPayload {
  task: string;
  has_workspace: boolean;
}
export type TaskStartedPayload = Record<string, never>;
export interface AgentActionPayload {
  iteration: number;
  tool: string;
  arguments: string;
  // M6 起存在；MVP 事件中为 undefined。适配层容忍缺失。
  tool_call_id?: string | null;
  provider_tool_call_id?: string | null;
}
export interface ToolObservationPayload {
  tool_call_id: string;
  status: ObservationStatus;
  exit_code: number | null;
  truncated: boolean;
  content: string;
}
export interface BudgetUpdatedPayload {
  iterations: number;
  prompt_tokens: number;
  completion_tokens: number;
  elapsed_ms: number;
}
export type TaskCancellingPayload = Record<string, never>;
export interface TaskTerminalPayload {
  status: TaskStatus;
  termination_reason: TerminationReason;
  final_message: string | null;
  usage: UsageDto;
  artifact_available: boolean;
}

export interface TaskEventDto<T = unknown> {
  event_id: number;
  task_id: string;
  type: EventType;
  timestamp: string;
  payload: T;
}

// ---- 任务创建输入 ----

export type WorkspaceSourceInput =
  | { kind: "empty" }
  | { kind: "zip"; file: File }
  | { kind: "git"; url: string; ref: string | null; depth: number };

export interface CreateTaskInput {
  task: string;
  source: WorkspaceSourceInput;
  idempotencyKey: string;
}
