"""Music by voice: "play X on Spotify", "stop it", "next song", in English and Hinglish.

No model. The sentence is matched as a whole, Spotify is sent straight to its
search page by its own link, the right result is pressed while the page is still
filling, and the answer says what Windows reports as playing.
"""
from __future__ import annotations

import os
import re
import time
from urllib.parse import quote

from . import media, reflex, stage
from . import tier2_uia as t2

_LEAD = r"(?:(?:hey|ok(?:ay)?|jan|please|pls|plz|bro|bhai|yaar|now|just|can you|could you|will you|and|no|abhi|zara)[\s,!.]+)*"
_TAIL = r"(?:[\s,!.]+(?:now|please|pls|plz|bro|bhai|yaar|jan|man|for me|right now|immediately|abhi|na|ok))*[\s!.?]*"
_MUSIC = r"(?:(?:the|this|that|my|all)\s+)?(?:music|songs?|track|audio|playback|player|gaan[ae]|gan[ae]|sound|spotify|youtube(?: video)?|video|गाना|गाने|म्यूजिक)"
_R = lambda s: re.compile("(?i)^" + _LEAD + "(?:" + s + ")" + _TAIL + "$")

STOP = _R(rf"(?:stop|pause|halt|end|kill|turn off|shut off|switch off)\s+(?:playing\s+)?{_MUSIC}(?:\s+(?:on|in)\s+(?P<app>spotify|brave|chrome|edge|youtube|vlc))?|stop playing(?:\s+{_MUSIC})?|pause(?: it| that| this)?"
          rf"|{_MUSIC}\s+(?:ko\s+)?(?:band|bandh|rok|roko|pause|stop|off|बंद|रोक)\s*(?:kar\s?(?:o|do|de|dena|na)?|karo|do|de|dena|कर(?:ो| दो)?|दो)?|(?:band|bandh) (?:kar\s?(?:o|do|de)|karo) {_MUSIC}|turn {_MUSIC} off|गाना बंद करो|गाना रोको")
IT = _R(r"(?:stop|halt)(?:\s+(?:it|that|this|playing))?|(?:band|bandh) (?:kar\s?(?:o|do|de)|karo)|ruko?|roko|rok do|(?:isko|ise|isse|usko) (?:band|bandh|rok)\s*(?:kar\s?(?:o|do|de)|karo|do|de)?|बंद करो|रोको")
STILL = _R(r"(?:(?:it(?:'?s| is)?|that(?:'?s| is)?|the (?:music|song)|spotify)\s+)?(?:is\s+)?(?:(?:still|abhi bhi)\s+)?(?:not|n't|didn'?t|did not|hasn'?t|nahi|nhi)\s+(?:stop(?:ped|ping)?|paused?|band(?:h)? hua|ruka)(?:\s+(?:it|yet|bro|abhi))*(?:[\s,]+you have to .{2,60})?"
           r"|(?:(?:it(?:'?s| is)?|the (?:music|song)|spotify)\s+)?(?:is\s+)?still (?:playing|going|on|running|nothing)|still not (?:stopped|paused).{0,60}|(?:gaana|gana|music) (?:abhi bhi |ab bhi )?(?:chal|baj) rah[aie] hai|band(?:h)? nahi hua|nothing happened|still nothing")
