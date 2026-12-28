"""Provider contract.

Every provider is a thin async adapter that turns our neutral message list into
one HTTP call and yields back deltas plus tool calls. Keeping providers dumb is
deliberate: the router, not the provider, owns fallback, capability gating and
retries, so adding a new backend is one small file.

`Capability` drives Roamies-style feature gating -- a 4B local model that
cannot call tools or see images should not be handed a desktop-control task. We
ask the model's declared capabilities and degrade the feature set instead of
failing halfway through.
"""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from enum import Enum
from typing import Any


class Capability(str, Enum):
    TOOLS = "tools"
    VISION = "vision"
    STREAMING = "streaming"
    LONG_CONTEXT = "long_context"   # >= 32k, needed for desktop control prompts
    GROUNDING = "grounding"         # can return pixel coordinates for a screenshot


@dataclass
class Message:
    role: str                        # system | user | assistant | tool
    content: str = ""
    name: str | None = None
    tool_call_id: str | None = None
    tool_calls: list[dict] = field(default_factory=list)
    images: list[str] = field(default_factory=list)   # base64 PNG payloads


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict[str, Any]


@dataclass
class Chunk:
    """One streamed piece: either text, or a completed tool call, or the end."""
    text: str = ""
    tool_call: ToolCall | None = None
    done: bool = False
    usage: dict[str, int] = field(default_factory=dict)


class ProviderError(RuntimeError):
    """Raised so the router can try the next provider in the chain."""

    def __init__(self, message: str, *, retryable: bool = True, status: int = 0,
                 wait: float = 0.0):
        super().__init__(message)
        self.retryable = retryable
        self.status = status
        self.wait = wait                  # seconds the server asked us to stay away


class Provider:
    id: str = "base"
    env_key: str = ""
    default_base: str = ""
    capabilities: set[Capability] = {Capability.STREAMING}

    def __init__(self, model: str, base_url: str = "", api_key: str = "", **opts):
        self.model = model
        self.base_url = (base_url or os.getenv(f"{self.id.upper()}_BASE_URL", "")
                         or self.default_base).rstrip("/")
        self.api_key = api_key or (os.getenv(self.env_key, "") if self.env_key else "")
        self.opts = opts

    @property
    def configured(self) -> bool:
        return bool(self.model) and (bool(self.api_key) or not self.env_key)

    def supports(self, cap: Capability) -> bool:
        return cap in self.capabilities

    async def stream(self, messages: list[Message], tools: list[dict] | None = None,
                     **kw) -> AsyncIterator[Chunk]:
        raise NotImplementedError
        yield  # pragma: no cover

    async def complete(self, messages: list[Message], tools: list[dict] | None = None,
                       **kw) -> tuple[str, list[ToolCall]]:
        text, calls = "", []
        async for ch in self.stream(messages, tools, **kw):
            text += ch.text
            if ch.tool_call:
                calls.append(ch.tool_call)
        return text, calls

    def __repr__(self) -> str:
        return f"<{self.id}:{self.model}>"
