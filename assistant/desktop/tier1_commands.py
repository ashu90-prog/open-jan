"""Tier 1: deterministic commands that never touch a model.

Opensky matches an exact command in about 7.7 ms and OpenUltron's local
commands land in ~0.1 s, against 2-10 s for a model round trip. Most of what
anyone actually asks a desktop assistant ("scroll down", "open downloads",
"volume up", "lock the pc") is in this set, so matching it locally is the single
biggest latency and cost win available -- and it keeps working when every
provider is rate-limited.

Returning None means "not a tier-1 command", and the controller escalates.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

from . import input_win as win

FOLDERS = {
    "downloads": Path.home() / "Downloads", "documents": Path.home() / "Documents",
    "desktop": Path.home() / "Desktop", "pictures": Path.home() / "Pictures",
    "videos": Path.home() / "Videos", "music": Path.home() / "Music",
    "home": Path.home(), "temp": Path(os.getenv("TEMP", "C:/Windows/Temp")),
    "appdata": Path.home() / "AppData" / "Roaming",
}

# Curated aliases only. Anything else installed is resolved at runtime from the
# App Paths registry and the Start Menu -- see resolve_app(). Hardcoding a list
# of browsers was the obvious fix when "open brave" failed, and the wrong one:
# the machine already knows what is installed.
APPS = {
    "notepad": "notepad.exe", "calculator": "calc.exe", "calc": "calc.exe",
    "explorer": "explorer.exe", "files": "explorer.exe", "file explorer": "explorer.exe",
    "terminal": "wt.exe", "windows terminal": "wt.exe", "powershell": "powershell.exe",
    "cmd": "cmd.exe", "task manager": "taskmgr.exe", "taskmgr": "taskmgr.exe",
    "settings": "ms-settings:", "paint": "mspaint.exe", "snip": "ms-screenclip:",
    "snipping tool": "ms-screenclip:", "registry editor": "regedit.exe",
    "control panel": "control.exe", "device manager": "devmgmt.msc",
    "character map": "charmap.exe", "resource monitor": "resmon.exe",
}


@dataclass
class Tier1Result:
    ok: bool
    text: str
    action: str = ""
    ms: int = 0


_NUM = r"(?:\s+(?P<n>\d{1,3}))?"
PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(rf"^scroll\s+(?:down|dn){_NUM}$", re.I), "scroll_down"),
    (re.compile(rf"^scroll\s+up{_NUM}$", re.I), "scroll_up"),
    (re.compile(r"^scroll\s+(?:to\s+)?(?:the\s+)?top$", re.I), "scroll_top"),
    (re.compile(r"^scroll\s+(?:to\s+)?(?:the\s+)?bottom$", re.I), "scroll_bottom"),
    (re.compile(r"^(?:page\s*down|pgdn)$", re.I), "page_down"),
    (re.compile(r"^(?:page\s*up|pgup)$", re.I), "page_up"),
    (re.compile(r"^click$", re.I), "click"),
    (re.compile(r"^(?:double\s*click|dblclick)$", re.I), "double_click"),
    (re.compile(r"^right\s*click$", re.I), "right_click"),
    (re.compile(r"^press\s+(?P<combo>[\w\+\s]+)$", re.I), "press"),
    # Click a control by name. MUST come after `press <combo>`: placed before
    # it, this pattern swallowed "press enter" as "click the control named
    # enter", which then failed to resolve and killed a basic command.
    # _control_exists() is the second guard -- a key name is never a control.
    (re.compile(r"(?i)^(?:click|tap)\s+(?:on\s+)?(?:the\s+)?"
                r"(?P<name>[\w ,.'\-&/]+?)"
                r"(?:\s+button|\s+tab|\s+link|\s+menu)?"
                r"(?:\s+in\s+(?P<app>[\w .\-]+?))?\s*$"), "click_named"),
    (re.compile(r"^type\s+(?P<text>.+)$", re.S), "type"),
    (re.compile(r"^open\s+(?P<target>.+)$", re.I), "open"),
    (re.compile(rf"^volume\s+up{_NUM}$", re.I), "vol_up"),
    (re.compile(rf"^volume\s+down{_NUM}$", re.I), "vol_down"),
    (re.compile(r"^(?:mute|unmute)$", re.I), "vol_mute"),
    (re.compile(r"^(?:play|pause|play\s*/?\s*pause)$", re.I), "media_play"),
    (re.compile(r"^next\s+track$", re.I), "media_next"),
    (re.compile(r"^(?:previous|prev)\s+track$", re.I), "media_prev"),
    (re.compile(r"^lock(?:\s+(?:the\s+)?(?:pc|screen|computer))?$", re.I), "lock"),
    (re.compile(r"^(?:minimise|minimize)(?:\s+all)?$", re.I), "minimise"),
    (re.compile(r"^(?:show\s+)?desktop$", re.I), "minimise"),
    (re.compile(r"^(?:maximise|maximize)$", re.I), "maximise"),
    (re.compile(r"^close\s+(?:window|tab)$", re.I), "close_window"),
    (re.compile(r"^(?:switch|alt\s*tab)$", re.I), "alt_tab"),
    (re.compile(r"^screenshot$", re.I), "screenshot"),
    (re.compile(r"^(?:what(?:'s| is) the )?time$", re.I), "time"),
    (re.compile(r"^(?:what(?:'s| is) the )?date$", re.I), "date"),
    (re.compile(r"^copy$", re.I), "copy"),
    (re.compile(r"^paste$", re.I), "paste"),
    (re.compile(r"^select\s+all$", re.I), "select_all"),
    (re.compile(r"^undo$", re.I), "undo"),
    (re.compile(r"^save$", re.I), "save"),
]


def match(text: str) -> tuple[str, dict] | None:
    r"""Return a tier-1 handler, or None if this is not an instant command.

    Returning None matters as much as returning a match. `^open\s+(.+)$` will
    happily swallow "open a new tab in brave", which is a real request needing
    a model, not a folder name. A fast path that claims a request it cannot
    finish is worse than no fast path -- the user gets a flat refusal instead
    of the thing they asked for. So a pattern only claims the input when it can
    actually carry it out; otherwise it declines and the model takes over.
    """
    s = (text or "").strip().rstrip(".!")
    for rx, action in PATTERNS:
        m = rx.match(s)
        if not m:
            continue
        args = {k: v for k, v in m.groupdict().items() if v is not None}
        if action == "open" and resolve_target(str(args.get("target", ""))) is None:
            return None            # not something we can open; let the model decide
        if action == "press" and re.search(r"(?i)\b(?:and|then)\b|,\s", str(args.get("combo", ""))):
            return None            # a list of steps, not one key
        if action == "type" and re.search(
                r"(?i)\b(?:and|then)\s+(?:then\s+)?(?:press|hit|click|send|submit)\b", str(args.get("text", ""))):
            return None            # more than typing was asked for
        if action == "click_named" and not _control_exists(args):
            return None            # no such control; the model may know better
        return action, args
    return None


def site_home(name: str) -> str | None:
    """"wikipedia", "amazon": the front page of a site known by name, unless it is an installed app."""
    from .sites import SITES
    from urllib.parse import urlsplit
    k = name.strip().strip('"').lower()
    more = {"gmail": "https://mail.google.com", "chatgpt": "https://chatgpt.com", "claude": "https://claude.ai", "instagram": "https://www.instagram.com",
            "whatsapp web": "https://web.whatsapp.com", "google drive": "https://drive.google.com", "google docs": "https://docs.google.com",
            "google classroom": "https://classroom.google.com", "linkedin": "https://www.linkedin.com", "notion": "https://www.notion.so"}
    if k in more:
        return more[k]
    if k in SITES:
        u = urlsplit(SITES[k])
        return f"{u.scheme}://{u.netloc}"
    return None


def close_window_of(name: str) -> str | None:
    """Ask the one window of a program to close, as its X does: it still offers to save. None = not clear which."""
    import ctypes
    from . import stage
    from .monitors import _exe_of
    k = name.strip().strip('"').lower()
    hits = []
    for h, pid in stage._tops().items():
        buf = ctypes.create_unicode_buffer(200)
        ctypes.windll.user32.GetWindowTextW(ctypes.c_void_p(h), buf, 200)
        exe = Path(_exe_of(pid) or "").stem.lower()
        if buf.value and exe != "assistant" and (exe == k or buf.value.lower() == k or buf.value.lower().endswith("- " + k)):
            hits.append(h)
    if len(hits) != 1:
        return None
    return close_and_see(hits[0], name)


def close_and_see(hwnd: int, name: str, most: float = 4.0) -> str:
    """Press its X and say what really came of it."""
    import ctypes
    ctypes.windll.user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)
    end = time.time() + most
    while time.time() < end:
        if not ctypes.windll.user32.IsWindowVisible(ctypes.c_void_p(hwnd)):
            return f"Closed {name.strip()}."
        time.sleep(0.05)
    return f"I asked {name.strip()} to close. It is still open, probably asking whether to save."


def web_address(target: str) -> str | None:
    """The address if `target` is one and nothing else, with its capitals kept
    (they matter after the domain). "x.com and read it" is a request, not one."""
    t = target.strip().strip('"')
    if re.fullmatch(r"(?i)https?://\S+", t):
        return t
    if re.fullmatch(r"(?i)(?:[\w\-]+\.)+(?:com|org|net|io|dev|ai|in|co|app|edu|gov|uk)(?::\d+)?(?:[/?#]\S*)?", t):
        return f"https://{t}"
    return None


def resolve_target(target: str) -> str | None:
    """What `open X` would actually open, or None if nothing."""
    key = target.strip().strip('"').lower()
    if not key:
        return None
    if key in FOLDERS:
        return str(FOLDERS[key])
    if url := web_address(target):
        return url
    app = resolve_app(key)
    if app:
        return app
    if url := site_home(key):
        return url
    p = Path(target).expanduser()
    return str(p) if p.exists() else None


def t2_wheel(n: int) -> None:
    from . import stage
    if stage._direct.get():
        win.scroll(n)
    else:
        from .tier2_uia import wheel
        wheel(n)


def execute(action: str, args: dict) -> Tier1Result:
    t0 = time.time()
    n = int(args.get("n") or 3)

    def done(msg: str) -> Tier1Result:
        return Tier1Result(True, msg, action, int((time.time() - t0) * 1000))

    from . import stage
    if action in ("type", "press", "copy", "paste", "select_all", "undo", "save", "page_down", "page_up",
                  "scroll_top", "scroll_bottom", "maximise", "close_window"):
        stage.turn_to_work()
    if action == "scroll_down":
        t2_wheel(-n); return done(f"scrolled down {n}")
    if action == "scroll_up":
        t2_wheel(n); return done(f"scrolled up {n}")
    if action == "scroll_top":
        win.press("ctrl+home"); return done("jumped to top")
    if action == "scroll_bottom":
        win.press("ctrl+end"); return done("jumped to bottom")
    if action == "page_down":
        win.press("pagedown"); return done("page down")
    if action == "page_up":
        win.press("pageup"); return done("page up")
    if action == "click_named":
        from . import monitors as mon
        from . import stage
        from . import tier2_uia as t2
        name = str(args.get("name", "")).strip()
        app = str(args.get("app", "") or "").strip()
        hwnd = None
        if app:
            w = mon.find_window(app)
            if w is None:
                return Tier1Result(False, f"no window matching {app!r}", action,
                                   int((time.time() - t0) * 1000))
            hwnd = w.hwnd
            stage.work_on(hwnd)
        t2.invalidate(hwnd)
        ok, msg, _ = t2.click_named(name, hwnd=hwnd)
        return Tier1Result(ok, msg, action, int((time.time() - t0) * 1000))
    if action == "click":
        win.click(); return done("clicked")
    if action == "double_click":
        win.click(count=2); return done("double-clicked")
    if action == "right_click":
        win.click(button="right"); return done("right-clicked")
    if action == "press":
        combo = str(args.get("combo", "")).strip().replace(" ", "+")
        win.press(combo); return done(f"pressed {combo}")
    if action == "type":
        # Check WHERE it would go first. Typing is fire-and-forget: whatever
        # holds keyboard focus receives it, so an ill-timed `type` lands in a
        # search box, a chat, or a document. Refusing is always recoverable;
        # typing into the wrong place often is not.
        from .operator import _typing_target_ok
        ok, where = _typing_target_ok()
        if not ok:
            return Tier1Result(False, f"not typing: focus is on {where}, not a text "
                                      f"field. Click the field first.", action,
                               int((time.time() - t0) * 1000))
        # Echo what was typed: a sequence log saying "typed it" cannot be
        # verified by the model or the owner, and Jan rightly complained.
        txt = str(args.get("text", ""))
        win.type_text(txt)
        shown = txt if len(txt) <= 60 else txt[:60] + "…"
        return done(f"typed {shown!r}")
    if action == "open":
        return _open(str(args.get("target", "")), t0)
    if action in ("vol_up", "vol_down"):
        key = "volumeup" if action == "vol_up" else "volumedown"
        for _ in range(max(1, n)):
            win.press(key)
        return done(f"volume {'up' if action == 'vol_up' else 'down'} x{n}")
    if action == "vol_mute":
        win.press("volumemute"); return done("toggled mute")
    if action == "media_play":
        win.press("mediaplay"); return done("play/pause")
    if action == "media_next":
        win.press("medianext"); return done("next track")
    if action == "media_prev":
        win.press("mediaprev"); return done("previous track")
    if action == "lock":
        ctypes_lock(); return done("locked the machine")
    if action == "minimise":
        win.press("win+d"); return done("showed the desktop")
    if action == "maximise":
        win.press("win+up"); return done("maximised")
    if action == "close_window":
        win.press("alt+f4"); return done("closed the window")
    if action == "alt_tab":
        win.press("alt+tab"); return done("switched window")
    if action == "copy":
        win.press("ctrl+c"); return done("copied")
    if action == "paste":
        win.press("ctrl+v"); return done("pasted")
    if action == "select_all":
        win.press("ctrl+a"); return done("selected all")
    if action == "undo":
        win.press("ctrl+z"); return done("undid")
    if action == "save":
        win.press("ctrl+s"); return done("saved")
    if action == "time":
        return done(time.strftime("%H:%M on %A"))
    if action == "date":
        return done(time.strftime("%A %d %B %Y"))
    if action == "screenshot":
        from .screen import capture
        shot = capture()
        return done(f"captured {shot.width}x{shot.height}")
    return Tier1Result(False, f"tier1 has no handler for {action}", action)


_app_cache: dict[str, str] = {}


def _app_paths_lookup(name: str) -> str | None:
    """Ask Windows where an app lives, via the App Paths registry.

    This is the same mechanism Win+R uses, so anything you can launch by typing
    its name there, the assistant can launch too -- brave, chrome, code, winget
    and so on -- with no list to maintain.
    """
    try:
        import winreg
    except ImportError:
        return None
    exe = name if name.lower().endswith(".exe") else f"{name}.exe"
    sub = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths" + "\\" + exe
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            with winreg.OpenKey(root, sub) as k:
                val, _ = winreg.QueryValueEx(k, "")
                val = str(val).strip('"')
                if val and Path(val).exists():
                    return val
        except OSError:
            continue
    return None


def _start_menu_lookup(name: str) -> str | None:
    """Fall back to Start Menu shortcuts, which cover apps with no App Paths
    entry (most Store apps and many installers)."""
    want = name.strip().lower()
    roots = [
        Path(os.getenv("APPDATA", "")) / "Microsoft/Windows/Start Menu/Programs",
        Path(os.getenv("ProgramData", "")) / "Microsoft/Windows/Start Menu/Programs",
    ]
    best: tuple[int, str] | None = None
    for root in roots:
        if not root.exists():
            continue
        for lnk in root.rglob("*.lnk"):
            stem = lnk.stem.lower()
            if stem == want:
                return str(lnk)
            if want in stem:
                score = len(stem) - len(want)        # prefer the closest name
                if best is None or score < best[0]:
                    best = (score, str(lnk))
    return best[1] if best else None


_shelf: dict[str, str] = {}
_shelf_at = 0.0


def store_app(name: str) -> str | None:
    """Everything on the Start menu, the Microsoft Store's programs too (WhatsApp, Calculator): those have no .exe to find."""
    global _shelf_at
    from .media import _own

    @_own
    def read():
        import comtypes.client
        items = comtypes.client.CreateObject("Shell.Application", dynamic=True).NameSpace("shell:AppsFolder").Items()
        return {str(i.Name).lower(): str(i.Path) for i in (items.Item(n) for n in range(items.Count))}
    if time.time() - _shelf_at > (600 if _shelf else 20):
        _shelf_at = time.time()
        if _shelf:                           # looked at lately: a new program shows up with the next request
            import threading
            threading.Thread(target=lambda: _shelf.update(read()), daemon=True).start()
        else:
            try:
                _shelf.update(read())
            except Exception:
                return None
    k = name.strip().lower()
    hit = _shelf.get(k) or next((p for n, p in sorted(_shelf.items(), key=lambda t: len(t[0])) if len(k) > 3 and re.search(rf"(?:^|\W){re.escape(k)}(?:$|\W)", n) and "uninstall" not in n), None)
    return hit if not hit or re.match(r"[A-Za-z]:\\", hit) and Path(hit).exists() else None if re.match(r"(?i)https?:|[A-Za-z]:\\", hit) else "shell:AppsFolder\\" + hit


