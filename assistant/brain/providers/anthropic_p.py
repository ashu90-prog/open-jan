"""Anthropic Messages API (different enough from OpenAI's shape to warrant its own file)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator

from .base import Capability, Chunk, Message, Provider, ProviderError, ToolCall


class Anthropic(Provider):
    id = "anthropic"
    env_key = "ANTHROPIC_API_KEY"
    default_base = "https://api.anthropic.com/v1"
    capabilities = {Capability.TOOLS, Capability.VISION, Capability.STREAMING,
                    Capability.LONG_CONTEXT}

    async def stream(self, messages: list[Message], tools: list[dict] | None = None,
                     **kw) -> AsyncIterator[Chunk]:
        import httpx

        system = "\n\n".join(m.content for m in messages if m.role == "system")
        convo: list[dict] = []
        for m in messages:
            if m.role == "system":
                continue
            if m.role == "tool":
                convo.append({"role": "user", "content": [
                    {"type": "tool_result", "tool_use_id": m.tool_call_id, "content": m.content}]})
                continue
            if m.images:
                parts: list[dict] = [{"type": "text", "text": m.content}] if m.content else []
                for b64 in m.images:
                    parts.append({"type": "image", "source": {
                        "type": "base64", "media_type": "image/png", "data": b64}})
                convo.append({"role": m.role, "content": parts})
                continue
            if m.tool_calls:
                parts = [{"type": "text", "text": m.content}] if m.content else []
                for tc in m.tool_calls:
                    fn = tc.get("function", {})
                    try:
                        args = json.loads(fn.get("arguments") or "{}")
                    except json.JSONDecodeError:
                        args = {}
                    parts.append({"type": "tool_use", "id": tc.get("id"),
                                  "name": fn.get("name"), "input": args})
                convo.append({"role": "assistant", "content": parts})
                continue
            convo.append({"role": m.role, "content": m.content})

        payload: dict = {
            "model": self.model,
            "messages": convo,
            "max_tokens": kw.get("max_tokens") or 4096,
            "stream": True,
            "temperature": kw.get("temperature", 0.2),
        }
        if system:
            payload["system"] = system
        if tools:
            payload["tools"] = [{
                "name": t["function"]["name"],
                "description": t["function"].get("description", ""),
                "input_schema": t["function"].get("parameters", {"type": "object"}),
            } for t in tools]

        headers = {"x-api-key": self.api_key, "anthropic-version": "2023-06-01",
                   "content-type": "application/json"}
        cur: dict | None = None
        buf = ""
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(120.0, connect=15.0)) as client:
                async with client.stream("POST", f"{self.base_url}/messages",
                                         json=payload, headers=headers) as r:
                    if r.status_code >= 400:
                        body = (await r.aread()).decode("utf-8", "replace")[:400]
                        raise ProviderError(f"anthropic HTTP {r.status_code}: {body}",
                                            retryable=r.status_code in (429, 500, 502, 503, 529),
                                            status=r.status_code)
                    async for line in r.aiter_lines():
                        if not line.startswith("data:"):
                            continue
                        try:
                            obj = json.loads(line[5:].strip())
                        except json.JSONDecodeError:
                            continue
                        t = obj.get("type")
                        if t == "content_block_start":
                            blk = obj.get("content_block", {})
                            if blk.get("type") == "tool_use":
                                cur = {"id": blk.get("id"), "name": blk.get("name")}
                                buf = ""
                        elif t == "content_block_delta":
                            d = obj.get("delta", {})
                            if d.get("type") == "text_delta":
                                yield Chunk(text=d.get("text", ""))
                            elif d.get("type") == "input_json_delta":
                                buf += d.get("partial_json", "")
                        elif t == "content_block_stop" and cur:
                            try:
                                args = json.loads(buf or "{}")
                            except json.JSONDecodeError:
                                args = {}
                            yield Chunk(tool_call=ToolCall(id=cur["id"], name=cur["name"],
                                                          arguments=args))
                            cur, buf = None, ""
                        elif t == "message_delta" and obj.get("usage"):
                            yield Chunk(usage=obj["usage"])
        except ProviderError:
            raise
        except Exception as e:
            raise ProviderError(f"anthropic transport: {e}") from e
        yield Chunk(done=True)