GO = _R(rf"(?:resume|continue|unpause)(?:\s+(?:it|{_MUSIC}|playing))?|(?:play|start)(?:\s+(?:it|{_MUSIC}|some music))?(?:\s+again)?|{_MUSIC}\s+(?:phir se |wapas )?(?:chala|baja|chalu|play|start)\s*(?:o|do|de|kar\s?(?:o|do|de)|karo)?")
NEXT = _R(r"(?:play |skip to |go to )?(?:the )?next(?: (?:song|track|one|music|gaana|gana))?|skip(?: (?:it|this|this song|the song|song|track))?|(?:agl[ai]|next|dusra) (?:gaana|gana|song|wala)(?: (?:chala|laga|baja)\s*(?:o|do|de))?")
BACK = _R(r"(?:play |go (?:back )?to )?(?:the )?(?:previous|last) (?:song|track|one)|(?:pichl[ai]|pehle wala) (?:gaana|gana|song)(?: (?:chala|laga|baja)\s*(?:o|do|de))?")
WHAT = _R(r"what(?:'?s| is) (?:playing|this song|the song|the name of (?:this|the) song)(?: (?:right )?now)?|which song is (?:this|playing)|(?:is (?:it|the music|spotify|anything) (?:still )?(?:playing|paused|stopped))|(?:kaunsa|konsa|kaun sa) (?:gaana|gana|song) (?:chal|baj) rah[ai] hai|(?:ye|yeh) (?:kaunsa|konsa) (?:gaana|gana|song) hai")
_ON = r"(?:on|in|from|using|through|via|pe|par|mein|me|se)"
PLAY = [_R(rf"(?:open|launch|start|go to|use)\s+(?:up\s+)?spotify\s*(?:,|and|then|aur|&|\+)?\s*(?:then\s+|and\s+)?(?:play|search(?: for)?(?=.*\bplay\b)|put on|start)\s+(?P<q>.+?)"),
        _R(rf"(?:play|put on|start playing|listen to)\s+(?P<q>.+?)\s+{_ON}\s+(?:my\s+)?spotify"),
        _R(rf"spotify\s+{_ON}\s+(?P<q>.+?)\s+(?:play|chala|laga|baja|bajao|chalao|lagao)\s*(?:o|do|de|dena|kar\s?(?:o|do|de)|karo|na)?"),
        _R(rf"(?P<q>.+?)\s+spotify\s+{_ON}\s+(?:play|chala|laga|baja|bajao|chalao|lagao)\s*(?:o|do|de|dena|kar\s?(?:o|do|de)|karo|na)?"),
        _R(r"spotify (?:khol|open)\s*(?:o|do|kar|ke|karke|kar ke|karo|ke)*\s*(?:aur\s+)?(?P<q>.+?)\s+(?:play|chala|laga|baja|bajao|chalao|lagao)\s*(?:o|do|de|dena|kar\s?(?:o|do|de)|karo|na)?")]
BARE = _R(r"play\s+(?:me\s+)?(?:the\s+)?(?:song|music|track|playlist|album)\s+(?P<q>.{2,80}?)|play\s+(?P<q2>my .{2,40} playlist|.{2,60}? by .{2,40}?)")
# More than playing was asked for, or it is not about sound: the model takes it.
MORE = re.compile(r"(?i)\b(?:and|then|aur|phir)\s+(?:then\s+)?(?:close|open|send|tell|show|search|add|like|set|turn|make|remind|write|pause|stop|download|lower|increase|message)\b|\b(?:after|when|every|until|tomorrow|at \d|in \d+ (?:min|sec|hour)\w*|game|chess|quiz|video|youtube)\b")
MORE_V = re.compile(MORE.pattern.replace("|video|youtube", ""))
_DO = r"(?:play|chala|laga|baja|bajao|chalao|lagao|dikha|dikhao)\s*(?:o|do|de|dena|kar\s?(?:o|do|de)|karo|na)?"
_YT = r"(?:you\s?tube|yt)"
VIDEO = [_R(rf"(?:open|launch|start|go to|use)\s+(?:up\s+)?{_YT}\s*(?:,|and|then|aur|&|\+)?\s*(?:then\s+|and\s+)?(?:play|put on|start|(?:search(?: for)?|find)(?=.*\bplay\b))\s+(?P<q>.+?)(?:\s+(?:and|then)(?:\s+then)?\s+play(?: it)?)?"),
         _R(rf"(?:search(?: for)?|find)\s+(?P<q>.+?)\s+{_ON}\s+{_YT}\s+(?:and|then)(?:\s+then)?\s+play(?: it)?"),
         _R(rf"(?:play|put on|start playing|watch)\s+(?:me\s+)?(?P<q>.+?)\s+{_ON}\s+(?:my\s+)?{_YT}"),
         _R(rf"{_YT}\s+{_ON}\s+(?P<q>.+?)\s+{_DO}"), _R(rf"(?P<q>.+?)\s+{_YT}\s+{_ON}\s+{_DO}"),
         _R(r"(?:play|put on)\s+(?:me\s+)?(?:a |the |some )?videos?\s+(?:of|about|on|called|named)\s+(?P<q>.+?)"),
         _R(r"(?:play|put on)\s+(?:me\s+)?(?:the\s+)?(?P<q>.{2,80}? (?:music video|official video|video|trailer|teaser))")]
# "play Believer": nothing but a name. Games, files and things on the screen are something else.
NAME = _R(r"play\s+(?:me\s+)?(?P<q>[^\s].{1,60}?)")
THING = re.compile(r"(?i)^(?:it|this|that|them|something|anything|a|an|the|some)?\s*(?:one|song|video|music)?$|\b(?:games?|chess|ludo|quiz|cards?|role|dead|with (?:me|you)|sudoku|puzzle|cricket|football|roblox|minecraft|piano|guitar|results?|file|folder|mp4|mp3|"
                   r"download(?:s|ed)?|desktop|laptop|screen|recording|render(?:ed)?|produced|reel|short|you (?:just )?(?:made|created|sent)|i (?:just )?(?:made|sent|downloaded)|voice note|audio|sound|alarm|slideshow|presentation|netflix|prime|hotstar|vlc|tv|cast)\b|\b(?:first|second|third|last|next) (?:one|video|result)|[?\\/:]")
