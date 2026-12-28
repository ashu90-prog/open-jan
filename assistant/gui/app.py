"""The desktop application: a real window, a tray icon, and a global hotkey.

Threading, which is the whole difficulty here
---------------------------------------------
pywebview must own the main thread on Windows (`webview.start()` blocks and the
WebView2 host needs the main STA thread). The kernel is asyncio. pystray wants
its own loop. `RegisterHotKey` only delivers to the thread that registered it.
So:

    main thread      webview.start()            the window
    "kernel" thread  asyncio loop               assistant + HTTP server
    "tray" thread    pystray                    tray icon
    "hotkeys" thread GetMessage pump            Ctrl+Space

Anything crossing from the UI into the kernel goes through `_call()`, which
hands the coroutine to the kernel loop with `run_coroutine_threadsafe` and waits
on the resulting future. Nothing touches assistant state from two threads.

Why a WebView and not Qt: the UI is already a local web app served by the
control API, so the same interface works in the window, in a browser, and from
the phone on the LAN. One UI, three ways in, and WebView2 is already present on
Windows 11 so there is nothing extra to ship.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import threading
import time
from pathlib import Path

from ..kernel.events import EventType


def _onto_screen(window) -> None:
    """Centre the window on its monitor, and shrink it if it is taller or wider than the room there.
    The library's own placing left the typing box below the edge of a scaled screen."""
    import ctypes
    from ctypes import wintypes as t

    class Info(ctypes.Structure):
        _fields_ = [("size", t.DWORD), ("all", t.RECT), ("work", t.RECT), ("flags", t.DWORD)]
    try:
        u = ctypes.WinDLL("user32")
        u.MonitorFromWindow.restype = ctypes.c_void_p
        h = ctypes.c_void_p(int(window.native.Handle.ToInt64()))
        r, m = t.RECT(), Info(ctypes.sizeof(Info))
        if not u.GetWindowRect(h, ctypes.byref(r)) or not u.GetMonitorInfoW(ctypes.c_void_p(u.MonitorFromWindow(h, 2)), ctypes.byref(m)):
            return
        k = m.work
        w = min(r.right - r.left, k.right - k.left - 16)
        n = min(r.bottom - r.top, k.bottom - k.top - 16)
        # 0x14: keep its place in the pile and do not take the focus.
        u.SetWindowPos(h, None, k.left + (k.right - k.left - w) // 2, k.top + (k.bottom - k.top - n) // 2, w, n, 0x14)
    except Exception:
        pass                                         # wrong place is better than no window


BAR_H = 58          # the ask bar with no answer showing


class Bridge:
    """Exposed to the page as `window.pywebview.api`."""

    def __init__(self, app: "DesktopApp"):
        self._app = app

    def ask(self, text: str) -> str:
        return self._app.ask_sync(str(text))

    def size_bar(self, height: int) -> bool:
        self._app.bar.resize(620, max(BAR_H, min(int(height), 420)))
        return True

    def hide_bar(self) -> bool:
        self._app.hide_bar()
        return True

    def open_main(self) -> bool:
        self._app.show_main()
        return True


class DesktopApp:
    def __init__(self, assistant, port: int = 0, start_minimised: bool = False):
        self.a = assistant
        self.cfg = assistant.cfg
        self.port = port or int(self.cfg.get("ui.control_port", 8787))
        self.start_minimised = start_minimised or bool(self.cfg.get("gui.start_minimised"))
        self.loop: asyncio.AbstractEventLoop | None = None
        self.server = None
        self.window = None
        self.bar = None
        self.tray = None
        self.hotkeys = None
        self._ready = threading.Event()
        self._stopping = False
        self._bar_visible = False

    # -- kernel thread -------------------------------------------------
    def _kernel_thread(self) -> None:
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._boot())
            self._ready.set()
            self.loop.run_forever()
        except Exception:
            self._ready.set()
        finally:
            try:
                self.loop.run_until_complete(self.a.shutdown())
            except Exception:
                pass
            self.loop.close()

    async def _boot(self) -> None:
        from ..ui.server import ControlServer
        self.server = ControlServer(self.a, self.port)
        # Approvals are answered in the window, not a terminal.
        self.a.ask_approval = self.server.approve
        await self.a.start()
        await self.server.start()
        self.a.begin_plan()
        self.a.bus.on(self._on_event)

    def _on_event(self, ev) -> None:
        """Mirror a few events onto the tray, so the background mode is useful
        even with every window closed."""
        if ev.type is EventType.ASSISTANT_TEXT and ev.data.get("later") and self.bar is not None and self._bar_visible:
            threading.Thread(target=lambda: self.bar.evaluate_js(f"{'more' if ev.data.get('offer') else 'later'}({json.dumps(ev.data['text'])})"), daemon=True).start()
        if self.tray is None:
            return
        if ev.type is EventType.JOB_FINISHED:
            d = ev.data
            what = "Mission" if d.get("mission") else "Job"
            self.tray.notify(f"{what} {d.get('job_id') or d.get('mission')} "
                             f"{d.get('status')}", str(d.get("result", ""))[:180])
            self.tray.set_state("idle")
        elif ev.type is EventType.JOB_STARTED:
            self.tray.set_state("busy")
        elif ev.type is EventType.VOICE_STATE:
            self.tray.set_state("voice" if ev.data.get("state") in
                                ("on", "listening", "woken") else "idle")
        elif ev.type is EventType.APPROVAL_REQUEST:
            self.tray.notify("Approval needed", str(ev.data.get("text", ""))[:180])
            # Never on this thread: it is the one everything runs on, and a busy window would hold up all of it.
            threading.Thread(target=self.show_main, name="show-approval", daemon=True).start()

    # -- calling into the kernel from UI threads --------------------------
    def _call(self, coro, timeout: float = 900.0):
        if self.loop is None:
            raise RuntimeError("the kernel is not running yet")
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        return fut.result(timeout=timeout)

    def ask_sync(self, text: str) -> str:
        try:
            return self._call(self.a.ask(text))
        except Exception as e:
            return f"error: {type(e).__name__}: {e}"

    # -- windows -----------------------------------------------------------
    @property
    def url(self) -> str:
        # The server's port, not the requested one: if ours was taken it will
        # have moved, and pointing the window at the original port is how it
        # ends up talking to a stale instance.
        port = self.server.port if self.server else self.port
        return f"http://127.0.0.1:{port}/?token={self.server.token}"

    @staticmethod
    def _safe_on_top() -> None:
        """pywebview sets TopMost on the calling thread. That keeps Python's lock while the window waits for the same lock,
        and both stand still for ever (seen on 2026-12-27). Asked through Invoke, the lock is free meanwhile."""
        from webview.platforms import winforms as wf

        def set_on_top(uid, on_top):
            i = wf.BrowserView.instances.get(uid)
            if i:
                def put():
                    i.TopMost = on_top
                if i.InvokeRequired:
                    i.Invoke(wf.Func[wf.Type](put))
                else:
                    put()
        wf.set_on_top = set_on_top

    def show_main(self) -> None:
        if self.window is None:
            return
        try:
            self.window.show()
            self.window.restore()
            self.window.on_top = True
            self.window.on_top = bool(self.cfg.get("gui.always_on_top", False))
        except Exception:
            pass

    def toggle_bar(self) -> None:
        """Ctrl+Space: show the floating ask bar, or hide it if it is up."""
        if self.bar is None:
            return
        if self._bar_visible:
            self.hide_bar()
            return
        try:
            self._centre_bar()
            self.bar.show()
            self.bar.on_top = True
            self._bar_visible = True
            self.bar.evaluate_js("fresh()")
        except Exception:
            pass

    def _centre_bar(self) -> None:
        """Near the top middle of the screen the mouse is on."""
        import ctypes

        from ..desktop.input_win import cursor_pos
        from ..desktop.monitors import monitors
        with contextlib.suppress(Exception):
            m = next((m for m in monitors() if m.contains(*cursor_pos())), None)
            h = self.bar.native.Handle.ToInt32()
            r = (ctypes.c_long * 4)()
            ctypes.windll.user32.GetWindowRect(h, r)
            if m is not None:
                l, t, w, tall = m.left, m.top, m.width, m.bottom - m.top
                ctypes.windll.user32.SetWindowPos(h, 0, l + (w - (r[2] - r[0])) // 2, t + tall // 5, 0, 0, 0x0015)   # keep size, order, focus

    def hide_bar(self) -> None:
        if self.bar is None:
            return
        try:
            self.bar.hide()
        except Exception:
            pass
        self._bar_visible = False

    def toggle_voice(self) -> None:
        try:
            on = self.a.voice_on
            self._call(self.a.disable_voice() if on else self.a.enable_voice(), timeout=120)
        except Exception:
            pass

    def quit(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        if self.hotkeys:
            self.hotkeys.stop()
        if self.tray:
            self.tray.stop()
        if self.loop is not None:
            self.loop.call_soon_threadsafe(self.loop.stop)
        try:
            import webview
            for w in list(webview.windows):
                try:
                    w.destroy()
                except Exception:
                    pass
        except Exception:
            pass

    def _tune_webview_memory(self) -> None:
        """Ask the embedded browser to be frugal, before it starts.

        The window is a chat panel and an orb, but WebView2 is a full Chromium
        and sizes itself for a browser: seven processes and better than 400 MB
        on this machine, several times what the whole Python side uses. These
        switches are read once, when the runtime first starts, so they have to
        be in the environment before anything imports or launches it.

        Set gui.low_memory to false to get stock behaviour back.
        """
        import os
        if not self.cfg.get("gui.low_memory", True):
            return
        heap = int(self.cfg.get("gui.js_heap_mb", 128))
        flags = [
            # One renderer for every window, rather than one each.
            "--renderer-process-limit=1",
            "--process-per-site",
            # Not --enable-low-end-device-mode: it draws in 16-bit colour, seen as bands in the dark theme.
            f"--js-flags=--max-old-space-size={heap}",
            # Nothing here needs a shader cache on disk.
            "--disable-gpu-shader-disk-cache",
            "--disable-gpu-program-cache",
            "--disable-breakpad",
            # Let Chromium hand memory back when the window is idle.
            "--enable-aggressive-domstorage-flushing",
        ]
        existing = os.environ.get("WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS", "")
        os.environ["WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS"] = \
            (existing + " " + " ".join(flags)).strip()

    # -- entry point ---------------------------------------------------------
    def _only_copy(self) -> bool:
        """True for the first Jan. A second one asks the first to show itself and goes.

        Two copies used to run side by side: one held Ctrl+Space, the other the
        window, and both listened to the microphone.
        """
        import ctypes
        import hashlib

        from ..kernel.config import CONFIG_DIR
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        k.CreateEventW.restype = ctypes.c_void_p
        k.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        k.SetEvent.argtypes = [ctypes.c_void_p]
        tag = hashlib.sha1(str(CONFIG_DIR).lower().encode()).hexdigest()[:12]
        self._wake = k.CreateEventW(None, False, False, f"Local\\Jan-show-{tag}")
        if self._wake and ctypes.get_last_error() == 183:      # ERROR_ALREADY_EXISTS
            if not self.start_minimised:
                ctypes.windll.user32.AllowSetForegroundWindow(-1)
                k.SetEvent(self._wake)
            return False

        def wait():
            while not self._stopping:
                if k.WaitForSingleObject(self._wake, 1000) == 0:
                    self.show_main()
        if self._wake:
            threading.Thread(target=wait, name="show-me", daemon=True).start()
        return True

    def run(self) -> int:
        if not self._only_copy():
            print("already running: showing that window")
            return 0
        self._tune_webview_memory()
        import webview

        t = threading.Thread(target=self._kernel_thread, name="kernel", daemon=True)
        t.start()
        if not self._ready.wait(timeout=90):
            print("the kernel did not start in time")
            return 1
        if self.server is None:
            print("the control server failed to start")
            return 1

        bridge = Bridge(self)
        web = Path(__file__).resolve().parents[1] / "ui" / "web"

        self.window = webview.create_window(
            self.cfg.name, self.url, js_api=bridge,
            width=int(self.cfg.get("gui.width", 1180)),
            height=int(self.cfg.get("gui.height", 760)),
            min_size=(760, 520), hidden=self.start_minimised,
            background_color="#16141b", text_select=True,
        )
        self.window.events.shown += lambda: _onto_screen(self.window)
        # The floating bar: frameless, always ready, hidden until summoned.
        self.bar = webview.create_window(
            "Ask", str(web / "bar.html"), js_api=bridge,
            width=620, height=BAR_H, frameless=True, on_top=True, hidden=True, min_size=(300, 40),
            background_color="#1e1b25", resizable=False,
        )

        from .tray import Tray
        self.tray = Tray(self.cfg.name, {
            "open": self.show_main,
            "bar": self.toggle_bar,
            "voice": self.toggle_voice,
            "missions": self.show_main,
            "quit": self.quit,
        })
        if not self.tray.start():
            self.tray = None

        from .hotkey import HotkeyManager
        self.hotkeys = HotkeyManager(self.loop)
        chord = str(self.cfg.get("gui.hotkey", "ctrl+space"))
        try:
            self.hotkeys.add(chord, self.toggle_bar)
        except ValueError as e:
            print(f"hotkey not registered: {e}")
        self.hotkeys.start()
        report = self.hotkeys.report()
        if report:
            print(report)
            if self.hotkeys.failed:
                # Ctrl+Space is commonly taken by an IME; say so rather than
                # leaving the user pressing a dead chord.
                print("  -> change gui.hotkey in config/config.yaml "
                      "(e.g. ctrl+alt+space) and restart.")

        if self.cfg.get("gui.close_to_tray", True) and self.tray is not None:
            self.window.events.closing += self._on_close

        print(f"{self.cfg.name} is running. Window + tray + {chord}.")
        print(f"UI also at {self.url.split('?')[0].split('#')[0]}")     # never the key: this line ends up in a log
        with contextlib.suppress(Exception):
            self._safe_on_top()
        webview.start(debug=bool(self.cfg.get("gui.debug", False)))
        self.quit()
        return 0

    def _on_close(self) -> bool:
        """Closing the window hides it instead of quitting -- that is the point
        of a background assistant. Quit from the tray menu."""
        if self._stopping:
            return True
        try:
            self.window.hide()
        except Exception:
            return True
        if self.tray:
            self.tray.notify(self.cfg.name,
                             "Still running in the tray. Ctrl+Space to ask.")
        return False
