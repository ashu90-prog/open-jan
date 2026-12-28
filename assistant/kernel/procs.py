"""Launching executables on Windows without stepping on the usual rakes.

Two traps, both hit during this build:

1. `create_subprocess_exec("opencode", ...)` fails with WinError 2 even though
   the command works in a shell. CreateProcess does not apply PATHEXT, so the
   name must be resolved to a real file first.
2. Most Node CLIs install as a `.cmd` shim (`opencode.CMD`, `codex.CMD`), and
   CreateProcess cannot execute a batch file at all. It has to go through
   `cmd.exe /c`.

Everything that spawns a child process goes through `launch_argv` so these are
fixed in one place rather than rediscovered per module.
"""

from __future__ import annotations

import os
import shutil


def resolve(name: str) -> str | None:
    """Full path to an executable, honouring PATHEXT. None if absent."""
    return shutil.which(name)


def launch_argv(name: str, args: list[str]) -> list[str] | None:
    """Build an argv that CreateProcess will actually accept.

    Returns None when the executable cannot be found, so callers can report
    'not installed' rather than crash.
    """
    path = resolve(name)
    if path is None:
        return None
    if os.name == "nt" and path.lower().endswith((".cmd", ".bat")):
        # cmd.exe needs the whole thing quoted as one string after /c, or it
        # mangles arguments containing spaces and special characters.
        comspec = os.environ.get("COMSPEC", "cmd.exe")
        return [comspec, "/d", "/s", "/c", path, *args]
    return [path, *args]


def is_available(name: str) -> bool:
    return resolve(name) is not None
