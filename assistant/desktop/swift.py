"""Plain orders, done at once.

"Open WhatsApp", "volume 30", "close Brave and open Spotify", "naya tab kholo aur github.com
kholo": a grammar reads the WHOLE sentence, splits it into orders and carries them out one
after another, each checked with Windows. No model, so it takes as long as the program
itself takes. A sentence with even one part it does not know is left alone, for the model.

`plan` only reads. `Swift.run` acts, and is reached through the tool `act_now`, so approvals
apply to it like to everything else.
"""
from __future__ import annotations

import os
import re
import time
from dataclasses import dataclass

from . import media, play, reflex, stage
from . import tier1_commands as t1
from . import tier2_uia as t2

BROWSERS = ("brave", "chrome", "msedge", "firefox", "vivaldi", "opera")
_FILL = re.compile(r"(?i)^(?:(?:hey|ok(?:ay)?|jan|jaan|please|pls|plz|bro|bhai|yaar|now|just|also|then|quickly|fast|can you|could you|will you|would you|i want you to|you|zara|jaldi se|abhi)[\s,!.]+)+"
                   r"|(?:[\s,!.]+(?:please|pls|plz|bro|bhai|yaar|jan|man|for me|right now|now|quickly|fast|immediately|na|jaldi|too|also|once))+[\s!.?]*$|[\s!.?]+$")
_NUM = {"zero": 0, "ten": 10, "twenty": 20, "thirty": 30, "forty": 40, "fifty": 50, "half": 50, "sixty": 60, "seventy": 70, "eighty": 80, "ninety": 90, "full": 100, "max": 100, "maximum": 100, "hundred": 100, "minimum": 5, "min": 5}
_N = r"(?P<n>\d{1,3}|" + "|".join(_NUM) + r")\s*(?:%|percent)?"
_KAR = r"(?:\s*(?:kar\s?(?:o|do|de|dena|na)|karo|kardo|do|de))?"
_THE = r"(?:the |my |this |that |current |is )?"
_num = lambda s: _NUM.get(s.lower(), None) if not s.isdigit() else min(100, int(s))


@dataclass
class Act:
    do: str
    x: str = ""
    n: int | None = None

    def line(self) -> str:
        return " ".join(str(v) for v in (self.do, self.x, self.n) if v not in ("", None))


def _k(do, x="", n=None):
    return lambda m: Act(do, x, n)


