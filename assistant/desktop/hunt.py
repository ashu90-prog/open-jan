"""Find a button for certain: search until it is there, or until every place it could be in was looked at.

From quick to thorough, and only as far as needed: the window in use, the other windows on every screen, the part of a page
that is scrolled away, closed menus, the text on the screens, and last a look at the pictures for buttons without a name.
What was looked at is written down on the way, so "there is none" says where it was looked for, and what could not be checked.
"""
from __future__ import annotations

import asyncio
import ctypes
import re
import threading
import time
from dataclasses import dataclass, field

from . import reflex, stage
from . import tier2_uia as t2

PRESSABLE = {"Button", "SplitButton", "MenuItem", "Hyperlink", "TabItem", "ListItem", "TreeItem", "CheckBox", "RadioButton", "ComboBox", "Edit", "DataItem", "HeaderItem"}
ALIKE = [("settings", "preferences", "options"), ("sign in", "log in", "login"), ("sign out", "log out", "logout"), ("delete", "remove", "trash", "bin"), ("cart", "basket", "bag"), ("account", "profile"),
         ("search", "find"), ("send", "submit"), ("close", "dismiss"), ("sign up", "register", "create account"), ("full screen", "fullscreen", "maximise", "maximize"), ("next", "forward"), ("previous", "back"), ("new", "create", "compose")]
MENUS = re.compile(r"(?i)^(?:(?:open|show|see|view|site|main|app|application|navigation|brave|google chrome|settings and)?\s*(?:menu|more)(?: (?:options|actions|tools|items))?|settings and more.*|customi[sz]e and control.*|more.{0,24}|options|overflow.*|file|edit|view|tools|window|help|insert|format|see more|chevron.*|show hidden.*)$")
_LEAD = r"(?:(?:hey|ok(?:ay)?|jan|please|pls|bro|bhai|now|can you|could you|just)[\s,]+)*"
_KIND = r"(?:button|btn|icon|link|tab|option|menu|switch|toggle|checkbox)"
_PLACE = r"(?:\s+(?:on|in|at|from|inside|of)\s+(?:my\s+|the\s+|this\s+|all\s+)*(?:(?P<app>(?!(?:and|then|please|now)\b)[\w .+-]{2,30}?)(?:\s+(?:app|window|page|tab))?|screens?))?"
ASKS = [re.compile(rf"(?i)^{_LEAD}(?:find|search(?: for)?|look for|locate|spot|show me|where(?:'?s| is)|dhundh?o?|click|press|tap|hit)\s+(?:me\s+)?(?:for\s+)?(?:the\s+|this\s+|that\s+|a\s+|an\s+|my\s+)*[\"'“]?(?P<q>[^\"'“”]{{1,40}}?)[\"'”]?\s+{_KIND}s?{_PLACE}(?P<do>\s*(?:,|and|then|aur)+\s*(?:then\s+)?(?:click|press|tap|open|hit|dabao)(?: (?:it|on it|that))?)?(?:\s+(?:for me|please|now|here))*[\s.!?]*$"),
        re.compile(rf"(?i)^{_LEAD}(?:is|are) there (?:a|an|any)\s+[\"'“]?(?P<q>[^\"'“”]{{1,40}}?)[\"'”]?\s+{_KIND}s?(?:\s+here)?{_PLACE}(?P<do>$^)?[\s.!?]*$"),
        re.compile(rf"(?i)^{_LEAD}(?P<q>[^\"'“”]{{1,40}}?)\s+(?:wala\s+)?{_KIND}\s+(?:kaha+n?|kidhar|dhundh?o?|dikhao)(?:\s+(?:hai|he))?(?P<app>$^)?(?P<do>$^)?[\s.!?]*$")]
