"""Ambient awareness: notice something useful, say it unprompted.

This is the feature most likely to become intolerable, so it is built around
restraint rather than capability. An assistant that comments every thirty
seconds gets switched off within a day.

Four gates, all of which must pass before Jan says anything:

1. **Opt-in.** Off by default. It screenshots the screen and sends it to a
   model, so it is never enabled quietly.
2. **Stillness.** It only looks when the same window has been in front for
   `dwell_seconds` with no typing. Someone moving around quickly is working,
   not stuck; someone sitting on one screen may be.
3. **Novelty.** One remark per window/page. The signature of what was on screen
   is remembered, so the same page is never commented on twice.
4. **Worth saying.** The model is told explicitly to answer NOTHING unless it
   has something concretely useful, and anything that is not clearly useful is
   discarded. This is GLaDOS's "is it worth speaking?" gate, and it is the
   difference between helpful and infuriating.

Plus a hard floor: at most one remark per `min_gap_seconds`, never while Jan is
busy with a real turn, and never when a password field has focus.
"""

from __future__ import annotations

import asyncio
import contextlib
import time

from .kernel.events import EventType

PROMPT = """You are quietly watching {owner}'s screen to see if you can help.

They did NOT ask you anything. Only speak if you have something genuinely
useful and specific. Most of the time the right answer is nothing.

Say nothing (reply with exactly: NOTHING) if:
- they appear to be working normally
- your remark would be obvious, generic, or just describing the screen
- you would be narrating what they can plainly see

Speak only if you can offer something concrete, for example:
- they look stuck on an error, and you know the fix
- there is a faster way to do what they are evidently doing
- something on screen is wrong, risky, or about to cost them
- they are comparing or searching, and you can point at the best option

If you speak: one or two sentences, direct, no preamble, no "I notice that".
Otherwise reply with exactly: NOTHING"""


class Ambient:
    def __init__(self, assistant):
        self.a = assistant
        self.cfg = assistant.cfg
        self._task: asyncio.Task | None = None
        self._seen: set[str] = set()
        self._last_spoke = 0.0
        self._last_window = ""
        self._still_since = 0.0
        self.remarks = 0
        self.looks = 0

    @property
    def enabled(self) -> bool:
        return bool(self.cfg.get("ambient.enabled", False))

    @property
    def active(self) -> bool:
        return self._task is not None and not self._task.done()

    def start(self) -> str:
        if not self.enabled:
            return "ambient awareness is off (set ambient.enabled: true)"
        if self.active:
            return "already watching"
        self._task = asyncio.create_task(self._loop(), name="ambient")
        self.a.bus.emit(EventType.STATUS, text="ambient awareness on — I'll speak up "
                                               "only when I have something useful")
        return "watching your screen quietly; I'll only speak when it's worth it"

    async def stop(self) -> str:
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self.a.bus.emit(EventType.STATUS, text="ambient awareness off")
        return "stopped watching"

    # -- the loop ------------------------------------------------------
    async def _loop(self) -> None:
        poll = max(5, int(self.cfg.get("ambient.poll_seconds", 12)))
        dwell = max(5, int(self.cfg.get("ambient.dwell_seconds", 25)))
        gap = max(30, int(self.cfg.get("ambient.min_gap_seconds", 180)))

        while True:
            try:
                await asyncio.sleep(poll)
                if self.a.occupied:
                    continue                       # never talk over a real turn
                if time.time() - self._last_spoke < gap:
                    continue

                from .desktop import tier2_uia as t2
                from .desktop.input_win import active_window
                if t2.has_password_field():
                    self._still_since = 0
                    continue

                win = active_window()
                title = str(win.get("title", ""))
                if not title or title == self.a.cfg.name:
                    continue                       # ignore our own window

                if title != self._last_window:
                    self._last_window = title
                    self._still_since = time.time()
                    continue
                if time.time() - self._still_since < dwell:
                    continue                       # not settled yet

                await self._glance(win)
            except asyncio.CancelledError:
                raise
            except Exception:
                await asyncio.sleep(poll)

    async def _glance(self, win: dict) -> None:
        from .desktop.screen import capture
        from .desktop.tier3_vision import _signature
        from .brain.providers import Capability, Message

        if not self.a.router.can(Capability.VISION):
            return

        rect = win.get("rect")
        region = None
        if rect:
            l, t, r, b = rect
            if r - l > 200 and b - t > 200:
                region = (l, t, r - l, b - t)
        try:
            shot = capture(region=region, max_edge=1100)
        except Exception:
            return

        sig = _signature(shot.png_b64)
        if sig in self._seen:
            return                                  # already considered this view
        self._seen.add(sig)
        if len(self._seen) > 200:
            self._seen = set(list(self._seen)[-100:])

        self.looks += 1
        prompt = PROMPT.format(owner=self.cfg.get("identity.owner", "the owner"))
        text = ""
        try:
            async for ch in self.a.router.stream(
                    [Message(role="user", content=prompt, images=[shot.png_b64])],
                    tools=None, need={Capability.VISION}, temperature=0.2):
                text += ch.text
        except Exception:
            return

        remark = text.strip()
        if not _worth_saying(remark):
            return

        self._last_spoke = time.time()
        self.remarks += 1
        self.a.bus.emit(EventType.ASSISTANT_TEXT, text=remark, ambient=True,
                        window=str(win.get("title", ""))[:80])
        with contextlib.suppress(Exception):
            await self.a.tools.call("notify", {"title": self.cfg.name, "message": remark[:160]})
        if self.cfg.get("voice.speak_replies") and self.a.voice_on:
            with contextlib.suppress(Exception):
                await self.a._maybe_speak(remark)

    def stats(self) -> dict:
        return {"active": self.active, "looks": self.looks, "remarks": self.remarks,
                "views_considered": len(self._seen)}


def _worth_saying(text: str) -> bool:
    """Throw away everything that is not a real contribution.

    Models are agreeable: told to stay silent, they still often produce "I see
    you are browsing a website." This filter is what keeps the feature usable.
    """
    if not text:
        return False
    t = text.strip().strip(".").strip()
    if len(t) < 12 or len(t) > 400:
        return False
    low = t.lower()
    if low.startswith("nothing") or low in ("none", "n/a", "no comment"):
        return False
    # Pure narration, with no advice in it.
    narration = ("i notice", "i see that", "the screen shows", "you are currently",
                 "it appears that you", "this appears to be", "you seem to be viewing")
    if any(low.startswith(p) for p in narration) and not any(
            k in low for k in ("try", "you could", "instead", "faster", "wrong",
                               "careful", "better", "consider", "shall i", "want me")):
        return False
    return True
