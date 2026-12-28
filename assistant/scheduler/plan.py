"""Scheduled tasks: once, daily, or on certain days. Given by chat, by the Schedule page or from Telegram.

They run behind the talk. A task from Telegram waits until the owner allows it on the laptop, once. A task that was missed
because the PC was off is made up for the same day; one that was running when Jan stopped goes on where it was.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import re
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

from ..kernel.jsonstate import load, save

SOON = 20 * 60                                   # "starting soon" from so many seconds before
LATE = {"prompt": 3 * 3600, "shorts": 7 * 3600}  # how long after its time a missed task is still made up for
DAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]
NAMES = ["Mondays", "Tuesdays", "Wednesdays", "Thursdays", "Fridays", "Saturdays", "Sundays"]


class _Done:
    """Stands for a look that is over."""

    @staticmethod
    def done() -> bool:
        return True


def clock(t: str) -> str:
    """'2 pm', '14:00', '5.30pm' -> 'HH:MM'. Raises ValueError when it is no time."""
    m = re.fullmatch(r"\s*(\d{1,2})(?:[:.](\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)?\s*", t.lower())
    if not m:
        raise ValueError(f"\"{t}\" is not a time like 14:00 or 2 pm")
    h, mi, half = int(m[1]), int(m[2] or 0), (m[3] or "")[:1]
    if half and not 1 <= h <= 12:
        raise ValueError(f"\"{t}\" is not a time like 14:00 or 2 pm")
    h = h % 12 + 12 if half == "p" else h % 12 if half == "a" else h
    if h > 23 or mi > 59:
        raise ValueError(f"\"{t}\" is not a time like 14:00 or 2 pm")
    return f"{h:02d}:{mi:02d}"


def days_of(words) -> list[int]:
    """'daily', 'weekdays', 'mon wed', ['sat'] -> numbers, Monday is 0. Empty means every day."""
    s = " ".join(words) if isinstance(words, (list, tuple)) else str(words or "")
    s = s.lower()
    if "weekday" in s:
        return [0, 1, 2, 3, 4]
    if "weekend" in s:
        return [5, 6]
    got = sorted({DAYS.index(w) for w in re.findall(r"\b(mon|tue|wed|thu|fri|sat|sun)[a-z]*", s)})
    return [] if len(got) == 7 else got


def spoken(at: str) -> str:
    h, m = map(int, at.split(":"))
    return f"{h % 12 or 12}{f':{m:02d}' if m else ''} {'pm' if h >= 12 else 'am'}"


def when_words(t: dict) -> str:
    if t.get("date"):
        return f"once on {datetime.fromisoformat(t['date']):%a %d %b} at {spoken(t['at'])}"
    d = t.get("days") or []
    who = "every day" if not d else "weekdays" if d == [0, 1, 2, 3, 4] else "weekends" if d == [5, 6] else ", ".join(NAMES[i] for i in d)
    return f"{who} at {spoken(t['at'])}"


def due_on(t: dict, day: datetime) -> datetime | None:
    if t.get("date") and t["date"] != f"{day:%Y-%m-%d}" or t.get("days") and day.weekday() not in t["days"]:
        return None
    h, m = map(int, t["at"].split(":"))
    return day.replace(hour=h, minute=m, second=0, microsecond=0)


def spell(seconds: float) -> str:
    m = max(1, round(seconds / 60))
    return f"{m} min" if m < 60 else f"{m // 60} h {m % 60} min" if m % 60 else f"{m // 60} h"


def next_time(t: dict, now: datetime) -> datetime | None:
    """The next start that is still to come."""
    for n in range(0, 9):
        d = due_on(t, now + timedelta(days=n))
        if d and d > now:
            return d
    return due_on(t, datetime.fromisoformat(t["date"])) if t.get("date") and t["date"] > f"{now:%Y-%m-%d}" else None


class Plan:
    def __init__(self, a, clock_=datetime.now):
        self.a, self.time = a, clock_
        self.path = Path(str(a.cfg.get("paths.logs"))).parent / "state" / "schedule.json"
        self.tasks: list[dict] = (load(self.path, {}) or {}).get("tasks", [])
        self._loop_task: asyncio.Task | None = None
        self.running: dict[str, asyncio.Task] = {}
        self.rest = 60                            # seconds before a film asked for once is tried again
        self.told_soon: set[str] = set()
        self._studio = None
        self._settled, self._settling = 0.0, _Done()
        self._lock = None
        self.making, self.tick = "", 10            # the task whose film is being made; how often the clock is looked at
        self.phone = None                        # set by the Telegram bridge: async (text, film="")
        for t in self.tasks:
            for r in t.get("runs", []):
                if r["status"] == "running":     # Jan was stopped in the middle
                    r["status"] = "broken off"

    @property
    def studio(self):
        if self._studio is None:
            from ..studio.shorts import Studio
            self._studio = Studio(self.a)
        return self._studio

    def hold(self) -> bool:
        """Only one Jan at a time looks after the schedule, or everything would be done and posted twice."""
        if self._lock is None:
            f = None
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                f = open(self.path.with_name("schedule.lock"), "a+b")          # noqa: SIM115 - held until Jan ends
                if os.name == "nt":
                    import msvcrt
                    f.seek(0)
                    msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
                self._lock = f
            except OSError:
                if f is not None:
                    f.close()
        return self._lock is not None

    def keep(self) -> None:
        if not self.hold():
            raise RuntimeError("another Jan is open and looks after the schedule: tell that one")
        save(self.path, {"tasks": self.tasks})

    def get(self, id_: str) -> dict | None:
        want = str(id_).strip().lower()
        return next((t for t in self.tasks if t["id"] == want), None) or next((t for t in self.tasks if want and want in t["title"].lower()), None)

    def add(self, title: str, at: str, prompt: str = "", days=(), date: str = "", by: str = "", kind: str = "prompt", channels=(), per_day: int = 1, source: str = "laptop") -> dict:
        at = clock(at)
        if date:
            datetime.fromisoformat(date)
        t = {"id": uuid.uuid4().hex[:6], "title": title.strip()[:80] or prompt.strip()[:60], "kind": kind, "prompt": prompt.strip(), "at": at, "days": [] if date else days_of(days), "date": date[:10], "by": clock(by) if by else "",
             "channels": list(channels), "per_day": max(1, min(2, int(per_day or 1))), "source": source, "state": "waiting" if source != "laptop" else "on", "created": self.time().timestamp(), "runs": []}
        if not t["prompt"] and kind == "prompt":
            raise ValueError("what should be done?")
        if date and (d := next_time(t, self.time())) is None:
            raise ValueError("that time is over already")
        self.tasks.append(t)
        self.keep()
        return t

    def set_state(self, id_: str, state: str) -> dict | None:
        t = self.get(id_)
        if t is None:
            return None
        if state == "gone":
            self.stop_run(t["id"])
            self.tasks.remove(t)
        else:
            t["state"] = state
            if state == "on":
                t["since"] = self.time().timestamp()         # allowed at 6 pm, a task for 2 pm waits for tomorrow
        self.keep()
        return t

    def change(self, id_: str, title="", prompt="", at="", repeat="", date="", by="", per_day=0, channels=None) -> dict:
        t, new = self.get(id_), {}
        if t is None:
            raise ValueError("there is no such task")
        if at:
            new["at"] = clock(at)
        if by:
            new["by"] = clock(by)
        if date:
            datetime.fromisoformat(date)
            new.update(date=date[:10], days=[])
        elif repeat:
            new.update(date="", days=days_of(repeat))
        if title.strip():
            new["title"] = title.strip()[:80]
        if prompt.strip():
            new["prompt"] = prompt.strip()
        if per_day:
            new["per_day"] = max(1, min(2, int(per_day)))
        if channels:
            new["channels"] = [c for c in channels if c in self.studio.d["channels"]]
        if next_time({**t, **new}, self.time()) is None:
            raise ValueError("that time is over already")
        t.update(new)
        if at or date or repeat:
            t["since"] = self.time().timestamp()             # a new time counts from now on
            if t["state"] == "done":
                t["state"] = "on"
        self.keep()
        return t

    # -- the clock -----------------------------------------------------------
    def start(self) -> bool:
        if not self.hold():
            return False
        if self._loop_task is None or self._loop_task.done():
            self._loop_task = asyncio.create_task(self._loop(), name="plan")
        return True

    async def stop(self) -> None:
        if not self._settling.done():
            self._settling.cancel()
        for x in (self._loop_task, *self.running.values()):
            if x is not None:
                x.cancel()
        await asyncio.gather(*(x for x in (self._loop_task, *self.running.values()) if x is not None), return_exceptions=True)
        if self._lock is not None:
            self._lock.close()
            self._lock = None

    async def _loop(self) -> None:
        await asyncio.sleep(8)                   # the rest of Jan comes up first
        while True:
            try:
                await self.look()
            except asyncio.CancelledError:
                raise
            except Exception as e:                # noqa: BLE001 - one bad entry must not stop the others
                self._say("error", f"schedule: {type(e).__name__}: {e}")
            if time.time() - self._settled > 300 and self._settling.done():
                self._settled, self._settling = time.time(), asyncio.create_task(self.settle())
            await asyncio.sleep(10)

    async def settle(self) -> None:
        """Posts that went out, or were refused, while no task was looking."""
        with contextlib.suppress(Exception):
            for title, what in await self.studio.settle():
                await self._tell(f"\"{title}\" {what}", title)
                await self._phone(f"\"{title}\" {what}")

    async def look(self) -> None:
        now = self.time()
        for t in list(self.tasks):
            if t["state"] != "on" or t["id"] in self.running:
                continue
            due = due_on(t, now)
            if due is None:
                if t.get("date") and t["date"] < f"{now:%Y-%m-%d}":
                    t["state"] = "done"
                    self.keep()
                continue
            mark = f"{due:%Y-%m-%d %H:%M}"
            if 0 < (due - now).total_seconds() <= SOON and mark + t["id"] not in self.told_soon:
                self.told_soon.add(mark + t["id"])
                if t["kind"] == "shorts" or (due - now).total_seconds() > 300 and t["source"] != "laptop":
                    await self._phone(f"Starting soon: \"{t['title']}\" at {spoken(t['at'])}.")
            run = next((r for r in t["runs"] if r["due"] == mark), None)
            late = (now - due).total_seconds()
            made_later = max(t.get("since", 0), t["created"]) > due.timestamp() + 60
            if late < 0 or late > LATE[t["kind"]] or made_later:
                continue
            if run is None:
                run = {"due": mark, "began": time.time(), "ended": 0, "status": "running", "late": round(late / 60), "items": [], "note": "", "tries": 1}
                t["runs"] = [*t["runs"], run][-40:]
            elif run["status"] == "broken off" and (run.get("tries", 1) < 4 or any(i.get("wait") for i in run["items"]) and not any(i.get("open") for i in [*run["items"], *run.get("ahead", [])])):      # a finished film that only waits for its hour is looked after however often Jan was restarted
                run.update(status="running", tries=run.get("tries", 1) + 1)
            else:
                continue
            self.keep()
            self._go(t, run)

    def _go(self, t: dict, run: dict) -> None:
        x = self.running[t["id"]] = asyncio.create_task(self._run(t, run), name=f"task-{t['id']}")
        x.add_done_callback(lambda _x: self.running.pop(t["id"], None))

    def run_now(self, id_: str) -> str:
        t = self.get(id_)
        if t is None:
            return "there is no such task"
        if t["state"] == "waiting":
            return "it must be allowed first"
        if t["id"] in self.running:
            return "it is running already"
        run = {"due": f"{self.time():%Y-%m-%d %H:%M:%S}", "began": time.time(), "ended": 0, "status": "running", "late": 0, "items": [], "note": "", "tries": 1, "by_hand": True}
        t["runs"] = [*t["runs"], run][-40:]
        self.keep()
        self._go(t, run)
        return f"Started \"{t['title']}\"."

    def stop_run(self, id_: str) -> str:
        t = self.get(id_)
        x = self.running.get(t["id"]) if t else None
        if x is None:
            return "it is not running"
        if t["kind"] == "shorts" and self.making == t["id"]:
            self.studio.stop()
        x.cancel()
        return f"Stopped \"{t['title']}\"."

    async def _run(self, t: dict, run: dict) -> None:
        from ..kernel.bus import FROM, JOB
        FROM.set("")                              # allowed by the owner: it has the rights of the chat on the laptop
        self._awake(True)
        try:
            if t["kind"] == "shorts":
                from ..brain.duo import Work
                JOB.set(Work(t["title"], away=True))
                FROM.set("plan")                 # the window shows its films here, not as agent jobs
                await self._phone(f"Started: \"{t['title']}\".")
                await self._shorts(t, run)
            else:
                if t["source"] == "telegram":
                    await self._phone(f"Started: \"{t['title']}\".")
                run["note"] = (await self._prompt(t))[:1500]
            bad = [i for i in run["items"] if i.get("failed")]
            run["status"] = "failed" if t["kind"] == "shorts" and bad and len(bad) == len(run["items"]) else "done"
        except asyncio.CancelledError:
            stopping = self._loop_task is None or self._loop_task.cancelling()
            run["status"] = "broken off" if stopping else "stopped"
            raise
        except Exception as e:                    # noqa: BLE001
            run.update(status="failed", note=f"{type(e).__name__}: {e}"[:500])
            await self._tell(f"The scheduled task \"{t['title']}\" did not work: {str(e)[:300]}", t["title"])
        finally:
            run["ended"] = time.time()
            if t.get("date") and run["status"] in ("done", "failed"):
                t["state"] = "done"
            self.keep()
            if len(self.running) <= 1:
                self._awake(False)

    async def _prompt(self, t: dict) -> str:
        """An ordinary task: done by the hands, beside whatever is being talked about."""
        from ..brain.duo import Work
        duo = self.a.duo
        while len(duo.works) >= 3:
            await asyncio.sleep(3)
        w = Work(f"{t['prompt']}\n(This is the scheduled task \"{t['title']}\", its time has come: do it now, do not schedule it again.)", away=True)
        duo._begin(w)
        try:
            text = await w.task
        except asyncio.CancelledError:
            w.task.cancel()
            raise
        finally:
            duo._end(w)
        await self._tell(text, t["title"])
        if t["source"] == "telegram":
            await self._phone(f"{t['title']}: {text}")
        return text

    def out_at(self, t: dict, run: dict) -> datetime | None:
        """When the films of this run go out. None: as soon as they are ready."""
        if not t.get("by") or run.get("by_hand"):
            return None
        due, (h, m) = datetime.strptime(run["due"][:16], "%Y-%m-%d %H:%M"), map(int, t["by"].split(":"))
        at = due.replace(hour=h, minute=m)
        return at if at > due else at + timedelta(days=1)

    async def _shorts(self, t: dict, run: dict) -> None:
        """Make the films one after another. Each goes out at the time the owner wants, also while the next one is being made."""
        from ..studio.shorts import Stopped
        s, at, outs = self.studio, self.out_at(t, run), []
        want = [c for _ in range(t["per_day"]) for c in (t["channels"] or s.daily())]
        try:
            todo, again = list(enumerate(want)), False
            while todo:
                n, key = todo.pop(0)
                name = s.d["channels"][key]["name"]
                if n < len(run["items"]) and not run["items"][n].get("open"):
                    if run["items"][n].get("wait"):       # made before Jan was restarted, not out yet
                        outs.append(asyncio.create_task(self._out(run["items"][n], name, at)))
                    continue
                if at and not run.get("by_hand"):          # what went out by hand today counts too
                    out, tube = s.waits(key, at.date())
                    if out >= t["per_day"]:
                        run["items"][n:n + 1] = [{"channel": key, "name": name, "open": False, "began": time.time(), "ended": time.time(), "posts": [], "note": "today's reel is out already", "title": (tube or {}).get("title_full", ""),
                                                  **({"id": tube["id"], "film": str(Path(tube["folder"]) / "post" / "short.mp4"), "wait": True} if tube else {})}]
                        self.keep()
                        if tube:                           # it still has to go to YouTube
                            outs.append(asyncio.create_task(self._out(run["items"][n], name, at)))
                        continue
                item = {"channel": key, "name": name, "open": True, "began": time.time()}
                have = s.stock(key, [i.get("id") for i in run["items"]])
                run["items"][n:n + 1] = [item]
                self.keep()
                if have:                                   # made the day before
                    item.update(open=False, ended=time.time(), **have[0])
                    self.keep()
                    outs.append(asyncio.create_task(self._out(item, name, at)))
                    continue
                try:
                    async with s.busy:                     # another task may be making its films just now
                        self.making, item["began"] = t["id"], time.time()
                        try:
                            got = await s.make(key, t["prompt"], publish=False, tell=self._phone)
                        finally:
                            self.making = ""
                except Stopped:
                    item.update(open=False, failed=True, note="stopped")
                    run["status"] = "stopped"
                    raise asyncio.CancelledError from None
                except Exception as e:                    # noqa: BLE001 - the other channel still gets its film
                    if t.get("date") and not again and not re.search(r"Jan, Songs|hardly any words", str(e)):
                        again = True                       # asked for once: there is no next time that would put it right. What is finished is kept
                        await self._phone(f"\"{t['title']}\" stopped: {str(e)[:200]}. I try it once more now.")
                        self._say("status", f"{t['title']}: {str(e)[:200]}; once more")
                        await asyncio.sleep(self.rest)
                        run["items"].pop(n)
                        todo.insert(0, (n, key))
                        continue
                    item.update(open=False, failed=True, ended=time.time(), note=str(e)[:400])
                    what = f"\"{t['title']}\"" if t.get("date") else f"The short for {name}"
                    then = "There is no finished film. Say \"run it again\" or press Run now on the Schedule page" if t.get("date") else "I try it again next time"
                    await self._tell(f"{what} did not work out: {str(e)[:300]}. {then}.", name)
                    await self._phone(f"{what} did not work out: {str(e)[:200]}. {then}.")
                    self.keep()
                    continue
                item.update(open=False, ended=time.time(), **got)
                self.keep()
                if got.get("wait"):
                    if at and self.time() < at:
                        await self._phone(f"\"{got['title']}\" for {name} is ready. It goes out at {spoken(t['by'])}.")
                    outs.append(asyncio.create_task(self._out(item, name, at)))
                else:                                      # finished, but a person has to look first
                    await self._said(item, name)
            if not any(i.get("failed") for i in run["items"]):
                await self._ahead(t, run, want)
            await asyncio.gather(*outs)
        except asyncio.CancelledError:
            for x in outs:
                x.cancel()
            await asyncio.gather(*outs, return_exceptions=True)
            raise

    def _tomorrow(self, t: dict, run: dict) -> datetime | None:
        """When the films made ahead go out. None: this task keeps none in hand (once, by hand, without a set time, or not again within a day)."""
        if not t.get("by") or run.get("by_hand") or t.get("date") or t["state"] != "on":
            return None
        due = datetime.strptime(run["due"][:16], "%Y-%m-%d %H:%M")
        nxt = next_time(t, due)
        return self.out_at(t, {"due": f"{nxt:%Y-%m-%d %H:%M}"}) if nxt and nxt - due < timedelta(hours=26) else None

    async def _ahead(self, t: dict, run: dict, want: list[str]) -> None:
        """Today's films are made: make those of the next day now. They stay here until that day, so a film that fails has a second chance."""
        from ..studio.shorts import Stopped
        s = self.studio
        if self._tomorrow(t, run) is None:
            return
        for key in dict.fromkeys(want):
            name = s.d["channels"][key]["name"]
            while len(s.stock(key, [i.get("id") for i in run["items"]])) < want.count(key):
                item = {"channel": key, "name": name, "open": True, "began": time.time()}
                run["ahead"] = [*(i for i in run.get("ahead", []) if not i.get("open")), item]
                self.keep()
                try:
                    async with s.busy:
                        self.making, item["began"] = t["id"], time.time()
                        try:
                            got = await s.make(key, t["prompt"], publish=False, tell=self._phone)
                        finally:
                            self.making = ""
                except Stopped:
                    item.update(open=False, failed=True, note="stopped")
                    raise asyncio.CancelledError from None
                except Exception as e:                    # noqa: BLE001 - it is made on its own day then
                    item.update(open=False, failed=True, ended=time.time(), note=f"{str(e)[:300]}. I try it again tomorrow.")
                    self.keep()
                    await self._tell(f"The next reel for {name} did not work out yet: {str(e)[:300]}. I try it again at its own time.", name)
                    break
                item.update(open=False, ended=time.time(), **got)
                if not got.get("wait"):                    # a person has to look first
                    self.keep()
                    await self._said(item, name)
                    break
                s.keep_ahead(got["id"])
                self.keep()
                await self._phone(f"\"{got['title']}\" for {name} is ready, a day ahead. It goes out tomorrow at {spoken(t['by'])}.")

    async def _out(self, item: dict, name: str, at: datetime | None) -> None:
        if at and self.time() < at:                       # into Buffer's schedule at once: it goes out even if the PC is off by then
            try:
                got = await self.studio.tried(item["id"], at.timestamp())
                item.update(posts=got["posts"], note=got["note"])
                if any(p["state"] == "scheduled" for p in got["posts"]):
                    if not item.get("told"):          # once, not again after every restart
                        item["told"] = True
                        self.keep()
                        await self._tell(f"\"{item['title']}\" for {name} is in Buffer's schedule and goes out at {spoken(f'{at:%H:%M}')}.", name)
            except Exception as e:                        # noqa: BLE001 - tried again at the time itself
                item["note"] = f"not in Buffer's schedule yet: {str(e)[:160]}"
            self.keep()
            while self.time() < at + timedelta(seconds=45):
                await asyncio.sleep(self.tick)
        try:
            item.update(await self.studio.tried(item["id"]), wait=False)
        except Exception as e:                            # noqa: BLE001 - the film is there, the owner can post it by hand
            item.update(wait=False, note=f"not posted: {str(e)[:200]}")
        self.keep()
        await self._said(item, name)

    def test_upload(self, key: str, service: str) -> str:
        """A new account was chosen. Returns what the owner should know."""
        s = self.studio
        part = s.connected(key, service)
        if part is None:
            return "Its first finished video goes there at the next set time." if s.early(key) else ""

        async def go() -> None:
            item = {"title": part.get("title_full", ""), "film": str(Path(part["folder"]) / "post" / "short.mp4"), "posts": [], "note": ""}
            try:
                item.update(await s.tried(part["id"]))
            except Exception as e:                        # noqa: BLE001
                item["note"] = f"not posted: {str(e)[:200]}"
            # a run that holds this very film must not post it again; publish() knows what is out
            await self._said(item, s.d["channels"][key]["name"])
        self.testing = asyncio.create_task(go())
        return f"I'm posting \"{part.get('title_full', '')}\" there now, as a test. After that only at the set times."

    async def _said(self, item: dict, name: str) -> None:
        up = [p for p in item["posts"] if p.get("state") in ("sent", "sending", "scheduled")]
        links = "\n".join(f"{p['service'].title()}: {p.get('link') or p['account']}" for p in up)
        head = f"Uploaded: \"{item['title']}\"" if up else f"The video \"{item['title']}\" is ready"
        rest = "\n".join(x for x in (links, item["note"]) if x)
        rest += f"\nIt is here: {item['film']}"
        await self._tell(f"{head}{' for ' + name}.\n{rest}\n![{item['title']}]({item['film']})", name)
        small = Path(item["film"]).with_name("small.mp4")
        await self._phone(f"{head}.\n{rest}", str(small) if small.is_file() else "")

    # -- telling ---------------------------------------------------------------
    async def _tell(self, text: str, about: str) -> None:
        await self.a.duo._tell(text, about)

    async def _phone(self, text: str, film: str = "") -> None:
        if self.phone is not None:
            with contextlib.suppress(Exception):
                await self.phone(text, film)

    def _say(self, kind: str, text: str) -> None:
        from ..kernel.events import EventType
        self.a.bus.emit(EventType.ERROR if kind == "error" else EventType.STATUS, text=text)

    @staticmethod
    def _awake(on: bool) -> None:
        """Keep the PC from falling asleep in the middle of a film. The screen may go dark."""
        if os.name == "nt":
            import ctypes
            with contextlib.suppress(Exception):
                ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | (0x1 if on else 0))

    # -- in words ----------------------------------------------------------------
    def lines(self) -> list[str]:
        """For the talker: what runs, what is next, what waits for a yes."""
        out = []
        for d in self.view()[:8]:
            if d["state"] == "waiting":
                out.append(f"\"{d['title']}\" ({d['when']}) waits to be allowed on the Schedule page")
            elif d["out"]:
                out.append(f"\"{d['title']}\": {self._done(d)}. Nothing is being made for it now")
            elif d["running"]:
                at = next((s for s in d["steps"] if s["state"] == "making"), None)
                out.append(f"\"{d['title']}\" is running now" + (f": {at['name']}, {at['says']}, {at['percent']} percent, about {spell(at['left'])} left for this one" if at else "") + (f", everything ready at about {datetime.fromtimestamp(d['ready']):%H:%M}" if d.get("ready") else ""))
            elif d["next"]:
                out.append(f"\"{d['title']}\" {'starts soon, at ' + spoken(d['at']) if d['soon'] else d['when']}")
        return out

    def text(self) -> str:
        """The whole list, for the chat and for Telegram."""
        if not self.tasks:
            return "Nothing is scheduled yet."
        rows = []
        for d in self.view():
            s = f"- {d['title']} (id {d['id']}): {d['when']}"
            if d["state"] != "on":
                s += {"waiting": ", waits for your yes on the laptop", "off": ", paused", "done": ", DID NOT WORK, there is no result" if d["failed"] else ", done"}.get(d["state"], "")
            elif d["out"]:
                s += f", {self._done(d)}"
            elif d["running"]:
                s += ", running now"
            elif d["soon"]:
                s += ", starting soon"
            if d["last"]:
                s += f". Last time ({d['last']['due'][:10]}): {d['last']['status']}"
            rows.append(s)
            if d["running"] or d["soon"]:
                for x in d["steps"]:
                    at = datetime.fromtimestamp(time.time() + x["left"]) if x["left"] and d["running"] else None
                    rows.append(f"    {x['name']}: {x['says'] or x['state']}" + (f", {x['percent']}%" if x["state"] == "making" else "") + (f", ready at about {at:%H:%M}" if at else ""))
        return "\n".join(rows)

    def ahead(self, days: int = 7) -> list[dict]:
        """What will happen and when, for the window."""
        from .ahead import ahead
        return ahead(self, days)

    def tell(self, days: int = 2, first: int = 0, only: str = "") -> str:
        """Today and tomorrow in words."""
        from .ahead import tell
        return tell(self, days, first, only)

    @staticmethod
    def _done(d: dict) -> str:
        names = [x["title"] for x in d["steps"] if x["state"] == "ready" and x["title"] and not x["name"].startswith("Next one")]
        return (", ".join(f"\"{x}\"" for x in names) + " is " if names else "") + f"finished, goes out at {spoken(f'{datetime.fromtimestamp(d['out']):%H:%M}')}"

    def now_text(self) -> str:
        busy = [w.text.split("\n")[0][:100] for w in self.a.duo.works]
        out = [x for x in self.lines() if "running now" in x or "starts soon" in x or "finished, goes out" in x] + [f"Working on: {b}" for b in busy]
        return "\n".join(out) or "I'm not doing anything right now."

    # -- for the window ----------------------------------------------------------
    def view(self) -> list[dict]:
        now, out = self.time(), []
        for t in self.tasks:
            run = t["runs"][-1] if t["runs"] else None
            live = t["id"] in self.running and run
            nxt = next_time(t, now) if t["state"] == "on" else None
            d = {**{k: t.get(k) for k in ("id", "title", "kind", "prompt", "state", "source", "per_day", "by", "at")}, "when": when_words(t), "next": nxt.timestamp() if nxt else 0,
                 "soon": bool(nxt and not live and (nxt - now).total_seconds() <= SOON), "running": bool(live), "failed": bool(run and not live and run["status"] == "failed"), "out": 0, "last": None, "steps": []}
            if t["kind"] == "shorts":
                d["steps"] = self._steps(t, run if live or run and run["due"][:10] == f"{now:%Y-%m-%d}" else None, now, nxt)
            if live:
                left = d["steps"][-1]["left"] if d["steps"] else 0
                d.update(began=run["began"], late=run["late"], left=left, ready=time.time() + left if left else 0)
                at = self.out_at(t, run) if t["kind"] == "shorts" else None
                if at and d["steps"] and all(x["state"] in ("ready", "uploaded", "failed") for x in d["steps"]) and any(x["state"] == "ready" for x in d["steps"]):
                    d["out"] = at.timestamp()             # all made, only the set time is missing: nothing is being worked on
            elif run:
                d["last"] = {k: run.get(k) for k in ("due", "began", "ended", "status", "late", "note", "by_hand")}
            out.append(d)
        return sorted(out, key=lambda d: (d["state"] != "waiting", not d["running"], d["state"] != "on", d["next"] or 9e12))

    def _steps(self, t: dict, run: dict | None, now: datetime, nxt) -> list[dict]:
        """One line for each film of the day: when it should start, where it stands, when it is done."""
        s, rows, wait, seen = self.studio, [], 0.0, []
        for n, key in enumerate(c for _ in range(t["per_day"]) for c in (t["channels"] or s.daily())):
            it = run["items"][n] if run and n < len(run["items"]) else None
            row = {"channel": key, "name": s.d["channels"][key]["name"], "accounts": [x["name"] for x in s.d["channels"][key]["accounts"].values() if x], "state": "waiting", "says": "", "percent": 0, "left": 0, "title": ""}
            if it and not it.get("open"):
                up = [p for p in it.get("posts") or [] if p.get("state") in ("sent", "sending", "scheduled")]
                row.update(state="failed" if it.get("failed") else "uploaded" if up and not it.get("wait") else "ready", title=it.get("title", ""), says=("In Buffer's schedule, goes" if up else "Goes") + f" out at {spoken(t['by'])}" if it.get("wait") and t.get("by") else it.get("note", ""), percent=0 if it.get("failed") else 100, id=it.get("id", ""), film=it.get("film", ""), posts=it.get("posts") or [], began=it.get("began"), ended=it.get("ended"))
            elif it and s.now and s.now["channel"] == key and run["status"] == "running":
                p = s.left()
                wait += p["left"]
                row.update(state="making", title=s.now["title"], says=p["says"], done=p["done"], total=p["total"], percent=p["percent"], left=round(wait), maker=p.get("maker", ""), began=it["began"])
            elif not run and (have := s.stock(key, seen)):
                seen.append(have[0]["id"])
                row.update(state="ready", title=have[0]["title"], says=f"Made ahead, goes out at {spoken(t['by'])}" if t.get("by") else "Made ahead", percent=100, id=have[0]["id"], film=have[0]["film"], posts=[])
            else:
                start = wait
                wait += s.whole(key)
                row.update(left=round(wait), starts=(time.time() if run and run["status"] == "running" else nxt.timestamp() if nxt else 0) + start)
            rows.append(row)
        for it in (run or {}).get("ahead", []):            # those of the next day
            key = it["channel"]
            row = {"channel": key, "name": f"Next one, {it['name']}", "accounts": [], "state": "waiting", "says": "", "percent": 0, "left": 0, "title": it.get("title", ""), "began": it["began"], "ended": it.get("ended"), "posts": []}
            if not it.get("open"):
                row.update(state="failed" if it.get("failed") else "ready", percent=0 if it.get("failed") else 100, id=it.get("id", ""), film=it.get("film", ""), says=it.get("note", "") if it.get("failed") or not it.get("wait") else f"Goes out the next day at {spoken(t['by'])}")
            elif s.now and s.now["channel"] == key and self.making == t["id"]:
                p = s.left()
                row.update(state="making", title=s.now["title"], says=p["says"], done=p["done"], total=p["total"], percent=p["percent"], left=p["left"], maker=p.get("maker", ""))
            rows.append(row)
        return rows
