"""The UI operator: a tight see-decide-act loop that finishes a task itself.

Why this exists even though the tools already work
--------------------------------------------------
Everything needed to drive the UI is already exposed as separate tools, and a
strong model chains them fine. A free model does not: twenty tool calls is
twenty chances to pick the wrong one, forget the window, or announce it is
finished early. The failure is not in the hands, it is in the orchestration.

So this inverts it. Instead of asking a general model to plan a long sequence,
it asks a vision model one small, concrete question at a time:

    here is the screen, here is the goal -> what is the SINGLE next action?

and then performs it, looks again, and repeats. Each decision is narrow enough
that a modest model gets it right, and the loop -- not the model -- is
responsible for persistence. This is the operator pattern from UI-TARS and the
step loop Opensky runs; it is the thing that makes GUI automation reliable
rather than lucky.

Safety is unchanged: the same password-field refusal, the same bounds checks,
the same Esc-twice abort, and a hard step budget.
"""

from __future__ import annotations

import asyncio
import json
import time
from dataclasses import dataclass, field

from ..kernel.events import EventType
from .tier3_vision import GRID, _json_object, _signature

UIA_PROMPT = """You are operating a Windows app to finish one task.

TASK: {goal}

These are the REAL controls on screen right now, read from the accessibility
tree. Each has an id you can act on:

{controls}

{progress}

Plan the next 1 to 5 actions. Reply with ONLY JSON: {{"steps":[<action>, ...]}}
Each action is one of:

{{"action":"click","id":<control id>,"name":"<its exact words from the list>","why":"..."}}
{{"action":"double_click","id":<control id>,"name":"<its exact words>","why":"..."}}
{{"action":"type","id":<id of the Edit, ComboBox or Document>,"text":"<text>","why":"..."}}
{{"action":"press","combo":"<enter|ctrl+t|escape|...>","why":"..."}}
{{"action":"scroll","amount":<negative = down>,"why":"..."}}
{{"action":"click","name":"<exact words on it>","why":"..."}}   <- without id: for a control that only appears after an earlier step
{{"action":"look","why":"<the control you need is not in this list>"}}
{{"action":"done","sees":"<exact words or number that are on screen only when it worked>","why":"<how you can tell it is complete>"}}
{{"action":"fail","why":"<why this cannot be done>"}}

Rules:
- Use an id from the list. Do NOT invent ids or coordinates.
- Only this window is yours. Never press win or alt+tab, never search for another
  app here: a search box in this window is not the Start menu. If the task needs
  another app, answer "fail" and name that app.
- Never choose an id marked [DISABLED]. If the only way forward is disabled,
  answer "fail" and say so — do not retry it.
- If what you need genuinely is not listed, answer "look" and a screenshot will
  be taken instead. Use that sparingly: it is 20x slower.
- Answer "done" as soon as the task is actually complete, including when it was
  already in the desired state.
- List every step you are sure of now, to the end of the task if you can. Each step
  waits by itself until its control appears, so no wait steps are needed.
- "why" is at most six words."""

STEP_PROMPT = """You are operating this computer to finish one task.

TASK: {goal}

{progress}

Look at the screenshot and decide the SINGLE next action. Reply with ONLY JSON:

{{"action":"click","box":[ymin,xmin,ymax,xmax],"why":"<what you are clicking>"}}
{{"action":"double_click","box":[ymin,xmin,ymax,xmax],"why":"..."}}
{{"action":"right_click","box":[ymin,xmin,ymax,xmax],"why":"..."}}
{{"action":"type","text":"<text>","why":"..."}}
{{"action":"press","combo":"<e.g. enter, ctrl+t, escape>","why":"..."}}
{{"action":"scroll","amount":<negative = down>,"why":"..."}}
{{"action":"wait","why":"<what you are waiting for>"}}
{{"action":"done","why":"<how you can tell the task is complete>"}}
{{"action":"fail","why":"<why this cannot be done from here>"}}

Rules:
- `box` is the bounding box of the exact element to click, with all four values
  NORMALISED to 0-1000 (0 = top/left edge, 1000 = bottom/right edge of this
  image). Do NOT give pixels. Box the control itself -- the button, the size
  swatch, the link -- not the card around it.
- ONE action. The next screenshot will show you the result.
- Click what is actually visible. Do not invent a control that is not there.
- Say "done" as soon as the task is genuinely complete — and only then.
- Say "fail" if you are stuck, rather than clicking randomly.
- If something is already in the state the task wants, that is "done"."""

