// Normalized UI projection（ui-design §4.4/§4.5/§5.1）。
// 纯函数、无框架依赖：事件去重/缺口/冲突、ordinal 因果配对、快照对账。
// UI store（Zustand）只是这些纯函数的薄壳；store 不生成服务端终态。

import type {
  AgentActionPayload,
  BudgetUpdatedPayload,
  TaskEventDto,
  TaskSnapshotDto,
  TaskTerminalPayload,
  ToolObservationPayload,
} from "../xirang-api/types";

export type PairingProvenance = "tool_call_id" | "ordinal";
export type PairStatus =
  | "action_only"
  | "complete"
  | "observation_without_action"
  | "conflict";

export interface ToolCallGroup {
  /** tool_call_id（M6）或 `(iteration,迭代内序号)` 合成的稳定本地键。 */
  key: string;
  provenance: PairingProvenance;
  iteration: number;
  tool: string;
  argumentsText: string;
  actionEventId: number;
  actionTimestamp: string;
  observationEventId: number | null;
  observation: ToolObservationPayload | null;
  status: PairStatus;
  /** MVP 中 finish/none 无 observation 属合法（D6）；其余 action_only 是异常。 */
  legitimateSolo: boolean;
}

export interface OrphanObservation {
  eventId: number;
  timestamp: string;
  observation: ToolObservationPayload;
}

export interface EventGap {
  /** 缺口前最后一个已应用 ID。 */
  afterId: number;
  /** 缺口后第一个已应用 ID。 */
  beforeId: number;
}

export interface ReconciliationState {
  lastAppliedEventId: number;
  /** 应用时曾观察到 ID 缺口（供 supervisor 触发 resync；展示用 deriveGaps）。 */
  gapDetected: boolean;
  conflicts: number[];
  duplicates: number;
  schemaErrors: { eventId: number | null; message: string }[];
  resyncing: boolean;
}

export interface TaskProjection {
  taskId: string;
  snapshot: TaskSnapshotDto | null;
  eventsById: Map<number, TaskEventDto>;
  orderedEventIds: number[];
  budget: BudgetUpdatedPayload | null;
  taskText: string | null;
  hasWorkspace: boolean;
  started: boolean;
  cancelling: boolean;
  terminalEvent: TaskTerminalPayload | null;
  reconciliation: ReconciliationState;
}

export function emptyProjection(taskId: string): TaskProjection {
  return {
    taskId,
    snapshot: null,
    eventsById: new Map(),
    orderedEventIds: [],
    budget: null,
    taskText: null,
    hasWorkspace: false,
    started: false,
    cancelling: false,
    terminalEvent: null,
    reconciliation: {
      lastAppliedEventId: 0,
      gapDetected: false,
      conflicts: [],
      duplicates: 0,
      schemaErrors: [],
      resyncing: false,
    },
  };
}

export type ApplyResult = "applied" | "duplicate" | "conflict" | "gap";

function eventFingerprint(event: TaskEventDto): string {
  return JSON.stringify({ type: event.type, timestamp: event.timestamp, payload: event.payload });
}

/**
 * 应用一个已校验事件。只按 event_id 连续性与内容指纹对账，不依赖到达顺序。
 * 返回 gap 时事件仍被应用（缺口是事实不是猜测），调用方应触发 resync。
 */
export function applyEvent(projection: TaskProjection, event: TaskEventDto): ApplyResult {
  const rec = projection.reconciliation;
  const existing = projection.eventsById.get(event.event_id);
  if (existing) {
    if (eventFingerprint(existing) === eventFingerprint(event)) {
      rec.duplicates += 1;
      return "duplicate";
    }
    rec.conflicts.push(event.event_id);
    return "conflict";
  }

  const isGap = event.event_id > rec.lastAppliedEventId + 1 && rec.lastAppliedEventId !== 0;
  if (isGap) {
    rec.gapDetected = true;
  }
  if (event.event_id > rec.lastAppliedEventId) {
    rec.lastAppliedEventId = event.event_id;
  }

  projection.eventsById.set(event.event_id, event);
  // 到达基本有序：尾部追加是常态；乱序到达时保持升序插入。
  const ids = projection.orderedEventIds;
  if (ids.length === 0 || event.event_id > ids[ids.length - 1]) {
    ids.push(event.event_id);
  } else {
    let lo = 0;
    let hi = ids.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (ids[mid] < event.event_id) lo = mid + 1;
      else hi = mid;
    }
    ids.splice(lo, 0, event.event_id);
  }

  switch (event.type) {
    case "task.created": {
      const p = event.payload as { task: string; has_workspace: boolean };
      projection.taskText = p.task;
      projection.hasWorkspace = p.has_workspace;
      break;
    }
    case "task.started":
      projection.started = true;
      break;
    case "budget.updated":
      projection.budget = event.payload as BudgetUpdatedPayload;
      break;
    case "task.cancelling":
      projection.cancelling = true;
      break;
    case "task.terminal":
      projection.terminalEvent = event.payload as TaskTerminalPayload;
      break;
    default:
      break;
  }
  return isGap ? "gap" : "applied";
}

