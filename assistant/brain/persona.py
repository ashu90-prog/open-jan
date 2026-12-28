"""Jan's sense of itself, learned from working with one person.

Two different things, deliberately kept apart:

**Facts about the owner** already live in the vault and the fact store. That is
*what* Jan knows.

**This** is *how Jan behaves* — what it has learned about working with this
particular person. Their vocabulary, how blunt they want answers, which tools
they reach for, what they have corrected, what annoys them. It accumulates from
real interactions rather than being written once in a config file, and it is
stored as plain text in the vault so the owner can read and edit it.

Why it matters for an assistant that is used every day: a stock persona is the
same on day one and day one hundred. One that notices "they always want the
answer first and the reasoning after" or "they say 'the old phone' meaning the
phone server" is measurably easier to work with by week two.

Deliberately cheap. Observations are appended locally with no model call; the
distillation into a short persona note happens occasionally, in the background,
and is capped so the prompt never grows without bound.
"""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

MAX_PERSONA_CHARS = 1400
DISTIL_EVERY = 25             # observations between rewrites
NOTE_TITLE = "How the assistant works with its owner"

DISTIL_PROMPT = """You maintain a short note describing how an assistant should
work with one specific person, learned from watching real interactions.

CURRENT NOTE:
{current}

NEW OBSERVATIONS SINCE THE LAST UPDATE:
{observations}

Rewrite the note. Rules:
- Under 200 words. It is loaded into every prompt, so every line must earn its
  place.
- Only things that change how to BEHAVE: tone, length, what they correct, their
  vocabulary, what they clearly dislike, how they like work reported.
- Not a list of facts about their systems -- those live elsewhere.
- Keep anything in the current note that is still true. Drop what is stale.
- Write it as direct instructions to the assistant, second person.
- No preamble. Output the note only."""


@dataclass
class Observation:
    kind: str          # correction | preference | vocabulary | friction | success
    text: str
    at: float


# Patterns worth noticing without spending a model call on every message.
SIGNALS: list[tuple[str, re.Pattern[str]]] = [
    ("correction", re.compile(r"(?i)\b(no,|not like that|that'?s wrong|i (said|meant)|"
                              r"stop doing|don'?t do|why (are|did) you|again\?)")),
    ("friction", re.compile(r"(?i)\b(too slow|still slow|sick of|tired of|broken|"
                            r"trash|useless|doesn'?t work|piece of)")),
    ("preference", re.compile(r"(?i)\b(i (want|prefer|like)|make it|always|never|"
                              r"from now on|instead of)\b")),
    ("success", re.compile(r"(?i)\b(nice|perfect|that'?s it|exactly|works now|good)\b")),
]


class Persona:
    def __init__(self, assistant):
        self.a = assistant
        from pathlib import Path

        from ..kernel.jsonstate import load
        # Kept on disk: what was noticed today must survive a restart.
        self.path = Path(str(assistant.cfg.get("paths.logs"))).parent / "state" / "noticed.json"
        try:
            self._pending = [Observation(**o) for o in load(self.path, []) or []]
        except TypeError:
            self._pending = []
        self._since_distil = len(self._pending)

    # -- the note shown in every prompt -------------------------------
    def text(self) -> str:
        note = self.a.vault.read(f"Knowledge/{NOTE_TITLE}")
        if note is None:
            return ""
        return note.body.strip()[:MAX_PERSONA_CHARS]

    # -- noticing ------------------------------------------------------
    def observe(self, user_text: str, reply: str = "") -> None:
        """Record anything in a message that says how to behave. Free."""
        text = (user_text or "").strip()
        if len(text) < 4:
            return
        for kind, rx in SIGNALS:
            if rx.search(text):
                self.note(kind, text)
                break

    def note(self, kind: str, text: str) -> None:
        from ..kernel.events import _SECRET_KEY
        if _SECRET_KEY.search(text):
            return
        self._pending = (self._pending + [Observation(kind, text[:220], time.time())])[-80:]
        self._since_distil += 1
        self._keep()

    def _keep(self) -> None:
        from dataclasses import asdict

        from ..kernel.jsonstate import update
        try:
            update(self.path, lambda _c: [asdict(o) for o in self._pending], [])
        except OSError:
            pass

    def should_distil(self) -> bool:
        return self._since_distil >= DISTIL_EVERY and bool(self._pending)

    # -- distilling ------------------------------------------------------
    async def distil(self) -> str:
        """Fold the observations into the note. One model call, occasionally."""
        if not self._pending:
            return "nothing new to learn"
        from .providers import Message
        obs = "\n".join(f"- [{o.kind}] {o.text}" for o in self._pending[-40:])
        prompt = DISTIL_PROMPT.format(current=self.text() or "(no note yet)",
                                      observations=obs)
        try:
            out = ""
            async for ch in self.a.router.stream(
                    [Message(role="user", content=prompt)], tools=None, temperature=0.3):
                out += ch.text
        except Exception as e:
            return f"could not distil: {e}"

        note = out.strip()
        if len(note) < 40:
            return "the rewrite came back empty; keeping the old note"
        self.a.vault.write("Knowledge", NOTE_TITLE, note[:MAX_PERSONA_CHARS],
                           meta={"description": "learned from working together",
                                 "tags": ["meta", "persona"]})
        self._pending.clear()
        self._since_distil = 0
        self._keep()
        return f"persona updated ({len(note)} chars)"

    def stats(self) -> dict:
        return {"pending_observations": len(self._pending),
                "since_distil": self._since_distil,
                "note_chars": len(self.text())}
