"""SQLite FTS5 search over the vault and the read-only context sources.

This is the half of "knows everything without costing much memory" that the
map does not cover. An FTS5 table is an on-disk inverted index: querying it
costs a few hundred KB of page cache and no model at all, where an embedding
store would keep vectors resident and need an encoder loaded to answer.

Trade-off, stated plainly: this is lexical search, so it matches words, not
meaning. In exchange it is instant, free, and survives a vault of any size. The
`Projects/` notes are what carry meaning, and the map points the model at them.

Indexing is incremental on (path, mtime, size), so a re-scan of an unchanged
tree touches nothing. The Claude folder in Documents is a mirror that is
rewritten hourly, so it is indexed read-only and never written back to.
"""

from __future__ import annotations

import sqlite3
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

TEXT_SUFFIXES = {".md", ".txt", ".yaml", ".yml", ".json", ".jsonc", ".toml", ".ini", ".cfg"}
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", "dist", "build",
             ".next", ".cache", "site-packages", ".obsidian"}
MAX_FILE_BYTES = 512_000  # skip anything enormous; notes are small by nature

SCHEMA = """
CREATE TABLE IF NOT EXISTS docs (
    id        INTEGER PRIMARY KEY,
    path      TEXT UNIQUE NOT NULL,
    source    TEXT NOT NULL,            -- 'vault' | 'context'
    title     TEXT,
    mtime     REAL,
    size      INTEGER,
    indexed   REAL
);
-- A regular (not contentless) FTS5 table: it stores a copy of the text, which
-- costs disk but keeps snippet()/bm25() working and deletion trivial. Disk is
-- cheap; resident RAM is what we are protecting.
CREATE VIRTUAL TABLE IF NOT EXISTS docs_fts USING fts5(
    title, body, path UNINDEXED
);
"""


@dataclass
class Hit:
    path: str
    title: str
    source: str
    snippet: str
    score: float


class SearchIndex:
    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(str(self.db_path), check_same_thread=False)
        self._con.executescript(SCHEMA)
        self._con.commit()

    def close(self) -> None:
        try:
            self._con.close()
        except Exception:
            pass

    # -- indexing ------------------------------------------------------
    def scan(self, roots: Iterable[tuple[Path, str]], force: bool = False) -> dict:
        """roots: iterable of (directory, source-label). Returns a small report."""
        added = updated = skipped = 0
        seen: set[str] = set()
        for root, source in roots:
            root = Path(root)
            if not root.exists():
                continue
            for p in self._walk(root):
                key = str(p)
                seen.add(key)
                try:
                    st = p.stat()
                except OSError:
                    continue
                if st.st_size > MAX_FILE_BYTES:
                    skipped += 1
                    continue
                row = self._con.execute(
                    "SELECT id, mtime, size FROM docs WHERE path=?", (key,)
                ).fetchone()
                if row and not force and abs(row[1] - st.st_mtime) < 1 and row[2] == st.st_size:
                    skipped += 1
                    continue
                try:
                    body = p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                title = _title_of(p, body)
                if row:
                    self._replace(row[0], key, source, title, body, st)
                    updated += 1
                else:
                    self._insert(key, source, title, body, st)
                    added += 1
        # drop vanished files
        removed = 0
        for (key,) in self._con.execute("SELECT path FROM docs").fetchall():
            if key not in seen and not Path(key).exists():
                self._delete(key)
                removed += 1
        self._con.commit()
        return {"added": added, "updated": updated, "skipped": skipped, "removed": removed}

    def _walk(self, root: Path):
        for p in root.rglob("*"):
            if not p.is_file() or p.suffix.lower() not in TEXT_SUFFIXES:
                continue
            if any(part in SKIP_DIRS for part in p.parts):
                continue
            yield p

    def _insert(self, path: str, source: str, title: str, body: str, st) -> None:
        self._con.execute(
            "INSERT INTO docs(path, source, title, mtime, size, indexed) VALUES(?,?,?,?,?,?)",
            (path, source, title, st.st_mtime, st.st_size, time.time()),
        )
        self._con.execute(
            "INSERT INTO docs_fts(title, body, path) VALUES(?,?,?)", (title, body, path)
        )

    def _replace(self, doc_id: int, path: str, source: str, title: str, body: str, st) -> None:
        self._con.execute("DELETE FROM docs_fts WHERE path=?", (path,))
        self._con.execute(
            "UPDATE docs SET source=?, title=?, mtime=?, size=?, indexed=? WHERE id=?",
            (source, title, st.st_mtime, st.st_size, time.time(), doc_id),
        )
        self._con.execute(
            "INSERT INTO docs_fts(title, body, path) VALUES(?,?,?)", (title, body, path)
        )

    def _delete(self, path: str) -> None:
        self._con.execute("DELETE FROM docs_fts WHERE path=?", (path,))
        self._con.execute("DELETE FROM docs WHERE path=?", (path,))

    # -- querying ------------------------------------------------------
    def search(self, query: str, limit: int = 8, source: str | None = None) -> list[Hit]:
        q = _fts_query(query)
        if not q:
            return []
        sql = (
            "SELECT path, title, snippet(docs_fts, 1, '[', ']', ' ... ', 18), bm25(docs_fts) "
            "FROM docs_fts WHERE docs_fts MATCH ? ORDER BY bm25(docs_fts) LIMIT ?"
        )
        try:
            rows = self._con.execute(sql, (q, limit * 3)).fetchall()
        except sqlite3.OperationalError:
            return []
        hits: list[Hit] = []
        for path, title, snip, score in rows:
            row = self._con.execute("SELECT source FROM docs WHERE path=?", (path,)).fetchone()
            src = row[0] if row else "?"
            if source and src != source:
                continue
            hits.append(Hit(path=path, title=title or Path(path).stem, source=src,
                            snippet=" ".join(str(snip).split()), score=float(score)))
            if len(hits) >= limit:
                break
        return hits

    def stats(self) -> dict:
        n = self._con.execute("SELECT COUNT(*) FROM docs").fetchone()[0]
        by = dict(self._con.execute("SELECT source, COUNT(*) FROM docs GROUP BY source").fetchall())
        size = self.db_path.stat().st_size if self.db_path.exists() else 0
        return {"documents": n, "by_source": by, "index_bytes": size}


def _title_of(p: Path, body: str) -> str:
    for line in body.splitlines()[:20]:
        if line.startswith("# "):
            return line[2:].strip()
        if line.startswith("title:"):
            return line.split(":", 1)[1].strip().strip('"')
    return p.stem


def _fts_query(q: str) -> str:
    """Turn free text into a safe FTS5 query: quoted terms, OR-joined."""
    terms = [t for t in "".join(c if c.isalnum() or c.isspace() else " " for c in q).split() if len(t) > 1]
    if not terms:
        return ""
    return " OR ".join(f'"{t}"' for t in terms[:12])