_G = [(re.compile(f"(?i)^(?:{rx})$"), make) for rx, make in [
    # sound and light
    (rf"(?:set |turn |put |make |change )?{_THE}(?:volume|sound|awaaz|awaz|aawaz)(?: level)?(?: up| down)?(?: to| at| ko)?\s+{_N}{_KAR}", lambda m: Act("volume", n=_num(m["n"]))),
    (rf"(?:(?:turn|put) {_THE}(?:volume|sound|it) up|(?:turn|put) up {_THE}(?:volume|sound)|(?:increase|raise) {_THE}(?:volume|sound)|{_THE}volume (?:up|increase|badha\w*)|louder|make it louder|(?:awaaz|awaz|aawaz|volume) (?:badha\w*|tez|zyada){_KAR})(?: a (?:bit|little)| thoda)?", _k("louder")),
    (rf"(?:(?:turn|put) {_THE}(?:volume|sound|it) down|(?:turn|put) down {_THE}(?:volume|sound)|(?:decrease|lower|reduce) {_THE}(?:volume|sound)|{_THE}volume (?:down|decrease|kam)|quieter|softer|make it (?:quieter|softer)|(?:awaaz|awaz|aawaz|volume) (?:kam|dheere|dheemi|ghata\w*){_KAR})(?: a (?:bit|little)| thoda)?", _k("quieter")),
    (rf"mute(?: {_THE}(?:pc|sound|volume|laptop|computer|it|everything))?|(?:awaaz|awaz|aawaz|sound) (?:band|off){_KAR}|turn off {_THE}(?:sound|volume)|turn {_THE}(?:sound|volume) off", _k("mute")),
    (rf"unmute(?: {_THE}(?:pc|sound|volume|laptop|computer|it))?|turn on {_THE}(?:sound|volume)|turn {_THE}(?:sound|volume) on|(?:awaaz|awaz|aawaz|sound) (?:chalu|on){_KAR}", _k("unmute")),
    (rf"(?:set |turn |put |make |change )?{_THE}(?:screen )?brightness(?: up| down)?(?: to| at| ko)?\s+{_N}{_KAR}", lambda m: Act("brightness", n=_num(m["n"]))),
    (rf"(?:increase|raise|turn up) {_THE}(?:screen )?brightness|(?:screen )?brightness (?:up|badha\w*){_KAR}|(?:make {_THE}screen )?brighter", _k("brighter")),
    (rf"(?:decrease|lower|reduce|turn down|dim) {_THE}(?:screen )?(?:brightness|screen)|(?:screen )?brightness (?:down|kam){_KAR}|(?:make {_THE}screen )?dimmer", _k("dimmer")),
    # tabs and pages
    (rf"(?:open )?(?:a )?new tab(?: (?:khol\w*|open){_KAR})?|naya tab(?: khol\w*{_KAR})?", _k("keys", "ctrl+t")),
    (rf"close {_THE}tab|(?:ye |is )?tab (?:band|close){_KAR}", _k("keys", "ctrl+w")),
    (r"(?:re-?open|restore|bring back) (?:the )?(?:last |closed |last closed )?tab", _k("keys", "ctrl+shift+t")),
    (r"(?:go to |switch to )?(?:the )?next tab|switch tabs?|agl[ai] tab", _k("keys", "ctrl+tab")),
    (r"(?:go to |switch to )?(?:the )?(?:previous|prev|last) tab|pichl[ai] tab", _k("keys", "ctrl+shift+tab")),
    (r"(?:go to |switch to |open )?tab (?P<n>[1-8])", lambda m: Act("keys", f"ctrl+{m['n']}")),
    (rf"(?:refresh|reload)(?: {_THE}(?:page|tab|site|website|it))?|page refresh{_KAR}", _k("keys", "f5")),
    (r"go back(?: a page| one page)?|back|peeche (?:jao|chalo)|wapas jao", _k("keys", "alt+left")),
    (r"go forward(?: a page)?|forward", _k("keys", "alt+right")),
    (r"zoom in", _k("keys", "ctrl+=")), (r"zoom out", _k("keys", "ctrl+-")), (r"(?:reset|normal) zoom|zoom reset", _k("keys", "ctrl+0")),
    (rf"(?:make {_THE}?(?:it )?|go |enter |exit |toggle )?full ?screen(?: mode)?", _k("keys", "f11")),
    # moving about
    (r"scroll (?:down|neeche)(?: (?:a (?:bit|little)|more|thoda))?(?: (?P<n>\d{1,2})(?: times)?)?|neeche (?:scroll )?(?:karo|jao)", lambda m: Act("scroll", "down", int(m["n"] or 5))),
    (r"scroll (?:up|upar)(?: (?:a (?:bit|little)|more|thoda))?(?: (?P<n>\d{1,2})(?: times)?)?|upar (?:scroll )?(?:karo|jao)", lambda m: Act("scroll", "up", int(m["n"] or 5))),
    (r"(?:scroll |go )(?:to )?(?:the )?(?:very )?top(?: of (?:the )?page)?", _k("keys", "ctrl+home")), (r"(?:scroll |go )(?:to )?(?:the )?(?:very )?(?:bottom|end)(?: of (?:the )?page)?", _k("keys", "ctrl+end")),
    # windows
    (r"(?:minimi[sz]e|hide) (?:all|everything|all (?:the )?windows)|(?:show|go to) (?:me )?(?:the |my )?desktop|sab (?:minimi[sz]e|chhota)" + _KAR, _k("desktop")),
    (rf"(?:minimi[sz]e|hide) (?!all|every){_THE}(?P<x>.{{2,30}}?)(?: window| app)?|(?P<y>.{{2,30}}?) (?:ko )?minimi[sz]e{_KAR}", lambda m: Act("minimise", m["x"] or m["y"])),
    (rf"maximi[sz]e(?: {_THE}(?P<x>.{{2,30}}?))?(?: window| app)?", lambda m: Act("maximise", m["x"] or "window")),
    (rf"(?:snap|move|put) {_THE}(?P<x>.{{2,30}}?)(?: window)? (?:to |on )?(?:the )?(?P<s>left|right)(?: (?:side|half))?", lambda m: Act("snap", f"{m['s'].lower()} {m['x']}")),
    (rf"(?:switch|go|jump|change|move)(?: back)? to {_THE}(?P<x>.{{2,30}}?)(?: window| app)?|(?:focus|show me|bring up|bring)(?: on)? {_THE}(?P<y>.{{2,30}}?)(?: window| app| to (?:the )?front)?|(?P<z>.{{2,30}}?) (?:pe|par) (?:jao|chalo)", lambda m: Act("show", m["x"] or m["y"] or m["z"])),
    (r"lock(?: (?:the |my )?(?:pc|laptop|computer|screen))?|(?:pc|laptop|screen) lock" + _KAR, _k("lock")),
    # typing
    (r"type\s+(?P<x>.+)", lambda m: Act("type", m["x"])), (r"(?:press|hit)\s+(?:the )?(?P<x>[\w+ =-]{1,24}?)(?: key| button)?", lambda m: Act("press", m["x"])),
    (r"(?:click|tap)(?: on)? (?:the )?(?P<x>.{2,50}?)(?: button| link| tab| icon)?", lambda m: Act("click", m["x"])),
    (r"copy(?: (?:it|that|this))?", _k("keys-here", "ctrl+c")), (r"paste(?: (?:it|that|here))?", _k("keys-here", "ctrl+v")), (r"undo(?: (?:it|that))?", _k("keys-here", "ctrl+z")), (r"select (?:all|everything)", _k("keys-here", "ctrl+a")),
    (r"save (?:it|the file|this|this file)", _k("keys-here", "ctrl+s")),
    # opening and closing, last: they take nearly any word, so what they name must exist
    (r"(?:close|quit|exit|kill)\s+(?:the |my )?(?P<x>[\w .+-]{2,30}?)(?: app| window)?|(?P<y>[\w.+-]+(?: [\w.+-]+)?) (?:ko )?(?:band|close)" + _KAR, lambda m: Act("close", m["x"] or m["y"])),
    (r"(?:open|launch|start)(?: up)?\s+(?:the |my |a )?(?P<x>.{2,80}?)(?: app| application| website| site| folder| window)?|(?P<y>[\w.+-]+(?: [\w.+-]+)?) (?:ko )?(?:khol\w*|chalu|open|start)" + _KAR, lambda m: Act("open", m["x"] or m["y"])),
    (r"(?:go to|visit|browse to) (?P<x>\S+\.\S+)", lambda m: Act("open", m["x"])),
    (r"(?:google|search(?: google| the web| online)?(?: for)?|look up) (?P<x>(?!.*\b(?:my|mine|vault|notes?|files?|folder|email|mail|pc|laptop|computer)\b).{2,90}?)(?: on google| online| on the web)?", lambda m: Act("search", m["x"])),
]]
_CUT = re.compile(r"(?i)\s*(?:,\s*(?:and\s+then|and|then|aur|phir)?|;|&|\band\s+then\b|\band\b|\bthen\b|\bafter that\b|\baur\s+phir\b|\baur\b|\bphir\b)\s+")
# These need judgement, or change more than a window.
_NOT = re.compile(r"(?i)\?|\b(?:send|bhej\w*|delete|remove|uninstall|install|download|upload|pay|buy|order|shut ?down|restart|reboot|sign out|log ?out|format|every|tomorrow|remind|schedule|when|if|after \d|in \d+ (?:min|sec|hour)\w*|at \d|"
                  r"which|what|why|how|who|best|cheapest|first|second|unnecessary|useless|latest|same|again|other|rest|video of|file (?:called|named))\b")
