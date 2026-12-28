"""System tray icon, so the assistant can live in the background.

The icon is drawn in code rather than shipped as a file: one less asset to
bundle into the .exe, and it recolours itself to show state (idle / working /
voice on) without needing three images.
"""

from __future__ import annotations

import threading
from collections.abc import Callable


def _image(colour: tuple[int, int, int]):
    from PIL import Image, ImageDraw
    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.ellipse([4, 4, size - 4, size - 4], fill=colour + (255,))
    d.ellipse([20, 20, size - 20, size - 20], fill=(14, 17, 22, 255))
    return img


COLOURS = {"idle": (106, 163, 255), "busy": (224, 163, 62),
           "voice": (73, 193, 122), "error": (226, 96, 90)}


class Tray:
    def __init__(self, name: str, actions: dict[str, Callable[[], object]]):
        self.name = name
        self.actions = actions
        self._icon = None
        self._thread: threading.Thread | None = None

    def start(self) -> bool:
        try:
            import pystray
        except ImportError:
            return False

        def item(label: str, key: str, default: bool = False):
            return pystray.MenuItem(label, lambda *_: self._fire(key), default=default)

        menu = pystray.Menu(
            item(f"Open {self.name}", "open", default=True),
            item("Ask (Ctrl+Space)", "bar"),
            pystray.Menu.SEPARATOR,
            item("Toggle voice", "voice"),
            item("Missions", "missions"),
            pystray.Menu.SEPARATOR,
            item("Quit", "quit"),
        )
        self._icon = pystray.Icon(self.name, _image(COLOURS["idle"]), self.name, menu)
        self._thread = threading.Thread(target=self._icon.run, name="tray", daemon=True)
        self._thread.start()
        return True

    def _fire(self, key: str) -> None:
        fn = self.actions.get(key)
        if fn:
            try:
                fn()
            except Exception:
                pass

    def set_state(self, state: str) -> None:
        if self._icon is None:
            return
        try:
            self._icon.icon = _image(COLOURS.get(state, COLOURS["idle"]))
        except Exception:
            pass

    def notify(self, title: str, message: str) -> None:
        if self._icon is None:
            return
        try:
            self._icon.notify(message[:200], title[:60])
        except Exception:
            pass

    def stop(self) -> None:
        if self._icon is not None:
            try:
                self._icon.stop()
            except Exception:
                pass
