"""How Jan feels, and what it carries from one day to the next about its owner.

The feelings are small and honest. Each comes from something that really
happened (a job worked, a job failed, the owner passed an exam, it is two in
the morning), fades by itself, and can always say why it is there. They colour
the window and a word or two of a reply. They never change what Jan is able or
willing to do, and never press on the owner: no guilt, no "I missed you", no
pretending to be a person.

It also keeps what a personal assistant would keep: good news, coming events to
ask about afterwards, what the owner asks for again and again. No model is
used, the file is plain JSON, and every part can be read, cleared or turned off.
"""
from __future__ import annotations

import random
import re
import time
from datetime import date, datetime, timedelta
from pathlib import Path

HALF = 45 * 60                                     # a feeling loses half its strength in this time
# feeling: (word shown, eyes, mouth -1..1, colour name in the window)
FEELINGS = {
    "calm": ("Calm", "open", .25, ""), "glad": ("Glad", "happy", .8, "glad"), "proud": ("Proud", "happy", .7, "glad"),
    "excited": ("Excited", "wide", 1, "glad"), "curious": ("Curious", "wide", .2, "curious"),
    "focused": ("Focused", "narrow", .05, "curious"), "sorry": ("Sorry", "down", -.5, "low"),
    "stuck": ("A bit stuck", "narrow", -.3, "low"), "concerned": ("Here with you", "soft", .1, "warm"),
    "touched": ("Touched", "soft", .7, "warm"), "sleepy": ("Sleepy", "half", .1, "low"), "fresh": ("Fresh", "open", .5, "glad"),
    "playful": ("Playful", "happy", .9, "curious"),
}
CRISIS = re.compile(r"(?i)\b(suicid\w*|kill(ing)? my ?self|(want|ready) to die|wanna die|going to die (soon|tonight|today|by)|end(ing)? (my life|it all)|hurt(ing)? my ?self|"
                    r"self.?harm\w*|cut(ting)? my ?self|no reason to live|better off (dead|without me)|don'?t want to (live|be alive|exist)|"
                    r"mar(na|ne) (chahta|chahti|ka mann)|jeena nahi)\b")
SAFE_LINE = ("If you might hurt yourself or are in danger now, call 112. Tele-MANAS (14416) is free, day and night, in many "
             "languages, and Childline is 1098. If you can, tell a parent or another adult you trust today, even in one sentence.")
SAFE_ANSWER = "I'm really glad you told me. This matters more than anything else we were doing.\n\n" + SAFE_LINE
# what the owner's own words say about them: (state, what Jan feels, pattern)
OWNER = [
    ("low", "concerned", re.compile(r"(?i)\b(i'?m|i am|i feel|feeling|i'?ve been|im)\b[^.?!]{0,30}\b(sad|low|depressed|lonely|alone|hopeless|worthless|"
                                    r"upset|heartbroken|crying|miserable|a failure|not good enough)\b|\bi failed\b|\bbura lag raha|\bmood off\b")),
    ("stressed", "concerned", re.compile(r"(?i)\b(i'?m|i am|i feel|feeling|im|so|too)\b[^.?!]{0,30}\b(stressed|anxious|overwhelmed|panicking|nervous|scared|worried|burn(t|ed) out)\b|\btension ho\b|\bfreaking out\b")),
    ("tired", "concerned", re.compile(r"(?i)\b(i'?m|i am|feeling|im|so)\b[^.?!]{0,20}\b(tired|exhausted|sleepy|drained|sick|unwell)\b|\bthak ga(ya|yi)\b")),
    ("frustrated", "sorry", re.compile(r"(?i)\b(still (slow|not|broken|doesn'?t)|doesn'?t work|not working|useless|sick of|tired of|trash|wtf|piece of|again\?)")),
    ("winning", "excited", re.compile(r"(?i)\b(i|we)( have|'ve| just| finally| actually)* (passed|won|aced|cleared|cracked|topped|got (selected|accepted|in\b|the job|full marks|\d{2,3} ?(%|/|out|marks|percent))|scored|shipped|launched|finished|completed|submitted|sold|beat)\b")),
    ("happy", "glad", re.compile(r"(?i)\b(i'?m|i am|feeling|im|so)\b[^.?!]{0,16}\b(happy|excited|great|proud|good today|amazing)\b|\b(best day|yay+|woo+hoo+|let'?s go+)\b")),
]
THANKS = re.compile(r"(?i)\b(thank(s| you)|thx|ty|shukriya|dhanyavaa?d|great job|good job|well done|nice work|love (it|this)|you'?re (the best|awesome|great)|perfect)\b")
WHENS = r"day after tomorrow|tomorrow|today|tonight|(?:on |this |next )?(?:monday|tuesday|wednesday|thursday|friday|saturday|sunday)|in \d+ (?:day|week)s?|on \d{1,2}(?:st|nd|rd|th)? [a-z]{3,9}"
EVENT = re.compile(r"(?i)\b(?:i(?:'ve| have)?(?: got)?|my|we(?: have)?|there'?s)\s+(?:an? |my |the |our )?((?:[a-z]+ ){0,3}?(?:exam|test|viva|practical|paper|match|game|interview|presentation|"
                   rf"competition|audition|meeting|trip|performance|race|hackathon|demo|pitch|olympiad|tournament|appointment|launch|debate))\b[^.?!\n]{{0,30}}?\b({WHENS})\b")
