"""Jan writes the scripts of the shorts: whole stories in one go, cut into parts, checked by rules and by a second model."""
from __future__ import annotations

import contextlib
import difflib
import re
import time

from ..brain.jobs import parse_json
from ..brain.providers import Message

TOLD = """HOW IT IS TOLD: like a cheerful friend who can't wait to tell you this, to somebody who hears it ONCE while scrolling. Fun first: warm, playful, a little cheeky, with one or two real jokes and big reactions.
- ONE simple idea carries it all. If you can't say the story in one sentence of 15 easy words, it is too complicated: throw things out.
- Short everyday words, the way people talk: it's, didn't, can't. Mostly 6 to 13 words a sentence, now and then one of 3 or 4 for the punch. No poetic or mysterious phrases ("a whisper of time"), no hard words.
- Every sentence is caused by the one before it: so, but, because, until. Say plainly WHO does it, WHAT they do and WHY, before it matters. Never let the listener guess what something is or why somebody does it.
- Something new every two or three sentences: a try that goes wrong, a surprise, a funny result. The listener always knows what the hero wants and what happens if it fails.
- Exclamation marks and questions where a storyteller would really get loud or curious; the voice follows them.
"""

TOWN = """You write scripts for narrated vertical shorts of the kind "In this town, ...", played by blocky Roblox-like figures, for ten to sixteen-year-olds.
What the hits do, in this order: 1. the first line gives ONE crazy rule of the town as if it were normal and starts with "In this town,". 2. right after it, how the rule works, with one funny everyday example. 3. the hero, by name, and why the rule is a problem or a gift just for them (often it goes for everybody except the hero).
4. what the hero wants, in plain words: something everybody cares about at once (a friend, a pet, not being laughed at, winning, getting home), not a chore or a detail; the RULE itself is what stands in the way, and it stays the same goal to the end. 5. tries that go wrong, each worse or funnier than the last. 6. the big moment. 7. a twist that comes out of the RULE itself, one you could have guessed but didn't, and a happy or funny last line.
Keep it small: one rule, one hero, at most two other people, at most ONE important object, 2 to 3 places. No second secret, no prophecy, no chain of magic things. A detail planted early comes back at the end. Two or three short lines somebody says, in quotation marks, with who says it. Cheerful, warm and funny with a bit of danger; never gory, never gloomy, and nothing children could hurt themselves with by copying it (heights, roads, fire, deep water, strangers).
{told}{words}
It is an actual story, told in 2 or 3 parts. Every part has its own small arc: a hook, trouble that grows, a turn. Every part but the last stops at the most exciting moment, on one simple question that the next part answers at once; every later part starts with one short sentence that tells newcomers the rule and what is at stake."""

EXPLAINER = """You write scripts for narrated vertical explainers about one small, surprising everyday question ("Why does ... ?", "What if ... ?"), told as a tiny funny story with drawn figures.
What works: the first sentence shows somebody in an odd or silly situation, at once, without greeting. Within the first three sentences the question is asked out loud. Then the guess everybody makes, and why it is wrong. Then the real reason, step by step, one step a sentence, each step SHOWN on the same person or thing.
One explanation begins with "You see,". Explain with something everybody knows from home (a sponge, a crowded bus, a slide), one comparison and stay with it. The last sentence goes back to the silly situation and lands as a joke or a small wow.
ONE cause, not a list of five. No school words: never "compounds", "components", "react", "molecules" unless said in kitchen words right there. People by their role (a baker, a pilot), hardly any figures, no years, about a third of the sentences begin with So, But, And or Then. No "I", no "subscribe", no "in this video".
Take a question that makes a twelve-year-old say "wait, why DO they do that?" and that has a clear answer. Everything claimed must be TRUE and well established; when a story about the subject is only a legend, say so or take another subject. No medical, money or political advice, nothing dangerous to copy.
{told}{words}
Nearly always 1 part; 2 only when the subject has a second real surprise."""

