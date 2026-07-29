// 终态卡：三层结果分离（平台终态 / Agent finish 声明 / verifier）。
// succeeded + 未配置 verifier 只显示“平台已收口，未配置验证”，绝不写“结果正确”。
// 恢复动作只提供后端真实支持的操作：下载产物、浏览产物、以相同指令新建任务、返回首页。

import {
  CheckCircle2,
  CircleSlash,
  Download,
  FolderOpen,
  Home,
  MinusCircle,
  RotateCcw,
  XCircle,
} from "lucide-react";
import type { TaskSnapshotDto, TaskTerminalPayload } from "../../xirang-api/types";
import {
  formatDuration,
  formatTokens,
  STATUS_TEXT,
  TERMINATION_GUIDANCE,
  TERMINATION_TEXT,
} from "../../domain/taskDisplay";
import { Button, Chip } from "../../design-system/components";

export const TERMINAL_CARD_ANCHOR = "xr-terminal-card";

interface TerminalCardProps {
  terminal: TaskTerminalPayload;
  snapshot: TaskSnapshotDto | null;
  /** Agent 是否调用过 finish（来自 action 事件，不从终态反推）。 */
  agentFinished: boolean;
  onDownload(): void;
  onOpenFiles(): void;
  onRecreate(): void;
  onHome(): void;
}

const TONE_BY_STATUS: Record<string, "ok" | "bad" | "warn" | "neutral"> = {
  succeeded: "ok",
  failed: "bad",
  limit_exceeded: "warn",
  cancelled: "neutral",
};

export function TerminalCard({
  terminal,
  snapshot,
  agentFinished,
  onDownload,
  onOpenFiles,
  onRecreate,
  onHome,
}: TerminalCardProps) {
  const tone = TONE_BY_STATUS[terminal.status] ?? "neutral";
  const usage = snapshot?.usage ?? terminal.usage;
  const guidance = TERMINATION_GUIDANCE[terminal.termination_reason];
  // 快照是权威：产物可用性以最新快照为准，事件值仅在无快照时兜底。
  const artifactAvailable = snapshot?.artifact_available ?? terminal.artifact_available;

  return (
    <section className={`xr-terminal xr-terminal--${tone}`} id={TERMINAL_CARD_ANCHOR}>
      <header className="xr-terminal__head">
        {tone === "ok" ? (
          <CheckCircle2 size={18} style={{ color: "var(--xr-ok)" }} aria-hidden />
        ) : tone === "warn" ? (
          <MinusCircle size={18} style={{ color: "var(--xr-warn)" }} aria-hidden />
        ) : tone === "neutral" ? (
          <CircleSlash size={18} style={{ color: "var(--xr-text-tertiary)" }} aria-hidden />
        ) : (
          <XCircle size={18} style={{ color: "var(--xr-bad)" }} aria-hidden />
        )}
        <h2>{STATUS_TEXT[terminal.status]}</h2>
        <Chip tone={tone}>{TERMINATION_TEXT[terminal.termination_reason]}</Chip>
      </header>

      <dl className="xr-terminal__layers">
        <div className="xr-terminal__layer">
          <dt>平台终态</dt>
          <dd>
            {STATUS_TEXT[terminal.status]}（{TERMINATION_TEXT[terminal.termination_reason]}）
            {terminal.status === "succeeded"
              ? " · 平台已合法收口并回收资源"
              : " · 平台已安全收口并回收资源"}
          </dd>
        </div>
        <div className="xr-terminal__layer">
          <dt>Agent 完成声明</dt>
          <dd>
            {agentFinished
              ? "Agent 调用了 finish，声明任务已完成"
              : "Agent 未声明完成（任务由平台侧原因结束）"}
          </dd>
        </div>
        <div className="xr-terminal__layer">
          <dt>产物验证</dt>
          <dd className="xr-terminal__layer--muted">
            未配置验证。平台收口与 Agent 声明都不等于结果客观正确；
            受限 verifier 属 Phase 2A 能力，本版本未启用。
          </dd>
        </div>
      </dl>

      {terminal.final_message && (
        <div>
          <div className="xr-action__section-label">最终消息</div>
          <pre className="xr-output" style={{ maxHeight: 200 }}>
            {terminal.final_message}
          </pre>
        </div>
      )}

      {guidance && (
        <div className="xr-guidance">
          <p>{guidance.problem}</p>
          <p className="xr-guidance__next">下一步：{guidance.next}</p>
        </div>
      )}

      <p className="xr-terminal__usage">
        迭代 {usage.iterations} · tokens {formatTokens(usage.prompt_tokens)} 输入 +{" "}
        {formatTokens(usage.completion_tokens)} 输出 · 用时 {formatDuration(usage.elapsed_ms)}
      </p>

      <div className="xr-terminal__actions">
        {artifactAvailable && (
          <>
            <Button variant="primary" onClick={onDownload}>
              <Download size={15} aria-hidden /> 下载 workspace.zip
            </Button>
            <Button onClick={onOpenFiles}>
              <FolderOpen size={15} aria-hidden /> 浏览产物文件
            </Button>
          </>
        )}
        {!artifactAvailable && terminal.status === "succeeded" && (
          <Chip tone="warn">产物不可用：可能导出失败或已过保留期</Chip>
        )}
        <Button onClick={onRecreate}>
          <RotateCcw size={15} aria-hidden /> 以相同指令新建任务
        </Button>
        <Button variant="ghost" onClick={onHome}>
          <Home size={15} aria-hidden /> 返回首页
        </Button>
      </div>
    </section>
  );
}
