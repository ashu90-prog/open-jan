"""Moving, hiding, stacking and remembering windows.

Ideas from SmartSystemMenu, PowerToys (FancyZones, Workspaces, Always On Top),
komorebi and DisplayFusion-like tools. Nothing here closes work without asking
the window itself to close, so an app can still ask about unsaved changes.
"""
import ctypes
import json
import os
import re
import subprocess
import threading
import time
from pathlib import Path

from . import trackers as T
from .core import TRIAL, Bad, cap, group, num
from .fixtures import _LOCK, room

group("window control")
I = {"_tier": "instant"}
W = {"_tier": "write"}
TEST = "jan-check-window"
OWN = {}
HAS = lambda g: len(str(g)) > 3


class Calls:
    """win32gui, except that calls which talk to a window go through ctypes.

    pywin32 keeps Python's lock during these, so asking one of our own windows
    anything would freeze both threads for good."""

    def __init__(self):
        import win32gui
        self._w = win32gui
        self._u = u = ctypes.WinDLL("user32", use_last_error=True)
        H, i, L, U = ctypes.c_void_p, ctypes.c_int, ctypes.c_ssize_t, ctypes.c_uint
        for n, a, r in (("SetWindowPos", (H, H, i, i, i, i, U), i), ("ShowWindow", (H, i), i), ("MoveWindow", (H, i, i, i, i, i), i),
                        ("SetWindowTextW", (H, ctypes.c_wchar_p), i), ("InternalGetWindowText", (H, ctypes.c_wchar_p, i), i),
                        ("SetWindowLongPtrW", (H, i, L), L), ("PostMessageW", (H, U, L, L), i), ("PrintWindow", (H, H, U), i)):
            fn = getattr(u, n)
            fn.argtypes, fn.restype = a, r

    def __getattr__(self, n):
        return getattr(self._w, n)

    def GetWindowText(self, h):
        b = ctypes.create_unicode_buffer(400)          # reads the title without asking the window
        self._u.InternalGetWindowText(h, b, 400)
        return b.value

    def _ok(self, r):
        if not r:
            raise OSError(ctypes.get_last_error(), "Windows refused")

    def SetWindowPos(self, *a):
        self._ok(self._u.SetWindowPos(*a))

    def MoveWindow(self, *a):
        self._ok(self._u.MoveWindow(*a))

    def SetWindowText(self, *a):
        self._ok(self._u.SetWindowTextW(*a))

    def ShowWindow(self, *a):
        self._u.ShowWindow(*a)

    def SetWindowLong(self, *a):
        self._u.SetWindowLongPtrW(*a)

    def PostMessage(self, *a):
        self._u.PostMessageW(*a)


_CALLS = []


def G():
    import win32con
    if not _CALLS:
        _CALLS.append(Calls())
    return _CALLS[0], win32con


def on():
    return getattr(TRIAL, "on", False)


def T1():
    """Two small windows of our own, off to the side, for the examples to push around."""
    with _LOCK:
        if OWN.get("ready"):
            return TEST
        go = threading.Event()

        def run():
            g, c = G()
            for i in (1, 2):
                h = g.CreateWindowEx(c.WS_EX_NOACTIVATE, "STATIC", f"{TEST} {i}", c.WS_OVERLAPPEDWINDOW, 40 * i, 40 * i, 300, 200, 0, 0, 0, None)
                g.ShowWindow(h, c.SW_SHOWNOACTIVATE)
                OWN[i] = h
            go.set()
            g.PumpMessages()
        threading.Thread(target=run, daemon=True, name="check-window").start()
        go.wait(5)
        OWN["ready"] = True
    return TEST


def exe_of(h):
    import psutil
    import win32process
    try:
        return psutil.Process(win32process.GetWindowThreadProcessId(h)[1])
    except psutil.Error:
        return None


