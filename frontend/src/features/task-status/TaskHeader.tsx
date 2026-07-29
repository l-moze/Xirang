// 任务头部：任务意图 + 三个一级问题的答案 + 折叠的二级运行信息。
// 一级：平台状态 / Agent 进展 / 产物验证；三层语义不合并。
// 二级：provider、预算细节、事件位点、任务 ID —— 默认折叠，按需查看。

import { useState } from "react";
import { ChevronDown } from "lucide-react";
import type { TaskProjection } from "../../domain/projection";
import { formatDuration, formatTokens, STATUS_TEXT, STATUS_TONE } from "../../domain/taskDisplay";
import { Chip } from "../../design-system/components";
import type { TaskSummary } from "./summary";

const INSTRUCTION_CLAMP_CHARS = 220;

export function TaskHeader({
  projection,
  summary,
}: {
  projection: TaskProjection;
  summary: TaskSummary;
}) {
  const [expanded, setExpanded] = useState(false);
  const [detailsOpen, setDetailsOpen] = useState(false);
  const snapshot = projection.snapshot;
  const instruction = projection.taskText;
  const clamp = instruction !== null && instruction.length > INSTRUCTION_CLAMP_CHARS;

  return (
    <header className="xr-taskhead">
      <h1 className="xr-taskhead__title">任务</h1>
      {instruction === null ? (
        <div className="xr-skeleton" style={{ height: 44, marginTop: 8 }} aria-hidden />
      ) : (
        <>
          <p
            className={
              clamp && !expanded
                ? "xr-taskhead__instruction xr-taskhead__instruction--clamped"
                : "xr-taskhead__instruction"
            }
          >
            {instruction}
          </p>
          {clamp && (
            <button
              type="button"
              className="xr-linkbtn xr-taskhead__toggle"
              onClick={() => setExpanded(!expanded)}
              aria-expanded={expanded}
            >
              {expanded ? "收起完整指令" : "展开完整指令"}
            </button>
          )}
        </>
      )}

      <div className="xr-answers" aria-label="任务状态摘要">
        <div className="xr-answer">
          <span className="xr-answer__q">平台状态</span>
          <span className="xr-answer__a">
            {summary.status ? (
              <Chip
                tone={STATUS_TONE[summary.status]}
                pulse={summary.status === "running" || summary.status === "pending"}
              >
                {STATUS_TEXT[summary.status]}
              </Chip>
            ) : (
              <Chip tone="neutral">读取中</Chip>
            )}
            {summary.terminationPending && <Chip tone="warn">收口中（资源回收未完成）</Chip>}
          </span>
        </div>
        <div className="xr-answer">
          <span className="xr-answer__q">Agent 进展</span>
          <span className="xr-answer__a">
            第 {summary.iterations} 轮 · {summary.groupCount} 个行动
            {summary.errorCount > 0 && <Chip tone="bad">{summary.errorCount} 个工具错误</Chip>}
            {summary.agentFinished ? (
              <Chip tone="ok">已声明完成</Chip>
            ) : (
              <span className="xr-answer__muted">未声明完成</span>
            )}
          </span>
        </div>
        <div className="xr-answer">
          <span className="xr-answer__q">产物验证</span>
          <span className="xr-answer__a xr-answer__muted">
            未配置（本版本不运行 verifier；平台收口 ≠ 结果客观正确）
          </span>
        </div>
      </div>

      <details
        className="xr-details xr-taskhead__details"
        open={detailsOpen}
        onToggle={(event) => setDetailsOpen((event.currentTarget as HTMLDetailsElement).open)}
      >
        <summary>
          <ChevronDown size={13} aria-hidden /> 运行详情
        </summary>
        <dl className="xr-kv">
          <div>
            <dt>任务 ID</dt>
            <dd className="xr-mono">{projection.taskId}</dd>
          </div>
          <div>
            <dt>工作区来源</dt>
            <dd>{projection.hasWorkspace ? "上传的初始工作区" : "空工作区"}</dd>
          </div>
          {snapshot && (
            <>
              <div>
                <dt>预算使用</dt>
                <dd>
                  迭代 {snapshot.usage.iterations} · tokens{" "}
                  {formatTokens(snapshot.usage.prompt_tokens)} 输入 +{" "}
                  {formatTokens(snapshot.usage.completion_tokens)} 输出 · 用时{" "}
                  {formatDuration(snapshot.usage.elapsed_ms)}
                </dd>
              </div>
              <div>
                <dt>创建 / 开始 / 结束</dt>
                <dd className="xr-mono">
                  {snapshot.created_at} / {snapshot.started_at ?? "—"} /{" "}
                  {snapshot.finished_at ?? "—"}
                </dd>
              </div>
              <div>
                <dt>事件位点</dt>
                <dd className="xr-mono">
                  已应用 #{summary.lastEventId} / 快照 #{snapshot.last_event_id}
                </dd>
              </div>
            </>
          )}
          <div>
            <dt>模型准入</dt>
            <dd className="xr-answer__muted">
              当前 API 不返回 provider/model 准入投影（属 M7）；此处不虚构模型信息。
            </dd>
          </div>
        </dl>
      </details>
    </header>
  );
}
