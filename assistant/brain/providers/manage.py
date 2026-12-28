"""What the Models tab shows and does. Keys go in, and never come back out."""
from __future__ import annotations

import asyncio
import os
import time

from ...kernel.config import save_key
from .catalog import FREE, Free
from .base import Message, ProviderError

PROBE = [{"type": "function", "function": {"name": "set_timer", "description": "Start a timer",
          "parameters": {"type": "object", "properties": {"minutes": {"type": "number"}}, "required": ["minutes"]}}}]


def ready(f: Free) -> bool:
    return (not f.key or bool(os.getenv(f.key))) and (not f.account or bool(os.getenv(f.account)))


def listing(cfg, router) -> list[dict]:
    off, on, now = set(cfg.get("brain.free_off") or []), set(cfg.get("brain.free_on") or []), time.time()
    rows = []
    for f in FREE.values():
        use = ready(f) and f.id not in off and (not f.logs or f.id in on)
        rest = sum(router.failures.get(f"{f.id}:{m}", 0) > now for m in f.models)
        rows.append({"id": f.id, "name": f.name, "limits": f.limits, "note": f.note, "logs": f.logs,
                     "needs_key": bool(f.key), "needs_account": bool(f.account), "ready": ready(f), "on": use,
                     "signup": f.signup, "models": list(f.models), "resting": rest,
                     "in_use": router.last_used.startswith(f.id + ":")})
    return rows


def rebuild(a) -> None:
    from ..router import routes_from_config
    first, rest = routes_from_config(a.cfg)
    a.router.routes = [first, *rest]
    a.router._cache.clear()
    a.router.failures.clear()


def switch(a, pid: str, on: bool) -> str:
    f = FREE.get(pid)
    if f is None:
        raise ValueError(f"no provider called {pid!r}")
    if on and not ready(f):
        raise ValueError(f"{f.name} needs its key first")
    offs, ons = set(a.cfg.get("brain.free_off") or []), set(a.cfg.get("brain.free_on") or [])
    (offs.discard if on else offs.add)(pid)
    (ons.add if on and f.logs else ons.discard)(pid)
    a.cfg.set("brain.free_off", sorted(offs), persist=True)
    a.cfg.set("brain.free_on", sorted(ons), persist=True)
    rebuild(a)
    return f"{f.name} is {'on' if on else 'off'}"


def set_key(a, pid: str, key: str, account: str = "") -> str:
    f = FREE.get(pid)
    if f is None or not f.key:
        raise ValueError("that provider does not take a key")
    key, account = key.strip(), account.strip()
    if key and (len(key) < 8 or " " in key):
        raise ValueError("that does not look like a key")
    if key and f.account and not (account or os.getenv(f.account)):
        raise ValueError("the account ID is needed too")
    save_key(a.cfg.as_dict(), f.key, key)
    if f.account and (account or not key):
        save_key(a.cfg.as_dict(), f.account, account)
    rebuild(a)
    return f"{f.name}: key {'saved' if key else 'removed'}"


async def test(pid: str) -> dict:
    """Ask each model for one tool call. The only proof that Jan can work through it."""
    from . import build
    f = FREE[pid]
    if not ready(f):
        return {"ok": False, "text": f"{f.name} needs its key first"}

    async def one(m: str) -> tuple[bool, str]:
        t = time.time()
        try:
            text, calls = await asyncio.wait_for(build(f.id, m).complete(
                [Message("system", "You control a PC. Use the tools."), Message("user", "set a 12 minute timer")],
                PROBE, max_tokens=400), 40)
            took = f"{time.time() - t:.1f} s"
            if calls and calls[0].arguments.get("minutes") in (12, 12.0, "12"):
                return True, f"{m}: works, {took}"
            return bool(text), f"{m}: talks but did not use the tool, {took}"
        except ProviderError as e:
            why = {401: "the key was refused", 402: "it wants payment", 403: "the key has no access", 404: "model no longer there",
                   429: "limit reached for now"}.get(e.status, str(e)[:120])
            return False, f"{m}: {why}"
        except asyncio.TimeoutError:
            return False, f"{m}: no answer in 40 s"

    got = await asyncio.gather(*(one(m) for m in f.models))
    good = sum(g for g, _ in got)
    return {"ok": bool(good), "text": f"{good} of {len(got)} models answered\n" + "\n".join(t for _g, t in got)}
