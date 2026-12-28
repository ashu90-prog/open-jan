"""Showing data as something you can actually look at, in text."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}

BLOCKS = " ▁▂▃▄▅▆▇█"


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _nums(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text or "")]


def _bars(pairs: list[tuple[str, float]], width: int = 40) -> list[str]:
    if not pairs:
        return []
    top = max(abs(v) for _l, v in pairs) or 1
    label_w = min(max(len(l) for l, _v in pairs), 24)
    out = []
    for label, value in pairs:
        filled = int(abs(value) / top * width)
        bar = "█" * filled + "·" * (width - filled)
        out.append(f"  {label[:label_w].ljust(label_w)} {bar} {value:,.6g}")
    return out


def register_chart(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    def S(n: str) -> Path:
        return Path(str(cfg.get("paths.logs"))).parent / "state" / n

    @reg.tool("bar_chart",
              "Draw numbers as a bar chart in text, so a set of figures can be compared "
              "at a glance. Takes 'label value' lines, or plain numbers.",
              _obj({"data": STR, "width": INT, "sort": BOOL}, ["data"]), Tier.SAFE)
    def bar_chart(data: str, width: int = 40, sort: bool = False) -> ToolResult:
        pairs = []
        for line in data.splitlines():
            if not line.strip():
                continue
            nums = _nums(line)
            if not nums:
                continue
            label = re.sub(r"[-+]?\d+(?:\.\d+)?", "", line).strip(" :,\t|") \
                or f"item {len(pairs) + 1}"
            pairs.append((label, nums[-1]))
        if not pairs:
            vals = _nums(data)
            pairs = [(str(i + 1), v) for i, v in enumerate(vals)]
        if not pairs:
            return ToolResult(False, "no numbers found. Give lines like "
                                     "'Monday 12'.")
        if sort:
            pairs.sort(key=lambda p: -p[1])
        w = max(10, min(int(width), 70))
        total = sum(v for _l, v in pairs)
        body = _bars(pairs[:40], w)
        body.append("")
        body.append(f"  total {total:,.6g}   mean {total / len(pairs):,.6g}   "
                    f"max {max(v for _l, v in pairs):,.6g}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("sparkline",
              "A compact one-line graph of a series of numbers -- for seeing a trend "
              "without a chart.",
              _obj({"numbers": STR}, ["numbers"]), Tier.SAFE)
    def sparkline(numbers: str) -> ToolResult:
        vals = _nums(numbers)
        if len(vals) < 2:
            return ToolResult(False, "give at least two numbers.")
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1
        line = "".join(BLOCKS[min(8, max(1, int((v - lo) / span * 8) + 1))]
                       for v in vals[:200])
        first, last = vals[0], vals[-1]
        change = (last - first) / abs(first) * 100 if first else 0
        return ToolResult(True, f"  {line}\n"
                                f"  {len(vals)} points, {lo:,.6g} to {hi:,.6g}\n"
                                f"  {first:,.6g} -> {last:,.6g} "
                                f"({change:+.1f}%)")

    @reg.tool("histogram",
              "Group numbers into buckets and show the distribution -- for seeing where "
              "a set of values actually sits.",
              _obj({"numbers": STR, "buckets": INT}, ["numbers"]), Tier.SAFE)
    def histogram(numbers: str, buckets: int = 10) -> ToolResult:
        vals = _nums(numbers)
        if len(vals) < 3:
            return ToolResult(False, "give at least three numbers.")
        n = max(3, min(int(buckets), 30))
        lo, hi = min(vals), max(vals)
        span = (hi - lo) or 1
        counts = [0] * n
        for v in vals:
            idx = min(n - 1, int((v - lo) / span * n))
            counts[idx] += 1
        pairs = []
        for i, c in enumerate(counts):
            a = lo + span * i / n
            b = lo + span * (i + 1) / n
            pairs.append((f"{a:,.4g}..{b:,.4g}", float(c)))
        body = [f"{len(vals)} values from {lo:,.6g} to {hi:,.6g}:"]
        body += _bars(pairs, 36)
        import statistics
        body.append("")
        body.append(f"  mean {statistics.fmean(vals):,.6g}, "
                    f"median {statistics.median(vals):,.6g}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("progress_bars",
              "Several things as progress bars side by side -- goals, syllabus, habits, "
              "anything with a fraction.",
              _obj({"data": STR}, ["data"]), Tier.SAFE)
    def progress_bars(data: str) -> ToolResult:
        rows = []
        for line in data.splitlines():
            if not line.strip():
                continue
            m = re.search(r"(-?\d+(?:\.\d+)?)\s*(?:/|of|out of)\s*(-?\d+(?:\.\d+)?)",
                          line, re.I)
            if m:
                got, total = float(m.group(1)), float(m.group(2))
                label = line[:m.start()].strip(" :,\t|") or "item"
            else:
                nums = _nums(line)
                if not nums:
                    continue
                got, total = nums[0], 100.0
                label = re.sub(r"[-+]?\d+(?:\.\d+)?%?", "", line).strip(" :,\t|")
            pct = got / total * 100 if total else 0
            rows.append((label, pct, got, total))
        if not rows:
            return ToolResult(False, "give lines like 'Maths 12/20' or "
                                     "'Revision 60%'.")
        width = 28
        label_w = min(max(len(r[0]) for r in rows), 22)
        body = []
        for label, pct, got, total in rows[:30]:
            filled = int(max(0, min(pct, 100)) / 100 * width)
            bar = "█" * filled + "·" * (width - filled)
            body.append(f"  {label[:label_w].ljust(label_w)} [{bar}] "
                        f"{pct:5.1f}%  {got:g}/{total:g}")
        done = sum(1 for _l, p, _g, _t in rows if p >= 100)
        body.append(f"\n  {done} of {len(rows)} complete; "
                    f"average {sum(r[1] for r in rows) / len(rows):.0f}%")
        return ToolResult(True, "\n".join(body))

    @reg.tool("calendar_heatmap",
              "A month-by-month view of which days something happened -- habits, commits, "
              "study. Shows a pattern a list cannot.",
              _obj({"habit": STR, "days": INT}), Tier.SAFE)
    def calendar_heatmap(habit: str = "", days: int = 70) -> ToolResult:
        habits = _load(S("habits.json"), {}) or {}
        if not habits:
            return ToolResult(True, "nothing tracked yet.")
        name = habit.strip().lower()
        if name and name not in habits:
            near = [k for k in habits if name in k]
            if not near:
                return ToolResult(False, f"nothing tracked called {habit!r}. "
                                         f"Have: {', '.join(habits)}")
            name = near[0]
        which = [name] if name else list(habits)
        span = max(14, min(int(days), 365))
        today = date.today()
        body = []
        for h in which[:6]:
            done = set(habits[h])
            cells = []
            for i in range(span - 1, -1, -1):
                d = today - timedelta(days=i)
                cells.append("█" if d.isoformat() in done else "·")
            # One row a week, Monday first, so the columns line up as weekdays.
            body.append(f"{h}  ({sum(1 for c in cells if c == '█')}/{span} days)")
            start_pad = (today - timedelta(days=span - 1)).weekday()
            grid = ["·"] * start_pad + cells
            for wk in range(0, len(grid), 7):
                body.append("    " + " ".join(grid[wk:wk + 7]))
            body.append("    M T W T F S S")
            body.append("")
        return ToolResult(True, "\n".join(body))

    @reg.tool("compare_series",
              "Two sets of numbers side by side, with the difference between them -- "
              "before and after, planned and actual.",
              _obj({"a": STR, "b": STR, "labels": STR}, ["a", "b"]), Tier.SAFE)
    def compare_series(a: str, b: str, labels: str = "") -> ToolResult:
        va, vb = _nums(a), _nums(b)
        if not va or not vb:
            return ToolResult(False, "give numbers for both.")
        names = [l.strip() for l in labels.split(",")] if labels else []
        n = max(len(va), len(vb))
        body = [f"  {'':<14} {'A':>12} {'B':>12} {'change':>12}"]
        for i in range(min(n, 30)):
            x = va[i] if i < len(va) else 0.0
            y = vb[i] if i < len(vb) else 0.0
            label = names[i] if i < len(names) else str(i + 1)
            pct = (y - x) / abs(x) * 100 if x else 0
            body.append(f"  {label[:14]:<14} {x:>12,.4g} {y:>12,.4g} "
                        f"{pct:>+11.1f}%")
        sa, sb = sum(va), sum(vb)
        body.append(f"  {'TOTAL':<14} {sa:>12,.4g} {sb:>12,.4g} "
                    f"{(sb - sa) / abs(sa) * 100 if sa else 0:>+11.1f}%")
        return ToolResult(True, "\n".join(body))

    @reg.tool("pie_breakdown",
              "Proportions as a readable breakdown, with each share as a bar and a "
              "percentage.",
              _obj({"data": STR}, ["data"]), Tier.SAFE)
    def pie_breakdown(data: str) -> ToolResult:
        pairs = []
        for line in re.split(r"\n|,(?!\d{3}\b)|;", data):
            nums = _nums(line)
            if not nums:
                continue
            label = re.sub(r"[-+]?\d+(?:\.\d+)?%?", "", line).strip(" :,\t|") \
                or f"item {len(pairs) + 1}"
            pairs.append((label, abs(nums[-1])))
        if not pairs:
            return ToolResult(False, "give lines like 'Food 400'.")
        total = sum(v for _l, v in pairs) or 1
        pairs.sort(key=lambda p: -p[1])
        label_w = min(max(len(l) for l, _v in pairs), 22)
        body = [f"total {total:,.6g} across {len(pairs)}:"]
        for label, value in pairs[:25]:
            share = value / total
            bar = "█" * int(share * 34)
            body.append(f"  {label[:label_w].ljust(label_w)} {share * 100:5.1f}%  "
                        f"{bar} {value:,.6g}")
        biggest = pairs[0]
        body.append(f"\n  {biggest[0]} is the largest at "
                    f"{biggest[1] / total * 100:.0f}%")
        if len(pairs) > 3:
            top3 = sum(v for _l, v in pairs[:3]) / total * 100
            body.append(f"  the top three are {top3:.0f}% of it")
        return ToolResult(True, "\n".join(body))

    @reg.tool("trend_line",
              "Whether a series is going up or down, by how much, and what it would "
              "reach if it carried on.",
              _obj({"numbers": STR, "ahead": INT}, ["numbers"]), Tier.SAFE)
    def trend_line(numbers: str, ahead: int = 5) -> ToolResult:
        vals = _nums(numbers)
        if len(vals) < 3:
            return ToolResult(False, "give at least three numbers.")
        n = len(vals)
        xs = list(range(n))
        mx = sum(xs) / n
        my = sum(vals) / n
        denom = sum((x - mx) ** 2 for x in xs) or 1
        slope = sum((x - mx) * (y - my) for x, y in zip(xs, vals)) / denom
        intercept = my - slope * mx
        # How much of the variation the line explains.
        ss_tot = sum((y - my) ** 2 for y in vals) or 1
        ss_res = sum((y - (slope * x + intercept)) ** 2 for x, y in zip(xs, vals))
        r2 = 1 - ss_res / ss_tot
        k = max(1, min(int(ahead), 20))
        future = [slope * (n + i) + intercept for i in range(k)]
        direction = ("rising" if slope > 0 else "falling" if slope < 0
                     else "flat")
        confidence = ("a clear trend" if r2 > 0.7 else
                      "a weak trend" if r2 > 0.3 else
                      "no real trend -- the numbers are noise")
        return ToolResult(True,
                          f"  {n} points, {direction} by {slope:,.4g} each step\n"
                          f"  fit: {r2 * 100:.0f}% explained -- {confidence}\n"
                          f"  if it continued, next {k}: "
                          + ", ".join(f"{v:,.4g}" for v in future)
                          + ("\n\n  A straight line through few points predicts "
                             "very little; treat the forecast as arithmetic, "
                             "not a forecast." if n < 8 or r2 < 0.5 else ""))

    @reg.tool("table_summary",
              "Summarise a CSV or table: each column's type, range, blanks and most "
              "common values. The first thing to run on unfamiliar data.",
              _obj({"path": STR, "text": STR}), Tier.SAFE)
    def table_summary(path: str = "", text: str = "") -> ToolResult:
        import csv
        import io
        if path:
            p = Path(path)
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            text = p.read_text(encoding="utf-8", errors="replace")
        if not text:
            return ToolResult(False, "give a file or some CSV text.")
        rows = list(csv.DictReader(io.StringIO(text)))
        if not rows:
            return ToolResult(False, "no data rows found.")
        cols = list(rows[0])
        body = [f"{len(rows):,} rows, {len(cols)} columns:"]
        for c in cols[:25]:
            vals = [str(r.get(c, "")).strip() for r in rows]
            blank = sum(1 for v in vals if not v)
            filled = [v for v in vals if v]
            numeric = []
            for v in filled[:5000]:
                try:
                    numeric.append(float(v.replace(",", "")))
                except ValueError:
                    break
            kind = "number" if len(numeric) == len(filled[:5000]) and filled \
                else "text"
            line = f"  {c[:22]:<22} {kind:<7} {len(set(filled)):>6} distinct"
            if blank:
                line += f", {blank} blank"
            body.append(line)
            if kind == "number" and numeric:
                body.append(f"      {min(numeric):,.4g} to {max(numeric):,.4g}, "
                            f"mean {sum(numeric) / len(numeric):,.4g}")
            elif filled:
                common = Counter(filled).most_common(3)
                body.append("      " + ", ".join(f"{v[:20]!r} x{c2}"
                                                 for v, c2 in common))
        return ToolResult(True, "\n".join(body))

    @reg.tool("spending_chart",
              "Where money has gone, as a breakdown by category and by week.",
              _obj({"days": INT}), Tier.SAFE)
    def spending_chart(days: int = 30) -> ToolResult:
        rows = _load(S("expenses.json"), []) or []
        if not rows:
            return ToolResult(True, "nothing logged. log_expense records it.")
        span = max(7, min(int(days), 365))
        cutoff = (date.today() - timedelta(days=span)).isoformat()
        recent = [r for r in rows if r.get("on", "") >= cutoff]
        if not recent:
            return ToolResult(True, f"nothing logged in the last {span} days.")
        by_thing: Counter = Counter()
        by_week: Counter = Counter()
        for r in recent:
            by_thing[r.get("what", "?")] += float(r.get("amount", 0))
            try:
                d = date.fromisoformat(r["on"])
                by_week[d.isocalendar()[1]] += float(r.get("amount", 0))
            except Exception:
                pass
        total = sum(by_thing.values())
        body = [f"last {span} days: {total:,.2f} across {len(recent)} entries",
                "", "by category:"]
        body += _bars([(k, v) for k, v in by_thing.most_common(12)], 32)
        if len(by_week) > 1:
            body.append("")
            body.append("by week:")
            body += _bars([(f"week {k}", v)
                           for k, v in sorted(by_week.items())], 32)
        body.append(f"\n  {total / span:,.2f} a day on average")
        return ToolResult(True, "\n".join(body))
