"""Jan directs: every decision about a film is made here, before anybody builds it.

Script, shots, exact times, places, camera, acting, light, techniques, sound, and which computer renders what end up in PLAN.md
and PLAN.json in the film's folder. Antigravity (or Claude Code) only builds those shots and renders them.
Jan thinks with the 9Router combo `jan-video` first, which is only for this, then the owner's Claude, then `ops`. Never with the builder.
"""
from __future__ import annotations

import asyncio
import json
import re
from pathlib import Path

from ..brain.jobs import parse_json
from ..brain.providers import Message, build
from ..caps.filmlook import LOOK

TECH = {"noise": "procedural noise", "normal": "normal mapping", "roughness": "roughness map", "ao": "ambient occlusion", "shadow": "soft directional shadow", "sss": "subsurface scattering", "reflection": "planar reflection",
        "caustics": "water caustics", "rim": "Fresnel rim light", "fog": "volumetric fog", "bloom": "emissive bloom", "aces": "ACES tone mapping"}
ENGINES = ("blender", "hyperframes")


async def ask(cfg, text: str, seconds: float = 280) -> str:
    """An answer from the best mind Jan has just now."""
    from . import makers
    for who in cfg.get("videos.planners") or ["jan-video", "claude", "ops"]:
        try:
            if who == "claude":
                out = await makers.think(cfg, text, seconds, ["claude"])
            else:
                got = await asyncio.wait_for(build("custom", str(who), base_url=str(cfg.get("brain.base_url", ""))).complete([Message(role="user", content=text)], None, max_tokens=12000), seconds)
                out = re.sub(r"(?s)<think>.*?</think>", "", got[0] or "").strip()
            if out:
                return out
        except Exception:                                  # noqa: BLE001 - the next one
            continue
    return ""


PLAN = """You are the director of a short film. You decide EVERYTHING; the builder after you only builds what you write, asks nothing and invents nothing. So be exact and concrete, and plan only what can be built in code within an hour on a small graphics card.

THE FILM
{what}
Length {seconds:.1f} seconds, {shape}. {style}
{lines}
{look}

HOW TO DIRECT
- {count} shots. At most {places} places, used again. The first second already shows something odd or strong, big and readable without sound.
- Every shot has ONE thing to see, and something moves in it. Change size and angle between neighbours (wide, medium, close, low, over the shoulder, top); never two alike in a row. The camera has a start, an end and a reason.
- Say where everybody stands (left, right, front, back), where they look, what they do and when. Faces to the camera, nobody from behind unless it is the point. Things that come back later are planted early.
- Light: one main light with its direction, colour and mood for each place. Depth: something in front, the subject, something behind.
- Engine: "blender" for people, places and things in space; "hyperframes" for drawn figures, text, charts and screens. One engine for the whole film unless there is a real reason.
- techniques: only from {tech}.
- weight: how heavy the shot is to render, 1 to 5.

Reply with ONLY JSON:
{{"idea": "<the one idea and feeling>", "palette": ["#rrggbb", 4 to 6 colours with their job], "people": [{{"name": "", "build": "<body, head, size in metres>", "colours": "", "signature": "", "faces": "<the faces needed>"}}],
 "places": [{{"id": "", "what": "<what stands where, sizes>", "light": "<direction, colour, strength>", "mood": ""}}],
 "shots": [{{{timing}, "place": "<id>", "engine": "", "picture": "<front, middle, back: exactly what is seen>", "camera": {{"size": "", "lens": 35, "from": "<where, looking at what>", "to": "", "move": "<and its easing>"}},
   "acting": [{{"at": <seconds after the shot begins>, "who": "", "does": ""}}], "light": "<what differs from the place's light>", "effects": "", "techniques": [], "sound": [{{"at": 0, "what": ""}}], "join": "cut or dissolve or match", "weight": 3}}],
 "music": "<instruments, tempo, where it swells>", "watch_out": ["<what could go wrong here and how to avoid it>"]}}"""

PARTS = """You are the director of a film of {seconds} seconds, made in {count} parts of about {each} seconds by a builder who only does what you write. Decide the whole arc: opening, turns, high point, ending. No part repeats another; places and people come back.

The film: {what}
Shape: {shape}. {style}
Reply with ONLY JSON: {{"bible": "<people, places, colours, light, camera manner, music and rules that stay the same through the whole film, exact enough to rebuild them, 200 to 500 words>",
 "parts": [{{"title": "", "seconds": 0, "what": "<everything that happens, in order>", "starts": "<first frame>", "ends": "<last frame, which the next part begins with>"}}]}}"""


