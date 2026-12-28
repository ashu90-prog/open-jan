"""Which look suits a question. The window draws an answer by how it is written (ui/web/views.js); models
know the shapes from the prompt but slide back to the same table, so the likely one is named beside the question."""
from __future__ import annotations

import re

LOOKS = [
    (r"\b(?:flash ?cards?|quiz|test me|mcqs?|question and answers?|viva)\b",
     "question cards: `Q: ...`, next line `A: ...`, a blank line between cards"),
    (r"\b(?:draft|write|compose|reply|word)\b.{0,40}\b(?:message|mail|email|letter|text|whatsapp|application|note to|reply)\b",
     "the ready text in a code block marked `draft`, with nothing else than one short line around it"),
    (r"\b(?:pack|carry|bring|shopping list|grocer(?:y|ies)|check ?list|to-?do list|things to (?:do|buy|take|bring))\b",
     "a tick list: every line `- [ ] item`, no sub-lists; a short bold title over each group if there are many"),
    (r"\b(?:plan|schedule|time ?table|routine|organi[sz]e)\b.{0,40}\b(?:day|sunday|monday|tuesday|wednesday|thursday|friday|saturday|week(?:end)?|evening|morning|night|today|tomorrow|month)\b"
     r"|\b(?:time ?line|history of|chronolog\w+|sequence of events)\b",
     "a time line: every line `- 9:00 AM: what` (or a day, date or year first), one line each, not a table"),
    (r"\b(?:should i|is it worth|worth it|pros and cons|good idea to)\b",
     "**Pros** and **Cons** with a short list under each (or one line `- **Name:** why` per choice), then `**My pick:** ...`"),
    (r"\b(?:populations?|how (?:many|much|tall|big|fast|far|long) (?:\w+ ){0,3}(?:each|every|these|all)|top \d+|ranking|rank|growth|over the (?:years|months)|by (?:year|month|country|state)|per (?:month|year))\b",
     "a table with exactly two columns, the name and the plain number in one same unit (it becomes a chart), then one line on what stands out"),
    (r"\b(?:compar\w+|versus|vs\.?|difference between|differ\w*)\b",
     "a table: one row per point, one column per thing compared, short cells; then `**My pick:** ...` if a choice is wanted"),
    (r"\b(?:how (?:do|can|to|should)\b.{0,12}\b(?:i|we|you|make|do|set|install|fix|cook|use|start|build|create|write|solve|learn)|steps? (?:to|for)|recipe|step by step|procedure)\b",
     "numbered steps, one action each, no sub-lists; what is needed goes in one short line before them"),
    (r"\b(?:ideas?|options?|suggest\w*|recommend\w*|ways to|types of|kinds of)\b",
     "one line `- **Name:** one or two sentences` for each, three to six of them, then `**My pick:** ...` if a choice helps"),
    (r"\b(?:tell me about|facts about|key facts|specs?|specifications|details of)\b",
     "the key facts as `- **Label:** short value`, then two or three sentences"),
    (r"\b(?:food chain|life ?cycle|process of|stages of|water cycle|pathway|flow of)\b",
     "the chain on one line `A -> B -> C`, then what happens at each stage as `- **A:** ...`"),
]
LOOKS = [(re.compile(r"(?i)" + p, re.S), how) for p, how in LOOKS]
AS_ASKED = re.compile(r"(?i)\b(?:table|chart|graph|bullet|list form|in points|paragraph|essay|one line|one word|short answer|briefly|json|csv|code|poem|story|speech)\b")


def look_for(text: str) -> str:
    """A line to put after the question, or "" when plain sentences or the owner's own wish should decide."""
    t = text or ""
    if len(t) > 1500 or AS_ASKED.search(t):
        return ""
    for rx, how in LOOKS:
        if rx.search(t):
            return f"\n\n[Look that probably suits this: {how}. Use another shape if it fits better; a short answer stays a sentence.]"
    return ""