OTHER = re.compile(r"(?i)\b(?:remix|lo-?fi|slowed|reverb|cover|karaoke|instrumental|sped|8d|nightcore|live|mashup|version|edit|unplugged|acoustic|ringtone|tribute|dj)\b")
_WORDS = lambda s: re.findall(r"[^\W_]+", re.sub(r"['’]", "", s.lower()))


def asked(text: str) -> tuple[str, str] | None:
    """(what, detail) when the whole message is about sound; None when it is anything else."""
    s = " ".join(text.replace("’", "'").split())
    if not s or len(s) > 140:
        return None
    for rx, what in ((STILL, "still"), (STOP, "stop"), (NEXT, "next"), (BACK, "back"), (WHAT, "what"), (GO, "go"), (IT, "it")):
        if m := rx.match(s):
            app = (m.groupdict().get("app") or ("spotify" if re.search(r"(?i)\bspotify\b", s) else "")).lower()
            return what, "" if app == "youtube" else app
    for rx in [*PLAY, BARE]:
        if m := rx.match(s):
            d = m.groupdict()
            q = re.sub(r"(?i)^(?:the\s+)?(?:song|track|music)\s+(?:called\s+|named\s+)?|\s+(?:song|gaana|gana|for me)$", "", (d.get("q") or d.get("q2") or "").strip(" \"'.,!?")).strip()
            if len(q) > 1 and not MORE.search(q):
                return "play", q
    for rx in VIDEO:
        if m := rx.match(s):
            q = re.sub(r"(?i)\s+(?:for me)$", "", m["q"].strip(" \"'.,!?")).strip()
            if len(q) > 1 and not MORE_V.search(q) and not THING.search(q):
                return "video", q
    if (m := NAME.match(s)) and not MORE.search(q := m["q"].strip(" \"'.,!?")) and not THING.search(q) and len(q.split()) <= 8 and not re.search(rf"(?i)\s{_ON}\s", q):
        return "play", q
    return None


# -- Spotify ------------------------------------------------------------
def fits(title: str, by: str, want: str) -> float:
    """How well a result answers what was asked: its words, its artist, and no remix nobody asked for."""
    q, have = _WORDS(want.replace(" by ", " ")), _WORDS(title)
    everything = set(have) | set(_WORDS(by))
    if not q or not have:
        return 0.0
    near = lambda w: w in everything or len(w) > 3 and any(len(e) > 3 and (e.startswith(w) or w.startswith(e) or _close(w, e)) for e in everything)
    hit = sum(near(w) for w in q) / len(q)
    core = _WORDS(re.sub(r"\(.*?\)|\[.*?\]|\s[-–—|]\s.*", " ", title)) or have       # 'Kesariya (From "Brahmastra")' is simply Kesariya
    extra = len([w for w in core if w not in q]) / len(core)
    odd = 0.3 if OTHER.search(title) and not OTHER.search(want) else 0.0
    return hit - 0.18 * extra - odd


def _close(a: str, b: str) -> bool:
    """Heard or spelt a little differently: "chaleesa" and "chalisa"."""
    from difflib import SequenceMatcher
    return abs(len(a) - len(b)) <= 3 and SequenceMatcher(None, a, b).ratio() >= 0.78


def results(rows: list, want: str = "") -> list[tuple[str, str, object]]:
    """(title, artists, play button) of what a Spotify search page shows, in its own order."""
    page = next((i for i, c in enumerate(rows) if c.role == "Group" and c.name.lower().startswith("search for ")), None)
    if page is None:
        return []
    out, top = [], None
    for i in range(page + 1, len(rows)):
        c = rows[i]
        if c.role != "Button":
            continue
        if c.name == "Play" and top is None:                         # the big first result: its name stands before its button
            before = next((x.name for x in rows[page + 1:i] if x.role == "DataItem" and x.name), "")
            by = " ".join(x.name for x in rows[page + 1:i] if x.role == "Hyperlink" and x.name != before)
            top = (before, by, c)
            out.append(top)
        elif m := re.match(r"Play (.+)", c.name):
            name, _, by = m[1].partition(" by ")
            by = by or " ".join(x.name for x in rows[i:i + 7] if x.role in ("Hyperlink", "DataItem") and x.name != name)
            out.append((name, by, c))
    return out


