"""Numbered targets: pick a label, not a pixel.

The accuracy problem this solves is real and was visible in use -- asked to
press size "M", the assistant clicked well away from it. Asking a model for
pixel coordinates is asking it to do precise geometry from a downscaled image,
and it is simply not good at that. Every mature tool in this space ends up at
the same answer: enumerate the real targets, number them, and let the model
choose a number.

Opensky calls it "show numbers" then `click 2`. CursorTouch/Windows-MCP exposes
`get_coordinates_from_label`. Both exist because coordinates-from-vision are
unreliable and a label is exact.

Targets come from two sources, merged and de-duplicated:

  * the accessibility tree -- exact rectangles, instant, but many apps
    (Chromium page content especially) expose nothing useful;
  * Windows OCR -- every piece of readable text with its box, which is what
    catches size swatches, prices and product names that have no accessible
    name at all.

Picking a label cannot be "a bit off": it resolves to a rectangle we measured
ourselves, and we click its centre.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field


@dataclass
class Target:
    label: int
    text: str
    kind: str                      # "control" | "text"
    role: str
    rect: tuple[int, int, int, int]      # screen pixels: l, t, r, b
    enabled: bool = True

    @property
    def center(self) -> tuple[int, int]:
        l, t, r, b = self.rect
        return ((l + r) // 2, (t + b) // 2)

    @property
    def area(self) -> int:
        l, t, r, b = self.rect
        return max(0, r - l) * max(0, b - t)

    def line(self) -> str:
        tag = "" if self.enabled else " [disabled]"
        return f"  {self.label}. {self.text[:70]}{tag}"


@dataclass
class Sheet:
    targets: list[Target] = field(default_factory=list)
    built: float = field(default_factory=time.time)
    region: tuple[int, int, int, int] | None = None

    def get(self, label: int) -> Target | None:
        return next((t for t in self.targets if t.label == label), None)

    def listing(self, limit: int = 80) -> str:
        return "\n".join(t.line() for t in self.targets[:limit])

    @property
    def age(self) -> float:
        return time.time() - self.built


def _overlaps(a: tuple, b: tuple, tol: float = 0.6) -> bool:
    """True when two boxes cover much the same place, so we keep only one."""
    al, at, ar, ab = a
    bl, bt, br, bb = b
    ix = max(0, min(ar, br) - max(al, bl))
    iy = max(0, min(ab, bb) - max(at, bt))
    inter = ix * iy
    if not inter:
        return False
    smaller = min(max(1, (ar - al) * (ab - at)), max(1, (br - bl) * (bb - bt)))
    return inter / smaller >= tol


def build(app: str = "", include_text: bool = True, max_targets: int = 70) -> Sheet:
    """Number everything on screen that could plausibly be clicked."""
    from . import monitors as mon
    from . import tier2_uia as t2

    region = None
    hwnd = None
    if app:
        w = mon.find_window(app)
        if w is not None:
            hwnd = w.hwnd
    from . import stage
    hwnd = hwnd or stage.target_window()
    if hwnd:
        stage.work_on(hwnd)
        if include_text:
            stage.reveal(hwnd)           # reading text needs to see it
        l, t, r, b = stage._rect(hwnd)
        region = (l, t, max(r - l, 1), max(b - t, 1))

    targets: list[Target] = []

    # 1. Accessibility tree: exact, and it knows what is actually a control.
    t2.invalidate(hwnd)
    for c in t2.enumerate_controls(hwnd=hwnd, max_items=max_targets):
        if not c.name:
            continue
        targets.append(Target(label=0, text=f"{c.role}: {c.name}", kind="control",
                              role=c.role, rect=c.rect, enabled=c.enabled))

    # 2. OCR: catches everything with no accessible name -- size swatches,
    #    prices, product titles inside a web page.
    if include_text:
        from . import ocr
        if ocr.available():
            lines, err = ocr.read(region=region)
            if not err:
                for ln in lines:
                    box = (ln.x, ln.y, ln.x + ln.w, ln.y + ln.h)
                    if any(_overlaps(box, t.rect) for t in targets):
                        continue           # the tree already has this one
                    targets.append(Target(label=0, text=ln.text, kind="text",
                                          role="Text", rect=box))

    # Reading order: top to bottom, left to right, so the numbers make sense
    # to a human looking at the same screen.
    targets.sort(key=lambda t: (t.rect[1] // 40, t.rect[0]))
    for i, t in enumerate(targets[:max_targets], start=1):
        t.label = i
    sheet = Sheet(targets=targets[:max_targets], region=region)
    return sheet
