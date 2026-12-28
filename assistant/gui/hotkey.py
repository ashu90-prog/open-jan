"""System-wide hotkeys through RegisterHotKey, via ctypes.

No dependency, and deliberately not a keyboard hook. The `keyboard` package
installs a low-level hook that sees every keystroke on the machine, which is
both a privacy problem and a common cause of input lag. `RegisterHotKey` asks
Windows to deliver *only* the chord we asked for, which is what we actually
want.

The catch RegisterHotKey imposes: the thread that registers a hotkey is the
only thread that receives it, and it must run a message pump. So this owns a
dedicated thread with a `GetMessage` loop, and hands detections back through a
callback that it marshals onto the asyncio loop.

Known limits, worth stating because they are not bugs:
* A chord already owned by another process fails to register -- Windows gives
  it to whoever asked first. We report which chord failed instead of silently
  doing nothing.
* Hotkeys do not fire while an elevated window has focus, because this process
  is not elevated. Same limitation as every non-elevated automation tool.
"""

from __future__ import annotations

import asyncio
import ctypes
import threading
from collections.abc import Callable
from ctypes import wintypes

user32 = ctypes.WinDLL("user32", use_last_error=True)

MOD_ALT, MOD_CONTROL, MOD_SHIFT, MOD_WIN = 0x0001, 0x0002, 0x0004, 0x0008
MOD_NOREPEAT = 0x4000
WM_HOTKEY, WM_QUIT = 0x0312, 0x0012

MODS = {"ctrl": MOD_CONTROL, "control": MOD_CONTROL, "alt": MOD_ALT,
        "shift": MOD_SHIFT, "win": MOD_WIN, "super": MOD_WIN}

KEYS = {
    "space": 0x20, "enter": 0x0D, "return": 0x0D, "tab": 0x09, "esc": 0x1B,
    "escape": 0x1B, "backspace": 0x08, "insert": 0x2D, "delete": 0x2E,
    "home": 0x24, "end": 0x23, "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "`": 0xC0, "-": 0xBD, "=": 0xBB, "[": 0xDB, "]": 0xDD, ";": 0xBA,
    "'": 0xDE, ",": 0xBC, ".": 0xBE, "/": 0xBF, "\\": 0xDC,
}
for _i in range(1, 25):
    KEYS[f"f{_i}"] = 0x6F + _i
for _c in "abcdefghijklmnopqrstuvwxyz0123456789":
    KEYS[_c] = ord(_c.upper())


def parse(chord: str) -> tuple[int, int]:
    """'ctrl+space' -> (modifier mask, virtual key). Raises on nonsense."""
    parts = [p.strip().lower() for p in str(chord).split("+") if p.strip()]
    if not parts:
        raise ValueError("empty hotkey")
    mods = 0
    key = None
    for p in parts:
        if p in MODS:
            mods |= MODS[p]
        elif p in KEYS:
            if key is not None:
                raise ValueError(f"{chord!r} has more than one non-modifier key")
            key = KEYS[p]
        else:
            raise ValueError(f"unknown key {p!r} in {chord!r}")
    if key is None:
        raise ValueError(f"{chord!r} has no main key (e.g. 'ctrl+space')")
    if not mods:
        # Registering a bare key would steal it from every application.
        raise ValueError(f"{chord!r} needs at least one modifier")
    return mods | MOD_NOREPEAT, key


class HotkeyManager:
    """Register chords and call back when they fire.

    Usage:
        hk = HotkeyManager(loop)
        hk.add("ctrl+space", on_summon)
        hk.start()
    """

    def __init__(self, loop: asyncio.AbstractEventLoop | None = None):
        self._loop = loop
        self._bindings: list[tuple[str, int, int, Callable[[], object]]] = []
        self._thread: threading.Thread | None = None
        self._thread_id: int | None = None
        self._ready = threading.Event()
        self.failed: list[tuple[str, str]] = []
        self.registered: list[str] = []

    def add(self, chord: str, callback: Callable[[], object]) -> None:
        mods, key = parse(chord)
        self._bindings.append((chord, mods, key, callback))

    def start(self) -> None:
        if not self._bindings or self._thread is not None:
            return
        self._thread = threading.Thread(target=self._run, name="hotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(timeout=5)

    def stop(self) -> None:
        if self._thread_id is not None:
            user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        self._thread = None

    # -- the message pump thread ----------------------------------------
    def _run(self) -> None:
        self._thread_id = threading.get_native_id()
        handlers: dict[int, Callable[[], object]] = {}

        for i, (chord, mods, key, cb) in enumerate(self._bindings, start=1):
            if user32.RegisterHotKey(None, i, mods, key):
                handlers[i] = cb
                self.registered.append(chord)
            else:
                err = ctypes.get_last_error()
                reason = ("already taken by another program" if err == 1409
                          else f"error {err}")
                self.failed.append((chord, reason))

        self._ready.set()

        msg = wintypes.MSG()
        try:
            while True:
                got = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
                if got in (0, -1):          # WM_QUIT, or an error
                    break
                if msg.message == WM_HOTKEY:
                    cb = handlers.get(int(msg.wParam))
                    if cb:
                        self._dispatch(cb)
        finally:
            for i in handlers:
                user32.UnregisterHotKey(None, i)

    def _dispatch(self, cb: Callable[[], object]) -> None:
        """Hop from the hotkey thread onto the asyncio loop."""
        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._invoke, cb)
        else:
            self._invoke(cb)

    @staticmethod
    def _invoke(cb: Callable[[], object]) -> None:
        try:
            res = cb()
            if asyncio.iscoroutine(res):
                asyncio.ensure_future(res)
        except Exception:
            pass

    def report(self) -> str:
        lines = []
        if self.registered:
            lines.append("hotkeys: " + ", ".join(self.registered))
        for chord, why in self.failed:
            lines.append(f"hotkey {chord} NOT registered - {why}")
        return "\n".join(lines) or "no hotkeys"
