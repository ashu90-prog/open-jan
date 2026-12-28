"""The safety net that sits between a model's plan and the machine.

Every one of these rules exists because a reviewed project learned it the hard
way:

1. **Validate the whole batch first** (Opensky). A half-executed plan is worse
   than a refused one, so the batch is parsed and bounds-checked before the
   first click.
2. **Snapshot, then re-verify per step** (Opensky). The screen can change
   between planning and acting. Before each step we re-check that the window we
   planned against is still the window in front.
3. **Typing is bound to the focused field** (Opensky). If focus moved, we stop
   rather than type the owner's text into whatever took over.
4. **Never type into a password field** (OpenUltron), and never screenshot
   while one is focused.
5. **A physical stop** (Roamies/OpenUltron). Esc twice, or any real typing,
   aborts the run. The user must always be able to win.
6. **Dangerous verbs always ask** -- delete, send, buy, install, format, shut
   down -- regardless of settings.
"""

from __future__ import annotations

import re
import secrets
import time
from dataclasses import dataclass, field

DANGEROUS_WORDS = re.compile(
    r"(?i)\b(delete|remove|rm|erase|format|uninstall|purge|wipe|drop\s+table|"
    r"shutdown|shut\s+down|restart|reboot|buy|purchase|pay|order|checkout|"
    r"send|post|publish|tweet|email|transfer|withdraw|install)\b")

MAX_STEPS_HARD = 30


@dataclass
class Step:
    action: str
    args: dict = field(default_factory=dict)

    def describe(self) -> str:
        a = self.args
        if self.action == "click":
            return f"click {a.get('target') or (a.get('x'), a.get('y'))}"
        if self.action == "type":
            text = str(a.get("text", ""))
            return f"type {text[:40]!r}" + ("…" if len(text) > 40 else "")
        if self.action == "press":
            return f"press {a.get('combo')}"
        if self.action == "scroll":
            return f"scroll {a.get('amount')}"
        if self.action == "open":
            return f"open {a.get('target')}"
        if self.action == "wait":
            return f"wait {a.get('ms', 500)}ms"
        return f"{self.action} {a}"


@dataclass
class Batch:
    steps: list[Step]
    goal: str = ""
    code: str = ""
    snapshot: dict = field(default_factory=dict)

    def describe(self) -> str:
        return "\n".join(f"  {i+1}. {s.describe()}" for i, s in enumerate(self.steps))


class Aborted(Exception):
    pass


class Unsafe(Exception):
    pass


ALLOWED_ACTIONS = {"click", "double_click", "right_click", "type", "press", "scroll",
                   "open", "wait", "screenshot", "focus"}


def validate(steps: list[dict], max_steps: int) -> Batch:
    if not steps:
        raise Unsafe("empty plan")
    limit = min(max_steps, MAX_STEPS_HARD)
    if len(steps) > limit:
        raise Unsafe(f"plan has {len(steps)} steps; the cap is {limit}")

    out: list[Step] = []
    from .input_win import VK, virtual_screen
    vx, vy, vw, vh = virtual_screen()

    for i, raw in enumerate(steps, 1):
        if not isinstance(raw, dict):
            raise Unsafe(f"step {i} is not an object")
        action = str(raw.get("action", "")).strip().lower()
        if action not in ALLOWED_ACTIONS:
            raise Unsafe(f"step {i}: unknown action {action!r}; "
                         f"allowed: {', '.join(sorted(ALLOWED_ACTIONS))}")
        args = {k: v for k, v in raw.items() if k != "action"}

        if action in ("click", "double_click", "right_click"):
            if "x" in args and "y" in args:
                x, y = int(args["x"]), int(args["y"])
                if not (vx <= x <= vx + vw and vy <= y <= vy + vh):
                    raise Unsafe(f"step {i}: ({x},{y}) is off every screen "
                                 f"(virtual desktop is {vx},{vy} {vw}x{vh})")
            elif not args.get("target"):
                raise Unsafe(f"step {i}: click needs either x/y or a target name")
        if action == "press":
            combo = str(args.get("combo", "")).lower().replace(" ", "")
            if not combo:
                raise Unsafe(f"step {i}: press needs a combo")
            for part in combo.split("+"):
                if part and part not in VK:
                    raise Unsafe(f"step {i}: unknown key {part!r}")
        if action == "type" and not isinstance(args.get("text"), str):
            raise Unsafe(f"step {i}: type needs text")
        if action == "wait":
            args["ms"] = max(0, min(int(args.get("ms", 500)), 10_000))
        out.append(Step(action=action, args=args))
    return Batch(steps=out)


def needs_confirmation(batch: Batch, goal: str, policy: str) -> bool:
    if policy == "allow":
        joined = goal + " " + " ".join(s.describe() for s in batch.steps)
        return bool(DANGEROUS_WORDS.search(joined))
    return True


def make_code() -> str:
    """A fresh 4-digit code per batch, as Opensky does. It is not a password --
    it stops a model from 'approving' itself by emitting a confirmation, and it
    makes the user read what they are approving."""
    return f"{secrets.randbelow(9000) + 1000}"


def snapshot() -> dict:
    from .input_win import active_window, cursor_pos, virtual_screen
    from . import stage
    if stage.sharing():                  # the owner may click elsewhere meanwhile; the mouse lease guards that
        return {"window": {}, "cursor": cursor_pos(), "screen": virtual_screen(), "at": time.time()}
    return {"window": active_window(), "cursor": cursor_pos(),
            "screen": virtual_screen(), "at": time.time()}


def verify(snap: dict, strict: bool = True) -> tuple[bool, str]:
    """Re-check the world still matches the plan's assumptions."""
    from .input_win import active_window, virtual_screen
    if snap.get("screen") != virtual_screen():
        return False, "the display layout changed"
    before = (snap.get("window") or {}).get("hwnd")
    now = active_window()
    if strict and before and now.get("hwnd") != before:
        return False, (f"the focused window changed "
                       f"({(snap.get('window') or {}).get('title','?')[:40]!r} -> "
                       f"{now.get('title','?')[:40]!r})")
    return True, "ok"


class AbortWatch:
    """Esc pressed twice within `window_s` is a hard stop."""

    def __init__(self, key: str = "esc", window_s: float = 1.5):
        self.key = key
        self.window_s = window_s
        self._hits: list[float] = []

    def tripped(self) -> bool:
        from .input_win import key_is_down
        if key_is_down(self.key):
            now = time.time()
            if not self._hits or now - self._hits[-1] > 0.2:
                self._hits.append(now)
            self._hits = [t for t in self._hits if now - t <= self.window_s]
            if len(self._hits) >= 2:
                return True
        return False

    def reset(self) -> None:
        self._hits.clear()
