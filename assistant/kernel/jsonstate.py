"""Small JSON files that several callers write at once, without losing writes.

Every tool that keeps a list -- to-dos, habits, reminders, exams, expenses --
was doing read, modify, write with nothing in between. While synchronous tool
handlers ran on the event loop that was accidentally safe, because only one
could run at a time. Once they were moved to worker threads to stop them
freezing the UI, it stopped being safe: twenty-five to-dos added at once left
six in the file. The other nineteen were read, modified and overwritten by
each other.

Two things fix it. A lock per file makes read-modify-write one step, and
writing to a temporary file and renaming it means a crash halfway through
leaves the old file intact rather than a half-written one.
"""

from __future__ import annotations

import json
import os
import tempfile
import time
import threading
from pathlib import Path
from typing import Any, Callable

_locks: dict[str, threading.RLock] = {}
_locks_guard = threading.Lock()


def _lock_for(path: Path) -> threading.RLock:
    # Not resolve(): on Windows that gives one spelling before the file exists
    # and another after, so the first writers of a new file held different locks.
    key = os.path.normcase(os.path.abspath(path))
    with _locks_guard:
        lock = _locks.get(key)
        if lock is None:
            lock = _locks[key] = threading.RLock()
        return lock


def load(path: Path, default: Any = None) -> Any:
    """Read a JSON file, or hand back *default* if it is missing or broken."""
    with _lock_for(path):
        try:
            return json.loads(_read(path))
        except (OSError, ValueError):
            return default


def _read(path: Path, attempts: int = 8) -> str:
    """The text of a file, waiting out a scanner that holds it for a moment."""
    for attempt in range(attempts):
        try:
            return path.read_text(encoding="utf-8")
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(0.01 * 1.8 ** attempt)
    raise AssertionError


def _load_to_change(path: Path, default: Any) -> Any:
    """Like load, but never lets an unreadable file be overwritten as if empty."""
    try:
        return json.loads(_read(path))
    except FileNotFoundError:
        return default
    except ValueError:             # damaged: keep it to one side, then start again
        os.replace(path, path.with_name(f"{path.name}.damaged-{int(time.time())}"))
        return default


def save(path: Path, data: Any) -> None:
    """Write a JSON file so that it is either the old one or the new one."""
    with _lock_for(path):
        _write_atomic(path, data)


def _write_atomic(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, indent=2, ensure_ascii=False)
    # A temporary file in the same folder, so the rename cannot cross volumes.
    fd, tmp = tempfile.mkstemp(dir=str(path.parent), prefix=path.name + ".",
                               suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
            fh.flush()
            os.fsync(fh.fileno())
        _replace_with_retry(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _replace_with_retry(tmp: str, path: Path, attempts: int = 12) -> None:
    """Rename over the target, coping with Windows holding it open.

    os.replace is atomic, but on Windows it fails outright with
    "[WinError 5] Access is denied" if anything has the destination open even
    for an instant -- Defender scanning a newly written file, or the search
    indexer. Measured here it happened on roughly one write in forty, and
    because these writes happen on worker threads the exception was swallowed
    and the write simply vanished. Retrying briefly is the documented remedy;
    the operation stays atomic, it just may not succeed on the first go.
    """
    delay = 0.01
    for attempt in range(attempts):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(delay)
            delay = min(delay * 1.8, 0.25)


def update(path: Path, change: Callable[[Any], Any], default: Any = None) -> Any:
    """Read, change and write a JSON file as one indivisible step.

    *change* is given the current contents and returns what to store. Whatever
    it returns is written and handed back, so a caller can use the stored
    result without reading the file again.
    """
    with _lock_for(path):
        current = _load_to_change(path, default)
        updated = change(current)
        _write_atomic(path, updated)
        return updated
