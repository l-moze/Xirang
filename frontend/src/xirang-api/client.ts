// Xirang REST 客户端（ui-design §4.3 Adapter）。
// 只暴露领域对象，不向组件泄漏 fetch/Response 细节。

import { parseErrorResponse, XirangTransportError } from "./errors";
import type {
  CreateTaskInput,
  CreateTaskResponseDto,
  TaskSnapshotDto,
} from "./types";

async function requestJson<T>(input: RequestInfo, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(input, init);
  } catch (cause) {
    throw new XirangTransportError("无法连接 Xirang 控制面（网络错误或已停机）", { cause });
  }
  if (!response.ok) {
    await parseErrorResponse(response);
  }
  try {
    return (await response.json()) as T;
  } catch (cause) {
    throw new XirangTransportError("响应不是合法 JSON", { cause });
  }
}

export async function createTask(input: CreateTaskInput): Promise<CreateTaskResponseDto> {
  const form = new FormData();
  form.set("task", input.task);
  if (input.source.kind === "zip") {
    form.set("workspace", input.source.file, input.source.file.name);
  } else if (input.source.kind === "git") {
    // P-TASK-1 字段名与后端契约一致，不发明别名。
    form.set(
      "workspace_source",
      JSON.stringify({
        type: "git",
        url: input.source.url,
        ref: input.source.ref,
        depth: input.source.depth,
      }),
    );
  }
  return requestJson<CreateTaskResponseDto>("/tasks", {
    method: "POST",
    body: form,
    headers: { "Idempotency-Key": input.idempotencyKey },
  });
}

export async function getTaskSnapshot(taskId: string): Promise<TaskSnapshotDto> {
  return requestJson<TaskSnapshotDto>(`/tasks/${encodeURIComponent(taskId)}`);
}

/** 取消任务。终态任务返回 200 + 权威快照（幂等），调用方以快照为准。 */
export async function cancelTask(taskId: string): Promise<TaskSnapshotDto> {
  return requestJson<TaskSnapshotDto>(`/tasks/${encodeURIComponent(taskId)}/cancel`, {
    method: "POST",
  });
}

export interface ArtifactDownload {
  blob: Blob;
  filename: string;
}

/**
 * 下载 workspace.zip。快照 artifact_available=true 不保证可下载：
 * 过期后后端返回 409 invalid_state，由错误层如实抛出。
 */
export async function downloadArtifact(taskId: string): Promise<ArtifactDownload> {
  let response: Response;
  try {
    response = await fetch(`/tasks/${encodeURIComponent(taskId)}/artifacts/workspace.zip`);
  } catch (cause) {
    throw new XirangTransportError("无法连接 Xirang 控制面（网络错误或已停机）", { cause });
  }
  if (!response.ok) {
    await parseErrorResponse(response);
  }
  const disposition = response.headers.get("Content-Disposition") ?? "";
  const match = /filename="?([^";]+)"?/.exec(disposition);
  return { blob: await response.blob(), filename: match?.[1] ?? "workspace.zip" };
}

export async function checkHealth(): Promise<boolean> {
  try {
    const response = await fetch("/health");
    return response.ok;
  } catch {
    return false;
  }
}
