// Monaco 内层（独立 chunk）：worker 环境配置 + 只读实例。

import { useEffect, useRef } from "react";
import * as monaco from "monaco-editor/esm/vs/editor/editor.api";
import editorWorker from "monaco-editor/esm/vs/editor/editor.worker?worker";
import type { EditorPaneProps } from "./EditorPane";

self.MonacoEnvironment = {
  getWorker: () => new editorWorker(),
};

export default function MonacoInner({ text, language }: EditorPaneProps) {
  const hostRef = useRef<HTMLDivElement>(null);
  const editorRef = useRef<monaco.editor.IStandaloneCodeEditor | null>(null);

  useEffect(() => {
    if (!hostRef.current) return;
    const editor = monaco.editor.create(hostRef.current, {
      value: text,
      language,
      readOnly: true,
      readOnlyMessage: { value: "产物只读（不可编辑）" },
      minimap: { enabled: false },
      scrollBeyondLastLine: false,
      wordWrap: "off",
      fontSize: 12.5,
      lineNumbers: "on",
      renderWhitespace: "none",
      automaticLayout: true,
      scrollbar: { verticalScrollbarSize: 10, horizontalScrollbarSize: 10 },
    });
    editorRef.current = editor;
    return () => {
      editor.dispose();
      editorRef.current = null;
    };
    // 每个文件一个 model：路径变化时整体重建，避免残留。
  }, [text, language]);

  return <div ref={hostRef} style={{ height: "100%", minHeight: 320 }} aria-label="文件内容（只读）" />;
}
