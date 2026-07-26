"""线程内独立 DockerClient（design D3：不跨线程共享可变客户端会话）。"""

from __future__ import annotations

import threading

import docker


class ThreadLocalDockerClients:
    """每个线程池线程持有独立的 DockerClient。"""

    def __init__(self, timeout_seconds: int) -> None:
        self._timeout = timeout_seconds
        self._local = threading.local()

    def get(self) -> docker.DockerClient:
        client = getattr(self._local, "client", None)
        if client is None:
            client = docker.from_env(timeout=self._timeout)
            self._local.client = client
        return client
