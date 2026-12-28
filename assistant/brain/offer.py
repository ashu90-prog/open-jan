"""After an answer: the one thing Jan could do next about it, as a question. A plain "yes" starts it.

It is thought up beside the talk by a quick model, so no answer waits for it, and it is dropped when the owner is already
saying something else. A yes only starts the job: whatever needs the owner's permission still asks for it.
"""
from __future__ import annotations

import asyncio
import re
import time

from .providers import Message

YES = re.compile(r"(?i)^\W*(?:(?:ok(?:ay)?|jan|oh|well|hmm+)\W+)?(?:yes+|yep|yeah?h?|yup|ya+|sure(?: thing)?|ok(?:ay)?|go ahead|go for it|please do|do (?:it|that|so)|absolutely|definitely|of course|why not|"
                 r"haa*n?(?: ji| bhai)?|ji haa*n?|kar ?do|kar de|bilkul|theek hai|thik hai|हाँ|हां|जी|कर दो|ठीक है)(?!\w)(?:\W+|$)(.*)$", re.S)
NO = re.compile(r"(?i)^\W*(?:no+|nah+|nope|not (?:now|needed|really)|no need|don'?t|leave it|never ?mind|later|skip(?: it)?|nahi+n?|rehne do|mat kar\w*|नहीं|रहने दो)(?!\w)[\s\S]{0,40}$")
# Said together with a yes, these belong to the yes and are not a wish of their own.
FILLER = re.compile(r"(?i)^(?:(?:please|pls|jan|bro|bhai|yaar|do it|do that|go ahead|you should|you can|that would be (?:great|nice|good)|sounds good|good idea|thanks?(?: you)?|kar ?do|now)\W*)*$")
OFF = re.compile(r"(?i)\b(?:stop|don'?t|quit|no more)\b.{0,25}\b(?:suggest\w*|offer\w*|asking (?:me )?(?:if|whether|what) you should)\b")
ON = re.compile(r"(?i)^\W*(?:jan\W+)?(?:please\s+)?(?:start|keep|resume|begin)\s+(?:suggest\w*|offer\w*)\b.{0,40}$")
ASKS = re.compile(r"(?i)^(?:should i|shall i|want me to|do you want me to|would you like me to)\b.{8,170}\?$")
# Only as the thing to be done: "draft a message to send later" is harmless, "and send it" is not.
RISKY = re.compile(r"(?i)(?:^|\bshould i |\band |\bthen |[,.;:] )(?:then |also )?(?:delete|erase|wipe|uninstall|format (?:the|my|your|a)\b.{0,12}(?:disk|drive|pc)|pay|buy|order (?:the|a|an|it|one|your|my)|purchase|transfer|send|post (?:it|this|the|a)|publish|share|call (?:them|him|her|your|my)|password|auto mode|permission)\b")
FRESH = 900

THINK = """You are {name}, {owner}'s personal assistant on their Windows PC. It is {now}. You have just answered. Decide if there is ONE thing you could now DO for them that follows from what you two were just talking about and really saves them work or moves the matter forward.

You can do: research a question on the web until it is answered, compare products and prices, look things up; add to-dos, reminders, calendar entries, notes and scheduled daily tasks; make documents, tables, slides, charts, quiz cards and study plans; write and test code; open apps, sites and files on the PC; plan and make videos.
You cannot do things in the physical world. Do not offer to delete, buy, pay, send or publish anything.

A good offer is specific (names the thing, the number, the day), is the natural next step, and is small enough to say yes to. If they have a goal, an exam, a plan, a problem or a choice in front of them, there nearly always is one, and {owner} wants to hear it: offer it. Examples: advice to practise -> a day-by-day plan in the calendar; advice to ask people -> a list or a first message drafted; a price question -> a comparison of real offers; a result -> what to do with it next. Offer nothing (null) if the talk is just company or feelings, if a plain fact was asked and given, if the matter is closed, if you would only repeat or explain what was said, if it was already done or is being done now, or if you would have to invent something.
Offered before, do not offer again in any words: {before}
{about}

Return only JSON: {{"offer": "<one short question of at most 20 words that begins with 'Should I'>" or null, "do": "<the job as a complete instruction to yourself that stands alone: every name, number, date and limit from the talk>"}}"""