SAFE_ACTIONS = {"click", "double_click", "right_click", "type", "press",
                "scroll", "wait", "done", "fail", "look"}


@dataclass
class Step:
    n: int
    action: str
    why: str
    detail: str = ""
    ok: bool = True

    def line(self) -> str:
        mark = "" if self.ok else " [FAILED]"
        tail = f" — {self.detail}" if self.detail else ""
        return f"{self.n}. {self.action}{tail}{mark}  ({self.why})"


@dataclass
class Outcome:
    done: bool
    reason: str
    steps: list[Step] = field(default_factory=list)
    seconds: float = 0.0

    def report(self) -> str:
        head = ("completed" if self.done else "stopped") + f" after {len(self.steps)} step(s)"
        body = "\n".join("  " + s.line() for s in self.steps[-14:])
        return f"{head} in {self.seconds:.0f}s: {self.reason}\n{body}"


class Operator:
    def __init__(self, assistant):
        self.a = assistant

    async def run(self, goal: str, app: str = "", max_steps: int = 25) -> Outcome:
        from . import stage
        try:
            return await self._run(goal, app, max_steps)
        except stage.InUse as e:
            return Outcome(False, str(e))
        finally:
            await asyncio.to_thread(stage.done)

    async def _run(self, goal: str, app: str, max_steps: int) -> Outcome:
        from . import stage
        self._app_name = app or "desktop"
        self._healed_this_step = False
        from ..brain.providers import Capability
        from . import input_win as win
        from . import monitors as mon
        from . import safety, tier2_uia as t2
        from .screen import capture
        from .tier3_vision import VisionTier

        t0 = time.time()
        steps: list[Step] = []
        vision = VisionTier(self.a)
        from . import play, reflex
        # A goal that names its program is about that program, whatever is in front just now.
        app = app or await asyncio.to_thread(reflex.named_app, goal)
        self._app_name = app or "desktop"
        heard = play.asked(goal) or (play.asked(f"{goal.strip().rstrip('.')} on spotify") if "spotify" in app.lower() else None)
        if heard:
            out = await asyncio.to_thread(play.act, *heard)
            if out is not None:
                return Outcome(out[0], out[1], [Step(1, heard[0], "asked Windows and the player directly", ok=out[0])], time.time() - t0)

        target = None
        if app:
            target = mon.find_window(app)
            hwnd = await asyncio.to_thread(reflex.bring, app) or (target.hwnd if target else 0)
            if not hwnd:
                return Outcome(False, f"no window matching {app!r}, and I could not open it by that name "
                                      f"(list_windows shows what is open)", steps, 0)
            stage.work_on(hwnd)
            if not _without(goal, app).strip(" .!"):
                await asyncio.to_thread(stage.reveal, hwnd)
                return Outcome(True, f"{app} is open", [Step(1, "open", "that was all")], time.time() - t0)
        elif not stage.working():
            stage.work_on(stage.target_window())

        abort = safety.AbortWatch(str(self.a.cfg.get("desktop.abort_key", "esc")))
        abort.reset()
        history: list[str] = []
        last_sig = None
        stuck = 0
        force_vision = False
        self._acted, self._doubts = 0.0, 0
        self._did: list[dict] = []           # what worked, to be done without a model next time
        with reflex.Eye(stage.target_window()) as self.eye:
            known = await self._from_memory(goal, app, steps)
            if known is not None:
                known.seconds = time.time() - t0
                return known
            out = await self._loop(goal, app, max_steps, steps, history, abort, vision, t0, target, last_sig, stuck, force_vision)
            if out.done:
                self._keep(goal, app)
            return out

    async def _loop(self, goal, app, max_steps, steps, history, abort, vision, t0, target, last_sig, stuck, force_vision) -> Outcome:
        from . import input_win as win
        from . import monitors as mon
        from . import reflex, stage
        from . import tier2_uia as t2
        from .screen import capture
        for i in range(1, max(1, min(int(max_steps), 40)) + 1):
            if abort.tripped():
                return Outcome(False, "you pressed Esc twice", steps, time.time() - t0)
            if t2.has_password_field():
                return Outcome(False, "stopped: a password field has focus", steps,
                               time.time() - t0)

            # Re-find the window each pass: it may have moved or been replaced
            # by a dialog, and acting on a stale rectangle is how automation
            # clicks the wrong thing.
            if app and not stage.working():
                target = mon.find_window(app)
                again = reflex.window_of(app) or (target.hwnd if target else 0)
                if not again:
                    return Outcome(False, f"the {app} window has closed", steps, time.time() - t0)
                stage.work_on(again)
            hwnd = stage.target_window()
            if hwnd != self.eye.hwnd:
                self.eye.turn_to(hwnd)

            # ---- FAST PATH: the accessibility tree, ~300 ms and no vision ----
            # A screenshot plus a vision model is 10-20 s per step. The control
            # list is text, so the ordinary fast model can decide from it. Only
            # fall back to pixels when the tree genuinely does not contain what
            # is needed.
            if not force_vision:
                controls = (await asyncio.to_thread(self.eye.until, lambda rows: rows, 1.5, self._acted) or [])[:220]

                # ---- INSTANT PATH: no model at all --------------------------
                # If the goal plainly names a control that exists, just do it.
                # This is Opensky's exact-match tier applied to the tree: the
                # common case ("play Kshana", "click Lyrics", "open Settings")
                # resolves in under a second with zero tokens. Only attempted on
                # the first step, because after that the goal no longer
                # describes the *next* action.
                if controls and i == 1 and not history:
                    rest = _without(goal, app)
                    direct = _direct_target(rest, controls) if _is_single_action(rest) else None
                    if direct is not None:
                        before = stage.look(hwnd)
                        await asyncio.to_thread(t2.use, direct, hwnd)
                        detail = f"{direct.name[:40]!r} at {direct.center}"
                        steps.append(Step(i, "click",
                                          "the goal names this control directly", detail))
                        history.append(f"{i}. clicked {direct.name[:40]!r}")
                        self._note("click", direct)
                        if _is_single_action(_without(goal, app)):
                            # "Click the Lyrics button" is finished the moment
                            # Lyrics is clicked. Spending a model round to be
                            # told so costs ~5 s and adds nothing, so a
                            # single-action goal that resolved directly returns
                            # straight away. Anything compound still verifies.
                            return Outcome(True, f"clicked {direct.name[:60]!r}",
                                           steps, time.time() - t0)
                        await asyncio.to_thread(stage.settle, before, hwnd)
                        continue

                if controls:
                    # Mark what cannot be clicked. Without this the model picks
                    # a greyed-out control, fails, and tries the same one again.
                    listing = _listing(controls)
                    progress = ("So far:\n" + "\n".join(f"  {h}" for h in history[-6:])
                                if history else "Nothing done yet.")
                    if stuck >= 2:
                        progress += ("\nWARNING: the screen has not changed since your "
                                     "last actions. Whatever you are trying is not "
                                     "working. Do something DIFFERENT now -- a different "
                                     "control, a keyboard route, or answer fail. Do not "
                                     "repeat it.")
                    raw = await self._ask_fast(
                        UIA_PROMPT.format(goal=goal, controls=listing, progress=progress))
                    obj = _json_object(raw) or {}

                    # A batch of steps, or a single step for older-style replies.
                    batch = obj.get("steps")
                    if not isinstance(batch, list) or not batch:
                        batch = [obj] if obj.get("action") else []
                    if not batch:
                        force_vision = True
                        continue

                    seen = stage.look(hwnd)
                    outcome = await self._run_batch(batch[:6], controls, win, steps,
                                                    history, i, max_steps)
                    if outcome is not None:
                        if outcome == "look":
                            force_vision = True
                            continue
                        if outcome == "retry":
                            force_vision = True
                            continue
                        return Outcome(outcome[0], outcome[1], steps, time.time() - t0)
                    stuck = stuck + 1 if stage.look(hwnd) == seen else 0
                    last_sig = None
                    continue

            # ---- SLOW PATH: pixels ----
            force_vision = False
            self._did = None                 # places on a picture are not worth remembering
            if not vision.available:
                return Outcome(False, "the control I need is not in the window's list, and no model that can see pictures is set up", steps, time.time() - t0)
            await asyncio.to_thread(stage.reveal, hwnd)
            l, t, r, b = stage._rect(hwnd)
            shot = await asyncio.to_thread(capture, region=(l, t, r - l, b - t) if r > l and b > t else None, max_edge=1280)
            before = stage.look(hwnd)
            self._acted = time.perf_counter()

            sig = _signature(shot.png_b64)
            stuck = stuck + 1 if sig == last_sig else 0
            last_sig = sig

            progress = ("So far:\n" + "\n".join(f"  {h}" for h in history[-6:])
                        if history else "Nothing done yet.")
            if stuck >= 3:
                progress += ("\nWARNING: the screen has not changed for 3 actions. "
                             "What you are doing is not working — try something else, "
                             "or say fail.")

            prompt = STEP_PROMPT.format(goal=goal, progress=progress,
                                        w=shot.width, h=shot.height)
            raw = await vision._ask(prompt, shot)
            obj = _json_object(raw) or {}
            action = str(obj.get("action", "")).lower().strip()
            why = str(obj.get("why", ""))[:160]

            if action not in SAFE_ACTIONS:
                steps.append(Step(i, "?", f"model returned {action!r}", ok=False))
                history.append(f"{i}. unreadable reply")
                if len(steps) >= 3 and all(not s.ok for s in steps[-3:]):
                    return Outcome(False, "the vision model kept returning unusable "
                                          "replies", steps, time.time() - t0)
                continue

            self.a.bus.emit(EventType.ACTION, kind="operator", step=i, of=max_steps,
                            describe=f"{action}: {why}")

            if action == "done":
                steps.append(Step(i, "done", why))
                return Outcome(True, why or "task complete", steps, time.time() - t0)
            if action == "fail":
                steps.append(Step(i, "fail", why, ok=False))
                return Outcome(False, why or "the model could not continue", steps,
                               time.time() - t0)
            if action == "wait":
                steps.append(Step(i, "wait", why))
                history.append(f"{i}. waited")
                await asyncio.to_thread(stage.settle, before, hwnd, 1.4, 1.4)
                continue

            try:
                detail = await self._act(action, obj, shot, win)
            except Exception as e:
                steps.append(Step(i, action, why, f"{type(e).__name__}: {e}", ok=False))
                history.append(f"{i}. {action} failed")
                continue

            steps.append(Step(i, action, why, detail))
            history.append(f"{i}. {action} {detail} ({why})")
            await asyncio.to_thread(stage.settle, before, hwnd, 1.0, 0.4)

        return Outcome(False, f"used all {max_steps} steps without finishing", steps,
                       time.time() - t0)

    async def _run_batch(self, batch: list, controls, win, steps: list,
                         history: list, start_index: int, max_steps: int):
        """Carry out a predicted sequence without going back to the model.

        Returns None to continue the loop, "look"/"retry" to re-observe, or a
        (done, reason) pair to finish. The batch stops the moment something
        fails: later steps assume the earlier ones worked, so pressing on
        after a miss types into the wrong place.
        """
        from . import reflex, stage
        from . import tier2_uia as t2
        n = start_index
        self._healed_this_step = False
        hwnd = stage.target_window()
        # Ids belong to the list the model saw. Remember what each one was, so
        # it can still be found after an earlier step redrew the window.
        for raw in batch:
            c = next((c for c in controls if isinstance(raw, dict) and str(c.index) == str(raw.get("id"))), None)
            said = str(raw.get("name") or "").strip() if isinstance(raw, dict) else ""
            if said and (c is None or t2._score(c.name, said) < 0.6):
                # Quick models slip by a number. The words they wrote are what they meant.
                c = next((x for x in controls if x.name.lower() == said.lower() and x.enabled), None)
            if c is not None:
                same = [x.index for x in controls if (x.name, x.role) == (c.name, c.role)]
                raw["_is"] = (c.name, c.role, same.index(c.index))
        changed = True
        for at, raw in enumerate(batch):
            if not isinstance(raw, dict):
                continue
            action = str(raw.get("action", "")).lower().strip()
            why = str(raw.get("why", ""))[:160]
            if action not in SAFE_ACTIONS:
                continue
            if action == "look":
                return "look"
            if action == "done":
                if at and not changed:
                    return None              # announced in advance, and nothing happened: look again
                sees = str(raw.get("sees") or "").strip()
                if DOUBT.search(why) and self._doubts < 2:      # "done, but the display shows 161": it is not
                    self._doubts += 1
                    history.append(f"{n}. NOT done, by your own words: {why[:120]}. Put it right.")
                    return None
                if not sees:
                    self._did = None         # nothing to check it by: it counts this time, but it is not learnt
                if sees:                     # checked, not believed
                    if not await asyncio.to_thread(self.eye.until, reflex.shows(sees), 1.5, self._acted):
                        history.append(f"{n}. NOT done yet: {sees[:60]!r} is not on screen")
                        return None
                    if self._did is not None:
                        self._did.append({"act": "see", "name": sees})
                steps.append(Step(n, "done", why, f"{sees[:60]!r} is on screen" if sees else ""))
                return (True, why or "task complete")
            if action == "fail":
                steps.append(Step(n, "fail", why, ok=False))
                return (False, why or "could not continue")
            before = stage.look(hwnd)
            if action == "wait":
                ms = max(0, min(int(raw.get("ms", 600)), 6000))
                steps.append(Step(n, "wait", why, f"{ms}ms"))
                await asyncio.to_thread(stage.settle, before, hwnd, ms / 1000, ms / 1000)
                n += 1
                continue
            try:
                detail = await self._act_uia(action, raw, controls, win)
            except stage.InUse:
                raise
            except Exception as e:
                msg = f"{type(e).__name__}: {e}"
                steps.append(Step(n, action, why, msg, ok=False))
                history.append(f"{n}. {action} FAILED: {e}")
                mem = getattr(self.a, "failures", None)
                tgt = str(raw.get("id") or raw.get("text") or raw.get("combo") or "")
                if mem is not None:
                    mem.record(action, tgt, self._app_name, str(e)[:200])
                if "disabled" in str(e).lower():
                    return (False, str(e))

                # Self-heal and retry ONCE before handing back to the model.
                if not self._healed_this_step:
                    self._healed_this_step = True
                    fixed = await self._self_heal(win)
                    history.append(f"{n}. recovering: {fixed}")
                    self.a.bus.emit(EventType.STATUS,
                                    text=f"recovering after a failed {action}: {fixed}")
                    controls = await asyncio.to_thread(self.eye.until, lambda rows: rows, 1.0, time.perf_counter()) or controls
                    try:
                        detail = await self._act_uia(action, raw, controls, win)
                    except stage.InUse:
                        raise
                    except Exception:
                        return "retry"
                    steps.append(Step(n, action, why + " (after recovery)", detail))
                    history.append(f"{n}. {action} {detail} (recovered)")
                    if mem is not None:
                        mem.clear_success(action, tgt, self._app_name)
                    n += 1
                    await asyncio.to_thread(stage.settle, before, hwnd)
                    continue
                return "retry"
            steps.append(Step(n, action, why, detail))
            history.append(f"{n}. {action} {detail}")
            n += 1
            if n - start_index >= max_steps:
                break
            # The eye has been reading all along. The next step starts when its own target is in
            # sight; only where nothing is named does the window get a moment to react.
            self._acted = time.perf_counter()
            self.eye.touch()
            follow = batch[at + 1] if at + 1 < len(batch) and isinstance(batch[at + 1], dict) else {}
            aimed = follow.get("_is") or follow.get("name")
            if aimed and action != "press":
                changed = True
                rows = await asyncio.to_thread(self.eye.until, lambda rows: _meant(follow, rows) and rows, 3.0, self._acted)
            else:
                changed = await asyncio.to_thread(stage.settle, before, hwnd, _settle_for(action, raw) * 1.5, 0.15)
                rows = await asyncio.to_thread(self.eye.until, lambda rows: rows, 1.0, self._acted) if follow else None
            controls = rows or self.eye.controls or controls
        return None

    # -- what worked once ---------------------------------------------------
    def _note(self, act: str, ctrl=None, text: str = "") -> None:
        if self._did is not None:
            self._did.append({"act": act, "name": ctrl.name if ctrl is not None else "", "role": ctrl.role if ctrl is not None else "", "text": text})

    def _book(self):
        from pathlib import Path
        return Path(str(self.a.cfg.get("paths.logs"))).parent / "state" / "reflexes.json"

    @staticmethod
    def _page(goal: str, app: str) -> str:
        return " ".join("".join(c if c.isalnum() else " " for c in f"{app} {goal}".lower()).split())

    def _keep(self, goal: str, app: str) -> None:
        """Steps that led to the goal, by the names of the controls. Nothing that sends, pays or deletes."""
        from ..kernel import jsonstate
        did = self._did
        if not did or not app or len(did) > 12 or ONCE.search(goal) or any(ONCE.search(d["name"]) or d["act"] not in ("see", "type", "press") and not d["name"] for d in did):
            return
        book = jsonstate.load(self._book(), {}) or {}
        book.pop(self._page(goal, app), None)
        book[self._page(goal, app)] = did
        jsonstate.save(self._book(), dict(list(book.items())[-200:]))

    async def _from_memory(self, goal: str, app: str, steps: list) -> Outcome | None:
        """The same goal again: straight through, no model. None = not known, or it did not fit this time."""
        from ..kernel import jsonstate
        from . import reflex, stage
        book = jsonstate.load(self._book(), {}) or {}
        did = book.get(self._page(goal, app)) if app and not ONCE.search(goal) else None
        if not did:
            return None
        for n, d in enumerate(did, 1):
            try:
                said = await asyncio.to_thread(reflex.do, self.eye, reflex.Do(d["act"], d.get("name", ""), d.get("role", ""), d.get("text", ""), wait=2.5))
            except stage.InUse:
                raise
            except Exception as e:
                book.pop(self._page(goal, app), None)        # the app looks different now: learn it anew
                jsonstate.save(self._book(), book)
                self.a.bus.emit(EventType.STATUS, text=f"the steps I knew no longer fit ({str(e)[:80]}); looking again")
                self._acted = time.perf_counter()
                return None
            steps.append(Step(n, d["act"], "known from last time", said))
        return Outcome(True, steps[-1].detail or "done", steps)

    async def _self_heal(self, win) -> str:
        """Try to get back to a sane state after a step fails.

        Most failures are staleness, not impossibility: the control list was
        captured a moment ago, the window lost focus, a dialog appeared. Fixing
        those costs a few hundred milliseconds; going back to the model costs
        two seconds and often produces the same failing plan again.
        """
        from . import monitors as mon
        from . import tier2_uia as t2
        notes = []

        # Re-focus the app we are supposed to be driving.
        if self._app_name and self._app_name != "desktop":
            w = mon.find_window(self._app_name)
            if w is not None:
                from . import stage
                await asyncio.to_thread(stage.reveal, w.hwnd)
                notes.append("brought the window back")
                t2.invalidate(w.hwnd)
            else:
                notes.append("the window has gone")
        else:
            t2.invalidate()

        # Clear a stray menu or tooltip that is intercepting clicks.
        try:
            if _overlay_open():
                await asyncio.to_thread(win.press, "escape")
                await asyncio.sleep(0.1)
                notes.append("closed an overlay")
        except Exception:
            pass

        return "; ".join(notes) or "re-read the screen"

    async def _ask_fast(self, prompt: str) -> str:
        """The quick models side by side: the first usable plan wins. The ordinary one stands behind them."""
        from ..brain.providers import Message
        duo = getattr(self.a, "duo", None)
        if duo is not None and duo.on:
            msgs = [Message(role="system", content="You reply with JSON only."), Message(role="user", content=prompt)]
            cfg = self.a.cfg.get("desktop.planners") or ["jan-fast", "jan-talk"]
            left = {asyncio.create_task(duo._say(str(m), msgs, 14, 700, 0.0)) for m in cfg}
            try:
                while left:
                    done, left = await asyncio.wait(left, return_when=asyncio.FIRST_COMPLETED)
                    for t in done:
                        got = _json_object(t.result() or "") or {}
                        if got.get("steps") or got.get("action"):
                            return t.result()
            finally:
                for t in left:
                    t.cancel()
        out = ""
        async for ch in self.a.router.stream(
                [Message(role="system", content="You reply with JSON only."),
                 Message(role="user", content=prompt)],
                tools=None, temperature=0.0):
            out += ch.text
        return out

    async def _act_uia(self, action: str, obj: dict, controls, win) -> str:
        """Act on a control chosen from the accessibility tree."""
        from . import reflex, stage
        from . import tier2_uia as t2
        hwnd = stage.target_window()
        match = None
        if obj.get("_is"):
            name, role, nth = obj["_is"]
            same = [c for c in controls if (c.name, c.role) == (name, role)]
            match = same[min(nth, len(same) - 1)] if same else None
        elif obj.get("name"):
            match = _meant(obj, controls) or await asyncio.to_thread(self.eye.until, lambda rows: _meant(obj, rows), 2.5)
            if match is None:
                raise ValueError(f"{str(obj['name'])[:50]!r} did not appear")
        if action in ("click", "double_click", "right_click"):
            if match is None:
                raise ValueError(f"no control with id {obj.get('id')}" if obj.get("id") is not None else "no control id given")
            if not match.enabled:
                raise ValueError(f"{match.name!r} is disabled")
            button = "right" if action == "right_click" else "left"
            await asyncio.to_thread(t2.use, match, hwnd, button, 2 if action == "double_click" else 1)
            self._note(action, match) if button == "left" else setattr(self, "_did", None)
            return f"{match.name[:40]!r} at {match.center}"
        if action == "type":
            text = str(obj.get("text", ""))
            where = await asyncio.to_thread(t2.write, text, match, hwnd)
            self._note("type", match, text)
            return f"{text[:50]!r} into {where}"
        if action == "press":
            combo = str(obj.get("combo", "")).strip().replace(" ", "+")
            await asyncio.to_thread(reflex.press, combo, hwnd)       # to this program, or not at all
            self._note("press", None, combo)
            return combo
        if action == "scroll":
            await asyncio.to_thread(t2.wheel, int(obj.get("amount", -3)), hwnd)
            return str(obj.get("amount", -3))
        raise ValueError(f"no handler for {action}")

    async def _act(self, action: str, obj: dict, shot, win) -> str:
        if action in ("click", "double_click", "right_click"):
            from .tier3_vision import point_from
            point = point_from(obj, shot)
            if point is None:
                raise ValueError("no usable coordinates in the reply")
            x, y = shot.to_screen(*point)
            vx, vy, vw, vh = win.virtual_screen()
            if not (vx <= x <= vx + vw and vy <= y <= vy + vh):
                raise ValueError(f"({x},{y}) is off every screen")
            button = "right" if action == "right_click" else "left"
            from . import tier2_uia as t2
            await asyncio.to_thread(t2.tap, x, y, button, 2 if action == "double_click" else 1)
            return f"at ({x},{y})"
        if action == "type":
            text = str(obj.get("text", ""))
            from . import stage
            from . import tier2_uia as t2
            where = await asyncio.to_thread(t2.write, text, None, stage.target_window())
            return f"{text[:50]!r} into {where}"
        if action == "press":
            combo = str(obj.get("combo", "")).strip().replace(" ", "+")
            from . import reflex, stage
            await asyncio.to_thread(reflex.press, combo, stage.target_window())
            return combo
        if action == "scroll":
            amount = int(obj.get("amount", -3))
            from . import tier2_uia as t2
            await asyncio.to_thread(t2.wheel, amount)
            return str(amount)
        raise ValueError(f"no handler for {action}")


