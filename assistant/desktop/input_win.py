"""Windows input via SendInput, straight through ctypes.

Why not pyautogui: it carries PIL and pyscreeze, adds a global pause, and
synthesises clicks with mouse_event, which modern apps increasingly ignore.
SendInput is the documented path, has no dependency, and costs nothing resident
-- which matters because this module is imported on every desktop action.

Coordinates are absolute and normalised to 0..65535 over the *virtual* screen,
so a multi-monitor setup with a left-hand or vertically offset display is
handled correctly. That is the usual bug in hand-rolled automation.
"""

from __future__ import annotations

import ctypes
import time
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

# -- structures --------------------------------------------------------
ULONG_PTR = ctypes.c_ulonglong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_ulong


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wintypes.LONG), ("dy", wintypes.LONG), ("mouseData", wintypes.DWORD),
                ("dwFlags", wintypes.DWORD), ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wintypes.WORD), ("wScan", wintypes.WORD), ("dwFlags", wintypes.DWORD),
                ("time", wintypes.DWORD), ("dwExtraInfo", ULONG_PTR)]


class _INPUTunion(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wintypes.DWORD), ("u", _INPUTunion)]


INPUT_MOUSE, INPUT_KEYBOARD = 0, 1
MOUSEEVENTF_MOVE, MOUSEEVENTF_ABSOLUTE, MOUSEEVENTF_VIRTUALDESK = 0x0001, 0x8000, 0x4000
MOUSEEVENTF_WHEEL, MOUSEEVENTF_HWHEEL = 0x0800, 0x1000
BUTTONS = {
    "left": (0x0002, 0x0004), "right": (0x0008, 0x0010), "middle": (0x0020, 0x0040),
}
KEYEVENTF_KEYUP, KEYEVENTF_UNICODE, KEYEVENTF_EXTENDEDKEY = 0x0002, 0x0004, 0x0001

SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN = 76, 77
SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN = 78, 79

VK = {
    "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B, "escape": 0x1B, "space": 0x20,
    "backspace": 0x08, "delete": 0x2E, "del": 0x2E, "insert": 0x2D, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22, "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "shift": 0x10, "ctrl": 0x11, "control": 0x11, "alt": 0x12, "win": 0x5B, "super": 0x5B,
    "capslock": 0x14, "printscreen": 0x2C, "apps": 0x5D, "menu": 0x5D,
    "volumeup": 0xAF, "volumedown": 0xAE, "volumemute": 0xAD,
    "medianext": 0xB0, "mediaprev": 0xB1, "mediastop": 0xB2, "mediaplay": 0xB3,
    "primary": 0x11,   # Opensky's name for ctrl, kept for command compatibility
}
for _i in range(1, 25):
    VK[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    VK[_c] = ord(_c.upper())

EXTENDED = {0x2E, 0x2D, 0x24, 0x23, 0x21, 0x22, 0x26, 0x28, 0x25, 0x27, 0x5B, 0x5D, 0x2C}


def _send(*inputs: INPUT) -> int:
    n = len(inputs)
    arr = (INPUT * n)(*inputs)
    sent = user32.SendInput(n, arr, ctypes.sizeof(INPUT))
    if sent != n:
        raise OSError(f"SendInput sent {sent}/{n}: {ctypes.get_last_error()}")
    from .stage import mouse
    mouse.sent()
    return sent


def virtual_screen() -> tuple[int, int, int, int]:
    """Virtual desktop bounds in PHYSICAL pixels.

    DPI awareness is established first: on a scaled display an unaware process
    is handed logical pixels, and every coordinate derived from them is wrong
    by the scale factor.
    """
    from .screen import ensure_dpi_aware
    ensure_dpi_aware()
    return (user32.GetSystemMetrics(SM_XVIRTUALSCREEN), user32.GetSystemMetrics(SM_YVIRTUALSCREEN),
            user32.GetSystemMetrics(SM_CXVIRTUALSCREEN), user32.GetSystemMetrics(SM_CYVIRTUALSCREEN))


def cursor_pos() -> tuple[int, int]:
    pt = wintypes.POINT()
    user32.GetCursorPos(ctypes.byref(pt))
    return pt.x, pt.y


def _abs(x: int, y: int) -> tuple[int, int]:
    vx, vy, vw, vh = virtual_screen()
    vw, vh = max(vw, 1), max(vh, 1)
    return (int(round((x - vx) * 65535 / vw)), int(round((y - vy) * 65535 / vh)))


def _need(point=None) -> None:
    """Ask for the mouse and keyboard first: the owner may be using them."""
    from .stage import need
    need(point)


def move(x: int, y: int) -> None:
    _need((x, y))
    _move_raw(x, y)


def _move_raw(x: int, y: int) -> None:
    ax, ay = _abs(x, y)
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(
        dx=ax, dy=ay, mouseData=0,
        dwFlags=MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK,
        time=0, dwExtraInfo=0)))


