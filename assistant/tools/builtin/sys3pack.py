"""Housekeeping and health for the machine itself."""

from __future__ import annotations

import asyncio
import json
import os
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal, ps_int

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _ps(script: str, timeout: float = 90.0) -> tuple[bool, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-NonInteractive", "-Command", script,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return (proc.returncode == 0), (out or b"").decode("utf-8", "replace").strip()
    except asyncio.TimeoutError:
        return False, f"timed out after {timeout:.0f}s"
    except Exception as e:
        return False, str(e)


async def _json_ps(script: str, timeout: float = 90.0):
    ok, out = await _ps(script, timeout)
    if not ok or not out.strip():
        return None, out
    try:
        data = json.loads(out)
    except Exception:
        return None, out[:300]
    return ([data] if isinstance(data, dict) else data), ""


def register_sys3(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    HOME = Path.home()

    @reg.tool("system_health",
              "One verdict on the machine: memory, disk, temperature, uptime, errors and "
              "anything that needs attention. Replaces checking six things.",
              _obj({}), Tier.SAFE)
    async def system_health() -> ToolResult:
        import psutil
        problems, fine = [], []

        vm = psutil.virtual_memory()
        msg = f"RAM {vm.percent:.0f}% used ({vm.available / 1024**3:.1f} GB free)"
        (problems if vm.percent > 90 else fine).append(msg)

        try:
            du = psutil.disk_usage("C:/")
            msg = f"C: {du.percent:.0f}% used ({du.free / 1024**3:.0f} GB free)"
            (problems if du.percent > 90 else fine).append(msg)
        except Exception:
            pass

        cpu = psutil.cpu_percent(interval=1.0)
        (problems if cpu > 90 else fine).append(f"CPU {cpu:.0f}% busy")

        up_days = (time.time() - psutil.boot_time()) / 86400
        msg = f"up {up_days:.1f} days"
        (problems if up_days > 10 else fine).append(msg)

        try:
            bat = psutil.sensors_battery()
            if bat:
                msg = (f"battery {bat.percent:.0f}%"
                       + (" (charging)" if bat.power_plugged else ""))
                (problems if bat.percent < 15 and not bat.power_plugged
                 else fine).append(msg)
        except Exception:
            pass

        procs = len(psutil.pids())
        (problems if procs > 400 else fine).append(f"{procs} processes")

        body = []
        if problems:
            body.append("NEEDS ATTENTION:")
            body += [f"  - {p}" for p in problems]
            body.append("")
        body.append("fine:")
        body += [f"  - {f}" for f in fine]
        return ToolResult(not problems, "\n".join(body))

    @reg.tool("what_is_slow",
              "When the machine feels slow, say what is actually causing it -- CPU, "
              "memory, or disk -- and which program.",
              _obj({"seconds": INT}), Tier.SAFE)
    async def what_is_slow(seconds: int = 3) -> ToolResult:
        def _measure():
            import psutil
            span = max(1, min(int(seconds), 15))
            procs = list(psutil.process_iter(["name"]))
            for p in procs:
                try:
                    p.cpu_percent(None)
                except Exception:
                    pass
            io0 = psutil.disk_io_counters()
            time.sleep(span)
            io1 = psutil.disk_io_counters()
            cpu_rows: Counter = Counter()
            mem_rows: Counter = Counter()
            for p in procs:
                try:
                    cpu_rows[p.info["name"] or "?"] += p.cpu_percent(None)
                    mem_rows[p.info["name"] or "?"] += p.memory_info().rss
                except Exception:
                    continue
            vm = psutil.virtual_memory()
            read = (io1.read_bytes - io0.read_bytes) / span if io0 and io1 else 0
            write = (io1.write_bytes - io0.write_bytes) / span if io0 and io1 else 0
            return (cpu_rows, mem_rows, vm, psutil.cpu_percent(None),
                    psutil.cpu_count(), read, write)

        try:
            cpu_rows, mem_rows, vm, cpu, cores, read, write = \
                await asyncio.to_thread(_measure)
        except ImportError:
            return ToolResult(False, "psutil is not installed.")
        verdicts = []
        if cpu > 75:
            verdicts.append("the processor is the bottleneck")
        if vm.percent > 88:
            verdicts.append("memory is nearly full, so Windows is swapping to disk")
        if (read + write) / 1024**2 > 60:
            verdicts.append("the disk is working hard")
        if not verdicts:
            verdicts.append("nothing is obviously overloaded -- the slowness may "
                            "be in one application rather than the machine")
        body = [f"over {max(1, min(int(seconds), 15))}s: CPU {cpu:.0f}%, "
                f"RAM {vm.percent:.0f}%, disk "
                f"{read / 1024**2:.0f} MB/s read, {write / 1024**2:.0f} MB/s write",
                "", "verdict: " + "; ".join(verdicts), "",
                "biggest CPU users:"]
        for name, pct in cpu_rows.most_common(6):
            if pct > 0:
                body.append(f"  {pct / cores:5.1f}%  {name}")
        body.append("biggest memory users:")
        for name, rss in mem_rows.most_common(6):
            body.append(f"  {rss / 1024**2:7.0f} MB  {name}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("clean_old_logs",
              "Find Jan's own old log and event files and optionally remove them -- they "
              "build up quietly.",
              _obj({"older_than_days": INT, "remove": BOOL}), Tier.DANGEROUS)
    async def clean_old_logs(older_than_days: int = 30,
                             remove: bool = False) -> ToolResult:
        logs = Path(str(cfg.get("paths.logs")))
        if not logs.is_dir():
            return ToolResult(True, "there is no log folder yet.")
        cutoff = time.time() - max(1, int(older_than_days)) * 86400

        def _find():
            rows = []
            for p in logs.rglob("*"):
                try:
                    if p.is_file() and p.stat().st_mtime < cutoff:
                        rows.append((p.stat().st_size, p))
                except OSError:
                    continue
            return sorted(rows, reverse=True)

        rows = await asyncio.to_thread(_find)
        if not rows:
            return ToolResult(True, f"no log files older than "
                                    f"{older_than_days} days.")
        total = sum(s for s, _ in rows)
        if not remove:
            body = [f"{len(rows)} file(s), {total / 1024**2:.1f} MB, older than "
                    f"{older_than_days} days:"]
            body += [f"  {s / 1024:8.0f} KB  {p.relative_to(logs)}"
                     for s, p in rows[:15]]
            body.append("\nNothing removed. Call again with remove.")
            return ToolResult(True, "\n".join(body))
        gone = freed = 0
        for s, p in rows:
            try:
                p.unlink()
                gone += 1
                freed += s
            except OSError:
                continue
        return ToolResult(True, f"removed {gone} file(s), freed "
                                f"{freed / 1024**2:.1f} MB.")

    @reg.tool("folder_sizes",
              "How big each folder under a path is, as a sorted list, with a time budget "
              "so it never hangs.",
              _obj({"path": STR, "seconds": INT, "top": INT}), Tier.SAFE)
    async def folder_sizes(path: str = "", seconds: int = 20,
                           top: int = 20) -> ToolResult:
        root = Path(path) if path else HOME
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        budget = max(3, min(int(seconds), 120))

        from ...desktop.sizes import count
        rows, whole = await asyncio.to_thread(count, root, budget)
        cut = not whole
        if not rows:
            return ToolResult(True, f"no sub-folders under {root}.")
        n = max(1, min(int(top), 60))
        body = [f"under {root}:"]
        for total, files, name in rows[:n]:
            gb = total / 1024**3
            size = f"{gb:7.2f} GB" if gb >= 1 else f"{total / 1024**2:7.1f} MB"
            body.append(f"  {size}  {files:>7,} files  {name}")
        body.append(f"\ntotal shown: "
                    f"{sum(t for t, _f, _n in rows) / 1024**3:.1f} GB")
        if cut:
            body.append(f"(stopped at {budget}s, so these are a floor)")
        return ToolResult(True, "\n".join(body))

    @reg.tool("duplicate_files",
              "Find files with identical contents under a folder, by size then checksum "
              "so large files are only read when they might match.",
              _obj({"folder": STR, "min_mb": NUM, "limit": INT}, ["folder"]),
              Tier.SAFE)
    async def duplicate_files(folder: str, min_mb: float = 1.0,
                              limit: int = 25) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        floor = max(0.0, float(min_mb)) * 1024 * 1024

        def _find():
            import hashlib
            from collections import defaultdict
            by_size = defaultdict(list)
            skip = {".git", "node_modules", "__pycache__", ".venv"}
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in skip]
                for f in filenames:
                    p = Path(dirpath) / f
                    try:
                        sz = p.stat().st_size
                    except OSError:
                        continue
                    if sz >= floor:
                        by_size[sz].append(p)
            groups = []
            # Only files that share a size can be identical, so only those are
            # read -- which is what keeps this affordable.
            for sz, paths in by_size.items():
                if len(paths) < 2:
                    continue
                by_hash = defaultdict(list)
                for p in paths:
                    try:
                        h = hashlib.blake2b(digest_size=16)
                        with open(p, "rb") as fh:
                            while True:
                                b = fh.read(1 << 20)
                                if not b:
                                    break
                                h.update(b)
                        by_hash[h.hexdigest()].append(p)
                    except OSError:
                        continue
                for same in by_hash.values():
                    if len(same) > 1:
                        groups.append((sz, same))
            return sorted(groups, reverse=True)

        groups = await asyncio.to_thread(_find)
        if not groups:
            return ToolResult(True, f"no duplicate files over {min_mb:g} MB "
                                    f"under {root}.")
        wasted = sum(sz * (len(ps) - 1) for sz, ps in groups)
        n = max(1, min(int(limit), 80))
        body = [f"{len(groups)} group(s) of identical files, "
                f"{wasted / 1024**2:.0f} MB wasted:"]
        for sz, ps in groups[:n]:
            body.append(f"  {sz / 1024**2:.1f} MB x{len(ps)}:")
            for p in ps[:4]:
                body.append(f"      {p.relative_to(root)}")
        body.append("\nNothing was deleted. delete_to_bin removes one safely.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("windows_features",
              "Which optional Windows features are on -- WSL, Hyper-V, sandbox and the "
              "rest.",
              _obj({}), Tier.SAFE)
    async def windows_features() -> ToolResult:
        rows, err = await _json_ps(
            "Get-WindowsOptionalFeature -Online -ErrorAction SilentlyContinue | "
            "Where-Object State -eq 'Enabled' | "
            "Select-Object FeatureName | ConvertTo-Json -Compress", timeout=180)
        if rows is None:
            return ToolResult(False, "could not read the feature list "
                                     "(it usually needs administrator rights).")
        names = sorted(str(r.get("FeatureName", "")) for r in rows)
        notable = [n for n in names
                   if any(k in n for k in ("Linux", "Hyper", "Sandbox",
                                           "Virtual", "Container", "SSH"))]
        body = [f"{len(names)} optional feature(s) enabled."]
        if notable:
            body.append("notable:")
            body += [f"  {n}" for n in notable]
        body.append("all: " + ", ".join(names)[:600])
        return ToolResult(True, "\n".join(body))

    @reg.tool("defender_status",
              "Whether Windows Defender is on and up to date, and when it last scanned.",
              _obj({}), Tier.SAFE)
    async def defender_status() -> ToolResult:
        rows, err = await _json_ps(
            "Get-MpComputerStatus -ErrorAction SilentlyContinue | "
            "Select-Object AntivirusEnabled,RealTimeProtectionEnabled,"
            "AntivirusSignatureAge,QuickScanAge,FullScanAge | "
            "ConvertTo-Json -Compress", timeout=90)
        if rows is None:
            return ToolResult(False, "could not read Defender's status "
                                     "(another antivirus may be in charge).")
        d = rows[0]
        on = bool(d.get("AntivirusEnabled"))
        rt = bool(d.get("RealTimeProtectionEnabled"))
        sig = d.get("AntivirusSignatureAge")
        body = [f"  antivirus:       {'on' if on else 'OFF'}",
                f"  real-time:       {'on' if rt else 'OFF'}",
                f"  definitions:     "
                + (f"{sig} day(s) old" if sig is not None else "unknown")]
        for label, key in (("last quick scan", "QuickScanAge"),
                           ("last full scan", "FullScanAge")):
            v = d.get(key)
            body.append(f"  {label + ':':<17}"
                        + (f"{v} day(s) ago" if v is not None else "never"))
        warn = []
        if not on or not rt:
            warn.append("protection is off")
        if isinstance(sig, int) and sig > 7:
            warn.append("definitions are over a week old")
        if warn:
            body.append("\nworth fixing: " + "; ".join(warn))
        return ToolResult(not warn, "\n".join(body))

    @reg.tool("time_sync",
              "Whether the machine's clock is right, and how far out it is.",
              _obj({}), Tier.SAFE)
    async def time_sync() -> ToolResult:
        ok, out = await _ps("w32tm /query /status", timeout=40)
        offset_ok, offset = await _ps("w32tm /stripchart /computer:time.windows.com "
                                      "/samples:1 /dataonly", timeout=60)
        body = []
        if ok:
            for line in out.splitlines():
                if any(k in line for k in ("Source", "Last Successful",
                                          "Stratum", "Poll Interval")):
                    body.append(f"  {line.strip()}")
        import re as _re
        m = _re.search(r"[+-]?\d+\.\d+s", offset or "")
        if m:
            secs = float(m.group(0).rstrip("s"))
            body.append(f"  offset from internet time: {secs:+.3f}s")
            if abs(secs) > 2:
                body.append("  That is enough to break HTTPS and logins. "
                            "Run: w32tm /resync")
        if not body:
            return ToolResult(False, "could not read the time service.")
        return ToolResult(True, f"local time {datetime.now():%Y-%m-%d %H:%M:%S}\n"
                          + "\n".join(body))

    @reg.tool("large_downloads",
              "The biggest things in Downloads, oldest first -- usually the easiest disk "
              "space to recover.",
              _obj({"top": INT}), Tier.SAFE)
    async def large_downloads(top: int = 20) -> ToolResult:
        d = HOME / "Downloads"
        if not d.is_dir():
            return ToolResult(False, "there is no Downloads folder.")

        def _scan():
            rows = []
            for p in d.iterdir():
                try:
                    if p.is_file():
                        st = p.stat()
                        rows.append((st.st_size, st.st_mtime, p))
                except OSError:
                    continue
            return sorted(rows, reverse=True)

        rows = await asyncio.to_thread(_scan)
        if not rows:
            return ToolResult(True, "Downloads is empty.")
        total = sum(s for s, _m, _p in rows)
        n = max(1, min(int(top), 60))
        body = [f"{len(rows)} file(s), {total / 1024**3:.2f} GB in all:"]
        for sz, mtime, p in rows[:n]:
            age = (time.time() - mtime) / 86400
            body.append(f"  {sz / 1024**2:8.1f} MB  {age:5.0f} days  {p.name[:56]}")
        old_big = [(s, p) for s, m, p in rows
                   if s > 100 * 1024**2 and (time.time() - m) > 60 * 86400]
        if old_big:
            body.append(f"\n{len(old_big)} file(s) over 100 MB and older than "
                        f"two months: "
                        f"{sum(s for s, _p in old_big) / 1024**3:.1f} GB")
        return ToolResult(True, "\n".join(body))

    @reg.tool("process_by_port",
              "Which program is using a set of ports at once -- for checking several "
              "services in one go.",
              _obj({"ports": {"type": "array", "items": INT}}, ["ports"]),
              Tier.SAFE)
    async def process_by_port(ports: list) -> ToolResult:
        wanted = []
        for x in (ports or []):
            try:
                wanted.append(int(x))
            except (TypeError, ValueError):
                continue
        if not wanted:
            return ToolResult(False, "give at least one port number.")

        def _scan():
            import psutil
            found = {}
            for c in psutil.net_connections(kind="inet"):
                if c.laddr and c.laddr.port in wanted and c.status == "LISTEN":
                    name = "?"
                    try:
                        name = psutil.Process(c.pid).name() if c.pid else "?"
                    except Exception:
                        pass
                    found[c.laddr.port] = (c.pid, name, c.laddr.ip)
            return found

        try:
            found = await asyncio.to_thread(_scan)
        except Exception as e:
            return ToolResult(False, f"could not read the connections: {e} "
                                     f"(this sometimes needs admin rights).")
        body = []
        for port in wanted[:30]:
            if port in found:
                pid, name, ip = found[port]
                body.append(f"  {port:>6}  {name} (pid {pid}) on {ip}")
            else:
                body.append(f"  {port:>6}  free")
        return ToolResult(True, "\n".join(body))
