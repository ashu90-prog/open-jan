"""Big goals, worked on in the background until they are done.

    planning -> the strong model cuts the goal into 2-8 steps, each with a "done when"
    running  -> one step at a time gets the full worker: tools, workbench, and the check by another model
    waiting  -> something runs elsewhere (a training, a coding agent): poll, stay cheap
    done     -> the files go to Documents/Jan, the report into the chat and the vault

A step that cannot be done makes the rest be planned anew with what was learned, twice at most.
Everything is written down after each step, so a restart goes on where it stopped.

* The owner always wins: a step starts only when no turn is going on, and what touches the PC waits its turn.
* Nothing is approved by itself: a step has the same permissions as the chat.
* It can always be stopped, together with what it started elsewhere.
* Bounded: at most MAX_STEPS steps, MAX_REPLANS new plans and a deadline.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import re
import time
from pathlib import Path

from ..brain.providers import Message
from ..kernel.bus import JOB
from ..kernel.events import EventType
from .mission import Mission, MissionStore, Watch
from .research import Researcher, is_research

TICK_SECONDS = 20
MAX_STEPS = 14
MAX_REPLANS = 2
STEP_LIMIT_S = 1500
DEFAULT_DEADLINE_H = 12.0

PLAN = """You plan work for {name}, an assistant that can: search and read the web, run real Python on a sealed workbench (data, documents, Excel, Word, PDF, slides, charts, web pages, programs, tests),
read the owner's notes and files, change files, use Windows, start a coding agent for big code projects, make videos.
Cut the GOAL into the fewest steps that surely reach it: 2 to 8. Each step is one piece of work with a result that can be seen, and later steps build on the files and facts of the earlier ones.
First find out what must be known, then make, then check the whole against the goal. The last step puts everything together and tests it against every point of the goal. No step for asking the owner, for planning, or for reporting.
Reply with ONLY JSON: {{"title": "<goal in 3-6 words>", "steps": [{{"title": "<3-8 words>", "do": "<everything the worker must know: exact file names, contents, limits, from the goal word for word>", "done_when": "<facts a program or a look can confirm>"}}]}}
It is {now}.
{about}"""

STEP = """You are working on ONE step of a bigger goal, alone, in the background. Nobody can answer questions now: decide sensibly yourself.

THE WHOLE GOAL
{goal}

FINISHED SO FAR
{past}

YOUR STEP NOW: {title}
{do}
Done when: {done_when}

AFTER THIS come other steps, not yours: {later}

