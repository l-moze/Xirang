// Adapter 错误领域模型：把后端错误 code 映射为可判别领域错误（ui-design §4.3）。
// 组件据此分流，不解析 HTTP 细节。

export const API_ERROR_CODES = [
  "invalid_request",
  "task_not_found",
  "invalid_state",
  "queue_full",
  "internal_error",
  "workspace_source_unavailable",
] as const;
export type ApiErrorCode = (typeof API_ERROR_CODES)[number];

export class XirangApiError extends Error {
  readonly code: ApiErrorCode;
  readonly httpStatus: number;

  constructor(code: ApiErrorCode, message: string, httpStatus: number) {
    super(message);
    this.name = "XirangApiError";
    this.code = code;
    this.httpStatus = httpStatus;
  }

  /** task_not_found 的两种语义：后端目前共用一条文案，统一视为“不存在或已淘汰”。 */
  get isNotFoundOrEvicted(): boolean {
    return this.code === "task_not_found";
  }
}

/** 网络不可达、响应非 JSON 或 schema 不符等非协议错误。 */
export class XirangTransportError extends Error {
  constructor(message: string, options?: { cause?: unknown }) {
    super(message, options);
    this.name = "XirangTransportError";
  }
}

interface ErrorBody {
  error?: { code?: unknown; message?: unknown };
}

export async function parseErrorResponse(response: Response): Promise<never> {
  let body: ErrorBody | null = null;
  try {
    body = (await response.json()) as ErrorBody;
  } catch {
    throw new XirangTransportError(`HTTP ${response.status}，且错误响应不是 JSON`);
  }
  const code = body?.error?.code;
  const message = body?.error?.message;
  if (typeof code === "string" && (API_ERROR_CODES as readonly string[]).includes(code)) {
    throw new XirangApiError(
      code as ApiErrorCode,
      typeof message === "string" ? message : "（后端未提供错误详情）",
      response.status,
    );
  }
  throw new XirangTransportError(`HTTP ${response.status}，未知错误结构`);
}