_VAGUE = re.compile(r"(?i)^(?:it|that|this|these|those|them|one|all|everything|something|anything|there|here|chat|file|folder|document|page|site|website|link|video|picture|photo|game|terminal session|research|task|job|render\w*|timer|music|song|server|screen)\b")


def _tidy(s: str) -> str:
    prev = None
    while prev != s:
        prev, s = s, _FILL.sub("", s.strip()).strip()
    return s


def _one(s: str, known) -> Act | None:
    from .sites import asked
    if hit := asked(s):
        return Act("site", f"{hit[0]}|{hit[1]}")
    if (m := re.fullmatch(r"(?i)(?:open|visit|go to)\s+(?P<x>.{2,60}?)\s+(?:in|on|using|with)\s+(?P<b>brave|chrome|edge|firefox|google chrome)(?: browser)?", s)) and (t1.web_address(m["x"]) or t1.site_home(m["x"])):
        return Act("open", m["x"] + "|" + m["b"].lower().replace("google ", ""))
    if m := re.fullmatch(r"(?i)(?:open|show|start)(?: the)? (?:whatsapp )?chat (?:with|of|from|to)\s+(?P<x>\+?[\d ()-]{8,20})(?:\s+(?:on|in) whatsapp)?", s):
        return Act("chat", re.sub(r"\D", "", m["x"]))
    for rx, make in _G:
        if m := rx.match(s):
            a = make(m)
            if a.x and a.do in ("open", "close", "show", "minimise", "maximise", "snap"):
                a.x = re.sub(r"(?i)^(?:the|my|a)\s+", "", a.x.strip(" \"'"))
                name = a.x.split(" ", 1)[1] if a.do == "snap" else a.x
                if name.lower() == "window" and a.do in ("maximise", "close", "minimise", "snap") or a.do in ("maximise", "minimise") and name.lower() in ("this", "it", "this window"):
                    return Act(a.do, a.x.replace(name, "window"))
                if _VAGUE.match(name) or not known(a.do, name):
                    continue
            return a
    return None