ASKS.insert(0, re.compile(rf"(?i)^{_LEAD}(?:find|search(?: for)?|look for|locate|click|press)\s+(?:me\s+)?(?:the|this|that|a)\s+{_KIND}[\s,:(]+(?:called|named|for example|like|e\.?g\.?|saying|that says|with the name)?[\s,:]*[\"'\u201c]?(?!to\b|for\b|on\b|in\b|and\b|here\b|which\b|that\b|where\b)(?P<q>[^\"'\u201c\u201d()]{{1,40}}?)[\"'\u201d)]*{_PLACE}(?P<do>\s*(?:,|and|then)+\s*(?:click|press|tap|open|hit)(?: (?:it|on it|that))?)?[\s.!?)]*$"))
AGAIN = re.compile(rf"(?i)^{_LEAD}(?:click|press|tap|hit|open|dabao)(?: on)? (?:it|that|that button|the button)(?: now| please)*[\s.!]*$")


@dataclass
class Hit:
    name: str
    where: str                      # the window, in words
    rect: tuple[int, int, int, int]
    how: str = "name"               # name | text | picture
    ctrl: object = None
    hwnd: int = 0
    note: str = ""
    at: float = field(default_factory=time.time)

    @property
    def center(self) -> tuple[int, int]:
        a, b, c, d = self.rect
        return (a + c) // 2, (b + d) // 2


@dataclass
class Result:
    want: str
    hit: Hit | None = None
    looked: list[str] = field(default_factory=list)
    unsure: list[str] = field(default_factory=list)      # what could not be looked at: then it is no proof
    near: list[str] = field(default_factory=list)
    others: int = 0

    def says(self) -> str:
        if self.hit:
            h = self.hit
            s = f"Found \"{h.name}\"" + (" (it looks like that, it has no name)" if h.how == "picture" else "") + f" in {h.where}, {spot(h.center)}." + (f" {h.note}" if h.note else "")
            return s + (f" There {'are' if self.others > 1 else 'is'} {self.others} more like it." if self.others else "")
        s = (f"There is no {self.want} button here. " if not self.unsure else f"I did not find a {self.want} button. ") + "I looked at: " + "; ".join(self.looked) + "."
        if self.unsure:
            s += " Not certain, because " + "; ".join(self.unsure) + "."
        if self.near:
            s += " The closest: " + ", ".join(f"\"{n}\"" for n in list(dict.fromkeys(self.near))[:3]) + "."
        return s


last: Hit | None = None


def asked(text: str) -> tuple[str, str, bool] | None:
    """(button, app, press it?) when the whole request is about finding one button."""
    s = " ".join((text or "").replace("’", "'").split())
    if len(s) > 140:
        return None
    for rx in ASKS:
        if m := rx.match(s):
            q = re.sub(r"(?i)^(?:the|a|an|my)\s+", "", m["q"].strip())
            app = re.sub(r"(?i)^(?:my|the|this)\s+", "", (m["app"] or "").strip())
            if not q or re.search(r"(?i)\b(?:and|then|every|all|how|why|file|folder)\b", q):
                return None
            return q, "" if re.fullmatch(r"(?i)(?:my |the |this )?(?:laptop'?s? |pc )?(?:screens?|page|window|here|laptop|pc|computer|monitor)", app) else app, bool(m["do"]) or bool(re.match(rf"(?i)^{_LEAD}(?:click|press|tap|hit)\b", s))
    return None


# -- does a name answer it ----------------------------------------------------------
def _stems(s: str) -> list[str]:
    s = re.sub(r"(?<=[a-z])(?=[A-Z])", " ", s)
    return [w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w for w in re.findall(r"[^\W_]+", re.sub(r"['’]", "", s.lower()))]


def fits(name: str, want: str) -> float:
    """1 = that very name; above .6 it counts as the button."""
    from .play import _close
    n = _stems(re.sub(r"\((?:ctrl|alt|shift|⌘|f\d)[^)]*\)", "", name, flags=re.I))
    best = 0.0
    low = " ".join(_stems(want))
    asks = [(low, 1.0)] + [(" ".join(_stems(b)), .82) for g in ALIKE if low in (" ".join(_stems(x)) for x in g) for b in g if " ".join(_stems(b)) != low]
    for q, most in asks:
        q = q.split()
        if not q or not n:
            continue
        there = [any(w == x or len(w) > 4 and len(x) > 4 and _close(w, x) and w[:2] == x[:2] for x in n) for w in q]
        if all(there):
            best = max(best, most - .055 * max(0, len(n) - len(q)))
        elif any(there):
            best = max(best, .5 * sum(there) / len(q))
    return max(0.0, best)