def best(rows: list, want: str):
    found = results(rows)
    if not found:
        return None
    # Spotify's own first result is the one most people mean; the order below it counts a little too.
    scored = [(fits(n, by, want) - 0.012 * i + (0.08 if c.name == "Play" else 0), n, by, c) for i, (n, by, c) in enumerate(found)]
    return max(scored, key=lambda t: t[0])


def own(rows: list, want: str):
    """A playlist of the owner's that is named outright, from the list at the side. No search needed."""
    w = " ".join(x for x in _WORDS(want) if x not in ("my", "the", "playlist", "songs", "song", "mera", "meri", "wala", "wali"))
    if want.lower().strip() in ("liked songs", "my liked songs", "my songs", "my favourites", "my favorites"):
        w = "liked songs"
    asked_list = bool(re.search(r"(?i)\bplaylist\b|^my\b|\bliked\b", want))
    for i, c in enumerate(rows):
        if c.role == "Button" and c.name.startswith("Play ") and c.name != "Play" and w:
            n = " ".join(_WORDS(c.name[5:]))
            beside = " ".join(x.name for x in rows[max(0, i - 2):i])
            if "Playlist" in beside and (n == w or asked_list and _close(n, w)):
                return c
    return None


def spotify(want: str) -> tuple[bool, str]:
    """Play it, and say what is really playing."""
    t0 = time.perf_counter()
    here = reflex.window_of("spotify")
    link = lambda: os.startfile("spotify:search:" + quote(want.replace(" by ", " ")), show_cmd=4)
    was = stage.front()
    keep = stage.sharing() and not stage._direct.get() and was and not stage.is_jan(was) and was != here
    try:
        if not here:
            try:
                link()
            except OSError:
                return False, "Spotify is not installed on this PC."
            here = reflex.bring("spotify", 12)
            if not here:
                return False, "Spotify did not open."
        stage.work_on(here)
        with reflex.Eye(here) as eye:
            mine = None
            if re.search(r"(?i)\bplaylist\b|^my\b|\bliked\b", want):
                mine = eye.until(lambda rows: own(rows, want), 1.5)
            if mine is not None:
                target, name = mine, mine.name[5:]
            else:
                shown = stage.covered(here)
                if shown:                              # a covered window does not draw, so its page would never fill
                    stage.reveal(here)
                mark = time.perf_counter()
                link()
                words = _WORDS(want.replace(" by ", " "))
                page = lambda rows: any(c.role == "Group" and c.name.lower().startswith("search for ") and _WORDS(c.name.split("|")[0])[2:] == words for c in rows)
                # The page fills from top to bottom: not before its first result and a few more are there.
                sure = lambda rows: page(rows) and len(found := results(rows)) >= 4 and any(c.name == "Play" for _, _, c in found) and (b := best(rows, want)) and b[0] >= 0.72 and b
                hit = eye.until(sure, 3.0, mark)
                if hit is None:                         # nothing fits well: the best of what came, if it fits at all
                    hit = eye.until(lambda rows: page(rows) and best(rows, want), 2.5, mark)
                if hit is None:
                    if not eye.controls:                # an empty look is my own blindness, not an empty page
                        return False, f"Spotify is open with the search for {want!r}, but I could not read its window, so I did not press play."
                    return False, f"Spotify showed no results for {want!r}."
                if hit[0] < 0.4:
                    return False, f"I did not find {want!r} on Spotify. The closest was {hit[1]!r}, so I left it."
                target, name = hit[3], hit[1]
            old = next(iter(media.players("spotify")), None)
            before = old.title if old else ""
            told = set(_WORDS(name))
            since = 0.0                                 # how long the same song has been reported as playing

            def right():
                nonlocal since
                p = next(iter(media.players("spotify")), None)
                if not p or not p.playing or not p.title:
                    since = 0.0
                    return None
                since = since or time.perf_counter()
                # Spotify says "playing" a moment before it says what: the old title counts only when it stays.
                fresh = p.title != before and (mine is not None or bool(told & set(_WORDS(p.title))))
                return p if fresh or time.perf_counter() - since > 0.7 and (mine is not None or set(_WORDS(p.title)) == told) else None
            for attempt in range(3):
                mark = time.perf_counter()
                if attempt:                             # pressed while the page was still being drawn: look again, press again
                    target = eye.until(lambda rows: next((c for c in rows if (c.name, c.role) == (target.name, target.role) and (mine is not None or c.name != "Play" or (b := best(rows, want)) and b[3] is c)), None), 0.6, mark)
                    if target is None:
                        break                           # it is no "Play" button any more: it took the press
                t2.press_control(here, target.index, target.name, 1, target.el)
                eye.touch()
                end = mark + (0.9, 1.5, 2.5)[attempt]
                while time.perf_counter() < end:
                    if p := right():
                        return True, (f"Playing your playlist {name}, starting with {p.song()}." if mine is not None else f"Playing {p.song()} on Spotify.")
                    time.sleep(0.015)
            end = time.perf_counter() + 1.5
            while time.perf_counter() < end:
                if p := right():
                    return True, f"Playing {p.song()} on Spotify."
                time.sleep(0.03)
            p = next(iter(media.players("spotify")), None)
            if p and p.playing:
                return (mine is not None), f"Spotify is playing {p.song()}" + ("." if mine is not None else f", not {name!r}.")
            return False, f"I pressed play on {name!r}, but Spotify is not playing it."
    finally:
        if keep and stage.front() == here:
            stage._give_back(was)
        spotify.ms = int((time.perf_counter() - t0) * 1000)


