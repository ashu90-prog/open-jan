"""One long-lived thread for everything that talks to Windows UI Automation.

The library keeps one client for the whole process, but COM objects belong to
the thread (apartment) that made them. Used from whichever worker thread
happened to run a tool, they either failed quietly ("CoInitialize has not been
called") or crashed the whole program when that thread ended. So: one thread,
COM started once and never stopped, and only plain data leaves it.
"""

from __future__ import annotations

import functools
import queue
import sys
import threading

_lock = threading.Lock()
_worker: "_Worker | None" = None


class _Worker(threading.Thread):
    def __init__(self):
        super().__init__(name="uia", daemon=True)
        self.jobs: queue.SimpleQueue = queue.SimpleQueue()
        self.start()

    def run(self):
        # Multithreaded apartment, so an object the garbage collector drops on
        # another thread is still released safely.
        sys.coinit_flags = 0
        try:
            import comtypes
            comtypes.CoInitializeEx(0)
        except Exception:
            pass                                 # not installed, or already started on this thread
        while True:
            job = self.jobs.get()
            if job is None:
                return
            fn, a, k, box, done = job
            try:
                box["r"] = fn(*a, **k)
            except BaseException as e:           # handed to the caller
                e.__traceback__ = None           # its frames would keep COM objects alive
                box["e"] = e
            job = fn = a = k = None
            done.set()


def run(fn, *a, _timeout: float = 15.0, **k):
    """Run fn on the UI Automation thread and wait for its result."""
    global _worker
    me = threading.current_thread()
    if me is _worker or getattr(me, "uia", False):        # that thread, or an eye that set COM up for itself
        return fn(*a, **k)
    with _lock:
        if _worker is None or not _worker.is_alive():
            _worker = _Worker()
        w = _worker
    box, done = {}, threading.Event()
    w.jobs.put((fn, a, k, box, done))
    if not done.wait(_timeout):
        # Pressing a button that opens a dialog can wait until the dialog is
        # closed. Leave that thread to finish and start a new one.
        with _lock:
            if _worker is w:
                _worker = None
                w.jobs.put(None)
        raise TimeoutError("that window did not answer in time")
    if "e" in box:
        raise box["e"]
    return box.get("r")


def on_uia(default=None, timeout: float = 15.0):
    """Decorator: always run on that thread; `default()` is the answer if the window hangs."""
    def deco(fn):
        @functools.wraps(fn)
        def call(*a, **k):
            try:
                return run(fn, *a, _timeout=timeout, **k)
            except TimeoutError:
                if default is None:
                    raise
                return default()
        return call
    return deco
