// 创建任务表单：指令 + 互斥的三种工作区来源。
// 提交语义、错误分流与 Idempotency-Key 见 useCreateTask。

import { useId, useRef, useState, type FormEvent, type ReactNode } from "react";
import { AlertTriangle, ArrowRight, FileUp, GitBranch, Info, Loader2, Square } from "lucide-react";
import { Button, SegmentedControl } from "../../design-system/components";
import { formatBytes } from "../../domain/format";
import {
  emptyForm,
  type CreateFormValue,
  type CreateTaskController,
  type SourceKind,
} from "./useCreateTask";

const SOURCE_OPTIONS: { value: SourceKind; label: string; icon: ReactNode }[] = [
  { value: "empty", label: "空工作区", icon: <Square size={14} aria-hidden /> },
  { value: "zip", label: "上传 ZIP", icon: <FileUp size={14} aria-hidden /> },
  { value: "git", label: "公开 Git", icon: <GitBranch size={14} aria-hidden /> },
];

const EXAMPLES = [
  "在空工作区创建 fizzbuzz.py，实现 1–100 的 FizzBuzz，并用 python 运行验证输出。",
  "检查工作区中的 Python 项目，修复 pytest 失败的用例，不要修改测试文件。",
  "统计工作区里各类源码文件的行数，把结果写入 REPORT.md。",
];

export function CreateTaskForm({
  controller,
  onCreated,
  initialTask,
  autoFocus = false,
}: {
  controller: CreateTaskController;
  onCreated(taskId: string, form: CreateFormValue): void;
  initialTask?: string;
  autoFocus?: boolean;
}) {
  const [form, setForm] = useState<CreateFormValue>(() => emptyForm(initialTask ?? ""));
  const fileInputRef = useRef<HTMLInputElement>(null);
  const taskFieldId = useId();
  const gitUrlId = useId();
  const gitRefId = useId();
  const gitDepthId = useId();
  const submitting = controller.state.phase === "submitting";
  const error = controller.state.phase === "error" ? controller.state.error : null;

  const patch = (next: Partial<CreateFormValue>) => {
    if (error) controller.clearError();
    setForm((current) => ({ ...current, ...next }));
  };

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const created = await controller.submit(form);
    if (created) onCreated(created.task_id, form);
  };

  return (
    <form className="xr-card xr-create" onSubmit={(event) => void submit(event)} noValidate>
      <div>
        <label className="xr-label" htmlFor={taskFieldId}>
          任务指令
        </label>
        <textarea
          id={taskFieldId}
          className="xr-textarea"
          value={form.task}
          autoFocus={autoFocus}
          rows={4}
          placeholder="用自然语言描述要完成的任务，例如：修复 src/pricing.py 里的折扣计算并让 pytest 通过。"
          onChange={(event) => patch({ task: event.target.value })}
          aria-describedby={`${taskFieldId}-hint`}
        />
        <p className="xr-field-hint" id={`${taskFieldId}-hint`}>
          Agent 会在隔离沙箱中自主执行；本版本不支持中途追加指令或人工接管。
        </p>
      </div>

      <div>
        <span className="xr-label" id="xr-source-label">
          工作区来源（三选一）
        </span>
        <SegmentedControl<SourceKind>
          ariaLabel="工作区来源"
          value={form.kind}
          options={SOURCE_OPTIONS}
          onChange={(kind) => patch({ kind })}
        />
        {form.kind === "empty" && (
          <p className="xr-field-hint">Agent 从空 /workspace 开始，自行创建所需文件。</p>
        )}
        {form.kind === "zip" && (
          <div className="xr-source-body">
            <input
              ref={fileInputRef}
              type="file"
              accept=".zip,application/zip"
              className="xr-visually-hidden"
              id="xr-zip-input"
              onChange={(event) => patch({ zipFile: event.target.files?.[0] ?? null })}
            />
            <div className="xr-filepick">
              <Button type="button" onClick={() => fileInputRef.current?.click()}>
                <FileUp size={15} aria-hidden /> 选择 ZIP 文件
              </Button>
              <span className="xr-filepick__name">
                {form.zipFile
                  ? `${form.zipFile.name} · ${formatBytes(form.zipFile.size)}`
                  : "尚未选择文件"}
              </span>
            </div>
            <p className="xr-field-hint">
              最大 20 MiB，解包后不超过 100 MiB / 10,000 个文件；平台会做路径越界与符号链接校验。
            </p>
          </div>
        )}
        {form.kind === "git" && (
          <div className="xr-source-body">
            <div className="xr-grid-2">
              <div>
                <label className="xr-label" htmlFor={gitUrlId}>
                  仓库地址
                </label>
                <input
                  id={gitUrlId}
                  className="xr-input"
                  inputMode="url"
                  placeholder="https://github.com/owner/repo.git"
                  value={form.gitUrl}
                  onChange={(event) => patch({ gitUrl: event.target.value })}
                />
              </div>
              <div className="xr-grid-2">
                <div>
                  <label className="xr-label" htmlFor={gitRefId}>
                    ref（可选）
                  </label>
                  <input
                    id={gitRefId}
                    className="xr-input"
                    placeholder="分支 / 标签 / 完整 commit"
                    value={form.gitRef}
                    onChange={(event) => patch({ gitRef: event.target.value })}
                  />
                </div>
                <div>
                  <label className="xr-label" htmlFor={gitDepthId}>
                    depth
                  </label>
                  <input
                    id={gitDepthId}
                    className="xr-input"
                    inputMode="numeric"
                    value={form.gitDepth}
                    onChange={(event) => patch({ gitDepth: event.target.value })}
                  />
                </div>
              </div>
            </div>
            <p className="xr-field-hint">
              <Info size={12} aria-hidden /> 第一版只支持<strong>公开、匿名、HTTPS</strong>来源，
              且主机须在部署 allowlist 内。clone 由独立 fetch 沙箱经受控出口完成，
              主任务沙箱始终无网络。未配置合格出口的部署会明确报告该能力不可用。
            </p>
          </div>
        )}
      </div>

      {error && (
        <div
          className={
            error.kind === "capability" ? "xr-note xr-note--warn" : "xr-note xr-note--bad"
          }
          role="alert"
        >
          <AlertTriangle size={14} aria-hidden />
          <span>{error.message}</span>
        </div>
      )}

      <div className="xr-create__footer">
        <Button type="submit" variant="primary" disabled={submitting}>
          {submitting ? (
            <>
              <Loader2 size={15} aria-hidden className="xr-spin" /> 正在创建…
            </>
          ) : (
            <>
              创建任务 <ArrowRight size={15} aria-hidden />
            </>
          )}
        </Button>
        {controller.idempotencyKey && error && (
          <span className="xr-field-hint">
            重试将复用同一 Idempotency-Key，不会重复入队。
          </span>
        )}
      </div>

      {form.task.trim().length === 0 && (
        <div className="xr-examples">
          <span className="xr-examples__label">示例任务</span>
          {EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              className="xr-examples__item"
              onClick={() => patch({ task: example })}
            >
              {example}
            </button>
          ))}
        </div>
      )}
    </form>
  );
}