Do this step completely, with your tools. Files from earlier steps are still on the workbench under their names: {files}
Leave new files there too, with plain names; they are put on the PC at the end. Do not save, open or show anything yourself, unless the step says so.
Finish with a short account for the next step: the facts and numbers you found with their sources, the exact names of files, decisions. Its LAST line is `STATUS: done`, or `STATUS: blocked - <what is in the way>` if it truly cannot be done."""


class MissionRunner:
    def __init__(self, assistant):
        self.a = assistant
        self.store = MissionStore(Path(str(assistant.cfg.get("paths.db"))))
        self._task: asyncio.Task | None = None
        self._step: dict[str, asyncio.Task] = {}
        self._wake = asyncio.Event()
        self.research = Researcher(self)      # these run beside the talk, on their own

    # -- lifecycle -----------------------------------------------------
    def start(self) -> None:
        if self._task is None:
            self._task = asyncio.create_task(self._loop(), name="missions")
            self.research.resume()

    async def stop(self) -> None:
        for t in [*self.research.live.values()]:
            t.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await t
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self.store.close()

    def resume_report(self) -> str:
        """What was still running when we were last shut down."""
        act = self.store.active()
        if not act:
            return ""
        return (f"{len(act)} mission(s) resumed from the last run:\n" +
                "\n".join("  " + m.summary().splitlines()[0] for m in act))

    # -- public API ------------------------------------------------------
    async def launch(self, goal: str, deadline_hours: float = DEFAULT_DEADLINE_H) -> Mission:
        m = self.store.create(goal)
        m.phase = "planning"
        m.note(f"mission accepted: {goal}")
        m.plan = [{"_deadline": time.time() + deadline_hours * 3600, "replans": 0}]
        self.store.save(m)
        self.a.bus.emit(EventType.STATUS, text=f"mission [{m.id}] accepted: {goal[:80]}")
        self.start()
        self._wake.set()
        return m

    def lines(self) -> list[str]:
        return [("a research that goes on until it has an answer: " if is_research(m) else "") + f"\"{(self._meta(m).get('title') or m.goal)[:80]}\" ({m.phase or m.status})"
                + (f", last thought: {m.log[-1]['text'][:200]}" if is_research(m) and m.log else "") for m in self.store.active()[:3]]

    @staticmethod
    def _meta(m: Mission) -> dict:
        return next((e for e in m.plan if isinstance(e, dict) and "_deadline" in e), {})

    @staticmethod
    def _steps(m: Mission) -> list[dict]:
        return [e for e in m.plan if isinstance(e, dict) and "do" in e]

    def list(self, active_only: bool = False) -> list[Mission]:
        return self.store.active() if active_only else self.store.all()

    def get(self, mid: str) -> Mission | None:
        return self.store.get(mid)

    async def cancel(self, mid: str) -> str:
        m = self.store.get(mid)
        if m is None:
            return f"no mission {mid}"
        if not m.active:
            return f"mission {mid} is already {m.status}"
        for w in m.watch:
            with contextlib.suppress(Exception):
                await self._cancel_watch(w)
        m.status = "cancelled"
        step = self._step.pop(mid, None)
        if step is not None:
            step.cancel()
        m.note("cancelled by the owner")
        self.store.save(m)
        return f"cancelled mission {mid} and its {len(m.watch)} external job(s)"

    # -- the loop --------------------------------------------------------
    async def _loop(self) -> None:
        while True:
            try:
                active = [m for m in self.store.active() if not is_research(m)]
                if not active:
                    await self._pause()
                    continue
                for m in active:
                    # Never compete with a live conversation.
                    while self.a.occupied:
                        await asyncio.sleep(3)
                    try:
                        await self._advance(m)
                    except asyncio.CancelledError:
                        if asyncio.current_task().cancelling():
                            raise
                        continue                      # the owner stopped this one
                    except Exception as e:
                        m.status = "failed"
                        m.error = f"{type(e).__name__}: {e}"
                        m.note(f"runner error: {m.error}")
                        self.store.save(m)
                        await self._finish(m)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.a.bus.emit(EventType.ERROR, text=f"background goal: {type(e).__name__}: {e}")
                await asyncio.sleep(5)
            if any(m.status in ("planning", "running") for m in self.store.active() if not is_research(m)):
                await asyncio.sleep(0.5)
            else:
                await self._pause()

    async def _pause(self) -> None:
        self._wake.clear()
        with contextlib.suppress(asyncio.TimeoutError):
            await asyncio.wait_for(self._wake.wait(), TICK_SECONDS)

    async def _advance(self, m: Mission) -> None:
        if self._expired(m):
            m.status = "failed"
            m.error = "deadline reached"
            m.note("the mission ran out of time")
            self.store.save(m)
            await self._finish(m)
            return

        if m.status == "planning":
            await self._do_plan(m)
        elif m.status == "waiting":
            await self._poll(m)
        elif m.status == "running":
            await self._run_step(m)

    def _expired(self, m: Mission) -> bool:
        for entry in m.plan:
            if isinstance(entry, dict) and "_deadline" in entry:
                return time.time() > float(entry["_deadline"])
        return False

    # -- phases ----------------------------------------------------------
    async def _think(self, system: str, user: str, tokens: int = 4000) -> str:
        out = ""
        async for ch in self.a.duo.strong().stream([Message(role="system", content=system), Message(role="user", content=user)], None, temperature=0.2, max_tokens=tokens):
            out += ch.text or ""
        return re.sub(r"(?s)<think>.*?</think>", "", out).strip()

    async def _plan(self, m: Mission, learned: str = "") -> list[dict]:
        cfg = self.a.cfg
        system = PLAN.format(name=cfg.get("identity.name", "Jan"), now=time.strftime("%A %d %B %Y, %H:%M"), about=self.a.duo._about(1500))
        user = f"GOAL:\n{m.goal}" + (f"\n\n{learned}\nPlan ONLY what is still to do from here, another way where it did not work." if learned else "")
        from ..brain.jobs import parse_json
        why = "no plan"
        for _try in range(3):
            try:
                d = parse_json(await self._think(system, user))
                rows = d.get("steps") if isinstance(d, dict) else d
                steps = [{"title": str(r.get("title") or r["do"])[:90], "do": str(r["do"])[:4000], "done_when": str(r.get("done_when", ""))[:800], "status": "pending", "result": ""} for r in rows][:8]
                if steps:
                    if isinstance(d, dict) and d.get("title"):
                        self._meta(m).setdefault("title", str(d["title"])[:80])
                    return steps
            except (ValueError, KeyError, TypeError, AttributeError) as e:
                why = f"{type(e).__name__}: {e}"
        raise RuntimeError(f"no usable plan came back ({why[:120]})")

    async def _do_plan(self, m: Mission) -> None:
        m.phase = "planning"
        self.store.save(m)
        steps = await self._plan(m)
        if self._gone(m):
            return
        m.plan = [self._meta(m), *steps]
        m.status = "running"
        self._show(m)
        m.note("plan: " + "; ".join(f"{i}. {s['title']}" for i, s in enumerate(steps, 1)))
        self.store.save(m)
        self.a.bus.emit(EventType.PLAN, mission=m.id, goal=m.goal, tasks=len(steps), describe="\n".join(f"{i}. {s['title']}" for i, s in enumerate(steps, 1)))

    def _gone(self, m: Mission) -> bool:
        """Stopped by the owner while this was thinking."""
        now = self.store.get(m.id)
        return now is None or now.status == "cancelled"

    def _show(self, m: Mission) -> None:
        steps = self._steps(m)
        at = next((i for i, s in enumerate(steps, 1) if s["status"] in ("pending", "running")), len(steps))
        m.phase = f"step {at} of {len(steps)}: {steps[at - 1]['title']}" if steps else m.phase

    async def _run_step(self, m: Mission) -> None:
        steps = self._steps(m)
        step = next((s for s in steps if s["status"] in ("pending", "running")), None)
        if step is None:
            await self._wrap_up(m)
            return
        step["status"] = "running"
        self._show(m)
        self.store.save(m)
        self.a.bus.emit(EventType.STEP, mission=m.id, describe=m.phase)
        from ..brain.duo import Work
        bench, w = getattr(self.a.ctx, "bench", None), Work(step["do"], away=True)
        i = steps.index(step)
        brief = STEP.format(goal=m.goal, title=step["title"], do=step["do"], done_when=step["done_when"] or "the result is there and correct",
                            past="\n\n".join(f"{n}. {s['title']} [{s['status']}]\n{s['result'][:1500]}" for n, s in enumerate(steps[:i], 1)) or "(nothing yet, this is the first step)",
                            later="; ".join(s["title"] for s in steps[i + 1:]) or "none, this is the last",
                            files=", ".join(self._meta(m).get("files", [])[:40]) or "none yet")

        async def go():
            JOB.set(w)
            try:
                said = await self.a._model_turn(f"{step['do']}\nDone when: {step['done_when']}", None, brief)
                return said, (bench.of_job()[0] if bench else [])
            finally:
                if self.a.duo._holder is w:              # it had the mouse: free again for the owner
                    self.a.duo._holder = None
                    self.a.duo._controls.release()
        t = self._step[m.id] = asyncio.create_task(go(), name=f"mission-{m.id}")
        try:
            said, made = await asyncio.wait_for(t, STEP_LIMIT_S)
        except asyncio.TimeoutError:
            said, made = f"STATUS: blocked - it took longer than {STEP_LIMIT_S // 60} minutes", []
        finally:
            self._step.pop(m.id, None)
        if self._gone(m):
            return
        blocked = re.search(r"(?im)^\W*STATUS\W+blocked\b\W*(.*)$", said) or (said.startswith(("No model answered", "(no reply)")) and re.match(r"(.*)", said))
        if said.startswith("No model answered") and step.get("tries", 0) < 3:
            step["tries"], step["status"] = step.get("tries", 0) + 1, "pending"
            m.note("no model answered; trying this step again in a minute")
            self.store.save(m)
            await asyncio.sleep(60 * step["tries"])
            return
        step["result"] = re.sub(r"(?im)^\W*STATUS\W+(?:done|blocked).*$", "", said).strip()[:4000]
        step["status"] = "failed" if blocked else "done"
        meta = self._meta(m)
        meta["files"] = [*dict.fromkeys([*meta.get("files", []), *made])]
        m.note(f"{step['title']}: " + (f"blocked - {blocked[1][:200]}" if blocked else "done") + (f"; files: {', '.join(made[:8])}" if made else ""))
        for kind, ref, tool in w.watch:
            m.watch.append(Watch(kind=kind, ref=ref, note=str(i)))
        if m.watch and not blocked:
            m.status, m.phase = "waiting", f"waiting for {m.watch[0].kind} {m.watch[0].ref}"
            self.store.save(m)
            return
        if blocked and meta.get("replans", 0) < MAX_REPLANS and len(steps) < MAX_STEPS:
            meta["replans"] = meta.get("replans", 0) + 1
            done = steps[:i + 1]
            fresh = await self._plan(m, "WHAT HAPPENED SO FAR:\n" + "\n".join(f"- {s['title']}: {s['status']}. {s['result'][:700]}" for s in done) + f"\nThe last one is blocked: {blocked[1][:400]}")
            if self._gone(m):
                return
            m.plan = [meta, *done, *fresh]
            m.note("new plan for the rest: " + "; ".join(s["title"] for s in fresh))
        self._show(m)
        self.store.save(m)

    async def _poll(self, m: Mission) -> None:
        still: list[Watch] = []
        for w in m.watch:
            state, detail = await self._check_watch(w)
            if state == "running":
                still.append(w)
                continue
            m.note(f"{w.kind}:{w.ref} -> {state}. {detail[:300]}")
            # Feed the external result back into the task that spawned it.
            steps = self._steps(m)
            if w.note.isdigit() and int(w.note) < len(steps):
                s = steps[int(w.note)]
                s["result"] = (s["result"][:2800] + f"\nWhat ran elsewhere ({w.kind} {w.ref}) ended: {state}. " + detail)[:4000]
        m.watch = still
        if not still:
            m.status = "running"
            m.phase = "external work finished"
        self.store.save(m)

    async def _check_watch(self, w: Watch) -> tuple[str, str]:
        """Returns (running|done|failed, detail)."""
        if w.kind == "agent":
            job = self.a.runner.jobs.get(w.ref)
            if job is None:
                return "failed", f"agent job {w.ref} is unknown"
            if job.status == "running":
                return "running", ""
            return ("done" if job.status == "done" else "failed"), job.result[:800]
        if w.kind in ("hf_job", "kaggle", "local"):
            from ..tools.builtin.compute import check_external
            return await check_external(self.a, w.kind, w.ref)
        return "done", "nothing to poll"

    async def _cancel_watch(self, w: Watch) -> None:
        if w.kind == "agent":
            await self.a.runner.stop(w.ref)
            return
        from ..tools.builtin.compute import cancel_external
        await cancel_external(self.a, w.kind, w.ref)

    # -- finishing ---------------------------------------------------------
    async def _wrap_up(self, m: Mission) -> None:
        """Files to the PC, and a report from what really happened."""
        steps, meta, files, where = self._steps(m), self._meta(m), [], ""
        m.phase = "putting it together"
        self.store.save(m)
        bench = getattr(self.a.ctx, "bench", None)
        if bench is not None:
            files = [f for f in meta.get("files", []) if (bench.home / f).is_file() and not re.search(r"(?i)(?:^|/)(?:zz_|test_|tmp|temp|check_|verify)|\.pyc$", f)]
        named = [f for f in files if not f.endswith((".json", ".py", ".txt", ".md")) or Path(f).name.lower() in m.goal.lower()]
        files = named or files                       # notes between the steps are not what was asked for
        if files:
            title = re.sub(r"[^\w -]", "", meta.get("title") or m.goal)[:50].strip() or m.id
            base = str(self.a.cfg.get("paths.jobs") or "") or str(Path.home() / "Documents" / "Jan")
            folder = Path(base) / f"{time.strftime('%Y-%m-%d')} {title}"
            r = await self.a.tools.call("workbench_save", {"names": files, "save_to": str(folder)})
            where = f"Saved in {folder}: {', '.join(files[:20])}" if r.ok else f"The files are ready but not saved on the PC yet, because saving was not allowed: {', '.join(files[:20])}. Say \"save them\" and I will." if "did not allow" in r.content else f"The files could not be saved on the PC: {r.content[:200]}"
            m.note(where)
        failed = [s for s in steps if s["status"] == "failed"]
        trace = "\n\n".join(f"{i}. {s['title']} [{s['status']}]\n{s['result'][:1800]}" for i, s in enumerate(steps, 1))
        try:
            report = await self._think(
                f"You are {self.a.cfg.get('identity.name', 'Jan')}. A big goal you worked on in the background is finished. Tell {self.a.cfg.get('identity.owner', 'the owner')} in simple English: the result first, with its real numbers and names, "
                "then what is still open or did not work, honestly. Do not list files, that comes after your text. Under 160 words. Say nothing that is not in the account below. Do not mention steps, status lines or a workbench. Complete sentences; a short list if it helps.",
                f"GOAL: {m.goal}\n\nACCOUNT:\n{trace[:12000]}", 900)
        except Exception as e:
            report = f"(could not write a summary: {e})\n\n{trace[:1500]}"
        m.report = report.strip() + (f"\n\n{where}" if where else "")
        last = steps[-1]["status"] if steps else "failed"
        m.status = "failed" if failed and last == "failed" else "done"
        m.error = "the goal was not fully reached" if m.status == "failed" else ""
        m.phase = f"{sum(s['status'] == 'done' for s in steps)} of {len(steps)} steps done"
        self.store.save(m)
        await self._finish(m)

    async def _finish(self, m: Mission) -> None:
        mins = m.elapsed / 60
        dur = f"{mins:.0f} min" if mins < 90 else f"{mins/60:.1f} h"
        headline = f"{'Research' if is_research(m) else 'Mission'} [{m.id}] {m.status} after {dur}"

        body = (f"**Goal:** {m.goal}\n\n**Status:** {m.status} after {dur}\n"
                + (f"**Cost:** ${m.cost_usd:.2f}\n" if m.cost_usd else "")
                + (f"**Error:** {m.error}\n" if m.error else "")
                + f"\n{m.report[:900] + chr(10) + '(whole report: Knowledge, Research ' + self._meta(m).get('title', '') + ')' if is_research(m) else m.report or '(no report)'}\n\n"
                + "<details><summary>Log</summary>\n\n"
                + "\n".join(f"- {time.strftime('%H:%M', time.localtime(e['t']))} {e['text']}"
                            for e in m.log[-30:])
                + "\n</details>")
        with contextlib.suppress(Exception):
            self.a.vault.write("Daily", time.strftime("%Y-%m-%d"),
                               f"### Mission {m.id}\n{body}", append=True)
        with contextlib.suppress(Exception):
            await self.a.tools.call("notify", {"title": headline,
                                               "message": (m.report or m.error or "")[:150]})
        self.a.bus.emit(EventType.JOB_FINISHED, mission=m.id, status=m.status,
                        seconds=round(m.elapsed, 1), result=(m.report or m.error)[:600],
                        agent="mission", job_id=m.id)
        if m.status != "cancelled":
            with contextlib.suppress(Exception):      # into the chat, between two turns, and spoken if the voice is on
                await self.a.duo._tell(m.report or f"{headline}. {m.error}", m.goal)