def problems(d, lines: int, seconds: float, places: int) -> list[str]:
    """What is missing in a plan, by plain rules."""
    if not isinstance(d, dict) or not isinstance(d.get("shots"), list) or not d["shots"]:
        return ["there are no shots"]
    bad, ids = [], {str(p.get("id")) for p in d.get("places") or [] if isinstance(p, dict)}
    if not ids or len(ids) > places:
        bad.append(f"1 to {places} places, each with an id")
    at, before = 1, None
    for n, s in enumerate(d["shots"], 1):
        if not isinstance(s, dict):
            return [f"shot {n} is no shot"]
        if str(s.get("place")) not in ids:
            bad.append(f"shot {n}: its place is not in places")
        if s.get("engine") not in ENGINES:
            bad.append(f"shot {n}: engine is blender or hyperframes")
        if len(str(s.get("picture") or "").split()) < 8:
            bad.append(f"shot {n}: say exactly what is seen")
        cam = s.get("camera") if isinstance(s.get("camera"), dict) else {}
        if not cam.get("from") or not cam.get("move"):
            bad.append(f"shot {n}: the camera needs from and move")
        if not s.get("acting"):
            bad.append(f"shot {n}: nothing moves (acting)")
        look = (str(s.get("place")), str(cam.get("size")).lower(), str(cam.get("from")).lower())
        if look == before:
            bad.append(f"shot {n} is framed like the one before")
        before = look
        if lines:
            try:
                a, b = int(s["first_sentence"]), int(s["last_sentence"])
            except (KeyError, TypeError, ValueError):
                bad.append(f"shot {n}: first_sentence and last_sentence are missing")
                continue
            if a != at or b < a:
                bad.append(f"shot {n} must begin with sentence {at}: the shots cover all sentences in order, each once")
            at = b + 1
        elif not isinstance(s.get("seconds"), (int, float)) or s["seconds"] < .5:
            bad.append(f"shot {n}: its seconds are missing")
    if lines and at != lines + 1:
        bad.append(f"the last shot must end with sentence {lines}")
    if not lines and not bad and not .6 < sum(s["seconds"] for s in d["shots"]) / seconds < 1.6:
        bad.append(f"the shots must add up to {seconds:.0f} seconds")
    return bad[:10]


def timed(d: dict, sentences: list[dict], seconds: float, share: float) -> dict:
    """Exact times without a gap, and who renders what. Reckoned here, not guessed by a model."""
    shots, at = d["shots"], 0.0
    k = 1 if sentences else seconds / sum(s["seconds"] for s in shots)
    for n, s in enumerate(shots, 1):
        s["id"] = f"s{n:02d}"
        s["start"] = round(at, 3)
        if n == len(shots):
            at = seconds
        elif sentences:                                    # the picture changes just before the next sentence is spoken
            at = max(at + .4, sentences[s["last_sentence"]]["start"] - .08)
        else:
            at += s["seconds"] * k
        s["end"] = round(min(at, seconds), 3)
        s["seconds"] = round(s["end"] - s["start"], 3)
        s["techniques"] = [TECH[t] for t in s.get("techniques") or [] if t in TECH]
        s["computer"] = "here"
    if share:                                              # the heavy ones go away, until so much of the work is given
        cost = lambda s: s["seconds"] * max(1, min(5, float(s.get("weight") or 3)))      # noqa: E731
        whole, given = sum(map(cost, shots)), 0.0
        for s in sorted(shots[1:], key=cost, reverse=True):          # the first shot stays: it shows early how all others must look
            if given + cost(s) <= whole * share + .01:
                s["computer"], given = "cloud", given + cost(s)
    return d


