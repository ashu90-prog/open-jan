"""Everyday capabilities: clipboard, timers, windows, processes, capture.

Small things, chosen because they are what an assistant on someone's actual
desktop keeps needing and cannot otherwise reach. None of them need a model,
so they all run instantly.
"""

from __future__ import annotations

import asyncio
import subprocess
import time

from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal, ps_name, ps_path, ps_int

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


_timers: dict[str, dict] = {}


def register_extras(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---------------- clipboard --------------------------------------
    @reg.tool("read_clipboard",
              "Read whatever is on the clipboard. Use when {owner} says 'this', 'that', "
              "or has clearly just copied something for you.",
              _obj({}), Tier.SAFE)
    def read_clipboard() -> ToolResult:
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", "Get-Clipboard -Raw"],
                               capture_output=True, text=True, timeout=15,
                               encoding="utf-8", errors="replace")
            text = (r.stdout or "").rstrip("\r\n")
        except Exception as e:
            return ToolResult(False, f"could not read the clipboard: {e}")
        if not text:
            return ToolResult(True, "the clipboard is empty")
        from ...brain.scrub import scrub
        clean, kinds = scrub(text)
        note = f"  (redacted: {', '.join(kinds)})" if kinds else ""
        return ToolResult(True, f"clipboard ({len(text)} chars){note}:\n{clean[:4000]}")

    @reg.tool("write_clipboard", "Put text on the clipboard so {owner} can paste it.",
              _obj({"text": STR}, ["text"]), Tier.WRITE)
    def write_clipboard(text: str) -> ToolResult:
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command",
                            "$input | Set-Clipboard"],
                           input=str(text), capture_output=True, text=True, timeout=15,
                           encoding="utf-8", errors="replace")
        except Exception as e:
            return ToolResult(False, f"could not set the clipboard: {e}")
        return ToolResult(True, f"copied {len(str(text))} chars to the clipboard")

    # ---------------- timers ------------------------------------------
    @reg.tool("set_timer",
              "Set a timer or a short reminder. Jan speaks up when it fires. For anything "
              "on a date rather than a countdown, use add_event instead.",
              _obj({"minutes": {"type": "number"}, "about": STR}, ["minutes", "about"]),
              Tier.SAFE)
    async def set_timer(minutes: float, about: str) -> ToolResult:
        if float(minutes) <= 0:
            return ToolResult(False, "how many minutes? It has to be more than 0.")
        mins = max(0.1, min(float(minutes), 60 * 24))
        tid = f"t{int(time.time()) % 100000}"
        while tid in _timers:                  # two in one second must not share a name
            tid += "b"
        fires = time.time() + mins * 60

        async def ring():
            try:
                await asyncio.sleep(mins * 60)
                if tid not in _timers:
                    return                     # cancelled
                _timers.pop(tid, None)
                from ...kernel.events import EventType
                msg = f"Timer: {about}"
                ctx.bus.emit(EventType.ASSISTANT_TEXT, text=msg, timer=True)
                await reg.call("notify", {"title": "Timer", "message": about[:150]})
                a = ctx.assistant
                if a is not None and getattr(a, "voice_on", False):
                    await a._maybe_speak(msg)
            except asyncio.CancelledError:
                pass

        _timers[tid] = {"about": about, "fires": fires,
                        "task": asyncio.create_task(ring())}
        when = time.strftime("%H:%M", time.localtime(fires))
        return ToolResult(True, f"timer [{tid}] set for {mins:g} min (at {when}): {about}")

    @reg.tool("list_timers", "Timers currently running.", _obj({}), Tier.SAFE)
    def list_timers() -> ToolResult:
        if not _timers:
            return ToolResult(True, "no timers running")
        now = time.time()
        return ToolResult(True, "\n".join(
            f"  [{k}] {v['about']} — {max(0, v['fires']-now)/60:.1f} min left"
            for k, v in _timers.items()))

    @reg.tool("cancel_timer", "Cancel a timer by its id.", _obj({"timer_id": STR},
              ["timer_id"]), Tier.SAFE)
    def cancel_timer(timer_id: str) -> ToolResult:
        t = _timers.pop(timer_id, None)
        if t is None:
            return ToolResult(False, f"no timer {timer_id}")
        t["task"].cancel()
        return ToolResult(True, f"cancelled: {t['about']}")

    # ---------------- windows across the three monitors ----------------
    @reg.tool("arrange_window",
              "Move or resize a window, including onto another monitor. Positions: left, "
              "right, top, bottom, maximise, centre, full. Use monitor 0/1/2 to send it to "
              "a particular screen.",
              _obj({"window": STR,
                    "position": {"type": "string",
                                 "enum": ["left", "right", "top", "bottom",
                                          "maximise", "centre", "full"]},
                    "monitor": INT}, ["window"]), Tier.INSTANT)
    async def arrange_window(window: str, position: str = "maximise",
                             monitor: int = -1) -> ToolResult:
        import ctypes
        from ...desktop import monitors as mon
        w = mon.find_window(window)
        if w is None:
            return ToolResult(False, f"no window matching {window!r}")
        mons = mon.monitors()
        target = mons[monitor] if 0 <= monitor < len(mons) else \
            next((m for m in mons if m.index == w.monitor), mons[0])
        l, t, mw, mh = target.region
        half_w, half_h = mw // 2, mh // 2
        box = {"left": (l, t, half_w, mh), "right": (l + half_w, t, half_w, mh),
               "top": (l, t, mw, half_h), "bottom": (l, t + half_h, mw, half_h),
               "centre": (l + mw // 6, t + mh // 6, mw * 2 // 3, mh * 2 // 3),
               "maximise": (l, t, mw, mh), "full": (l, t, mw, mh)}.get(position)
        if box is None:
            return ToolResult(False, f"unknown position {position!r}")
        u = ctypes.WinDLL("user32")
        u.ShowWindow(w.hwnd, 9)               # restore first, or a maximised
        await asyncio.sleep(0.15)             # window ignores MoveWindow
        u.MoveWindow(w.hwnd, int(box[0]), int(box[1]), int(box[2]), int(box[3]), True)
        mon.focus(w.hwnd)
        return ToolResult(True, f"{w.title[:48]!r} -> {position} on monitor {target.index}")

    # ---------------- processes ----------------------------------------
    @reg.tool("list_processes",
              "Running programs with their memory use — what is actually open, and what is "
              "eating RAM.", _obj({"filter": STR, "top": INT}), Tier.SAFE)
    def list_processes(filter: str = "", top: int = 15) -> ToolResult:
        ps = ("Get-Process | Where-Object { $_.MainWindowTitle -or $_.WorkingSet64 -gt 100MB } "
              "| Sort-Object WorkingSet64 -Descending | Select-Object -First " + str(int(top)) +
              " Name,Id,@{n='MB';e={[math]::Round($_.WorkingSet64/1MB)}},MainWindowTitle "
              "| ConvertTo-Json -Compress")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                               capture_output=True, text=True, timeout=25,
                               encoding="utf-8", errors="replace")
            import json
            data = json.loads(r.stdout or "[]")
            if isinstance(data, dict):
                data = [data]
        except Exception as e:
            return ToolResult(False, f"could not list processes: {e}")
        f = filter.lower()
        rows = [d for d in data if not f or f in str(d.get("Name", "")).lower()
                or f in str(d.get("MainWindowTitle", "")).lower()]
        if not rows:
            return ToolResult(True, "nothing matching")
        return ToolResult(True, "\n".join(
            f"  {d.get('Name','?'):22} {d.get('MB',0):>5} MB  pid {d.get('Id')}  "
            f"{str(d.get('MainWindowTitle') or '')[:40]}" for d in rows))

    @reg.tool("close_app",
              "Close a program. Asks first, because unsaved work is lost either way.",
              _obj({"name": STR, "force": BOOL}, ["name"]), Tier.DANGEROUS)
    def close_app(name: str, force: bool = False) -> ToolResult:
        if not force:                                  # by its window first, and only "closed" when it is gone
            from ...desktop import reflex, tier1_commands as t1
            if h := reflex.window_of(name):
                return ToolResult(True, t1.close_and_see(h, name))
        cmd = (f"Get-Process -Name {ps_literal(name)} -ErrorAction SilentlyContinue | "
               + ("Stop-Process -Force" if force else "ForEach-Object { $_.CloseMainWindow() }"))
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", cmd],
                           capture_output=True, text=True, timeout=25)
        except Exception as e:
            return ToolResult(False, str(e))
        return ToolResult(True, f"{'killed' if force else 'asked to close'} {name}")

    # ---------------- quick capture -------------------------------------
    @reg.tool("capture",
              "Save a thought, link or snippet straight into the vault Inbox, with no "
              "questions. For anything {owner} says to remember but that is not a date or "
              "a short fact.", _obj({"text": STR, "title": STR}, ["text"]), Tier.WRITE)
    def capture(text: str, title: str = "") -> ToolResult:
        head = (title or " ".join(str(text).split()[:7]))[:70] or "note"
        p = ctx.vault.write("Inbox", head, str(text),
                            meta={"description": "quick capture",
                                  "tags": ["inbox"]}, append=True)
        ctx.vault.build_map()
        return ToolResult(True, f"captured to Inbox/{p.name}")
