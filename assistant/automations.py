"""When this happens, do that.

    when   file appears in a folder | an app opens or closes | battery below N |
           every N minutes | at HH:MM | the PC comes online or goes offline |
           a site goes down | free space below N GB | idle for N minutes
    then   say something | run a feature | run a workflow | ask Jan

One loop looks at cheap local facts every few seconds; nothing is polled that
no rule needs. Actions go through the ordinary tool registry, so approvals and
the path guard apply just as if they had been asked for by hand.
"""
from __future__ import annotations

import asyncio
import time
from pathlib import Path

from .kernel.events import EventType
from .kernel.jsonstate import load, update

TRIGGERS = {
    "file_appears": "a new file in a folder; value = the folder, or folder|*.pdf",
    "app_opens": "a program starts; value = its name, such as chrome",
    "app_closes": "a program ends; value = its name",
    "battery_below": "battery drops under a percentage while unplugged; value = 20",
    "battery_full": "charging and at or above a percentage; value = 80",
    "every": "again and again; value = minutes, at least 1",
    "at": "a time each day; value = 18:30, or mon,wed 18:30",
    "online": "the internet comes back",
    "offline": "the internet goes away",
    "site_down": "a page stops answering; value = its address",
    "space_below": "free space on C: under this many GB; value = 10",
    "idle": "no mouse or keyboard for this many minutes; value = 15",
    "memory_above": "memory use over a percentage; value = 90",
}
ACTIONS = {"say": "show a notification", "feature": "run a feature by name",
           "workflow": "run a saved workflow", "ask": "give Jan a request"}
WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


def validate(when: str, value: str, do: str, what: str) -> str:
    if when not in TRIGGERS:
        return f"{when!r} is not something I can watch for. Use one of: {', '.join(TRIGGERS)}"
    if do not in ACTIONS:
        return f"{do!r} is not an action. Use one of: {', '.join(ACTIONS)}"
    if not what.strip():
        return "say what it should do"
    if when in ("battery_below", "battery_full", "every", "space_below", "idle", "memory_above"):
        try:
            n = float(value)
        except ValueError:
            return f"{when} needs a number, not {value!r}"
        if n <= 0 or (when == "every" and n < 1):
            return f"{when} needs a number above {'or equal to 1' if when == 'every' else '0'}"
    elif when == "at":
        try:
            h, m = value.split()[-1].split(":")
            assert 0 <= int(h) < 24 and 0 <= int(m) < 60
            assert all(d[:3] in WEEK for d in value.lower().split()[0].split(",")) or " " not in value.strip()
        except (ValueError, IndexError, AssertionError):
            return "write the time as 18:30, or mon,wed 18:30"
    elif when == "file_appears":
        if not Path(value.split("|")[0]).expanduser().is_dir():
            return f"there is no folder {value.split('|')[0]!r}"
    elif when not in ("online", "offline") and not value.strip():
        return f"{when} needs a value: {TRIGGERS[when]}"
    return ""


