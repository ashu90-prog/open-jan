"""Desk utilities: layouts, clipboard history, snippets, quick answers.

Small, instant, no model unless stated. The kind of thing that is only worth
having if it is faster than doing it yourself -- so almost all of it is local.
"""

from __future__ import annotations

import asyncio

import base64
import hashlib
import json
import math
import re
import subprocess
import time
import urllib.parse
from pathlib import Path

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult
# Layouts and snippets are read-modify-written, so they go through the locked,
# atomically-replaced store rather than a bare read and write.
from ...kernel.jsonstate import load as _jload, update as _jupdate

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


_clip_history: list[tuple[float, str]] = []


def register_desk(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    store_dir = Path(str(cfg.get("paths.logs"))).parent / "config"

    # ---------------- window layouts across three monitors --------------
    @reg.tool("save_layout",
              "Remember where every window is right now, under a name. Useful with "
              "three monitors: save 'study' or 'coding' and put everything back later.",
              _obj({"name": STR}, ["name"]), Tier.WRITE)
    def save_layout(name: str) -> ToolResult:
        from ...desktop import monitors as mon
        wins = [{"title": w.title, "exe": w.exe, "rect": list(w.rect) if hasattr(w, "rect")
                 else [w.left, w.top, w.right, w.bottom], "monitor": w.monitor}
                for w in mon.windows()]
        f = store_dir / "layouts.json"
        _jupdate(f, lambda cur: {**(cur or {}), name: wins}, {})
        return ToolResult(True, f"saved layout {name!r} — {len(wins)} windows")

    @reg.tool("restore_layout", "Put the windows back where a saved layout had them.",
              _obj({"name": STR}, ["name"]), Tier.INSTANT)
    async def restore_layout(name: str) -> ToolResult:
        import ctypes
        from ...desktop import monitors as mon
        f = store_dir / "layouts.json"
        if not f.exists():
            return ToolResult(False, "no layouts saved yet")
        data = _jload(f, {}) or {}
        want = data.get(name)
        if not want:
            return ToolResult(False, f"no layout {name!r}. Have: "
                                     f"{', '.join(data) or 'none'}")
        u = ctypes.WinDLL("user32")
        moved, missing = 0, []
        for rec in want:
            w = mon.find_window(rec.get("title", "")) or mon.find_window(rec.get("exe", ""))
            if w is None:
                missing.append(rec.get("title", "?")[:30])
                continue
            l, t, r, b = rec["rect"]
            u.ShowWindow(w.hwnd, 9)
            u.MoveWindow(w.hwnd, int(l), int(t), int(r - l), int(b - t), True)
            moved += 1
        msg = f"restored {moved} window(s)"
        if missing:
            msg += f"; not open: {', '.join(missing[:4])}"
        return ToolResult(True, msg)

    @reg.tool("list_layouts", "Saved window layouts.", _obj({}), Tier.SAFE)
    def list_layouts() -> ToolResult:
        f = store_dir / "layouts.json"
        if not f.exists():
            return ToolResult(True, "none saved")
        data = _jload(f, {}) or {}
        return ToolResult(True, "\n".join(f"  {k} ({len(v)} windows)"
                                          for k, v in data.items()) or "none")

    # ---------------- clipboard history ----------------------------------
    @reg.tool("clipboard_history",
              "What has been copied recently. Jan records each distinct clipboard value "
              "it sees, so something copied and then overwritten is not lost.",
              _obj({"limit": INT}), Tier.SAFE)
    def clipboard_history(limit: int = 10) -> ToolResult:
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                               capture_output=True, text=True, timeout=15,
                               encoding="utf-8", errors="replace")
            cur = (r.stdout or "").rstrip("\r\n")
            if cur and (not _clip_history or _clip_history[-1][1] != cur):
                _clip_history.append((time.time(), cur))
                del _clip_history[:-50]
        except Exception:
            pass
        if not _clip_history:
            return ToolResult(True, "nothing recorded yet")
        from ...brain.scrub import scrub
        out = []
        for ts, text in reversed(_clip_history[-int(limit):]):
            clean, _ = scrub(text)
            ago = (time.time() - ts) / 60
            out.append(f"  {ago:4.0f}m ago  {' '.join(clean.split())[:90]}")
        return ToolResult(True, "\n".join(out))

    # ---------------- snippets ---------------------------------------------
    @reg.tool("save_snippet",
              "Save a reusable piece of text under a short name — an address, a command, "
              "a boilerplate reply.", _obj({"name": STR, "text": STR},
                                           ["name", "text"]), Tier.WRITE)
    def save_snippet(name: str, text: str) -> ToolResult:
        f = store_dir / "snippets.json"
        _jupdate(f, lambda cur: {**(cur or {}),
                                 name.strip().lower(): text}, {})
        return ToolResult(True, f"saved snippet {name!r} ({len(text)} chars)")

    @reg.tool("use_snippet",
              "Type a saved snippet where the cursor is, or copy it to the clipboard.",
              _obj({"name": STR, "clipboard_only": BOOL}, ["name"]), Tier.INSTANT)
    def use_snippet(name: str, clipboard_only: bool = False) -> ToolResult:
        f = store_dir / "snippets.json"
        data = _jload(f, {}) or {}
        text = data.get(name.strip().lower())
        if text is None:
            return ToolResult(False, f"no snippet {name!r}. Have: "
                                     f"{', '.join(data) or 'none'}")
        if clipboard_only:
            subprocess.run(["powershell", "-NoProfile", "-Command", "$input | Set-Clipboard"],
                           input=text, text=True, capture_output=True, timeout=15)
            return ToolResult(True, f"{name!r} is on the clipboard")
        from ...desktop import tier2_uia as t2
        from ...desktop.operator import _typing_target_ok
        ok, where = _typing_target_ok()
        if not ok:
            return ToolResult(False, f"not typing: focus is on {where}")
        from ...desktop import input_win as win
        win.type_text(text)
        return ToolResult(True, f"typed snippet {name!r}")

    @reg.tool("list_snippets", "Saved snippets.", _obj({}), Tier.SAFE)
    def list_snippets() -> ToolResult:
        f = store_dir / "snippets.json"
        data = _jload(f, {}) or {}
        return ToolResult(True, "\n".join(f"  {k}: {str(v)[:60]}"
                                          for k, v in data.items()) or "none saved")

    # ---------------- screen bits -------------------------------------------
    @reg.tool("save_screenshot",
              "Take a screenshot and save it to a file, so it can be shared or attached. to_phone=true sends it to the owner's own Telegram instead; what is asked from Telegram is always sent there.",
              _obj({"path": STR, "app": STR, "monitor": INT, "to_phone": {"type": "boolean"}}), Tier.SAFE)
    async def save_screenshot(path: str = "", app: str = "", monitor: int = -1, to_phone: bool = False) -> ToolResult:
        import asyncio as _a
        from ...kernel.bus import FROM
        phone = to_phone or FROM.get() == "telegram"   # a path chosen by the model must not keep it from the phone
        if phone:
            no = await ctx.telegram.screens(app or (f"screen {monitor + 1}" if monitor >= 0 else ""))
            if no or not path:
                return ToolResult(not no, no or "Sent to the owner's Telegram.")
        from ...desktop import monitors as mon
        from ...desktop.screen import capture, save_png
        region = None
        if app:
            w = mon.find_window(app)
            if w is None:
                return ToolResult(False, f"no window matching {app!r}")
            mon.focus(w.hwnd); await _a.sleep(0.4); region = w.region
        elif monitor >= 0:
            ms = mon.monitors()
            if monitor < len(ms):
                region = ms[monitor].region
        shot = capture(region=region, max_edge=3000)
        out = Path(path).expanduser() if path else (
            Path.home() / "Pictures" / f"jan-{time.strftime('%Y%m%d-%H%M%S')}.png")
        save_png(shot, out)
        return ToolResult(True, f"saved {shot.width}x{shot.height} to {out}" + (" and sent to the owner's Telegram; do not show it again" if phone else ""))

    @reg.tool("send_to_telegram",
              "Send a photo, video, sound or document to the owner's own Telegram. where=pc: from this laptop, what = its full path or words from its name "
              "(physics notes, the last video). where=web: what = a direct link to a file or picture, or words: kind photo fetches free pictures of it, kind video sends the YouTube video, which plays inside Telegram. "
              "For the screen use save_screenshot.", _obj({"what": STR, "where": {"type": "string", "enum": ["pc", "web"]}, "kind": {"type": "string", "enum": ["photo", "video", "any"]}, "count": INT}, ["what"]), Tier.WRITE)
    async def send_to_telegram(what: str, where: str = "pc", kind: str = "any", count: int = 1) -> ToolResult:
        if where == "web" or what.strip().lower().startswith(("http://", "https://")):
            return ToolResult(*await ctx.telegram.fetch(what, kind, count))
        import asyncio as _a
        return ToolResult(*await ctx.telegram.give(what))

    @reg.tool("pick_colour",
              "The colour of the pixel under the mouse, as hex and RGB. For design work "
              "and matching a colour you can see.", _obj({}), Tier.SAFE)
    def pick_colour() -> ToolResult:
        import ctypes
        from ...desktop.input_win import cursor_pos
        from ...desktop.screen import ensure_dpi_aware
        ensure_dpi_aware()
        x, y = cursor_pos()
        hdc = ctypes.windll.user32.GetDC(0)
        try:
            v = ctypes.windll.gdi32.GetPixel(hdc, x, y)
        finally:
            ctypes.windll.user32.ReleaseDC(0, hdc)
        if v < 0:
            return ToolResult(False, "could not read that pixel")
        r, g, b = v & 0xFF, (v >> 8) & 0xFF, (v >> 16) & 0xFF
        return ToolResult(True, f"#{r:02X}{g:02X}{b:02X}  rgb({r}, {g}, {b})  at ({x},{y})")

    # ---------------- instant answers ----------------------------------------
    @reg.tool("calculate",
              "Work out a sum. Supports + - * / ** %, brackets, and sqrt/sin/cos/log/pi.",
              _obj({"expression": STR}, ["expression"]), Tier.SAFE)
    def calculate(expression: str) -> ToolResult:
        from ...caps.safe_eval import safe_eval, show
        try:
            val = safe_eval(expression)
        except (ValueError, SyntaxError, ArithmeticError, TypeError) as e:
            return ToolResult(False, f"could not work that out: {e}")
        return ToolResult(True, f"{expression} = {show(val)}")

    @reg.tool("encode",
              "Encode or decode text: base64, url, hex, or hash it with md5/sha1/sha256.",
              _obj({"text": STR,
                    "how": {"type": "string",
                            "enum": ["base64", "base64decode", "url", "urldecode",
                                     "hex", "hexdecode", "md5", "sha1", "sha256"]}},
                   ["text", "how"]), Tier.SAFE)
    def encode(text: str, how: str) -> ToolResult:
        b = text.encode("utf-8", "replace")
        try:
            out = {
                "base64": lambda: base64.b64encode(b).decode(),
                "base64decode": lambda: base64.b64decode(text).decode("utf-8", "replace"),
                "url": lambda: urllib.parse.quote(text, safe=""),
                "urldecode": lambda: urllib.parse.unquote(text),
                "hex": lambda: b.hex(),
                "hexdecode": lambda: bytes.fromhex(text).decode("utf-8", "replace"),
                "md5": lambda: hashlib.md5(b).hexdigest(),
                "sha1": lambda: hashlib.sha1(b).hexdigest(),
                "sha256": lambda: hashlib.sha256(b).hexdigest(),
            }[how]()
        except Exception as e:
            return ToolResult(False, f"{how} failed: {e}")
        return ToolResult(True, out[:4000])

    @reg.tool("weather", "Current weather and the next few days.",
              _obj({"place": STR}), Tier.SAFE)
    async def weather(place: str = "") -> ToolResult:
        from ...caps.core import Bad
        from ...caps.live import sky_now
        home = str(cfg.get("identity.place", "") or "")
        try:
            said = await asyncio.to_thread(sky_now, place or home or "Delhi")
        except Bad as e:
            return ToolResult(False, str(e))
        return ToolResult(True, said + ("" if place or home else "\n(No home place is set, so this is Delhi.)"))

    @reg.tool("daily_brief",
              "The morning picture in one go: today's date, what is on the calendar, "
              "open commitments, running jobs, machine state and the weather.",
              _obj({}), Tier.SAFE)
    async def daily_brief() -> ToolResult:
        import asyncio as _a
        parts = [time.strftime("%A %d %B %Y, %H:%M")]
        cal = ctx.calendar.brief(14) if ctx.calendar else ""
        parts.append(cal or "Nothing in the calendar for the next two weeks.")
        todo = ctx.store.open_commitments()
        if todo:
            parts.append("Open commitments:\n" +
                         "\n".join(f"  [{c.id}] {c.what}" for c in todo[:6]))
        a = ctx.assistant
        if a is not None:
            jobs = a.runner.running()
            if jobs:
                parts.append("Jobs running: " +
                             ", ".join(f"{j.id} {j.agent}" for j in jobs))
            if a.missions is not None:
                live = [m for m in a.missions.list() if m.active]
                if live:
                    parts.append("Missions: " +
                                 ", ".join(f"{m.id} {m.goal[:40]}" for m in live))
        try:
            w, p = await _a.gather(reg.call("weather", {}),
                                   reg.call("power_status", {}))
            parts.append(w.content.splitlines()[0] if w.ok else "")
            parts.append("Battery: " + p.content if p.ok else "")
        except Exception:
            pass
        return ToolResult(True, "\n\n".join(x for x in parts if x))

    @reg.tool("explain_code",
              "Explain what a file or a snippet of code does, and flag anything that "
              "looks wrong.", _obj({"path": STR, "code": STR}), Tier.SAFE)
    async def explain_code(path: str = "", code: str = "") -> ToolResult:
        body = code
        if path and not body:
            p = Path(path).expanduser()
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            body = p.read_text(encoding="utf-8", errors="replace")
        if not body.strip():
            return ToolResult(False, "nothing to explain")
        from ...brain.providers import Message
        out = ""
        try:
            async for ch in ctx.assistant.router.stream(
                    [Message(role="user",
                             content="Explain what this does, in plain English and under "
                                     "180 words. Then list anything that looks like a bug "
                                     "or a risk, or say there is nothing obvious. No "
                                     "preamble.\n\n" + body[:12000])],
                    tools=None, temperature=0.2, max_tokens=700):
                out += ch.text
        except Exception as e:
            return ToolResult(False, f"could not explain it: {e}")
        return ToolResult(True, out.strip())