ASK = """{style}

Write something NEW. Used already, do not repeat or resemble them: {used}
{wish}
Every sentence is spoken aloud by one narrator: 4 to 24 words, no brackets, no symbols, no emoji, numbers as they are read. For every sentence say what the viewer sees: who, where, what happens, one clear picture that moves.
Original people, places and names only: no real persons, no brands, nobody else's characters.
Reply with ONLY JSON:
{{"title": "<up to 60 characters, makes one curious, no clickbait lie>", "look": "<the places, the light and the colours of this story in 2 sentences>", "people": [{{"name": "", "looks": "<one signature look>"}}],
 "parts": [{{"title": "<up to 60 characters>", "sentences": [{{"say": "", "see": ""}}], "caption": "<1 or 2 sentences under the post, ends with a question to the viewers>", "tags": ["5 to 8 words without #"]}}]}}"""

FACTS = """Check this script for a public explainer video. List every claim about the world in it. Which are false, misleading or only legend told as fact? List ONLY what a school book would call wrong: a wrong cause, a wrong fact, a legend sold as truth. Not what is merely simplified, short, or could be put more exactly.
Reply with ONLY JSON: {{"wrong": [{{"claim": "", "why": "", "better": ""}}]}}. An empty list if all is right.

{text}"""

HEAR = """You are twelve and scrolling on your phone. A voice tells you the text below, once, fast; you see simple pictures with it. You can't go back.
Say honestly how it was. Be strict: name a line only when you really lose the thread, don't know who or what is meant or why somebody does it, when a word is hard, or when you would scroll on.
Reply with ONLY JSON: {{"retell": "<the story in two sentences, as you understood it>", "clear": <1 to 10>, "fun": <1 to 10>, "lost": [{{"line": "<the sentence>", "why": "<short>"}}], "better": "<the one change that would help most>"}}

{text}"""

EDIT = """You are the head writer of a channel with millions of viewers. A junior wrote the script below. Read it as a stranger who hears it once, at speed, with a thumb over the screen.
Ask of every line: do I understand who, where and why? Does it follow from the line before it (therefore / but, never just "and then")? Is it needed? Would it break if somebody asked "why don't they just ...?" - then close that hole. Does the ending pay off what the first line promised, and does it surprise and still make sense?
Is there one feeling? Is there more than one idea, more than one important object, more people than needed? Would a twelve-year-old smile at least twice? Are there empty phrases, random objects, or lines that only sound mysterious? Cut every sentence that would not be missed, unless the brief gives a fixed length. Then rewrite it so that it is really good: keep the idea when it is good, change the plot where it does not hold.
Keep the rules of the brief and the same JSON shape. Reply with ONLY the JSON of the better script.

THE BRIEF:
{brief}

THE SCRIPT:
{script}"""

STYLES = {"town": TOWN, "explainer": EXPLAINER}
SHORT, LONG = 60, 95               # seconds a reel lasts, at least and at most, when the script decides
PARTS = {"town": 2, "explainer": 1}      # fewest parts of a story
FREE = """HOW LONG: every PART is a reel of its own of at least one minute: {low} to {high} spoken words. Within that you decide, from the story itself. Fill the minute with things that HAPPEN, not with describing or saying things twice; when it needs less, the story is too thin: give it another obstacle or turn."""
UNFIT = re.compile(r"(?i)\b(?:suicide|kill (?:him|her|my)self|porn|sexy|naked|rape|nazi|terrorist|cocaine|heroin|subscribe|roblox corporation)\b")


def alike(a: str, b: str) -> bool:
    w = lambda s: set(re.findall(r"[a-z]{4,}", s.lower())) - {"this", "town", "where", "that", "with", "when", "what", "does", "nobody", "everyone", "part"}      # noqa: E731
    x, y = w(a), w(b)
    return difflib.SequenceMatcher(None, a.lower(), b.lower()).ratio() > .8 or bool(x and y) and len(x & y) / min(len(x), len(y)) >= .75


