"""Learning from what already happened, without a model and without a vector store.

Three things a good assistant remembers and a chatbot does not:

* **what worked**   -- a job that took several tools is kept as a recipe, and a
  similar request later starts from it instead of from nothing;
* **what was said** -- the few past exchanges that bear on this message, found
  by the same word ranking the tool picker uses;
* **what you said about yourself** -- "my exam is in Lucknow", "I prefer dark
  mode", picked up once and kept as a fact.

All of it is local, costs milliseconds, and is listed (and removable) through
tools, so nothing is remembered that cannot be seen.
"""
from __future__ import annotations

import json
import math
import re
import sqlite3
import time
from collections import defaultdict
from pathlib import Path

from .toolselect import words

SCHEMA = """
CREATE TABLE IF NOT EXISTS recipes (
    id INTEGER PRIMARY KEY, ask TEXT, steps TEXT, uses INTEGER DEFAULT 1,
    seconds REAL, last_at REAL
);
"""
SECRETISH = re.compile(r"(?i)pass(word|code)|\bpin\b|otp|cvv|api.?key|token|secret|card number|aadhaar|account number")
# (pattern, how the fact is filed)
FACTS = [
    (re.compile(r"(?i)\bmy ([a-z][a-z ]{2,28}?) (?:is|are) (?:called |named )?([^.,;!?\n]{2,60})"), None),
    (re.compile(r"(?i)\bi (?:really )?(?:prefer|like it when you) ([^.;!?\n]{3,80})"), "prefers"),
    (re.compile(r"(?i)\bi (?:study|go) (?:at|to) ([A-Z][^.,;!?\n]{2,60})"), "school"),
    (re.compile(r"(?i)\bi live in ([A-Z][^.,;!?\n]{2,40})"), "lives in"),
    (re.compile(r"(?i)\b(?:always|from now on|never) ([^.;!?\n]{4,90})"), "standing instruction"),
]
FLEETING = re.compile(r"(?i)\b(slow|broken|not working|dead|stuck|open|closed|late|here|there|gone|"
                      r"bad|good|fine|ready|done|wrong|right|on|off|full|empty|better|worse|the|a|an|"
                      r"not|very|so|too|really)\b")
READS = {"search_tools", "use_skill", "what_can_you_do", "vault_search", "list_windows"}


def pick_facts(text: str) -> list[tuple[str, str]]:
    """What the message says about its author, if it says it plainly."""
    out = []
    if "?" in text or len(text) > 600 or SECRETISH.search(text):
        return out
    for rx, key in FACTS:
        m = rx.search(text)
        if not m:
            continue
        if key is None:
            k, v = m.group(1).strip().lower(), m.group(2).strip()
            if len(k.split()) > 4 or FLEETING.match(v):
                continue
        else:
            k, v = key, m.group(0).strip() if key == "standing instruction" else m.group(1).strip()
            if key == "standing instruction" and not re.match(r"(?i)\s*(always|from now on|never)", text):
                continue
        out.append((k, v))
    return out[:2]


def rank(query: str, docs: list[tuple[int, str]], limit: int = 3, floor: float = 0.0):
    """Small in-memory BM25: (score, id) for the documents that share real words."""
    qs = set(words(query))
    if not qs or not docs:
        return []
    bags, df = [], defaultdict(int)
    for i, text in docs:
        bag = defaultdict(int)
        for w in words(text):
            bag[w] += 1
        for w in qs & bag.keys():
            df[w] += 1
        bags.append((i, bag, sum(bag.values()) or 1))
    avg = sum(n for *_x, n in bags) / len(bags)
    out = []
    for i, bag, n in bags:
        hit = qs & bag.keys()
        s = sum(math.log(1 + len(docs) / df[w]) * bag[w] * 2.2 / (bag[w] + 1.2 * (0.4 + 0.6 * n / avg))
                for w in hit)
        # One shared word out of six is a coincidence.
        s *= len(hit) / len(qs)
        if s > floor:
            out.append((s, i))
    out.sort(reverse=True)
    return out[:limit]


