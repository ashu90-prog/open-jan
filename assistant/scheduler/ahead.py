"""What will happen, and when: every scheduled task thought through for the next days, film by film.

Nothing is changed here. Films that are finished or already in Buffer are named, the others are foreseen from the stories
that are written, and how long something takes comes from the last times.
"""
from __future__ import annotations

import re
import statistics
import time
from datetime import datetime, timedelta

from .plan import due_on, spell, spoken

SERVICES = {"instagram": "Instagram", "youtube": "YouTube"}
DAY = 86400


def takes(t: dict) -> float:
    """How long an ordinary task usually takes, from its last runs."""
    real = [r["ended"] - r["began"] for r in t["runs"] if r["status"] == "done" and r.get("ended")][-7:]
    return statistics.median(real) if real else 0


class _Films:
    """The films of one channel, handed out in thought in the order the studio would do it."""

    def __init__(self, s, key: str):
        c = self.c = s.d["channels"][key]
        self.key, self.name, self.whole = key, c["name"], s.whole(key)
        self.accounts = {n: x["name"] for n, x in c["accounts"].items() if x}
        self.stock = [{"title": x["title"], "id": x["id"], "made": True} for x in s.stock(key)]
        self.new = [{"title": p.get("title_full") or (st["title"] + (f" (part {i} of {len(st['parts'])})" if len(st["parts"]) > 1 else "")), "id": p.get("id", ""), "made": False}
                    for st in c["stories"] for i, p in enumerate(st["parts"], 1) if p.get("state", "new") in ("new", "making")]
        fresh = lambda st: any(p.get("state") in ("posted", "partly") and any(time.time() - x.get("at", 0) < 3 * DAY for x in (p.get("posts") or {}).values()) for p in st["parts"])
        self.tube = [{"title": p.get("title_full") or st["title"], "id": p.get("id", ""), "made": True} for st in c["stories"] if st.get("tube") or "tube" not in st and fresh(st)
                     for p in st["parts"] if p.get("state") in ("ready", "posted", "partly") and not p.get("ahead") and "youtube" not in (p.get("posts") or {})]

    def make(self) -> dict:
        return self.new.pop(0) if self.new else {"title": "", "id": "", "made": False}

    def out(self, film: dict) -> list[dict]:
        """Where this film goes. YouTube gets the oldest one that still waits, one a day."""
        rows = []
        for n in self.accounts:
            f = film
            if n == "youtube":
                if not any(film["id"] and film["id"] == x["id"] for x in self.tube):
                    self.tube.append(film)
                f = self.tube.pop(0)
            rows.append({"service": n, "account": self.accounts[n], "title": f["title"], "made": f["made"]})
        return rows


