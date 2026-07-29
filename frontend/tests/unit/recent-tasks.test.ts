import { describe, expect, it } from "vitest";
import {
  clearAllLocalData,
  deriveTaskTitle,
  loadRecentTasks,
  rememberTask,
  removeTask,
  updateTaskStatus,
} from "../../src/domain/recentTasks";

class MemoryStorage implements Storage {
  private data = new Map<string, string>();
  get length(): number { return this.data.size; }
  clear(): void { this.data.clear(); }
  getItem(key: string): string | null { return this.data.get(key) ?? null; }
  key(index: number): string | null { return [...this.data.keys()][index] ?? null; }
  removeItem(key: string): void { this.data.delete(key); }
  setItem(key: string, value: string): void { this.data.set(key, value); }
}

describe("最近任务本地索引", () => {
  it("从首行派生紧凑标题并限制 80 字符", () => {
    expect(deriveTaskTitle("  修复   测试  \n忽略后续")).toBe("修复 测试");
    expect(deriveTaskTitle("x".repeat(81))).toBe(`${"x".repeat(80)}…`);
    expect(deriveTaskTitle("  \n")).toBe("未命名任务");
  });

  it("去重置顶、限制 30 条并更新最后已知状态", () => {
    const storage = new MemoryStorage();
    for (let index = 0; index < 31; index += 1) {
      rememberTask({
        taskId: `task-${index}`,
        title: `任务 ${index}`,
        createdAt: String(index),
        sourceKind: "empty",
      }, storage);
    }
    expect(loadRecentTasks(storage)).toHaveLength(30);
    expect(loadRecentTasks(storage)[0].taskId).toBe("task-30");
    expect(loadRecentTasks(storage).some((item) => item.taskId === "task-0")).toBe(false);

    rememberTask({
      taskId: "task-20",
      title: "更新标题",
      createdAt: "new",
      sourceKind: "zip",
    }, storage);
    expect(loadRecentTasks(storage)[0]).toMatchObject({ taskId: "task-20", title: "更新标题" });
    updateTaskStatus("task-20", "succeeded", storage);
    expect(loadRecentTasks(storage)[0].lastKnownStatus).toBe("succeeded");
  });

  it("损坏数据安全降级，支持忘记条目和清除本地数据", () => {
    const storage = new MemoryStorage();
    storage.setItem("xirang.recentTasks.v1", "not-json");
    expect(loadRecentTasks(storage)).toEqual([]);

    rememberTask({
      taskId: "task-1",
      title: "任务",
      createdAt: "now",
      sourceKind: "git",
    }, storage);
    storage.setItem("xirang.uiPrefs.v1", "{}");
    expect(removeTask("task-1", storage)).toEqual([]);
    clearAllLocalData(storage);
    expect(storage.length).toBe(0);
  });
});