DOUBT = __import__("re").compile(r"(?i)\b(?:but|however|wait|instead of|wrong|incorrect|not (?:yet|correct|what|the)|should (?:be|have)|let me|error|failed)\b")
# Goals that must be decided anew each time.
ONCE = __import__("re").compile(r"(?i)\b(?:send|post|publish|pay|buy|order|checkout|purchase|delete|remove|uninstall|submit|transfer|book|call|reply|message|share|upload|bhej\w*|hata\w*)\b")


def _meant(raw: dict, rows: list):
    """The control one planned step is about, in the list as it is now."""
    from .reflex import pick
    if raw.get("_is"):
        name, role, nth = raw["_is"]
        same = [c for c in rows if (c.name, c.role) == (name, role)]
        return same[min(nth, len(same) - 1)] if same else None
    return pick(rows, str(raw.get("name") or ""), least=0.6) if raw.get("name") else None


def _listing(controls: list) -> str:
    """The controls as text, without the same thing three times over (a row, its box and its button)."""
    from .tier2_uia import EDITABLE
    pressable = {c.name for c in controls if c.role in ("Button", "Hyperlink", "CheckBox", "TabItem", "MenuItem", "RadioButton", "ListItem", "TreeItem", *EDITABLE)}
    out, last = [], None
    for c in controls:
        if not (c.name or c.role in EDITABLE) or c.role in ("Text", "Group", "Image", "DataItem", "Custom", "Thumb") and (c.name in pressable or len(c.name) < 2) or (c.name, c.role) == last:
            continue
        last = (c.name, c.role)
        out.append(f"  {c.index}. {c.role}: {c.name[:60] or '(no name)'}" + ("" if c.enabled else "   [DISABLED - cannot be clicked]"))
    return "\n".join(out[:150])