class Automations:
    def __init__(self, assistant):
        self.a = assistant
        self.file = Path(str(assistant.cfg.get("paths.logs"))).parent / "state" / "automations.json"
        self.last: dict[int, object] = {}           # what each rule saw last time
        self._task: asyncio.Task | None = None

    # -- the list -----------------------------------------------------------
    def rules(self) -> list[dict]:
        return load(self.file, []) or []

    def add(self, name, when, value, do, what, args=None, once=False) -> dict:
        row = {"id": 0, "name": name or f"{when} {value}".strip(), "when": when, "value": value,
               "do": do, "what": what, "args": args or {}, "once": bool(once), "on": True, "fired": 0}

        def put(rows):
            rows = rows or []
            row["id"] = max([r["id"] for r in rows], default=0) + 1
            return rows + [row]
        update(self.file, put, [])
        return row

    def change(self, rid: int, **kw) -> bool:
        hit = []

        def go(rows):
            for r in rows or []:
                if r["id"] == rid:
                    r.update(kw)
                    hit.append(1)
            return rows or []
        update(self.file, go, [])
        return bool(hit)

    def remove(self, rid: int) -> bool:
        n = len(self.rules())
        update(self.file, lambda rows: [r for r in rows or [] if r["id"] != rid], [])
        self.last.pop(rid, None)
        return len(self.rules()) < n

    # -- looking ----------------------------------------------------------------
    async def look(self, r: dict, seen: dict) -> str | None:
        """What happened, or None. The first look only learns the starting point."""
        import psutil
        rid, when, value = r["id"], r["when"], str(r.get("value", ""))
        prev = self.last.get(rid)
        now = time.time()

        def edge(state, text):
            """Fire when `state` turns true, not for as long as it stays true."""
            self.last[rid] = bool(state)
            return text if state and prev is False else None

        if when == "every":
            if prev is None:
                self.last[rid] = now
            elif now - prev >= float(value) * 60:
                self.last[rid] = now
                return f"{value} minutes passed"
            return None
        if when == "at":
            t = time.localtime()
            parts = value.lower().split()
            if len(parts) > 1 and WEEK[t.tm_wday] not in [d[:3] for d in parts[0].split(",")]:
                return None
            h, m = map(int, parts[-1].split(":"))
            stamp = time.strftime("%Y%m%d")
            if (t.tm_hour, t.tm_min) == (h, m) and prev != stamp:
                self.last[rid] = stamp
                return f"it is {parts[-1]}"
            return None
        if when == "file_appears":
            folder, _, pat = value.partition("|")
            names = await asyncio.to_thread(lambda: {
                p.name for p in Path(folder).expanduser().glob(pat or "*")
                if p.is_file() and p.suffix.lower() not in (".tmp", ".crdownload", ".part")})
            self.last[rid] = names
            fresh = sorted(names - prev) if prev is not None else []
            return str(Path(folder).expanduser() / fresh[0]) if fresh else None
        if when in ("app_opens", "app_closes"):
            if "procs" not in seen:
                seen["procs"] = await asyncio.to_thread(
                    lambda: {(p.info["name"] or "").lower().removesuffix(".exe")
                             for p in psutil.process_iter(["name"])})
            up = value.lower().removesuffix(".exe") in seen["procs"]
            return edge(up if when == "app_opens" else not up,
                        f"{value} {'opened' if when == 'app_opens' else 'closed'}")
        if when in ("battery_below", "battery_full"):
            b = psutil.sensors_battery()
            if b is None:
                return None
            hit = (not b.power_plugged and b.percent < float(value)) if when == "battery_below" \
                else (b.power_plugged and b.percent >= float(value))
            return edge(hit, f"battery is at {b.percent:.0f}%")
        if when == "memory_above":
            m = psutil.virtual_memory().percent
            return edge(m > float(value), f"memory is {m:.0f}% full")
        if when == "space_below":
            import shutil
            gb = shutil.disk_usage("C:/").free / 1e9
            return edge(gb < float(value), f"{gb:.1f} GB free on C:")
        if when == "idle":
            import ctypes

            class LI(ctypes.Structure):
                _fields_ = [("s", ctypes.c_uint), ("t", ctypes.c_uint)]
            li = LI(ctypes.sizeof(LI), 0)
            ctypes.windll.user32.GetLastInputInfo(ctypes.byref(li))
            quiet = ((ctypes.windll.kernel32.GetTickCount() - li.t) & 0xFFFFFFFF) / 60000
            return edge(quiet >= float(value), f"nobody has touched the PC for {quiet:.0f} minutes")
        if when in ("online", "offline"):
            if "net" not in seen:
                seen["net"] = await reachable("1.1.1.1", 443)
            return edge(seen["net"] if when == "online" else not seen["net"],
                        f"the internet is {'back' if when == 'online' else 'gone'}")
        if when == "site_down":
            due = self.last.get((rid, "t"), 0)
            if now - due < 60:
                return None
            self.last[(rid, "t")] = now
            ok = await answers(value) or await answers(value)       # one blip is not an outage
            return edge(not ok, f"{value} is not answering")
        return None

    async def fire(self, r: dict, happened: str) -> str:
        fill = lambda v: v.replace("{it}", happened) if isinstance(v, str) else v
        self.a.bus.emit(EventType.STATUS, text=f"automation {r['name']}: {happened}")
        do, what = r["do"], fill(r["what"])
        if do == "say":
            res = await self.a.tools.call("notify", {"title": r["name"], "message": what})
            out = what if res.ok else res.content
            self.a.bus.emit(EventType.ASSISTANT_TEXT, text=f"{r['name']}: {what}", reminder=True)
        elif do == "feature":
            res = await self.a.tools.call(what, {k: fill(v) for k, v in (r.get("args") or {}).items()})
            out = res.content
            self.a.bus.emit(EventType.ASSISTANT_TEXT, text=f"{r['name']}: {out[:600]}", reminder=True)
        elif do == "workflow":
            from .workflows.store import WorkflowStore
            out = str(await WorkflowStore(self.a).run(what))
        else:
            while self.a.occupied:                      # never cut across the owner
                await asyncio.sleep(3)
            out = await self.a.ask(f"[automation: {happened}] {what}")
        kw = {"fired": r.get("fired", 0) + 1, "last": time.strftime("%Y-%m-%d %H:%M")}
        if r.get("once"):
            kw["on"] = False
        self.change(r["id"], **kw)
        return out

    async def tick(self) -> int:
        seen, fired = {}, 0
        for r in self.rules():
            if not r.get("on"):
                self.last.pop(r["id"], None)
                continue
            try:
                happened = await self.look(r, seen)
                if happened:
                    fired += 1
                    await self.fire(r, happened)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.a.bus.emit(EventType.ERROR, text=f"automation {r['name']}: {e}")
        return fired

    def start(self) -> None:
        if self._task is None or self._task.done():
            self._task = asyncio.create_task(self._loop())

    async def _loop(self) -> None:
        while True:
            await asyncio.sleep(10)
            if self.file.exists():
                await self.tick()

    async def stop(self) -> None:
        if self._task is not None:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)


async def reachable(host: str, port: int) -> bool:
    try:
        _r, w = await asyncio.wait_for(asyncio.open_connection(host, port), 4)
        w.close()
        return True
    except (OSError, asyncio.TimeoutError):
        return False


async def answers(url: str) -> bool:
    import httpx
    try:
        async with httpx.AsyncClient(timeout=12, follow_redirects=True) as c:
            return (await c.get(url if "://" in url else "https://" + url)).status_code < 500
    except httpx.HTTPError:
        return False
