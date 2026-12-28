"""Dates, numbers, conversions and data wrangling. All exact, none guessed."""

from __future__ import annotations

import json
import random
import re
import secrets
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _parse_day(text: str) -> date | None:
    from ...memory.when import day_of
    return day_of(text)


def register_data(reg: Registry, ctx) -> None:

    # ---- 22 ------------------------------------------------------------
    @reg.tool("days_between",
              "How many days between two dates, in days, weeks and working days. For "
              "deadlines and how long something actually took.",
              _obj({"from_date": STR, "to_date": STR}, ["from_date"]), Tier.SAFE)
    def days_between(from_date: str, to_date: str = "") -> ToolResult:
        a = _parse_day(from_date)
        b = _parse_day(to_date) if to_date else date.today()
        if a is None:
            return ToolResult(False, f"could not read a date out of {from_date!r}.")
        if b is None:
            return ToolResult(False, f"could not read a date out of {to_date!r}.")
        if a > b:
            a, b = b, a
        days = (b - a).days
        workdays = sum(1 for i in range(days)
                       if (a + timedelta(days=i)).weekday() < 5)
        return ToolResult(True,
                          f"{a.isoformat()} ({a:%A}) to {b.isoformat()} ({b:%A})\n"
                          f"  {days} days = {days / 7:.1f} weeks "
                          f"= {days / 30.44:.1f} months\n"
                          f"  {workdays} working days (Mon-Fri)")

    # ---- 23 ------------------------------------------------------------
    @reg.tool("world_time",
              "What time it is somewhere else, and the difference from here. For working "
              "out when it is reasonable to message someone.",
              _obj({"place": STR}), Tier.SAFE)
    def world_time(place: str = "") -> ToolResult:
        zones = {
            "utc": 0, "london": 0, "uk": 0, "lisbon": 0,
            "paris": 1, "berlin": 1, "madrid": 1, "rome": 1, "amsterdam": 1,
            "cairo": 2, "athens": 2, "helsinki": 2, "johannesburg": 2,
            "moscow": 3, "istanbul": 3, "nairobi": 3, "dubai": 4,
            "karachi": 5, "india": 5.5, "delhi": 5.5, "mumbai": 5.5,
            "bangalore": 5.5, "kolkata": 5.5, "chennai": 5.5,
            "dhaka": 6, "bangkok": 7, "jakarta": 7, "singapore": 8,
            "beijing": 8, "shanghai": 8, "hong kong": 8, "perth": 8,
            "tokyo": 9, "seoul": 9, "sydney": 11, "melbourne": 11,
            "auckland": 13, "honolulu": -10, "anchorage": -9,
            "los angeles": -8, "san francisco": -8, "seattle": -8,
            "denver": -7, "chicago": -6, "mexico city": -6,
            "new york": -5, "toronto": -5, "boston": -5,
            "sao paulo": -3, "buenos aires": -3,
        }
        here = datetime.now()
        here_off = -(datetime.now().astimezone().utcoffset().total_seconds() / 3600
                     * -1)
        if not place:
            body = [f"here: {here:%a %d %b %H:%M}"]
            for name in ("utc", "london", "new york", "san francisco", "tokyo"):
                t = datetime.now(timezone.utc) + timedelta(hours=zones[name])
                body.append(f"  {name:<14} {t:%a %H:%M}")
            return ToolResult(True, "\n".join(body))
        key = place.strip().lower()
        if key not in zones:
            near = [z for z in zones if key[:4] in z][:5]
            return ToolResult(False, f"no offset known for {place!r}."
                              + (f" Did you mean: {', '.join(near)}?" if near else
                                 " Try a major city."))
        there = datetime.now(timezone.utc) + timedelta(hours=zones[key])
        diff = zones[key] - here_off
        rel = ("the same time as here" if abs(diff) < 0.1 else
               f"{abs(diff):.1f}h {'ahead of' if diff > 0 else 'behind'} here")
        hour = there.hour
        sane = ("a reasonable hour" if 8 <= hour < 22 else
                "the middle of the night there -- probably not now")
        return ToolResult(True, f"{place.title()}: {there:%a %d %b %H:%M}\n"
                                f"  here:  {here:%a %d %b %H:%M}\n"
                                f"  {rel}\n  {sane}")

    # ---- 24 ------------------------------------------------------------
    @reg.tool("percentage",
              "Percentage sums done properly: what percent of what, a change between two "
              "numbers, or a percentage off a price.",
              _obj({"a": NUM, "b": NUM, "mode": STR}, ["a", "b"]), Tier.SAFE)
    def percentage(a: float, b: float, mode: str = "of") -> ToolResult:
        m = (mode or "of").lower()
        try:
            a, b = float(a), float(b)
        except (TypeError, ValueError):
            return ToolResult(False, "both values have to be numbers.")
        if m in ("of", "percent_of"):
            if b == 0:
                return ToolResult(False, "cannot take a percentage of zero.")
            return ToolResult(True, f"{a} is {a / b * 100:.2f}% of {b}")
        if m in ("change", "difference"):
            if a == 0:
                return ToolResult(False, "a change from zero has no percentage.")
            ch = (b - a) / abs(a) * 100
            return ToolResult(True, f"{a} -> {b} is a "
                                    f"{abs(ch):.2f}% {'increase' if ch >= 0 else 'decrease'}")
        if m in ("off", "discount"):
            return ToolResult(True, f"{b}% off {a} = {a * (1 - b / 100):.2f} "
                                    f"(saving {a * b / 100:.2f})")
        if m in ("add", "plus", "tax"):
            return ToolResult(True, f"{a} plus {b}% = {a * (1 + b / 100):.2f}")
        return ToolResult(False, f"unknown mode {mode!r}. "
                                 f"Try: of, change, off, add.")

    # ---- 25 ------------------------------------------------------------
    @reg.tool("pick_random",
              "Choose fairly between options, roll dice, or pick a number. Uses a secure "
              "random source, so it is genuinely unbiased.",
              _obj({"options": {"type": "array", "items": STR},
                    "low": INT, "high": INT, "count": INT}), Tier.SAFE)
    def pick_random(options: list | None = None, low: int = 0, high: int = 0,
                    count: int = 1) -> ToolResult:
        n = max(1, min(int(count), 50))
        if options:
            opts = [str(o) for o in options if str(o).strip()]
            if not opts:
                return ToolResult(False, "no options to choose from.")
            if n >= len(opts):
                shuffled = opts[:]
                random.SystemRandom().shuffle(shuffled)
                return ToolResult(True, "in random order:\n"
                                  + "\n".join(f"  {i}. {o}"
                                              for i, o in enumerate(shuffled, 1)))
            picked = random.SystemRandom().sample(opts, n)
            return ToolResult(True, ("picked: " + ", ".join(picked)) if n > 1
                              else f"picked: {picked[0]}")
        if high or low:
            lo, hi = (int(low), int(high)) if int(high) > int(low) else \
                (int(high), int(low))
            rolls = [secrets.randbelow(hi - lo + 1) + lo for _ in range(n)]
            return ToolResult(True, f"{', '.join(str(r) for r in rolls)}"
                              + (f"  (total {sum(rolls)})" if n > 1 else ""))
        return ToolResult(False, "give either options to choose from, "
                                 "or a low and high number.")

    # ---- 26 ------------------------------------------------------------
    @reg.tool("convert_number",
              "Convert a number between decimal, binary, hexadecimal and octal.",
              _obj({"value": STR, "from_base": INT, "to_base": INT}, ["value"]),
              Tier.SAFE)
    def convert_number(value: str, from_base: int = 0, to_base: int = 0) -> ToolResult:
        v = value.strip().lower().replace(" ", "")
        base = int(from_base) if from_base else (
            16 if v.startswith("0x") else 2 if v.startswith("0b")
            else 8 if v.startswith("0o") else 10)
        try:
            num = int(v, base)
        except ValueError:
            return ToolResult(False, f"{value!r} is not a valid base-{base} number.")
        if to_base:
            tb = int(to_base)
            digits = "0123456789abcdefghijklmnopqrstuvwxyz"
            if not 2 <= tb <= 36:
                return ToolResult(False, "the target base has to be between 2 and 36.")
            n, out = abs(num), ""
            while n:
                out = digits[n % tb] + out
                n //= tb
            out = out or "0"
            return ToolResult(True, f"{value} (base {base}) = {out} (base {tb})")
        return ToolResult(True, f"{value} (base {base}) =\n"
                                f"  decimal: {num:,}\n"
                                f"  hex:     0x{num:X}\n"
                                f"  binary:  0b{num:b}\n"
                                f"  octal:   0o{num:o}")

    # ---- 27 ------------------------------------------------------------
    @reg.tool("sort_lines",
              "Sort, number, de-duplicate or reverse a list of lines. For tidying anything "
              "pasted in.",
              _obj({"text": STR, "unique": BOOL, "reverse": BOOL, "numeric": BOOL,
                    "number_them": BOOL}, ["text"]), Tier.SAFE)
    def sort_lines(text: str, unique: bool = False, reverse: bool = False,
                   numeric: bool = False, number_them: bool = False) -> ToolResult:
        lines = [l.rstrip() for l in (text or "").splitlines() if l.strip()]
        if not lines:
            return ToolResult(False, "no lines given.")
        before = len(lines)
        if unique:
            lines = list(dict.fromkeys(lines))
        if numeric:
            def key(l: str):
                m = re.search(r"-?\d+(?:\.\d+)?", l)
                return (0, float(m.group())) if m else (1, 0.0)
            lines.sort(key=key, reverse=reverse)
        else:
            lines.sort(key=str.lower, reverse=reverse)
        out = [f"{i}. {l}" for i, l in enumerate(lines, 1)] if number_them else lines
        note = f"  ({before - len(lines)} duplicate(s) removed)" if unique and \
            before != len(lines) else ""
        return ToolResult(True, "\n".join(out) + ("\n" + note if note else ""))

    # ---- 28 ------------------------------------------------------------
    @reg.tool("query_json",
              "Pull a value out of JSON by path, such as `data.items.0.name`, without "
              "printing the whole document.",
              _obj({"path_expr": STR, "text": STR, "file": STR}, ["path_expr"]),
              Tier.SAFE)
    def query_json(path_expr: str, text: str = "", file: str = "") -> ToolResult:
        raw = text
        if file:
            p = Path(file)
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            try:
                raw = p.read_text(encoding="utf-8", errors="replace")
            except OSError as e:
                return ToolResult(False, f"cannot read {p}: {e}")
        if not raw:
            return ToolResult(False, "give JSON text or a file.")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            return ToolResult(False, f"not valid JSON: {e}")
        cur = data
        walked = []
        for part in [p for p in path_expr.replace("[", ".").replace("]", "")
                     .split(".") if p]:
            walked.append(part)
            try:
                cur = cur[int(part)] if part.lstrip("-").isdigit() else cur[part]
            except (KeyError, IndexError, TypeError):
                here = ".".join(walked[:-1]) or "the top level"
                opts = (list(cur)[:12] if isinstance(cur, dict) else
                        f"a list of {len(cur)}" if isinstance(cur, list) else
                        type(cur).__name__)
                return ToolResult(False, f"{part!r} is not in {here}. "
                                         f"There: {opts}")
        return ToolResult(True, json.dumps(cur, indent=2, ensure_ascii=False)[:4000]
                          if isinstance(cur, (dict, list)) else str(cur))

    # ---- 29 ------------------------------------------------------------
    @reg.tool("average",
              "The average, middle, spread and total of a list of numbers -- pasted in, "
              "or as a column of text.",
              _obj({"numbers": STR}, ["numbers"]), Tier.SAFE)
    def average(numbers: str) -> ToolResult:
        import statistics
        vals = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", numbers or "")]
        if not vals:
            return ToolResult(False, "no numbers found in that.")
        if len(vals) == 1:
            return ToolResult(True, f"just the one number: {vals[0]}")
        body = [f"{len(vals)} numbers",
                f"  total:   {sum(vals):,.4g}",
                f"  mean:    {statistics.fmean(vals):,.4g}",
                f"  median:  {statistics.median(vals):,.4g}",
                f"  range:   {min(vals):,.4g} to {max(vals):,.4g}"]
        if len(vals) > 1:
            body.append(f"  spread:  {statistics.stdev(vals):,.4g} "
                        f"(standard deviation)")
        return ToolResult(True, "\n".join(body))
