"""The capability catalogue: many small exact abilities, each with its own proof.

A capability is a plain function plus an example whose answer is known. The
parameters shown to the model come from the function's own signature, so they
cannot drift from the code, and `check_all()` runs every example. Nothing gets
in here without one.
"""
from __future__ import annotations

import inspect
import re
import threading
from dataclasses import dataclass
from typing import Any, Callable

TYPES = {float: "number", int: "integer", str: "string", bool: "boolean", list: "array",
         dict: "object"}
TYPES.update({k.__name__: v for k, v in list(TYPES.items())})


@dataclass(slots=True)
class Cap:
    name: str
    about: str
    fn: Callable[..., Any]
    ex: dict
    want: Any                 # substring | number | callable(result)->bool
    group: str
    tier: str = "safe"

    def params(self) -> dict:
        props, need = {}, []
        for k, p in inspect.signature(self.fn).parameters.items():
            if k == "_":                   # only there so an example can set the scene
                continue
            t = TYPES.get(p.annotation, "string")
            props[k] = {"type": t, "items": {"type": "string"}} if t == "array" else {"type": t}
            if p.default is p.empty:
                need.append(k)
        return {"type": "object", "properties": props, "required": need}


CAPS: dict[str, Cap] = {}
TRIAL = threading.local()     # .on while an example runs, so it never touches real records
_group = "general"


def group(name: str) -> None:
    global _group
    _group = name


def cap(about: str, want: Any, /, _tier: str = "safe", _name: str = "", **ex):
    """Register a function: what it does, what the example must give, the example."""
    def deco(fn):
        n = _name or fn.__name__.strip("_")
        if n in CAPS:
            raise ValueError(f"capability {n!r} is defined twice")
        CAPS[n] = Cap(n, about, fn, ex, want, _group, _tier)
        return fn
    return deco


class Bad(ValueError):
    """The input cannot be used; the message says why, for the person asking."""


def num(v) -> str:
    from .safe_eval import show
    return show(v)


def nums(text) -> list[float]:
    if isinstance(text, (list, tuple)):
        return [float(x) for x in text]
    got = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?",
                                        str(text).replace(",", " "))]
    if not got:
        raise Bad("there are no numbers in that")
    return got


def lines(text: str) -> list[str]:
    return [ln.rstrip() for ln in str(text).splitlines()]


def items(text) -> list[str]:
    if isinstance(text, (list, tuple)):
        return [str(x) for x in text]
    sep = "\n" if "\n" in str(text).strip() else ","
    return [x.strip() for x in str(text).split(sep) if x.strip()]


def fmt(v) -> str:
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, (int, float)):
        return num(v)
    if isinstance(v, dict):
        w = max((len(str(k)) for k in v), default=0)
        return "\n".join(f"{str(k).ljust(w)}  {fmt(x)}" for k, x in v.items())
    if isinstance(v, (list, tuple)):
        return "\n".join(fmt(x) for x in v) if any(
            isinstance(x, (dict, list, tuple)) or len(str(x)) > 24 for x in v) \
            else ", ".join(fmt(x) for x in v)
    return str(v)


def passes(c: Cap, got: Any) -> bool:
    w = c.want
    if callable(w):
        return bool(w(got))
    if isinstance(w, bool):
        return got is w
    if isinstance(w, (int, float)):
        return isinstance(got, (int, float)) and abs(got - w) <= max(1e-9, abs(w) * 1e-3)
    return str(w) in fmt(got)


ONLINE = {"live information", "website checks"}      # need the internet: checked apart


def check_all(names=None, skip=()) -> list[str]:
    """Run every example. Returns what failed, with what it gave instead."""
    bad = []
    for n, c in list(CAPS.items()):
        if (names and n not in names) or c.group in skip:
            continue
        if c.want is None:                 # would publish or download; never run as a check
            continue
        TRIAL.on = True
        try:
            got = c.fn(**{k: v() if callable(v) else v for k, v in c.ex.items()})
            if not passes(c, got):
                bad.append(f"{n}: wanted {c.want!r}, got {fmt(got)[:120]!r}")
        except Exception as e:
            bad.append(f"{n}: {type(e).__name__}: {e}")
        finally:
            TRIAL.on = False
    return bad
