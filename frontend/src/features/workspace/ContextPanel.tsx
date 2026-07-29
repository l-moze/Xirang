// 工作上下文抽屉：产物 / Files / Terminal 可用；Diff / Browser / Desktop
// 明确禁用并说明缺失的是后端契约还是阶段 gate（§3.1.3/§3.4）。
//
// 它是覆盖层而非分栏：打开与关闭都不改变执行叙事的滚动位置，
// 用户从行动或终态进入证据后可以原样返回（§3.1.3 “返回原阅读位置”）。
// 禁用视图可被聚焦并读出原因，但不会产生任何后端请求。

import { useEffect, useRef } from "react";
import { Lock, X } from "lucide-react";
import type { TaskProjection } from "../../domain/projection";
import type { PanelKind } from "../../app/store";
import { Button } from "../../design-system/components";
import { ArtifactsPanel } from "../artifacts/ArtifactsPanel";
import { FilesPanel } from "./FilesPanel";
import { TerminalPanel } from "./TerminalPanel";

interface TabDef {
  kind: PanelKind;
  label: string;
  enabled: boolean;
  disabledReason?: string;
}

export function tabsFor(projection: TaskProjection): TabDef[] {
  const artifactReady = projection.snapshot?.artifact_available === true;
  return [
    { kind: "artifacts", label: "产物", enabled: true },
    {
      kind: "files",
      label: "Files",
      enabled: artifactReady,
      disabledReason:
        "只读 Files 由成功终态的 workspace.zip 驱动。当前没有可用产物，" +
        "而后端没有运行中工作区读取 API，因此不发起任何请求。",
    },
    { kind: "terminal", label: "Terminal", enabled: true },
    {
      kind: "diff",
      label: "Diff",
      enabled: false,
      disabledReason:
        "后端没有权威 diff 契约：平台可信 snapshot/diff 原语属 M8，" +
        "完整文本 diff 需要独立读取与敏感数据契约。在契约落地前保持禁用，" +
        "不用浏览器本地副本伪造“权威 diff”。",
    },
    {
      kind: "browser",
      label: "Browser",
      enabled: false,
      disabledReason:
        "interactive-browser 只有功能 PoC 证据（Browser-0），CDP Broker、接管与生产 seccomp 属 Browser-1，" +
        "未通过安全 gate，不显示为可用。",
    },
    {
      kind: "desktop",
      label: "Desktop",
      enabled: false,
      disabledReason:
        "interactive-desktop 的 Desktop-0 仍待仓库内复现，接管与故障回收属 Desktop-1；" +
        "未通过安全 gate，不显示为可用。",
    },
  ];
}

export function ContextPanel({
  projection,
  active,
  onSelect,
  onClose,
  initialFilePath,
  onConsumedInitialPath,
}: {
  projection: TaskProjection;
  active: PanelKind;
  onSelect(kind: PanelKind): void;
  onClose(): void;
  initialFilePath: string | null;
  onConsumedInitialPath(): void;
}) {
  const tabs = tabsFor(projection);
  const activeTab = tabs.find((tab) => tab.kind === active) ?? tabs[0];
  const rootRef = useRef<HTMLDivElement>(null);
  const closeRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    closeRef.current?.focus();
  }, []);

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        onClose();
      }
    };
    const node = rootRef.current;
    node?.addEventListener("keydown", onKeyDown);
    return () => node?.removeEventListener("keydown", onKeyDown);
  }, [onClose]);

  return (
    <aside
      className="xr-panel"
      ref={rootRef}
      aria-label="工作上下文"
      data-testid="context-panel"
    >
      <div className="xr-panel__header">
        <div className="xr-panel__tabs" role="tablist" aria-label="工作上下文视图">
          {tabs.map((tab) => (
            <button
              key={tab.kind}
              type="button"
              role="tab"
              id={`xr-tab-${tab.kind}`}
              aria-selected={tab.kind === activeTab.kind}
              aria-controls="xr-panel-body"
              className="xr-panel__tab"
              onClick={() => onSelect(tab.kind)}
            >
              {!tab.enabled && <Lock size={11} aria-hidden />}
              {tab.label}
            </button>
          ))}
        </div>
        <Button
          ref={closeRef}
          variant="ghost"
          size="sm"
          iconOnly
          aria-label="关闭工作上下文，返回执行叙事"
          onClick={onClose}
        >
          <X size={16} aria-hidden />
        </Button>
      </div>
      <div
        className="xr-panel__body"
        id="xr-panel-body"
        role="tabpanel"
        aria-labelledby={`xr-tab-${activeTab.kind}`}
        tabIndex={-1}
      >
        {!activeTab.enabled ? (
          <div className="xr-panel__empty">
            <Lock size={24} aria-hidden />
            <p className="xr-panel__empty-title">{activeTab.label} 未启用</p>
            <p className="xr-panel__hint">{activeTab.disabledReason}</p>
          </div>
        ) : activeTab.kind === "files" ? (
          <FilesPanel
            taskId={projection.taskId}
            initialPath={initialFilePath}
            onConsumedInitialPath={onConsumedInitialPath}
          />
        ) : activeTab.kind === "terminal" ? (
          <TerminalPanel projection={projection} />
        ) : (
          <ArtifactsPanel projection={projection} onOpenFiles={() => onSelect("files")} />
        )}
      </div>
    </aside>
  );
}
