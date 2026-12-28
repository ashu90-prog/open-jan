"""Bulk file work: sorting, splitting, joining, converting."""

from __future__ import annotations

import asyncio
import csv
import io
import json
import os
import shutil
from collections import Counter, defaultdict
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

KINDS = {
    "images": {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".heic", ".svg",
               ".tiff"},
    "documents": {".pdf", ".doc", ".docx", ".txt", ".md", ".rtf", ".odt", ".pptx",
                  ".ppt", ".xlsx", ".xls", ".csv"},
    "audio": {".mp3", ".wav", ".flac", ".m4a", ".ogg", ".aac", ".wma"},
    "video": {".mp4", ".mkv", ".avi", ".mov", ".webm", ".wmv", ".flv"},
    "archives": {".zip", ".rar", ".7z", ".tar", ".gz", ".bz2", ".xz"},
    "installers": {".exe", ".msi", ".appx", ".msix"},
    "code": {".py", ".js", ".ts", ".java", ".c", ".cpp", ".cs", ".go", ".rs",
             ".rb", ".php", ".html", ".css", ".json", ".yaml", ".yml", ".sh",
             ".ps1"},
}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _kind_of(suffix: str) -> str:
    s = suffix.lower()
    for name, exts in KINDS.items():
        if s in exts:
            return name
    return "other"


