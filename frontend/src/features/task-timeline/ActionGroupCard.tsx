// 单个 Action/Observation 因果组卡片。
// 折叠态是一行摘要（命令首行 + 结果状态）；展开看命令全文与输出。
// stdout/stderr 是不可信文本：一律按纯文本渲染（React 默认转义），长输出折叠。
// 后端 tool.observation payload 只有 status/exit_code/truncated/content，
// 不含耗时字段——UI 不虚构耗时。

import {
  AlertTriangle,
  CheckCircle2,
  ChevronRight,
  CircleDashed,
  Flag,
  SquareTerminal,
  TerminalSquare,
  TimerOff,
} from "lucide-react";
import type { ReactNode } from "react";
import type { ToolCallGroup } from "../../domain/projection";
import { bashCommandPreview, finishResultPreview } from "../../domain/projection";
import { OBSERVATION_TEXT } from "../../domain/taskDisplay";
import { Button, Chip } from "../../design-system/components";

const OUTPUT_PREVIEW_CHARS = 2_000;

function statusTone(group: ToolCallGroup): "ok" | "bad" | "warn" | "neutral" | "active" {
  const obs = group.observation;
  if (!obs) return group.legitimateSolo ? "ok" : "active";
  switch (obs.status) {
    case "ok":
      return "ok";
    case "error":
    case "output_limit_exceeded":
      return "bad";
    case "timed_out":
      return "warn";
    case "cancelled":
      return "neutral";
  }
}

function groupIcon(group: ToolCallGroup): ReactNode {
  if (group.tool === "finish") return <Flag size={15} aria-hidden />;
  if (group.observation?.status === "timed_out") return <TimerOff size={15} aria-hidden />;
  if (group.observation && group.observation.status !== "ok") {
    return <AlertTriangle size={15} aria-hidden />;
  }
  if (group.observation) return <CheckCircle2 size={15} aria-hidden />;
  if (group.tool === "bash") return <TerminalSquare size={15} aria-hidden />;
  return <CircleDashed size={15} aria-hidden />;
}

function summary(group: ToolCallGroup): string {
  if (group.tool === "finish") return "Agent 声明完成（finish）";
  if (group.tool === "bash") {
    const command = bashCommandPreview(group.argumentsText);
    const firstLine = command.split("\n", 1)[0] ?? command;
    return `$ ${firstLine}`;
  }
  if (group.tool === "none") return "模型未发起工具调用（平台已纠偏）";
  return `${group.tool} ${group.argumentsText.slice(0, 80)}`;
}

function OutputBlock({
  label,
  text,
  tone = "default",
}: {
  label: string;
  text: string;
  tone?: "default" | "error";
}) {
  const long = text.length > OUTPUT_PREVIEW_CHARS;
  const className = tone === "error" ? "xr-output xr-output--stderr" : "xr-output";
  return (
    <div>
      <div className="xr-action__section-label">{label}</div>
      <pre className={className}>
        {long ? `${text.slice(0, OUTPUT_PREVIEW_CHARS)}…` : text}
      </pre>
      {long && (
        <details className="xr-details">
          <summary>显示全部（{text.length.toLocaleString("zh-CN")} 字符）</summary>
          <pre className={className} style={{ maxHeight: 420 }}>
            {text}
          </pre>
        </details>
      )}
    </div>
  );
}

export function ActionGroupCard({
  group,
  expanded,
  onToggle,
  anchorId,
  onOpenTerminal,
}: {
  group: ToolCallGroup;
  expanded: boolean;
  onToggle(): void;
  anchorId: string;
  onOpenTerminal?(): void;
}) {
  const tone = statusTone(group);
  const obs = group.observation;
  const isError = obs !== null && obs.status !== "ok";
  const isFinish = group.tool === "finish";
  const classes = [
    "xr-action",
    isError ? "xr-action--error" : "",
    isFinish ? "xr-action--finish" : "",
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <article className={classes} id={anchorId} data-group-key={group.key}>
      <button type="button" className="xr-action__head" aria-expanded={expanded} onClick={onToggle}>
        <ChevronRight size={14} className="xr-action__chevron" aria-hidden />
        <span className="xr-action__icon">{groupIcon(group)}</span>
        <span className="xr-action__summary" title={summary(group)}>
          {summary(group)}
        </span>
        <span className="xr-action__meta">
          <span className="xr-action__iteration">迭代 {group.iteration}</span>
          {group.status === "action_only" && !group.legitimateSolo && (
            <Chip tone="warn">缺少观察</Chip>
          )}
          {group.status === "conflict" && <Chip tone="bad">配对冲突</Chip>}
          {obs && (
            <Chip tone={tone}>
              {OBSERVATION_TEXT[obs.status]}
              {obs.exit_code !== null && obs.status !== "ok" ? ` · 退出码 ${obs.exit_code}` : ""}
            </Chip>
          )}
          {isFinish && <Chip tone="ok">finish</Chip>}
        </span>
      </button>
      {expanded && (
        <div className="xr-action__body">
          {group.tool === "bash" && (
            <OutputBlock label="命令" text={bashCommandPreview(group.argumentsText)} />
          )}
          {group.tool === "finish" && (
            <OutputBlock label="完成声明" text={finishResultPreview(group.argumentsText)} />
          )}
          {group.tool !== "bash" && group.tool !== "finish" && (
            <OutputBlock label="参数" text={group.argumentsText || "（无）"} />
          )}
          {obs && (
            <>
              <OutputBlock
                label="命令输出"
                text={obs.content || "（无输出）"}
                tone={obs.status === "ok" ? "default" : "error"}
              />
              {obs.truncated && (
                <p className="xr-note xr-note--warn">输出已被平台按上限截断，事件流只保留前缀。</p>
              )}
              <div className="xr-action__footer">
                <span>
                  {OBSERVATION_TEXT[obs.status]}
                  {obs.exit_code !== null ? ` · 退出码 ${obs.exit_code}` : ""} · 配对方式：
                  {group.provenance === "ordinal" ? "顺序配对（MVP 事件）" : "tool_call_id"}
                </span>
                {onOpenTerminal && group.tool === "bash" && (
                  <Button size="sm" variant="ghost" onClick={onOpenTerminal}>
                    <SquareTerminal size={13} aria-hidden /> 在终端视图中查看
                  </Button>
                )}
              </div>
            </>
          )}
          {!obs && !group.legitimateSolo && (
            <p className="xr-note xr-note--warn">
              该行动尚未出现对应观察结果。按契约每个工具调用应有且仅有一个观察；
              此异常保留在轨迹中，未被隐藏，也未按相邻事件猜测配对。
            </p>
          )}
          {!obs && group.legitimateSolo && group.tool === "finish" && (
            <p className="xr-note">
              MVP 事件中 finish 无对应观察属合法（D6）；平台是否接受该声明以终态为准。
            </p>
          )}
          <details className="xr-details">
            <summary>
              原始事件 #{group.actionEventId}
              {group.observationEventId !== null ? ` / #${group.observationEventId}` : ""}
            </summary>
            <pre className="xr-output" style={{ marginTop: 4 }}>
              {JSON.stringify(
                {
                  key: group.key,
                  provenance: group.provenance,
                  tool: group.tool,
                  arguments: group.argumentsText,
                  observation: obs,
                },
                null,
                2,
              )}
            </pre>
          </details>
        </div>
      )}
    </article>
  );
}
