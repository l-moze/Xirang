// Monaco 只读编辑器（懒加载）。首批冻结：Editor 默认只读；
// 可编辑工作区是未获批的新能力，不得通过前端绕过 Agent。

import { lazy, Suspense, useEffect } from "react";
import { Spinner } from "../../design-system/components";

const MonacoInner = lazy(() => import("./MonacoInner"));

export interface EditorPaneProps {
  path: string;
  text: string;
  language: string;
}

export function EditorPane(props: EditorPaneProps) {
  return (
    <Suspense
      fallback={
        <div className="xr-panel__loading">
          <Spinner label="正在加载编辑器" />
        </div>
      }
    >
      <MonacoInner {...props} />
    </Suspense>
  );
}

export function useEditorCleanup(ref: { current: unknown }) {
  useEffect(() => {
    const current = ref.current;
    return () => {
      void current;
    };
  }, [ref]);
}
