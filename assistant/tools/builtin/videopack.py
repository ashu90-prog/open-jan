"""Videos made purely of code. Jan writes the brief and Antigravity or Claude Code builds it with the code-video skill."""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import time
from pathlib import Path

from ...caps.filmlook import LOOK
from ...caps.filmwatch import progress, stage
from ...caps.filmwatch import spell as spell_left
from ..registry import Tier, ToolResult

STR, INT, BOOL = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
SHAPES = {"wide": "16:9, 1920x1080", "vertical": "9:16, 1080x1920", "square": "1:1, 1080x1080"}
SKILL = Path.home() / ".claude" / "skills" / "code-video" / "SKILL.md"

BRIEF = """Use the code-video skill to make this video purely with code, start to finish, in the current folder.

What it should show: {what}
Length: about {seconds} seconds. Shape: {shape}.
{style}{sound}

{look}

DO THIS, IN THIS ORDER:
1. Read PLAN.md: the director has decided every shot, its times, camera, light, techniques and sound.
2. Its engines: "blender" means real 3D with the blender-film skill, never flat shapes or silhouettes; "hyperframes" means HyperFrames.
3. Build one shot, render one still, look at it as a picture and correct light and surfaces. Only then build the others with the same light and colours.
4. Look at one still of every shot, all in one command. Correct everything wrong in one go: things that float, cut into each other, are hidden, too dark, too bright or empty; faces covered by text; words cut off.
5. Make the sound with the film-sound skill.
6. Before rendering 3D time five frames of each shot. All frames together must fit in about 45 minutes; if not, drop the costliest thing first (smaller mirror, thinner fog, 8 samples, 70 percent size scaled up), never 60 fps. Render the whole film at 60 frames a second with the graphics card: --fps 60 --gpu --browser-gpu in HyperFrames; blend.py does it by itself. The first full render exists 25 minutes after the start at the latest; a simple film that exists beats a rich one that does not.
7. Hold the film against the owner's message line by line: every sentence, person and thing in it is there. Use the video-critic skill on that MP4. Name for one full-size frame of each 3D shot where the planned techniques can be seen. Repair the measured faults and the three weakest things, render again. Two rounds at the most.
8. Check with ffprobe: length within half a second of {seconds}, right shape, 60 fps{hear}.
DO_NOT_TRACK is already set, so start commands plainly with node or ffmpeg.
You run without a person: ask nothing, wait for no approval, follow sections 4 and 6 of the skill. Work only inside this folder. Save the finished film as "{name}.mp4" at its top.
End with exactly one line: VIDEO: <full path of the mp4>, or VIDEO: none - <why>."""

CHANGE = """Use the video-critic and code-video skills to change the finished video in the current folder. Its source is here; read DIRECTION.md, FILM.md and REVIEW.md if they exist.

What the owner wants changed: {change}
Change what was asked and what must change with it; keep everything else as it is. {parts}
{look}
Only when the change is about looks, detail, light or realism, add missing techniques of THE LOOK to the shots it concerns. The version before is kept in versions/, leave that alone.
DO_NOT_TRACK is already set, so start commands plainly with node, python or ffmpeg. After changing a Blender scene remove its old frames by rendering into a new frames folder or a copy of the scene in a new folder.
You run without a person: ask nothing, wait for no approval, open no windows, work only inside this folder. Look at the changed shots as pictures, then render with --fps 60 --gpu --browser-gpu. Write the new film over "{name}".
End with exactly one line: VIDEO: <full path of the mp4>, or VIDEO: none - <why>."""

LONG = 45                    # seconds; a longer film is made in parts

# What Claude Code may run by itself while it makes a film. Anything else is refused, since nobody is there to ask.
TOOLS = ["Read", "Write", "Edit", "Glob", "Grep", "Skill", "Bash(node *)", "Bash(DO_NOT_TRACK=1 node *)", "Bash(python *)", "Bash(cd *)", "Bash(grep *)", "Bash(head *)", "Bash(tail *)", "Bash(find *)", "Bash(sed -n *)", "Bash(wc *)", "Bash(npx hyperframes *)", "Bash(ffmpeg *)", "Bash(ffprobe *)",
         "Bash(ls *)", "Bash(mkdir *)", "Bash(cat *)", "Bash(cp *)"]


