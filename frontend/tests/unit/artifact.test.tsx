import { act, renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useArtifactDownload } from "../../src/features/artifacts/useArtifactDownload";
import { XirangApiError } from "../../src/xirang-api/errors";
import { downloadArtifact } from "../../src/xirang-api/client";

vi.mock("../../src/xirang-api/client", () => ({
  downloadArtifact: vi.fn(),
}));

const downloadMock = vi.mocked(downloadArtifact);

beforeEach(() => {
  vi.stubGlobal("URL", {
    createObjectURL: vi.fn().mockReturnValue("blob:xirang"),
    revokeObjectURL: vi.fn(),
  });
  vi.spyOn(HTMLAnchorElement.prototype, "click").mockImplementation(() => undefined);
});

describe("Artifact 下载状态机", () => {
  it("创建临时链接并保留下载文件名", async () => {
    downloadMock.mockResolvedValue({ blob: new Blob(["zip"]), filename: "workspace-1.zip" });
    const { result } = renderHook(() => useArtifactDownload("task-1"));

    act(() => result.current.start());
    expect(result.current.state).toEqual({ phase: "downloading" });
    await waitFor(() => expect(result.current.state).toEqual({
      phase: "done",
      filename: "workspace-1.zip",
    }));
    expect(URL.createObjectURL).toHaveBeenCalledOnce();
    expect(HTMLAnchorElement.prototype.click).toHaveBeenCalledOnce();
  });

  it.each([
    ["invalid_state", "expired", "24 小时"],
    ["task_not_found", "evicted", "留存淘汰"],
  ] as const)("将 %s 映射为 %s", async (code, kind, text) => {
    downloadMock.mockRejectedValue(new XirangApiError(code, "backend detail", 409));
    const { result } = renderHook(() => useArtifactDownload("task-1"));

    act(() => result.current.start());
    await waitFor(() => expect(result.current.state).toMatchObject({
      phase: "error",
      kind,
      message: expect.stringContaining(text),
    }));
  });

  it("网络错误保持可重试的 transient 语义", async () => {
    downloadMock.mockRejectedValue(new Error("network down"));
    const { result } = renderHook(() => useArtifactDownload("task-1"));

    act(() => result.current.start());
    await waitFor(() => expect(result.current.state).toEqual({
      phase: "error",
      kind: "transient",
      message: "network down",
    }));
    act(() => result.current.reset());
    expect(result.current.state).toEqual({ phase: "idle" });
  });
});
