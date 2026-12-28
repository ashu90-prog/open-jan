"""Watching the machine, and Jan watching itself."""

from __future__ import annotations

import asyncio
import json
import glob
import os
import statistics
import subprocess
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_watch(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---- 31 ------------------------------------------------------------
    @reg.tool("cpu_top",
              "What is using the processor right now, busiest first. Use it when the fans "
              "are loud or the machine has gone sluggish.",
              _obj({"top": INT, "seconds": INT}), Tier.SAFE)
    async def cpu_top(top: int = 10, seconds: int = 2) -> ToolResult:
        def _scan():
            import psutil
            procs = list(psutil.process_iter(["name"]))
            for p in procs:
                try:
                    p.cpu_percent(None)       # first call primes the counter
                except Exception:
                    pass
            time.sleep(max(1, min(int(seconds), 10)))
            rows = defaultdict(float)
            for p in procs:
                try:
                    rows[p.info["name"] or "?"] += p.cpu_percent(None)
                except Exception:
                    continue
            return rows, psutil.cpu_percent(None), psutil.cpu_count()

        try:
            rows, total, cores = await asyncio.to_thread(_scan)
        except ImportError:
            return ToolResult(False, "psutil is not installed.")
        best = sorted(rows.items(), key=lambda kv: -kv[1])[:max(1, min(int(top), 30))]
        body = [f"CPU {total:.0f}% busy across {cores} cores", "", "busiest programs:"]
        for name, pct in best:
            if pct <= 0:
                continue
            body.append(f"  {pct / cores:5.1f}% of the machine  {name}")
        return ToolResult(True, "\n".join(body))

    # ---- 32 ------------------------------------------------------------
    @reg.tool("startup_apps",
              "Everything set to launch when Windows starts -- the usual reason a machine "
              "boots slowly or has memory gone before anything is opened.",
              _obj({}), Tier.SAFE)
    async def startup_apps() -> ToolResult:
        def _run():
            ps = ("Get-CimInstance Win32_StartupCommand | "
                  "Select-Object Name,Command,Location | ConvertTo-Json -Compress")
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                               capture_output=True, text=True, timeout=60,
                               encoding="utf-8", errors="replace")
            return r.stdout or ""
        raw = await asyncio.to_thread(_run)
        try:
            data = json.loads(raw) if raw.strip() else []
        except Exception:
            return ToolResult(False, "could not read the startup list.")
        if isinstance(data, dict):
            data = [data]
        if not data:
            return ToolResult(True, "nothing is set to start with Windows.")
        body = [f"{len(data)} item(s) start with Windows:"]
        for d in data:
            cmd = str(d.get("Command", ""))[:80]
            body.append(f"  {str(d.get('Name', '?'))[:34]:<34} {cmd}")
            body.append(f"       ({d.get('Location', '')})")
        return ToolResult(True, "\n".join(body))

    # ---- 33 ------------------------------------------------------------
    @reg.tool("uptime",
              "How long the machine has been on, and how long Jan has been running.",
              _obj({}), Tier.SAFE)
    def uptime() -> ToolResult:
        import psutil
        boot = psutil.boot_time()
        up = time.time() - boot

        def human(sec: float) -> str:
            d, rem = divmod(int(sec), 86400)
            h, rem = divmod(rem, 3600)
            m = rem // 60
            return (f"{d}d " if d else "") + f"{h}h {m}m"

        body = [f"machine up {human(up)} "
                f"(since {datetime.fromtimestamp(boot):%a %d %b %H:%M})"]
        try:
            me = psutil.Process(os.getpid())
            body.append(f"Jan up {human(time.time() - me.create_time())}")
        except Exception:
            pass
        if up > 7 * 86400:
            body.append("A restart would not hurt -- Windows has been up over a week.")
        return ToolResult(True, "\n".join(body))

    # ---- 34 ------------------------------------------------------------
    @reg.tool("jan_stats",
              "Jan's own report on itself: which tools it uses, which ones fail, and how "
              "long its turns actually take. Read this before deciding it is slow.",
              _obj({"days": INT}), Tier.SAFE)
    def jan_stats(days: int = 3) -> ToolResult:
        logs = Path(str(cfg.get("paths.logs"))) / "events"
        files = sorted(glob.glob(str(logs / "*.ndjson")))[-max(1, int(days)):]
        if not files:
            return ToolResult(True, "no event log yet.")
        ev = []
        for f in files:
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        try:
                            e = json.loads(line)
                            if "ts" in e:
                                ev.append(e)
                        except Exception:
                            continue
            except OSError:
                continue
        if not ev:
            return ToolResult(True, "the event log is empty.")
        ev.sort(key=lambda e: e["ts"])
        D = lambda e: e.get("data") or {}

        turns, cur = [], None
        for e in ev:
            if e["type"] == "user_input":
                cur = e
            elif e["type"] == "done" and cur:
                turns.append(e["ts"] - cur["ts"])
                cur = None

        pend, dur, fails = {}, defaultdict(list), Counter()
        used = Counter()
        for e in ev:
            n = D(e).get("name")
            if e["type"] == "tool_call" and n:
                pend[n] = e["ts"]
                used[n] += 1
            elif e["type"] == "tool_result" and n:
                if n in pend:
                    dur[n].append(e["ts"] - pend.pop(n))
                if D(e).get("ok") is False:
                    fails[n] += 1

        body = [f"from {len(files)} day(s) of log, {len(ev):,} events"]
        if turns:
            body.append(f"  turns: {len(turns)}  median {statistics.median(turns):.1f}s  "
                        f"slowest {max(turns):.0f}s")
        if used:
            body.append("  most used tools:")
            body += [f"    {n:<24} {c}x" for n, c in used.most_common(8)]
        slow = sorted(((statistics.median(v), n) for n, v in dur.items() if v),
                      reverse=True)[:6]
        if slow:
            body.append("  slowest tools (median):")
            body += [f"    {n:<24} {m:6.1f}s" for m, n in slow]
        if fails:
            body.append("  tools that failed:")
            body += [f"    {n:<24} {c}x" for n, c in fails.most_common(8)]
        errs = sum(1 for e in ev if e["type"] == "error")
        body.append(f"  errors logged: {errs}")
        return ToolResult(True, "\n".join(body))

    # ---- 35 ------------------------------------------------------------
    @reg.tool("set_clipboard",
              "Put text on the clipboard, ready to paste anywhere.",
              _obj({"text": STR}, ["text"]), Tier.SAFE)
    def set_clipboard(text: str) -> ToolResult:
        try:
            p = subprocess.run(["clip"], input=text.encode("utf-16-le"),
                               capture_output=True, timeout=20)
            if p.returncode != 0:
                return ToolResult(False, "the clipboard refused the text.")
            return ToolResult(True, f"copied {len(text)} characters to the clipboard.")
        except Exception as e:
            return ToolResult(False, f"could not copy: {e}")

    # ---- 36 ------------------------------------------------------------
    @reg.tool("screenshot_region",
              "Save a picture of part of a screen, or of one window, to a file.",
              _obj({"window": STR, "monitor": INT, "path": STR}), Tier.SAFE)
    async def screenshot_region(window: str = "", monitor: int = -1,
                                path: str = "") -> ToolResult:
        from ...desktop import monitors as mon
        from ...desktop.screen import capture, save_png
        region, where = None, "the whole desktop"
        if window:
            w = mon.find_window(window)
            if w is None:
                return ToolResult(False, f"no window matching {window!r}.")
            region, where = w.region, f"{w.title[:40]!r}"
        elif monitor >= 0:
            ms = mon.monitors()
            if monitor >= len(ms):
                return ToolResult(False, f"there are only {len(ms)} monitors.")
            region, where = ms[monitor].region, f"monitor {monitor}"
        out = Path(path) if path else (Path.home() / "Pictures" /
                                       f"jan-{int(time.time())}.png")
        out.parent.mkdir(parents=True, exist_ok=True)
        shot = await asyncio.to_thread(capture, region)
        await asyncio.to_thread(save_png, shot, out)
        size = out.stat().st_size // 1024 if out.exists() else 0
        return ToolResult(out.exists(), f"saved {where} to {out} ({size} KB)")

    # ---- 37 ------------------------------------------------------------
    @reg.tool("disk_space",
              "Free space on every drive, and a warning for any that is nearly full.",
              _obj({}), Tier.SAFE)
    def disk_space() -> ToolResult:
        import psutil
        body, warn = ["drives:"], []
        for part in psutil.disk_partitions(all=False):
            try:
                u = psutil.disk_usage(part.mountpoint)
            except Exception:
                continue
            free_gb = u.free / 1024**3
            body.append(f"  {part.device:<6} {free_gb:7.1f} GB free of "
                        f"{u.total / 1024**3:.0f} GB  ({u.percent:.0f}% used)")
            if u.percent >= 90 or free_gb < 10:
                warn.append(f"{part.device} has only {free_gb:.1f} GB left")
        if warn:
            body.append("")
            body.append("running out: " + "; ".join(warn))
            body.append("storage_hogs will show what is taking the room.")
        return ToolResult(True, "\n".join(body))

    # ---- 38 ------------------------------------------------------------
    @reg.tool("clear_caches",
              "Delete the temporary files Windows and browsers leave behind. Reports what "
              "it would remove before removing anything.",
              _obj({"confirm": BOOL}), Tier.DANGEROUS)
    async def clear_caches(confirm: bool = False) -> ToolResult:
        targets = [Path(os.environ.get("TEMP", "")) if os.environ.get("TEMP") else None,
                   Path.home() / "AppData/Local/Temp",
                   Path.home() / "AppData/Local/Microsoft/Windows/INetCache",
                   Path("C:/Windows/Temp")]

        def measure(root: Path) -> tuple[int, int]:
            files, total = 0, 0
            try:
                for f in root.rglob("*"):
                    try:
                        if f.is_file():
                            files += 1
                            total += f.stat().st_size
                    except OSError:
                        continue
            except OSError:
                pass
            return files, total

        rows, grand, grand_files = [], 0, 0
        for t in targets:
            if t is None or not t.is_dir():
                continue
            files, total = await asyncio.to_thread(measure, t)
            if files:
                rows.append(f"  {total / 1024**2:8.0f} MB  {files:6,} files  {t}")
                grand += total
                grand_files += files
        if not rows:
            return ToolResult(True, "nothing cached worth clearing.")
        head = f"{grand / 1024**2:.0f} MB in {grand_files:,} temporary files:"
        if not confirm:
            return ToolResult(True, head + "\n" + "\n".join(rows)
                              + "\n\nNothing deleted. Call again with confirm "
                                "to remove them (files in use are skipped).")

        def wipe(root: Path) -> tuple[int, int]:
            gone, freed = 0, 0
            try:
                for f in root.rglob("*"):
                    try:
                        if f.is_file():
                            sz = f.stat().st_size
                            f.unlink()
                            gone += 1
                            freed += sz
                    except OSError:
                        continue      # in use by something: leave it be
            except OSError:
                pass
            return gone, freed

        removed, freed = 0, 0
        for t in targets:
            if t is None or not t.is_dir():
                continue
            g, f = await asyncio.to_thread(wipe, t)
            removed += g
            freed += f
        return ToolResult(True, f"removed {removed:,} files, freed "
                                f"{freed / 1024**2:.0f} MB. Files that were in "
                                f"use were left alone.")

    # ---- 39 ------------------------------------------------------------
    @reg.tool("window_titles_over_time",
              "Watch which window is in front for a while and report where the time went. "
              "An honest answer to 'what have I actually been doing'.",
              _obj({"minutes": INT}), Tier.SAFE)
    async def window_titles_over_time(minutes: int = 1) -> ToolResult:
        from ...desktop.input_win import active_window
        span = max(10, min(int(minutes) * 60, 1800))
        tally: Counter = Counter()
        step = 2.0
        rounds = int(span / step)
        for _ in range(rounds):
            try:
                w = await asyncio.to_thread(active_window)
                title = (w.get("title") or "(none)")[:60]
                tally[title] += step
            except Exception:
                pass
            await asyncio.sleep(step)
        if not tally:
            return ToolResult(False, "could not read the foreground window.")
        total = sum(tally.values())
        body = [f"over {total / 60:.1f} minute(s):"]
        for title, secs in tally.most_common(12):
            body.append(f"  {secs / total * 100:5.1f}%  {secs / 60:5.1f} min  {title}")
        return ToolResult(True, "\n".join(body))

    # ---- 40 ------------------------------------------------------------
    @reg.tool("self_check",
              "Jan checks itself over: models reachable, tools registered, speech ready, "
              "disk and memory fine, and anything failing repeatedly. Run it when "
              "something feels off.",
              _obj({}), Tier.SAFE)
    async def self_check() -> ToolResult:
        good, bad = [], []

        n_tools = len(ctx.assistant.tools.names())
        (good if n_tools > 100 else bad).append(f"{n_tools} tools registered")

        try:
            r = await ctx.assistant.tools.call("check_models", {})
            (good if r.ok else bad).append(
                "models: " + ("all configured models exist and can call tools"
                              if r.ok else str(r.content).split("\n")[1].strip()
                              if "\n" in str(r.content) else str(r.content)))
        except Exception as e:
            bad.append(f"models: could not check ({e})")

        from ...desktop import ocr, tier2_uia as t2
        (good if ocr.available() else bad).append(
            "screen text recogniser " + ("ready" if ocr.available() else "missing"))
        (good if t2.available() else bad).append(
            "accessibility tree " + ("ready" if t2.available() else "unavailable"))

        try:
            from ...voice.stt import find_vosk_model
            m = find_vosk_model(str(cfg.get("voice.stt_model", "")))
            (good if m else bad).append(
                f"speech model: {m.name}" if m else "speech model: not downloaded")
        except Exception as e:
            bad.append(f"speech model: {e}")

        try:
            import psutil
            vm = psutil.virtual_memory()
            msg = f"RAM {vm.percent:.0f}% used"
            (bad if vm.percent > 92 else good).append(msg)
            du = psutil.disk_usage("C:/")
            msg = f"disk {du.percent:.0f}% used ({du.free / 1024**3:.0f} GB free)"
            (bad if du.percent > 92 else good).append(msg)
        except Exception:
            pass

        try:
            from ...memory.failures import Failures
            f = Failures(ctx.assistant)
            rep = f.repeated() if hasattr(f, "repeated") else []
            if rep:
                bad.append(f"{len(rep)} thing(s) have failed more than once")
        except Exception:
            pass

        body = []
        if bad:
            body.append("NEEDS ATTENTION:")
            body += [f"  - {b}" for b in bad]
            body.append("")
        body.append("fine:")
        body += [f"  - {g}" for g in good]
        return ToolResult(not bad, "\n".join(body))
