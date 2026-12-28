"""Studying: understanding, practising, remembering."""

from __future__ import annotations

import json
import random
import re
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_learn(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    def S(n: str) -> Path:
        d = Path(str(cfg.get("paths.logs"))).parent / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / n

    @reg.tool("review_schedule",
              "When to revise each topic so it sticks -- spacing the reviews out rather "
              "than cramming. Mark a topic reviewed and it tells you when to return.",
              _obj({"topic": STR, "reviewed": BOOL, "difficulty": STR}), Tier.SAFE)
    def review_schedule(topic: str = "", reviewed: bool = False,
                        difficulty: str = "ok") -> ToolResult:
        p = S("reviews.json")
        today = date.today()
        if topic and reviewed:
            # Spacing roughly doubles each time it goes well, and resets when
            # it does not. This is the whole of spaced repetition that matters.
            def _mark(cur):
                cur = cur or {}
                rec = cur.get(topic.strip(), {"gap": 1, "times": 0})
                d = difficulty.lower()
                if d in ("hard", "bad", "forgot"):
                    rec["gap"] = 1
                elif d in ("easy", "good"):
                    rec["gap"] = min(int(rec.get("gap", 1)) * 3, 120)
                else:
                    rec["gap"] = min(int(rec.get("gap", 1)) * 2, 90)
                rec["times"] = int(rec.get("times", 0)) + 1
                rec["last"] = today.isoformat()
                rec["due"] = (today + timedelta(days=rec["gap"])).isoformat()
                cur[topic.strip()] = rec
                return cur
            rows = _update(p, _mark, {})
            rec = rows[topic.strip()]
            return ToolResult(True, f"{topic}: reviewed {rec['times']} time(s). "
                                    f"Next on {rec['due']} "
                                    f"(in {rec['gap']} days).")
        if topic:
            _update(p, lambda cur: {**(cur or {}), topic.strip(): {
                "gap": 1, "times": 0, "last": "",
                "due": today.isoformat()}}, {})
            return ToolResult(True, f"{topic} added -- due for its first review "
                                    f"today.")
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "nothing scheduled. Give a topic to add one.")
        due, soon = [], []
        for name, rec in rows.items():
            d = rec.get("due") or today.isoformat()
            days = (date.fromisoformat(d) - today).days
            (due if days <= 0 else soon).append((days, name, rec))
        body = []
        if due:
            body.append(f"due now ({len(due)}):")
            for days, name, rec in sorted(due):
                late = f"{-days} days overdue" if days < 0 else "today"
                body.append(f"  {name[:40]:<40} {late}  "
                            f"(reviewed {rec.get('times', 0)}x)")
        if soon:
            body.append(f"\ncoming up:")
            for days, name, rec in sorted(soon)[:12]:
                body.append(f"  {name[:40]:<40} in {days} days")
        return ToolResult(True, "\n".join(body))

    @reg.tool("quiz_from_text",
              "Turn a passage into questions by blanking out its key terms -- practice "
              "from the actual material rather than generic questions.",
              _obj({"text": STR, "path": STR, "count": INT}), Tier.SAFE)
    def quiz_from_text(text: str = "", path: str = "",
                       count: int = 8) -> ToolResult:
        if path:
            p = Path(path)
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            text = p.read_text(encoding="utf-8", errors="replace")
        if not text or len(text.split()) < 30:
            return ToolResult(False, "give a passage of at least 30 words.")
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text)
                 if 8 <= len(s.split()) <= 40]
        if not sents:
            return ToolResult(False, "no sentences the right length to make "
                                     "questions from.")
        stop = set("""the a an and or but of to in on at for with is are was were be
            been it its this that these those as by from not if then so we you they
            he she do does did have has had will would can could there their them
            which who what when where why how most some many such very also""".split())
        # The words worth testing are the uncommon, content-carrying ones.
        freq = Counter(w.lower() for w in re.findall(r"[A-Za-z][a-z]{3,}", text))
        rng = random.Random(len(text))
        out, used = [], set()
        for s in rng.sample(sents, min(len(sents), int(count) * 3)):
            words = [w for w in re.findall(r"\b[A-Za-z][A-Za-z-]{3,}\b", s)
                     if w.lower() not in stop and freq[w.lower()] <= 4
                     and w.lower() not in used]
            if not words:
                continue
            word = max(words, key=len)
            used.add(word.lower())
            out.append((re.sub(rf"\b{re.escape(word)}\b", "______", s, count=1),
                        word))
            if len(out) >= int(count):
                break
        if not out:
            return ToolResult(False, "could not find distinctive terms to test.")
        body = [f"{len(out)} question(s):"]
        for i, (q, _a) in enumerate(out, 1):
            body.append(f"  {i}. {q}")
        body.append("\nanswers:")
        body.append("  " + ", ".join(f"{i}. {a}" for i, (_q, a) in enumerate(out, 1)))
        return ToolResult(True, "\n".join(body))

    @reg.tool("explain_simply",
              "Break a passage into its key points, shortest first -- a starting point "
              "for understanding something dense.",
              _obj({"text": STR, "path": STR, "points": INT}), Tier.SAFE)
    def explain_simply(text: str = "", path: str = "",
                       points: int = 6) -> ToolResult:
        if path:
            p = Path(path)
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            text = p.read_text(encoding="utf-8", errors="replace")
        if not text:
            return ToolResult(False, "give text or a file.")
        sents = [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]
        if not sents:
            return ToolResult(False, "nothing to break down.")
        # Score by how much of the passage's own vocabulary each sentence
        # carries, then order by how easy they are to read.
        words = Counter(w.lower() for w in re.findall(r"[a-z]{4,}", text.lower()))
        scored = []
        for s in sents:
            ws = re.findall(r"[a-z]{4,}", s.lower())
            if not ws:
                continue
            weight = sum(words[w] for w in ws) / len(ws)
            scored.append((weight, len(s.split()), s))
        scored.sort(reverse=True)
        keep = sorted(scored[:max(2, int(points))], key=lambda t: t[1])
        body = [f"the {len(keep)} points that carry the most of it, "
                f"simplest first:"]
        for _w, _l, s in keep:
            body.append(f"  - {s[:200]}")
        hard = [w for w, c in words.most_common(40) if len(w) > 9][:8]
        if hard:
            body.append(f"\nterms worth looking up: {', '.join(hard)}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("study_timer",
              "Start a focus block with breaks and keep count of them. Call again to see "
              "how the session is going.",
              _obj({"minutes": INT, "subject": STR, "stop": BOOL}), Tier.SAFE)
    def study_timer(minutes: int = 25, subject: str = "", stop: bool = False) -> ToolResult:
        p = S("study_session.json")
        now = datetime.now()
        rec = _load(p, {}) or {}
        if stop:
            if not rec.get("started"):
                return ToolResult(False, "no session is running.")
            started = datetime.fromisoformat(rec["started"])
            mins = (now - started).total_seconds() / 60
            _update(S("time_log.json"), lambda cur: (cur or []) + [
                {"what": f"study: {rec.get('subject', 'study')}",
                 "seconds": round(mins * 60), "on": date.today().isoformat()}], [])
            _update(p, lambda cur: {}, {})
            return ToolResult(True, f"session ended: {mins:.0f} minutes on "
                                    f"{rec.get('subject', 'study')} "
                                    f"({rec.get('blocks', 1)} block(s)). Logged.")
        if rec.get("started"):
            started = datetime.fromisoformat(rec["started"])
            mins = (now - started).total_seconds() / 60
            target = int(rec.get("minutes", 25))
            left = target - mins % target
            return ToolResult(True, f"{rec.get('subject', 'study')}: "
                                    f"{mins:.0f} minutes so far, "
                                    f"{left:.0f} until the next break.")
        _update(p, lambda cur: {"started": now.isoformat(timespec="seconds"),
                                "minutes": max(5, int(minutes)),
                                "subject": subject or "study",
                                "blocks": 1}, {})
        return ToolResult(True, f"started a {max(5, int(minutes))}-minute block on "
                                f"{subject or 'study'}. "
                                f"Ask again for progress, or stop to end it.")

    @reg.tool("vocabulary_builder",
              "Collect words you have met and want to keep, and test yourself on them.",
              _obj({"word": STR, "meaning": STR, "test": INT}), Tier.SAFE)
    def vocabulary_builder(word: str = "", meaning: str = "",
                           test: int = 0) -> ToolResult:
        p = S("vocab.json")
        if word and meaning:
            _update(p, lambda cur: {**(cur or {}), word.strip().lower(): {
                "meaning": meaning, "added": date.today().isoformat()}}, {})
            rows = _load(p, {}) or {}
            return ToolResult(True, f"added {word} ({len(rows)} words kept). "
                                    f"It will also help Jan hear the word "
                                    f"correctly if you say it.")
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "no words kept yet.")
        if test:
            n = max(1, min(int(test), len(rows)))
            picked = random.Random(0).sample(sorted(rows), n)
            body = [f"{n} word(s) to define:"]
            body += [f"  {i}. {w}" for i, w in enumerate(picked, 1)]
            body.append("\nmeanings:")
            body += [f"  {i}. {rows[w]['meaning'][:90]}"
                     for i, w in enumerate(picked, 1)]
            return ToolResult(True, "\n".join(body))
        return ToolResult(True, f"{len(rows)} word(s): "
                          + ", ".join(sorted(rows)[:40]))

    @reg.tool("formula_sheet",
              "Keep and look up the formulas for a subject, so they are in one place "
              "before an exam.",
              _obj({"subject": STR, "name": STR, "formula": STR}), Tier.SAFE)
    def formula_sheet(subject: str = "", name: str = "",
                      formula: str = "") -> ToolResult:
        p = S("formulas.json")
        if subject and name and formula:
            def _add(cur):
                cur = cur or {}
                cur.setdefault(subject.strip().lower(), {})[name.strip()] = formula
                return cur
            _update(p, _add, {})
            return ToolResult(True, f"saved {name} under {subject}.")
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "no formulas kept. Give subject, name and "
                                    "formula to add one.")
        if subject:
            sub = rows.get(subject.strip().lower())
            if not sub:
                return ToolResult(False, f"nothing for {subject!r}. "
                                         f"Have: {', '.join(rows)}")
            body = [f"{subject} ({len(sub)} formula(s)):"]
            for k, v in sorted(sub.items()):
                body.append(f"  {k:<28} {v}")
            return ToolResult(True, "\n".join(body))
        return ToolResult(True, "\n".join(
            f"  {s}: {len(f)} formula(s)" for s, f in sorted(rows.items())))

    @reg.tool("exam_readiness",
              "How ready you are for a recorded exam: topics covered, reviews due, days "
              "left, and what has not been touched.",
              _obj({"subject": STR}, ["subject"]), Tier.SAFE)
    def exam_readiness(subject: str) -> ToolResult:
        exams = _load(S("exams.json"), {}) or {}
        hit = next((k for k in exams if subject.lower() in k.lower()), None)
        if not hit:
            return ToolResult(False, f"no exam recorded for {subject!r}. "
                                     f"exam_countdown adds one."
                              + (f" Have: {', '.join(exams)}" if exams else ""))
        when = date.fromisoformat(exams[hit])
        days = (when - date.today()).days
        reviews = _load(S("reviews.json"), {}) or {}
        mine = {k: v for k, v in reviews.items()
                if subject.lower() in k.lower()}
        due = [k for k, v in mine.items()
               if v.get("due", "9999") <= date.today().isoformat()]
        never = [k for k, v in mine.items() if not v.get("times")]
        body = [f"{hit}: {when.isoformat()} ({when:%A}), {days} day(s) away",
                f"  topics tracked: {len(mine)}"]
        if mine:
            avg = sum(v.get("times", 0) for v in mine.values()) / len(mine)
            body.append(f"  reviewed on average {avg:.1f} time(s) each")
        if due:
            body.append(f"  due for review now ({len(due)}): "
                        + ", ".join(due[:8]))
        if never:
            body.append(f"  never reviewed ({len(never)}): "
                        + ", ".join(never[:8]))
        if days > 0 and mine:
            body.append(f"\n  that is {len(mine) / max(1, days):.1f} topics a day "
                        f"to get through them all once more.")
        if not mine:
            body.append("\n  No topics tracked for this subject -- "
                        "review_schedule is where they go.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("mistake_log",
              "Record a question you got wrong and why. Going back over your own mistakes "
              "is worth more than new questions.",
              _obj({"question": STR, "why_wrong": STR, "subject": STR,
                    "show": BOOL}), Tier.SAFE)
    def mistake_log(question: str = "", why_wrong: str = "", subject: str = "",
                    show: bool = False) -> ToolResult:
        p = S("mistakes.json")
        if question and why_wrong:
            _update(p, lambda cur: (cur or []) + [
                {"q": question, "why": why_wrong, "subject": subject,
                 "on": date.today().isoformat()}], [])
            return ToolResult(True, "recorded. Come back to it before the exam.")
        rows = _load(p, []) or []
        if subject:
            rows = [r for r in rows
                    if subject.lower() in str(r.get("subject", "")).lower()]
        if not rows:
            return ToolResult(True, "nothing recorded." if not subject
                              else f"nothing for {subject}.")
        by_subject = Counter(r.get("subject") or "(none)" for r in rows)
        body = [f"{len(rows)} recorded mistake(s):"]
        for r in rows[-15:]:
            body.append(f"  [{r.get('subject', '?')}] {r['q'][:85]}")
            body.append(f"      went wrong: {r['why'][:95]}")
        body.append("\nby subject: " + ", ".join(
            f"{k} ({v})" for k, v in by_subject.most_common()))
        return ToolResult(True, "\n".join(body))

    @reg.tool("syllabus_progress",
              "Track which parts of a syllabus are done, and what is left.",
              _obj({"subject": STR, "topics": ARR, "done": STR}), Tier.SAFE)
    def syllabus_progress(subject: str = "", topics: list | None = None,
                          done: str = "") -> ToolResult:
        p = S("syllabus.json")
        if subject and topics:
            _update(p, lambda cur: {**(cur or {}), subject.strip().lower(): {
                "topics": {str(t).strip(): False for t in topics
                           if str(t).strip()}}}, {})
            return ToolResult(True, f"{subject}: {len(topics)} topic(s) recorded.")
        if subject and done:
            found = {"n": 0}

            def _tick(cur):
                cur = cur or {}
                sub = cur.get(subject.strip().lower())
                if sub:
                    for t in sub["topics"]:
                        if done.lower() in t.lower():
                            sub["topics"][t] = True
                            found["n"] += 1
                return cur
            _update(p, _tick, {})
            return ToolResult(bool(found["n"]),
                              f"marked {found['n']} topic(s) done"
                              if found["n"] else f"nothing matches {done!r}.")
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "no syllabus recorded. Give a subject and "
                                    "a list of topics.")
        body = []
        for sub, rec in sorted(rows.items()):
            ts = rec.get("topics", {})
            got = sum(1 for v in ts.values() if v)
            pct = got / len(ts) * 100 if ts else 0
            bar = "#" * int(pct / 5) + "." * (20 - int(pct / 5))
            body.append(f"  {sub:<16} [{bar[:20]}] {got}/{len(ts)} ({pct:.0f}%)")
            left = [t for t, v in ts.items() if not v]
            if left and (not subject or subject.lower() in sub):
                body.append(f"      left: {', '.join(left[:8])}"
                            + (f" (+{len(left) - 8})" if len(left) > 8 else ""))
        return ToolResult(True, "\n".join(body))

    @reg.tool("practice_questions",
              "Draw questions from your flashcards, mistakes and syllabus together, "
              "weighted towards what you get wrong.",
              _obj({"subject": STR, "count": INT}), Tier.SAFE)
    def practice_questions(subject: str = "", count: int = 8) -> ToolResult:
        cards = _load(S("flashcards.json"), {}) or {}
        mistakes = _load(S("mistakes.json"), []) or []
        pool = []
        for deck, items in cards.items():
            if subject and subject.lower() not in deck.lower():
                continue
            for c in items:
                pool.append(("card", c.get("q", ""), c.get("a", "")))
        for m in mistakes:
            if subject and subject.lower() not in str(m.get("subject", "")).lower():
                continue
            # A past mistake is worth asking twice.
            pool.append(("mistake", m.get("q", ""), m.get("why", "")))
            pool.append(("mistake", m.get("q", ""), m.get("why", "")))
        if not pool:
            return ToolResult(False, "nothing to draw on yet. Add flashcards or "
                                     "record mistakes first.")
        n = max(1, min(int(count), len(pool)))
        picked = random.Random(date.today().toordinal()).sample(pool, n)
        body = [f"{n} question(s)"
                + (f" on {subject}" if subject else "") + ":"]
        for i, (kind, q, _a) in enumerate(picked, 1):
            tag = " (you got this wrong before)" if kind == "mistake" else ""
            body.append(f"  {i}. {q[:130]}{tag}")
        body.append("\nanswers:")
        for i, (_k, _q, ans) in enumerate(picked, 1):
            body.append(f"  {i}. {ans[:120]}")
        return ToolResult(True, "\n".join(body))
