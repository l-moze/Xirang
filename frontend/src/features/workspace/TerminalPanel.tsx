// Terminal 面板：xterm.js 只读投影工具命令与输出（ui-design §6.2）。
// 数据来自事件投影；不是交互式 shell，不提供输入框。

import { useEffect, useRef } from "react";
import { Terminal } from "@xterm/xterm";
import { FitAddon } from "@xterm/addon-fit";
import "@xterm/xterm/css/xterm.css";
import type { TaskProjection } from "../../domain/projection";
import { bashCommandPreview, deriveToolCallGroups } from "../../domain/projection";

export function TerminalPanel({ projection }: { projection: TaskProjection }) {
  const hostRef = useRef<HTMLDivElement>(null);
  const termRef = useRef<Terminal | null>(null);
  const fitRef = useRef<FitAddon | null>(null);
  const writtenRef = useRef(0);

  useEffect(() => {
    if (!hostRef.current) return;
    const term = new Terminal({
      convertEol: true,
      disableStdin: true,
      cursorBlink: false,
      fontSize: 12.5,
      fontFamily: 'ui-monospace, "SF Mono", "Cascadia Code", Consolas, monospace',
      theme: {
        background: "#1d1c19",
        foreground: "#e8e6e1",
        cursor: "#e8e6e1",
        selectionBackground: "#3f4a44",
        black: "#1d1c19",
        green: "#7ec699",
        red: "#e08080",
        yellow: "#d8b56b",
        blue: "#8ab4e8",
        cyan: "#7ec6c0",
        white: "#e8e6e1",
        brightBlack: "#8a877e",
      },
      scrollback: 10_000,
    });
    const fit = new FitAddon();
    term.loadAddon(fit);
    term.open(hostRef.current);
    fit.fit();
    termRef.current = term;
    fitRef.current = fit;
    const observer = new ResizeObserver(() => {
      try {
        fit.fit();
      } catch {
        // 面板隐藏时 fit 会抛错，忽略
      }
    });
    observer.observe(hostRef.current);
    return () => {
      observer.disconnect();
      term.dispose();
      termRef.current = null;
    };
  }, []);

  // 增量写入新完成的组（不重写已有内容，保持滚动位置）。
  useEffect(() => {
    const term = termRef.current;
    if (!term) return;
    const ordered = projection.orderedEventIds
      .map((id) => projection.eventsById.get(id))
      .filter((e) => e !== undefined);
    const groups = deriveToolCallGroups(ordered).groups.filter(
      (g) => g.tool === "bash" && g.observation !== null,
    );
    for (let i = writtenRef.current; i < groups.length; i += 1) {
      const group = groups[i];
      const obs = group.observation!;
      term.writeln(`\x1b[36m$\x1b[0m ${bashCommandPreview(group.argumentsText)}`);
      if (obs.content) {
        term.writeln(obs.content.replace(/\r?\n/g, "\r\n"));
      }
      const tone = obs.status === "ok" ? "32" : "31";
      term.writeln(
        `\x1b[${tone}m[${obs.status}${obs.exit_code !== null ? ` · exit ${obs.exit_code}` : ""}]\x1b[0m`,
      );
      term.writeln("");
      writtenRef.current = i + 1;
    }
  }, [projection]);

  return (
    <div className="xr-terminal-panel">
      <div className="xr-panel__hint" style={{ padding: "8px 12px 0" }}>
        只读投影：来自工具事件流，不是交互式 shell。
      </div>
      <div ref={hostRef} className="xr-terminal-panel__host" aria-label="命令输出（只读）" />
    </div>
  );
}
