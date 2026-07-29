import { beforeEach, describe, expect, it, vi } from "vitest";
import { useWorkbenchStore } from "../../src/app/store";
import { startLiveSession } from "../../src/features/task-status/liveSession";
import { SseHttpError, type StreamSseOptions } from "../../src/xirang-api/sse";
import type { TaskEventDto, TaskSnapshotDto } from "../../src/xirang-api/types";

const mocks = vi.hoisted(() => ({
  stream: vi.fn(),
  snapshot: vi.fn(),
}));

vi.mock("../../src/xirang-api/sse", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../src/xirang-api/sse")>();
  return { ...actual, streamSseOnce: mocks.stream };
});

vi.mock("../../src/xirang-api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../../src/xirang-api/client")>();
  return { ...actual, getTaskSnapshot: mocks.snapshot };
});

const timestamp = "2026-07-29T00:00:00Z";
const usage = { iterations: 1, prompt_tokens: 10, completion_tokens: 5, elapsed_ms: 100 };

function event(eventId: number, type: TaskEventDto["type"], payload: unknown): TaskEventDto {
  return { event_id: eventId, task_id: "task-1", type, timestamp, payload };
}

function terminalSnapshot(): TaskSnapshotDto {
  return {
    task_id: "task-1",
    status: "succeeded",
    created_at: timestamp,
    started_at: timestamp,
    finished_at: timestamp,
    final_message: "完成",
    termination_reason: "agent_finish",
    error: null,
    usage,
    artifact_available: true,
    termination_pending: false,
    last_event_id: 2,
  };
}

function terminalFrame(): Parameters<StreamSseOptions["onFrame"]>[0] {
  return {
    id: 2,
    event: "task.terminal",
    isComment: false,
    data: JSON.stringify({
      task_id: "task-1",
      timestamp,
      payload: {
        status: "succeeded",
        termination_reason: "agent_finish",
        final_message: "完成",
        usage,
        artifact_available: true,
      },
    }),
  };
}

async function flush(): Promise<void> {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
}

beforeEach(() => {
  mocks.stream.mockReset();
  mocks.snapshot.mockReset();
  useWorkbenchStore.getState().reset("task-1");
  vi.spyOn(Math, "random").mockReturnValue(0.5);
});

describe("实时会话 supervisor", () => {
  it("重连从最后已验证应用的事件 ID 继续", async () => {
    useWorkbenchStore.getState().applyTaskEvent(event(1, "task.created", {
      task: "运行测试",
      has_workspace: false,
    }));
    mocks.stream.mockImplementation(() => new Promise<void>(() => undefined));

    const session = startLiveSession("task-1");
    await vi.waitFor(() => expect(mocks.stream).toHaveBeenCalledOnce());
    expect(mocks.stream.mock.calls[0][0]).toMatchObject({
      taskId: "task-1",
      lastEventId: 1,
    });
    session.stop();
  });

  it("连续五次流失败后降级为 snapshot 轮询", async () => {
    vi.useFakeTimers();
    mocks.stream.mockRejectedValue(new Error("network down"));
    mocks.snapshot.mockResolvedValue({ ...terminalSnapshot(), status: "running", finished_at: null,
      termination_reason: null, final_message: null, artifact_available: false, last_event_id: 0 });

    const session = startLiveSession("task-1");
    await flush();
    for (const delay of [800, 1600, 3200, 6400]) {
      await vi.advanceTimersByTimeAsync(delay);
      await flush();
    }

    expect(mocks.stream).toHaveBeenCalledTimes(5);
    expect(useWorkbenchStore.getState().connection).toMatchObject({
      phase: "degraded",
      failures: 5,
      polling: true,
    });
    session.stop();
  });

  it("online 事件会从降级轮询恢复 SSE", async () => {
    vi.useFakeTimers();
    mocks.stream.mockRejectedValue(new Error("network down"));
    mocks.snapshot.mockResolvedValue({ ...terminalSnapshot(), status: "running", finished_at: null,
      termination_reason: null, final_message: null, artifact_available: false, last_event_id: 0 });
    const session = startLiveSession("task-1");
    await flush();
    for (const delay of [800, 1600, 3200, 6400]) {
      await vi.advanceTimersByTimeAsync(delay);
      await flush();
    }
    expect(useWorkbenchStore.getState().connection.polling).toBe(true);

    mocks.stream.mockImplementation(() => new Promise<void>(() => undefined));
    window.dispatchEvent(new Event("online"));
    await flush();
    expect(mocks.stream).toHaveBeenCalledTimes(6);
    expect(useWorkbenchStore.getState().connection).toMatchObject({
      phase: "connecting",
      failures: 0,
      polling: false,
    });
    session.stop();
  });

  it("terminal 事件后通过二次 snapshot 对账并关闭", async () => {
    useWorkbenchStore.getState().applyTaskEvent(event(1, "task.created", {
      task: "运行测试",
      has_workspace: false,
    }));
    mocks.snapshot.mockResolvedValue(terminalSnapshot());
    mocks.stream.mockImplementation(async (options: StreamSseOptions) => {
      options.onFrame(terminalFrame());
      await new Promise<void>((resolve) => options.signal.addEventListener("abort", () => resolve()));
    });

    const session = startLiveSession("task-1");
    await vi.waitFor(() => expect(useWorkbenchStore.getState().connection.phase).toBe("closed"));
    expect(mocks.snapshot).toHaveBeenCalledWith("task-1");
    expect(useWorkbenchStore.getState().projection.terminalEvent).toMatchObject({
      status: "succeeded",
      termination_reason: "agent_finish",
    });
    session.stop();
  });

  it("SSE 404 视为任务不存在或已淘汰，直接关闭而非无限重连", async () => {
    mocks.stream.mockRejectedValue(new SseHttpError(404, "not found"));
    const session = startLiveSession("task-1");

    await vi.waitFor(() => expect(useWorkbenchStore.getState().connection.phase).toBe("closed"));
    expect(mocks.stream).toHaveBeenCalledOnce();
    expect(useWorkbenchStore.getState().connection.failures).toBe(0);
    session.stop();
  });
});
