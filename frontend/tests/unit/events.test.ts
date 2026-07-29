import { describe, expect, it } from "vitest";
import { EventSchemaError, parseTaskEvent } from "../../src/domain/events";

const envelope = {
  task_id: "task-1",
  timestamp: "2026-07-29T00:00:00Z",
};

describe("任务事件 schema", () => {
  it("解析完整 agent.action 并保留调用 ID", () => {
    expect(parseTaskEvent(3, "agent.action", JSON.stringify({
      ...envelope,
      payload: {
        iteration: 1,
        tool: "bash",
        arguments: "{\"command\":\"pytest\"}",
        tool_call_id: "call-1",
        provider_tool_call_id: null,
      },
    }))).toMatchObject({
      event_id: 3,
      task_id: "task-1",
      type: "agent.action",
      payload: { tool_call_id: "call-1" },
    });
  });

  it("兼容旧协议缺少 action 调用 ID", () => {
    expect(parseTaskEvent(3, "agent.action", JSON.stringify({
      ...envelope,
      payload: { iteration: 1, tool: "bash", arguments: "{}" },
    })).payload).toMatchObject({ tool_call_id: null, provider_tool_call_id: null });
  });

  it("拒绝未知事件、非法 JSON 和非法枚举", () => {
    expect(() => parseTaskEvent(1, "future.event", "{}"))
      .toThrow(EventSchemaError);
    expect(() => parseTaskEvent(2, "task.started", "not-json"))
      .toThrow("事件 data 不是合法 JSON");
    expect(() => parseTaskEvent(4, "tool.observation", JSON.stringify({
      ...envelope,
      payload: {
        tool_call_id: "call-1",
        status: "mystery",
        exit_code: 0,
        truncated: false,
        content: "",
      },
    }))).toThrow("observation.status 取值非法");
  });

  it("验证 terminal usage 与平台状态", () => {
    const terminal = parseTaskEvent(9, "task.terminal", JSON.stringify({
      ...envelope,
      payload: {
        status: "succeeded",
        termination_reason: "agent_finish",
        final_message: "完成",
        usage: { iterations: 2, prompt_tokens: 12, completion_tokens: 8, elapsed_ms: 200 },
        artifact_available: true,
      },
    }));
    expect(terminal.payload).toMatchObject({ status: "succeeded", artifact_available: true });
  });
});