def resolve_app(name: str) -> str | None:
    """Curated alias -> App Paths -> Start Menu -> PATH. None if unknown."""
    key = name.strip().strip('"').lower()
    if key in _app_cache:
        return _app_cache[key]
    found = (APPS.get(key)
             or _app_paths_lookup(key)
             or _start_menu_lookup(key)
             or shutil.which(key)
             or store_app(key))
    if found:
        _app_cache[key] = found
    return found


SHOW_IN = "brave"            # the setting browser.show_in; "" = whatever Windows opens links with


def owner_browser() -> str | None:
    """The browser the owner wants pages in, or else the one Windows opens links with, when it understands --new-window."""
    import winreg
    if SHOW_IN and (exe := resolve_app(SHOW_IN)) and Path(exe).suffix.lower() == ".exe":
        return exe
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice") as k:
            prog = winreg.QueryValueEx(k, "ProgId")[0]
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, prog + r"\shell\open\command") as k:
            exe = winreg.QueryValueEx(k, "")[0].split('"')[1]
    except (OSError, IndexError):
        return None
    return exe if Path(exe).stem.lower() in ("brave", "chrome", "msedge", "firefox", "vivaldi", "opera") and Path(exe).is_file() else None


def _run(args: list[str]) -> int:
    """Start a program without letting its window take the focus."""
    si = subprocess.STARTUPINFO(dwFlags=subprocess.STARTF_USESHOWWINDOW, wShowWindow=4)
    return subprocess.Popen(args, startupinfo=si).pid


