"""Monitors and windows: where things actually are.

A multi-monitor desktop breaks the naive "screenshot the screen" assumption in
two ways, both of which this machine demonstrates:

1. **The virtual desktop is a bounding box, not the screens.** Three 1920x1080
   monitors arranged in an L occupy 3840x2160 of bounding box, but a quarter of
   that rectangle is empty space no monitor covers. Capturing it wastes a
   quarter of every image on black.

2. **Downscaling destroys the detail that matters.** A 3840-wide capture
   squeezed to a 1280px model input leaves each monitor at ~640px, which is not
   enough to read a product card, a button label or a price. Capturing ONE
   monitor at a time keeps it at 1280 for that screen -- three times the detail
   where it counts.

So the rule is: find which monitor the thing is on, then look at that monitor.
`find_window` locates an app anywhere across all screens, and the caller
captures only the region that matters.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass

user32 = ctypes.WinDLL("user32", use_last_error=True)

MONITOR_DEFAULTTONEAREST = 2


class MONITORINFOEXW(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("rcMonitor", wintypes.RECT),
                ("rcWork", wintypes.RECT), ("dwFlags", wintypes.DWORD),
                ("szDevice", wintypes.WCHAR * 32)]


@dataclass
class Monitor:
    index: int
    handle: int
    name: str
    primary: bool
    left: int
    top: int
    right: int
    bottom: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def region(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, self.width, self.height)

    def contains(self, x: int, y: int) -> bool:
        return self.left <= x < self.right and self.top <= y < self.bottom

    def describe(self) -> str:
        tag = " (primary)" if self.primary else ""
        return (f"[{self.index}] {self.width}x{self.height} at "
                f"({self.left},{self.top}){tag}")


@dataclass
class Window:
    hwnd: int
    title: str
    pid: int
    exe: str
    left: int
    top: int
    right: int
    bottom: int
    monitor: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top

    @property
    def region(self) -> tuple[int, int, int, int]:
        return (self.left, self.top, max(self.width, 1), max(self.height, 1))

    def describe(self) -> str:
        return (f"{self.title[:58]!r} [{self.exe}] on monitor {self.monitor} "
                f"at ({self.left},{self.top}) {self.width}x{self.height}")


def _dpi() -> None:
    from .screen import ensure_dpi_aware
    ensure_dpi_aware()


def monitors() -> list[Monitor]:
    _dpi()
    out: list[Monitor] = []
    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HMONITOR, wintypes.HDC,
                              ctypes.POINTER(wintypes.RECT), wintypes.LPARAM)

    def cb(h, hdc, lprc, lp):
        mi = MONITORINFOEXW()
        mi.cbSize = ctypes.sizeof(MONITORINFOEXW)
        if user32.GetMonitorInfoW(h, ctypes.byref(mi)):
            r = mi.rcMonitor
            out.append(Monitor(index=len(out), handle=int(h), name=mi.szDevice,
                               primary=bool(mi.dwFlags & 1), left=r.left, top=r.top,
                               right=r.right, bottom=r.bottom))
        return True

    user32.EnumDisplayMonitors(None, None, proc(cb), 0)
    # Primary first, then left-to-right, top-to-bottom: a stable, human order.
    out.sort(key=lambda m: (not m.primary, m.top, m.left))
    for i, m in enumerate(out):
        m.index = i
    return out


def monitor_of_point(x: int, y: int) -> int:
    for m in monitors():
        if m.contains(x, y):
            return m.index
    return 0


def _exe_of(pid: int) -> str:
    PROCESS_QUERY_LIMITED = 0x1000
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED, False, pid)
    if not h:
        return ""
    try:
        buf = ctypes.create_unicode_buffer(512)
        size = wintypes.DWORD(512)
        if k32.QueryFullProcessImageNameW(h, 0, buf, ctypes.byref(size)):
            return buf.value.rsplit("\\", 1)[-1]
    finally:
        k32.CloseHandle(h)
    return ""


def windows(min_size: int = 180, include_all: bool = False) -> list[Window]:
    """Every real, visible, on-screen window, with the monitor it sits on.

    Filters out the invisible scaffolding every Windows session carries --
    zero-size helpers, cloaked UWP shells, tool windows -- which otherwise
    swamp the list and make it useless to a model.
    """
    _dpi()
    mons = monitors()
    found: list[Window] = []

    def mon_index(l, t, r, b) -> int:
        cx, cy = (l + r) // 2, (t + b) // 2
        for m in mons:
            if m.contains(cx, cy):
                return m.index
        return 0

    proc = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    def cb(hwnd, lparam):
        if not user32.IsWindowVisible(hwnd):
            return True
        n = user32.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(hwnd, buf, n + 1)
        title = buf.value.strip()
        if not title:
            return True

        # Cloaked windows (UWP shells kept alive off-screen) report a rect but
        # are not actually on screen.
        cloaked = ctypes.c_int(0)
        try:
            ctypes.WinDLL("dwmapi").DwmGetWindowAttribute(
                hwnd, 14, ctypes.byref(cloaked), ctypes.sizeof(cloaked))
            if cloaked.value:
                return True
        except Exception:
            pass

        r = wintypes.RECT()
        user32.GetWindowRect(hwnd, ctypes.byref(r))
        w, h = r.right - r.left, r.bottom - r.top
        if not include_all and (w < min_size or h < min_size):
            return True

        pid = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        found.append(Window(hwnd=int(hwnd), title=title, pid=int(pid.value),
                            exe=_exe_of(int(pid.value)), left=r.left, top=r.top,
                            right=r.right, bottom=r.bottom,
                            monitor=mon_index(r.left, r.top, r.right, r.bottom)))
        return True

    user32.EnumWindows(proc(cb), 0)
    return found


def find_window(query: str) -> Window | None:
    """Find a window by title or executable, anywhere across all monitors."""
    q = query.strip().strip("'\"\u2018\u2019\u201c\u201d").strip().lower().removesuffix(".exe")
    if not q:
        return None
    # A minimised window is a tiny one far outside: only looked at when no open one fits.
    return _among(windows(), q) or _among(windows(include_all=True), q)


def _among(wins: list[Window], q: str) -> Window | None:
    # exact title, then title substring, then executable name
    for w in wins:
        if w.title.lower() == q:
            return w
    hits = [w for w in wins if q in w.title.lower()]
    if hits:
        return max(hits, key=lambda w: w.width * w.height)
    hits = [w for w in wins if q in w.exe.lower().removesuffix(".exe")]
    if hits:
        return max(hits, key=lambda w: w.width * w.height)
    return None


def focus(hwnd: int) -> bool:
    """Bring a window to the front and make it the active one.

    SetForegroundWindow is refused for a process that does not own the
    foreground, which is why naive automation silently fails. Attaching to the
    foreground thread's input queue first is the documented way round it.
    """
    _dpi()
    try:
        if user32.IsIconic(hwnd):
            user32.ShowWindow(hwnd, 9)            # SW_RESTORE
        fg = user32.GetForegroundWindow()
        if fg == hwnd:
            return True
        cur = ctypes.windll.kernel32.GetCurrentThreadId()
        other = user32.GetWindowThreadProcessId(fg, None)
        attached = bool(user32.AttachThreadInput(cur, other, True)) if other else False
        try:
            user32.BringWindowToTop(hwnd)
            user32.SetForegroundWindow(hwnd)
            user32.SetActiveWindow(hwnd)
        finally:
            if attached:
                user32.AttachThreadInput(cur, other, False)
        return user32.GetForegroundWindow() == hwnd
    except Exception:
        return False
