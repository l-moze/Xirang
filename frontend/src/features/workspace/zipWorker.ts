/// <reference lib="webworker" />
// artifact ZIP Worker：先读中央目录建立索引，按需解压单文件。
// 绝不一次性解压整包（服务端 100 MiB 上限 ≠ 浏览器应全量展开）。
// 路径做越界校验；HTML/SVG 只按文本返回，是否执行由面板层禁止。

import { inflateSync } from "fflate";

export interface ZipEntryMeta {
  path: string;
  size: number;
  compressedSize: number;
  /** 本地头数据区偏移（解压用）。 */
  dataOffset: number;
  method: number;
}

interface OpenRequest {
  type: "open";
  id: number;
  buffer: ArrayBuffer;
}
interface ReadRequest {
  type: "read";
  id: number;
  path: string;
}
interface CloseRequest {
  type: "close";
  id: number;
}
type Request = OpenRequest | ReadRequest | CloseRequest;

const CDIR_SIG = 0x02014b50;
const LOCAL_SIG = 0x04034b50;

let entries = new Map<string, ZipEntryMeta>();
let archive: Uint8Array | null = null;

function fail(id: number, message: string): void {
  postMessage({ type: "error", id, message });
}

function normalizePath(raw: string): string | null {
  // 防御性越界校验（后端导出已规范，浏览器侧不信任输入）。
  const path = raw.replace(/\\/g, "/").replace(/^\/+/, "");
  const parts = path.split("/").filter((p) => p.length > 0);
  if (parts.some((p) => p === "..")) return null;
  return parts.join("/");
}

function indexArchive(data: Uint8Array): ZipEntryMeta[] {
  // 从尾部扫描 EOCD（允许 64 KiB 注释）。
  const min = Math.max(0, data.length - 22 - 65_536);
  let eocd = -1;
  for (let i = data.length - 22; i >= min; i -= 1) {
    if (
      data[i] === 0x50 &&
      data[i + 1] === 0x4b &&
      data[i + 2] === 0x05 &&
      data[i + 3] === 0x06
    ) {
      eocd = i;
      break;
    }
  }
  if (eocd === -1) throw new Error("未找到 ZIP 中央目录（文件可能损坏）");
  const view = new DataView(data.buffer, data.byteOffset, data.byteLength);
  const count = view.getUint16(eocd + 10, true);
  let offset = view.getUint32(eocd + 16, true);
  const metas: ZipEntryMeta[] = [];
  for (let i = 0; i < count; i += 1) {
    if (view.getUint32(offset, true) !== CDIR_SIG) {
      throw new Error("ZIP 中央目录签名不符（文件可能损坏）");
    }
    const method = view.getUint16(offset + 10, true);
    const compressedSize = view.getUint32(offset + 20, true);
    const size = view.getUint32(offset + 24, true);
    const nameLen = view.getUint16(offset + 28, true);
    const extraLen = view.getUint16(offset + 30, true);
    const commentLen = view.getUint16(offset + 32, true);
    const localOffset = view.getUint32(offset + 42, true);
    const rawName = new TextDecoder().decode(
      data.subarray(offset + 46, offset + 46 + nameLen),
    );
    const path = normalizePath(rawName);
    if (path !== null && !rawName.endsWith("/")) {
      // 读本地头以定位数据区。
      if (view.getUint32(localOffset, true) !== LOCAL_SIG) {
        throw new Error(`ZIP 本地头签名不符: ${path}`);
      }
      const localNameLen = view.getUint16(localOffset + 26, true);
      const localExtraLen = view.getUint16(localOffset + 28, true);
      const dataOffset = localOffset + 30 + localNameLen + localExtraLen;
      metas.push({ path, size, compressedSize, dataOffset, method });
    }
    offset += 46 + nameLen + extraLen + commentLen;
  }
  return metas;
}

function extract(entry: ZipEntryMeta): Uint8Array {
  if (!archive) throw new Error("ZIP 未打开");
  const slice = archive.subarray(entry.dataOffset, entry.dataOffset + entry.compressedSize);
  if (entry.method === 0) return slice.slice();
  if (entry.method === 8) return inflateSync(slice);
  throw new Error(`不支持的压缩方式（method=${entry.method}）: ${entry.path}`);
}

self.onmessage = (message: MessageEvent<Request>) => {
  const req = message.data;
  try {
    if (req.type === "open") {
      archive = new Uint8Array(req.buffer);
      const metas = indexArchive(archive);
      entries = new Map(metas.map((m) => [m.path, m]));
      postMessage({
        type: "opened",
        id: req.id,
        entries: metas.map(({ path, size, compressedSize }) => ({
          path,
          size,
          compressedSize,
        })),
      });
      return;
    }
    if (req.type === "read") {
      const entry = entries.get(req.path);
      if (!entry) {
        fail(req.id, `文件不存在: ${req.path}`);
        return;
      }
      const full = extract(entry);
      // 文本预览默认上限 1 MiB：只回传前缀与总大小，面板据此提示。
      const PREVIEW_CAP = 1024 * 1024;
      const view = full.length > PREVIEW_CAP ? full.subarray(0, PREVIEW_CAP) : full;
      const copy = view.slice(); // 独立 buffer，供零拷贝 transfer
      postMessage(
        {
          type: "file",
          id: req.id,
          path: req.path,
          data: copy,
          size: entry.size,
          previewTruncated: full.length > PREVIEW_CAP,
        },
        [copy.buffer],
      );
      return;
    }
    if (req.type === "close") {
      archive = null;
      entries = new Map();
      postMessage({ type: "closed", id: req.id });
      return;
    }
  } catch (error) {
    fail(req.id, error instanceof Error ? error.message : String(error));
  }
};

export {};
