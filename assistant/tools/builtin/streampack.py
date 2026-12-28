"""Working on files too big to hold in memory.

Most of Jan's file tools read a whole file into a string. That is fine for a
note and ruinous for a 2 GB log: a 500 MB file becomes a 500 MB string, plus
a list of its lines, plus whatever is built from them. Everything here reads
in fixed-size pieces and keeps only what it must, so the memory used stays
flat however large the file is.
"""

from __future__ import annotations

import asyncio
import hashlib
import heapq
import os
import re
from collections import Counter, deque
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}

CHUNK = 1 << 20          # 1 MiB: large enough to be fast, small enough to forget


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.1f} {unit}" if unit != "B" else f"{int(n)} B"
        n /= 1024
    return f"{n:.1f} TB"


def register_stream(reg: Registry, ctx) -> None:

    @reg.tool("tail_file",
              "The last lines of a file of any size, read from the end rather than by "
              "loading the whole thing. Works on a multi-gigabyte log.",
              _obj({"path": STR, "lines": INT}, ["path"]), Tier.SAFE)
    async def tail_file(path: str, lines: int = 40) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        n = max(1, min(int(lines), 2000))

        def _do():
            size = p.stat().st_size
            want, buf, pos = n + 1, b"", size
            # Walk backwards a block at a time until enough newlines are held.
            with open(p, "rb") as fh:
                while pos > 0 and buf.count(b"\n") < want:
                    step = min(CHUNK, pos)
                    pos -= step
                    fh.seek(pos)
                    buf = fh.read(step) + buf
            text = buf.decode("utf-8", "replace")
            return size, text.splitlines()[-n:]

        size, out = await asyncio.to_thread(_do)
        return ToolResult(True, f"{p.name} ({_human(size)}), last {len(out)} line(s):\n"
                          + "\n".join(f"  {l[:200]}" for l in out))

    @reg.tool("head_file",
              "The first lines of a file, read without loading the rest.",
              _obj({"path": STR, "lines": INT}, ["path"]), Tier.SAFE)
    async def head_file(path: str, lines: int = 40) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        n = max(1, min(int(lines), 2000))

        def _do():
            out = []
            with open(p, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh):
                    if i >= n:
                        break
                    out.append(line.rstrip("\n"))
            return out

        out = await asyncio.to_thread(_do)
        return ToolResult(True, f"{p.name}, first {len(out)} line(s):\n"
                          + "\n".join(f"  {l[:200]}" for l in out))

    @reg.tool("grep_file",
              "Search a file of any size for a pattern and show the matching lines. "
              "Streams the file, so memory stays flat however big it is.",
              _obj({"path": STR, "pattern": STR, "regex": BOOL, "limit": INT,
                    "ignore_case": BOOL}, ["path", "pattern"]), Tier.SAFE)
    async def grep_file(path: str, pattern: str, regex: bool = False,
                        limit: int = 50, ignore_case: bool = True) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        n = max(1, min(int(limit), 500))
        try:
            rx = re.compile(pattern if regex else re.escape(pattern),
                            re.I if ignore_case else 0)
        except re.error as e:
            return ToolResult(False, f"that is not a valid pattern: {e}")

        def _do():
            hits, total, scanned = [], 0, 0
            with open(p, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    scanned = i
                    if rx.search(line):
                        total += 1
                        if len(hits) < n:
                            hits.append((i, line.rstrip("\n")))
            return hits, total, scanned

        hits, total, scanned = await asyncio.to_thread(_do)
        if not total:
            return ToolResult(False, f"{pattern!r} is not in {p.name} "
                                     f"({scanned:,} lines searched).")
        body = [f"{total:,} match(es) in {scanned:,} lines of {p.name}:"]
        body += [f"  {i}: {l[:180]}" for i, l in hits]
        if total > len(hits):
            body.append(f"  ... {total - len(hits):,} more not shown")
        return ToolResult(True, "\n".join(body))

    @reg.tool("file_summary",
              "Describe a file without loading it: size, line count, longest line, "
              "encoding trouble and a sample. Safe on anything.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    async def file_summary(path: str) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")

        def _do():
            size = p.stat().st_size
            lines = longest = blank = bad = 0
            first, last = [], deque(maxlen=3)
            with open(p, "rb") as fh:
                tail = b""
                while True:
                    block = fh.read(CHUNK)
                    if not block:
                        break
                    lines += block.count(b"\n")
                    try:
                        block.decode("utf-8")
                    except UnicodeDecodeError:
                        bad += 1
                    tail = block[-4096:]
            # A cheap second pass for shape, bounded by the line limit.
            with open(p, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh):
                    if i < 3:
                        first.append(line.rstrip("\n"))
                    last.append(line.rstrip("\n"))
                    longest = max(longest, len(line))
                    if not line.strip():
                        blank += 1
                    if i > 2_000_000:
                        break
            return size, lines, longest, blank, bad, first, list(last)

        (size, lines, longest, blank, bad,
         first, last) = await asyncio.to_thread(_do)
        body = [f"{p}",
                f"  size:         {_human(size)} ({size:,} bytes)",
                f"  lines:        {lines:,}",
                f"  blank lines:  {blank:,}",
                f"  longest line: {longest:,} characters",
                f"  encoding:     "
                + ("clean UTF-8" if not bad else
                   f"{bad} block(s) are not valid UTF-8 -- probably binary")]
        if first:
            body.append("  first lines:")
            body += [f"    {l[:120]}" for l in first]
        if last:
            body.append("  last lines:")
            body += [f"    {l[:120]}" for l in last]
        return ToolResult(True, "\n".join(body))

    @reg.tool("hash_large_file",
              "Checksum a file of any size, read a megabyte at a time so a 10 GB file "
              "costs no more memory than a 10 KB one.",
              _obj({"path": STR, "algorithm": STR}, ["path"]), Tier.SAFE)
    async def hash_large_file(path: str, algorithm: str = "sha256") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        alg = algorithm.lower().replace("-", "")
        if alg not in hashlib.algorithms_available:
            return ToolResult(False, f"unknown algorithm {algorithm!r}.")

        def _do():
            h = hashlib.new(alg)
            seen = 0
            with open(p, "rb") as fh:
                while True:
                    block = fh.read(CHUNK)
                    if not block:
                        break
                    h.update(block)
                    seen += len(block)
            return h.hexdigest(), seen

        digest, seen = await asyncio.to_thread(_do)
        return ToolResult(True, f"{p.name}  {_human(seen)}\n  {alg}: {digest}")

    @reg.tool("sample_lines",
              "A spread of lines from across a big file -- beginning, middle and end -- "
              "so its shape can be judged without reading it.",
              _obj({"path": STR, "count": INT}, ["path"]), Tier.SAFE)
    async def sample_lines(path: str, count: int = 15) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        n = max(3, min(int(count), 200))

        def _do():
            # Reservoir sampling: one pass, n lines held, whatever the size.
            import random
            keep: list[tuple[int, str]] = []
            total = 0
            rng = random.Random(0)      # deterministic, so repeat calls agree
            with open(p, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    total = i
                    if len(keep) < n:
                        keep.append((i, line.rstrip("\n")))
                    else:
                        j = rng.randrange(i)
                        if j < n:
                            keep[j] = (i, line.rstrip("\n"))
            keep.sort()
            return keep, total

        keep, total = await asyncio.to_thread(_do)
        if not total:
            return ToolResult(True, f"{p.name} is empty.")
        return ToolResult(True, f"{len(keep)} line(s) sampled from {total:,} "
                                f"in {p.name}:\n"
                          + "\n".join(f"  {i}: {l[:170]}" for i, l in keep))

    @reg.tool("count_matches",
              "Count how often each of several patterns appears in a big file, in one "
              "pass. For picking the needle out of a log.",
              _obj({"path": STR, "patterns": {"type": "array", "items": STR}},
                   ["path", "patterns"]), Tier.SAFE)
    async def count_matches(path: str, patterns: list) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        pats = [str(x) for x in (patterns or []) if str(x).strip()]
        if not pats:
            return ToolResult(False, "give at least one pattern.")
        try:
            rxs = [(pat, re.compile(re.escape(pat), re.I)) for pat in pats[:20]]
        except re.error as e:
            return ToolResult(False, str(e))

        def _do():
            counts = Counter()
            lines = 0
            with open(p, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    lines += 1
                    for pat, rx in rxs:
                        if rx.search(line):
                            counts[pat] += 1
            return counts, lines

        counts, lines = await asyncio.to_thread(_do)
        body = [f"{lines:,} lines of {p.name}:"]
        for pat, _rx in rxs:
            c = counts.get(pat, 0)
            body.append(f"  {c:>9,}  {pat[:60]}"
                        + ("" if c else "   (not present)"))
        return ToolResult(True, "\n".join(body))

    @reg.tool("top_lines",
              "The most common lines in a big file -- repeated errors in a log, "
              "duplicate rows in an export.",
              _obj({"path": STR, "top": INT, "normalise": BOOL}, ["path"]), Tier.SAFE)
    async def top_lines(path: str, top: int = 15,
                        normalise: bool = True) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        n = max(1, min(int(top), 100))

        def _do():
            # Counting distinct lines is the one thing here that can grow, so
            # it is capped: above the cap the rarest are dropped, which keeps
            # the common ones exact.
            counts: Counter = Counter()
            lines = 0
            with open(p, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    lines += 1
                    key = line.strip()
                    if normalise:
                        # Timestamps and ids differ every time; without this
                        # every log line looks unique.
                        key = re.sub(r"\d{4}-\d{2}-\d{2}[T ]?[\d:.]*", "<date>", key)
                        key = re.sub(r"\b[0-9a-f]{8,}\b", "<id>", key)
                        key = re.sub(r"\b\d+\b", "<n>", key)
                    if not key:
                        continue
                    counts[key[:300]] += 1
                    if len(counts) > 200_000:
                        for k, c in list(counts.items()):
                            if c < 2:
                                del counts[k]
            return counts, lines

        counts, lines = await asyncio.to_thread(_do)
        if not counts:
            return ToolResult(True, f"{p.name} has no non-blank lines.")
        body = [f"{lines:,} lines, {len(counts):,} distinct"
                + (" (numbers and dates folded together)" if normalise else "")
                + ":"]
        for text, c in counts.most_common(n):
            body.append(f"  {c:>8,}x  {text[:150]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("dedupe_file",
              "Write a copy of a file with duplicate lines removed, streaming it so the "
              "original's size does not matter.",
              _obj({"path": STR, "out": STR, "keep_order": BOOL}, ["path"]),
              Tier.WRITE)
    async def dedupe_file(path: str, out: str = "",
                          keep_order: bool = True) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        dest = Path(out) if out else p.with_name(f"{p.stem}-unique{p.suffix}")

        def _do():
            # Only a hash of each line is held, not the line, so the memory
            # cost is 16 bytes a distinct line rather than its full length.
            seen: set[bytes] = set()
            kept = dropped = 0
            with open(p, encoding="utf-8", errors="replace") as src, \
                    open(dest, "w", encoding="utf-8") as dst:
                for line in src:
                    digest = hashlib.blake2b(line.strip().encode("utf-8",
                                                                "replace"),
                                             digest_size=16).digest()
                    if digest in seen:
                        dropped += 1
                        continue
                    seen.add(digest)
                    dst.write(line)
                    kept += 1
            return kept, dropped

        kept, dropped = await asyncio.to_thread(_do)
        return ToolResult(True, f"{kept:,} line(s) kept, {dropped:,} duplicate(s) "
                                f"removed -> {dest} ({_human(dest.stat().st_size)})")

    @reg.tool("sort_file",
              "Sort a file too big to hold in memory, by splitting it into sorted runs "
              "on disk and merging them.",
              _obj({"path": STR, "out": STR, "numeric": BOOL, "reverse": BOOL},
                   ["path"]), Tier.WRITE)
    async def sort_file(path: str, out: str = "", numeric: bool = False,
                        reverse: bool = False) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        dest = Path(out) if out else p.with_name(f"{p.stem}-sorted{p.suffix}")

        def _do():
            import tempfile
            key = None
            if numeric:
                def key(line: str):
                    m = re.search(r"-?\d+(?:\.\d+)?", line)
                    return (0, float(m.group())) if m else (1, 0.0)
            runs: list[Path] = []
            tmpdir = Path(tempfile.mkdtemp(prefix="jan-sort-"))
            try:
                buf: list[str] = []
                approx = 0
                with open(p, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        buf.append(line)
                        approx += len(line)
                        # 64 MB of text a run: bounded, whatever the file size.
                        if approx >= 64 * 1024 * 1024:
                            buf.sort(key=key, reverse=reverse)
                            q = tmpdir / f"run{len(runs)}.txt"
                            q.write_text("".join(buf), encoding="utf-8")
                            runs.append(q)
                            buf, approx = [], 0
                if buf or not runs:
                    buf.sort(key=key, reverse=reverse)
                    q = tmpdir / f"run{len(runs)}.txt"
                    q.write_text("".join(buf), encoding="utf-8")
                    runs.append(q)
                handles = [open(q, encoding="utf-8", errors="replace")
                           for q in runs]
                try:
                    merged = heapq.merge(*handles, key=key, reverse=reverse)
                    written = 0
                    with open(dest, "w", encoding="utf-8") as dst:
                        for line in merged:
                            dst.write(line)
                            written += 1
                finally:
                    for h in handles:
                        h.close()
                return written, len(runs)
            finally:
                import shutil
                shutil.rmtree(tmpdir, ignore_errors=True)

        written, runs = await asyncio.to_thread(_do)
        return ToolResult(True, f"sorted {written:,} line(s) through {runs} run(s) "
                                f"-> {dest} ({_human(dest.stat().st_size)})\n"
                                f"  (never held more than ~64 MB at a time)")

    @reg.tool("replace_in_file",
              "Find and replace through a big file, writing the result as it goes rather "
              "than building it in memory.",
              _obj({"path": STR, "find": STR, "replace": STR, "out": STR,
                    "regex": BOOL}, ["path", "find"]), Tier.WRITE)
    async def replace_in_file(path: str, find: str, replace: str = "",
                              out: str = "", regex: bool = False) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        dest = Path(out) if out else p.with_name(f"{p.stem}-replaced{p.suffix}")
        if dest.resolve() == p.resolve():
            return ToolResult(False, "writing over the original would destroy it "
                                     "if anything went wrong. Give a different out.")
        try:
            rx = re.compile(find) if regex else None
        except re.error as e:
            return ToolResult(False, f"that is not a valid pattern: {e}")

        def _do():
            changed = lines = 0
            with open(p, encoding="utf-8", errors="replace") as src, \
                    open(dest, "w", encoding="utf-8") as dst:
                for line in src:
                    lines += 1
                    new = rx.sub(replace, line) if rx else line.replace(find, replace)
                    if new != line:
                        changed += 1
                    dst.write(new)
            return lines, changed

        lines, changed = await asyncio.to_thread(_do)
        if not changed:
            return ToolResult(False, f"{find!r} is not in {p.name} "
                                     f"({lines:,} lines). Nothing written.")
        return ToolResult(True, f"{changed:,} of {lines:,} line(s) changed "
                                f"-> {dest}\n  the original is untouched.")

    @reg.tool("extract_lines",
              "Pull a range of lines out of a big file, by number, without reading past "
              "the end of the range.",
              _obj({"path": STR, "start": INT, "end": INT, "out": STR},
                   ["path", "start"]), Tier.SAFE)
    async def extract_lines(path: str, start: int, end: int = 0,
                            out: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        a = max(1, int(start))
        b = int(end) if int(end) >= a else a + 49

        def _do():
            got = []
            with open(p, encoding="utf-8", errors="replace") as fh:
                for i, line in enumerate(fh, 1):
                    if i < a:
                        continue
                    if i > b:
                        break          # stop rather than read the remainder
                    got.append(line.rstrip("\n"))
            return got

        got = await asyncio.to_thread(_do)
        if not got:
            return ToolResult(False, f"{p.name} has no lines in {a}-{b}.")
        if out:
            Path(out).write_text("\n".join(got) + "\n", encoding="utf-8")
            return ToolResult(True, f"lines {a}-{a + len(got) - 1} -> {out}")
        return ToolResult(True, f"lines {a}-{a + len(got) - 1} of {p.name}:\n"
                          + "\n".join(f"  {a + i}: {l[:180]}"
                                      for i, l in enumerate(got)))

    @reg.tool("compare_big_files",
              "Compare two large files and report the first places they differ, reading "
              "both in step rather than loading either.",
              _obj({"left": STR, "right": STR, "limit": INT},
                   ["left", "right"]), Tier.SAFE)
    async def compare_big_files(left: str, right: str,
                                limit: int = 10) -> ToolResult:
        a, b = Path(left), Path(right)
        for q in (a, b):
            if not q.is_file():
                return ToolResult(False, f"no such file: {q}")
        n = max(1, min(int(limit), 100))

        def _do():
            diffs = []
            la = lb = 0
            with open(a, encoding="utf-8", errors="replace") as fa, \
                    open(b, encoding="utf-8", errors="replace") as fb:
                while True:
                    x = fa.readline()
                    y = fb.readline()
                    if not x and not y:
                        break
                    la += 1 if x else 0
                    lb += 1 if y else 0
                    if x != y and len(diffs) < n:
                        diffs.append((max(la, lb), x.rstrip("\n"),
                                      y.rstrip("\n")))
            return diffs, la, lb

        diffs, la, lb = await asyncio.to_thread(_do)
        if not diffs and la == lb:
            return ToolResult(True, f"{a.name} and {b.name} are identical "
                                    f"({la:,} lines).")
        body = [f"{a.name} ({la:,} lines) vs {b.name} ({lb:,} lines)",
                f"  first {len(diffs)} difference(s):"]
        for i, x, y in diffs:
            body.append(f"  line {i}:")
            body.append(f"    left:  {x[:120]}")
            body.append(f"    right: {y[:120]}")
        return ToolResult(False, "\n".join(body))

    @reg.tool("split_by_size",
              "Break a big file into pieces of a given size, streaming so nothing large "
              "is ever held.",
              _obj({"path": STR, "mb": INT, "out_folder": STR}, ["path"]), Tier.WRITE)
    async def split_by_size(path: str, mb: int = 50,
                            out_folder: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        limit = max(1, min(int(mb), 2000)) * 1024 * 1024
        d = Path(out_folder) if out_folder else p.parent / f"{p.stem}-parts"

        def _do():
            d.mkdir(parents=True, exist_ok=True)
            parts, idx, written = [], 1, 0
            dst = open(d / f"{p.stem}-{idx:03d}{p.suffix}", "wb")
            try:
                with open(p, "rb") as src:
                    while True:
                        block = src.read(CHUNK)
                        if not block:
                            break
                        if written + len(block) > limit and written:
                            dst.close()
                            parts.append(idx)
                            idx += 1
                            written = 0
                            dst = open(d / f"{p.stem}-{idx:03d}{p.suffix}", "wb")
                        dst.write(block)
                        written += len(block)
            finally:
                dst.close()
                parts.append(idx)
            return sorted(set(parts))

        parts = await asyncio.to_thread(_do)
        total = p.stat().st_size
        return ToolResult(True, f"{_human(total)} -> {len(parts)} part(s) of up to "
                                f"{mb} MB in {d}\n"
                                f"  join them again with join_files.")

    @reg.tool("stream_csv_filter",
              "Filter a big CSV by a column's value and write only the matching rows, "
              "one row at a time.",
              _obj({"path": STR, "column": STR, "equals": STR, "contains": STR,
                    "out": STR}, ["path", "column"]), Tier.WRITE)
    async def stream_csv_filter(path: str, column: str, equals: str = "",
                                contains: str = "", out: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        if not equals and not contains:
            return ToolResult(False, "give either equals or contains.")
        dest = Path(out) if out else p.with_name(f"{p.stem}-filtered.csv")

        def _do():
            import csv
            kept = total = 0
            cols: list[str] = []
            with open(p, newline="", encoding="utf-8", errors="replace") as src, \
                    open(dest, "w", newline="", encoding="utf-8") as dst:
                reader = csv.DictReader(src)
                cols = reader.fieldnames or []
                if column not in cols:
                    return 0, 0, cols
                writer = csv.DictWriter(dst, fieldnames=cols)
                writer.writeheader()
                for row in reader:
                    total += 1
                    val = str(row.get(column, ""))
                    hit = (val == equals) if equals else \
                        (contains.lower() in val.lower())
                    if hit:
                        writer.writerow(row)
                        kept += 1
            return kept, total, cols

        kept, total, cols = await asyncio.to_thread(_do)
        if column not in cols:
            return ToolResult(False, f"no column called {column!r}. "
                                     f"The file has: {', '.join(cols[:15])}")
        if not kept:
            dest.unlink(missing_ok=True)
            return ToolResult(False, f"no row of {total:,} matched. Nothing written.")
        return ToolResult(True, f"{kept:,} of {total:,} row(s) matched -> {dest}")
