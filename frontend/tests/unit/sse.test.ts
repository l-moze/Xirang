import { describe, expect, it, vi } from "vitest";
import {
  parseSseBuffer,
  streamSseOnce,
  type SseFrame,
} from "../../src/xirang-api/sse";

function streamResponse(chunks: string[]): Response {
  const encoder = new TextEncoder();
  return new Response(
    new ReadableStream<Uint8Array>({
      start(controller) {
        chunks.forEach((chunk) => controller.enqueue(encoder.encode(chunk)));
        controller.close();
      },
    }),
    { status: 200, headers: { "Content-Type": "text/event-stream" } },
  );
}

describe("SSE 帧解析", () => {
  it("兼容 CRLF、多行 data、注释心跳和跨 chunk 残片", () => {
    const frames: SseFrame[] = [];
    const rest = parseSseBuffer(
      ": heartbeat\r\n\r\nid: 7\r\nevent: agent.action\r\ndata: {\"a\":\r\ndata: 1}\r\n\r\nid: 8\nevent: task.started\ndata: {}",
      (frame) => frames.push(frame),
    );

    expect(frames).toEqual([
      { id: null, event: "message", data: "", isComment: true },
      { id: 7, event: "agent.action", data: "{\"a\":\n1}", isComment: false },
    ]);
    expect(rest).toBe("id: 8\nevent: task.started\ndata: {}");
  });
});

describe("SSE 流", () => {
  it("发送最后已应用事件 ID 并消费分块事件", async () => {
    const frames: SseFrame[] = [];
    const fetchMock = vi.fn().mockResolvedValue(streamResponse([
      "id: 9\nevent: task.started\n",
      "data: {\"task_id\":\"task/a\"}\n\n",
    ]));
    vi.stubGlobal("fetch", fetchMock);

    await streamSseOnce({
      taskId: "task/a",
      lastEventId: 8,
      signal: new AbortController().signal,
      onFrame: (frame) => frames.push(frame),
    });

    expect(fetchMock).toHaveBeenCalledWith("/tasks/task%2Fa/events", {
      headers: { Accept: "text/event-stream", "Last-Event-ID": "8" },
      signal: expect.any(AbortSignal),
    });
    expect(frames).toEqual([
      {
        id: 9,
        event: "task.started",
        data: "{\"task_id\":\"task/a\"}",
        isComment: false,
      },
    ]);
  });

  it("保留 SSE HTTP 错误状态与响应体", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("gone", { status: 410 })));

    await expect(streamSseOnce({
      taskId: "task-1",
      lastEventId: null,
      signal: new AbortController().signal,
      onFrame: vi.fn(),
    })).rejects.toMatchObject({ status: 410, body: "gone" });
  });

  it("请求被调用方中止时安静结束", async () => {
    const controller = new AbortController();
    controller.abort();
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new DOMException("Aborted", "AbortError")));

    await expect(streamSseOnce({
      taskId: "task-1",
      lastEventId: null,
      signal: controller.signal,
      onFrame: vi.fn(),
    })).resolves.toBeUndefined();
  });
});
