// 标杆状态包（ui-design §3.5）：同一视觉系统下的六个必需状态 + 预算耗尽变体。
// 全部使用真实协议形状的事件与快照，经同一套 reducer 生成投影。

import type { ConnectionState } from "../app/store";
import type { TaskProjection } from "../domain/projection";
import { buildProjection, EventBuilder, snapshot, usage } from "./fixtures";

export interface Scenario {
  id: string;
  title: string;
  /** 该状态要证明的体验结果。 */
  intent: string;
  /** first-run 没有任务投影，渲染首页。 */
  kind: "home" | "task";
  build?(): { projection: TaskProjection; connection: ConnectionState };
}

const live = (): ConnectionState => ({
  phase: "live",
  failures: 0,
  polling: false,
  since: Date.now(),
});
const closed = (): ConnectionState => ({
  phase: "closed",
  failures: 0,
  polling: false,
  since: Date.now(),
});

// ---------- 短任务运行中 ----------

function shortRun() {
  const taskId = "1f0c8a2e-6b41-4a7d-9c33-0b6a8e51d2f4";
  const builder = new EventBuilder(taskId);
  builder
    .created("在空工作区实现 FizzBuzz：创建 fizzbuzz.py，输出 1–100 的结果，并运行验证。")
    .started()
    .bash(1, "ls -la", "total 0\ndrwxr-xr-x 2 agent agent 40 Jul 29 09:12 .", {
      usage: usage(1, 1_820, 96, 4_100),
    })
    .bash(
      2,
      "cat > fizzbuzz.py <<'PY'\nfor n in range(1, 101):\n    if n % 15 == 0:\n        print(\"FizzBuzz\")\n    elif n % 3 == 0:\n        print(\"Fizz\")\n    elif n % 5 == 0:\n        print(\"Buzz\")\n    else:\n        print(n)\nPY",
      "",
      { usage: usage(2, 3_640, 271, 9_800) },
    )
    .action(3, "bash", JSON.stringify({ command: "python fizzbuzz.py | head -20" }));
  const snap = snapshot(taskId, "running", {
    usage: usage(3, 5_410, 388, 14_300),
    lastEventId: builder.events.length,
  });
  return {
    projection: buildProjection(taskId, builder.events, snap),
    connection: live(),
  };
}

// ---------- 长轨迹运行中（168 组 / 506 事件） ----------

const MODULES = [
  "billing",
  "catalog",
  "checkout",
  "identity",
  "inventory",
  "notifications",
  "payments",
  "pricing",
  "reporting",
  "shipping",
  "search",
  "telemetry",
];

function longRun() {
  const taskId = "8d2b71c4-5e90-4f18-b6aa-3c07e9f5a1bd";
  const builder = new EventBuilder(taskId);
  builder
    .created(
      "把 services/ 下所有模块里残留的 print 调试输出迁移到标准 logging，" +
        "保持行为不变；每改完一个模块就运行该模块的 pytest 子集验证，全部通过后再提交总结。",
      true,
    )
    .started();

  let promptTokens = 2_100;
  let completionTokens = 140;
  let elapsed = 5_000;
  const total = 168;
  for (let i = 0; i < total; i += 1) {
    const iteration = i + 1;
    const module = MODULES[i % MODULES.length];
    const index = String(Math.floor(i / MODULES.length) + 1).padStart(2, "0");
    const path = `services/${module}/internal/handlers/v2/${module}_handler_${index}.py`;
    promptTokens += 1_450 + (i % 7) * 60;
    completionTokens += 90 + (i % 5) * 12;
    elapsed += 3_400 + (i % 11) * 210;
    const budget = usage(iteration, promptTokens, completionTokens, elapsed);

    if (i === 23) {
      builder.bash(
        iteration,
        `python -m pytest tests/${module}/test_${module}_handler_${index}.py -q`,
        [
          "F.....",
          "=================================== FAILURES ===================================",
          `_____________ test_${module}_handler_emits_structured_log _____________`,
          "",
          `    def test_${module}_handler_emits_structured_log(caplog):`,
          `>       assert "order_id" in caplog.records[0].__dict__`,
          "E       IndexError: list index out of range",
          "",
          `tests/${module}/test_${module}_handler_${index}.py:42: IndexError`,
          "1 failed, 5 passed in 1.94s",
        ].join("\n"),
        { status: "error", exitCode: 1, usage: budget },
      );
      continue;
    }
    if (i === 61) {
      builder.bash(
        iteration,
        `python -m pytest tests/${module} -q --maxfail=1 -p no:cacheprovider --durations=25`,
        "collected 3184 items\n........................................",
        { status: "timed_out", exitCode: null, usage: budget },
      );
      continue;
    }
    if (i === 104) {
      builder.bash(
        iteration,
        `grep -rn "print(" services/ --include=*.py`,
        `${Array.from({ length: 40 }, (_, n) => `services/${module}/legacy/adapters/very/deeply/nested/path/segment_${n}/compat_shim_${n}.py:${n * 7 + 3}:    print("legacy debug marker", payload)`).join("\n")}\n…`,
        { status: "output_limit_exceeded", exitCode: null, truncated: true, usage: budget },
      );
      continue;
    }
    if (i === 149) {
      builder.bash(
        iteration,
        `python - <<'PY'\nimport pathlib, re\nfor p in pathlib.Path("services/${module}").rglob("*.py"):\n    src = p.read_text()\n    p.write_text(re.sub(r"print\\((.*)\\)", r"logger.info(\\1)", src))\nPY`,
        'Traceback (most recent call last):\n  File "<stdin>", line 5, in <module>\nUnicodeDecodeError: \'utf-8\' codec can\'t decode byte 0xff in position 12: invalid start byte',
        { status: "error", exitCode: 1, usage: budget },
      );
      continue;
    }
    const isTest = i % 3 === 2;
    builder.bash(
      iteration,
      isTest
        ? `python -m pytest tests/${module}/test_${module}_handler_${index}.py -q`
        : `python -m tools.migrate_logging --path ${path} --strategy structured --dry-run=false`,
      isTest
        ? `......\n6 passed in 0.${(30 + (i % 60)).toString().padStart(2, "0")}s`
        : `rewrote 3 call sites in ${path}`,
      { usage: budget },
    );
  }

  const snap = snapshot(taskId, "running", {
    usage: usage(total, promptTokens, completionTokens, elapsed),
    lastEventId: builder.events.length,
  });
  return { projection: buildProjection(taskId, builder.events, snap), connection: live() };
}

