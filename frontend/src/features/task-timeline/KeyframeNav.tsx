// 长轨迹关键帧导航：只由现有事件确定性派生（工具错误 / Agent finish / 平台终态），
// 不猜测“重要”行动，也不额外调用模型生成摘要。
// 仅在轨迹达到一定长度时出现，避免短任务被无谓的控件占据视觉焦点。

import { AlertTriangle, ArrowDownToLine, Flag, Square } from "lucide-react";
import type { ReactNode } from "react";
import type { Keyframe } from "./Timeline";

const MIN_GROUPS_FOR_NAV = 8;

const ICONS: Record<Keyframe["kind"], ReactNode> = {
  error: <AlertTriangle size={12} aria-hidden />,
  finish: <Flag size={12} aria-hidden />,
  terminal: <Square size={12} aria-hidden />,
};

export function KeyframeNav({
  keyframes,
  groupCount,
  onJump,
}: {
  keyframes: Keyframe[];
  groupCount: number;
  onJump(anchorId: string): void;
}) {
  if (groupCount < MIN_GROUPS_FOR_NAV || keyframes.length === 0) return null;
  return (
    <nav className="xr-keyframes" aria-label="轨迹关键位置">
      <span className="xr-keyframes__label">跳转到</span>
      <div className="xr-keyframes__list">
        {keyframes.map((frame) => (
          <button
            key={`${frame.kind}-${frame.id}-${frame.label}`}
            type="button"
            className={`xr-keyframes__item xr-keyframes__item--${frame.kind}`}
            onClick={() => onJump(frame.id)}
          >
            {ICONS[frame.kind]}
            {frame.label}
          </button>
        ))}
      </div>
      <button
        type="button"
        className="xr-keyframes__item"
        onClick={() => onJump("xr-timeline-end")}
      >
        <ArrowDownToLine size={12} aria-hidden /> 最新
      </button>
    </nav>
  );
}