def own_words(ctx, order: str) -> str:
    """The owner's message behind this order, word for word. The model that calls the tool shortens long orders,
    and a script, names or an ending were lost on the way; the maker gets the original as well."""
    from ...brain.duo import FILM
    store = getattr(getattr(ctx, "assistant", None), "store", None)
    try:
        said = store.said_lately() if store is not None else []
    except Exception:                                  # noqa: BLE001 - an order without the original is still an order
        return ""
    text = next((t.strip() for t in said if FILM.search(t)), "")
    if not text or text.lower() in order.lower():
        return ""
    return ("\n\nTHE OWNER'S OWN MESSAGE, word for word. It counts more than the summary above. Text given for a narrator is spoken exactly as written, nothing added, changed or left out; "
            "the people, things, places, shots and the ending named in it all appear.\n<<<\n" + text[:12000] + "\n>>>\n")


def spell(minutes: int) -> str:
    return f"{minutes} minutes" if minutes < 90 else f"{minutes / 60:.1f} hours".replace(".0 ", " ")


def title(what: str) -> str:
    """A short file name from the order: no half phrase at the end."""
    words = re.sub(r"[^\w -]+", "", re.split(r"[:.;,\n]", what.strip())[0]).split()[:7]
    while len(words) > 1 and words[-1].lower() in {"a", "an", "the", "with", "and", "or", "of", "in", "on", "at", "to", "for", "from", "by", "is", "are", "that", "where", "about"}:
        words.pop()
    name = " ".join(words)[:50].strip()
    return name[:1].upper() + name[1:] or "Video"


def find_ffmpeg() -> str:
    """ffmpeg, also when it was installed after Jan was started and is not on this process's PATH yet."""
    if p := shutil.which("ffmpeg"):
        return p
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    for p in [root / "Links" / "ffmpeg.exe", *root.glob("Packages/Gyan.FFmpeg*/**/bin/ffmpeg.exe")]:
        if p.exists():
            os.environ["PATH"] = str(p.parent) + os.pathsep + os.environ.get("PATH", "")
            return str(p)
    return ""


def finished(folder: Path, since: float) -> Path | None:
    """The newest film at the top of the folder that is really a film."""
    made = [p for p in folder.glob("*.mp4") if p.stat().st_size > 20_000 and p.stat().st_mtime >= since - 2]
    return max(made, key=lambda p: p.stat().st_mtime, default=None)