def ahead(plan, days: int = 7) -> list[dict]:
    """[{at, end, kind: do|make|out, state, id, task, title, films, where, note}], the earliest first, from this morning on."""
    s, now, rows, films = plan.studio, plan.time(), [], {}
    start, until = now.replace(hour=0, minute=0, second=0, microsecond=0), now + timedelta(days=days)
    names = {k: c["name"] for k, c in s.d["channels"].items()}
    known: set = set()                               # (channel, service, day): what is out or stands in Buffer's schedule
    posts: dict = {}
    for key, c in s.d["channels"].items():
        for st in c["stories"]:
            for p in st["parts"]:
                for n, x in (p.get("posts") or {}).items():
                    if x.get("at", 0) >= start.timestamp() and x.get("state") in ("scheduled", "sent", "sending", "error"):
                        at = datetime.fromtimestamp(x["at"])
                        if x["state"] != "error":
                            known.add((key, n, at.date()))
                        state = "failed" if x["state"] == "error" else "done" if x["state"] != "scheduled" or at <= now else "set"
                        w = posts.setdefault((key, round(x["at"] / 1200), state), {"at": x["at"], "end": 0, "kind": "out", "state": state, "id": "", "task": "", "channel": names[key], "where": [], "note": ""})
                        w["where"].append({"service": n, "account": (c["accounts"].get(n) or {}).get("name", ""), "title": p.get("title_full") or st["title"], "made": True})
    rows += posts.values()

    due = []
    for t in plan.tasks:
        if t["state"] == "on":
            due += [(d, t) for n in range(0, days + 1) if (d := due_on(t, start + timedelta(days=n))) and d <= until]
    for t in plan.tasks:                              # those started by hand
        if t["id"] in plan.running and t["runs"] and not any(d.strftime("%Y-%m-%d %H:%M") == t["runs"][-1]["due"] for d, x in due if x is t):
            due.append((datetime.fromtimestamp(t["runs"][-1]["began"]), t))
    for d, t in sorted(due, key=lambda x: x[0]):
        mark = f"{d:%Y-%m-%d %H:%M}"
        live = t["id"] in plan.running and (t["runs"][-1]["due"] == mark or t["runs"][-1].get("by_hand") and abs(t["runs"][-1]["began"] - d.timestamp()) < 1)
        run = t["runs"][-1] if live else next((r for r in t["runs"] if r["due"] == mark), None)
        born = max(t.get("since", 0), t["created"]) > d.timestamp() + 60
        if run is None and (born or d < now - timedelta(seconds=120)):
            continue                                  # was not there yet, or the PC was off: plan.look() makes it up as soon as it can
        base = {"at": d.timestamp(), "end": 0, "id": t["id"], "task": t["title"], "where": [], "note": "", "channel": ""}
        over = {"done": "done", "running": "running", "broken off": "late", "stopped": "stopped", "failed": "failed"}.get(run["status"]) if run else ""
        if t["kind"] != "shorts":
            u = takes(t)
            rows.append({**base, "kind": "do", "state": over or "planned", "end": run["ended"] if run and run.get("ended") else (d.timestamp() + u if u >= 60 else 0), "note": t["prompt"][:200]})
            continue
        keys = [c for _n in range(t["per_day"]) for c in (t["channels"] or s.daily())]
        at = plan.out_at(t, run or {"due": mark})
        next_out = plan._tomorrow(t, run or {"due": mark})
        have = {k: films.setdefault(k, _Films(s, k)) for k in keys}
        made, items = [], (run or {}).get("items", [])
        clock_ = max(now, d) if not run or live else d
        for n, key in enumerate(keys):                # the films of the day itself
            f, it = have[key], items[n] if n < len(items) else None
            if run and not live or it and not it.get("open") and not it.get("wait"):
                continue                              # over: what went out is in the posts
            if it and not it.get("open"):
                film = {"title": it.get("title", ""), "id": it.get("id", ""), "made": True}
            elif f.stock and not it:
                film = f.stock.pop(0)
            else:
                film = f.make()
                made.append((f, film, at))
                clock_ += timedelta(seconds=(s.left()["left"] if it and s.now else f.whole))
            goes = at if at and at > clock_ else clock_
            where = [w for w in f.out(film) if (key, w["service"], goes.date()) not in known]
            if where or not f.accounts:
                rows.append({**base, "kind": "out", "at": goes.timestamp(), "channel": f.name, "where": where, "film": film["title"], "needs": d.timestamp() if not run else 0,
                             "state": "late" if at and clock_ > at else "ready" if film["made"] else "planned", "note": "" if f.accounts else "No account is chosen for it yet. The video is made and kept."})
        if next_out and (not run or live):            # those of the next day, made now
            for key in dict.fromkeys(keys):
                f = have[key]
                while len(f.stock) < keys.count(key):
                    film = {**f.make()}
                    made.append((f, film, next_out))
                    clock_ += timedelta(seconds=(s.left()["left"] if live and s.now and s.now["channel"] == key and film["id"] else f.whole))
                    f.stock.append(film)
        note = "Everything for the next day is there already." if not made else ""
        rows.append({**base, "kind": "make", "state": over or "planned", "end": run["ended"] if run and not live else clock_.timestamp() if made else 0, "note": note,
                     "films": [{"channel": f.name, "title": x["title"], "for": o.timestamp() if o else 0} for f, x, o in made]})
    order = {"make": 0, "do": 1, "out": 2}
    return sorted((r for r in rows if start.timestamp() <= r["at"] <= until.timestamp()), key=lambda r: (r["at"], order[r["kind"]]))


# -- in words -----------------------------------------------------------------
def at_(x: float) -> str:
    return spoken(f"{datetime.fromtimestamp(x):%H:%M}")


def day_word(d: datetime, now: datetime) -> str:
    n = (d.date() - now.date()).days
    return "Today" if n == 0 else "Tomorrow" if n == 1 else f"{d:%A}, {d.day} {d:%B}"


def say(r: dict) -> str:
    """One line: what happens."""
    if r["kind"] == "do":
        s = f"\"{r['task']}\"" + {"running": " is running", "done": ", done", "failed": " did not work", "stopped": " was stopped", "late": " goes on"}.get(r["state"], "")
        return s + (f", done by about {at_(r['end'])}" if r["end"] and r["state"] in ("planned", "running") else "")
    if r["kind"] == "make":
        names = " and ".join(f"\"{f['title']}\"" if f["title"] else "a new story" for f in r.get("films", []))
        who = " and ".join(dict.fromkeys(f["channel"] for f in r.get("films", [])))
        if r["state"] in ("planned", "running", "late") and names:
            return f"Jan {'is making' if r['state'] == 'running' else 'makes'} {names} for {who}, ready by about {at_(r['end'])}"
        return f"\"{r['task']}\" " + {"done": "was done", "failed": "did not work", "stopped": "was stopped", "running": "only waits for the set time"}.get(r["state"], "has nothing to make")
    by: dict = {}
    for w in r["where"]:
        by.setdefault(w["title"], []).append(f"{SERVICES.get(w['service'], w['service'])} ({w['account']})")
    body = "; ".join(f"{chr(34) + t + chr(34) if t else 'A new story'} {'went' if r['state'] == 'done' else 'was refused by' if r['state'] == 'failed' else 'goes'}{' to ' if r['state'] != 'failed' else ' '}{' and '.join(v)}" for t, v in by.items())
    body = body or f"{chr(34) + r['film'] + chr(34) if r.get('film') else 'A new story'} for {r['channel']} is finished and kept"
    return body + {"set": ". It is in Buffer's schedule", "ready": ". The video is finished", "late": ". That is later than you wanted, because it is not made yet"}.get(r["state"], "")


