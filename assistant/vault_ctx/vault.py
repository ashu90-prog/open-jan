"""The vault: an Obsidian-compatible markdown notebook that IS the assistant's
long-term context.

Why a notebook instead of a vector database
-------------------------------------------
A vector store keeps embeddings resident and needs a model loaded to query. The
cheaper trick, lifted from py-gpt's `.agents/` convention, is to give the model
a *map* of what exists and let it open only what it needs:

    prompt  = identity + MAP.md (a few hundred tokens)
    on need = vault_search() / vault_read() tool calls

So the context cost is flat no matter how large the vault grows. Search is
SQLite FTS5 (see index.py) -- an on-disk inverted index, no model, a few MB of
RAM. Notes are plain markdown with YAML frontmatter and [[wikilinks]], so the
same folder opens in Obsidian with a working graph view.

Layout
------
    vault/
      MAP.md                 generated: the layout hint handed to the model
      Inbox/                 quick captures, unfiled
      Daily/YYYY-MM-DD.md    what happened, written by the assistant
      People/                who the owner deals with
      Projects/              one note per project
      Systems/               machines, servers, phones, services
      Knowledge/             durable facts and how-tos
      Decisions/             why something was chosen (append-only)
      Commitments/           things the owner said they would do
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

FOLDERS = ["Inbox", "Daily", "People", "Projects", "Systems", "Knowledge", "Decisions", "Commitments"]

WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
FRONTMATTER = re.compile(r"\A---\r?\n(.*?)\r?\n---\r?\n?", re.DOTALL)
_SLUG_BAD = re.compile(r"[^a-zA-Z0-9 _\-\.]")


def slugify(title: str) -> str:
    s = _SLUG_BAD.sub("", title).strip()
    return re.sub(r"\s+", "-", s)[:120] or "untitled"


@dataclass
class Note:
    path: Path
    title: str
    meta: dict[str, Any] = field(default_factory=dict)
    body: str = ""

    @property
    def links(self) -> list[str]:
        return [m.group(1).strip() for m in WIKILINK.finditer(self.body)]

    @property
    def tags(self) -> list[str]:
        t = self.meta.get("tags") or []
        return [t] if isinstance(t, str) else list(t)

    def render(self) -> str:
        meta = dict(self.meta)
        meta.setdefault("title", self.title)
        meta["updated"] = time.strftime("%Y-%m-%d %H:%M")
        if yaml is not None:
            fm = yaml.safe_dump(meta, sort_keys=False, allow_unicode=True).strip()
        else:
            fm = "\n".join(f"{k}: {v}" for k, v in meta.items())
        return f"---\n{fm}\n---\n\n{self.body.strip()}\n"


class Vault:
    def __init__(self, root: Path):
        self.root = Path(root)
        self.ensure()

    def ensure(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        for f in FOLDERS:
            (self.root / f).mkdir(exist_ok=True)

    # -- reading -------------------------------------------------------
    def all_paths(self) -> list[Path]:
        return sorted(p for p in self.root.rglob("*.md") if p.name != "MAP.md")

    def read(self, rel: str | Path) -> Note | None:
        p = self._resolve(rel)
        if p is None or not p.exists():
            return None
        raw = p.read_text(encoding="utf-8", errors="replace")
        meta: dict[str, Any] = {}
        body = raw
        m = FRONTMATTER.match(raw)
        if m:
            body = raw[m.end():]
            if yaml is not None:
                try:
                    meta = yaml.safe_load(m.group(1)) or {}
                except Exception:
                    meta = {}
        title = str(meta.get("title") or p.stem)
        return Note(path=p, title=title, meta=meta, body=body)

    def _resolve(self, rel: str | Path) -> Path | None:
        """Accept 'Projects/Website.md', 'Website', or '[[Website]]'. Never escape the vault."""
        s = str(rel).strip().strip("[]")
        if "|" in s:
            s = s.split("|")[0]
        cand = (self.root / s)
        if cand.suffix != ".md":
            cand = cand.with_suffix(".md")
        try:
            cand = cand.resolve()
            cand.relative_to(self.root.resolve())
        except (ValueError, OSError):
            return None
        if cand.exists():
            return cand
        # Fall back to matching by stem. Compare *slugified* stems, because
        # write() slugifies titles: "Test Note" is stored as "Test-Note.md",
        # so a raw lowercase compare would never match it.
        want = slugify(Path(s).stem).lower()
        for p in self.all_paths():
            if slugify(p.stem).lower() == want:
                return p
        return cand  # non-existent but safe: caller may create it

    # -- writing -------------------------------------------------------
    def write(self, folder: str, title: str, body: str, meta: dict | None = None,
              append: bool = False) -> Path:
        folder = folder if folder in FOLDERS else "Inbox"
        p = self.root / folder / f"{slugify(title)}.md"
        if append and p.exists():
            note = self.read(p)
            assert note is not None
            note.body = note.body.rstrip() + "\n\n" + body.strip()
            if meta:
                note.meta.update(meta)
            p.write_text(note.render(), encoding="utf-8")
            return p
        note = Note(path=p, title=title, meta=meta or {}, body=body)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(note.render(), encoding="utf-8")
        return p

    def append_daily(self, body: str) -> Path:
        day = time.strftime("%Y-%m-%d")
        return self.write("Daily", day, f"### {time.strftime('%H:%M')}\n{body.strip()}",
                          meta={"title": day, "type": "daily"}, append=True)

    # -- the map -------------------------------------------------------
    def build_map(self, max_per_folder: int = 40) -> str:
        """The compact layout hint handed to the model every turn.

        One line per note: path, a one-line description from frontmatter, and
        its tags. This is deliberately small -- it tells the model what it can
        ask for without spending context on the content itself.
        """
        lines = [
            "# Vault map",
            "",
            "Notes you can open with `vault_read(path)` or find with `vault_search(query)`.",
            "Only the paths below exist. Do not guess paths.",
            "",
        ]
        total = 0
        for folder in FOLDERS:
            d = self.root / folder
            notes = sorted(d.glob("*.md")) if d.exists() else []
            if not notes:
                continue
            lines.append(f"## {folder}/")
            for p in notes[:max_per_folder]:
                n = self.read(p)
                if n is None:
                    continue
                desc = str(n.meta.get("description") or _first_line(n.body))[:110]
                tags = ",".join(n.tags[:4])
                suffix = f"  [{tags}]" if tags else ""
                lines.append(f"- `{folder}/{p.name}` — {desc}{suffix}")
                total += 1
            if len(notes) > max_per_folder:
                lines.append(f"- …and {len(notes) - max_per_folder} more in {folder}/")
            lines.append("")
        lines.append(f"_{total} notes indexed._")
        text = "\n".join(lines)
        (self.root / "MAP.md").write_text(text, encoding="utf-8")
        return text

    def map_text(self) -> str:
        p = self.root / "MAP.md"
        if p.exists():
            return p.read_text(encoding="utf-8", errors="replace")
        return self.build_map()

    # -- graph ---------------------------------------------------------
    def backlinks(self, target: str) -> list[str]:
        stem = Path(str(target)).stem.lower()
        out = []
        for p in self.all_paths():
            n = self.read(p)
            if n and any(Path(l).stem.lower() == stem for l in n.links):
                out.append(str(p.relative_to(self.root)).replace("\\", "/"))
        return out


def _first_line(body: str) -> str:
    for line in body.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            return line
    return ""
