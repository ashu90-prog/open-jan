"""Adapter for the owner's existing Opensky install.

What the upstream docs actually allow, which shapes this whole file:

* There is a CLI (`bin/opensky-cli.js`, or `npm run cli --`). It emits NDJSON
  with `--json`: `{"type":"action"|"mark"|"done"|"error", ...}`, one `done` or
  `error` per request, exit codes 0 ok / 1 failed-or-unapproved / 2 bad args /
  130 interrupted.
* Approval is prompted on `/dev/tty` with a fresh code and **never read from
  stdin** -- "piping yes doesn't approve anything". With no TTY, any batch
  needing approval is rejected outright.
* On Windows, model-driven *typing* is rejected regardless.
* Built-in commands (scroll / open / type / press / click / label / screenshot)
  run locally with no model, no provider and no approval.
* The running GUI app exposes no HTTP port, socket or MCP server.

Conclusion, and the reason our own tiers exist: Opensky is usable here as a
deterministic built-in-command executor, not as a general agent we can drive.
We call it for built-ins when a checkout is configured, and otherwise do the
work ourselves. The packaged .exe (what the owner has at v0.7.0) ships no CLI,
so `opensky_cli` must point at a git checkout for this tier to light up.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

BUILTIN_PREFIXES = ("scroll", "open", "type", "press", "click", "label", "screenshot")


@dataclass
class OpenskyResult:
    ok: bool
    text: str
    events: list[dict]
    exit_code: int


class Opensky:
    def __init__(self, checkout: str = "", exe: str = ""):
        self.checkout = Path(checkout) if checkout else None
        self.exe = Path(exe) if exe else None

    # -- discovery -----------------------------------------------------
    @property
    def cli_script(self) -> Path | None:
        if not self.checkout:
            return None
        p = self.checkout / "bin" / "opensky-cli.js"
        return p if p.exists() else None

    def status(self) -> dict:
        node = shutil.which("node")
        return {
            "cli": str(self.cli_script) if self.cli_script else None,
            "node": node,
            "exe": str(self.exe) if self.exe and self.exe.exists() else None,
            "usable": bool(self.cli_script and node),
            "note": ("ready" if (self.cli_script and node) else
                     "set desktop.opensky_cli to an opensky git checkout, and install Node 24+, "
                     "to use Opensky's built-in command tier. The packaged .exe has no CLI."),
        }

    @staticmethod
    def is_builtin(command: str) -> bool:
        head = (command or "").strip().split(" ", 1)[0].lower()
        return head in BUILTIN_PREFIXES

    # -- running -------------------------------------------------------
    async def run(self, command: str, timeout: float = 60.0,
                  provider: str = "", model: str = "") -> OpenskyResult:
        """Run one request through the Opensky CLI and parse its NDJSON."""
        script = self.cli_script
        node = shutil.which("node")
        if not script or not node:
            return OpenskyResult(False, self.status()["note"], [], 2)

        if not self.is_builtin(command) and os.name == "nt":
            return OpenskyResult(
                False,
                "Opensky's CLI cannot run model-driven actions on Windows (it rejects typing, "
                "and approval needs a TTY it will not read from a pipe). Using the built-in "
                "tiers instead.",
                [], 1)

        args = [node, str(script), "--json"]
        if provider:
            args += ["--provider", provider]
        if model:
            args += ["--model", model]
        args.append(command)

        try:
            proc = await asyncio.create_subprocess_exec(
                *args, cwd=str(self.checkout),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        except Exception as e:
            return OpenskyResult(False, f"could not start opensky cli: {e}", [], 2)

        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        except asyncio.TimeoutError:
            proc.kill()
            return OpenskyResult(False, f"opensky timed out after {timeout:.0f}s", [], 130)

        events: list[dict] = []
        final = ""
        for line in out.decode("utf-8", "replace").splitlines():
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            events.append(obj)
            if obj.get("type") == "done":
                final = obj.get("text", "")
            elif obj.get("type") == "error":
                final = obj.get("message", "error")

        rc = proc.returncode or 0
        if not final:
            final = err.decode("utf-8", "replace").strip()[-300:] or f"exit {rc}"
        return OpenskyResult(rc == 0, final, events, rc)

    def launch_gui(self) -> tuple[bool, str]:
        if not (self.exe and self.exe.exists()):
            return False, "Opensky.exe not found"
        import subprocess
        subprocess.Popen([str(self.exe)])
        return True, "launched Opensky (press Ctrl+Space for its bar)"
