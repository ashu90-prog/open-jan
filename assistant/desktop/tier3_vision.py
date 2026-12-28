"""Tier 3: find something on screen with a vision model.

The last resort, and treated as such. Tiers 1 and 2 are exact: a command match
or an accessibility-tree rectangle. This tier is an estimate produced by a
model looking at a picture, so it is slower, costs tokens, shows the owner's
screen to a provider, and can simply be wrong.

It exists because some interfaces expose nothing to UI Automation at all --
canvas-drawn apps, games, Figma, some Electron windows. For those, a picture is
the only thing there is.

Two coordinate conventions are handled, because models disagree:

* **Normalised 0-1000 grid** (Qwen-VL and friends). Roamies converts by model
  name; we detect it instead -- any pair where both values are <= 1000 and the
  screenshot is larger than that is treated as normalised, which is
  unambiguous in practice.
* **Raw pixels** of the image we sent, which is already downscaled, so the
  `Shot.scale` factor maps them back to the real desktop.

Everything returned is clamped to the captured region, so a hallucinated
coordinate cannot send the cursor to the wrong monitor.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
from dataclasses import dataclass

from ..brain.providers import Capability, Message

GRID = 1000

OCR_SEARCH_PROMPT = """You are looking through a page for something specific.

LOOKING FOR: {want}

These are the text lines currently on screen, read by OCR:

{lines}

Reply with ONLY JSON:
{{"match": true, "line": <line number>, "what": "<the item and why it matches>"}}
{{"match": false, "seen": "<what this screen holds, briefly>"}}

- The PRODUCT TITLE is the evidence. Read it literally. If the title says
  something that is not what was asked for -- a scrub suit, a uniform,
  nightwear, a costume, a kids' size -- it is NOT a match however similar the
  photo looks. A picture of two matching garments is not proof of the
  category; the words are.
- Answer match:true only if the line genuinely satisfies the WHOLE request,
  including price, colour and category. A near-miss is not a match; we will
  scroll further and that is cheap.
- Pick the line that names the item itself, not a heading, filter or advert."""

SEARCH_PROMPT = """You are looking through a page for something specific.

LOOKING FOR: {want}

Study the screenshot and answer with ONLY this JSON:
{{"match": true, "x": <number>, "y": <number>, "what": "<the item you picked and why it matches>"}}

- Answer match:true ONLY if something on screen genuinely satisfies the whole
  request. A near-miss is not a match -- say false and we will scroll further.
- Check the CATEGORY, not just the shape. Two matching garments in a photo
  could be a co-ord set, a tracksuit, pyjamas, a uniform or medical scrubs.
  Read the product title before deciding; if the words contradict the request,
  it is not a match.
- x and y are the CENTRE of that item in PIXELS of this image ({w} by {h}).
- If nothing here matches: {{"match": false, "seen": "<what is on screen, briefly>"}}
- Never guess. A wrong match wastes more time than scrolling does."""

FIND_PROMPT = """Look at this screenshot and locate: {target}

Reply with ONLY this JSON, nothing else:
{{"found": true, "box": [ymin, xmin, ymax, xmax], "what": "<what you see there>"}}

- `box` is the bounding box of the thing, with every value NORMALISED to the
  range 0-1000, where 0 is the top/left edge and 1000 the bottom/right edge of
  this image. This is the standard normalised box format - do NOT give pixels.
- Give the box of the exact element to click (the button, the swatch, the
  option), not of the card or section containing it.
