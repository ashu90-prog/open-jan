"""Day-to-day: weather, journeys, food, health, sleep, and the small things."""

from __future__ import annotations

import asyncio
import json
import math
import re
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_life2(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    def S(n: str) -> Path:
        d = Path(str(cfg.get("paths.logs"))).parent / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / n

    @reg.tool("air_quality",
              "Air quality (AQI, PM2.5, smog) at a place now, and what it means for going outside.",
              _obj({"place": STR}), Tier.SAFE)
    async def air_quality(place: str = "") -> ToolResult:
        from ...caps.core import Bad
        from ...caps.live import air_now
        home = str(cfg.get("identity.place", "") or "")
        try:
            said = await asyncio.to_thread(air_now, place or home or "Delhi")
        except Bad as e:
            return ToolResult(False, str(e))
        return ToolResult(True, said + ("" if place or home else "\n(No home place is set, so this is Delhi.)"))

    @reg.tool("weather_week",
              "The week's weather where you are, as a short table -- for planning around "
              "it rather than reacting.",
              _obj({"place": STR}), Tier.SAFE)
    async def weather_week(place: str = "") -> ToolResult:
        from ...caps.core import Bad
        from ...caps.live import sky_now
        home = str(cfg.get("identity.place", "") or "")
        try:
            said = await asyncio.to_thread(sky_now, place or home or "Delhi", 7)
        except Bad as e:
            return ToolResult(False, str(e))
        return ToolResult(True, said + ("" if place or home else "\n(No home place is set, so this is Delhi.)"))

    @reg.tool("distance_between",
              "The straight-line distance between two places, and roughly how long it "
              "takes to travel.",
              _obj({"from_place": STR, "to_place": STR},
                   ["from_place", "to_place"]), Tier.SAFE)
    async def distance_between(from_place: str, to_place: str) -> ToolResult:
        import httpx
        import urllib.parse

        async def geocode(name: str):
            async with _client(timeout=25.0, follow_redirects=True,
                                         headers={"User-Agent":
                                                  "JanAssistant/1.0"}) as c:
                r = await c.get("https://nominatim.openstreetmap.org/search",
                                params={"q": name, "format": "json", "limit": 1})
            if r.status_code != 200:
                return None, f"the place lookup answered HTTP {r.status_code}"
            rows = r.json()
            if not rows:
                return None, f"no place called {name!r}"
            return (float(rows[0]["lat"]), float(rows[0]["lon"]),
                    rows[0].get("display_name", name)), ""

        try:
            a, ea = await geocode(from_place)
            await asyncio.sleep(1.1)      # their usage policy asks for this
            b, eb = await geocode(to_place)
        except Exception as e:
            return ToolResult(False, f"could not look the places up: {e}")
        if a is None or b is None:
            return ToolResult(False, ea or eb or "could not find both places.")
        lat1, lon1, name1 = a
        lat2, lon2, name2 = b
        R = 6371.0
        p1, p2 = math.radians(lat1), math.radians(lat2)
        dp = math.radians(lat2 - lat1)
        dl = math.radians(lon2 - lon1)
        h = (math.sin(dp / 2) ** 2
             + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2)
        km = 2 * R * math.asin(math.sqrt(h))
        return ToolResult(True,
                          f"  from: {name1[:70]}\n"
                          f"  to:   {name2[:70]}\n"
                          f"  straight line: {km:,.0f} km\n"
                          f"  by road it is usually 20-30% further\n"
                          f"  roughly: {km / 800:.1f}h flying, "
                          f"{km * 1.25 / 60:.1f}h driving at 60 km/h, "
                          f"{km * 1.25 / 50:.1f}h by train")

    @reg.tool("sleep_log",
              "Record when you slept and woke, and see whether you are getting enough.",
              _obj({"slept": STR, "woke": STR, "days": INT}), Tier.SAFE)
    def sleep_log(slept: str = "", woke: str = "", days: int = 14) -> ToolResult:
        p = S("sleep.json")
        if slept and woke:
            def _mins(t: str) -> int:
                m = re.match(r"(\d{1,2})[:.](\d{2})", t.strip())
                if not m:
                    return -1
                return int(m.group(1)) * 60 + int(m.group(2))
            a, b = _mins(slept), _mins(woke)
            if a < 0 or b < 0:
                return ToolResult(False, "give times like '23:30' and '06:45'.")
            dur = (b - a) % (24 * 60)
            _update(p, lambda cur: (cur or []) + [
                {"on": date.today().isoformat(), "slept": slept, "woke": woke,
                 "hours": round(dur / 60, 2)}], [])
            return ToolResult(True, f"logged {dur / 60:.1f} hours "
                                    f"({slept} to {woke}).")
        rows = _load(p, []) or []
        if not rows:
            return ToolResult(True, "nothing logged. Give slept and woke times.")
        span = max(3, min(int(days), 120))
        cutoff = (date.today() - timedelta(days=span)).isoformat()
        recent = [r for r in rows if r.get("on", "") >= cutoff]
        if not recent:
            return ToolResult(True, f"nothing logged in the last {span} days.")
        hours = [float(r.get("hours", 0)) for r in recent]
        avg = sum(hours) / len(hours)
        short = sum(1 for h in hours if h < 7)
        body = [f"last {span} days, {len(recent)} night(s) logged:",
                f"  average {avg:.1f} hours",
                f"  range   {min(hours):.1f} to {max(hours):.1f}",
                f"  under 7 hours on {short} night(s)"]
        bar = "".join("█" if h >= 8 else "▆" if h >= 7 else "▃" if h >= 5
                      else "▁" for h in hours[-30:])
        body.append(f"  {bar}")
        if avg < 7:
            body.append("\n  Under seven hours on average. At fifteen, eight to "
                        "ten is the usual recommendation -- it affects "
                        "concentration more than people expect.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("water_log",
              "Keep count of glasses of water through the day.",
              _obj({"glasses": INT, "target": INT}), Tier.SAFE)
    def water_log(glasses: int = 0, target: int = 8) -> ToolResult:
        p = S("water.json")
        today = date.today().isoformat()
        if glasses:
            def _add(cur):
                cur = cur or {}
                cur[today] = max(0, int(cur.get(today, 0)) + int(glasses))
                # Only the last month is worth keeping.
                for k in list(cur):
                    if k < (date.today() - timedelta(days=31)).isoformat():
                        del cur[k]
                return cur
            rows = _update(p, _add, {})
        else:
            rows = _load(p, {}) or {}
        got = int(rows.get(today, 0))
        t = max(1, int(target))
        bar = "█" * min(got, t) + "·" * max(0, t - got)
        body = [f"  [{bar[:20]}] {got}/{t} glasses today"]
        week = [int(rows.get((date.today() - timedelta(days=i)).isoformat(), 0))
                for i in range(7)]
        body.append(f"  this week: {', '.join(str(w) for w in reversed(week))}")
        if got >= t:
            body.append("  target met.")
        else:
            body.append(f"  {t - got} to go.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("meal_ideas",
              "Suggest what to cook from what is actually in the kitchen.",
              _obj({"have": STR, "keep": BOOL}), Tier.SAFE)
    def meal_ideas(have: str = "", keep: bool = False) -> ToolResult:
        p = S("pantry.json")
        if have and keep:
            items = [x.strip().lower() for x in re.split(r"[,\n]", have)
                     if x.strip()]
            _update(p, lambda cur: sorted(set((cur or []) + items)), [])
            return ToolResult(True, f"pantry updated ({len(items)} item(s) added).")
        stock = set(x.strip().lower() for x in re.split(r"[,\n]", have)
                    if x.strip()) or set(_load(p, []) or [])
        if not stock:
            return ToolResult(False, "give some ingredients, or save a pantry "
                                     "with keep set.")
        # A small, honest set of combinations rather than a pretend recipe book.
        ideas = [
            ({"rice", "dal"}, "dal chawal -- the default for a reason"),
            ({"rice", "egg"}, "egg fried rice"),
            ({"bread", "egg"}, "french toast, or egg on toast"),
            ({"atta", "potato"}, "aloo paratha"),
            ({"flour", "potato"}, "potato paratha or hash"),
            ({"pasta", "tomato"}, "pasta in tomato sauce"),
            ({"rice", "curd"}, "curd rice"),
            ({"besan", "onion"}, "pakoras"),
            ({"paneer", "tomato"}, "paneer butter masala"),
            ({"rajma", "rice"}, "rajma chawal"),
            ({"chana", "rice"}, "chole chawal"),
            ({"maggi"}, "maggi, which is not cooking but is food"),
            ({"oats", "milk"}, "porridge"),
            ({"egg", "onion", "tomato"}, "masala omelette"),
            ({"potato", "onion"}, "aloo pyaz sabzi"),
            ({"milk", "tea"}, "chai"),
        ]
        hits = [(len(need & stock) / len(need), text, need)
                for need, text in ideas if need & stock]
        full = [(t, n) for s, t, n in hits if s == 1.0]
        near = [(t, n, need_missing) for s, t, n in hits if s < 1.0
                for need_missing in [sorted(n - stock)]]
        body = [f"with: {', '.join(sorted(stock)[:14])}"]
        if full:
            body.append("\ncan make now:")
            body += [f"  {t}" for t, _n in full[:8]]
        if near:
            body.append("\nnearly:")
            for t, _n, missing in near[:6]:
                body.append(f"  {t}  -- need {', '.join(missing[:3])}")
        if not full and not near:
            body.append("\nnothing matches the combinations known here. "
                        "search_web would find a real recipe.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("pantry_list", "What the kitchen is recorded as having.",
              _obj({"remove": STR}), Tier.SAFE)
    def pantry_list(remove: str = "") -> ToolResult:
        p = S("pantry.json")
        if remove:
            gone = [x.strip().lower() for x in re.split(r"[,\n]", remove)
                    if x.strip()]
            _update(p, lambda cur: [x for x in (cur or []) if x not in gone], [])
            return ToolResult(True, f"removed {len(gone)} item(s).")
        rows = _load(p, []) or []
        if not rows:
            return ToolResult(True, "the pantry list is empty.")
        return ToolResult(True, f"{len(rows)} item(s):\n  " + ", ".join(rows))

    @reg.tool("mood_log",
              "Note how a day went on a simple scale, with a word about why. Over weeks "
              "the pattern is more honest than memory.",
              _obj({"score": INT, "note": STR, "days": INT}), Tier.SAFE)
    def mood_log(score: int = 0, note: str = "", days: int = 30) -> ToolResult:
        p = S("mood.json")
        if score:
            if not 1 <= int(score) <= 5:
                return ToolResult(False, "the score is from 1 (low) to 5 (great).")
            s = int(score)
            _update(p, lambda cur: (cur or []) + [
                {"on": date.today().isoformat(), "score": s, "note": note}], [])
            return ToolResult(True, f"logged {s}/5"
                              + (f" -- {note}" if note else ""))
        rows = _load(p, []) or []
        if not rows:
            return ToolResult(True, "nothing logged. Give a score from 1 to 5.")
        span = max(7, min(int(days), 365))
        cutoff = (date.today() - timedelta(days=span)).isoformat()
        recent = [r for r in rows if r.get("on", "") >= cutoff]
        if not recent:
            return ToolResult(True, f"nothing logged in the last {span} days.")
        scores = [int(r.get("score", 3)) for r in recent]
        avg = sum(scores) / len(scores)
        marks = {1: "▁", 2: "▃", 3: "▅", 4: "▆", 5: "█"}
        body = [f"last {span} days, {len(recent)} entry(s):",
                f"  average {avg:.1f}/5",
                f"  {''.join(marks.get(s, '·') for s in scores[-40:])}"]
        low = [r for r in recent if int(r.get("score", 3)) <= 2 and r.get("note")]
        if low:
            body.append("\n  harder days said:")
            for r in low[-5:]:
                body.append(f"    {r['on']}  {r['note'][:80]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("gift_ideas",
              "Keep a note of what someone has mentioned wanting, so a birthday is not "
              "guesswork.",
              _obj({"person": STR, "idea": STR}), Tier.SAFE)
    def gift_ideas(person: str = "", idea: str = "") -> ToolResult:
        p = S("gifts.json")
        if person and idea:
            def _add(cur):
                cur = cur or {}
                cur.setdefault(person.strip(), []).append(
                    {"idea": idea, "on": date.today().isoformat()})
                return cur
            _update(p, _add, {})
            return ToolResult(True, f"noted for {person.strip()}.")
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "nothing noted yet.")
        if person:
            items = rows.get(person.strip())
            if not items:
                return ToolResult(False, f"nothing noted for {person!r}. "
                                         f"Have: {', '.join(rows)}")
            return ToolResult(True, f"{person.strip()}:\n" + "\n".join(
                f"  {i['idea'][:90]}  ({i.get('on')})" for i in items))
        return ToolResult(True, "\n".join(
            f"  {k}: {len(v)} idea(s)" for k, v in sorted(rows.items())))

    @reg.tool("shopping_list",
              "A running shopping list -- add, tick off, and see what is left.",
              _obj({"add": STR, "bought": STR, "clear": BOOL}), Tier.SAFE)
    def shopping_list(add: str = "", bought: str = "",
                      clear: bool = False) -> ToolResult:
        p = S("shopping.json")
        if clear:
            n = len(_load(p, []) or [])
            _update(p, lambda cur: [], [])
            return ToolResult(True, f"cleared {n} item(s).")
        if add:
            items = [x.strip() for x in re.split(r"[,\n]", add) if x.strip()]
            _update(p, lambda cur: (cur or []) + items, [])
            return ToolResult(True, f"added {len(items)} item(s).")
        if bought:
            gone = {"n": 0}

            def _drop(cur):
                keep = [x for x in (cur or [])
                        if bought.lower() not in x.lower()]
                gone["n"] = len(cur or []) - len(keep)
                return keep
            _update(p, _drop, [])
            return ToolResult(bool(gone["n"]), f"ticked off {gone['n']} item(s)"
                              if gone["n"] else f"nothing matches {bought!r}.")
        rows = _load(p, []) or []
        if not rows:
            return ToolResult(True, "the shopping list is empty.")
        return ToolResult(True, f"{len(rows)} item(s):\n"
                          + "\n".join(f"  - {x}" for x in rows))

    @reg.tool("on_this_day",
              "What Jan recorded on this date in previous months -- notes, decisions, "
              "what was being worked on.",
              _obj({}), Tier.SAFE)
    def on_this_day() -> ToolResult:
        today = date.today()
        found = []
        for name, key, label in (("decisions.json", "on", "decided"),
                                 ("expenses.json", "on", "spent on"),
                                 ("mood.json", "on", "felt")):
            rows = _load(S(name), []) or []
            for r in rows:
                try:
                    d = date.fromisoformat(str(r.get(key, "")))
                except ValueError:
                    continue
                if d.day == today.day and d != today:
                    detail = (r.get("what") or r.get("note")
                              or r.get("score") or "")
                    found.append((d, label, str(detail)[:80]))
        vault = getattr(ctx.assistant, "vault", None)
        if vault is not None:
            try:
                for pth in vault.all_paths():
                    m = re.match(r"(\d{4})-(\d{2})-(\d{2})", pth.stem)
                    if m and int(m.group(3)) == today.day:
                        d = date(int(m.group(1)), int(m.group(2)),
                                 int(m.group(3)))
                        if d != today:
                            found.append((d, "wrote a note", pth.stem))
            except Exception:
                pass
        if not found:
            return ToolResult(True, f"nothing recorded on the {today.day}th of "
                                    f"any earlier month.")
        found.sort(reverse=True)
        body = [f"on the {today.day}th, previously:"]
        for d, label, detail in found[:20]:
            ago = (today - d).days
            body.append(f"  {d.isoformat()} ({ago} days ago)  {label}: {detail}")
        return ToolResult(True, "\n".join(body))
