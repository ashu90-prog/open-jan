"""Deeper system state: services, tasks, hardware, logs."""

from __future__ import annotations

import asyncio
import json
from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal, ps_name, ps_path, ps_int

STR = {"type": "string"}
INT = {"type": "integer"}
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


def register_sys2(reg: Registry, ctx) -> None:

    @reg.tool("services",
              "Windows services that are running, or one in particular. For checking "
              "something that should be up really is.",
              _obj({"filter": STR, "stopped": BOOL}), Tier.SAFE)
    async def services(filter: str = "", stopped: bool = False) -> ToolResult:
        want = "Stopped" if stopped else "Running"
        rows, err = await _json_ps(
            f"Get-Service | Where-Object Status -eq {ps_literal(want)} | "
            f"Select-Object Name,DisplayName,StartType | ConvertTo-Json -Compress")
        if rows is None:
            return ToolResult(False, f"could not list services: {err}")
        if filter:
            f = filter.lower()
            rows = [r for r in rows
                    if f in str(r.get("Name", "")).lower()
                    or f in str(r.get("DisplayName", "")).lower()]
        if not rows:
            return ToolResult(False, f"no {want.lower()} service matches {filter!r}.")
        body = [f"{len(rows)} {want.lower()} service(s):"]
        for r in rows[:50]:
            body.append(f"  {str(r.get('Name', ''))[:28]:<28} "
                        f"{str(r.get('DisplayName', ''))[:46]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("restart_service",
              "Stop and start a Windows service -- the usual fix for one that has wedged.",
              _obj({"name": STR}, ["name"]), Tier.DANGEROUS)
    async def restart_service(name: str) -> ToolResult:
        try:
            safe = ps_name(name, "service name")
        except ValueError as e:
            return ToolResult(False, str(e))
        ok, out = await _ps(f"Restart-Service -Name {safe} -Force "
                            f"-ErrorAction Stop; Write-Output restarted")
        if not ok:
            return ToolResult(False, f"could not restart {name!r}: {out[:250]}\n"
                                     f"Some services need administrator rights.")
        return ToolResult(True, f"{name} has been restarted.")

    @reg.tool("windows_tasks",
              "Tasks Windows runs on a schedule -- what starts by itself, and when. The "
              "place unwanted startup behaviour usually hides.",
              _obj({"filter": STR, "enabled_only": BOOL}), Tier.SAFE)
    async def scheduled_tasks(filter: str = "",
                              enabled_only: bool = True) -> ToolResult:
        cond = "Where-Object State -ne 'Disabled' | " if enabled_only else ""
        rows, err = await _json_ps(
            f"Get-ScheduledTask | {cond}"
            f"Select-Object TaskName,TaskPath,State | ConvertTo-Json -Compress")
        if rows is None:
            return ToolResult(False, f"could not list tasks: {err}")
        if filter:
            f = filter.lower()
            rows = [r for r in rows
                    if f in str(r.get("TaskName", "")).lower()
                    or f in str(r.get("TaskPath", "")).lower()]
        else:
            # Microsoft's own tasks drown out anything interesting.
            rows = [r for r in rows
                    if not str(r.get("TaskPath", "")).startswith("\\Microsoft\\")]
        if not rows:
            return ToolResult(True, "nothing matching." if filter else
                              "no non-Microsoft scheduled tasks.")
        body = [f"{len(rows)} task(s):"]
        for r in rows[:50]:
            body.append(f"  {str(r.get('TaskName', ''))[:40]:<40} "
                        f"{r.get('State', '')}  {r.get('TaskPath', '')}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("event_errors",
              "Recent errors from the Windows event log -- what the machine itself thinks "
              "went wrong. For crashes with no other explanation.",
              _obj({"hours": INT, "limit": INT}), Tier.SAFE)
    async def event_errors(hours: int = 24, limit: int = 20) -> ToolResult:
        h = max(1, min(int(hours), 168))
        rows, err = await _json_ps(
            f"Get-WinEvent -FilterHashtable @{{LogName='System','Application'; "
            f"Level=1,2; StartTime=(Get-Date).AddHours(-{ps_int(h, 1, 168)})}} "
            f"-MaxEvents 60 -ErrorAction SilentlyContinue | "
            f"Select-Object TimeCreated,ProviderName,Id,"
            f"@{{n='Msg';e={{$_.Message -replace '\\s+',' '}}}} | "
            f"ConvertTo-Json -Compress", timeout=120)
        if rows is None:
            return ToolResult(True, f"no errors logged in the last {h}h "
                                    f"(or the log could not be read).")
        if not rows:
            return ToolResult(True, f"no errors or critical events in the last {h}h.")
        n = max(1, min(int(limit), 60))
        body = [f"{len(rows)} error(s) in the last {h}h:"]
        for r in rows[:n]:
            when = str(r.get("TimeCreated", ""))[:19].replace("T", " ")
            body.append(f"  {when}  {str(r.get('ProviderName', ''))[:28]} "
                        f"(id {r.get('Id')})")
            body.append(f"      {str(r.get('Msg', ''))[:150]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("gpu_info",
              "Which graphics hardware this machine has, with driver and memory. For "
              "working out what can actually be run on it.",
              _obj({}), Tier.SAFE)
    async def gpu_info() -> ToolResult:
        rows, err = await _json_ps(
            "Get-CimInstance Win32_VideoController | "
            "Select-Object Name,DriverVersion,AdapterRAM,"
            "CurrentHorizontalResolution,CurrentVerticalResolution | "
            "ConvertTo-Json -Compress")
        if rows is None:
            return ToolResult(False, f"could not read the graphics hardware: {err}")
        body = [f"{len(rows)} graphics adapter(s):"]
        for r in rows:
            ram = r.get("AdapterRAM") or 0
            body.append(f"  {r.get('Name', '?')}")
            if ram:
                body.append(f"      {int(ram) / 1024**3:.1f} GB "
                            f"(as Windows reports it -- often wrong above 4 GB)")
            body.append(f"      driver {r.get('DriverVersion', '?')}")
            if r.get("CurrentHorizontalResolution"):
                body.append(f"      driving {r['CurrentHorizontalResolution']}"
                            f"x{r['CurrentVerticalResolution']}")
        # nvidia-smi knows better when it is there.
        ok, smi = await _ps("nvidia-smi --query-gpu=name,memory.total,memory.used,"
                            "temperature.gpu --format=csv,noheader", timeout=40)
        if ok and smi and "," in smi:
            body.append("")
            body.append("from nvidia-smi (accurate):")
            for line in smi.splitlines():
                body.append(f"  {line.strip()}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("battery_health",
              "How worn the battery is: what it was designed to hold against what it "
              "holds now.",
              _obj({}), Tier.SAFE)
    async def battery_health() -> ToolResult:
        rows, err = await _json_ps(
            "Get-CimInstance -ClassName BatteryStaticData "
            "-Namespace ROOT/WMI -ErrorAction SilentlyContinue | "
            "Select-Object DesignedCapacity | ConvertTo-Json -Compress")
        full, _e = await _json_ps(
            "Get-CimInstance -ClassName BatteryFullChargedCapacity "
            "-Namespace ROOT/WMI -ErrorAction SilentlyContinue | "
            "Select-Object FullChargedCapacity | ConvertTo-Json -Compress")
        if not rows or not full:
            return ToolResult(False, "this machine does not report battery capacity "
                                     "(desktops usually do not).")
        try:
            design = int(rows[0]["DesignedCapacity"])
            now = int(full[0]["FullChargedCapacity"])
        except Exception:
            return ToolResult(False, "the battery figures could not be read.")
        health = now / design * 100 if design else 0
        verdict = ("as new" if health >= 95 else "healthy" if health >= 80 else
                   "worn" if health >= 60 else "badly worn -- consider replacing")
        return ToolResult(True, f"  designed to hold: {design:,} mWh\n"
                                f"  holds now:        {now:,} mWh\n"
                                f"  health:           {health:.0f}% -- {verdict}")

    @reg.tool("usb_devices",
              "What is plugged in over USB right now.",
              _obj({}), Tier.SAFE)
    async def usb_devices() -> ToolResult:
        rows, err = await _json_ps(
            "Get-PnpDevice -Class USB,DiskDrive,Keyboard,Mouse,Camera "
            "-Status OK -ErrorAction SilentlyContinue | "
            "Select-Object FriendlyName,Class | ConvertTo-Json -Compress")
        if rows is None:
            return ToolResult(False, f"could not list devices: {err}")
        seen, body = set(), [f"{len(rows)} device(s) attached:"]
        for r in rows:
            name = str(r.get("FriendlyName") or "").strip()
            if not name or name in seen:
                continue
            seen.add(name)
            body.append(f"  {str(r.get('Class', '')):<12} {name[:60]}")
        return ToolResult(True, "\n".join(body[:60]))

    @reg.tool("printers",
              "Printers set up on this machine and whether they are ready.",
              _obj({}), Tier.SAFE)
    async def printers() -> ToolResult:
        rows, err = await _json_ps(
            "Get-Printer -ErrorAction SilentlyContinue | "
            "Select-Object Name,PrinterStatus,Default,PortName | "
            "ConvertTo-Json -Compress")
        if rows is None:
            return ToolResult(False, f"could not list printers: {err}")
        if not rows:
            return ToolResult(True, "no printers are set up.")
        body = [f"{len(rows)} printer(s):"]
        for r in rows:
            mark = "  (default)" if r.get("Default") else ""
            body.append(f"  {str(r.get('Name', ''))[:42]:<42} "
                        f"{r.get('PrinterStatus', '')}{mark}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("process_tree",
              "A program and everything it started, with memory for each -- for seeing "
              "where a browser's many processes come from.",
              _obj({"name": STR}, ["name"]), Tier.SAFE)
    async def process_tree(name: str) -> ToolResult:
        def _build():
            import psutil
            roots = []
            for p in psutil.process_iter(["name", "pid"]):
                try:
                    if (p.info["name"] or "").lower().startswith(name.lower()):
                        roots.append(p)
                except Exception:
                    continue
            out, total = [], 0.0
            for r in roots[:8]:
                try:
                    kids = r.children(recursive=True)
                    rss = r.memory_info().rss
                    total += rss
                    out.append((r.pid, r.name(), rss / 1024**2, len(kids)))
                    for k in kids[:40]:
                        try:
                            krss = k.memory_info().rss
                            total += krss
                            out.append((k.pid, "  " + k.name(),
                                        krss / 1024**2, 0))
                        except Exception:
                            continue
                except Exception:
                    continue
            return out, total / 1024**2

        try:
            rows, total = await asyncio.to_thread(_build)
        except ImportError:
            return ToolResult(False, "psutil is not installed.")
        if not rows:
            return ToolResult(False, f"nothing running matches {name!r}.")
        body = [f"{name}: {total:.0f} MB across {len(rows)} process(es)"]
        for pid, nm, mb, kids in rows[:40]:
            extra = f"  ({kids} children)" if kids else ""
            body.append(f"  {mb:8.1f} MB  {nm} (pid {pid}){extra}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("schedule_shutdown",
              "Shut down, restart or sleep the machine after a delay -- or cancel one "
              "already counting down.",
              _obj({"action": STR, "minutes": INT}, ["action"]), Tier.DANGEROUS)
    async def schedule_shutdown(action: str, minutes: int = 0) -> ToolResult:
        a = action.strip().lower()
        secs = max(0, int(minutes)) * 60
        if a == "cancel":
            ok, out = await _ps("shutdown /a", timeout=30)
            return ToolResult(True, "any pending shutdown has been cancelled."
                              if ok else "nothing was scheduled.")
        flags = {"shutdown": "/s", "restart": "/r", "reboot": "/r",
                 "hibernate": "/h", "logoff": "/l"}
        if a not in flags:
            return ToolResult(False, f"try: {', '.join(sorted(flags))}, or cancel.")
        if a == "hibernate" and secs:
            return ToolResult(False, "hibernate cannot be delayed.")
        argv = f"shutdown {flags[a]}" + (f" /t {secs}" if secs else " /t 0")
        ok, out = await _ps(argv, timeout=30)
        if not ok:
            return ToolResult(False, f"could not schedule it: {out[:200]}")
        when = f"in {minutes} minute(s)" if secs else "now"
        return ToolResult(True, f"{a} scheduled {when}. "
                                f"Cancel it with action=cancel.")
