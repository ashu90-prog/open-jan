"""Songs for the song films. Either Jan writes one and a free computer sings it with ACE-Step 1.5 (MIT: the song is the owner's to post),
or the owner puts a song into Documents/Jan/Songs. Every sung word gets its time: that is the clock of the film.

A song that belongs to others is never posted with its sound: the owner adds it in the Instagram app, where it is licensed.
A file counts as the owner's own when its name contains "(mine)" or "(free)".
"""
from __future__ import annotations

import asyncio
import difflib
import json
import re
import shutil
import tempfile
import time
import wave
from pathlib import Path

from ..brain.jobs import parse_json

JOB = Path(__file__).with_name("song_worker.py")
KINDS = (".mp3", ".m4a", ".wav", ".flac", ".ogg", ".opus")
LOW, HIGH = 60, 75                                    # seconds of a song film
SURE = .55                                            # that much of the text must be heard in a take

BRIEF = """You write a short, original Hindi song that is also a tiny film. One thing is followed through the whole song: somebody finds, steals or meets something, it changes again and again, and the last picture leads back to the first, so that the film can start over.
What works: a simple, tender or funny story that a child understands (a boy catches the moon in a bucket; a cloud follows a girl home). Every line is something one can SEE. Easy everyday Hindi, as people sing it, short words, clear rhymes, a chorus that sticks after one listen. Feeling: warm, a little magic, a smile.
Used already, take something really different: {used}
{wish}
- 14 to 16 lines of 4 to 7 words: a verse, the chorus, a second verse, the chorus again with the same words, an ending. The first line starts the story at once.
- "sing": the line in Devanagari, no digits, no English letters, no brackets. "see": what happens in the picture during this line: who, where, what changes. One world of small blocks, one camera that travels on without a cut from line to line, so say how one place leads into the next (through a door, into a lantern, up to the sky).
- Your own words, melody and people only: nothing out of a known song, no real persons, no gods, no brands.
Reply with ONLY JSON:
{{"title": "<up to 50 characters, in English letters, makes one curious>", "music": "<for the singer, in English: style, voice, 3 or 4 instruments, mood, 'singing clearly in Hindi'>", "bpm": <84 to 124>,
 "look": "<the world, the light at the beginning, how it changes till the end, the colours, in 2 or 3 sentences>", "people": [{{"name": "", "looks": "<one signature look, out of blocks>"}}],
 "lines": [{{"part": "verse 1 or chorus or verse 2 or outro", "sing": "", "see": ""}}], "caption": "<1 or 2 sentences under the post in easy Hinglish, ends with a question>", "tags": ["5 to 8 words without #"]}}"""

PICTURES = """A song film of {seconds:.0f} seconds is to be made for the song "{name}". These are the lines sung in it, as a computer heard them (some words may be wrong):
{lines}
Invent ONE simple story of your own that fits its feeling and that a child understands without knowing the song: one thing is followed all the way, it changes again and again, and the last picture leads back to the first. A world of small blocks, one camera that rests a moment at each thing and then rushes on to the next, without a cut. Every line needs something that HAPPENS with a start and an end (jumps, falls, opens, bursts, grows), not a mood.
{wish}
Reply with ONLY JSON: {{"title": "<up to 50 characters, in English letters>", "look": "<the world, the light and how it changes, the colours>", "people": [{{"name": "", "looks": "<one signature look, out of blocks>"}}],
 "lines": [{{"see": "<what happens during this line>", "word": "<the one word of the line that stands in the picture, copied exactly>"}}, one for each of the {count} lines], "caption": "<1 or 2 sentences in easy Hinglish, ends with a question>", "tags": ["5 to 8 words without #"]}}"""


# -- matching what was heard with what was written ------------------------------------
def bare(w: str) -> str:
    """A word without what ears and spellings mix up."""
    w = re.sub(r"[^\w\u0900-\u097f]", "", w.lower())
    return re.sub(r"[\u093c\u0901\u0902\u0903]", "", w).replace("ी", "ि").replace("ू", "ु").replace("ये", "यह").replace("श", "स").replace("ष", "स")


def near(a: str, b: str) -> float:
    return difflib.SequenceMatcher(None, a, b).ratio() if a and b else 0.0


