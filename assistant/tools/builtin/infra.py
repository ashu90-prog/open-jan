"""The owner's own infrastructure: phones, repos, network, disk.

These exist because the owner runs real things -- two Android phone servers,
several git projects, a Cloudflare-tunnelled site -- and asking an assistant
about them should not mean opening a terminal and remembering a hostname.
"""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal, ps_name, ps_path, ps_int

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _sh(argv: list[str], timeout: float = 60) -> tuple[int, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.DEVNULL, env={**os.environ, "NO_COLOR": "1"})
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return proc.returncode or 0, out.decode("utf-8", "replace")
    except asyncio.TimeoutError:
        return 124, f"timed out after {timeout:.0f}s"
    except Exception as e:
        return 1, f"{type(e).__name__}: {e}"


_found: dict = {}


async def find_on_web(query: str, limit: int = 5) -> list[tuple[str, str]]:
    """Search results as (title, address)."""
    import html
    import re
    from urllib.parse import parse_qs, unquote, urlparse

    from ...desktop.net import arequest
    key = " ".join(query.lower().split())
    if key in _found and time.time() - _found[key][0] < 900 and len(_found[key][1]) >= limit:
        return _found[key][1][:limit]
    # html.duckduckgo.com is the endpoint that actually serves
    # parseable results; duckduckgo.com/html/ redirects elsewhere.
    r = await arequest("GET", "https://html.duckduckgo.com/html/", params={"q": query},
                       headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
    hits: list[tuple[str, str]] = []
    for m in re.finditer(r'class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>', r.text, re.S):
        raw = html.unescape(m.group(1))
        # DuckDuckGo wraps every link in /l/?uddg=<encoded real url>
        if "uddg=" in raw:
            q = parse_qs(urlparse(raw).query).get("uddg")
            raw = unquote(q[0]) if q else raw
        title = html.unescape(re.sub(r"<[^>]+>", "", m.group(2))).strip()
        if title and raw.startswith("http") and "duckduckgo.com/y.js" not in raw:      # y.js: adverts
            hits.append((title, raw))
        if len(hits) >= limit:
            break
    if hits:
        if len(_found) > 60:
            _found.clear()
        _found[key] = (time.time(), hits)
    return hits


def register_infra(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---------------- the phone servers --------------------------------
    @reg.tool("phones",
              "Check the Android phone servers — whether they answer, over the network "
              "and over USB. Use when {owner} asks about the phones, "
              "9router or 'the servers'.", _obj({}), Tier.SAFE)
    async def phones() -> ToolResult:
        hosts = list(cfg.get("infra.phones") or [])
        if not hosts:
            return ToolResult(False, "No phone servers are set. Put their addresses under infra.phones in config/config.yaml.")
        lines = []
        for h in hosts:
            rc, _ = await _sh(["ping", "-n", "1", "-w", "1200", h], 8)
            reachable = rc == 0
            extra = ""
            if reachable:
                for port, what in ((20128, "9router"), (8022, "ssh"), (80, "http")):
                    code, _o = await _sh(
                        ["powershell", "-NoProfile", "-Command",
                         f"(Test-NetConnection {h} -Port {port} -WarningAction "
                         f"SilentlyContinue).TcpTestSucceeded"], 12)
                    if "True" in _o:
                        extra += f" {what}:open"
            lines.append(f"  {h}: {'up' if reachable else 'no reply'}{extra}")
        rc, adb = await _sh([shutil.which("adb") or "adb", "devices"], 20)
        usb = [l for l in adb.splitlines()[1:] if l.strip() and "device" in l]
        lines.append(f"  USB (adb): {len(usb)} device(s)" +
                     (": " + ", ".join(u.split()[0] for u in usb) if usb else ""))
        return ToolResult(True, "Phone servers:\n" + "\n".join(lines))

    @reg.tool("phone_run",
              "Run a command on a phone server over SSH. Read-only things are fine; "
              "anything that changes the phone is confirmed first.",
              _obj({"host": STR, "command": STR, "user": STR, "port": INT},
                   ["host", "command"]), Tier.EXEC)
    async def phone_run(host: str, command: str, user: str = "u0_a",
                        port: int = 8022) -> ToolResult:
        if not shutil.which("ssh"):
            return ToolResult(False, "ssh is not on PATH")
        rc, out = await _sh(["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8",
                             "-p", str(int(port)), f"{user}@{host}", command], 90)
        from ...brain.scrub import scrub
        clean, _ = scrub(out)
        return ToolResult(rc == 0, f"[exit {rc}] {clean[:3000]}")

    @reg.tool("adb",
              "Run an adb command against a connected Android device — logcat, shell, "
              "install, pull. For Android phones and phone debugging.",
              _obj({"args": STR, "serial": STR}, ["args"]), Tier.EXEC)
    async def adb(args: str, serial: str = "") -> ToolResult:
        exe = shutil.which("adb")
        if not exe:
            return ToolResult(False, "adb is not on PATH")
        argv = [exe] + (["-s", serial] if serial else []) + args.split()
        rc, out = await _sh(argv, 90)
        return ToolResult(rc == 0, out[:3000] or f"exit {rc}")

    # ---------------- git ------------------------------------------------
    @reg.tool("git_status",
              "What is uncommitted, and what the recent commits were, across {owner}'s "
              "projects. Give a path, or leave it blank to scan Documents.",
              _obj({"path": STR}), Tier.SAFE)
    async def git_status(path: str = "") -> ToolResult:
        roots = ([Path(path).expanduser()] if path else
                 [p.parent for p in (Path.home() / "Documents").glob("*/.git")][:12])
        if not roots:
            return ToolResult(True, "no git repositories found under Documents")
        out = []
        for r in roots:
            rc, st = await _sh(["git", "-C", str(r), "status", "--porcelain", "-b"], 25)
            if rc != 0:
                continue
            lines = st.splitlines()
            branch = lines[0].replace("## ", "") if lines else "?"
            dirty = len([l for l in lines[1:] if l.strip()])
            _rc, last = await _sh(["git", "-C", str(r), "log", "-1",
                                   "--pretty=%cr: %s"], 20)
            out.append(f"  {r.name:24} {branch[:30]:32} "
                       f"{'clean' if not dirty else str(dirty) + ' changed'}"
                       f"  | {last.strip()[:60]}")
        return ToolResult(True, "\n".join(out) or "nothing to report")

    # ---------------- network --------------------------------------------
    @reg.tool("network_check",
              "Is the internet working, how fast is the connection, and is the site up. "
              "Use when something feels slow or a download stalls.",
              _obj({"host": STR}), Tier.SAFE)
    async def network_check(host: str = "") -> ToolResult:
        lines = []
        site = re.sub(r"^https?://|/.*$", "", str(cfg.get("identity.site", "") or cfg.get("infra.site", "")))
        for target, label in ((host or "1.1.1.1", "internet"), *(((site, "your site"),) if site else ())):
            rc, out = await _sh(["ping", "-n", "2", "-w", "2000", target], 12)
            ms = ""
            for tok in out.split():
                if tok.lower().startswith("average"):
                    ms = out.split("Average =")[-1].strip()[:8]
            lines.append(f"  {label} ({target}): "
                         f"{'ok ' + ms if rc == 0 else 'unreachable'}")
        try:
            import httpx
            t0 = time.time()
            async with _client(timeout=15) as c:
                r = await c.get("https://www.google.com/generate_204")
            lines.append(f"  http round trip: {(time.time()-t0)*1000:.0f} ms "
                         f"(HTTP {r.status_code})")
        except Exception as e:
            lines.append(f"  http: failed ({type(e).__name__})")
        return ToolResult(True, "\n".join(lines))

    @reg.tool("download",
              "Download a file to the Downloads folder, verified against the size the "
              "server reports — a truncated download is reported, not left to fail later.",
              _obj({"url": STR, "name": STR}, ["url"]), Tier.EXEC)
    async def download(url: str, name: str = "") -> ToolResult:
        if not url.startswith(("http://", "https://")):
            return ToolResult(False, "only http(s) URLs")
        dest = Path.home() / "Downloads" / (name or url.split("/")[-1].split("?")[0]
                                            or "download.bin")
        try:
            import httpx
            async with httpx.AsyncClient(timeout=httpx.Timeout(600, connect=20),
                                         follow_redirects=True) as c:
                async with c.stream("GET", url) as r:
                    if r.status_code >= 400:
                        return ToolResult(False, f"HTTP {r.status_code}")
                    expected = int(r.headers.get("content-length") or 0)
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    with dest.open("wb") as fh:
                        async for chunk in r.aiter_bytes(1 << 16):
                            fh.write(chunk)
        except Exception as e:
            return ToolResult(False, f"download failed: {e}")
        got = dest.stat().st_size
        if expected and got != expected:
            return ToolResult(False, f"TRUNCATED: {got:,} of {expected:,} bytes at {dest}")
        return ToolResult(True, f"saved {got:,} bytes to {dest}")

    # ---------------- the machine ------------------------------------------
    @reg.tool("disk_report",
              "What is filling the disk: free space plus the biggest folders and the "
              "junk that can safely go.", _obj({"path": STR}), Tier.SAFE)
    async def disk_report(path: str = "") -> ToolResult:
        root = Path(path).expanduser() if path else Path.home()
        total, used, free = shutil.disk_usage("C:/")
        lines = [f"C: {free // 2**30} GB free of {total // 2**30} GB "
                 f"({used * 100 // total}% used)"]
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        from ...desktop.sizes import count
        rows, whole = await asyncio.to_thread(count, root, 40)
        lines.append(f"\nBiggest folders in {root}:")
        lines += [f"  {t / 2**30:>7.2f} GB  {n}" for t, _f, n in rows[:8]]
        if not whole:
            lines.append("(it was still counting when the time ran out)")
        tmp = Path(os.getenv("TEMP", ""))
        if tmp.is_dir():
            sizes, _ = await asyncio.to_thread(count, tmp, 10)
            lines.append(f"\nTemp folder: {sum(x[0] for x in sizes) / 2**30:.2f} GB in {tmp} (safe to clear)")
        return ToolResult(True, "\n".join(lines))

    @reg.tool("power_status", "Battery level, whether it is charging, and time left.",
              _obj({}), Tier.SAFE)
    async def power_status() -> ToolResult:
        # EstimatedRunTime is 71582788 (0x44444444) when Windows does not
        # know -- printing that as "minutes left" is nonsense.
        ps = ("$b = Get-CimInstance Win32_Battery; if ($b) { "
              "$rt = $b.EstimatedRunTime; "
              "$t = if ($rt -and $rt -lt 100000) { \"$rt min left\" } "
              "else { 'time unknown' }; "
              "'{0}% | {1} | {2}' -f $b.EstimatedChargeRemaining, "
              "$(if ($b.BatteryStatus -eq 2) {'charging'} else {'on battery'}), $t "
              "} else { 'no battery (desktop?)' }")
        rc, out = await _sh(["powershell", "-NoProfile", "-Command", ps], 20)
        return ToolResult(True, out.strip() or "unknown")

    @reg.tool("screen_time",
              "Which programs are open and how long they have been running — a rough "
              "sense of where the day went.", _obj({"top": INT}), Tier.SAFE)
    async def screen_time(top: int = 10) -> ToolResult:
        ps = ("Get-Process | Where-Object { $_.MainWindowTitle } | "
              "Select-Object Name,@{n='Mins';e={[math]::Round(((Get-Date)-$_.StartTime)"
              ".TotalMinutes)}},MainWindowTitle | Sort-Object Mins -Descending | "
              f"Select-Object -First {int(top)} | ConvertTo-Json -Compress")
        rc, out = await _sh(["powershell", "-NoProfile", "-Command", ps], 30)
        try:
            import json
            rows = json.loads(out or "[]")
            if isinstance(rows, dict):
                rows = [rows]
        except Exception:
            return ToolResult(False, "could not read process times")
        return ToolResult(True, "\n".join(
            f"  {d.get('Mins', 0):>5} min  {d.get('Name', '?'):18} "
            f"{str(d.get('MainWindowTitle') or '')[:44]}" for d in rows))

    @reg.tool("web_search",
              "Search the web and get real results with links. Use for anything current "
              "or outside {owner}'s notes.",
              _obj({"query": STR, "limit": INT}, ["query"]), Tier.SAFE)
    async def web_search(query: str, limit: int = 5) -> ToolResult:
        try:
            hits = [f"- {t[:95]}\n  {u}" for t, u in await find_on_web(query, int(limit))]
        except Exception as e:
            return ToolResult(False, f"search failed: {e}")
        return ToolResult(bool(hits), "\n".join(hits) or "no results")