def choose(rows: list, want: str) -> tuple[object, float, int, list[str]]:
    """(best control, its score, how many others fit as well, near misses)."""
    good, near = [], []
    for c in rows:
        p = fits(c.name, want)
        if c.role not in PRESSABLE:
            p -= .12 if len(c.name) <= 40 else 1          # a label can be a button; a sentence that mentions it cannot
        if p >= .6:
            good.append((round(p, 3), c.role in PRESSABLE, c.enabled, c))
        elif p > .3 and len(c.name) <= 40:
            near.append(c.name)
    if not good:
        return None, 0.0, 0, near
    good.sort(key=lambda t: t[:3], reverse=True)
    top = good[0]
    return top[3], top[0], sum(1 for g in good[1:] if g[1] and g[0] >= top[0] - .06 and g[3].rect != top[3].rect), near


# -- places --------------------------------------------------------------------------
def spot(p: tuple[int, int]) -> str:
    from .monitors import monitors
    ms = monitors()
    m = next((m for m in ms if m.contains(*p)), None)
    if m is None:
        return f"at {p[0]}, {p[1]}"
    x, y = (p[0] - m.left) / max(1, m.width), (p[1] - m.top) / max(1, m.height)
    v, h = "top" if y < .3 else "bottom" if y > .7 else "", "left" if x < .33 else "right" if x > .67 else ""
    return (" ".join(w for w in (v, h) if w) or "middle") + (f" of screen {m.index + 1}" if len(ms) > 1 else " of the screen")


@t2.on_uia(default=list, timeout=12.0)
def hidden(hwnd: int) -> list:
    """Named controls of a window that are scrolled out of sight."""
    u, cr, _ = t2._client()
    out = []
    away = u.CreateAndCondition(u.CreatePropertyCondition(30022, True), u.CreatePropertyCondition(30016, True))
    found = u.ElementFromHandle(hwnd).FindAllBuildCache(4, away, cr)
    for i in range(min(found.Length, 6000)):
        e = found.GetElement(i)
        role, name = t2.ROLES.get(e.CachedControlType), (e.CachedName or "").strip()
        if role in PRESSABLE and name and not e.CachedIsPassword:
            r = e.CachedBoundingRectangle
            out.append(t2.Control(0, name, role, (r.left, r.top, r.right, r.bottom), bool(e.CachedIsEnabled), el=e))
    return out


@t2.on_uia(default=lambda: None, timeout=5.0)
def into_view(ctrl) -> tuple | None:
    """Scroll to it. Its place on the screen, or None when it does not come into sight."""
    node = t2._uia().Control.CreateControlFromElement(ctrl.el)
    p = node.GetPattern(10017)
    if p is None:
        return None
    p.ScrollIntoView(0)
    time.sleep(.25)
    r = node.BoundingRectangle
    return None if node.IsOffscreen or r.right - r.left < 3 else (r.left, r.top, r.right, r.bottom)


@t2.on_uia(default=lambda: False, timeout=5.0)
def fold(ctrl, open_: bool) -> bool | None:
    """Open or shut a menu through its own pattern. Nothing else is ever pressed while searching."""
    p = t2._uia().Control.CreateControlFromElement(ctrl.el).GetPattern(t2.EXPAND)
    if p is None or p.ExpandCollapseState == 3:
        return None
    if p.ExpandCollapseState not in ((0,) if open_ else (1, 2)):
        return False
    p.Expand(0) if open_ else p.Collapse(0)
    return True