def next_one(rows: list[dict], now: float) -> dict | None:
    return next((r for r in rows if r["at"] > now and r["state"] not in ("done", "failed", "stopped")), None)


def tell(plan, days: int = 2, first: int = 0, only: str = "") -> str:
    """The next days as a short list. first: skip so many days. only='out': just what gets posted."""
    now = plan.time()
    rows, out, day = ahead(plan, max(days, 2)), [], None
    n = next_one([r for r in rows if not only or r["kind"] == only], now.timestamp())
    if n and not first:
        out.append(f"Next, in {spell(n['at'] - now.timestamp())}: {say(n)}.")
    for r in rows:
        d = datetime.fromtimestamp(r["at"])
        k = (d.date() - now.date()).days
        if not first <= k < days or only and r["kind"] != only:
            continue
        if d.date() != day:
            day = d.date()
            out.append(f"\n{day_word(d, now)}")
        out.append(f"- {at_(r['at'])}: {say(r)}.")
    if len(out) <= (1 if n and not first else 0):
        out.append("Nothing is planned " + ("for tomorrow." if first == 1 and days == 2 else "for these days."))
    w = [t["title"] for t in plan.tasks if t["state"] == "waiting"]
    if w:
        out.append("\nWaiting for your yes on the Schedule page: " + ", ".join(w) + ".")
    return "\n".join(out).strip()


ASKS = re.compile(r"(?i)^(?:hey |ok |jan[, ]+|so |and |please )*(?:"
                  r"(?:what|which|when|show|tell|list|give|kya|kab|see|check)\b.{0,40}\b(?:scheduled|your schedule|jan'?s schedule|schedule page|the schedule|upcoming (?:tasks?|reels?|shorts?|videos?|posts?))\b"
                  r"|(?:what|which|when|kab|kya|show|k(?:au|o)n ?s[aie])\b.{0,40}\b(?:next|today'?s?|tomorrow'?s?|tonight'?s?|agl[aie]|aaj|kal)\b.{0,20}\b(?:reels?|shorts?|videos?|episodes?|uploads?|posts?|posted|uploaded)\b"
                  r"|(?:aaj|kal|agl[aie])\b.{0,20}\b(?:kab|kya|k(?:au|o)n ?s[aie])\b.{0,20}\b(?:reels?|shorts?|videos?|episodes?)\b"
                  r"|(?:when|what time|kab)\b.{0,30}\b(?:reels?|shorts?|tiny ?whys|(?:old ?)?little ?town|videos?)\b.{0,30}\b(?:go(?:es|ing)? (?:out|up|live)|uploaded|posted|upload|post|come out|aaye?gi|jaye?gi)\b"
                  r"|what (?:are you|will you|do you) (?:going to |gonna )?do(?:ing)? (?:next|later|tonight|tomorrow|today|this week)\b"
                  r"|(?:scheduled tasks?|upcoming tasks?|what'?s scheduled|schedule dikha\w*)\b)")
WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
NAMED_DAY = re.compile(r"(?i)\b(mon|tues|wednes|thurs|fri|satur|sun)day\b")
OTHER = re.compile(r"(?i)\b(?:my|mere|mera|meri|exam|class|school|meeting|calendar|windows|make|create|add|change|move|delete|cancel|pause|stop|how|why|should|karna|karo|kar do|daal|dal|idea|last|yesterday|views?)\b")


def heard(plan, text: str) -> str | None:
    """A question about what is coming, answered at once without a model."""
    t = text.strip().rstrip("?.! ")
    if len(t.split()) > 14 or not ASKS.search(t) or OTHER.search(t):
        return None
    low = t.lower()
    only = "out" if re.search(r"reel|short|video|episode|upload|post|tiny ?whys|little ?town", low) else ""
    if re.search(r"tomorrow|\bkal\b", low):
        return tell(plan, 2, 1, only)
    if d := NAMED_DAY.search(low):                # a weekday by name: the next one with it, today counts
        n = (WEEKDAYS.index(d.group(1) + "day") - plan.time().weekday()) % 7
        return tell(plan, n + 1, n, only)
    if re.search(r"week|days", low):
        return tell(plan, 7, 0, only)
    return tell(plan, 1 if re.search(r"today|tonight|\baaj\b", low) else 2, 0, only)