STOPWORDS = {"the", "a", "an", "my", "in", "on", "to", "for", "and", "please",
             "app", "application", "window", "button", "then", "now", "it",
             "open", "click", "press", "play", "start", "go", "show", "select",
             "launch", "run", "switch", "tap", "choose", "pick", "use"}


def _direct_target(goal: str, controls) -> object | None:
    """If the goal obviously names one visible control, return it.

    Deliberately conservative: it must be a strong, unambiguous match, because
    clicking the wrong thing is worse than taking the slow path. Requires a
    clear winner over the runner-up, so "play" does not pick between
    "Play" and "Playlists" by luck.
    """
    from .tier2_uia import _score
    words = [w for w in "".join(c if c.isalnum() or c.isspace() else " "
                                for c in goal.lower()).split()
             if w not in STOPWORDS and len(w) > 1]
    if not words:
        return None
    phrase = " ".join(words)

    # Also score the raw goal, so a control literally called "Go back" is found
    # even though "go" is a stop word.
    raw = " ".join("".join(c if c.isalnum() or c.isspace() else " "
                           for c in goal.lower()).split())
    scored = []
    for c in controls:
        if not c.name or not c.enabled:
            continue
        best = max(_score(c.name, phrase), _score(c.name, raw),
                   max((_score(c.name, w) for w in words), default=0.0))
        scored.append((best, c))
    if not scored:
        return None
    scored.sort(key=lambda t: (-t[0], t[1].area))
    top, runner = scored[0], (scored[1] if len(scored) > 1 else (0.0, None))
    if top[0] >= 0.75 and top[0] - runner[0] >= 0.12:
        return top[1]
    return None