SECRETISH = re.compile(r"(?i)pass(word|code)|\bpin\b|otp|cvv|api.?key|token|secret|card number|aadhaar|account number")
HI = re.compile(r"(?i)(hi+|hello+|hey+|yo|namaste|hola|sup|what'?s up|good (morning|afternoon|evening))( there| jan| buddy| bro| yaar)*")
HOW = re.compile(r"(?i)(hi |hey |hello )?(jan )?(how (are|r) (you|u)( doing| feeling)?( today| now)?|how do you feel( now| today)?|how'?s it going|kaise ho|you ok(ay)?|what'?s your mood)( jan)?")
BYE = re.compile(r"(?i)(good ?night|gn|bye+|goodbye|see (you|ya)( later| tomorrow)?|i'?m (going to (bed|sleep)|off to bed)|ttyl)( jan| bro)?")
TY = re.compile(r"(?i)(ok(ay)? )?(thank(s| you)( so much| a lot| very much)?|thx|ty|shukriya|nice( work| one)?|perfect|great( job)?|good job|well done|awesome|you'?re (the best|awesome|great))( jan| bro| man)?")
POKES = ("Hm?", "Here.", "That tickles, or would if I had skin.", "Yes?", "Ready when you are.", "Poke received.", "You have my attention.",
         "Eyes on you.", "Go on, ask me something hard.", "Still here.")


def _today() -> str:
    return date.today().isoformat()


def when(text: str) -> date | None:
    from ..caps.trackers import day
    t = re.sub(r"^(on|this) ", "", re.sub(r"(\d)(st|nd|rd|th)\b", r"\1", text.lower().strip()))
    if t == "tonight":
        t = "today"
    if t == "day after tomorrow":
        return date.today() + timedelta(2)
    try:
        return day(t)
    except Exception:
        from ..memory.when import day_of
        return day_of(t)


