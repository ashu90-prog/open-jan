"""Eyes and hands at the same time.

The old way was: look, ask a model, act, wait, look again. Here two things run
side by side:

* the **Eye** (its own threads) hears from Windows the moment anything changes
  (a window comes forward, the caret moves, a name or value changes) and reads
  the controls of the window again at once, over and over, while the hands work;
* the **hands** (`run`) go through known steps. Each step waits for the eye to
  see its target, not for a fixed time, and starts in the same moment.

And no step acts blind. Text and keys go out only while the caret is inside the
program they are meant for, and every step is checked by what the eye sees
afterwards. "Typed Spotify into WhatsApp" cannot happen: the caret is in
WhatsApp, so the hands stop.

No model is needed for any of this. A model may write the steps (operator.py).
"""
from __future__ import annotations

import ctypes
import re
import threading
import time
from ctypes import wintypes
from dataclasses import dataclass, field

from . import stage
from . import tier2_uia as t2

user32 = stage.user32
FRONT, FOCUS, SHOW, HIDE, NAME, VALUE, STATE, SELECT = 0x0003, 0x8005, 0x8002, 0x8003, 0x800C, 0x800E, 0x800A, 0x8006
_HOOK = ctypes.WINFUNCTYPE(None, wintypes.HANDLE, wintypes.DWORD, wintypes.HWND, wintypes.LONG, wintypes.LONG, wintypes.DWORD, wintypes.DWORD)


class WrongPlace(RuntimeError):
    """The caret is not where the text or key is meant to go."""


class Eye:
    """Watches one program while it is being worked on. Nothing runs when nothing is worked on."""

    def __init__(self, hwnd: int, busy: float = 0.02):
        self.hwnd, self.pid = int(hwnd), stage.pid_of(hwnd)
        self.controls: list[t2.Control] = []
        self.looks = self.events = 0
        self.seen_at = 0.0                      # when the last finished look BEGAN: what it shows is at least this new
        self.changed_at = time.perf_counter()
        self._rest, self._stop = busy, False
        self._poke, self._need, self._cond = threading.Event(), threading.Event(), threading.Condition()
        self._tid, self._waiting = 0, 0

    def __enter__(self) -> "Eye":
        t2.warm()                               # before the eye's own thread touches it
        threading.Thread(target=self._listen, daemon=True, name="eye-events").start()
        look = threading.Thread(target=self._read, daemon=True, name="eye-look")
        look.uia = True                         # reads beside the hands, not in line behind them
        look.start()
        return self

    def __exit__(self, *_):
        self._stop = True
        self._poke.set()
        self._need.set()
        if self._tid:
            user32.PostThreadMessageW(self._tid, 0x0012, 0, 0)

    def turn_to(self, hwnd: int) -> None:
        self.hwnd, self.pid, self.seen_at = int(hwnd), stage.pid_of(hwnd), 0.0
        self.touch()

    def touch(self) -> None:
        self.changed_at = time.perf_counter()
        self._poke.set()

    # what Windows reports
    def _listen(self) -> None:
        self._tid = stage.kernel32.GetCurrentThreadId()

        def heard(_h, event, hwnd, _obj, _child, _thread, _at):
            if hwnd and (event == FRONT or stage.pid_of(hwnd) == self.pid):
                self.events += 1
                self.touch()
        call = _HOOK(heard)
        user32.SetWinEventHook.restype = wintypes.HANDLE
        hooks = [user32.SetWinEventHook(a, b, None, call, 0, 0, 0) for a, b in ((FRONT, FRONT), (SHOW, HIDE), (FOCUS, STATE), (NAME, VALUE))]
        msg = wintypes.MSG()
        while not self._stop and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            pass
        for h in hooks:
            if h:
                user32.UnhookWinEvent(wintypes.HANDLE(h))

    # what the window shows
    def _read(self) -> None:
        ctypes.windll.ole32.CoInitializeEx(None, 0)
        while not self._stop:
            began, h = time.perf_counter(), self.hwnd
            try:
                rows = t2.enumerate_controls(hwnd=h, max_items=400, use_cache=False)
            except Exception:
                rows = []
            if h == self.hwnd:
                with self._cond:
                    self.controls, self.seen_at = rows, began
                    self.looks += 1
                    self._cond.notify_all()
            # Someone waits: at once after a change, and often anyway, for programs that report nothing. Nobody waits: now and then.
            took = time.perf_counter() - began
            if not self._waiting:
                self._stop or self._need.wait(1.0)
            elif time.perf_counter() - self.changed_at > 0.4:
                self._poke.wait(max(self._rest, min(0.25, took)))
            else:
                time.sleep(self._rest)
            self._poke.clear()
            self._need.clear()

    def until(self, test, most: float = 3.0, since: float = 0.0):
        """The first thing `test(controls)` finds in a look that began after `since`; None when time is up."""
        end = time.perf_counter() + most
        self._waiting += 1
        self._need.set()
        done = -1
        try:
            while True:
                with self._cond:
                    if self.looks == done:
                        self._cond.wait(min(max(0.001, end - time.perf_counter()), 0.1))
                    done, rows, at = self.looks, self.controls, self.seen_at
                if at > since and rows and (hit := test(rows)):
                    return hit
                if time.perf_counter() > end or self._stop:
                    return None
        finally:
            self._waiting -= 1


