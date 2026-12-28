"""One place that decides which files a tool may touch.

Path containment used to live inside `write_file` alone, so every tool added
later -- converters, splitters, downloaders, screenshot savers -- wrote wherever
it was told. The registry now asks this module before running anything, so a
new tool is covered without its author having to remember.

Reads:  refused for credential files (deny globs), wherever they are.
Writes: refused outside the write roots, and always refused for Jan's own
        settings, because a model that can edit those can approve itself.
"""
from __future__ import annotations

import fnmatch
import os
import re
from pathlib import Path

PATH_KEYS = {"path", "file", "files", "folder", "from_folder", "to_folder", "root",
             "left_file", "right_file", "script_path", "where", "out", "out_folder",
             "save_to", "decode_to", "dest", "paths"}
MAYBE_PATH = {"left", "right", "text"}         # text or a path: check only if it exists
OUT_KEYS = {"out", "out_folder", "save_to", "decode_to", "to_folder", "dest"}
# `to` means a language, a format or an address in most tools, and a folder in these.
TO_IS_PATH = {"backup_folder", "backup_jan", "download_file", "download"}
# Tools whose plain `path` is where they write.
PATH_IS_OUTPUT = {"save_screenshot", "screenshot_region", "export_conversation"}
# Write-tier tools that only READ what `path`/`folder` names.
INPUT_ONLY = {"set_wallpaper", "send_to_phone", "share_on_lan", "backup_folder",
              "read_pdf", "local_job_log", "vault_read", "vault_write", "write_vault"}
WRITE_TIERS = {"write", "dangerous"}

ALWAYS_DENY = ("**/control-token.txt", "**/.ssh/*", "**/.aws/*", "**/Login Data",
               "**/Cookies", "**/.git-credentials", "**/.netrc", "**/*.pfx", "**/*.p12",
               "**/voiceprint.npy")


def _norm(p: Path) -> str:
    return str(p).replace("\\", "/")


def _resolve(value: str) -> Path | None:
    try:
        return Path(os.path.expandvars(str(value))).expanduser().resolve()
    except (OSError, ValueError, RuntimeError):
        return None


def denied(cfg, p: Path) -> bool:
    s = _norm(p).lower()
    pats = list(cfg.get("permissions.deny_globs") or []) + list(ALWAYS_DENY)
    # secrets*.py is somebody's source file, not a credential.
    if p.suffix.lower() in (".py", ".pyc"):
        pats = [x for x in pats if "secrets" not in x]
    return any(fnmatch.fnmatch(s, x.lower()) or
               ("/" not in x and fnmatch.fnmatch(p.name.lower(), x.lower()))
               for x in pats)


def write_roots(cfg) -> list[Path]:
    home = Path.home()
    roots = [Path(r) for r in (cfg.get("permissions.allow_roots") or [])]
    roots += [Path(r) for r in (cfg.get("permissions.extra_write_roots") or [])]
    roots += [home / n for n in ("Downloads", "Pictures", "Music", "Videos", "Backups")]
    return [r.resolve() for r in roots]


def protected(p: Path) -> bool:
    """Jan's own settings and program files: never writable by a tool."""
    from ..kernel.config import CONFIG_DIR, ROOT
    if p.name == "vocabulary.txt":
        return False
    # Which skills' code may run is the owner's decision, recorded here.
    if p.name in ("skills.json", "user.json") and p.parent.name == "state":
        return True
    for d in (Path(CONFIG_DIR), Path(ROOT) / "assistant", Path(ROOT) / "_internal"):
        try:
            p.relative_to(d.resolve())
            return True
        except ValueError:
            continue
    return False


def _values(v) -> list[str]:
    if isinstance(v, (list, tuple)):
        return [str(x) for x in v if str(x).strip()]
    return [str(v)] if v not in (None, "") else []


def writes(tool_name: str, tier: str, args: dict) -> list[str]:
    """The argument values this call would write to."""
    out: list[str] = []
    elsewhere = bool(str(args.get("out") or "").strip())      # the result goes there; path is only read
    for k, v in args.items():
        if k == "path" and elsewhere and tool_name not in PATH_IS_OUTPUT:
            continue
        if k in OUT_KEYS or (k == "to" and tool_name in TO_IS_PATH) \
                or (k == "path" and tool_name in PATH_IS_OUTPUT) \
                or (k in PATH_KEYS and tier in WRITE_TIERS and tool_name not in INPUT_ONLY
                    and k not in ("left_file", "right_file", "where", "root")):
            out += _values(v)
    return out


def check(cfg, tool_name: str, tier: str, args: dict) -> str:
    """Say why this call is not allowed to touch what it names, or ""."""
    for k, v in args.items():
        if k in PATH_KEYS or k in MAYBE_PATH or (k == "to" and tool_name in TO_IS_PATH):
            for s in _values(v):
                if len(s) > 1000 or "\n" in s:
                    continue
                p = _resolve(s)
                if p is None:
                    continue
                if k in MAYBE_PATH and not p.is_file():
                    continue
                if denied(cfg, p):
                    return (f"Refused: {p.name} looks like a credential file, so no tool "
                            f"may open it.")
    # Whatever the argument is called, and even inside a list of files, a real
    # credential file is refused.
    for k, v in args.items():
        for s in _values(v):
            for part in ([s, *re.split(r"[\n,]", s)] if len(s) < 4000 else []):
                part = part.strip()
                if 3 < len(part) < 400 and re.search(r"[\\/.]", part):
                    try:
                        p = _resolve(part)
                        if p is not None and p.is_absolute() and p.is_file() and denied(cfg, p):
                            return (f"Refused: {p.name} looks like a credential file, so no "
                                    f"tool may open it.")
                    except (OSError, ValueError):
                        pass
    target = writes(tool_name, tier, args)
    if target:
        roots = write_roots(cfg)
        for s in target:
            p = _resolve(s)
            if p is None:
                return f"Refused: {s[:80]!r} is not a usable path."
            if protected(p):
                return (f"Refused: {p} is part of Jan's own settings or program. Change it "
                        f"by hand if you really mean to.")
            if not any(p == r or r in p.parents for r in roots):
                return (f"Refused: Jan may not write in {p.parent}. Nothing is wrong with the tool: use it again with "
                        f"a place inside {', '.join(dict.fromkeys(r.name for r in roots))}"
                        + (" (give out=, the file itself may stay where it is)" if "path" in args else "")
                        + ". The owner can add a folder under permissions.extra_write_roots in config.yaml.")
    return ""


def escalate(tool_name: str, tier: str, args: dict) -> str:
    """A read-only tool asked to do something that is not read-only."""
    if tier != "safe":
        return tier
    if tool_name in ("http_request", "api_get") and \
            str(args.get("method", "GET")).upper() not in ("GET", "HEAD", ""):
        return "exec"                     # sends data somewhere
    if tool_name == "wifi_password":
        return "exec"                     # a credential, handed to a model
    if any(args.get(k) for k in ("out", "save_to", "decode_to")):
        return "write"
    return tier
