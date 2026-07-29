// 产物下载状态机（ui-design §4.3）：
// 快照 artifact_available=true 不保证可下载——产物按保留期过期后后端仍返回
// 409 invalid_state，必须作为一等错误态呈现，而不是笼统的“下载失败”。

import { useCallback, useRef, useState } from "react";
import { downloadArtifact } from "../../xirang-api/client";
import { XirangApiError } from "../../xirang-api/errors";

export type ArtifactDownloadState =
  | { phase: "idle" }
  | { phase: "downloading" }
  | { phase: "done"; filename: string }
  | { phase: "error"; kind: "expired" | "evicted" | "transient"; message: string };

export interface ArtifactDownloadController {
  state: ArtifactDownloadState;
  start(): void;
  reset(): void;
}

export function useArtifactDownload(taskId: string): ArtifactDownloadController {
  const [state, setState] = useState<ArtifactDownloadState>({ phase: "idle" });
  const urlRef = useRef<string | null>(null);

  const start = useCallback(() => {
    setState({ phase: "downloading" });
    void (async () => {
      try {
        const artifact = await downloadArtifact(taskId);
        if (urlRef.current) URL.revokeObjectURL(urlRef.current);
        const url = URL.createObjectURL(artifact.blob);
        urlRef.current = url;
        const anchor = document.createElement("a");
        anchor.href = url;
        anchor.download = artifact.filename;
        anchor.rel = "noopener";
        document.body.appendChild(anchor);
        anchor.click();
        anchor.remove();
        // 保留 URL 一段时间供浏览器完成写盘，然后释放，避免泄漏 Blob。
        window.setTimeout(() => {
          if (urlRef.current === url) {
            URL.revokeObjectURL(url);
            urlRef.current = null;
          }
        }, 15_000);
        setState({ phase: "done", filename: artifact.filename });
      } catch (error) {
        if (error instanceof XirangApiError && error.code === "invalid_state") {
          setState({
            phase: "error",
            kind: "expired",
            message:
              "产物已不可下载：任务产物默认保留 24 小时，过期后平台会回收磁盘并拒绝下载。",
          });
          return;
        }
        if (error instanceof XirangApiError && error.code === "task_not_found") {
          setState({
            phase: "error",
            kind: "evicted",
            message: "任务记录已被后端留存淘汰，产物随之不可达（平台不提供持久历史）。",
          });
          return;
        }
        setState({
          phase: "error",
          kind: "transient",
          message: error instanceof Error ? error.message : "下载失败",
        });
      }
    })();
  }, [taskId]);

  const reset = useCallback(() => setState({ phase: "idle" }), []);

  return { state, start, reset };
}