# -- where the caret is -------------------------------------------------
class _Gui(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("flags", wintypes.DWORD), *[(n, wintypes.HWND) for n in ("active", "focus", "capture", "menu", "move", "caret")], ("rc", wintypes.RECT)]


def program(hwnd: int) -> str:
    from .monitors import _exe_of
    return re.sub(r"(?i)\.exe$", "", _exe_of(stage.pid_of(hwnd)) or "") if hwnd else ""


def caret_in(hwnd: int) -> bool:
    """Would a key pressed now arrive in this program? Asked of Windows itself, in microseconds."""
    f = stage.front()
    if not f or not hwnd:
        return False
    if f == hwnd or stage.root(f) == stage.root(hwnd):
        return True
    if stage.pid_of(f) != stage.pid_of(hwnd):
        return False
    owner = int(user32.GetWindow(wintypes.HWND(f), 4) or 0)      # its own dialog or menu
    return owner == hwnd or not user32.GetWindowTextLengthW(wintypes.HWND(f))


def aim(hwnd: int, most: float = 0.6) -> None:
    """Bring the program forward and make sure it has the keyboard. Raises WrongPlace when it does not get it."""
    if caret_in(hwnd):
        return
    stage.need()
    from .monitors import focus
    end = time.perf_counter() + most
    while time.perf_counter() < end:
        focus(hwnd)
        for _ in range(8):
            if caret_in(hwnd):
                return
            time.sleep(0.01)
    raise WrongPlace(f"I did not type: the keyboard is in {program(stage.front()) or 'another window'}, not in {program(hwnd) or 'the right one'}")


def press(combo: str, hwnd: int) -> None:
    """A key for one program and no other."""
    from . import input_win as win
    if re.fullmatch(r"(?i)\s*(?:win|cmd|super|meta)\s*(?:\+.*)?", combo) or "alt+tab" in combo.lower():
        raise WrongPlace(f"{combo} belongs to Windows, not to {program(hwnd)}")
    stage.need()                       # the owner's hands first; then where the caret is, last of all
    aim(hwnd)
    if t2.has_password_field() and combo.lower() not in ("tab", "escape", "esc"):
        raise WrongPlace("a password field has the caret; I leave that to you")
    win.press(combo)
    t2.invalidate(hwnd)


def write(text: str, hwnd: int, ctrl: t2.Control | None = None, add: bool = False) -> str:
    """Text for one program and no other."""
    if ctrl is None:
        stage.need()
        aim(hwnd)
    return t2.write(text, ctrl, hwnd, add)


# -- known steps --------------------------------------------------------
@dataclass
class Do:
    """One step: what to act on, and what must be seen afterwards."""
    act: str                           # click, double_click, type, press, see
    name: str = ""                     # the control, by its words
    role: str = ""
    text: str = ""                     # what to type, or the keys
    then: object = None                # what must show afterwards: words, or a test of the controls
    wait: float = 3.0


@dataclass
class Ran:
    ok: bool
    text: str
    ms: int = 0
    steps: list[str] = field(default_factory=list)


def pick(controls: list, name: str, role: str = "", least: float = 0.6):
    """The control meant by these words, or None. Never a weak guess: a step can wait for the right one."""
    rows = [c for c in controls if c.enabled and (not role or c.role == role)]
    c = t2.find(name, rows, threshold=least) if name else next(iter(rows), None)
    return c


def shows(words: str):
    want = " ".join(words.lower().split())
    return lambda rows: any(want in " ".join(c.name.lower().split()) for c in rows)


def do(eye: Eye, step: Do) -> str:
    """One step, begun the moment its target is in sight. Raises when it cannot be done or did not work."""
    h, t = eye.hwnd, None
    if step.name or step.act in ("click", "double_click"):
        t = eye.until(lambda rows: pick(rows, step.name, step.role), step.wait)
        if t is None:
            raise LookupError(f"{step.name!r} did not show up in {program(h)}")
    mark = time.perf_counter()
    if step.act in ("click", "double_click"):
        said = f"{t2.use(t, h, 'left', 2 if step.act == 'double_click' else 1)} {t.name[:50]!r}"
    elif step.act == "type":
        said = f"typed {step.text[:50]!r} into {write(step.text, h, t)}"
    elif step.act == "press":
        press(step.text, h)
        said = f"pressed {step.text}"
    elif step.act == "see":
        said = f"saw {step.name[:50]!r}"
    else:
        raise ValueError(f"no such step: {step.act}")
    eye.touch()
    if step.then is not None:
        test = shows(step.then) if isinstance(step.then, str) else step.then
        if not eye.until(test, step.wait, since=mark):
            raise LookupError(f"{said}, but {step.then if isinstance(step.then, str) else 'the expected result'!r} did not appear")
    return said