def check(story: dict, style: str, low: int, high: int, used: list[str], least: int = 1) -> list[str]:
    """What is wrong with it by plain rules. Empty when nothing is."""
    bad, title = [], str(story.get("title") or "").strip()
    if not 4 <= len(title) <= 80 or re.search(r"[<>]", title):
        bad.append("the title must have 4 to 60 characters, without < or >")
    if t := next((u for u in used if alike(title, u)), None):
        bad.append(f"\"{title}\" is too close to \"{t}\", which was used already: take a really different idea")
    parts = story.get("parts") or []
    if not least <= len(parts) <= 3:
        bad.append(f"it has {len(parts)} parts, it must have {least} to 3")
    for n, p in enumerate(parts, 1):
        lines = [str(s.get("say") or "").strip() for s in p.get("sentences") or [] if isinstance(s, dict)]
        words = sum(len(x.split()) for x in lines)
        if not low <= words <= high:
            bad.append(f"part {n} has {words} spoken words, it must have {low} to {high}")
        for x in lines:
            if not x or len(x.split()) > 28:
                bad.append(f"part {n}: a sentence is empty or longer than 24 words: \"{x[:60]}\"")
            if re.search(r"[#*_\[\]{}<>()|\U0001f000-\U0001faff]", x):
                bad.append(f"part {n}: only spoken words, no symbols: \"{x[:60]}\"")
        if any(not str(s.get("see") or "").strip() for s in p.get("sentences") or []):
            bad.append(f"part {n}: every sentence needs its picture (see)")
        if m := UNFIT.search(" ".join([title, *lines, str(p.get("caption") or "")])):
            bad.append(f"part {n}: \"{m[0]}\" is not fit for this channel")
        if style == "town" and n == 1 and lines and not lines[0].lower().startswith("in this town"):
            bad.append("the first sentence must begin with \"In this town,\"")
        plain = re.findall(r"[a-z']+", " ".join(lines).lower())
        if lines and words / len(lines) > 13.5:
            bad.append(f"part {n}: the sentences are too long to follow by ear ({words / len(lines):.0f} words on average): 6 to 13 words, some of 3 or 4")
        if plain and sum(len(w.replace("'", "")) >= 9 for w in plain) / len(plain) > .08:
            bad.append(f"part {n}: too many long words, say them simply: {', '.join(sorted({w for w in plain if len(w) >= 9})[:8])}")
        if style == "town" and not re.search(r"[\"\u201c].{2,}?[\"\u201d]", " ".join(lines)):
            bad.append(f"part {n}: nobody says anything; give it a short line in quotation marks")
        if not str(p.get("caption") or "").strip():
            bad.append(f"part {n}: the caption is missing")
    return bad[:8]


async def _say(a, text: str, tokens: int = 7000) -> str:
    from . import director
    out = await director.ask(a.cfg, text)
    if out:
        return out
    async for ch in a.duo.strong().stream([Message(role="user", content=text)], None, temperature=.8, max_tokens=tokens):
        out += ch.text or ""
    return re.sub(r"(?s)<think>.*?</think>", "", out).strip()


async def _facts(a, story: dict) -> list[str]:
    """A second model looks for what is not true. If none answers, that is an answer too: the script waits."""
    from ..brain.providers import build
    text = "\n".join(s["say"] for p in story["parts"] for s in p["sentences"])
    with contextlib.suppress(Exception):
        d = parse_json(await _say(a, FACTS.format(text=text)))
        return [f"not true: \"{w.get('claim')}\" - {w.get('why')}. Better: {w.get('better')}" for w in d["wrong"] if isinstance(w, dict)]
    for model in a.cfg.get("brain.duo.auditors") or []:
        try:
            got = await __import__("asyncio").wait_for(build("custom", str(model), base_url=str(a.cfg.get("brain.base_url", ""))).complete([Message(role="user", content=FACTS.format(text=text))], None, max_tokens=3000), 70)
            d = parse_json(got[0])
            return [f"not true: \"{w.get('claim')}\" - {w.get('why')}. Better: {w.get('better')}" for w in d.get("wrong") or [] if isinstance(w, dict)]
        except Exception:                              # noqa: BLE001 - the next model
            continue
    raise RuntimeError("no model could check the facts just now")


