"""Google Colab, through Google's own MCP server (github.com/googlecolab/colab-mcp, Apache-2.0).

Colab runs in the owner's browser with the owner's Google login; Jan never sees that login. The server only listens on
this PC and only lets Colab's own page in, with a key made fresh each time. It starts when it is first needed and ends
after a quiet while, so it costs no memory otherwise.

What can be done with the notebook is told by Colab's page once it is connected, so the tools are read from it and
not assumed here.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import os
import re
import shutil
import time
from pathlib import Path

OPEN = "open_colab_browser_connection"
QUIET = 30 * 60


class ColabError(RuntimeError):
    """Said to the owner as it is."""


def program() -> str:
    p = Path.home() / ".local" / "bin" / "colab-mcp.exe"
    return str(p) if p.is_file() else shutil.which("colab-mcp") or ""


def fill(schema: dict, **known) -> dict:
    """Arguments for a tool whose parameter names are only known now: 'code' may be called source or content."""
    props, need, out = schema.get("properties", {}), schema.get("required", []), {}
    names = {"code": r"code|source|content|text", "cell": r"(?:new_?)?cell_?id|^id$", "index": r"(?:cell_?)?(?:index|position)$", "language": r"lang", "outputs": r"output"}
    for what, value in known.items():
        for p in props:
            if p not in out and re.search(names[what], p, re.I):
                out[p] = value
                break
    for p in need:
        if p not in out:
            raise ColabError(f"Colab wants '{p}', which is not known here; use colab_use with the tool's own arguments")
    return out


class Colab:
    command: list[str] = []                      # the tests put their own way of starting it here

    def __init__(self):
        self.proc, self.tools, self._n, self._wait, self._reader, self.used, self._quiet = None, {}, 0, {}, None, 0.0, None
        self._one = asyncio.Lock()

    @property
    def alive(self) -> bool:
        return self.proc is not None and self.proc.returncode is None and self._reader is not None and not self._reader.done()

    @property
    def connected(self) -> bool:
        return self.alive and any(n != OPEN for n in self.tools)

    async def start(self) -> None:
        command = self.command or [program()]
        if not command[0]:
            raise ColabError("the Colab server is not installed. Run: uv tool install --python 3.13 git+https://github.com/googlecolab/colab-mcp")
        self.proc = await asyncio.create_subprocess_exec(*command, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                                                         limit=64 * 2 ** 20, creationflags=0x08000000 if os.name == "nt" else 0)
        self._reader = asyncio.create_task(self._read(self.proc), name="colab")
        self._quiet = asyncio.create_task(self._rest(), name="colab quiet")
        await self.ask("initialize", {"protocolVersion": "2025-03-26", "capabilities": {}, "clientInfo": {"name": "assistant", "version": "1"}}, 40)
        self.proc.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')
        await self.look()

    async def _read(self, proc) -> None:
        try:
            while line := await proc.stdout.readline():
                with contextlib.suppress(ValueError):
                    got = json.loads(line)
                    f = self._wait.pop(got.get("id"), None) if "method" not in got else None
                    if f is not None and not f.done():
                        f.set_result(got)
        finally:
            for f in self._wait.values():
                if not f.done():
                    f.set_exception(ColabError("the Colab server stopped"))
            self._wait.clear()

    async def ask(self, method: str, params: dict, timeout: float) -> dict:
        if not self.alive:
            raise ColabError("the Colab server is not running")
        self._n += 1
        n, self.used = self._n, time.time()
        f = self._wait[n] = asyncio.get_running_loop().create_future()
        self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", "id": n, "method": method, "params": params}) + "\n").encode())
        await self.proc.stdin.drain()
        try:
            got = await asyncio.wait_for(f, timeout)
        except asyncio.TimeoutError:
            raise ColabError(f"Colab has not answered for {timeout:.0f} seconds; the cell may still be running in the browser") from None
        finally:
            self._wait.pop(n, None)
            self.used = time.time()
        if "error" in got:
            raise ColabError(str(got["error"].get("message", got["error"]))[:400])
        return got["result"]

    async def look(self) -> dict:
        """What Colab offers right now."""
        self.tools = {t["name"]: t for t in (await self.ask("tools/list", {}, 20)).get("tools", [])}
        return self.tools

    async def connect(self) -> bool:
        """Opens Colab in the owner's browser and waits up to a minute for it."""
        async with self._one:
            if not self.alive:
                await self.start()
            if not self.connected or not any(n != OPEN for n in await self.look()):
                await self.ask("tools/call", {"name": OPEN, "arguments": {}}, 80)
                for _ in range(6):
                    if any(n != OPEN for n in await self.look()):
                        break
                    await asyncio.sleep(0.5)
            return self.connected

    async def use(self, tool: str, args: dict, timeout: float = 60) -> tuple[str, list[bytes]]:
        """One of Colab's tools: its text, and the pictures it gave."""
        res = await self.ask("tools/call", {"name": tool, "arguments": args}, timeout)
        text, pics = [], []
        for c in res.get("content", []):
            if c.get("type") == "image":
                pics.append(base64.b64decode(c.get("data", "")))
            elif c.get("text"):
                text.append(c["text"])
        out = "\n".join(text)

        def picture(m):                          # a chart inside the notebook's own JSON
            with contextlib.suppress(ValueError):
                pics.append(base64.b64decode(re.sub(r"\\n|\s", "", m[1])))
            return '"image/png": "(shown as a picture)"'
        out = re.sub(r'"image/png"\s*:\s*\[?\s*"([A-Za-z0-9+/=\\n\s]{200,})"\s*\]?', picture, out)
        if res.get("isError"):
            raise ColabError(out[:600] or "Colab said no, without a reason")
        return out, pics

    async def run(self, code: str, timeout: float) -> tuple[str, list[bytes]]:
        """Puts code in a new cell at the end, runs it, and gives back what came out."""
        t = self.tools
        if "add_code_cell" not in t or not (runner := next((n for n in ("run_code_cell", "execute_cell", "run_cell") if n in t), "")):
            raise ColabError("Colab's tools are called differently now: " + ", ".join(n for n in t if n != OPEN) + ". Use colab_use with one of them")
        schema = t["add_code_cell"].get("inputSchema", {})
        at = 0
        if "get_cells" in t:
            with contextlib.suppress(ColabError, ValueError):
                cells = json.loads((await self.use("get_cells", {}))[0])
                cells = cells.get("cells", cells) if isinstance(cells, dict) else cells
                at = len(cells) if isinstance(cells, list) else 0
        made, _ = await self.use("add_code_cell", fill(schema, code=code, index=at, language="python"))
        cell = re.search(r'"(?:new_?)?(?:cell_?)?id"\s*:\s*"([^"]+)"', made, re.I) or re.fullmatch(r"\s*\"?([\w-]{4,})\"?\s*", made)
        if not cell:
            raise ColabError("the cell was added, but Colab did not say which one it is: " + made[:200])
        out, pics = await self.use(runner, fill(t[runner].get("inputSchema", {}), cell=cell[1]), timeout)
        return out, pics

    async def _rest(self) -> None:
        while self.alive:
            await asyncio.sleep(60)
            if not self._wait and time.time() - self.used > QUIET:
                self.stop()

    def stop(self) -> None:
        self.tools = {}
        if self.proc is not None and self.proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                self.proc.kill()
