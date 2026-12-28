"""Answers that need no model at all.

"what is 15% of 2300" does not need a network round trip, a quota or a
connection. Each rule matches the WHOLE message, so anything with more to it
goes to the model as before, and a rule whose tool fails also hands over: this
layer may only ever answer, never refuse.

Everything goes through the tool registry, so approvals and the path guard
apply exactly as they do when the model makes the call.
"""
from __future__ import annotations

import re

_LEAD = re.compile(r"^(?:hey\s+)?(?:jan[,:]?\s+)?(?:please\s+|can you\s+|could you\s+)?", re.I)
_ASK = r"(?:what(?:'?s| is)\s+|calculate\s+|work out\s+|compute\s+|how much is\s+)?"
_DATE = r"[\w ,/\-]{3,30}"
_WHEN = (r"(?:in\s+(?:\d+|an?|half an)\s*(?:seconds?|secs?|minutes?|mins?|hours?|hrs?|days?)"
         r"|(?:today |tomorrow )?at\s+\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)?"
         r"|tomorrow(?:\s+at\s+\d{1,2}(?:[:.]\d{2})?\s*(?:am|pm)?)?)")

R = re.compile
RULES: list[tuple[re.Pattern[str], str, object]] = [
    (R(_ASK + r"(?P<e>-?\d+(?:\.\d+)?\s*[A-Za-z°/]+\s+(?:to|in|into|as)\s+[A-Za-z°/]+)", re.I),
     "convert_units", lambda m: {"expression": re.sub(r"^convert\s+", "", m["e"])}),
    (R(r"convert\s+(?P<e>-?\d+(?:\.\d+)?\s*[A-Za-z°/]+\s+(?:to|in|into)\s+[A-Za-z°/]+)", re.I),
     "convert_units", lambda m: {"expression": m["e"]}),
    (R(r"(?:flip|toss) a coin|heads or tails", re.I), "flip_coin", lambda m: {}),
    (R(r"roll (?:a|the) (?:die|dice)", re.I), "roll_dice", lambda m: {"dice": "1d6"}),
    (R(r"roll (?P<d>\d{1,2}d\d{1,3})", re.I), "roll_dice", lambda m: {"dice": m["d"]}),
    (R(r"(?:show |what(?:'?s| is) (?:on )?|list )(?:me )?my (?:to-?do(?: list)?|tasks)", re.I),
     "todo_list", lambda m: {}),
    (R(r"add (?P<t>.{2,120}?) to (?:my |the )?(?:to-?do(?: list)?|tasks)", re.I),
     "todo_add", lambda m: {"task": m["t"]}),
    (R(rf"remind me (?P<w>{_WHEN}) to (?P<t>.{{2,160}})", re.I),
     "remind_me", lambda m: {"what": m["t"], "when": m["w"]}),
    (R(rf"remind me to (?P<t>.{{2,160}}?) (?P<w>{_WHEN})", re.I),
     "remind_me", lambda m: {"what": m["t"], "when": m["w"]}),
    (R(rf"how (?:many days|long) (?:until|till|to) (?P<d>{_DATE})", re.I),
     "time_left", lambda m: {"when": m["d"]}),
]
_SUM = R(_ASK + r"(?P<e>[-\d\s.,+*/x×÷^%()=√]+|[-\d\s.,+*/x×÷^%()=√]*"
         r"(?:(?:sqrt|sin|cos|tan|log10|log|ln|of|pi)\b[-\d\s.,+*/x×÷^%()=√]*)+)", re.I)


# "Remember that my locker code is on the shelf": said by the owner, so it is simply kept.
KEEP = R(r"(?:remember|note|yaad rakh(?:o|na)?)\s+(?:that\s+|ki\s+|this:?\s+)?(?!to\b|when\b|how\b|what\b|me\b|the time\b|it\b|this\b|that\b)(?P<t>.{4,300})", re.I)


