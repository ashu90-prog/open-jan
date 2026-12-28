"""One adapter for every OpenAI-shaped endpoint.

That covers OpenAI, OpenRouter, Groq, Together, DeepSeek, Cerebras, vLLM,
LM Studio, llama.cpp's server, Ollama's /v1 shim -- and the owner's own
9Router, which is why `custom` exists with a settable base URL. Subclasses only
change id/env var/base URL, so a new vendor costs four lines.
"""

from __future__ import annotations

import json
import re
from collections.abc import AsyncIterator

from .base import Capability, Chunk, Message, Provider, ProviderError, ToolCall


def _seconds(v: str | None) -> float:
    try:
        return max(0.0, float(v or 0))
    except ValueError:
        return 0.0                       # the date form; the usual pause will do


def _to_wire(m: Message) -> dict:
    if m.role == "tool":
        return {"role": "tool", "tool_call_id": m.tool_call_id, "content": m.content}
    if m.images:
        parts: list[dict] = [{"type": "text", "text": m.content}]
        for b64 in m.images:
            parts.append({"type": "image_url",
                          "image_url": {"url": f"data:image/png;base64,{b64}"}})
        return {"role": m.role, "content": parts}
    d: dict = {"role": m.role, "content": m.content}
    if m.tool_calls:
        d["tool_calls"] = m.tool_calls
        d["content"] = m.content or ""        # null is refused by Cloudflare, half way through a job
    return d


def _arguments(raw: str) -> dict:
    """What a model gave to a tool. Small slips are forgiven: real line breaks inside a text, something behind the end."""
    raw = (raw or "").strip() or "{}"
    loose = json.JSONDecoder(strict=False)
    for text in (raw, re.sub(r'\\(["\\/bfnrtu])|\\', lambda m: m[0] if m[1] else "\\\\", raw)):      # a single backslash, as in a Windows path or a pattern
        try:
            got = loose.raw_decode(text)[0]
            return got if isinstance(got, dict) else {"_raw": raw}
        except json.JSONDecodeError:
            continue
    return {"_raw": raw}


class OpenAICompat(Provider):
    id = "openai"
    env_key = "OPENAI_API_KEY"
    default_base = "https://api.openai.com/v1"
    capabilities = {Capability.TOOLS, Capability.VISION, Capability.STREAMING,
                    Capability.LONG_CONTEXT}

    async def stream(self, messages: list[Message], tools: list[dict] | None = None,
                     **kw) -> AsyncIterator[Chunk]:
        import httpx

        payload: dict = {
            "model": self.model,
            "messages": [_to_wire(m) for m in messages],
            "stream": True,
            "temperature": kw.get("temperature", 0.2),
        }
        if kw.get("max_tokens"):
            payload["max_tokens"] = kw["max_tokens"]
        if tools:
            payload["tools"] = tools
            payload["tool_choice"] = kw.get("tool_choice", "auto")

        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        headers.update(self.opts.get("headers") or {})

        # Accumulate tool calls across deltas: vendors stream them piecewise.
        pending: dict[int, dict] = {}
        try:
            # A short connect timeout matters for a FALLBACK provider: a local
            # gateway that is up but has no working upstream used to burn 14 s
            # of a 24 s turn before the chain moved on.
            timeout = httpx.Timeout(self.opts.get("timeout", 120.0),
                                    connect=self.opts.get("connect_timeout", 6.0))
            async with httpx.AsyncClient(timeout=timeout) as client:
                async with client.stream("POST", f"{self.base_url}/chat/completions",
                                         json=payload, headers=headers) as r:
                    if r.status_code >= 400:
                        body = (await r.aread()).decode("utf-8", "replace")[:400]
                        raise ProviderError(f"{self.id} HTTP {r.status_code}: {body}",
                                            retryable=r.status_code in (408, 409, 429, 500,
                                                                        502, 503, 504),
                                            status=r.status_code,
                                            wait=_seconds(r.headers.get("retry-after")))
                    async for line in r.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        data = line[5:].strip()
                        if data == "[DONE]":
                            break
                        try:
                            obj = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if obj.get("model"):
                            self.served = str(obj["model"])      # which one a combo picked
                        for choice in obj.get("choices", []):
                            delta = choice.get("delta") or {}
                            if delta.get("content"):
                                yield Chunk(text=delta["content"])
                            for tc in delta.get("tool_calls") or []:
                                i = tc.get("index", 0)
                                slot = pending.setdefault(i, {"id": "", "name": "", "args": ""})
                                if tc.get("id"):
                                    slot["id"] = tc["id"]
                                fn = tc.get("function") or {}
                                if fn.get("name"):
                                    slot["name"] = fn["name"]
                                if fn.get("arguments"):
                                    slot["args"] += fn["arguments"]
                        if obj.get("usage"):
                            yield Chunk(usage=obj["usage"])
        except ProviderError:
            raise
        except Exception as e:  # network, DNS, timeout
            raise ProviderError(f"{self.id} transport: {e}") from e

        for slot in pending.values():
            if not slot["name"]:
                continue
            args = _arguments(slot["args"])
            yield Chunk(tool_call=ToolCall(id=slot["id"] or slot["name"],
                                          name=slot["name"], arguments=args))
        yield Chunk(done=True)


class OpenRouter(OpenAICompat):
    id = "openrouter"
    env_key = "OPENROUTER_API_KEY"
    default_base = "https://openrouter.ai/api/v1"


class Groq(OpenAICompat):
    id = "groq"
    env_key = "GROQ_API_KEY"
    default_base = "https://api.groq.com/openai/v1"


class DeepSeek(OpenAICompat):
    id = "deepseek"
    env_key = "DEEPSEEK_API_KEY"
    default_base = "https://api.deepseek.com/v1"


class Ollama(OpenAICompat):
    """Local models through Ollama's OpenAI-compatible shim. No key needed."""
    id = "ollama"
    env_key = ""
    default_base = "http://127.0.0.1:11434/v1"
    capabilities = {Capability.TOOLS, Capability.STREAMING}


class FreeProvider(OpenAICompat):
    """Any entry of catalog.FREE. `configured` is false until its key is there."""

    def __init__(self, model: str, base_url: str = "", api_key: str = "", *, free: str = "", **opts):
        import os
        from .catalog import FREE
        f = FREE[free]
        self.id, self.env_key, self.default_base = f.id, f.key, f.base
        self.max_chars = f.max_chars
        if f.account:
            acct = os.getenv(f.account, "")
            self.default_base = f.base.replace("{account}", acct) if acct else ""
        self.capabilities = {Capability.TOOLS, Capability.STREAMING, Capability.LONG_CONTEXT}
        if f.id == "aihorde":
            self.capabilities = {Capability.STREAMING}
        if model in f.vision:
            self.capabilities = self.capabilities | {Capability.VISION}
        super().__init__(model, base_url, api_key, **{"timeout": 60.0, **opts})

    @property
    def configured(self) -> bool:
        return bool(self.base_url) and super().configured


class Custom(OpenAICompat):
    """Any OpenAI-shaped gateway: the owner's 9Router, LM Studio, vLLM, llama.cpp."""
    id = "custom"
    env_key = "CUSTOM_API_KEY"
    default_base = "http://127.0.0.1:20128/v1"
