"""Model router: capability gating, ordered fallback, and the scrub boundary.

Responsibilities the providers deliberately do not have:

* **Fallback chain.** Primary dies (429, 500, network, a vendor returning an
  empty body) -> try the next entry. The owner has been bitten by exactly this:
  a provider answering 400 to every request for a minute, with no backup, left
  the user with no model at all. So the chain is first-class, not an afterthought.
* **Capability gating.** A model that cannot call tools never gets a tool list;
  a model without vision never gets a screenshot. The feature degrades instead
  of erroring mid-task (Roamies' Lite mode).
* **Scrubbing.** Every outbound message passes through scrub() unless the
  provider is local (ollama / 127.0.0.1), where redacting is pointless noise.
"""

from __future__ import annotations

import asyncio
import contextlib
import time
from collections.abc import AsyncIterator
from dataclasses import dataclass

from . import text_tools
from .providers import (Capability, Chunk, Message, Provider, ProviderError,
                        build)
from .scrub import scrub


@dataclass
class Route:
    provider: str
    model: str
    base_url: str = ""
    api_key: str = ""


class Router:
    def __init__(self, primary: Route, fallbacks: list[Route] | None = None,
                 vision_model: str = "", on_event=None, hedge_s: float = 6.0):
        self.routes = [primary] + list(fallbacks or [])
        self.vision_model = vision_model
        self.hedge_s = max(1.0, float(hedge_s or 6.0))
        self._on_event = on_event
        self._cache: dict[str, Provider] = {}
        self.last_used: str = ""
        self.failures: dict[str, float] = {}   # route key -> cooldown-until
        self._empty: dict[str, tuple[int, float]] = {}   # route key -> (how often its quota was used up in a row, when last)

    # -- providers -----------------------------------------------------
    def _key(self, r: Route) -> str:
        return f"{r.provider}:{r.model}"

    def _provider(self, r: Route) -> Provider:
        k = self._key(r)
        if k not in self._cache:
            self._cache[k] = build(r.provider, r.model, base_url=r.base_url, api_key=r.api_key)
        return self._cache[k]

    def available(self) -> list[Provider]:
        out = []
        now = time.time()
        for r in self.routes:
            if self.failures.get(self._key(r), 0) > now:
                continue
            try:
                p = self._provider(r)
            except ProviderError:
                continue
            if p.configured:
                out.append(p)
        return out

    def capabilities(self) -> set[Capability]:
        """Everything the chain can do between them, not just the primary.

        The primary here is a free text model with no vision, while a fallback
        (claude-cli) can see. Reporting only the primary's capabilities made the
        whole vision tier declare itself unavailable even though the router
        would happily have routed an image to the provider that handles it.
        """
        caps: set[Capability] = set()
        for p in self.available():
            caps |= set(p.capabilities)
        return caps

    def can(self, cap: Capability) -> bool:
        return any(cap in p.capabilities for p in self.available())

    def provider_for(self, cap: Capability):
        """The first available provider that has a capability, or None."""
        for p in self.available():
            if cap in p.capabilities:
                return p
        return None

    def _emit(self, kind: str, **data) -> None:
        if self._on_event:
            self._on_event(kind, data)

    # -- the call ------------------------------------------------------
    async def stream(self, messages: list[Message], tools: list[dict] | None = None,
                     need: set[Capability] | None = None, **kw) -> AsyncIterator[Chunk]:
        need = need or set()
        candidates = self.available()
        if not candidates:
            raise ProviderError(
                "No model provider is configured. Run `assistant setup` to pick one.",
                retryable=False)

        # Prefer a provider that satisfies the requested capabilities, but never
        # refuse outright: a weaker model with fewer tools beats no answer.
        #
        # Tool support outranks everything else when tools were offered. An
        # agent loop that lands on a provider which cannot call tools stalls
        # mid-task and announces it is "text-only", which is worse than losing
        # an image it could not have used anyway.
        def score(p: Provider) -> tuple:
            can_tools = bool(tools) and Capability.TOOLS in p.capabilities
            # A gateway cannot say whether the model behind it sees; the chosen vision model does.
            eyes = Capability.VISION in need and p.model == self.vision_model
            return (-int(can_tools), -int(eyes), -len(need & p.capabilities))

        ranked = sorted(candidates, key=score)
        # Half way through a job, stay with whoever started it: another model
        # may not accept the first one's tool calls in the history.
        if messages and messages[-1].role == "tool" and self.last_used:
            ranked.sort(key=lambda p: f"{p.id}:{p.model}" != self.last_used)
        errors: list[str] = []
        async for ch in self._race(ranked, messages, tools, errors, kw):
            yield ch
        if errors and errors[-1] is not None:
            raise ProviderError("every provider failed:\n  - " + "\n  - ".join(errors), retryable=False)

    async def _race(self, ranked: list[Provider], messages, tools, errors: list, kw) -> AsyncIterator[Chunk]:
        """Ask in order. One that has said nothing for `hedge_s` keeps running
        while the next is asked too, and the first to speak wins. Ends with
        errors[-1] = None on success."""
        size = sum(len(m.content or "") for m in messages) + sum(len(str(t)) for t in tools or [])
        fits = [p for p in ranked if not getattr(p, "max_chars", 0) or size <= p.max_chars]
        waiting = fits or list(ranked)
        waited: set[str] = set()
        live: dict[asyncio.Task, tuple[Provider, AsyncIterator[Chunk]]] = {}
        try:
            while waiting or live:
                if waiting and (not live or len(live) < 3):
                    prov = waiting.pop(0)
                    it = self._one(prov, messages, tools, kw)
                    live[asyncio.ensure_future(it.__anext__())] = (prov, it)
                done, _ = await asyncio.wait(live, timeout=self.hedge_s if waiting and len(live) < 3 else None,
                                             return_when=asyncio.FIRST_COMPLETED)
                for task in done:
                    prov, it = live.pop(task)
                    try:
                        first = task.result()
                    except (ProviderError, StopAsyncIteration) as e:
                        pause = getattr(e, "wait", 0) or 0
                        key = f"{prov.id}:{prov.model}"
                        if 0 < pause <= WORTH_WAITING and key not in waited and not live \
                                and not any(_quick(p) for p in waiting):
                            # Only slow helpers are left. A free limit that opens again in a
                            # few seconds is the faster way to an answer.
                            waited.add(key)
                            self._emit("status", text=f"{prov.id} is at its free limit; going on in {pause:.0f} s")
                            await asyncio.sleep(pause + 0.5)
                            waiting.insert(0, prov)
                            continue
                        self._failed(prov, e if isinstance(e, ProviderError)
                                     else ProviderError(f"{prov.id} returned an empty response"), errors)
                        continue
                    for t in live:                    # the others are no longer needed
                        t.cancel()
                    self.last_used = f"{prov.id}:{prov.model}"
                    said = first.text or ""
                    yield first
                    try:
                        async for ch in it:
                            said += ch.text or ""
                            yield ch
                    except ProviderError as e:
                        # Words are already on screen, so starting again would repeat them.
                        if not said:
                            self._failed(prov, e, errors)
                            return
                        self._emit("status", text="The line was cut; going on from the last word")
                        async for ch in self._go_on(prov, ranked, messages, tools, said, kw):
                            yield ch
                    errors.append(None)
                    return
        finally:
            for t, (_p, it) in live.items():
                t.cancel()
            for t, (_p, it) in list(live.items()):
                with contextlib.suppress(BaseException):
                    await t
                with contextlib.suppress(BaseException):
                    await it.aclose()

    async def _go_on(self, prov: Provider, ranked: list[Provider], messages, tools, said: str, kw) -> AsyncIterator[Chunk]:
        """An answer broke off after some words. Ask for the rest only: the same
        helper first (the AI switch may have moved it to the backup by now), then the others."""
        for p in [prov, prov, *[x for x in ranked if x is not prov]]:
            more = [*messages, Message(role="assistant", content=said), Message(role="user", content=GO_ON)]
            held, open_ = "", False
            try:
                async for ch in self._one(p, more, tools, kw):
                    if ch.text and not open_:
                        held += ch.text
                        if len(held) < 60:
                            continue
                        ch, open_ = Chunk(text=_without_repeat(said, held)), True
                    elif not open_ and held and (ch.tool_call or ch.done):
                        yield Chunk(text=_without_repeat(said, held))
                        said, held, open_ = said + held, "", True
                    said += ch.text or ""
                    yield ch
                if held and not open_:
                    yield Chunk(text=_without_repeat(said, held))
                self.last_used = f"{p.id}:{p.model}"
                return
            except ProviderError as e:
                self._emit("error", text=f"{p.id} ({p.model}) could not go on: {e}")
                await asyncio.sleep(1)
        yield Chunk(text="\n\n(The connection dropped here. Ask me to go on.)")

    def _failed(self, prov: Provider, e: ProviderError, errors: list) -> None:
        errors.append(str(e))
        self._emit("error", text=f"{prov.id} ({prov.model}) failed: {e}")
        key = f"{prov.id}:{prov.model}"
        if e.retryable:
            used_up = "exceeded your current quota" in str(e) or "PerDay" in str(e)       # asking again each minute only costs time
            rest = min(e.wait, 86400) or 60           # let a limit or an outage pass
            if used_up:                               # the server names a few seconds even when the whole day is used up
                n, last = self._empty.get(key, (0, 0.0))
                n = n + 1 if time.time() - last < 3600 else 1
                self._empty[key] = (n, time.time())
                rest = max(rest, 900 if "PerDay" in str(e) else min(1800, 120 * 3 ** (n - 1)))
            self.failures[key] = time.time() + rest
        elif e.status in (401, 402, 403, 404, 410):
            self.failures[key] = time.time() + 900    # a wrong key or a removed model will not heal in a minute

    async def _one(self, prov: Provider, messages, tools, kw) -> AsyncIterator[Chunk]:
        """One provider's answer, from its first real piece onwards."""
        use_tools = tools if prov.supports(Capability.TOOLS) else None
        text_mode = bool(tools) and use_tools is None
        if text_mode:
            # No native function calling: describe the tools in the prompt
            # and parse a fenced block back out. Strictly a fallback.
            self._emit("status", text=f"{prov.id} has no native tool API - using the text protocol")
        msgs = messages
        if not prov.supports(Capability.VISION):
            msgs = [Message(**{**m.__dict__, "images": []}) for m in messages]
        msgs = self._scrub(msgs, prov)
        if text_mode:
            msgs = _with_tool_instructions(msgs, tools or [])
        got, buffer, early = False, "", []
        async for ch in prov.stream(msgs, use_tools, **kw):
            if text_mode and ch.text:
                # Buffer: a half-streamed fenced block must not reach
                # the UI as visible text.
                buffer += ch.text
                continue
            if not got and not (ch.text or ch.tool_call):
                early.append(ch)                      # usage and the like are not an answer yet
                continue
            if not got:
                got = True
                yield ch
                for x in early:
                    yield x
                continue
            yield ch
        if text_mode:
            prose, calls = text_tools.parse(buffer)
            if prose:
                yield Chunk(text=prose)
            for call in calls:
                yield Chunk(tool_call=call)
            got = got or bool(prose or calls)
        if not got:
            raise ProviderError(f"{prov.id} returned an empty response")

    def _scrub(self, messages: list[Message], prov: Provider) -> list[Message]:
        if _is_local(prov):
            return messages
        out: list[Message] = []
        kinds: list[str] = []
        for m in messages:
            text, found = scrub(m.content)
            kinds += found
            out.append(Message(role=m.role, content=text, name=m.name,
                               tool_call_id=m.tool_call_id, tool_calls=m.tool_calls,
                               images=m.images))
        if kinds:
            self._emit("status", text=f"redacted before sending: {', '.join(sorted(set(kinds)))}")
        return out


