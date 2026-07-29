// 任务实时会话 supervisor（ui-design §4.5 snapshot + SSE 对账）。
//
// 规则实现要点：
// - 首连从 0 全量回放，按 event ID 去重；重连用“最后已验证应用”的 ID。
// - 相同 ID 相同内容=重复；相同 ID 不同内容=冲突 → resync；ID 缺口 → resync。
// - task.terminal 后再取一次 snapshot；只有事件终态与快照一致才停止重连。
// - 心跳判活：超过约 2×15s 无任何帧视为疑似断开，主动重连。
// - 服务端因慢消费断流（订阅队列积压）→ 凭最后已应用 ID 立即续读。
// - SSE 持续失败降级为 snapshot 轮询，页面显示“实时连接已断开”；
//   轮询不伪造缺失事件，恢复 SSE 后仍按 ID 对账。
// - 本地绝不因 finish/取消 200/Desktop 断流写入平台终态。

import { getTaskSnapshot } from "../../xirang-api/client";
import { XirangApiError, XirangTransportError } from "../../xirang-api/errors";
import { SseHttpError, streamSseOnce, type SseFrame } from "../../xirang-api/sse";
import { EventSchemaError, parseTaskEvent } from "../../domain/events";
import { deriveGaps, isTerminalConsistent } from "../../domain/projection";
import { TERMINAL_STATUSES } from "../../xirang-api/types";
import { useWorkbenchStore } from "../../app/store";

const HEARTBEAT_TIMEOUT_MS = 35_000; // 2×15s 心跳 + 余量
const WATCHDOG_INTERVAL_MS = 5_000;
const POLL_INTERVAL_MS = 5_000;
const MAX_FAILURES_BEFORE_DEGRADE = 5;

export interface LiveSession {
  stop(): void;
  /** 用户手动重试实时连接。 */
  retryNow(): void;
}

function backoffDelay(failures: number): number {
  const base = Math.min(15_000, 800 * 2 ** Math.max(0, failures - 1));
  const jitter = base * 0.3 * (Math.random() * 2 - 1);
  return Math.max(400, base + jitter);
}