def register_files3(reg: Registry, ctx) -> None:

    @reg.tool("sort_into_folders",
              "Tidy a folder by putting files into subfolders by kind -- images, "
              "documents, audio, video, archives. Reports first; moves only when told.",
              _obj({"folder": STR, "confirm": BOOL}, ["folder"]), Tier.DANGEROUS)
    async def sort_into_folders(folder: str, confirm: bool = False) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        files = [p for p in root.iterdir() if p.is_file()]
        if not files:
            return ToolResult(True, f"no loose files in {root}.")
        groups: dict[str, list[Path]] = defaultdict(list)
        for p in files:
            groups[_kind_of(p.suffix)].append(p)
        body = [f"{len(files)} loose file(s) in {root}:"]
        for kind, ps in sorted(groups.items(), key=lambda kv: -len(kv[1])):
            body.append(f"  {kind:<12} {len(ps)} file(s)")
        if not confirm:
            return ToolResult(True, "\n".join(body)
                              + "\n\nNothing moved. Call again with confirm to "
                                "sort them into subfolders.")
        moved, failed = 0, 0
        for kind, ps in groups.items():
            dest = root / kind
            dest.mkdir(exist_ok=True)
            for p in ps:
                try:
                    target = dest / p.name
                    i = 1
                    while target.exists():
                        target = dest / f"{p.stem} ({i}){p.suffix}"
                        i += 1
                    shutil.move(str(p), str(target))
                    moved += 1
                except Exception:
                    failed += 1
        return ToolResult(True, f"moved {moved} file(s) into "
                                f"{len(groups)} subfolder(s)"
                          + (f"; {failed} could not be moved" if failed else "")
                          + ". Nothing was deleted.")

    @reg.tool("flatten_folder",
              "Bring every file out of nested subfolders into one place, renaming any "
              "clashes rather than overwriting.",
              _obj({"folder": STR, "confirm": BOOL}, ["folder"]), Tier.DANGEROUS)
    async def flatten_folder(folder: str, confirm: bool = False) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        nested = [p for p in root.rglob("*") if p.is_file() and p.parent != root]
        if not nested:
            return ToolResult(True, f"{root} has no nested files.")
        names = Counter(p.name for p in nested)
        clashes = sum(1 for n, c in names.items() if c > 1)
        if not confirm:
            return ToolResult(True, f"{len(nested)} file(s) in subfolders of {root}"
                              + (f", {clashes} name(s) appear more than once "
                                 f"and would be renamed" if clashes else "")
                              + "\n\nNothing moved. Call again with confirm.")
        moved, failed = 0, 0
        for p in nested:
            try:
                target = root / p.name
                i = 1
                while target.exists():
                    target = root / f"{p.stem} ({i}){p.suffix}"
                    i += 1
                shutil.move(str(p), str(target))
                moved += 1
            except Exception:
                failed += 1
        empties = [d for d in sorted(root.rglob("*"), reverse=True)
                   if d.is_dir() and not any(d.iterdir())]
        for d in empties:
            try:
                d.rmdir()
            except OSError:
                pass
        return ToolResult(True, f"moved {moved} file(s) up into {root}"
                          + (f"; {failed} failed" if failed else "")
                          + f"; removed {len(empties)} empty folder(s).")

    @reg.tool("csv_to_json", "Turn a CSV file into JSON.",
              _obj({"path": STR, "out": STR, "limit": INT}, ["path"]), Tier.WRITE)
    def csv_to_json(path: str, out: str = "", limit: int = 0) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
            rows = list(csv.DictReader(io.StringIO(text)))
        except Exception as e:
            return ToolResult(False, f"could not read the CSV: {e}")
        if not rows:
            return ToolResult(False, "the CSV has no data rows.")
        if limit:
            rows = rows[:int(limit)]
        dest = Path(out) if out else p.with_suffix(".json")
        dest.write_text(json.dumps(rows, indent=2, ensure_ascii=False),
                        encoding="utf-8")
        return ToolResult(True, f"{len(rows)} row(s), {len(rows[0])} column(s) "
                                f"-> {dest}\n  columns: "
                                f"{', '.join(list(rows[0])[:12])}")

    @reg.tool("json_to_csv", "Turn a JSON array of objects into a CSV file.",
              _obj({"path": STR, "out": STR}, ["path"]), Tier.WRITE)
    def json_to_csv(path: str, out: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            data = json.loads(p.read_text(encoding="utf-8", errors="replace"))
        except Exception as e:
            return ToolResult(False, f"not valid JSON: {e}")
        if isinstance(data, dict):
            # A single object, or a wrapper with one list inside it.
            lists = [v for v in data.values() if isinstance(v, list)]
            data = lists[0] if len(lists) == 1 else [data]
        if not isinstance(data, list) or not data:
            return ToolResult(False, "that JSON is not a list of records.")
        if not all(isinstance(r, dict) for r in data):
            return ToolResult(False, "the list has to contain objects to become rows.")
        cols: list[str] = []
        for r in data:
            for k in r:
                if k not in cols:
                    cols.append(k)
        dest = Path(out) if out else p.with_suffix(".csv")
        with open(dest, "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols, extrasaction="ignore")
            w.writeheader()
            for r in data:
                w.writerow({k: r.get(k, "") for k in cols})
        return ToolResult(True, f"{len(data)} row(s) -> {dest}\n"
                                f"  columns: {', '.join(cols[:12])}")

    @reg.tool("split_file",
              "Break a large text file into numbered parts, by lines or by size.",
              _obj({"path": STR, "lines": INT, "mb": INT}, ["path"]), Tier.WRITE)
    async def split_file(path: str, lines: int = 0, mb: int = 0) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        if not lines and not mb:
            lines = 10000

        def _do():
            parts, n = [], 0
            if lines:
                buf: list[str] = []
                with open(p, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        buf.append(line)
                        if len(buf) >= int(lines):
                            n += 1
                            q = p.with_name(f"{p.stem}-part{n}{p.suffix}")
                            q.write_text("".join(buf), encoding="utf-8")
                            parts.append(q)
                            buf = []
                if buf:
                    n += 1
                    q = p.with_name(f"{p.stem}-part{n}{p.suffix}")
                    q.write_text("".join(buf), encoding="utf-8")
                    parts.append(q)
            else:
                chunk = int(mb) * 1024 * 1024
                with open(p, "rb") as fh:
                    while True:
                        data = fh.read(chunk)
                        if not data:
                            break
                        n += 1
                        q = p.with_name(f"{p.stem}-part{n}{p.suffix}")
                        q.write_bytes(data)
                        parts.append(q)
            return parts

        parts = await asyncio.to_thread(_do)
        if not parts:
            return ToolResult(False, "nothing to split -- the file is empty.")
        return ToolResult(True, f"{p.name} -> {len(parts)} part(s):\n"
                          + "\n".join(f"  {q.name}  "
                                      f"({q.stat().st_size / 1024:.0f} KB)"
                                      for q in parts[:12]))

    @reg.tool("join_files",
              "Join text files back together in name order, into one file.",
              _obj({"folder": STR, "pattern": STR, "out": STR},
                   ["folder", "pattern"]), Tier.WRITE)
    async def join_files(folder: str, pattern: str, out: str = "") -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        parts = sorted(root.glob(pattern))
        if not parts:
            return ToolResult(False, f"nothing matches {pattern!r} in {root}.")
        dest = Path(out) if out else root / "joined.txt"

        def _do():
            total = 0
            with open(dest, "wb") as fh:
                for q in parts:
                    data = q.read_bytes()
                    fh.write(data)
                    total += len(data)
            return total

        total = await asyncio.to_thread(_do)
        return ToolResult(True, f"joined {len(parts)} file(s) -> {dest} "
                                f"({total / 1024**2:.1f} MB)\n"
                          + "\n".join(f"  {q.name}" for q in parts[:10]))

    @reg.tool("rename_sequential",
              "Rename files in a folder to a tidy numbered sequence -- holiday-001.jpg, "
              "holiday-002.jpg. Shows the plan before doing it.",
              _obj({"folder": STR, "prefix": STR, "pattern": STR, "start": INT,
                    "confirm": BOOL}, ["folder", "prefix"]), Tier.DANGEROUS)
    async def rename_sequential(folder: str, prefix: str, pattern: str = "*",
                                start: int = 1, confirm: bool = False) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        files = sorted(p for p in root.glob(pattern) if p.is_file())
        if not files:
            return ToolResult(False, f"nothing matches {pattern!r} in {root}.")
        width = max(3, len(str(len(files) + int(start))))
        plan = [(p, root / f"{prefix}-{i:0{width}d}{p.suffix.lower()}")
                for i, p in enumerate(files, int(start))]
        clashes = [n for _o, n in plan if n.exists() and n not in
                   {o for o, _n in plan}]
        if not confirm:
            body = [f"{len(plan)} file(s) would be renamed:"]
            body += [f"  {o.name}  ->  {n.name}" for o, n in plan[:12]]
            if len(plan) > 12:
                body.append(f"  ... and {len(plan) - 12} more")
            if clashes:
                body.append(f"WARNING: {len(clashes)} target name(s) already exist.")
            body.append("\nNothing renamed. Call again with confirm.")
            return ToolResult(True, "\n".join(body))
        if clashes:
            return ToolResult(False, f"{len(clashes)} target name(s) already exist; "
                                     f"renaming would overwrite them. Move them "
                                     f"first.")
        # Two passes through temporary names, so a->b and b->a cannot collide.
        done = 0
        try:
            for i, (o, _n) in enumerate(plan):
                o.rename(root / f".__rename_{i}.tmp")
            for i, (_o, n) in enumerate(plan):
                (root / f".__rename_{i}.tmp").rename(n)
                done += 1
        except Exception as e:
            return ToolResult(False, f"renamed {done} then stopped: {e}. "
                                     f"Any file left as .__rename_*.tmp needs "
                                     f"putting back by hand.")
        return ToolResult(True, f"renamed {done} file(s) to {prefix}-NNN.")

    @reg.tool("empty_folders",
              "Find folders with nothing in them, and optionally remove them.",
              _obj({"folder": STR, "remove": BOOL}, ["folder"]), Tier.DANGEROUS)
    async def empty_folders(folder: str, remove: bool = False) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        def _find():
            out = []
            for d in sorted(root.rglob("*"), reverse=True):
                try:
                    if d.is_dir() and not any(d.iterdir()):
                        out.append(d)
                except OSError:
                    continue
            return out

        empties = await asyncio.to_thread(_find)
        if not empties:
            return ToolResult(True, f"no empty folders under {root}.")
        if not remove:
            return ToolResult(True, f"{len(empties)} empty folder(s):\n"
                              + "\n".join(f"  {d.relative_to(root)}"
                                          for d in empties[:20])
                              + "\n\nNothing removed. Call again with remove.")
        gone = 0
        for d in empties:
            try:
                d.rmdir()
                gone += 1
            except OSError:
                continue
        return ToolResult(True, f"removed {gone} empty folder(s).")

    @reg.tool("count_code",
              "How much code a project is made of, by language, ignoring the build "
              "output and dependencies.",
              _obj({"folder": STR}, ["folder"]), Tier.SAFE)
    async def count_code(folder: str) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        skip = {".git", "node_modules", "__pycache__", ".venv", "dist", "build",
                ".pytest_cache", ".next", "vendor"}
        langs = {".py": "Python", ".js": "JavaScript", ".ts": "TypeScript",
                 ".tsx": "TypeScript", ".jsx": "JavaScript", ".java": "Java",
                 ".cs": "C#", ".go": "Go", ".rs": "Rust", ".rb": "Ruby",
                 ".c": "C", ".cpp": "C++", ".h": "C header", ".php": "PHP",
                 ".html": "HTML", ".css": "CSS", ".ps1": "PowerShell",
                 ".sh": "Shell", ".sql": "SQL", ".md": "Markdown",
                 ".yaml": "YAML", ".yml": "YAML", ".json": "JSON"}

        def _count():
            by: dict[str, list[int]] = defaultdict(lambda: [0, 0, 0])
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in skip]
                for f in filenames:
                    lang = langs.get(Path(f).suffix.lower())
                    if not lang:
                        continue
                    p = Path(dirpath) / f
                    try:
                        lines = p.read_text(encoding="utf-8",
                                            errors="replace").splitlines()
                    except OSError:
                        continue
                    blank = sum(1 for l in lines if not l.strip())
                    rec = by[lang]
                    rec[0] += 1
                    rec[1] += len(lines)
                    rec[2] += blank
            return by

        by = await asyncio.to_thread(_count)
        if not by:
            return ToolResult(True, f"no recognised source files under {root}.")
        rows = sorted(by.items(), key=lambda kv: -kv[1][1])
        total_files = sum(v[0] for v in by.values())
        total_lines = sum(v[1] for v in by.values())
        body = [f"{root.name}: {total_files:,} files, {total_lines:,} lines",
                ""]
        for lang, (files, lines, blank) in rows:
            body.append(f"  {lang:<14} {files:>5} files  {lines:>8,} lines  "
                        f"({lines - blank:,} non-blank)")
        return ToolResult(True, "\n".join(body))

    @reg.tool("move_files",
              "Move or copy files matching a pattern into another folder, renaming rather "
              "than overwriting anything already there.",
              _obj({"from_folder": STR, "to_folder": STR, "pattern": STR,
                    "copy": BOOL, "confirm": BOOL},
                   ["from_folder", "to_folder", "pattern"]), Tier.DANGEROUS)
    async def move_files(from_folder: str, to_folder: str, pattern: str,
                         copy: bool = False, confirm: bool = False) -> ToolResult:
        src, dst = Path(from_folder), Path(to_folder)
        if not src.is_dir():
            return ToolResult(False, f"no such folder: {src}")
        files = sorted(p for p in src.glob(pattern) if p.is_file())
        if not files:
            return ToolResult(False, f"nothing matches {pattern!r} in {src}.")
        verb = "copy" if copy else "move"
        total = sum(p.stat().st_size for p in files)
        if not confirm:
            body = [f"would {verb} {len(files)} file(s) "
                    f"({total / 1024**2:.1f} MB) to {dst}:"]
            body += [f"  {p.name}" for p in files[:15]]
            if len(files) > 15:
                body.append(f"  ... and {len(files) - 15} more")
            if not dst.exists():
                body.append(f"({dst} would be created)")
            body.append(f"\nNothing {verb}d. Call again with confirm.")
            return ToolResult(True, "\n".join(body))
        dst.mkdir(parents=True, exist_ok=True)

        def _do():
            done, failed = 0, 0
            for p in files:
                try:
                    target = dst / p.name
                    i = 1
                    while target.exists():
                        target = dst / f"{p.stem} ({i}){p.suffix}"
                        i += 1
                    if copy:
                        shutil.copy2(str(p), str(target))
                    else:
                        shutil.move(str(p), str(target))
                    done += 1
                except Exception:
                    failed += 1
            return done, failed

        done, failed = await asyncio.to_thread(_do)
        return ToolResult(True, f"{verb}d {done} file(s) to {dst}"
                          + (f"; {failed} failed" if failed else "")
                          + ("" if copy else ". The originals are gone from "
                                             f"{src}."))
