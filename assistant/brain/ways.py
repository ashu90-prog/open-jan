"""Ways that worked: the same request again needs no thinking.

When the tool loop has finished a plain job on the PC, the calls that did it are kept
under the exact words of the request, but only once the owner's next message is not a
complaint. Said again, they run straight away. Nothing is kept that sends, pays,
deletes, holds a secret, or leans on the talk around it ("that one", "again").
"""
from __future__ import annotations

import re
import time
from pathlib import Path

from ..desktop.operator import ONCE
from ..kernel import jsonstate

CAN = {"act_now", "desktop_command", "desktop_sequence", "focus_window", "click_name", "search_site", "media", "open_url", "volume", "screen_brightness", "move_window", "do_on_screen"}
LEANS = re.compile(r"(?i)\b(?:it|its|that|this|these|those|them|again|same|other|another|second|first|next|previous|last|latest|newest|there|yes|ok|today'?s?|tomorrow|now the|instead|usko|isko|wo|woh|yeh|ye|wala|wali|phir|dobara|aaj|kal)\b")
SECRET = re.compile(r"(?i)password|passcode|\botp\b|\bpin\b|api key|token|cvv|secret")
WRONG = re.compile(r"(?i)\b(?:no|nope|not|wrong|nothing|still|again|instead|failed|nahi\w*|nhi|galat|dobara|phir se|undo|stop|why)\b|n't\b|नहीं|गलत")


def key(text: str) -> str:
    return " ".join(re.sub(r"(?i)^(?:(?:hey|ok|jan|please|pls|bro|can you|could you)\W+)+|\W+(?:please|pls|bro|now|jan)\W*$", "", re.sub(r"[^\w\s.+-]", " ", text.lower())).split())


class Ways:
    def __init__(self, a):
        self.a = a
        self.file = Path(str(a.cfg.get("paths.logs"))).parent / "state" / "ways.json"
        self._new: tuple[str, dict] | None = None
        self._used = ""

    def heard(self, text: str) -> None:
        """The next message is the verdict on the last job."""
        wrong = bool(WRONG.search(text)) and len(text.split()) <= 25
        if self._new and not wrong:
            k, way = self._new
            jsonstate.update(self.file, lambda d: dict(list({**(d or {}), k: way}.items())[-300:]), {})
        if self._used and wrong:
            jsonstate.update(self.file, lambda d: {k: v for k, v in (d or {}).items() if k != self._used}, {})
        self._new, self._used = None, ""

    def worked(self, text: str, calls: list, answer: str) -> None:
        if not calls or len(calls) > 4 or len(text.split()) > 16 or LEANS.search(text) or ONCE.search(text) or SECRET.search(text + str(calls)) or "\n" in text \
                or any(n not in CAN or "***" in str(v) or ONCE.search(str(v)) for n, v in calls):
            return
        short = answer.strip()
        self._new = key(text), {"calls": [[n, dict(v)] for n, v in calls], "said": short if len(short) < 160 and not re.search(r"\d", short) else "", "at": time.time()}

    def known(self, text: str) -> dict | None:
        if len(text) > 200 or LEANS.search(text) or ONCE.search(text):
            return None
        way = (jsonstate.load(self.file, {}) or {}).get(key(text))
        return way if way and all(n in CAN for n, _ in way["calls"]) else None

    async def again(self, text: str) -> str | None:
        """Do it as last time. None = not known, or it did not work this time and has to be thought about."""
        way = self.known(text)
        if way is None:
            return None
        r = None
        for n, args in way["calls"]:
            r = await self.a.tools.call(n, dict(args))
            if not r.ok:
                if "got no yes" not in r.content:
                    self._used = key(text)
                    self.heard("wrong")
                return None
        self._used = key(text)
        return way["said"] or "Done. " + r.content.split("\n")[-1][:200]


TRANSLATE = """Turn a request about a Windows PC into plain orders, one per line. Only these orders exist:
open <app, site or folder> | close <app> | switch to <app> | minimise <app> | maximise <app> | snap <app> left | snap <app> right | show the desktop
volume <0-100> | louder | quieter | mute | unmute | brightness <0-100> | brighter | dimmer | lock the pc
new tab | close tab | next tab | previous tab | reopen tab | refresh | go back | go forward | zoom in | zoom out | fullscreen
scroll down <n> | scroll up <n> | go to the top | go to the bottom | press <keys> | type <text> | click <words on the button>
search <site> for <words> | google <words> | play <song> on spotify | play <video> on youtube | pause the music | next song
do in <app>: <goal>          (for anything inside one app that needs looking at the screen)
Open windows now: {windows}
Rules: every wish in the request must be covered, nothing added. Typing goes to the app opened or switched to just before.
If it asks a question, wants information back, sends, posts, buys, deletes, installs or runs something, is about files or plans, or is unclear: answer only NO.
A complaint about the PC is a wish: "the screen is too dark" is brighter, "I can't hear it" is louder.
"Out of my way" is minimise; close only when closing is asked for.
Example: "open calculator and add 5 and 9" is the one order: do in calculator: add 5 and 9
Answer with the orders or NO, nothing else.

Request: {text}"""


async def translate(a, text: str) -> list[str] | None:
    """A new wish in plain orders, by the quick models side by side. None when it is not that kind of wish."""
    import asyncio
    from ..desktop import swift
    from ..desktop.monitors import windows
    from .providers import Message
    if not a.duo.on or len(text.split()) > 40:
        return None
    here = ", ".join(dict.fromkeys(re.sub(r"(?i)\.exe$", "", w.exe) for w in windows() if w.title))[:300]
    msgs = [Message(role="user", content=TRANSLATE.format(windows=here, text=text))]
    left = {asyncio.create_task(a.duo._say(str(m), msgs, 7, 300, 0.0)) for m in (a.cfg.get("desktop.planners") or ["jan-fast", "jan-talk"])}
    try:
        while left:
            done, left = await asyncio.wait(left, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                rows = [re.sub(r"^\s*(?:[-*]|\d+[.)])\s*", "", r).strip(" `") for r in (t.result() or "").splitlines() if r.strip(" `")]
                if rows == ["NO"] or rows and rows[0].upper().startswith("NO"):
                    return None
                if rows and len(rows) <= 10 and await asyncio.to_thread(lambda: all(re.match(r"(?i)do in [^:]{2,30}: .", r) or swift.reads(r, rows) for r in rows)):
                    return rows
        return None
    finally:
        for t in left:
            t.cancel()
