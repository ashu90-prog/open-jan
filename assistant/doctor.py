"""Diagnose the install, in dependency order, and say exactly what to run.

Ordered checks, a
clear verdict, and `Run:` lines that are single safe commands rather than
prose.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path


def _has(mod: str) -> bool:
    try:
        return importlib.util.find_spec(mod) is not None
    except (ImportError, ValueError):
        return False


def run_doctor() -> int:
    from .kernel.config import CONFIG_DIR, load_config

    checks: list[tuple[str, bool, str]] = []
    cfg = load_config()

    # 1. runtime
    ok_py = sys.version_info >= (3, 11)
    checks.append((f"python {sys.version.split()[0]}", ok_py,
                   "Python 3.11+ is required." if not ok_py else ""))

    # 2. core deps
    for mod, hint in [("yaml", "pip install pyyaml"), ("httpx", "pip install httpx"),
                      ("textual", "pip install textual"), ("rich", "pip install rich")]:
        checks.append((f"module {mod}", _has(mod), f"Run: {hint}"))

    # 3. optional deps
    for mod, what in [("mss", "fast screen capture"), ("PIL", "image handling"),
                      ("uiautomation", "clicking controls by name"),
                      ("sounddevice", "microphone"), ("faster_whisper", "speech to text"),
                      ("openwakeword", "wake word"), ("resemblyzer", "speaker lock")]:
        checks.append((f"optional {mod} ({what})", _has(mod),
                       f"Run: pip install {'pillow' if mod == 'PIL' else mod}"))

    # 4. config + provider
    cfg_file = CONFIG_DIR / "config.yaml"
    checks.append((f"config at {cfg_file}", cfg_file.exists(),
                   "Run: python -m assistant setup"))
    provider = str(cfg.get("brain.provider", ""))
    checks.append(("model provider chosen", bool(provider),
                   "Run: python -m assistant setup"))
    if provider:
        from .brain.providers import REGISTRY, build
        try:
            p = build(provider, str(cfg.get("brain.model", "")))
            checks.append((f"provider {provider} has credentials", p.configured,
                           f"Set {p.env_key} in {CONFIG_DIR / 'secrets.env'} "
                           f"(then restart), or use provider 'ollama' for local models."))
        except Exception as e:
            checks.append((f"provider {provider} usable", False,
                           f"{e}. Known: {', '.join(sorted(REGISTRY))}"))

    # 5. paths
    for key in ("vault", "logs"):
        p = Path(str(cfg.get(f"paths.{key}")))
        checks.append((f"{key} dir {p}", p.exists(), f"Run: mkdir {p}"))
    for src in (cfg.get("paths.context_sources") or []):
        checks.append((f"context source {src}", Path(src).exists(),
                       "Edit paths.context_sources in config/config.yaml"))

    # 6. agents
    from .executors.runner import AgentRunner
    from .kernel.bus import EventBus
    runner = AgentRunner(cfg, EventBus())
    found = runner.available_names()
    checks.append((f"headless agents ({', '.join(found) or 'none'})", bool(found),
                   "Install at least one: npm i -g @anthropic-ai/claude-code, "
                   "or npm i -g opencode-ai"))

    # 7. opensky
    from .desktop.opensky import Opensky
    st = Opensky(str(cfg.get("desktop.opensky_cli", "")),
                 str(cfg.get("desktop.opensky_exe", ""))).status()
    checks.append(("opensky CLI tier", bool(st["usable"]), st["note"]))

    # -- report
    fails = [c for c in checks if not c[1]]
    required_fail = [c for c in fails if not c[0].startswith(("optional", "opensky"))]
    print(f"\n{'=' * 66}\n  Assistant doctor\n{'=' * 66}")
    for name, ok, hint in checks:
        mark = "  ok " if ok else ("WARN" if name.startswith(("optional", "opensky")) else "FAIL")
        print(f"[{mark}] {name}")
        if not ok and hint:
            print(f"         {hint}")
    verdict = "ready" if not required_fail else "not ready"
    if not required_fail and fails:
        verdict = "degraded (optional features off)"
    print(f"\nverdict: {verdict}\n")
    return 0 if not required_fail else 1