def _with_tool_instructions(messages: list[Message], tools: list[dict]) -> list[Message]:
    """Append the text-protocol tool list to the system message."""
    if not tools:
        return messages
    block = text_tools.render_instructions(tools)
    out = list(messages)
    for i, m in enumerate(out):
        if m.role == "system":
            out[i] = Message(role="system", content=m.content + block)
            return out
    return [Message(role="system", content=block.strip())] + out


WORTH_WAITING = 25.0
GO_ON = ("Your answer above was cut off by a lost connection. Go on from exactly where it stops, in the same "
         "language and form. Do not repeat anything, do not greet, do not mention the interruption. If you were "
         "about to use a tool, use it now.")


def _without_repeat(said: str, more: str) -> str:
    """Drop the words a helper says again when it goes on from a cut answer."""
    for n in range(min(len(said), len(more), 400), 7, -1):
        if said.endswith(more[:n]):
            return more[n:]
    return more


def _quick(prov: Provider) -> bool:
    """A direct service that can call tools, not a command-line helper."""
    return Capability.TOOLS in prov.capabilities and not prov.id.endswith("-cli")


def _is_local(prov: Provider) -> bool:
    base = (prov.base_url or "").lower()
    # CLI providers run on this machine, but they are signed in to a remote
    # service, so their traffic still leaves: they are NOT local for scrubbing.
    # A gateway on this PC (9Router) passes everything on to an online service too.
    return prov.id == "ollama" or (":11434" in base and ("127.0.0.1" in base or "localhost" in base))


def routes_from_config(cfg) -> tuple[Route, list[Route]]:
    primary = Route(provider=str(cfg.get("brain.provider", "")),
                    model=str(cfg.get("brain.model", "")),
                    base_url=str(cfg.get("brain.base_url", "") or ""))
    fallbacks = [Route(provider=str(f.get("provider", "")), model=str(f.get("model", "")),
                       base_url=str(f.get("base_url", "") or ""))
                 for f in (cfg.get("brain.fallbacks") or [])]
    if cfg.get("brain.free_models", True):
        # After the direct APIs, before local gateways and signed-in CLIs, which are slower.
        from .providers.catalog import routes
        have = {(r.provider, r.model) for r in [primary, *fallbacks]}
        at = next((i for i, r in enumerate(fallbacks) if r.provider == "custom" or r.provider.endswith("-cli")),
                  len(fallbacks))
        fallbacks[at:at] = [Route(provider=p, model=m) for p, m, _v in routes(cfg) if (p, m) not in have]
    return primary, fallbacks
