"""Tool calling for models that have no native function calling.

Some backends return text and nothing else -- a local llama.cpp build, a small
Ollama model, or (the case this was written for) an already-authenticated agent
CLI used as a plain text generator. Without a bridge, those backends can answer
questions but cannot search the vault or launch an agent, which removes most of
the point.

So: describe the tools in the prompt, ask for a fenced block, and parse it back
into the same ToolCall objects a native provider would have produced. py-gpt
does the same thing ("a model with native function calling uses it, others fall
back to ReAct"), and it keeps the kernel's loop identical either way.

It is strictly worse than native tool calling -- a weak model will sometimes
describe a tool call in prose instead of emitting one -- so it is only used
when the provider cannot do it properly.
"""

from __future__ import annotations

import json
import re

from .providers import ToolCall

FENCE = re.compile(r"```(?:tool|json)?\s*\n(\{[\s\S]*?\})\s*\n?```", re.MULTILINE)
BARE = re.compile(r'^\s*(\{\s*"name"\s*:\s*"[a-z_]+"[\s\S]*?\})\s*$', re.MULTILINE)

INSTRUCTIONS = """

## Calling a tool

You have no native tool API, so call a tool by replying with ONLY a fenced
block in exactly this form, and nothing else in the message:

```tool
{{"name": "<tool name>", "arguments": {{"<arg>": "<value>"}}}}
```

Rules:
- You may emit SEVERAL blocks in one message when the steps are independent
  (e.g. look at two windows). Emit one at a time when a step depends on the
  previous result.
- Use the exact tool name and argument names from the list below.
- To answer the user instead, reply with normal prose and NO block.
- Never describe a tool call in prose. Either emit the block or answer.

### Tools available
{tools}
"""


def render_instructions(tools: list[dict]) -> str:
    lines = []
    for t in tools:
        fn = t.get("function", {})
        params = fn.get("parameters", {}) or {}
        props = params.get("properties", {}) or {}
        required = set(params.get("required") or [])
        args = ", ".join(
            f"{k}{'*' if k in required else ''}:{(v or {}).get('type', 'any')}"
            for k, v in props.items()) or "no arguments"
        desc = (fn.get("description") or "").strip().split("\n")[0]
        lines.append(f"- `{fn.get('name')}({args})` — {desc}")
    return INSTRUCTIONS.format(tools="\n".join(lines))


def parse(text: str) -> tuple[str, list[ToolCall]]:
    """Split a reply into (prose, tool calls)."""
    calls: list[ToolCall] = []
    cleaned = text

    for rx in (FENCE, BARE):
        for m in rx.finditer(text):
            raw = m.group(1)
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                continue
            name = obj.get("name") or obj.get("tool")
            if not isinstance(name, str):
                continue
            args = obj.get("arguments")
            if not isinstance(args, dict):
                args = obj.get("args") if isinstance(obj.get("args"), dict) else {}
            calls.append(ToolCall(id=f"text_{len(calls)}_{name}", name=name, arguments=args))
            cleaned = cleaned.replace(m.group(0), "")
        if calls:
            break

    return cleaned.strip(), calls
