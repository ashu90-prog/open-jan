"""Roblox story shorts ("In this town, ..."), made by Claude Code with the roblox-in-this-town skill (MIT, by laSenu).

The skill asks for the owner's yes three times: the script, the first place, the finished film. Each stage is one run
of Claude Code; what was made is shown in the chat, and the owner's answer starts the next stage or repeats this one.
Everything is in files, so it can go on days later. The tools Claude builds in the first run are kept for all videos.
"""
from __future__ import annotations

import asyncio
import os
import re
import time
from pathlib import Path

from ...kernel.jsonstate import load, save
from .videopack import own_words
from ..registry import Tier, ToolResult

STR, BOOL = {"type": "string"}, {"type": "boolean"}
SKILL = Path.home() / ".claude" / "skills" / "roblox-in-this-town" / "SKILL.md"
NEXT = {"script": "place", "place": "film", "film": "done"}
NEED = ("Roblox Studio is needed from here on, and it is not on this PC yet. 1) Install it from create.roblox.com and sign in with your own account. 2) Open a new place and save it. "
        "3) In Studio's Assistant settings switch on the MCP server. 4) Leave Studio open and visible. Then say \"continue the Roblox short\".")

HEAD = """Use the roblox-in-this-town skill. This folder is the owner's Roblox studio folder: TOOLS.md (when it exists) and the tools in it are shared by all videos. This video lives in {video}.
You run without a person: ask nothing and open no windows. Do exactly the stage below, then stop; the owner sees the result and answers later. Upload nothing to Roblox. Work only inside this folder.
Story from the owner: {story}
Language of voice and captions: {language}. Style wishes: {style}
{notes}
"""
STAGE = {
    "script": """STAGE 1, the script. Read SKILL.md, references/story.md and references/viral_patterns.md. Write {video}/script.md: only the spoken words, one sentence per line, 45 to 75 seconds when spoken, keeping the owner's idea.
Below a line "---" add in at most four lines: the places, the characters and the twist. End with exactly one line: STAGE: ready""",
    "place": """STAGE 2, the voice and the first place. The script in {video}/script.md is approved. {setup}
Make the voice and word times, plan, build, check and render place 1 only, and put it together as {video}/place1.mp4 (9:16, with voice and captions).
Studio's MCP program is {mcp}; Studio is open. Drive it from a script, as references/pipeline.md says. End with exactly one line: STAGE: ready, or STAGE: none - <what is missing, in plain words>""",
    "film": """STAGE 3, the whole film. Place 1 is approved. Do the other places the same way, render, assemble, read the quality report, fix what it finds, and save the finished film as {video}/{name}.mp4 (9:16).
Studio's MCP program is {mcp}; Studio is open. End with exactly one line: STAGE: ready, or STAGE: none - <what is missing, in plain words>""",
}


def studio_mcp() -> str:
    """The program that connects to Roblox Studio, from the newest installed version, or ''."""
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "Roblox" / "Versions"
    got = sorted(root.glob("*/StudioMCP.exe"), key=lambda p: p.stat().st_mtime) if root.exists() else []
    return str(got[-1]) if got else ""