def tops(hidden=False):
    """Real app windows, front one first. During a check only our own test windows exist."""
    g, c = G()
    out = []

    def see(h, _):
        t = g.GetWindowText(h)
        if on():
            if t.startswith(TEST):
                out.append(h)
            return
        if not t or t.startswith(TEST) or t == "Program Manager" or (not hidden and not g.IsWindowVisible(h)):
            return
        ex = g.GetWindowLong(h, c.GWL_EXSTYLE)
        if ex & c.WS_EX_TOOLWINDOW and not ex & c.WS_EX_APPWINDOW:
            return
        v = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 14, ctypes.byref(v), 4)
        if not v.value:                               # not one of Windows' hidden "cloaked" ones
            out.append(h)
    g.EnumWindows(see, None)
    return out


def find(name="", hidden=False):
    g, _ = G()
    ws = tops(hidden)
    if not str(name).strip():
        if on():
            return ws[0]
        h = g.GetForegroundWindow()
        me = os.getpid()
        p = exe_of(h) if h else None
        if p and p.pid == me and len(ws) > 1:          # Jan's own window is in front: the one behind is meant
            return next((x for x in ws if (exe_of(x) or p).pid != me), h)
        return h
    n = str(name).lower().strip()
    t = {h: g.GetWindowText(h).lower() for h in ws}
    for test in (lambda h: t[h] == n, lambda h: n in t[h], lambda h: n.replace(" ", "") in ((exe_of(h) and exe_of(h).name()) or "").lower()):
        if hit := [h for h in ws if test(h)]:
            return hit[0]
    raise Bad(f"no open window matches {name!r}; open now: " + "; ".join(g.GetWindowText(h)[:40] for h in ws[:8]))


def nm(h):
    return G()[0].GetWindowText(h)[:60] or "(no title)"


def screens():
    import win32api
    r = [win32api.GetMonitorInfo(m[0]) for m in win32api.EnumDisplayMonitors()]
    return sorted((x["Work"] for x in r), key=lambda x: (x[0], x[1]))


def area(h=None, monitor=0):
    s = screens()
    if monitor:
        if not 1 <= monitor <= len(s):
            raise Bad(f"there are {len(s)} monitors")
        return s[monitor - 1]
    if h:
        l, t, r, b = G()[0].GetWindowRect(h)
        x, y = (l + r) / 2, (t + b) / 2
        for a in s:
            if a[0] <= x < a[2] and a[1] <= y < a[3]:
                return a
    return s[0]


def put(h, x, y, w, t, front=False):
    g, c = G()
    if g.IsIconic(h) or g.GetWindowPlacement(h)[1] == c.SW_SHOWMAXIMIZED:
        g.ShowWindow(h, c.SW_RESTORE if not on() else c.SW_SHOWNOACTIVATE)
    fr = (ctypes.c_long * 4)()                         # Windows 11 windows have an unseen border; count it in
    l, u, r, b = g.GetWindowRect(h)
    d = [0, 0, 0, 0]
    if not ctypes.windll.dwmapi.DwmGetWindowAttribute(h, 9, ctypes.byref(fr), 16):
        d = [fr[0] - l, fr[1] - u, r - fr[2], b - fr[3]]
        if max(map(abs, d)) > 40:
            d = [0, 0, 0, 0]
    try:
        g.SetWindowPos(h, 0, int(x - d[0]), int(y - d[1]), int(w + d[0] + d[2]), int(t + d[1] + d[3]), c.SWP_NOACTIVATE | (0 if front else c.SWP_NOZORDER))
    except Exception:
        raise Bad(f"Windows would not move {nm(h)!r}; it may be running as administrator") from None


def style(h, add=0, drop=0, which=-20):
    g, c = G()
    g.SetWindowLong(h, which, (g.GetWindowLong(h, which) | add) & ~drop)
    g.SetWindowPos(h, 0, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE | c.SWP_NOZORDER | c.SWP_FRAMECHANGED | c.SWP_NOACTIVATE)


