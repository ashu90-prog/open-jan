"""The environment this machine runs in: variables, PATH, installed software."""

from __future__ import annotations

import asyncio
import os
import re
import shutil
import subprocess
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

# Names whose value must never be printed, however they are asked for.
SECRETISH = re.compile(r"(?i)(key|token|secret|password|passwd|credential|auth)")


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _ps(script: str, timeout: float = 90.0) -> tuple[bool, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-NonInteractive", "-Command", script,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return (proc.returncode == 0), (out or b"").decode("utf-8", "replace")
    except asyncio.TimeoutError:
        return False, f"timed out after {timeout:.0f}s"
    except Exception as e:
        return False, str(e)


def register_env(reg: Registry, ctx) -> None:

    # ---- 45 ------------------------------------------------------------
    @reg.tool("env_vars",
              "Environment variables, with anything that looks like a key or password "
              "shown only as set/not set, never printed.",
              _obj({"filter": STR}), Tier.SAFE)
    def env_vars(filter: str = "") -> ToolResult:
        rows = []
        hidden = 0
        for k, v in sorted(os.environ.items()):
            if filter and filter.lower() not in k.lower():
                continue
            if SECRETISH.search(k):
                rows.append(f"  {k} = <set, {len(v)} characters -- not shown>")
                hidden += 1
            else:
                rows.append(f"  {k} = {v[:120]}" + ("..." if len(v) > 120 else ""))
        if not rows:
            return ToolResult(False, f"no variable matches {filter!r}.")
        head = f"{len(rows)} variable(s)"
        if hidden:
            head += f", {hidden} of them withheld because the name suggests a secret"
        return ToolResult(True, head + ":\n" + "\n".join(rows[:80]))

    # ---- 46 ------------------------------------------------------------
    @reg.tool("check_path",
              "What is on PATH, which entries are broken, and whether a given command can "
              "be found. The usual reason a tool 'is installed' but will not run.",
              _obj({"command": STR}), Tier.SAFE)
    def check_path(command: str = "") -> ToolResult:
        parts = [p for p in os.environ.get("PATH", "").split(os.pathsep) if p]
        missing = [p for p in parts if not Path(p).is_dir()]
        dupes = [p for p in set(parts) if parts.count(p) > 1]
        if command:
            found = shutil.which(command)
            body = [f"{command}: " + (f"found at {found}" if found
                                      else "NOT on PATH")]
            if not found:
                # Look for it in the obvious places before giving up.
                guesses = []
                for base in (Path.home() / "AppData/Local/Programs",
                             Path("C:/Program Files"), Path("C:/Program Files (x86)")):
                    if base.is_dir():
                        try:
                            for hit in base.glob(f"*/{command}.exe"):
                                guesses.append(str(hit))
                            for hit in base.glob(f"*/*/{command}.exe"):
                                guesses.append(str(hit))
                        except OSError:
                            pass
                if guesses:
                    body.append("  but it exists here, just not on PATH:")
                    body += [f"    {g}" for g in guesses[:5]]
            body.append("")
            body.append(f"PATH has {len(parts)} entries"
                        + (f", {len(missing)} pointing at folders that do not exist"
                           if missing else ""))
            return ToolResult(bool(found), "\n".join(body))
        body = [f"PATH has {len(parts)} entries:"]
        body += [f"  {p}" for p in parts[:40]]
        if missing:
            body.append("")
            body.append(f"{len(missing)} entry(s) point at folders that do not exist:")
            body += [f"  {p}" for p in missing[:12]]
        if dupes:
            body.append(f"{len(dupes)} duplicate entry(s).")
        return ToolResult(True, "\n".join(body))

    # ---- 47 ------------------------------------------------------------
    @reg.tool("installed_apps",
              "Programs installed on this machine, with versions and how much room each "
              "takes. Use it before installing something that is already here.",
              _obj({"filter": STR, "limit": INT}), Tier.SAFE)
    async def installed_apps(filter: str = "", limit: int = 40) -> ToolResult:
        ps = ("Get-ItemProperty "
              "HKLM:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*, "
              "HKLM:\\Software\\WOW6432Node\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\*, "
              "HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\* "
              "-ErrorAction SilentlyContinue | "
              "Where-Object DisplayName | "
              "Select-Object DisplayName,DisplayVersion,EstimatedSize | "
              "Sort-Object DisplayName | ConvertTo-Json -Compress")
        ok, out = await _ps(ps)
        if not ok:
            return ToolResult(False, f"could not read the installed list: {out[:200]}")
        import json
        try:
            data = json.loads(out) if out.strip() else []
        except Exception:
            return ToolResult(False, "the installed list could not be parsed.")
        if isinstance(data, dict):
            data = [data]
        rows = []
        for d in data:
            name = str(d.get("DisplayName") or "")
            if filter and filter.lower() not in name.lower():
                continue
            size = d.get("EstimatedSize") or 0
            rows.append((int(size), name, str(d.get("DisplayVersion") or "")))
        if not rows:
            return ToolResult(False, f"nothing installed matches {filter!r}.")
        rows.sort(key=lambda r: -r[0])
        n = max(1, min(int(limit), 150))
        body = [f"{len(rows)} program(s)" + (f" matching {filter!r}" if filter else "")
                + ", largest first:"]
        for size, name, ver in rows[:n]:
            mb = f"{size / 1024:7.0f} MB" if size else "       ?  "
            body.append(f"  {mb}  {name[:50]:<50} {ver}")
        return ToolResult(True, "\n".join(body))

    # ---- 48 ------------------------------------------------------------
    @reg.tool("windows_info",
              "Which version and build of Windows this is. Pass check_updates to also ask "
              "whether updates are waiting -- that part alone takes about a minute, so it "
              "is off unless asked for.",
              _obj({"check_updates": BOOL}), Tier.SAFE)
    async def windows_info(check_updates: bool = False) -> ToolResult:
        ok, out = await _ps(
            "$o = Get-CimInstance Win32_OperatingSystem; "
            "$c = Get-CimInstance Win32_ComputerSystem; "
            "Write-Output \"$($o.Caption)|$($o.Version)|$($o.BuildNumber)|"
            "$($o.OSArchitecture)|$($c.Manufacturer) $($c.Model)|"
            "$([math]::Round($c.TotalPhysicalMemory/1GB,1))\"")
        if not ok:
            return ToolResult(False, f"could not read the system details: {out[:200]}")
        bits = out.strip().split("|")
        labels = ["edition", "version", "build", "architecture", "machine",
                  "RAM (GB)"]
        body = [f"  {lab + ':':<16}{val}"
                for lab, val in zip(labels, bits) if val]
        if check_updates:
            # Asking Windows Update takes the better part of a minute: it goes
            # out to Microsoft's servers. Only when asked.
            ok2, upd = await _ps(
                "try { (New-Object -ComObject Microsoft.Update.Session)"
                ".CreateUpdateSearcher().Search('IsInstalled=0').Updates.Count } "
                "catch { 'unknown' }", timeout=120)
            if ok2 and upd.strip().isdigit():
                n = int(upd.strip())
                body.append(f"  {'updates:':<16}"
                            + (f"{n} waiting" if n else "up to date"))
            else:
                body.append(f"  {'updates:':<16}could not be checked")
        return ToolResult(True, "\n".join(body))

    # ---- 49 ------------------------------------------------------------
    @reg.tool("python_packages",
              "Which Python packages are installed in Jan's own environment, and their "
              "versions. For working out why an import fails.",
              _obj({"filter": STR}), Tier.SAFE)
    async def python_packages(filter: str = "") -> ToolResult:
        import sys
        try:
            from importlib import metadata
            rows = []
            for dist in metadata.distributions():
                try:
                    name = dist.metadata["Name"] or ""
                    if filter and filter.lower() not in name.lower():
                        continue
                    rows.append((name, dist.version or "?"))
                except Exception:
                    continue
        except Exception as e:
            return ToolResult(False, f"could not list packages: {e}")
        if not rows:
            return ToolResult(False, f"nothing installed matches {filter!r}.")
        rows.sort(key=lambda r: r[0].lower())
        body = [f"python {sys.version.split()[0]} at {sys.executable}",
                f"{len(rows)} package(s)"
                + (f" matching {filter!r}" if filter else "") + ":"]
        body += [f"  {n:<34} {v}" for n, v in rows[:90]]
        return ToolResult(True, "\n".join(body))

    # ---- 50 ------------------------------------------------------------
    @reg.tool("restart_explorer",
              "Restart the Windows shell. Fixes a frozen taskbar, a stuck tray icon or an "
              "unresponsive Start menu without rebooting. Open windows stay open.",
              _obj({}), Tier.DANGEROUS)
    async def restart_explorer() -> ToolResult:
        try:
            subprocess.run(["taskkill", "/F", "/IM", "explorer.exe"],
                           capture_output=True, timeout=30)
            await asyncio.sleep(1.5)
            subprocess.Popen(["explorer.exe"])
            await asyncio.sleep(2.0)
        except Exception as e:
            return ToolResult(False, f"could not restart the shell: {e}")
        return ToolResult(True, "the Windows shell has restarted. The taskbar and "
                                "desktop icons will reappear in a moment; your "
                                "application windows were not touched.")