class Experience:
    def __init__(self, db: Path, store):
        self.store = store
        self._con = sqlite3.connect(str(db), check_same_thread=False)
        self._con.executescript(SCHEMA)
        self._con.commit()

    def close(self) -> None:
        self._con.close()

    # -- recipes ---------------------------------------------------------
    def keep(self, ask: str, calls: list[tuple[str, dict]], seconds: float) -> bool:
        """Remember how a job was done. Only worth it for a real sequence."""
        steps = [(n, {k: str(v)[:80] for k, v in a.items()}) for n, a in calls if n not in READS]
        if len(steps) < 2 or len(ask) > 500 or SECRETISH.search(ask + json.dumps(steps)):
            return False
        steps = steps[:12]
        near = self.similar(ask, 1, 0.8)
        if near:
            self._con.execute("UPDATE recipes SET steps=?, uses=uses+1, seconds=?, last_at=? WHERE id=?",
                              (json.dumps(steps), seconds, time.time(), near[0]["id"]))
        else:
            self._con.execute("INSERT INTO recipes(ask,steps,seconds,last_at) VALUES(?,?,?,?)",
                              (ask, json.dumps(steps), seconds, time.time()))
            self._con.execute("DELETE FROM recipes WHERE id NOT IN "
                              "(SELECT id FROM recipes ORDER BY uses > 1 DESC, last_at DESC LIMIT 300)")
        self._con.commit()
        return True

    def recipes(self, limit: int = 300) -> list[dict]:
        return [{"id": r[0], "ask": r[1], "steps": json.loads(r[2]), "uses": r[3], "seconds": r[4]}
                for r in self._con.execute("SELECT id,ask,steps,uses,seconds FROM recipes "
                                           "ORDER BY last_at DESC LIMIT ?", (limit,))]

    def similar(self, ask: str, limit: int = 1, overlap: float = 0.5) -> list[dict]:
        qs, out = set(words(ask)), []
        if len(qs) < 2:
            return []
        for r in self.recipes():
            ws = set(words(r["ask"]))
            share = len(qs & ws) / max(len(qs | ws), 1)
            if share >= overlap:
                out.append((share, r))
        out.sort(key=lambda t: -t[0])
        return [r for _s, r in out[:limit]]

    def forget_recipe(self, rid: int) -> bool:
        cur = self._con.execute("DELETE FROM recipes WHERE id=?", (rid,))
        self._con.commit()
        return cur.rowcount > 0

    # -- past conversation -------------------------------------------------
    def recall(self, query: str, limit: int = 3, skip_last: int = 10,
               floor: float = 0.0) -> list[dict]:
        rows = self.store._con.execute(
            "SELECT id, ts, role, content FROM turns ORDER BY id DESC LIMIT 1500").fetchall()
        rows = [r for r in rows[skip_last:] if r[3]]
        by_id = {r[0]: r for r in rows}
        asked = [(r[0], r[3][:600]) for r in rows if r[2] == "user"]
        out, seen = [], set()
        for s, i in rank(query, asked, limit * 3, floor):
            q = by_id[i]
            reply = by_id.get(i + 1)
            key = q[3].strip().lower()
            if key in seen or key == query.strip().lower():
                continue
            seen.add(key)
            out.append({"when": time.strftime("%d %b %H:%M", time.localtime(q[1])), "asked": q[3][:300],
                        "answered": (reply[3][:500] if reply and reply[2] == "assistant" else ""),
                        "score": round(s, 2)})
            if len(out) >= limit:
                break
        return out

    # -- what goes in the prompt ----------------------------------------------
    def brief(self, text: str) -> str:
        out = []
        for r in self.similar(text):
            steps = "; ".join(f"{n}({', '.join(f'{k}={v}' for k, v in a.items())})" for n, a in r["steps"])
            out.append(f"## How a similar request went before\n\"{r['ask'][:160]}\" worked with: {steps[:900]}\n"
                       f"Start from that if it fits. The details may have changed, so check them.")
        old = self.recall(text, 2, floor=6.0)
        if old:
            out.append("## Earlier conversation that may matter\n" + "\n".join(
                f"- {o['when']}: they said \"{o['asked'][:160]}\"" +
                (f"; you said \"{o['answered'][:220]}\"" if o["answered"] else "") for o in old))
        return "\n\n".join(out)

    def tools_for(self, text: str) -> set[str]:
        return {n for r in self.similar(text) for n, _a in r["steps"]}


CLAIM = re.compile(r"(?i)\b(done|completed?|saved|created|sent|opened|closed|deleted|installed|"
                   r"set up|finished|successfully|all set)\b")
OWNS_UP = re.compile(r"(?i)\b(fail\w*|error|couldn.?t|could not|didn.?t|did not|unable|refused|denied|"
                     r"not (?:able|work|find|found)|wasn.?t|problem|but)\b")


PROMISE = re.compile(r"(?i)^\W*(?:(?:ok(?:ay)?|sure|got it|alright|on it|right)\W+)*(?:i(?:'|\u2019)?ll\b|i will\b|let me\b|i(?:'|\u2019)?m (?:going to|about to|now )|"
                     r"(?:i(?:'|\u2019)?m |now )?\w+ing (?:it|that|this|them|your|the)\b.*\b(?:now|for you|right away)\b|one (?:moment|sec)|hold on|on it\W*$)")


DID = re.compile(r"(?i)^\W*(?:(?:ok(?:ay)?|sure|done|alright|great)\W+)*(?:(?:i(?:'|\u2019)?ve|i have|i(?: just)?)\s+)?(?:now |just |already )?"
                 r"(?:done\W*$|stopped|muted|unmuted|resumed|skipped|opened|searched|closed|sent|saved|created|added|deleted|removed|installed|started|launched|played|paused|moved|copied|renamed|scheduled|"
                 r"set (?:a|an|the|your|up))\b|\b(?:is|are) (?:now )?(?:open|closed|playing|saved|sent|installed|set)\b(?! source)|"
                 r"\b(?:khol|kar|bhej|chala|laga|hata|dhoondh?|save kar|search kar|band kar) (?:diya|di|diye)\b")


def unearned(answer: str, asked: str) -> bool:
    """"Searched Amazon for it", with no tool used in the whole turn."""
    a = (answer or "").strip()
    past = re.search(r"(?i)\b(?:did|have) (?:you|we|i)\b|\bwhat (?:did|have)\b|\bis .{1,40} (?:open|running|installed)\b", asked or "")
    return bool(0 < len(a) < 260 and not past and DID.search(a) and not OWNS_UP.search(a))


def only_promised(answer: str) -> bool:
    """"Updating it now." and then the turn ends: it was announced, not done."""
    a = (answer or "").strip()
    return bool(0 < len(a) < 220 and "?" not in a and PROMISE.search(a) and not re.search(r"(?i)\b(?:remind|let you know|tell you when|background)\b", a))


def unfounded(answer: str, last_failure: str) -> bool:
    """The reply claims success, though the last thing it tried to do failed."""
    return bool(last_failure and CLAIM.search(answer) and not OWNS_UP.search(answer))
