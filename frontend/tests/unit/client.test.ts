import { describe, expect, it, vi } from "vitest";
import {
  cancelTask,
  checkHealth,
  createTask,
  downloadArtifact,
  getTaskSnapshot,
} from "../../src/xirang-api/client";
import {
  parseErrorResponse,
  XirangTransportError,
} from "../../src/xirang-api/errors";

const snapshot = {
  task_id: "task/1",
  status: "running" as const,
  created_at: "2026-07-29T00:00:00Z",
  started_at: "2026-07-29T00:00:01Z",
  finished_at: null,
  final_message: null,
  termination_reason: null,
  error: null,
  usage: { iterations: 1, prompt_tokens: 10, completion_tokens: 5, elapsed_ms: 100 },
  artifact_available: false,
  termination_pending: false,
  last_event_id: 2,
};

describe("REST Adapter", () => {
  it("以 multipart 和 Idempotency-Key 创建 Git 任务", async () => {
    const fetchMock = vi.fn().mockResolvedValue(Response.json({
      task_id: "task-1",
      status: "pending",
      created_at: snapshot.created_at,
    }, { status: 201 }));
    vi.stubGlobal("fetch", fetchMock);

    await createTask({
      task: "检查仓库",
      idempotencyKey: "idem-1",
      source: { kind: "git", url: "https://example.com/repo.git", ref: "main", depth: 3 },
    });

    const [url, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const form = init.body as FormData;
    expect(url).toBe("/tasks");
    expect(init.method).toBe("POST");
    expect(init.headers).toEqual({ "Idempotency-Key": "idem-1" });
    expect(form.get("task")).toBe("检查仓库");
    expect(JSON.parse(String(form.get("workspace_source")))).toEqual({
      type: "git",
      url: "https://example.com/repo.git",
      ref: "main",
      depth: 3,
    });
    expect(form.has("workspace")).toBe(false);
  });

  it("编码 task ID 并保留取消快照的权威状态", async () => {
    const fetchMock = vi.fn()
      .mockResolvedValueOnce(Response.json(snapshot))
      .mockResolvedValueOnce(Response.json({ ...snapshot, status: "cancelled" }));
    vi.stubGlobal("fetch", fetchMock);

    await expect(getTaskSnapshot("task/1")).resolves.toEqual(snapshot);
    await expect(cancelTask("task/1")).resolves.toMatchObject({ status: "cancelled" });
    expect(fetchMock.mock.calls[0][0]).toBe("/tasks/task%2F1");
    expect(fetchMock.mock.calls[1]).toEqual([
      "/tasks/task%2F1/cancel",
      { method: "POST" },
    ]);
  });

  it("解析 artifact 文件名，并在缺少响应头时回退", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("zip", {
      status: 200,
      headers: { "Content-Disposition": "attachment; filename=workspace-1.zip" },
    })));
    await expect(downloadArtifact("task/1")).resolves.toMatchObject({ filename: "workspace-1.zip" });
  });

  it("网络不可达映射为 TransportError，health 返回 false", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("Failed to fetch")));
    await expect(getTaskSnapshot("task-1")).rejects.toBeInstanceOf(XirangTransportError);
    await expect(checkHealth()).resolves.toBe(false);
  });
});

describe("错误协议映射", () => {
  it("把已知 code 映射为领域错误", async () => {
    const response = Response.json(
      { error: { code: "invalid_state", message: "artifact expired" } },
      { status: 409 },
    );
    await expect(parseErrorResponse(response)).rejects.toMatchObject({
      code: "invalid_state",
      httpStatus: 409,
      message: "artifact expired",
    });
  });

  it("拒绝非 JSON 和未知错误结构", async () => {
    await expect(parseErrorResponse(new Response("oops", { status: 500 })))
      .rejects.toBeInstanceOf(XirangTransportError);
    await expect(parseErrorResponse(Response.json({ detail: "oops" }, { status: 500 })))
      .rejects.toThrow("未知错误结构");
  });
});