def run(hwnd: int, steps: list[Do]) -> Ran:
    """Known steps in one go. Stops at the first that did not work and says so."""
    t0, did = time.perf_counter(), []
    ms = lambda: int((time.perf_counter() - t0) * 1000)
    with Eye(hwnd) as eye:
        for s in steps:
            try:
                did.append(do(eye, s))
            except stage.InUse:
                raise
            except Exception as e:
                return Ran(False, str(e), ms(), did)
    return Ran(True, did[-1] if did else "nothing to do", ms(), did)


# -- which program a sentence is about ----------------------------------
def _open_windows() -> list[tuple[int, str, str, int]]:
    """(window, program, title, size) of all real windows, minimised ones too. Store programs that only sleep are left out."""
    from .monitors import _exe_of
    out, dwm = [], ctypes.WinDLL("dwmapi")
    for h, pid in stage._tops().items():
        n = user32.GetWindowTextLengthW(wintypes.HWND(h))
        if not n or pid == stage.os.getpid():
            continue
        hidden = wintypes.DWORD()
        dwm.DwmGetWindowAttribute(wintypes.HWND(h), 14, ctypes.byref(hidden), 4)
        if hidden.value and not user32.IsIconic(wintypes.HWND(h)):
            continue
        buf = ctypes.create_unicode_buffer(n + 1)
        user32.GetWindowTextW(wintypes.HWND(h), buf, n + 1)
        l, t, r, b = stage._rect(h)
        out.append((h, re.sub(r"(?i)\.exe$", "", _exe_of(pid) or ""), buf.value, (r - l) * (b - t)))
    return out


SAME = {"vs code": "code", "vscode": "code", "visual studio code": "code", "edge": "msedge", "microsoft edge": "msedge", "google chrome": "chrome", "word": "winword", "powerpoint": "powerpnt",
        "file explorer": "explorer", "task manager": "taskmgr", "terminal": "windowsterminal", "brave browser": "brave"}


def window_of(app: str) -> int:
    """The window of a program by its PROGRAM name first: a player's title is the song, not the player."""
    plain = lambda s: re.sub(r"[^a-z0-9]", "", s.lower())
    k = plain(SAME.get(app.lower().strip(), app).lower().removesuffix(".exe"))
    if not k:
        return 0
    rows = _open_windows()
    if k == "explorer":
        rows = [r for r in rows if r[2] != "Program Manager"]
    best = [r for r in rows if plain(r[1]) == k] or [r for r in rows if len(k) > 3 and plain(r[1]).startswith(k)] \
        or [r for r in rows if re.search(rf"(?i)(?:^|[-|\u2013\u2014] ){re.escape(app.strip())}\s*$", r[2])]
    return max(best, key=lambda r: r[3])[0] if best else 0


def named_app(goal: str) -> str:
    """The program a goal names ("open Spotify and play ..."), or ''."""
    from .tier1_commands import resolve_app
    s = goal.strip()
    for rx in (r"(?i)\b(?:open|launch|start|focus|switch to|go to|use)\s+(?:the\s+|my\s+)?([\w .+-]{2,24}?)(?=\s+(?:and|then|app|window|to|for)\b|\s*[,.;]|$)", r"(?i)\b(?:in|on|from|using|inside)\s+(?:the\s+|my\s+)?([\w.+-]{2,24}(?: [\w.+-]{2,16})?)"):
        for m in re.finditer(rx, s):
            for name in dict.fromkeys((m[1].strip(), m[1].strip().split()[0])):
                if name.lower() not in ("it", "this", "the", "that", "a", "an", "screen", "desktop", "new", "windows", "page", "my") and (window_of(name) or resolve_app(name.lower())):
                    return name
    return ""


def bring(app: str, most: float = 8.0) -> int:
    """The program's window, opened if it is not there yet. 0 when it cannot be."""
    h = window_of(app)
    if h:
        stage.work_on(h)
        return h
    from . import tier1_commands as t1
    if not t1.resolve_app(app.lower()) or not t1.execute("open", {"target": app}).ok:
        return 0
    end = time.perf_counter() + most
    while time.perf_counter() < end:
        if h := window_of(app):
            stage.work_on(h)
            return h
        time.sleep(0.03)
    return 0