def _known(do: str, name: str) -> bool:
    """Does this name something real on this PC right now?"""
    if do == "open":
        if re.search(r"[\\/]", name) and not t1.web_address(name):
            return os.path.isabs(name) and os.path.exists(name)
        k = name.lower()
        return bool(reflex.window_of(name) or k in t1.FOLDERS or t1.web_address(name) or t1.resolve_app(k) or t1.site_home(k))
    return bool(reflex.window_of(name))


def plan(text: str, known=_known) -> list[Act] | None:
    """The orders in a sentence, or None when any part of it is not one."""
    from ..brain.desi import english
    s = _tidy(" ".join((text or "").replace("’", "'").split()))
    if not s or len(s) > 220:
        return None
    typed = re.search(r"(?i)\b(?:type|google|search)\b", s)
    if _NOT.search(s[:typed.start()] if typed else s):
        return None
    one = _one(s, known) if not (typed and typed.start()) else None
    if one is not None and not (one.do in ("type", "search", "site") and re.search(r"(?i)\b(?:and|then)\s+(?:then\s+)?(?:press|hit|click|open|close|send|save|play|type|go|scroll|tell|show|give|read|find|buy|add)\b", one.x)):
        return [one]
    if (e := english(s)) and (one := _one(e, known)):
        return [one]
    parts, out, verb = [p for p in _CUT.split(s) if p.strip()], [], ""
    if not 1 < len(parts) <= 8:
        return None
    for i, p in enumerate(parts):
        p = _tidy(p)
        if re.match(r"(?i)type\s", p) and i < len(parts) - 1:        # what is typed may hold an "and" itself: only a key press may follow
            rest = s[s.lower().index(p.lower()):]
            m = re.fullmatch(r"(?is)type\s+(.+?)(?:\s*(?:,|\band\b|\bthen\b)+\s*(?:press|hit)\s+(enter|tab|escape))?", rest)
            out += [Act("type", m[1])] + ([Act("press", m[2])] if m[2] else [])
            return out
        a = _one(p, known) or ((e := english(p)) and _one(e, known)) or None
        if a is None and (h := play.asked(p)) and h[0] in ("play", "video", "stop", "next", "back"):
            a = Act("music", p)
        if a is None and verb in ("open", "close", "minimise", "show"):       # "open Brave and Spotify"
            a = _one(f"{verb} {p}", known)
        if a is None:
            return None
        verb = a.do
        out.append(a)
    return out


def reads(line: str, before: list[str] = ()) -> bool:
    """Is this one plain order? What an earlier line opens counts as open already."""
    will = " ".join(before).lower()
    return bool(plan(line, lambda do, name: _known(do, name) or do != "open" and f"open {name.lower()}" in will) or play.asked(line))


# -- doing it -----------------------------------------------------------
def _speakers():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetSpeakers().EndpointVolume


@media._own
def volume(to: int | None = None, by: int = 0, mute: bool | None = None) -> str:
    v = _speakers()
    if mute is not None:
        v.SetMute(int(mute), None)
        return "Muted." if v.GetMute() else "Sound is on."
    now = round(v.GetMasterVolumeLevelScalar() * 100)
    want = max(0, min(100, to if to is not None else now + by))
    v.SetMasterVolumeLevelScalar(want / 100, None)
    if want and v.GetMute():
        v.SetMute(0, None)
    now = round(v.GetMasterVolumeLevelScalar() * 100)
    return f"Volume is at {want if abs(now - want) < 3 else now}%."


