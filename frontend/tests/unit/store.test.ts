import { describe, expect, it } from "vitest";
import { initialConnection, useWorkbenchStore } from "../../src/app/store";
import type { TaskEventDto, TaskSnapshotDto } from "../../src/xirang-api/types";

const timestamp = "2026-07-29T00:00:00Z";

function created(eventId: number, taskId = "task-1"): TaskEventDto {
  return {
    event_id: eventId,
    task_id: taskId,
    type: "task.created",
    timestamp,
    payload: { task: "运行测试", has_workspace: false },
  };
}

const snapshot: TaskSnapshotDto = {
  task_id: "task-1",
  status: "running",
  created_at: timestamp,
  started_at: timestamp,
  finished_at: null,
  final_message: null,
  termination_reason: null,
  error: null,
  usage: { iterations: 0, prompt_tokens: 0, completion_tokens: 0, elapsed_ms: 0 },
  artifact_available: false,
  termination_pending: false,
  last_event_id: 1,
};

describe("工作台 Store", () => {
  it("reset 清理任务局部 UI 状态但不制造平台状态", () => {
    useWorkbenchStore.getState().openPanel("files", "README.md");
    useWorkbenchStore.getState().setNavOpen(true);
    useWorkbenchStore.getState().reset("task-1");

    const state = useWorkbenchStore.getState();
    expect(state.projection.taskId).toBe("task-1");
    expect(state.projection.snapshot).toBeNull();
    expect(state.panelOpen).toBe(false);
    expect(state.panelFilePath).toBeNull();
    expect(state.connection).toMatchObject({ phase: "connecting", failures: 0, polling: false });
  });

  it("事件应用结果、schema 错误和 snapshot 分别进入规范投影", () => {
    useWorkbenchStore.getState().reset("task-1");
    expect(useWorkbenchStore.getState().applyTaskEvent(created(1))).toBe("applied");
    expect(useWorkbenchStore.getState().applyTaskEvent(created(1))).toBe("duplicate");
    useWorkbenchStore.getState().noteSchemaError(2, "bad payload");
    useWorkbenchStore.getState().setSnapshot(snapshot);

    const projection = useWorkbenchStore.getState().projection;
    expect(projection.taskText).toBe("运行测试");
    expect(projection.snapshot).toEqual(snapshot);
    expect(projection.reconciliation.duplicates).toBe(1);
    expect(projection.reconciliation.schemaErrors).toEqual([{ eventId: 2, message: "bad payload" }]);
  });

  it("连接 patch 更新时间并保留未修改字段", () => {
    useWorkbenchStore.setState({ connection: { ...initialConnection(), failures: 2 } });
    const before = useWorkbenchStore.getState().connection.since;
    useWorkbenchStore.getState().setConnection({ phase: "degraded", polling: true });
    expect(useWorkbenchStore.getState().connection).toMatchObject({
      phase: "degraded",
      failures: 2,
      polling: true,
    });
    expect(useWorkbenchStore.getState().connection.since).toBeGreaterThanOrEqual(before);
  });
});