export function startLiveSession(taskId: string): LiveSession {
  const store = useWorkbenchStore;
  let stopped = false;
  let abort: AbortController | null = null;
  let lastFrameAt = Date.now();
  let reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  let watchdogTimer: ReturnType<typeof setInterval> | null = null;
  let pollTimer: ReturnType<typeof setInterval> | null = null;
  let connectRunId = 0;

  const clearReconnect = () => {
    if (reconnectTimer !== null) {
      clearTimeout(reconnectTimer);
      reconnectTimer = null;
    }
  };
  const stopPolling = () => {
    if (pollTimer !== null) {
      clearInterval(pollTimer);
      pollTimer = null;
    }
  };

  const snapshotRefresh = async (): Promise<boolean> => {
    try {
      const snapshot = await getTaskSnapshot(taskId);
      if (stopped) return false;
      store.getState().setSnapshot(snapshot);
      return true;
    } catch (error) {
      if (!stopped) {
        // 快照失败不伪造状态；404 由页面层查询另行呈现“不存在/已淘汰”。
        if (error instanceof XirangApiError && error.code === "task_not_found") {
          store.getState().setConnection({ phase: "closed" });
          stopped = true;
        }
      }
      return false;
    }
  };

  const scheduleReconnect = (immediate = false) => {
    if (stopped) return;
    clearReconnect();
    const { failures } = store.getState().connection;
    if (failures >= MAX_FAILURES_BEFORE_DEGRADE) {
      startPolling();
      return;
    }
    const delay = immediate ? 0 : backoffDelay(failures);
    reconnectTimer = setTimeout(() => {
      void connect();
    }, delay);
  };

  const startPolling = () => {
    if (stopped || pollTimer !== null) return;
    store.getState().setConnection({ phase: "degraded", polling: true });
    pollTimer = setInterval(() => {
      void (async () => {
        const ok = await snapshotRefresh();
        if (!ok || stopped) return;
        const state = store.getState();
        const snapshot = state.projection.snapshot;
        if (!snapshot) return;
        const behind = snapshot.last_event_id > state.projection.reconciliation.lastAppliedEventId;
        const terminalWaitingEvents =
          TERMINAL_STATUSES.has(snapshot.status) && !state.projection.terminalEvent;
        if (behind || terminalWaitingEvents) {
          // 快照显示落后：尝试恢复 SSE（轮询不伪造事件）。
          resumeFromDegraded();
        } else if (isTerminalConsistent(state.projection)) {
          finishClosed();
        }
      })();
    }, POLL_INTERVAL_MS);
  };

  const resumeFromDegraded = () => {
    stopPolling();
    store.getState().setConnection({ phase: "reconnecting", polling: false, failures: 0 });
    void connect();
  };

  const finishClosed = () => {
    stopped = true;
    clearReconnect();
    stopPolling();
    abort?.abort();
    store.getState().setConnection({ phase: "closed", polling: false });
  };

  const terminalCheck = async () => {
    // task.terminal 后二次快照对账；一致才停止重连（§4.5）。
    for (let attempt = 0; attempt < 3 && !stopped; attempt += 1) {
      await snapshotRefresh();
      if (isTerminalConsistent(store.getState().projection)) {
        finishClosed();
        return;
      }
      await new Promise((resolve) => setTimeout(resolve, 1200));
    }
    // 仍不一致：保持连接等待后续事件/快照对齐。
  };

  const resync = async () => {
    const state = store.getState();
    if (state.projection.reconciliation.resyncing || stopped) return;
    state.setResyncing(true);
    try {
      await snapshotRefresh();
      // 缺口：从缺口起点重放（服务端若已裁剪，缺口标记保留，如实呈现）。
      const gaps = deriveGaps(store.getState().projection.orderedEventIds);
      const resumeFrom =
        gaps.length > 0
          ? gaps[0].afterId
          : store.getState().projection.reconciliation.lastAppliedEventId;
      abort?.abort();
      void connect(resumeFrom);
    } finally {
      store.getState().setResyncing(false);
    }
  };

  const handleFrame = (frame: SseFrame) => {
    lastFrameAt = Date.now();
    // 收到任意帧（含心跳注释）即证明实时通道通畅：转为 live 并清零失败计数。
    const conn = store.getState().connection;
    if (conn.phase !== "closed" && (conn.phase !== "live" || conn.failures !== 0)) {
      store.getState().setConnection({ phase: "live", failures: 0, polling: false });
    }
    if (frame.isComment || frame.id === null) return;
    let event;
    try {
      event = parseTaskEvent(frame.id, frame.event, frame.data);
    } catch (error) {
      if (error instanceof EventSchemaError) {
        store.getState().noteSchemaError(frame.id, error.message);
        return;
      }
      throw error;
    }
    if (event.task_id !== taskId) {
      store.getState().noteSchemaError(frame.id, "事件 task_id 与当前任务不符");
      return;
    }
    const result = store.getState().applyTaskEvent(event);
    if (result === "conflict" || result === "gap") {
      void resync();
    }
    if (event.type === "task.terminal") {
      void terminalCheck();
    }
  };

  const connect = async (resumeFrom?: number) => {
    if (stopped) return;
    stopPolling();
    clearReconnect();
    abort?.abort();
    abort = new AbortController();
    const runId = ++connectRunId;
    const state = store.getState();
    const lastApplied =
      resumeFrom ?? state.projection.reconciliation.lastAppliedEventId;
    store.getState().setConnection({
      phase: lastApplied > 0 || state.connection.failures > 0 ? "reconnecting" : "connecting",
      polling: false,
    });
    lastFrameAt = Date.now();
    try {
      await streamSseOnce({
        taskId,
        lastEventId: lastApplied > 0 ? lastApplied : null,
        signal: abort.signal,
        onFrame: handleFrame,
      });
      if (stopped || runId !== connectRunId) return;
      // 服务端正常断流（慢消费/连接轮换）：凭最后已应用 ID 立即续读。
      const projection = store.getState().projection;
      if (isTerminalConsistent(projection)) {
        finishClosed();
        return;
      }
      scheduleReconnect(true);
    } catch (error) {
      if (stopped || runId !== connectRunId) return;
      if (
        (error instanceof XirangApiError && error.code === "task_not_found") ||
        (error instanceof SseHttpError && error.status === 404)
      ) {
        finishClosed();
        return;
      }
      if (error instanceof XirangTransportError || error instanceof Error) {
        const failures = store.getState().connection.failures + 1;
        store.getState().setConnection({ phase: "reconnecting", failures });
        scheduleReconnect();
      }
    }
  };

  // 心跳判活：长时间无任何帧（含心跳注释）即主动重连。
  watchdogTimer = setInterval(() => {
    if (stopped) return;
    const { phase, polling } = store.getState().connection;
    if (polling || phase === "closed") return;
    if (Date.now() - lastFrameAt > HEARTBEAT_TIMEOUT_MS) {
      const failures = store.getState().connection.failures + 1;
      store.getState().setConnection({ phase: "reconnecting", failures });
      abort?.abort();
      scheduleReconnect(true);
    }
  }, WATCHDOG_INTERVAL_MS);

  const onOnline = () => {
    const { polling } = store.getState().connection;
    if (stopped) return;
    if (polling) resumeFromDegraded();
    else scheduleReconnect(true);
  };
  window.addEventListener("online", onOnline);

  void connect();

  return {
    stop() {
      stopped = true;
      clearReconnect();
      stopPolling();
      if (watchdogTimer !== null) clearInterval(watchdogTimer);
      window.removeEventListener("online", onOnline);
      abort?.abort();
    },
    retryNow() {
      if (stopped) return;
      store.getState().setConnection({ failures: 0 });
      resumeFromDegraded();
    },
  };
}
