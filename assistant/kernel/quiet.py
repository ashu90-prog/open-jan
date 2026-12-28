"""No terminal windows. The desktop app has no console, so Windows would open one for every console program it starts:
Claude Code, Antigravity, PowerShell, git. Here they all get a hidden one; what they do and print stays the same.

A place that wants a window says so (CREATE_NEW_CONSOLE or its own startupinfo) and gets it.
"""
from __future__ import annotations

import os
import subprocess

HIDDEN, OWN_CONSOLE = 0x08000000, 0x08000000 | 0x10 | 0x08           # no window; or: no window, a new console, detached


def flags(kw: dict) -> dict:
    """The arguments of one start, hidden unless it wants something else."""
    if kw.get("startupinfo") is None and not kw.get("creationflags", 0) & OWN_CONSOLE:
        kw["creationflags"] = kw.get("creationflags", 0) | HIDDEN
    return kw


def install() -> bool:
    """For a program without a console only: in the command line, what is started may talk to the terminal."""
    if os.name != "nt" or getattr(subprocess.Popen, "_quiet", False):
        return False
    import ctypes
    if ctypes.windll.kernel32.GetConsoleWindow():
        return False
    real = subprocess.Popen.__init__

    def quiet(self, *a, **kw):
        # creationflags may also come by position (the 14th); nobody here does that, and then it is left alone
        real(self, *a, **(flags(kw) if len(a) < 13 else kw))
    subprocess.Popen.__init__, subprocess.Popen._quiet = quiet, True
    return True
