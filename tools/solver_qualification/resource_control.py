"""Process-group and RSS resource-control primitives."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True)
class MemoryPolicy:
    physical_memory_bytes: int
    available_memory_at_start_bytes: int

    @property
    def cap_bytes(self) -> int:
        return min(int(.50 * self.physical_memory_bytes), int(.75 * self.available_memory_at_start_bytes))


def _process_tree_rss(pid: int) -> int | None:
    try:
        rows = subprocess.run(
            ["ps", "-axo", "pid=,ppid=,rss="],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=False,
        ).stdout.splitlines()
    except Exception:
        return None
    parent_children: dict[int, list[int]] = {}
    rss: dict[int, int] = {}
    for row in rows:
        parts = row.strip().split()
        if len(parts) != 3:
            continue
        process_id, parent_id, rss_kb = map(int, parts)
        parent_children.setdefault(parent_id, []).append(process_id)
        rss[process_id] = rss_kb * 1024
    descendants = {pid}
    stack = [pid]
    while stack:
        parent = stack.pop()
        children = parent_children.get(parent, [])
        for child in children:
            if child not in descendants:
                descendants.add(child)
                stack.append(child)
    if not descendants or pid not in descendants:
        return None
    return sum(rss.get(process_id, 0) for process_id in descendants)


class ProcessMonitor:
    def __init__(self, pid: int, cap_bytes: int, interval_seconds: float = .05):
        self.pid = pid
        self.cap_bytes = cap_bytes
        self.interval_seconds = interval_seconds
        self.peak_rss_bytes = 0
        self.violation = False

    def sample_once(self) -> int | None:
        rss = _process_tree_rss(self.pid)
        if rss is None:
            return None
        self.peak_rss_bytes = max(self.peak_rss_bytes, rss)
        if rss > self.cap_bytes:
            self.violation = True
        return rss


def run_external_watchdog(
    command: Sequence[str],
    timeout_seconds: float,
    rss_cap_bytes: int | None = None,
    env: dict | None = None,
) -> dict:
    started = time.monotonic()
    process = subprocess.Popen(
        list(command),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        env=env,
        start_new_session=True,
    )
    monitor = ProcessMonitor(process.pid, rss_cap_bytes) if rss_cap_bytes is not None else None
    terminated_by_watchdog = False
    memory_terminated = False
    while process.poll() is None:
        if monitor is not None:
            monitor.sample_once()
            if monitor.violation:
                memory_terminated = True
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
                try:
                    process.wait(timeout=1.0)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except (ProcessLookupError, PermissionError):
                        pass
                    process.wait()
                break
        if time.monotonic() - started >= timeout_seconds:
            terminated_by_watchdog = True
            try:
                os.killpg(process.pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                process.wait(timeout=1.0)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except (ProcessLookupError, PermissionError):
                    pass
                process.wait()
            break
        time.sleep(monitor.interval_seconds if monitor is not None else .05)
    output, _ = process.communicate()
    return {
        "exit_status": process.returncode,
        "wall_seconds": time.monotonic() - started,
        "terminated_by_watchdog": terminated_by_watchdog,
        "memory_terminated": memory_terminated,
        "peak_rss_bytes": monitor.peak_rss_bytes if monitor is not None else None,
        "monitoring_available": monitor is not None,
        "stdout": output,
    }
