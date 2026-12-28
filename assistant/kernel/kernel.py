"""The kernel: one object that owns every subsystem and runs the agent loop.

Turn shape
----------
    1. fast path   -- is this an exact desktop command? run it, no model.
    2. otherwise   -- build the prompt (map, not territory), stream the model.
    3. tool calls  -- execute, feed results back, loop (bounded).
    4. close out   -- persist the turn, speak it if voice is on.

The fast path matters more than it looks. "scroll down", "open downloads" and
"lock" are a large share of real requests, and answering them in microseconds
without a network call is what separates an assistant from a chat window.

Tool iterations are capped. An agent that loops on a failing tool should stop
and say so, not burn the owner's quota.
"""

from __future__ import annotations

import asyncio
import contextlib
import itertools
import time
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..brain import prompt as prompt_mod
from ..brain.providers import Capability, Message, ProviderError, ToolCall
from ..brain.router import Router, routes_from_config
from ..brain.shape import look_for
from ..desktop.controller import DesktopController
from ..executors.runner import AgentRunner
from ..memory.calendar import Calendar
from ..memory.failures import FailureMemory
from ..memory.store import Store
from ..tools.builtin import register_all
from ..tools.registry import Registry, Tool
from ..vault_ctx.index import SearchIndex
from ..vault_ctx.vault import Vault
from .bus import EventBus, FROM, JOB
from .config import Config, load_config
from .events import EventType, masked, masked_result

# A real UI task -- find the app, focus it, look, scroll, look again, click,
# verify -- is easily twenty steps. Eight was a cap set for chat, and it made
# Jan abandon jobs halfway with "too many tool rounds", which reads as the
# assistant giving up rather than the limit it actually is.
MAX_TOOL_ROUNDS = 60
# Only stop early if the model is clearly stuck repeating itself.
STUCK_REPEATS = 4


@dataclass
class Context:
    """What every tool is handed. `assistant` is the kernel itself, for the
    few tools that legitimately need the whole thing (workflows, missions)."""
    cfg: Config
    vault: Vault
    store: Store
    index: SearchIndex
    controller: DesktopController
    runner: AgentRunner
    bus: EventBus
    assistant: object = None
    missions: object = None
    browser: object = None
    label_sheet: object = None      # the current numbered-target listing
    failures: object = None         # what has already been tried and failed
    calendar: object = None         # dates Jan has been told about


