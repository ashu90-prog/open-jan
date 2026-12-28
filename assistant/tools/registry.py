"""Tool registry with permission tiers and an approval gate.

Every capability the assistant has is a tool, and every tool declares a risk
tier. The tier, crossed with config `permissions`, decides whether a call runs
silently, asks first, or is refused. That is the whole safety model, and it is
enforced here rather than in each tool, so a new tool cannot forget it.

Tiers
-----
    SAFE      read-only, no side effects          -> always allowed
    WRITE     changes files inside allowed roots  -> permissions.write_files
    EXEC      runs a command / launches an agent  -> permissions.run_commands
    CONTROL   drives the mouse, keyboard, windows -> permissions.control_desktop
    DANGEROUS delete, send, buy, install          -> asks every time, unless the
                                                 owner has switched Auto on

The DANGEROUS tier never becomes "always allow". OpenUltron's rule, and a good
one: approval before delete, send, buy or install, no matter what the settings
say.
"""

from __future__ import annotations

import asyncio
import inspect
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field, replace
from enum import Enum
from typing import Any


class Tier(str, Enum):
    SAFE = "safe"
    WRITE = "write"
    EXEC = "exec"
    INSTANT = "instant"     # one reversible UI action: open, scroll, press, click
    CONTROL = "control"     # a multi-step desktop plan
    DANGEROUS = "dangerous"


# These only write something down. A task from the phone is kept as "waiting" until it is allowed on the laptop.
PHONE_FREE = "permissions.telegram_always"        # set by a button in the window only; kept over a restart
FROM_PHONE = {"schedule_task", "remember", "add_event"}

PERMISSION_KEY = {
    Tier.WRITE: "write_files",
    Tier.EXEC: "run_commands",
    Tier.INSTANT: "instant_desktop",
    Tier.CONTROL: "control_desktop",
}


@dataclass
class ToolResult:
    ok: bool
    content: str = ""
    data: dict[str, Any] = field(default_factory=dict)

    def __str__(self) -> str:
        return self.content


@dataclass
class Tool:
    name: str
    description: str
    parameters: dict[str, Any]
    handler: Callable[..., Any | Awaitable[Any]]
    tier: Tier = Tier.SAFE
    requires: list[str] = field(default_factory=list)   # e.g. ["vision"]
    skill: str = ""         # the plug-in skill that added it, if one did
    group: str = ""         # where it is listed in the Features tab
    job: bool = False       # a whole job done by the model, ranked apart from exact tools

    def schema(self) -> dict:
        return {"type": "function", "function": {
            "name": self.name,
            "description": self.description,
            "parameters": self.parameters,
        }}


def _check_arguments(tool: "Tool", args: dict[str, Any]) -> str:
    """Say plainly what is wrong with a call, or "" if nothing is.

    Every tool declares its parameters, but nothing used to check a call
    against them. A missing argument reached the handler and came back as a
    raw Python TypeError -- "register_extras.<locals>.arrange_window() missing
    1 required positional argument: 'window'" -- which names an internal
    closure, says nothing about what to pass instead, and costs a whole model
    round trip to recover from. Checking here turns that into an instruction.
    """
    params = tool.parameters or {}
    props = params.get("properties") or {}
    required = params.get("required") or []

    missing = [r for r in required
               if r not in args or args[r] is None
               or (isinstance(args[r], str) and not args[r].strip())]
    if missing and "_raw" in args:
        return (f"This call of {tool.name} did not arrive: its arguments were not valid JSON, or broke off at the length limit. "
                "Call it again, shorter: split long code or text into several calls.")
    if missing:
        need = ", ".join(
            f"{m} ({(props.get(m) or {}).get('type', 'value')})" for m in missing)
        got = ", ".join(sorted(args)) if args else "nothing"
        return (f"{tool.name} needs {need}. It was given: {got}. "
                f"Call it again with the missing value.")

    unknown = [k for k in args if k not in props]
    if unknown and props:
        return (f"{tool.name} has no parameter "
                f"{', '.join(repr(u) for u in unknown)}. "
                f"It takes: {', '.join(sorted(props)) or 'nothing'}.")

    # Types, where getting them wrong would fail inside the handler anyway.
    for key, value in args.items():
        want = (props.get(key) or {}).get("type")
        if want == "array" and not isinstance(value, (list, tuple)):
            return (f"{tool.name}: {key} has to be a list, not "
                    f"{type(value).__name__}.")
        if want == "object" and not isinstance(value, dict):
            return (f"{tool.name}: {key} has to be an object, not "
                    f"{type(value).__name__}.")
    return ""


