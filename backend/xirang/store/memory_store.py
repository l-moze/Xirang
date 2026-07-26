"""TaskStore 端口的内存实现（design D10/D12）。

内存契约仅在当前进程生命周期内有效。EventLog 达到字节上限时只截断事件
内的可变负载（arguments/content/task），每个事件的 envelope 始终保留，
不删除 `agent.action` / `tool.observation` 事件本身。
"""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from xirang.config import XirangConfig
from xirang.contracts.events import (
    AgentActionPayload,
    Event,
    TaskCreatedPayload,
    ToolObservationPayload,
)
from xirang.contracts.ports import TaskSnapshot
from xirang.contracts.status import TaskStatus

_TERMINAL_STATUSES = frozenset(
    {
        TaskStatus.SUCCEEDED,
        TaskStatus.FAILED,
        TaskStatus.LIMIT_EXCEEDED,
        TaskStatus.CANCELLED,
    }
)


def _truncated_marker(original: str) -> str:
    raw = original.encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest()[:16]
    return f"[truncated: {len(raw)} bytes, sha256:{digest}]"


def _event_size(event: Event) -> int:
    size = 128  # envelope 估算
    payload = event.payload
    for attr in ("arguments", "content", "task"):
        value = getattr(payload, attr, None)
        if isinstance(value, str):
            size += len(value.encode("utf-8"))
    return size


def _truncate_payload(event: Event) -> Event:
    """只截断可变负载，保留 envelope 与类型化关键字段（D10）。"""
    payload = event.payload
    if isinstance(payload, AgentActionPayload):
        payload = replace(payload, arguments=_truncated_marker(payload.arguments))
    elif isinstance(payload, ToolObservationPayload):
        payload = replace(payload, content=_truncated_marker(payload.content))
    elif isinstance(payload, TaskCreatedPayload):
        payload = replace(payload, task=_truncated_marker(payload.task))
    else:
        return event
    return replace(event, payload=payload)


@dataclass(slots=True)
class _TaskRecord:
    snapshot: TaskSnapshot
    events: list[Event] = field(default_factory=list)
    eventlog_bytes: int = 0
    finished_at_ts: float | None = None


class MemoryTaskStore:
    """任务快照、完整 EventLog、幂等键与留存淘汰的内存实现。"""

    def __init__(
        self,
        config: XirangConfig,
        *,
        clock: Callable[[], float],
    ) -> None:
        self._config = config
        self._clock = clock
        self._records: dict[str, _TaskRecord] = {}
        self._idempotency: dict[str, tuple[str, float]] = {}
        self._idempotency_locks: dict[str, asyncio.Lock] = {}
        self._lock = asyncio.Lock()

    # ---- TaskStore 端口 -------------------------------------------------

    async def save(self, snapshot: TaskSnapshot) -> None:
        async with self._lock:
            record = self._records.get(snapshot.task_id)
            if record is None:
                record = _TaskRecord(snapshot=snapshot)
                self._records[snapshot.task_id] = record
            else:
                record.snapshot = snapshot
            if snapshot.status in _TERMINAL_STATUSES and record.finished_at_ts is None:
                record.finished_at_ts = self._clock()
                self._evict_over_capacity()

    async def get(self, task_id: str) -> TaskSnapshot | None:
        async with self._lock:
            record = self._records.get(task_id)
            return record.snapshot if record else None

    async def append_event(self, event: Event) -> None:
        async with self._lock:
            record = self._records.get(event.task_id)
            if record is None:
                # 事件先于快照到达（不应发生）：仍保留事件，快照随后补齐。
                record = _TaskRecord(
                    snapshot=_placeholder_snapshot(event.task_id),
                )
                self._records[event.task_id] = record
            size = _event_size(event)
            if record.eventlog_bytes + size > self._config.eventlog_max_bytes:
                event = _truncate_payload(event)
                size = _event_size(event)
            record.eventlog_bytes += size
            record.events.append(event)

    async def get_events(self, task_id: str, after_event_id: int | None = None) -> list[Event]:
        async with self._lock:
            record = self._records.get(task_id)
            if record is None:
                return []
            if after_event_id is None:
                return list(record.events)
            return [e for e in record.events if e.event_id > after_event_id]

    # ---- 幂等键（D2） ---------------------------------------------------

    def idempotency_guard(self, key: str) -> asyncio.Lock:
        """同一幂等键的提交串行化，消除"检查-创建-登记"竞态窗口。"""
        lock = self._idempotency_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            self._idempotency_locks[key] = lock
        return lock

    async def get_idempotent_task(self, key: str) -> str | None:
        async with self._lock:
            entry = self._idempotency.get(key)
            if entry is None:
                return None
            task_id, created = entry
            if self._clock() - created > self._config.idempotency_key_ttl_seconds:
                del self._idempotency[key]
                return None
            return task_id

    async def remember_idempotency(self, key: str, task_id: str) -> None:
        async with self._lock:
            self._idempotency[key] = (task_id, self._clock())

    # ---- 留存（D12） ----------------------------------------------------

    async def purge_expired(self) -> int:
        """删除超过留存期的完成任务记录并回收过期幂等状态；返回删除数。"""
        async with self._lock:
            cutoff = self._clock() - self._config.finished_task_retention_seconds
            expired = [
                task_id
                for task_id, record in self._records.items()
                if record.finished_at_ts is not None and record.finished_at_ts < cutoff
            ]
            for task_id in expired:
                del self._records[task_id]
            self._purge_idempotency_locked()
            return len(expired)

    def _purge_idempotency_locked(self) -> None:
        """回收过期幂等键及其未被持有的锁，防止锁字典随键无界增长。

        只清理 TTL 已过的键；对应锁仅在未被持有（无并发提交串行化）时删除，
        绝不移除正在使用的锁。持有者释放后，键已随记忆过期，下次调用重建。
        """
        now = self._clock()
        ttl = self._config.idempotency_key_ttl_seconds
        expired_keys = [
            key for key, (_, created) in self._idempotency.items() if now - created > ttl
        ]
        for key in expired_keys:
            del self._idempotency[key]
        for key in list(self._idempotency_locks):
            lock = self._idempotency_locks[key]
            if key not in self._idempotency and not lock.locked():
                del self._idempotency_locks[key]

    def _evict_over_capacity(self) -> None:
        finished = sorted(
            (
                (record.finished_at_ts, task_id)
                for task_id, record in self._records.items()
                if record.finished_at_ts is not None
            ),
        )
        overflow = len(finished) - self._config.finished_task_max_count
        for _, task_id in finished[: max(0, overflow)]:
            del self._records[task_id]


def _placeholder_snapshot(task_id: str) -> TaskSnapshot:
    from xirang.contracts.events import Usage

    return TaskSnapshot(
        task_id=task_id,
        status=TaskStatus.PENDING,
        created_at="",
        started_at=None,
        finished_at=None,
        final_message=None,
        termination_reason=None,
        error=None,
        usage=Usage(iterations=0, prompt_tokens=0, completion_tokens=0, elapsed_ms=0),
        artifact_available=False,
        last_event_id=None,
    )
