// 任务主视图的一级信息派生（ui-design §3.1.4 的三个问题）。
// 全部来自快照与事件，不做任何本地推断；快照是状态权威。

import {
  bashCommandPreview,
  deriveToolCallGroups,
  type ToolCallGroup,
} from "../../domain/projection";
import type { TaskProjection } from "../../domain/projection";
import type { TaskEventDto, TaskStatus, TerminationReason } from "../../xirang-api/types";

export interface TaskSummary {
  /** 1. 任务现在处于什么状态：平台生命周期（快照权威，事件兜底）。 */
  status: TaskStatus | null;
  terminationReason: TerminationReason | null;
  terminationPending: boolean;
  isTerminal: boolean;
  cancellable: boolean;
  /** 2. Agent 进行到哪里：迭代与 finish 声明。 */
  iterations: number;
  agentFinished: boolean;
  latestActivity: string | null;
  groupCount: number;
  errorCount: number;
  /** 3. 结果是否经过验证：本版本恒为“未配置”，不与平台终态合并。 */
  verification: "not_configured";
  lastEventId: number;
}

const TERMINAL: ReadonlySet<TaskStatus> = new Set([
  "succeeded",
  "failed",
  "limit_exceeded",
  "cancelled",
]);

function latestActivityText(groups: ToolCallGroup[]): string | null {
  const last = groups[groups.length - 1];
  if (!last) return null;
  if (last.tool === "finish") return "Agent 声明完成，等待平台收口";
  if (last.tool === "bash") {
    const command = bashCommandPreview(last.argumentsText).split("\n", 1)[0] ?? "";
    return last.observation === null ? `正在执行：${command}` : `最近执行：${command}`;
  }
  return `最近行动：${last.tool}`;
}

export function summarize(projection: TaskProjection): TaskSummary {
  const snapshot = projection.snapshot;
  const events = projection.orderedEventIds
    .map((id) => projection.eventsById.get(id))
    .filter((event): event is TaskEventDto => event !== undefined);
  const { groups } = deriveToolCallGroups(events);

  const status = snapshot?.status ?? projection.terminalEvent?.status ?? null;
  const iterations =
    snapshot?.usage.iterations ??
    projection.budget?.iterations ??
    (groups.length > 0 ? groups[groups.length - 1].iteration : 0);

  return {
    status,
    terminationReason:
      snapshot?.termination_reason ?? projection.terminalEvent?.termination_reason ?? null,
    terminationPending: snapshot?.termination_pending ?? false,
    isTerminal: status !== null && TERMINAL.has(status),
    // 取消对 pending/running 有意义；终态任务后端幂等返回快照，UI 不再提供入口。
    cancellable: status === "pending" || status === "running",
    iterations,
    agentFinished: groups.some((group) => group.tool === "finish"),
    latestActivity: latestActivityText(groups),
    groupCount: groups.length,
    errorCount: groups.filter(
      (group) => group.observation !== null && group.observation.status !== "ok",
    ).length,
    verification: "not_configured",
    lastEventId: projection.reconciliation.lastAppliedEventId,
  };
}
