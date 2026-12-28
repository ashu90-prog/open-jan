"""Finding files, and knowing what is on the disk."""

from __future__ import annotations

import asyncio
import os
import re
import subprocess
import time
from datetime import datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_path

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

SKIP = {".git", "node_modules", "__pycache__", ".venv", "AppData", "$Recycle.Bin",
        ".pytest_cache", "dist", "build", ".cache"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _walk(root: Path, match, limit: int, newer_than: float = 0.0):
    """Walk a tree, skipping the folders nobody means to search."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root, topdown=True):
        # Hidden folders are programs' own. Windows' old links ("Local Settings") lead
        # back into AppData, so the same thousands of files were read twice.
        dirnames[:] = [d for d in dirnames if d not in SKIP and d[:1] not in "$."
                       and not os.path.isjunction(os.path.join(dirpath, d))]
        for f in filenames:
            if not match(f):
                continue
            p = Path(dirpath) / f
            try:
                st = p.stat()
            except OSError:
                continue
            if newer_than and st.st_mtime < newer_than:
                continue
            found.append((st.st_mtime, st.st_size, p))
            if len(found) >= limit * 4:
                return found
    return found


def register_files2(reg: Registry, ctx) -> None:
    HOME = Path.home()

    # ---- 19 ------------------------------------------------------------
    @reg.tool("find_file",
              "Find files by name anywhere under a folder (your home folder by default). "
              "Skips the places nobody means to search, like node_modules and AppData.",
              _obj({"name": STR, "where": STR, "limit": INT}, ["name"]), Tier.SAFE)
    async def find_file(name: str, where: str = "", limit: int = 25) -> ToolResult:
        root = Path(where) if where else HOME
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        pat = name.strip().lower()
        if not pat:
            return ToolResult(False, "give part of a file name.")
        rx = None
        if any(ch in pat for ch in "*?"):
            rx = re.compile(pat.replace(".", r"\.").replace("*", ".*")
                            .replace("?", "."), re.I)

        def match(f: str) -> bool:
            return bool(rx.fullmatch(f)) if rx else pat in f.lower()

        found = []
        if root == HOME:                    # where people keep things, before everything else
            for near in ("Documents", "Desktop", "Downloads", "Pictures", "Videos", "Music"):
                if (HOME / near).is_dir():
                    found += await asyncio.to_thread(_walk, HOME / near, match, int(limit))
        found = found or await asyncio.to_thread(_walk, root, match, int(limit))
        if not found:
            return ToolResult(False, f"nothing matching {name!r} under {root}")
        found.sort(reverse=True)
        n = max(1, min(int(limit), 100))
        body = [f"{len(found)} match(es) for {name!r} under {root}:"]
        for mtime, size, p in found[:n]:
            body.append(f"  {datetime.fromtimestamp(mtime):%Y-%m-%d}  "
                        f"{size / 1024:8.0f} KB  {p}")
        return ToolResult(True, "\n".join(body))

    # ---- 20 ------------------------------------------------------------
    @reg.tool("recent_files",
              "Files changed recently under a folder -- for picking up where work left off, "
              "or finding that download whose name has gone.",
              _obj({"where": STR, "hours": INT, "limit": INT}), Tier.SAFE)
    async def recent_files(where: str = "", hours: int = 24,
                           limit: int = 25) -> ToolResult:
        root = Path(where) if where else HOME / "Downloads"
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        cutoff = time.time() - max(1, int(hours)) * 3600
        found = await asyncio.to_thread(_walk, root, lambda f: True, int(limit), cutoff)
        if not found:
            return ToolResult(True, f"nothing changed under {root} in the last {hours}h.")
        found.sort(reverse=True)
        n = max(1, min(int(limit), 100))
        body = [f"{len(found)} file(s) changed under {root} in the last {hours}h:"]
        for mtime, size, p in found[:n]:
            ago = (time.time() - mtime) / 3600
            body.append(f"  {ago:5.1f}h ago  {size / 1024:8.0f} KB  "
                        f"{p.relative_to(root) if root in p.parents else p}")
        return ToolResult(True, "\n".join(body))

    # ---- 21 ------------------------------------------------------------
    @reg.tool("file_info",
              "Everything worth knowing about one file: size, dates, type, and for text "
              "files how many lines and words.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    def file_info(path: str) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return ToolResult(False, f"no such file: {p}")
        st = p.stat()
        body = [f"{p}",
                f"  size:      {st.st_size:,} bytes ({st.st_size / 1024**2:.2f} MB)",
                f"  modified:  {datetime.fromtimestamp(st.st_mtime):%Y-%m-%d %H:%M}",
                f"  created:   {datetime.fromtimestamp(st.st_ctime):%Y-%m-%d %H:%M}",
                f"  type:      {'folder' if p.is_dir() else p.suffix or 'no extension'}"]
        if p.is_dir():
            try:
                kids = list(p.iterdir())
                body.append(f"  contains:  {sum(1 for k in kids if k.is_file())} files, "
                            f"{sum(1 for k in kids if k.is_dir())} folders")
            except OSError:
                pass
        elif p.suffix.lower() in (".txt", ".md", ".py", ".js", ".json", ".csv",
                                  ".yaml", ".yml", ".html", ".css", ".ts", ".ps1"):
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
                body.append(f"  text:      {len(text.splitlines()):,} lines, "
                            f"{len(text.split()):,} words")
            except OSError:
                pass
        return ToolResult(True, "\n".join(body))

    # ---- 22 ------------------------------------------------------------
    @reg.tool("delete_to_bin",
              "Put a file in the recycle bin rather than destroying it, so it can be got "
              "back. Always prefer this to a real delete.",
              _obj({"path": STR}, ["path"]), Tier.DANGEROUS)
    def delete_to_bin(path: str) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return ToolResult(False, f"no such file: {p}")
        ps = (f"Add-Type -AssemblyName Microsoft.VisualBasic; "
              f"[Microsoft.VisualBasic.FileIO.FileSystem]::"
              f"{'DeleteDirectory' if p.is_dir() else 'DeleteFile'}("
              f"{ps_path(p)}, 'OnlyErrorDialogs', 'SendToRecycleBin')")
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                               capture_output=True, text=True, timeout=60)
            if r.returncode != 0:
                return ToolResult(False, (r.stderr or "could not move it")[:400])
            return ToolResult(True, f"{p.name} is in the recycle bin; "
                                    f"restore it from there if that was wrong.")
        except Exception as e:
            return ToolResult(False, f"could not move it to the bin: {e}")

    # ---- 23 ------------------------------------------------------------
    @reg.tool("open_with",
              "Open a file or folder in a particular program, or in whatever Windows uses "
              "for it by default.",
              _obj({"path": STR, "program": STR}, ["path"]), Tier.INSTANT)
    def open_with(path: str, program: str = "") -> ToolResult:
        p = Path(path)
        if not p.exists():
            return ToolResult(False, f"no such file: {p}")
        try:
            if program:
                subprocess.Popen([program, str(p)], creationflags=0x10 if os.name == "nt" else 0)
                return ToolResult(True, f"opened {p.name} in {program}")
            os.startfile(str(p))
            return ToolResult(True, f"opened {p.name}")
        except Exception as e:
            return ToolResult(False, f"could not open it: {e}")

    # ---- 24 ------------------------------------------------------------
    @reg.tool("folder_diff",
              "What differs between two folders: which files only one has, and which they "
              "share but with different contents.",
              _obj({"left": STR, "right": STR}, ["left", "right"]), Tier.SAFE)
    async def folder_diff(left: str, right: str) -> ToolResult:
        a, b = Path(left), Path(right)
        if not a.is_dir() or not b.is_dir():
            return ToolResult(False, "both have to be folders that exist.")

        def listing(root: Path) -> dict[str, tuple[int, float]]:
            out = {}
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in SKIP]
                for f in filenames:
                    p = Path(dirpath) / f
                    try:
                        st = p.stat()
                        out[str(p.relative_to(root))] = (st.st_size, st.st_mtime)
                    except OSError:
                        continue
            return out

        la, lb = await asyncio.gather(asyncio.to_thread(listing, a),
                                      asyncio.to_thread(listing, b))
        only_a = sorted(set(la) - set(lb))
        only_b = sorted(set(lb) - set(la))
        differ = sorted(k for k in set(la) & set(lb) if la[k][0] != lb[k][0])
        body = [f"{a}  vs  {b}",
                f"  only on the left:  {len(only_a)}",
                f"  only on the right: {len(only_b)}",
                f"  different size:    {len(differ)}",
                f"  identical size:    {len(set(la) & set(lb)) - len(differ)}"]
        for label, rows in (("only left", only_a), ("only right", only_b),
                            ("differ", differ)):
            if rows:
                body.append(f"{label}:")
                body += [f"  {r}" for r in rows[:12]]
                if len(rows) > 12:
                    body.append(f"  ... and {len(rows) - 12} more")
        return ToolResult(True, "\n".join(body))