class Assistant:
    def __init__(self, cfg: Config | None = None, preset: str | None = None):
        self.cfg = cfg or load_config(preset)
        self.bus = EventBus(Path(str(self.cfg.get("paths.logs"))) / "events")

        self.vault = Vault(Path(str(self.cfg.get("paths.vault"))))
        db = Path(str(self.cfg.get("paths.db")))
        self.store = Store(db)
        self.index = SearchIndex(db)
        self.failures = FailureMemory(db)
        self.calendar = Calendar(db)

        # UI supplies these; without them, anything needing approval is refused.
        self.ask_approval = None     # async (preview: str, code: str) -> bool
        self.on_text = None          # sync (delta: str) -> None

        self.controller = DesktopController(self.cfg, self.bus, confirm=self._confirm)
        self.runner = AgentRunner(self.cfg, self.bus)
        self.missions = None            # created in start(); needs a running loop
        self.ctx = Context(self.cfg, self.vault, self.store, self.index,
                           self.controller, self.runner, self.bus, assistant=self)
        self.ctx.failures = self.failures
        self.ctx.calendar = self.calendar

        self.tools = Registry(self.cfg, self.bus, approver=self._approve_tool)
        from ..automations import Automations
        from ..brain.experience import Experience
        from .undo import Undo
        self.tools.undo = self.undo = Undo(Path(str(self.cfg.get("paths.logs"))))
        self.experience = Experience(db, self.store)
        self.automations = Automations(self)
        self.long_results: dict[str, str] = {}     # full text of results that were cut
        self._turn: asyncio.Task | None = None
        register_all(self.tools, self.ctx)
        from ..skills_sys.loader import SkillBook
        self.skills = SkillBook(self)
        self.skills.refresh()

        primary, fallbacks = routes_from_config(self.cfg)
        self.router = Router(primary, fallbacks,
                             vision_model=str(self.cfg.get("brain.vision_model", "")),
                             on_event=self._router_event, hedge_s=float(self.cfg.get("brain.hedge_s", 6)))
        from collections import deque
        from ..brain.toolselect import ToolIndex
        self.tool_index = ToolIndex()
        self._recent_tools: deque = deque(maxlen=4)   # so "do that again" works
        self._voice = None
        self._last_activity = 0.0
        self._scheduler = None
        from ..scheduler.plan import Plan
        from ..telegram import Telegram
        self.plan, self.telegram = Plan(self), Telegram(self)
        self.ctx.telegram = self.telegram
        from ..brain.ways import Ways
        self.ways = Ways(self)
        from ..growth import Growth
        self.growth = self.ctx.growth = Growth(self)
        self.ambient = None
        self.persona = None
        self.heart = None
        self.busy = False
        from ..brain.duo import Duo
        self.duo = Duo(self)
        from ..brain.offer import Offers
        self.offers = Offers(self)
        from ..brain.learn import Learner
        from ..brain.tutor import Tutor
        self.tutor, self.learner = Tutor(self), Learner(self)
        self.live = False              # a window or voice is there to hear later answers
        self.worked_at = 0.0           # when a tool last did something

    # -- lifecycle -----------------------------------------------------
    async def _trim_loop(self) -> None:
        """Hand memory back to Windows once Jan has been quiet for a while.

        A desktop assistant is idle nearly all the time, and both Python and
        the embedded browser keep pages they have finished with. Waiting for
        Windows to reclaim them means it happens when the machine is already
        short of memory, which is the worst moment. The pages are clean, so
        anything still wanted faults straight back in.
        """
        from .memory_trim import trim
        idle_after = float(self.cfg.get("memory.trim_after_idle_s", 120))
        every = max(30.0, float(self.cfg.get("memory.trim_every_s", 300)))
        while True:
            try:
                await asyncio.sleep(every)
                quiet = time.time() - getattr(self, "_last_activity", 0.0)
                if quiet < idle_after:
                    continue
                res = await asyncio.to_thread(trim)
                if res.freed_mb >= 20:
                    self.bus.emit(EventType.STATUS,
                                  text=f"idle: {res.freed_mb:.0f} MB returned "
                                       f"to the system")
            except asyncio.CancelledError:
                return
            except Exception:
                # Trimming is an optimisation; never let it take the loop down.
                continue

    async def _reminder_loop(self) -> None:
        """Fire reminders from the file, not from a sleeping task.

        A task per reminder died with the process, so a reminder set before a
        restart was written down and never spoken; and cancelling one removed
        it from the file while its task slept on and fired anyway. Reading the
        file means what is written there is exactly what happens.
        """
        from .jsonstate import update
        path = Path(str(self.cfg.get("paths.logs"))).parent / "state" / "reminders.json"
        while True:
            try:
                await asyncio.sleep(3)
                if not path.exists():
                    continue
                now, due = time.time(), []

                def take(items):
                    due[:] = [r for r in (items or []) if float(r.get("due", 0)) <= now]
                    return [r for r in (items or []) if float(r.get("due", 0)) > now]

                # Peek first: rewriting the file every 3 s would be silly.
                from .jsonstate import load
                if not any(float(r.get("due", 0)) <= now for r in (load(path, []) or [])):
                    continue
                await asyncio.to_thread(update, path, take, [])
                for r in due:
                    late = (now - float(r["due"])) / 60
                    text = f"Reminder: {r.get('what', '')}" + (
                        f" (this was due {late:.0f} min ago)" if late > 2 else "")
                    self.bus.emit(EventType.ASSISTANT_TEXT, text=text, reminder=True)
                    await self.tools.call("notify", {"title": self.cfg.name, "message": text})
                    if self._voice is not None and getattr(self._voice, "active", False):
                        await self._voice.speak(text)
            except asyncio.CancelledError:
                return
            except Exception as e:
                self.bus.emit(EventType.ERROR, text=f"reminder failed: {e}")

    async def start(self, reindex: bool = True) -> None:
        self.bus.emit(EventType.STATUS, text=f"{self.cfg.name} starting")
        if reindex:
            await asyncio.to_thread(self._reindex)
        self.vault.build_map()
        try:
            import sys
            code = (Path(sys.executable) if getattr(sys, "frozen", False)
                    else Path(__file__))
            self.failures.forget_before(code.stat().st_mtime)
        except OSError:
            pass
        if self.cfg.get("voice.enabled"):
            await self.enable_voice()
        if self.cfg.get("missions.enabled", True):
            from ..missions.runner import MissionRunner
            self.missions = MissionRunner(self)
            self.ctx.missions = self.missions
            resumed = self.missions.resume_report()
            self.missions.start()
            if resumed:
                self.bus.emit(EventType.STATUS, text=resumed)
        from ..brain.persona import Persona
        self.persona = Persona(self)
        from ..brain.heart import Heart
        self.heart = Heart(self)
        from ..ambient import Ambient
        self.ambient = Ambient(self)
        if self.ambient.enabled:
            self.bus.emit(EventType.STATUS, text=self.ambient.start())
        if self.cfg.get("memory.auto_trim", True):
            self._trimmer = asyncio.create_task(self._trim_loop())
        self._reminders = asyncio.create_task(self._reminder_loop())
        self.automations.start()
        if self.cfg.get("scheduler.enabled", True):
            from ..scheduler.routines import Scheduler
            self._scheduler = Scheduler(self)
            self._scheduler.start()
            if self._scheduler.routines:
                self.bus.emit(EventType.STATUS,
                              text=f"{len(self._scheduler.routines)} routine(s) scheduled")

    def begin_plan(self) -> None:
        """Scheduled tasks and Telegram. Only for the Jan that stays open: a one-line command must not start films."""
        if self.plan.start():
            self.telegram.start()
            self.growth.start()

    def _reindex(self) -> dict:
        roots: list[tuple[Path, str]] = [(Path(str(self.cfg.get("paths.vault"))), "vault")]
        for src in (self.cfg.get("paths.context_sources") or []):
            roots.append((Path(src), "context"))
        rep = self.index.scan(roots)
        self.bus.emit(EventType.STATUS, text=f"index: {rep}")
        return rep

    async def shutdown(self) -> None:
        await self.growth.stop()
        await self.telegram.stop()
        await self.runner.cloud.stop()
        await self.plan.stop()
        self.duo.stop()
        for name in ("_reminders", "_trimmer"):
            task = getattr(self, name, None)
            if task is not None:
                task.cancel()
        await self.automations.stop()
        if self.ambient is not None:
            await self.ambient.stop()
        if self.missions is not None:
            await self.missions.stop()
        if getattr(self.ctx, "browser", None) is not None:
            from contextlib import suppress
            with suppress(Exception):
                await self.ctx.browser.close()
        if self._scheduler is not None:
            await self._scheduler.stop()
        for job in self.runner.running():
            await self.runner.stop(job.id)
        if self._voice is not None:
            await self._voice.disable()
        self.calendar.close()
        self.failures.close()
        self.experience.close()
        self.store.close()
        self.index.close()
        self.bus.close()

    # -- approvals -------------------------------------------------------
    async def _confirm(self, preview: str, code: str) -> bool:
        if self.ask_approval is None:
            return False
        self.bus.emit(EventType.APPROVAL_REQUEST, text=preview, code=code)
        ok = await self.ask_approval(preview, code)
        self.bus.emit(EventType.APPROVAL_RESULT, approved=ok)
        return ok

    async def _approve_tool(self, tool: Tool, args: dict) -> bool:
        shown = {k: (v[:160] + "…" if isinstance(v, str) and len(v) > 160 else v)
                 for k, v in args.items()}
        preview = (f"Tool: {tool.name}  [{tool.tier.value}]\n"
                   f"{tool.description.splitlines()[0]}\n\n"
                   f"Arguments:\n{json.dumps(shown, indent=2, ensure_ascii=False)[:800]}")
        return await self._confirm(preview, "")

    def _router_event(self, kind: str, data: dict) -> None:
        t = EventType.ERROR if kind == "error" else EventType.STATUS
        self.bus.emit(t, **data)

    # -- the turn ----------------------------------------------------------
    async def ask(self, text: str, images: list[str] | None = None) -> str:
        # Marks Jan as busy, so the idle memory trim holds off.
        self._last_activity = time.time()
        text = (text or "").strip()
        if not text:
            return ""
        self.bus.turn += 1
        from ..desktop import stage
        stage.begin()                # what Jan works on is decided anew for each request
        self.bus.emit(EventType.USER_INPUT, text=text)
        self.store.add_turn("user", text)
        self.busy = True
        try:
            if self.persona is not None:
                # Free: a regex pass over the message, no model call.
                self.persona.observe(text)
            if self.heart is not None:
                try:
                    self.heart.hear(text)
                except Exception as e:         # a feeling must never cost an answer
                    self.bus.emit(EventType.STATUS, text=f"heart: {type(e).__name__}: {e}")
            # Catch a date mentioned in passing ("her birthday is coming up")
            # and ask for it ONCE. Also free -- regex, no model call.
            self._pending_date_question = None
            try:
                q = self.calendar.notice(text)
                if q:
                    self._pending_date_question = q
            except Exception:
                pass
            heavy = self.heart is not None and self.heart.crisis
            from ..brain.duo import HALT, HOWS
            asks_progress = bool((self.duo.work or self.duo.jobs) and HOWS.search(text))
            if (self.duo.work or self.duo.jobs) and HALT.match(text):
                self.duo.stop()
                said = "Stopped."
                from ..desktop import play
                if play.recent() and (heard := await asyncio.to_thread(play.wants, text)) and heard[0] in ("it", "stop"):
                    r = await self.tools.call("media", {"action": "pause"})      # it had just put the music on
                    said = "Stopped. " + r.content
                self.store.add_turn("assistant", said)
                self.bus.emit(EventType.ASSISTANT_TEXT, text=said, fast_path=True)
                await self._maybe_speak(said)
                return said
            # "Should I ...?" "yes": that yes is the start of the job, not small talk.
            what, word = ("", "") if heavy or images else self.offers.takes(text)
            if what == "say":
                self.store.add_turn("assistant", word)
                self.bus.emit(EventType.ASSISTANT_TEXT, text=word, fast_path=True)
                await self._maybe_speak(word)
                return word
            lesson = not what and not heavy and not images and not asks_progress and self.tutor.takes(text)      # an answer in a lesson is not small talk
            fast = None if heavy or lesson or what else (None if images else await self._grow(text) or await self._sound(text) or await self._planned(text) or await self._hunt(text) or await self._swift(text)) or await self._fast_path(text)
            if fast is None and self.heart is not None and not images and not heavy and not asks_progress and not lesson and not what:
                fast = self.heart.small_talk(text)
            if fast is None and not images and not heavy and not lesson and not what:
                from ..brain.instant import answer as instant
                fast = await instant(self, text)
            if fast is not None:
                self.store.add_turn("assistant", fast)
                self.bus.emit(EventType.ASSISTANT_TEXT, text=fast, fast_path=True)
                await self._maybe_speak(fast)
                return fast
            began = time.time()
            self._turn = asyncio.create_task(self._two_minds(word or text, images, heavy, bool(what)))
            try:
                answer = await self._turn
                if self.heart is not None:
                    self.heart.did(time.time() - began, answer)
                    answer = self.heart.safe(answer)
            except Exception:
                if not heavy:
                    raise
                answer = self.heart.safe("")
            except asyncio.CancelledError:
                if asyncio.current_task().cancelling():
                    raise                          # Jan itself is shutting down
                answer = "Stopped."
                # Work the turn had already handed to the background stops too.
                if self.missions is not None:
                    for m in self.missions.list(active_only=True):
                        if m.created >= began:
                            await self.missions.cancel(m.id)
                            answer = f"Stopped, and cancelled the background mission: {m.goal[:80]}"
            self._note_facts(text)
            self.learner.nudge()
            self.store.add_turn("assistant", answer)
            if self.persona is not None and self.persona.should_distil():
                # Occasionally, in the background, fold what has been noticed
                # into the persona note. Never blocks the reply.
                asyncio.create_task(self._distil_persona())
            await self._maybe_speak(answer)
            if not heavy and not images and answer != "Stopped." and not lesson and not self.duo.works and not self.duo.jobs and not self.duo.started:
                self.offers.after(word or text, answer)
            return answer
        finally:
            self.busy = False
            self.bus.emit(EventType.DONE)

    @property
    def occupied(self) -> bool:
        """In a turn, or a job is still being done behind the talk: nothing else may act now."""
        return self.busy or bool(self.duo.works)

    def stop_turn(self) -> bool:
        """The Stop button: abandon the current answer, and stop talking."""
        if self._voice is not None:
            self._voice.hush()
        if self._turn is None or self._turn.done():
            return bool(self.duo.stop())
        self._turn.cancel()
        return True

    def _note_facts(self, text: str) -> None:
        from ..brain.experience import pick_facts
        if not self.cfg.get("memory.learn_facts", True):
            return
        known = {f.key.lower() for f in self.store.facts(limit=200)}
        for key, value in pick_facts(text):
            if key == "standing instruction":
                key = f"instruction: {value[:40]}"
            elif key in known:
                continue                           # do not overwrite what was set on purpose
            self.store.remember(key, value, source="said in chat", confidence=0.7)
            self.bus.emit(EventType.MEMORY_WRITE, text=f"noted: {key} = {value}")

    def suggestions(self) -> list[dict]:
        """Things worth raising, worked out from local facts only."""
        import shutil
        from datetime import date, timedelta
        from .jsonstate import load
        out, today = [], date.today().isoformat()
        state = Path(str(self.cfg.get("paths.logs"))).parent / "state"
        todo = [t for t in (load(state / "todo.json", []) or []) if not t.get("done")]
        late = [t for t in todo if t.get("due") and str(t["due"])[:10] < today]
        now = [t for t in todo if str(t.get("due") or "")[:10] == today]
        for t in (late + now)[:3]:
            out.append({"text": f"{'Overdue' if t in late else 'Due today'}: {t['task']}",
                        "ask": f"Help me with my to-do: {t['task']}"})
        if todo and not late and not now:
            out.append({"text": f"{len(todo)} to-do{'s' if len(todo) > 1 else ''}, next: {todo[0]['task']}",
                        "ask": "Show my todo list"})
        for e in self.calendar.upcoming(14)[:2]:
            out.append({"text": e.line(), "ask": f"Help me get ready for {e.title}"})
        for c in self.store.open_commitments()[:2]:
            out.append({"text": f"You said you would: {c.what}", "ask": f"Help me with: {c.what}"})
        soon = (date.today() + timedelta(days=3)).isoformat()
        for kind, word in (("bills", "Bill"), ("assignments", "Due")):
            rows = [r for r in (load(state / "records" / f"{kind}.json", []) or []) if str(r.get("due") or "9") <= soon]
            for r in sorted(rows, key=lambda r: r["due"])[:2]:
                out.append({"text": f"{word}: {r['name']}, {r['due']}",
                            "ask": f"Help me with {r['name']}, which is due {r['due']}"})
        free = shutil.disk_usage("C:/").free / 1e9
        if free < 15:
            out.append({"text": f"Only {free:.0f} GB free on C:", "ask": "What is using the space on C:?"})
        return out[:6]

    async def _grow(self, text: str) -> str | None:
        """Its own program: installing or undoing an improvement is the owner's word alone, so it is heard here and is no tool."""
        from ..growth import ASK
        phone = FROM.get() == "telegram"
        if (said := await asyncio.to_thread(self.growth.takes, text, phone)) is not None:
            return said
        if not ASK.search(text) or text.rstrip().endswith("?") or len(text.split()) < 3:
            return None
        res = await self.tools.call("improve_myself", {"what": text})
        return "That needs your yes in my window on the laptop first." if "got no yes" in res.content else res.content

    async def _planned(self, text: str) -> str | None:
        """"What is scheduled tomorrow?": read from the schedule itself, no model."""
        from ..scheduler.ahead import heard
        from ..studio.where import heard as where
        try:
            return await asyncio.to_thread(where, self.plan, text) or await asyncio.to_thread(heard, self.plan, text)
        except Exception as e:
            self.bus.emit(EventType.STATUS, text=f"schedule: {type(e).__name__}: {str(e)[:100]}; asking the model")
            return None

    async def _sound(self, text: str) -> str | None:
        """Music needs no model: found, started, stopped and checked with Windows in about a second.
        Through the tools like everything else, so what comes from the phone still passes the approval."""
        if not self.cfg.get("desktop.enabled", True) or self.tools.get("media") is None:
            return None
        from ..desktop import play, stage
        try:
            if await asyncio.to_thread(play.wants, text) is None:
                return None
            with stage.direct() if FROM.get() != "telegram" else contextlib.nullcontext():
                res = await self.tools.call("media", {"action": text})
        except Exception as e:
            self.bus.emit(EventType.STATUS, text=f"media: {type(e).__name__}: {str(e)[:100]}; asking the model")
            return None
        if not res.ok and "is not installed" in res.content:
            return None                    # another way may do: the model knows them
        if not res.ok and "got no yes" in res.content:
            return "That needs your yes in my window on the laptop first. Say it again when you are there, or switch on \"Always allow\" for Telegram."
        self.worked_at = time.time()
        return res.content

    async def _hunt(self, text: str) -> str | None:
        """"Find the downloads button": searched to the end, no talking model in between. "Click it" afterwards means that one."""
        if not self.cfg.get("desktop.enabled", True) or self.tools.get("find_button") is None:
            return None
        from ..desktop import hunt, stage
        got, old = hunt.asked(text), hunt.last
        if got is None and old is not None and time.time() - old.at < 180 and hunt.AGAIN.match(text.strip()):
            got = old.name, "", True
            if old.ctrl is None:                         # seen in the picture only: that very place
                self.worked_at, hunt.last = time.time(), None
                res = await self.tools.call("click_at", {"x": old.center[0], "y": old.center[1]})
                return f"I clicked {old.name}." if res.ok else res.content
        if got is None:
            return None
        with stage.direct() if FROM.get() != "telegram" else contextlib.nullcontext():
            res = await self.tools.call("find_button", {"name": got[0], "app": got[1], "press": got[2]})
        self.worked_at = time.time()
        return res.content

    async def _swift(self, text: str) -> str | None:
        """Plain orders, and requests that went well before: no model. Through the tools, so the phone still needs its yes."""
        if not self.cfg.get("desktop.enabled", True) or self.tools.get("act_now") is None:
            return None
        from ..desktop import stage, swift
        self.ways.heard(text)
        phone = FROM.get() == "telegram"
        began = time.time()
        try:
            acts = await asyncio.to_thread(swift.plan, text)
            with contextlib.nullcontext() if phone else stage.direct():
                if acts is None:
                    said = await self.ways.again(text)
                    if said is None:
                        return None
                else:
                    res = await self.tools.call("act_now", {"orders": [text]})
                    said = res.content
                    if not res.ok:
                        if "got no yes" in said:
                            return "That needs your yes in my window on the laptop first. Say it again when you are there, or switch on \"Always allow\" for Telegram."
                        if len(acts) == 1 and acts[0].do in ("click", "open", "type", "press", "show") or "not a plain order" in said:
                            return None            # the model may know another way
        except Exception as e:
            self.bus.emit(EventType.STATUS, text=f"plain orders: {type(e).__name__}: {str(e)[:100]}; asking the model")
            return None
        self.worked_at = time.time()
        self.bus.emit(EventType.ACTION_RESULT, text=said, tier="direct", ms=int((time.time() - began) * 1000))
        return said

    async def _translated(self, text: str) -> tuple[bool, str] | None:
        """A new wish: one quick model puts it into plain orders, then the hands do them all in one go."""
        import re
        from ..brain.ways import translate
        try:
            rows = await translate(self, text)
        except Exception:
            rows = None
        if not rows:
            return None
        if (job := JOB.get()) is not None:
            await self.duo.grip(job)
        said, calls, bunch = [], [], []

        async def do(name, args):
            r = await self.tools.call(name, args)
            calls.append((name, args))
            said.append(r.content.split("\n")[0] if name == "do_on_screen" else r.content)
            return r.ok
        for row in [*rows, ""]:
            m = re.match(r"(?i)do in ([^:]{2,30}): (.+)", row)
            if row and not m:
                bunch.append(row)
                continue
            if bunch and not await do("act_now", {"orders": bunch}):
                return False, " ".join(said)
            bunch = []
            if m and not await do("do_on_screen", {"goal": m[2], "app": m[1].strip()}):
                return False, " ".join(said)
        text_ = " ".join(said)
        self.ways.worked(text, calls, text_)
        return True, text_

    async def _fast_path(self, text: str) -> str | None:
        """Exact desktop commands never reach a model.

        Returning None hands the turn to the model. That happens whenever the
        fast path cannot *complete* the request -- not just when it fails to
        match it. "open a new tab in brave" starts with "open" but is a real
        instruction; answering it with a flat refusal, as this used to, makes
        the assistant look broken when the model would have handled it fine.
        """
        if not self.cfg.get("desktop.enabled", True) or FROM.get() == "telegram":      # from the phone everything goes past the approval
            return None
        from ..brain.desi import english
        from ..desktop import stage
        text = english(text) or text
        with stage.direct():         # typed by the owner just now: no waiting for their hands
            res = await self.controller.command(text)
        if res.text == "not a direct command":
            return None
        if not res.ok:
            # Could not carry it out -> escalate rather than refuse.
            self.bus.emit(EventType.STATUS,
                          text=f"fast path declined ({res.text[:80]}); asking the model")
            return None
        self.worked_at = time.time()
        self.bus.emit(EventType.ACTION_RESULT, text=res.text, tier=res.tier, ms=res.ms)
        import re
        said = re.sub(r"https?://(?:www\.)?([^\s?]{3,60}?)/?(?:\?\S*)?(?=\s|$)", r"\1", res.text)
        said = said.replace(" on my screen", "")
        return said if "\n" in said else said[:1].upper() + said[1:] + ("" if said[-1:] in ".!?" else ".")

    async def _two_minds(self, text: str, images, heavy: bool, agreed: bool = False) -> str:
        """Talk goes to the quick mind, thought to the strong one, work to the tool loop."""
        self.duo.started = False
        if self.duo.on and not images and not heavy and "[files given with this message" not in text and (said := await self.duo.research(text)):
            self.duo.started = True               # it only began: nothing to build on yet
            self.bus.emit(EventType.ASSISTANT_TEXT, text=said)
            return said
        if agreed and self.duo.on:
            return await self.duo.hands(text)
        if not images and not heavy and self.tutor.takes(text):
            said = await self.tutor.turn(text)
            self.bus.emit(EventType.ASSISTANT_TEXT, text=said, lesson=True)
            return said
        if self.duo.on and not images and not heavy and "[files given with this message" not in text:
            said = await self.duo.turn(text)
            if said:
                self.bus.emit(EventType.ASSISTANT_TEXT, text=said)
                return said
        if self.duo.on and not heavy:
            return await self.duo.hands(text, images)
        return await self._model_turn(text, images)

    async def _model_turn(self, text: str, images: list[str] | None, brief_: str = "") -> str:
        """One job with the tools. `brief_`: the job is a step of a bigger goal, and this is what it has to know; the chat is left out."""
        from ..brain.triage import triage as classify
        kind = classify(text)
        if kind.hint:
            self.bus.emit(EventType.STATUS,
                          text=f"request looks like: {kind.describe()}")
        done_so_far = ""
        if not brief_ and not images and kind.kind.value == "desktop" and self.cfg.get("desktop.enabled", True) and self.tools.get("act_now") is not None:
            if (out := await self._translated(text)) is not None:
                if out[0]:
                    self.bus.emit(EventType.ASSISTANT_TEXT, text=out[1])
                    return out[1]
                done_so_far = out[1]
        # Sketch a few approaches first, but only where it pays for itself --
        # never on a click or a lookup, where the extra ~1.5 s is a regression.
        brief = ""
        from ..brain.deliberate import sketch, worth_deliberating
        if worth_deliberating(text, kind.kind.value,
                              bool(self.cfg.get("brain.deliberate", True))):
            sk = await sketch(self, text)
            if sk.ok:
                brief = sk.brief()
                self.bus.emit(EventType.PLAN, kind="sketch", describe=sk.describe(),
                              ideas=sk.ideas, chosen=sk.chosen)
            elif sk.error:
                self.bus.emit(EventType.STATUS, text=f"sketch skipped: {sk.error[:80]}")

        messages = prompt_mod.build_messages(
            self.cfg, self.vault, self.store, text,
            controller=self.controller, runner=self.runner, images=images,
            triage_result=kind, _assistant=self, history_turns=0 if brief_ else 10)
        if brief_:
            messages[-1] = Message(role="user", content=brief_)
        if messages[-1].role == "user" and (beside := look_for(text) + self.duo.reply_in(text)):
            messages[-1] = Message(role="user", content=messages[-1].content + beside, images=messages[-1].images)
        if done_so_far:
            messages[-1] = Message(role="user", content=f"{messages[-1].content}\n\n[tried already, go on from there: {done_so_far[:500]}]", images=messages[-1].images)
        others = [] if brief_ else [w.text[:80] for w in (*self.duo.works, *self.duo.queue, *self.duo.jobs) if w.text != text]
        if others:
            busy = {w.text for w in (*self.duo.works, *self.duo.queue, *self.duo.jobs) if w.text != text}
            messages = [m for m in messages if not (m.role == "user" and m.content in busy)]
            messages[0] = Message(role="system", content=messages[0].content + "\n\n## Handled separately, not by you\n- "
                                  + "\n- ".join(others) + "\nDo and answer only the LAST message.")
        if brief:
            messages[0] = Message(role="system",
                                  content=messages[0].content + "\n\n" + brief)
        if self.heart is not None and self.heart.crisis:
            # Nothing else is added: no recipes, no skills, no tools.
            messages[0] = Message(role="system", content=self.heart.brief(text))
            out = ""
            try:
                async for ch in self.router.stream(messages, None, temperature=0.4):
                    out += ch.text or ""
            except ProviderError:
                pass
            return out.strip()
        if self.heart is not None and not brief_:
            messages[0] = Message(role="system",
                                  content=messages[0].content + "\n\n" + self.heart.brief(text))
        cal = self.calendar.brief()
        if cal:
            messages[0] = Message(role="system",
                                  content=messages[0].content + "\n\n" + cal)
        if getattr(self, "_pending_date_question", None) and not brief_:
            messages[0] = Message(
                role="system",
                content=messages[0].content +
                "\n\n## Ask this, briefly, at the end of your reply\n"
                + self._pending_date_question +
                "\nAsk it once, in one short sentence, after answering what "
                "they actually said. If they give you the date, save it with "
                "add_event.")
        past = self.experience.brief(text)
        if past:
            messages[0] = Message(role="system",
                                  content=messages[0].content + "\n\n" + past)
        playbook = self.skills.brief(text)
        if playbook:
            messages[0] = Message(role="system",
                                  content=messages[0].content + "\n\n" + playbook)
            if self.skills.last_used:
                self.bus.emit(EventType.STATUS,
                              text=f"using skill: {', '.join(self.skills.last_used)}")
        # Dead ends already walked, so they are not walked again.
        warn = self.failures.brief()
        if warn:
            messages[0] = Message(role="system",
                                  content=messages[0].content + "\n\n" + warn)

        from ..brain.toolselect import select
        asked = text
        if len(text.split()) < 6:
            # "and in brave?" only makes sense next to what came before it.
            asked = " ".join([t for r, t in self.store.recent_turns(4) if r == "user"][-2:]
                             + [text])
        skills = getattr(self, "skills", None)
        offered = select(self.tool_index, self.tools._tools, asked, hinted=kind.tools,
                         sticky=self._recent_tools,
                         limit=int(self.cfg.get("brain.max_offered_tools", 18)))
        if skills is not None:
            offered |= {n for n in skills.tools_for(text) if n in self.tools._tools}
        offered |= {n for n in self.experience.tools_for(text) if n in self.tools._tools}
        self.last_offered = sorted(offered)
        worked: list[tuple[str, dict]] = []
        last_failure, nudged, held, began = "", False, False, time.time()
        from ..brain.audit import Audit, second_look
        audit = Audit(self, text)

        from ..brain.duo import hard
        brain, me = self.router, JOB.get()
        if self.duo.on and me is not None and not images and (brief_ or hard(text)):
            brain = self.duo.strong()
            self.bus.emit(EventType.STATUS, text="a job for the stronger model")

        need = {Capability.TOOLS}
        if images:
            need.add(Capability.VISION)

        # Free plans count the room asked for as if it were used. Only writing needs much.
        import re
        room = int(self.cfg.get("brain.max_tokens", 4096))
        if not re.search(r"(?i)\b(?:write|draft|essay|code|script|file|report|letter|notes?|create|make|long|full|detail\w*|rewrite|translate)\b", text):
            room = min(room, 1500)
        if "workbench" in offered and hard(text):
            room = 8000                               # a whole program or page has to fit in one call
        final_text = ""
        recent_calls: list[str] = []
        for round_no in range(MAX_TOOL_ROUNDS):
            chunks_text = ""
            calls: list[ToolCall] = []
            job = JOB.get()
            if brain is self.router and self.duo.on and job is not None and not images and (nudged or round_no >= 5):
                brain = self.duo.strong()                 # more to it than it looked
                self.bus.emit(EventType.STATUS, text="handing this to the stronger model")
            if job is not None and job.notes:
                messages.append(Message(role="user", content="[said while you work on this, follow it] " + "; ".join(job.notes)))
                job.notes.clear()
            try:
                async for ch in brain.stream(
                        messages, self.tools.schemas(offered), need=need,
                        temperature=float(self.cfg.get("brain.temperature", 0.2)),
                        max_tokens=room):
                    if ch.text:
                        chunks_text += ch.text
                        self.bus.emit(EventType.ASSISTANT_DELTA, text=ch.text)
                        if self.on_text:
                            self.on_text(ch.text)
                    if ch.tool_call:
                        calls.append(ch.tool_call)
            except ProviderError as e:
                msg = f"No model answered. {e}"
                self.bus.emit(EventType.ERROR, text=msg)
                return msg

            if chunks_text.strip():
                final_text = chunks_text.strip() if calls else await self.duo.english(chunks_text.strip(), text)
                self.bus.emit(EventType.ASSISTANT_TEXT, text=final_text)

            if not calls:
                from ..brain.experience import only_promised, unearned, unfounded
                if not held and not worked and unearned(chunks_text, text):
                    held = True
                    messages.append(Message(role="assistant", content=chunks_text))
                    messages.append(Message(role="user", content=(
                        "[check] You say something was done, but no tool ran in this turn, so it was not. Do it now with "
                        "your tools. If the request itself makes no sense, it was probably misheard: say so and ask, do nothing.")))
                    continue
                from ..desktop.play import untrue
                try:
                    wrong = "" if nudged else await asyncio.to_thread(untrue, chunks_text, text)
                except Exception:
                    wrong = ""
                if wrong:
                    nudged = True
                    messages.append(Message(role="assistant", content=chunks_text))
                    messages.append(Message(role="user", content=f"[check] That is not true: {wrong}. " + ("A search page is not playing. Use the media tool with action play, song = what was asked for, and app = youtube for a video or spotify for a song" if wrong == "nothing is playing" else "Use the media tool with action pause") + ", and report what it says."))
                    continue
                if not held and only_promised(chunks_text):
                    held = True
                    messages.append(Message(role="assistant", content=chunks_text))
                    messages.append(Message(role="user", content=(
                        "[check] You said what you are going to do, but the turn ends here and nothing goes on after it. "
                        "Do it now with your tools, wait for the result, and then say what came out. "
                        "If it is already finished, say the result itself.")))
                    continue
                if not nudged and unfounded(chunks_text, last_failure):
                    # It is about to report success on something that failed.
                    nudged = True
                    messages.append(Message(role="assistant", content=chunks_text))
                    messages.append(Message(role="user", content=(
                        "[check] Your last action did not work: " + last_failure[:400] +
                        "\nEither do it another way now, or say plainly what did not work.")))
                    continue
                if JOB.get() is not None and (more := await second_look(self, audit, worked, chunks_text)):
                    messages.append(Message(role="assistant", content=chunks_text))
                    messages.append(Message(role="user", content=more))
                    room = max(room, 8000)
                    continue
                if worked and not last_failure:
                    self.ways.worked(text, worked, final_text or "")
                    self.experience.keep(text, worked, time.time() - began)
                return final_text or "(no reply)"

            # Record the assistant's tool-call turn, then each result.
            messages.append(Message(
                role="assistant", content=chunks_text,
                tool_calls=[{"id": c.id, "type": "function",
                             "function": {"name": c.name,
                                          "arguments": json.dumps(c.arguments)}}
                            for c in calls]))

            # Detect a genuine loop: the same call, with the same arguments,
            # several times running. That is stuck; a long task is not.
            import json as _json
            for call in calls:
                sig = f"{call.name}:{_json.dumps(call.arguments, sort_keys=True, default=str)[:160]}"
                recent_calls.append(sig)
            recent_calls = recent_calls[-STUCK_REPEATS:]
            if (len(recent_calls) == STUCK_REPEATS
                    and len(set(recent_calls)) == 1):
                self.bus.emit(EventType.STATUS,
                              text=f"stopping: {calls[0].name} repeated "
                                   f"{STUCK_REPEATS}x with identical arguments")
                return ((final_text or "")
                        + f"\n\n[stopped: I kept calling {calls[0].name} with the same "
                          f"arguments and getting nowhere. Tell me what to try instead.]")

            # Neighbouring reads run together; anything that acts runs alone, and
            # everything keeps the order the model asked for. Reads used to go
            # first, so "record this, then show me the list" showed the old list
            # and cost another round. Acting calls are never concurrent: two
            # clicks at once are nonsense, and terminator segfaults.
            from ..tools.registry import Tier

            async def run_one(c):
                job, tool = JOB.get(), self.tools.get(c.name)
                if job is not None:
                    from ..brain.duo import ACTS
                    if ACTS.match(c.name) or tool is not None and tool.tier is not Tier.SAFE:
                        await self.duo.grip(job)
                    job.steps.append(c.name)
                self.bus.emit(EventType.TOOL_CALL, name=c.name,
                              arguments=masked(c.name, c.arguments))
                return await self.tools.call(c.name, c.arguments)

            def reads(c):
                tool = self.tools.get(c.name)
                return tool is not None and tool.tier is Tier.SAFE

            results: dict[int, object] = {}
            for is_read, group in itertools.groupby(calls, reads):
                group = list(group)
                if is_read:
                    got = await asyncio.gather(*(run_one(c) for c in group))
                else:
                    got = [await run_one(c) for c in group]
                results.update({id(c): r for c, r in zip(group, got)})

            # Feed results back in the ORDER THE MODEL ASKED, whatever order
            # they actually completed in, or the conversation stops making
            # sense to it.
            for call in calls:
                result = results.get(id(call))
                if result is None:
                    continue
                if self.heart is not None:
                    self.heart.tool(result.ok)
                self.bus.emit(EventType.TOOL_RESULT, name=call.name, ok=result.ok,
                              text=masked_result(call.name, result.content[:400]), ms=result.data.get("ms"))
                # Learn from it either way: a failure is remembered, and a
                # success clears an earlier failure for the same route.
                target = str(call.arguments.get("name") or call.arguments.get("target")
                             or call.arguments.get("command")
                             or call.arguments.get("query") or "")[:120]
                app = str(call.arguments.get("app") or call.arguments.get("window") or "")
                if result.ok:
                    worked.append((call.name, masked(call.name, call.arguments)))
                    self.worked_at = time.time()
                    last_failure = ""
                    self.failures.clear_success(call.name, target, app)
                else:
                    last_failure = f"{call.name}: {result.content[:300]}"
                    self.failures.record(call.name, target, app, result.content[:300])
                self._recent_tools.append(call.name)
                if result.ok and result.data.get("watch") and me is not None:
                    me.watch.append((str(result.data.get("watch_kind", "local")), str(result.data["watch"]), call.name))
                offered.add(call.name)
                offered |= {n for n in result.data.get("tools", ())
                            if n in self.tools._tools}
                content = self._fit(result.content, call.id)
                # A screenshot comes back as an image, not text.
                img = result.data.get("image_b64")
                messages.append(Message(role="tool", content=content,
                                       tool_call_id=call.id, name=call.name))
                if img:
                    # Attach the image, but do NOT add VISION to the turn's
                    # requirements. Doing so rerouted every later round to the
                    # vision provider, which has no native tool API -- so the
                    # assistant announced itself "text-only" and stopped acting
                    # mid-task. Seeing is a job for the vision TOOLS
                    # (see_screen, find_on_screen), which return text; the agent
                    # loop must stay on whichever provider can call tools.
                    # A provider that cannot see simply has the image stripped.
                    messages.append(Message(role="user",
                                           content="(screenshot attached)", images=[img]))

            self._shrink(messages)

        return ((final_text or "")
                + f"\n\n[stopped after {MAX_TOOL_ROUNDS} steps — that is the hard safety "
                  f"limit, not a failure. Say 'keep going' and I'll continue.]")

    def _fit(self, text: str, call_id: str, cap: int = 8000) -> str:
        """Long results used to be cut in silence, so the model answered from
        half a file believing it was all of it."""
        if len(text) <= cap:
            return text
        rid = f"r{len(self.long_results) + 1}-{str(call_id)[-4:]}"
        self.long_results[rid] = text[:2_000_000]
        while len(self.long_results) > 12:
            self.long_results.pop(next(iter(self.long_results)))
        head = cap - 1200
        return (f"{text[:head]}\n\n[cut: {len(text) - head - 800} characters are missing here. "
                f"Read on with more_output(id=\"{rid}\", start={head})]\n\n{text[-800:]}")

    @staticmethod
    def _shrink(messages: list, keep: int = 8, budget: int = 60000) -> None:
        """On a long job, old tool output is dead weight resent every round."""
        total = sum(len(m.content or "") for m in messages)
        if total <= budget:
            return
        for i in range(1, max(1, len(messages) - keep)):
            m = messages[i]
            if m.role == "tool" and len(m.content) > 700:
                total -= len(m.content) - 560
                m.content = m.content[:500] + "\n[older output shortened; run the tool again if needed]"
            m.images = []
            if total <= budget:
                return

    async def _distil_persona(self) -> None:
        try:
            msg = await self.persona.distil()
            self.bus.emit(EventType.STATUS, text=f"persona: {msg}")
        except Exception:
            pass

    # -- voice ---------------------------------------------------------------
    async def enable_voice(self) -> str:
        from ..voice.manager import VoiceManager
        if self._voice is None:
            self._voice = VoiceManager(self.cfg, self.bus, on_utterance=self._on_utterance,
                                        vault=getattr(self, "vault", None), on_stop=self.stop_turn)
        return await self._voice.enable()

    async def disable_voice(self) -> str:
        if self._voice is None:
            return "voice was not on"
        return await self._voice.disable()

    @property
    def voice_on(self) -> bool:
        return self._voice is not None and self._voice.active

    async def _on_utterance(self, text: str) -> None:
        self.bus.emit(EventType.TRANSCRIPT, text=text)
        answer = await self.ask(text)
        # The window shows typed answers from the reply to its own request; a
        # spoken one has no such request, so it is sent as an event.
        self.bus.emit(EventType.VOICE_STATE, state="answered", text=answer)

    async def _maybe_speak(self, text: str) -> None:
        if not text or self._voice is None or not self.cfg.get("voice.speak_replies") or FROM.get() == "telegram":
            return
        # Beside the turn, not in it: the words show at once and a new request can be made.
        old = getattr(self, "_speech", None)
        if old is not None and not old.done():
            self._voice.hush()
            with contextlib.suppress(Exception):
                await asyncio.wait_for(asyncio.shield(old), 3)
        self._speech = asyncio.create_task(self._voice.speak(text), name="speech")

    # -- introspection ---------------------------------------------------------
    def health(self) -> dict:
        return {
            "name": self.cfg.name,
            "providers": [f"{p.id}:{p.model}" for p in self.router.available()],
            "tools": len(self.tools.names()),
            "agents": self.runner.available_names(),
            "desktop": self.controller.capabilities(),
            "index": self.index.stats(),
            "memory": self.store.stats(),
            "voice": {"enabled": bool(self.cfg.get("voice.enabled")), "active": self.voice_on},
            "missions": (self.missions.store.stats() if self.missions else {}),
            "ambient": (self.ambient.stats() if self.ambient else {}),
            "persona": (self.persona.stats() if self.persona else {}),
            "failures": self.failures.stats(),
            "calendar": self.calendar.stats(),
        }
