"""Use an already-authenticated agent CLI as a model provider. No API key.

The practical point: `claude`, `codex` and `opencode` are installed and signed
in on this machine. `opencode run` answers from a free model. That is a working
model backend with no key to paste, no card on file, and no new account -- good
enough to exercise the whole assistant before committing to a paid API.

Honest limits, because they matter:
  * **No native tool calling.** These are agent front-ends, not raw model APIs,
    so tools go through the text protocol in `brain/text_tools.py`.
  * **No token streaming.** One process, one answer. The TUI shows "thinking"
    rather than a typewriter.
  * **Process startup cost** of roughly a second per turn.
  * The prompt goes in on **stdin**, not as an argument. A `.cmd` shim is run
    through `cmd.exe`, whose command line is capped at 8191 characters and
    which mangles newlines and quotes -- a system prompt is neither short nor
    free of either. Verified: all three CLIs read stdin.
  * **These CLIs have their own tools**, so they may try to do the work
    themselves rather than answer as a model. The prompt tells them not to, and
    `opencode` is the default because it is the least agentic of the three.

Switch to a real API later by running `assistant setup`; nothing else changes.
"""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncIterator

import tempfile
import uuid
from pathlib import Path

from ...kernel.procs import is_available, launch_argv
from .base import Capability, Chunk, Message, Provider, ProviderError

PREAMBLE = (
    "You are being used as the reasoning engine for another assistant. "
    "Do NOT use your own built-in tools, read or write files, or run commands "
    "directly. "
    "BUT: if the conversation below describes a tool protocol (a fenced ```tool "
    "block), that protocol IS how you act -- use it whenever the request needs "
    "an action. You are NOT 'text-only': emitting a tool block is how you do "
    "things. Never tell the user you lack tools; emit the block instead. "
    "Answer the conversation below, following its system instructions exactly."
)

# When a screenshot is attached, the blanket "do not read files" rule above is
# exactly wrong: the image IS the question, and the only way to see it is to
# open it. Claude Code otherwise refuses and says no image was attached --
# which looks like the vision tier being broken when it is the prompt's fault.
VISION_PREAMBLE = (
    "You are being used as a VISION model. One or more image file paths are "
    "given below, prefixed with @. READ THOSE IMAGE FILES -- that is the whole "
    "point of this request and you are explicitly permitted to. Do not run "
    "commands, edit anything, or use any other tool. Look at the image(s) and "
    "answer the question exactly as asked."
)