class Offers:
    def __init__(self, a):
        self.a = a
        self.open: dict | None = None          # {"ask", "do", "at"}
        self.said: list[str] = []
        self.passed = 0                        # offers in a row that were not taken
        self.skip = 0
        self.task: asyncio.Task | None = None

    @property
    def on(self) -> bool:
        return bool(self.a.cfg.get("brain.offers", True)) and self.a.duo.on

    def takes(self, text: str) -> tuple[str, str]:
        """What a new message means for the open offer: ("do", job), ("say", reply) or ("", "")."""
        if self.task is not None and not self.task.done():
            self.task.cancel()                 # the talk has moved on
        if OFF.search(text) and len(text.split()) <= 14:
            self.open = None
            self.a.cfg.set("brain.offers", False, persist=True)
            return "say", "All right, I won't suggest next steps any more. Say \"start suggesting\" if you want it back."
        if ON.match(text):
            self.a.cfg.set("brain.offers", True, persist=True)
            self.passed = self.skip = 0
            return "say", "Good, I'll suggest a next step when there is a useful one."
        o, self.open = self.open, None
        if o is None:
            return "", ""
        if time.time() - o["at"] < FRESH:
            if m := YES.match(text):
                more = m[1].strip()
                # "yes, but at six" changes the job; "ok what's the time" is something else.
                if FILLER.match(more) or re.match(r"(?i)(?:but|and|only|just|with|for|at|in|on|make it|lekin|par|aur)\b", more):
                    self.passed = 0
                    return "do", o["do"] + ("" if FILLER.match(more) else f"\n(The owner adds: {more})")
            if NO.match(text):
                self.passed += 1
                return "say", "Okay, I'll leave it."
        self.passed += 1
        return "", ""

    def after(self, asked: str, answer: str) -> None:
        """Called when an answer is out."""
        from ..kernel.bus import FROM
        if not self.on or FROM.get() == "plan" or not self.worth(asked, answer):      # news of a scheduled task is no talk
            return
        if self.passed >= 3:                   # they do not want it so often: only every third time
            self.skip = (self.skip + 1) % 3
            if self.skip:
                return
        if self.task is not None and not self.task.done():
            self.task.cancel()
        self.task = asyncio.create_task(self._think(asked, answer, self.a.bus.turn), name="offer")

    @staticmethod
    def worth(asked: str, answer: str) -> bool:
        from .duo import CHAT, FAILED
        last = re.split(r"(?<=[.!?])\s+|\n", answer.strip())[-1]       # it asks something itself: one question is enough
        return len(answer) > 60 and len(asked.split()) >= 3 and "?" not in last and not (CHAT.search(asked) and len(asked.split()) < 9) and not (len(answer) < 160 and FAILED.search(answer))

    def check(self, d, asked: str, answer: str) -> tuple[str, str]:
        """The offer as it may be said, or nothing."""
        ask, do = (re.sub(r"\s+", " ", str(d.get(k) or "")).strip() for k in ("offer", "do")) if isinstance(d, dict) else ("", "")
        if not ASKS.match(ask) or len(do) < 10 or RISKY.search(ask) or RISKY.search(do):
            return "", ""
        known = asked + answer + " ".join(str(t) for _r, t, *_ in self.a.store.recent_turns(8))
        have = set(re.findall(r"\d+", known + time.strftime(" %Y")))
        if any(len(n) > 2 and n not in have for n in re.findall(r"\d+", ask)) or any(len(n) > 3 and n not in have and not re.fullmatch(r"20[2-4]\d", n) for n in re.findall(r"\d+", do)):       # a number nobody said
            return "", ""
        w = lambda s: {x for x in re.findall(r"[^\W_]{4,}", s.lower()) if x not in ("should", "want", "would", "like", "that", "this", "your", "with", "make", "from")}
        if any(len(w(ask) & w(b)) >= .7 * max(1, len(w(ask))) for b in self.said[-10:]):
            return "", ""
        return ask, do

    async def _think(self, asked: str, answer: str, turn: int) -> None:
        from .jobs import parse_json
        a = self.a
        chat = [Message(role=r, content=str(t)[:1200]) for r, t, *_ in a.store.recent_turns(7) if r in ("user", "assistant") and t]
        if not chat or chat[-1].content != answer[:1200]:
            chat.append(Message(role="assistant", content=answer[:1200]))
        system = THINK.format(name=a.cfg.get("identity.name", "Jan"), owner=a.cfg.get("identity.owner", "the owner") or "the owner", now=time.strftime("%A %d %B %Y, %H:%M"), before="; ".join(self.said[-8:]) or "nothing yet", about=a.duo._about(1200))
        msgs = [Message(role="system", content=system), *chat, Message(role="user", content="[Not from the owner: decide on the offer now. Only the JSON.]")]
        # The talker has the better sense of when to keep quiet; the quick one stands in for it.
        said = await a.duo._say(a.duo.talker, msgs, 9, 700, 0.4) or await a.duo._say("jan-fast", msgs, 6, 700, 0.4)
        try:
            ask, do = self.check(parse_json(said), asked, answer)
        except ValueError:
            return
        if not ask:
            return
        speech = getattr(a, "_speech", None)   # the answer is spoken to its end first
        if speech is not None and not speech.done():
            await asyncio.wait({speech})
        if a.busy or a.bus.turn != turn:
            return
        from ..kernel.events import EventType
        self.open = {"ask": ask, "do": do, "at": time.time()}
        self.said = [*self.said, ask][-20:]
        a.store.add_turn("assistant", ask)
        a.bus.emit(EventType.ASSISTANT_TEXT, text=ask, later=True, offer=True)
        await a._maybe_speak(ask)
