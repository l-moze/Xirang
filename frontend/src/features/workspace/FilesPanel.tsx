// Files 面板：成功终态后按需读取 workspace.zip（ui-design §6.1）。
// - ZIP 索引/解压在 Web Worker；文本预览 ≤ 1 MiB；二进制只显示元数据。
// - HTML/SVG 按纯文本处理，不作为 DOM/资源执行。
// - 路径不存在、任务已回收、产物过期各有独立状态。
// - 运行中/非成功终态不发起任何请求（面板层直接禁用，见 ContextPanel）。

import { useCallback, useEffect, useRef, useState } from "react";
import { ChevronRight, Download, FileIcon, FileWarning, FolderClosed, FolderOpen } from "lucide-react";
import { downloadArtifact } from "../../xirang-api/client";
import { XirangApiError } from "../../xirang-api/errors";
import { Button, Spinner } from "../../design-system/components";
import { formatBytes } from "../../domain/format";
import {
  buildFileTree,
  extensionOf,
  isHtmlLike,
  looksBinary,
  ZipArchiveClient,
  type FileTreeNode,
  type ZipIndexEntry,
} from "./zipClient";
import { EditorPane } from "./EditorPane";

type LoadState =
  | { phase: "idle" }
  | { phase: "loading" }
  | { phase: "error"; message: string; expired: boolean }
  | { phase: "ready"; entries: ZipIndexEntry[]; blob: Blob };

type FileState =
  | { phase: "none" }
  | { phase: "loading"; path: string }
  | { phase: "error"; path: string; message: string }
  | {
      phase: "ready";
      path: string;
      kind: "text" | "binary" | "too-large";
      text?: string;
      size: number;
      previewTruncated?: boolean;
    };

const MONACO_LANG: Record<string, string> = {
  py: "python",
  js: "javascript",
  jsx: "javascript",
  ts: "typescript",
  tsx: "typescript",
  json: "json",
  md: "markdown",
  css: "css",
  html: "html",
  svg: "xml",
  xml: "xml",
  yml: "yaml",
  yaml: "yaml",
  sh: "shell",
  sql: "sql",
  rs: "rust",
  go: "go",
  java: "java",
  c: "c",
  h: "c",
  cpp: "cpp",
  toml: "ini",
  ini: "ini",
};

function TreeNode({
  node,
  depth,
  activePath,
  onSelect,
}: {
  node: FileTreeNode;
  depth: number;
  activePath: string | null;
  onSelect(path: string): void;
}) {
  const [open, setOpen] = useState(depth < 2);
  if (node.isDir) {
    return (
      <li>
        <button
          type="button"
          className="xr-tree__row"
          style={{ paddingLeft: 8 + depth * 14 }}
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <ChevronRight
            size={13}
            aria-hidden
            style={{
              transform: open ? "rotate(90deg)" : undefined,
              transition: "transform var(--xr-motion-fast)",
            }}
          />
          {open ? <FolderOpen size={14} aria-hidden /> : <FolderClosed size={14} aria-hidden />}
          <span className="xr-tree__name">{node.name}</span>
        </button>
        {open && (
          <ul className="xr-tree__children">
            {node.children.map((child) => (
              <TreeNode
                key={child.path}
                node={child}
                depth={depth + 1}
                activePath={activePath}
                onSelect={onSelect}
              />
            ))}
          </ul>
        )}
      </li>
    );
  }
  return (
    <li>
      <button
        type="button"
        className={
          node.path === activePath ? "xr-tree__row xr-tree__row--active" : "xr-tree__row"
        }
        style={{ paddingLeft: 8 + depth * 14 + 17 }}
        onClick={() => onSelect(node.path)}
        title={node.path}
      >
        <FileIcon size={14} aria-hidden />
        <span className="xr-tree__name">{node.name}</span>
        <span className="xr-tree__size">{formatBytes(node.size)}</span>
      </button>
    </li>
  );
}

