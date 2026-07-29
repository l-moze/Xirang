// fetch-stream SSE 客户端（ui-design §4.2：不使用原生 EventSource）。
// 原生 EventSource 无法设置 Last-Event-ID 请求头，且只会上报“最后收到”
// 而非“最后已验证应用”的 ID；这里自行控制 header 与重连位点。

export interface SseFrame {
  /** 服务端 event_id（帧 id 字段）；心跳帧为 null。 */
  id: number | null;
  /** 事件类型（event 字段），缺省为 "message"。 */
  event: string;
  /** data 字段原文（可能多行拼接）。 */
  data: string;
  /** 注释帧（`: heartbeat`）。 */
  isComment: boolean;
}

export interface SseStreamHandlers {
  onFrame(frame: SseFrame): void;
}

export class SseHttpError extends Error {
  readonly status: number;
  readonly body: string;
  constructor(status: number, body: string) {
    super(`SSE 请求返回 HTTP ${status}`);
    this.name = "SseHttpError";
    this.status = status;
    this.body = body;
  }
}

/** 解析一段文本缓冲区中的完整 SSE 帧；返回剩余未消费部分。 */
export function parseSseBuffer(
  buffer: string,
  onFrame: (frame: SseFrame) => void,
): string {
  // 帧以空行分隔；兼容 \r\n。
  let rest = buffer;
  for (;;) {
    const match = /\r?\n\r?\n/.exec(rest);
    if (!match) break;
    const rawFrame = rest.slice(0, match.index);
    rest = rest.slice(match.index + match[0].length);
    dispatchFrame(rawFrame, onFrame);
  }
  return rest;
}

function dispatchFrame(raw: string, onFrame: (frame: SseFrame) => void): void {
  let id: string | null = null;
  let event = "message";
  const dataLines: string[] = [];
  let isComment = false;
  let hasField = false;
  for (const line of raw.split(/\r?\n/)) {
    if (line.startsWith(":")) {
      isComment = true;
      continue;
    }
    const colon = line.indexOf(":");
    if (colon === -1) continue;
    const field = line.slice(0, colon);
    const value = line.slice(colon + 1).replace(/^ /, "");
    hasField = true;
    if (field === "id") id = value;
    else if (field === "event") event = value;
    else if (field === "data") dataLines.push(value);
  }
  if (isComment && !hasField) {
    onFrame({ id: null, event: "message", data: "", isComment: true });
    return;
  }
  if (!hasField) return;
  const parsedId = id === null ? null : Number.parseInt(id, 10);
  onFrame({
    id: parsedId !== null && Number.isFinite(parsedId) ? parsedId : null,
    event,
    data: dataLines.join("\n"),
    isComment: false,
  });
}

export interface StreamSseOptions {
  taskId: string;
  /** 最后已验证应用的 event ID；首次连接传 null。 */
  lastEventId: number | null;
  signal: AbortSignal;
  onFrame(frame: SseFrame): void;
}

/**
 * 建立一次 SSE 连接并消费到结束/中止。
 * resolve 表示流正常结束（服务端关闭）；reject 表示 HTTP 错误或网络失败。
 */
export async function streamSseOnce(options: StreamSseOptions): Promise<void> {
  const headers: Record<string, string> = { Accept: "text/event-stream" };
  if (options.lastEventId !== null) {
    headers["Last-Event-ID"] = String(options.lastEventId);
  }
  let response: Response;
  try {
    response = await fetch(`/tasks/${encodeURIComponent(options.taskId)}/events`, {
      headers,
      signal: options.signal,
    });
  } catch (cause) {
    if (options.signal.aborted) return;
    throw cause;
  }
  if (!response.ok || response.body === null) {
    const body = await response.text().catch(() => "");
    throw new SseHttpError(response.status, body);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      buffer = parseSseBuffer(buffer, options.onFrame);
    }
    buffer += decoder.decode();
    parseSseBuffer(buffer, options.onFrame);
  } catch (cause) {
    if (options.signal.aborted) return;
    throw cause;
  }
}
