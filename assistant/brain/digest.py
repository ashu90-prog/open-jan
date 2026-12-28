"""What a file is really like, worked out by code, so nobody starts from a guess.

A table: rows, blanks, doubles, and for each column in how many different ways it is written ("99/99/9999" 62x, "9999-99-99" 60x).
A log or long text: every KIND of line with how often and when first. Rare kinds are where the trouble is.
"""
from __future__ import annotations

import csv
import io
import json
import re
from collections import Counter
from pathlib import Path

TEXT = {".txt", ".log", ".md", ".csv", ".tsv", ".json", ".py", ".js", ".ts", ".html", ".css", ".xml", ".yaml", ".yml", ".ini", ".cfg", ".out", ".err", ".sql", ""}


def shape(v: str) -> str:
    v = re.sub(r"\d", "9", v)
    v = re.sub(r"[A-Z]{2,}", "AAA", v)
    v = re.sub(r"[A-Z]?[a-z]+", lambda m: "Aaa" if m[0][0].isupper() else "aaa", v)
    return re.sub(r"9{5,}", "99999", v)[:40]


def table(text: str, sep: str = ",") -> str:
    rows = [r for r in csv.reader(io.StringIO(text), delimiter=sep) if r]
    if len(rows) < 3 or len(rows[0]) < 2:
        return ""
    head, body = rows[0], rows[1:]
    out = [f"{len(body)} rows, {len(head)} columns"]
    odd = sum(len(r) != len(head) for r in body)
    if odd:
        out[0] += f", {odd} rows with another number of columns"
    twice = len(body) - len({tuple(r) for r in body})
    if twice:
        out[0] += f", {twice} rows are exact doubles of another"
    for i, name in enumerate(head[:20]):
        vals = [r[i] for r in body if i < len(r)]
        full = [v for v in vals if v.strip()]
        bits = [f"{len(set(full))} different"]
        if len(vals) > len(full):
            bits.append(f"{len(vals) - len(full)} BLANK")
        spaces = sum(v != v.strip() for v in full)
        if spaces:
            bits.append(f"{spaces} with spaces around")
        same = len(set(full)) - len({v.strip().lower() for v in full})
        if same:
            bits.append(f"{same} differ only in capitals or spaces")
        kinds, eg = Counter(), {}
        for v in full:
            k = shape(v.strip())
            kinds[k] += 1
            eg.setdefault(k, v)
        nums = [float(v) for v in full if re.fullmatch(r"-?\d+(?:\.\d+)?", v.strip())]
        few = len({v.strip() for v in full}) <= 8
        if few:
            bits.append("values: " + ", ".join(f"{v!r} {n}x" for v, n in Counter(full).most_common(10)))
        elif len(nums) == len(full):
            bits.append(f"numbers from {min(nums):g} to {max(nums):g}")
        else:
            bits.append(f"written in {len(kinds)} ways: " + ", ".join(f"{eg[k]!r} {n}x" for k, n in kinds.most_common(5)))
        out.append(f"  {name}: " + "; ".join(bits))
    return "\n".join(out)


def kinds_of_lines(text: str) -> str:
    lines = [x for x in text.split("\n") if x.strip()]
    if len(lines) < 60:
        return ""
    count, first = Counter(), {}
    for n, x in enumerate(lines, 1):
        k = re.sub(r"\d+", "#", x)[:160]
        count[k] += 1
        first.setdefault(k, (n, x))
    if len(count) > len(lines) * 0.4:
        return f"{len(lines)} lines, hardly any two alike"
    rows = sorted(count, key=lambda k: first[k][0])
    if len(rows) > 24:
        keep = set(sorted(rows, key=lambda k: count[k])[:14]) | {k for k, _n in count.most_common(10)}
        rows = [k for k in rows if k in keep]
    return (f"{len(lines)} lines of {len(count)} kinds, in the order they first appear (how often, first at line, that line):\n" +
            "\n".join(f"  {count[k]}x, line {first[k][0]}: {first[k][1][:150]}" for k in rows))


def digest(p: Path, most: int = 2200) -> str:
    if p.suffix.lower() not in TEXT or p.stat().st_size > 40_000_000:
        return ""
    t = p.read_text("utf-8-sig", "replace")
    if "\x00" in t[:2000]:
        return ""
    out = ""
    if p.suffix.lower() in (".csv", ".tsv"):
        line = t.split("\n", 1)[0]
        out = table(t, "\t" if p.suffix.lower() == ".tsv" else max(",;\t|", key=line.count))
    elif p.suffix.lower() == ".json":
        try:
            d = json.loads(t)
        except ValueError as e:
            return f"not valid JSON: {e}"
        if isinstance(d, list) and d and isinstance(d[0], dict):
            keys = Counter(k for r in d if isinstance(r, dict) for k in r)
            out = f"list of {len(d)} records; keys: " + ", ".join(f"{k}" + (f" (only in {n})" if n < len(d) else "") for k, n in keys.most_common(20)) + f"; first: {json.dumps(d[0], ensure_ascii=False)[:300]}"
        elif isinstance(d, dict):
            out = "keys: " + ", ".join(f"{k} ({type(v).__name__}{' of ' + str(len(v)) if isinstance(v, (list, dict)) else ''})" for k, v in list(d.items())[:25])
    elif p.suffix.lower() not in (".py", ".js", ".ts", ".css", ".html"):
        out = kinds_of_lines(t)
    return out[:most]


def folder(files: list[tuple[str, Path]]) -> str:
    """Many files: how their names are built, and which are the same inside."""
    import hashlib
    kinds, eg, same = Counter(), {}, {}
    for name, p in files:
        k = shape(p.stem) + p.suffix
        kinds[k] += 1
        eg.setdefault(k, p.name)
        if p.stat().st_size < 50_000_000:
            same.setdefault(hashlib.sha256(p.read_bytes()).hexdigest(), []).append(p.name)
    twice = [v for v in same.values() if len(v) > 1]
    out = f"{len(files)} files; their names look like: " + ", ".join(f"{eg[k]!r} {n}x" for k, n in kinds.most_common(16))
    return out + (f"\n  exactly the same inside: " + "; ".join(" = ".join(map(repr, v)) for v in twice[:12]) if twice else "")


def digests(files: list[tuple[str, Path]], most: int = 5000) -> str:
    out, used = [], 0
    if len(files) >= 8:
        out.append(folder(files))
        files = [f for f in files if f[1].stat().st_size > 1500]
    for name, p in files[:12]:
        try:
            d = digest(p)
        except (OSError, ValueError, csv.Error):
            continue
        if d and used < most:
            out.append(f"{name}: {d}")
            used += len(d)
    return "What the new files are really like (counted by code, so rely on it):\n" + "\n".join(out) if out else ""