@media._own
def brightness(to: int | None = None, by: int = 0) -> str:
    import comtypes.client
    w = comtypes.client.CoGetObject("winmgmts:\\\\.\\root\\WMI", dynamic=True)
    try:
        now = next((int(x.Properties_("CurrentBrightness").Value) for x in w.ExecQuery("SELECT * FROM WmiMonitorBrightness")), None)
    except Exception:
        now = None                                # no laptop screen here
    if now is None:
        raise LookupError("Only the laptop's own screen can be dimmed this way.")
    want = max(5, min(100, to if to is not None else now + by))
    for x in w.ExecQuery("SELECT * FROM WmiMonitorBrightnessMethods"):
        how = x.Methods_("WmiSetBrightness").InParameters.SpawnInstance_()
        how.Properties_("Timeout").Value, how.Properties_("Brightness").Value = 0, want
        x.ExecMethod_("WmiSetBrightness", how)
    return f"Brightness is at {want}%."


def _is_browser(h: int) -> bool:
    return reflex.program(h).lower().startswith(BROWSERS)


def _browser() -> int:
    h = stage.target_window()
    if h and _is_browser(h):
        return h
    exe = t1.owner_browser()
    from pathlib import Path
    h = stage.browser_window(Path(exe).stem) if exe else 0
    return h or next((x for b in BROWSERS if (x := stage.browser_window(b))), 0)


def _front(h: int) -> None:
    """Bring it to where the owner sees it. Asked for by name, so it may come forward."""
    from .monitors import focus
    stage.work_on(h)
    if stage._direct.get() or stage.jan_screen() is None or not stage.sharing():
        focus(h)
    stage.reveal(h)


