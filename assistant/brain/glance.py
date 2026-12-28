"""Things one look answers: battery, room on the disk, the to-do list, reminders, a day's plans, the time.

In English, Hindi or Hinglish. Only a short message whose every word is known is taken, so
"what is on tomorrow" is answered here at once and "what is on tomorrow's chemistry paper" is not.
"""
from __future__ import annotations

import json
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

_FILL = set("""jan hey ok okay so please pls plz tell me show the a an my mine is are am was i do does did have has got what whats what's which how much many any anything
 of on for in at to and now right currently there left still remaining up go going list give see check it this that be will about all
 bro yaar bhai zara na kya hai hain he h ho hota hoga mera meri mere mujhe ko ka ki ke kitna kitni kitne batao bata bataiye bolo dikhao dikha do de dena abhi aur
 bacha bachi bache baki baaki kaun kaunse kaunsa kaunsi konse konsi se lage laga lagi raha rahi rhi rha me mein pe par wala wale
 है हैं क्या मेरा मेरी मेरे मुझे को का की के कितना कितनी कितने बताओ बता दिखाओ दिखा दो अभी और बचा बची बचे बाकी कौन कौनसे से लगे लगा में पर रहा रही कुछ हुए हुआ गई गया""".split())
_DAYS = {"today": 0, "tonight": 0, "aaj": 0, "आज": 0, "tomorrow": 1, "tmrw": 1, "tomorrows": 1, "kal": 1, "कल": 1, "parso": 2, "परसों": 2}
_WEEK = {w: i for i, ws in enumerate(("monday mon somvar somwar सोमवार", "tuesday tue mangalvar मंगलवार", "wednesday wed budhvar बुधवार", "thursday thu guruvar गुरुवार",
                                      "friday fri shukravar शुक्रवार", "saturday sat shanivar शनिवार", "sunday sun itvaar ravivar itwar रविवार")) for w in ws.split()}
_ABOUT = {      # what has to be in it, what else may be
    "battery": ("battery charge charging charged बैटरी चार्ज", "percent percentage level laptop laptop's pc status plugged"),
    "disk": ("space storage disk drive gb जगह स्टोरेज jagah", "free c d laptop pc computer hard full empty khali खाली ड्राइव"),
    "todo": ("todo todos to-do to-dos tasks task kaam काम", "list pending open due karna karne करना करने today aaj आज need finish show"),
    "reminders": ("reminder reminders रिमाइंडर", "set pending active coming today aaj"),
    "clock": ("time samay baje समय बजे टाइम", "o'clock exactly"),
    "date": ("date tarikh तारीख", "day today aaj आज today's todays"),
}
_ABOUT = {k: (set(a.split()), set(b.split())) for k, (a, b) in _ABOUT.items()}
_PLAN = set("plan plans planned schedule scheduled event events free busy happening calendar appointments appointment coming important programme program karna करना शेड्यूल प्लान खाली कार्यक्रम day look like week weekend this next".split())


