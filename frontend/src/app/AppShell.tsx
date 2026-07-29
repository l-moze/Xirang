// 工作台外壳：左侧任务导航 + 主区域。
// 窄屏时导航折叠为抽屉（不是压缩的桌面栏），并提供顶部条承载入口与标题。

import { useEffect, useRef, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router";
import { Menu, Plus, Trash2, X } from "lucide-react";
import { Button, Chip } from "../design-system/components";
import { formatRelativeTime, STATUS_TEXT, STATUS_TONE } from "../domain/taskDisplay";
import { useRecentTasksStore } from "./recentTasksStore";
import { useWorkbenchStore } from "./store";

const SOURCE_LABEL: Record<string, string> = {
  empty: "空工作区",
  zip: "ZIP",
  git: "Git",
};

function RecentList({ onNavigate }: { onNavigate(): void }) {
  const items = useRecentTasksStore((state) => state.items);
  const evicted = useRecentTasksStore((state) => state.evicted);
  const clearAll = useRecentTasksStore((state) => state.clearAll);
  const location = useLocation();

  if (items.length === 0) {
    return (
      <>
        <div className="xr-nav__section">最近任务</div>
        <p className="xr-nav__empty">
          还没有任务记录。最近任务只保存在本机浏览器中，用于快速回到仍可查询的任务，
          平台本身不提供持久任务列表。
        </p>
      </>
    );
  }

  return (
    <>
      <div className="xr-nav__section">最近任务（本机记录）</div>
      <ul className="xr-nav__list">
        {items.map((item) => {
          const path = `/tasks/${item.taskId}`;
          const isEvicted = evicted.has(item.taskId);
          return (
            <li key={item.taskId}>
              <Link
                to={path}
                className="xr-nav__item"
                aria-current={location.pathname === path ? "page" : undefined}
                onClick={onNavigate}
              >
                <span className="xr-nav__item-title">{item.title}</span>
                <span className="xr-nav__item-meta">
                  {isEvicted ? (
                    <Chip tone="neutral">已淘汰</Chip>
                  ) : item.lastKnownStatus ? (
                    <Chip tone={STATUS_TONE[item.lastKnownStatus]}>
                      {STATUS_TEXT[item.lastKnownStatus]}
                    </Chip>
                  ) : (
                    <Chip tone="outline">未查询</Chip>
                  )}
                  <span>{formatRelativeTime(item.createdAt)}</span>
                  <span>· {SOURCE_LABEL[item.sourceKind] ?? item.sourceKind}</span>
                </span>
              </Link>
            </li>
          );
        })}
      </ul>
      <div className="xr-nav__footer">
        <span>索引仅存本机，不是平台历史</span>
        <Button size="sm" variant="ghost" onClick={clearAll} aria-label="清除本机最近任务索引">
          <Trash2 size={13} aria-hidden /> 清除
        </Button>
      </div>
    </>
  );
}

export function AppShell({ title, children }: { title: string; children: ReactNode }) {
  const navOpen = useWorkbenchStore((state) => state.navOpen);
  const setNavOpen = useWorkbenchStore((state) => state.setNavOpen);
  const navigate = useNavigate();
  const location = useLocation();
  const navRef = useRef<HTMLElement>(null);

  useEffect(() => {
    setNavOpen(false);
  }, [location.pathname, setNavOpen]);

  useEffect(() => {
    if (!navOpen) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") setNavOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [navOpen, setNavOpen]);

  return (
    <div className="xr-app">
      <a className="xr-skip-link" href="#xr-main">
        跳到主要内容
      </a>
      <header className="xr-topbar">
        <Button
          variant="ghost"
          size="sm"
          iconOnly
          aria-label="打开任务导航"
          aria-expanded={navOpen}
          onClick={() => setNavOpen(true)}
        >
          <Menu size={18} aria-hidden />
        </Button>
        <span className="xr-topbar__title">{title}</span>
        <Button
          variant="ghost"
          size="sm"
          iconOnly
          aria-label="新建任务"
          onClick={() => navigate("/")}
        >
          <Plus size={18} aria-hidden />
        </Button>
      </header>

      {navOpen && (
        <button
          type="button"
          className="xr-nav__scrim"
          aria-label="关闭任务导航"
          onClick={() => setNavOpen(false)}
        />
      )}

      <nav
        className={navOpen ? "xr-nav xr-nav--open" : "xr-nav"}
        ref={navRef}
        aria-label="任务导航"
      >
        <div className="xr-nav__brand">
          <span className="xr-nav__brand-mark" aria-hidden />
          <span>息壤 Xirang</span>
          <Button
            className="xr-nav__close"
            variant="ghost"
            size="sm"
            iconOnly
            aria-label="关闭任务导航"
            onClick={() => setNavOpen(false)}
          >
            <X size={16} aria-hidden />
          </Button>
        </div>
        <div className="xr-nav__new">
          <Button variant="primary" onClick={() => navigate("/")}>
            <Plus size={15} aria-hidden /> 新建任务
          </Button>
        </div>
        <RecentList onNavigate={() => setNavOpen(false)} />
      </nav>

      <main className="xr-main" id="xr-main">
        {children}
      </main>
    </div>
  );
}
