// 连接与对账横幅：实时性受影响时主动提示，但不把连接问题伪装成任务失败。
// 只在会改变用户判断的状态出现：重连、降级轮询、正在全量对账。

import { PlugZap, RefreshCw, WifiOff } from "lucide-react";
import type { ConnectionState } from "../../app/store";
import { Button } from "../../design-system/components";

export function ConnectionBanner({
  connection,
  resyncing,
  onRetry,
}: {
  connection: ConnectionState;
  resyncing: boolean;
  onRetry(): void;
}) {
  if (resyncing) {
    return (
      <div className="xr-banner xr-banner--info" role="status">
        <RefreshCw size={15} aria-hidden />
        <div className="xr-banner__body">
          检测到事件缺口或同 ID 内容冲突，正在重新拉取快照并从可回放位点恢复。
          期间不会猜测缺失事件，已显示的内容不会被改写。
        </div>
      </div>
    );
  }
  if (connection.phase === "degraded") {
    return (
      <div className="xr-banner xr-banner--warn" role="status">
        <WifiOff size={15} aria-hidden />
        <div className="xr-banner__body">
          <strong>实时连接已断开</strong>，已降级为定时拉取任务快照：状态与预算仍会更新，
          但执行轨迹可能滞后。任务本身不受影响，仍在云端继续运行。
        </div>
        <Button size="sm" variant="ghost" onClick={onRetry}>
          立即重连
        </Button>
      </div>
    );
  }
  if (connection.phase === "reconnecting" && connection.failures > 0) {
    return (
      <div className="xr-banner xr-banner--info" role="status">
        <PlugZap size={15} aria-hidden />
        <div className="xr-banner__body">
          实时连接中断，正在按指数退避重连（第 {connection.failures} 次）。
          重连会从最后一条已验证应用的事件继续，不会重复渲染或漏掉事件。
        </div>
      </div>
    );
  }
  return null;
}
