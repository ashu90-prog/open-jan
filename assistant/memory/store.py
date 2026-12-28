"""Durable memory: conversation, facts, and commitments.

Three tables, one SQLite file, shared with the search index.

* **turns** - the conversation, so a restart does not lose the thread. Only a
  short window is ever loaded back into a prompt; the rest is history you can
  search.
* **facts** - durable things worth remembering about the owner and their
  systems, each with a confidence and a source. These are small and few, and
  they go into every prompt.
* **commitments** - Roamies' best idea: things the owner *said they would do*.
  An assistant that remembers "you said you'd fix the server watchdog on Friday"
  is doing something a chatbot cannot.

Facts live here rather than in the vault when they are short and structured;
anything with narrative belongs in a vault note. The dividing line: if you would
want to read it as a page, it is a note; if it is a key-value truth, it is a
fact.
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY, ts REAL, role TEXT, content TEXT, meta TEXT
);
CREATE INDEX IF NOT EXISTS turns_ts ON turns(ts);

CREATE TABLE IF NOT EXISTS facts (
    key TEXT PRIMARY KEY, value TEXT NOT NULL, source TEXT, confidence REAL DEFAULT 0.8,
    updated REAL, hits INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS commitments (
    id INTEGER PRIMARY KEY, what TEXT NOT NULL, due TEXT, created REAL,
    done INTEGER DEFAULT 0, done_at REAL, source TEXT
);
"""


@dataclass
class Fact:
    key: str
    value: str
    source: str = ""
    confidence: float = 0.8


@dataclass
class Commitment:
    id: int
    what: str
    due: str = ""
    done: bool = False


class Store:
    def __init__(self, db_path: Path):
        self.path = Path(db_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(str(self.path), check_same_thread=False)
        self._con.executescript(SCHEMA)
        self._con.commit()

    def close(self) -> None:
        try:
            self._con.close()
        except Exception:
            pass

    # -- conversation --------------------------------------------------
    def add_turn(self, role: str, content: str, meta: dict | None = None) -> None:
        self._con.execute("INSERT INTO turns(ts, role, content, meta) VALUES(?,?,?,?)",
                          (time.time(), role, content, json.dumps(meta or {})))
        self._con.commit()

    def recent_turns(self, limit: int = 12) -> list[tuple[str, str]]:
        rows = self._con.execute(
            "SELECT role, content FROM turns ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return list(reversed(rows))

    def said_lately(self, seconds: float = 1200, limit: int = 6) -> list[str]:
        """The owner's last messages word for word, newest first."""
        rows = self._con.execute("SELECT content FROM turns WHERE role='user' AND ts>=? ORDER BY id DESC LIMIT ?", (time.time() - seconds, limit)).fetchall()
        return [r[0] for r in rows]

    def turn_count(self) -> int:
        return self._con.execute("SELECT COUNT(*) FROM turns").fetchone()[0]

    def prune_turns(self, keep: int = 2000) -> int:
        """Keep the table from growing without bound."""
        cur = self._con.execute(
            "DELETE FROM turns WHERE id NOT IN (SELECT id FROM turns ORDER BY id DESC LIMIT ?)",
            (keep,))
        self._con.commit()
        return cur.rowcount

    # -- facts ---------------------------------------------------------
    def remember(self, key: str, value: str, source: str = "", confidence: float = 0.8) -> None:
        self._con.execute(
            "INSERT INTO facts(key, value, source, confidence, updated) VALUES(?,?,?,?,?) "
            "ON CONFLICT(key) DO UPDATE SET value=excluded.value, source=excluded.source, "
            "confidence=excluded.confidence, updated=excluded.updated",
            (key.strip().lower(), value.strip(), source, confidence, time.time()))
        self._con.commit()

    def forget(self, key: str) -> bool:
        cur = self._con.execute("DELETE FROM facts WHERE key=?", (key.strip().lower(),))
        self._con.commit()
        return cur.rowcount > 0

    def facts(self, limit: int = 60) -> list[Fact]:
        rows = self._con.execute(
            "SELECT key, value, source, confidence FROM facts "
            "ORDER BY confidence DESC, updated DESC LIMIT ?", (limit,)).fetchall()
        return [Fact(*r) for r in rows]

    def fact(self, key: str) -> str:
        row = self._con.execute("SELECT value FROM facts WHERE key=?",
                                (key.strip().lower(),)).fetchone()
        return row[0] if row else ""

    # -- commitments -----------------------------------------------------
    def commit_to(self, what: str, due: str = "", source: str = "") -> int:
        cur = self._con.execute(
            "INSERT INTO commitments(what, due, created, source) VALUES(?,?,?,?)",
            (what.strip(), due.strip(), time.time(), source))
        self._con.commit()
        return int(cur.lastrowid or 0)

    def complete(self, cid: int) -> bool:
        cur = self._con.execute(
            "UPDATE commitments SET done=1, done_at=? WHERE id=? AND done=0", (time.time(), cid))
        self._con.commit()
        return cur.rowcount > 0

    def open_commitments(self) -> list[Commitment]:
        rows = self._con.execute(
            "SELECT id, what, due, done FROM commitments WHERE done=0 ORDER BY created"
        ).fetchall()
        return [Commitment(id=r[0], what=r[1], due=r[2] or "", done=bool(r[3])) for r in rows]

    def stats(self) -> dict:
        return {
            "turns": self.turn_count(),
            "facts": self._con.execute("SELECT COUNT(*) FROM facts").fetchone()[0],
            "open_commitments": len(self.open_commitments()),
            "db_bytes": self.path.stat().st_size if self.path.exists() else 0,
        }
