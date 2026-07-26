#!/usr/bin/env python3
"""Xirang 命令 Runner（design D9）。

由 SandboxBackend 的每次 exec 显式调用：

    /opt/xirang/command_runner.py --timeout <seconds> --output-limit <bytes> -- <command>

行为：
- 以 `bash -lc <command>` 启动子命令，cwd=/workspace，独立进程会话；
- 并发读取 stdout/stderr，按字节计数，达到上限终止整个进程组；
- 到达超时先 TERM 进程组，宽限 2 秒后 KILL，并确认进程组退出；
- 向自身 stdout 输出有界 JSON 信封（状态、退出码、stdout、stderr、截断、耗时）。

Runner 自身失败以非零退出码表达（区别于用户命令非零退出）。
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import threading
import time

GRACE_SECONDS = 2.0
# 进程组 KILL 后等待其退出的确认上限；超过即认为无法确认（Runner 自身失败）。
REAP_CONFIRM_SECONDS = 5.0

STATUS_OK = "ok"
STATUS_ERROR = "error"
STATUS_TIMED_OUT = "timed_out"
STATUS_OUTPUT_LIMIT = "output_limit_exceeded"


class OutputCollector:
    """并发读取一个管道并全局计数字节；达到上限触发终止回调。"""

    def __init__(self, limit_state: "LimitState") -> None:
        self._limit_state = limit_state
        self.chunks: list[bytes] = []

    def drain(self, stream) -> None:  # type: ignore[no-untyped-def]
        while True:
            chunk = stream.read(8192)
            if not chunk:
                return
            kept = self._limit_state.consume(len(chunk))
            if kept > 0:
                self.chunks.append(chunk[:kept])
            if kept < len(chunk):
                self._limit_state.mark_exceeded()

    def text(self) -> str:
        return b"".join(self.chunks).decode("utf-8", errors="replace")


class LimitState:
    """stdout/stderr 合计的字节预算与超限标志（线程安全）。"""

    def __init__(self, limit: int) -> None:
        self._remaining = limit
        self._lock = threading.Lock()
        self.exceeded = threading.Event()

    def consume(self, size: int) -> int:
        with self._lock:
            kept = min(size, max(0, self._remaining))
            self._remaining -= size
            return kept

    def mark_exceeded(self) -> None:
        self.exceeded.set()


def terminate_process_group(proc: subprocess.Popen[bytes], pgid: int) -> bool:
    """TERM → 宽限 → KILL；返回是否确认进程组已无存活成员。"""
    _signal_group(pgid, signal.SIGTERM)
    if _wait_group_gone(proc, pgid, GRACE_SECONDS):
        return True
    _signal_group(pgid, signal.SIGKILL)
    return _wait_group_gone(proc, pgid, REAP_CONFIRM_SECONDS)


def _signal_group(pgid: int, sig: signal.Signals) -> None:
    try:
        os.killpg(pgid, sig)
    except ProcessLookupError:
        pass


def _wait_group_gone(proc: subprocess.Popen[bytes], pgid: int, timeout: float) -> bool:
    """确认进程组无存活成员；期间持续 reap 直接子进程避免僵尸误判。"""
    deadline = time.monotonic() + timeout
    while True:
        try:
            proc.wait(timeout=0.02)  # reap，僵尸不再占据进程组
        except subprocess.TimeoutExpired:
            pass
        try:
            os.killpg(pgid, 0)
        except ProcessLookupError:
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.02)


def run(command: str, timeout: float, output_limit: int) -> dict[str, object]:
    start = time.monotonic()
    limit_state = LimitState(output_limit)
    stdout_collector = OutputCollector(limit_state)
    stderr_collector = OutputCollector(limit_state)

    proc = subprocess.Popen(
        ["bash", "-lc", command],
        cwd="/workspace",
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        stdin=subprocess.DEVNULL,
        start_new_session=True,  # 独立进程会话，便于整组终止
    )
    pgid = proc.pid  # start_new_session 使 pgid == pid
    assert proc.stdout is not None and proc.stderr is not None
    readers = [
        threading.Thread(target=stdout_collector.drain, args=(proc.stdout,), daemon=True),
        threading.Thread(target=stderr_collector.drain, args=(proc.stderr,), daemon=True),
    ]
    for reader in readers:
        reader.start()

    status = STATUS_OK
    deadline = start + timeout
    while True:
        if limit_state.exceeded.is_set():
            status = STATUS_OUTPUT_LIMIT
            break
        try:
            proc.wait(timeout=0.05)
            break
        except subprocess.TimeoutExpired:
            pass
        if time.monotonic() >= deadline:
            status = STATUS_TIMED_OUT
            break

    exit_code: int | None
    if status is STATUS_OK:
        exit_code = proc.returncode
        if exit_code != 0:
            status = STATUS_ERROR
        confirmed = _wait_group_gone(proc, pgid, GRACE_SECONDS) or terminate_process_group(
            proc, pgid
        )
    else:
        exit_code = None
        confirmed = terminate_process_group(proc, pgid)
    if not confirmed:
        # 无法确认进程组已结束属 Runner 自身失败（D9），由 Backend 销毁容器。
        print("command_runner: cannot confirm process group exit", file=sys.stderr)
        raise SystemExit(3)

    for reader in readers:
        reader.join(timeout=GRACE_SECONDS)

    return {
        "tool_call_id": "",  # 由 Backend 填充
        "status": status,
        "exit_code": exit_code,
        "stdout": stdout_collector.text(),
        "stderr": stderr_collector.text(),
        "truncated": limit_state.exceeded.is_set(),
        "duration_ms": int((time.monotonic() - start) * 1000),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--timeout", type=float, required=True)
    parser.add_argument("--output-limit", type=int, required=True)
    parser.add_argument("command", nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command_parts = args.command
    if command_parts and command_parts[0] == "--":
        command_parts = command_parts[1:]
    if len(command_parts) != 1:
        print("command_runner: expected exactly one command string after --", file=sys.stderr)
        return 2
    try:
        envelope = run(command_parts[0], args.timeout, args.output_limit)
    except SystemExit:
        raise
    except Exception as exc:  # Runner 自身失败：非零退出，不伪装成用户命令结果
        print(f"command_runner: internal failure: {exc}", file=sys.stderr)
        return 3
    print(json.dumps(envelope, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