@t2.on_uia(default=lambda: None, timeout=5.0)
def scroller(hwnd: int):
    """The biggest part of the window that scrolls: (its pattern, where it stands, one page), in percent."""
    u, _cr, shown = t2._client()
    can = u.CreateAndCondition(shown, u.CreatePropertyCondition(30034, True))      # is there a scroll pattern
    found, best = u.ElementFromHandle(hwnd).FindAll(4, can), None
    for i in range(min(found.Length, 60)):
        node = t2._uia().Control.CreateControlFromElement(found.GetElement(i))
        p = node.GetPattern(10004)
        if p is None or not p.VerticallyScrollable:
            continue
        r = node.BoundingRectangle
        size = (r.right - r.left) * (r.bottom - r.top)
        if best is None or size > best[0]:
            best = (size, p, p.VerticalScrollPercent, p.VerticalViewSize)
    return best[1:] if best else None


@t2.on_uia(default=lambda: False, timeout=4.0)
def to(pattern, percent: float) -> bool:
    pattern.SetScrollPercent(-1, max(0.0, min(100.0, percent)), 0)
    return True


def windows(app: str) -> list[tuple[int, str]]:
    """Where to look, the window in use first. Jan's own windows and minimised ones are not the owner's screen."""
    if app:
        h = reflex.window_of(app)
        if not h:
            from .monitors import find_window
            w = find_window(app)
            h = w.hwnd if w else 0
        return [(h, app)] if h else []
    rows = [(h, exe, title) for h, exe, title, size in sorted(reflex._open_windows(), key=lambda r: -r[3]) if not stage.is_jan(h) and exe.lower() != "assistant" and title != "Program Manager" and not stage.user32.IsIconic(h)]
    first = stage.front() if not stage.is_jan(stage.front()) else stage.target_window()
    rows.sort(key=lambda r: r[0] != first)
    known = {"code": "VS Code", "msedge": "Edge", "explorer": "File Explorer", "winword": "Word", "powerpnt": "PowerPoint", "applicationframehost": ""}
    return [(h, known.get(exe.lower(), exe[:1].upper() + exe[1:]) or title[:40]) for h, exe, title in rows][:8]


def frame(rect: tuple[int, int, int, int], long: float = 2.6) -> None:
    """A bright frame around it for a moment. Drawn on the screen, no window, nothing to click away."""
    def draw():
        u, g = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
        u.GetDC.restype = g.CreatePen.restype = g.SelectObject.restype = g.GetStockObject.restype = ctypes.c_void_p
        g.SelectObject.argtypes, g.DeleteObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p], [ctypes.c_void_p]
        g.Rectangle.argtypes, u.ReleaseDC.argtypes = [ctypes.c_void_p] + [ctypes.c_int] * 4, [ctypes.c_void_p, ctypes.c_void_p]
        dc, pen = u.GetDC(None), g.CreatePen(0, 5, 0x00A5FF)
        old, brush = g.SelectObject(dc, pen), g.SelectObject(dc, g.GetStockObject(5))
        end = time.time() + long
        while time.time() < end:
            g.Rectangle(dc, rect[0] - 7, rect[1] - 7, rect[2] + 7, rect[3] + 7)
            time.sleep(.03)
        g.SelectObject(dc, old), g.SelectObject(dc, brush), g.DeleteObject(pen), u.ReleaseDC(None, dc)
        u.RedrawWindow(None, None, None, 0x0001 | 0x0004 | 0x0080 | 0x0400)      # wipe it off everywhere
    threading.Thread(target=draw, daemon=True, name="frame").start()


