// 本地最近任务索引（ui-design §3.1.1）：非权威导航记录，localStorage 持久。
// 只存 task_id、可读标题、创建时间与来源类型；不冒充平台持久历史。
// 任务被后端淘汰时由查询结果降级为“已淘汰”，不从本索引伪造状态。

import type { TaskStatus } from "../xirang-api/types";

export interface RecentTaskHandle {
  taskId: string;
  /** 创建时自然语言指令首句/前 80 字符。 */
  title: string;
  createdAt: string;
  sourceKind: "empty" | "zip" | "git";
  /** 最近一次已知状态（仅展示用，可能过期；权威状态来自实时查询）。 */
  lastKnownStatus: TaskStatus | null;
}

const STORAGE_KEY = "xirang.recentTasks.v1";
const MAX_ENTRIES = 30;

export function deriveTaskTitle(taskText: string): string {
  const firstLine = taskText.trim().split(/\r?\n/, 1)[0] ?? "";
  const compact = firstLine.replace(/\s+/g, " ").trim();
  if (compact.length === 0) return "未命名任务";
  return compact.length > 80 ? `${compact.slice(0, 80)}…` : compact;
}

export function loadRecentTasks(storage: Storage = window.localStorage): RecentTaskHandle[] {
  try {
    const raw = storage.getItem(STORAGE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter((item): item is RecentTaskHandle => {
      if (typeof item !== "object" || item === null) return false;
      const record = item as Record<string, unknown>;
      return typeof record.taskId === "string" && typeof record.title === "string";
    });
  } catch {
    return [];
  }
}

export function rememberTask(
  handle: Omit<RecentTaskHandle, "lastKnownStatus">,
  storage: Storage = window.localStorage,
): RecentTaskHandle[] {
  const list = loadRecentTasks(storage).filter((item) => item.taskId !== handle.taskId);
  const next: RecentTaskHandle[] = [
    { ...handle, lastKnownStatus: null },
    ...list,
  ].slice(0, MAX_ENTRIES);
  persist(next, storage);
  return next;
}

export function updateTaskStatus(
  taskId: string,
  status: TaskStatus,
  storage: Storage = window.localStorage,
): RecentTaskHandle[] {
  const next = loadRecentTasks(storage).map((item) =>
    item.taskId === taskId ? { ...item, lastKnownStatus: status } : item,
  );
  persist(next, storage);
  return next;
}

export function removeTask(
  taskId: string,
  storage: Storage = window.localStorage,
): RecentTaskHandle[] {
  const next = loadRecentTasks(storage).filter((item) => item.taskId !== taskId);
  persist(next, storage);
  return next;
}

/** 一键清除本地非权威数据（ui-design §10.3）。 */
export function clearAllLocalData(storage: Storage = window.localStorage): void {
  storage.removeItem(STORAGE_KEY);
  storage.removeItem("xirang.uiPrefs.v1");
}

function persist(list: RecentTaskHandle[], storage: Storage): void {
  try {
    storage.setItem(STORAGE_KEY, JSON.stringify(list));
  } catch {
    // 存储满或被禁用时索引降级为内存态，不影响主流程
  }
}
