"""Look in on a video that is being made: where it stands, and its HyperFrames screen in the browser."""
from __future__ import annotations

import contextlib
import json
import os
import re
import shutil
import subprocess
import time
import webbrowser
from pathlib import Path

SKIP = {"node_modules", ".thumbnails", ".waveform-cache", "previews"}


def project(folder: Path) -> Path | None:
    """The HyperFrames project in a video's folder; of a film in parts, the part worked on last."""
    if (folder / "index.html").is_file():
        return folder
    found = [p for p in [*folder.glob("*/index.html"), *folder.glob("work/*/index.html")] if p.is_file()]
    return max(found, key=lambda p: p.stat().st_mtime).parent if found else None


def latest(videos: Path, word: str = "") -> Path | None:
    """The newest video folder, or the newest whose name holds the words."""
    want = [w for w in re.findall(r"\w{3,}", word.lower()) if w not in {"the", "video", "film", "hyperframes", "screen", "preview", "short", "animation"}]
    dirs = [d for d in videos.glob("*") if d.is_dir()] if videos.is_dir() else []
    named = [d for d in dirs if any(w in d.name.lower() for w in want)]
    return max(named or dirs, key=lambda d: d.name, default=None)


def hyperframes() -> list[str]:
    """How to start HyperFrames: the copy that is on this PC already starts at once, npx is the way round."""
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "npm-cache" / "_npx"
    here = sorted(root.glob("*/node_modules/hyperframes/bin/hyperframes.mjs"), key=lambda p: p.stat().st_mtime)
    node, npx = shutil.which("node"), shutil.which("npx")
    if here and node:
        return [node, str(here[-1])]
    return [npx, "--yes", "hyperframes"] if npx else []


def _ask(cmd: list[str], *more: str, wait: int = 90) -> dict:
    env = {**os.environ, "DO_NOT_TRACK": "1", "HYPERFRAMES_TELEMETRY": "0"}
    got = subprocess.run([*cmd, "preview", *more, "--json"], capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=wait, env=env, stdin=subprocess.DEVNULL,
                         creationflags=0x08000000 if os.name == "nt" else 0)
    for line in got.stdout.splitlines():
        if line.startswith("{"):
            out = json.loads(line)
            return out.get("result") or {}
    raise OSError((got.stderr or got.stdout or "HyperFrames said nothing").strip()[-300:])


def show(place: Path) -> str:
    """Open the project's screen in the owner's browser; gives its address without the key in it."""
    cmd = hyperframes()
    if not cmd:
        raise OSError("Node.js was not found, and HyperFrames needs it")
    got = _ask(cmd, str(place), "--background", "--no-open")
    url = got.get("studioUrl") or ""
    if not re.match(r"http://(?:127\.0\.0\.1|localhost):\d+/", url):
        raise OSError("HyperFrames did not give an address")
    if not webbrowser.open(url):
        raise OSError("the browser did not open")
    return got.get("serverUrl") or url.split("?")[0]


def newest(folder: Path) -> tuple[float, str]:
    """When something was last written there, and what."""
    best = (0.0, "")
    for root, dirs, files in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in SKIP]
        for f in files:
            try:
                best = max(best, (os.stat(os.path.join(root, f)).st_mtime, f))
            except OSError:
                pass
    return best


def render(place: Path, out: Path, ffmpeg: str = "", wait: int = 1800) -> str:
    """Render a project to MP4 with the graphics card at 60 frames a second. '' when it worked, else why not."""
    cmd = hyperframes()
    if not cmd:
        return "Node.js was not found"
    env = {**os.environ, "DO_NOT_TRACK": "1", "HYPERFRAMES_TELEMETRY": "0"}
    if ffmpeg:
        env["PATH"] = str(Path(ffmpeg).parent) + os.pathsep + env.get("PATH", "")
    try:
        got = subprocess.run([*cmd, "render", "--fps", "60", "--gpu", "--browser-gpu", "--workers", "4", "--output", str(out)], cwd=place, capture_output=True, text=True, encoding="utf-8", errors="replace",
                             timeout=wait, env=env, stdin=subprocess.DEVNULL, creationflags=0x08000000 if os.name == "nt" else 0)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)[:300]
    return "" if out.is_file() and out.stat().st_size > 20_000 else (got.stderr or got.stdout or "HyperFrames said nothing").strip()[-300:]


def built(folder: Path, since: float) -> Path | None:
    """The project whose scenes were written since then and can be rendered as they are. A film in parts is not one of them."""
    at = None if (folder / "film.json").is_file() else project(folder)
    if at is None:
        return None
    scenes = [at / "index.html", *at.glob("compositions/*.html")]
    return at if any(p.is_file() and p.stat().st_mtime >= since - 1 for p in scenes) else None      # file times lag the clock a little