def match(lines: list[str], heard: list[list]) -> tuple[float, list[dict]]:
    """(how much of the text was sung, every written word with its time). Words nobody heard get the time between their neighbours."""
    want = [(n, w) for n, x in enumerate(lines) for w in x.split() if bare(w)]
    a, b = [bare(w) for _n, w in want], [bare(h[0]) for h in heard]
    n, m = len(a), len(b)
    best = [[0.0] * (m + 1) for _ in range(n + 1)]
    for i in range(n - 1, -1, -1):
        for j in range(m - 1, -1, -1):
            s = near(a[i], b[j])
            best[i][j] = max(best[i + 1][j], best[i][j + 1], best[i + 1][j + 1] + (s if s >= .5 else 0))
    out, i, j, sure = [{"line": k, "word": w} for k, w in want], 0, 0, 0.0
    while i < n and j < m:
        s = near(a[i], b[j])
        if s >= .5 and abs(best[i][j] - best[i + 1][j + 1] - s) < 1e-9:
            out[i].update(start=float(heard[j][1]), end=float(heard[j][2]))
            sure, i, j = sure + s, i + 1, j + 1
        elif best[i + 1][j] >= best[i][j + 1]:
            i += 1
        else:
            j += 1
    known = [k for k, w in enumerate(out) if "start" in w]
    if not known:
        return 0.0, []
    for k, w in enumerate(out):
        if "start" in w:
            continue
        lo, hi = max((x for x in known if x < k), default=None), min((x for x in known if x > k), default=None)
        left = out[lo]["end"] if lo is not None else max(0.0, out[hi]["start"] - .35 * (hi - k))
        right = out[hi]["start"] if hi is not None else left + .35 * (n - k)
        first, count = (lo if lo is not None else -1) + 1, ((hi if hi is not None else n) - (lo if lo is not None else -1) - 1)
        step = max(.12, (right - left) / count)
        w.update(guessed=True, start=left + step * (k - first), end=left + step * (k - first + 1))
    for x, y in zip(out, out[1:], strict=False):          # one after another, none longer than a held note
        y["start"] = max(y["start"], x["start"] + .08)
        x["end"] = max(x["start"] + .08, min(x["end"], y["start"], x["start"] + 3))
    out[-1]["end"] = max(out[-1]["end"], out[-1]["start"] + .15)
    return sure / max(1, n), out


def unsung(words: list[dict], whole: float) -> set[int]:
    """Lines of which nothing was heard and for which there is no room between the others."""
    out = set()
    for n in {w["line"] for w in words}:
        mine = [w for w in words if w["line"] == n]
        if all(w.get("guessed") for w in mine) and (mine[-1]["end"] > whole - .3 or mine[-1]["end"] - mine[0]["start"] < .24 * len(mine)):
            out.add(n)
    return out


def group(words: list[list], most: int = 7) -> list[list[list]]:
    """Heard words as lines: a new one after a breath, or when it gets long."""
    out: list[list[list]] = []
    for w in words:
        if out and w[1] - out[-1][-1][2] < .55 and len(out[-1]) < most:
            out[-1].append(w)
        else:
            out.append([w])
    return out


def window(words: list[list], whole: float) -> tuple[float, float]:
    """The part of a long song that is sung most, cut in a breath."""
    if whole <= HIGH:
        return 0.0, whole
    best = (-1.0, 0.0)
    for w in [w for k, w in enumerate(words) if k == 0 or w[1] - words[k - 1][2] > .5]:
        a = max(0.0, w[1] - .5)
        if a + LOW <= whole:
            best = max(best, (sum(x[2] - x[1] for x in words if a <= x[1] and x[2] <= a + LOW + 4), -a))
    a = -best[1] if best[0] >= 0 else 0.0
    ends = [x[2] + .5 for k, x in enumerate(words) if a + LOW <= x[2] + .5 <= min(whole, a + HIGH) and (k + 1 == len(words) or words[k + 1][1] - x[2] > .5)]
    return a, (ends[0] if ends else min(whole, a + LOW + 4))


