"""The machine itself: sound, display, power, cleanup.

All of it through Windows' own interfaces. Nothing here needs a model, so
each one should land in well under a second.
"""

from __future__ import annotations

import asyncio
import re
import subprocess

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _ps(script: str, timeout: float = 25.0) -> tuple[bool, str]:
    """Run a PowerShell snippet and return (ok, output)."""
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


def _tap(vk: int, times: int = 1) -> None:
    """Press a virtual key, including the media keys."""
    import ctypes
    u = ctypes.windll.user32
    for _ in range(max(1, times)):
        u.keybd_event(vk, 0, 0, 0)
        u.keybd_event(vk, 0, 2, 0)


VK = {"mute": 0xAD, "down": 0xAE, "up": 0xAF, "next": 0xB0, "prev": 0xB1,
      "stop": 0xB2, "play": 0xB3}


def register_system(reg: Registry, ctx) -> None:

    # ---- 23 ------------------------------------------------------------
    @reg.tool("volume",
              "Set or nudge the system volume: a number 0-100, or 'up', 'down', 'mute'.",
              _obj({"level": INT, "action": STR}), Tier.INSTANT)
    async def volume(level: int = -1, action: str = "") -> ToolResult:
        act = (action or "").strip().lower()
        if act in ("mute", "unmute", "toggle"):
            _tap(VK["mute"])
            return ToolResult(True, "toggled mute.")
        if act in ("up", "down"):
            # Each tap is two percent, so five taps is a noticeable step.
            _tap(VK[act], times=5)
            return ToolResult(True, f"volume {act}.")
        if 0 <= int(level) <= 100:
            # Drop to zero, then tap up: the media keys have no absolute set,
            # and this is exact without needing a COM audio binding.
            _tap(VK["down"], times=50)
            _tap(VK["up"], times=int(round(int(level) / 2)))
            return ToolResult(True, f"volume set to about {int(level)}%.")
        return ToolResult(False, "give level 0-100, or action up/down/mute.")

    # ---- 24 ------------------------------------------------------------
    @reg.tool("media",
              "Music and video sound, in any app: play, pause, stop, next, previous, or what (is playing). "
              "With song it finds that song, artist or playlist on Spotify and plays it, opening Spotify itself; with app=youtube it opens that video and plays it. "
              "When the owner says play, use this: a search is never enough. "
              "Needs no window and no key press, takes about a second, and reports what is REALLY playing now: "
              "use it for everything about music instead of space, media keys or do_on_screen.",
              _obj({"action": STR, "song": STR, "app": STR}, ["action"]), Tier.INSTANT)
    async def media(action: str, song: str = "", app: str = "") -> ToolResult:
        import asyncio
        from ...desktop import play
        a = action.strip().lower()
        what = {"pause": "stop", "stop": "stop", "play": "go", "resume": "go", "next": "next", "skip": "next", "forward": "next",
                "previous": "back", "prev": "back", "back": "back", "what": "what", "status": "what", "toggle": "toggle"}.get(a)
        heard = (what, app.strip()) if what else play.asked(action)
        if a == "play" and song.strip() or a.startswith("play ") and not heard:
            heard = "video" if re.search(r"(?i)you\s?tube|video", f"{app} {action}") else "play", song.strip() or action.strip()[5:]
        if not heard:
            return ToolResult(False, "try: play, pause, next, previous, stop, what; or play with a song name.")
        if heard[0] == "toggle":
            from ...desktop import media as m
            heard = ("stop" if any(p.playing for p in m.players(titles=False)) else "go"), heard[1]
        out = await asyncio.to_thread(play.act, *heard)
        return ToolResult(*(out or (False, "nothing is loaded in any player right now.")))

    # ---- 25 ------------------------------------------------------------
    @reg.tool("lock_screen", "Lock the computer straight away.", _obj({}), Tier.INSTANT)
    async def lock_screen() -> ToolResult:
        import ctypes
        ok = bool(ctypes.windll.user32.LockWorkStation())
        return ToolResult(ok, "locked." if ok else "could not lock the screen.")

    # ---- 26 ------------------------------------------------------------
    @reg.tool("keep_awake",
              "Stop the screen sleeping while something long is running, and let it sleep "
              "again afterwards.",
              _obj({"on": BOOL}), Tier.INSTANT)
    async def keep_awake(on: bool = True) -> ToolResult:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM, ES_DISPLAY = 0x80000000, 0x00000001, 0x00000002
        flags = (ES_CONTINUOUS | ES_SYSTEM | ES_DISPLAY) if on else ES_CONTINUOUS
        ok = bool(ctypes.windll.kernel32.SetThreadExecutionState(flags))
        if not ok:
            return ToolResult(False, "Windows refused the request.")
        return ToolResult(True, "the screen will stay awake until told otherwise."
                          if on else "the screen may sleep normally again.")

    # ---- 27 ------------------------------------------------------------
    @reg.tool("recycle_bin",
              "How much is in the recycle bin, and empty it if asked. Emptying cannot be "
              "undone, so it asks first.",
              _obj({"empty": BOOL}), Tier.DANGEROUS)
    async def recycle_bin(empty: bool = False) -> ToolResult:
        if not empty:
            ok, out = await _ps(
                "$s=(New-Object -ComObject Shell.Application).Namespace(10);"
                "$i=$s.Items(); $n=$i.Count;"
                "$b=0; foreach($x in $i){ $b += $x.Size };"
                "Write-Output \"$n items, $([math]::Round($b/1MB,1)) MB\"")
            return ToolResult(ok, f"recycle bin: {out}" if ok else out)
        ok, out = await _ps("Clear-RecycleBin -Force -ErrorAction Stop; "
                            "Write-Output emptied")
        return ToolResult(ok, "recycle bin emptied." if ok else
                          f"could not empty it: {out}")

    # ---- 28 ------------------------------------------------------------
    @reg.tool("night_light",
              "Turn the warm night-time screen tint on or off.",
              _obj({"on": BOOL}), Tier.INSTANT)
    async def night_light(on: bool = True) -> ToolResult:
        # Night light has no supported API; the setting lives in the registry
        # and only the Settings app applies it cleanly, so drive that.
        ok, _ = await _ps("Start-Process ms-settings:nightlight")
        if not ok:
            return ToolResult(False, "could not open the display settings.")
        await asyncio.sleep(1.2)
        want = "on" if on else "off"
        return ToolResult(True, f"opened the night light settings -- "
                                f"turn it {want} there, or say "
                                f"'click the night light switch' and I will.")

    # ---- 29 ------------------------------------------------------------
    @reg.tool("wifi_networks",
              "Which network this machine is on, its signal, and what else is in range.",
              _obj({}), Tier.SAFE)
    async def wifi_networks() -> ToolResult:
        ok, out = await _ps("netsh wlan show interfaces", timeout=25)
        if not ok or "There is no wireless" in out:
            ok2, out2 = await _ps(
                "Get-NetAdapter | Where-Object Status -eq 'Up' | "
                "Select-Object Name,LinkSpeed | Format-Table -Auto | Out-String")
            return ToolResult(ok2, "no wireless interface; wired adapters:\n" + out2)
        keep = ("SSID", "Signal", "State", "Radio type", "Channel",
                "Receive rate", "Transmit rate", "Authentication")
        rows = [l.strip() for l in out.splitlines()
                if any(l.strip().startswith(k) for k in keep)]
        return ToolResult(True, "current connection:\n"
                          + "\n".join(f"  {r}" for r in rows))

    # ---- 30 ------------------------------------------------------------
    @reg.tool("storage_hogs",
              "What is actually filling the disk: the biggest folders under a path, so "
              "there is something to act on rather than just a percentage.",
              _obj({"path": STR, "top": INT, "seconds": INT}), Tier.SAFE)
    async def storage_hogs(path: str = "", top: int = 12,
                           seconds: int = 20) -> ToolResult:
        from pathlib import Path as _P
        root = _P(path) if path else _P.home()
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        budget = max(3.0, min(float(seconds), 120.0))
        from ...desktop.sizes import count
        rows, whole = await asyncio.to_thread(count, root, budget)
        sizes, ran_out = [(t, n) for t, _f, n in rows], not whole
        if not sizes:
            return ToolResult(True, f"no sub-folders under {root}")
        n = max(1, min(int(top), 40))
        body = [f"biggest folders under {root}:"]
        for total, name in sizes[:n]:
            gb = total / (1024 ** 3)
            unit = f"{gb:6.2f} GB" if gb >= 1 else f"{total / (1024 ** 2):6.1f} MB"
            body.append(f"  {unit}  {name}")
        body.append(f"\ntotal across these: "
                    f"{sum(s for s, _ in sizes) / (1024 ** 3):.1f} GB")
        if ran_out:
            body.append(f"(stopped after {budget:.0f}s, so these figures are a "
                        f"floor, not a total -- raise `seconds` for a full count)")
        return ToolResult(True, "\n".join(body))
