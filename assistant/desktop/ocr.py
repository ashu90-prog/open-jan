"""Read the screen with Windows' own OCR engine.

The reason this exists: asking a vision model what is on screen costs 10-20
seconds and real tokens. Windows ships an OCR engine that reads the same
screenshot in a couple of hundred milliseconds, offline and free. For the
common question -- "what text is on this screen, and where is it?" -- that is
a hundredfold difference, and it is the difference between scrolling through a
page feeling instant and feeling broken.

It does NOT replace the vision model. OCR reads text; it cannot tell you that
the third card is a navy crop top, or which icon is the settings gear. So:

    OCR        -> find text, read prices, locate a named link, check progress
    vision     -> judge, describe, recognise things that are not text

`find_text` returns real screen coordinates, so anything it finds can be
clicked immediately.
"""

from __future__ import annotations

import json
import os
import subprocess
import tempfile
import uuid
import time
from dataclasses import dataclass
from pathlib import Path

def _helper_path() -> Path:
    """Where ocr.ps1 lives, in both a source checkout and a frozen build."""
    here = Path(__file__).resolve().parent / "helpers" / "ocr.ps1"
    if here.exists():
        return here
    import sys
    base = Path(getattr(sys, "_MEIPASS", "")) if getattr(sys, "frozen", False) else None
    if base:
        cand = base / "assistant" / "desktop" / "helpers" / "ocr.ps1"
        if cand.exists():
            return cand
    return here


HELPER = _helper_path()
_available: bool | None = None


@dataclass
class TextLine:
    text: str
    x: int            # top-left, in screen pixels
    y: int
    w: int
    h: int

    @property
    def center(self) -> tuple[int, int]:
        return (self.x + self.w // 2, self.y + self.h // 2)


def available() -> bool:
    global _available
    if _available is None:
        _available = HELPER.exists()
    return _available


def read(region: tuple[int, int, int, int] | None = None,
         shot=None, timeout: float = 25.0,
         _retry: bool = True) -> tuple[list[TextLine], str]:
    """OCR a region of the screen. Returns (lines, error)."""
    from .screen import capture, save_png
    if shot is None:
        # Full resolution: OCR accuracy falls off badly on downscaled text, and
        # unlike a model there is no token cost to a larger image.
        shot = capture(region=region, max_edge=2600)

    tmp = Path(tempfile.gettempdir()) / "jan-ocr"
    tmp.mkdir(parents=True, exist_ok=True)
    png = tmp / f"ocr-{os.getpid()}-{uuid.uuid4().hex[:12]}.png"
    save_png(shot, png)
    # The helper writes its JSON to a file rather than stdout: a long result
    # down the console stream came back cut short at around 4500 characters,
    # intermittently and for no cause that could be pinned down. A file has no
    # such limit, so the question stops mattering.
    out_json = png.with_suffix(".json")
    try:
        proc = subprocess.run(
            ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(HELPER), "-Path", str(png),
             "-OutFile", str(out_json)],
            capture_output=True, text=True, timeout=timeout,
            encoding="utf-8", errors="replace")
        if out_json.exists():
            # utf-8-sig: strips a byte-order mark if one is there, and is
            # identical to utf-8 when there is not.
            raw = out_json.read_text(encoding="utf-8-sig", errors="replace").strip()
        else:
            raw = (proc.stdout or "").strip()
        if not raw:
            return [], (proc.stderr or "no output from the OCR helper")[:200]
        # strict=False: OCR text legitimately contains control characters
        # (line separators inside a recognised line), which strict JSON rejects.
        data = json.loads(raw, strict=False)
    except subprocess.TimeoutExpired:
        return [], f"OCR timed out after {timeout:.0f}s"
    except json.JSONDecodeError as e:
        # Very occasionally the helper's output comes back cut short. Reading
        # the screen again is cheap next to reporting a false blank, so try
        # once more before giving up.
        if _retry:
            return read(region=region, shot=shot, timeout=timeout, _retry=False)
        return [], f"OCR returned unreadable output after a retry: {e}"
    except Exception as e:
        return [], f"{type(e).__name__}: {e}"
    finally:
        try:
            out_json.unlink(missing_ok=True)
            png.unlink(missing_ok=True)
        except OSError:
            pass

    if not data.get("ok"):
        return [], str(data.get("error", "OCR failed"))

    rows = data.get("lines") or []
    if isinstance(rows, dict):          # ConvertTo-Json collapses a single item
        rows = [rows]
    out: list[TextLine] = []
    for r in rows:
        try:
            # Image pixels -> screen pixels.
            sx, sy = shot.to_screen(float(r["x"]), float(r["y"]))
            out.append(TextLine(text=str(r["text"]),
                                x=sx, y=sy,
                                w=int(float(r["w"]) * shot.scale),
                                h=int(float(r["h"]) * shot.scale)))
        except (KeyError, TypeError, ValueError):
            continue
    return out, ""


def find_text(query: str, region: tuple[int, int, int, int] | None = None,
              shot=None) -> tuple[TextLine | None, list[TextLine], str]:
    """Find a line of text on screen. Returns (best, all_lines, error)."""
    lines, err = read(region=region, shot=shot)
    if err:
        return None, [], err
    q = query.strip().lower()
    if not q:
        return None, lines, ""
    best, best_score = None, 0.0
    for ln in lines:
        t = ln.text.lower()
        if t == q:
            score = 1.0
        elif q in t:
            score = 0.8 - min((len(t) - len(q)) / 300, 0.25)
        elif t in q and len(t) >= 3 and len(t) >= 0.6 * len(q):
            # The line is part of what was asked for -- a label split across
            # two lines, say. Only credible if the line is a real piece of the
            # query: without the length floor a stray "q" on screen matches a
            # search for "qqzz", and the caller clicks it.
            score = 0.5
        else:
            words = [w for w in q.split() if len(w) > 2]
            hits = sum(1 for w in words if w in t)
            score = (0.3 + 0.3 * hits / len(words)) if words and hits else 0.0
        if score > best_score:
            best, best_score = ln, score
    return (best if best_score >= 0.45 else None), lines, ""
