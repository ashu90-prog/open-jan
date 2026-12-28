"""Lessons, a focus session that notices drifting, and notes as a two-voice audio lesson."""
from __future__ import annotations

import asyncio
import re
import time
from pathlib import Path

from ..registry import Tier, ToolResult

STR, INT = {"type": "string"}, {"type": "integer"}

# What usually pulls somebody away. Matched on the window's title and program, on this PC only, never stored in full.
PULLS = re.compile(r"(?i)\b(youtube|instagram|netflix|facebook|reddit|snapchat|twitch|discord|prime video|hotstar|jiocinema|tiktok|pinterest|9gag|twitter|myntra|flipkart|amazon\.in|steam|roblox|minecraft|valorant|bgmi|fortnite|epic games)\b|(?: / x$|\bx\.com\b)")
STUDYISH = re.compile(r"(?i)\b(class (?:9|10|11|12)|icse|cbse|board|chapter|lecture|lesson|tutorial|explained|physics|chemistry|biology|maths?|mathematics|history|geography|grammar|numericals?|revision|one ?shot|course|how to|documentation|docs)\b")


def pulled(title: str, topic: str = "") -> str:
    """What the owner drifted to, or '' while the window looks like work."""
    m = PULLS.search(title or "")
    if not m:
        return ""
    words = [w for w in re.findall(r"\w{4,}", topic.lower()) if w not in ("study", "homework", "work")]
    if STUDYISH.search(title) or any(w[:5] in title.lower() for w in words):
        return ""
    return (m.group(1) or "X").strip().title().replace("Youtube", "YouTube")


class Guard:
    """Watches the front window during a focus session. It says something; it never closes anything."""
    EVERY, SURE, AGAIN = 10, 30, 240

    def __init__(self, topic: str = ""):
        self.topic, self.away, self.since, self.told, self.where = topic, 0.0, 0.0, 0.0, {}

    def look(self, title: str, now: float, step: float) -> str:
        w = pulled(title, self.topic)
        if not w:
            self.since = 0.0
            return ""
        self.away += step
        self.where[w] = self.where.get(w, 0) + step
        self.since = self.since or now
        if now - self.since >= self.SURE - step and now - self.told >= self.AGAIN:
            self.told = now
            return w
        return ""

    def summary(self) -> str:
        if self.away < 60:
            return "You stayed with it the whole time."
        top = max(self.where, key=self.where.get)
        return f"About {self.away / 60:.0f} min went elsewhere, mostly {top}."


async def guard_loop(g: Guard, left, say) -> None:
    from ...desktop.input_win import active_window
    while True:
        await asyncio.sleep(g.EVERY)
        try:
            w = g.look(str(active_window().get("title") or ""), time.time(), g.EVERY)
            if w:
                m = max(1, round(left() / 60))
                await say(f"{w}? You have {m} minute{'s' if m != 1 else ''} of {g.topic or 'this session'} left. Say \"stop my session\" if you are done.")
        except asyncio.CancelledError:
            raise
        except Exception:
            continue


SCRIPT = """Write a lively two-person audio lesson {about}, about {words} words in all, for a student who will listen while walking.
A is the teacher: clear, warm, exact. B is a curious student who asks what a real student would ask, gets one thing wrong and is put right, and sums up near the end.
Start with the most interesting thing, not with greetings. Explain with everyday examples from India. Speak numbers and formulas as words ("v squared", "nine point eight"). No symbols, no lists, no sound effects, no names.
{facts} End with three quick recall questions by A, each answered by B.
Return JSON: [{{"who": "A", "says": "..."}}, {{"who": "B", "says": "..."}}, ...], each turn one to four sentences."""