// ---------- 连接降级 + 工具错误 + 事件缺口 ----------

function degraded(): { projection: TaskProjection; connection: ConnectionState } {
  const taskId = "b47f9d10-2c65-4e8a-8f21-7d5b0c93ae66";
  const builder = new EventBuilder(taskId);
  builder
    .created(
      "在上传的工作区里定位并修复导致 CI 失败的依赖冲突，然后重新运行完整测试套件确认通过。",
      true,
    )
    .started()
    .bash(1, "pip install -r requirements.txt", "Successfully installed 41 packages", {
      usage: usage(1, 2_050, 118, 6_200),
    })
    .bash(
      2,
      "python -m pytest -q",
      "ERROR tests/conftest.py - ImportError: cannot import name 'AsyncClient' from 'httpx'",
      { status: "error", exitCode: 2, usage: usage(2, 4_310, 265, 15_400) },
    );
  // 服务端事件日志裁剪 / 重放缺口：ID 不连续，UI 如实标注而不猜测补齐。
  builder.skipIds(6);
  builder
    .bash(
      3,
      "python -m pip index versions httpx",
      "httpx (0.28.1)\nAvailable versions: 0.28.1, 0.27.2, 0.26.0",
      { usage: usage(3, 6_120, 402, 24_800) },
    )
    .bash(4, "python -m pytest tests/integration -q --timeout=60", "collected 218 items\n....", {
      status: "timed_out",
      exitCode: null,
      usage: usage(4, 8_940, 566, 41_300),
    })
    .action(5, "bash", JSON.stringify({ command: "python -m pytest tests/integration -q -x" }));

  const snap = snapshot(taskId, "running", {
    usage: usage(5, 9_880, 604, 52_100),
    lastEventId: builder.events.length + 6,
  });
  return {
    projection: buildProjection(taskId, builder.events, snap),
    connection: { phase: "degraded", failures: 6, polling: true, since: Date.now() },
  };
}

// ---------- 成功终态 + 可用产物 ----------

function successTerminal() {
  const taskId = "3a5e0d88-91b4-42cf-a0d7-6e2f4b7c9018";
  const builder = new EventBuilder(taskId);
  builder
    .created(
      "统计工作区中各类源码文件的数量与行数，把结果整理成 REPORT.md，并附一张按语言排序的表格。",
      true,
    )
    .started()
    .bash(1, "find . -type f -name '*.py' | wc -l", "126", {
      usage: usage(1, 1_940, 88, 3_900),
    })
    .bash(
      2,
      "cloc . --quiet --csv --out=/tmp/cloc.csv && cat /tmp/cloc.csv",
      "files,language,blank,comment,code\n126,Python,1840,2211,9634\n38,TypeScript,412,308,3901\n12,Markdown,296,0,1442",
      { usage: usage(2, 4_120, 244, 12_600) },
    )
    .bash(3, "python tools/render_report.py --input /tmp/cloc.csv --output REPORT.md", "", {
      usage: usage(3, 6_310, 398, 19_400),
    })
    .bash(4, "head -12 REPORT.md", "# 代码规模报告\n\n| 语言 | 文件 | 代码行 |\n| --- | --- | --- |\n| Python | 126 | 9,634 |", {
      usage: usage(4, 8_020, 470, 24_100),
    })
    .finish(5, "已生成 REPORT.md：统计 176 个源码文件、14,977 行代码，按语言排序的表格已写入报告。")
    .terminal(
      "succeeded",
      "agent_finish",
      "已生成 REPORT.md：统计 176 个源码文件、14,977 行代码，按语言排序的表格已写入报告。",
      usage(5, 8_960, 512, 27_800),
      true,
    );
  const snap = snapshot(taskId, "succeeded", {
    reason: "agent_finish",
    finalMessage:
      "已生成 REPORT.md：统计 176 个源码文件、14,977 行代码，按语言排序的表格已写入报告。",
    usage: usage(5, 8_960, 512, 27_800),
    artifactAvailable: true,
    finishedOffset: 30,
    lastEventId: builder.events.length,
  });
  return { projection: buildProjection(taskId, builder.events, snap), connection: closed() };
}

