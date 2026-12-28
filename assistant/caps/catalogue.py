"""Hands every capability to the registry."""
from __future__ import annotations

import ctypes
import importlib
import re
import threading
from contextlib import contextmanager
from pathlib import Path

from .core import CAPS, Bad, fmt

PACKS = ("formulas_maths", "formulas_physics", "formulas_chem_misc", "formulas_money",
         "maths", "science", "text", "words_fun", "dates", "dev", "web_seo",
         "data", "generate", "files", "media", "windows", "study", "startup",
         "symbolic", "formulas_more", "stats", "knowledge", "live", "gitpack", "office",
         "images_more", "trackers", "codegen", "security", "webcheck", "finance_in", "windows_more",
         "games", "home_life", "planning", "video", "textwork",
         "window_control", "filecare", "pdfmore", "winclean", "webkeep", "siteaudit", "mediamore",
         "devmore", "cliptext", "library", "pcwatch", "phonelink", "lifelog")


# Pure calculation or text: seconds at most, so anything longer has run away.
QUICK = {"maths", "science", "text", "words and games", "dates and time", "developer",
         "web and search", "data and spreadsheets", "templates and generators",
         "study and practice", "money and startup planning", "algebra and calculus",
         "statistics and forecasting", "facts and reference", "writing code and config",
         "Indian money", "games and puzzles", "home, travel and health",
         "planning and communication"}
SECONDS = 20
LONGEST = 200_000


class TooLong(BaseException):
    """Raised inside a calculation that has run away."""


@contextmanager
def limit(seconds: float):
    """Stop this thread's work after so long. A thread cannot be killed, but an
    exception can be planted in it, which ends any Python loop it is stuck in."""
    if not seconds:
        yield
        return
    me, lock, state = threading.get_ident(), threading.Lock(), {"done": False, "fired": False}

    def fire():
        with lock:
            if not state["done"]:
                state["fired"] = True
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(me), ctypes.py_object(TooLong))
    t = threading.Timer(seconds, fire)
    t.daemon = True
    t.start()
    try:
        yield
    finally:
        with lock:
            state["done"] = True
            if state["fired"]:                 # not raised yet: take it back
                ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(me), None)
        t.cancel()


PYTHONISH = re.compile(r"unpack|iterable argument|isoformat|invalid literal|not in list|math domain|"
                       r"could not convert|update sequence|Sample larger|is out of range|"
                       r"must be nonnegative|expected \d|No escaped|day is out|does not match format")


def unusable(c, e: Exception) -> str:
    """What went wrong, then what the input should look like."""
    why = str(e).strip()
    if "integer string conversion" in why:
        why = "those numbers are too large"
    elif isinstance(e, (KeyError, IndexError, StopIteration, AttributeError, SyntaxError, TypeError)) \
            or not why or PYTHONISH.search(why):
        why = "I could not read that input"
    elif isinstance(e, ZeroDivisionError):
        why = "that divides by zero, or something needed is empty or 0"
    elif isinstance(e, OverflowError):
        why = "those numbers are too large"
    ex = {k: v for k, v in c.ex.items() if k != "_" and not callable(v)}
    shown = ", ".join(f"{k}={str(v)[:120]!r}" for k, v in ex.items())
    return f"{why[:200]}." + (f" It works like this: {shown}" if shown else "")


def load_all() -> dict:
    for p in PACKS:
        importlib.import_module(f"{__package__}.{p}")
    return CAPS


def register_caps(reg, ctx) -> None:
    from ..tools.registry import Tier, Tool, ToolResult
    from .solver import FORMULAS, formula_params

    def wrap(c):
        def run(**kw):
            try:
                with limit(SECONDS if c.group in QUICK else 0):
                    text = fmt(c.fn(**kw))
            except Bad as e:
                return ToolResult(False, str(e))
            except TooLong:
                return ToolResult(False, f"that took over {SECONDS} seconds, so I stopped it. "
                                         "Try smaller numbers or a shorter expression.")
            except OSError as e:
                if e.errno is None and re.search(r"truncated|identify|broken|Invalid data|cannot write mode", str(e)):
                    return ToolResult(False, "that file is damaged or not the kind it says it is")
                raise                          # a file or network fault explains itself
            except Exception as e:
                return ToolResult(False, unusable(c, e))
            if not text.strip():
                return ToolResult(True, "Nothing came out: no match for what was given.")
            if len(text) > LONGEST:
                text = text[:LONGEST] + f"\n... cut here; the whole is {len(text):,} characters"
            return ToolResult(True, text)
        return run

    caps = load_all()
    from . import trackers
    trackers.ROOT = Path(str(ctx.cfg.get("paths.logs"))).parent / "state" / "records"
    for name, c in caps.items():
        if name in reg._tools:
            raise ValueError(f"capability {name!r} has the same name as an existing tool")
        reg.add(Tool(name=name, description=c.about, handler=wrap(c), tier=Tier(c.tier),
                     parameters=formula_params(name) if name in FORMULAS else c.params(),
                     group=c.group))
