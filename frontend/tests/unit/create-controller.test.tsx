import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { emptyForm, useCreateTask } from "../../src/features/task-create/useCreateTask";
import { createTask } from "../../src/xirang-api/client";
import { XirangApiError, XirangTransportError } from "../../src/xirang-api/errors";

vi.mock("../../src/xirang-api/client", () => ({ createTask: vi.fn() }));
const createMock = vi.mocked(createTask);

beforeEach(() => createMock.mockReset());

describe("任务创建控制器", () => {
  it("同一输入失败重试复用 Idempotency-Key，输入变化生成新 key", async () => {
    createMock.mockRejectedValue(new XirangTransportError("offline"));
    const { result } = renderHook(() => useCreateTask());
    const firstForm = emptyForm("运行 pytest");

    await act(async () => { await result.current.submit(firstForm); });
    const firstKey = createMock.mock.calls[0][0].idempotencyKey;
    expect(result.current.state).toMatchObject({ phase: "error", error: { kind: "transient" } });

    await act(async () => { await result.current.submit(firstForm); });
    expect(createMock.mock.calls[1][0].idempotencyKey).toBe(firstKey);

    await act(async () => { await result.current.submit(emptyForm("运行 pytest -q")); });
    expect(createMock.mock.calls[2][0].idempotencyKey).not.toBe(firstKey);
  });

  it("成功后作废 key，下一个提交不会误复用", async () => {
    createMock.mockResolvedValue({ task_id: "task-1", status: "pending", created_at: "now" });
    const { result } = renderHook(() => useCreateTask());
    const form = emptyForm("创建文件");

    await act(async () => { await result.current.submit(form); });
    const firstKey = createMock.mock.calls[0][0].idempotencyKey;
    await act(async () => { await result.current.submit(form); });
    expect(createMock.mock.calls[1][0].idempotencyKey).not.toBe(firstKey);
    expect(result.current.state).toEqual({ phase: "idle" });
  });

  it("Git 503 保持能力边界，不静默降级为空工作区", async () => {
    createMock.mockRejectedValue(new XirangApiError(
      "workspace_source_unavailable",
      "git unavailable",
      503,
    ));
    const { result } = renderHook(() => useCreateTask());
    const form = {
      ...emptyForm("检查仓库"),
      kind: "git" as const,
      gitUrl: "https://example.com/repo.git",
    };

    await act(async () => { await result.current.submit(form); });
    await waitFor(() => expect(result.current.state).toMatchObject({
      phase: "error",
      error: { kind: "capability", message: expect.stringContaining("受控出口") },
    }));
    expect(createMock.mock.calls[0][0].source).toMatchObject({ kind: "git" });
  });

  it("本地校验失败不发请求", async () => {
    const { result } = renderHook(() => useCreateTask());
    await act(async () => { await result.current.submit(emptyForm()); });
    expect(createMock).not.toHaveBeenCalled();
    expect(result.current.state).toMatchObject({
      phase: "error",
      error: { kind: "field", message: "请填写任务指令。" },
    });
  });
});