def rendering(folder: Path, since: float = 0.0) -> bool:
    """True once a render to a film file has really begun."""
    marks = [*folder.glob(".hyperframes/render-outputs.json"), *folder.glob("work/*/.hyperframes/render-outputs.json")]
    return any(p.stat().st_mtime >= since for p in marks) or frames(folder, since)[0] >= 40       # fewer are a speed test


def frames(folder: Path, since: float = 0.0) -> tuple[int, float]:
    """Pictures a Blender render has written since then, and the seconds one takes lately."""
    times = []
    for d in {*folder.glob("frames"), *folder.glob("*/frames"), *folder.glob("*/*/frames"), *folder.glob("*/*/*/frames"), *folder.glob("frames/*/"), *folder.glob("*/frames/*/")}:
        with contextlib.suppress(OSError), os.scandir(d) as it:
            times += [t for f in it if f.name[:1].isdigit() and f.name.endswith(".png") and (t := f.stat().st_mtime) >= since]
    times.sort()
    last = times[-40:]
    return len(times), (last[-1] - last[0]) / (len(last) - 1) if len(last) > 5 else 0.0


def progress(folder: Path, began: float, seconds: float = 0) -> dict:
    """The same as stage(), short and in numbers, for the window: {step, done, total, left}; left in seconds, 0 when nobody can know."""
    if (folder / "film.json").is_file():
        with contextlib.suppress(OSError, ValueError):
            n = len(json.loads((folder / "film.json").read_text(encoding="utf-8")).get("parts") or [])
            if n:
                return {"step": "Making the parts", "done": len(list((folder / "parts").glob("[0-9]*.mp4"))), "total": n, "left": 0}
        return {"step": "Planning the film", "done": 0, "total": 0, "left": 0}
    made, each = frames(folder, began)
    total = round(seconds * 60)
    if made >= 12:
        if total and made >= total * .985:
            return {"step": "Putting it together", "done": 0, "total": 0, "left": 0}
        return {"step": "Rendering", "done": made, "total": max(total, made), "left": round((total - made) * each) if total > made and each else 0}
    if rendering(folder, began):
        return {"step": "Rendering", "done": 0, "total": 0, "left": 0}
    if any(any(folder.glob(up + g)) for up in ("", "*/", "*/*/") for g in ("stills/*.png", ".hyperframes/artifacts/snapshots/*")):
        return {"step": "Checking test pictures", "done": 0, "total": 0, "left": 0}
    if project(folder) or any(folder.glob("*.py")) or any(folder.glob("*/*/scene.py")) or any(folder.glob("*/scene.py")):
        return {"step": "Building the scenes", "done": 0, "total": 0, "left": 0}
    return {"step": "Planning the shots", "done": 0, "total": 0, "left": 0}


def spell(seconds: float) -> str:
    m = round(seconds / 60)
    return "less than a minute" if m < 1 else f"about {m} min" if m < 90 else f"about {m / 60:.1f} hours".replace(".0 ", " ")


def stage(folder: Path, began: float = 0.0) -> str:
    """Where the video stands, in one or two plain sentences. Never a guessed end time."""
    films = [p for p in folder.glob("*.mp4") if p.stat().st_size > 20_000 and p.stat().st_mtime >= began]   # an older one is being changed
    went = f"{max(1, round((time.time() - began) / 60))} minutes so far. " if began else ""
    if films:
        return f"The MP4 is written: {films[0]}."
    if (folder / "film.json").is_file():
        try:
            parts = json.loads((folder / "film.json").read_text(encoding="utf-8")).get("parts") or []
        except (OSError, ValueError):
            parts = []
        done = len(list((folder / "parts").glob("[0-9]*.mp4")))
        where = f"{done} of {len(parts)} parts are finished" if parts else "the film is being planned"
    else:
        at = project(folder)
        if at is None:
            where = "the scenes are still being planned"
        elif (at / ".hyperframes" / "render-outputs.json").is_file():
            where = "the scenes are built and it is being rendered to MP4, the last big step"
        elif (at / ".hyperframes" / "artifacts" / "snapshots").is_dir():
            where = "the scenes are built, and pictures of them are being checked and corrected; rendering comes after that"
        else:
            n = len(list((at / "compositions").glob("*.html")))
            where = f"the scenes are being built ({n} so far)" if n else "the scenes are being built"
    made, each = frames(folder, began)
    if made >= 12:
        where = f"it is being rendered, {made:,} pictures are done, {each:.1f} seconds each" if each else f"it is being rendered, {made:,} pictures are done"
    last, _ = newest(folder)
    idle = round((time.time() - last) / 60) if last else 0
    return f"{went}{where[0].upper() + where[1:]}." + (f" Nothing new was written for {idle} minutes, so it is on a slow step or waiting for another render." if idle >= 6 else "")