@cap("Everything about one window: program, file, process id, size, place, monitor, memory, whether it is on top. No name means the one in front.", TEST, window=T1)
def window_details(window: str = ""):
    g, c = G()
    h = find(window)
    l, t, r, b = g.GetWindowRect(h)
    p = exe_of(h)
    s = g.GetWindowLong(h, c.GWL_EXSTYLE)
    path = ""
    try:
        path = p.exe() if p else ""
    except Exception:
        pass
    return {"title": nm(h), "program": p.name() if p else "?", "file": path or "Windows will not say", "process": p.pid if p else "?",
            "size": f"{r - l} x {b - t}", "place": f"{l}, {t}", "monitor": screens().index(area(h)) + 1,
            "memory": f"{p.memory_info().rss / 1048576:.0f} MB" if p else "?", "always on top": bool(s & c.WS_EX_TOPMOST), "class": g.GetClassName(h)}


HIDDEN = []


@cap("Hide a window completely (not even on the taskbar) while its program keeps running. window_unhide brings it back.", "hidden", window=T1, **I)
def window_hide(window: str = ""):
    g, c = G()
    h = find(window)
    if on():
        return "hidden (check)"
    g.ShowWindow(h, c.SW_HIDE)
    HIDDEN.append(h)
    return f"hidden: {nm(h)}. Say 'unhide' to bring it back."


@cap("Bring back windows that window_hide put away.", HAS, **I)
def window_unhide(window: str = ""):
    g, c = G()
    if on() or not HIDDEN:
        return "nothing is hidden"
    back = [h for h in HIDDEN if g.IsWindow(h) and window.lower() in g.GetWindowText(h).lower()]
    for h in back:
        g.ShowWindow(h, c.SW_SHOW)
        HIDDEN.remove(h)
    return "back: " + ", ".join(nm(h) for h in back) if back else "none of the hidden windows is called that"


ROLLED = {}


@cap("Roll a window up to just its title bar, or back down again.", "rolled", window=T1, **I)
def window_roll_up(window: str = ""):
    g, _ = G()
    h = find(window)
    l, t, r, b = g.GetWindowRect(h)
    if h in ROLLED:
        g.MoveWindow(h, l, t, r - l, ROLLED.pop(h), True)
        return f"rolled down: {nm(h)}"
    ROLLED[h] = b - t
    g.MoveWindow(h, l, t, r - l, 40, True)
    if on():
        g.MoveWindow(h, l, t, r - l, ROLLED.pop(h), True)
    return f"rolled up: {nm(h)}"


@cap("Send a window behind all the others.", "behind", window=T1, **I)
def window_to_back(window: str = ""):
    g, c = G()
    h = find(window)
    g.SetWindowPos(h, c.HWND_BOTTOM, 0, 0, 0, 0, c.SWP_NOMOVE | c.SWP_NOSIZE | c.SWP_NOACTIVATE)
    return f"{nm(h)} is behind the others"


@cap("Make a window let clicks through to what is behind it (state on or off). Good with a see-through video or note.", "clicks", window=T1, state="on", **I)
def window_click_through(window: str = "", state: str = "on"):
    g, c = G()
    h = find(window)
    yes = state.lower() != "off"
    if yes and not on():
        style(h, c.WS_EX_LAYERED | c.WS_EX_TRANSPARENT)
        g.SetLayeredWindowAttributes(h, 0, 160, c.LWA_ALPHA)
    elif not yes:
        style(h, 0, c.WS_EX_TRANSPARENT)
        g.SetLayeredWindowAttributes(h, 0, 255, c.LWA_ALPHA)
    return f"{nm(h)} " + ("now lets clicks through; say it with state off to undo" if yes else "takes clicks again")


@cap("Keep a window open but off the taskbar and out of Alt+Tab (state on or off).", "taskbar", window=T1, state="on", **I)
def window_off_taskbar(window: str = "", state: str = "on"):
    g, c = G()
    h = find(window, True)
    yes = state.lower() != "off"
    if not on():
        g.ShowWindow(h, c.SW_HIDE)
        style(h, c.WS_EX_TOOLWINDOW if yes else c.WS_EX_APPWINDOW, c.WS_EX_APPWINDOW if yes else c.WS_EX_TOOLWINDOW)
        g.ShowWindow(h, c.SW_SHOWNA)
    return f"{nm(h)} is {'off' if yes else 'back on'} the taskbar"


