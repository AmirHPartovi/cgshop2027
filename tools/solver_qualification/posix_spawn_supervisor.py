"""macOS process-group and RSS supervisor using posix_spawn."""

from __future__ import annotations

import os
import signal
import subprocess
import time
from dataclasses import dataclass


@dataclass(frozen=True)
class SpawnResult:
    pid: int
    exit_status: int
    wall_seconds: float
    terminated_by_watchdog: bool
    memory_terminated: bool
    peak_rss_bytes: int | None
    stdout: str


def _process_tree_rss(pid: int) -> int | None:
    try:
        completed = subprocess.run(
            ["ps", "-axo", "pid=,ppid=,rss="],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
            check=False,
        )
    except Exception:
        return None
    parent_children: dict[int, list[int]] = {}
    rss: dict[int, int] = {}
    for line in completed.stdout.splitlines():
        parts = line.strip().split()
        if len(parts) != 3:
            continue
        process_id, parent_id, rss_kb = map(int, parts)
        parent_children.setdefault(parent_id, []).append(process_id)
        rss[process_id] = rss_kb * 1024
    descendants = {pid}
    stack = [pid]
    while stack:
        parent = stack.pop()
        for child in parent_children.get(parent, []):
            if child not in descendants:
                descendants.add(child)
                stack.append(child)
    if pid not in rss:
        return None
    return sum(rss.get(process_id, 0) for process_id in descendants)


def run_isolated(
    command: list[str],
    timeout_seconds: float,
    rss_cap_bytes: int | None = None,
) -> SpawnResult:
    read_fd, write_fd = os.pipe()
    file_actions = [
        (os.POSIX_SPAWN_DUP2, write_fd, 1),
        (os.POSIX_SPAWN_DUP2, write_fd, 2),
    ]
    started = time.monotonic()
    pid = os.posix_spawnp(
        command[0],
        command,
        os.environ,
        file_actions=file_actions,
    )
    try:
        os.setpgid(pid, pid)
    except (ProcessLookupError, PermissionError):
        pass
    os.close(write_fd)
    chunks: list[bytes] = []
    peak_rss: int | None = None
    memory_terminated = False
    terminated_by_watchdog = False
    while True:
        waited_pid, wait_status = os.waitpid(pid, os.WNOHANG)
        rss = _process_tree_rss(pid)
        if rss is not None:
            peak_rss = rss if peak_rss is None else max(peak_rss, rss)
            if rss_cap_bytes is not None and rss > rss_cap_bytes:
                memory_terminated = True
                try:
                    os.killpg(pid, signal.SIGTERM)
                except (ProcessLookupError, PermissionError):
                    pass
        if waited_pid == pid:
            break
        if time.monotonic() - started >= timeout_seconds:
            terminated_by_watchdog = True
            try:
                os.killpg(pid, signal.SIGTERM)
            except (ProcessLookupError, PermissionError):
                pass
            try:
                waited_pid, wait_status = os.waitpid(pid, 0)
            except ChildProcessError:
                pass
            break
        time.sleep(.02)
    while True:
        try:
            chunk = os.read(read_fd, 4096)
        except InterruptedError:
            continue
        if not chunk:
            break
        chunks.append(chunk)
    os.close(read_fd)
    exit_status = os.waitstatus_to_exitcode(wait_status)
    return SpawnResult(
        pid=pid,
        exit_status=exit_status,
        wall_seconds=time.monotonic() - started,
        terminated_by_watchdog=terminated_by_watchdog,
        memory_terminated=memory_terminated,
        peak_rss_bytes=peak_rss,
        stdout=b"".join(chunks).decode("utf-8", errors="replace"),
    )