# -- the search ----------------------------------------------------------------------
def by_name(want: str, app: str, r: Result, tick=lambda _s: None, most: float = 45.0) -> list[tuple[int, str]]:
    """Every stage that needs no model. r.hit is set as soon as it is found."""
    end = time.time() + most
    spots = windows(app)
    if not spots:
        r.unsure.append(f"no window called {app} is open" if app else "no window is open")
        return spots
    seen = 0

    def take(rows, h, name, note=""):
        c, _score, more, near = choose(rows, want)
        r.near += near
        if c is None:
            return False
        r.hit, r.others = Hit(c.name[:80], name, c.rect, "name", c, h, note or ("" if c.enabled else "It is greyed out just now.")), more
        return True
    for h, name in spots:                                  # 1. what every window shows
        rows = t2.enumerate_controls(hwnd=h, max_items=1500, use_cache=False)
        seen += len(rows)
        if take(rows, h, name):
            if stage.covered(h):
                r.hit.note = (r.hit.note + " Another window is over it.").strip()
            return spots
    r.looked.append(f"{seen} buttons and labels in {len(spots)} window{'s' * (len(spots) > 1)} ({', '.join(dict.fromkeys(n for _, n in spots))})")
    main = spots[:2] if not app else spots
    tick("scrolling through the page")
    away = 0
    for h, name in main:                                   # 2. what is scrolled away
        rows = hidden(h)
        away += len(rows)
        c, *_ = choose(rows, want)
        if c is not None and (rect := into_view(c)):
            c.rect = rect
            r.hit = Hit(c.name[:80], name, rect, "name", c, h, "It was further down the page; I scrolled to it.")
            return spots
        if (s := scroller(h)) is None:
            continue
        p, stood, page = s
        at, pages = 0.0, 0
        step = max(4.0, page / max(1.0, 100 - page) * 85) if page < 100 else 100
        while at <= 100 and pages < 25 and time.time() < end:      # lists that only exist while they are seen
            if not to(p, at):
                break
            time.sleep(.12)
            if take(t2.enumerate_controls(hwnd=h, max_items=1500, use_cache=False), h, name, "It was further down; I scrolled to it."):
                return spots
            pages += 1
            if at >= 100:
                break
            at = min(100.0, at + step)
        to(p, stood)                                       # as it was
        if at < 100:
            r.unsure.append(f"{name} has more than I could scroll through")
        r.looked.append(f"{name} from top to bottom")
    if away:
        r.looked.append(f"{away} more that were out of sight")
    tick("looking into the menus")
    opened, shut = [], []
    for h, name in main:                                   # 3. closed menus, opened and shut again
        menus = [c for c in [*t2.enumerate_controls(hwnd=h, max_items=1500, use_cache=False), *hidden(h)] if c.role in ("Button", "MenuItem", "SplitButton", "ComboBox") and MENUS.match(c.name.strip())][:8]
        for m in menus:
            if time.time() > end:
                r.unsure.append("time ran out before all menus were open")
                break
            how = fold(m, True)
            if how is None:                                # it says "menu" but gives me no safe way to open it
                shut.append(m.name.strip()[:24])
            if not how:
                continue
            time.sleep(.3)
            opened.append(m.name.strip()[:24])
            inside = f"It is inside the menu \"{m.name.strip()[:30]}\", which I opened."
            if take(t2.enumerate_controls(hwnd=h, max_items=1500, use_cache=False), h, name, inside):
                return spots
            c, *_ = choose(hidden(h), want)                # opened, but out of sight
            if c is not None and (rect := into_view(c)):
                c.rect = rect
                r.hit = Hit(c.name[:80], name, rect, "name", c, h, inside)
                return spots
            if not fold(m, False) and t2._popups(h):
                reflex.press("escape", h)
            time.sleep(.1)
    if opened:
        r.looked.append("the menus " + ", ".join(dict.fromkeys(opened)))
    if shut:
        r.unsure.append("I could not open the menu " + ", ".join(dict.fromkeys(shut)) + " without clicking around")
    return spots


def places(spots: list[tuple[int, str]], app: str) -> list[tuple[str, tuple[int, int, int, int]]]:
    """The pieces of screen to read: one window, or every screen."""
    if app and spots:
        l, t, rr, b = stage._rect(spots[0][0])
        stage.reveal(spots[0][0])
        l, t, rr, b = stage._rect(spots[0][0])
        return [(spots[0][1], (l, t, max(1, rr - l), max(1, b - t)))]
    from .monitors import monitors
    ms = monitors()
    return [(f"screen {m.index + 1}" if len(ms) > 1 else "the screen", m.region) for m in ms]


def _mine(p: tuple[int, int]) -> bool:
    """Is that Jan's own window? The question itself stands there."""
    h = stage.root(stage.user32.WindowFromPoint(stage.wintypes.POINT(int(p[0]), int(p[1]))))
    return bool(h) and stage.is_jan(h)


