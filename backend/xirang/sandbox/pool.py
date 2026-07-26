"""专用线程池：承载所有同步 Docker 调用（design D3）。

线程池只解决事件循环阻塞，不承担取消语义；运行中任务的强制取消
通过停止并删除容器完成（D9）。
"""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import TypeVar

T = TypeVar("T")


class SandboxThreadPool:
    """固定大小线程池；所有 Docker SDK 调用都必须经由 `run` 进入。"""

    def __init__(self, size: int) -> None:
        self._executor = ThreadPoolExecutor(max_workers=size, thread_name_prefix="xirang-docker")

    async def run(self, fn: Callable[[], T]) -> T:
        return await asyncio.get_running_loop().run_in_executor(self._executor, fn)

    def shutdown(self) -> None:
        self._executor.shutdown(wait=True)