# -- the front door -----------------------------------------------------
_last = {"what": "", "at": 0.0}


def recent() -> bool:
    """Music was the last thing Jan was asked about, a moment ago."""
    return time.time() - _last["at"] < 600


def wants(text: str) -> tuple[str, str] | None:
    """asked(), and only when it makes sense right now: "stop it" or "next" may be about something else entirely."""
    heard = asked(text)
    if heard is None or heard[0] in ("play", "video", "what"):
        return heard
    have = media.players(titles=False)
    on = any(p.playing for p in have)
    if heard[0] in ("it", "still"):
        return heard if on or recent() and _last["what"] in (("stop",) if heard[0] == "still" else ("play", "stop", "go", "next", "back")) else None
    if heard[0] in ("next", "back", "go"):
        plain = len(text.split()) == 1
        return heard if on or have and (recent() or not plain) else None
    return heard


def untrue(answer: str, asked_for: str) -> str:
    """The reply says the music stopped. Did it? What is really playing, or '' when the reply is right."""
    if re.search(r"(?i)\b(?:play|chala\w*|baja\w*|laga\w*)\b", asked_for) and re.search(r"(?i)\b(?:song|video|music|youtube|spotify|gaan\w|by)\b", asked_for + " " + (answer or "")) \
            and re.search(r"(?i)\b(?:is|now|already|started|it'?s)?\s*playing\b", answer or "") and not re.search(r"(?i)\b(?:not|n't|isn'?t|nothing)\b[^.]{0,30}\bplaying\b|\?\s*$", answer or ""):
        return "" if any(p.playing for p in media.players(titles=False)) else "nothing is playing"
    if not re.search(r"(?i)^\W*(?:done|ok(?:ay)?|stopped|paused|it'?s (?:stopped|paused|off|quiet)|(?:the )?(?:music|song|spotify|playback) (?:is|has) (?:been )?(?:now )?(?:stopped|paused|off))\b", answer or "") \
            or not (re.search(r"(?i)\b(?:stop\w*|paus\w*|band|bandh|rok\w*|quiet|silence|chup)\b", asked_for) and (recent() or re.search(r"(?i)\b(?:music|song|spotify|gaan\w|gan[ae]|play\w*)\b", asked_for))):
        return ""
    on = [p for p in media.players() if p.playing]
    return f"{on[0].app} is still playing {on[0].song()}" if on else ""


def act(what: str, detail: str = "") -> tuple[bool, str] | None:
    if what in ("it", "still"):
        # "Stop it" is about the music only when there is music, or when music was the last thing.
        on = [p for p in media.players(titles=False) if p.playing]
        if not on and not (recent() and _last["what"]):
            return None
        what = "stop"
    if what == "play":
        out = spotify(detail)
        if not out[0] and re.search(r"not installed|no results|did not find|did not open", out[1]):
            from . import tube                         # asked to play, so it plays: from YouTube then
            again = tube.play(detail + " song")
            out = (True, again[1]) if again[0] else (False, f"{out[1]} {again[1]}")
    elif what == "video":
        from . import tube
        out = tube.play(detail)
    elif what == "stop":
        out = media.pause(detail)
    elif what == "go":
        out = media.resume(detail)
        if not out[0] and "nothing loaded" in out[1]:
            return None
    elif what in ("next", "back"):
        if not media.players(titles=False):
            return None
        out = media.skip(what == "back", detail)
    else:
        out = True, media.now_playing()
    if what != "what":
        _last.update(what=what, at=time.time())
    return out