export function FilesPanel({
  taskId,
  initialPath,
  onConsumedInitialPath,
}: {
  taskId: string;
  initialPath: string | null;
  onConsumedInitialPath(): void;
}) {
  const [state, setState] = useState<LoadState>({ phase: "idle" });
  const [file, setFile] = useState<FileState>({ phase: "none" });
  const clientRef = useRef<ZipArchiveClient | null>(null);
  const blobUrlRef = useRef<string | null>(null);

  const load = useCallback(async () => {
    setState({ phase: "loading" });
    try {
      const artifact = await downloadArtifact(taskId);
      const client = new ZipArchiveClient();
      const previous = clientRef.current;
      clientRef.current = client;
      if (previous) void previous.close();
      try {
        const entries = await client.open(artifact.blob);
        setState({ phase: "ready", entries, blob: artifact.blob });
      } catch (error) {
        void client.close();
        if (clientRef.current === client) clientRef.current = null;
        throw error;
      }
    } catch (error) {
      if (error instanceof XirangApiError && error.code === "invalid_state") {
        setState({
          phase: "error",
          message: "产物已过期或不可下载（默认保留 24 小时）。",
          expired: true,
        });
      } else if (error instanceof XirangApiError && error.code === "task_not_found") {
        setState({
          phase: "error",
          message: "任务不存在或已被后端留存淘汰，产物随之不可达。",
          expired: true,
        });
      } else {
        setState({
          phase: "error",
          message: error instanceof Error ? error.message : "产物下载失败",
          expired: false,
        });
      }
    }
  }, [taskId]);

  useEffect(() => {
    void load();
    return () => {
      const client = clientRef.current;
      clientRef.current = null;
      if (client) void client.close();
      if (blobUrlRef.current) {
        URL.revokeObjectURL(blobUrlRef.current);
        blobUrlRef.current = null;
      }
    };
  }, [load]);

  const selectFile = useCallback(
    async (path: string) => {
      const client = clientRef.current;
      if (!client) return;
      setFile({ phase: "loading", path });
      try {
        const content = await client.readFile(path);
        if (looksBinary(path, content.data)) {
          setFile({ phase: "ready", path, kind: "binary", size: content.size });
          return;
        }
        const text = new TextDecoder("utf-8", { fatal: false }).decode(content.data);
        setFile({
          phase: "ready",
          path,
          kind: "text",
          text,
          size: content.size,
          previewTruncated: content.previewTruncated,
        });
      } catch (error) {
        setFile({
          phase: "error",
          path,
          message: error instanceof Error ? error.message : "读取失败",
        });
      }
    },
    [],
  );

  useEffect(() => {
    if (initialPath && state.phase === "ready") {
      onConsumedInitialPath();
      void selectFile(initialPath);
    }
  }, [initialPath, state, selectFile, onConsumedInitialPath]);

  const downloadZip = useCallback(() => {
    if (state.phase !== "ready") return;
    if (blobUrlRef.current) URL.revokeObjectURL(blobUrlRef.current);
    const url = URL.createObjectURL(state.blob);
    blobUrlRef.current = url;
    const a = document.createElement("a");
    a.href = url;
    a.download = "workspace.zip";
    a.click();
  }, [state]);

  if (state.phase === "loading" || state.phase === "idle") {
    return (
      <div className="xr-panel__loading">
        <Spinner label="正在下载并索引产物 ZIP" />
        <p className="xr-panel__hint">仅建立目录索引，不展开整包。</p>
      </div>
    );
  }
  if (state.phase === "error") {
    return (
      <div className="xr-panel__empty" role="alert">
        <FileWarning size={28} aria-hidden style={{ color: "var(--xr-warn)" }} />
        <p>{state.message}</p>
        {!state.expired && (
          <Button size="sm" onClick={() => void load()}>
            重试
          </Button>
        )}
      </div>
    );
  }

  const tree = buildFileTree(state.entries);
  return (
    <div className="xr-files">
      <div className="xr-files__tree">
        <div className="xr-files__tree-head">
          <span>{state.entries.length} 个文件</span>
          <Button size="sm" variant="ghost" onClick={downloadZip}>
            <Download size={13} aria-hidden /> ZIP
          </Button>
        </div>
        <ul className="xr-tree__children" aria-label="产物文件树">
          {tree.map((node) => (
            <TreeNode
              key={node.path}
              node={node}
              depth={0}
              activePath={file.phase !== "none" ? file.path : null}
              onSelect={(p) => void selectFile(p)}
            />
          ))}
        </ul>
      </div>
      <div className="xr-files__editor">
        {file.phase === "none" && (
          <div className="xr-panel__empty">
            <p className="xr-panel__hint">选择左侧文件查看内容（只读）。</p>
          </div>
        )}
        {file.phase === "loading" && (
          <div className="xr-panel__loading">
            <Spinner label="正在解压文件" />
          </div>
        )}
        {file.phase === "error" && (
          <div className="xr-panel__empty" role="alert">
            <p>{file.message}</p>
          </div>
        )}
        {file.phase === "ready" && file.kind === "binary" && (
          <div className="xr-panel__empty">
            <p className="xr-panel__empty-title">{file.path}</p>
            <p className="xr-panel__hint">
              二进制文件（{formatBytes(file.size)}），不提供预览；可下载 ZIP 后在本地查看。
            </p>
          </div>
        )}
        {file.phase === "ready" && file.kind === "text" && (
          <>
            <div className="xr-files__editor-head">
              <span className="xr-files__editor-path" title={file.path}>
                {file.path}
              </span>
              <span className="xr-panel__hint">
                只读 · {formatBytes(file.size)}
                {isHtmlLike(file.path) ? " · 按纯文本显示（不执行）" : ""}
                {file.previewTruncated ? " · 超过 1 MiB，仅预览前 1 MiB" : ""}
              </span>
            </div>
            <div className="xr-files__editor-body">
              <EditorPane
                path={file.path}
                text={file.text ?? ""}
                language={MONACO_LANG[extensionOf(file.path)] ?? "plaintext"}
              />
            </div>
          </>
        )}
      </div>
    </div>
  );
}
