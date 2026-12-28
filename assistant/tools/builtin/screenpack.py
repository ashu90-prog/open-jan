"""Screens, windows and waiting for them.

The important one here is `wait_for_screen`. Jan's slowest tasks were slow
because every "has it loaded yet?" question cost a model round trip -- look,
think, look again. Waiting for a condition is a thing a computer can do by
itself in a loop, with no model in it at all, and that is what this does.
"""

from __future__ import annotations

import asyncio
import time

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _screen_text(region=None, hwnd=None, use_ocr: bool = True) -> tuple[str, list]:
    """Everything readable on a screen: control names plus recognised text.

    With use_ocr false only the accessibility tree is consulted, which is
    roughly ten times cheaper -- enough to poll in a loop.
    """
    from ...desktop import ocr, tier2_uia as t2
    parts: list[str] = []
    lines: list = []
    if hwnd is not None:
        try:
            t2.invalidate(hwnd)
            for c in t2.enumerate_controls(hwnd=hwnd, max_items=80):
                if c.name:
                    parts.append(c.name)
        except Exception:
            pass
    if use_ocr:
        try:
            if ocr.available():
                lines, _err = ocr.read(region=region)
                parts.extend(l.text for l in lines)
        except Exception:
            pass
    return "\n".join(parts).lower(), lines


