"""Obscura: the light browser inside Jan's own little computer.

https://github.com/h4ckf0r0day/obscura (Apache-2.0, licence in tools/obscura).
One program, about 30 MB on a plain page where a hidden Chrome needs 150, ready
in a tenth of a second. Jan talks to it over MCP through a private pipe, so no
port is open on this PC, and it ends when Jan does.

It says honestly what it is (AGENT). Its "stealth" build and mode, which pretend
to be a person's Chrome to get past a site's checks, are not installed or used.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import time
from pathlib import Path

VERSION = "0.2.9"
AGENT = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/143.0.0.0 Safari/537.36 "
         f"Obscura/{VERSION} (automated)")


class Refused(RuntimeError):
    """The browser answered, and the answer was no."""


def program() -> Path | None:
    from ..kernel.config import ROOT
    for base in (ROOT, *ROOT.parents[:2]):
        p = base / "tools" / "obscura" / "obscura.exe"
        if p.is_file():
            return p
    return None


def time_zone() -> str:
    """This PC's time zone by name. Left alone, Obscura tells every page it is in Berlin."""
    east = -(time.altzone if time.daylight and time.localtime().tm_isdst else time.timezone) // 60
    return "Asia/Kolkata" if east == 330 else f"Etc/GMT{-(east // 60):+d}" if east % 60 == 0 and east else "Etc/UTC"


class Obscura:
    """One running copy, spoken to over MCP."""

    def __init__(self, exe: Path):
        self.exe, self.proc, self._n, self.ended = exe, None, 0, False
        self._one = asyncio.Lock()              # one question at a time: answers come back on one pipe

    @property
    def alive(self) -> bool:
        return self.proc is not None and not self.ended and self.proc.returncode is None

    async def start(self) -> None:
        self.proc = await asyncio.create_subprocess_exec(
            str(self.exe), "--v8-flags", "--max-old-space-size=512", "mcp", "--user-agent", AGENT,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
            limit=64 * 2 ** 20, creationflags=0x08000000,
            env={**os.environ, "OBSCURA_TIMEZONE": time_zone(), "OBSCURA_SCRIPT_DEADLINE_MS": "8000", "OBSCURA_NAV_TIMEOUT_MS": "25000"})
        await self._ask("initialize", {"protocolVersion": "2024-11-05", "capabilities": {},
                                       "clientInfo": {"name": "assistant", "version": "1"}}, 10)
        self.proc.stdin.write(b'{"jsonrpc":"2.0","method":"notifications/initialized"}\n')

    async def _ask(self, method: str, params: dict, timeout: float) -> dict:
        async with self._one:
            if not self.alive:
                raise ConnectionError("Obscura is not running")
            self._n += 1
            try:
                self.proc.stdin.write((json.dumps({"jsonrpc": "2.0", "id": self._n, "method": method, "params": params}) + "\n").encode())
                await self.proc.stdin.drain()
                async with asyncio.timeout(timeout):
                    while True:
                        line = await self.proc.stdout.readline()
                        if not line:
                            raise ConnectionError("Obscura stopped")
                        with contextlib.suppress(ValueError):
                            got = json.loads(line)
                            if got.get("id") == self._n:
                                break
            except BaseException:               # half an answer may still come: this copy cannot be trusted any more
                self.stop()
                raise
        if "error" in got:
            raise Refused(str(got["error"].get("message", got["error"]))[:400])
        return got["result"]

    async def call(self, tool: str, timeout: float = 40, **args) -> str:
        """The answer as text; pictures and PDFs as base64."""
        res = await self._ask("tools/call", {"name": tool, "arguments": args}, timeout)
        out = "".join(c.get("text") or c.get("data") or (c.get("resource") or {}).get("blob") or "" for c in res.get("content", []))
        if res.get("isError"):
            raise Refused(out[:400])
        return out

    async def js(self, code: str):
        """What a piece of JavaScript returns, as Python."""
        out = await self.call("browser_evaluate", 12, timeoutMs=9000, expression=f"(async()=>JSON.stringify([await ({code})]))()")
        return json.loads(out)[0]

    def memory_mb(self) -> int:
        import psutil
        with contextlib.suppress(psutil.Error, AttributeError):
            return psutil.Process(self.proc.pid).memory_info().rss // 2 ** 20
        return 0

    def stop(self) -> None:
        self.ended = True                      # known at once; Windows reports the end of a program a moment later
        if self.proc is not None and self.proc.returncode is None:
            with contextlib.suppress(ProcessLookupError):
                self.proc.kill()
