// 底部运行坞：任务运行期间的一级状态与唯一主操作（取消）。
// 只呈现真实存在的控制：本阶段没有 steering / 追问 / 审批通道，因此不提供输入框。

import { Ban, Loader2 } from "lucide-react";
import type { ConnectionState } from "../../app/store";
import { Button, Chip } from "../../design-system/components";
import { STATUS_TEXT, STATUS_TONE } from "../../domain/taskDisplay";
import type { TaskSummary } from "./summary";

const CONNECTION_TEXT: Record<ConnectionState["phase"], string> = {
  connecting: "正在建立实时连接",
  live: "实时连接正常",
  reconnecting: "正在重连",
  degraded: "实时连接已断开（快照轮询中）",
  closed: "实时连接已关闭",
};

const CONNECTION_TONE: Record<ConnectionState["phase"], "ok" | "warn" | "neutral" | "active"> = {
  connecting: "active",
  live: "ok",
  reconnecting: "warn",
  degraded: "warn",
  closed: "neutral",
};

export function RunDock({
  summary,
  connection,
  cancelling,
  onCancel,
}: {
  summary: TaskSummary;
  connection: ConnectionState;
  cancelling: boolean;
  onCancel(): void;
}) {
  return (
    <div className="xr-dock" role="status" aria-live="off">
      <div className="xr-dock__status">
        {summary.status && (
          <Chip
            tone={STATUS_TONE[summary.status]}
            pulse={summary.status === "running" || summary.status === "pending"}
          >
            {STATUS_TEXT[summary.status]}
          </Chip>
        )}
        <span className="xr-dock__activity" title={summary.latestActivity ?? undefined}>
          {summary.latestActivity ?? "等待调度器分配沙箱…"}
        </span>
      </div>
      <span className="xr-dock__spacer" />
      <span className="xr-dock__meta">第 {summary.iterations} 轮</span>
      <Chip tone={CONNECTION_TONE[connection.phase]} title={CONNECTION_TEXT[connection.phase]}>
        {CONNECTION_TEXT[connection.phase]}
      </Chip>
      {summary.cancellable && (
        <Button variant="danger" size="sm" onClick={onCancel} disabled={cancelling}>
          {cancelling ? (
            <>
              <Loader2 size={14} aria-hidden className="xr-spin" /> 取消中
            </>
          ) : (
            <>
              <Ban size={14} aria-hidden /> 取消任务
            </>
          )}
        </Button>
      )}
    </div>
  );
}
