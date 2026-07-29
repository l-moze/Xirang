// 标杆状态包渲染页（仅开发构建）：用 mock domain objects 驱动与生产完全相同的
// 表现层组件，用于方向评审、桌面/窄屏截图与可访问性检查。
// 它不调用任何 Xirang API，也不会出现在生产 bundle 中。

import { useMemo, useState } from "react";
import { Link, useParams } from "react-router";
import { AppShell } from "../app/AppShell";
import { TaskWorkbench } from "../app/TaskWorkbench";
import type { PanelKind } from "../app/store";
import { HomePage } from "../app/pages/HomePage";
import { findScenario, SCENARIOS } from "./scenarios";

export function StatePackIndex() {
  return (
    <AppShell title="标杆状态包">
      <div className="xr-main__scroll">
        <div className="xr-home">
          <section className="xr-home__intro">
            <h1>标杆状态包</h1>
            <p>
              同一视觉系统下的必需状态，全部由真实协议形状的事件与快照经同一套 reducer 渲染。
              仅用于设计评审与截图验收。
            </p>
          </section>
          <ul className="xr-statepack">
            {SCENARIOS.map((scenario) => (
              <li key={scenario.id}>
                <Link to={`/__states/${scenario.id}`} className="xr-statepack__item">
                  <strong>{scenario.title}</strong>
                  <span>{scenario.intent}</span>
                  <code>/__states/{scenario.id}</code>
                </Link>
              </li>
            ))}
          </ul>
        </div>
      </div>
    </AppShell>
  );
}

export function StatePackPage() {
  const params = useParams<{ scenarioId: string }>();
  const scenario = findScenario(params.scenarioId);
  const built = useMemo(() => scenario?.build?.() ?? null, [scenario]);
  const [expandedOverrides, setExpandedOverrides] = useState<Record<string, boolean>>({});
  const [panelOpen, setPanelOpen] = useState(false);
  const [activePanel, setActivePanel] = useState<PanelKind>("artifacts");
  const [panelFilePath, setPanelFilePath] = useState<string | null>(null);

  if (!scenario) {
    return (
      <AppShell title="未知状态">
        <div className="xr-main__inner">
          <p>没有这个状态：{params.scenarioId}</p>
          <Link to="/__states">返回状态包索引</Link>
        </div>
      </AppShell>
    );
  }

  if (scenario.kind === "home" || !built) {
    return <HomePage />;
  }

  return (
    <AppShell title={scenario.title}>
      <TaskWorkbench
        projection={built.projection}
        connection={built.connection}
        expandedOverrides={expandedOverrides}
        onToggleGroup={(key, def) =>
          setExpandedOverrides((current) => ({ ...current, [key]: !(current[key] ?? def) }))
        }
        panelOpen={panelOpen}
        activePanel={activePanel}
        panelFilePath={panelFilePath}
        onOpenPanel={(panel, filePath) => {
          setActivePanel(panel);
          setPanelFilePath(filePath ?? null);
          setPanelOpen(true);
        }}
        onSelectPanel={setActivePanel}
        onClosePanel={() => setPanelOpen(false)}
        onConsumedInitialPath={() => setPanelFilePath(null)}
        cancelling={false}
        onCancel={() => undefined}
        onRetryConnection={() => undefined}
        onRecreate={() => undefined}
        onHome={() => undefined}
      />
    </AppShell>
  );
}
