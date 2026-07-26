"""脚本化 Fake LLM（实现 M0 `LLMAdapter` 端口，仅测试使用）。"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Mapping, Sequence
from typing import Any

from xirang.contracts.ports import LLMResult


def tool_call(name: str, arguments: str, call_id: str = "call_1") -> dict[str, Any]:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


def response(
    tool_calls: list[dict[str, Any]] | None = None,
    content: str | None = None,
    prompt_tokens: int = 10,
    completion_tokens: int = 5,
) -> LLMResult:
    message: dict[str, Any] = {"role": "assistant", "content": content}
    if tool_calls is not None:
        message["tool_calls"] = tool_calls
    return LLMResult(
        message=message, prompt_tokens=prompt_tokens, completion_tokens=completion_tokens
    )


def bash_response(command: str, call_id: str = "call_1", **kwargs: int) -> LLMResult:
    return response([tool_call("bash", json.dumps({"command": command}), call_id)], **kwargs)


def finish_response(result: str, call_id: str = "call_finish", **kwargs: int) -> LLMResult:
    return response([tool_call("finish", json.dumps({"result": result}), call_id)], **kwargs)


def text_response(content: str, **kwargs: int) -> LLMResult:
    return response(None, content=content, **kwargs)


class FakeLLMAdapter:
    """按脚本顺序返回响应；记录每次调用的消息，供上下文断言使用。"""

    def __init__(self, script: Sequence[LLMResult | Exception]) -> None:
        self._script = list(script)
        self.calls: list[list[Mapping[str, Any]]] = []

    @property
    def call_count(self) -> int:
        return len(self.calls)

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> LLMResult:
        self.calls.append(list(messages))
        if not self._script:
            raise AssertionError("FakeLLMAdapter 收到了脚本之外的额外调用")
        item = self._script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


class BlockingLLMAdapter:
    """在下一次调用处阻塞，供取消竞态测试使用。"""

    def __init__(self, result: LLMResult) -> None:
        self.result = result
        self.started = asyncio.Event()
        self.cancelled = False
        self.calls = 0

    async def complete(
        self,
        messages: Sequence[Mapping[str, Any]],
        tools: Sequence[Mapping[str, Any]],
    ) -> LLMResult:
        self.calls += 1
        self.started.set()
        try:
            await asyncio.Event().wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        return self.result
