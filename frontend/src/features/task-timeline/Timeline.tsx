// 执行叙事时间线：生命周期标记 + 因果组 + 缺口/诊断 + 终态卡。
//
// 长轨迹的信息层级（全部由现有事件确定性派生，不猜测“重要”行动）：
// - 连续 4 个及以上「已完成且退出码正常」的例行命令折叠成一条运行段，
//   避免 50+ 组退化成同权卡片墙；展开后仍是完整的因果组。
// - 工具错误、finish、配对异常、最近两组始终以独立卡片呈现且默认展开。
// - 事件缺口、孤儿观察、schema 拒绝如实显示，不静默丢弃证据。

import { Fragment, useEffect, useMemo, useRef, type ReactNode } from "react";
import { ChevronDown, Layers } from "lucide-react";
import type { TaskProjection, ToolCallGroup } from "../../domain/projection";
import { deriveGaps, deriveToolCallGroups } from "../../domain/projection";
import type { TaskEventDto } from "../../xirang-api/types";
import { ActionGroupCard } from "./ActionGroupCard";

export interface Keyframe {
  id: string;
  kind: "error" | "finish" | "terminal";
  label: string;
}

const RUN_COLLAPSE_MIN = 4;
const ALWAYS_EXPANDED_TAIL = 2;

type NarrativeItem =
  | { kind: "marker"; key: string; text: string }
  | { kind: "gap"; key: string; afterId: number; beforeId: number }
  | { kind: "group"; key: string; group: ToolCallGroup; index: number }
  | { kind: "orphan"; key: string; eventId: number; toolCallId: string }
  | { kind: "terminal"; key: string }
  | { kind: "run"; key: string; items: { group: ToolCallGroup; index: number }[] };

function Marker({ text }: { text: string }) {
  return (
    <div className="xr-event-marker" role="separator" aria-label={text}>
      <span>{text}</span>
      <span className="xr-event-marker__line" aria-hidden />
    </div>
  );
}

/** 例行组：已完成、退出码正常、非 finish、非配对异常。 */
function isRoutine(group: ToolCallGroup): boolean {
  return (
    group.status === "complete" &&
    group.observation !== null &&
    group.observation.status === "ok" &&
    group.tool !== "finish"
  );
}

/** 默认展开规则：错误、finish、配对冲突与最近两组展开，其余折叠为一行摘要。 */
export function defaultExpanded(total: number, group: ToolCallGroup, index: number): boolean {
  if (group.observation && group.observation.status !== "ok") return true;
  if (group.tool === "finish") return true;
  if (group.status === "conflict") return true;
  if (group.status === "action_only" && !group.legitimateSolo) return true;
  return index >= total - ALWAYS_EXPANDED_TAIL;
}

