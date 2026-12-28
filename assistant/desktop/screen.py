"""Screen capture, downscaled for a vision model.

Capture is lazy and optional: `mss` if present (fast, low allocation), else
PIL's ImageGrab, else a ctypes GDI fallback so a bare install still works.
Images are downscaled before they go anywhere, because a 3072x1728 virtual
desktop as a full-size PNG is both slow and expensive per call, and vision
models do not need the pixels.
"""

from __future__ import annotations

import base64
import ctypes
import io
from dataclasses import dataclass

MAX_EDGE = 1280          # longest side sent to a model
JPEG_FALLBACK_Q = 70

_dpi_set = False


def ensure_dpi_aware() -> None:
    """Tell Windows we handle scaling ourselves, before measuring anything.

    Without this, a DPI-unaware process on a scaled display (this laptop runs
    at 125%) is lied to: GetSystemMetrics and GetWindowRect report *logical*
    pixels while the screen holds physical ones. Screenshots then come back
    cropped, and -- much worse for us -- any coordinate the vision tier derives
    from that image is wrong by the scale factor, so clicks land in the wrong
    place.

    Must run before the first call that measures the screen. Safe to call
    repeatedly; later calls are no-ops.
    """
    global _dpi_set
    if _dpi_set:
        return
    _dpi_set = True
    try:
        # PER_MONITOR_AWARE_V2 (-4): correct on mixed-DPI multi-monitor setups.
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)   # PROCESS_PER_MONITOR_DPI_AWARE
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()         # Vista-era fallback
    except Exception:
        pass


@dataclass
class Shot:
    png_b64: str
    width: int
    height: int
    scale: float          # model-pixel -> screen-pixel multiplier
    origin: tuple[int, int]

    def to_screen(self, x: float, y: float) -> tuple[int, int]:
        """Map a coordinate the model gave us back onto the real desktop."""
        return (int(round(x * self.scale)) + self.origin[0],
                int(round(y * self.scale)) + self.origin[1])


def _grab_raw(region: tuple[int, int, int, int] | None):
    """Return (PIL.Image, origin). Tries mss, then PIL, then GDI."""
    ensure_dpi_aware()
    from .input_win import virtual_screen
    vx, vy, vw, vh = virtual_screen()
    box = region or (vx, vy, vw, vh)

    try:
        import mss
        from PIL import Image
        with mss.mss() as sct:
            raw = sct.grab({"left": box[0], "top": box[1], "width": box[2], "height": box[3]})
            img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
            return img, (box[0], box[1])
    except Exception:
        pass

    try:
        from PIL import ImageGrab
        img = ImageGrab.grab(bbox=(box[0], box[1], box[0] + box[2], box[1] + box[3]),
                             all_screens=True)
        return img.convert("RGB"), (box[0], box[1])
    except Exception as e:
        raise RuntimeError(
            "Screen capture needs `mss` or `pillow`. Install with: pip install mss pillow"
        ) from e


def capture(region: tuple[int, int, int, int] | None = None,
            max_edge: int = MAX_EDGE) -> Shot:
    img, origin = _grab_raw(region)
    w, h = img.size
    scale = 1.0
    if max(w, h) > max_edge:
        scale = max(w, h) / max_edge
        img = img.resize((int(w / scale), int(h / scale)))
    buf = io.BytesIO()
    try:
        img.save(buf, format="PNG", optimize=True)
    except Exception:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=JPEG_FALLBACK_Q)
    return Shot(png_b64=base64.b64encode(buf.getvalue()).decode("ascii"),
                width=img.size[0], height=img.size[1], scale=scale, origin=origin)


def capture_window(hwnd: int | None = None, max_edge: int = MAX_EDGE) -> Shot:
    """One window only -- cheaper and leaks less of the screen to a model."""
    from .input_win import active_window
    win = active_window() if hwnd is None else {"rect": None}
    rect = win.get("rect")
    if not rect:
        return capture(max_edge=max_edge)
    l, t, r, b = rect
    return capture(region=(l, t, max(r - l, 1), max(b - t, 1)), max_edge=max_edge)


def save_png(shot: Shot, path) -> None:
    from pathlib import Path
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(base64.b64decode(shot.png_b64))
