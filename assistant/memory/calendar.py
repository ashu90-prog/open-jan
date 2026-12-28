"""Jan's own calendar: dates, recurrence and reminders, with no account.

Deliberately not Google Calendar. This exists so Jan can hold the things a
person mentions in passing -- a birthday, an exam, a deadline -- without the
owner having to open anything or sign in to anything. Plain SQLite next to the
vault, and an .ics export for when it does need to reach a real calendar.

The behaviour that makes it worth having is the *noticing*: when someone says
"her birthday is coming up" Jan should register that a date exists, ask once
for the date if it does not know it, and never ask again. A calendar you have
to be told to use is just a worse version of the one already on the phone.

Recurrence is kept to the one case that actually matters here -- yearly, for
birthdays and anniversaries. Anything more elaborate belongs in a real
calendar, and `export_ics` is how it gets there.
"""

from __future__ import annotations

import re
import sqlite3
import time
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS events (
    id        INTEGER PRIMARY KEY,
    title     TEXT NOT NULL,
    on_date   TEXT NOT NULL,          -- YYYY-MM-DD
    at_time   TEXT,                   -- HH:MM, optional
    yearly    INTEGER DEFAULT 0,      -- birthdays, anniversaries
    who       TEXT,
    notes     TEXT,
    remind_days INTEGER DEFAULT 3,
    created   REAL,
    last_told REAL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS events_date ON events(on_date);

-- Something Jan knows it needs a date for, but has not been told yet.
CREATE TABLE IF NOT EXISTS pending (
    id       INTEGER PRIMARY KEY,
    what     TEXT NOT NULL UNIQUE,
    who      TEXT,
    heard    TEXT,
    asked    INTEGER DEFAULT 0,
    created  REAL
);
"""

# "her birthday is coming up", "my exam next week", "our anniversary"
# Words that name an event on their own: nobody says "birthday" about
# anything but a birthday.
DATE_WORTHY = re.compile(
    r"(?i)\b(birthday|anniversary|exam|interview|deadline|due date|flight|"
    r"appointment|wedding|viva)\b")
# Words that name an event only in the right company. "result" is the reason
# this split exists: "tell me the result in two lines" was being heard as an
# upcoming event, and Jan asked when the result was.
VAGUE_WORTHY = re.compile(r"(?i)\b(result|presentation|submission|test)\b")
# Something that places a word in the future, which is what makes a vague one
# an event worth a date.
FUTURE_CUE = re.compile(
    r"(?i)\b(is|are|on|coming|upcoming|soon|next|scheduled|before|after|"
    r"due|approaching|ahead|prepare|preparing|revise|revising)\b")
# An instruction aimed at Jan is never a mention of the owner's own life.
AN_ORDER = re.compile(
    r"(?i)^\s*(tell|show|give|run|open|find|search|write|make|read|list|"
    r"explain|summarise|summarize|check|fix|do|get|play|send|add|set|"
    r"remind|create|build|start|stop|close|delete|remove|update)\b")
HAS_DATE = re.compile(
    r"(?i)\b(\d{1,2}(st|nd|rd|th)?\s+(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)"
    r"|(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)\w*\s+\d{1,2}"
    r"|\d{4}-\d{2}-\d{2}|\d{1,2}/\d{1,2}|today|tomorrow|next (week|month|monday|"
    r"tuesday|wednesday|thursday|friday|saturday|sunday))\b")
WHOSE = re.compile(r"(?i)\b(my|his|her|their|our)\s+(\w+)('s)?\s+(birthday|anniversary)")

MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


@dataclass
class Event:
    id: int
    title: str
    on_date: str
    at_time: str
    yearly: bool
    who: str
    notes: str
    remind_days: int

    def next_occurrence(self, today: date | None = None) -> date:
        today = today or date.today()
        try:
            d = datetime.strptime(self.on_date, "%Y-%m-%d").date()
        except ValueError:
            return today
        if not self.yearly:
            return d
        def on(year: int) -> date:
            try:
                return d.replace(year=year)
            except ValueError:             # born on 29 February: the 28th in other years
                return date(year, 2, 28)
        return on(today.year) if on(today.year) >= today else on(today.year + 1)

    def days_away(self, today: date | None = None) -> int:
        return (self.next_occurrence(today) - (today or date.today())).days

    def line(self, today: date | None = None) -> str:
        n = self.days_away(today)
        when = ("today" if n == 0 else "tomorrow" if n == 1
                else f"in {n} days" if 0 < n < 60 else self.next_occurrence(today).isoformat())
        bits = [f"[{self.id}] {self.title}", f"— {when}",
                f"({self.next_occurrence(today).strftime('%a %d %b')})"]
        if self.at_time:
            bits.append(f"at {self.at_time}")
        if self.yearly:
            bits.append("· yearly")
        return " ".join(bits)


def parse_date(text: str, today: date | None = None) -> str | None:
    """Turn everyday date wording into YYYY-MM-DD. None when unsure."""
    from .when import day_of
    d = day_of(text, today)
    return d.isoformat() if d else None


class Calendar:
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

    # -- events --------------------------------------------------------
    def add(self, title: str, on_date: str, at_time: str = "", yearly: bool = False,
            who: str = "", notes: str = "", remind_days: int = 3) -> int:
        iso = parse_date(on_date) or on_date
        cur = self._con.execute(
            "INSERT INTO events(title, on_date, at_time, yearly, who, notes, "
            "remind_days, created) VALUES(?,?,?,?,?,?,?,?)",
            (title.strip()[:120], iso, at_time.strip()[:8], int(bool(yearly)),
             who.strip()[:60], notes.strip()[:400], int(remind_days), time.time()))
        self._con.commit()
        self.resolve_pending(title)
        return int(cur.lastrowid or 0)

    def remove(self, event_id: int) -> bool:
        cur = self._con.execute("DELETE FROM events WHERE id=?", (event_id,))
        self._con.commit()
        return cur.rowcount > 0

    def all(self) -> list[Event]:
        rows = self._con.execute(
            "SELECT id,title,on_date,at_time,yearly,who,notes,remind_days FROM events"
        ).fetchall()
        evs = [Event(r[0], r[1], r[2], r[3] or "", bool(r[4]), r[5] or "", r[6] or "", r[7])
               for r in rows]
        return sorted(evs, key=lambda e: e.days_away())

    def upcoming(self, within_days: int = 30) -> list[Event]:
        return [e for e in self.all() if 0 <= e.days_away() <= within_days]

    def due_reminders(self) -> list[Event]:
        """Events inside their reminder window that have not been mentioned today."""
        out = []
        today = time.strftime("%Y-%m-%d")
        for e in self.all():
            n = e.days_away()
            if not (0 <= n <= e.remind_days):
                continue
            row = self._con.execute("SELECT last_told FROM events WHERE id=?",
                                    (e.id,)).fetchone()
            last = time.strftime("%Y-%m-%d", time.localtime(row[0])) if row and row[0] else ""
            if last != today:
                out.append(e)
        return out

    def mark_told(self, event_id: int) -> None:
        self._con.execute("UPDATE events SET last_told=? WHERE id=?",
                          (time.time(), event_id))
        self._con.commit()

    # -- the noticing --------------------------------------------------
    def notice(self, text: str) -> str | None:
        """Spot a date-worthy thing mentioned with no date, and remember to ask.

        Free: a regex pass, no model call. Returns the question to ask, once.
        """
        text = re.sub(r"[A-Za-z]:\\\S+", " ", text or "")       # "exam" in the name of a folder is no exam
        if HAS_DATE.search(text):
            return None
        # "tell me the result", "show me the exam paper" -- the owner is
        # giving an instruction, not mentioning something in their diary.
        if AN_ORDER.match(text):
            return None
        hit = DATE_WORTHY.search(text)
        if hit is None:
            vague = VAGUE_WORTHY.search(text)
            # A vague word counts only if something puts it in the future.
            if vague is None or not FUTURE_CUE.search(text):
                return None
            hit = vague
        m = WHOSE.search(text)
        who = (m.group(2) if m else "").strip()
        # "girlfriends" -> "girlfriend", so the question does not come out as
        # "girlfriends's birthday".
        who = re.sub(r"'?s$", "", who) if len(who) > 3 else who
        kind = hit.group(1).lower()
        what = f"{who} {kind}".strip() if who else kind
        # Match on the KIND as well as the exact phrase: "her birthday is
        # coming up" and "my girlfriend's birthday" are the same question, and
        # asking twice in different words is exactly the nagging to avoid.
        row = self._con.execute(
            "SELECT asked FROM pending WHERE what=? OR what LIKE ? OR ? LIKE '%'||what",
            (what, f"%{kind}", what)).fetchone()
        if row:
            return None                       # already asked once; do not nag
        if self._con.execute("SELECT 1 FROM events WHERE lower(title) LIKE ?",
                             (f"%{what.lower()}%",)).fetchone():
            return None                       # already in the calendar
        self._con.execute(
            "INSERT OR IGNORE INTO pending(what, who, heard, asked, created) "
            "VALUES(?,?,?,1,?)", (what, who, text[:200], time.time()))
        self._con.commit()
        subject = (who + "'s " + kind) if who else ("the " + what)
        return "When is " + subject + "? I'll remember it."

    def resolve_pending(self, title: str) -> None:
        t = title.lower()
        for (what,) in self._con.execute("SELECT what FROM pending").fetchall():
            if what and (what in t or t in what):
                self._con.execute("DELETE FROM pending WHERE what=?", (what,))
        self._con.commit()

    def open_questions(self) -> list[str]:
        return [r[0] for r in self._con.execute(
            "SELECT what FROM pending ORDER BY created DESC LIMIT 5").fetchall()]

    # -- for the prompt ------------------------------------------------
    def brief(self, within_days: int = 14) -> str:
        evs = self.upcoming(within_days)
        if not evs:
            return ""
        return "## Coming up\n" + "\n".join("- " + e.line() for e in evs[:8])

    def export_ics(self, path: Path) -> int:
        """Write a real .ics so these can be moved into a proper calendar."""
        lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jan//EN"]
        for e in self.all():
            d = e.next_occurrence()
            stamp = d.strftime("%Y%m%d")
            lines += ["BEGIN:VEVENT", f"UID:jan-{e.id}@local",
                      f"DTSTART;VALUE=DATE:{stamp}", f"SUMMARY:{e.title}"]
            if e.yearly:
                lines.append("RRULE:FREQ=YEARLY")
            if e.notes:
                lines.append(f"DESCRIPTION:{e.notes}")
            lines.append("END:VEVENT")
        lines.append("END:VCALENDAR")
        Path(path).write_text("\r\n".join(lines), encoding="utf-8")
        return len(self.all())

    def stats(self) -> dict:
        return {"events": len(self.all()), "upcoming_30d": len(self.upcoming(30)),
                "awaiting_a_date": len(self.open_questions())}
