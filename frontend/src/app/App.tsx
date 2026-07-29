// 路由与应用外壳装配。状态包路由只在开发构建注册：
// 它用 mock domain objects 渲染标杆状态，不得出现在生产 bundle 中。

import { StrictMode, useEffect, useState, type ReactNode } from "react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import {
  createBrowserRouter,
  RouterProvider,
  useLocation,
  useRouteError,
} from "react-router";
import { HomePage } from "./pages/HomePage";
import { TaskPage } from "./pages/TaskPage";
import { Button } from "../design-system/components";
import "../design-system/global.css";
import "./app.css";

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: false, refetchOnWindowFocus: false },
  },
});

function RouteError() {
  const error = useRouteError();
  return (
    <div className="xr-main__inner" role="alert">
      <h1>页面出错了</h1>
      <p className="xr-panel__hint">
        {error instanceof Error ? error.message : "未知渲染错误。"}
      </p>
      <div className="xr-terminal__actions" style={{ marginTop: 16 }}>
        <Button variant="primary" onClick={() => window.location.assign("/")}>
          返回首页
        </Button>
      </div>
    </div>
  );
}

/** 首页支持从终态卡“以相同指令新建任务”带入原指令。 */
function HomeRoute() {
  const location = useLocation();
  const state = location.state as { task?: string } | null;
  return <HomePage initialTask={state?.task} />;
}

type LazyState = { Component: (() => ReactNode) | null };

/** 开发构建专用：标杆状态包。生产构建下该路由不注册。 */
function StatePackRoute({ index }: { index: boolean }) {
  const [{ Component }, setState] = useState<LazyState>({ Component: null });
  useEffect(() => {
    let alive = true;
    void import("../mock/StatePackPage").then((module) => {
      if (!alive) return;
      setState({ Component: index ? module.StatePackIndex : module.StatePackPage });
    });
    return () => {
      alive = false;
    };
  }, [index]);
  if (!Component) return <div className="xr-main__inner">正在加载状态包…</div>;
  return <Component />;
}

const routes = [
  { path: "/", element: <HomeRoute />, errorElement: <RouteError /> },
  { path: "/tasks/:taskId", element: <TaskPage />, errorElement: <RouteError /> },
];

if (import.meta.env.DEV) {
  routes.push(
    { path: "/__states", element: <StatePackRoute index />, errorElement: <RouteError /> },
    {
      path: "/__states/:scenarioId",
      element: <StatePackRoute index={false} />,
      errorElement: <RouteError />,
    },
  );
}

const router = createBrowserRouter(routes);

export function App() {
  return (
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <RouterProvider router={router} />
      </QueryClientProvider>
    </StrictMode>
  );
}
