import { describe, expect, it, vi } from "vitest";
import {
  buildFileTree,
  extensionOf,
  isHtmlLike,
  looksBinary,
  ZipArchiveClient,
} from "../../src/features/workspace/zipClient";

class FakeWorker {
  onmessage: ((event: MessageEvent) => void) | null = null;
  onerror: ((event: ErrorEvent) => void) | null = null;
  postMessage = vi.fn();
  terminate = vi.fn();

  respond(data: unknown): void {
    this.onmessage?.({ data } as MessageEvent);
  }

  crash(message: string): void {
    this.onerror?.({ message } as ErrorEvent);
  }
}

describe("ZIP Worker RPC", () => {
  it("open 传输 ArrayBuffer 并返回索引", async () => {
    const worker = new FakeWorker();
    const client = new ZipArchiveClient({ workerFactory: () => worker as unknown as Worker });
    const input = new TextEncoder().encode("zip").buffer;
    const promise = client.open({ arrayBuffer: async () => input } as Blob);
    await vi.waitFor(() => expect(worker.postMessage).toHaveBeenCalledOnce());
    const [request, transfer] = worker.postMessage.mock.calls[0] as [
      { id: number; type: string; buffer: ArrayBuffer },
      Transferable[],
    ];
    expect(request.type).toBe("open");
    expect(transfer).toEqual([request.buffer]);
    worker.respond({
      id: request.id,
      type: "opened",
      entries: [{ path: "src/main.ts", size: 3, compressedSize: 3 }],
    });
    await expect(promise).resolves.toEqual([
      { path: "src/main.ts", size: 3, compressedSize: 3 },
    ]);
  });

  it("Worker 不响应时拒绝请求，而不是永久悬挂", async () => {
    vi.useFakeTimers();
    const worker = new FakeWorker();
    const client = new ZipArchiveClient({
      requestTimeoutMs: 50,
      workerFactory: () => worker as unknown as Worker,
    });
    const promise = client.readFile("README.md");
    const assertion = expect(promise).rejects.toThrow("ZIP Worker 请求超时（50 ms）");
    await vi.advanceTimersByTimeAsync(50);
    await assertion;
  });

  it("Worker 崩溃会拒绝全部 pending，后续调用快速失败", async () => {
    const worker = new FakeWorker();
    const client = new ZipArchiveClient({ workerFactory: () => worker as unknown as Worker });
    const first = client.readFile("a.txt");
    const second = client.readFile("b.txt");
    const firstAssertion = expect(first).rejects.toThrow("ZIP Worker 崩溃: boom");
    const secondAssertion = expect(second).rejects.toThrow("ZIP Worker 崩溃: boom");
    worker.crash("boom");
    await Promise.all([firstAssertion, secondAssertion]);
    await expect(client.readFile("c.txt")).rejects.toThrow("ZIP Worker 已崩溃");
    expect(worker.terminate).toHaveBeenCalledOnce();
  });

  it("close 等待 Worker 确认，随后拒绝新请求且可幂等调用", async () => {
    const worker = new FakeWorker();
    const client = new ZipArchiveClient({ workerFactory: () => worker as unknown as Worker });
    const close = client.close();
    await vi.waitFor(() => expect(worker.postMessage).toHaveBeenCalledOnce());
    const request = worker.postMessage.mock.calls[0][0] as { id: number };
    worker.respond({ id: request.id, type: "closed" });
    await close;
    await expect(client.readFile("a.txt")).rejects.toThrow("ZIP 客户端已关闭");
    await expect(client.close()).resolves.toBeUndefined();
    expect(worker.terminate).toHaveBeenCalledOnce();
  });
});

describe("ZIP 文件安全投影", () => {
  it("构建目录优先、名称稳定排序的文件树", () => {
    expect(buildFileTree([
      { path: "z.txt", size: 1, compressedSize: 1 },
      { path: "src/z.ts", size: 2, compressedSize: 2 },
      { path: "src/a.ts", size: 3, compressedSize: 3 },
    ])).toMatchObject([
      {
        name: "src",
        isDir: true,
        children: [{ name: "a.ts" }, { name: "z.ts" }],
      },
      { name: "z.txt", isDir: false },
    ]);
  });

  it("HTML/SVG 仅按文本识别，未知扩展通过 NUL 嗅探二进制", () => {
    expect(extensionOf("README")).toBe("");
    expect(extensionOf("src/App.TSX")).toBe("tsx");
    expect(isHtmlLike("report.svg")).toBe(true);
    expect(looksBinary("data.bin", new Uint8Array([1, 0, 2]))).toBe(true);
    expect(looksBinary("README.md", new Uint8Array([1, 0, 2]))).toBe(false);
  });
});