def glide(x: int, y: int, ms: int = 24, steps: int = 4) -> None:
    """Move in a short arc. Human-ish motion is not cosmetic: some apps only
    raise hover state on incremental movement, and an instant jump misses it."""
    _need((x, y))
    sx, sy = cursor_pos()
    steps = max(1, steps)
    for i in range(1, steps + 1):
        t = i / steps
        ease = t * t * (3 - 2 * t)
        _move_raw(int(sx + (x - sx) * ease), int(sy + (y - sy) * ease))
        time.sleep(ms / 1000 / steps)


def click(x: int | None = None, y: int | None = None, button: str = "left",
          count: int = 1, smooth: bool = True) -> None:
    if x is not None and y is not None:
        (glide if smooth else move)(x, y)
        time.sleep(0.01)
    else:
        _need()
    down, up = BUTTONS.get(button, BUTTONS["left"])
    for _ in range(max(1, count)):
        _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, down, 0, 0)),
              INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, 0, up, 0, 0)))
        if count > 1:
            time.sleep(0.05)


def scroll(amount: int, horizontal: bool = False) -> None:
    """amount is in notches; positive scrolls up / right."""
    _need()
    flag = MOUSEEVENTF_HWHEEL if horizontal else MOUSEEVENTF_WHEEL
    _send(INPUT(type=INPUT_MOUSE, mi=MOUSEINPUT(0, 0, int(amount * 120), flag, 0, 0)))


def _key_input(vk: int, up: bool) -> INPUT:
    flags = (KEYEVENTF_KEYUP if up else 0) | (KEYEVENTF_EXTENDEDKEY if vk in EXTENDED else 0)
    return INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(wVk=vk, wScan=0, dwFlags=flags,
                                                    time=0, dwExtraInfo=0))


def press(combo: str) -> None:
    """press('ctrl+shift+n') or press('enter'). Modifiers are released in reverse."""
    parts = [p.strip().lower() for p in str(combo).replace(" ", "").split("+") if p.strip()]
    vks = []
    for p in parts:
        if p not in VK:
            raise ValueError(f"unknown key {p!r}")
        vks.append(VK[p])
    if not all(v in range(0xAD, 0xB4) for v in vks):      # volume and media keys disturb nobody
        _need()
    _send(*[_key_input(v, False) for v in vks])
    time.sleep(0.008)
    _send(*[_key_input(v, True) for v in reversed(vks)])


def type_text(text: str, wpm: int = 0) -> None:
    """Unicode-safe typing. KEYEVENTF_UNICODE bypasses the keyboard layout, so
    this types the same on a QWERTZ or InScript layout -- a real failure mode
    for anything built on virtual key codes."""
    delay = (60.0 / (max(wpm, 1) * 5)) if wpm else 0.0
    for n, ch in enumerate(str(text)):
        if n % 8 == 0:
            _need()                  # they may have reached for the keyboard half way
        for unit in _utf16_units(ch):
            down = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(
                wVk=0, wScan=unit, dwFlags=KEYEVENTF_UNICODE, time=0, dwExtraInfo=0))
            up = INPUT(type=INPUT_KEYBOARD, ki=KEYBDINPUT(
                wVk=0, wScan=unit, dwFlags=KEYEVENTF_UNICODE | KEYEVENTF_KEYUP,
                time=0, dwExtraInfo=0))
            _send(down, up)
        if delay:
            time.sleep(delay)


def _utf16_units(ch: str) -> list[int]:
    enc = ch.encode("utf-16-le")
    return [int.from_bytes(enc[i:i + 2], "little") for i in range(0, len(enc), 2)]


def key_is_down(name: str) -> bool:
    vk = VK.get(name.lower())
    if vk is None:
        return False
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def active_window() -> dict:
    hwnd = user32.GetForegroundWindow()
    if not hwnd:
        return {}
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    pid = wintypes.DWORD()
    user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    rect = wintypes.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(rect))
    return {"hwnd": int(hwnd), "title": buf.value, "pid": int(pid.value),
            "rect": [rect.left, rect.top, rect.right, rect.bottom]}