/** 从已应用 ID 序列派生当前仍存在的缺口（回放补缺后自动消失）。 */
export function deriveGaps(orderedEventIds: number[]): EventGap[] {
  const gaps: EventGap[] = [];
  for (let i = 1; i < orderedEventIds.length; i += 1) {
    const prev = orderedEventIds[i - 1];
    const curr = orderedEventIds[i];
    if (curr > prev + 1) gaps.push({ afterId: prev, beforeId: curr });
  }
  return gaps;
}

/** 记录一条 schema 拒绝（事件不应用，诊断可见）。 */
export function recordSchemaError(
  projection: TaskProjection,
  eventId: number | null,
  message: string,
): void {
  projection.reconciliation.schemaErrors.push({ eventId, message });
}

/** 快照是状态权威：状态/usage/产物以 snapshot 为准，事件提供叙事。 */
export function applySnapshot(projection: TaskProjection, snapshot: TaskSnapshotDto): void {
  projection.snapshot = snapshot;
}

/** 事件终态与快照终态一致时才停止重连（ui-design §4.5）。 */
export function isTerminalConsistent(projection: TaskProjection): boolean {
  const snap = projection.snapshot;
  if (!snap) return false;
  const terminal = new Set(["succeeded", "failed", "limit_exceeded", "cancelled"]);
  if (!terminal.has(snap.status)) return false;
  if (!projection.terminalEvent) return false;
  return projection.terminalEvent.status === snap.status;
}

const SOLO_TOOLS = new Set(["finish", "none"]);

/**
 * Action/Observation 因果投影（ui-design §5.1）。
 * M6 事件按 tool_call_id 关联（provenance=tool_call_id）；
 * MVP 事件按 event_id 升序后依 D6 顺序契约确定性配对（provenance=ordinal）。
 * 绝不依赖到达顺序猜测。
 */
export function deriveToolCallGroups(events: TaskEventDto[]): {
  groups: ToolCallGroup[];
  orphans: OrphanObservation[];
} {
  const sorted = [...events].sort((a, b) => a.event_id - b.event_id);
  const groups: ToolCallGroup[] = [];
  const orphans: OrphanObservation[] = [];
  const byCallId = new Map<string, ToolCallGroup>();
  const pendingOrdinal: ToolCallGroup[] = [];
  let ordinalSeq = 0;

  for (const event of sorted) {
    if (event.type === "agent.action") {
      const p = event.payload as AgentActionPayload;
      const hasId = typeof p.tool_call_id === "string" && p.tool_call_id.length > 0;
      ordinalSeq += 1;
      const group: ToolCallGroup = {
        key: hasId ? p.tool_call_id! : `ordinal:${p.iteration}:${ordinalSeq}`,
        provenance: hasId ? "tool_call_id" : "ordinal",
        iteration: p.iteration,
        tool: p.tool,
        argumentsText: p.arguments,
        actionEventId: event.event_id,
        actionTimestamp: event.timestamp,
        observationEventId: null,
        observation: null,
        status: "action_only",
        legitimateSolo: SOLO_TOOLS.has(p.tool),
      };
      groups.push(group);
      if (hasId) {
        const prior = byCallId.get(p.tool_call_id!);
        if (prior) prior.status = "conflict";
        byCallId.set(p.tool_call_id!, group);
      } else if (!SOLO_TOOLS.has(p.tool)) {
        pendingOrdinal.push(group);
      }
      continue;
    }
    if (event.type === "tool.observation") {
      const obs = event.payload as ToolObservationPayload;
      const byId = byCallId.get(obs.tool_call_id);
      if (byId && byId.observation === null) {
        byId.observation = obs;
        byId.observationEventId = event.event_id;
        byId.status = "complete";
        continue;
      }
      const ordinal = pendingOrdinal.shift();
      if (ordinal) {
        ordinal.observation = obs;
        ordinal.observationEventId = event.event_id;
        ordinal.status = "complete";
        continue;
      }
      orphans.push({ eventId: event.event_id, timestamp: event.timestamp, observation: obs });
    }
  }
  return { groups, orphans };
}

/** 从 finish action 的 arguments JSON 提取结果摘要（尽力而为，失败返回原文）。 */
export function finishResultPreview(argumentsText: string): string {
  try {
    const parsed: unknown = JSON.parse(argumentsText);
    if (typeof parsed === "object" && parsed !== null && "result" in parsed) {
      const result = (parsed as { result: unknown }).result;
      if (typeof result === "string") return result;
    }
  } catch {
    // 参数不是 JSON 时返回原文截断
  }
  return argumentsText;
}

/** bash 命令摘要：取 arguments.command，失败时返回原文。 */
export function bashCommandPreview(argumentsText: string): string {
  try {
    const parsed: unknown = JSON.parse(argumentsText);
    if (typeof parsed === "object" && parsed !== null && "command" in parsed) {
      const command = (parsed as { command: unknown }).command;
      if (typeof command === "string") return command;
    }
  } catch {
    // fallthrough
  }
  return argumentsText;
}