export function buildNarrative(projection: TaskProjection): NarrativeItem[] {
  const orderedEvents = projection.orderedEventIds
    .map((id) => projection.eventsById.get(id))
    .filter((event): event is TaskEventDto => event !== undefined);
  const { groups, orphans } = deriveToolCallGroups(orderedEvents);
  const gaps = deriveGaps(projection.orderedEventIds);
  const gapByAfterId = new Map(gaps.map((gap) => [gap.afterId, gap]));
  const groupByActionId = new Map(groups.map((group, index) => [group.actionEventId, { group, index }]));
  const orphanByEventId = new Map(orphans.map((orphan) => [orphan.eventId, orphan]));

  const flat: NarrativeItem[] = [];
  for (const event of orderedEvents) {
    switch (event.type) {
      case "task.created":
        flat.push({
          kind: "marker",
          key: `m-${event.event_id}`,
          text: `任务已创建 · ${projection.hasWorkspace ? "自带初始工作区" : "空工作区"}`,
        });
        break;
      case "task.started":
        flat.push({ kind: "marker", key: `m-${event.event_id}`, text: "沙箱就绪，开始执行" });
        break;
      case "task.cancelling":
        flat.push({
          kind: "marker",
          key: `m-${event.event_id}`,
          text: "已请求取消，等待平台安全收口…",
        });
        break;
      case "agent.action": {
        const entry = groupByActionId.get(event.event_id);
        if (entry) {
          flat.push({
            kind: "group",
            key: entry.group.key,
            group: entry.group,
            index: entry.index,
          });
        }
        break;
      }
      case "tool.observation": {
        const orphan = orphanByEventId.get(event.event_id);
        if (orphan) {
          flat.push({
            kind: "orphan",
            key: `orphan-${event.event_id}`,
            eventId: event.event_id,
            toolCallId: orphan.observation.tool_call_id,
          });
        }
        break;
      }
      case "task.terminal":
        flat.push({ kind: "terminal", key: `terminal-${event.event_id}` });
        break;
      default:
        break;
    }
    const gap = gapByAfterId.get(event.event_id);
    if (gap) {
      flat.push({
        kind: "gap",
        key: `gap-${gap.afterId}`,
        afterId: gap.afterId,
        beforeId: gap.beforeId,
      });
    }
  }

  // 折叠连续例行组；最近两组始终独立呈现。
  const total = groups.length;
  const result: NarrativeItem[] = [];
  let run: { group: ToolCallGroup; index: number }[] = [];
  const flushRun = () => {
    if (run.length === 0) return;
    if (run.length >= RUN_COLLAPSE_MIN) {
      result.push({ kind: "run", key: `run-${run[0].group.key}`, items: run });
    } else {
      for (const item of run) {
        result.push({ kind: "group", key: item.group.key, group: item.group, index: item.index });
      }
    }
    run = [];
  };
  for (const item of flat) {
    const collapsible =
      item.kind === "group" && isRoutine(item.group) && item.index < total - ALWAYS_EXPANDED_TAIL;
    if (collapsible && item.kind === "group") {
      run.push({ group: item.group, index: item.index });
      continue;
    }
    flushRun();
    result.push(item);
  }
  flushRun();
  return result;
}

function RunBand({
  items,
  total,
  expandedOverrides,
  onToggleGroup,
  onOpenTerminal,
}: {
  items: { group: ToolCallGroup; index: number }[];
  total: number;
  expandedOverrides: Record<string, boolean>;
  onToggleGroup(key: string, next: boolean): void;
  onOpenTerminal(): void;
}) {
  const bandKey = `run:${items[0].group.key}`;
  const open = expandedOverrides[bandKey] ?? false;
  const first = items[0].group.iteration;
  const last = items[items.length - 1].group.iteration;
  return (
    <div className="xr-run">
      <button
        type="button"
        className="xr-run__head"
        aria-expanded={open}
        onClick={() => onToggleGroup(bandKey, false)}
      >
        <Layers size={14} aria-hidden />
        <span className="xr-run__label">
          {items.length} 个连续成功命令（迭代 {first}–{last}）
        </span>
        <ChevronDown
          size={14}
          aria-hidden
          className="xr-run__chevron"
          style={{ transform: open ? "rotate(180deg)" : undefined }}
        />
      </button>
      {open && (
        <div className="xr-run__body">
          {items.map((item) => {
            const def = defaultExpanded(total, item.group, item.index);
            const expanded = expandedOverrides[item.group.key] ?? def;
            return (
              <ActionGroupCard
                key={item.group.key}
                group={item.group}
                expanded={expanded}
                onToggle={() => onToggleGroup(item.group.key, def)}
                anchorId={`ev-${item.group.actionEventId}`}
                onOpenTerminal={onOpenTerminal}
              />
            );
          })}
        </div>
      )}
    </div>
  );
}

interface TimelineProps {
  projection: TaskProjection;
  expandedOverrides: Record<string, boolean>;
  onToggleGroup(key: string, defaultExpanded: boolean): void;
  terminalCard: ReactNode;
  onAnnounce(message: string): void;
  onOpenTerminal(): void;
}