def written(d: dict, sentences: list[dict]) -> str:
    """The plan as the builder reads it."""
    j = lambda x: "; ".join(f"{k}: {v}" for k, v in x.items() if v not in ("", [], None) and k not in ("id", "name")) if isinstance(x, dict) else str(x)      # noqa: E731
    out = [f"# The plan\nIdea: {d.get('idea', '')}\nColours: {', '.join(map(str, d.get('palette') or []))}\nMusic: {d.get('music', '')}\n\n## People"]
    out += [f"- {p.get('name', '')}: {j(p)}" for p in d.get("people") or [] if isinstance(p, dict)]
    out += ["\n## Places"] + [f"- {p['id']}: {j(p)}" for p in d["places"] if isinstance(p, dict)]
    for s in d["shots"]:
        out.append(f"\n## {s['id']}  {s['start']:.2f} to {s['end']:.2f} s ({s['seconds']:.2f} s), {s['place']}, {s['engine']}" + (", RENDERED BY A FREE COMPUTER" if s["computer"] == "cloud" else ""))
        if sentences:
            out.append("Spoken: " + " ".join(sentences[i - 1]["text"] for i in range(s["first_sentence"], s["last_sentence"] + 1)))
        out += [f"Seen: {s['picture']}", f"Camera: {j(s['camera'])}", "Acting: " + "; ".join(f"at {a.get('at', 0)} s {a.get('who', '')} {a.get('does', '')}" if isinstance(a, dict) else str(a) for a in s["acting"])]
        out += [f"{t}: {v}" for t, v in (("Light", s.get("light")), ("Effects", s.get("effects")), ("Techniques", ", ".join(s["techniques"])), ("Sound", "; ".join(f"at {a.get('at', 0)} s {a.get('what', '')}" for a in s.get("sound") or [] if isinstance(a, dict))), ("Join to the next", s.get("join"))) if v]
    if d.get("watch_out"):
        out.append("\n## Watch out\n" + "\n".join(f"- {w}" for w in d["watch_out"]))
    return "\n".join(out)


async def plan(cfg, folder: Path, what: str, seconds: float, shape: str, style: str = "", sentences: list[dict] | None = None, share: float = 0, engine: str = "") -> dict:
    """Direct one film (or one part of a long one). sentences: [{text, start, end}] of a finished voice. Writes PLAN.json and PLAN.md."""
    said, places = sentences or [], 4 if seconds < 70 else 6
    lines = "THE VOICE is finished. Sentences with their times:\n" + "\n".join(f"{i}. [{s['start']:.1f} to {s['end']:.1f}] {s['text']}" + (f"   (idea for the picture: {s['see']})" if s.get("see") else "") for i, s in enumerate(said, 1)) if said else ""
    n = min(len(said), 18) if said else max(1, round(seconds / 3.5))
    text = PLAN.format(what=what.strip()[:14000], seconds=seconds, shape=shape, style=style, lines=lines, look=LOOK, count=f"{max(1, round(n * .7))} to {max(2, round(n * 1.15))}", places=places, tech=", ".join(TECH),
                       timing='"first_sentence": 1, "last_sentence": 2' if said else '"seconds": 3.5')
    if engine:
        text += f"\nThe engine of every shot is {engine}."
    why = ""
    for _ in range(4):
        try:
            d = parse_json(await ask(cfg, text + why))
        except (ValueError, TypeError):
            why = "\n\nYour last answer was no usable JSON. Send only the JSON."
            continue
        bad = problems(d, len(said), seconds, places)
        if not bad:
            if "SONG FILM" in style:                       # the toy colours of the example, not the cinema's
                for s in d["shots"]:
                    s["techniques"] = [t for t in s.get("techniques") or [] if t != "aces"]
            d = timed(d, said, seconds, share)
            folder.mkdir(parents=True, exist_ok=True)
            (folder / "PLAN.md").write_text(written(d, said), "utf-8")
            (folder / "PLAN.json").write_text(json.dumps(d, indent=1, ensure_ascii=False), "utf-8")
            return d
        why = f"\n\nYour last plan:\n{json.dumps(d, ensure_ascii=False)[:16000]}\n\nPut this right and send the whole JSON again:\n- " + "\n- ".join(bad)
    raise RuntimeError("I could not plan this film just now: my thinking models did not give a usable plan")


async def parts(cfg, what: str, seconds: int, count: int, shape: str, style: str) -> dict:
    """The arc of a long film: {bible, parts}."""
    text = PARTS.format(what=what[:14000], seconds=seconds, count=count, each=round(seconds / count), shape=shape, style=style)
    for _ in range(3):
        try:
            d = parse_json(await ask(cfg, text))
            if d.get("bible") and isinstance(d.get("parts"), list) and d["parts"]:
                return d
        except (ValueError, TypeError, AttributeError):
            continue
    raise RuntimeError("I could not plan this film just now")


BUILD = """
THE PLAN IS FINISHED. PLAN.md in {where} (the same as data: PLAN.json) was made by the director and is not yours to change: its shots, times, places, people, camera, acting, light, sound and joins. Do not plan, write no DIRECTION.md, invent nothing, leave nothing out.
Where another instruction or skill tells you to plan, choose an engine, a story or shots, that is done already. You build each shot as written, test it with a still, render it, and put the film together. When something in it cannot be built, do the nearest thing that shows the same, and go on."""
