// 工作台 UI store（Zustand）：当前任务的规范化实时投影 + 局部 UI 状态。
// store 不是第二个 TaskStore：平台终态只来自 snapshot/事件，本地绝不推断。

import { create } from "zustand";
import {
  applyEvent,
  applySnapshot,
  emptyProjection,
  recordSchemaError,
  type ApplyResult,
  type TaskProjection,
} from "../domain/projection";
import type { TaskEventDto, TaskSnapshotDto } from "../xirang-api/types";

/** 工作上下文视图；后三者受后端契约/安全 gate 约束，恒为禁用态。 */
export type PanelKind = "artifacts" | "files" | "terminal" | "diff" | "browser" | "desktop";

export type ConnectionPhase =
  | "connecting"
  | "live"
  | "reconnecting"
  | "degraded"
  | "closed";

export interface ConnectionState {
  phase: ConnectionPhase;
  /** 连续失败次数（重连退避依据）。 */
  failures: number;
  /** 当前降级为快照轮询。 */
  polling: boolean;
  /** 最后一次状态变化时间（ms）。 */
  since: number;
}

export interface WorkbenchState {
  projection: TaskProjection;
  connection: ConnectionState;
  /** 工作上下文抽屉是否打开（覆盖层，不改变叙事滚动位置）。 */
  panelOpen: boolean;
  activePanel: PanelKind;
  /** Files 面板中请求打开的路径。 */
  panelFilePath: string | null;
  /** 显式展开/折叠覆盖；缺省由 Timeline 的确定性规则决定。 */
  expandedOverrides: Record<string, boolean>;
  navOpen: boolean;

  reset(taskId: string): void;
  setSnapshot(snapshot: TaskSnapshotDto): void;
  applyTaskEvent(event: TaskEventDto): ApplyResult;
  noteSchemaError(eventId: number | null, message: string): void;
  setConnection(patch: Partial<ConnectionState>): void;
  setResyncing(resyncing: boolean): void;
  openPanel(panel: PanelKind, filePath?: string): void;
  closePanel(): void;
  toggleGroup(key: string, defaultExpanded: boolean): void;
  setNavOpen(open: boolean): void;
}

export const initialConnection = (): ConnectionState => ({
  phase: "connecting",
  failures: 0,
  polling: false,
  since: Date.now(),
});

export const useWorkbenchStore = create<WorkbenchState>((set, get) => ({
  projection: emptyProjection(""),
  connection: initialConnection(),
  panelOpen: false,
  activePanel: "artifacts",
  panelFilePath: null,
  expandedOverrides: {},
  navOpen: false,

  reset: (taskId) =>
    set({
      projection: emptyProjection(taskId),
      connection: initialConnection(),
      panelOpen: false,
      activePanel: "artifacts",
      panelFilePath: null,
      expandedOverrides: {},
    }),

  setSnapshot: (snapshot) => {
    const projection = { ...get().projection };
    applySnapshot(projection, snapshot);
    set({ projection });
  },

  applyTaskEvent: (event) => {
    const projection = { ...get().projection };
    const result = applyEvent(projection, event);
    set({ projection });
    return result;
  },

  noteSchemaError: (eventId, message) => {
    const projection = { ...get().projection };
    recordSchemaError(projection, eventId, message);
    set({ projection });
  },

  setConnection: (patch) =>
    set({ connection: { ...get().connection, ...patch, since: Date.now() } }),

  setResyncing: (resyncing) => {
    const projection = { ...get().projection };
    projection.reconciliation = { ...projection.reconciliation, resyncing };
    set({ projection });
  },

  openPanel: (panel, filePath) =>
    set({ panelOpen: true, activePanel: panel, panelFilePath: filePath ?? null }),

  closePanel: () => set({ panelOpen: false, panelFilePath: null }),

  toggleGroup: (key, defaultExpanded) =>
    set((state) => {
      const current = state.expandedOverrides[key] ?? defaultExpanded;
      return { expandedOverrides: { ...state.expandedOverrides, [key]: !current } };
    }),

  setNavOpen: (navOpen) => set({ navOpen }),
}));