class Denied(Exception):
    pass


class Registry:
    def __init__(self, cfg, bus=None, approver: Callable[[Tool, dict], Awaitable[bool]] | None = None):
        self.cfg = cfg
        self.bus = bus
        self.approver = approver
        self._tools: dict[str, Tool] = {}
        self._session_grants: set[str] = set()   # tool names approved for this session
        self.stats: dict[str, int] = {}

    # -- registration --------------------------------------------------
    undo = None             # set by the kernel: keeps a copy before a file changes

    def add(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def tool(self, name: str, description: str, parameters: dict,
             tier: Tier = Tier.SAFE, requires: list[str] | None = None):
        def deco(fn):
            self.add(Tool(name=name, description=description, parameters=parameters,
                          handler=fn, tier=tier, requires=requires or []))
            return fn
        return deco

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def names(self) -> list[str]:
        return sorted(self._tools)

    def schemas(self, allow: set[str] | None = None) -> list[dict]:
        return [t.schema() for n, t in sorted(self._tools.items())
                if allow is None or n in allow]

    # -- permission ------------------------------------------------------
    def _policy(self, tool: Tool) -> str:
        """Return 'allow' | 'ask' | 'deny'."""
        if tool.tier is Tier.DANGEROUS:
            return "ask"            # never downgradable
        if tool.tier is Tier.SAFE:
            return "allow" if self.cfg.get("permissions.read_files", True) else "deny"
        key = PERMISSION_KEY.get(tool.tier)
        val = self.cfg.get(f"permissions.{key}", "ask") if key else "ask"
        if val is True:
            return "allow"
        if val is False:
            return "deny"
        return "ask"

    async def _authorise(self, tool: Tool, args: dict) -> None:
        # Auto-approve: the owner has explicitly said "stop asking". It covers
        # every tier, dangerous included, because half-measures here just make
        # the button confusing. Every bypass is announced on the event stream
        # so the window still SHOWS what was allowed without being asked.
        from ..kernel.bus import FROM
        if FROM.get() == "telegram" and tool.tier is not Tier.SAFE and (tool.name not in FROM_PHONE or self.cfg.get(PHONE_FREE, False) is True):
            # Whoever holds the phone is not at the laptop: neither Auto nor an earlier yes counts for them,
            # only the switch for Telegram itself, which the owner sets in Jan's window.
            if self._policy(tool) == "deny":
                raise Denied(f"`{tool.name}` is switched off in the settings.")
            if self.cfg.get(PHONE_FREE, False) is True:
                if self.bus is not None and tool.tier in (Tier.DANGEROUS, Tier.EXEC):
                    from ..kernel.events import EventType
                    self.bus.emit(EventType.APPROVAL_RESULT, approved=True, auto=True, text=f"allowed from Telegram: {tool.name} [{tool.tier.value}]")
                return
            if self.approver is None or not await self.approver(replace(tool, description="ASKED FROM TELEGRAM. " + tool.description), args):
                raise Denied(f"`{tool.name}` was asked from the phone and got no yes on the laptop. Do not try another way. Tell the owner it waits for a yes in Jan's window on the laptop, and to ask again when they are there.")
            return
        if self.cfg.get("permissions.auto_approve"):
            if self.bus is not None and tool.tier in (Tier.DANGEROUS, Tier.EXEC):
                from ..kernel.events import EventType
                self.bus.emit(EventType.APPROVAL_RESULT, approved=True, auto=True,
                              text=f"auto-approved {tool.name} [{tool.tier.value}]")
            return
        policy = self._policy(tool)
        if policy == "allow":
            return
        if policy == "deny":
            raise Denied(f"`{tool.name}` is switched off in config "
                         f"(permissions.{PERMISSION_KEY.get(tool.tier, tool.tier.value)}).")
        if tool.tier is not Tier.DANGEROUS and tool.name in self._session_grants:
            return
        if self.approver is None:
            raise Denied(f"`{tool.name}` needs approval but nothing can ask right now.")
        ok = await self.approver(tool, args)
        if not ok:
            raise Denied(f"The owner did not allow `{tool.name}` now. That is their decision: do not try to get the same done another way. "
                         "Go on with what needs no permission, and say what is waiting for their yes.")

    def grant_for_session(self, name: str) -> None:
        self._session_grants.add(name)

    # -- invocation --------------------------------------------------------
    async def call(self, name: str, args: dict[str, Any]) -> ToolResult:
        tool = self._tools.get(name)
        if tool is None:
            # Listing all of them was ~4 KB of context for one typo. A few
            # near matches is what the caller actually needs.
            import difflib
            close = difflib.get_close_matches(name, self.names(), n=5, cutoff=0.5)
            if not close:
                lowered = name.lower()
                close = [n for n in self.names()
                         if lowered in n or n in lowered][:5]
            hint = (f" Closest: {', '.join(close)}." if close else
                    " Use search_tools to find the right one.")
            return ToolResult(False, f"No such tool: {name}.{hint} "
                                     f"({len(self._tools)} tools available.)")
        args = dict(args or {})
        # Validate BEFORE asking: approving a call that then fails for a
        # missing argument wastes the owner's attention on nothing.
        bad = _check_arguments(tool, args)
        if bad:
            return ToolResult(False, bad)
        from . import guard
        why = guard.check(self.cfg, name, tool.tier.value, args)
        if why:
            return ToolResult(False, why)
        tier = guard.escalate(name, tool.tier.value, args)
        judged = tool if tier == tool.tier.value else replace(tool, tier=Tier(tier))
        try:
            await self._authorise(judged, args)
        except Denied as d:
            return ToolResult(False, str(d))

        self.stats[name] = self.stats.get(name, 0) + 1
        if self.undo is not None and name != "undo_change":
            changed = guard.writes(name, tier, args)
            if changed:
                await asyncio.to_thread(self.undo.before, name, changed)
        from ..brain.scrub import hide
        started = time.time()
        try:
            sig = inspect.signature(tool.handler)
            takes_any = any(p.kind is p.VAR_KEYWORD for p in sig.parameters.values())
            kwargs = {k: v for k, v in args.items() if takes_any or k in sig.parameters}
            if inspect.iscoroutinefunction(tool.handler):
                res = await tool.handler(**kwargs)
            else:
                # A synchronous handler called straight from here would run ON
                # the event loop, and many of them shell out to PowerShell for
                # seconds at a time. That froze everything else: the window
                # stopped repainting, the event bus stalled, voice went deaf,
                # and read-only tools gathered for concurrency ran one after
                # another anyway. Handing it to a worker thread costs a few
                # hundred microseconds and keeps the loop free.
                res = await asyncio.to_thread(lambda: tool.handler(**kwargs))
                if inspect.isawaitable(res):
                    res = await res
        except asyncio.CancelledError:
            raise
        except Exception as e:
            return ToolResult(False, hide(f"{type(e).__name__}: {e}"))

        if isinstance(res, ToolResult):
            res.data.setdefault("ms", int((time.time() - started) * 1000))
            if isinstance(res.content, str):
                res.content = hide(res.content)
            return res
        return ToolResult(True, hide(str(res)), {"ms": int((time.time() - started) * 1000)})
