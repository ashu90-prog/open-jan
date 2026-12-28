"""Videos: "play X on YouTube" opens the video itself, not a search, and says so only when Windows reports it playing."""
from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass

from . import media, reflex, stage
from . import tier2_uia as t2

UA = {"User-Agent": "Jan-desktop-assistant/1.0", "Accept-Language": "en"}


@dataclass
class Video:
    id: str
    title: str
    by: str = ""
    long: str = ""
    live: bool = False

    @property
    def url(self) -> str:
        return f"https://www.youtube.com/watch?v={self.id}"


def read(page: str) -> list[Video]:
    """The videos of a YouTube result page, in its order; paid places and channels are left out."""
    m = re.search(r"var ytInitialData = (\{.*?\});</script>", page, re.S)
    if not m:
        return []
    out: list[Video] = []
    words = lambda o: "".join(r.get("text", "") for r in (o or {}).get("runs", [])) or (o or {}).get("simpleText", "")

    def walk(o):
        if isinstance(o, dict):
            if isinstance(v := o.get("videoRenderer"), dict) and re.fullmatch(r"[\w-]{11}", str(v.get("videoId"))):
                long = words(v.get("lengthText"))
                out.append(Video(v["videoId"], words(v.get("title")), words(v.get("ownerText")), long, not long))
            for k, x in o.items():
                if k not in ("adSlotRenderer", "videoRenderer"):
                    walk(x)
        elif isinstance(o, list):
            for x in o:
                walk(x)
    walk(json.loads(m[1]))
    return out


def find(want: str) -> list[Video]:
    from .net import request
    r = request("GET", "https://www.youtube.com/results", params={"search_query": want}, headers=UA, follow_redirects=True, timeout=12)
    r.raise_for_status()
    return read(r.text)


def pick(rows: list[Video], want: str) -> Video | None:
    """YouTube's own order knows best what people mean; the words asked for decide between its first ones."""
    from .play import fits
    live = bool(re.search(r"(?i)\blive\b", want))
    rows = [v for v in rows if live or not v.live][:8] or rows[:8]
    q = re.sub(r"(?i)\b(?:official|music|video|song|full|hd|4k|lyrics?|latest|new)\b", " ", want)
    q = q if q.split() else want
    return max(((fits(v.title, v.by, q) - .06 * i, -i, v) for i, v in enumerate(rows)), key=lambda t: t[:2])[2] if rows else None


def _browsers() -> list:
    return [p for p in media.players() if p.app in ("Brave", "Chrome", "Edge", "Firefox", "Opera", "Vivaldi")]


def play(want: str) -> tuple[bool, str]:
    """Open the video and see that it plays."""
    from . import tier1_commands as t1
    from .play import _WORDS
    try:
        v = pick(find(want), want)
    except Exception as e:  # noqa: BLE001 - no internet, or the page looks different now
        v, why = None, type(e).__name__
    else:
        why = "no video came up"
    if v is None:
        from .sites import search_url
        t1.execute("open", {"target": search_url("youtube", want)})
        return False, f"I could not pick a video for {want!r} by myself ({why}). The YouTube search is open, nothing is playing yet."
    for p in media.players(titles=False):                 # two sounds at once help nobody
        if p.playing:
            media.pause(p.app)
    res = t1.execute("open", {"target": v.url})
    if not res.ok:
        return False, res.text
    told, name = set(_WORDS(v.title)), f"\"{v.title}\"" + (f" by {v.by}" if v.by else "")

    def on():
        return next((p for p in _browsers() if p.playing and (len(told & set(_WORDS(p.title))) * 2 >= len(told) or not told)), None)

    def wait(most: float):
        end = time.perf_counter() + most
        while time.perf_counter() < end:
            if p := on():
                return p
            time.sleep(.06)
    if wait(6):
        return True, f"Playing {name} on YouTube."
    # The browser held it back until somebody presses play: its own button, by name, never a blind key.
    held = next((p for p in _browsers() if told & set(_WORDS(p.title))), None)
    if held is not None:
        media.resume(held.app)
        if wait(1.5):
            return True, f"Playing {name} on YouTube."
    h = next((r[0] for r in reflex._open_windows() if "youtube" in r[2].lower() and r[1].lower() in ("brave", "chrome", "msedge", "firefox", "opera", "vivaldi")), 0)
    if h:
        stage.work_on(h)
        with reflex.Eye(h) as eye:
            b = eye.until(lambda rows: next((c for c in rows if c.role == "Button" and re.match(r"(?i)play(?: \(k\)| keyboard shortcut k)?$", c.name)), None), 3)
            if b is not None:
                t2.press_control(h, b.index, b.name, 1, b.el)
        if wait(4):
            return True, f"Playing {name} on YouTube."
    return False, f"{name} is open on YouTube, but Windows does not report it playing. An advert may be running, or the page waits for a click on play."