@cap("Give a window an exact size, for example for a screen recording or testing a website at phone size. Size like 1280x720, or phone, tablet, 720p, 1080p, square.", "640 x 480", window=T1, size="640x480", **I)
def window_exact_size(window: str = "", size: str = "1280x720"):
    k = {"phone": (390, 844), "tablet": (820, 1180), "720p": (1280, 720), "1080p": (1920, 1080), "square": (1000, 1000), "hd": (1280, 720)}
    m = re.search(r"(\d+)\D+(\d+)", size)
    if size.lower() not in k and not m:
        raise Bad("write the size like 1280x720")
    w, t = k.get(size.lower()) or (int(m[1]), int(m[2]))
    h = find(window)
    l, u, *_ = G()[0].GetWindowRect(h)
    put(h, l, u, w, t)
    return f"{nm(h)}: {w} x {t}"


@cap("Put a window in one of nine places on its screen without changing its size: top left, top, top right, left, centre, right, bottom left, bottom, bottom right.", "centre", window=T1, place="centre", **I)
def window_place(window: str = "", place: str = "centre"):
    p = place.lower().replace("center", "centre").replace("middle", "centre")
    h = find(window)
    l, t, r, b = G()[0].GetWindowRect(h)
    w, k = r - l, b - t
    a = area(h)
    x = a[0] if "left" in p else a[2] - w if "right" in p else (a[0] + a[2] - w) / 2
    y = a[1] if "top" in p else a[3] - k if "bottom" in p else (a[1] + a[3] - k) / 2
    put(h, x, y, w, k)
    return f"{nm(h)}: {p}"


@cap("Move a window to another monitor (a number, or next), keeping its size and place in proportion.", "monitor", window=T1, monitor="next", **I)
def window_to_monitor(window: str = "", monitor: str = "next"):
    g, c = G()
    h = find(window)
    s, a = screens(), area(h)
    i = (s.index(a) + 1) % len(s) if not str(monitor).isdigit() else int(monitor) - 1
    if not 0 <= i < len(s):
        raise Bad(f"there are {len(s)} monitors")
    big = g.GetWindowPlacement(h)[1] == c.SW_SHOWMAXIMIZED
    l, t, r, b = g.GetWindowRect(h)
    n = s[i]
    fx, fy = (n[2] - n[0]) / (a[2] - a[0]), (n[3] - n[1]) / (a[3] - a[1])
    put(h, n[0] + (l - a[0]) * fx, n[1] + (t - a[1]) * fy, min((r - l) * fx, n[2] - n[0]), min((b - t) * fy, n[3] - n[1]))
    if big:
        g.ShowWindow(h, c.SW_MAXIMIZE)
    return f"{nm(h)} is on monitor {i + 1} of {len(s)}"


@cap("Rename a window's title, to tell several windows of one program apart.", "now called", window=T1, title="jan-check-window 1", **I)
def window_rename(window: str = "", title: str = ""):
    h = find(window)
    old = nm(h)
    G()[0].SetWindowText(h, title)
    return f"{old} is now called {title}; the program may change it back"


@cap("Take away (or give back) a window's title bar and border: state on for borderless, off to undo. Borderless games and videos fill the screen.", "border", window=T1, state="off", **I)
def window_borderless(window: str = "", state: str = "on"):
    h = find(window)
    bar = 0x00C00000 | 0x00040000
    if state.lower() == "off":
        style(h, bar, 0, -16)
        return f"{nm(h)} has its border back"
    style(h, 0, bar, -16)
    import win32api
    m = win32api.GetMonitorInfo(win32api.MonitorFromWindow(h, 2))["Monitor"]
    G()[0].MoveWindow(h, m[0], m[1], m[2] - m[0], m[3] - m[1], True)
    return f"{nm(h)} is borderless and fills the screen"


