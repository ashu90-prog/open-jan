"""Working beside the owner: Jan's own screen, and one mouse shared politely.

Windows has one pointer and one keyboard focus. So:

* What Jan opens goes to **its screen** (the laptop's own panel unless the
  settings say otherwise), without taking the focus from what the owner is doing.
* Buttons, fields and scrolling go through UI Automation (tier2_uia), which
  needs neither the pointer nor the focus.
* When only real input will do, Jan **borrows** the mouse: a big message shows
  on every screen, Jan waits until the owner's hands are off, does the input,
  then puts the pointer and the window in front back where they were. The moment
  the owner touches anything, Jan lets go and waits again. Esc cancels.

Every real input passes `need()`, called from input_win, so no tool can forget.
"""
from __future__ import annotations

import contextlib
import contextvars
import ctypes
import os
import re
import threading
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
user32.WindowFromPoint.argtypes, user32.WindowFromPoint.restype = [wintypes.POINT], wintypes.HWND
user32.GetAncestor.argtypes, user32.GetAncestor.restype = [wintypes.HWND, wintypes.UINT], wintypes.HWND
user32.GetForegroundWindow.restype = wintypes.HWND
user32.SetWindowPos.argtypes = [wintypes.HWND, wintypes.HWND, *[ctypes.c_int] * 4, wintypes.UINT]
user32.GetWindowLongW.argtypes = [wintypes.HWND, ctypes.c_int]
user32.IsWindow.argtypes = user32.IsIconic.argtypes = user32.IsZoomed.argtypes = user32.IsWindowVisible.argtypes = [wintypes.HWND]
user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
user32.GetWindowThreadProcessId.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.DWORD)]
kernel32.GetTickCount.restype = wintypes.DWORD

HANDS_OFF_MS = 700        # still for this long = the owner is not using them
WARN_S = 0.30             # the message is up this long before the pointer moves
PATIENCE_S = 25.0         # how long to wait for the owner's hands
LINGER_S = 1.2            # kept between inputs that follow each other
JITTER_PX = 12            # a nudged desk is not a hand


class InUse(RuntimeError):
    """The owner kept using the mouse, or pressed Esc."""


class _Cfg:
    beside, screen, away = True, "laptop", False


def configure(cfg) -> None:
    _Cfg.beside = bool(cfg.get("desktop.beside", True))
    _Cfg.screen = str(cfg.get("desktop.jan_screen", "laptop"))
    _Cfg.away = bool(cfg.get("desktop.away", False))


# -- whose turn it is ---------------------------------------------------
class Work:
    """What Jan is working on in this turn."""
    hwnd = 0
    stopped = False


_work: contextvars.ContextVar[Work | None] = contextvars.ContextVar("jan_work", default=None)
_direct: contextvars.ContextVar[bool] = contextvars.ContextVar("jan_direct", default=False)


def begin() -> Work:
    """A new request: nothing is being worked on yet."""
    w = Work()
    _work.set(w)
    return w


def working() -> int:
    """The window Jan opened or chose in this turn, if it still exists."""
    w = _work.get()
    return w.hwnd if w and w.hwnd and user32.IsWindow(w.hwnd) else 0


def work_on(hwnd: int) -> None:
    w = _work.get()
    if w is None:
        w = begin()
    w.hwnd = int(hwnd or 0)


def turn_to_work() -> None:
    """A typed "press enter" in Jan's own window is meant for the window behind it; and Jan's own keys go to its work."""
    if _direct.get():
        h = target_window()
        if is_jan(front()) and h and not is_jan(h):
            _give_back(h)
            time.sleep(0.05)
    else:
        need()
        if h := working():
            from .reflex import aim
            aim(h)


def target_window() -> int:
    """The window a request without an app name is about: Jan's work, else the one in front (never Jan's own)."""
    h = working() or front()
    if h and is_jan(h):
        from .monitors import windows
        h = next((w.hwnd for w in windows() if w.pid != os.getpid()), h)
    return h


@contextlib.contextmanager
def direct():
    """The owner typed this very command ("press enter"): act at once, where they are."""
    t = _direct.set(True)
    try:
        yield
    finally:
        _direct.reset(t)


def sharing() -> bool:
    return _Cfg.beside and not _Cfg.away


# -- Jan's screen -------------------------------------------------------
class _Luid(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.LONG)]


class _Rat(ctypes.Structure):
    _fields_ = [("n", wintypes.UINT), ("d", wintypes.UINT)]


