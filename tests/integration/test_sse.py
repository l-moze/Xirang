"""EventBroker / SSE 语义测试（design D10，无 Docker）。"""

from __future__ import annotations

import asyncio
import time
from dataclasses import replace

import pytest

from xirang.config import XirangConfig
from xirang.contracts.events import (
    Event,
    EventType,
    TaskStartedPayload,
    TaskTerminalPayload,
    Usage,
)
from xirang.contracts.status import TaskStatus, TerminationReason
from xirang.events.broker import EventBroker, SubscriptionClosed
from xirang.store.memory_store import MemoryTaskStore


def make_broker(**overrides: object) -> tuple[EventBroker, MemoryTaskStore]:
    config = replace(XirangConfig(), **overrides)  # type: ignore[arg-type]
    store = MemoryTaskStore(config, clock=time.monotonic)
    return EventBroker(config, store), store


def event(event_id: int, task_id: str = "t1", terminal: bool = False) -> Event:
    if terminal:
        payload: TaskStartedPayload | TaskTerminalPayload = TaskTerminalPayload(
            status=TaskStatus.SUCCEEDED,
            termination_reason=TerminationReason.AGENT_FINISH,
            final_message=None,
            usage=Usage(iterations=1, prompt_tokens=1, completion_tokens=1, elapsed_ms=1),
            artifact_available=False,
        )
        event_type = EventType.TASK_TERMINAL
    else:
        payload = TaskStartedPayload()
        event_type = EventType.TASK_STARTED
    return Event(
        event_id=event_id, task_id=task_id, type=event_type, timestamp="t", payload=payload
    )


async def publish(broker: EventBroker, store: MemoryTaskStore, e: Event) -> None:
    # 与 Runner 相同的顺序：先追加 EventLog，再广播（D10）。
    await store.append_event(e)
    await broker.emit(e)


class TestReplayAndOrdering:
    async def test_late_subscriber_replays_history(self) -> None:
        broker, store = make_broker()
        for i in range(1, 4):
            await publish(broker, store, event(i))
        subscription = await broker.subscribe("t1")
        received = [await subscription.receive(timeout=0.1) for _ in range(3)]
        assert [e.event_id for e in received if e] == [1, 2, 3]
        subscription.close()

    async def test_replay_then_live_without_gap_or_duplicate(self) -> None:
        broker, store = make_broker()
        await publish(broker, store, event(1))
        subscription = await broker.subscribe("t1")
        # 注册后再发布的事件走实时队列；与回放重叠时按 event_id 去重。
        await publish(broker, store, event(2))
        await publish(broker, store, event(3, terminal=True))
        ids = []
        with pytest.raises(SubscriptionClosed):
            while True:
                received = await subscription.receive(timeout=0.5)
                assert received is not None
                ids.append(received.event_id)
                if received.type is EventType.TASK_TERMINAL:
                    # 终态后流结束：下一次 receive 抛 SubscriptionClosed。
                    await subscription.receive(timeout=0.1)
        assert ids == [1, 2, 3]

    async def test_reconnect_with_last_event_id(self) -> None:
        broker, store = make_broker()
        for i in range(1, 5):
            await publish(broker, store, event(i))
        subscription = await broker.subscribe("t1", after_event_id=2)
        received = [await subscription.receive(timeout=0.1) for _ in range(2)]
        assert [e.event_id for e in received if e] == [3, 4]
        subscription.close()

    async def test_timeout_returns_none_for_heartbeat(self) -> None:
        broker, _ = make_broker()
        subscription = await broker.subscribe("t1")
        assert await subscription.receive(timeout=0.01) is None
        subscription.close()


class TestMultipleSubscribers:
    async def test_each_subscriber_gets_all_events(self) -> None:
        broker, store = make_broker()
        sub_a = await broker.subscribe("t1")
        sub_b = await broker.subscribe("t1")
        await publish(broker, store, event(1))
        await publish(broker, store, event(2))
        for sub in (sub_a, sub_b):
            got = [await sub.receive(timeout=0.1) for _ in range(2)]
            assert [e.event_id for e in got if e] == [1, 2]
            sub.close()

    async def test_tasks_are_isolated(self) -> None:
        broker, store = make_broker()
        sub = await broker.subscribe("t1")
        await publish(broker, store, event(1, task_id="other"))
        assert await sub.receive(timeout=0.01) is None
        sub.close()


class TestSlowConsumer:
    async def test_slow_consumer_closed_can_reconnect(self) -> None:
        broker, store = make_broker(subscriber_queue_max_events=2)
        subscription = await broker.subscribe("t1")
        for i in range(1, 5):  # 超过队列上限，订阅被关闭
            await publish(broker, store, event(i))
        received: list[int] = []
        with pytest.raises(SubscriptionClosed):
            while True:
                got = await subscription.receive(timeout=0.1)
                assert got is not None
                received.append(got.event_id)
        assert received == [1, 2]  # 只收到关闭前的事件
        # 凭最后事件 ID 重连补齐（Last-Event-ID 语义）。
        resumed = await broker.subscribe("t1", after_event_id=received[-1])
        got3 = await resumed.receive(timeout=0.1)
        got4 = await resumed.receive(timeout=0.1)
        assert [g.event_id for g in (got3, got4) if g] == [3, 4]
        resumed.close()


class TestShutdown:
    async def test_close_all_ends_streams(self) -> None:
        broker, _ = make_broker()
        subscription = await broker.subscribe("t1")

        async def consume() -> None:
            with pytest.raises(SubscriptionClosed):
                await subscription.receive(timeout=1.0)

        task = asyncio.create_task(consume())
        await asyncio.sleep(0.01)
        broker.close_all()
        await asyncio.wait_for(task, timeout=1.0)