@cap("Which windows are set to stay on top of the others.", HAS)
def windows_on_top():
    g, c = G()
    r = [h for h in tops() if g.GetWindowLong(h, c.GWL_EXSTYLE) & c.WS_EX_TOPMOST]
    return "\n".join(nm(h) for h in r) or "no window is set to stay on top"


@cap("Minimise every window except one (the front one if you name none).", "minimised", window="jan-check-window 1", _=T1, **I)
def minimise_others(window: str = "", _=None):
    g, c = G()
    h = find(window)
    o = [x for x in tops() if x != h and not g.IsIconic(x)]
    if not on():
        for x in o:
            g.ShowWindow(x, c.SW_SHOWMINNOACTIVE)
    return f"minimised {len(o)}, kept {nm(h)}"


@cap("Ask every window except one to close. Programs with unsaved work still ask before closing.", "asked", keep="jan-check-window 1", _=T1, _tier="exec")
def close_others(keep: str = "", _=None):
    g, c = G()
    h = find(keep)
    me = os.getpid()
    o = [x for x in tops() if x != h and (on() or (exe_of(x) and exe_of(x).pid != me))]
    if not on():
        for x in o:
            g.PostMessage(x, c.WM_CLOSE, 0, 0)
    return f"asked {len(o)} windows to close, kept {nm(h)}: " + ", ".join(nm(x)[:30] for x in o[:10])


def lay(hs, boxes, a, gap):
    w, t = a[2] - a[0], a[3] - a[1]
    for h, (x, y, bw, bh) in zip(hs, boxes):
        put(h, a[0] + x * w + gap, a[1] + y * t + gap, bw * w - 2 * gap, bh * t - 2 * gap)


def pick(windows, monitor):
    g, _ = G()
    if str(windows).strip():
        return [find(x.strip()) for x in str(windows).split(",") if x.strip()]
    hs = [h for h in tops() if not g.IsIconic(h)]
    a = area(monitor=monitor) if monitor else area(hs[0]) if hs else screens()[0]
    return [h for h in hs if area(h) == a]