SINGLE_ACTION = __import__("re").compile(
    r"(?i)^\s*(please\s+)?(click|press|tap|open|play|show|select|choose|go to|switch to|"
    r"focus)\b")
COMPOUND = __import__("re").compile(r"(?i)\b(and|then|after that|aur|phir)\b|,|&")


def _without(goal: str, app: str) -> str:
    """The goal without the program it is about: "open Calculator and work out 12 x 7" is not a click on "Calculator"."""
    import re
    if not app:
        return goal
    name = re.escape(app)
    s = re.sub(rf"(?i)^\s*(?:please\s+)?(?:open|launch|start|focus|switch to|go to|use)\s+(?:up\s+)?(?:the\s+|my\s+)?{name}(?:\s+app)?\s*(?:,|and then|and|then|to|aur)?\s*", "", goal)
    return re.sub(rf"(?i)\s*\b(?:in|on|from|using|inside)\s+(?:the\s+|my\s+)?{name}(?:\s+app)?\b", "", s).strip()


def _is_single_action(goal: str) -> bool:
    """True when carrying out one click plainly completes the goal."""
    g = (goal or "").strip()
    if COMPOUND.search(g):
        return False
    if len(g.split()) > 9:
        return False
    return bool(SINGLE_ACTION.match(g))


# How long the UI plausibly needs after each kind of action.
SETTLE = {"type": 0.05, "press": 0.12, "scroll": 0.30,
          "click": 0.55, "double_click": 0.65, "right_click": 0.45}