export function Timeline({
  projection,
  expandedOverrides,
  onToggleGroup,
  terminalCard,
  onAnnounce,
  onOpenTerminal,
}: TimelineProps) {
  const items = useMemo(() => buildNarrative(projection), [projection]);
  const totalGroups = useMemo(() => {
    let count = 0;
    for (const item of items) {
      if (item.kind === "group") count += 1;
      if (item.kind === "run") count += item.items.length;
    }
    return count;
  }, [items]);

  // 可访问性：只在完整组完成或关键终态时播报，不逐事件播报。
  const completed = useMemo(() => {
    let count = 0;
    for (const item of items) {
      if (item.kind === "group" && item.group.status === "complete") count += 1;
      if (item.kind === "run") count += item.items.length;
    }
    return count;
  }, [items]);
  const announced = useRef({ completed: 0, terminal: false });
  useEffect(() => {
    if (completed > announced.current.completed) {
      announced.current.completed = completed;
      onAnnounce(`已完成 ${completed} 个行动`);
    }
  }, [completed, onAnnounce]);
  useEffect(() => {
    if (projection.terminalEvent && !announced.current.terminal) {
      announced.current.terminal = true;
      onAnnounce("任务已结束，终态结果已显示在轨迹末尾");
    }
  }, [projection.terminalEvent, onAnnounce]);

  return (
    <div className="xr-timeline" aria-label="任务执行轨迹">
      {items.map((item) => {
        switch (item.kind) {
          case "marker":
            return <Marker key={item.key} text={item.text} />;
          case "gap":
            return (
              <div className="xr-gap" key={item.key} role="note">
                <span>
                  事件 #{item.afterId + 1}–#{item.beforeId - 1} 缺失（重放缺口或服务端事件日志已裁剪）。
                  状态已按快照对账；缺失事件不会被猜测填充。
                </span>
              </div>
            );
          case "orphan":
            return (
              <div className="xr-gap" key={item.key} role="note">
                <span>
                  未配对的观察结果（事件 #{item.eventId}，tool_call_id={item.toolCallId}）：
                  缺少对应行动事件。按契约此异常必须可见，未被隐藏。
                </span>
              </div>
            );
          case "run":
            return (
              <RunBand
                key={item.key}
                items={item.items}
                total={totalGroups}
                expandedOverrides={expandedOverrides}
                onToggleGroup={onToggleGroup}
                onOpenTerminal={onOpenTerminal}
              />
            );
          case "group": {
            const def = defaultExpanded(totalGroups, item.group, item.index);
            const expanded = expandedOverrides[item.group.key] ?? def;
            return (
              <ActionGroupCard
                key={item.key}
                group={item.group}
                expanded={expanded}
                onToggle={() => onToggleGroup(item.group.key, def)}
                anchorId={`ev-${item.group.actionEventId}`}
                onOpenTerminal={onOpenTerminal}
              />
            );
          }
          case "terminal":
            return <Fragment key={item.key}>{terminalCard}</Fragment>;
        }
      })}
      {projection.reconciliation.schemaErrors.length > 0 && (
        <div className="xr-gap" role="note">
          <span>
            {projection.reconciliation.schemaErrors.length} 条事件因 schema 不符被拒绝应用（事件 ID{" "}
            {projection.reconciliation.schemaErrors
              .map((error) => error.eventId ?? "?")
              .slice(0, 5)
              .join("、")}
            ）。这些事件未进入轨迹，已有内容未被改写。
          </span>
        </div>
      )}
    </div>
  );
}

/** 关键帧导航数据：只由真实事件确定性派生，不猜测“重要”行动。 */
export function deriveKeyframes(projection: TaskProjection): Keyframe[] {
  const orderedEvents = projection.orderedEventIds
    .map((id) => projection.eventsById.get(id))
    .filter((event): event is TaskEventDto => event !== undefined);
  const { groups } = deriveToolCallGroups(orderedEvents);
  const frames: Keyframe[] = [];
  let errorCount = 0;
  for (const group of groups) {
    if (group.observation && group.observation.status !== "ok") {
      errorCount += 1;
      frames.push({
        id: `ev-${group.actionEventId}`,
        kind: "error",
        label: `工具错误 ${errorCount}`,
      });
    }
    if (group.tool === "finish") {
      frames.push({ id: `ev-${group.actionEventId}`, kind: "finish", label: "Agent finish" });
    }
  }
  if (projection.terminalEvent) {
    frames.push({ id: "xr-terminal-card", kind: "terminal", label: "平台终态" });
  }
  return frames;
}