@cap("Arrange windows on one screen. layout: grid, columns, rows, main-left (one big, the rest stacked beside it), main-top, centre-focus (one in the middle, others at the sides). Name windows separated by commas or leave empty for all that are open there.", "grid", layout="grid", _=T1, **I)
def windows_layout(layout: str = "grid", windows: str = "", monitor: int = 0, gap: int = 4, _=None):
    hs = pick(windows, monitor)
    n = len(hs)
    if not n:
        raise Bad("no windows are open on that screen")
    k = layout.lower().replace("_", "-").replace(" ", "-")
    if k == "grid":
        import math
        rws = max(1, round(math.sqrt(n)))
        per = [n // rws + (i < n % rws) for i in range(rws)]
        b = [(j / p, i / rws, 1 / p, 1 / rws) for i, p in enumerate(per) for j in range(p)]
    elif k == "columns":
        b = [(i / n, 0, 1 / n, 1) for i in range(n)]
    elif k == "rows":
        b = [(0, i / n, 1, 1 / n) for i in range(n)]
    elif k in ("main-left", "main-top"):
        r = max(1, n - 1)
        b = [(0, 0, .6 if n > 1 else 1, 1)] + [(.6, i / r, .4, 1 / r) for i in range(n - 1)]
        if k == "main-top":
            b = [(y, x, bh, bw) for x, y, bw, bh in b]
    elif k == "centre-focus":
        r = hs[1:]
        lft, rgt = (len(r) + 1) // 2, len(r) // 2
        b = [(.25, 0, .5, 1)] + [(0, i / lft, .25, 1 / lft) if s else (.75, i / max(1, rgt), .25, 1 / max(1, rgt)) for s, c in ((1, lft), (0, rgt)) for i in range(c)]
    else:
        raise Bad("layout is grid, columns, rows, main-left, main-top or centre-focus")
    lay(hs, b, area(hs[0], monitor), max(0, gap))
    return f"{k}: " + ", ".join(nm(h)[:28] for h in hs)


@cap("Put two windows side by side, first on the left. share is how much of the screen the left one gets, in percent.", "beside", left="jan-check-window 1", right="jan-check-window 2", _=T1, **I)
def windows_side_by_side(left: str, right: str, share: int = 50, _=None):
    a, b = find(left), find(right)
    if a == b:
        raise Bad("both names match the same window")
    s = max(20, min(80, share)) / 100
    lay([a, b], [(0, 0, s, 1), (s, 0, 1 - s, 1)], area(a), 0)
    return f"{nm(a)} beside {nm(b)}"


@cap("Stack all windows on a screen in a staircase so every title bar can be seen.", "stacked", _=T1, **I)
def windows_cascade(monitor: int = 0, _=None):
    hs = pick("", monitor)[::-1]
    a = area(hs[0], monitor) if hs else None
    for i, h in enumerate(hs):
        put(h, a[0] + 36 * i, a[1] + 36 * i, (a[2] - a[0]) * .65, (a[3] - a[1]) * .65, True)
    return f"stacked {len(hs)} windows"


@cap("Bring back windows that ended up outside the screens, for example after a monitor was unplugged.", "window", _=T1, **I)
def windows_rescue(_=None):
    g, _c = G()
    s, moved = screens(), []
    for h in tops():
        if g.IsIconic(h):
            continue
        l, t, r, b = g.GetWindowRect(h)
        if not any(l < a[2] - 60 and r > a[0] + 60 and a[1] - 10 <= t < a[3] - 30 for a in s):
            a = s[0]
            put(h, a[0] + 60, a[1] + 60, min(r - l, a[2] - a[0] - 120), min(b - t, a[3] - a[1] - 120))
            moved.append(nm(h))
    return "brought back: " + ", ".join(moved) if moved else "every window is on a screen"


@cap("Swap what is on two monitors: all windows of one move to the other and back.", HAS, first=1, second=1, _=T1, **I)
def monitors_swap(first: int = 1, second: int = 2, _=None):
    s = screens()
    if max(first, second) > len(s):
        raise Bad(f"there {'is only one monitor' if len(s) == 1 else f'are {len(s)} monitors'}")
    a = [(h, second) for h in pick("", first)]
    b = [(h, first) for h in pick("", second)] if first != second else []
    for h, m in a + b:
        window_to_monitor(str(G()[0].GetWindowText(h)), str(m))
    return f"moved {len(a) + len(b)} windows"


@cap("Which windows have stopped answering, and which program each belongs to.", HAS, _=T1)
def windows_not_answering(_=None):
    r = [h for h in tops() if ctypes.windll.user32.IsHungAppWindow(h)]
    return "\n".join(f"{nm(h)} ({(exe_of(h) and exe_of(h).name()) or '?'})" for h in r) or "every window is answering"


@cap("A list of open windows grouped by monitor, front one first.", "monitor 1", _=T1)
def windows_by_monitor(_=None):
    g, _c = G()
    o = []
    for i, a in enumerate(screens(), 1):
        r = [h for h in tops() if not g.IsIconic(h) and area(h) == a]
        o += [f"monitor {i} ({a[2] - a[0]} x {a[3] - a[1]})"] + [f"  {nm(h)}" for h in r]
    m = [h for h in tops() if g.IsIconic(h)]
    return "\n".join(o + (["minimised"] + [f"  {nm(h)}" for h in m] if m else []))


def _picture(h, w, k):
    """The window drawn by itself into memory. Plain GDI calls: loading pywin32's win32ui
    while other threads run crashes the whole program."""
    from PIL import Image
    H, i, U = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint
    u, d = ctypes.WinDLL("user32"), ctypes.WinDLL("gdi32")
    for f, a, r in ((u.GetWindowDC, (H,), H), (u.ReleaseDC, (H, H), i), (u.PrintWindow, (H, H, U), i), (d.CreateCompatibleDC, (H,), H),
                    (d.CreateCompatibleBitmap, (H, i, i), H), (d.SelectObject, (H, H), H), (d.DeleteObject, (H,), i), (d.DeleteDC, (H,), i),
                    (d.GetDIBits, (H, H, U, U, H, H, U), i)):
        f.argtypes, f.restype = a, r
    dc = u.GetWindowDC(h)
    if not dc:
        raise Bad("Windows would not give a picture of that window")
    m = d.CreateCompatibleDC(dc)
    b = d.CreateCompatibleBitmap(dc, w, k)
    try:
        if not b:
            raise Bad("that window is too large or has no size")
        old = d.SelectObject(m, b)
        u.PrintWindow(h, m, 2)
        d.SelectObject(m, old)
        head = (ctypes.c_int32 * 10)(40, w, -k, 1 | 32 << 16)     # top row first, 32 bits a pixel
        buf = ctypes.create_string_buffer(w * k * 4)
        if d.GetDIBits(m, b, 0, k, buf, head, 0) != k:
            raise Bad("the picture could not be read")
        return Image.frombuffer("RGB", (w, k), buf.raw, "raw", "BGRX", 0, 1)
    finally:
        d.DeleteObject(b)
        d.DeleteDC(m)
        u.ReleaseDC(h, dc)


@cap("A picture of one window only, even when other windows cover it.", lambda g: Path(g.split(" -> ")[-1]).stat().st_size > 100, window=T1, out=lambda: str(room() / "win.png"), **W)
def window_picture(window: str = "", out: str = ""):
    from .files import free
    g, c = G()
    h = find(window)
    if g.IsIconic(h):
        raise Bad(f"{nm(h)} is minimised; open it first")
    l, t, r, b = g.GetWindowRect(h)
    w, k = r - l, b - t
    im = _picture(h, w, k)
    q = free(Path(out).expanduser() if out else Path.home() / "Pictures" / f"window-{re.sub(r'[^A-Za-z0-9]+', '-', nm(h))[:30].strip('-') or 'shot'}.png")
    im.save(q)
    return f"{w} x {k} -> {q}"


@cap("All the text inside a window that Windows can read (menus, buttons, fields, lists), to copy or search.", HAS, window=T1)
def window_text(window: str = "", max_chars: int = 8000):
    from ..desktop.uia_thread import run
    try:
        return run(_window_text, find(window), max_chars, _timeout=12)
    except TimeoutError as e:
        raise Bad(str(e)) from None


def _window_text(h, max_chars):
    import uiautomation as ua
    seen, end = [], time.time() + 6
    for c, _d in ua.WalkControl(ua.ControlFromHandle(h), True, 14):
        n = (c.Name or "").strip()
        if n and (not seen or seen[-1] != n):
            seen.append(n)
        if time.time() > end or sum(map(len, seen)) > max_chars:
            break
    return "\n".join(seen)[:max_chars] or "that window shows no text Windows can read; try reading the screen instead"


# --- workspaces: the programs and places of a whole desk ---------------------------------------

def _desk():
    g, c = G()
    o = []
    for h in tops():
        p = exe_of(h)
        try:
            path = p.exe()
        except Exception:
            continue
        if not on() and p.pid == os.getpid():
            continue
        l, t, r, b = g.GetWindowRect(h)
        o.append({"title": g.GetWindowText(h), "exe": path, "box": [l, t, r - l, b - t], "state": g.GetWindowPlacement(h)[1]})
    return o


@cap("Save the whole desk under a name: which programs are open and where each window sits, so workspace_open can bring it all back later.", "saved", name="study", _=T1, **W)
def workspace_save(name: str, _=None):
    d = _desk()
    if not d:
        raise Bad("no windows are open to save")
    try:
        T.edit("workspaces", name, lambda r: None)
    except Bad:
        pass
    T.put("workspaces", name=name.strip(), windows=d)
    return f"saved {name}: " + ", ".join(sorted({Path(x['exe']).stem for x in d}))


@cap("The desks you have saved with workspace_save, and what is in each.", HAS)
def workspace_list():
    return "\n".join(f"{r['name']}: " + ", ".join(sorted({Path(x['exe']).stem for x in r['windows']})) for r in T.rows("workspaces")) or "no desks saved yet"


@cap("Open a saved desk: starts what is not running and puts every window back in its place.", "desk", name="study", _=lambda: workspace_save("study"), _tier="exec")
def workspace_open(name: str, _=None):
    r = next((x for x in T.rows("workspaces") if name.lower() in x["name"].lower()), None)
    if not r:
        raise Bad(f"there is no saved desk called {name}")
    g, c = G()
    start, used, placed, gone = [], set(), 0, []

    def match(w):
        same = [h for h in tops() if h not in used and (exe_of(h) and _exe(h).lower() == w["exe"].lower())]
        return next((h for h in same if g.GetWindowText(h) == w["title"]), same[0] if same else None)

    def _exe(h):
        try:
            return exe_of(h).exe()
        except Exception:
            return ""
    left = []
    for w in r["windows"]:
        h = match(w)
        if h:
            used.add(h)
            left.append((w, h))
        elif not on() and Path(w["exe"]).exists():
            if w["exe"] not in start:
                start.append(w["exe"])
                subprocess.Popen([w["exe"]], cwd=str(Path(w["exe"]).parent), creationflags=0x00000008)
            left.append((w, None))
        else:
            gone.append(Path(w["exe"]).stem)
    end = time.time() + (12 if start else 0)
    while any(h is None for _w, h in left) and time.time() < end:
        time.sleep(.5)
        for i, (w, h) in enumerate(left):
            if h is None and (h := match(w)):
                used.add(h)
                left[i] = (w, h)
    for w, h in left:
        if h:
            try:
                put(h, *w["box"])
                if w["state"] == c.SW_SHOWMAXIMIZED and not on():
                    g.ShowWindow(h, c.SW_MAXIMIZE)
                placed += 1
            except Bad:
                pass
    return f"desk {r['name']}: {placed} windows in place" + (f", started {', '.join(Path(x).stem for x in start)}" if start else "") + (f"; not found: {', '.join(gone)}" if gone else "")


@cap("Delete a saved desk.", "gone", name="study", _=lambda: workspace_save("study"), **W)
def workspace_delete(name: str, _=None):
    return f"{T.edit('workspaces', name, lambda r: None)['name']} is gone"


@cap("Restore (un-minimise) every window of one program, or of all programs.", "restored", program="", _=T1, **I)
def windows_restore_all(program: str = "", _=None):
    g, c = G()
    r = [h for h in tops() if g.IsIconic(h) and program.lower() in ((exe_of(h) and exe_of(h).name() or "") + nm(h)).lower()]
    for h in r:
        g.ShowWindow(h, c.SW_SHOWNOACTIVATE)
    return f"restored {len(r)} windows"


@cap("Show the next window of the same program as the one in front (like Alt+` on a Mac).", HAS, _=T1, **I)
def next_window_same_app(_=None):
    g, _c = G()
    h = find()
    p = exe_of(h)
    r = [x for x in tops() if x != h and p and exe_of(x) and exe_of(x).name() == p.name()]
    if not r:
        return f"{nm(h)} is the only window of that program"
    if not on():
        ctypes.windll.user32.SwitchToThisWindow(r[-1], True)
    return f"now in front: {nm(r[-1])}"


@cap("Make every other window see-through while you work in one (dim others). state off makes them solid again.", "windows", state="off", _=T1, **I)
def dim_other_windows(state: str = "on", window: str = "", _=None):
    g, c = G()
    h, n = find(window), 0
    for x in tops():
        if x == h or g.IsIconic(x):
            continue
        style(x, c.WS_EX_LAYERED)
        try:
            g.SetLayeredWindowAttributes(x, 0, 255 if state == "off" else 90, c.LWA_ALPHA)
            n += 1
        except Exception:
            pass
    return f"{n} windows are " + ("solid again" if state == "off" else f"dimmed; {nm(h)} stays clear")
