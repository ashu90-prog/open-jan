"""Tiered desktop control.

    tier 1  exact command      ~2 us    no model, no network
    tier 2  accessibility tree ~50 ms   no model, exact rectangles
    tier 3  vision grounding   ~2-8 s   screenshot to a vision model

The controller always tries cheap before expensive, which is the single most
valuable pattern across every repo reviewed. It also owns the safety net: all
multi-step plans are validated, previewed, confirmed, snapshotted and
re-verified per step, and any run can be killed with Esc twice.
"""

from __future__ import annotations

import asyncio
import re
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from . import input_win as win
from . import safety, stage, tier1_commands as t1, tier2_uia as t2
from .opensky import Opensky


@dataclass
class ControlOutcome:
    ok: bool
    text: str
    tier: str = ""
    steps_run: int = 0
    ms: int = 0


OPEN_AND_TYPE = re.compile(r"(?is)^(?:open|launch|start)\s+(?P<app>[\w .+-]{2,30}?)\s*(?:,\s*(?:and\s+)?|\s+and\s+)(?:then\s+)?type\s+"
                           r"(?!.*\b(?:and|then)\s+(?:then\s+)?(?:press|hit|click|send|submit|save|close|open)\b)(?P<text>.+)$")


class DesktopController:
    def __init__(self, cfg, bus=None, confirm: Callable[[str, str], Awaitable[bool]] | None = None):
        self.cfg = cfg
        self.bus = bus
        self.confirm = confirm
        self.opensky = Opensky(str(cfg.get("desktop.opensky_cli", "")),
                               str(cfg.get("desktop.opensky_exe", "")))
        stage.configure(cfg)
        self.abort = safety.AbortWatch(str(cfg.get("desktop.abort_key", "esc")))
        self._busy = False

    # -- introspection -------------------------------------------------
    def capabilities(self) -> dict:
        return {"tier1": True, "tier2_uia": t2.available(),
                "tier3_vision": True, "opensky": self.opensky.status()}

    def list_controls(self, limit: int = 40) -> list[str]:
        if not t2.available():
            return [f"(uiautomation not installed - {t2.INSTALL_HINT})"]
        return [c.label() for c in t2.enumerate_controls(max_items=limit)]

    # -- single commands -------------------------------------------------
    async def command(self, text: str) -> ControlOutcome:
        """Try tier 1, then tier 2 by control name. Returns ok=False if neither
        applies, so the caller can escalate to a model."""
        t0 = time.time()
        # Sound: asked of Windows and checked there, never a blind key press.
        from . import media, play, reflex
        key = re.fullmatch(r"(?i)\s*press\s+(?:the\s+)?media[ _/-]?(play|pause|stop|next|prev)\w*(?:\s*[/ ]\s*pause)?(?:\s+(?:key|button|track))?\s*", text)
        heard = {"play": ("stop" if any(p.playing for p in media.players(titles=False)) else "go", ""), "pause": ("stop", ""), "stop": ("stop", ""),
                 "next": ("next", ""), "prev": ("back", "")}[key[1].lower()] if key else play.asked(text)
        if heard and (out := await asyncio.to_thread(play.act, *heard)) is not None:
            return ControlOutcome(out[0], out[1], "media", 1, int((time.time() - t0) * 1000))
        if m := re.fullmatch(r"(?i)\s*(?:focus|switch to)\s+(?:on\s+)?(?:the\s+)?(.{2,60}?)(?:\s+(?:window|app))?\s*", text):
            h = await asyncio.to_thread(reflex.window_of, m[1])
            if h:
                await asyncio.to_thread(stage.reveal, h)
                stage.work_on(h)
                return ControlOutcome(True, f"{m[1]} is in front", "tier1", 1, int((time.time() - t0) * 1000))
        from .sites import asked, search_url
        if hit := asked(text):
            res = await asyncio.to_thread(t1.execute, "open", {"target": search_url(*hit)})
            return ControlOutcome(res.ok, f"Searched {hit[0].capitalize()} for {hit[1]}." if res.ok else res.text, "tier1", 1, res.ms)
        chain = OPEN_AND_TYPE.match(text.strip())
        if chain and t1.resolve_app(chain["app"].strip().lower()):
            done = await asyncio.to_thread(self._open_and_type, chain["app"], chain["text"])
            if done:
                return ControlOutcome(True, done, "tier1", 2, int((time.time() - t0) * 1000))
        hit = await asyncio.to_thread(t1.match, text)
        if hit:
            sound = await asyncio.to_thread(media.state) if hit[0] == "press" else ""
            try:
                res = await asyncio.to_thread(t1.execute, *hit)
            except (stage.InUse, reflex.WrongPlace) as e:
                return ControlOutcome(False, str(e), "tier1", 0, int((time.time() - t0) * 1000))
            if sound and re.search(r"(?i)space|play|pause|\bk\b", str(hit[1].get("combo", ""))):
                await asyncio.sleep(0.35)             # a key press proves nothing: say what the player does now
                res.text += f" in {reflex.program(stage.front())}. {await asyncio.to_thread(media.state)}"
            return ControlOutcome(res.ok, res.text, "tier1", 1, res.ms)

        shut = re.fullmatch(r"(?i)(?:jan[, ]+)?(?:please )?(?:close|quit|exit) (?:the )?([\w .+-]{2,30}?)(?: (?:app|window|please))?[.!]?", text.strip())
        if shut and shut[1].lower() not in ("tab", "window", "it", "this", "that", "everything", "all"):
            said = await asyncio.to_thread(t1.close_window_of, shut[1])
            if said:
                return ControlOutcome(True, said, "tier1", 1, int((time.time() - t0) * 1000))
            if not await asyncio.to_thread(reflex.window_of, shut[1]):
                return ControlOutcome(False, f"no open window is called {shut[1]}: it is closed already, or has another name", "tier1", 0, int((time.time() - t0) * 1000))

        low = text.strip().lower()
        for verb in ("click ", "press button ", "tap "):
            if low.startswith(verb):
                target = text.strip()[len(verb):].strip().strip('"')
                ok, msg, _ = await asyncio.to_thread(t2.click_named, target)
                return ControlOutcome(ok, msg, "tier2", 1 if ok else 0,
                                      int((time.time() - t0) * 1000))
        return ControlOutcome(False, "not a direct command", "", 0,
                              int((time.time() - t0) * 1000))

    @staticmethod
    def _open_and_type(app: str, text: str) -> str:
        """"open notepad and type hello": no model, no mouse."""
        t1.execute("open", {"target": app})
        hwnd = t1.last_opening.wait(6) if t1.last_opening else 0
        if not hwnd:
            return ""
        end, fresh = time.time() + 2.5, False
        while time.time() < end:
            t2.invalidate(hwnd)
            if "notepad" in app.lower() and not fresh:
                # Notepad brings back the notes of last time. Those are the owner's: always a new tab.
                fresh = t2.click_named("Add New Tab", hwnd=hwnd)[0]
                time.sleep(0.12 if fresh else 0.05)
                continue
            box = next((c for c in t2.enumerate_controls(hwnd=hwnd) if c.role in ("Document", "Edit")), None)
            if box is not None:
                if t2.field_text(hwnd, box.index, box.name).strip():
                    return f"opened {app}, but it already has text in it, so I did not type into it"
                t2.write(text, box, hwnd)
                return f"opened {app} and typed {text[:60]!r}"
            time.sleep(0.05)
        return ""

    # -- plans ------------------------------------------------------------
    async def run_plan(self, steps: list[dict], goal: str = "") -> ControlOutcome:
        if self._busy:
            return ControlOutcome(False, "a desktop run is already in progress", "")
        t0 = time.time()

        try:
            batch = safety.validate(steps, int(self.cfg.get("desktop.max_steps", 12)))
        except safety.Unsafe as e:
            return ControlOutcome(False, f"plan rejected: {e}", "validate")

        if t2.has_password_field():
            return ControlOutcome(False, "refusing to act: a password field has focus", "safety")

        policy = str(self.cfg.get("permissions.control_desktop", "ask"))
        policy = "allow" if policy is True else ("deny" if policy is False else policy)
        if policy == "deny":
            return ControlOutcome(False, "desktop control is switched off in config", "safety")

        from ..kernel.bus import FROM
        auto = self.cfg.get("permissions.telegram_always") is True if FROM.get() == "telegram" else self.cfg.get("permissions.auto_approve")
        if auto:
            policy = "allow"
        if not auto and \
                safety.needs_confirmation(batch, goal, policy):
            batch.code = safety.make_code()
            preview = (f"{goal or 'Desktop actions'}\n{batch.describe()}\n\n"
                       f"Type {batch.code} to run this.")
            if self.confirm is None:
                return ControlOutcome(False, "this needs approval and nothing can ask", "safety")
            if not await self.confirm(preview, batch.code):
                return ControlOutcome(False, "you declined the plan", "safety")

        batch.snapshot = safety.snapshot()
        self.abort.reset()
        self._busy = True
        delay = int(self.cfg.get("desktop.step_delay_ms", 120)) / 1000
        ran = 0
        try:
            for i, step in enumerate(batch.steps, 1):
                if self.abort.tripped():
                    return ControlOutcome(False, f"stopped by Esc after {ran} step(s)",
                                          "aborted", ran, int((time.time() - t0) * 1000))
                # Typing and key presses must land in the window we planned for.
                strict = step.action in ("type", "press")
                ok, why = safety.verify(batch.snapshot, strict=strict)
                if not ok:
                    return ControlOutcome(False, f"stopped before step {i}: {why}",
                                          "reverify", ran, int((time.time() - t0) * 1000))
                if step.action == "type" and t2.has_password_field():
                    return ControlOutcome(False, "stopped: a password field took focus",
                                          "safety", ran, int((time.time() - t0) * 1000))
                self._emit("action", step=i, of=len(batch.steps), describe=step.describe())
                try:
                    await self._do(step)
                except Exception as e:
                    return ControlOutcome(False, f"step {i} ({step.describe()}) failed: {e}",
                                          "error", ran, int((time.time() - t0) * 1000))
                ran += 1
                await asyncio.sleep(delay)
        finally:
            self._busy = False

        return ControlOutcome(True, f"ran {ran} step(s)", "plan", ran,
                              int((time.time() - t0) * 1000))

    async def _do(self, step: safety.Step) -> None:
        a, args = step.action, step.args
        if a in ("click", "double_click", "right_click"):
            button = "right" if a == "right_click" else "left"
            count = 2 if a == "double_click" else 1
            if args.get("target"):
                ok, msg, _ = await asyncio.to_thread(t2.click_named, str(args["target"]), button)
                if not ok:
                    raise RuntimeError(msg)
                return
            await asyncio.to_thread(t2.tap, int(args["x"]), int(args["y"]), button, count)
            return
        if a == "type":
            await asyncio.to_thread(t2.write, str(args.get("text", "")))
            return
        if a == "press":
            await asyncio.to_thread(win.press, str(args.get("combo", "")))
            return
        if a == "scroll":
            win.scroll(int(args.get("amount", -3)), bool(args.get("horizontal")))
            return
        if a == "open":
            res = await asyncio.to_thread(t1.execute, "open", {"target": str(args.get("target", ""))})
            if res.ok and t1.last_opening:
                await asyncio.to_thread(t1.last_opening.wait, 4)
            if not res.ok:
                raise RuntimeError(res.text)
            return
        if a == "wait":
            await asyncio.sleep(int(args.get("ms", 500)) / 1000)
            return
        if a == "focus":
            await asyncio.to_thread(win.press, "alt+tab")
            return
        if a == "screenshot":
            from .screen import capture
            capture()
            return
        raise RuntimeError(f"no executor for {a}")

    def _emit(self, kind: str, **data) -> None:
        if self.bus is None:
            return
        from ..kernel.events import EventType
        self.bus.emit(EventType.ACTION, kind=kind, **data)
