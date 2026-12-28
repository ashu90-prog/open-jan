"""Text work that needs no model: counting, extracting, converting, testing."""

from __future__ import annotations

import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


# Letters with their vowel signs: \w alone cuts a Hindi word at every matra.
WORDS = re.compile(r"[\w\u0900-\u0963\u0980-\u0DFF']+")


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _resolve_text(text: str, path: str) -> tuple[str, str]:
    """Either the text given, or the contents of the file named. (text, error)"""
    if path:
        p = Path(path)
        if not p.is_file():
            return "", f"no such file: {p}"
        try:
            return p.read_text(encoding="utf-8", errors="replace"), ""
        except OSError as e:
            return "", f"cannot read {p}: {e}"
    if not text:
        return "", "give either text or a file path."
    return text, ""


def register_text(reg: Registry, ctx) -> None:

    # ---- 25 ------------------------------------------------------------
    @reg.tool("text_stats",
              "Count what is in a piece of text or a file: words, lines, characters, "
              "reading time, and the words used most.",
              _obj({"text": STR, "path": STR}), Tier.SAFE)
    def text_stats(text: str = "", path: str = "") -> ToolResult:
        body_text, err = _resolve_text(text, path)
        if err:
            return ToolResult(False, err)
        words = WORDS.findall(body_text)
        lines = body_text.splitlines()
        sents = [s for s in re.split(r"(?<=[.!?])\s+", body_text) if s.strip()]
        stop = set("""the a an and or but of to in on at for with is are was were be
                      been it its this that these those as by from not if then so we
                      you they he she i do does did have has had will would can could""".split())
        common = Counter(w.lower() for w in words
                         if w.lower() not in stop and len(w) > 2)
        body = [f"  {len(words):,} words, {len(lines):,} lines, "
                f"{len(body_text):,} characters",
                f"  {len(sents):,} sentences, "
                f"{len(words) / (len(sents) or 1):.1f} words each on average",
                f"  about {max(1, round(len(words) / 220))} minute(s) to read"]
        if common:
            body.append("  most used: " + ", ".join(
                f"{w} ({n})" for w, n in common.most_common(8)))
        return ToolResult(True, "\n".join(body))

    # ---- 26 ------------------------------------------------------------
    @reg.tool("extract",
              "Pull every email address, URL, phone number, number or date out of text or "
              "a file. Say which kind you want.",
              _obj({"what": STR, "text": STR, "path": STR}, ["what"]), Tier.SAFE)
    def extract(what: str, text: str = "", path: str = "") -> ToolResult:
        body_text, err = _resolve_text(text, path)
        if err:
            return ToolResult(False, err)
        kinds = {
            "email": r"[\w.+-]+@[\w-]+\.[\w.]{2,}",
            "url": r"https?://[^\s<>\"')]+",
            "phone": r"(?:\+\d{1,3}[\s-]?)?(?:\d[\s-]?){9,13}\d",
            "number": r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])",
            "date": r"\d{4}-\d{2}-\d{2}|\d{1,2}[/-]\d{1,2}[/-]\d{2,4}",
            "hashtag": r"(?<!\w)#\w+",
            "ip": r"(?:\d{1,3}\.){3}\d{1,3}",
        }
        key = what.strip().lower().rstrip("s")
        key = {"link": "url", "website": "url", "web addresse": "url", "email addresse": "email", "mail": "email", "e-mail": "email",
               "phone number": "phone", "mobile": "phone", "contact": "phone", "tag": "hashtag", "ip addresse": "ip",
               "amount": "number"}.get(key, key)
        if key not in kinds:
            return ToolResult(False, f"cannot extract {what!r}. "
                                     f"Try: {', '.join(sorted(kinds))}")
        hits = list(dict.fromkeys(m.strip() for m in
                                  re.findall(kinds[key], body_text)))
        if not hits:
            return ToolResult(False, f"no {key} found.")
        return ToolResult(True, f"{len(hits)} {key}(s):\n"
                          + "\n".join(f"  {h}" for h in hits[:120]))

    # ---- 27 ------------------------------------------------------------
    @reg.tool("convert_case",
              "Rewrite text as a slug, snake_case, camelCase, Title Case, UPPER or lower.",
              _obj({"text": STR, "style": STR}, ["text", "style"]), Tier.SAFE)
    def convert_case(text: str, style: str) -> ToolResult:
        s = style.strip().lower().replace("-", "_").replace(" ", "_")
        # helloWorld and HTTPServer are two words each
        words = re.findall(r"[A-Za-z0-9]+", re.sub(r"(?<=[a-z0-9])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", text))
        if not words:
            return ToolResult(False, "nothing convertible in that text.")
        lower = [w.lower() for w in words]
        if s in ("slug", "kebab"):
            out = "-".join(lower)
        elif s in ("snake", "snake_case"):
            out = "_".join(lower)
        elif s in ("camel", "camel_case"):
            out = lower[0] + "".join(w.capitalize() for w in lower[1:])
        elif s in ("pascal", "pascal_case"):
            out = "".join(w.capitalize() for w in lower)
        elif s in ("title", "title_case"):
            out = " ".join(w.capitalize() for w in lower)
        elif s == "upper":
            out = text.upper()
        elif s == "lower":
            out = text.lower()
        elif s in ("ascii", "plain"):
            out = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
        else:
            return ToolResult(False, f"unknown style {style!r}. Try: slug, snake, "
                                     f"camel, pascal, title, upper, lower, ascii.")
        return ToolResult(True, out)

    # ---- 28 ------------------------------------------------------------
    @reg.tool("test_regex",
              "Try a regular expression against some text and show exactly what it matches, "
              "before it is trusted with anything.",
              _obj({"pattern": STR, "text": STR, "replace": STR}, ["pattern", "text"]),
              Tier.SAFE)
    def test_regex(pattern: str, text: str, replace: str = "") -> ToolResult:
        try:
            rx = re.compile(pattern)
        except re.error as e:
            return ToolResult(False, f"that is not a valid regular expression: {e}")
        hits = list(rx.finditer(text))
        body = [f"pattern: {pattern}", f"{len(hits)} match(es)"]
        for m in hits[:15]:
            body.append(f"  [{m.start()}:{m.end()}] {m.group(0)!r}"
                        + (f"  groups={m.groups()}" if m.groups() else ""))
        if replace:
            body.append("")
            body.append(f"with replacement: {rx.sub(replace, text)[:800]!r}")
        return ToolResult(bool(hits), "\n".join(body))

    # ---- 29 ------------------------------------------------------------
    @reg.tool("to_table",
              "Turn CSV, TSV or JSON text into a table that reads cleanly, so data pasted "
              "from anywhere can actually be looked at.",
              _obj({"text": STR, "path": STR, "limit": INT}), Tier.SAFE)
    def to_table(text: str = "", path: str = "", limit: int = 20) -> ToolResult:
        body_text, err = _resolve_text(text, path)
        if err:
            return ToolResult(False, err)
        rows: list[list[str]] = []
        stripped = body_text.strip()
        if stripped.startswith(("{", "[")):
            try:
                data = json.loads(stripped)
                if isinstance(data, dict):
                    data = [data]
                if data and isinstance(data[0], dict):
                    cols = list(data[0].keys())
                    rows = [cols] + [[str(r.get(c, "")) for c in cols] for r in data]
            except Exception as e:
                return ToolResult(False, f"not valid JSON: {e}")
        if not rows:
            sep = "\t" if "\t" in stripped.splitlines()[0] else ","
            rows = [line.split(sep) for line in stripped.splitlines() if line.strip()]
        if not rows:
            return ToolResult(False, "no rows found.")
        n = max(1, min(int(limit), 100)) + 1
        rows = rows[:n]
        widths = [max(len(str(r[i])) if i < len(r) else 0 for r in rows)
                  for i in range(max(len(r) for r in rows))]
        widths = [min(w, 28) for w in widths]
        out = []
        for j, r in enumerate(rows):
            out.append("  " + "  ".join(
                str(r[i] if i < len(r) else "")[:widths[i]].ljust(widths[i])
                for i in range(len(widths))))
            if j == 0:
                out.append("  " + "  ".join("-" * w for w in widths))
        return ToolResult(True, f"{len(rows) - 1} row(s):\n" + "\n".join(out))

    # ---- 30 ------------------------------------------------------------
    @reg.tool("wrap_text",
              "Re-wrap text to a width, or strip the hard line breaks out of something "
              "copied from a PDF so it can be pasted somewhere sane.",
              _obj({"text": STR, "width": INT, "unwrap": BOOL}, ["text"]), Tier.SAFE)
    def wrap_text(text: str, width: int = 80, unwrap: bool = False) -> ToolResult:
        if unwrap:
            # Join lines inside a paragraph, keep the blank lines between them.
            paras = re.split(r"\n\s*\n", text)
            joined = [re.sub(r"\s*\n\s*", " ", p).strip() for p in paras]
            return ToolResult(True, "\n\n".join(j for j in joined if j))
        import textwrap
        w = max(20, min(int(width), 200))
        paras = re.split(r"\n\s*\n", text)
        out = [textwrap.fill(re.sub(r"\s*\n\s*", " ", p).strip(), width=w)
               for p in paras if p.strip()]
        return ToolResult(True, "\n\n".join(out))