last_opening = None          # so a caller can wait for the window itself


def _open(target: str, t0: float) -> Tier1Result:
    global last_opening
    from . import stage
    here = re.search(r"(?i)\s+(?:right\s+)?(?:here|on (?:this|my) (?:screen|monitor|display))\s*$", target)
    if here:
        target = target[:here.start()]
    key = target.strip().strip('"').lower()
    ms = lambda: int((time.time() - t0) * 1000)
    if stage.jan_screen() is None and not here:
        last_opening = None
        return _open_plain(target, key, ms)

    where = "" if here else " on my screen"
    if key in FOLDERS:
        o = stage.Opening([Path(FOLDERS[key]).name], bool(here))
        _run(["explorer.exe", str(FOLDERS[key])])
        last_opening = o.started()
        return Tier1Result(True, f"opened {FOLDERS[key]}{where}", "open", ms())
    app = resolve_app(key)
    url = None if app else web_address(target) or site_home(key)
    if app:
        o = stage.Opening({key, Path(app).stem.rstrip(":")}, bool(here))
        if app.endswith(":") or app.lower().endswith(".lnk") or app.startswith("shell:"):
            os.startfile(app, show_cmd=4)
            last_opening = o.started()
        else:
            last_opening = o.started(_run([app]))
        return Tier1Result(True, f"opened {key}{where}", "open", ms())
    if url:
        exe = owner_browser()
        if exe:
            o = stage.Opening([Path(exe).stem], bool(here))
            old = stage.browser_window(Path(exe).stem, o.screen)
            if old:
                # A page is a new tab where the owner's browser already is. It goes to the
                # window used last, so with several the right one is brought forward first.
                if stage.front() != old:
                    from .monitors import focus
                    focus(old)
                _run([exe, url])
                last_opening = o.into(old)
            else:
                _run([exe, "--new-window", url])
                last_opening = o.started()
        else:
            os.startfile(url)
        return Tier1Result(True, f"opened {url}{where if exe else ''}", "open", ms())
    p = Path(target).expanduser()
    if p.exists():
        o = stage.Opening([p.stem], bool(here))
        os.startfile(str(p), show_cmd=4)
        last_opening = o.started()
        return Tier1Result(True, f"opened {p}{where}", "open", ms())
    return _open_plain(target, key, ms)


