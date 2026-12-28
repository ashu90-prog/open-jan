"""More text work, all local and exact."""

from __future__ import annotations

import asyncio
import json
import os
import re
from collections import Counter
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}


# Letters with their vowel signs: \w alone cuts a Hindi word at every matra.
WORDS = re.compile(r"[\w\u0900-\u0963\u0980-\u0DFF']+")


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _text_of(text: str, path: str) -> tuple[str, str]:
    if path:
        p = Path(path)
        if not p.is_file():
            return "", f"no such file: {p}"
        try:
            return p.read_text(encoding="utf-8", errors="replace"), ""
        except OSError as e:
            return "", str(e)
    return (text, "") if text else ("", "give text or a file path.")


def register_text2(reg: Registry, ctx) -> None:

    @reg.tool("markdown_table", "Turn rows of text into a markdown table that lines up.",
              _obj({"text": STR, "header": BOOL}, ["text"]), Tier.SAFE)
    def markdown_table(text: str, header: bool = True) -> ToolResult:
        import csv
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        sep = "\t" if any("\t" in ln for ln in lines) else "," if any("," in ln for ln in lines) else "|"
        if sep == "|":
            lines = [ln.strip("|") for ln in lines if not re.fullmatch(r"[|\s:-]+", ln)]
        rows = [[c.strip().replace("|", "\\|") for c in r] for r in csv.reader(lines, delimiter=sep, skipinitialspace=True)]
        rows = [r for r in rows if any(r)]
        if not rows:
            return ToolResult(False, "no rows found.")
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        sizes = [max(len(r[i]) for r in rows) for i in range(width)]
        out = []
        for i, r in enumerate(rows):
            out.append("| " + " | ".join(c.ljust(sizes[j])
                                         for j, c in enumerate(r)) + " |")
            if i == 0 and header:
                out.append("|" + "|".join("-" * (s + 2) for s in sizes) + "|")
        return ToolResult(True, "\n".join(out))

    @reg.tool("word_frequency",
              "Which words come up most in a text or file, ignoring the filler.",
              _obj({"text": STR, "path": STR, "top": INT}), Tier.SAFE)
    def word_frequency(text: str = "", path: str = "", top: int = 20) -> ToolResult:
        body, err = _text_of(text, path)
        if err:
            return ToolResult(False, err)
        stop = set("""the a an and or but of to in on at for with is are was were be been
                      it its this that these those as by from not if then so we you they
                      he she i do does did have has had will would can could there their
                      them his her our your my me no yes very just also more most""".split())
        words = [w.lower() for w in WORDS.findall(body)
                 if w.lower() not in stop and len(w) > 2 and not w.isdigit()]
        if not words:
            return ToolResult(False, "no words to count.")
        c = Counter(words)
        n = max(1, min(int(top), 100))
        return ToolResult(True, f"{len(words):,} words, {len(c):,} distinct:\n"
                          + "\n".join(f"  {w:<22} {k}  ({k / len(words) * 100:.1f}%)"
                                      for w, k in c.most_common(n)))

    @reg.tool("find_replace_in_files",
              "Find and replace across files in a folder. Reports what it would change "
              "before changing anything.",
              _obj({"folder": STR, "find": STR, "replace": STR, "pattern": STR,
                    "confirm": BOOL}, ["folder", "find"]), Tier.DANGEROUS)
    async def find_replace_in_files(folder: str, find: str, replace: str = "",
                                    pattern: str = "*", confirm: bool = False
                                    ) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        def _scan():
            hits = []
            for p in root.rglob(pattern or "*"):
                if not p.is_file() or p.suffix.lower() in (".png", ".jpg", ".zip",
                                                           ".exe", ".pdf", ".db"):
                    continue
                try:
                    t = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                n = t.count(find)
                if n:
                    hits.append((p, n, t))
            return hits

        hits = await asyncio.to_thread(_scan)
        if not hits:
            return ToolResult(False, f"{find!r} is not in any file under {root}.")
        total = sum(n for _p, n, _t in hits)
        head = f"{find!r} appears {total} time(s) in {len(hits)} file(s):"
        listing = [f"  {p.relative_to(root)}  ({n}x)" for p, n, _t in hits[:20]]
        if not confirm:
            return ToolResult(True, head + "\n" + "\n".join(listing)
                              + f"\n\nNothing changed. Call again with confirm to "
                                f"replace with {replace!r}.")
        done = 0
        for p, _n, t in hits:
            try:
                p.write_text(t.replace(find, replace), encoding="utf-8")
                done += 1
            except OSError:
                continue
        return ToolResult(True, f"replaced {total} occurrence(s) across {done} file(s).")

    @reg.tool("number_lines", "Add line numbers to text, for pointing at a line.",
              _obj({"text": STR, "path": STR, "start": INT}), Tier.SAFE)
    def number_lines(text: str = "", path: str = "", start: int = 1) -> ToolResult:
        body, err = _text_of(text, path)
        if err:
            return ToolResult(False, err)
        lines = body.splitlines()
        w = len(str(len(lines) + start))
        return ToolResult(True, "\n".join(
            f"{i:>{w}}  {l}" for i, l in enumerate(lines, int(start))))

    @reg.tool("fill_template",
              "Fill {placeholders} in a template with values. For repeated messages, "
              "emails and boilerplate.",
              _obj({"template": STR, "values": {"type": "object"}},
                   ["template", "values"]), Tier.SAFE)
    def fill_template(template: str, values: dict) -> ToolResult:
        used, missing = [], []
        def sub(m):
            key = m.group(1).strip()
            if key in values:
                used.append(key)
                return str(values[key])
            missing.append(key)
            return m.group(0)
        out = re.sub(r"\{([^{}]+)\}", sub, template)
        if missing:
            return ToolResult(False, f"no value given for: "
                                     f"{', '.join(sorted(set(missing)))}\n"
                                     f"filled so far:\n{out}")
        extra = set(values) - set(used)
        note = f"\n\n(unused values: {', '.join(sorted(extra))})" if extra else ""
        return ToolResult(True, out + note)

    @reg.tool("readability",
              "How hard a text is to read, and who could read it comfortably.",
              _obj({"text": STR, "path": STR}), Tier.SAFE)
    def readability(text: str = "", path: str = "") -> ToolResult:
        body, err = _text_of(text, path)
        if err:
            return ToolResult(False, err)
        sents = [s for s in re.split(r"(?<=[.!?])\s+", body) if s.strip()]
        words = re.findall(r"[A-Za-z']+", body)
        if not sents or not words:
            return ToolResult(False, "not enough text to judge.")

        def syllables(w: str) -> int:
            w = w.lower().rstrip("e")
            return max(1, len(re.findall(r"[aeiouy]+", w)))

        syl = sum(syllables(w) for w in words)
        wps = len(words) / len(sents)
        spw = syl / len(words)
        # Flesch-Kincaid grade level.
        grade = 0.39 * wps + 11.8 * spw - 15.59
        ease = 206.835 - 1.015 * wps - 84.6 * spw
        who = ("very easy -- a young child could read it" if ease >= 90 else
               "easy" if ease >= 70 else "plain" if ease >= 60 else
               "fairly hard" if ease >= 50 else "hard" if ease >= 30 else
               "very hard -- academic")
        return ToolResult(True,
                          f"  {len(words):,} words in {len(sents)} sentences\n"
                          f"  {wps:.1f} words a sentence, {spw:.2f} syllables a word\n"
                          f"  reading ease {ease:.0f}/100 -- {who}\n"
                          f"  school grade about {max(1, grade):.0f}")

    @reg.tool("compare_texts",
              "What differs between two pieces of text, line by line.",
              _obj({"left": STR, "right": STR, "left_file": STR, "right_file": STR}),
              Tier.SAFE)
    def compare_texts(left: str = "", right: str = "", left_file: str = "",
                      right_file: str = "") -> ToolResult:
        import difflib
        a, e1 = _text_of(left, left_file)
        b, e2 = _text_of(right, right_file)
        if (e1 and (left_file or not (right or right_file))) or (e2 and (right_file or not (left or left_file))):
            return ToolResult(False, e1 or e2)     # one side may be empty text, not both
        diff = list(difflib.unified_diff(a.splitlines(), b.splitlines(),
                                         "left", "right", lineterm="", n=1))
        if not diff:
            return ToolResult(True, "the two are identical.")
        same = difflib.SequenceMatcher(None, a, b).ratio()
        return ToolResult(True, f"{same * 100:.1f}% the same\n"
                          + "\n".join(f"  {l}" for l in diff[:60]))

    @reg.tool("strip_formatting",
              "Clean text up: remove markdown, HTML tags, extra spaces, or smart quotes "
              "that break things when pasted.",
              _obj({"text": STR, "keep_lines": BOOL}, ["text"]), Tier.SAFE)
    def strip_formatting(text: str, keep_lines: bool = True) -> ToolResult:
        t = re.sub(r"(?s)<[^>]+>", " ", text)
        t = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", t)       # links and images
        t = re.sub(r"^\s*[-*+]\s+", "", t, flags=re.M)          # bullets, before their stars go
        t = re.sub(r"(\*{1,3}|_{1,3}|~~|`{1,3})(?=\S)(.+?)(?<=\S)\1", r"\2", t)     # emphasis in pairs: 5 * 3 stays
        t = re.sub(r"^\s{0,3}#{1,6}\s*", "", t, flags=re.M)     # headings
        t = t.translate(str.maketrans({"‘": "'", "’": "'",
                                       "“": '"', "”": '"',
                                       "–": "-", "—": "-",
                                       " ": " ", "…": "..."}))
        t = re.sub(r"[ \t]+", " ", t)
        t = re.sub(r"\n{3,}", "\n\n", t) if keep_lines else re.sub(r"\s*\n\s*", " ", t)
        return ToolResult(True, t.strip())

    @reg.tool("extract_code_blocks",
              "Pull the code out of a markdown document or a chat transcript, optionally "
              "saving each block to a file.",
              _obj({"text": STR, "path": STR, "save_to": STR}), Tier.SAFE)
    def extract_code_blocks(text: str = "", path: str = "",
                            save_to: str = "") -> ToolResult:
        body, err = _text_of(text, path)
        if err:
            return ToolResult(False, err)
        blocks = re.findall(r"```(\w*)\n(.*?)```", body, re.S)
        if not blocks:
            return ToolResult(False, "no fenced code blocks found.")
        out = [f"{len(blocks)} code block(s):"]
        saved = []
        ext = {"python": ".py", "py": ".py", "javascript": ".js", "js": ".js",
               "typescript": ".ts", "bash": ".sh", "sh": ".sh", "json": ".json",
               "powershell": ".ps1", "yaml": ".yaml", "html": ".html",
               "css": ".css", "sql": ".sql"}
        for i, (lang, code) in enumerate(blocks, 1):
            out.append(f"  --- {i}. {lang or 'no language'} "
                       f"({len(code.splitlines())} lines)")
            out.append("\n".join(f"      {l}" for l in code.splitlines()[:12]))
            if save_to:
                d = Path(save_to)
                d.mkdir(parents=True, exist_ok=True)
                f = d / f"block-{i}{ext.get(lang.lower(), '.txt')}"
                f.write_text(code, encoding="utf-8")
                saved.append(str(f))
        if saved:
            out.append(f"saved {len(saved)} file(s) to {save_to}")
        return ToolResult(True, "\n".join(out))

    @reg.tool("find_todos",
              "Every TODO, FIXME and HACK left in a project's code, with where it is.",
              _obj({"folder": STR, "limit": INT}, ["folder"]), Tier.SAFE)
    async def find_todos(folder: str, limit: int = 40) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        rx = re.compile(r"\b(TODO|FIXME|HACK|XXX|BUG|NOTE)\b[:\s]*(.{0,90})")
        skip = {".git", "node_modules", "__pycache__", ".venv", "dist", "build"}

        def _scan():
            hits = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in skip]
                for f in filenames:
                    if Path(f).suffix.lower() not in (
                            ".py", ".js", ".ts", ".tsx", ".jsx", ".java", ".cs",
                            ".go", ".rb", ".rs", ".c", ".cpp", ".h", ".ps1",
                            ".sh", ".css", ".html", ".md", ".yaml", ".yml"):
                        continue
                    p = Path(dirpath) / f
                    try:
                        for i, line in enumerate(
                                p.read_text(encoding="utf-8",
                                            errors="replace").splitlines(), 1):
                            m = rx.search(line)
                            if m:
                                hits.append((m.group(1), p.relative_to(root), i,
                                             m.group(2).strip()))
                    except OSError:
                        continue
            return hits

        hits = await asyncio.to_thread(_scan)
        if not hits:
            return ToolResult(True, f"no TODO or FIXME markers under {root}.")
        kinds = Counter(k for k, _p, _i, _t in hits)
        n = max(1, min(int(limit), 200))
        body = [f"{len(hits)} marker(s): "
                + ", ".join(f"{k} x{v}" for k, v in kinds.most_common())]
        for kind, rel, i, note in hits[:n]:
            body.append(f"  {kind:<6} {rel}:{i}  {note}")
        return ToolResult(True, "\n".join(body))