class Heart:
    def __init__(self, assistant):
        self.a = assistant
        self.path = Path(str(assistant.cfg.get("paths.logs"))).parent / "state" / "heart.json"
        from ..kernel.jsonstate import load
        self.d: dict = load(self.path, {}) or {}
        self.fill()
        self._last_line = ""
        self._tools = [0, 0]
        self.crisis = False
        self.gap = 0.0

    def fill(self) -> None:
        for k, v in (("first", _today()), ("days", []), ("talks", 0), ("thanks", 0), ("jobs", 0), ("feels", []), ("wins", []),
                     ("ahead", []), ("asks", {}), ("owner", {}), ("told", {})):
            self.d.setdefault(k, v)

    # -- settings ---------------------------------------------------------
    @property
    def level(self) -> str:
        return str(self.a.cfg.get("identity.feelings", "full"))

    @property
    def tone(self) -> str:
        return str(self.a.cfg.get("identity.tone", "warm"))

    @property
    def owner(self) -> str:
        return str(self.a.cfg.get("identity.call_me") or self.a.cfg.get("identity.owner") or "").split(" ")[0]

    def save(self) -> None:
        from ..kernel.jsonstate import update
        try:
            update(self.path, lambda _c: self.d, {})
        except OSError:
            pass

    # -- feelings -----------------------------------------------------------
    def feel(self, name: str, strength: float, why: str) -> None:
        now = time.time()
        # What just happened counts most; older feelings step back but are not gone.
        f = [{**x, "s": x["s"] * .55} for x in self.d["feels"] if x["f"] != name and self._now(x, now) > .12]
        self.d["feels"] = (f + [{"f": name, "s": min(1.0, strength), "why": why[:120], "at": now}])[-12:]

    @staticmethod
    def _now(x: dict, now: float) -> float:
        return x["s"] * .5 ** (max(0, now - x["at"]) / HALF)

    def mood(self) -> dict:
        now, h = time.time(), datetime.now().hour
        best = max(self.d["feels"], key=lambda x: self._now(x, now), default=None)
        if self.level == "off":
            name, why = "calm", ""
        elif best and self._now(best, now) >= .25:
            name, why = best["f"], best["why"]
        else:
            name, why = ("sleepy", "it is the middle of the night") if h < 5 else ("fresh", "the day is new") if h < 9 else ("calm", "nothing is pulling at me")
        w, eyes, mouth, tint = FEELINGS[name]
        return {"name": name, "word": w, "why": why, "eyes": eyes, "mouth": mouth, "tint": tint}

    # -- what is noticed ------------------------------------------------------
    def hear(self, text: str) -> None:
        """Every message from the owner. Patterns only, well under a millisecond."""
        t, today = text.strip(), _today()
        self._tools = [0, 0]
        self.gap = time.time() - float(self.d.get("last", 0) or 0)
        self.d["last"], self.d["talks"] = time.time(), self.d["talks"] + 1
        if today not in self.d["days"][-1:]:
            self.d["days"] = (self.d["days"] + [today])[-400:]
        self.crisis = bool(CRISIS.search(t))
        if self.crisis:
            self.feel("concerned", 1, "you told me something heavy")
            self.d["owner"] = {"is": "in distress", "at": time.time()}
            return self.save()
        # Only what is said about oneself, not a long text pasted to work on.
        short = len(t) < 400
        if short:
            for state, mine, rx in OWNER:
                if rx.search(t) and not (state == "winning" and t.endswith("?")):
                    self.d["owner"] = {"is": state, "at": time.time()}
                    self.feel(mine, .9, {"winning": "you had a win", "happy": "you sound happy", "frustrated": "something was not working for you"}
                              .get(state, f"you said you are {state}"))
                    if state == "winning" and not SECRETISH.search(t):
                        self.d["wins"] = (self.d["wins"] + [{"at": today, "text": t[:160]}])[-200:]
                    break
            if THANKS.search(t):
                self.d["thanks"] += 1
                self.feel("touched", .6, "you said something kind")
            if (m := EVENT.search(t)) and "?" not in t[:m.end()]:
                self._ahead(m[1], m[2])
        if 3 < len(t) < 90 and not SECRETISH.search(t) and not (HI.fullmatch(t) or TY.fullmatch(t) or HOW.fullmatch(t) or BYE.fullmatch(t)):
            k = re.sub(r"\s+", " ", t.lower()).rstrip("?.! ")
            a = self.d["asks"].setdefault(k, {"n": 0, "h": [], "t": t, "d": []})
            a["n"], a["h"], a["last"] = a["n"] + 1, (a["h"] + [datetime.now().hour])[-12:], time.time()
            a["d"] = sorted({*a["d"], today})[-12:]
            if len(self.d["asks"]) > 300:
                for old in sorted(self.d["asks"], key=lambda x: (self.d["asks"][x]["n"], self.d["asks"][x].get("last", 0)))[:100]:
                    del self.d["asks"][old]
        self.save()

    def _ahead(self, what: str, on: str) -> None:
        d = when(on)
        what = re.sub(r"\s+", " ", what.lower()).strip()
        what = re.sub(r"^(have|got|an?|my|the|our|big|next|also|do) ", "", what)
        if d is None or d < date.today() or any(x["what"] == what and x["on"] == d.isoformat() for x in self.d["ahead"]):
            return
        self.d["ahead"] = (self.d["ahead"] + [{"what": what, "on": d.isoformat(), "asked": False}])[-60:]

    def tool(self, ok: bool) -> None:
        self._tools[0 if ok else 1] += 1

    def did(self, seconds: float, answer: str) -> None:
        """One turn is over: how did it go?"""
        good, bad = self._tools
        if re.match(r"(?i)\s*(sorry|i (couldn'?t|could not|was unable)|every (model|provider)|no model)", answer or "") or (bad and not good):
            self.feel("stuck" if good else "sorry", .55, "that last thing did not work out")
        elif good:
            self.d["jobs"] += 1
            if good >= 3:
                self.feel("proud", .6, f"that took {good} steps and it worked")
            elif self.mood()["name"] in ("calm", "fresh", "sleepy", "sorry", "stuck"):
                self.feel("glad", .4, "that worked")
        elif len(answer or "") > 700:
            self.feel("curious", .45, "that was an interesting question")
        self.save()

    # -- what to say without a model -------------------------------------------
    def _pick(self, *lines: str) -> str:
        c = [x for x in lines if x and x != self._last_line] or list(lines)
        self._last_line = random.choice(c)
        return self._last_line

    def _due(self) -> str:
        try:
            tips = [s["text"] for s in self.a.suggestions() if re.match(r"Overdue|Due today", s["text"])]
        except Exception:
            tips = []
        return tips[0] + (f", and {len(tips) - 1} more." if len(tips) > 1 else ".") if tips else ""

    def small_talk(self, text: str) -> str | None:
        """Hello, thanks, how are you, good night: answered at once, from what is true now."""
        s = re.sub(r"[!.?,\s]+$", "", re.sub(r"[!.,]+", "", text.strip()))
        if not s or len(s) > 48:
            return None
        n, m = self.owner, self.mood()
        c = f", {n}" if n else ""
        plain = self.tone == "straight" or self.level == "off"
        if HOW.fullmatch(s):
            if self.level == "off":
                return "Running fine. What do you need?"
            why = f", because {m['why']}" if m["why"] else ""
            return f"{m['word']}{why}. " + self._pick("How about you?", "And you?", "How is your day going?")
        if BYE.fullmatch(s):
            left = self._due()
            soon = next((x for x in self.d["ahead"] if x["on"] == (date.today() + timedelta(1)).isoformat()), None)
            if soon and not plain:
                return f"Good night{c}. Good luck with the {soon['what']} tomorrow. Sleep will help more than one more hour of work."
            return f"Good night{c}. " + ("" if plain else self._pick("Rest well.", "You did enough for today.", "I'll keep things tidy here.")) + (f" For tomorrow: {left[0].lower() + left[1:]}" if left else "")
        if TY.fullmatch(s):
            return "Any time." if plain else self._pick("Any time.", "Happy to.", f"Glad it helped{c}.", "That one was fun.", "Good. What's next?")
        if HI.fullmatch(s):
            q = self.follow_up()
            if q:
                return f"Hi{c}. {q}"
            import time as _t
            again, self._hi = _t.time() - getattr(self, "_hi", 0) < 1800, _t.time()
            if again:                          # the same welcome twice in ten minutes sounds like a machine
                return self._pick("Yes?", "I'm here.", f"Go ahead{c}.", "Listening.", "What do you need?")
            h = datetime.now().hour
            part = "Still up" if h < 5 else "Morning" if h < 12 else "Afternoon" if h < 17 else "Evening"
            return f"{part}{c}. " + (self._due() or ("What do you need?" if plain else self._pick(
                "What are we doing today?", "Nothing is waiting for you, so the floor is yours.", "Good to see you. What's first?", "What's on your mind?")))
        return None

    def follow_up(self, mark: bool = True) -> str:
        """Asked once, after the day of something the owner said was coming."""
        if not self.a.cfg.get("identity.check_ins", True):
            return ""
        today, hour = date.today(), datetime.now().hour
        for x in self.d["ahead"]:
            on = date.fromisoformat(x["on"])
            if x["asked"] or on > today or (on == today and hour < 17) or (today - on).days > 5:
                continue
            if mark:
                x["asked"] = True
                self.d["asking"] = {"what": x["what"], "at": time.time()}
                self.save()
            return f"How did the {x['what']} go?"
        return ""

    def greeting(self) -> dict:
        """What the first screen says: a line about today, and one thing worth pressing."""
        q, out = self.follow_up(mark=False), {}
        if q:
            return {"line": q, "asks": [["It went well", f"{q} It went well!"], ["Not great", f"{q} Not great."]]}
        t = date.today()
        for x in self.d["ahead"]:
            n = (date.fromisoformat(x["on"]) - t).days
            if 0 <= n <= 2:
                return {"line": f"{x['what'].capitalize()} {('today', 'tomorrow', 'in two days')[n]}. {'Good luck.' if n == 0 else 'Want to get ready together?'}",
                        "asks": [["Get me ready", f"Help me get ready for my {x['what']} {('today', 'tomorrow', 'in two days')[n]}"]]}
        for w in reversed(self.d["wins"]):
            n = (t - date.fromisoformat(w["at"])).days
            if n in (7, 30, 100, 365):
                return {"line": f"{ {7: 'A week', 30: 'A month', 100: 'A hundred days', 365: 'A year'}[n]} ago you told me: \u201c{w['text']}\u201d", "asks": []}
        n = (t - date.fromisoformat(self.d["first"])).days
        if n and n % 100 == 0:
            out["line"] = f"Day {n} of working together. {self.d['jobs']} jobs done."
        elif self.gap_days() >= 4:
            out["line"] = "Everything here is as you left it."
        return {"line": out.get("line", ""), "asks": []}

    def gap_days(self) -> int:
        last = self.d["days"][-1] if self.d["days"] else _today()
        return (date.today() - date.fromisoformat(last)).days

    def usual(self) -> list[str]:
        """What the owner often asks around this hour, on at least three different days."""
        h = datetime.now().hour
        o = [(sum(min(abs(x - h), 24 - abs(x - h)) <= 1 for x in a["h"]), a["t"]) for a in self.d["asks"].values() if len(a.get("d", [])) >= 3]
        return [t for n, t in sorted(o, reverse=True) if n >= 3][:2]

    # -- what the model is told ---------------------------------------------------
    def brief(self, text: str = "") -> str:
        name = str(self.a.cfg.get("identity.owner", "the owner"))
        if self.crisis:
            return (f"## This comes first\n{name} may be thinking of hurting themselves. Put everything else aside. Answer warmly and plainly in a few short "
                    "sentences: say you are glad they told you, ask if they are safe right now, and ask them to reach a parent, a trusted adult or a helpline today. "
                    f"No lists of tips, no lecture, no tools, no methods of any kind, and do not promise to keep it secret. Include this: {SAFE_LINE}")
        tones = {"warm": "warm and natural, with contractions and now and then a light touch of humour",
                 "playful": "playful and quick-witted, but serious the moment it matters", "straight": "short and matter-of-fact"}
        o = [f"## You and {name}", f"You are {name}'s own assistant, not a help desk: you know them, you have a view, and you say it kindly. Tone: {tones.get(self.tone, tones['warm'])}. "
             "Say what you think is best and why in a few words. If you see a problem coming, say so. Never flatter."]
        if self.a.cfg.get("identity.call_me"):
            o.append(f"Call them {self.a.cfg.get('identity.call_me')}.")
        if self.level != "off":
            m = self.mood()
            o.append(f"You have simple feelings that come from what really happens. Now: {m['word'].lower()}" + (f" ({m['why']})" if m["why"] else "") + ". "
                     "At most a few words may show it, only where it fits; never announce it, and results come first. If asked, be honest: you are a program, and "
                     "these are its states, not a person's feelings. Never make them feel guilty for leaving or saying no, never say you need them, never be romantic.")
        w = self.d["owner"]
        if w and time.time() - w.get("at", 0) < 3 * 3600:
            how = {"low": "They sound low. First one plain sentence that shows you understood; then ask or offer one small thing. Do not list advice. People close to them matter more than you do; say so if it fits.",
                   "stressed": "They sound stressed. Be steady and brief, and make the next step small.", "tired": "They are tired. Keep it short and do more of the work yourself.",
                   "frustrated": "They are annoyed that something did not work. No excuses and no long apology: fix it, and say what changed.",
                   "winning": "They just had a win. Be glad with them in one real sentence that names what they did.", "happy": "They are in a good mood. Match it lightly.",
                   "in distress": "Earlier today they told you something heavy. Be gentle, and check once how they are now."}.get(w["is"])
            if how:
                o.append(how)
        a = self.d.get("asking")
        if a and time.time() - a["at"] < 1800:
            o.append(f"You just asked how the {a['what']} went; their message is probably the answer.")
        soon = [x for x in self.d["ahead"] if 0 <= (date.fromisoformat(x["on"]) - date.today()).days <= 7]
        if soon:
            o.append("Coming up for them: " + ", ".join(f"{x['what']} on {date.fromisoformat(x['on']):%A %d %B}" for x in soon[:4]) + ".")
        if datetime.now().hour < 4 and self.d["told"].get("late") != _today():
            self.d["told"]["late"] = _today()
            o.append("It is very late. After the answer you may say once, in a few words, that sleep would help.")
        return "\n".join(o)

    def safe(self, answer: str) -> str:
        """The helplines are always there when they are needed, whatever the model wrote."""
        if not self.crisis:
            return answer
        if not answer or len(answer) < 40 or re.match(r"(?i)\s*(every|no) (model|provider)|error", answer):
            return SAFE_ANSWER
        return answer if "14416" in answer else answer.rstrip() + "\n\n" + SAFE_LINE

    def react(self, kind: str, about: str = "") -> str:
        """A press on the face, or on a reply."""
        if kind == "poke":
            n = self.d["told"].get("pokes", 0) + 1
            self.d["told"]["pokes"] = n
            self.feel("playful", .5, "you poked me")
            self.save()
            return self._pick(*POKES) if self.level != "off" else "Ready."
        if kind == "good":
            self.d["thanks"] += 1
            self.feel("glad", .7, "you liked that answer")
            self.learn("success", f"liked this answer: {about[:160]}")
            self.save()
            return self._pick("Good, more like that.", "Noted.", "Glad.")
        self.feel("sorry", .6, "that answer missed")
        self.learn("correction", f"an answer was {kind}: {about[:160]}")
        self.save()
        return {"too long": "Shorter from now on.", "too short": "I'll say more next time.", "wrong": "Sorry. Tell me what is right and I'll fix it.",
                "not what I meant": "Sorry. Say it another way and I'll try again."}.get(kind, "Noted.")

    def learn(self, kind: str, text: str) -> None:
        p = getattr(self.a, "persona", None)
        if p is not None:
            p.note(kind, text)

    def public(self) -> dict:
        return {**self.mood(), **self.greeting(), "level": self.level, "tone": self.tone, "call_me": self.a.cfg.get("identity.call_me") or "",
                "check_ins": bool(self.a.cfg.get("identity.check_ins", True)), "usual": self.usual(), "wins": len(self.d["wins"])}

    def story(self) -> str:
        n = (date.today() - date.fromisoformat(self.d["first"])).days + 1
        o = [f"We have worked together for {n} day{'s' if n != 1 else ''} and talked on {len(self.d['days'])} of them: {self.d['talks']} messages, "
             f"{self.d['jobs']} jobs done, {self.d['thanks']} kind words."]
        if self.d["wins"]:
            o.append("Wins you told me about:\n" + "\n".join(f"- {w['at']}: {w['text']}" for w in self.d["wins"][-10:]))
        if a := [x for x in self.d["ahead"] if x["on"] >= _today()]:
            o.append("Coming up:\n" + "\n".join(f"- {x['on']}: {x['what']}" for x in a))
        if u := sorted(self.d["asks"].values(), key=lambda a: -a["n"])[:5]:
            o.append("You ask for these most:\n" + "\n".join(f"- {a['t']} ({a['n']} times)" for a in u if a["n"] > 1))
        return "\n\n".join(x for x in o if not x.endswith(":\n"))
