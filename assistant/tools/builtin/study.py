"""Study, writing and research: the things a student actually needs.

Chosen for the owner's real use: they study, they run phone servers, they
build projects. Everything here either needs no model at all, or one short
call -- nothing that turns a question into a thirty-second wait.
"""

from __future__ import annotations

import asyncio
import re
import time

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


_study = {"phase": "", "until": 0.0, "round": 0, "task": None}


def register_study(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---------------- focus sessions ----------------------------------
    @reg.tool("start_study",
              "Start a focus session: work for a stretch, then a break, repeating. Jan "
              "says when to stop and when to start again. In between it stays quiet, unless {owner} drifts to YouTube, Instagram, a game or a shop: then one friendly nudge "
              "(guard=false turns that off). It never closes anything.",
              _obj({"minutes": INT, "break_minutes": INT, "rounds": INT, "topic": STR, "guard": BOOL}),
              Tier.SAFE)
    async def start_study(minutes: int = 25, break_minutes: int = 5,
                          rounds: int = 4, topic: str = "", guard: bool = True) -> ToolResult:
        if _study.get("task") and not _study["task"].done():
            _study["task"].cancel()
        work, rest = max(1, int(minutes)), max(1, int(break_minutes))
        total = max(1, min(int(rounds), 12))

        from .lessonpack import Guard, guard_loop
        g = Guard(topic) if guard else None

        async def nudge(msg):
            from ...kernel.events import EventType
            ctx.bus.emit(EventType.ASSISTANT_TEXT, text=msg, study=True)
            await reg.call("notify", {"title": "Still studying?", "message": msg})

        async def stretch(seconds):
            """One stretch of work, with somebody looking out."""
            w = asyncio.create_task(guard_loop(g, lambda: _study["until"] - time.time(), nudge)) if g else None
            try:
                await asyncio.sleep(seconds)
            finally:
                if w:
                    w.cancel()

        async def cycle():
            from ...kernel.events import EventType
            try:
                for r in range(1, total + 1):
                    _study.update({"phase": "work", "round": r,
                                   "until": time.time() + work * 60})
                    await stretch(work * 60)
                    msg = f"Round {r} of {total} done — {rest} minute break."
                    ctx.bus.emit(EventType.ASSISTANT_TEXT, text=msg, study=True)
                    await reg.call("notify", {"title": "Break", "message": msg})
                    if r == total:
                        break
                    _study.update({"phase": "break", "until": time.time() + rest * 60})
                    await asyncio.sleep(rest * 60)
                    msg = f"Break over — round {r + 1} of {total}."
                    ctx.bus.emit(EventType.ASSISTANT_TEXT, text=msg, study=True)
                    await reg.call("notify", {"title": "Back to it", "message": msg})
                _study.update({"phase": "done", "until": 0})
                done = f"Finished {total} rounds" + (f" on {topic}" if topic else "") + "." + (" " + g.summary() if g else "")
                ctx.bus.emit(EventType.ASSISTANT_TEXT, text=done, study=True)
                await reg.call("notify", {"title": "Session complete", "message": done})
                if topic:
                    ctx.vault.append_daily(f"Studied **{topic}** — "
                                           f"{total} x {work} min." + (" " + g.summary() if g else ""))
            except asyncio.CancelledError:
                _study.update({"phase": "", "until": 0})

        _study["task"] = asyncio.create_task(cycle())
        return ToolResult(True, f"{total} rounds of {work} min, {rest} min breaks"
                                + (f" — {topic}" if topic else "") + ". Go.")

    @reg.tool("study_status", "How the focus session is going.", _obj({}), Tier.SAFE)
    def study_status() -> ToolResult:
        if not _study.get("phase") or _study["phase"] == "done":
            return ToolResult(True, "no session running")
        left = max(0, _study["until"] - time.time()) / 60
        return ToolResult(True, f"{_study['phase']}, round {_study['round']} — "
                                f"{left:.0f} min left")

    @reg.tool("stop_study", "Stop the focus session.", _obj({}), Tier.SAFE)
    def stop_study() -> ToolResult:
        t = _study.get("task")
        if t and not t.done():
            t.cancel()
            _study.update({"phase": "", "until": 0})
            return ToolResult(True, "session stopped")
        return ToolResult(True, "nothing running")

    # ---------------- quizzing from the owner's own notes --------------
    @reg.tool("quiz_me",
              "Make questions from {owner}'s own notes to test themselves. Give a topic "
              "and Jan finds the relevant notes and asks about THOSE, not generic "
              "textbook questions.",
              _obj({"topic": STR, "count": INT}, ["topic"]), Tier.SAFE)
    async def quiz_me(topic: str, count: int = 5) -> ToolResult:
        hits = ctx.index.search(topic, limit=4)
        if not hits:
            return ToolResult(False, f"nothing in your notes about {topic!r}. "
                                     f"Add some first, or ask me to research it.")
        from pathlib import Path
        source = []
        for h in hits:
            try:
                source.append(Path(h.path).read_text(encoding="utf-8",
                                                     errors="replace")[:2500])
            except OSError:
                continue
        from ...brain.providers import Message
        prompt = (f"Write {int(count)} short questions that test understanding of the "
                  f"material below, on the topic {topic!r}.\n\nRules: questions only, "
                  f"numbered, no answers, no preamble. Ask about what the material "
                  f"actually says. Mix recall with one or two that need reasoning.\n\n"
                  f"MATERIAL:\n{chr(10).join(source)[:7000]}")
        out = ""
        try:
            async for ch in ctx.assistant.router.stream(
                    [Message(role="user", content=prompt)], tools=None,
                    temperature=0.5, max_tokens=600):
                out += ch.text
        except Exception as e:
            return ToolResult(False, f"could not write questions: {e}")
        return ToolResult(True, out.strip() or "(no questions came back)")

    @reg.tool("summarise",
              "Condense something long: a file, a note, or text pasted in. Returns the "
              "points that matter, not a restatement.",
              _obj({"text": STR, "path": STR, "words": INT}), Tier.SAFE)
    async def summarise(text: str = "", path: str = "", words: int = 120) -> ToolResult:
        body = text
        if path and not body:
            from pathlib import Path
            p = Path(path).expanduser()
            if not p.is_file():
                note = ctx.vault.read(path)
                if note is None:
                    return ToolResult(False, f"cannot read {path!r}")
                body = note.body
            else:
                body = p.read_text(encoding="utf-8", errors="replace")
        if not body.strip():
            return ToolResult(False, "nothing to summarise")
        from ...brain.providers import Message
        prompt = (f"Summarise this in under {int(words)} words. Keep names, numbers, "
                  f"dates and decisions. Drop everything else. No preamble.\n\n"
                  f"{body[:12000]}")
        out = ""
        try:
            async for ch in ctx.assistant.router.stream(
                    [Message(role="user", content=prompt)], tools=None,
                    temperature=0.2, max_tokens=500):
                out += ch.text
        except Exception as e:
            return ToolResult(False, f"could not summarise: {e}")
        return ToolResult(True, out.strip())

    # ---------------- small instant utilities ---------------------------
    @reg.tool("convert",
              "Convert units or currency instantly — '20 km to miles', '5 kg to lb', "
              "'100 usd to inr', '2 hours to minutes'. No model, no network for units.",
              _obj({"expression": STR}, ["expression"]), Tier.SAFE)
    async def convert(expression: str) -> ToolResult:
        from .calcpack import convert_text
        if (done := convert_text(expression)) is not None:
            return ToolResult(True, done)
        e = re.sub(r"[₹$€£]", lambda s: {"₹": " inr ", "$": " usd ", "€": " eur ", "£": " gbp "}[s[0]], expression.lower())
        e = re.sub(r"^\s*(usd|inr|eur|gbp)\s+([\d.,]+)", r"\2 \1", re.sub(r"(?<=\d),(?=\d)", "", e)).strip()
        names = {"rupee": "inr", "rupees": "inr", "rs": "inr", "dollar": "usd", "dollars": "usd", "euro": "eur", "euros": "eur",
                 "pound": "gbp", "pounds": "gbp", "yen": "jpy", "yuan": "cny", "dirham": "aed", "dirhams": "aed"}
        m = re.match(r"([\d.]+)\s*([a-z°]+)\s*(?:to|in|->)\s*([a-z°]+)", e)
        if not m:
            return ToolResult(False, "write it like '20 km to miles' or '100 usd to inr'")
        amount, src, dst = float(m[1]), names.get(m[2], m[2]), names.get(m[3], m[3])
        # currency needs a live rate
        try:
            import httpx
            # follow_redirects matters: the API answers 301 and without it the
            # whole currency path silently failed.
            async with _client(timeout=15, follow_redirects=True) as c:
                r = await c.get("https://api.frankfurter.dev/v1/latest",
                                params={"amount": amount, "base": src.upper(),
                                        "symbols": dst.upper()})
            data = r.json()
            got = (data.get("rates") or {}).get(dst.upper())
            if got is not None:
                return ToolResult(True, f"{amount:g} {src.upper()} = "
                                        f"{got:,.2f} {dst.upper()} "
                                        f"(rate {data.get('date','')})")
        except Exception:
            pass
        return ToolResult(False, f"I don't know how to convert {src} to {dst}")

    @reg.tool("translate", "Translate text into another language.",
              _obj({"text": STR, "to": STR}, ["text", "to"]), Tier.SAFE)
    async def translate(text: str, to: str) -> ToolResult:
        from ...brain.providers import Message
        out = ""
        try:
            async for ch in ctx.assistant.router.stream(
                    [Message(role="user",
                             content=f"Translate into {to}. Output only the "
                                     f"translation.\n\n{text[:4000]}")],
                    tools=None, temperature=0.1, max_tokens=800):
                out += ch.text
        except Exception as e:
            return ToolResult(False, f"translation failed: {e}")
        return ToolResult(True, out.strip())