async def _heard(a, story: dict) -> list[str]:
    """Somebody who hears it for the first time. What they did not follow goes back to the writer. No answer is no objection."""
    text = "\n\n".join(" ".join(s["say"] for s in p["sentences"]) for p in story["parts"])
    try:
        d = parse_json(await _say(a, HEAR.format(text=text)))
        if min(float(d.get("clear") or 0), float(d.get("fun") or 0)) >= 8:
            return []
        lost = [f"a first-time listener was lost or bored at \"{str(x.get('line'))[:120]}\": {str(x.get('why'))[:160]}" for x in d.get("lost") or [] if isinstance(x, dict)][:5]
        return [*lost, f"the listener understood: \"{str(d.get('retell'))[:300]}\" (clear {d.get('clear')}, fun {d.get('fun')} of 10). What would help most: {str(d.get('better'))[:300]}"]
    except Exception:                                  # noqa: BLE001
        return []


def _clean(d: dict) -> dict:
    for p in d["parts"]:
        for s in p["sentences"]:
            s["say"] = re.sub(r"\s+", " ", str(s["say"])).strip()
        p["tags"] = [t for t in (re.sub(r"\W", "", str(t)) for t in p.get("tags") or []) if t][:8]
    return d


async def write(a, style: str, seconds: int, wpm: int, used: list[str], wish: str = "") -> dict:
    """One new story, ready to be spoken. seconds 0: the script decides how long it is."""
    if seconds:
        low, high = round(seconds * wpm / 60 * .78), round(seconds * wpm / 60 * 1.15)
        words = f"Each PART has {low + 5} to {high - 5} spoken words."
    else:
        low, high = round(SHORT * wpm / 60 * 1.1), round(LONG * wpm / 60)       # the voice may be a tenth faster than planned
        words = FREE.format(low=low + 5, high=high - 5)
    ask = ASK.format(style=STYLES[style].format(words=words, told=TOLD), used="; ".join(used[-60:]) or "nothing yet", wish=f"The owner wishes: {wish}" if wish else "")
    why, story, end, edited = "", None, time.time() + 1100, False
    rounds, heard, fit = 0, 0, None
    for _try in range(9):
        if time.time() > end:
            break
        try:
            d = parse_json(await _say(a, ask + why))
        except (ValueError, TypeError) as e:
            why = f"\n\nYour last answer was no usable JSON ({str(e)[:80]})."
            continue
        if not isinstance(d, dict):
            continue
        if not edited:                                 # a first draft is never the best one
            edited = True
            try:
                better = parse_json(await _say(a, EDIT.format(brief=ask, script=str(d)[:24000])))
                d = better if isinstance(better, dict) and better.get("parts") else d
            except Exception:                              # noqa: BLE001 - then the draft has to do
                pass
        bad = check(d, style, low, high, used, PARTS[style])
        if not bad and heard < 2:                      # twice at most: then it is as clear as it gets
            heard, fit = heard + 1, d
            bad = await _heard(a, d)
        if not bad and style == "explainer":
            bad = await _facts(a, d)
            rounds += 1
            if bad and rounds == 3:                    # this subject does not want to come right: another one
                used, why, edited, rounds = [*used, str(d.get("title"))], "\n\nTake a simpler, well known subject, not \"" + str(d.get("title")) + "\".", False, 0
                continue
        if not bad:
            return _clean(d)
        story = d
        why = f"\n\nYour last version:\n{str(d)[:24000]}\n\nCorrect this and send the whole JSON again:\n- " + "\n- ".join(bad)
    if fit and style == "town":                        # right by every rule, only the listener wanted more
        return _clean(fit)
    raise RuntimeError("no script came out right" + (": " + "; ".join(check(story, style, low, high, used, PARTS[style]))[:300] if story else ""))