def wanted(wish: str) -> dict:
    """What the owner asked for: {"name", "by", "seconds", "climax"}, each only if it was said."""
    out: dict = {}
    if m := re.search(r"(?i)\b(\d{2,3})\s*(?:s|secs?|seconds?)\b", wish):
        out["seconds"] = max(20, min(90, int(m[1])))
    if re.search(r"(?i)\b(?:climax|drop|best part|peak|hook|chorus)\b", wish):
        out["climax"] = True
    if m := re.search(r"(?i)\bsong\s+(?:called\s+|named\s+)?(?:[\"\u201c'](?P<q>[^\"\u201d]{2,60}?)[\"\u201d'](?=[\s,.;:]|$)|(?P<n>(?!film|for|about|of|with|from|and|in|that|which|to|is)\w[^,.;:\"]{1,50}?)(?=\s+by\s|[,.;:]|$))(?:\s+by\s+(?P<by>[\w .&'-]{2,30}?)(?=[,.;:]|\s+(?:in|for|with|and|make|about)\b|$))?", wish):
        out["name"] = (m["q"] or m["n"]).strip()
        if m["by"]:
            out["by"] = m["by"].strip()
    return out


def loud(f: Path) -> list[float]:
    """How loud each second of a song is, 0 to 1."""
    import numpy as np

    from .shorts import Studio
    with tempfile.TemporaryDirectory(prefix="jan-loud-") as d:
        out = Path(d) / "a.wav"
        Studio._run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", str(out)], 120)
        with wave.open(str(out)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
    n = len(x) // 8000
    y = np.sqrt((x[:n * 8000].reshape(n, 8000) ** 2).mean(1)) if n else np.zeros(1)
    return [float(v) for v in y / max(float(y.max()), 1e-6)]


def climax(words: list[list], whole: float, long: float, power: list[float]) -> tuple[float, float]:
    """The strongest `long` seconds: loud, sung, with lines that come back (the chorus). It begins in a breath."""
    if whole <= long + 1:
        return 0.0, whole
    said = [bare(w[0]) for w in words]
    three = [tuple(said[k:k + 3]) for k in range(len(said))]
    again = [len(t) == 3 and three.count(t) > 1 for t in three]
    best = (-1.0, 0.0)
    for k, w in enumerate(words):
        a = max(0.0, w[1] - .5)
        if k and w[1] - words[k - 1][2] < .35 or a + long > whole:
            continue
        inside = [n for n, x in enumerate(words) if a <= x[1] and x[2] <= a + long]
        p = power[int(a):int(a + long)] or [0.0]
        score = 2 * sum(p) / len(p) + min(1.0, sum(words[n][2] - words[n][1] for n in inside) / (long * .45)) + sum(again[n] for n in inside) / max(1, len(inside))
        best = max(best, (score, -a))
    a = -best[1] if best[0] >= 0 else max(0.0, min(whole - long, words[0][1] - .5))
    ends = [x[2] + .4 for k, x in enumerate(words) if abs(x[2] + .4 - a - long) <= 2 and (k + 1 == len(words) or words[k + 1][1] - x[2] > .35)]
    return a, min(whole, min(ends, key=lambda e: abs(e - a - long)) if ends else a + long)


# -- the free computer ------------------------------------------------------------------
async def away(a, song: dict, file: Path | None = None, minutes: int = 55) -> tuple[Path, list[dict]]:
    """Let a free computer sing and listen, or only listen to a file. (an MP4 with one sound track for each take, what was heard)."""
    from . import cloud as c
    who, why = [n for n in ("colab", "kaggle") if n in a.runner.cloud.helpers()], "no free computer is connected (Schedule page, Free computers)"
    for name in who:
        with tempfile.TemporaryDirectory(prefix="jan-song-", ignore_cleanup_errors=True) as d:
            pack, out = Path(d) / "pack", Path(d) / "out"
            pack.mkdir()
            out.mkdir()
            shutil.copyfile(JOB, pack / "sing.py")
            if file:
                shutil.copyfile(file, pack / ("given" + file.suffix.lower()))
                song = {**song, "file": "given" + file.suffix.lower()}
            (pack / "song.json").write_text(json.dumps(song, ensure_ascii=False), "utf-8")
            a.runner.cloud.busy[name] = "singing" if not file else "listening to a song"
            try:
                rep = await c.RUN[name]({"engine": "song", "minutes": minutes, "shots": [{"id": "song", "run": ["python", "sing.py"], "file": "song.mp4"}]}, pack, out, lambda _n: None)
                if (out / "song.mp4").is_file():
                    keep = Path(tempfile.mkdtemp(prefix="jan-sung-")) / "song.mp4"
                    shutil.copyfile(out / "song.mp4", keep)
                    return keep, await asyncio.to_thread(report, keep)
                why = str((rep.get("bad") or {}).get("song") or rep.get("why") or "nothing came back")[-300:]
            except Exception as e:                         # noqa: BLE001 - the next one
                why = str(e)[:300]
            finally:
                a.runner.cloud.busy.pop(name, None)
    raise RuntimeError(f"the song could not be {'heard' if file else 'sung'}: {why}")


def _wave(f: Path, to: Path):
    """The file as 16 kHz mono: (an mp3 small enough to send, the samples)."""
    import numpy as np

    from .shorts import Studio
    small, raw = to / "song.mp3", to / "song.wav"
    Studio._run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-vn", "-ac", "1", "-ar", "16000", "-b:a", "48k", str(small), "-vn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", str(raw)], 120)
    if not raw.is_file():
        raise RuntimeError(f"\"{f.name}\" cannot be read as a sound file")
    with wave.open(str(raw)) as w:
        return small, np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768


def _whisper(cfg, small: Path) -> list[dict]:
    """The lines of the song from Whisper, through the gateway: [{start, end, text}]. Any language."""
    import os

    import httpx
    base = str(cfg.get("brain.base_url", "") or "").rstrip("/")
    if not base or not cfg.get("voice.cloud", True) or small.stat().st_size > 24_000_000:
        return []
    r = httpx.post(base + "/audio/transcriptions", headers={"Authorization": "Bearer " + os.environ.get("CUSTOM_API_KEY", "")}, files={"file": ("song.mp3", small.read_bytes(), "audio/mpeg")},
                   data={"model": str(cfg.get("voice.cloud_model", "groq/whisper-large-v3")), "response_format": "verbose_json", "temperature": "0"}, timeout=90)
    r.raise_for_status()
    return [s for s in r.json().get("segments") or [] if str(s.get("text") or "").strip() and float(s.get("no_speech_prob") or 0) < .8]


def _parakeet(x) -> list[list]:
    """What the model on this PC hears, with exact times: [[word, start, end]]. English only."""
    from ..voice.stt import SAMPLE_RATE, ParakeetSTT
    ear, out = ParakeetSTT()._r, []
    step_ = 40 * SAMPLE_RATE
    for i in range(0, len(x), step_):
        st = ear.create_stream()
        st.accept_waveform(SAMPLE_RATE, x[i:i + step_])
        ear.decode_stream(st)
        for tok, at in zip(st.result.tokens, st.result.timestamps, strict=False):
            at += i / SAMPLE_RATE
            if tok.startswith((" ", "\u2581")) or not out:
                out.append([tok.strip(" \u2581"), at, at + .25])
            else:
                out[-1][0] += tok
                out[-1][2] = at + .15
    return [w for w in out if re.search(r"\w", w[0])]


def timed_words(lines: list[dict], exact: list[list]) -> list[list]:
    """The words of Whisper (it knows them better) with the times of the local model (it knows those better), line by line, so that a word that comes back in another line is never taken for this one."""
    out, used = [], 0
    for n, s in enumerate(lines):
        ws = str(s["text"]).split()
        a = max(float(s["start"]), out[-1][2] if out else 0.0)
        b = max(float(s["end"]), a + .12 * len(ws))
        till = float(lines[n + 1]["start"]) if n + 1 < len(lines) else b + 1
        near_ = [e for e in exact[used:] if a - .4 <= e[1] < max(b, till) - .05]
        at: dict[int, list] = {}
        for op, i, k, j, m in difflib.SequenceMatcher(None, [bare(w) for w in ws], [bare(e[0]) for e in near_], autojunk=False).get_opcodes():
            if op == "equal" or op == "replace" and k - i == m - j:      # as many words, only misheard: their times are right all the same
                at.update({i + x: near_[j + x] for x in range(k - i)})
        row = [[w, *at[k][1:3]] if k in at else [w, None, None] for k, w in enumerate(ws)]
        k = 0
        while k < len(row):                                # the others share the room between their neighbours, by length
            if row[k][1] is not None:
                k += 1
                continue
            m = k
            while m < len(row) and row[m][1] is None:
                m += 1
            lo = row[k - 1][2] if k else min(a, row[m][1] - .1 * m) if m < len(row) else a
            hi = row[m][1] if m < len(row) else max(b, lo + .12 * (m - k))
            if not k and m < len(row):
                lo = max(lo, hi - .6 * m)                  # the line begins shortly before the first word that was heard
            size = [len(bare(row[x][0])) + 2 for x in range(k, m)]
            for x in range(k, m):
                row[x][1:] = lo + (hi - lo) * sum(size[:x - k]) / sum(size), lo + (hi - lo) * sum(size[:x - k + 1]) / sum(size)
            k = m
        if near_ and at:
            used = next(i for i, e in enumerate(exact) if e is at[max(at)]) + 1
        out += row
    done: list[list] = []
    for w, a, b in out:
        a = max(a, done[-1][1] + .06 if done else 0.0)
        if done and done[-1][2] > a:
            done[-1][2] = round(a, 3)
        done.append([w, round(a, 3), round(max(a + .06, b), 3)])
    return done


def quick(cfg, f: Path) -> dict:
    """{words, seconds} heard in a few seconds, without a free computer."""
    with tempfile.TemporaryDirectory(prefix="jan-hear-", ignore_cleanup_errors=True) as d:
        small, x = _wave(f, Path(d))
        lines, exact, why = [], [], []
        try:
            lines = _whisper(cfg, small)
        except Exception as e:                             # noqa: BLE001 - the other ear is still there
            why.append(f"Whisper: {type(e).__name__}")
        try:
            exact = _parakeet(x)
        except Exception as e:                             # noqa: BLE001
            why.append(f"the model on this PC: {type(e).__name__}")
    words = timed_words(lines, exact) if lines else exact
    if len(words) < 12:
        raise RuntimeError("; ".join(why) or f"only {len(words)} words heard")
    return {"words": words, "seconds": len(x) / 16000}


async def listen(a, f: Path) -> tuple[list[list], float]:
    """Every sung word with its time: here in seconds; a free computer listens only when that did not work."""
    try:
        got = await asyncio.to_thread(quick, a.cfg, f)
    except Exception as e:                                 # noqa: BLE001
        try:
            film, takes = await away(a, {"lang": "", "takes": []}, f, 25)
        except RuntimeError as x:
            raise RuntimeError(f"I could not hear the words of \"{f.name}\" ({str(e)[:160]}); {x}") from None
        shutil.rmtree(film.parent, ignore_errors=True)
        got = takes[0]
    return got["words"], got["seconds"]


def report(film: Path) -> list[dict]:
    from .shorts import Studio
    d = json.loads(Studio._run(["ffprobe", "-v", "error", "-show_entries", "format_tags=comment:format=duration", "-of", "json", str(film)], 60))["format"]
    return [{**t, "seconds": t.get("seconds") or float(d.get("duration") or 0)} for t in json.loads(d["tags"]["comment"])]


# -- the script stage -------------------------------------------------------------------
def faults(d: dict, used: list[str]) -> list[str]:
    from .writer import UNFIT, alike
    bad, title, lines = [], str(d.get("title") or "").strip(), [x for x in d.get("lines") or [] if isinstance(x, dict)]
    if not 4 <= len(title) <= 60 or re.search(r"[<>]", title):
        bad.append("the title must have 4 to 50 characters, without < or >")
    if t := next((u for u in used if alike(title, u)), None):
        bad.append(f"\"{title}\" is too close to \"{t}\", which was used already")
    if not 12 <= len(lines) <= 18:
        bad.append(f"it has {len(lines)} lines, it must have 14 to 16")
    for n, x in enumerate(lines, 1):
        s = str(x.get("sing") or "").strip()
        if not 2 <= len(s.split()) <= 9 or re.search(r"[A-Za-z0-9\u0966-\u096f\[\](){}<>#*]", s) or not re.search(r"[\u0900-\u097f]", s):
            bad.append(f"line {n}: 4 to 7 Hindi words in Devanagari, nothing else: \"{s[:60]}\"")
        if len(str(x.get("see") or "").split()) < 5:
            bad.append(f"line {n}: say what is seen")
    if not str(d.get("music") or "").strip() or not str(d.get("caption") or "").strip():
        bad.append("music or caption is missing")
    if m := UNFIT.search(json.dumps(d, ensure_ascii=False)):
        bad.append(f"\"{m[0]}\" is not fit for this channel")
    return bad[:8]


def folder(cfg) -> Path:
    base = str(cfg.get("paths.jobs") or "") or str(Path.home() / "Documents" / "Jan")
    return Path(base) / "Songs"


def waiting(cfg, stories: list[dict]) -> Path | None:
    """The oldest song the owner put in that has no film yet."""
    d = folder(cfg)
    d.mkdir(parents=True, exist_ok=True)
    had = {(s.get("song") or {}).get("file") for s in stories}
    return min((p for p in d.iterdir() if p.suffix.lower() in KINDS and str(p) not in had), key=lambda p: p.stat().st_mtime, default=None)


def seek(cfg, want: dict) -> Path | None:
    """The named song among the owner's own files. It is copied to the Songs folder; nothing is fetched from the web."""
    words = [w for w in re.findall(r"\w+", want["name"].lower()) if w not in ("the", "a", "an")] or [want["name"].lower()]
    fits = lambda p: p.suffix.lower() in KINDS and all(re.search(rf"\b{re.escape(w)}\b", re.sub(r"_", " ", p.stem.lower())) for w in words)
    by = [w for w in re.findall(r"\w+", want.get("by", "").lower()) if len(w) > 2]
    d = folder(cfg)
    d.mkdir(parents=True, exist_ok=True)
    order = lambda p: (-sum(w in p.stem.lower() for w in by), len(p.stem))
    if got := sorted(filter(fits, d.iterdir()), key=order):
        return got[0]
    got = []
    for root in ("Music", "Downloads", "Desktop", "Documents", "OneDrive"):
        if (r := Path.home() / root).is_dir():
            got += [p for depth in ("*", "*/*", "*/*/*") for p in r.glob(depth) if fits(p) and p.is_file()]
    if not got:
        return None
    f = min(got, key=order)
    return Path(shutil.copy2(f, d / f.name))


async def write(a, c: dict, wish: str = "") -> dict:
    """The next song and its story."""
    from . import writer
    want = wanted(wish)
    if want.get("name"):                               # a song by name: that one or none, never another in its place
        f = await asyncio.to_thread(seek, a.cfg, want)
        if f is None:
            raise RuntimeError(f"I have no file of \"{want['name']}\" on this PC. Put the song (mp3 or m4a, one you bought or may use) into Documents, Jan, Songs, then ask me again")
        return await given(a, f, want, wish)
    if f := waiting(a.cfg, c["stories"]):
        return await given(a, f, want, wish)
    ask, why = BRIEF.format(used="; ".join(c["used"][-60:]) or "nothing yet", wish=f"The owner wishes: {wish}" if wish else ""), ""
    for _ in range(6):
        try:
            d = parse_json(await writer._say(a, ask + why))
        except (ValueError, TypeError) as e:
            why = f"\n\nYour last answer was no usable JSON ({str(e)[:80]})."
            continue
        bad = faults(d, c["used"]) if isinstance(d, dict) else ["send one JSON object"]
        if not bad:
            lines = [{"say": re.sub(r"\s+", " ", x["sing"]).strip(), "see": str(x["see"]), "part": str(x.get("part") or "")} for x in d["lines"]]
            return story(d, lines, {"mine": True, "music": str(d["music"]), "bpm": max(70, min(140, int(float(d.get("bpm") or 100))))})
        why = f"\n\nYour last version:\n{json.dumps(d, ensure_ascii=False)[:9000]}\n\nCorrect this and send the whole JSON again:\n- " + "\n- ".join(bad)
    raise RuntimeError("no song came out right")


def story(d: dict, lines: list[dict], song: dict) -> dict:
    return {"title": str(d["title"]).strip()[:60], "look": str(d.get("look") or ""), "people": [p for p in d.get("people") or [] if isinstance(p, dict)], "song": song,
            "parts": [{"title": str(d["title"]).strip()[:60], "sentences": lines, "caption": str(d.get("caption") or d["title"]), "tags": [t for t in (re.sub(r"\W", "", str(t)) for t in d.get("tags") or []) if t][:8]}]}


async def given(a, f: Path, want: dict | None = None, wish: str = "") -> dict:
    """A song of the owner's: heard first, then Jan invents the pictures."""
    from . import writer
    words, whole = await listen(a, f)
    if len(words) < 12:
        raise RuntimeError(f"I hear hardly any words in \"{f.name}\", so there is nothing to put into the pictures")
    want = want or {}
    if want.get("climax") or want.get("seconds"):
        begin, end = climax(words, whole, float(want.get("seconds") or LOW), await asyncio.to_thread(loud, f))
    else:
        begin, end = window(words, whole)
    rows = group([w for w in words if w[1] >= begin and w[2] <= end])
    name, mine = re.sub(r"\s*\((?:mine|free)\)", "", f.stem, flags=re.I), bool(re.search(r"\((?:mine|free)\)", f.stem, re.I))
    ask = PICTURES.format(seconds=end - begin, name=name, count=len(rows), wish=f"The owner says: {wish[:600]}" if wish else "", lines="\n".join(f"{n}. " + " ".join(w[0] for w in r) for n, r in enumerate(rows, 1)))
    for _ in range(4):
        try:
            d = parse_json(await writer._say(a, ask))
            if len(d["lines"]) == len(rows) and str(d.get("title") or "").strip():
                break
        except (ValueError, TypeError, KeyError):
            continue
    else:
        raise RuntimeError("no story for this song came out right")
    lines = []
    for r, x in zip(rows, d["lines"], strict=True):
        key = max(r, key=lambda w: near(bare(w[0]), bare(str(x.get("word") or ""))))
        lines.append({"say": " ".join(w[0] for w in r), "see": str(x.get("see") or ""), "words": [[w[0], round(w[1] - begin, 2), round(w[2] - begin, 2)] for w in r], "key": r.index(key)})
    return story(d, lines, {"mine": mine, "file": str(f), "name": name, "begin": round(begin, 2), "end": round(end, 2)})


# -- the voice stage --------------------------------------------------------------------
def lyrics(lines: list[dict]) -> str:
    out, now = [], None
    for x in lines:
        if x.get("part") and x["part"] != now:
            now = x["part"]
            out.append(("\n" if out else "") + f"[{now.title()}]")
        out.append(x["say"])
    return "\n".join(out)


async def sing(a, story_: dict, part: dict, to: Path) -> None:
    """voice/voice.wav is the song, words.json has the lines and words with their times, letters.json every word out of blocks."""
    from .shorts import Studio
    song, lines, to = story_["song"], part["sentences"], to / "voice"
    to.mkdir(parents=True, exist_ok=True)
    if song.get("file"):
        src, track, begin, end = Path(song["file"]), 0, song["begin"], song["end"]
        if not src.is_file():
            raise RuntimeError(f"the song is not there any more: {src.name}")
        words = [{"line": n, "word": w[0], "start": w[1], "end": w[2], "key": k == x["key"]} for n, x in enumerate(lines) for k, w in enumerate(x["words"])]
        sure = 1.0
    else:
        text, said, best = lyrics(lines), [x["say"] for x in lines], None
        for turn in range(2):
            t = int(time.time()) % 100000
            film, takes = await away(a, {"caption": song["music"], "lang": "hi", "bpm": song["bpm"], "seconds": HIGH + 8, "takes": [{"lyrics": text, "seed": t + n} for n in range(5)]})
            for n, take in enumerate(takes):
                got = match(said, take["words"])
                if got[1] and (best is None or got[0] > best[0]):
                    best = (*got, film, n, take["seconds"])
            if best and best[0] >= SURE:
                break
        if best is None or best[0] < SURE:
            raise RuntimeError(f"the song was not sung clearly enough ({(best[0] if best else 0) * 100:.0f} percent of the words could be heard)")
        sure, words, src, track, whole = best
        gone = unsung(words, whole)
        if gone:                                           # left out by the singer: then they are not in the film either
            keep = [n for n in range(len(lines)) if n not in gone]
            words = [{**w, "line": keep.index(w["line"])} for w in words if w["line"] in keep]
            lines[:] = [lines[n] for n in keep]
        begin = max(0.0, words[0]["start"] - .6)           # no long prelude: the film begins with the song
        end = min(whole, max(words[-1]["end"] + 1.6, begin + LOW), begin + HIGH + 8)
        for w in words:
            w["start"], w["end"] = w["start"] - begin, w["end"] - begin
    long = end - begin
    Studio._run(["ffmpeg", "-v", "error", "-y", "-ss", f"{begin:.3f}", "-t", f"{long:.3f}", "-i", str(src), "-map", f"0:a:{track}", "-af", f"loudnorm=I=-14:TP=-1.5:LRA=11,afade=t=in:d=0.05,afade=t=out:st={long - .8:.3f}:d=0.8", "-ac", "2", "-ar", "48000", "-c:a", "pcm_s16le", str(to / "voice.wav")], 180)
    with wave.open(str(to / "voice.wav")) as w:
        seconds = w.getnframes() / w.getframerate()
    if not song.get("file"):
        shutil.rmtree(src.parent, ignore_errors=True)
    (to / "letters.json").write_text(json.dumps({"words": await asyncio.to_thread(blocks, words, bool(song.get("mine")))}, ensure_ascii=False), "utf-8")
    rows = []
    for n, x in enumerate(lines):
        mine = [w for w in words if w["line"] == n]
        rows.append({"text": x["say"], "start": round(mine[0]["start"], 3), "end": round(mine[-1]["end"], 3)})
    (to / "words.json").write_text(json.dumps({"seconds": round(seconds, 3), "song": True, "understood": round(sure, 2), "sentences": rows, "words": [{"word": w["word"], "start": round(w["start"], 3), "end": round(w["end"], 3)} for w in words]}, indent=1, ensure_ascii=False), "utf-8")


def blocks(words: list[dict], every: bool) -> list[dict]:
    """The words that stand in the pictures. Of a song that belongs to others only one of each line, never its whole text."""
    from .letters import grid
    out, seen = [], {}
    for w in words:
        if not every and not w.get("key"):
            continue
        text = re.sub(r"[^\w\u0900-\u097f' -]", "", w["word"]).strip()
        if text and text not in seen:
            seen[text] = grid(text)
        if text and seen[text]:
            out.append({"word": text, "line": w["line"] + 1, "start": round(w["start"], 3), "end": round(w["end"], 3), "rows": seen[text]})
    return out


def same_sound(film: Path, song: Path) -> str:
    """Is the song in the film, from the first picture on? '' or what is wrong. Loudness over time is compared, so effects over it do no harm."""
    import numpy as np

    from .shorts import Studio
    curves = []
    for f in (film, song):
        out = f.with_name(f.stem + ".check.wav") if f is song else song.with_name("film.check.wav")
        Studio._run(["ffmpeg", "-v", "error", "-y", "-i", str(f), "-ac", "1", "-ar", "8000", "-c:a", "pcm_s16le", str(out)], 120)
        if not out.is_file():
            return "its sound cannot be read"
        with wave.open(str(out)) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768
        out.unlink(missing_ok=True)
        n = len(x) // 200
        curves.append(np.log10(np.sqrt((x[:n * 200].reshape(n, 200) ** 2).mean(1)) + 1e-3))      # 40 values a second
    n = min(map(len, curves)) - 40
    if n < 200:
        return "its sound is far too short"
    a, b = curves
    score = {}
    for k in range(-20, 21):
        x, y = a[20 + k:20 + k + n], b[20:20 + n]
        score[k] = float(np.corrcoef(x, y)[0, 1]) if x.std() > 1e-4 and y.std() > 1e-4 else 0.0
    k = max(score, key=score.get)
    if score[k] < .6:
        return "the song is missing or drowned; voice/voice.wav must be the sound of the film, from the first picture on"
    return f"the song is {abs(k) / 40:.2f} s too {'late' if k > 0 else 'early'}; voice/voice.wav must start with the first picture" if abs(k) > 5 else ""
