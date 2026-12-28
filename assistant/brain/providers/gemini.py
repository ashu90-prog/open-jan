"""Google Gemini generateContent (streaming)."""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator

from .base import Capability, Chunk, Message, Provider, ProviderError, ToolCall


class _Retry(Exception):
    """Internal: a transient status worth retrying on this same provider."""


def _limit_wait(status: int, body: str) -> float:
    """How long to stay away after "too many requests". Asking again at once only uses up more
    of the free allowance, so the server's own answer is followed."""
    if status != 429:
        return 0.0
    if "PerDay" in body:
        return 3600.0                                # used up for today; look again each hour
    m = re.search(r'"retryDelay":\s*"([\d.]+)s"', body) or re.search(r"retry in ([\d.]+)s", body)
    return float(m[1]) if m else 15.0


class Gemini(Provider):
    """Google Gemini.

    One sharp edge: when a conversation containing a `functionCall` is replayed,
    Gemini requires that part to carry back the `thoughtSignature` it issued.
    Omit it and every follow-up turn fails with HTTP 400 ("Function call is
    missing a thought_signature"), which in practice means the FIRST tool call
    works and the model can never see its result -- the whole agent loop
    collapses to a fallback provider. So signatures are captured as they stream
    in and replayed by tool-call id.
    """

    id = "gemini"
    env_key = "GEMINI_API_KEY"
    default_base = "https://generativelanguage.googleapis.com/v1beta"
    capabilities = {Capability.TOOLS, Capability.VISION, Capability.STREAMING,
                    Capability.LONG_CONTEXT}

    def __init__(self, model: str, base_url: str = "", api_key: str = "", **opts):
        super().__init__(model, base_url, api_key, **opts)
        # call id -> thoughtSignature, so a replayed functionCall is accepted.
        self._signatures: dict[str, str] = {}

    def _client(self):
        """One connection kept open between calls; a new one costs a handshake each time."""
        import asyncio
        import httpx
        loop = asyncio.get_running_loop()
        kept = getattr(self, "_kept", None)
        if kept is None or kept[0] is not loop or kept[1].is_closed:
            kept = self._kept = (loop, httpx.AsyncClient(
                timeout=httpx.Timeout(120.0, connect=15.0),
                limits=httpx.Limits(max_keepalive_connections=2, keepalive_expiry=90)))
        return kept[1]

    async def stream(self, messages: list[Message], tools: list[dict] | None = None,
                     **kw) -> AsyncIterator[Chunk]:
        import httpx

        system = "\n\n".join(m.content for m in messages if m.role == "system")
        contents: list[dict] = []
        for m in messages:
            if m.role == "system":
                continue
            if m.role == "tool":
                # A functionResponse is only valid against a functionCall we
                # actually sent. When the call was degraded to text above, this
                # must degrade too or Gemini rejects the dangling response.
                name = m.name or "tool"
                if self._signatures.get(str(m.tool_call_id or "")) or \
                        self._signatures.get(str(name)):
                    contents.append({"role": "user", "parts": [{"functionResponse": {
                        "name": name, "response": {"result": m.content}}}]})
                else:
                    contents.append({"role": "user", "parts": [
                        {"text": f"[result of {name}]: {m.content[:4000]}"}]})
                continue
            parts: list[dict] = []
            if m.content:
                parts.append({"text": m.content})
            for b64 in m.images:
                parts.append({"inlineData": {"mimeType": "image/png", "data": b64}})
            for tc in m.tool_calls:
                fn = tc.get("function", {})
                try:
                    args = json.loads(fn.get("arguments") or "{}")
                except json.JSONDecodeError:
                    args = {}
                sig = (self._signatures.get(str(tc.get("id") or ""))
                       or self._signatures.get(str(fn.get("name") or "")))
                if sig:
                    parts.append({"functionCall": {"name": fn.get("name"), "args": args},
                                  "thoughtSignature": sig})
                else:
                    # No signature to replay -- this call came from a DIFFERENT
                    # provider (a fallback answered the previous round), or from
                    # the text protocol. Sending the functionCall anyway is a
                    # guaranteed HTTP 400, which then cascades the whole chain:
                    # it accounted for every one of the 12 gemini-400s in the
                    # event log. Describing the call as plain text keeps the
                    # conversation intact and costs only a little fidelity.
                    parts.append({"text": f"[called {fn.get('name')} with "
                                          f"{json.dumps(args)[:300]}]"})
            contents.append({"role": "model" if m.role == "assistant" else "user",
                             "parts": parts or [{"text": ""}]})

        payload: dict = {"contents": contents,
                         "generationConfig": {"temperature": kw.get("temperature", 0.2)}}
        if kw.get("max_tokens"):
            payload["generationConfig"]["maxOutputTokens"] = kw["max_tokens"]
        if system:
            payload["systemInstruction"] = {"parts": [{"text": system}]}
        if tools:
            payload["tools"] = [{"functionDeclarations": [{
                "name": t["function"]["name"],
                "description": t["function"].get("description", ""),
                "parameters": t["function"].get("parameters", {"type": "object"}),
            } for t in tools]}]

        url = f"{self.base_url}/models/{self.model}:streamGenerateContent?alt=sse"

        # Gemini returns a transient 503 "experiencing high demand" under load.
        # Falling straight through to a slower provider for a blip that clears
        # in a second is the wrong trade, so retry briefly here first.
        attempt = 0
        while True:
            attempt += 1
            try:
                client = self._client()
                # The key goes in a header: in the address it ends up in error text.
                async with client.stream("POST", url, json=payload,
                                         headers={"x-goog-api-key": self.api_key}) as r:
                    if r.status_code == 503 and attempt <= 3:
                        await r.aread()
                        import asyncio as _a
                        await _a.sleep(0.8 * attempt)
                        raise _Retry()
                    if r.status_code >= 400:
                        full = (await r.aread()).decode("utf-8", "replace")
                        body = full[:400]
                        raise ProviderError(f"gemini HTTP {r.status_code}: {body}",
                                            retryable=r.status_code in (429, 500, 503),
                                            status=r.status_code,
                                            wait=_limit_wait(r.status_code, full))
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        try:
                            obj = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            continue
                        for cand in obj.get("candidates", []):
                            for part in (cand.get("content") or {}).get("parts", []):
                                if "text" in part:
                                    yield Chunk(text=part["text"])
                                if "functionCall" in part:
                                    fc = part["functionCall"]
                                    name = fc.get("name", "")
                                    call_id = fc.get("id") or name or "call"
                                    sig = part.get("thoughtSignature")
                                    if sig:
                                        # Remember it under every key the
                                        # kernel might hand back, or the
                                        # replay fails with HTTP 400.
                                        self._signatures[str(call_id)] = sig
                                        self._signatures[str(name)] = sig
                                    yield Chunk(tool_call=ToolCall(
                                        id=str(call_id), name=name,
                                        arguments=fc.get("args") or {}))
                        if obj.get("usageMetadata"):
                            yield Chunk(usage=obj["usageMetadata"])
                break
            except _Retry:
                continue
            except ProviderError:
                raise
            except Exception as e:
                raise ProviderError(f"gemini transport: {e}") from e
        yield Chunk(done=True)
