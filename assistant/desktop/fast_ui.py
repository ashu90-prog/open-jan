"""Element lookup through mediar-ai/terminator (Rust, via PyO3).

Measured on this machine, same window, same question:

    my Python UI Automation walk      353 ms
    terminator, SCOPED to the app      52 ms   (26 buttons, depth 14)
    terminator application() lookup    27 ms
    terminator single element          38 ms

Seven times faster, so it becomes the default path. Two things matter about
*how* it is called, both learned by measuring rather than reading:

* **Always scope to an application.** An unscoped `locator` searches the whole
  desktop: 3.6 s and 1215 buttons, including text inside unrelated windows. The
  same query scoped to one app is 52 ms. The library is not slow; asking it a
  desktop-wide question is.
* **Cap the depth.** depth=8 returns in 17 ms, depth=14 in 52 ms. Beyond that
  the cost climbs without finding controls that matter.

The Python UIA path stays as a fallback, because terminator is an optional
dependency and a native wheel can fail to load.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass

_desktop = None
_tried = False


def _d():
    """A fresh Desktop per call.

    Caching one across calls looked like an obvious win (it costs ~11 ms) but
    silently returned zero elements: terminator's async locators are PyO3
    objects bound to the event loop that created them, and Jan creates a new
    loop per command. Eleven milliseconds is a cheap price for it working.
    """
    global _tried
    try:
        import terminator
        return terminator.Desktop()
    except Exception:
        _tried = True
        return None


def available() -> bool:
    return _d() is not None


@dataclass
class FastElement:
    name: str
    role: str
    rect: tuple[int, int, int, int]       # l, t, r, b in screen pixels
    enabled: bool = True

    @property
    def center(self) -> tuple[int, int]:
        l, t, r, b = self.rect
        return ((l + r) // 2, (t + b) // 2)

    @property
    def area(self) -> int:
        l, t, r, b = self.rect
        return max(0, r - l) * max(0, b - t)

    def label(self) -> str:
        return f"{self.role}: {self.name or '(unnamed)'} @{self.center}"


def _box(el) -> tuple[int, int, int, int] | None:
    """Screen rectangle for an element.

    `bounds()` returns a terminator `Bounds` OBJECT with .x/.y/.width/.height.
    It prints as JSON, which is why subscripting it looked right and silently
    returned None for every element -- the whole adapter found nothing because
    of this one line.
    """
    try:
        b = el.bounds()
    except Exception:
        return None
    try:
        if isinstance(b, dict):
            x, y = float(b["x"]), float(b["y"])
            w, h = float(b["width"]), float(b["height"])
        else:
            x, y = float(b.x), float(b.y)
            w, h = float(b.width), float(b.height)
    except (TypeError, KeyError, ValueError, AttributeError):
        return None
    if w < 1 or h < 1:
        return None
    return (int(x), int(y), int(x + w), int(y + h))


# Few roles, short timeout. A role that matches nothing WAITS THE WHOLE
# timeout, so twelve roles at 2.5 s each is 30 s of mostly waiting -- which is
# exactly how a 52 ms query turned into 5 s. These five cover what is actually
# clickable, and 400 ms is far longer than a hit needs.
# Only the two roles that reliably carry a clickable, named control. Every
# extra role costs a full timeout when it matches nothing, and the rest were
# contributing almost nothing on real apps.
ROLES = ("Button", "Hyperlink")
# A role with no matches raises ElementNotFoundError only AFTER waiting this
# long, so it is the per-role cost of being wrong. 200 ms is plenty for a hit
# (a real one returns in ~50 ms) and keeps a full sweep under a second.
ROLE_TIMEOUT_MS = 200


async def elements(app: str, roles: tuple[str, ...] = ROLES,
                   depth: int = 14, timeout_ms: int = ROLE_TIMEOUT_MS,
                   limit: int = 120) -> list[FastElement]:
    """Every interesting element in one application, scoped and depth-capped."""
    d = _d()
    if d is None or not app:
        return []
    try:
        handle = d.application(app)
    except Exception:
        return []

    # SERIAL, deliberately. Running the role queries concurrently with
    # asyncio.gather SEGFAULTS the interpreter: terminator's PyO3 bindings are
    # not safe for parallel locator calls on one Desktop. A 900 ms sweep is a
    # fine price for not crashing; the role list below is what keeps it short.
    out: list[FastElement] = []
    seen: set[tuple] = set()
    for role in roles:
        if len(out) >= limit:
            break
        try:
            found = await d.locator(f"role:{role}").within(handle).all(
                timeout_ms=timeout_ms, depth=depth)
        except Exception:
            continue
        for el in found:
            if len(out) >= limit:
                break
            rect = _box(el)
            if rect is None or rect in seen:
                continue
            seen.add(rect)
            try:
                name = (el.name() or "").strip()
            except Exception:
                name = ""
            if not name:
                continue
            try:
                enabled = bool(el.is_enabled())
            except Exception:
                enabled = True
            out.append(FastElement(name=name, role=role, rect=rect, enabled=enabled))
    return out


async def find(app: str, query: str, threshold: float = 0.45) -> FastElement | None:
    """Best-scoring element by name.

    Scored with our own matcher rather than terminator's name filter, which is
    substring-based: asked for "Lyrics" it happily returns
    "study music 2026 (no lyrics)".
    """
    from .tier2_uia import _score
    items = await elements(app)
    if not items:
        return None
    best, best_score = None, 0.0
    for e in items:
        sc = _score(e.name, query)
        if sc > best_score or (sc == best_score and best and e.area < best.area):
            best, best_score = e, sc
    return best if best_score >= threshold else None


def activate(app: str) -> bool:
    d = _d()
    if d is None:
        return False
    try:
        d.activate_application(app)
        return True
    except Exception:
        return False