class CLIAgent(Provider):
    """Base: spawn a CLI, send one flattened prompt, read one answer."""

    id = "cli"
    env_key = ""
    # Deliberately no TOOLS: the router then routes through text_tools.
    capabilities = {Capability.LONG_CONTEXT}
    binary = "opencode"
    timeout = 180

    def cli_args(self) -> list[str]:
        return ["run"]

    def argv(self) -> list[str] | None:
        """Resolved argv. None when the CLI is not installed."""
        return launch_argv(self.binary, self.cli_args())

    @property
    def configured(self) -> bool:
        return is_available(self.binary)

    # Subclasses that can see images override this.
    image_dir: "Path | None" = None

    def _write_images(self, images: list[str]) -> list[str]:
        return []

    def _flatten(self, messages: list[Message]) -> str:
        has_images = any(m.images for m in messages) and bool(
            Capability.VISION in self.capabilities)
        parts = [VISION_PREAMBLE if has_images else PREAMBLE, ""]
        for m in messages:
            if m.role == "system":
                parts.append(f"=== SYSTEM INSTRUCTIONS ===\n{m.content}\n")
            elif m.role == "user":
                parts.append(f"USER: {m.content}")
            elif m.role == "assistant" and m.content:
                parts.append(f"ASSISTANT: {m.content}")
            elif m.role == "tool":
                parts.append(f"TOOL RESULT ({m.name}): {m.content}")
            if m.images:
                for path in self._write_images(m.images):
                    parts.append(f"@{path}")
        parts.append("\nASSISTANT:")
        return "\n".join(parts)

    async def stream(self, messages: list[Message], tools: list[dict] | None = None,
                     **kw) -> AsyncIterator[Chunk]:
        if not self.configured:
            raise ProviderError(f"`{self.binary}` is not on PATH", retryable=False)
        self.image_dir = None
        prompt = self._flatten(messages)       # may set image_dir as a side effect
        argv = self.argv()
        if argv is None:
            raise ProviderError(f"`{self.binary}` is not on PATH", retryable=False)
        workdir = str(self.image_dir) if self.image_dir else None
        try:
            proc = await asyncio.create_subprocess_exec(
                *argv,
                cwd=workdir,
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                stdin=asyncio.subprocess.PIPE,
                env={**os.environ, "NO_COLOR": "1", "FORCE_COLOR": "0", "CI": "1"})
        except FileNotFoundError as e:
            raise ProviderError(f"could not start {self.binary}: {e}", retryable=False) from e

        try:
            out, err = await asyncio.wait_for(
                proc.communicate(input=prompt.encode("utf-8")), timeout=self.timeout)
        except asyncio.TimeoutError:
            proc.kill()
            raise ProviderError(f"{self.binary} timed out after {self.timeout}s") from None

        text = self._extract(out.decode("utf-8", "replace"))
        if proc.returncode != 0 and not text:
            detail = err.decode("utf-8", "replace").strip()[-300:]
            raise ProviderError(f"{self.binary} exit {proc.returncode}: {detail}")
        if not text.strip():
            raise ProviderError(f"{self.binary} returned nothing")

        yield Chunk(text=text)
        yield Chunk(done=True)

    def _extract(self, raw: str) -> str:
        """Strip the CLI's own banner/status lines from the answer."""
        lines = []
        for line in raw.splitlines():
            s = line.strip()
            if not s:
                continue
            # opencode prints "> build · model-name" and ANSI resets
            if s.startswith(">") and "·" in s:
                continue
            if s in ("\x1b[0m", "[0m"):
                continue
            lines.append(line.replace("\x1b[0m", "").rstrip())
        return "\n".join(lines).strip()


class OpencodeCLI(CLIAgent):
    id = "opencode-cli"
    binary = "opencode"


class ClaudeCLI(CLIAgent):
    """Claude Code in print mode. Signed in via claude.ai, so no API key.

    This is the only keyless provider here that can actually SEE. Claude Code
    reads a local file when the prompt references it as `@C:/path/file.png`, so
    a screenshot is written to disk and referenced rather than base64-encoded
    into the prompt. Verified against a real screen capture: it identified the
    site, the terminal and a third app correctly.

    That makes it the vision backend for the desktop tier-3 grounding, with no
    API key and no cost beyond the existing claude.ai sign-in.
    """
    id = "claude-cli"
    binary = "claude"
    capabilities = {Capability.LONG_CONTEXT, Capability.VISION}
    timeout = 240

    def cli_args(self) -> list[str]:
        return ["-p", "--output-format", "json"]

    def _write_images(self, images: list[str]) -> list[str]:
        """Base64 PNGs -> temp files Claude Code can open."""
        import base64
        out: list[str] = []
        tmp = Path(tempfile.gettempdir()) / "jan-vision"
        tmp.mkdir(parents=True, exist_ok=True)
        # Keep the folder from growing without bound across a long session.
        try:
            olds = sorted(tmp.glob("shot-*.png"), key=lambda f: f.stat().st_mtime)
            for f in olds[:-8]:
                f.unlink(missing_ok=True)
        except OSError:
            pass
        self.image_dir = tmp
        for b64 in images[:3]:
            try:
                f = tmp / f"shot-{uuid.uuid4().hex[:8]}.png"
                f.write_bytes(base64.b64decode(b64))
                # Referenced by BARE NAME: the process is run with this folder
                # as its working directory, and Claude Code will not read a
                # file outside its working directory in non-interactive mode.
                out.append(f.name)
            except Exception:
                continue
        return out

    def _extract(self, raw: str) -> str:
        raw = raw.strip()
        if raw.startswith("{"):
            try:
                obj = json.loads(raw)
                for key in ("result", "text", "content"):
                    if isinstance(obj.get(key), str) and obj[key].strip():
                        return obj[key].strip()
            except json.JSONDecodeError:
                pass
        return super()._extract(raw)


class CodexCLI(CLIAgent):
    id = "codex-cli"
    binary = "codex"

    def cli_args(self) -> list[str]:
        return ["exec", "-"]
