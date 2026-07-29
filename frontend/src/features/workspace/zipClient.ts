// ZIP Worker 主线程 RPC 封装：open/read/close，请求超时与取消。

export interface ZipIndexEntry {
  path: string;
  size: number;
  compressedSize: number;
}

export interface ZipFileContent {
  path: string;
  data: Uint8Array;
  size: number;
  previewTruncated: boolean;
}

interface Pending {
  resolve(value: never): void;
  reject(error: Error): void;
  timer: ReturnType<typeof setTimeout>;
}

export interface ZipArchiveClientOptions {
  /** 单次 Worker RPC 上限；避免 Worker 丢帧后界面永久等待。 */
  requestTimeoutMs?: number;
  /** 测试注入点；生产环境始终使用模块 Worker。 */
  workerFactory?: () => Worker;
}

type ClientState = "active" | "closing" | "closed" | "failed";

const DEFAULT_REQUEST_TIMEOUT_MS = 15_000;

export class ZipArchiveClient {
  private worker: Worker;
  private seq = 0;
  private pending = new Map<number, Pending>();
  private state: ClientState = "active";
  private readonly requestTimeoutMs: number;

  constructor(options: ZipArchiveClientOptions = {}) {
    this.requestTimeoutMs = options.requestTimeoutMs ?? DEFAULT_REQUEST_TIMEOUT_MS;
    if (!Number.isFinite(this.requestTimeoutMs) || this.requestTimeoutMs <= 0) {
      throw new Error("ZIP Worker 请求超时必须为正数");
    }
    this.worker = options.workerFactory?.() ?? new Worker(new URL("./zipWorker.ts", import.meta.url), {
      type: "module",
    });
    this.worker.onmessage = (event: MessageEvent) => {
      const msg = event.data as {
        id: number;
        type: string;
        message?: string;
        [key: string]: unknown;
      };
      const slot = this.pending.get(msg.id);
      if (!slot) return;
      clearTimeout(slot.timer);
      this.pending.delete(msg.id);
      if (msg.type === "error") {
        slot.reject(new Error(msg.message ?? "ZIP 处理失败"));
      } else {
        slot.resolve(msg as never);
      }
    };
    this.worker.onerror = (event) => {
      this.state = "failed";
      this.rejectAll(new Error(`ZIP Worker 崩溃: ${event.message}`));
      this.worker.terminate();
    };
  }

  private rejectAll(error: Error): void {
    for (const slot of this.pending.values()) {
      clearTimeout(slot.timer);
      slot.reject(error);
    }
    this.pending.clear();
  }

  private call<T>(
    payload: Record<string, unknown>,
    transfer?: Transferable[],
    allowClosing = false,
  ): Promise<T> {
    if (this.state !== "active" && !(allowClosing && this.state === "closing")) {
      return Promise.reject(new Error(
        this.state === "failed" ? "ZIP Worker 已崩溃" : "ZIP 客户端已关闭",
      ));
    }
    const id = ++this.seq;
    return new Promise<T>((resolve, reject) => {
      const timer = setTimeout(() => {
        this.pending.delete(id);
        reject(new Error(`ZIP Worker 请求超时（${this.requestTimeoutMs} ms）`));
      }, this.requestTimeoutMs);
      this.pending.set(id, { resolve: resolve as never, reject, timer });
      try {
        this.worker.postMessage({ ...payload, id }, transfer ?? []);
      } catch (cause) {
        clearTimeout(timer);
        this.pending.delete(id);
        reject(new Error("无法向 ZIP Worker 发送请求", { cause }));
      }
    });
  }

  async open(blob: Blob): Promise<ZipIndexEntry[]> {
    const buffer = await blob.arrayBuffer();
    const result = await this.call<{ entries: ZipIndexEntry[] }>(
      { type: "open", buffer },
      [buffer],
    );
    return result.entries;
  }

  async readFile(path: string): Promise<ZipFileContent> {
    return this.call<ZipFileContent>({ type: "read", path });
  }

  async close(): Promise<void> {
    if (this.state === "closed") return;
    if (this.state === "failed") {
      this.state = "closed";
      return;
    }
    this.state = "closing";
    try {
      await this.call({ type: "close" }, undefined, true);
    } finally {
      this.state = "closed";
      this.worker.terminate();
      this.rejectAll(new Error("ZIP 客户端已关闭"));
    }
  }
}

const TEXT_EXTENSIONS = new Set([
  "txt", "md", "markdown", "json", "jsonl", "py", "js", "jsx", "ts", "tsx", "css",
  "scss", "less", "html", "htm", "svg", "xml", "yml", "yaml", "toml", "ini", "cfg",
  "sh", "bash", "zsh", "fish", "c", "h", "cpp", "hpp", "cc", "rs", "go", "java",
  "kt", "rb", "php", "sql", "csv", "tsv", "env", "gitignore", "dockerignore",
  "editorconfig", "lock", "log", "diff", "patch", "vue", "svelte",
]);

export function extensionOf(path: string): string {
  const name = path.split("/").pop() ?? "";
  const dot = name.lastIndexOf(".");
  if (dot <= 0) return "";
  return name.slice(dot + 1).toLowerCase();
}

/** 不可信内容判定：扩展名 + 内容嗅探（前 8 KiB 含 NUL 视为二进制）。 */
export function looksBinary(path: string, prefix: Uint8Array): boolean {
  if (TEXT_EXTENSIONS.has(extensionOf(path))) return false;
  const sniff = prefix.subarray(0, 8192);
  for (let i = 0; i < sniff.length; i += 1) {
    if (sniff[i] === 0) return true;
  }
  return false;
}

/** HTML/SVG 只允许按纯文本预览，绝不作为 DOM/资源执行。 */
export function isHtmlLike(path: string): boolean {
  const ext = extensionOf(path);
  return ext === "html" || ext === "htm" || ext === "svg" || ext === "xml" || ext === "xhtml";
}

export interface FileTreeNode {
  name: string;
  path: string;
  isDir: boolean;
  size: number;
  children: FileTreeNode[];
}

export function buildFileTree(entries: ZipIndexEntry[]): FileTreeNode[] {
  const roots: FileTreeNode[] = [];
  const dirMap = new Map<string, FileTreeNode>();
  const ensureDir = (path: string): FileTreeNode => {
    const existing = dirMap.get(path);
    if (existing) return existing;
    const name = path.split("/").pop() ?? path;
    const node: FileTreeNode = { name, path, isDir: true, size: 0, children: [] };
    dirMap.set(path, node);
    const parentPath = path.includes("/") ? path.slice(0, path.lastIndexOf("/")) : "";
    if (parentPath) ensureDir(parentPath).children.push(node);
    else roots.push(node);
    return node;
  };
  for (const entry of entries) {
    const parts = entry.path.split("/");
    if (parts.length > 1) ensureDir(parts.slice(0, -1).join("/"));
    const node: FileTreeNode = {
      name: parts[parts.length - 1],
      path: entry.path,
      isDir: false,
      size: entry.size,
      children: [],
    };
    if (parts.length > 1) dirMap.get(parts.slice(0, -1).join("/"))!.children.push(node);
    else roots.push(node);
  }
  const sortNodes = (nodes: FileTreeNode[]) => {
    nodes.sort((a, b) =>
      a.isDir === b.isDir ? a.name.localeCompare(b.name) : a.isDir ? -1 : 1,
    );
    nodes.forEach((n) => sortNodes(n.children));
  };
  sortNodes(roots);
  return roots;
}
