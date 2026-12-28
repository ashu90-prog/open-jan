"""Async event bus with replay, NDJSON persistence and backpressure.

Design notes
------------
* Subscribers get their own bounded queue. A slow subscriber (say a remote
  websocket on a bad link) drops its oldest events instead of stalling the
  kernel -- the assistant must never block on its own UI.
* A bounded in-memory ring keeps the last N events so a client that attaches
  late (the TUI reconnecting, a `--json` watcher) can catch up without us
  keeping the whole session resident. This is the memory-efficiency rule
  applied to the event log itself.
* Everything is appended to a per-day NDJSON file, which is the durable record.
"""

from __future__ import annotations

import asyncio
from contextvars import ContextVar
import contextlib
import time
from collections import deque
from collections.abc import AsyncIterator, Callable
from pathlib import Path

from .events import Event, EventType


class Subscription:
    __slots__ = ("queue", "types", "dropped", "_bus")

    def __init__(self, bus: "EventBus", maxsize: int, types: set[EventType] | None):
        self.queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=maxsize)
        self.types = types
        self.dropped = 0
        self._bus = bus

    def offer(self, event: Event) -> None:
        if self.types is not None and event.type not in self.types:
            return
        try:
            self.queue.put_nowait(event)
        except asyncio.QueueFull:
            # Drop oldest, keep newest: a live view cares about now.
            with contextlib.suppress(asyncio.QueueEmpty):
                self.queue.get_nowait()
                self.dropped += 1
            with contextlib.suppress(asyncio.QueueFull):
                self.queue.put_nowait(event)

    async def __aiter__(self) -> AsyncIterator[Event]:
        while True:
            yield await self.queue.get()

    def close(self) -> None:
        self._bus._subs.discard(self)


# The background job this code runs for, if any (brain/duo.py). Its events are marked, so
# the window does not mix them into the conversation going on meanwhile.
JOB: ContextVar = ContextVar("job", default=None)

# Where the words come from that this code acts on: "" is the laptop, "telegram" the phone. What comes from the phone may
# never act on this PC without a yes given on the laptop, also when Auto is on (tools/registry.py).
FROM: ContextVar = ContextVar("from", default="")


class EventBus:
    def __init__(self, log_dir: Path | None = None, ring_size: int = 400):
        self._subs: set[Subscription] = set()
        self._ring: deque[Event] = deque(maxlen=ring_size)
        self._hooks: list[Callable[[Event], None]] = []
        self._log_dir = log_dir
        self._fh = None
        self._day = ""
        self.turn = 0

    # -- publishing ----------------------------------------------------
    def publish(self, event: Event) -> Event:
        event.turn = self.turn
        self._ring.append(event)
        self._write(event)
        for sub in list(self._subs):
            sub.offer(event)
        for hook in self._hooks:
            try:
                hook(event)
            except Exception:  # a bad hook must not kill the bus
                pass
        return event

    def emit(self, type_: EventType, **data) -> Event:
        job = JOB.get()
        if job is not None and job.away:
            data.setdefault("bg", True)
        if FROM.get():
            data.setdefault("origin", FROM.get())
        return self.publish(Event(type=type_, data=data))

    # -- subscribing ---------------------------------------------------
    def subscribe(self, maxsize: int = 256, types: set[EventType] | None = None) -> Subscription:
        sub = Subscription(self, maxsize, types)
        self._subs.add(sub)
        return sub

    def on(self, hook: Callable[[Event], None]) -> None:
        """Synchronous hook, for cheap in-process observers only."""
        self._hooks.append(hook)

    def history(self, limit: int = 100, types: set[EventType] | None = None) -> list[Event]:
        items = [e for e in self._ring if types is None or e.type in types]
        return items[-limit:]

    # -- persistence ---------------------------------------------------
    def _write(self, event: Event) -> None:
        if not self._log_dir:
            return
        day = time.strftime("%Y-%m-%d")
        if day != self._day or self._fh is None:
            if self._fh:
                with contextlib.suppress(Exception):
                    self._fh.close()
            self._log_dir.mkdir(parents=True, exist_ok=True)
            self._fh = (self._log_dir / f"{day}.ndjson").open("a", encoding="utf-8")
            self._day = day
        try:
            self._fh.write(event.to_json() + "\n")
            self._fh.flush()
        except Exception:
            pass

    def close(self) -> None:
        if self._fh:
            with contextlib.suppress(Exception):
                self._fh.close()
            self._fh = None
