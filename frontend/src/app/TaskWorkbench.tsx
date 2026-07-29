// 任务工作台（纯表现层）：只消费已规范化的投影与连接状态，不发起 API 调用，
// 也不拥有任务状态机。真实会话由 TaskPage 注入，标杆状态包用同一组件渲染 mock 投影。

import { useCallback, useRef, useState } from "react";
import { PanelRight } from "lucide-react";
import type { ConnectionState, PanelKind } from "./store";
import type { TaskProjection } from "../domain/projection";
import { Button, Chip } from "../design-system/components";
import { STATUS_TEXT, STATUS_TONE } from "../domain/taskDisplay";
import { ConnectionBanner } from "../features/task-status/ConnectionBanner";
import { RunDock } from "../features/task-status/RunDock";
import { TaskHeader } from "../features/task-status/TaskHeader";
import { summarize } from "../features/task-status/summary";
import { KeyframeNav } from "../features/task-timeline/KeyframeNav";
import { deriveKeyframes, Timeline } from "../features/task-timeline/Timeline";
import { TerminalCard } from "../features/task-timeline/TerminalCard";
import { ContextPanel } from "../features/workspace/ContextPanel";
import { useArtifactDownload } from "../features/artifacts/useArtifactDownload";

export interface TaskWorkbenchProps {
  projection: TaskProjection;
  connection: ConnectionState;
  expandedOverrides: Record<string, boolean>;
  onToggleGroup(key: string, defaultExpanded: boolean): void;
  panelOpen: boolean;
  activePanel: PanelKind;
  panelFilePath: string | null;
  onOpenPanel(panel: PanelKind, filePath?: string): void;
  onSelectPanel(panel: PanelKind): void;
  onClosePanel(): void;
  onConsumedInitialPath(): void;
  cancelling: boolean;
  onCancel(): void;
  onRetryConnection(): void;
  onRecreate(): void;
  onHome(): void;
}

export function TaskWorkbench(props: TaskWorkbenchProps) {
  const { projection, connection } = props;
  const summary = summarize(projection);
  const keyframes = deriveKeyframes(projection);
  const download = useArtifactDownload(projection.taskId);
  const [announcement, setAnnouncement] = useState("");
  const panelTriggerRef = useRef<HTMLButtonElement>(null);

  const jump = useCallback((anchorId: string) => {
    const node = document.getElementById(anchorId);
    node?.scrollIntoView({ block: "center" });
    if (node instanceof HTMLElement) {
      node.setAttribute("tabindex", "-1");
      node.focus({ preventScroll: true });
    }
  }, []);

  // 关闭上下文抽屉后把焦点还给触发它的按钮，回到原阅读位置。
  const closePanel = useCallback(() => {
    props.onClosePanel();
    panelTriggerRef.current?.focus();
  }, [props]);

  return (
    <>
      <div className="xr-taskbar">
        <span className="xr-taskbar__title" title={projection.taskText ?? undefined}>
          {projection.taskText ?? "正在读取任务…"}
        </span>
        {summary.status && (
          <Chip
            tone={STATUS_TONE[summary.status]}
            pulse={summary.status === "running" || summary.status === "pending"}
          >
            {STATUS_TEXT[summary.status]}
          </Chip>
        )}
        <Button
          ref={panelTriggerRef}
          size="sm"
          aria-expanded={props.panelOpen}
          onClick={() => (props.panelOpen ? closePanel() : props.onOpenPanel("artifacts"))}
        >
          <PanelRight size={15} aria-hidden /> 工作上下文
        </Button>
      </div>

      <ConnectionBanner
        connection={connection}
        resyncing={projection.reconciliation.resyncing}
        onRetry={props.onRetryConnection}
      />

      <KeyframeNav keyframes={keyframes} groupCount={summary.groupCount} onJump={jump} />

      <div className="xr-main__scroll">
        <div className="xr-main__inner">
          <TaskHeader projection={projection} summary={summary} />
          <Timeline
            projection={projection}
            expandedOverrides={props.expandedOverrides}
            onToggleGroup={props.onToggleGroup}
            onAnnounce={setAnnouncement}
            onOpenTerminal={() => props.onOpenPanel("terminal")}
            terminalCard={
              projection.terminalEvent ? (
                <TerminalCard
                  terminal={projection.terminalEvent}
                  snapshot={projection.snapshot}
                  agentFinished={summary.agentFinished}
                  onDownload={download.start}
                  onOpenFiles={() => props.onOpenPanel("files")}
                  onRecreate={props.onRecreate}
                  onHome={props.onHome}
                />
              ) : null
            }
          />
          {download.state.phase === "error" && (
            <div className="xr-note xr-note--bad" role="alert">
              {download.state.message}
            </div>
          )}
          {!summary.isTerminal && projection.orderedEventIds.length > 0 && (
            <p className="xr-timeline__tail">
              Agent 正在继续执行，新的行动会追加到这里。
            </p>
          )}
          <div id="xr-timeline-end" aria-hidden />
        </div>
      </div>

      {!summary.isTerminal && (
        <RunDock
          summary={summary}
          connection={connection}
          cancelling={props.cancelling || projection.cancelling}
          onCancel={props.onCancel}
        />
      )}

      {props.panelOpen && (
        <ContextPanel
          projection={projection}
          active={props.activePanel}
          onSelect={props.onSelectPanel}
          onClose={closePanel}
          initialFilePath={props.panelFilePath}
          onConsumedInitialPath={props.onConsumedInitialPath}
        />
      )}

      <p className="xr-visually-hidden" role="status" aria-live="polite">
        {announcement}
      </p>
    </>
  );
}