def register_videos(reg, ctx) -> None:
    from ...brain.jobs import Desk
    from ...executors.runner import AgentSpec
    from ...brain.film import Film, Paused, unfinished
    D = Desk(ctx)

    def filming() -> bool:
        t = getattr(ctx.assistant, "_film_task", None)
        return t is not None and not t.done()

    def run(film) -> None:
        """Make a long film behind the talk and say how it went."""
        name = film.d["name"]

        async def go():
            tell = ctx.assistant.duo._tell
            try:
                out = await film.make(lambda t: tell(t, name))
                n = int(film.d["length"])
                said, title = f"Your film is ready: {n // 60} min {n % 60} s, joined from {len(film.d['parts'])} parts.\n![{name}]({out})", "Film ready"
            except Paused as e:
                said, title = f"The film \"{name}\" is paused: {e}. The finished parts are kept. Say \"continue the video\" and I go on from there.", "Film paused"
            except Exception as e:
                said, title = f"The film \"{name}\" is stuck: {str(e)[:300]}. The finished parts are kept in {film.folder}. Say \"continue the video\" to try that part again.", "Film stuck"
            await tell(said, name)
            await reg.call("notify", {"title": title, "message": name})
        ctx.assistant._film_task = asyncio.create_task(go(), name="film")
    if getattr(ctx, "runner", None) is not None:
        ctx.runner.specs["claude-video"] = AgentSpec(
            name="claude-video", probe="claude", makers=True, description="Antigravity or Claude Code making a video from code", stream="ndjson", text_keys=["result", "text"], timeout=14400, good_for=["video"],
            command=["claude", "-p", "{prompt}", "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", "--allowedTools", ",".join(TOOLS)])

    @reg.tool("continue_video", "Go on with a long video that was interrupted, paused or stuck, from its last finished part (continue the video, finish the film). "
              "folder: only when a particular one is meant.", {"type": "object", "properties": {"folder": STR}}, Tier.EXEC)
    async def continue_video(folder: str = "") -> ToolResult:
        if filming():
            return ToolResult(False, "that film is being made right now")
        if not await asyncio.to_thread(find_ffmpeg):
            return ToolResult(False, "ffmpeg is missing. Run: winget install Gyan.FFmpeg")
        left = await asyncio.to_thread(unfinished, D.folder() / "Videos")
        left = [p for p in left if folder.lower().strip("\\/ ") in str(p).lower()]
        if not left:
            return ToolResult(False, "there is no unfinished film")
        film = Film(ctx.assistant, left[0])
        os.environ.update(DO_NOT_TRACK="1", HYPERFRAMES_TELEMETRY="0")
        done = sum(1 for p in film.d["parts"] if (film.folder / "parts" / f"{p['n']:02d}.mp4").exists())
        run(film)
        return ToolResult(True, f"Going on with \"{film.d['name']}\": {done} of {len(film.d['parts']) or film.d['count']} parts are done. NOT finished yet.")

    def current(word: str = "") -> tuple[Path | None, float]:
        """The video the owner means: one named, else one being made now, else the newest. With when it was started."""
        from ...caps.filmwatch import latest
        live = [j for j in ctx.runner.jobs.values() if j.agent == "claude-video" and j.status in ("starting", "running")] if getattr(ctx, "runner", None) else []
        place = latest(D.folder() / "Videos", word) if word or not live else Path(max(live, key=lambda j: j.started).cwd)
        for j in live:
            if place and Path(j.cwd) in (place, *place.parents):
                return place, j.started
        return place, 0.0

    def video_state() -> str:
        """For the talker: how the video that is being made right now stands, '' when none is."""
        if not filming() and not any(j.agent == "claude-video" and j.status in ("starting", "running") for j in ctx.runner.jobs.values()):
            return ""
        place, began = current()
        if not place:
            return ""
        now = progress(place, began, getattr(ctx.assistant, "_video_seconds", 0))
        left = f" At this speed the pictures need {spell_left(now['left'])} more." if now["left"] else ""
        return f"\"{place.name[16:].strip() or place.name}\": {stage(place, began)}{left}"

    seen = {"at": 0.0, "is": None}

    def video_now() -> dict | None:
        """For the window: the video being made, in numbers. Looked up at most every four seconds."""
        if time.time() - seen["at"] < 4:
            return seen["is"]
        live = next((j for j in getattr(getattr(ctx, "runner", None), "jobs", {}).values() if j.agent == "claude-video" and j.status in ("starting", "running")), None)
        seen.update(at=time.time(), **{"is": None})
        if live is not None or filming():
            place, began = current()
            if place:
                seen["is"] = {"name": place.name[16:].strip() or place.name, "id": live.id if live is not None and not filming() else "", "minutes": round((time.time() - began) / 60) if began else 0,
                              **progress(place, began, getattr(ctx.assistant, "_video_seconds", 0))}
        return seen["is"]
    if getattr(ctx, "assistant", None) is not None:
        ctx.assistant.video_state, ctx.assistant.video_now = video_state, video_now

    @reg.tool("show_video_screen", "Open the HyperFrames screen (studio, preview, editor) of a video in the owner's browser, also while it is still being made or rendered: show the video being rendered, "
              "launch the hyperframes tab, let me see the progress. Also says how far the video is. which: words from its name, only when a particular one is meant.",
              {"type": "object", "properties": {"which": STR}}, Tier.EXEC)
    async def show_video_screen(which: str = "") -> ToolResult:
        from ...caps import filmwatch as W
        place, began = current(which)
        if place is None:
            return ToolResult(False, "no video has been made yet")
        at = await asyncio.to_thread(W.project, place)
        state = await asyncio.to_thread(W.stage, place, began)
        if at is None:
            return ToolResult(False, f"\"{place.name}\" has no screen to show yet. {state}")
        try:
            url = await asyncio.to_thread(W.show, at)
        except (OSError, ValueError, __import__("subprocess").TimeoutExpired) as e:
            return ToolResult(False, f"the screen could not be opened: {str(e)[:250]}. {state}")
        return ToolResult(True, f"Opened \"{place.name}\" in the browser ({url}). It shows the scenes, not a percentage. {state} Exporting there starts a second render, so leave that alone while Jan is making it.")

    @reg.tool("join_videos_into_film", "Join finished clips, in order, into one MP4, also when their size, speed or sound differ.",
              {"type": "object", "properties": {"files": {"type": "array", "items": STR}, "name": STR}, "required": ["files"]}, Tier.WRITE)
    async def join_videos_into_film(files: list, name: str = "Joined film") -> ToolResult:
        from ...caps import filmjoin
        await asyncio.to_thread(find_ffmpeg)
        out = D.file(name, "mp4")
        try:
            got = await asyncio.to_thread(filmjoin.join, files, out)
        except Exception as e:
            return ToolResult(False, str(e)[:300])
        return ToolResult(True, f"joined {len(files)} clips, {got['seconds']:.0f} s: {out}")

    @reg.tool("make_video", "Make a new video of anything, a place, people, a story, a product (video banao), or an animation, purely with code; animate a word, logo or idea: Claude Code writes and renders it to an MP4 (motion graphics, explainer, reel, intro, shader, "
              "realistic 3D scene, texture, particles, kinetic text, maths animation, generative art). what: everything the owner said about it, in full. style: look, colours, "
              "techniques such as shader or texture. seconds: any length; a film over 45 seconds is made in parts and joined by itself. shape: wide, vertical or square. Runs in the background; Jan says when it is ready.",
              {"type": "object", "properties": {"what": STR, "style": STR, "seconds": INT, "shape": {"type": "string", "enum": list(SHAPES)}, "sound": BOOL}, "required": ["what"]}, Tier.EXEC)
    async def make_video(what: str, style: str = "", seconds: int = 20, shape: str = "wide", sound: bool = True) -> ToolResult:
        if not SKILL.exists():
            return ToolResult(False, "the code-video skill is not installed in Claude Code (~/.claude/skills/code-video)")
        if not await asyncio.to_thread(find_ffmpeg):
            return ToolResult(False, "ffmpeg is missing, and films cannot be written without it. Run: winget install Gyan.FFmpeg")
        if filming() or any(j.agent == "claude-video" and j.status == "running" for j in ctx.runner.jobs.values()):
            return ToolResult(False, "a video is being made already; one at a time, so the PC stays usable")
        name = title(what)
        what = what.strip() + own_words(ctx, what)
        folder = D.folder() / "Videos" / f"{time.strftime('%Y-%m-%d %H%M')} {name}"
        folder.mkdir(parents=True, exist_ok=True)
        os.environ.update(DO_NOT_TRACK="1", HYPERFRAMES_TELEMETRY="0")
        seconds, began = max(3, min(int(seconds or 20), 7200)), time.time()
        ctx.assistant._video_seconds = seconds
        if seconds > LONG:
            count = max(2, round(seconds / 30))
            film = Film(ctx.assistant, folder, {"what": what.strip(), "style": style.strip(), "seconds": seconds, "count": count, "shape": SHAPES.get(shape, SHAPES["wide"]), "sound": bool(sound), "name": name})
            run(film)
            return ToolResult(True, f"Started: a {seconds // 60} min {seconds % 60} s film in {count} parts, made one after another and then joined, in {folder}. Expect roughly {spell(count * 6)} to {spell(count * 20)}, "
                                    "in the background, and it uses the owner's Claude plan for every part. If it is interrupted, \"continue the video\" goes on from the last finished part. NOT finished yet.")
        (folder / "wish.json").write_text(json.dumps({"what": what, "seconds": seconds, "shape": SHAPES.get(shape, SHAPES["wide"]), "style": style.strip() + ("" if sound else " No sound at all.")}, ensure_ascii=False), "utf-8")
        job = await ctx.runner.launch("claude-video", BRIEF.format(look=LOOK, hear=", with sound" if sound else ", no sound track", what=what.strip(), seconds=seconds, shape=SHAPES.get(shape, SHAPES["wide"]), name=name,
                                      style=f"Look and techniques: {style.strip()}\n" if style.strip() else "", sound="Sound: made in code, fitting the cuts." if sound else "No sound."), str(folder))
        if job.status == "failed":
            return ToolResult(False, job.result)

        follow(job, folder, began, name)
        return ToolResult(True, f"Started: the video maker (Antigravity first, Claude Code if it cannot) is making a {seconds} second {shape} video in {folder} (job {job.id}). It takes 20 minutes to 2 hours in the background, longest with 3D people. It is being PLANNED and BUILT now and is NOT being rendered yet; do not say that it is. The owner is told when rendering starts and when it is ready.", {"job_id": job.id})

    def follow(job, folder: Path, began: float, name: str, again: bool = False) -> None:
        """Wait for a job behind the talk and tell the owner how it ended."""
        async def watch():
            from ...caps.filmwatch import built, render, rendering
            told = late = False
            while job.status in ("starting", "running"):
                await asyncio.sleep(3)
                if not told and await asyncio.to_thread(rendering, folder, began):
                    told = True
                    await ctx.assistant.duo._tell(f"Rendering of \"{name}\" has started, after {max(1, round(job.elapsed / 60))} min of building the scenes.", name)
                elif not told and not late and job.elapsed > 1800:
                    late = True
                    await ctx.assistant.duo._tell(f"\"{name}\" is still not rendering after 30 minutes; the scenes are being corrected. Say \"show the video screen\" to look at it, or \"stop\" to end it.", name)
            film, mins, rough = finished(folder, began), max(1, round(job.elapsed / 60)), False
            if film is None and job.status != "killed" and (place := await asyncio.to_thread(built, folder, began)):
                # The scenes exist but the maker stopped (out of time or plan) before the last step: render them here.
                await ctx.assistant.duo._tell(f"The scenes of \"{name}\" are built, but the maker stopped before rendering. I am rendering them myself now, at 60 frames a second.", name)
                await asyncio.to_thread(render, place, folder / f"{name}.mp4", find_ffmpeg() or "")
                film, rough = finished(folder, began), True
            if film:
                said = f"{'The changed video' if again else 'Your video'} is ready. It took {mins} min.\n![{name}]({film})" + ("\nThe version before is kept in its versions folder." if again else "\nSay what you want different and I change it.")
                said += "\nIt was rendered without the last check, so look for small faults." if rough else ""
            else:
                why = re.search(r"VIDEO:\s*none\W*(.{3,300})", job.result) or re.search(r"(?s)(.{3,300})", job.result or "it stopped without a word")
                said = f"The video did not get finished. {why[1].strip()}\nWhat was made so far is in {folder}"
            await ctx.assistant.duo._tell(said, name)
            await reg.call("notify", {"title": "Video ready" if film else "Video not finished", "message": name})
        ctx.assistant._video_watch = asyncio.create_task(watch(), name="video")      # kept, or it could be collected half way

    @reg.tool("change_video", "Change, fix or improve a video Jan already made: other colours, text, music, speed, a better scene, more detail, make it look better, remove or add something. "
              "change: everything the owner said, in full. which: words from its name when it is not the newest. The version before is kept. Runs in the background.",
              {"type": "object", "properties": {"change": STR, "which": STR}, "required": ["change"]}, Tier.EXEC)
    async def change_video(change: str, which: str = "") -> ToolResult:
        if filming() or any(j.agent == "claude-video" and j.status in ("starting", "running") for j in ctx.runner.jobs.values()):
            return ToolResult(False, "a video is being made right now; it can be changed when that is finished")
        folder, _ = current(which)
        film = finished(folder, 0) if folder else None
        if film is None:
            return ToolResult(False, "there is no finished video to change" + (f" in {folder}" if folder else ""))
        if not await asyncio.to_thread(find_ffmpeg):
            return ToolResult(False, "ffmpeg is missing. Run: winget install Gyan.FFmpeg")
        old = folder / "versions" / f"{film.stem} {time.strftime('%H%M%S', time.localtime(film.stat().st_mtime))}.mp4"
        old.parent.mkdir(exist_ok=True)
        await asyncio.to_thread(shutil.copy2, film, old)
        os.environ.update(DO_NOT_TRACK="1", HYPERFRAMES_TELEMETRY="0")
        began = time.time() + 3                          # the film that is there now is not the answer
        ctx.assistant._video_seconds = 0
        parts = "It is a film in parts: redo only the parts it concerns and join again, as the long-video skill says. " if (folder / "film.json").is_file() else ""
        job = await ctx.runner.launch("claude-video", CHANGE.format(look=LOOK, change=change.strip() + own_words(ctx, change), parts=parts, name=film.name), str(folder))
        if job.status == "failed":
            return ToolResult(False, job.result)
        follow(job, folder, began, film.stem, True)
        return ToolResult(True, f"Started changing \"{film.stem}\" (job {job.id}). The version before is kept as {old}. It usually takes 5 to 30 minutes, in the background. NOT finished yet.", {"job_id": job.id})