def register_screens(reg: Registry, ctx) -> None:

    # ---- 4 -------------------------------------------------------------
    @reg.tool("wait_for_screen",
              "Wait until some text appears on screen, then carry on. Use this instead of "
              "looking, guessing and looking again: give the words you expect once the page "
              "or app is ready ('Add to Bag', 'Sign in', 'Done') and it checks several times "
              "a second with no model involved. Returns as soon as the text shows, or says "
              "it timed out.",
              _obj({"text": STR, "window": STR, "timeout": NUM, "gone": BOOL},
                   ["text"]), Tier.SAFE)
    async def wait_for_screen(text: str, window: str = "", timeout: float = 20.0,
                              gone: bool = False) -> ToolResult:
        from ...desktop import monitors as mon
        region, hwnd = None, None
        if window:
            w = mon.find_window(window)
            if w is None:
                return ToolResult(False, f"no window matching {window!r}.")
            region, hwnd = w.region, w.hwnd
        else:
            from ...desktop.input_win import active_window
            hwnd = active_window().get("hwnd")

        want = text.strip().lower()
        deadline = time.time() + max(1.0, min(float(timeout), 180.0))
        checks = 0
        while time.time() < deadline:
            checks += 1
            # The accessibility tree is an order of magnitude cheaper than the
            # text recogniser, so look there every pass and only pay for
            # pixels every third one.
            deep = (checks % 3 == 1)
            blob, _ = await asyncio.to_thread(
                _screen_text, region if deep else None, hwnd, deep)
            present = want in blob
            if present != bool(gone):
                waited = max(0.0, time.time() - (deadline - float(timeout)))
                verb = "disappeared" if gone else "appeared"
                return ToolResult(True, f"{text!r} {verb} after {waited:.1f}s "
                                        f"({checks} checks)")
            await asyncio.sleep(0.4)
        verb = "was still there" if gone else "never appeared"
        return ToolResult(False, f"{text!r} {verb} within {timeout:.0f}s "
                                 f"({checks} checks). The screen may have something "
                                 f"else on it -- look at it before trying again.")

    # ---- 5 -------------------------------------------------------------
    @reg.tool("find_text_on_screen",
              "Find exact words on screen and say where they are, so they can be clicked. "
              "Reads the real text rather than guessing from a picture, so it is both "
              "faster and exact. Prefer this to a vision look when you know the wording.",
              _obj({"text": STR, "window": STR}, ["text"]), Tier.SAFE)
    async def find_text_on_screen(text: str, window: str = "") -> ToolResult:
        from ...desktop import monitors as mon, ocr
        region = None
        if window:
            w = mon.find_window(window)
            if w is None:
                return ToolResult(False, f"no window matching {window!r}.")
            region = w.region
        if not ocr.available():
            return ToolResult(False, "the OS text recogniser is not available here.")
        # find_text answers (best match, every line it read, error).
        best, lines, err = await asyncio.to_thread(ocr.find_text, text, region)
        if err:
            return ToolResult(False, f"could not read the screen: {err}")
        if best is None:
            near = [l.text.strip() for l in lines
                    if text.strip().lower()[:4] in l.text.lower()][:5]
            return ToolResult(False, f"{text!r} is not on that screen "
                                     f"({len(lines)} lines read)."
                              + (f" Closest: {near}" if near else ""))
        out = [f"{text!r} found at {best.center} "
               f"(box {best.x},{best.y} {best.w}x{best.h}) -- "
               f"the line reads {best.text[:70]!r}"]
        also = [l for l in lines
                if text.strip().lower() in l.text.lower() and l is not best][:5]
        if also:
            out.append(f"{len(also)} other line(s) also contain it:")
            out += [f"  {l.text[:60]!r} at {l.center}" for l in also]
        out.append("Click it with click_at using those coordinates.")
        return ToolResult(True, "\n".join(out))

    # ---- 6 -------------------------------------------------------------
    @reg.tool("what_changed_on_screen",
              "Watch a screen for a moment and report what text appeared or vanished. Use "
              "it to confirm an action actually did something -- after a click, a save, or "
              "a submit -- instead of describing the whole screen again.",
              _obj({"window": STR, "seconds": NUM}), Tier.SAFE)
    async def what_changed_on_screen(window: str = "", seconds: float = 2.0) -> ToolResult:
        from ...desktop import monitors as mon
        region, hwnd = None, None
        if window:
            w = mon.find_window(window)
            if w is None:
                return ToolResult(False, f"no window matching {window!r}.")
            region, hwnd = w.region, w.hwnd
        else:
            from ...desktop.input_win import active_window
            hwnd = active_window().get("hwnd")

        before, _ = await asyncio.to_thread(_screen_text, region, hwnd)
        await asyncio.sleep(max(0.2, min(float(seconds), 30.0)))
        after, _ = await asyncio.to_thread(_screen_text, region, hwnd)
        a = {l.strip() for l in before.splitlines() if l.strip()}
        b = {l.strip() for l in after.splitlines() if l.strip()}
        gained, lost = sorted(b - a), sorted(a - b)
        if not gained and not lost:
            return ToolResult(True, "nothing on screen changed.")
        out = []
        if gained:
            out.append(f"appeared ({len(gained)}):")
            out += [f"  + {t[:90]}" for t in gained[:15]]
        if lost:
            out.append(f"vanished ({len(lost)}):")
            out += [f"  - {t[:90]}" for t in lost[:15]]
        return ToolResult(True, "\n".join(out))

    # ---- 7 -------------------------------------------------------------
    @reg.tool("move_window",
              "Move a window to a particular monitor, or snap it to half or a quarter of "
              "one. Positions: left, right, top, bottom, full, centre, or a corner like "
              "top-left.",
              _obj({"window": STR, "monitor": INT, "position": STR}, ["window"]),
              Tier.INSTANT)
    async def move_window(window: str, monitor: int = -1,
                          position: str = "full") -> ToolResult:
        from ...desktop import monitors as mon
        w = mon.find_window(window)
        if w is None:
            return ToolResult(False, f"no window matching {window!r}. Try list_windows.")
        ms = mon.monitors()
        idx = int(monitor) if int(monitor) >= 0 else w.monitor
        if idx >= len(ms):
            return ToolResult(False, f"there are only {len(ms)} monitors (0-{len(ms) - 1}).")
        mx, my, mw, mh = ms[idx].region
        pos = (position or "full").strip().lower().replace("_", "-")
        half_w, half_h = mw // 2, mh // 2
        boxes = {
            "full": (mx, my, mw, mh),
            "left": (mx, my, half_w, mh),
            "right": (mx + half_w, my, half_w, mh),
            "top": (mx, my, mw, half_h),
            "bottom": (mx, my + half_h, mw, half_h),
            "centre": (mx + mw // 4, my + mh // 4, half_w, half_h),
            "center": (mx + mw // 4, my + mh // 4, half_w, half_h),
            "top-left": (mx, my, half_w, half_h),
            "top-right": (mx + half_w, my, half_w, half_h),
            "bottom-left": (mx, my + half_h, half_w, half_h),
            "bottom-right": (mx + half_w, my + half_h, half_w, half_h),
        }
        if pos not in boxes:
            return ToolResult(False, f"unknown position {position!r}. "
                                     f"Try: {', '.join(sorted(boxes))}")
        x, y, cw, chh = boxes[pos]
        ok = mon.move_window(w.hwnd, x, y, cw, chh) if hasattr(mon, "move_window") \
            else _raw_move(w.hwnd, x, y, cw, chh)
        await asyncio.sleep(0.2)
        return ToolResult(ok, (f"moved {w.title[:50]!r} to {pos} of monitor {idx}"
                               if ok else f"could not move {w.title[:50]!r}"))

    # ---- 8 -------------------------------------------------------------
    @reg.tool("arrange_windows",
              "Lay several windows out side by side on one monitor in one go -- give the "
              "app names in the order you want them, left to right.",
              _obj({"windows": {"type": "array", "items": STR}, "monitor": INT},
                   ["windows"]), Tier.INSTANT)
    async def arrange_windows(windows: list, monitor: int = -1) -> ToolResult:
        from ...desktop import monitors as mon
        names = [str(w) for w in (windows or []) if str(w).strip()]
        if not names:
            return ToolResult(False, "name at least one window.")
        ms = mon.monitors()
        idx = int(monitor) if int(monitor) >= 0 else 0
        if idx >= len(ms):
            return ToolResult(False, f"there are only {len(ms)} monitors.")
        mx, my, mw, mh = ms[idx].region
        share = mw // len(names)
        done, missing = [], []
        for i, name in enumerate(names):
            w = mon.find_window(name)
            if w is None:
                missing.append(name)
                continue
            ok = _raw_move(w.hwnd, mx + i * share, my, share, mh)
            (done if ok else missing).append(w.title[:40] if ok else name)
            await asyncio.sleep(0.12)
        msg = []
        if done:
            msg.append(f"arranged on monitor {idx}: " + ", ".join(repr(d) for d in done))
        if missing:
            msg.append("not found or not movable: " + ", ".join(missing))
        return ToolResult(bool(done), "\n".join(msg))


def _raw_move(hwnd: int, x: int, y: int, w: int, h: int) -> bool:
    """Move and size a window, un-maximising it first if need be."""
    try:
        import ctypes
        u = ctypes.windll.user32
        SW_RESTORE, SWP_NOZORDER, SWP_NOACTIVATE = 9, 0x0004, 0x0010
        if u.IsZoomed(hwnd):
            u.ShowWindow(hwnd, SW_RESTORE)
        return bool(u.SetWindowPos(hwnd, 0, int(x), int(y), int(w), int(h),
                                   SWP_NOZORDER | SWP_NOACTIVATE))
    except Exception:
        return False
