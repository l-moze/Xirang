"""MemoryTaskStore 测试（design D10/D12）。"""

from __future__ import annotations

from dataclasses import replace

from tests.unit.harness import FakeClock
from xirang.config import XirangConfig
from xirang.contracts.events import (
    AgentActionPayload,
    Event,
    EventType,
    TaskStartedPayload,
    ToolObservationPayload,
    Usage,
)
from xirang.contracts.ports import TaskSnapshot
from xirang.contracts.status import ObservationStatus, TaskStatus, TerminationReason
from xirang.store.memory_store import MemoryTaskStore


def make_store(clock: FakeClock, **overrides: object) -> MemoryTaskStore:
    config = replace(XirangConfig(), **overrides)  # type: ignore[arg-type]
    return MemoryTaskStore(config, clock=clock)


def snapshot(task_id: str, status: TaskStatus = TaskStatus.PENDING) -> TaskSnapshot:
    terminal = status in (TaskStatus.SUCCEEDED, TaskStatus.FAILED, TaskStatus.CANCELLED)
    return TaskSnapshot(
        task_id=task_id,
        status=status,
        created_at="t0",
        started_at=None,
        finished_at="t1" if terminal else None,
        final_message=None,
        termination_reason=TerminationReason.AGENT_FINISH if terminal else None,
        error=None,
        usage=Usage(iterations=0, prompt_tokens=0, completion_tokens=0, elapsed_ms=0),
        artifact_available=False,
        last_event_id=None,
    )


def action_event(task_id: str, event_id: int, arguments: str) -> Event:
    return Event(
        event_id=event_id,
        task_id=task_id,
        type=EventType.AGENT_ACTION,
        timestamp="t",
        payload=AgentActionPayload(iteration=1, tool="bash", arguments=arguments),
    )


class TestEventLogTruncation:
    async def test_over_limit_truncates_payload_keeps_envelope(self) -> None:
        store = make_store(FakeClock(), eventlog_max_bytes=2048)
        await store.save(snapshot("t1"))
        for index in range(6):
            await store.append_event(action_event("t1", index + 1, "x" * 1000))
        events = await store.get_events("t1")
        # 所有事件 envelope 都保留，不删除行动事件本身。
        assert len(events) == 6
        assert [e.event_id for e in events] == [1, 2, 3, 4, 5, 6]
        payloads = [e.payload for e in events]
        assert isinstance(payloads[0], AgentActionPayload)
        assert payloads[0].arguments == "x" * 1000  # 早期事件保留原文
        late = payloads[-1]
        assert isinstance(late, AgentActionPayload)
        assert late.arguments.startswith("[truncated:")  # 超限后只截可变负载
        assert "sha256:" in late.arguments

    async def test_observation_content_truncated(self) -> None:
        store = make_store(FakeClock(), eventlog_max_bytes=512)
        await store.save(snapshot("t1"))
        big = Event(
            event_id=1,
            task_id="t1",
            type=EventType.TOOL_OBSERVATION,
            timestamp="t",
            payload=ToolObservationPayload(
                tool_call_id="c1",
                status=ObservationStatus.OK,
                exit_code=0,
                truncated=False,
                content="y" * 4096,
            ),
        )
        await store.append_event(big)
        await store.append_event(replace(big, event_id=2))
        events = await store.get_events("t1")
        payload = events[-1].payload
        assert isinstance(payload, ToolObservationPayload)
        assert payload.content.startswith("[truncated:")
        assert payload.tool_call_id == "c1"  # 类型化关键字段保留
        assert payload.exit_code == 0

    async def test_untouched_event_types_kept(self) -> None:
        store = make_store(FakeClock(), eventlog_max_bytes=64)
        await store.save(snapshot("t1"))
        event = Event(
            event_id=1,
            task_id="t1",
            type=EventType.TASK_STARTED,
            timestamp="t",
            payload=TaskStartedPayload(),
        )
        await store.append_event(event)
        assert (await store.get_events("t1"))[0].payload == TaskStartedPayload()


class TestRetention:
    async def test_purge_expired_finished_tasks(self) -> None:
        clock = FakeClock()
        store = make_store(clock, finished_task_retention_seconds=100)
        await store.save(snapshot("old", TaskStatus.SUCCEEDED))
        clock.advance(50)
        await store.save(snapshot("fresh", TaskStatus.SUCCEEDED))
        clock.advance(60)  # old=110s、fresh=60s
        removed = await store.purge_expired()
        assert removed == 1
        assert await store.get("old") is None
        assert await store.get("fresh") is not None

    async def test_capacity_eviction_by_finish_time(self) -> None:
        clock = FakeClock()
        store = make_store(clock, finished_task_max_count=2)
        for index in range(3):
            await store.save(snapshot(f"t{index}", TaskStatus.SUCCEEDED))
            clock.advance(1)
        assert await store.get("t0") is None  # 最早完成者被淘汰
        assert await store.get("t1") is not None
        assert await store.get("t2") is not None

    async def test_running_tasks_never_evicted(self) -> None:
        clock = FakeClock()
        store = make_store(clock, finished_task_max_count=1)
        await store.save(snapshot("running", TaskStatus.RUNNING))
        await store.save(snapshot("done-1", TaskStatus.SUCCEEDED))
        clock.advance(1)
        await store.save(snapshot("done-2", TaskStatus.SUCCEEDED))
        assert await store.get("running") is not None
        assert await store.get("done-1") is None


class TestIdempotency:
    async def test_key_maps_to_first_task(self) -> None:
        store = make_store(FakeClock())
        await store.remember_idempotency("k1", "task-a")
        assert await store.get_idempotent_task("k1") == "task-a"

    async def test_key_expires_after_ttl(self) -> None:
        clock = FakeClock()
        store = make_store(clock, idempotency_key_ttl_seconds=100)
        await store.remember_idempotency("k1", "task-a")
        clock.advance(101)
        assert await store.get_idempotent_task("k1") is None

    async def test_unknown_key(self) -> None:
        store = make_store(FakeClock())
        assert await store.get_idempotent_task("nope") is None

    async def test_purge_reclaims_expired_locks(self) -> None:
        # 幂等锁字典不得随键无界增长：过期键及其未持有的锁被回收。
        clock = FakeClock()
        store = make_store(clock, idempotency_key_ttl_seconds=100)
        store.idempotency_guard("k1")  # 创建锁
        await store.remember_idempotency("k1", "task-a")
        assert "k1" in store._idempotency_locks  # noqa: SLF001
        clock.advance(101)
        await store.purge_expired()
        assert "k1" not in store._idempotency_locks  # noqa: SLF001
        assert await store.get_idempotent_task("k1") is None

    async def test_purge_keeps_held_lock(self) -> None:
        # 正在被持有的锁绝不回收，即使键已过期。
        clock = FakeClock()
        store = make_store(clock, idempotency_key_ttl_seconds=100)
        lock = store.idempotency_guard("k1")
        await store.remember_idempotency("k1", "task-a")
        clock.advance(101)
        async with lock:  # 持有中
            await store.purge_expired()
            assert "k1" in store._idempotency_locks  # noqa: SLF001
