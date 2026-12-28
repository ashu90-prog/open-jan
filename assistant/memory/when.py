"""Everyday words for a moment, in English or Hinglish, as an exact one.

One reader for reminders, the calendar, to-dos, timers and routines. There were
five, each knowing different phrases, and one of them dropped the year.

    read("tomorrow at 5")        tomorrow 17:00
    read("kal shaam 6 baje")     tomorrow 18:00
    read("14 feb 2030")          that day, with no time
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta
from typing import NamedTuple

MONTHS = {m: i for i, m in enumerate("jan feb mar apr may jun jul aug sep oct nov dec".split(), 1)}
WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
_MON = r"(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
_WDAY = (r"(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:r(?:s(?:day)?)?)?|fri(?:day)?"
         r"|sat(?:urday)?|sun(?:day)?)s?")
HINDI = {"somvaar": "mon", "somvar": "mon", "mangalvaar": "tue", "mangalvar": "tue", "budhvaar": "wed", "budhvar": "wed",
         "guruvaar": "thu", "guruvar": "thu", "shukravaar": "fri", "shukravar": "fri", "shanivaar": "sat",
         "shanivar": "sat", "ravivaar": "sun", "ravivar": "sun", "itvaar": "sun", "itwar": "sun"}
NUMBERS = {w: str(i) for i, w in enumerate("one two three four five six seven eight nine ten eleven twelve".split(), 1)}
NUMBERS.update(ek="1", do="2", teen="3", chaar="4", char="4", paanch="5", panch="5", chhah="6", saat="7", aath="8",
               nau="9", das="10", gyarah="11", barah="12", fifteen="15", twenty="20", thirty="30", forty="40",
               fortyfive="45", couple="2")
PART = {"morning": 8, "subah": 8, "afternoon": 14, "dopahar": 14, "evening": 18, "shaam": 18, "sham": 18,
        "night": 21, "raat": 21, "tonight": 21}
_UNIT = r"(seconds?|secs?|s|minutes?|mins?|m|hours?|hrs?|h|ghante|ghanta|days?|d|din|weeks?|w|hafte|hafta|months?|mahine|mahina|years?|yrs?|saal)\b"


class Moment(NamedTuple):
    at: datetime
    timed: bool             # False when only a day was named

    @property
    def day(self) -> date:
        return self.at.date()


def months_on(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    m += 1
    last = ((date(y + m // 12, m % 12 + 1, 1)) - timedelta(1)).day
    return date(y, m, min(d.day, last))


def shift(at: datetime, amount: float, unit: str) -> datetime:
    u = unit.lower()
    if u.startswith(("mo", "mah", "y", "sa")):
        d = months_on(at.date(), int(amount) * (12 if u[0] in "ys" else 1))
        return at.replace(year=d.year, month=d.month, day=d.day)
    size = (604800 if u.startswith(("w", "haf")) else 86400 if u[0] == "d" else
            3600 if u[0] in "hg" else 1 if u[0] == "s" else 60)
    return at + timedelta(seconds=amount * size)


def spans(text: str) -> list[tuple[float, str]]:
    """Every length of time in the words: '1h 30m', 'half an hour', 'do ghante'."""
    t = " " + str(text).lower().replace("-", " - ") + " "
    t = re.sub(r"\b(and a half|aur aadha)\b", "", t) if not re.search(r"\d+ \w+ and a half", t) else \
        re.sub(r"(\d+) (\w+) and a half", r"\1.5 \2", t)
    t = re.sub(r"\bhalf an? |\baadha ", " 0.5 ", t)
    t = re.sub(r"\b(an?|a couple of) (?=" + _UNIT + ")", lambda m: "2 " if "couple" in m[0] else "1 ", t)
    t = re.sub(r"\b[a-z]+\b", lambda m: NUMBERS.get(m[0], m[0]), t)
    t = re.sub(r"- (?=[\d.])", "-", t)
    return [(float(n), u) for n, u in re.findall(r"(?<![\d:/])(-?\d+(?:\.\d+)?)\s*" + _UNIT, t)]


def clock(t: str, day_named: bool, now: datetime) -> tuple[int, int, str] | None:
    """Hour, minute and the rest of the words."""
    m = re.search(r"\b(noon|midday|midnight)\b", t)
    if m:
        return (0 if m[1] == "midnight" else 12), 0, t.replace(m[0], " ")
    part = next((w for w in re.findall(r"[a-z]+", t) if w in PART), "")
    m = (re.search(r"\b(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\b\.?|p\.?m\b\.?|baje|o'?clock)", t)
         or re.search(r"\b(\d{1,2}):(\d{2})\b()", t) or re.search(r"\bat (\d{1,2})(?:\.(\d{2}))?\b()(?!\s*[/-])", t)
         or part and re.search(r"\b(\d{1,2})()()\s*(?:in the )?(?=" + part + r")", t))
    if not m:
        if not part:
            return None
        h = PART[part]
        return h, 0, re.sub(rf"\b(in the |at )?{part}\b", " ", t)
    h, mi, ap = int(m[1]), int(m[2] or 0), (m[3] or "").replace(".", "")
    if h > 23 or mi > 59 or ap in ("am", "pm") and not 1 <= h <= 12:
        return None
    rest = re.sub(rf"\b(in the )?({'|'.join(PART)})\b", " ", t.replace(m[0], " ", 1))
    if ap in ("am", "pm"):
        h = h % 12 + 12 * (ap == "pm")
    elif part:                                   # "5 in the evening", "raat 9 baje"
        if PART[part] >= 14 and h < 12 and not (PART[part] == 21 and h < 5):
            h += 12
        elif PART[part] == 21 and h == 12:
            h = 0
    elif 1 <= h <= 12 and not m[0].startswith("0"):
        if day_named:                            # nobody plans for 5 in the morning unsaid
            h = h + 12 if h < 7 else h
        elif h < 12 and (h, mi) <= (now.hour, now.minute):
            h += 12                              # the next time that clock face comes round
        elif h == 12 and now.hour >= 12 and (12, mi) <= (now.hour, now.minute):
            h = 0
    return h, mi, rest


def _day(t: str, today: date) -> tuple[date | None, bool]:
    """The day named, and whether anything looked like one (so a bad one is refused)."""
    def make(y, m, d):
        try:
            return date(int(y), int(m), int(d))
        except ValueError:
            return None

    if re.search(r"\b(day after tomorrow|parso|parson)\b", t):
        return today + timedelta(2), True
    if re.search(r"\b(tomorrow|tmrw|tomoro|kal)\b", t):
        return today + timedelta(1), True
    if re.search(r"\byesterday\b", t):
        return today - timedelta(1), True
    if re.search(r"\b(today|aaj|now|tonight)\b", t):
        return today, True
    if m := re.search(r"\b(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})\b", t):
        return make(*m.groups()), True
    if m := re.search(r"\b(\d{1,2})[-/.](\d{1,2})[-/.](\d{4}|\d{2})\b", t):      # as written in India
        return make(int(m[3]) + (2000 if len(m[3]) == 2 else 0), m[2], m[1]), True
    if m := re.search(rf"\b(\d{{1,2}})\s*(?:st|nd|rd|th)?\s*(?:of )?[- ]?{_MON}(?:,?[- ]*('?\d{{2}}\b(?!:)|\d{{4}})?)?", t):
        d, mon, y = m[1], MONTHS[m[2]], m[3]
    elif m := re.search(rf"\b{_MON}\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?!:)(?:,?\s*(\d{{4}}))?", t):
        d, mon, y = m[2], MONTHS[m[1]], m[3]
    elif m := re.search(r"\b(\d{1,2})/(\d{1,2})\b", t):
        d, mon, y = m[1], int(m[2]), None
    else:
        m = None
    if m:
        if y:
            y = int(y.strip("'"))
            return make(y + 2000 if y < 100 else y, mon, d), True
        for yy in range(today.year, today.year + 9):       # the next time it comes round (29 Feb waits)
            got = make(yy, mon, d)
            if got and got >= today:
                return got, True
        return None, True
    if m := re.search(rf"\b(next |this |coming )?{_WDAY}\b", t):
        ahead = (WEEK.index(m[2][:3]) - today.weekday()) % 7 or 7
        return today + timedelta(ahead), True
    if re.search(r"\bnext week\b|\bagle hafte\b", t):
        return today + timedelta(7), True
    if re.search(r"\b(end of (the |this )?month|month end)\b", t):
        return months_on(today.replace(day=1), 1) - timedelta(1), True
    if re.search(r"\bnext month\b|\bagle mahine\b", t):
        return months_on(today, 1), True
    if re.search(r"\bnext year\b|\bagle saal\b", t):
        return months_on(today, 12), True
    if re.search(r"\bweekend\b", t):
        return today + timedelta((5 - today.weekday()) % 7), True
    if m := re.search(r"\b(?:the )?(\d{1,2})(?:st|nd|rd|th)\b", t):
        for n in range(3):
            first = months_on(today.replace(day=1), n)
            got = make(first.year, first.month, m[1])
            if got and got >= today:
                return got, True
        return None, True
    return None, False


def read(text: str, now: datetime | None = None) -> Moment | None:
    """The moment these words name, or None when they do not name one."""
    now = now or datetime.now()
    t = " " + " ".join(str(text or "").lower().replace("’", "'").split()) + " "
    if not t.strip():
        return None
    for h, e in HINDI.items():
        t = re.sub(rf"\b{h}\b", e, t)
    t = re.sub(r"\b([a-z]+)(?= baje\b)", lambda m: NUMBERS.get(m[1], m[1]), t)
    if re.fullmatch(r"\s*(?:right )?now\s*", t):
        return Moment(now, True)
    # A length of time from now: "in 2 hours", "20m", "3 weeks ago", "2 ghante baad".
    ago = bool(re.search(r"\b(ago|pehle)\b", t))
    named = _day(t, now.date())
    got = spans(t)
    if got and not named[1] and (ago or re.search(r"\b(in|after|from now|later|mein|me|baad)\b", t) or not re.search(r"[a-z]{3,}", re.sub(_UNIT + r"|\b(half|and|couple)\b", "", t))):
        at = now
        for n, u in got:
            at = shift(at, -abs(n) if ago else n, u)
        c = clock(re.sub(r"(\d+(?:\.\d+)?)\s*" + _UNIT, " ", t), True, now)
        coarse = all(u[0] in "dwy" or u.startswith(("mo", "mah", "haf", "saal")) for _, u in got)
        if c and coarse:
            return Moment(at.replace(hour=c[0], minute=c[1], second=0, microsecond=0), True)
        return Moment(at, not coarse)
    day, looked = named
    if looked and day is None:
        return None
    if day and re.search(r"\d{4}-\d\d?-\d\d?", t) and (m := re.search(r"\b(\d{1,2}):(\d{2})(?::\d{2})?\b(?!\s*[ap]\.?m)", t)) \
            and int(m[1]) < 24 and int(m[2]) < 60:         # a written-out stamp is on the 24-hour clock
        return Moment(datetime.combine(day, datetime.min.time()).replace(hour=int(m[1]), minute=int(m[2])), True)
    c = clock(t, bool(day) and "tonight" not in t and day != now.date(), now)
    if day is None and c is None:
        return None
    if c is None:
        return Moment(datetime.combine(day, datetime.min.time()), False)
    at = datetime.combine(day or now.date(), datetime.min.time()).replace(hour=c[0], minute=c[1])
    if at <= now and day is None or "tonight" in t and c[0] < 5:
        at += timedelta(1)
    return Moment(at, True)


def day_of(text: str, today: date | None = None) -> date | None:
    m = read(text, datetime.combine(today, datetime.min.time()) if today else None)
    return m.day if m else None


def human(at: datetime, now: datetime | None = None, timed: bool = True) -> str:
    """'today at 17:00', 'tomorrow at 09:00', 'Fri 14 Feb 2030'."""
    now = now or datetime.now()
    gap = (at.date() - now.date()).days
    day = {0: "today", 1: "tomorrow"}.get(gap) or f"{at:%a} {at.day} {at:%b}" + (f" {at.year}" if at.year != now.year else "")
    return day + (f" at {at:%H:%M}" if timed else "")
