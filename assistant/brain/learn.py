"""Getting to know the owner from ordinary talk.

The fixed patterns in experience.py only catch "my X is Y". This reads the owner's own recent messages with a
cheap model once the talk has gone quiet, and keeps at most a few lasting facts. A fact is kept only if the
model can quote the owner's exact words for it and the fact is really in that quote, so nothing is guessed.
All of it shows in "what do you remember about me" and goes with "forget ...".
"""
from __future__ import annotations

import asyncio
import re
from pathlib import Path

from ..kernel.events import EventType
from ..kernel.jsonstate import load, save
from .experience import SECRETISH
from .jobs import parse_json
from .providers import Message

ASK = """Below are messages a person typed or said to their PC assistant. Find facts about this person that will still matter in a month and help an assistant serve them: goals, projects, school and subjects, exam dates, routine, tastes, tools they use, people they mention often, how they like answers.
Leave out: one-time requests, questions, what they are doing right now, moods, anything about health, religion, politics, love life or money problems, other people's private details, and passwords, numbers or codes.
Most messages hold nothing. An empty list is a good answer.
Return only JSON: [{"key": "2 to 4 words, lower case", "value": "the fact, short", "quote": "the exact words from ONE message that say it"}]. At most 3."""
PRIVATE = re.compile(r"(?i)\b(?:gf|girlfriend|boyfriend|crush|ex|sex\w*|period|depress\w*|suicid\w*|therapy|diagnos\w*|medicine|disease|hindu|muslim|christian|sikh|caste|bjp|congress|vote[ds]?|loan|debt|salary)\b")
SMALL = set("the a an is are was my i me to of in on at for and or it he she they user owner likes like wants want has have uses use prefers prefer".split())


def checked(found, said: list[str]) -> list[tuple[str, str]]:
    """Only facts whose quote is really the owner's and really holds the fact."""
    out = []
    flat = [re.sub(r"\W+", " ", s.lower()).strip() for s in said]
    for f in found if isinstance(found, list) else []:
        if not isinstance(f, dict):
            continue
        k, v, q = (str(f.get(x) or "").strip() for x in ("key", "value", "quote"))
        quote = re.sub(r"\W+", " ", q.lower()).strip()
        if not (2 < len(k) <= 40 and 1 < len(v) <= 160) or len(quote.split()) < 3 or not any(quote in s for s in flat):
            continue
        if SECRETISH.search(k + " " + v + " " + q) or PRIVATE.search(k + " " + v + " " + q) or re.search(r"\d{6,}", v):
            continue
        key = {w for w in re.findall(r"\w+", v.lower()) if w not in SMALL}
        near = quote.split()
        have = sum(any(w == x or len(w) > 3 and (x.startswith(w[:4]) or w.startswith(x[:4]) and len(x) > 3) for x in near) for w in key)
        if key and have / len(key) >= 0.6:
            out.append((re.sub(r"\s+", " ", k.lower()), v))
    return out[:3]


class Learner:
    AFTER, ENOUGH = 90.0, 5                   # seconds of quiet, and new messages worth a look

    def __init__(self, a):
        self.a, self.task = a, None
        self.path = Path(str(a.cfg.get("paths.logs"))).parent / "state" / "learned.json"

    def nudge(self) -> None:
        """Called after every turn; the look happens once the talk goes quiet."""
        if not self.a.cfg.get("memory.learn_facts", True) or not getattr(self.a, "live", False):
            return
        if self.task is not None and not self.task.done():
            self.task.cancel()
        self.task = asyncio.create_task(self._later(), name="learner")

    async def _later(self) -> None:
        await asyncio.sleep(self.AFTER)
        try:
            await self.look()
        except Exception as e:
            self.a.bus.emit(EventType.STATUS, text=f"learning skipped: {type(e).__name__}")

    async def look(self) -> int:
        con = self.a.store._con
        d = load(self.path, {}) or {}
        top = con.execute("SELECT COALESCE(MAX(id),0) FROM turns").fetchone()[0]
        if "id" not in d or d["id"] > top:          # start from now, not from old test chats
            save(self.path, {"id": max(0, top - 2 * self.ENOUGH)})
            d = load(self.path, {})
        rows = con.execute("SELECT content FROM turns WHERE id>? AND role='user' ORDER BY id", (d["id"],)).fetchall()
        if len(rows) < self.ENOUGH:
            return 0
        said = [r[0][:400] for r in rows if not SECRETISH.search(r[0]) and len(r[0].split()) > 3][-40:]
        n = 0
        if said:
            msgs = [Message(role="system", content=ASK), Message(role="user", content="\n".join(f"- {s}" for s in said))]
            out = ""
            for model in ("jan-fast", "jan-background", "jan-worker"):
                out = out or await self.a.duo._say(model, msgs, 40, 1500, 0.1)
            if not out:
                return 0                            # nobody answered: the same messages are read next time
            try:
                found = parse_json(out)
            except ValueError:
                found = []
            known = {f.key.lower(): f for f in self.a.store.facts(limit=300)}
            for k, v in checked(found, said):
                old = known.get(k)
                if old and (old.source != "understood from our talk" or old.value.lower() == v.lower()):
                    continue                        # what was said outright stays as it was said
                if any(v.lower() == f.value.lower() for f in known.values()):
                    continue
                self.a.store.remember(k, v, source="understood from our talk", confidence=0.6)
                self.a.bus.emit(EventType.MEMORY_WRITE, text=f"noted: {k} = {v}")
                n += 1
        save(self.path, {"id": top})
        return n
