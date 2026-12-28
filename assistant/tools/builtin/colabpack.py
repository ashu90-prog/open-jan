"""Google Colab for Jan: Python on Google's computers, in the owner's own notebook."""
from __future__ import annotations

import json
import time
from pathlib import Path

from ..registry import Tier, ToolResult

STR, INT = {"type": "string"}, {"type": "integer"}
WAIT = ("Colab was opened in the browser, but it did not connect within a minute. The owner should look at that tab: sign in to Google if it asks, "
        "and press Connect when Colab asks to allow the local connection. Then try again.")


def register_colab(reg, ctx) -> None:
    from ...desktop.colab import OPEN, Colab, ColabError
    box: dict = {}

    def colab() -> Colab:
        return box.setdefault("c", Colab())

    def show(pics: list[bytes]) -> str:
        """Pictures a cell drew appear in the chat."""
        if not pics:
            return ""
        import asyncio
        from .showpack import shown
        d = Path(str(ctx.cfg.get("paths.logs"))).parent / "state" / "media"
        d.mkdir(parents=True, exist_ok=True)
        files = []
        for i, b in enumerate(pics[:6]):
            files.append(d / f"colab-{time.time_ns()}-{i}.png")
            files[-1].write_bytes(b)
        ctx.assistant._colab_show = asyncio.create_task(ctx.assistant.duo._tell(shown(files, ["Drawn in Colab"] * len(files)), "Colab"))
        return f"\n({len(files)} pictures are shown in the chat)"

    @reg.tool("colab_connect", "Open Google Colab in the owner's browser and connect to it (connect to colab, open colab notebook, use a GPU in the cloud). Needed once before colab_run.",
              {"type": "object", "properties": {}}, Tier.EXEC)
    async def colab_connect() -> ToolResult:
        c = colab()
        try:
            if not await c.connect():
                return ToolResult(False, WAIT)
        except (ColabError, OSError) as e:
            return ToolResult(False, str(e))
        return ToolResult(True, "Colab is connected. It offers: " + "; ".join(f"{n} ({', '.join(t.get('inputSchema', {}).get('properties', {})) or 'nothing needed'})" for n, t in c.tools.items() if n != OPEN))

    @reg.tool("colab_run", "Run Python code in Google Colab, on Google's computers: heavy work, machine learning, training, big data, GPU, pip installs that should not touch this PC. "
              "Adds a cell at the end of the open notebook, runs it and returns the output; charts appear in the chat. minutes: how long to wait at most.",
              {"type": "object", "properties": {"code": STR, "minutes": INT}, "required": ["code"]}, Tier.EXEC)
    async def colab_run(code: str, minutes: int = 10) -> ToolResult:
        c = colab()
        try:
            if not await c.connect():
                return ToolResult(False, WAIT)
            out, pics = await c.run(code, 60 * max(1, min(int(minutes or 10), 120)))
        except (ColabError, OSError) as e:
            return ToolResult(False, str(e))
        out = out.strip() or "(the cell ran and printed nothing)"
        return ToolResult(True, (out if len(out) < 6000 else out[:2500] + "\n...[cut]...\n" + out[-3000:]) + show(pics))

    @reg.tool("colab_use", "Use one of Colab's own notebook tools by name, after colab_connect: read cells, change, move or delete a cell, add text, pick the runtime. arguments: as JSON.",
              {"type": "object", "properties": {"tool": STR, "arguments": STR}, "required": ["tool"]}, Tier.EXEC)
    async def colab_use(tool: str, arguments: str = "{}") -> ToolResult:
        c = colab()
        try:
            if not await c.connect():
                return ToolResult(False, WAIT)
            if tool not in c.tools:
                return ToolResult(False, "Colab has no such tool. It offers: " + ", ".join(n for n in c.tools if n != OPEN))
            args = arguments if isinstance(arguments, dict) else json.loads(arguments or "{}")
            out, pics = await c.use(tool, args, 600)
        except ValueError:
            return ToolResult(False, "arguments must be JSON. This tool takes: " + json.dumps(c.tools[tool].get("inputSchema", {}).get("properties", {}))[:900])
        except (ColabError, OSError) as e:
            return ToolResult(False, str(e))
        return ToolResult(True, out[:6000] + show(pics))

    @reg.tool("colab_close", "End the connection to Google Colab. The notebook stays in the browser.", {"type": "object", "properties": {}}, Tier.SAFE)
    def colab_close() -> ToolResult:
        c = colab()
        was = c.alive
        c.stop()
        return ToolResult(True, "the connection to Colab is closed" if was else "Colab was not connected")
