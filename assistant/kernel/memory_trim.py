"""Handing memory back to Windows when Jan is not doing anything.

A long-running assistant spends most of its life idle, and both Python and
the embedded browser hold on to pages they are no longer using. Windows will
reclaim them under pressure anyway, but only once the machine is already
short -- which is exactly when the owner notices. Trimming on idle keeps the
resident footprint honest instead.

Nothing here frees anything that is in use: EmptyWorkingSet moves clean pages
out to the standby list, and they fault back in if they are touched again.
"""

from __future__ import annotations

import ctypes
import gc
import os
from dataclasses import dataclass

PROCESS_SET_QUOTA = 0x0100
PROCESS_QUERY_LIMITED = 0x1000


@dataclass
class TrimResult:
    processes: int
    before_mb: float
    after_mb: float

    @property
    def freed_mb(self) -> float:
        return max(0.0, self.before_mb - self.after_mb)

    def describe(self) -> str:
        return (f"trimmed {self.processes} process(es): "
                f"{self.before_mb:.0f} MB -> {self.after_mb:.0f} MB "
                f"({self.freed_mb:.0f} MB returned)")


def _children(pid: int) -> list[int]:
    """Every descendant of a process, the WebView2 helpers included."""
    try:
        import psutil
    except ImportError:
        return []
    try:
        proc = psutil.Process(pid)
        return [c.pid for c in proc.children(recursive=True)]
    except Exception:
        return []


def _working_set_mb(pids: list[int]) -> float:
    try:
        import psutil
    except ImportError:
        return 0.0
    total = 0
    for pid in pids:
        try:
            total += psutil.Process(pid).memory_info().rss
        except Exception:
            continue
    return total / (1024 * 1024)


def _api():
    """EmptyWorkingSet and OpenProcess, with their types declared.

    Declaring argtypes is not optional here: a HANDLE is 64-bit, and without
    it ctypes passes the handle as a 32-bit int, which truncates it. The call
    then fails for every process including this one, silently, and the trim
    looks like it simply had no effect.
    """
    k32 = ctypes.windll.kernel32
    ps = ctypes.windll.psapi
    ps.EmptyWorkingSet.restype = ctypes.c_bool
    ps.EmptyWorkingSet.argtypes = [ctypes.c_void_p]
    k32.OpenProcess.restype = ctypes.c_void_p
    k32.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_bool, ctypes.c_uint32]
    k32.GetCurrentProcess.restype = ctypes.c_void_p
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    return k32, ps


def _empty(pid: int) -> bool:
    """Push a process's clean pages out to the standby list."""
    k32, ps = _api()
    if pid == os.getpid():
        return bool(ps.EmptyWorkingSet(k32.GetCurrentProcess()))
    h = k32.OpenProcess(PROCESS_SET_QUOTA | PROCESS_QUERY_LIMITED, False, pid)
    if not h:
        return False
    try:
        return bool(ps.EmptyWorkingSet(h))
    finally:
        k32.CloseHandle(h)


def trim(include_children: bool = True, collect: bool = True) -> TrimResult:
    """Return what memory can be returned, and say how much that was."""
    if collect:
        gc.collect()
    me = os.getpid()
    pids = [me] + (_children(me) if include_children else [])
    before = _working_set_mb(pids)
    done = sum(1 for pid in pids if _empty(pid))
    after = _working_set_mb(pids)
    return TrimResult(done, before, after)


def report() -> str:
    """Where Jan's memory is going, process by process."""
    try:
        import psutil
    except ImportError:
        return "psutil is not installed, so memory cannot be broken down."
    me = os.getpid()
    rows: list[tuple[float, str]] = []
    for pid in [me] + _children(me):
        try:
            p = psutil.Process(pid)
            rss = p.memory_info().rss / (1024 * 1024)
            rows.append((rss, f"  {rss:7.1f} MB  {p.name()} (pid {pid})"))
        except Exception:
            continue
    rows.sort(reverse=True)
    total = sum(r for r, _ in rows)
    head = f"Jan is using {total:.0f} MB across {len(rows)} process(es):"
    return "\n".join([head] + [line for _, line in rows])
