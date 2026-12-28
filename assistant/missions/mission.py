"""Missions: long-running goals that outlive a conversation.

The difference between a workflow and a mission is time and autonomy. A
workflow runs now, in order, and finishes. A mission is "train a classifier on
this data and tell me when it's done" -- it may run for six hours, wait on a
machine somewhere else, survive a restart of this program, and report back when
there is something to report.

That demands three things a normal turn does not have:

* **Persistence.** State lives in SQLite, not in memory. Close the assistant,
  reboot the laptop, and a running mission is picked up again.
* **Waiting as a first-class state.** Most of a mission's life is spent waiting
  on an external job. A mission in `waiting` costs nothing: the runner polls it
  on a schedule rather than holding a thread.
* **A report at the end.** The point is to be told. Completion writes a vault
  note, fires a notification, and optionally speaks.

Statuses
    planning -> running -> waiting -> running -> done
                    \\-> failed        \\-> cancelled
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

SCHEMA = """
CREATE TABLE IF NOT EXISTS missions (
    id         TEXT PRIMARY KEY,
    goal       TEXT NOT NULL,
    status     TEXT NOT NULL,
    created    REAL,
    updated    REAL,
    phase      TEXT,
    plan       TEXT,          -- JSON
    watch      TEXT,          -- JSON: external jobs being polled
    log        TEXT,          -- JSON list of {t, text}
    report     TEXT,
    error      TEXT,
    cost_usd   REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS missions_status ON missions(status);
"""

ACTIVE = ("planning", "running", "waiting")
TERMINAL = ("done", "failed", "cancelled")


@dataclass
class Watch:
    """An external job this mission is waiting on."""
    kind: str                     # hf_job | kaggle | local | agent
    ref: str                      # job id / kernel slug / job id
    note: str = ""
    started: float = field(default_factory=time.time)

    def to_dict(self) -> dict:
        return {"kind": self.kind, "ref": self.ref, "note": self.note,
                "started": self.started}

    @staticmethod
    def from_dict(d: dict) -> "Watch":
        return Watch(kind=str(d.get("kind", "")), ref=str(d.get("ref", "")),
                     note=str(d.get("note", "")), started=float(d.get("started", 0)))


@dataclass
class Mission:
    id: str
    goal: str
    status: str = "planning"
    phase: str = ""
    created: float = field(default_factory=time.time)
    updated: float = field(default_factory=time.time)
    plan: list[dict] = field(default_factory=list)
    watch: list[Watch] = field(default_factory=list)
    log: list[dict] = field(default_factory=list)
    report: str = ""
    error: str = ""
    cost_usd: float = 0.0

    @property
    def active(self) -> bool:
        return self.status in ACTIVE

    @property
    def elapsed(self) -> float:
        return (self.updated if self.status in TERMINAL else time.time()) - self.created

    def note(self, text: str) -> None:
        self.log.append({"t": time.time(), "text": str(text)[:1000]})
        self.log = self.log[-80:]           # bounded; the vault keeps the long story
        self.updated = time.time()

    def summary(self) -> str:
        mins = self.elapsed / 60
        dur = f"{mins:.0f}m" if mins < 90 else f"{mins/60:.1f}h"
        line = f"[{self.id}] {self.status:8} {dur:>5}  {self.goal[:64]}"
        if self.phase:
            line += f"\n      phase: {self.phase}"
        if self.watch:
            line += "\n      waiting on: " + ", ".join(
                f"{w.kind}:{w.ref}" for w in self.watch)
        if self.error:
            line += f"\n      error: {self.error[:200]}"
        return line

    def to_row(self) -> tuple:
        return (self.id, self.goal, self.status, self.created, self.updated, self.phase,
                json.dumps(self.plan), json.dumps([w.to_dict() for w in self.watch]),
                json.dumps(self.log), self.report, self.error, self.cost_usd)

    @staticmethod
    def from_row(r: tuple) -> "Mission":
        return Mission(
            id=r[0], goal=r[1], status=r[2], created=r[3] or 0, updated=r[4] or 0,
            phase=r[5] or "", plan=_loads(r[6], []),
            watch=[Watch.from_dict(d) for d in _loads(r[7], [])],
            log=_loads(r[8], []), report=r[9] or "", error=r[10] or "",
            cost_usd=float(r[11] or 0))


def _loads(raw: Any, default):
    try:
        return json.loads(raw) if raw else default
    except (json.JSONDecodeError, TypeError):
        return default


class MissionStore:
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

    def create(self, goal: str) -> Mission:
        m = Mission(id=uuid.uuid4().hex[:6], goal=goal.strip())
        self.save(m)
        return m

    def save(self, m: Mission) -> None:
        m.updated = time.time()
        self._con.execute(
            "INSERT INTO missions(id,goal,status,created,updated,phase,plan,watch,log,"
            "report,error,cost_usd) VALUES(?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET goal=excluded.goal, status=excluded.status, "
            "updated=excluded.updated, phase=excluded.phase, plan=excluded.plan, "
            "watch=excluded.watch, log=excluded.log, report=excluded.report, "
            "error=excluded.error, cost_usd=excluded.cost_usd", m.to_row())
        self._con.commit()

    def get(self, mid: str) -> Mission | None:
        r = self._con.execute("SELECT * FROM missions WHERE id=?", (mid,)).fetchone()
        return Mission.from_row(r) if r else None

    def all(self, limit: int = 50) -> list[Mission]:
        rows = self._con.execute(
            "SELECT * FROM missions ORDER BY created DESC LIMIT ?", (limit,)).fetchall()
        return [Mission.from_row(r) for r in rows]

    def active(self) -> list[Mission]:
        q = ",".join("?" * len(ACTIVE))
        rows = self._con.execute(
            f"SELECT * FROM missions WHERE status IN ({q}) ORDER BY created", ACTIVE).fetchall()
        return [Mission.from_row(r) for r in rows]

    def stats(self) -> dict:
        by = dict(self._con.execute(
            "SELECT status, COUNT(*) FROM missions GROUP BY status").fetchall())
        spend = self._con.execute("SELECT COALESCE(SUM(cost_usd),0) FROM missions").fetchone()[0]
        return {"by_status": by, "total_spend_usd": round(float(spend), 4)}
