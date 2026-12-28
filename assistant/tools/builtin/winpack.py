"""Controlling the Windows desktop itself: windows, wallpaper, appearance."""

from __future__ import annotations

import asyncio
import ctypes
import subprocess
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal, ps_name, ps_path, ps_int

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _u32():
    u = ctypes.windll.user32
    u.FindWindowW.restype = ctypes.c_void_p
    u.SetWindowPos.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int,
                               ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               ctypes.c_uint]
    u.ShowWindow.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.SetLayeredWindowAttributes.argtypes = [ctypes.c_void_p, ctypes.c_uint32,
                                             ctypes.c_ubyte, ctypes.c_uint32]
    u.GetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int]
    u.SetWindowLongW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_long]
    return u


async def _ps(script: str, timeout: float = 45.0) -> tuple[bool, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-NonInteractive", "-Command", script,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return (proc.returncode == 0), (out or b"").decode("utf-8", "replace").strip()
    except Exception as e:
        return False, str(e)


def register_win(reg: Registry, ctx) -> None:

    @reg.tool("pin_window",
              "Keep a window on top of everything else, or let it go back to normal. "
              "Useful for notes or a video while working.",
              _obj({"window": STR, "on": BOOL}, ["window"]), Tier.INSTANT)
    async def pin_window(window: str, on: bool = True) -> ToolResult:
        from ...desktop import monitors as mon
        w = mon.find_window(window)
        if w is None:
            return ToolResult(False, f"no window matching {window!r}.")
        u = _u32()
        HWND_TOPMOST, HWND_NOTOPMOST = -1, -2
        SWP_NOMOVE, SWP_NOSIZE, SWP_NOACTIVATE = 0x0002, 0x0001, 0x0010
        ok = bool(u.SetWindowPos(
            ctypes.c_void_p(w.hwnd),
            ctypes.c_void_p(HWND_TOPMOST if on else HWND_NOTOPMOST),
            0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE))
        return ToolResult(ok, (f"{w.title[:50]!r} is now "
                               + ("always on top" if on else "a normal window"))
                          if ok else "Windows refused the change.")

    @reg.tool("window_opacity",
              "Make a window see-through, from 10 (nearly invisible) to 100 (solid).",
              _obj({"window": STR, "percent": INT}, ["window", "percent"]),
              Tier.INSTANT)
    async def window_opacity(window: str, percent: int) -> ToolResult:
        from ...desktop import monitors as mon
        w = mon.find_window(window)
        if w is None:
            return ToolResult(False, f"no window matching {window!r}.")
        pct = max(10, min(int(percent), 100))
        u = _u32()
        GWL_EXSTYLE, WS_EX_LAYERED, LWA_ALPHA = -20, 0x80000, 0x2
        style = u.GetWindowLongW(ctypes.c_void_p(w.hwnd), GWL_EXSTYLE)
        u.SetWindowLongW(ctypes.c_void_p(w.hwnd), GWL_EXSTYLE,
                         style | WS_EX_LAYERED)
        ok = bool(u.SetLayeredWindowAttributes(
            ctypes.c_void_p(w.hwnd), 0, int(255 * pct / 100), LWA_ALPHA))
        return ToolResult(ok, f"{w.title[:50]!r} set to {pct}% opaque"
                          if ok else "Windows refused the change.")

    @reg.tool("minimise_all",
              "Clear the screen by minimising every window, or put them all back.",
              _obj({"restore": BOOL}), Tier.INSTANT)
    async def minimise_all(restore: bool = False) -> ToolResult:
        try:
            shell = ctypes.windll.LoadLibrary("shell32.dll")
            # 419 = undo minimise all, 419/415 via the shell's own commands.
            import comtypes.client  # noqa: F401
        except Exception:
            pass
        ok, out = await _ps(
            "$s = New-Object -ComObject Shell.Application; "
            + ("$s.UndoMinimizeAll()" if restore else "$s.MinimizeAll()"))
        return ToolResult(ok, ("windows restored" if restore
                               else "everything minimised")
                          if ok else f"could not do it: {out[:200]}")

    @reg.tool("set_wallpaper",
              "Change the desktop wallpaper to a picture on this machine.",
              _obj({"path": STR, "fit": STR}, ["path"]), Tier.WRITE)
    def set_wallpaper(path: str, fit: str = "fill") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        if p.suffix.lower() not in (".jpg", ".jpeg", ".png", ".bmp"):
            return ToolResult(False, f"{p.suffix} is not a picture Windows accepts "
                                     f"as wallpaper.")
        SPI_SETDESKWALLPAPER, SPIF_UPDATE, SPIF_SEND = 20, 0x1, 0x2
        u = ctypes.windll.user32
        u.SystemParametersInfoW.argtypes = [ctypes.c_uint, ctypes.c_uint,
                                            ctypes.c_wchar_p, ctypes.c_uint]
        ok = bool(u.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, str(p.resolve()),
                                          SPIF_UPDATE | SPIF_SEND))
        return ToolResult(ok, f"wallpaper set to {p.name}" if ok
                          else "Windows refused the change.")

    @reg.tool("dark_mode",
              "Switch Windows between light and dark appearance.",
              _obj({"on": BOOL}), Tier.WRITE)
    async def dark_mode(on: bool = True) -> ToolResult:
        val = 0 if on else 1
        ok, out = await _ps(
            f"$k='HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes"
            f"\\Personalize'; "
            f"Set-ItemProperty -Path $k -Name AppsUseLightTheme "
            f"-Value {ps_int(val, 0, 1)}; "
            f"Set-ItemProperty -Path $k -Name SystemUsesLightTheme "
            f"-Value {ps_int(val, 0, 1)}")
        if not ok:
            return ToolResult(False, f"could not change it: {out[:200]}")
        return ToolResult(True, f"Windows is now in {'dark' if on else 'light'} mode. "
                                f"Some apps only pick it up when restarted.")

    @reg.tool("screen_layout",
              "Resolution, scaling and refresh rate of every monitor -- the numbers that "
              "matter when clicks land in the wrong place.",
              _obj({}), Tier.SAFE)
    async def screen_layout() -> ToolResult:
        from ...desktop import monitors as mon
        ms = mon.monitors()
        body = [f"{len(ms)} monitor(s):"]
        for i, m in enumerate(ms):
            body.append(f"  [{i}] {m.describe()}")
        # The DPI Jan itself sees, which is what its coordinates are in.
        try:
            u = ctypes.windll.user32
            virt = (u.GetSystemMetrics(78), u.GetSystemMetrics(79))
            body.append(f"  virtual desktop as Jan sees it: {virt[0]}x{virt[1]}")
            aware = ctypes.c_int()
            ctypes.windll.shcore.GetProcessDpiAwareness(None,
                                                        ctypes.byref(aware))
            names = {0: "unaware -- coordinates WILL be wrong",
                     1: "system aware", 2: "per-monitor aware"}
            body.append(f"  DPI awareness: {names.get(aware.value, aware.value)}")
        except Exception:
            pass
        return ToolResult(True, "\n".join(body))

    @reg.tool("pointer_info",
              "Where the mouse pointer is, and what is under it. For working out the "
              "coordinates of something by hand.",
              _obj({}), Tier.SAFE)
    def pointer_info() -> ToolResult:
        class POINT(ctypes.Structure):
            _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]
        pt = POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        body = [f"pointer at ({pt.x}, {pt.y})"]
        try:
            from ...desktop import monitors as mon
            for i, m in enumerate(mon.monitors()):
                x, y, w, h = m.region
                if x <= pt.x < x + w and y <= pt.y < y + h:
                    body.append(f"  on monitor {i}, "
                                f"{pt.x - x},{pt.y - y} within it")
                    break
        except Exception:
            pass
        try:
            from ...desktop.input_win import active_window
            body.append(f"  front window: {active_window().get('title', '?')[:60]}")
        except Exception:
            pass
        return ToolResult(True, "\n".join(body))

    @reg.tool("virtual_desktop",
              "Move between Windows' virtual desktops, or make a new one.",
              _obj({"action": STR}, ["action"]), Tier.INSTANT)
    async def virtual_desktop(action: str) -> ToolResult:
        from ...desktop import input_win as win
        a = action.strip().lower()
        keys = {"next": "win+ctrl+right", "right": "win+ctrl+right",
                "previous": "win+ctrl+left", "prev": "win+ctrl+left",
                "left": "win+ctrl+left", "new": "win+ctrl+d",
                "close": "win+ctrl+f4", "show": "win+tab"}
        if a not in keys:
            return ToolResult(False, f"try: {', '.join(sorted(keys))}")
        win.press(keys[a])
        await asyncio.sleep(0.4)
        return ToolResult(True, f"sent {keys[a]} -- {a} virtual desktop.")

    @reg.tool("close_window",
              "Close a window politely, the way clicking its X would -- so it can still "
              "ask about unsaved work.",
              _obj({"window": STR}, ["window"]), Tier.INSTANT)
    async def close_window(window: str) -> ToolResult:
        from ...desktop import monitors as mon
        w = mon.find_window(window)
        if w is None:
            return ToolResult(False, f"no window matching {window!r}.")
        WM_CLOSE = 0x0010
        u = ctypes.windll.user32
        u.PostMessageW.argtypes = [ctypes.c_void_p, ctypes.c_uint,
                                   ctypes.c_void_p, ctypes.c_void_p]
        ok = bool(u.PostMessageW(ctypes.c_void_p(w.hwnd), WM_CLOSE, None, None))
        await asyncio.sleep(0.5)
        return ToolResult(ok, f"asked {w.title[:50]!r} to close. If it has unsaved "
                              f"work it will say so." if ok
                          else "the window did not accept the request.")

    @reg.tool("focus_mode",
              "Turn Windows' notifications off while concentrating, and back on after.",
              _obj({"on": BOOL}), Tier.WRITE)
    async def focus_mode(on: bool = True) -> ToolResult:
        # Quiet hours lives in the registry; the value is what the Settings app
        # writes when Do Not Disturb is toggled.
        ok, out = await _ps(
            f"$k='HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion"
            f"\\Notifications\\Settings'; "
            f"New-Item -Path $k -Force | Out-Null; "
            f"Set-ItemProperty -Path $k -Name NOC_GLOBAL_SETTING_TOASTS_ENABLED "
            f"-Value {ps_int(0 if on else 1, 0, 1)} -Type DWord")
        if not ok:
            return ToolResult(False, f"could not change it: {out[:200]}")
        return ToolResult(True, ("notifications are off -- nothing will interrupt. "
                                 "Jan's own toasts are off too."
                                 if on else "notifications are back on."))
