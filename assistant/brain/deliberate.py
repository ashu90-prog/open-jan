"""Sketch a few approaches, pick one, then do it properly.

The naive version of this idea -- write three full answers and have a judge
choose -- costs four model calls and makes everything four times slower, which
is the opposite of what this assistant needs.

The cheap version does the same work for about one extra call: ask for two or
three ROUGH approaches (a line each, not an answer), have the same call say
which is best and why, then build the real response on that choice. Sketches
are ~20 words, so the whole deliberation fits in a few hundred tokens.

Where it earns its place:
  * ambiguous requests, where the first instinct is often the wrong framing;
  * tasks with several plausible routes ("find me a dress" -- browse? search?
    filter? ask what they mean by good?);
  * anything where getting it wrong means undoing real actions.

Where it must NOT run:
  * instant commands, simple clicks, factual recall. Adding 1.5 s to "click
    Home" is a regression, and triage already tells us which is which.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

SKETCH_PROMPT = """Before answering, think of a few different ways to approach this.

REQUEST: {request}

{context}

Give 2-3 ROUGH approaches -- one line each, no more than 20 words. They must be
genuinely different in strategy, not rewordings. Then pick the best, or combine
them, and say in one line why.

Reply with ONLY this JSON:
{{"ideas": ["<approach 1>", "<approach 2>", "<approach 3>"],
  "pick": <index of the best, 0-based>,
  "combine": "<the approach to actually take, one or two lines>",
  "why": "<one line>"}}

Be concrete. "Search the vault then answer" is useful; "be helpful" is not."""


@dataclass
class Sketch:
    ideas: list[str] = field(default_factory=list)
    chosen: str = ""
    why: str = ""
    error: str = ""

    @property
    def ok(self) -> bool:
        return bool(self.chosen) and not self.error

    def brief(self) -> str:
        """What gets injected into the real turn's prompt."""
        if not self.ok:
            return ""
        other = [i for n, i in enumerate(self.ideas) if i != self.chosen]
        lines = [f"## Approach you settled on\n{self.chosen}"]
        if self.why:
            lines.append(f"Why: {self.why}")
        if other:
            lines.append("Considered and set aside: " + "; ".join(o[:70] for o in other[:2]))
        lines.append("Now carry it out. Do not re-plan, and do not mention this "
                     "deliberation to the owner.")
        return "\n".join(lines)

    def describe(self) -> str:
        return f"{len(self.ideas)} approaches -> {self.chosen[:70]}"


# Kinds of request where a moment's thought pays for itself.
WORTH_IT = {"screen_find", "mission", "code", "web", "chat"}

VAGUE = re.compile(r"(?i)\b(something|somehow|best|good|nice|better|figure out|"
                   r"what should|help me|any idea|recommend|suggest|which one)\b")


# Open work, where there really is more than one way to go about it.
OPEN = re.compile(r"(?i)\b(plan|design|strategy|approach|brainstorm|ideas?|build|create|write|improve|"
                  r"grow|launch|decide|should i|how (?:can|should) i|organi[sz]e|prepare|solve|fix)\b")


# A question with an answer to look up, whatever kind of work it is about.
LOOKUP = re.compile(r"(?i)^\W*(?:hey |jan[, ]+|please )*(what(?:'s| is| are| was| does| did)?|which|who|where|when|how (?:do|does|did|many|much|long|old|far|big)|is|are|does|did|has|have)\b")


def worth_deliberating(text: str, triage_kind: str, enabled: bool = True) -> bool:
    """Cheap, local decision about whether to spend the extra call."""
    if not enabled:
        return False
    if triage_kind in ("instant", "desktop", "shell"):
        return False                       # speed matters more than framing here
    words = len((text or "").split())
    if words < 4:
        return False
    if LOOKUP.search(text) and words < 25 and not VAGUE.search(text) and not OPEN.search(text):
        return False
    if triage_kind == "recall" and not VAGUE.search(text):
        return False                       # a plain lookup needs no strategy
    if triage_kind in ("chat", "web") and words < 40 \
            and not VAGUE.search(text) and not (OPEN.search(text) and words >= 7):
        return False                       # one clear way to do it: 3 seconds for nothing
    return triage_kind in WORTH_IT or bool(VAGUE.search(text))


async def sketch(assistant, request: str, context: str = "") -> Sketch:
    from .providers import Message
    from ..desktop.tier3_vision import _json_object

    prompt = SKETCH_PROMPT.format(request=request,
                                  context=context or "(no extra context)")
    out = ""
    try:
        async for ch in assistant.router.stream(
                [Message(role="system", content="You reply with JSON only."),
                 Message(role="user", content=prompt)],
                tools=None, temperature=0.7,      # variety is the point
                max_tokens=400):
            out += ch.text
    except Exception as e:
        return Sketch(error=f"sketching failed: {e}")

    obj = _json_object(out)
    if not obj:
        return Sketch(error="no JSON back from the sketch")
    ideas = [str(i).strip() for i in (obj.get("ideas") or []) if str(i).strip()]
    chosen = str(obj.get("combine") or "").strip()
    if not chosen and ideas:
        try:
            chosen = ideas[int(obj.get("pick", 0))]
        except (ValueError, TypeError, IndexError):
            chosen = ideas[0]
    return Sketch(ideas=ideas, chosen=chosen, why=str(obj.get("why", "")).strip())
