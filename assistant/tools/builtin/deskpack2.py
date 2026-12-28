"""More desktop control: clipboard, input, screens, app handling."""

from __future__ import annotations

import asyncio
import ctypes
import subprocess
import time
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_desk2(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    @reg.tool("type_slowly",
              "Type text a character at a time, for fields that drop input typed too "
              "fast -- some web forms and remote desktops do.",
              _obj({"text": STR, "delay_ms": INT}, ["text"]), Tier.INSTANT)
    async def type_slowly(text: str, delay_ms: int = 25) -> ToolResult:
        from ...desktop import tier2_uia as t2
        from ...desktop import input_win as win
        if t2.has_password_field():
            return ToolResult(False, "Refused: a password field has focus.")
        field = t2.focused_field() or {}
        name = str(field.get("name", ""))
        delay = max(1, min(int(delay_ms), 500)) / 1000
        for ch in text[:2000]:
            win.type_text(ch)
            await asyncio.sleep(delay)
        return ToolResult(True, f"typed {len(text[:2000])} character(s) into "
                                f"{name[:40] or 'the focused field'} "
                                f"at {delay_ms}ms each.")

    @reg.tool("press_sequence",
              "Press several key combinations one after another, with a pause between -- "
              "for a menu path or a dialog that needs settling time.",
              _obj({"keys": ARR, "pause_ms": INT}, ["keys"]), Tier.INSTANT)
    async def press_sequence(keys: list, pause_ms: int = 150) -> ToolResult:
        from ...desktop import input_win as win
        combos = [str(k).strip() for k in (keys or []) if str(k).strip()][:30]
        if not combos:
            return ToolResult(False, "give at least one key combination.")
        gap = max(0, min(int(pause_ms), 3000)) / 1000
        done = []
        for combo in combos:
            try:
                win.press(combo)
                done.append(combo)
            except Exception as e:
                return ToolResult(False, f"sent {done}, then {combo!r} failed: {e}")
            await asyncio.sleep(gap)
        return ToolResult(True, f"sent: {' -> '.join(done)}")

    @reg.tool("copy_from_screen",
              "Select everything in the focused field or document and copy it, then show "
              "what was copied.",
              _obj({}), Tier.INSTANT)
    async def copy_from_screen() -> ToolResult:
        from ...desktop import input_win as win
        from ...desktop import tier2_uia as t2
        if t2.has_password_field():
            return ToolResult(False, "Refused: a password field has focus.")
        win.press("ctrl+a")
        await asyncio.sleep(0.15)
        win.press("ctrl+c")
        await asyncio.sleep(0.35)
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                "Get-Clipboard -Raw"], capture_output=True,
                               text=True, timeout=20, encoding="utf-8",
                               errors="replace")
            text = (r.stdout or "").strip()
        except Exception as e:
            return ToolResult(False, f"could not read the clipboard: {e}")
        if not text:
            return ToolResult(False, "nothing was copied -- the focused thing may "
                                     "not support select-all.")
        return ToolResult(True, f"copied {len(text):,} characters:\n"
                          + "\n".join(f"  {l[:140]}"
                                      for l in text.splitlines()[:25]))

    @reg.tool("app_is_running",
              "Whether an app is running, and bring it to the front if it is -- or say "
              "plainly that it is not.",
              _obj({"name": STR, "focus": BOOL}, ["name"]), Tier.SAFE)
    async def app_is_running(name: str, focus: bool = False) -> ToolResult:
        from ...desktop import monitors as mon
        wins = [w for w in mon.windows()
                if name.lower() in w.title.lower() or name.lower() in w.exe.lower()]
        if not wins:
            def _procs():
                import psutil
                return [p.info["name"] for p in psutil.process_iter(["name"])
                        if name.lower() in (p.info["name"] or "").lower()]
            try:
                procs = await asyncio.to_thread(_procs)
            except ImportError:
                procs = []
            if procs:
                return ToolResult(True, f"{name} is running ({len(procs)} process) "
                                        f"but has no visible window.")
            return ToolResult(False, f"{name} is not running.")
        body = [f"{name}: {len(wins)} window(s)"]
        for w in wins[:6]:
            body.append(f"  {w.title[:60]!r} on monitor {w.monitor}")
        if focus:
            mon.focus(wins[0].hwnd)
            await asyncio.sleep(0.3)
            body.append(f"brought {wins[0].title[:40]!r} to the front.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("start_app",
              "Start a program by name, finding it on PATH or in the Start Menu, and "
              "wait for its window.",
              _obj({"name": STR, "args": STR, "wait": BOOL}, ["name"]), Tier.INSTANT)
    async def start_app(name: str, args: str = "", wait: bool = True) -> ToolResult:
        import shutil
        from ...desktop import monitors as mon
        exe = shutil.which(name)
        if not exe:
            # Look for a Start Menu shortcut, which is how most apps are found.
            roots = [Path(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"),
                     Path.home() / r"AppData\Roaming\Microsoft\Windows\Start Menu\Programs"]
            hit = None
            for root in roots:
                if not root.exists():
                    continue
                for lnk in root.rglob("*.lnk"):
                    if name.lower() in lnk.stem.lower():
                        hit = lnk
                        break
                if hit:
                    break
            if hit is None:
                return ToolResult(False, f"could not find {name!r} on PATH or in "
                                         f"the Start Menu. installed_apps lists "
                                         f"what is here.")
            try:
                import os
                os.startfile(str(hit))
            except Exception as e:
                return ToolResult(False, f"could not start it: {e}")
        else:
            try:
                argv = [exe] + ([a for a in args.split() if a] if args else [])
                await asyncio.create_subprocess_exec(*argv, creationflags=0x10)       # its own window
            except Exception as e:
                return ToolResult(False, f"could not start it: {e}")
        if not wait:
            return ToolResult(True, f"started {name}.")
        for _ in range(20):
            await asyncio.sleep(0.5)
            w = mon.find_window(name)
            if w is not None:
                return ToolResult(True, f"started {name}; its window "
                                        f"{w.title[:50]!r} is on monitor "
                                        f"{w.monitor}.")
        return ToolResult(True, f"started {name}, but no window appeared within "
                                f"10s. It may be slow, or have no window.")

    @reg.tool("screen_colours",
              "The main colours on screen or in a window -- for matching a theme or "
              "judging whether something is dark.",
              _obj({"window": STR, "top": INT}), Tier.SAFE)
    async def screen_colours(window: str = "", top: int = 6) -> ToolResult:
        from ...desktop import monitors as mon
        from ...desktop.screen import capture
        region = None
        where = "the whole desktop"
        if window:
            w = mon.find_window(window)
            if w is None:
                return ToolResult(False, f"no window matching {window!r}.")
            region, where = w.region, w.title[:40]

        def _do():
            import base64
            import io
            from PIL import Image
            shot = capture(region=region, max_edge=200)
            # A Shot carries the picture as base64 PNG, not as a PIL image.
            img = Image.open(io.BytesIO(base64.b64decode(shot.png_b64)))
            small = img.convert("RGB").resize((80, 80))
            counts = small.getcolors(80 * 80) or []
            counts.sort(reverse=True)
            total = sum(c for c, _ in counts) or 1
            return [(c / total, rgb) for c, rgb in counts[:int(top) * 3]]

        try:
            rows = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not read the colours: {e}")
        if not rows:
            return ToolResult(False, "no colours could be read.")
        body = [f"main colours on {where}:"]
        seen = []
        for share, rgb in rows:
            # Fold near-identical shades together, or the list is all one colour.
            if any(sum(abs(a - b) for a, b in zip(rgb, s)) < 40 for s in seen):
                continue
            seen.append(rgb)
            body.append(f"  {share * 100:5.1f}%  #{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"
                        f"  rgb{rgb}")
            if len(seen) >= int(top):
                break
        light = sum(sum(c) for c in seen[:3]) / (3 * 3 * 255) if seen else 0
        body.append(f"\noverall it is {'light' if light > 0.5 else 'dark'}.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("wait_for_window",
              "Wait until a window appears -- after starting something slow, or for a "
              "dialog.",
              _obj({"title": STR, "timeout": NUM, "gone": BOOL}, ["title"]),
              Tier.SAFE)
    async def wait_for_window(title: str, timeout: float = 30.0,
                              gone: bool = False) -> ToolResult:
        from ...desktop import monitors as mon
        deadline = time.time() + max(1.0, min(float(timeout), 300.0))
        checks = 0
        while time.time() < deadline:
            checks += 1
            w = mon.find_window(title)
            if (w is not None) != bool(gone):
                if gone:
                    return ToolResult(True, f"a window matching {title!r} has "
                                            f"closed ({checks} checks).")
                return ToolResult(True, f"{w.title[:60]!r} appeared on monitor "
                                        f"{w.monitor} ({checks} checks).")
            await asyncio.sleep(0.4)
        verb = "was still open" if gone else "never appeared"
        return ToolResult(False, f"a window matching {title!r} {verb} within "
                                 f"{timeout:.0f}s.")

    @reg.tool("desktop_snapshot",
              "Everything about the desktop right now in one call: monitors, windows, "
              "what has focus, and where the pointer is. Cheaper than four calls.",
              _obj({}), Tier.SAFE)
    async def desktop_snapshot() -> ToolResult:
        from ...desktop import monitors as mon
        from ...desktop.input_win import active_window

        def _gather():
            ms = mon.monitors()
            ws = mon.windows()
            aw = active_window()
            class P(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
            pt = P()
            ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
            return ms, ws, aw, (pt.x, pt.y)

        ms, ws, aw, pointer = await asyncio.to_thread(_gather)
        body = [f"{len(ms)} monitor(s), {len(ws)} window(s)"]
        for i, m in enumerate(ms):
            body.append(f"  [{i}] {m.describe()}")
        body.append(f"focused: {str(aw.get('title', '(none)'))[:70]}")
        body.append(f"pointer: {pointer}")
        by_mon: dict[int, list] = {}
        for w in ws:
            by_mon.setdefault(w.monitor, []).append(w.title[:44])
        for midx in sorted(by_mon):
            body.append(f"  monitor {midx}: " + ", ".join(by_mon[midx][:6])
                        + (f" (+{len(by_mon[midx]) - 6} more)"
                           if len(by_mon[midx]) > 6 else ""))
        return ToolResult(True, "\n".join(body))

    @reg.tool("clipboard_watch",
              "Wait for the clipboard to change and report what was copied -- for picking "
              "up something you are about to copy by hand.",
              _obj({"timeout": NUM}), Tier.SAFE)
    async def clipboard_watch(timeout: float = 60.0) -> ToolResult:
        def _read():
            try:
                r = subprocess.run(["powershell", "-NoProfile", "-Command",
                                    "Get-Clipboard -Raw"], capture_output=True,
                                   text=True, timeout=15, encoding="utf-8",
                                   errors="replace")
                return (r.stdout or "")
            except Exception:
                return ""
        before = await asyncio.to_thread(_read)
        deadline = time.time() + max(3.0, min(float(timeout), 600.0))
        while time.time() < deadline:
            await asyncio.sleep(0.8)
            now = await asyncio.to_thread(_read)
            if now and now != before:
                return ToolResult(True, f"clipboard changed ({len(now):,} chars):\n"
                                  + "\n".join(f"  {l[:140]}"
                                              for l in now.splitlines()[:15]))
        return ToolResult(False, f"the clipboard did not change within "
                                 f"{timeout:.0f}s.")

    @reg.tool("zoom_screen",
              "Save a magnified crop of part of the screen, for reading something small.",
              _obj({"x": INT, "y": INT, "size": INT, "scale": INT, "out": STR},
                   ["x", "y"]), Tier.SAFE)
    async def zoom_screen(x: int, y: int, size: int = 200, scale: int = 3,
                          out: str = "") -> ToolResult:
        from ...desktop.screen import capture, save_png
        half = max(20, min(int(size), 800)) // 2
        factor = max(2, min(int(scale), 8))
        region = (int(x) - half, int(y) - half, half * 2, half * 2)
        dest = Path(out) if out else (Path.home() / "Pictures" /
                                      f"jan-zoom-{int(time.time())}.png")

        def _do():
            from PIL import Image
            shot = capture(region=region, max_edge=4000)
            save_png(shot, dest)
            with Image.open(dest) as im:
                big = im.resize((im.width * factor, im.height * factor),
                                Image.LANCZOS)
                big.save(dest)
                return big.size

        try:
            size_out = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not capture it: {e}")
        return ToolResult(True, f"a {half * 2}x{half * 2} area around ({x},{y}), "
                                f"magnified {factor}x to {size_out[0]}x{size_out[1]}"
                                f"\n  saved to {dest}\n"
                                f"  read_image_text can read it.")

    @reg.tool("list_tray_icons",
              "Programs running quietly in the notification area -- things that are on "
              "without a window.",
              _obj({}), Tier.SAFE)
    async def list_tray_icons() -> ToolResult:
        def _scan():
            import psutil
            from ...desktop import monitors as mon
            windowed = {w.exe.lower() for w in mon.windows()}
            rows = []
            for p in psutil.process_iter(["name", "exe", "create_time"]):
                try:
                    nm = (p.info["name"] or "")
                    if not nm.lower().endswith(".exe"):
                        continue
                    if nm.lower() in windowed:
                        continue
                    exe = p.info["exe"] or ""
                    # Background Windows components are not what is meant here.
                    if not exe or exe.lower().startswith("c:\\windows\\"):
                        continue
                    rows.append((p.info["create_time"], nm, exe))
                except Exception:
                    continue
            return rows
        try:
            rows = await asyncio.to_thread(_scan)
        except ImportError:
            return ToolResult(False, "psutil is not installed.")
        if not rows:
            return ToolResult(True, "nothing is running without a window.")
        seen, body = set(), [f"{len(rows)} program(s) running without a window:"]
        for created, nm, exe in sorted(rows, reverse=True):
            if nm in seen:
                continue
            seen.add(nm)
            body.append(f"  {nm:<28} started "
                        f"{time.strftime('%d %b %H:%M', time.localtime(created))}")
        return ToolResult(True, "\n".join(body[:40]))

    @reg.tool("set_window_title_filter",
              "Find every window whose title contains some text, across all monitors -- "
              "for picking the right one out of many.",
              _obj({"contains": STR}, ["contains"]), Tier.SAFE)
    def set_window_title_filter(contains: str) -> ToolResult:
        from ...desktop import monitors as mon
        q = contains.lower()
        hits = [w for w in mon.windows()
                if q in w.title.lower() or q in w.exe.lower()]
        if not hits:
            return ToolResult(False, f"no window title contains {contains!r}.")
        body = [f"{len(hits)} window(s) matching {contains!r}:"]
        for w in hits[:25]:
            body.append(f"  monitor {w.monitor}  [{w.exe}]  {w.title[:70]}")
        return ToolResult(True, "\n".join(body))
