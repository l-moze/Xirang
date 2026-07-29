// 任务页容器：装配真实会话（snapshot 查询 + SSE supervisor + 取消），
// 把结果交给纯表现层 TaskWorkbench。组件本身不解析 HTTP，也不推断终态。

import { useCallback, useEffect, useRef, useState } from "react";
import { useNavigate, useParams } from "react-router";
import { useMutation, useQuery } from "@tanstack/react-query";
import { AlertTriangle, ArrowLeft, Home } from "lucide-react";
import { AppShell } from "../AppShell";
import { TaskWorkbench } from "../TaskWorkbench";
import { useWorkbenchStore } from "../store";
import { useRecentTasksStore } from "../recentTasksStore";
import { cancelTask, getTaskSnapshot } from "../../xirang-api/client";
import { XirangApiError } from "../../xirang-api/errors";
import { startLiveSession, type LiveSession } from "../../features/task-status/liveSession";
import { Button } from "../../design-system/components";

function NotFound({ taskId }: { taskId: string }) {
  const navigate = useNavigate();
  const forget = useRecentTasksStore((state) => state.forget);
  return (
    <div className="xr-main__scroll">
      <div className="xr-main__inner">
        <div className="xr-note xr-note--warn" role="alert">
          <AlertTriangle size={16} aria-hidden />
          <div>
            <p>
              <strong>任务不存在或已被后端留存淘汰。</strong>
            </p>
            <p>
              平台只在内存中保留有限时间和数量的已完成任务，控制面重启后记录也会丢失。
              本机的最近任务索引只是导航记录，不代表平台具备持久历史。
            </p>
          </div>
        </div>
        <div className="xr-terminal__actions" style={{ marginTop: "var(--xr-space-4)" }}>
          <Button variant="primary" onClick={() => navigate("/")}>
            <Home size={15} aria-hidden /> 创建新任务
          </Button>
          <Button
            onClick={() => {
              forget(taskId);
              navigate("/");
            }}
          >
            <ArrowLeft size={15} aria-hidden /> 从本机索引中移除该条目
          </Button>
        </div>
      </div>
    </div>
  );
}

function Skeleton() {
  return (
    <div className="xr-main__scroll">
      <div className="xr-main__inner" aria-busy="true">
        <div className="xr-skeleton" style={{ height: 26, width: "38%" }} />
        <div className="xr-skeleton" style={{ height: 54, marginTop: 12 }} />
        <div className="xr-skeleton" style={{ height: 76, marginTop: 20 }} />
        <div className="xr-skeleton" style={{ height: 44, marginTop: 12 }} />
        <div className="xr-skeleton" style={{ height: 44, marginTop: 8 }} />
        <p className="xr-panel__hint" style={{ marginTop: 16 }}>
          正在读取任务快照并建立实时事件连接…
        </p>
      </div>
    </div>
  );
}

export function TaskPage() {
  const params = useParams<{ taskId: string }>();
  const taskId = params.taskId ?? "";
  const navigate = useNavigate();
  const store = useWorkbenchStore();
  const markStatus = useRecentTasksStore((state) => state.markStatus);
  const markEvicted = useRecentTasksStore((state) => state.markEvicted);
  const sessionRef = useRef<LiveSession | null>(null);
  const [cancelError, setCancelError] = useState<string | null>(null);
  const reset = store.reset;
  const setSnapshot = store.setSnapshot;

  const snapshotQuery = useQuery({
    queryKey: ["task-snapshot", taskId],
    queryFn: () => getTaskSnapshot(taskId),
    retry: (failureCount, error) =>
      !(error instanceof XirangApiError) && failureCount < 2,
    staleTime: Infinity,
    refetchOnWindowFocus: false,
  });

  useEffect(() => {
    reset(taskId);
    return () => {
      sessionRef.current?.stop();
      sessionRef.current = null;
    };
  }, [taskId, reset]);

  // 首个快照进 store 后再建 SSE：确保连接位点来自权威快照而非猜测。
  useEffect(() => {
    if (!snapshotQuery.data || sessionRef.current) return;
    setSnapshot(snapshotQuery.data);
    sessionRef.current = startLiveSession(taskId);
  }, [snapshotQuery.data, taskId, setSnapshot]);

  const snapshotStatus = store.projection.snapshot?.status;
  useEffect(() => {
    if (snapshotStatus) markStatus(taskId, snapshotStatus);
  }, [snapshotStatus, taskId, markStatus]);

  const notFound =
    snapshotQuery.error instanceof XirangApiError &&
    snapshotQuery.error.code === "task_not_found";
  useEffect(() => {
    if (notFound) markEvicted(taskId);
  }, [notFound, taskId, markEvicted]);

  const cancel = useMutation({
    mutationFn: () => cancelTask(taskId),
    onSuccess: (snapshot) => {
      // 取消返回 200 + 权威快照；以快照对账，绝不本地写入 cancelled。
      setSnapshot(snapshot);
      setCancelError(null);
    },
    onError: (error) => {
      setCancelError(
        error instanceof XirangApiError
          ? error.message
          : "取消请求未送达控制面，任务可能仍在运行；请稍后重试。",
      );
    },
  });

  const onRecreate = useCallback(() => {
    const text = store.projection.taskText ?? "";
    navigate("/", { state: { task: text } });
  }, [navigate, store.projection.taskText]);

  const title = store.projection.taskText ?? `任务 ${taskId.slice(0, 8)}`;

  return (
    <AppShell title={title}>
      {notFound ? (
        <NotFound taskId={taskId} />
      ) : snapshotQuery.isPending ? (
        <Skeleton />
      ) : snapshotQuery.isError ? (
        <div className="xr-main__scroll">
          <div className="xr-main__inner">
            <div className="xr-note xr-note--bad" role="alert">
              <AlertTriangle size={16} aria-hidden />
              <div>
                <p>
                  <strong>无法读取任务状态。</strong>
                </p>
                <p>
                  {snapshotQuery.error instanceof Error
                    ? snapshotQuery.error.message
                    : "控制面无响应。"}
                </p>
              </div>
            </div>
            <div className="xr-terminal__actions" style={{ marginTop: "var(--xr-space-4)" }}>
              <Button variant="primary" onClick={() => void snapshotQuery.refetch()}>
                重试
              </Button>
              <Button variant="ghost" onClick={() => navigate("/")}>
                返回首页
              </Button>
            </div>
          </div>
        </div>
      ) : (
        <>
          {cancelError && (
            <div className="xr-banner xr-banner--warn" role="alert">
              <AlertTriangle size={15} aria-hidden />
              <div className="xr-banner__body">{cancelError}</div>
            </div>
          )}
          <TaskWorkbench
            projection={store.projection}
            connection={store.connection}
            expandedOverrides={store.expandedOverrides}
            onToggleGroup={store.toggleGroup}
            panelOpen={store.panelOpen}
            activePanel={store.activePanel}
            panelFilePath={store.panelFilePath}
            onOpenPanel={store.openPanel}
            onSelectPanel={(panel) => store.openPanel(panel)}
            onClosePanel={store.closePanel}
            onConsumedInitialPath={() => store.openPanel(store.activePanel)}
            cancelling={cancel.isPending}
            onCancel={() => cancel.mutate()}
            onRetryConnection={() => sessionRef.current?.retryNow()}
            onRecreate={onRecreate}
            onHome={() => navigate("/")}
          />
        </>
      )}
    </AppShell>
  );
}