def _alone(a: Act, opened: list) -> str:
    """Carry out one order and say what is true now. Raises when it did not work."""
    u, x = stage.user32, a.x
    if a.do == "volume": return volume(a.n)
    if a.do == "louder": return volume(by=10)
    if a.do == "quieter": return volume(by=-10)
    if a.do in ("mute", "unmute"): return volume(mute=a.do == "mute")
    if a.do == "brightness": return brightness(a.n)
    if a.do in ("brighter", "dimmer"): return brightness(by=20 if a.do == "brighter" else -20)
    if a.do == "music":
        out = play.act(*play.asked(x))
        if out is None or not out[0]:
            raise LookupError(out[1] if out else "nothing is loaded in any player")
        return out[1]
    if a.do == "lock":
        t1.ctypes_lock(); return "Locked."
    if a.do == "desktop":
        from . import input_win as win
        win.press("win+d"); return "Everything is minimised."
    if a.do == "site":
        from .sites import search_url
        site, q = x.split("|", 1)
        r = t1.execute("open", {"target": search_url(site, q)})
        if not r.ok: raise LookupError(r.text)
        return f"Searched {site.capitalize()} for {q}."
    if a.do == "search":
        from .sites import search_url
        t1.execute("open", {"target": search_url("google", x)})
        return f"Searched Google for {x}."
    if a.do == "chat":
        os.startfile(f"whatsapp://send?phone={x if len(x) > 10 else '91' + x}")
        end = time.perf_counter() + 6
        while time.perf_counter() < end and not reflex.window_of("whatsapp"):
            time.sleep(0.03)
        return f"Opened the WhatsApp chat with {x}."
    if a.do == "open":
        name, _, inside = x.partition("|")
        h = 0 if inside or t1.web_address(name) or name.lower() in t1.FOLDERS else reflex.window_of(name)
        if h:                                            # it runs already: bring it, do not start it twice
            _front(h)
            opened.append(h)
            return f"{name} is open."
        if inside:
            exe = t1.resolve_app(inside)
            if not exe: raise LookupError(f"{inside} is not installed")
            t1._run([exe, t1.web_address(name) or t1.site_home(name)])
            return f"Opened {name} in {inside}."
        t1.last_opening = None
        r = t1.execute("open", {"target": name})
        if not r.ok: raise LookupError(r.text)
        o, end = t1.last_opening, time.perf_counter() + 8
        while time.perf_counter() < end:                 # opened means: its window is there
            h = (o.hwnd if o else 0) or (reflex.window_of(name) if o is None else 0)
            if h:
                opened.append(h)
                stage.work_on(h)
                if stage._direct.get(): _front(h)
                return f"{name} is open."
            if o is None and (t1.web_address(name) or t1.site_home(name) or name.lower() in t1.FOLDERS):
                return f"Opened {name}."
            time.sleep(0.02)
        return f"I started {name}, but its window has not appeared yet."
    if a.do in ("show", "minimise", "maximise", "snap", "close"):
        side, name = x.split(" ", 1) if a.do == "snap" else ("", x)
        h = stage.target_window() if name == "window" else reflex.window_of(name)
        if not h: raise LookupError(f"{name} is not open")
        w = stage.wintypes.HWND(h)
        name = reflex.program(h) if name == "window" else name
        if a.do == "show":
            _front(h); return f"{name} is in front."
        if a.do == "minimise":
            u.ShowWindow(w, 6); return f"{name} is minimised."
        if a.do == "maximise":
            u.ShowWindow(w, 3); _front(h); return f"{name} is maximised."
        if a.do == "snap":
            from .monitors import monitors
            l, t, r, b = stage._rect(h)
            m = next((m for m in monitors() if m.contains((l + r) // 2, (t + b) // 2)), monitors()[0])
            X, Y, W, H = stage.work_area(m)
            u.ShowWindow(w, 9)
            u.SetWindowPos(w, None, X + (W // 2 if side == "right" else 0), Y, W // 2, H, 0x10)
            return f"{name} is on the {side} half."
        same = [h] if x == "window" else [q for q, p in stage._tops().items() if p == stage.pid_of(h) and u.GetWindowTextLengthW(stage.wintypes.HWND(q))]
        for q in same:
            u.PostMessageW(stage.wintypes.HWND(q), 0x0010, 0, 0)
        end = time.perf_counter() + 2.5
        while time.perf_counter() < end:
            if not any(u.IsWindow(stage.wintypes.HWND(q)) and u.IsWindowVisible(stage.wintypes.HWND(q)) for q in same):
                return f"Closed {name}."
            time.sleep(0.02)
        raise LookupError(f"I asked {name} to close, but it is still open. It may be asking whether to save")
    if a.do == "keys":
        h = _browser() if x not in ("f11", "ctrl+home", "ctrl+end") or not stage.target_window() else stage.target_window()
        if not h: raise LookupError("No browser is open")
        reflex.press(x, h)
        return {"ctrl+t": "New tab.", "ctrl+w": "Closed that tab.", "ctrl+shift+t": "Brought the tab back.", "f5": "Reloaded."}.get(x, "Done: " + x + f" in {reflex.program(h)}.")
    if a.do in ("keys-here", "press", "type", "click", "scroll"):
        h = stage.target_window()
        if not h: raise LookupError("No window is open to do that in")
        if a.do == "click":
            with reflex.Eye(h) as eye:
                return reflex.do(eye, reflex.Do("click", x, wait=3.0 if opened else 0.8)).capitalize() + "."
        if a.do == "scroll":
            t2.wheel(-(a.n or 5) if x == "down" else (a.n or 5), h); return f"Scrolled {x}."
        if a.do == "type":
            field = None
            if opened:                                   # just opened: into its empty text field, once that is there
                with reflex.Eye(h) as eye:
                    field = eye.until(lambda rows: next((c for c in rows if c.role in ("Document", "Edit")), None), 3.0)
                if field is not None and t2.field_text(h, field.index, field.name).strip():
                    raise LookupError("there is already text in it, so I did not type into it")
            reflex.write(x, h, field)
            return f"Typed {x[:60]!r} in {reflex.program(h)}."
        combo = x.strip().lower().replace(" plus ", "+").replace(" ", "+").replace("control", "ctrl")
        reflex.press(combo, h)
        return f"Pressed {combo} in {reflex.program(h)}."
    raise LookupError(f"I do not know how to {a.do}")


def run(acts: list[Act]) -> tuple[bool, str]:
    said, opened = [], []
    for a in acts:
        try:
            said.append(_alone(a, opened))
        except (LookupError, ValueError, RuntimeError, OSError) as e:
            return False, " ".join([*said, f"{str(e)[:1].upper()}{str(e)[1:].rstrip('.')}."])
    return True, " ".join(s[:1].upper() + s[1:] for s in said)