class _Path(ctypes.Structure):          # DISPLAYCONFIG_PATH_INFO
    _fields_ = [("sAdapter", _Luid), ("sId", wintypes.UINT), ("sMode", wintypes.UINT), ("sStatus", wintypes.UINT),
                ("tAdapter", _Luid), ("tId", wintypes.UINT), ("tMode", wintypes.UINT), ("tech", ctypes.c_uint),
                ("rotation", wintypes.UINT), ("scaling", wintypes.UINT), ("rate", _Rat), ("scan", wintypes.UINT),
                ("available", wintypes.BOOL), ("tStatus", wintypes.UINT), ("flags", wintypes.UINT)]


class _Mode(ctypes.Structure):          # DISPLAYCONFIG_MODE_INFO, contents not needed
    _fields_ = [("raw", ctypes.c_ulonglong * 8)]


class _SourceName(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("size", wintypes.UINT), ("adapter", _Luid), ("id", wintypes.UINT),
                ("name", wintypes.WCHAR * 32)]


INTERNAL = {0x80000000, 6, 11, 13}      # built in, LVDS, embedded DisplayPort, embedded UDI


def laptop_device() -> str:
    r"""\\.\DISPLAYn of the laptop's own panel, or "" when there is none (or its lid is shut)."""
    try:
        p, m = wintypes.UINT(), wintypes.UINT()
        if user32.GetDisplayConfigBufferSizes(2, ctypes.byref(p), ctypes.byref(m)):
            return ""
        paths, modes = (_Path * p.value)(), (_Mode * m.value)()
        if user32.QueryDisplayConfig(2, ctypes.byref(p), paths, ctypes.byref(m), modes, None):
            return ""
        for x in paths[:p.value]:
            if x.tech in INTERNAL:
                s = _SourceName(type=1, size=ctypes.sizeof(_SourceName), adapter=x.sAdapter, id=x.sId)
                if not user32.DisplayConfigGetDeviceInfo(ctypes.byref(s)):
                    return s.name
    except (OSError, AttributeError, ValueError):
        pass
    return ""


def jan_screen():
    """The Monitor Jan works on, or None when it has none to itself."""
    from .monitors import monitors
    if not _Cfg.beside or _Cfg.screen == "off":
        return None
    ms = monitors()
    if len(ms) < 2:
        return None
    want = laptop_device() if _Cfg.screen == "laptop" else _Cfg.screen
    return next((m for m in ms if want and want in (m.name, str(m.index))), None)


def work_area(mon) -> tuple[int, int, int, int]:
    from .monitors import MONITORINFOEXW
    mi = MONITORINFOEXW()
    mi.cbSize = ctypes.sizeof(mi)
    if user32.GetMonitorInfoW(wintypes.HMONITOR(mon.handle), ctypes.byref(mi)):
        r = mi.rcWork
        return r.left, r.top, r.right - r.left, r.bottom - r.top
    return mon.region


def _rect(h) -> tuple[int, int, int, int]:
    r = wintypes.RECT()
    user32.GetWindowRect(h, ctypes.byref(r))
    return r.left, r.top, r.right, r.bottom


def root(h) -> int:
    return int(user32.GetAncestor(h, 2) or h or 0)


def front() -> int:
    return int(user32.GetForegroundWindow() or 0)


def pid_of(h) -> int:
    p = wintypes.DWORD()
    user32.GetWindowThreadProcessId(h, ctypes.byref(p))
    return p.value


def is_jan(h) -> bool:
    return bool(h) and pid_of(h) == os.getpid()


NOZORDER, NOACTIVATE, NOMOVE, NOSIZE = 0x4, 0x10, 0x2, 0x1


