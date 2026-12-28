"""Files and documents: reading the formats a person actually has.

A vault full of markdown is no use when the thing you need is in a PDF, a
spreadsheet or a zip. Everything here is local and needs no model.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from collections import defaultdict
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_files(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    @reg.tool("read_pdf", "Read the text out of a PDF.",
              _obj({"path": STR, "pages": STR, "max_chars": INT}, ["path"]), Tier.SAFE)
    def read_pdf(path: str, pages: str = "", max_chars: int = 6000) -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            from pypdf import PdfReader
        except ImportError:
            return ToolResult(False, "needs pypdf:  pip install pypdf")
        with p.open("rb") as fh:
            if b"%PDF" not in fh.read(1024):
                return ToolResult(False, f"{p.name} is not a PDF.")
        try:
            r = PdfReader(str(p))
            want = range(len(r.pages))
            if pages:
                m = re.match(r"(\d+)\s*-\s*(\d+)", pages)
                want = (range(int(m[1]) - 1, min(int(m[2]), len(r.pages)))
                        if m else [int(pages) - 1])
            text = "\n".join((r.pages[i].extract_text() or "") for i in want
                             if 0 <= i < len(r.pages))
        except Exception as e:
            return ToolResult(False, f"could not read it: {e}")
        return ToolResult(True, f"[{p.name}, {len(r.pages)} pages]\n"
                                + " ".join(text.split())[:max_chars])

    @reg.tool("read_table",
              "Read a CSV or Excel file: columns, row count and a sample.",
              _obj({"path": STR, "rows": INT}, ["path"]), Tier.SAFE)
    def read_table(path: str, rows: int = 12) -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            if p.suffix.lower() in (".xlsx", ".xlsm"):
                try:
                    from openpyxl import load_workbook
                except ImportError:
                    return ToolResult(False, "needs openpyxl:  pip install openpyxl")
                wb = load_workbook(str(p), read_only=True, data_only=True)
                ws = wb[wb.sheetnames[0]]
                data = [[("" if c is None else str(c)) for c in r]
                        for r in ws.iter_rows(max_row=int(rows) + 1, values_only=True)]
                total = ws.max_row
                wb.close()
            else:
                with p.open(newline="", encoding="utf-8", errors="replace") as fh:
                    rd = list(csv.reader(fh))
                data, total = rd[:int(rows) + 1], len(rd)
        except Exception as e:
            return ToolResult(False, f"could not read it: {e}")
        if not data:
            return ToolResult(True, "the file is empty")
        head = data[0]
        out = [f"{p.name}: {total} rows, {len(head)} columns",
               "columns: " + ", ".join(str(h)[:24] for h in head), ""]
        out += ["  " + " | ".join(str(c)[:18] for c in r) for r in data[1:]]
        return ToolResult(True, "\n".join(out))

    @reg.tool("diff_files", "Show what differs between two text files.",
              _obj({"a": STR, "b": STR, "context": INT}, ["a", "b"]), Tier.SAFE)
    def diff_files(a: str, b: str, context: int = 2) -> ToolResult:
        import difflib
        pa, pb = Path(a).expanduser(), Path(b).expanduser()
        for p in (pa, pb):
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
        d = list(difflib.unified_diff(
            pa.read_text(encoding="utf-8", errors="replace").splitlines(),
            pb.read_text(encoding="utf-8", errors="replace").splitlines(),
            pa.name, pb.name, n=int(context), lineterm=""))
        return ToolResult(True, "\n".join(d[:200]) or "the files are identical")

    @reg.tool("find_duplicates",
              "Find duplicate files by content, so space can be reclaimed safely.",
              _obj({"folder": STR, "min_mb": INT}, ["folder"]), Tier.SAFE)
    def find_duplicates(folder: str, min_mb: int = 1) -> ToolResult:
        root = Path(folder).expanduser()
        if not root.is_dir():
            return ToolResult(False, f"not a folder: {root}")
        floor = int(min_mb) * 1024 * 1024
        # Group by size first: hashing every file would be absurd, and two
        # files of different sizes can never be identical.
        by_size = defaultdict(list)
        for f in root.rglob("*"):
            try:
                if f.is_file() and f.stat().st_size >= floor:
                    by_size[f.stat().st_size].append(f)
            except OSError:
                continue
        groups, wasted = [], 0
        for size, files in by_size.items():
            if len(files) < 2:
                continue
            seen = defaultdict(list)
            for f in files:
                try:
                    h = hashlib.sha1(f.read_bytes()[:1 << 20]).hexdigest()
                except OSError:
                    continue
                seen[h].append(f)
            for h, same in seen.items():
                if len(same) > 1:
                    wasted += size * (len(same) - 1)
                    groups.append((size, same))
        if not groups:
            return ToolResult(True, f"no duplicates over {min_mb} MB in {root}")
        groups.sort(key=lambda g: -g[0] * (len(g[1]) - 1))
        out = [f"{len(groups)} duplicate set(s), about "
               f"{wasted / 2**20:.0f} MB reclaimable:"]
        for size, same in groups[:10]:
            out.append(f"  {size / 2**20:.1f} MB x{len(same)}")
            out += [f"     {f}" for f in same[:4]]
        return ToolResult(True, "\n".join(out))

    @reg.tool("bulk_rename",
              "Rename many files at once using a pattern. Always previews first; pass "
              "apply:true to actually do it.",
              _obj({"folder": STR, "find": STR, "replace": STR, "apply": BOOL},
                   ["folder", "find", "replace"]), Tier.WRITE)
    def bulk_rename(folder: str, find: str, replace: str, apply: bool = False) -> ToolResult:
        root = Path(folder).expanduser()
        if not root.is_dir():
            return ToolResult(False, f"not a folder: {root}")
        plan = []
        for f in sorted(root.iterdir()):
            if not f.is_file() or find not in f.name:
                continue
            plan.append((f, f.with_name(f.name.replace(find, replace))))
        if not plan:
            return ToolResult(True, f"nothing matching {find!r}")
        clash = [n for _, n in plan if n.exists()]
        if clash:
            return ToolResult(False, f"refusing: {len(clash)} target name(s) already "
                                     f"exist, e.g. {clash[0].name}")
        lines = [f"  {o.name}  ->  {n.name}" for o, n in plan[:20]]
        if not apply:
            return ToolResult(True, f"would rename {len(plan)} file(s) "
                                    f"(pass apply:true to do it):\n" + "\n".join(lines))
        for o, n in plan:
            o.rename(n)
        return ToolResult(True, f"renamed {len(plan)} file(s):\n" + "\n".join(lines))

    @reg.tool("zip_files", "Zip a folder or a set of files.",
              _obj({"source": STR, "out": STR}, ["source"]), Tier.WRITE)
    def zip_files(source: str, out: str = "") -> ToolResult:
        src = Path(source).expanduser()
        if not src.exists():
            return ToolResult(False, f"no such path: {src}")
        dest = Path(out).expanduser() if out else src.with_suffix(".zip")
        n = 0
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            if src.is_file():
                z.write(src, src.name); n = 1
            else:
                for f in src.rglob("*"):
                    if f.is_file():
                        z.write(f, f.relative_to(src)); n += 1
        return ToolResult(True, f"zipped {n} file(s) -> {dest} "
                                f"({dest.stat().st_size / 2**20:.1f} MB)")

    @reg.tool("unzip", "Extract a zip archive.",
              _obj({"path": STR, "into": STR}, ["path"]), Tier.WRITE)
    def unzip(path: str, into: str = "") -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        if not zipfile.is_zipfile(p):
            return ToolResult(False, f"{p.name} is not a zip file.")
        dest = Path(into).expanduser() if into else p.with_suffix("")
        dest.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(p) as z:
            # Never let an archive write outside the destination.
            safe = [m for m in z.namelist()
                    if not (Path(m).is_absolute() or ".." in Path(m).parts)]
            z.extractall(dest, members=safe)
        return ToolResult(True, f"extracted {len(safe)} entries to {dest}")

    @reg.tool("format_json", "Tidy or check a JSON file, or JSON pasted in.",
              _obj({"text": STR, "path": STR, "write": BOOL}), Tier.SAFE)
    def format_json(text: str = "", path: str = "", write: bool = False) -> ToolResult:
        raw = text
        p = Path(path).expanduser() if path else None
        if p is not None and not raw:
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            raw = p.read_text(encoding="utf-8", errors="replace")
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as e:
            return ToolResult(False, f"invalid JSON at line {e.lineno}, "
                                     f"column {e.colno}: {e.msg}")
        pretty = json.dumps(data, indent=2, ensure_ascii=False)
        if write and p is not None:
            p.write_text(pretty, encoding="utf-8")
            return ToolResult(True, f"valid; rewrote {p} ({len(pretty)} chars)")
        return ToolResult(True, f"valid JSON\n{pretty[:4000]}")

    @reg.tool("watch_folder",
              "Watch a folder and report what changed since the last check — new, "
              "modified or deleted files.", _obj({"folder": STR}, ["folder"]), Tier.SAFE)
    def watch_folder(folder: str) -> ToolResult:
        root = Path(folder).expanduser()
        if not root.is_dir():
            return ToolResult(False, f"not a folder: {root}")
        store = getattr(ctx, "_watch", None)
        if store is None:
            store = ctx._watch = {}
        now = {}
        for f in root.rglob("*"):
            try:
                if f.is_file():
                    now[str(f)] = f.stat().st_mtime
            except OSError:
                continue
        before = store.get(str(root))
        store[str(root)] = now
        if before is None:
            return ToolResult(True, f"watching {root} — {len(now)} files. "
                                    f"Ask again to see what changed.")
        new = [k for k in now if k not in before]
        gone = [k for k in before if k not in now]
        changed = [k for k in now if k in before and now[k] > before[k]]
        if not (new or gone or changed):
            return ToolResult(True, f"nothing changed in {root}")
        out = []
        for label, items in (("new", new), ("modified", changed), ("deleted", gone)):
            if items:
                out.append(f"{label} ({len(items)}):")
                out += [f"  {Path(i).name}" for i in items[:8]]
        return ToolResult(True, "\n".join(out))