def keep(a, text: str) -> str | None:
    s = _LEAD.sub("", text.strip(), count=1).strip().rstrip(". ")
    m = KEEP.fullmatch(s)
    if not m or "?" in s or re.search(r"(?i)\b(?:password|passcode|otp|pin|api key|token|cvv)\b", s):
        return None                    # secrets are not for the notes: the model explains that
    t = m["t"].strip()
    k = re.fullmatch(r"(?i)my\s+(.{2,40}?)\s+(?:is|are)\s+(.+)", t)
    key, value = (k[1].lower(), k[2]) if k else (" ".join(t.split()[:6]).lower(), t)
    a.store.remember(key, value, source="told me to remember", confidence=1.0)
    return f"Got it. Your {key}: {value}." if k else f"Noted: {t}."


# "Add my chemistry exam to the calendar for 5 January": asked for outright, so no second question.
DATE = R(r"(?:add|put|save|note) (?P<t>.{3,100}?) (?:to|in|on) (?:my |the |your )?calend[ae]r (?:for |on |at )?(?P<w>[\w ,/\-]{3,40})", re.I)


def put_date(a, text: str) -> str | None:
    s = _LEAD.sub("", text.strip(), count=1).strip().rstrip(". ")
    m = DATE.fullmatch(s)
    if not m or re.search(r"(?i)\bat\s+\d", m["w"]):
        return None                    # with a time in it the model reads it better
    from ..memory.calendar import parse_date
    iso = parse_date(m["w"].strip())
    if iso is None:
        return None
    title = re.sub(r"(?i)^(?:my|the|a|an)\s+", "", m["t"].strip())
    eid = a.calendar.add(title[:1].upper() + title[1:], iso, "", False, "", "", 3)
    ev = next((e for e in a.calendar.all() if e.id == eid), None)
    return f"In the calendar: {ev.line() if ev else title}."


def match(text: str) -> tuple[str, dict] | None:
    s = _LEAD.sub("", text.strip(), count=1).strip().rstrip("?.! ")
    if not s or len(s) > 220 or "\n" in s:
        return None
    # "18 percent of 2500", "2500 ka 18 percent kitna hota hai"
    s = re.sub(r"(?i)\s*(?:kitn[aei]|कितन[ाीे])\s*(?:hota|hoga|hote|होता|होगा|होते)?\s*(?:hai|hain|है|हैं)?$", "", s) if re.search(r"\d", s) else s
    s = re.sub(r"(?i)(?<=\d)\s*(?:per ?cent|pratishat|प्रतिशत)(?!\w)", "%", s)
    s = re.sub(r"(?i)^(\d[\d,.]*)\s*(?:ka|का)\s*(\d[\d.]*)\s*%$", r"\2% of \1", s)
    s = re.sub(r"(?i)(?<=\d)\s*(?:guna|times|multiplied by|गुना)\s*(?=\d)", "*", s)
    s = re.sub(r"(?i)(?<=\d)\s*divided by\s*(?=\d)", "/", s)
    for rx, tool, build in RULES:
        m = rx.fullmatch(s)
        if m:
            return tool, build(m)
    m = _SUM.fullmatch(s)
    if m:
        e = m["e"].strip()
        # A bare number, a date or a phone number is not a sum.
        if re.search(r"\d", e) and re.search(r"[+*/x×÷^%√]|\d\s*-\s*\d|[a-z(]", e, re.I) \
                and not re.fullmatch(r"\d{1,4}[-/]\d{1,2}[-/]\d{1,4}|[\d\s+-]*\d{5}[\d\s-]*", e):
            return "calculate", {"expression": e}
    return None


async def answer(assistant, text: str) -> str | None:
    if (kept := keep(assistant, text)) is not None:
        return kept
    if (dated := put_date(assistant, text)) is not None:
        return dated
    if not assistant.cfg.get("instant.enabled", True):
        return None
    from .glance import look
    try:
        if (seen := look(assistant, text)) is not None:
            return seen
    except Exception:
        pass                           # a glance may only ever answer: the model takes over
    hit = match(text)
    if hit is None or assistant.tools.get(hit[0]) is None:
        return None
    res = await assistant.tools.call(*hit)
    return res.content[:1].upper() + res.content[1:] if res.ok else None