def register_roblox(reg, ctx) -> None:
    from ...brain.jobs import Desk
    from .videopack import find_ffmpeg
    root = lambda: Desk(ctx).folder() / "Roblox"

    def busy() -> bool:
        t = getattr(ctx.assistant, "_roblox_task", None)
        return t is not None and not t.done()

    def latest() -> Path | None:
        got = [p for p in root().glob("videos/*/short.json") if (load(p, {}) or {}).get("stage") != "done"]
        return max(got, key=lambda p: p.stat().st_mtime, default=None)

    def go(path: Path) -> ToolResult:
        """Run the stage the video is at, behind the talk."""
        d, folder = load(path, {}), path.parent
        stage, mcp = d["stage"], studio_mcp()
        if stage != "script":
            if not mcp:
                return ToolResult(False, NEED)
            if not find_ffmpeg():
                return ToolResult(False, "ffmpeg is missing. Run: winget install Gyan.FFmpeg")
        video = folder.relative_to(root()).as_posix()
        first = not (root() / "TOOLS.md").exists()
        notes = "The owner's wishes so far:\n" + "\n".join(f"- {n}" for n in d["notes"][-12:]) if d["notes"] else ""
        prompt = HEAD.format(video=video, story=d["story"], language=d["language"], style=d["style"] or "the tested defaults", notes=notes) + STAGE[stage].format(
            video=video, name=d["name"], mcp=mcp, setup="There is no TOOLS.md yet: build the small toolkit first, test it with a two-sentence story, then write TOOLS.md." if first else "Read TOOLS.md first and use the tools that are there.")

        async def run():
            tell, title = ctx.assistant.duo._tell, "Roblox short"
            try:
                made = {"script": folder / "script.md", "place": folder / "place1.mp4", "film": folder / f"{d['name']}.mp4"}[stage]
                before = made.stat().st_mtime if made.exists() else 0
                job = await ctx.runner.launch("claude-video", prompt, str(root()))
                while job.status in ("starting", "running"):
                    await asyncio.sleep(1)
                if not made.exists() or made.stat().st_mtime <= before:
                    why = re.search(r"STAGE:\s*none\W*(.{3,300})", job.result or "")
                    said = f"The Roblox short \"{d['name']}\" did not get further: {why[1].strip() if why else (job.result or 'it stopped without a word')[-300:].strip()}\nSay \"continue the Roblox short\" to try again."
                else:
                    now = load(path, {})
                    now["waiting"] = stage != "film"
                    if stage == "film":
                        now["stage"] = "done"
                    save(path, now)
                    said = {"script": lambda: "Here is the script for your Roblox short:\n\n" + made.read_text(encoding="utf-8")[:3500].strip() + "\n\nShall I go on with it, or change something?",
                            "place": lambda: f"The first place of your Roblox short is ready. Shall I make the rest like this, or change something?\n![{d['name']}, first place]({made})",
                            "film": lambda: f"Your Roblox short is finished.\n![{d['name']}]({made})"}[stage]()
            except asyncio.CancelledError:
                raise
            except Exception as e:
                said = f"The Roblox short is stuck: {type(e).__name__}: {str(e)[:200]}"
            await tell(said, d["name"])
            await reg.call("notify", {"title": title, "message": d["name"]})
        ctx.assistant._roblox_task = asyncio.create_task(run(), name="roblox short")
        long = {"script": "a few minutes", "place": "several hours the first time, because the tools are built once; about 30 minutes later" if first else "about 30 minutes", "film": "about an hour"}[stage]
        return ToolResult(True, f"Started stage \"{stage}\" of the Roblox short \"{d['name']}\". It takes {long}, in the background, and uses the owner's Claude plan. NOT finished yet; the owner is shown the result and asked.")

    @reg.tool("make_roblox_short", "Start a vertical Roblox story short with a narrator (\"In this town, ...\", Roblox story video, Roblox TikTok or YouTube Short). "
              "story: the owner's idea or text, in full. Begins with the script, which the owner approves before anything is rendered.",
              {"type": "object", "properties": {"story": STR, "language": STR, "style": STR}, "required": ["story"]}, Tier.EXEC)
    async def make_roblox_short(story: str, language: str = "English", style: str = "") -> ToolResult:
        if not SKILL.exists():
            return ToolResult(False, "the roblox-in-this-town skill is not installed in Claude Code")
        if busy():
            return ToolResult(False, "a Roblox short is being worked on already")
        name = re.sub(r"[^\w -]+", "", " ".join(story.split()[:7])).strip()[:50] or "short"
        folder = root() / "videos" / f"{time.strftime('%Y-%m-%d %H%M')} {name}"
        folder.mkdir(parents=True, exist_ok=True)
        save(folder / "short.json", {"name": name, "story": (story.strip() + own_words(ctx, story))[:16000], "language": language or "English", "style": style.strip()[:600], "stage": "script", "waiting": False, "notes": [], "began": time.time()})
        return go(folder / "short.json")

    @reg.tool("roblox_short_answer", "The owner's answer about the Roblox short that is waiting: approved=true when they like the script or the first place (go on, looks good); "
              "otherwise changes = what they want different, and that stage is done again. Also continues one that stopped (continue the Roblox short).",
              {"type": "object", "properties": {"approved": BOOL, "changes": STR}}, Tier.EXEC)
    async def roblox_short_answer(approved: bool = False, changes: str = "") -> ToolResult:
        if busy():
            return ToolResult(False, "it is still working on this stage; the owner will be shown the result")
        path = latest()
        if path is None:
            return ToolResult(False, "there is no Roblox short in progress")
        d = load(path, {})
        if changes.strip():
            d["notes"].append(f"({d['stage']}) {changes.strip()[:600]}")
        elif d["waiting"]:
            if not approved:
                return ToolResult(False, "ask the owner first: do they like it, or what should change?")
            d["stage"] = NEXT[d["stage"]]
        d["waiting"] = False
        save(path, d)
        return go(path)
