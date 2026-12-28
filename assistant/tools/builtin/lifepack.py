"""Time, reminders and the things the owner is trying to keep up.

Deliberately plain: a reminder that only exists in a model's context is not
a reminder, so all of this is written to disk and survives a restart.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _state_dir(cfg) -> Path:
    d = Path(str(cfg.get("paths.logs"))).parent / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


# Shared state is read and written under a lock, and replaced atomically:
# these files are touched by several tools at once now that handlers run in
# worker threads.
from ...kernel.jsonstate import load as _load, save as _save, update as _update


_DUR = re.compile(r"(\d+)\s*(s|sec|secs|second|seconds|m|min|mins|minute|minutes|"
                  r"h|hr|hrs|hour|hours|d|day|days)\b", re.I)


def parse_duration(text: str) -> float:
    """Seconds described in plain words: '20m', '1h 30m', '45 seconds'."""
    total = 0.0
    for n, unit in _DUR.findall(text or ""):
        u = unit.lower()
        mult = (1 if u.startswith("s") else
                60 if u.startswith("m") else
                3600 if u.startswith("h") else 86400)
        total += int(n) * mult
    return total


# Pending timers are held here: a bare create_task may be garbage collected
# while it sleeps, and a reminder that quietly vanishes is worse than none.
_live_timers: set = set()


def register_life(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    bus = ctx.assistant.bus

    async def _announce(text: str) -> None:
        """Say it out loud if voice is on, and always put it on screen."""
        from ...kernel.events import EventType
        bus.emit(EventType.STATUS, text=text)
        try:
            await ctx.assistant.tools.call(
                "notify", {"title": str(cfg.get("identity.name", "Jan")),
                           "message": text})
        except Exception:
            pass
        try:
            v = getattr(ctx.assistant, "_voice", None)
            if v is not None and getattr(v, "active", False):
                await v.speak(text)
        except Exception:
            pass

    # ---- 9 -------------------------------------------------------------
    @reg.tool("remind_me",
              "Set a reminder that fires on its own later -- 'in 20 minutes', 'tomorrow at 5pm', "
              "'friday 9 am', 'kal shaam 6 baje'. "
              "It survives a restart, and it speaks and shows a notification when due.",
              _obj({"what": STR, "when": STR}, ["what", "when"]), Tier.SAFE)
    async def remind_me(what: str, when: str) -> ToolResult:
        from ...memory.when import human, read
        if not what.strip():
            return ToolResult(False, "say what to remind you about.")
        m = read(when)
        if m is None:
            return ToolResult(False, f"could not read when out of {when!r}. "
                                     f"Try '20m', 'in 2 hours', 'tomorrow at 5pm' or 'friday 9 am'.")
        at = m.at if m.timed else m.at.replace(hour=9)     # only a day: that morning
        if at.date() == datetime.now().date() and not m.timed:
            return ToolResult(False, "today at what time?")
        if at.timestamp() <= time.time():
            return ToolResult(False, f"{human(at)} is already past.")
        due = at.timestamp()
        path = _state_dir(cfg) / "reminders.json"
        _update(path, lambda items: (items or []) + [
            {"what": what, "due": due, "set": time.time()}], [])

        return ToolResult(True, f"will remind you {human(at)}: {what}")

    # ---- 10 ------------------------------------------------------------
    @reg.tool("reminders",
              "Every reminder still waiting to fire.", _obj({}), Tier.SAFE)
    def reminders() -> ToolResult:
        items = _load(_state_dir(cfg) / "reminders.json", [])
        pending = sorted((r for r in items if r.get("due", 0) > time.time()),
                         key=lambda r: r["due"])
        if not pending:
            return ToolResult(True, "nothing pending.")
        out = []
        for r in pending:
            mins = (r["due"] - time.time()) / 60
            at = datetime.fromtimestamp(r["due"]).strftime("%H:%M")
            out.append(f"  {at} (in {mins:.0f} min): {r['what']}")
        return ToolResult(True, f"{len(pending)} reminder(s):\n" + "\n".join(out))

    # ---- 11 ------------------------------------------------------------
    @reg.tool("cancel_reminder",
              "Drop a pending reminder by a word from it, or 'all'.",
              _obj({"match": STR}, ["match"]), Tier.SAFE)
    def cancel_reminder(match: str) -> ToolResult:
        path = _state_dir(cfg) / "reminders.json"
        if match.strip().lower() == "all":
            before = _update(path, lambda items: [], [])
            cleared = len(_load(path, []) or [])
            return ToolResult(True, f"cleared every reminder.")
        counted = {"before": 0, "after": 0}

        def _drop(items):
            items = items or []
            counted["before"] = len(items)
            keep = [r for r in items
                    if match.lower() not in str(r.get("what", "")).lower()]
            counted["after"] = len(keep)
            return keep

        _update(path, _drop, [])
        gone = counted["before"] - counted["after"]
        return ToolResult(bool(gone), f"removed {gone} reminder(s) matching {match!r}"
                          if gone else f"nothing matched {match!r}")

    # ---- 12 ------------------------------------------------------------
    @reg.tool("track_habit",
              "Mark something done for today -- revision, gym, sleep by midnight. Keeps a "
              "streak so there is something to not break.",
              _obj({"habit": STR, "undo": BOOL}, ["habit"]), Tier.SAFE)
    def track_habit(habit: str, undo: bool = False) -> ToolResult:
        path = _state_dir(cfg) / "habits.json"
        key = habit.strip().lower()
        today = date.today().isoformat()

        def _mark(data):
            data = data or {}
            days = set(data.get(key, []))
            days.discard(today) if undo else days.add(today)
            data[key] = sorted(days)
            return data

        data = _update(path, _mark, {})
        days = set(data.get(key, []))

        streak, d = 0, date.today()
        while d.isoformat() in days:
            streak += 1
            d -= timedelta(days=1)
        if undo:
            return ToolResult(True, f"unmarked {habit!r} for today. Streak: {streak}.")
        return ToolResult(True, f"{habit!r} done today. "
                                + (f"{streak}-day streak." if streak > 1
                                   else "First day -- start of a streak."))

    # ---- 13 ------------------------------------------------------------
    @reg.tool("habits",
              "Every habit being tracked, with its current streak and how often it is kept.",
              _obj({"days": INT}), Tier.SAFE)
    def habits(days: int = 30) -> ToolResult:
        data = _load(_state_dir(cfg) / "habits.json", {})
        if not data:
            return ToolResult(True, "nothing tracked yet. Use track_habit to start one.")
        window = max(1, min(int(days), 365))
        out = []
        for name, marked in sorted(data.items()):
            done = set(marked)
            streak, d = 0, date.today()
            while d.isoformat() in done:
                streak += 1
                d -= timedelta(days=1)
            recent = sum(1 for i in range(window)
                         if (date.today() - timedelta(days=i)).isoformat() in done)
            out.append(f"  {name:<22} streak {streak:<4} "
                       f"{recent}/{window} days  ({100 * recent // window}%)")
        return ToolResult(True, "\n".join(out))

    # ---- 14 ------------------------------------------------------------
    @reg.tool("time_left",
              "How long until a date -- an exam, a deadline, a birthday. Counts in days and "
              "weeks, which is how people actually think about it.",
              _obj({"what": STR, "when": STR}, ["when"]), Tier.SAFE)
    def time_left(when: str, what: str = "") -> ToolResult:
        from ...memory.calendar import parse_date
        try:
            iso = parse_date(when)
            target = date.fromisoformat(iso) if iso else None
        except Exception:
            target = None
        if target is None:
            return ToolResult(False, f"could not read a date out of {when!r}. "
                                     f"Try '14 feb', '25/12', or '2027-03-01'.")
        days = (target - date.today()).days
        label = what or str(when)
        if days < 0:
            return ToolResult(True, f"{label} was {-days} day(s) ago "
                                    f"({target.isoformat()}).")
        if days == 0:
            return ToolResult(True, f"{label} is today.")
        weeks = days / 7
        return ToolResult(True, f"{label}: {days} day(s) away "
                                f"({weeks:.1f} weeks) -- {target.isoformat()}, "
                                f"a {target.strftime('%A')}.")
