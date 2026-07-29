// 产物视图：唯一权威产物是成功终态的 workspace.zip（D7）。
// 保留期、过期、淘汰与瞬时失败是彼此独立的状态，不折叠成同一条“失败”。

import { FileArchive, FolderOpen, Hourglass, RefreshCw } from "lucide-react";
import type { TaskProjection } from "../../domain/projection";
import { Button, Chip, Spinner } from "../../design-system/components";
import { useArtifactDownload } from "./useArtifactDownload";

export function ArtifactsPanel({
  projection,
  onOpenFiles,
}: {
  projection: TaskProjection;
  onOpenFiles(): void;
}) {
  const snapshot = projection.snapshot;
  const download = useArtifactDownload(projection.taskId);

  if (!snapshot) {
    return (
      <div className="xr-panel__loading">
        <Spinner label="正在读取任务快照" />
      </div>
    );
  }

  if (!snapshot.artifact_available) {
    const running = snapshot.status === "pending" || snapshot.status === "running";
    return (
      <div className="xr-panel__empty">
        <FileArchive size={26} aria-hidden />
        <p className="xr-panel__empty-title">
          {running ? "任务仍在运行，尚无产物" : "没有可下载的工作区产物"}
        </p>
        <p className="xr-panel__hint">
          {running
            ? "workspace.zip 只在任务成功收口后从最终工作区导出；运行中不提供工作区读取。"
            : snapshot.status === "succeeded"
              ? "任务已成功，但产物不可用——可能导出失败或已过 24 小时保留期。"
              : "非成功终态不导出产物；轨迹与终态原因仍完整保留，可据此判断下一步。"}
        </p>
      </div>
    );
  }

  return (
    <div className="xr-panel__section">
      <div className="xr-artifact">
        <div className="xr-artifact__head">
          <FileArchive size={18} aria-hidden style={{ color: "var(--xr-accent)" }} />
          <strong>workspace.zip</strong>
          <Chip tone="ok">可下载</Chip>
        </div>
        <p className="xr-panel__hint">
          任务最终工作区快照，是本版本唯一权威产物。默认保留 24 小时，过期后后端返回 409。
        </p>
        <div className="xr-artifact__actions">
          <Button
            variant="primary"
            onClick={download.start}
            disabled={download.state.phase === "downloading"}
          >
            {download.state.phase === "downloading" ? (
              <>
                <Hourglass size={15} aria-hidden /> 下载中…
              </>
            ) : (
              <>
                <FileArchive size={15} aria-hidden /> 下载 workspace.zip
              </>
            )}
          </Button>
          <Button onClick={onOpenFiles}>
            <FolderOpen size={15} aria-hidden /> 在只读 Files 中浏览
          </Button>
        </div>
        {download.state.phase === "done" && (
          <p className="xr-note xr-note--ok" role="status">
            已开始下载 {download.state.filename}。
          </p>
        )}
        {download.state.phase === "error" && (
          <div className="xr-note xr-note--bad" role="alert">
            <p>{download.state.message}</p>
            {download.state.kind === "transient" ? (
              <Button size="sm" variant="ghost" onClick={download.start}>
                <RefreshCw size={13} aria-hidden /> 重试下载
              </Button>
            ) : (
              <p className="xr-panel__hint">
                该状态不可通过重试恢复；如仍需要该结果，请以相同指令重新创建任务。
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
