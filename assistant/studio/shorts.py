"""The daily shorts: for each channel script -> voice -> film -> check -> post, one film after another, behind the talk.

Everything is a file in the film's folder, and each stage is skipped when its result is there. So a restart, a crash or
an empty battery costs the stage it was in and nothing more. A film is never posted twice: before posting that is written
down first, and where it is unclear whether a post went out, a person looks.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import statistics
import subprocess
import time
from datetime import date
from pathlib import Path

from ..brain.jobs import parse_json
from ..caps import filmjoin, filmwatch
from ..kernel.jsonstate import load, save
from . import briefs, learn, songs, writer
from .buffer import Buffer, Refused, boxes
from .insta import Insta
from .youtube import Tube

STAGES = ["script", "voice", "plan", "film", "check", "post"]
USUAL = {"script": 240, "voice": 60, "plan": 150, "film": 80 * 60, "check": 90, "post": 150}        # seconds, until the real times are known
SUNG = {"script": "Writing the song", "voice": "Singing the song on a free computer"}
SAYS = {"script": "Writing the script", "voice": "Recording the voice", "plan": "Planning every shot", "film": "Making the video", "check": "Checking the video", "post": "Posting"}
CHANNELS = {
    "town": {"name": "In this town", "about": "Roblox-like town stories", "style": "town", "voice": "fenrir", "speed": 1.0, "wpm": 225, "fixed": 0},
    "explainer": {"name": "Small explainers", "about": "small questions, drawn in the Rick's style", "style": "explainer", "voice": "sarah", "speed": 1.0, "wpm": 220, "fixed": 0},        # fixed: a length in seconds the owner wants; 0: the script decides
    "song": {"name": "Song films", "about": "a song as one travelling 3D picture, its words out of blocks", "style": "song", "voice": "singer", "speed": 1.0, "wpm": 0, "fixed": 0},
}
NOWIN = 0x08000000 | 0x4000
DAY, LATER = 86400, 90 * 60                            # Buffer's free plan: one Short for a channel in any 24 hours, not one a day. A Short may go out this much after its time to keep that
OWN = ("instagram", "youtube")                         # `via` of accounts that Jan reaches without Buffer


class Held(Exception):
    """The film is finished, but a person must look at it before it goes out."""


class Stopped(Exception):
    """The owner ended it."""


def slug(t: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^\w -]+", "", t)).strip()[:60] or "Short"


class Studio:
    def __init__(self, a):
        self.a, state = a, Path(str(a.cfg.get("paths.logs"))).parent / "state"
        self.path = state / "studio.json"
        self.d = load(self.path, {}) or {}
        self.d.setdefault("channels", {})
        for key, c in CHANNELS.items():
            self.d["channels"][key] = {**c, "stories": [], "used": [], "accounts": {}, **self.d["channels"].get(key, {})}
        for c in self.d["channels"].values():
            if c.get("rules_of", 1) < 2:                   # written before a reel had to last a minute, and nothing of it is out
                c["rules_of"] = 2
                for s in c["stories"]:
                    if all(p.get("state", "new") in ("new", "making") for p in s["parts"]):
                        for p in s["parts"]:
                            p["state"] = "dropped"
        for key, c in self.d["channels"].items():
            if c.get("voice_of", 1) < 2 and key in CHANNELS:      # the livelier narrators, unless the owner had chosen another one
                c["voice_of"] = 2
                if c["voice"] in ("michael", "adam"):
                    c.update({k: CHANNELS[key][k] for k in ("voice", "speed", "wpm")})
        self.d.setdefault("times", {})
        self.seen, self._asking = {"at": 0, "accounts": [], "error": ""}, None      # what Buffer said last
        self.now: dict | None = None                       # the film being made: for the window
        self.halt = False
        self._job = None
        self.busy, self.posting = asyncio.Lock(), asyncio.Lock()      # one film at a time, one posting at a time

    def keep(self) -> None:
        save(self.path, self.d)

    @property
    def root(self) -> Path:
        base = str(self.a.cfg.get("paths.jobs") or "") or str(Path.home() / "Documents" / "Jan")
        return Path(base) / "Shorts"

    def configure(self, key: str, wish=None, voice: str = "", seconds: int | None = None) -> None:
        c = self.d["channels"][key]
        if wish is not None:
            c["wish"] = str(wish).strip()[:600]
        if voice in ("fenrir", "sarah", "eric", "puck", "heart", "michael", "adam", "george", "emma"):
            c["voice"] = voice
        if seconds is not None:
            c["fixed"] = max(15, min(90, int(seconds))) if int(seconds) > 0 else 0
        self.keep()

    # -- how long ------------------------------------------------------------
    def usual(self, key: str, stage: str) -> float:
        real = (self.d["times"].get(f"{key}.{stage}") or [])[-7:]
        return statistics.median(real) if real else 900 if (key, stage) == ("song", "voice") else USUAL[stage]

    def left(self) -> dict:
        """The film being made, for the window: {stage, says, done, total, left (seconds), percent}."""
        n = self.now
        if not n:
            return {}
        key, stage = n["channel"], n["stage"]
        gone, usual = time.time() - n["at"], self.usual(key, stage)
        rest, out = max(usual - gone, usual * .08, 20), {"says": SUNG.get(stage, SAYS[stage]) if key == "song" else SAYS[stage], "done": 0, "total": 0}
        if stage == "film" and self._job is not None:
            p = filmwatch.progress(Path(n["folder"]), n["at"], n.get("seconds", 0))
            out.update(says=p["step"], done=p["done"], total=p["total"], maker=getattr(self._job, "maker", ""))
            if p["left"]:
                rest = p["left"] + 240                     # sound, putting together and the last look come after the pictures
        after = sum(self.usual(key, s) for s in STAGES[STAGES.index(stage) + 1:])
        before = sum(self.usual(key, s) for s in STAGES[:STAGES.index(stage)])
        whole = before + gone + rest + after
        return {**out, "left": round(rest + after), "percent": min(99, round((before + gone) / whole * 100))}

    def daily(self) -> list[str]:
        """The channels of a task that names none. Song films are only made when they are asked for."""
        return [k for k in self.d["channels"] if k != "song"]

    def whole(self, key: str) -> float:
        return sum(self.usual(key, s) for s in STAGES)

    # -- what comes next -----------------------------------------------------
    def next_part(self, key: str) -> dict | None:
        """The first part that is written and not finished."""
        for s in self.d["channels"][key]["stories"]:
            for i, p in enumerate(s["parts"]):
                if p.get("state", "new") in ("new", "making"):
                    return {"story": s, "part": p, "n": i + 1, "of": len(s["parts"])}
        return None

    def stock(self, key: str, but=()) -> list[dict]:
        """Films made ahead and not handed out yet, the oldest first, as a run writes them down."""
        return [{"id": p["id"], "title": p.get("title_full", s["title"]), "channel": key, "film": str(f), "posts": [], "note": "made ahead", "wait": True}
                for s in self.d["channels"][key]["stories"] for p in s["parts"]
                if p.get("ahead") and p.get("state") == "ready" and p["id"] not in but and (f := Path(p.get("folder", "")) / "post" / "short.mp4").is_file()]

    def keep_ahead(self, id_: str) -> None:
        if got := self.episode(id_):
            got[2]["ahead"] = True
            self.keep()

    def episode(self, id_: str) -> tuple[str, dict, dict] | None:
        for key, c in self.d["channels"].items():
            for s in c["stories"]:
                for p in s["parts"]:
                    if p.get("id") == id_:
                        return key, s, p
        return None

    async def _script(self, key: str, wish: str) -> dict:
        got = self.next_part(key)
        if got:
            return got
        c = self.d["channels"][key]
        hint = " ".join(x for x in (c.get("wish", ""), wish) if x) + learn.advice(c)
        story = await songs.write(self.a, c, hint) if c["style"] == "song" else await writer.write(self.a, c["style"], int(c["fixed"]), int(c["wpm"]), c["used"], hint)
        story["made"] = time.strftime("%Y-%m-%d")
        for i, p in enumerate(story["parts"], 1):
            p.update(state="new", tried=c.get("trying", ""), id=f"{key}-{time.strftime('%y%m%d%H%M%S')}-{len(c['used'])}-{i}")
        c["stories"].append(story)
        c["used"].append(story["title"])
        c["stories"] = c["stories"][-120:]
        self.keep()
        return self.next_part(key)

    # -- one film --------------------------------------------------------------
    def _stage(self, stage: str) -> None:
        if self.halt:
            raise Stopped()
        if self.now["stage"] != stage or not self.now.get("at"):
            self.now.update(stage=stage, at=time.time())

    def _took(self, key: str, stage: str) -> None:
        gone = time.time() - self.now["at"]
        self.d["times"][f"{key}.{stage}"] = [*(self.d["times"].get(f"{key}.{stage}") or []), round(gone)][-20:]

    async def make(self, key: str, wish: str = "", publish: bool = True, tell=None) -> dict:
        """One short of a channel, from nothing to posted. Returns what the schedule writes down."""
        c = self.d["channels"][key]
        self.halt = False
        self.now = {"channel": key, "title": "", "stage": "script", "at": time.time(), "began": time.time(), "folder": ""}
        try:
            self._stage("script")
            fresh = self.next_part(key) is None
            with contextlib.suppress(Exception):           # what the last films taught; never a reason to make none
                await self.insta_renew()
                await learn.collect(self)
                if fresh:
                    await learn.study(self.a.cfg, self, key)
            got = await self._script(key, wish)
            if fresh:
                self._took(key, "script")
            story, part = got["story"], got["part"]
            title = story["title"] + (f" (part {got['n']} of {got['of']})" if got["of"] > 1 else "")
            folder = Path(part.get("folder") or self.root / c["name"] / f"{time.strftime('%Y-%m-%d')} {slug(title)}")
            folder.mkdir(parents=True, exist_ok=True)
            part.update(state="making", folder=str(folder), title_full=title)
            self.keep()
            self.now.update(title=title, folder=str(folder), id=part["id"])
            (folder / "script.json").write_text(json.dumps({"title": title, "look": story.get("look"), "people": story.get("people"), "part": got["n"], "of": got["of"], "sentences": part["sentences"],
                                                            "story_so_far": [" ".join(s["say"] for s in p["sentences"]) for p in story["parts"][:got["n"] - 1]]}, indent=1, ensure_ascii=False), "utf-8")
            if tell:
                await tell(f"I'm making \"{title}\" for {c['name']} now.")

            self._stage("voice")
            if not (folder / "voice" / "words.json").is_file():
                await (songs.sing(self.a, story, part, folder) if c["style"] == "song" else asyncio.to_thread(self._voice, c, part, folder))
                self._took(key, "voice")
            seconds = json.loads((folder / "voice" / "words.json").read_text("utf-8"))["seconds"]
            self.now["seconds"] = part["seconds"] = seconds
            self._stage("plan")
            if not (folder / "PLAN.md").is_file():
                await self._plan(c, story, part, got, folder, seconds)
                self._took(key, "plan")

            part["tries"] = part.get("tries", 0) + 1
            try:
                film = await self._film(key, c, story, part, got, folder, seconds)
            except Held as e:
                part["state"] = "ready"
                return {"id": part["id"], "title": title, "channel": key, "film": str(folder / "post" / "short.mp4"), "posts": [], "note": str(e)}
            except Exception:
                if part["tries"] >= 3:                     # do not try the same one for ever
                    part["state"] = "failed"
                raise
            self._stage("post")
            out = {"id": part["id"], "title": title, "channel": key, "film": str(film), "posts": [], "note": "", "wait": not publish}
            if publish:
                out.update(await self.publish(part["id"]))
                self._took(key, "post")
            else:
                part["state"], out["note"] = "ready", "made, not posted"
            return out
        finally:
            self.keep()
            self.now, self._job = None, None

    @staticmethod
    def _voice(c: dict, part: dict, folder: Path) -> None:
        from .voice import Narrator
        from .writer import SHORT
        lines = [s["say"] for s in part["sentences"]]
        n = Narrator(c["voice"], float(c.get("speed", 1)))
        got = n.make(lines, folder / "voice", pause=.16)
        want = float(c["wpm"])
        if abs(got["wpm"] - want) / want > .1:            # another try at the pace this kind of short has
            n.speed = min(1.45, max(.9, n.speed * want / got["wpm"]))
            got = n.make(lines, folder / "voice", pause=.16)
        if not c.get("fixed") and got["seconds"] < SHORT + .3:      # at least a minute, always
            n.speed = max(.85, n.speed * got["seconds"] / (SHORT + 1.5))
            got = n.make(lines, folder / "voice", pause=.16)
        if got["worst"] < .75:
            (folder / "voice" / "words.json").unlink(missing_ok=True)
            raise RuntimeError("one sentence of the voice could not be understood")

    async def _plan(self, c: dict, story: dict, part: dict, got: dict, folder: Path, seconds: float) -> None:
        """Jan directs. The builder gets every shot with its exact times."""
        from . import director
        told = json.loads((folder / "voice" / "words.json").read_text("utf-8"))["sentences"]
        lines = [{"text": s["say"], "see": s.get("see", ""), "start": t["start"], "end": t["end"]} for s, t in zip(part["sentences"], told, strict=True)]
        what = f"\"{story['title']}\". {story.get('look', '')}\nPeople: " + "; ".join(f"{p.get('name')}: {p.get('looks')}" for p in story.get("people") or [])
        if got["n"] > 1:
            what += "\nEarlier parts told: " + " ".join(s["say"] for p in story["parts"][:got["n"] - 1] for s in p["sentences"])
        kit = self.root / c["name"] / "kit" / "README.md"
        if kit.is_file():
            what += "\nBuilt already for this channel, use it again where it fits:\n" + kit.read_text("utf-8", errors="replace")[:4000]
        what += learn.advice(c)
        if c["style"] == "song":
            await director.plan(self.a.cfg, folder, what, seconds, briefs.SONG_SHAPE, briefs.SONG_PLAN, lines, .75 if self.a.runner.cloud.helpers() else 0, "blender")
            return
        await director.plan(self.a.cfg, folder, what, seconds, "a vertical reel for a phone, not a cinema film: caught in the first second, something new every few seconds; 9:16, 1080x1920; captions stand at 68 percent of the height, so faces and the main thing stay above that", briefs.STYLES[c["style"]], lines,
                            .75 if self.a.runner.cloud.helpers() else 0, "blender" if c["style"] == "town" else "hyperframes")

    async def _film(self, key, c, story, part, got, folder: Path, seconds: float) -> Path:
        name = slug(self.now["title"])
        final, ready = folder / f"{name}.mp4", folder / "post" / "short.mp4"
        kit, ok = self.root / c["name"] / "kit", folder / "checked.json"
        if ready.is_file() and ok.is_file():
            return ready
        why = ""
        for turn in range(3):
            self._stage("film")
            if why or not final.is_file():
                if kit.is_dir() and not (folder / "kit").exists():
                    await asyncio.to_thread(shutil.copytree, kit, folder / "kit")
                from . import director
                text = (briefs.SONG_HEAD if c["style"] == "song" else briefs.HEAD).format(plan=director.BUILD.format(where="this folder"), seconds=seconds, name=name, minutes=70, render=30, style=briefs.STYLES[c["style"]],
                                          kit="- kit/ holds the people, places and scripts of earlier films of this channel: use them again, that saves most of the work." if (folder / "kit").is_dir() else "- There is no kit yet: this is the first film of the channel.",
                                          part=f"- This is part {got['n']} of {got['of']}; show \"Part {got['n']}\" small at the top for the first two seconds.\n" if got["of"] > 1 else "")
                if why:
                    text += briefs.REPAIR.format(name=name, why=why, minutes=30)
                await self._maker(text, folder)
                made = [p for p in folder.glob("*.mp4") if p.stat().st_size > 50_000]
                if not made and self._job is not None and self._job.status != "done":
                    raise RuntimeError(f"the video was not finished: {self._job.result[:300]}")
                if made and not final.is_file():
                    shutil.copyfile(max(made, key=lambda p: p.stat().st_mtime), final)
                self._took(key, "film") if not why else None
            self._stage("check")
            try:
                why = await self.check(final, folder, seconds, story["title"] + (briefs.SONG_EYES if c["style"] == "song" else ""))
            except Held:
                await asyncio.to_thread(self._for_posting, final, ready)
                raise
            if not why and turn == 0 and c["style"] == "song":       # corrected once; a good film is not thrown away for its rhythm
                from . import motion
                with contextlib.suppress(Exception):
                    why = await asyncio.to_thread(motion.rhythm, final)
            if not why:
                await asyncio.to_thread(self._for_posting, final, ready)
                save(ok, {"at": time.time()})
                if self._others(story):
                    await asyncio.to_thread(self._mute, ready)
                self._took(key, "check")
                part["better"] = await learn.look_back(self._eyes, folder / "sheet.jpg", story["title"])
                if (folder / "kit").is_dir():
                    await asyncio.to_thread(self._keep_kit, folder / "kit", kit)
                return ready
        raise RuntimeError(f"the video did not pass the check: {why}")

    async def _maker(self, text: str, folder: Path) -> None:
        run = self.a.runner
        while any(j.agent == "claude-video" and j.status in ("starting", "running") for j in run.jobs.values()):       # the owner's own video goes first
            if self.halt:
                raise Stopped()
            await asyncio.sleep(5)
        self.now["at"] = time.time()
        self._job = job = await run.launch("claude-video", text, str(folder))
        try:
            while job.status in ("starting", "running"):
                await asyncio.sleep(1)
                if self.halt and not job.stop:
                    await run.stop(job.id)
        except asyncio.CancelledError:
            await run.stop(job.id)
            raise
        if self.halt or job.status == "killed":
            raise Stopped()

    async def check(self, film: Path, folder: Path, seconds: float, story: str) -> str:
        """'' when it may go out, else what is wrong with it."""
        if not film.is_file():
            return "there is no finished MP4"
        from ..tools.builtin.videopack import find_ffmpeg
        await asyncio.to_thread(find_ffmpeg)               # ffprobe may be installed and still not on the path
        try:
            p = await asyncio.to_thread(filmjoin.probe, film)
        except Exception as e:                             # noqa: BLE001
            return f"the MP4 cannot be read ({str(e)[:120]})"
        if abs(p["width"] / p["height"] - 9 / 16) > .01 or p["width"] < 720:
            return f"it is {p['width']}x{p['height']}, not 1080x1920"
        if abs(p["seconds"] - seconds) > 1.2:
            return f"it lasts {p['seconds']:.1f} s, the voice {seconds:.1f} s"
        if not p["sound"]:
            return "it has no sound; the narration is voice/voice.wav"
        bad = await asyncio.to_thread(self._listen, film, folder)
        if bad:
            return bad
        got = await asyncio.to_thread(self._run, ["ffmpeg", "-hide_banner", "-i", str(film), "-vf", "scale=270:-2,blackdetect=d=0.6:pix_th=0.06,freezedetect=n=0.0006:d=3.5", "-an", "-f", "null", "-"], 240)
        if m := re.search(r"black_start:([\d.]+) black_end:([\d.]+)", got):
            return f"the picture is black from {float(m[1]):.1f} to {float(m[2]):.1f} s"
        if m := re.search(r"freeze_start: ([\d.]+)", got):
            return f"the picture stands still for more than 3 s from {float(m[1]):.1f} s"
        sheet = folder / "sheet.jpg"
        await asyncio.to_thread(self._run, ["ffmpeg", "-v", "error", "-y", "-i", str(film), "-vf", f"fps={12 / max(1, p['seconds']):.4f},scale=270:-2,tile=6x2", "-frames:v", "1", "-q:v", "3", str(sheet)], 120)
        return await self._see(sheet, story) if sheet.is_file() else "its pictures cannot be read"

    @staticmethod
    def _run(cmd: list[str], wait: int) -> str:
        from ..kernel.procs import resolve
        from ..tools.builtin.videopack import find_ffmpeg
        find_ffmpeg()
        got = subprocess.run([resolve(cmd[0]) or cmd[0], *cmd[1:]], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait, stdin=subprocess.DEVNULL, creationflags=NOWIN)
        return got.stdout + got.stderr

    def _listen(self, film: Path, folder: Path) -> str:
        """Is the narration really in the film, and can it be understood over the music?"""
        if json.loads((folder / "voice" / "words.json").read_text("utf-8")).get("song"):
            return songs.same_sound(film, folder / "voice" / "voice.wav")
        import wave

        import numpy as np

        from .voice import RATE, Narrator, heard_right
        tmp = folder / "voice" / "from-film.wav"
        self._run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-ac", "1", "-ar", str(RATE), "-c:a", "pcm_s16le", str(tmp)], 120)
        if not tmp.is_file():
            return "its sound cannot be read"
        with wave.open(str(tmp)) as f:
            x = np.frombuffer(f.readframes(f.getnframes()), "<i2").astype(np.float32) / 32768
        tmp.unlink(missing_ok=True)
        said = json.loads((folder / "voice" / "words.json").read_text("utf-8"))["sentences"]
        ear, low = Narrator.__new__(Narrator), []
        ear.ear = None
        for s in said:
            got, *_ = ear.listen(x[max(0, int((s["start"] - .15) * RATE)):int((s["end"] + .15) * RATE)])
            if heard_right(s["text"], got) < .7:
                low.append(s)
        if len(low) > max(1, len(said) * .2):
            return f"the narration is missing, shifted or too quiet, for example \"{low[0]['text'][:80]}\" at {low[0]['start']:.0f} s; voice/voice.wav must run from the first picture, clearly over the music"
        return ""

    async def _see(self, sheet: Path, story: str) -> str:
        """A model that sees looks at twelve pictures. Without an answer nothing is published by itself."""
        import base64
        import io
        import secrets

        from PIL import Image, ImageDraw, ImageFont

        code = str(secrets.randbelow(9000) + 1000)         # read back by the model: proof that it saw the pictures and did not guess
        with Image.open(sheet) as im:
            page = Image.new("RGB", (im.width, im.height + 60), "white")
            page.paste(im, (0, 60))
        ImageDraw.Draw(page).text((20, 6), f"CODE {code}", fill="black", font=ImageFont.load_default(44))
        buf = io.BytesIO()
        page.save(buf, "PNG")
        shot = base64.b64encode(buf.getvalue()).decode()
        for turn in range(4):
            try:
                d = parse_json(await self._ask_eyes(briefs.LOOK.format(story=story), shot, turn < 2))
                if str(d.get("code")) != code:
                    raise ValueError("it did not see the pictures")
                return "" if d.get("fit") is True else f"seen in the pictures: {str(d.get('why'))[:300]}"
            except Exception:                              # noqa: BLE001
                await asyncio.sleep(20)
        raise Held("finished, but no model could look it over, so it waits for you to look and press Post")

    async def _ask_eyes(self, text: str, shot: str, strong: bool = True) -> str:
        """The model that plans the films also judges them; the small free ones overlook a head beside its body."""
        from ..brain.providers import Message, build
        who = next((m for m in self.a.cfg.get("videos.planners") or [] if m != "claude"), "")
        if strong and who:
            with contextlib.suppress(Exception):
                got = await asyncio.wait_for(build("custom", str(who), base_url=str(self.a.cfg.get("brain.base_url", ""))).complete([Message(role="user", content=text, images=[shot])], None, max_tokens=3000), 100)
                if (got[0] or "").strip():
                    return got[0]
        out = ""
        async for ch in self.a.router.stream([Message(role="user", content=text, images=[shot])], None, temperature=.1, max_tokens=1500):
            out += ch.text or ""
        return out

    async def _eyes(self, text: str, picture: Path) -> str:
        import base64
        return await self._ask_eyes(text, base64.b64encode(picture.read_bytes()).decode())

    def _for_posting(self, film: Path, out: Path) -> None:
        """A copy the networks like: loudness -14, under 95 MB. And a small one for Telegram."""
        out.parent.mkdir(exist_ok=True)
        for to, rate in ((out, "11M"), (out.with_name("small.mp4"), "4500k")):
            self._run(["ffmpeg", "-v", "error", "-y", "-i", str(film), "-vf", "scale=1080:1920:flags=lanczos", "-r", "60", *(["-c:v", "h264_nvenc", "-preset", "p5"] if to == out else ["-c:v", "h264_nvenc", "-preset", "p4"]), "-b:v", rate, "-maxrate", rate,
                       "-bufsize", "20M", "-pix_fmt", "yuv420p", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-ar", "48000", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(to)], 400)
            if not to.is_file() or to.stat().st_size < 50_000:
                raise RuntimeError("the reel could not be prepared for posting")

    @staticmethod
    def _keep_kit(new: Path, kit: Path) -> None:
        size = sum(p.stat().st_size for p in new.rglob("*") if p.is_file())
        if 0 < size < 200 * 1024 * 1024:
            spare = kit.with_name("kit-new")
            shutil.rmtree(spare, ignore_errors=True)
            shutil.copytree(new, spare)
            old = kit.with_name("kit-before")
            shutil.rmtree(old, ignore_errors=True)
            if kit.exists():
                kit.rename(old)
            spare.rename(kit)

    # -- posting -----------------------------------------------------------------
    @staticmethod
    def _others(story: dict) -> bool:
        """Its song belongs to somebody else: Jan does not publish that sound."""
        return story.get("song", {}).get("mine") is False

    @staticmethod
    def _by_hand(story: dict, part: dict) -> str:
        s = story["song"]
        return (f"ready for you to post: \"{s['name']}\" belongs to its singer, so add it in the Instagram app, where it is licensed. New reel, choose post/without-song.mp4 from {part.get('folder', 'its folder')}, "
                f"Audio, search \"{s['name']}\", and let it begin at {int(s['begin'] // 60)}:{s['begin'] % 60:04.1f}")

    def _mute(self, ready: Path) -> None:
        self._run(["ffmpeg", "-v", "error", "-y", "-i", str(ready), "-an", "-c:v", "copy", "-movflags", "+faststart", str(ready.with_name("without-song.mp4"))], 120)

    @staticmethod
    def _net(p: dict):
        """Who to ask about a post."""
        return Tube(p.get("box", "")) if p.get("via") == "youtube" else Buffer(box=p.get("box", ""))

    async def publish(self, id_: str, due: float = 0, only: str = "") -> dict:
        """Post a finished film to the accounts the owner chose for its channel. Never the same one twice.
        due: hand it to Buffer now, to go out then. Accounts without Buffer are left for that time itself."""
        key, story, part = self.episode(id_) or (None, None, None)
        if key is None:
            return {"posts": [], "note": "that video is unknown"}
        part.pop("ahead", None)                            # its day has come
        c = self.d["channels"][key]
        want = {s: x for s, x in c["accounts"].items() if x and only in ("", s)}
        posts = part.setdefault("posts", {})
        if self._others(story):
            part["state"] = "ready"
            self.keep()
            return {"posts": [], "note": self._by_hand(story, part)}
        if not want:
            part["state"] = "ready"
            self.keep()
            return {"posts": [], "note": f"ready, but no {only.title() + ' ' if only else ''}account is connected for this channel yet"}
        if not (Path(part["folder"]) / "post" / "short.mp4").is_file():
            return {"posts": [], "note": "the finished reel is not there any more"}
        async with self.posting:
            info = []
            for service, acc in want.items():
                old = posts.get(service) or {}
                if old.get("id") and old.get("state") != "error" or old.get("state") == "unclear":
                    continue
                if due and acc.get("via") == "instagram":
                    continue
                if service == "youtube":                   # one a day: whole stories only, their parts one after another
                    info += await self._youtube(key, acc, story, part, due)
                else:
                    await self._send(c, service, acc, part, due)
            await self._follow(part)
        if part.get("again") and "youtube" not in posts:
            info.append("YouTube: Buffer says this channel had its Short within the last 24 hours. I try it again by myself at " + time.strftime("%H:%M", time.localtime(part["again"])))
        elif part.pop("refused", None) and "youtube" not in posts:
            info.append("YouTube: Buffer says this channel had its Short within the last 24 hours. It goes there at the next free time")
        bad = [f"{s}: {p.get('error', 'unclear')}" for s, p in posts.items() if p["state"] in ("error", "unclear")]
        out = [{"service": s, **{k: v for k, v in p.items() if k != "numbers"}} for s, p in posts.items()]
        part["state"] = "posted" if any(p.get("id") and p["state"] != "error" for p in posts.values()) and not bad else "partly" if any(p.get("id") for p in posts.values()) else "ready"
        self.keep()
        return {"posts": out, "note": "; ".join(bad + info)}

    def _free(self, c: dict, acc: dict, due: float = 0) -> float:
        """When this YouTube channel may get its next Short: at the wanted time or a little later. 0: not this time."""
        want = due or time.time()
        if acc.get("via") == "youtube":                    # its own API has no such limit
            return want
        same = {acc["id"], *(x["id"] for x in self.seen["accounts"] if x["service"] == "youtube" and x["name"] == acc["name"])}      # one channel, connected with two keys, is still one channel
        last = max((at for o in self.d["channels"].values() for i, at in o.get("tube_at", {}).items() if i in same), default=0)
        last = max(last, self._sent(same))
        at = want if want - last >= DAY - 300 else last + DAY + 180         # the same time each day is what Buffer's own schedule does as well
        return at if at - want <= LATER else 0

    def _sent(self, ids) -> float:
        """When the last Short really went out to this channel, from the posts themselves."""
        return max((y["at"] for o in self.d["channels"].values() for s in o["stories"] for p in s["parts"] if (y := (p.get("posts") or {}).get("youtube")) and y.get("acc") in ids and y["state"] == "sent"), default=0)

    def _waiting(self, c: dict) -> list[tuple[dict, dict]]:
        """What YouTube still has to get, the oldest first. A story goes there whole or not at all: none when three films wait already."""
        rows = lambda: [(s, p) for s in c["stories"] if s.get("tube") for p in s["parts"] if p.get("state") in ("ready", "posted", "partly") and not p.get("ahead") and "youtube" not in (p.get("posts") or {})]
        for s in c["stories"]:
            if "tube" not in s and any(p.get("state") in ("posted", "partly") and any(time.time() - x.get("at", 0) < 3 * DAY for x in (p.get("posts") or {}).values()) for p in s["parts"]):
                s["tube"] = len(rows()) < 3               # Instagram had it first
        return rows()

    async def _youtube(self, key: str, acc: dict, story: dict, part: dict, due: float = 0) -> list[str]:
        """The next Short for this channel. Returns what the owner should know."""
        c = self.d["channels"][key]
        (part["posts"]).pop("youtube", None)
        if "tube" not in story:
            story["tube"] = len([1 for _s, p in self._waiting(c) if p is not part]) < 3
        if not story["tube"]:
            return ["not on YouTube: there are more films than it takes, one Short in 24 hours goes there"]
        waiting = self._waiting(c)
        if part not in [p for _s, p in waiting]:
            waiting.append((story, part))
        at = self._free(c, acc, due)
        if not at:
            return ["YouTube gets it at the next free time, one Short in 24 hours goes there"]
        first = waiting[0][1]
        await self._send(c, "youtube", acc, first, at if due or at > time.time() + 60 else 0)
        if first is part:
            return [] if at - (due or time.time()) < 60 else ["YouTube gets it at " + time.strftime("%H:%M", time.localtime(at)) + ", so that 24 hours lie between two Shorts"]
        await self._follow(first)
        return [f"on YouTube \"{first.get('title_full', '')}\" went out first, this one follows"]

    async def _send(self, c: dict, service: str, acc: dict, part: dict, due: float = 0) -> None:
        film, posts = Path(part["folder"]) / "post" / "short.mp4", part.setdefault("posts", {})
        text = f"{part['caption']}\n\n" + " ".join("#" + t for t in part["tags"])
        base = {"account": acc["name"], "acc": acc["id"], "via": acc.get("via", "buffer"), "at": due or time.time(), **({"box": acc["box"]} if acc.get("box") else {})}
        try:
            if base["via"] == "instagram":
                net = Insta(acc["id"])
                box = await net.ready(film, text)
                posts[service] = {**base, "state": "unclear"}               # written down first: a crash now must not post it again later
                self.keep()
                posts[service] = {**base, "state": "sent", "id": await net.publish(box)}
                self.keep()
                with contextlib.suppress(Exception):
                    posts[service]["link"] = await net.link(posts[service]["id"])
            elif base["via"] == "youtube":
                posts[service] = {**base, "state": "unclear"}               # its answer comes only after the whole film
                self.keep()
                posts[service] = {**base, "state": "scheduled" if due else "sending", "id": await Tube(acc.get("box", "")).upload(film, part["title_full"], text, c["style"], due)}
            else:
                net = Buffer(box=acc.get("box", ""))
                asset = await net.upload(film, acc["org"])
                posts[service] = {**base, "state": "unclear"}
                self.keep()
                posts[service] = {**base, "state": "scheduled" if due else "sending", "id": await net.post({**acc, "service": service}, asset, part["title_full"], text, c["style"], due)}
                if service == "youtube":
                    posts[service]["before"] = c.setdefault("tube_at", {}).get(acc["id"], 0)
                    c["tube_at"][acc["id"]] = due or time.time()
        except Refused as e:
            posts[service] = {**base, "state": "error", "error": str(e)}
        except Exception as e:                             # noqa: BLE001 - no answer: nobody knows whether it went out
            known = (posts.get(service) or {}).get("state") == "unclear"
            posts[service] = {**base, "state": "unclear" if known else "error", "error": f"no clear answer ({type(e).__name__}); look at the account before posting again" if known else f"{type(e).__name__}: {str(e)[:200]}"}
        self.keep()

    async def _follow(self, part: dict) -> None:
        """The networks take a while to swallow a film."""
        posts = part.get("posts") or {}
        for _ in range(24):
            open_ = self._open(posts)
            if not open_:
                break
            await asyncio.sleep(10)
            await self._look_at(posts, open_)
        self._refused(part)

    @staticmethod
    def _open(posts: dict) -> list[str]:
        return [s for s, p in posts.items() if p.get("id") and p.get("via") != "instagram" and p["state"] not in ("sent", "error") and p.get("at", 0) <= time.time()]

    async def _look_at(self, posts: dict, which: list[str]) -> None:
        for s in which:
            with contextlib.suppress(Exception):
                st = await self._net(posts[s]).state(posts[s]["id"])
                posts[s].update(state=st["status"], link=st["link"], **({"error": st["error"]} if st["error"] else {}))
        self.keep()

    def _refused(self, part: dict) -> bool:
        """Buffer took the film and said no when its time had come: too early. It is tried again twice, then it waits for the next day."""
        y = (part.get("posts") or {}).get("youtube")
        if not y or y["state"] != "error" or not re.search(r"(?i)daily.{0,20}limit", y.get("error", "")):
            return False
        part["posts"].pop("youtube")
        last = y["before"] = max(y.get("before", 0), self._sent({y["acc"]}))
        for c in self.d["channels"].values():              # it did not go out, so it does not count
            if y["acc"] in c.get("tube_at", {}):
                c["tube_at"][y["acc"]] = last
        n = part["no"] = part.get("no", 0) + 1
        part["refused"] = True
        part.pop("again", None)
        if n <= 2 and time.time() - last > DAY - 1200:
            part["again"] = time.time() + (900, 3600)[n - 1]
        else:
            part["no"] = 0
        self.keep()
        return True

    async def settle(self) -> list[tuple[str, str]]:
        """Look after posts whose time has come while nobody was looking, and try the refused ones again. Returns (title, what happened)."""
        said = []
        if self.posting.locked():
            return said
        async with self.posting:
            for c in self.d["channels"].values():
                for story in c["stories"]:
                    for part in story["parts"]:
                        posts = part.get("posts") or {}
                        if late := [s for s in self._open(posts) if time.time() - posts[s]["at"] > 90]:
                            before = {s: posts[s]["state"] for s in late}
                            await self._look_at(posts, late)
                            for s in late:
                                if posts[s]["state"] == before[s]:
                                    continue
                                if posts[s]["state"] == "sent":
                                    said.append((part.get("title_full", ""), f"is out on {s.title()}: {posts[s].get('link', '')}"))
                                elif posts[s]["state"] == "error" and not (s == "youtube" and re.search(r"(?i)daily.{0,20}limit", posts[s].get("error", ""))):
                                    said.append((part.get("title_full", ""), f"did not go out on {s.title()}: {posts[s].get('error', '')}"))
                            if self._refused(part):
                                part.pop("refused", None)
                                story["tube"] = True
                                said.append((part.get("title_full", ""), "did not go out on YouTube: Buffer lets one Short through in 24 hours for each channel, and the last one was not that long ago. "
                                             + ("I try it again at " + time.strftime("%H:%M", time.localtime(part["again"])) if part.get("again") else "It goes out at the next free time, at the usual hour") + ". You don't have to do anything."))
                        if part.get("again") and time.time() - self._sent({(c["accounts"].get("youtube") or {}).get("id")}) < DAY - 1200:
                            part.pop("again")              # known to be too early
                        if 0 < part.get("again", 0) <= time.time() and "youtube" not in posts:
                            part.pop("again")
                            if (acc := c["accounts"].get("youtube")) and self._free(c, acc):
                                await self._send(c, "youtube", acc, part)
        if said:
            self.keep()
        return said

    # -- the first upload to a new account ---------------------------------------
    def connected(self, key: str, service: str) -> dict | None:
        """An account was chosen: the newest finished film goes there at once, as a test. Without one the next film does, before its time."""
        c = self.d["channels"][key]
        if (c["accounts"].get(service) or {}).get("id") in c.setdefault("tested", []):
            return None
        c["try"] = sorted({*c.get("try", []), service})
        self.keep()
        done = [p for s in c["stories"] for p in s["parts"][:1] if p.get("state") in ("ready", "posted", "partly") and not p.get("ahead") and service not in (p.get("posts") or {}) and (Path(p.get("folder", "")) / "post" / "short.mp4").is_file()]
        return done[-1] if done else None

    def early(self, key: str) -> bool:
        """The next film of this channel is the test for a new account and does not wait for its time."""
        return bool(self.d["channels"][key].get("try"))

    def waits(self, key: str, day: date) -> tuple[int, dict | None]:
        """(how many films of this channel go out that day, one that still has to go to YouTube)."""
        c = self.d["channels"][key]
        main = "instagram" if c["accounts"].get("instagram") else "youtube"
        parts = [(s, p) for s in c["stories"] for p in s["parts"]]
        n = sum(1 for _s, p in parts if (x := (p.get("posts") or {}).get(main)) and x.get("id") and x["state"] != "error" and date.fromtimestamp(x["at"]) == day)
        left = [p for _s, p in self._waiting(c) if p["state"] != "ready"] if c["accounts"].get("youtube") else []
        return n, left[0] if left else None

    async def tried(self, id_: str, due: float = 0) -> dict:
        """Publish, and note which new accounts have shown that they work."""
        got = await self.publish(id_, due)
        c = self.d["channels"][self.episode(id_)[0]]
        for service in list(c.get("try") or []):
            p = next((p for p in got["posts"] if p["service"] == service), None)
            if p and p["state"] not in ("error", "unclear"):
                c["try"].remove(service)
                c.setdefault("tested", []).append(p.get("acc") or (c["accounts"].get(service) or {}).get("id"))
        self.keep()
        return got

    # -- the owner's Instagram accounts ------------------------------------------
    async def insta_add(self, token: str) -> dict:
        from ..kernel.config import save_key
        from .insta import KEY, usable
        if not usable(token):
            raise ValueError("this does not look like an Instagram token")
        x = await Insta(token=token).me()                  # a wrong one is not kept
        save_key(self.a.cfg.as_dict(), KEY + x["id"], token)
        self.d.setdefault("insta", {})[x["id"]] = {"name": x["name"], "renewed": time.time()}
        self.keep()
        return x

    def insta_off(self, id_: str) -> None:
        from ..kernel.config import save_key
        from .insta import KEY
        if self.d.get("insta", {}).pop(id_, None) is None:
            raise ValueError("this account is not connected")
        save_key(self.a.cfg.as_dict(), KEY + id_, "")
        for c in self.d["channels"].values():
            if (c["accounts"].get("instagram") or {}).get("id") == id_:
                c["accounts"]["instagram"] = None
        self.keep()

    async def insta_renew(self) -> None:
        from ..kernel.config import save_key
        from .insta import KEY, RENEW
        for id_, x in self.d.get("insta", {}).items():
            if time.time() - x["renewed"] > RENEW:
                with contextlib.suppress(Exception):       # 60 days are long: next time then
                    save_key(self.a.cfg.as_dict(), KEY + id_, await Insta(id_).renew())
                    x["renewed"] = time.time()
        self.keep()

    # -- the owner's YouTube channels, without Buffer ----------------------------
    async def tube_add(self, pasted: str, show) -> dict:
        from ..kernel.config import save_key
        from . import youtube as yt
        id_, secret = yt.client(pasted)
        tubes = self.d.setdefault("tubes", {})
        box = next((str(i) for i in range(1, yt.MOST + 1) if str(i) not in {x["box"] for x in tubes.values()}), None)
        if box is None:
            raise ValueError(f"{yt.MOST} YouTube channels are the most I can use")
        refresh = await yt.sign_in(id_, secret, show)
        os.environ[yt.KEY + box] = "|".join((id_, secret, refresh))
        Tube.short.pop(box, None)
        try:
            me = await Tube(box).me()
        except Exception:
            os.environ.pop(yt.KEY + box, None)             # what does not work is not kept
            raise
        old = tubes.get(me["id"])                          # connected again: it keeps its place
        save_key(self.a.cfg.as_dict(), yt.KEY + (old["box"] if old else box), "|".join((id_, secret, refresh)))
        if old:
            os.environ.pop(yt.KEY + box, None)
            Tube.short.pop(old["box"], None)
        tubes[me["id"]] = {"name": me["name"], "box": old["box"] if old else box}
        self.keep()
        return {"id": me["id"], "name": me["name"]}

    def tube_off(self, id_: str) -> None:
        from ..kernel.config import save_key
        from .youtube import KEY
        x = self.d.get("tubes", {}).pop(id_, None)
        if x is None:
            raise ValueError("this channel is not connected")
        save_key(self.a.cfg.as_dict(), KEY + x["box"], "")
        Tube.short.pop(x["box"], None)
        for c in self.d["channels"].values():
            if (c["accounts"].get("youtube") or {}).get("id") == id_:
                c["accounts"]["youtube"] = None
        self.keep()

    def own_key(self, key: str, box: str, found: list[dict]) -> str:
        """This show posts with its own Buffer key from now on. Returns what the owner should know."""
        c, said = self.d["channels"][key], []
        for service in ("youtube", "instagram"):
            mine = [x for x in found if x["service"] == service and not x["off"]]
            old = c["accounts"].get(service) or {}
            x = next((x for x in mine if x["name"] == old.get("name")), mine[0] if len(mine) == 1 and service == "youtube" else None)
            if x is None:
                continue
            c["accounts"][service] = {q: x[q] for q in ("id", "name", "org", "box") if x.get(q)}
            if x["name"] == old.get("name"):               # the same account by another way: no test film, and the same 24 hours
                c.setdefault("tested", []).append(x["id"])
                if service == "youtube":
                    said.append("It is the same YouTube channel as before, so one Short in 24 hours stays its limit")
        self.keep()
        now = [f"{s.title()} {x['name']}" for s, x in c["accounts"].items() if x and x.get("box", "") == box]
        return (f"{c['name']} now posts with its own key to {' and '.join(now)}. " if now else "The key is kept. Choose its accounts for this show above. ") + ". ".join(said)

    async def accounts(self) -> list[dict]:
        """All accounts a channel may post to."""
        out = [{"id": i, "name": x["name"], "service": "instagram", "via": "instagram", "off": False} for i, x in self.d.get("insta", {}).items()]
        out += [{"id": i, "name": x["name"], "service": "youtube", "via": "youtube", "box": x["box"], "off": False} for i, x in self.d.get("tubes", {}).items()]
        have, got, bad, why = boxes(), [], set(), ""
        for b, x in zip(have, await asyncio.gather(*(Buffer(box=b).accounts() for b in have), return_exceptions=True), strict=True):
            if isinstance(x, BaseException):               # one that does not answer keeps what it had, and does not hold up the others
                bad.add(b)
                why = (f"Buffer account {b or 1}: " if len(have) > 1 else "") + (str(x) or type(x).__name__)[:200]
                x = [y for y in self.seen["accounts"] if y.get("box", "") == b]
            got += x
        if have and len(bad) == len(have):
            raise Refused(why)
        self.seen = {"at": time.time(), "accounts": got, "error": why}
        for c in self.d["channels"].values():              # renamed or cut off at Buffer: seen here too
            for service, acc in c["accounts"].items():
                if acc and acc.get("via") not in OWN and have and acc.get("box", "") not in bad:
                    x = next((x for x in got if x["id"] == acc["id"]), None)
                    acc.update(name=x["name"] if x else acc["name"], off=not x or x["off"])
        return out + got

    def live(self) -> dict:
        """What Buffer said last, for the window. While the page is open it is asked again every two minutes; its free plan has 3000 requests a month."""
        if not boxes():
            self.seen = {"at": 0, "accounts": [], "error": ""}
            return self.seen
        old = time.time() - self.seen["at"]
        if old > (120 if Buffer.left is None or Buffer.left > 400 else 3600) and (self._asking is None or self._asking.done()):
            async def go() -> None:
                try:
                    await self.accounts()
                except Exception as e:                     # noqa: BLE001 - said on the card, tried again later
                    self.seen = {**self.seen, "at": time.time(), "error": str(e)[:200]}
            self._asking = asyncio.create_task(go())
        return self.seen

    def stop(self) -> None:
        self.halt = True
