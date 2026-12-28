"""A film of any length: planned by Jan, made in parts by the video maker, joined here.

Everything is written to film.json in the film's folder, so a film survives a restart, a usage limit or one bad part
and goes on from the last finished part. Parts are made one after another: each looks at the end of the one before,
and the PC stays usable.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path

from ..caps import filmjoin
from ..caps.filmlook import LOOK
from ..kernel.jsonstate import load, save
from ..studio import director

LIMIT = re.compile(r"(?i)\b(?:usage limit|rate limit|limit reached|hit your .{0,20}limit|out of (?:extra )?usage|credit balance|quota|overloaded|please run /login|not logged in|authentication)\b")
RULES = "You run without a person: ask nothing, wait for no approval, open no windows. Work only inside this folder. DO_NOT_TRACK is already set, so start commands plainly with node, ffmpeg or python."

PART = """Use the long-video skill, step 2, and the code-video skill: make part {n} of {count} of the film planned in this folder, and nothing else.

Part {n}, "{title}", {seconds} seconds: {what}
First frame: {starts}
Last frame: {ends}
{look}
{plan}

Read FILM.md first. {first} Its source goes in work/{n:02d}/, the finished part is parts/{n:02d}.mp4, {shape}, 60 fps, rendered with --fps 60 --gpu --browser-gpu. {sound}{again}
{rules}
End with exactly one line: PART: ready, or PART: none - <why>."""


def check_plan(path: Path, seconds: int) -> list[dict]:
    """The planned parts, put right where that is possible. Raises ValueError when they are no plan."""
    rows = json.loads(path.read_text(encoding="utf-8"))
    rows = rows.get("parts", rows) if isinstance(rows, dict) else rows
    if not isinstance(rows, list) or not rows:
        raise ValueError("parts.json holds no parts")
    out = []
    for i, r in enumerate(rows, 1):
        what = str(r.get("what") or "").strip()
        if not what:
            raise ValueError(f"part {i} does not say what it shows")
        out.append({"n": i, "title": str(r.get("title") or f"Part {i}")[:80], "seconds": max(4, float(r.get("seconds") or 20)), "what": what[:3000], "starts": str(r.get("starts") or "as fits")[:400], "ends": str(r.get("ends") or "as fits")[:400]})
    k = seconds / sum(p["seconds"] for p in out)
    if not 0.5 < k < 2:
        raise ValueError(f"the parts add up to {sum(p['seconds'] for p in out):.0f} s, but {seconds} s were asked for")
    for p in out:                                      # small differences are spread over all parts
        p["seconds"] = round(p["seconds"] * k, 1)
    return out


class Film:
    def __init__(self, a, folder: Path, order: dict | None = None):
        self.a, self.folder, self.path = a, folder, folder / "film.json"
        self.d = load(self.path, {}) or {}
        if order:
            self.d = {**order, "parts": [], "began": time.time(), "state": "planning"}
            self._save()

    def _save(self) -> None:
        save(self.path, self.d)

    def made(self, n: int) -> Path | None:
        """Part n, when it is there and really is a film."""
        p = self.folder / "parts" / f"{n:02d}.mp4"
        try:
            return p if p.exists() and filmjoin.probe(p)["seconds"] > 1 else None
        except Exception:
            return None

    async def _claude(self, prompt: str) -> str:
        job = await self.a.runner.launch("claude-video", prompt, str(self.folder))
        try:
            while job.status in ("starting", "running"):
                await asyncio.sleep(1)
        except asyncio.CancelledError:
            await self.a.runner.stop(job.id)
            raise
        if job.status != "done" and LIMIT.search(job.result or ""):
            raise Paused(job.result.strip()[:200])
        if job.status == "killed":
            raise Paused("it was stopped")
        return job.result or ""

    async def make(self, tell) -> Path:
        """Go on from wherever the film is. Returns the finished file."""
        d, f = self.d, self.folder
        style = f"Look and techniques: {d['style']}\n" if d.get("style") else ""
        sound = "Sound: made in code, one mood through the whole film." if d.get("sound", True) else "No sound."
        (f / "parts").mkdir(exist_ok=True)
        if not d["parts"]:
            why = ""
            for _ in range(2):
                try:
                    got = await director.parts(self.a.cfg, d["what"] + why, d["seconds"], d["count"], d["shape"], style)
                    (f / "FILM.md").write_text("# The film, decided by the director\n" + str(got["bible"]), "utf-8")
                    save(f / "parts.json", got["parts"])
                    d["parts"] = check_plan(f / "parts.json", d["seconds"])
                    break
                except (OSError, ValueError, AttributeError, TypeError) as e:
                    why = f"\n\nThe last plan could not be used: {e}. Write parts.json again."
            else:
                raise RuntimeError("the plan did not come out right twice")
            await tell(f"The film is planned in {len(d['parts'])} parts: " + ", ".join(p["title"] for p in d["parts"]) + ". I am making them one by one.")
        d["state"] = "making"
        self._save()
        n = len(d["parts"])
        bible = (f / "FILM.md").read_text("utf-8")[:6000] if (f / "FILM.md").is_file() else ""
        for p in d["parts"]:
            if await asyncio.to_thread(self.made, p["n"]):
                continue
            again, home = "", f / "work" / f"{p['n']:02d}"
            if not (home / "PLAN.md").is_file():
                await director.plan(self.a.cfg, home, f"Part {p['n']} of {n} of a longer film, \"{p['title']}\": {p['what']}\nFirst frame: {p['starts']}\nLast frame: {p['ends']}\n\nTrue for the whole film:\n{bible}", p["seconds"], d["shape"], style, share=.75 if self.a.runner.cloud.helpers() else 0)
            for _ in range(2):
                said = await self._claude(PART.format(**p, look=LOOK, plan=director.BUILD.format(where=f"work/{p['n']:02d}/"), count=n, shape=d["shape"], sound=sound, again=again, rules=RULES,
                                                      first="Build shared/ as you go; the other parts will use it." if p["n"] == 1 else f"Use shared/ and look at the last frame of parts/{p['n'] - 1:02d}.mp4, so this part continues it."))
                if await asyncio.to_thread(self.made, p["n"]):
                    break
                why = re.search(r"PART:\s*none\W*(.{3,300})", said)
                again = f" An earlier try left no finished part ({why[1].strip() if why else 'no reason given'}). What it made is in work/{p['n']:02d}/: repair that."
            else:
                raise RuntimeError(f"part {p['n']} ({p['title']}) failed twice" + again.split(". What")[0].replace(" An earlier try left no finished part", ""))
            done = sum(1 for q in d["parts"] if (f / "parts" / f"{q['n']:02d}.mp4").exists())
            if done < n and (done * 4 // n) > ((done - 1) * 4 // n):          # a word at each quarter, not at each part
                await tell(f"{done} of {n} parts of the film are done.")
        d["state"] = "joining"
        self._save()
        out = f / f"{d['name']}.mp4"
        got = await asyncio.to_thread(filmjoin.join, [f / "parts" / f"{p['n']:02d}.mp4" for p in d["parts"]], out, re.search(r"\d+x\d+", d["shape"])[0])
        d.update(state="done", length=got["seconds"], ended=time.time())
        self._save()
        return out


class Paused(Exception):
    """Nothing is broken: it cannot go on right now (a usage limit, or it was stopped)."""


def unfinished(root: Path) -> list[Path]:
    """Folders of films that were begun and not finished, newest first."""
    got = [p for p in root.glob("*/film.json") if (load(p, {}) or {}).get("state") not in ("done", None)]
    return [p.parent for p in sorted(got, key=lambda p: p.stat().st_mtime, reverse=True)]