# Keys that change the whole view and therefore need longer.
NAVIGATION_KEYS = ("enter", "f5", "ctrl+t", "ctrl+w", "ctrl+r", "alt+tab", "ctrl+enter")


def _settle_for(action: str, raw: dict) -> float:
    base = SETTLE.get(action, 0.35)
    if action == "press":
        combo = str(raw.get("combo", "")).lower().replace(" ", "")
        if any(k in combo for k in NAVIGATION_KEYS):
            return 0.9          # the page is probably about to change
    return base


def _typing_target_ok() -> tuple[bool, str]:
    """Is the keyboard focus somewhere it is safe to type?"""
    from . import tier2_uia as t2
    info = t2.focused_field()
    if not info:
        return True, "an unknown field"       # no UIA: fall back to trusting it
    if info.get("is_password"):
        return False, "a password field"
    role = str(info.get("role", ""))
    name = str(info.get("name", ""))[:40]
    if role in ("Edit", "ComboBox", "Document", "Text", "Custom", "Pane"):
        return True, f"{role} {name!r}" if name else role
    return False, f"{role} {name!r}" if name else (role or "nothing editable")


def _overlay_open() -> bool:
    """A menu, tooltip or popup sitting over the window and eating clicks."""
    from . import tier2_uia as t2
    for c in t2.enumerate_controls(max_items=30, use_cache=False):
        if c.role in ("Menu", "MenuItem", "ToolTip") and c.area > 1000:
            return True
    return False
