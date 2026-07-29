// 最近任务本地索引的 store（非权威导航记录）。
// 它只是 localStorage 的内存镜像：不冒充平台任务列表，也不持有权威状态。
// 后端留存淘汰后由任务页查询结果把条目标记为“已淘汰”。

import { create } from "zustand";
import {
  clearAllLocalData,
  loadRecentTasks,
  rememberTask,
  removeTask,
  updateTaskStatus,
  type RecentTaskHandle,
} from "../domain/recentTasks";
import type { TaskStatus } from "../xirang-api/types";

interface RecentTasksState {
  items: RecentTaskHandle[];
  /** 本次会话中已确认被后端淘汰的 task_id。 */
  evicted: Set<string>;
  reload(): void;
  remember(handle: Omit<RecentTaskHandle, "lastKnownStatus">): void;
  markStatus(taskId: string, status: TaskStatus): void;
  markEvicted(taskId: string): void;
  forget(taskId: string): void;
  clearAll(): void;
}

const safeLoad = (): RecentTaskHandle[] => {
  if (typeof window === "undefined") return [];
  return loadRecentTasks();
};

export const useRecentTasksStore = create<RecentTasksState>((set, get) => ({
  items: safeLoad(),
  evicted: new Set<string>(),

  reload: () => set({ items: safeLoad() }),

  remember: (handle) => set({ items: rememberTask(handle) }),

  markStatus: (taskId, status) => {
    const current = get().items.find((item) => item.taskId === taskId);
    if (current?.lastKnownStatus === status) return;
    set({ items: updateTaskStatus(taskId, status) });
  },

  markEvicted: (taskId) => {
    const next = new Set(get().evicted);
    next.add(taskId);
    set({ evicted: next });
  },

  forget: (taskId) => {
    const next = new Set(get().evicted);
    next.delete(taskId);
    set({ items: removeTask(taskId), evicted: next });
  },

  clearAll: () => {
    clearAllLocalData();
    set({ items: [], evicted: new Set<string>() });
  },
}));
