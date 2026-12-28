"""School work: tasks, marks, revision, and what is due.

Kept on disk, not in a conversation, because a to-do list that disappears
when the chat ends is not a to-do list.
"""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _state(cfg) -> Path:
    d = Path(str(cfg.get("paths.logs"))).parent / "state"
    d.mkdir(parents=True, exist_ok=True)
    return d


# See kernel/jsonstate: these files are written by several tools at once.
from ...kernel.jsonstate import load as _load, save as _save, update as _update


def _due_date(text: str) -> str:
    """An ISO date from plain words, or "" if there is no date in them."""
    from ...memory.when import day_of
    d = day_of(text)
    return d.isoformat() if d else ""


def register_school(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---- 30 ------------------------------------------------------------
    @reg.tool("todo_add",
              "Put something on the to-do list, with an optional due date in plain words "
              "('tomorrow', 'friday', 'in 3 days', '14 feb') and a subject.",
              _obj({"task": STR, "due": STR, "subject": STR}, ["task"]), Tier.SAFE)
    def todo_add(task: str, due: str = "", subject: str = "") -> ToolResult:
        p = _state(cfg) / "todo.json"
        if not task.strip():
            return ToolResult(False, "say what the task is.")
        iso = _due_date(due)
        if due and not iso:
            return ToolResult(False, f"could not read a date out of {due!r}. "
                                     f"Try 'tomorrow', 'friday', 'in 3 days' "
                                     f"or '14 feb'.")
        same = next((t for t in _load(p, []) or [] if not t.get("done")
                     and t.get("task", "").strip().lower() == task.strip().lower()), None)
        if same and same.get("due", "") == (iso or same.get("due", "")):
            return ToolResult(True, f"'{same['task']}' is already on the list.")
        entry = {"task": task.strip(), "due": iso, "subject": subject.strip(),
                 "added": datetime.now().isoformat(timespec="minutes"),
                 "done": False}
        items = _update(p, lambda cur: (cur or []) + [entry], [])
        when = f" due {iso}" if iso else ""
        return ToolResult(True, f"added: {task}{when}"
                          + (f" [{subject}]" if subject else "")
                          + f"  ({sum(1 for i in items if not i['done'])} open)")

    # ---- 31 ------------------------------------------------------------
    @reg.tool("todo_list",
              "What is still to do, soonest first, with anything overdue called out.",
              _obj({"subject": STR, "all": BOOL}), Tier.SAFE)
    def todo_list(subject: str = "", all: bool = False) -> ToolResult:
        items = _load(_state(cfg) / "todo.json", [])
        open_items = [i for i in items if all or not i.get("done")]
        if subject:
            open_items = [i for i in open_items
                          if subject.lower() in str(i.get("subject", "")).lower()]
        if not open_items:
            return ToolResult(True, "nothing on the list." if not subject else
                              f"nothing left for {subject}.")
        def key(i):
            return (i.get("due") or "9999-99-99", i.get("added", ""))
        open_items.sort(key=key)
        today = date.today().isoformat()
        overdue = [i for i in open_items if i.get("due") and i["due"] < today
                   and not i.get("done")]
        body = []
        if overdue:
            body.append(f"OVERDUE ({len(overdue)}):")
            for i in overdue:
                late = (date.today() - date.fromisoformat(i["due"])).days
                body.append(f"  {i['task']}  -- {late} day(s) late"
                            + (f" [{i['subject']}]" if i.get("subject") else ""))
            body.append("")
        rest = [i for i in open_items if i not in overdue]
        body.append(f"to do ({len(rest)}):")
        for i in rest:
            when = ""
            if i.get("due"):
                days = (date.fromisoformat(i["due"]) - date.today()).days
                when = ("  -- today" if days == 0 else
                        "  -- tomorrow" if days == 1 else f"  -- in {days} days")
            mark = "[done] " if i.get("done") else ""
            body.append(f"  {mark}{i['task']}{when}"
                        + (f" [{i['subject']}]" if i.get("subject") else ""))
        return ToolResult(True, "\n".join(body))

    # ---- 32 ------------------------------------------------------------
    @reg.tool("todo_done",
              "Tick something off the list -- a word or two from it is enough.",
              _obj({"match": STR}, ["match"]), Tier.SAFE)
    def todo_done(match: str) -> ToolResult:
        p = _state(cfg) / "todo.json"
        found: dict = {}

        def _tick(items):
            items = items or []
            hits = [i for i in items
                    if not i.get("done") and match.lower() in i["task"].lower()]
            found["hits"] = hits
            if len(hits) != 1:
                return items                 # changed nothing
            hits[0]["done"] = True
            hits[0]["finished"] = datetime.now().isoformat(timespec="minutes")
            return items

        items = _update(p, _tick, [])
        hits = found.get("hits") or []
        if not hits:
            return ToolResult(False, f"nothing open matches {match!r}.")
        if len(hits) > 1:
            return ToolResult(False, f"{len(hits)} tasks match {match!r}:\n"
                              + "\n".join(f"  {h['task']}" for h in hits[:8])
                              + "\nBe more specific.")
        left = sum(1 for i in items if not i.get("done"))
        return ToolResult(True, f"done: {hits[0]['task']}  ({left} left)")

    # ---- 33 ------------------------------------------------------------
    @reg.tool("grade_calc",
              "Work out a percentage and grade from marks, and say what is still needed to "
              "reach a target overall.",
              _obj({"scored": NUM, "total": NUM, "target": NUM, "weight": NUM},
                   ["scored", "total"]), Tier.SAFE)
    def grade_calc(scored: float, total: float, target: float = 0,
                   weight: float = 0) -> ToolResult:
        try:
            s, t = float(scored), float(total)
        except (TypeError, ValueError):
            return ToolResult(False, "marks have to be numbers.")
        if t <= 0:
            return ToolResult(False, "the total has to be more than zero.")
        pct = s / t * 100
        # ICSE bands, which is what this is actually for.
        grade = ("1 (distinction)" if pct >= 90 else "2 (distinction)" if pct >= 80
                 else "3 (first)" if pct >= 70 else "4 (pass)" if pct >= 60
                 else "5 (pass)" if pct >= 50 else "6 (pass)" if pct >= 40
                 else "fail")
        body = [f"{s:g}/{t:g} = {pct:.2f}%  -- grade {grade}"]
        if target:
            tgt = float(target)
            if weight:
                w = float(weight) / 100
                need = (tgt - pct * w) / (1 - w) if w < 1 else 0
                body.append(f"  this paper is {weight:g}% of the subject.")
                if w >= 1:
                    body.append("  it is the whole subject, so that is the result.")
                elif need > 100:
                    body.append(f"  {tgt:g}% overall is no longer reachable: "
                                f"the rest would have to score {need:.1f}%.")
                else:
                    body.append(f"  to finish on {tgt:g}%, the remaining "
                                f"{100 - weight:g}% must average {max(0, need):.1f}%.")
            else:
                gap = tgt - pct
                marks = gap * t / 100
                body.append(f"  {abs(gap):.1f} points {'short of' if gap > 0 else 'above'}"
                            f" {tgt:g}% -- {abs(marks):.1f} marks.")
        return ToolResult(True, "\n".join(body))

    # ---- 34 ------------------------------------------------------------
    @reg.tool("revision_plan",
              "Split a syllabus over the days left before an exam, so revision is a "
              "schedule rather than a worry.",
              _obj({"subject": STR, "topics": {"type": "array", "items": STR},
                    "exam_date": STR, "hours_per_day": NUM},
                   ["topics", "exam_date"]), Tier.SAFE)
    def revision_plan(topics: list, exam_date: str, subject: str = "",
                      hours_per_day: float = 2) -> ToolResult:
        iso = _due_date(exam_date)
        if not iso:
            return ToolResult(False, f"could not read a date out of {exam_date!r}.")
        exam = date.fromisoformat(iso)
        days = (exam - date.today()).days
        if days < 0:
            return ToolResult(False, f"{iso} has already passed.")
        items = [str(t).strip() for t in topics if str(t).strip()]
        if not items:
            return ToolResult(False, "list at least one topic.")
        if days == 0:
            return ToolResult(True, f"the exam is today. "
                                    f"{len(items)} topic(s) left -- skim all of "
                                    f"them rather than studying one properly.")
        # Leave the last day clear for going back over everything.
        study_days = max(1, days - 1)
        per_day = max(1, round(len(items) / study_days))
        body = [f"{subject or 'revision'}: {len(items)} topics, {days} day(s) "
                f"until {iso} ({exam:%A})",
                f"  about {per_day} topic(s) a day over {study_days} days, "
                f"{hours_per_day:g}h each day", ""]
        i = 0
        for d in range(study_days):
            day = date.today() + timedelta(days=d)
            chunk = items[i:i + per_day]
            if not chunk:
                break
            body.append(f"  {day:%a %d %b}: " + ", ".join(chunk))
            i += per_day
        if i < len(items):
            body.append(f"  (and {len(items) - i} topic(s) that did not fit -- "
                        f"the plan is tight)")
        body.append(f"  {exam - timedelta(days=1):%a %d %b}: go back over everything")
        return ToolResult(True, "\n".join(body))

    # ---- 35 ------------------------------------------------------------
    @reg.tool("exam_countdown",
              "Record exam dates and show what is coming, nearest first.",
              _obj({"subject": STR, "when": STR, "remove": BOOL}), Tier.SAFE)
    def exam_countdown(subject: str = "", when: str = "",
                       remove: bool = False) -> ToolResult:
        p = _state(cfg) / "exams.json"
        exams = _load(p, {}) or {}
        if subject and remove:
            if subject.strip() not in exams:
                return ToolResult(False, f"no exam recorded for {subject!r}.")
            _update(p, lambda cur: {k: v for k, v in (cur or {}).items()
                                    if k != subject.strip()}, {})
            return ToolResult(True, f"removed {subject}.")
        if subject and when:
            iso = _due_date(when)
            if not iso:
                return ToolResult(False, f"could not read a date out of {when!r}.")
            exams = _update(p, lambda cur: {**(cur or {}),
                                            subject.strip(): iso}, {})
        if not exams:
            return ToolResult(True, "no exams recorded. "
                                    "Give a subject and a date to add one.")
        rows = sorted(((date.fromisoformat(v), k) for k, v in exams.items()))
        body = [f"{len(rows)} exam(s):"]
        for d, name in rows:
            days = (d - date.today()).days
            label = ("TODAY" if days == 0 else "tomorrow" if days == 1 else
                     f"{days} days" if days > 0 else f"{-days} days ago")
            body.append(f"  {d.isoformat()} ({d:%a})  {name:<22} {label}")
        soon = [(d, n) for d, n in rows if 0 <= (d - date.today()).days <= 7]
        if soon:
            body.append("")
            body.append(f"within the week: " + ", ".join(n for _d, n in soon))
        return ToolResult(True, "\n".join(body))

    # ---- 36 ------------------------------------------------------------
    @reg.tool("log_expense",
              "Note money spent, and see where it has been going.",
              _obj({"amount": NUM, "what": STR, "days": INT}), Tier.SAFE)
    def log_expense(amount: float = 0, what: str = "", days: int = 30) -> ToolResult:
        p = _state(cfg) / "expenses.json"
        rows = _load(p, []) or []
        if amount < 0:
            return ToolResult(False, "the amount has to be more than 0.")
        if amount and not what.strip():
            return ToolResult(False, f"what was the {amount:g} spent on?")
        if amount and what:
            rows = _update(p, lambda cur: (cur or []) + [
                {"amount": float(amount), "what": what.strip(),
                 "on": date.today().isoformat()}], [])
        if not rows:
            return ToolResult(True, "nothing logged yet. "
                                    "Give an amount and what it was for.")
        window = max(1, int(days))
        cutoff = (date.today() - timedelta(days=window)).isoformat()
        recent = [r for r in rows if r.get("on", "") >= cutoff]
        total = sum(r["amount"] for r in recent)
        by_thing: dict[str, float] = {}
        for r in recent:
            by_thing[r["what"]] = by_thing.get(r["what"], 0) + r["amount"]
        body = [f"last {window} days: {total:,.2f} across {len(recent)} entries "
                f"({total / window:,.2f} a day)"]
        if by_thing:
            body.append("biggest:")
            for name, amt in sorted(by_thing.items(), key=lambda kv: -kv[1])[:8]:
                body.append(f"  {amt:9,.2f}  {name}")
        if amount and what:
            body.insert(0, f"logged {float(amount):,.2f} for {what}.")
        return ToolResult(True, "\n".join(body))

    # ---- 37 ------------------------------------------------------------
    @reg.tool("flashcards",
              "Make and review question-and-answer cards from the notebook or from text. "
              "Shows the cards least recently got right first.",
              _obj({"add_q": STR, "add_a": STR, "review": INT, "deck": STR}), Tier.SAFE)
    def flashcards(add_q: str = "", add_a: str = "", review: int = 0,
                   deck: str = "default") -> ToolResult:
        p = _state(cfg) / "flashcards.json"
        decks = _load(p, {}) or {}
        cards = decks.get(deck) or []
        if bool(add_q.strip()) != bool(add_a.strip()):
            return ToolResult(False, "a card needs both a question and an answer.")
        if add_q and add_a:
            def _add(cur):
                cur = cur or {}
                cur.setdefault(deck, []).append(
                    {"q": add_q.strip(), "a": add_a.strip(),
                     "seen": 0, "right": 0, "last": ""})
                return cur
            decks = _update(p, _add, {})
            return ToolResult(True, f"added {add_q.strip()[:60]!r} to '{deck}' "
                                    f"({len(decks[deck])} cards).")
        if not cards:
            return ToolResult(True, f"deck '{deck}' is empty. "
                                    f"Add a card with add_q and add_a.")
        if review:
            n = max(1, min(int(review), len(cards)))
            weakest = sorted(cards, key=lambda c: (c.get("right", 0)
                                                   - c.get("seen", 0), c.get("last", "")))
            body = [f"{n} card(s) from '{deck}', weakest first:"]
            for i, c in enumerate(weakest[:n], 1):
                body.append(f"  {i}. Q: {c['q']}")
                body.append(f"     A: {c['a']}")
            return ToolResult(True, "\n".join(body))
        return ToolResult(True, f"deck '{deck}': {len(cards)} card(s). "
                                f"Call with review to see some.")