def topic(text: str) -> tuple[str, date | None] | None:
    s = re.sub(r"[?!.,।]+", " ", text.lower().replace("’", "'")).replace("to do list", "todo").replace("to do", "todo" if "list" in text.lower() or "my to do" in text.lower() else "to do")
    ws = s.split()
    if not 2 <= len(ws) <= 11 or re.match(r"(?:what is|what's|define) an? |what is time$|(?:battery|time|space|storage|date) kya (?:hota|hoti)", s.strip()):
        return None
    bag = set(ws)
    for name, (need, may) in _ABOUT.items():
        if bag & need and not bag - need - may - _FILL:
            if name == "disk" and not bag & {"space", "storage", "gb", "jagah", "जगह", "free", "full", "khali", "खाली"}:
                continue
            return name, None
    if m := re.search(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\b|\b(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\s+(\d{1,2})(?:st|nd|rd|th)?\b", s):
        from ..memory.when import day_of
        left = set((s[:m.start()] + s[m.end():]).split())
        d = day_of(m[0])
        return ("plans", d) if d and not left - _FILL - _PLAN - {"what's"} and left & (_PLAN | {"what", "what's", "whats", "anything", "any", "kya", "क्या"}) else None
    named = [w for w in ws if w in _DAYS or w in _WEEK]
    rest = bag - _FILL - _PLAN - set(named) - {"what's"}
    asks = bag & (_PLAN | {"what", "what's", "whats", "anything", "any", "kya", "क्या"})
    if rest or not asks:
        return None
    if len(set(named)) == 1:
        w, today = named[0], date.today()
        return "plans", today + timedelta(days=_DAYS[w] if w in _DAYS else (_WEEK[w] - today.weekday()) % 7)
    if not named and bag & {"plans", "schedule", "calendar", "शेड्यूल"} and not bag & {"week", "weekend", "next"}:
        return "plans", date.today()
    return None


def _things(n: int, word: str) -> str:
    return f"{n} {word}" + ("" if n == 1 else "s")


def _named(d: date) -> str:
    n = (d - date.today()).days
    return "today" if n == 0 else "tomorrow" if n == 1 else f"{d.day} {d:%B}" if n > 13 else f"{d:%A}" + (f" the {d.day}{'th' if 10 < d.day < 14 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d.day % 10, 'th')}")


def look(a, text: str) -> str | None:
    hit = topic(text)
    if hit is None:
        return None
    what, day = hit
    state = Path(str(a.cfg.get("paths.logs"))).parent / "state"

    def load(name):
        try:
            return json.loads((state / name).read_text(encoding="utf-8")) or []
        except (OSError, ValueError):
            return []
    if what == "battery":
        import psutil
        b = psutil.sensors_battery()
        if b is None:
            return "This computer has no battery."
        left = f", about {b.secsleft // 3600} h {b.secsleft % 3600 // 60} min left" if not b.power_plugged and 0 < b.secsleft < 86400 else ""
        return f"The battery is at {b.percent:.0f}%" + (" and plugged in." if b.power_plugged else f", running on battery{left}.")
    if what == "disk":
        import psutil
        out = []
        asked = re.search(r"(?i)\b([a-z]) drive\b", text)
        for p in psutil.disk_partitions(all=False):
            if asked and p.device[:1].lower() != asked[1].lower():
                continue
            try:
                u = psutil.disk_usage(p.mountpoint)
                out.append(f"{p.device[:1]} drive has {u.free / 2**30:.0f} GB free of {u.total / 2**30:.0f} GB")
            except OSError:
                pass
        return "The " + ", the ".join(out[:-1]) + (", and the " if out[1:] else "") + out[-1] + "." if out else None
    if what == "clock":
        return "It's " + f"{datetime.now():%I:%M %p}".lstrip("0") + "."
    if what == "date":
        n = datetime.now()
        return f"It's {n:%A}, {n.day} {n:%B %Y}."
    todo = [i for i in load("todo.json") if not i.get("done")]
    waiting = sorted((r for r in load("reminders.json") if r.get("due", 0) > time.time()), key=lambda r: r["due"])
    if what == "todo":
        if not todo:
            return "Your to-do list is empty."
        todo.sort(key=lambda i: i.get("due") or "9999")
        return f"You have {_things(len(todo), 'thing')} to do:\n" + "\n".join(f"- {i['task']}" + (f" (due {_named(date.fromisoformat(i['due']))})" if i.get("due") else "") for i in todo[:12]) \
            + (f"\nand {len(todo) - 12} more." if len(todo) > 12 else "")
    said = lambda r: f"{datetime.fromtimestamp(r['due']):%I:%M %p}".lstrip("0") + f": {r['what']}"
    if what == "reminders":
        if not waiting:
            return "You have no reminders set."
        return f"You have {_things(len(waiting), 'reminder')}:\n" + "\n".join(f"- {_named(datetime.fromtimestamp(r['due']).date())} at {said(r)}" for r in waiting[:12])
    rows = [f"- {e.title}" + (f" at {e.at_time}" if e.at_time else "") for e in a.calendar.all() if e.next_occurrence() == day]
    rows += [f"- reminder at {said(r)}" for r in waiting if datetime.fromtimestamp(r["due"]).date() == day]
    rows += [f"- due: {i['task']}" for i in todo if i.get("due") == day.isoformat()]
    n = _named(day)
    if rows:
        return f"{n[:1].upper() + n[1:]} you have:\n" + "\n".join(rows)
    return f"Nothing is planned for {n}" + (f", but {_things(len(todo), 'thing')} with no fixed day {'is' if len(todo) == 1 else 'are'} on your to-do list." if any(not i.get("due") for i in todo) else ".")
