"""Entry point for the frozen build.

PyInstaller needs a real script rather than `-m assistant`, and a frozen app
has no package-relative notion of "the project root": `config/`, `vault/`,
`workflows/` and `logs/` must sit next to the .exe, not inside the bundle (the
bundle is read-only and replaced on every rebuild).

`ASSISTANT_ROOT` is how the config module is told where those live.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path


def _root() -> Path:
    if getattr(sys, "frozen", False):
        # dist/assistant/assistant.exe -> dist/assistant/
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent


if __name__ == "__main__":
    root = _root()
    os.environ.setdefault("ASSISTANT_ROOT", str(root))
    for sub in ("config", "vault", "logs", "workflows"):
        (root / sub).mkdir(parents=True, exist_ok=True)

    # A windowed build has no console; writing to a dead stdout raises.
    if sys.stdout is None or not hasattr(sys.stdout, "write"):
        log = open(root / "logs" / "stdout.log", "a", encoding="utf-8", buffering=1)
        sys.stdout = sys.stderr = log

    # If native code (audio, models) ever kills the process, leave a trace of where.
    import faulthandler
    faulthandler.enable(open(root / "logs" / "crash.log", "a", encoding="utf-8"))

    from assistant.__main__ import main
    raise SystemExit(main())