def write_mp3(path: Path, audio, rate: int) -> Path:
    """An MP3 when the encoder is here, a WAV otherwise."""
    import numpy as np
    pcm = (np.clip(audio, -1, 1) * 32000).astype("<i2")
    try:
        import av
        p = path.with_suffix(".mp3")
        with av.open(str(p), "w") as out:
            s = out.add_stream("libmp3lame", rate=rate)
            s.bit_rate = 64000
            s.layout = "mono"
            f = av.AudioFrame.from_ndarray(pcm.reshape(1, -1), format="s16", layout="mono")
            f.sample_rate = rate
            rs = av.AudioResampler(format=s.format.name, layout="mono", rate=rate, frame_size=s.frame_size or 576)
            for fr in [*rs.resample(f), *rs.resample(None)]:
                out.mux(s.encode(fr))
            out.mux(s.encode(None))
        return p
    except Exception:
        import wave
        p = path.with_suffix(".wav")
        with wave.open(str(p), "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(rate); w.writeframes(pcm.tobytes())
        return p


def register_lessons(reg, ctx) -> None:
    from ...brain.jobs import Bad, Desk
    obj = lambda p, need=(): {"type": "object", "properties": p, "required": list(need)}
    D, making = Desk(ctx), {}

    @reg.tool("start_lesson", "Teach {owner} a topic step by step: a real lesson that asks one question at a time, waits for the answer, and builds on it. "
              "source can be a file, folder or page to teach from. Give the owner the text this returns, unchanged.",
              obj({"topic": STR, "source": STR}, ["topic"]), Tier.SAFE)
    async def start_lesson(topic: str, source: str = "") -> ToolResult:
        try:
            m = (await D.read(source)).text if source.strip() else ""
        except Bad as e:
            return ToolResult(False, str(e))
        return ToolResult(True, await ctx.assistant.tutor.begin(topic, m))

    @reg.tool("end_lesson", "End the running lesson: what went well, what to revise, and flashcards from it.", obj({}), Tier.SAFE)
    def end_lesson() -> ToolResult:
        t = ctx.assistant.tutor
        return ToolResult(True, t.end() if t.on else "no lesson is running")

    @reg.tool("audio_lesson", "Turn notes, a PDF, a page or a topic into an audio lesson: two voices, a teacher and a student, talking it through (MP3). "
              "Made in the background; Jan says when it is ready.",
              obj({"source": STR, "topic": STR, "minutes": INT}), Tier.WRITE)
    async def audio_lesson(source: str = "", topic: str = "", minutes: int = 5) -> ToolResult:
        from ...kernel.config import ROOT
        voice = ROOT / "models" / "kokoro"
        if not (voice / "model.int8.onnx").exists():
            return ToolResult(False, "the natural voice is not installed. Run: python -m assistant voice-setup")
        if making.get("task") and not making["task"].done():
            return ToolResult(False, f"one is being made already ({making['what']}); it will be ready soon")
        if not (source.strip() or topic.strip()):
            return ToolResult(False, "give a source (file, page or text) or a topic")
        try:
            r = await D.read(source) if source.strip() else None
        except Bad as e:
            return ToolResult(False, str(e))
        if r and len(r.text) < 300:             # the topic was put where the source goes
            topic, r = topic.strip() or r.text.strip()[:200], None
        mins = max(2, min(int(minutes or 5), 15))
        name = topic.strip() or r.name

        async def make():
            import numpy as np
            short = []
            try:
                def ok(d):
                    d = [(str(x["who"]).strip().upper()[:1], str(x["says"]).strip()) for x in d if str(x.get("says", "")).strip()]
                    if len(d) < 6 or {w for w, _ in d} != {"A", "B"}:
                        raise ValueError("needs at least 6 turns, by both A and B")
                    n = sum(len(s.split()) for _, s in d)
                    if n < mins * 145 * 0.65 and not short:
                        short.append(n)
                        raise ValueError(f"only {n} words, but {mins * 145} are needed; add explanation, examples and a common mistake")
                    return d
                lines = await D.ask_json(SCRIPT.format(about=f"about the material, with the focus on {topic}" if topic and r else "about the material" if r else f"on {topic}. The topic is {topic}; you know it well, teach it from standard textbook knowledge", words=mins * 145,
                                                       facts="Use only facts from the material." if r else "Use only textbook facts you are sure of."), r.text[:60000] if r else "", check=ok, temperature=0.5)

                def speak():
                    from ...voice.tts import Kokoro, pieces, sounds
                    k, out = Kokoro(voice), []
                    for who, says in lines:
                        for p in pieces(sounds(re.sub(r"[*_`#]", "", says))):
                            out += [k.make(p, "friday" if who == "A" else "jarvis"), np.zeros(int(k.RATE * 0.12), np.float32)]
                        out.append(np.zeros(int(k.RATE * 0.28), np.float32))
                    a = np.concatenate(out)
                    return write_mp3(D.file(f"Audio lesson - {name}", "mp3"), a, k.RATE), len(a) / k.RATE
                path, secs = await asyncio.to_thread(speak)
                path.with_suffix(".txt").write_text("\n\n".join(f"{'Teacher' if w == 'A' else 'Student'}: {s}" for w, s in lines), encoding="utf-8")
                await ctx.assistant.duo._tell(f"Your audio lesson on {name} is ready, {int(secs) // 60} min {int(secs) % 60} s. The words are next to it as text.\n![{name}]({path})", name)
                await reg.call("notify", {"title": "Audio lesson ready", "message": name})
            except asyncio.CancelledError:
                raise
            except Exception as e:
                await ctx.assistant.duo._tell(f"The audio lesson on {name} did not work out: {e if isinstance(e, Bad) else type(e).__name__ + ': ' + str(e)[:160]}", name)
            finally:
                making.pop("task", None)
        making.update(what=name, task=asyncio.create_task(make(), name="audio lesson"))
        return ToolResult(True, f"Started: a {mins} minute audio lesson on {name}. It takes about as long to make as to listen to, in the background; the owner is told when it is ready. NOT finished yet.")