def _open_plain(target: str, key: str, ms) -> Tier1Result:

    if key in FOLDERS:
        p = FOLDERS[key]
        subprocess.Popen(["explorer.exe", str(p)])
        return Tier1Result(True, f"opened {p}", "open", ms())

    app = resolve_app(key)
    if app:
        if app.endswith(":") or app.startswith("shell:"):
            os.startfile(app)      # a shell URI such as ms-settings:
        elif app.lower().endswith(".lnk"):
            os.startfile(app)      # a shortcut carries its own arguments
        else:
            subprocess.Popen([app], shell=False, creationflags=0x10 if os.name == "nt" else 0)       # its own window: the owner wants to see it
        return Tier1Result(True, f"opened {key}", "open", ms())
    if url := web_address(target) or site_home(key):
        exe = owner_browser()
        _run([exe, url]) if exe else os.startfile(url)
        return Tier1Result(True, f"opened {url}", "open", ms())
    p = Path(target).expanduser()
    if p.exists():
        os.startfile(str(p))
        return Tier1Result(True, f"opened {p}", "open", ms())
    return Tier1Result(False, f"don't know how to open {target!r} — it is not a known "
                              f"folder, an installed app, a URL or a path", "open", ms())


def ctypes_lock() -> None:
    import ctypes
    ctypes.WinDLL("user32").LockWorkStation()


def describe() -> list[str]:
    """Human-readable list, used by `assistant commands` and the TUI help."""
    return ["scroll down/up [n]", "scroll top/bottom", "page up/down", "click",
            "double click", "right click", "press <combo>", "type <text>",
            "open <app|folder|url|path>", "volume up/down [n]", "mute",
            "play / next track / previous track", "lock", "minimise", "maximise",
            "close window", "switch", "screenshot", "time", "date",
            "copy / paste / select all / undo / save"]


def _control_exists(args: dict) -> bool:
    """Only claim "click X" when X is really there, so a miss escalates to the
    model instead of failing outright."""
    try:
        from . import monitors as mon
        from . import tier2_uia as t2
    except Exception:
        return False
    if not t2.available():
        return False
    name = str(args.get("name", "")).strip()
    if len(name) < 2:
        return False
    app = str(args.get("app", "") or "").strip()
    hwnd = None
    if app:
        w = mon.find_window(app)
        if w is None:
            return False
        hwnd = w.hwnd
    try:
        return t2.find(name, hwnd=hwnd) is not None
    except Exception:
        return False