- If it is not visible, reply {{"found": false, "why": "<short reason>"}}
- Do not guess. If you are unsure, say found: false."""

DESCRIBE_PROMPT = """Describe what is on this screen, for someone who cannot see it.
Be concrete: the application, the visible state, and anything that needs action.
Under 120 words. Do not invent anything you cannot see."""


@dataclass
class SearchHit:
    found: bool
    x: int = 0
    y: int = 0
    what: str = ""
    scrolls: int = 0
    seen: list[str] = None          # what was on each screen we rejected
    why: str = ""

    def describe(self) -> str:
        if self.found:
            return (f"found after {self.scrolls} scroll(s) at ({self.x},{self.y}): "
                    f"{self.what}")
        trail = "; ".join(self.seen or [])[:400]
        return (f"no match after {self.scrolls} scroll(s). {self.why}"
                + (f" Saw: {trail}" if trail else ""))


@dataclass
class Located:
    found: bool
    x: int = 0
    y: int = 0
    what: str = ""
    why: str = ""
    raw: str = ""


class VisionTier:
    def __init__(self, assistant):
        self.a = assistant

    @property
    def available(self) -> bool:
        """True if ANY provider in the chain can see, not just the primary."""
        return self.a.router.can(Capability.VISION)

    async def describe(self, window_only: bool = True) -> str:
        from . import tier2_uia as t2
        if t2.has_password_field():
            return "Refused: a password field has focus."
        if not self.available:
            return ("No vision-capable model is configured. Set brain.vision_model, "
                    "or a provider that supports images.")
        shot = self._capture(window_only)
        text = await self._ask(DESCRIBE_PROMPT, shot)
        return text.strip() or "(the model returned nothing)"

    async def locate(self, target: str, window_only: bool = True) -> Located:
        from . import tier2_uia as t2
        if t2.has_password_field():
            return Located(False, why="a password field has focus")
        if not self.available:
            return Located(False, why="no vision-capable model is configured")

        shot = self._capture(window_only)
        prompt = FIND_PROMPT.format(target=target, w=shot.width, h=shot.height)
        raw = await self._ask(prompt, shot)
        obj = _json_object(raw)
        if obj is None:
            return Located(False, why="the model did not return JSON", raw=raw[:300])
        if not obj.get("found"):
            return Located(False, why=str(obj.get("why", "not visible")), raw=raw[:300])
        point = point_from(obj, shot)
        if point is None:
            return Located(False, why="the model gave no usable coordinates", raw=raw[:300])
        mx, my = point

        sx, sy = shot.to_screen(mx, my)
        return Located(True, x=sx, y=sy, what=str(obj.get("what", target))[:120],
                       raw=raw[:300])

    async def click(self, target: str, window_only: bool = True) -> tuple[bool, str]:
        """Locate and click. Tier 2 is tried first: if the thing has a name,
        vision is the wrong tool and costs 100x more."""
        from . import tier2_uia as t2
        if t2.available():
            ok, msg, _ = await asyncio.to_thread(t2.click_named, target)
            if ok:
                return True, msg + " (tier 2, no model needed)"

        found = await self.locate(target, window_only)
        if not found.found:
            return False, f"could not find {target!r} on screen: {found.why}"
        await asyncio.to_thread(t2.tap, found.x, found.y)
        return True, (f"clicked {target!r} at ({found.x},{found.y}) "
                      f"— the model saw: {found.what}")

    # -- scroll and search ---------------------------------------------
    async def scroll_and_find(self, want: str, window: str = "", max_scrolls: int = 8,
                              scroll_amount: int = 5, from_top: bool = True) -> SearchHit:
        """Scroll through a window looking for something that matches `want`.

        This is the difference between "see the screen" and "go and find me
        one". Each pass captures only the target window (so the image keeps its
        detail), asks the model whether anything there genuinely matches, and
        scrolls on if not.

        It stops early on three conditions, all of which matter:
          * a genuine match -- return its coordinates;
          * the page stopped moving -- we are at the bottom, so scrolling more
            is wasted model calls;
          * the scroll budget is spent -- say so honestly rather than picking
            something that does not match.
        """
        from . import input_win as win
        from . import monitors as mon
        from . import stage
        from . import tier2_uia as t2
        from .screen import capture

        if not self.available:
            return SearchHit(False, why="no vision-capable model is configured")

        target_win = mon.find_window(window) if window else None
        if window and target_win is None:
            return SearchHit(False, why=f"no window matching {window!r}. "
                                        f"Open it first, or check list_windows.")
        if target_win is not None:
            await asyncio.to_thread(stage.reveal, target_win.hwnd)
            target_win = mon.find_window(window) or target_win       # it may have moved to Jan's screen
        hwnd = target_win.hwnd if target_win is not None else stage.target_window()

        if from_top:
            # Start at the top. Without this, a page already scrolled to the
            # bottom reports "it stopped scrolling" on the second look and the
            # search gives up having seen almost nothing -- which is exactly
            # what happened the first time this ran.
            before = stage.look(hwnd)
            if not stage.sharing() or not await asyncio.to_thread(t2.scroll_window, hwnd, 30):
                await asyncio.to_thread(win.press, "ctrl+home")
            await asyncio.to_thread(stage.settle, before, hwnd)

        seen: list[str] = []
        last_sig = None
        for i in range(max(1, min(int(max_scrolls), 20))):
            region = target_win.region if target_win is not None else None
            shot = capture(region=region, max_edge=1280)

            sig = _signature(shot.png_b64)
            if last_sig is not None and sig == last_sig:
                return SearchHit(False, scrolls=i, seen=seen,
                                 why="reached the end of the page (it stopped scrolling)")
            last_sig = sig

            # Try OCR first: it reads this screen in ~1 s against ~15 s for a
            # vision call, and most "find me X" targets are identifiable from
            # their text (a product name, a price, a heading).
            obj = {}
            used_ocr = False
            from . import ocr as _ocr
            if _ocr.available():
                lines, oerr = await asyncio.to_thread(_ocr.read, region)
                if not oerr and lines:
                    used_ocr = True
                    listing = "\n".join(f"  {n}. {l.text[:80]}"
                                         for n, l in enumerate(lines[:70]))
                    raw = await self._ask_text(OCR_SEARCH_PROMPT.format(
                        want=want, lines=listing))
                    cand = _json_object(raw) or {}
                    if cand.get("match"):
                        try:
                            idx = int(cand["line"])
                            hit = lines[idx]
                        except (KeyError, TypeError, ValueError, IndexError):
                            used_ocr = False
                        else:
                            return SearchHit(True, x=hit.center[0], y=hit.center[1],
                                             what=str(cand.get("what", hit.text))[:200],
                                             scrolls=i, seen=seen)
                    else:
                        note = str(cand.get("seen", ""))[:110]
                        if note:
                            seen.append(f"screen {i+1}: {note}")

            if not used_ocr:
                prompt = SEARCH_PROMPT.format(want=want, w=shot.width, h=shot.height)
                raw = await self._ask(prompt, shot)
                obj = _json_object(raw) or {}

            if obj.get("match"):
                point = point_from(obj, shot)
                if point is None:
                    seen.append("model matched but gave no usable coordinates")
                else:
                    mx, my = point
                    sx, sy = shot.to_screen(mx, my)
                    return SearchHit(True, x=sx, y=sy,
                                     what=str(obj.get("what", want))[:200], scrolls=i,
                                     seen=seen)
            note = str(obj.get("seen", ""))[:120]
            if note:
                seen.append(f"screen {i+1}: {note}")

            before = stage.look(hwnd)
            await asyncio.to_thread(t2.wheel, -abs(int(scroll_amount)), hwnd)
            await asyncio.to_thread(stage.settle, before, hwnd)

        return SearchHit(False, scrolls=max_scrolls, seen=seen,
                         why="ran out of scrolls without a genuine match")

    # -- internals -----------------------------------------------------
    def _capture(self, window_only: bool):
        from . import stage
        from .screen import capture
        h = stage.target_window() if window_only else 0
        if not h:
            return capture()
        stage.reveal(h)
        l, t, r, b = stage._rect(h)
        return capture(region=(l, t, max(1, r - l), max(1, b - t)), max_edge=1280)

    async def _ask_text(self, prompt: str) -> str:
        """Text-only question to the fast model — no image, so no vision cost."""
        from ..brain.providers import Message
        out = ""
        async for ch in self.a.router.stream(
                [Message(role="system", content="You reply with JSON only."),
                 Message(role="user", content=prompt)], tools=None, temperature=0.0):
            out += ch.text
        return out

    async def _ask(self, prompt: str, shot) -> str:
        msgs = [Message(role="user", content=prompt, images=[shot.png_b64])]
        out = ""
        async for ch in self.a.router.stream(msgs, tools=None,
                                             need={Capability.VISION}, temperature=0.0):
            out += ch.text
        return out


def _json_object(text: str) -> dict | None:
    t = text.strip()
    fence = re.search(r"```(?:json)?\s*\n([\s\S]*?)\n```", t)
    if fence:
        t = fence.group(1).strip()
    start = t.find("{")
    if start == -1:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(t)):
        c = t[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                try:
                    obj = json.loads(t[start:i + 1])
                    return obj if isinstance(obj, dict) else None
                except json.JSONDecodeError:
                    return None
    return None


def _signature(png_b64: str) -> str:
    """A cheap fingerprint of a screenshot, to notice the page stopped moving.

    Hashing the whole image is too strict -- a blinking cursor or a changing
    clock would defeat it -- so this hashes a coarse sample of the payload,
    which is stable against tiny changes but moves when the page scrolls.
    """
    data = png_b64[::997]            # a sparse, deterministic sample
    return hashlib.sha1(data.encode("ascii", "ignore")).hexdigest()


def point_from(obj: dict, shot) -> tuple[float, float] | None:
    """Turn a model's answer into image-pixel coordinates.

    Models disagree about coordinates, and GUESSING which convention was used
    is how clicks land far from the target: for a 1280px-wide image, a genuine
    pixel answer of 900 is indistinguishable from a normalised 900, and
    rescaling it produces 1152 -- off by a quarter of the screen. So we ask for
    exactly one format (a 0-1000 normalised box, which is Gemini's native
    convention) and accept the alternatives only as clearly-labelled fallbacks.

    Preference order:
      box  [ymin, xmin, ymax, xmax]  normalised 0-1000  -> centre of the box
      x/y  with "normalised": true                      -> scaled
      x/y  plain                                        -> treated as pixels
    """
    box = obj.get("box") or obj.get("bbox") or obj.get("box_2d")
    if isinstance(box, (list, tuple)) and len(box) == 4:
        try:
            ymin, xmin, ymax, xmax = (float(v) for v in box)
        except (TypeError, ValueError):
            box = None
        else:
            cx = (xmin + xmax) / 2.0 / GRID * shot.width
            cy = (ymin + ymax) / 2.0 / GRID * shot.height
            return (max(0.0, min(cx, shot.width - 1)),
                    max(0.0, min(cy, shot.height - 1)))
    try:
        mx, my = float(obj["x"]), float(obj["y"])
    except (KeyError, TypeError, ValueError):
        return None
    if obj.get("normalised") or obj.get("normalized"):
        mx = mx / GRID * shot.width
        my = my / GRID * shot.height
    return (max(0.0, min(mx, shot.width - 1)),
            max(0.0, min(my, shot.height - 1)))
