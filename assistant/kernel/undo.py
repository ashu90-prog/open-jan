"""A copy of every file a tool is about to change, so a mistake can be taken back."""
from __future__ import annotations

import shutil
import time
from pathlib import Path

from .jsonstate import load, update

MAX_FILE = 25 * 1024 * 1024
KEEP = 200


class Undo:
    def __init__(self, logs: Path):
        self.dir = Path(logs) / "undo"
        self.log = self.dir / "changes.json"

    def before(self, tool: str, paths: list[str]) -> None:
        for raw in paths:
            try:
                p = Path(raw).expanduser().resolve()
                if p.is_dir() or (p.exists() and p.stat().st_size > MAX_FILE):
                    continue
                kept = ""
                if p.is_file():
                    self.dir.mkdir(parents=True, exist_ok=True)
                    kept = str(self.dir / f"{time.time_ns()}-{p.name[-60:]}")
                    shutil.copy2(p, kept)
                self._note({"at": time.time(), "tool": tool, "path": str(p), "copy": kept})
            except OSError:
                continue                       # never block the work for the safety net

    def _note(self, row: dict) -> None:
        def add(rows):
            rows = (rows or []) + [row]
            for old in rows[:-KEEP]:
                if old.get("copy"):
                    Path(old["copy"]).unlink(missing_ok=True)
            return rows[-KEEP:]
        update(self.log, add, [])

    def list(self, n: int = 20) -> list[dict]:
        """Changes that can still be taken back, newest first."""
        out = []
        for r in reversed(load(self.log, []) or []):
            p = Path(r["path"])
            if r.get("undone") or (not r["copy"] and not p.exists()):
                continue
            out.append(r)
        return out[:n]

    def undo(self, which: int = 1) -> str:
        rows = self.list(50)
        if not 1 <= which <= len(rows):
            return "there is nothing recorded to undo"
        r = rows[which - 1]
        p = Path(r["path"])
        # What is there now is kept too, so an undo can itself be undone.
        self.before("undo", [r["path"]])
        if r["copy"]:
            if not Path(r["copy"]).exists():
                return f"the saved copy of {p.name} is gone"
            shutil.copy2(r["copy"], p)
            msg = f"put {p} back as it was before {r['tool']}"
        else:
            bin_ = self.dir / f"{time.time_ns()}-created-{p.name[-60:]}"
            shutil.move(str(p), str(bin_))
            msg = f"{p.name} did not exist before {r['tool']}, so it was moved to {bin_}"

        def mark(rows_):
            for x in rows_ or []:
                if x["at"] == r["at"] and x["path"] == r["path"]:
                    x["undone"] = True
            return rows_
        update(self.log, mark, [])
        return msg
