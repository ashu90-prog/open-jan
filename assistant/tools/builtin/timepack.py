"""Time: stopwatches, logs, calendars and when things fall."""

from __future__ import annotations

import time
from datetime import date, datetime, timedelta
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _state(cfg) -> Path:
    d = Path(str(cfg.get("paths.logs"))).parent / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


def _human(sec: float) -> str:
    sec = int(sec)
    h, rem = divmod(sec, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}h {m}m {s}s"
    return f"{m}m {s}s" if m else f"{s}s"


def register_time(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    @reg.tool("stopwatch",
              "Start, stop or check a named stopwatch -- for timing how long something "
              "actually takes rather than guessing.",
              _obj({"name": STR, "action": STR}), Tier.SAFE)
    def stopwatch(name: str = "default", action: str = "") -> ToolResult:
        p = _state(cfg) / "stopwatches.json"
        key = name.strip().lower() or "default"
        act = (action or "").strip().lower()
        now = time.time()
        if act in ("start", "restart", ""):
            running = (_load(p, {}) or {}).get(key)
            if running and not act:
                return ToolResult(True, f"{key}: running for "
                                        f"{_human(now - running['started'])}")
            _update(p, lambda cur: {**(cur or {}),
                                    key: {"started": now}}, {})
            return ToolResult(True, f"{key}: started.")
        if act in ("stop", "finish", "end"):
            data = _load(p, {}) or {}
            rec = data.get(key)
            if not rec:
                return ToolResult(False, f"no stopwatch called {key!r} is running.")
            elapsed = now - rec["started"]
            _update(p, lambda cur: {k: v for k, v in (cur or {}).items()
                                    if k != key}, {})
            # Keep a record, so "how long did that take" has an answer later.
            _update(_state(cfg) / "time_log.json",
                    lambda cur: (cur or []) + [
                        {"what": key, "seconds": round(elapsed, 1),
                         "on": date.today().isoformat()}], [])
            return ToolResult(True, f"{key}: {_human(elapsed)}  (logged)")
        if act == "list":
            data = _load(p, {}) or {}
            if not data:
                return ToolResult(True, "no stopwatches running.")
            return ToolResult(True, "\n".join(
                f"  {k}: {_human(now - v['started'])}" for k, v in data.items()))
        return ToolResult(False, "try: start, stop, list.")

    @reg.tool("time_log",
              "What time has gone on, from stopwatches and focus sessions.",
              _obj({"days": INT}), Tier.SAFE)
    def time_log(days: int = 7) -> ToolResult:
        rows = _load(_state(cfg) / "time_log.json", []) or []
        if not rows:
            return ToolResult(True, "nothing timed yet. Use stopwatch to start.")
        cutoff = (date.today() - timedelta(days=max(1, int(days)))).isoformat()
        recent = [r for r in rows if r.get("on", "") >= cutoff]
        if not recent:
            return ToolResult(True, f"nothing timed in the last {days} days.")
        by: dict[str, float] = {}
        for r in recent:
            by[r["what"]] = by.get(r["what"], 0) + float(r.get("seconds", 0))
        total = sum(by.values())
        body = [f"last {days} days: {_human(total)} across {len(recent)} sessions"]
        for what, secs in sorted(by.items(), key=lambda kv: -kv[1]):
            # A stopwatch stopped the instant it started logs zero seconds, so
            # the total can legitimately be zero.
            share = f"  ({secs / total * 100:.0f}%)" if total > 0 else ""
            body.append(f"  {_human(secs):>12}  {what}{share}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("age_of",
              "How old something or someone is, exactly -- years, months and days.",
              _obj({"birth_date": STR}, ["birth_date"]), Tier.SAFE)
    def age_of(birth_date: str) -> ToolResult:
        from .datapack import _parse_day
        born = _parse_day(birth_date)
        if born is None:
            return ToolResult(False, f"could not read a date out of {birth_date!r}.")
        today = date.today()
        if born > today:
            return ToolResult(False, f"{born.isoformat()} is in the future.")
        years = today.year - born.year
        months = today.month - born.month
        days = today.day - born.day
        if days < 0:
            months -= 1
            prev = (today.replace(day=1) - timedelta(days=1)).day
            days += prev
        if months < 0:
            years -= 1
            months += 12
        total_days = (today - born).days
        nxt = born.replace(year=today.year)
        if nxt < today:
            nxt = born.replace(year=today.year + 1)
        return ToolResult(True,
                          f"born {born.isoformat()} ({born:%A})\n"
                          f"  {years} years, {months} months, {days} days\n"
                          f"  {total_days:,} days in all\n"
                          f"  next anniversary: {nxt.isoformat()} "
                          f"({(nxt - today).days} days away)")

    @reg.tool("next_weekday",
              "The date of the next Monday, Friday, or any weekday -- and optionally "
              "several of them.",
              _obj({"day": STR, "count": INT}, ["day"]), Tier.SAFE)
    def next_weekday(day: str, count: int = 1) -> ToolResult:
        names = ["monday", "tuesday", "wednesday", "thursday", "friday",
                 "saturday", "sunday"]
        want = day.strip().lower()[:3]
        idx = next((i for i, n in enumerate(names) if n.startswith(want)), -1)
        if idx < 0:
            return ToolResult(False, f"{day!r} is not a weekday.")
        ahead = (idx - date.today().weekday()) % 7 or 7
        first = date.today() + timedelta(days=ahead)
        n = max(1, min(int(count), 12))
        dates = [first + timedelta(weeks=i) for i in range(n)]
        return ToolResult(True, "\n".join(
            f"  {d.isoformat()} ({d:%A} {d.day} {d:%B})" + (f"  -- in {(n0 := (d - date.today()).days)} day{'s' * (n0 != 1)}"
                                                if i == 0 else "")
            for i, d in enumerate(dates)))

    @reg.tool("week_info",
              "Which week of the year this is, how much of the year has gone, and what is "
              "left -- useful when a term or a plan is measured in weeks.",
              _obj({"when": STR}), Tier.SAFE)
    def week_info(when: str = "") -> ToolResult:
        from .datapack import _parse_day
        d = _parse_day(when) if when else date.today()
        if d is None:
            return ToolResult(False, f"could not read a date out of {when!r}.")
        iso_year, iso_week, iso_day = d.isocalendar()
        start = d - timedelta(days=iso_day - 1)
        year_day = d.timetuple().tm_yday
        in_year = 366 if (d.year % 4 == 0 and (d.year % 100 or d.year % 400 == 0)) else 365
        return ToolResult(True,
                          f"{d.isoformat()} ({d:%A})\n"
                          f"  week {iso_week} of {iso_year}, "
                          f"starting {start.isoformat()}\n"
                          f"  day {year_day} of {in_year} "
                          f"({year_day / in_year * 100:.0f}% through the year)\n"
                          f"  {in_year - year_day} days left this year")

    @reg.tool("add_time",
              "Add or subtract time from a date: '3 weeks', '-10 days', '2 months'.",
              _obj({"start": STR, "change": STR}, ["change"]), Tier.SAFE)
    def add_time(change: str, start: str = "") -> ToolResult:
        import re
        from .datapack import _parse_day
        from ...memory.when import read, shift, spans
        small = [x for x in spans(change) if x[1][0] in "shmg" and not x[1].startswith(("mo", "mah", "sa"))]
        if small:                              # hours or minutes: keep the clock
            m = read(start) if start else None
            if start and m is None:
                return ToolResult(False, f"could not read a time out of {start!r}.")
            at = was = m.at if m else datetime.now()
            for n, u in spans(change):
                at = shift(at, n, u)
            return ToolResult(True, f"{was:%Y-%m-%d %H:%M} {change} = {at:%Y-%m-%d %H:%M} ({at:%A})")
        d = _parse_day(start) if start else date.today()
        if d is None:
            return ToolResult(False, f"could not read a date out of {start!r}.")
        total = timedelta()
        months = 0
        for num, unit in re.findall(r"(-?\d+)\s*(day|week|month|year)s?", change, re.I):
            n, u = int(num), unit.lower()
            if u == "day":
                total += timedelta(days=n)
            elif u == "week":
                total += timedelta(weeks=n)
            elif u == "month":
                months += n
            else:
                months += n * 12
        if not total and not months:
            return ToolResult(False, f"could not read a duration out of {change!r}. "
                                     f"Write it like '3 weeks', '2 hours' or '-10 days'.")
        out = d + total
        if months:
            m = out.month - 1 + months
            y = out.year + m // 12
            m = m % 12 + 1
            # Clamp to the end of a short month rather than overflowing.
            last = [31, 29 if (y % 4 == 0 and (y % 100 or y % 400 == 0)) else 28,
                    31, 30, 31, 30, 31, 31, 30, 31, 30, 31][m - 1]
            out = date(y, m, min(out.day, last))
        return ToolResult(True, f"{d.isoformat()} {change} = {out.isoformat()} "
                                f"({out:%A %d %B %Y})\n"
                                f"  {(out - date.today()).days:+} days from today")

    @reg.tool("sun_times",
              "Sunrise and sunset for a latitude and longitude, worked out locally with "
              "no service to call.",
              _obj({"lat": NUM, "lon": NUM, "when": STR}), Tier.SAFE)
    def sun_times(lat: float = 28.61, lon: float = 77.21, when: str = "") -> ToolResult:
        import math
        from .datapack import _parse_day
        d = _parse_day(when) if when else date.today()
        if d is None:
            return ToolResult(False, f"could not read a date out of {when!r}.")
        n = d.timetuple().tm_yday
        # The standard simplified sunrise equation.
        decl = 23.44 * math.sin(math.radians(360 / 365 * (n - 81)))
        try:
            ha = math.degrees(math.acos(
                -math.tan(math.radians(lat)) * math.tan(math.radians(decl))))
        except ValueError:
            return ToolResult(True, f"at latitude {lat} on {d.isoformat()} the sun "
                                    f"either never rises or never sets.")
        solar_noon = 12 - lon / 15
        offset = datetime.now().astimezone().utcoffset().total_seconds() / 3600
        rise = solar_noon - ha / 15 + offset
        setting = solar_noon + ha / 15 + offset

        def clock(h: float) -> str:
            h %= 24
            return f"{int(h):02d}:{int((h % 1) * 60):02d}"

        return ToolResult(True,
                          f"{d.isoformat()} at {lat:.2f}, {lon:.2f}\n"
                          f"  sunrise {clock(rise)}, sunset {clock(setting)}\n"
                          f"  daylight {_human((setting - rise) * 3600)}\n"
                          f"  (calculated, so a minute or two out)")

    @reg.tool("countdown_timer",
              "A timer that counts down and tells you when it is done -- unlike remind_me "
              "it reports the time left while it waits.",
              _obj({"minutes": NUM, "label": STR}, ["minutes"]), Tier.SAFE)
    async def countdown_timer(minutes: float, label: str = "") -> ToolResult:
        import asyncio
        secs = max(1.0, min(float(minutes) * 60, 1800))
        if secs > 120:
            return ToolResult(False, f"{minutes:g} minutes is too long to sit and "
                                     f"wait. Use remind_me, which fires on its own.")
        await asyncio.sleep(secs)
        text = f"{label or 'timer'}: {_human(secs)} is up."
        try:
            await ctx.assistant.tools.call("notify", {"message": text})
        except Exception:
            pass
        return ToolResult(True, text)

    @reg.tool("month_calendar",
              "A month laid out as a calendar, with today marked.",
              _obj({"month": INT, "year": INT}), Tier.SAFE)
    def month_calendar(month: int = 0, year: int = 0) -> ToolResult:
        import calendar
        today = date.today()
        m = int(month) or today.month
        y = int(year) or today.year
        if not 1 <= m <= 12:
            return ToolResult(False, "the month has to be between 1 and 12.")
        cal = calendar.Calendar(firstweekday=0)
        lines = [f"{calendar.month_name[m]} {y}", "Mo Tu We Th Fr Sa Su"]
        for week in cal.monthdayscalendar(y, m):
            row = []
            for d in week:
                if d == 0:
                    row.append("  ")
                elif (d, m, y) == (today.day, today.month, today.year):
                    row.append(f"[{d}" if d < 10 else f"[{d}")
                else:
                    row.append(f"{d:2}")
            lines.append(" ".join(row))
        return ToolResult(True, "\n".join(lines)
                          + ("\n(today is marked with [)" if (m, y) ==
                             (today.month, today.year) else ""))

    @reg.tool("time_until",
              "How long until a time today or tomorrow -- '18:30', '6pm'. For 'how long "
              "have I got'.",
              _obj({"when": STR}, ["when"]), Tier.SAFE)
    def time_until(when: str) -> ToolResult:
        from ...memory.when import human, read
        now = datetime.now()
        m = read(when, now)
        if m is None:
            return ToolResult(False, f"could not read a time out of {when!r}. "
                                     f"Try '18:30', '6pm', 'tomorrow' or '14 feb 2027'.")
        if not m.timed:
            days = (m.day - now.date()).days
            return ToolResult(True, f"{m.day:%A} {m.day.day} {m.day:%B %Y} is "
                              + ("today" if not days else f"{days} day{'s' * (days != 1)} away" if days > 0
                                 else f"{-days} day{'s' * (days != -1)} ago"))
        target = m.at
        if target < now:
            return ToolResult(True, f"{human(target)} was {_human((now - target).total_seconds())} ago")
        left = (target - now).total_seconds()
        return ToolResult(True, f"{human(target)} is {_human(left)} away")
