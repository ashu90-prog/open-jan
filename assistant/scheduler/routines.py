"""Background routines: "every weekday at 8, summarise the tech news".

Deliberately small. A routine is a cron-ish spec plus a prompt, run through the
same `ask()` path as anything typed, so a routine can use every tool. Results
land in the vault and as a notification, not in a window nobody is looking at.

Routines are defined in config under `scheduler.routines`:

    scheduler:
      enabled: true
      routines:
        - name: morning
          at: "08:00"
          days: [mon, tue, wed, thu, fri]
          prompt: "Summarise yesterday's CHANGELOG entries and list open commitments."
          speak: false
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field

DAYS = {"mon": 0, "tue": 1, "wed": 2, "thu": 3, "fri": 4, "sat": 5, "sun": 6}


@dataclass
class Routine:
    name: str
    at: str
    prompt: str
    days: list[str] = field(default_factory=list)
    speak: bool = False
    last_run: str = ""

    def due(self, now: time.struct_time) -> bool:
        stamp = time.strftime("%Y-%m-%d", now) + " " + self.at
        if self.last_run == stamp:
            return False
        if self.days:
            allowed = {DAYS[d] for d in self.days if d in DAYS}
            if now.tm_wday not in allowed:
                return False
        try:
            hh, mm = (int(x) for x in self.at.split(":"))
        except ValueError:
            return False
        # Fire within the minute, and never twice for the same slot.
        return (now.tm_hour, now.tm_min) == (hh, mm)


class Scheduler:
    def __init__(self, assistant):
        self.a = assistant
        self.routines = self._load()
        self._task: asyncio.Task | None = None

    def _load(self) -> list[Routine]:
        out = []
        for r in (self.a.cfg.get("scheduler.routines") or []):
            try:
                # `when: "monday 18:30"` is how add_routine is spoken to; the
                # loop needs a day list and a bare HH:MM. Routines saved in the
                # old shape were silently skipped here and never once ran.
                days = [str(d)[:3].lower() for d in (r.get("days") or [])]
                at = str(r.get("at") or "")
                for word in str(r.get("when") or "").lower().split():
                    if ":" in word:
                        at = at or word
                    elif word in ("weekdays", "weekday"):
                        days += ["mon", "tue", "wed", "thu", "fri"]
                    elif word[:3] in DAYS:
                        days.append(word[:3])
                if not at:
                    continue
                out.append(Routine(name=str(r["name"]), at=at,
                                   prompt=str(r["prompt"]), days=days,
                                   speak=bool(r.get("speak"))))
            except (KeyError, TypeError):
                continue
        return out

    def start(self) -> None:
        if not self.a.cfg.get("scheduler.enabled", True) or not self.routines:
            return
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._loop())

    def reload(self) -> int:
        """Pick up routines added or removed while running."""
        seen = {r.name: r.last_run for r in self.routines}
        self.routines = self._load()
        for r in self.routines:
            r.last_run = seen.get(r.name, "")
        self.start()
        return len(self.routines)

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass

    async def _loop(self) -> None:
        from ..kernel.events import EventType
        while True:
            now = time.localtime()
            for r in self.routines:
                if not r.due(now):
                    continue
                r.last_run = time.strftime("%Y-%m-%d", now) + " " + r.at
                self.a.bus.emit(EventType.STATUS, text=f"routine {r.name} firing")
                # Never interrupt the owner mid-turn (GLaDOS: background yields).
                while self.a.occupied:
                    await asyncio.sleep(5)
                try:
                    answer = await self.a.ask(r.prompt)
                    self.a.vault.append_daily(f"**Routine `{r.name}`**\n\n{answer[:1500]}")
                    await self.a.tools.call("notify", {"title": f"{r.name}",
                                                       "message": answer[:150]})
                except Exception as e:
                    self.a.bus.emit(EventType.ERROR, text=f"routine {r.name} failed: {e}")
            await asyncio.sleep(30)
