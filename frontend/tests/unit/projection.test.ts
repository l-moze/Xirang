import { describe, expect, it } from "vitest";
import {
  applyEvent,
  applySnapshot,
  deriveGaps,
  deriveToolCallGroups,
  emptyProjection,
  isTerminalConsistent,
} from "../../src/domain/projection";
import type { TaskEventDto, TaskSnapshotDto } from "../../src/xirang-api/types";

const taskId = "task-1";
const timestamp = "2026-07-29T09:12:04.000Z";

function event(
  eventId: number,
  type: TaskEventDto["type"],
  payload: unknown,
): TaskEventDto {
  return { event_id: eventId, task_id: taskId, type, timestamp, payload };
}

function snapshot(status: TaskSnapshotDto["status"]): TaskSnapshotDto {
  return {
    task_id: taskId,
    status,
    created_at: timestamp,
    started_at: timestamp,
    finished_at: status === "running" ? null : timestamp,
    final_message: null,
    termination_reason: status === "succeeded" ? "agent_finish" : null,
    error: null,
    usage: { iterations: 1, prompt_tokens: 10, completion_tokens: 5, elapsed_ms: 100 },
    artifact_available: status === "succeeded",
    termination_pending: false,
    last_event_id: 4,
  };
}

describe("任务事件对账", () => {
  it("对相同事件去重，对同 ID 不同内容记录冲突", () => {
    const projection = emptyProjection(taskId);
    const created = event(1, "task.created", { task: "修复测试", has_workspace: false });

    expect(applyEvent(projection, created)).toBe("applied");
    expect(applyEvent(projection, created)).toBe("duplicate");
    expect(
      applyEvent(
        projection,
        event(1, "task.created", { task: "被篡改的内容", has_workspace: false }),
      ),
    ).toBe("conflict");
    expect(projection.reconciliation.duplicates).toBe(1);
    expect(projection.reconciliation.conflicts).toEqual([1]);
    expect(projection.taskText).toBe("修复测试");
  });

  it("检测事件缺口，并在乱序补齐后消除展示缺口", () => {
    const projection = emptyProjection(taskId);
    applyEvent(projection, event(1, "task.created", { task: "修复测试", has_workspace: false }));

    expect(applyEvent(projection, event(3, "task.started", {}))).toBe("gap");
    expect(deriveGaps(projection.orderedEventIds)).toEqual([{ afterId: 1, beforeId: 3 }]);

    expect(applyEvent(projection, event(2, "task.started", {}))).toBe("applied");
    expect(projection.orderedEventIds).toEqual([1, 2, 3]);
    expect(deriveGaps(projection.orderedEventIds)).toEqual([]);
  });

  it("只有终态事件与权威快照一致时才认为任务终态已对账", () => {
    const projection = emptyProjection(taskId);
    applySnapshot(projection, snapshot("succeeded"));
    expect(isTerminalConsistent(projection)).toBe(false);

    applyEvent(
      projection,
      event(4, "task.terminal", {
        status: "succeeded",
        termination_reason: "agent_finish",
        final_message: "完成",
        usage: { iterations: 1, prompt_tokens: 10, completion_tokens: 5, elapsed_ms: 100 },
        artifact_available: true,
      }),
    );
    expect(isTerminalConsistent(projection)).toBe(true);
  });
});

describe("Action/Observation 因果投影", () => {
  it("旧协议事件按稳定序号配对，不依赖 observation 的 tool_call_id 猜测", () => {
    const action = event(1, "agent.action", {
      iteration: 1,
      tool: "bash",
      arguments: JSON.stringify({ command: "pytest -q" }),
    });
    const observation = event(2, "tool.observation", {
      tool_call_id: "runtime-call-1",
      status: "ok",
      exit_code: 0,
      truncated: false,
      content: "12 passed",
    });

    const result = deriveToolCallGroups([observation, action]);
    expect(result.orphans).toHaveLength(0);
    expect(result.groups).toHaveLength(1);
    expect(result.groups[0]).toMatchObject({
      provenance: "ordinal",
      status: "complete",
      actionEventId: 1,
      observationEventId: 2,
    });
  });
});