// ---------- 失败终态 + 真实恢复动作 ----------

function failureTerminal() {
  const taskId = "c9174e63-08da-4b2f-95e1-42a7d6b0fc35";
  const builder = new EventBuilder(taskId);
  builder
    .created("抓取内部接口文档并生成 OpenAPI 规范文件，保存到 openapi.yaml。")
    .started()
    .bash(1, "ls", "", { usage: usage(1, 1_760, 74, 3_200) })
    .bash(
      2,
      "curl -sS https://internal.example.com/docs/api.json -o api.json",
      "curl: (6) Could not resolve host: internal.example.com",
      { status: "error", exitCode: 6, usage: usage(2, 3_480, 190, 8_900) },
    )
    .bash(3, "python -c \"import urllib.request; urllib.request.urlopen('https://internal.example.com')\"", "urllib.error.URLError: <urlopen error [Errno -3] Temporary failure in name resolution>", {
      status: "error",
      exitCode: 1,
      usage: usage(3, 5_210, 322, 15_600),
    })
    .terminal(
      "failed",
      "llm_error",
      null,
      usage(4, 7_050, 401, 26_400),
      false,
    );
  const snap = snapshot(taskId, "failed", {
    reason: "llm_error",
    error: "LLM 调用在重试 3 次后仍失败：上游返回 503 Service Unavailable",
    usage: usage(4, 7_050, 401, 26_400),
    finishedOffset: 27,
    lastEventId: builder.events.length,
  });
  return { projection: buildProjection(taskId, builder.events, snap), connection: closed() };
}

// ---------- 预算耗尽终态 ----------

function limitExceeded() {
  const taskId = "6b3f2a91-77cd-4e05-83b8-9c1d4e6a2f70";
  const builder = new EventBuilder(taskId);
  builder.created("把整个单体仓库重构成微服务架构，并保证所有集成测试通过。", true).started();
  let prompt = 2_400;
  for (let i = 1; i <= 50; i += 1) {
    prompt += 3_600;
    builder.bash(
      i,
      `python -m pytest tests/service_${String(i).padStart(2, "0")} -q`,
      i % 4 === 0 ? "3 failed, 41 passed in 12.6s" : "44 passed in 11.2s",
      {
        status: i % 4 === 0 ? "error" : "ok",
        exitCode: i % 4 === 0 ? 1 : 0,
        usage: usage(i, prompt, i * 260, i * 11_400),
      },
    );
  }
  builder.terminal("limit_exceeded", "iteration_budget", null, usage(50, prompt, 13_000, 570_000), false);
  const snap = snapshot(taskId, "limit_exceeded", {
    reason: "iteration_budget",
    usage: usage(50, prompt, 13_000, 570_000),
    finishedOffset: 600,
    lastEventId: builder.events.length,
  });
  return { projection: buildProjection(taskId, builder.events, snap), connection: closed() };
}

export const SCENARIOS: Scenario[] = [
  {
    id: "first-run",
    title: "首次进入与创建任务",
    intent: "无任务记录时主入口就是创建表单；三种互斥来源与能力边界一次说清。",
    kind: "home",
  },
  {
    id: "short-run",
    title: "短任务运行",
    intent: "最近结果与当前动作是焦点；轨迹短时不出现关键帧导航等重型控件。",
    kind: "task",
    build: shortRun,
  },
  {
    id: "long-run",
    title: "长轨迹运行（168 组 / 506 事件）",
    intent: "连续成功命令折叠成运行段，错误与 finish 保持独立；关键帧导航可直达异常。",
    kind: "task",
    build: longRun,
  },
  {
    id: "degraded",
    title: "SSE 降级 + 工具错误 + 事件缺口",
    intent: "连接问题不冒充任务失败；缺口如实标注，不猜测补齐。",
    kind: "task",
    build: degraded,
  },
  {
    id: "success-terminal",
    title: "成功终态与可用产物",
    intent: "三层结果分离；产物入口与保留期清楚，不写“结果正确”。",
    kind: "task",
    build: successTerminal,
  },
  {
    id: "failure-terminal",
    title: "失败终态与恢复动作",
    intent: "说明问题、影响与真实可执行的下一步，不提供无效重试按钮。",
    kind: "task",
    build: failureTerminal,
  },
  {
    id: "limit-exceeded",
    title: "预算耗尽终态",
    intent: "预算类终止与失败区分开；建议是缩小任务范围而不是重试。",
    kind: "task",
    build: limitExceeded,
  },
];

export function findScenario(id: string | undefined): Scenario | undefined {
  return SCENARIOS.find((scenario) => scenario.id === id);
}
