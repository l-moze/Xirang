// 状态/终止原因/观察状态的用户可读文案（单一权威位置，其他处引用不另写）。

import type {
  ObservationStatus,
  TaskStatus,
  TerminationReason,
} from "../xirang-api/types";

export const STATUS_TEXT: Record<TaskStatus, string> = {
  pending: "排队中",
  running: "运行中",
  succeeded: "已成功",
  failed: "已失败",
  limit_exceeded: "超出预算",
  cancelled: "已取消",
};

export const STATUS_TONE: Record<TaskStatus, "neutral" | "active" | "ok" | "bad" | "warn"> = {
  pending: "neutral",
  running: "active",
  succeeded: "ok",
  failed: "bad",
  limit_exceeded: "warn",
  cancelled: "neutral",
};

export const TERMINATION_TEXT: Record<TerminationReason, string> = {
  agent_finish: "Agent 声明完成",
  iteration_budget: "迭代预算耗尽",
  token_budget: "Token 预算耗尽",
  time_budget: "时间预算耗尽",
  dead_loop: "检测到死循环，平台熔断",
  cancelled_by_user: "用户取消",
  llm_error: "模型服务错误",
  provider_protocol_error: "供应商协议错误",
  sandbox_error: "沙箱错误",
  workspace_error: "工作区错误",
  cleanup_error: "清理错误",
  internal_error: "平台内部错误",
};

/** 失败/限额类终止原因的用户可理解说明与真实下一步动作。 */
export const TERMINATION_GUIDANCE: Partial<
  Record<TerminationReason, { problem: string; next: string }>
> = {
  llm_error: {
    problem: "模型服务调用失败，平台已安全收口并回收资源。",
    next: "可重试创建相同任务；若持续失败，说明供应商侧不可用，请稍后再试。",
  },
  provider_protocol_error: {
    problem: "模型返回了平台无法解析的工具协议，任务按协议错误收口。",
    next: "可重试；这与模型/供应商兼容性有关，不是您的输入问题。",
  },
  sandbox_error: {
    problem: "执行环境发生错误，平台已回收该任务的沙箱。",
    next: "可重试创建任务；若反复出现，属于平台侧故障。",
  },
  workspace_error: {
    problem: "工作区准备或导出失败。",
    next: "请检查上传的 ZIP 是否合法；Git 来源失败与任务指令无关。",
  },
  cleanup_error: {
    problem: "任务结束后资源清理未完全成功，平台会在后台继续重试回收。",
    next: "您的产物不受影响；无需操作。",
  },
  internal_error: {
    problem: "平台内部错误，任务已安全收口。",
    next: "可重试创建任务；若反复出现，属于平台侧故障。",
  },
  iteration_budget: {
    problem: "Agent 在迭代次数预算内未能完成任务。",
    next: "可尝试把任务拆小、补充更明确的完成条件后重新创建。",
  },
  token_budget: {
    problem: "任务消耗的 token 超出预算。",
    next: "可尝试缩小任务范围或精简工作区后重新创建。",
  },
  time_budget: {
    problem: "任务运行时间超出预算。",
    next: "可尝试把任务拆小后重新创建。",
  },
  dead_loop: {
    problem: "Agent 连续重复无效命令，平台按死循环保护熔断。",
    next: "可补充更具体的上下文或约束后重新创建。",
  },
};

export const OBSERVATION_TEXT: Record<ObservationStatus, string> = {
  ok: "成功",
  error: "错误",
  timed_out: "超时",
  output_limit_exceeded: "输出超限",
  cancelled: "已取消",
};

export function formatRelativeTime(iso: string, now: number = Date.now()): string {
  const then = Date.parse(iso);
  if (Number.isNaN(then)) return "时间未知";
  const diffSec = Math.max(0, Math.round((now - then) / 1000));
  if (diffSec < 60) return "刚刚";
  const diffMin = Math.floor(diffSec / 60);
  if (diffMin < 60) return `${diffMin} 分钟前`;
  const diffHour = Math.floor(diffMin / 60);
  if (diffHour < 24) return `${diffHour} 小时前`;
  const diffDay = Math.floor(diffHour / 24);
  if (diffDay < 30) return `${diffDay} 天前`;
  return new Date(then).toLocaleDateString("zh-CN");
}

export function formatDuration(ms: number): string {
  if (ms < 1000) return `${ms}ms`;
  const sec = ms / 1000;
  if (sec < 60) return `${sec.toFixed(1)}s`;
  const min = Math.floor(sec / 60);
  const restSec = Math.round(sec % 60);
  return `${min}m${restSec.toString().padStart(2, "0")}s`;
}

export function formatTokens(n: number): string {
  if (n >= 1000) return `${(n / 1000).toFixed(1)}k`;
  return String(n);
}