def place(hwnd: int, mon=None) -> bool:
    """Put a window on a screen without giving it the focus: filling it, or centred if it has a fixed size."""
    mon = mon or jan_screen()
    if mon is None or not user32.IsWindow(hwnd):
        return False
    x, y, w, h = work_area(mon)
    if user32.IsIconic(hwnd) or user32.IsZoomed(hwnd):
        user32.ShowWindow(hwnd, 4)                       # restore, do not activate
    if user32.GetWindowLongW(hwnd, -16) & 0x40000:       # can be resized
        user32.SetWindowPos(hwnd, None, x, y, w, h, NOACTIVATE)
    else:
        l, t, r, b = _rect(hwnd)
        user32.SetWindowPos(hwnd, None, x + max(0, (w - r + l) // 2), y + max(0, (h - b + t) // 2), 0, 0, NOACTIVATE | NOSIZE)
    return True


def covered(hwnd: int) -> bool:
    """Is another window over it (or is it minimised)? Pictures and real clicks would hit that one."""
    if user32.IsIconic(hwnd):
        return True
    l, t, r, b = _rect(hwnd)
    for fx, fy in ((.5, .5), (.2, .2), (.8, .2), (.2, .8), (.8, .8)):
        if root(user32.WindowFromPoint(wintypes.POINT(int(l + (r - l) * fx), int(t + (b - t) * fy)))) != hwnd:
            return True
    return False


def reveal(hwnd: int) -> bool:
    """Make a window fully visible. Beside the owner that means on Jan's screen, and without the focus."""
    from . import monitors as mon
    if not sharing() or _direct.get():
        ok = mon.focus(hwnd)
        end = time.time() + 0.3
        while front() != hwnd and time.time() < end:
            time.sleep(0.01)
        time.sleep(0.03)
        return ok
    work_on(hwnd)
    if not covered(hwnd):
        return True
    m = jan_screen()
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 4)
    if m is not None:
        l, t, r, b = _rect(hwnd)
        if not m.contains((l + r) // 2, (t + b) // 2):
            place(hwnd, m)
    for after in (-1, -2):                               # to the top, but not to stay there
        user32.SetWindowPos(hwnd, wintypes.HWND(after), 0, 0, 0, 0, NOACTIVATE | NOMOVE | NOSIZE)
    time.sleep(0.06)
    return True


# -- opening things -----------------------------------------------------
def _tops() -> dict[int, int]:
    """Visible top-level windows of a real size -> process."""
    out: dict[int, int] = {}

    def cb(h, _):
        if user32.IsWindowVisible(h) and not user32.GetWindowLongW(h, -20) & 0x80:    # not a tool window
            l, t, r, b = _rect(h)
            if r - l > 120 and b - t > 80 or user32.IsIconic(h):
                out[int(h)] = pid_of(h)
        return True
    user32.EnumWindows(_ENUM(cb), 0)
    return out


_ENUM = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)


class Opening:
    """Watches for the window something just launched, and puts it where it belongs."""

    def __init__(self, names=(), here: bool = False):
        from .monitors import monitors
        from .input_win import cursor_pos
        self.names = [n.lower() for n in names if len(n) > 1]
        self.before, self.was, self.t0 = _tops(), front(), time.time()
        self.screen = next((m for m in monitors() if m.contains(*cursor_pos())), None) if here else jan_screen()
        self.keep = not here and sharing() and self.was and not is_jan(self.was)
        self.hwnd, self._got, self.pids = 0, threading.Event(), set()
        self.work = _work.get()

    def started(self, pid: int = 0) -> "Opening":
        if pid:
            self.pids.add(pid)
        threading.Thread(target=self._watch, daemon=True, name="opening").start()
        return self

    def into(self, hwnd: int) -> "Opening":
        """A new tab in a window that is already there: nothing to wait for or to move."""
        self.hwnd = hwnd
        if self.work is not None:
            self.work.hwnd = hwnd
        self._got.set()

        def back():
            end = time.time() + 2.5
            while self.keep and time.time() < end:
                if front() == hwnd != self.was and mouse.idle_ms() > 120:
                    return _give_back(self.was)
                time.sleep(0.02)
        threading.Thread(target=back, daemon=True, name="tab").start()
        return self

    def wait(self, timeout: float = 6.0) -> int:
        self._got.wait(timeout)
        return self.hwnd

    def _named(self, h: int, pid: int) -> bool:
        from .monitors import _exe_of
        buf = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(wintypes.HWND(h), buf, 200)
        text = f"{_exe_of(pid)} {buf.value}".lower()
        return any(n in text for n in self.names)

    def _mine(self, h: int, pid: int) -> bool:
        if pid in self.pids or self._named(h, pid):
            return True
        buf = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(wintypes.HWND(h), buf, 200)
        # Unnamed, but new while the owner's hands were off: it is what was launched.
        return bool(buf.value) and time.time() - self.t0 < 4 and mouse.idle_ms() > (time.time() - self.t0) * 1000 - 50

    def _watch(self) -> None:
        moved: dict[int, float] = {}
        end = self.t0 + 9
        while time.time() < end:
            for h, pid in _tops().items():
                if h in self.before or h in moved or not self._mine(h, pid):
                    continue
                moved[h] = time.time()
                if self.screen is not None:
                    place(h, self.screen)
                if not self.hwnd:
                    self.hwnd = h
                    if self.work is not None:
                        self.work.hwnd = h
                    end = min(end, time.time() + 3.5)      # its dialogs and real window follow a splash
                self._got.set()
            if not self.hwnd and time.time() - self.t0 > 1.2 and self.names:
                # Already open, and it only showed itself again.
                f = front()
                old = [h for h, pid in self.before.items() if user32.IsWindow(h) and self._named(h, pid)]
                if old:
                    self.hwnd = f if f in old else old[0]
                    if self.work is not None:
                        self.work.hwnd = self.hwnd
                    if self.keep and f == self.hwnd != self.was:
                        _give_back(self.was)
                    self._got.set()
                    return
            for h, at in moved.items():
                # Some programs put themselves back where they were last time.
                if self.screen is not None and at and time.time() - at > 0.5 and user32.IsWindow(h):
                    l, t, r, b = _rect(h)
                    if not self.screen.contains((l + r) // 2, (t + b) // 2):
                        place(h, self.screen)
                    moved[h] = 0
            if self.keep and front() in moved and user32.IsWindow(self.was):
                _give_back(self.was)
            time.sleep(0.02)


def browser_window(exe: str, screen=None) -> int:
    """The window of this browser to use: the one on Jan's screen, else the one used last."""
    from .monitors import _exe_of
    stem = exe.lower()
    found = []
    for h, pid in _tops().items():                       # topmost first
        l, t, r, b = _rect(h)
        buf = ctypes.create_unicode_buffer(200)
        user32.GetWindowTextW(wintypes.HWND(h), buf, 200)
        if (_exe_of(pid) or "").lower().startswith(stem) and buf.value and (user32.IsIconic(wintypes.HWND(h)) or r - l > 300 and b - t > 200) \
                and not re.search(r"(?i)\b(?:inprivate|incognito|private browsing)\b|\(private\)", buf.value):
            found.append((h, screen is not None and screen.contains((l + r) // 2, (t + b) // 2)))
    return next((h for h, here in found if here), found[0][0] if found else 0)


def _give_back(hwnd: int) -> None:
    from .monitors import focus
    if hwnd and user32.IsWindow(hwnd) and front() != hwnd:
        focus(hwnd)


@contextlib.contextmanager
def quietly(target: int = 0):
    """Around a UI Automation action: if the app grabs the focus because of it, the owner gets it back."""
    was = front()
    yield
    if not sharing() or _direct.get() or not was or was == target or is_jan(was):
        return

    def watch():
        end = time.time() + 0.6
        while time.time() < end:
            f = front()
            if f != was and (f == target or pid_of(f) == pid_of(target)) and mouse.idle_ms() > 120:
                return _give_back(was)
            time.sleep(0.02)
    threading.Thread(target=watch, daemon=True).start()


# -- waiting exactly as long as needed ----------------------------------
def _glance(rect) -> bytes:
    """A 64x36 picture of part of the screen: enough to tell whether anything moved."""
    gdi = ctypes.WinDLL("gdi32")
    H = wintypes.HANDLE
    for f in (gdi.CreateCompatibleDC, gdi.CreateCompatibleBitmap, gdi.SelectObject):
        f.restype = H
    user32.GetDC.restype = H
    l, t, r, b = rect
    sdc = user32.GetDC(None)
    dc = gdi.CreateCompatibleDC(H(sdc))
    bmp = gdi.CreateCompatibleBitmap(H(sdc), 64, 36)
    old = gdi.SelectObject(H(dc), H(bmp))
    gdi.SetStretchBltMode(H(dc), 3)
    gdi.StretchBlt(H(dc), 0, 0, 64, 36, H(sdc), l, t, max(1, r - l), max(1, b - t), 0xCC0020)
    buf = ctypes.create_string_buffer(64 * 36 * 4)
    gdi.GetBitmapBits(H(bmp), len(buf), buf)
    gdi.SelectObject(H(dc), H(old))
    gdi.DeleteObject(H(bmp))
    gdi.DeleteDC(H(dc))
    user32.ReleaseDC(None, H(sdc))
    return buf.raw


def look(hwnd: int = 0) -> bytes:
    h = hwnd or target_window()
    try:
        return _glance(_rect(h)) if h else b""
    except (OSError, ctypes.ArgumentError):
        return b""


def settle(before: bytes, hwnd: int = 0, most: float = 0.9, react: float = 0.25) -> bool:
    """Wait until the window has reacted and stopped moving. True = it changed. Never longer than `most`."""
    t0, last, still, changed = time.time(), before, 0, False
    while time.time() - t0 < most:
        time.sleep(0.03)
        now = look(hwnd)
        if now != before:
            changed = True
        still = still + 1 if now == last else 0
        last = now
        if changed and still >= 2 or not changed and time.time() - t0 > react:
            break
    return changed


# -- one mouse, two users -----------------------------------------------
class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


class Mouse:
    def __init__(self):
        self._lock = threading.RLock()
        self._own_until = 0          # system ticks up to which input was Jan's
        self._theirs = 0             # tick of the owner's last input
        self._spot: tuple[int, int] | None = None      # where Jan left the pointer
        self.held, self._used = False, 0.0
        self._cursor, self._front, self._target = (0, 0), 0, 0
        self._work: Work | None = None

    # who touched it last
    def _tick(self) -> int:
        i = _LastInput(cbSize=ctypes.sizeof(_LastInput))
        user32.GetLastInputInfo(ctypes.byref(i))
        return i.dwTime

    def _look(self) -> None:
        t = self._tick()
        if t > self._own_until:
            if self.held and self._spot:
                from .input_win import cursor_pos
                x, y = cursor_pos()
                off = max(abs(x - self._spot[0]), abs(y - self._spot[1]))
                if 0 < off <= JITTER_PX:
                    self._own_until = t
                    return
            self._theirs = max(self._theirs, t)

    def idle_ms(self) -> int:
        """How long the owner has left mouse and keyboard alone."""
        self._look()
        return max(0, kernel32.GetTickCount() - self._theirs) if self._theirs else 60_000

    def sent(self) -> None:
        """Called after each real input: what Windows counts now is Jan's."""
        from .input_win import cursor_pos
        self._own_until = max(self._own_until, kernel32.GetTickCount() + 16, self._tick())
        self._spot, self._used = cursor_pos(), time.time()

    def _wait_for_hands(self) -> None:
        from .input_win import key_is_down
        big.show("Jan needs the mouse", "Let go of the mouse and keyboard for a moment.  Esc = not now")
        end = time.time() + PATIENCE_S
        while self.idle_ms() < HANDS_OFF_MS:
            if key_is_down("esc") or time.time() > end:
                esc = time.time() <= end
                big.hide()
                w = _work.get()
                if w and esc:
                    w.stopped = True
                raise InUse("you said not now (Esc)" if esc else
                            "you were using the mouse the whole time, so I did not take it. Ask again when your hands are free")
            time.sleep(0.03)

    def need(self, point: tuple[int, int] | None = None) -> None:
        """Before any real input. Returns when Jan may use the mouse and keyboard."""
        if _direct.get() or not sharing():
            return
        with self._lock:
            w = _work.get()
            if w and w.stopped:
                raise InUse("you said not now (Esc)")
            self._look()
            target = root(user32.WindowFromPoint(wintypes.POINT(*point))) if point else (working() or self._target)
            if self.held:
                if self._theirs <= self._taken:
                    if not point and target and front() != target:
                        _give_back(target)
                    self._used = time.time()
                    self._target = target or self._target
                    return
                self._let_go(back=False)               # they want it: hands off at once
            # Hands already off: only the warning. Otherwise wait for them.
            if self.idle_ms() < HANDS_OFF_MS:
                self._wait_for_hands()
            big.show("Jan is using the mouse", "Hands off for a moment.  Esc = stop")
            time.sleep(WARN_S)
            if self.idle_ms() < WARN_S * 1000:
                self._wait_for_hands()
                big.show("Jan is using the mouse", "Hands off for a moment.  Esc = stop")
            from .input_win import cursor_pos
            self._cursor, self._front = cursor_pos(), front()
            self._spot, self._taken = self._cursor, max(self._theirs, self._own_until)
            self.held, self._used, self._target, self._work = True, time.time(), target, w
            if not point and target and front() != target:
                _give_back(target)                     # "back" to the window being worked on
                time.sleep(0.03)
            threading.Thread(target=self._watch, daemon=True, name="mouse").start()

    _taken = 0

    def _watch(self) -> None:
        while self.held:
            time.sleep(0.05)
            if not self._lock.acquire(timeout=0.02):
                continue
            try:
                if not self.held:
                    return
                self._look()
                if self._theirs > self._taken:
                    from .input_win import key_is_down
                    if key_is_down("esc") and self._work:
                        self._work.stopped = True
                    self._let_go(back=False)
                elif time.time() - self._used > LINGER_S:
                    self._let_go()
            finally:
                self._lock.release()

    def _let_go(self, back: bool = True) -> None:
        self.held = False
        big.hide()
        if back:
            from .input_win import _move_raw
            _move_raw(*self._cursor)
            self.sent()
        # If they clicked into another window themselves, that is where they want to be.
        if front() in (self._target, 0) or back:
            _give_back(self._front)

    def done(self) -> None:
        """The job is finished: give everything back now rather than in a moment."""
        with self._lock:
            if self.held:
                time.sleep(0.05)
                self._let_go()


mouse = Mouse()
need, done = mouse.need, mouse.done


# -- the big message ----------------------------------------------------
class Big:
    """One click-through banner on every screen. Its own thread and window; nothing exists until it is needed."""

    def __init__(self):
        self._hwnds: list[int] = []
        self._text = ("", "")
        self._lock = threading.Lock()
        self._ready = threading.Event()
        self._thread: threading.Thread | None = None

    def show(self, title: str, sub: str = "") -> None:
        with self._lock:
            self._text = (title, sub)
            if self._thread is None or not self._thread.is_alive():
                self._ready.clear()
                self._thread = threading.Thread(target=self._run, daemon=True, name="message")
                self._thread.start()
            self._ready.wait(1)
            for h in self._hwnds:
                user32.PostMessageW(wintypes.HWND(h), 0x8001, 1, 0)

    def hide(self) -> None:
        for h in self._hwnds:
            user32.PostMessageW(wintypes.HWND(h), 0x8001, 0, 0)

    @property
    def visible(self) -> bool:
        return any(user32.IsWindowVisible(h) for h in self._hwnds)

    def _run(self) -> None:
        from .monitors import monitors
        gdi = ctypes.WinDLL("gdi32")
        for f, a, r in ((gdi.CreateFontW, [ctypes.c_int] * 5 + [wintypes.DWORD] * 8 + [wintypes.LPCWSTR], wintypes.HANDLE),
                        (gdi.CreateSolidBrush, [wintypes.DWORD], wintypes.HANDLE), (gdi.SelectObject, [wintypes.HDC, wintypes.HANDLE], wintypes.HANDLE),
                        (gdi.SetBkMode, [wintypes.HDC, ctypes.c_int], ctypes.c_int), (gdi.SetTextColor, [wintypes.HDC, wintypes.DWORD], wintypes.DWORD),
                        (gdi.CreateRoundRectRgn, [ctypes.c_int] * 6, wintypes.HANDLE)):
            f.argtypes, f.restype = a, r
        proto = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
        u = ctypes.WinDLL("user32")          # its own prototypes: another module sets others on the shared one
        u.DefWindowProcW.argtypes, u.DefWindowProcW.restype = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM], ctypes.c_ssize_t
        u.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR, wintypes.DWORD, *[ctypes.c_int] * 4,
                                      wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
        u.CreateWindowExW.restype = wintypes.HWND
        for n in ("ShowWindow", "InvalidateRect", "SetWindowPos", "SetWindowRgn", "SetLayeredWindowAttributes", "FillRect", "DrawTextW", "BeginPaint", "EndPaint"):
            getattr(u, n).argtypes = None
        u.BeginPaint.restype = wintypes.HDC

        class Paint(ctypes.Structure):
            _fields_ = [("hdc", wintypes.HDC), ("erase", wintypes.BOOL), ("rc", wintypes.RECT), ("a", wintypes.BOOL),
                        ("b", wintypes.BOOL), ("c", ctypes.c_byte * 32)]

        class Class(ctypes.Structure):
            _fields_ = [("style", wintypes.UINT), ("proc", proto), ("x", ctypes.c_int), ("y", ctypes.c_int), ("inst", wintypes.HINSTANCE),
                        ("icon", wintypes.HANDLE), ("cursor", wintypes.HANDLE), ("brush", wintypes.HANDLE), ("menu", wintypes.LPCWSTR), ("name", wintypes.LPCWSTR)]
        ink, bar, font1, font2 = gdi.CreateSolidBrush(0x1E1714), gdi.CreateSolidBrush(0x40B7F4), {}, {}

        def font(size, weight):
            k = (size, weight)
            if k not in font1:
                font1[k] = gdi.CreateFontW(-size, 0, 0, 0, weight, 0, 0, 0, 1, 0, 0, 5, 0, "Segoe UI")
            return font1[k]

        def proc(h, msg, w, l):
            if msg == 0x8001:
                if w:
                    u.InvalidateRect(wintypes.HWND(h), None, True)
                    u.SetWindowPos(wintypes.HWND(h), wintypes.HWND(-1), 0, 0, 0, 0, 0x53)     # on top, shown, not active
                else:
                    u.ShowWindow(wintypes.HWND(h), 0)
                return 0
            if msg == 0x000F:
                p = Paint()
                dc = u.BeginPaint(wintypes.HWND(h), ctypes.byref(p))
                r = wintypes.RECT()
                u.GetClientRect(wintypes.HWND(h), ctypes.byref(r))
                u.FillRect(wintypes.HDC(dc), ctypes.byref(r), wintypes.HANDLE(ink))
                H = r.bottom
                u.FillRect(wintypes.HDC(dc), ctypes.byref(wintypes.RECT(0, 0, max(6, H // 18), H)), wintypes.HANDLE(bar))
                gdi.SetBkMode(dc, 1)
                for text, colour, size, weight, top, bottom in (
                        (self._text[0], 0xFFFFFF, H * 34 // 100, 700, H * 10 // 100, H * 62 // 100),
                        (self._text[1], 0xD8CEC8, H * 15 // 100, 400, H * 62 // 100, H * 90 // 100)):
                    gdi.SelectObject(dc, font(size, weight))
                    gdi.SetTextColor(dc, colour)
                    u.DrawTextW(wintypes.HDC(dc), ctypes.c_wchar_p(text), -1, ctypes.byref(wintypes.RECT(H // 6, top, r.right - H // 8, bottom)), 0x25)
                u.EndPaint(wintypes.HWND(h), ctypes.byref(p))
                return 0
            return u.DefWindowProcW(h, msg, w, l)
        self._proc = proto(proc)
        inst = kernel32.GetModuleHandleW(None)
        name = f"JanMessage{threading.get_ident()}"
        cls = Class(proc=self._proc, name=name)
        u.RegisterClassW(ctypes.byref(cls))
        made = []
        self._layout = [m.region for m in monitors()]
        for x, y, w, h in self._layout:
            bw, bh = int(w * .62), int(h * .22)
            # layered, click-through, on top, no taskbar button, never active
            hw = u.CreateWindowExW(0x80000 | 0x20 | 0x8 | 0x80 | 0x8000000, name, "Jan", 0x80000000,
                                   x + (w - bw) // 2, y + int(h * .30), bw, bh, None, None, None, None)
            if hw:
                u.SetLayeredWindowAttributes(wintypes.HWND(hw), 0, 238, 2)
                u.SetWindowRgn(wintypes.HWND(hw), wintypes.HANDLE(gdi.CreateRoundRectRgn(0, 0, bw, bh, bh // 5, bh // 5)), False)
                if not os.environ.get("JAN_SHOW_MESSAGE_IN_PICTURES"):
                    u.SetWindowDisplayAffinity(wintypes.HWND(hw), 0x11)      # left out of Jan's own screenshots
                made.append(int(hw))
        self._hwnds = made
        self._ready.set()
        msg = wintypes.MSG()
        idle = time.time()
        while True:
            # Woken by a message or twice a second, so the thread can retire after a quiet minute.
            u.MsgWaitForMultipleObjects(0, None, False, 500, 0x04FF)
            while u.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
                u.TranslateMessage(ctypes.byref(msg))
                u.DispatchMessageW(ctypes.byref(msg))
                idle = time.time()
            if self.visible:
                idle = time.time()
            elif time.time() - idle > 60 or [m.region for m in monitors()] != self._layout:
                with self._lock:
                    for h in made:
                        u.DestroyWindow(wintypes.HWND(h))
                    self._hwnds = []
                    self._thread = None
                for f in font1.values():
                    gdi.DeleteObject(wintypes.HANDLE(f))
                for b in (ink, bar):
                    gdi.DeleteObject(wintypes.HANDLE(b))
                u.UnregisterClassW(name, inst)
                return


big = Big()