async def by_eye(assistant, want: str, app: str, spots, r: Result, tick=lambda _s: None) -> None:
    """Text on the screens, then the pictures themselves, all screens side by side."""
    from . import ocr
    if await asyncio.to_thread(t2.has_password_field):
        r.unsure.append("a password field is open, so I take no pictures now")
        return
    where = await asyncio.to_thread(places, spots, app)
    tick("reading the text on the screens")
    if ocr.available():
        got = await asyncio.gather(*(asyncio.to_thread(ocr.read, reg) for _, reg in where))
        lines = 0
        for (name, _), (rows, bad) in zip(where, got, strict=True):
            if bad:
                r.unsure.append(f"the text of {name} could not be read")
                continue
            lines += len(rows)
            for ln in rows:
                words = len(ln.text.split())
                if words <= 5 and fits(ln.text, want) >= .7 and not _mine(ln.center):
                    r.hit = Hit(ln.text.strip()[:60], name, (ln.x, ln.y, ln.x + ln.w, ln.y + ln.h), "text")
                    return
        r.looked.append(f"{lines} lines of text on {', '.join(n for n, _ in where)}")
    else:
        r.unsure.append("I have no text reader here")
    from .screen import capture
    from .tier3_vision import FIND_PROMPT, VisionTier, _json_object, point_from
    eye = VisionTier(assistant)
    if not eye.available:
        r.unsure.append("no model that can see is connected, so an icon without a name could be missed")
        return
    tick("looking for an icon without a name")

    async def look(name, reg):
        shot = await asyncio.to_thread(capture, region=reg, max_edge=1600)
        for turn in range(2):                              # a sighting must be confirmed close up
            obj = _json_object(await asyncio.wait_for(eye._ask(FIND_PROMPT.format(target=f"the \"{want}\" button or icon (a real, clickable one, not a text that mentions it)", w=shot.width, h=shot.height), shot), 40))
            if obj is None:
                raise ValueError("no clear answer")
            p = point_from(obj, shot) if obj.get("found") else None
            if p is None:
                return None
            x, y = map(int, shot.to_screen(*p))
            if turn:
                return Hit(str(obj.get("what") or want)[:60], name, (x - 18, y - 18, x + 18, y + 18), "picture")
            if _mine((x, y)):
                return None
            box = (max(reg[0], x - 220), max(reg[1], y - 140))
            shot = await asyncio.to_thread(capture, region=(*box, min(440, reg[0] + reg[2] - box[0]), min(280, reg[1] + reg[3] - box[1])), max_edge=1200)
    seen = await asyncio.gather(*(look(n, g) for n, g in where), return_exceptions=True)
    for (name, _), s in zip(where, seen, strict=True):
        if isinstance(s, Hit):
            r.hit = s
            return
        if isinstance(s, BaseException):
            r.unsure.append(f"the look at the picture of {name} did not work ({type(s).__name__})")
    if not all(isinstance(s, BaseException) for s in seen):
        r.looked.append("the pictures themselves, for icons without a name")


async def search(assistant, want: str, app: str = "", press: bool = False, show: bool = True, tick=lambda _s: None) -> tuple[bool, str]:
    global last
    r = Result(want)
    spots = await asyncio.to_thread(by_name, want, app, r, tick)
    if r.hit is None and spots:
        await by_eye(assistant, want, app, spots, r, tick)
    if r.hit is None:
        last = None
        return False, r.says()
    last = r.hit
    if press:
        return True, r.says() + " " + await asyncio.to_thread(push, r.hit)
    if r.hit.hwnd:
        stage.work_on(r.hit.hwnd)
    if show:
        frame(r.hit.rect)
    return True, r.says()


def push(h: Hit) -> str:
    """Press what was found."""
    if h.ctrl is not None:
        if not h.ctrl.enabled:
            return "It is greyed out, so it cannot be pressed now."
        return "I pressed it." if t2.use(h.ctrl, h.hwnd) else "It did not take the press."
    t2.tap(*h.center)
    return "I clicked it."
