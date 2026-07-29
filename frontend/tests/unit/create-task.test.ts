import { describe, expect, it } from "vitest";
import { emptyForm, toSource, validate } from "../../src/features/task-create/useCreateTask";

describe("任务创建输入", () => {
  it("要求非空任务指令", () => {
    expect(validate(emptyForm())).toBe("请填写任务指令。");
    expect(validate(emptyForm("运行 pytest 并修复失败用例"))).toBeNull();
  });

  it("校验 ZIP 必填与 20 MiB 上限", () => {
    const missing = { ...emptyForm("检查项目"), kind: "zip" as const };
    expect(validate(missing)).toBe("请选择要上传的工作区 ZIP。");

    const oversized = new File([new Uint8Array(20 * 1024 * 1024 + 1)], "workspace.zip", {
      type: "application/zip",
    });
    expect(validate({ ...missing, zipFile: oversized })).toBe("工作区 ZIP 超过 20 MiB 上限。");
  });

  it("Git 来源只接受匿名 HTTPS、默认端口和 1–50 depth", () => {
    const base = {
      ...emptyForm("检查公开仓库"),
      kind: "git" as const,
      gitUrl: "https://github.com/example/project.git",
    };
    expect(validate(base)).toBeNull();
    expect(validate({ ...base, gitUrl: "http://github.com/example/project.git" })).toContain(
      "https://",
    );
    expect(validate({ ...base, gitUrl: "https://user:secret@example.com/project.git" })).toContain(
      "用户名或口令",
    );
    expect(validate({ ...base, gitDepth: "51" })).toContain("1–50");
  });

  it("将 Git 表单转换为后端 workspace_source 形状", () => {
    const source = toSource({
      ...emptyForm("检查公开仓库"),
      kind: "git",
      gitUrl: " https://github.com/example/project.git ",
      gitRef: " main ",
      gitDepth: "5",
    });
    expect(source).toEqual({
      kind: "git",
      url: "https://github.com/example/project.git",
      ref: "main",
      depth: 5,
    });
  });
});
