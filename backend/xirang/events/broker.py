"""EventBroker：向每个订阅者提供独立、可回放的事件流（design D10）。

Broker 只负责广播；EventLog 写入由 TaskStore 承担（Runner 先 append 再
emit，保证"先日志后广播"顺序）。订阅采用"先注册、后回放、按 event_id
去重"，消除"先回放、再订阅"之间的丢事件窗口。
"""

from __future__ import annotations

import asyncio
import contextlib
from collections import deque

from xirang.config import XirangConfig
from xirang.contracts.events import Event, EventType
from xirang.contracts.ports import TaskStore


class SubscriptionClosed(Exception):
    """事件流已结束：终态事件已送达，或订阅者过慢被 Broker 关闭。"""


class EventSubscription:
    """单订阅者的有序去重事件游标；replay 与实时队列合并消费。"""

    def __init__(self, broker: EventBroker, task_id: str, last_sent: int) -> None:
        self._broker = broker
        self._task_id = task_id
        self._last_sent = last_sent
        self._replay: deque[Event] = deque()
        self.queue: asyncio.Queue[Event | None] = asyncio.Queue()
        self._finished = False

    def preload(self, events: list[Event]) -> None:
        self._replay.extend(events)

    async def receive(self, timeout: float | None = None) -> Event | None:
        """返回下一事件；超时返回 None（供心跳）；流结束抛 SubscriptionClosed。

        终态事件送达后流结束。取消等待是安全的（队列元素不丢失）。
        """
        while True:
            if self._finished:
                raise SubscriptionClosed(self._task_id)
            item: Event | None
            if self._replay:
                item = self._replay.popleft()
            else:
                try:
                    if timeout is None:
                        item = await self.queue.get()
                    else:
                        item = await asyncio.wait_for(self.queue.get(), timeout)
                except TimeoutError:
                    return None
            if item is None:
                self._finished = True
                raise SubscriptionClosed(self._task_id)
            if item.event_id <= self._last_sent:
                continue  # 回放与实时流重叠：按 event_id 去重
            self._last_sent = item.event_id
            if item.type is EventType.TASK_TERMINAL:
                self._finished = True
                self._broker.unsubscribe(self._task_id, self)
            return item

    def close(self) -> None:
        self._finished = True
        self._broker.unsubscribe(self._task_id, self)


class EventBroker:
    """实现 `EventSink` 端口；每订阅者独立有界队列，慢消费者被关闭。"""

    def __init__(self, config: XirangConfig, store: TaskStore) -> None:
        self._config = config
        self._store = store
        self._subscribers: dict[str, list[EventSubscription]] = {}

    async def emit(self, event: Event) -> None:
        """广播事件；慢消费者（队列满）被关闭，客户端凭 Last-Event-ID 重连。"""
        for subscription in list(self._subscribers.get(event.task_id, [])):
            if subscription.queue.qsize() >= self._config.subscriber_queue_max_events:
                self.unsubscribe(event.task_id, subscription)
                subscription.queue.put_nowait(None)
                continue
            subscription.queue.put_nowait(event)

    async def subscribe(self, task_id: str, after_event_id: int | None = None) -> EventSubscription:
        """注册订阅并截取回放边界：先注册（此后事件必入队），再读日志。"""
        subscription = EventSubscription(self, task_id, after_event_id or 0)
        self._subscribers.setdefault(task_id, []).append(subscription)
        replay = await self._store.get_events(task_id, after_event_id)
        subscription.preload(replay)
        return subscription

    def unsubscribe(self, task_id: str, subscription: EventSubscription) -> None:
        subscribers = self._subscribers.get(task_id)
        if subscribers and subscription in subscribers:
            subscribers.remove(subscription)
            if not subscribers:
                del self._subscribers[task_id]

    def close_all(self) -> None:
        """关闭全部订阅（服务停止）。"""
        for task_id, subscribers in list(self._subscribers.items()):
            for subscription in list(subscribers):
                self.unsubscribe(task_id, subscription)
                with contextlib.suppress(asyncio.QueueFull):
                    subscription.queue.put_nowait(None)
