"""Remember what did not work, so it is not tried again tomorrow.

Without this an assistant has no learning curve at all: it clicks the wrong
thing on Monday, and clicks the same wrong thing on Friday, because nothing
survives the turn. Successes mostly take care of themselves -- a working route
gets repeated because it works. Failures are what need recording, because the
model has no way of knowing a route is a dead end until it walks it again.

What is stored is deliberately narrow: the action, where it was tried, and how
it failed. Enough to warn, not enough to become a second memory system.

Two uses:
  * before acting -- "this exact thing failed here twice before, and here is
    what happened";
  * in the prompt -- a short list of recent dead ends for the current app.

Entries decay: something that failed once a month ago should not haunt the
assistant forever, and UIs change.
"""

from __future__ import annotations

import hashlib
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS failures (
    id       INTEGER PRIMARY KEY,
    sig      TEXT NOT NULL,
    action   TEXT NOT NULL,
    target   TEXT,
    context  TEXT,
    reason   TEXT,
    count    INTEGER DEFAULT 1,
    first_at REAL,
    last_at  REAL
);
CREATE UNIQUE INDEX IF NOT EXISTS failures_sig ON failures(sig);
CREATE INDEX IF NOT EXISTS failures_ctx ON failures(context);
"""

STALE_AFTER = 14 * 24 * 3600        # a fortnight; UIs change
WARN_AT = 2                          # repeats before it is worth mentioning


@dataclass
class Failure:
    action: str
    target: str
    context: str
    reason: str
    count: int
    last_at: float

    def line(self) -> str:
        ago = time.time() - self.last_at
        when = f"{ago/3600:.0f}h ago" if ago > 3600 else f"{ago/60:.0f}m ago"
        times = f" ({self.count}x)" if self.count > 1 else ""
        return f"- {self.action} {self.target!r} in {self.context}{times}, {when}: {self.reason[:90]}"


def _sig(action: str, target: str, context: str) -> str:
    raw = f"{action.lower()}|{target.lower().strip()}|{context.lower().strip()}"
    return hashlib.sha1(raw.encode("utf-8", "replace")).hexdigest()[:16]


class FailureMemory:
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

    def record(self, action: str, target: str, context: str, reason: str) -> None:
        if not action or not reason:
            return
        now = time.time()
        sig = _sig(action, target, context)
        self._con.execute(
            "INSERT INTO failures(sig, action, target, context, reason, count, "
            "first_at, last_at) VALUES(?,?,?,?,?,1,?,?) "
            "ON CONFLICT(sig) DO UPDATE SET count = count + 1, last_at = excluded.last_at, "
            "reason = excluded.reason",
            (sig, action[:60], target[:120], context[:80], reason[:300], now, now))
        self._con.commit()

    def clear_success(self, action: str, target: str, context: str) -> None:
        """A route that works is no longer a dead end -- forget the failure."""
        self._con.execute("DELETE FROM failures WHERE sig=?",
                          (_sig(action, target, context),))
        self._con.commit()

    def check(self, action: str, target: str, context: str) -> Failure | None:
        row = self._con.execute(
            "SELECT action, target, context, reason, count, last_at FROM failures "
            "WHERE sig=? AND last_at > ?",
            (_sig(action, target, context), time.time() - STALE_AFTER)).fetchone()
        if not row or row[4] < WARN_AT:
            return None
        return Failure(*row)

    def recent(self, context: str = "", limit: int = 6) -> list[Failure]:
        cutoff = time.time() - STALE_AFTER
        if context:
            rows = self._con.execute(
                "SELECT action, target, context, reason, count, last_at FROM failures "
                "WHERE context=? AND last_at > ? ORDER BY last_at DESC LIMIT ?",
                (context[:80], cutoff, limit)).fetchall()
        else:
            rows = self._con.execute(
                "SELECT action, target, context, reason, count, last_at FROM failures "
                "WHERE last_at > ? AND count >= ? ORDER BY last_at DESC LIMIT ?",
                (cutoff, WARN_AT, limit)).fetchall()
        return [Failure(*r) for r in rows]

    def brief(self, context: str = "") -> str:
        """The block injected into a prompt. Empty when there is nothing to say."""
        items = self.recent(context)
        if not items:
            return ""
        return ("## Things that did not work before — do not repeat them\n"
                + "\n".join(f.line() for f in items))

    def forget_before(self, when: float) -> int:
        """Drop failures older than the running version, which may have fixed them."""
        cur = self._con.execute("DELETE FROM failures WHERE last_at < ?", (when,))
        self._con.commit()
        return cur.rowcount

    def prune(self) -> int:
        cur = self._con.execute("DELETE FROM failures WHERE last_at < ?",
                                (time.time() - STALE_AFTER,))
        self._con.commit()
        return cur.rowcount

    def stats(self) -> dict:
        n = self._con.execute("SELECT COUNT(*) FROM failures").fetchone()[0]
        rep = self._con.execute("SELECT COUNT(*) FROM failures WHERE count >= ?",
                                (WARN_AT,)).fetchone()[0]
        return {"known_failures": n, "repeated": rep}
