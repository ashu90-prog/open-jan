"""The shorts get better: what people did with the posted films and what the owner says about them becomes rules for the next one.

Numbers come from Instagram and Buffer once a day. A model reads them beside the scripts and keeps a short list of lessons for
each channel; the script writer and the director get it. One thing is tried out with every film, so there is something to learn from.
"""
from __future__ import annotations

import contextlib
import json
import statistics
import time

from ..brain.jobs import parse_json

DAY = 86400
RIPE = 20 * 3600                 # younger films have no honest numbers yet

LEARN = """You improve a channel of short vertical videos: {about}. Below are its newest films, the newest last, with what viewers did and what the owner said, and the rules it follows so far.

{films}

RULES SO FAR
{rules}
TRIED OUT LAST: {trying}

Work out what makes a film of THIS channel go better: the first sentence, subject, length, pace, ending, pictures, title. Compare films with each other, not with other channels.
Be honest: few films or small differences prove little, so mark such a rule "weak" and drop it when newer films speak against it. What the owner said counts most, always. "vs usual" 1.0 is normal for this channel. "skipped" are viewers who left within three seconds, "watched" is how long they stayed on average.
Rules are concrete orders for writer and director, not general advice. No tricks that deceive viewers, nothing that repeats an old story.
Reply with ONLY JSON: {{"rules": [{{"do": "<one order, up to 25 words>", "why": "<what shows it, up to 20 words>", "sure": "weak" or "good"}}], "try_next": "<ONE small thing to do differently in the next film, to find out whether it helps>"}}. At most 8 rules, the most important first."""

LOOK_BACK = """You are a strict editor. These are twelve pictures from a finished short in order of time. The story: {story}
What would make the NEXT film of this channel look better? Think of the first picture, size of the main thing, variety of shots, faces, light, readability.
Reply with ONLY JSON: {{"better": ["<up to 3 concrete remarks, up to 20 words each>"]}}"""


def _posts(part: dict):
    return [(s, p) for s, p in (part.get("posts") or {}).items() if p.get("id") and p.get("state") != "error"]


async def collect(studio, now: float | None = None) -> int:
    """Fetch the numbers of films posted within 30 days, each at most once a day. Returns how many are new."""
    from .buffer import Buffer
    from .insta import Insta
    from .youtube import Tube
    now, new = now or time.time(), 0
    for c in studio.d["channels"].values():
        for s in c["stories"]:
            for part in s["parts"]:
                for service, p in _posts(part):
                    age = now - p.get("at", now)
                    if not RIPE <= age <= 30 * DAY or now - p.get("counted", 0) < RIPE:
                        continue
                    with contextlib.suppress(Exception):       # a silent network must not hold up the next film
                        got = await (Insta(p["acc"]).numbers(p["id"]) if p.get("via") == "instagram" else Tube(p.get("box", "")).numbers(p["id"]) if p.get("via") == "youtube" else Buffer(box=p.get("box", "")).numbers(p["id"]))
                        p["counted"] = now
                        if any(got.values()):
                            p["numbers"], new = got, new + 1
                            c["news"] = c.get("news", 0) + 1
    if new:
        studio.keep()
    return new


def rows(c: dict) -> list[dict]:
    """The finished films of a channel with their numbers, each measured against what is usual on that account."""
    parts = [(s, p) for s in c["stories"] for p in s["parts"] if p.get("state") in ("posted", "partly", "ready")]
    usual = {}
    for _s, p in parts:
        for name, x in _posts(p):
            if (v := (x.get("numbers") or {}).get("views")):
                usual.setdefault(name, []).append(v)
    usual = {k: statistics.median(v) for k, v in usual.items()}
    out = []
    for s, p in parts:
        lines = [x["say"] for x in p["sentences"]]
        n = {name: {**x["numbers"], **({"vs usual": round(x["numbers"]["views"] / usual[name], 2)} if x["numbers"].get("views") and usual.get(name) else {})} for name, x in _posts(p) if x.get("numbers")}
        out.append({"title": p.get("title_full") or s["title"], "first": lines[0] if lines else "", "last": lines[-1] if lines else "", "sentences": len(lines), "seconds": round(p.get("seconds") or 0) or None, "numbers": n, "tried": p.get("tried", ""), "editor": p.get("better") or [], "owner": p.get("mark", ""), "owner_said": p.get("word", "")})
    return out


def mark(studio, id_: str, good: bool | None, word: str = "") -> str:
    """The owner's opinion about one film. It weighs more than any number."""
    got = studio.episode(id_)
    if got is None:
        raise ValueError("that video is unknown")
    key, _s, p = got
    p["mark"] = "" if good is None else "good" if good else "bad"
    if word:
        p["word"] = word.strip()[:400]
    studio.d["channels"][key]["news"] = studio.d["channels"][key].get("news", 0) + 3
    studio.keep()
    return p.get("title_full", "")


async def look_back(ask_eyes, sheet, story: str) -> list[str]:
    with contextlib.suppress(Exception):
        d = parse_json(await ask_eyes(LOOK_BACK.format(story=story), sheet))
        return [str(x)[:200] for x in d.get("better") or []][:3]
    return []


async def study(cfg, studio, key: str) -> bool:
    """Read what is new and rewrite the rules of a channel. True when something was learned."""
    from . import director
    c = studio.d["channels"][key]
    if not c.get("news"):
        return False
    films = rows(c)[-24:]
    if not films:
        return False
    text = LEARN.format(about=c["about"], films="\n".join(json.dumps({k: v for k, v in f.items() if v}, ensure_ascii=False) for f in films),
                        rules="\n".join(f"- {r['do']} ({r['sure']}: {r['why']})" for r in c.get("rules") or []) or "none yet", trying=c.get("trying") or "nothing")
    try:
        d = parse_json(await director.ask(cfg, text))
        rules = [{"do": str(r["do"]).strip()[:220], "why": str(r.get("why", "")).strip()[:200], "sure": "good" if r.get("sure") == "good" else "weak"} for r in d["rules"] if isinstance(r, dict) and str(r.get("do", "")).strip()][:8]
    except Exception:                                      # noqa: BLE001 - then with the old rules, and again next time
        return False
    if not rules:
        return False
    c.update(rules=rules, trying=str(d.get("try_next") or "").strip()[:220], news=0, learned=time.time())
    studio.keep()
    return True


def advice(c: dict) -> str:
    """What the writer and the director are told."""
    if not c.get("rules") and not c.get("trying"):
        return ""
    return "\nWHAT THIS CHANNEL HAS LEARNED FROM ITS VIEWERS AND ITS OWNER, follow it:\n" + "\n".join(f"- {r['do']}" + (" (not proven yet)" if r["sure"] == "weak" else "") for r in c.get("rules") or []) + (f"\nTRY OUT in this film: {c['trying']}" if c.get("trying") else "")
