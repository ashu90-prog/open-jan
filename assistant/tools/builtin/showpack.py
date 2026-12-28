"""Photos, videos and sound inside Jan's answers.

A line `![caption](C:\\path\\file.jpg)` in an answer becomes the picture itself (see V.media in ui/web/views.js).
Only files on this PC are shown: a picture from the web is fetched here first, so opening an answer never calls a
stranger's server.
"""
from __future__ import annotations

import asyncio
import os
import re
import time
from pathlib import Path

from ..registry import Tier, ToolResult

PICTURES = {".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp"}
VIDEOS = {".mp4", ".webm", ".mov", ".m4v"}
SOUNDS = {".mp3", ".wav", ".m4a", ".ogg", ".flac"}
ALL = PICTURES | VIDEOS | SOUNDS
UA = {"User-Agent": "Jan-desktop-assistant/1.0"}
SKIP = {"node_modules", ".git", "__pycache__", "appdata", ".venv", "site-packages"}


def shown(paths, captions=None) -> str:
    """The lines that put files into an answer."""
    out = []
    for i, p in enumerate(paths):
        c = captions[i] if captions else Path(p).stem
        out.append(f"![{' '.join(re.sub(r'[\[\]]', ' ', c).split())[:160]}]({p})")
    return "\n".join(out)


def allowed(path: str) -> Path | None:
    """A picture, video or sound file on this PC, or None. Never a network path."""
    s = str(path or "").strip().strip('"')
    if not re.match(r"^[A-Za-z]:[\\/]", s) or "\x00" in s:
        return None
    try:
        p = Path(s).resolve(strict=True)
    except OSError:
        return None
    return p if re.match(r"^[A-Za-z]:\\", str(p)) and p.is_file() and p.suffix.lower() in ALL else None


def own(words: str, kinds: set, days: int, limit: int, roots) -> list[Path]:
    """The owner's newest files that match, from the usual folders."""
    want = [w for w in re.findall(r"\w+", words.lower()) if w not in {"my", "the", "photo", "photos", "picture", "pictures", "video", "videos", "image", "images", "latest", "last", "recent", "of", "from", "show", "me", "screenshot", "screenshots"} or w.startswith("screenshot")]
    want = [w.rstrip("s") for w in want]
    since, found, seen, end = time.time() - days * 86400 if days else 0, [], 0, time.time() + 6
    for root in roots:
        base = len(Path(root).parts)
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if x.lower() not in SKIP and not x.startswith(".")] if len(Path(d).parts) - base < 5 else []
            for f in files:
                seen += 1
                if os.path.splitext(f)[1].lower() not in kinds:
                    continue
                p = os.path.join(d, f)
                if all(w in p[len(str(root)):].lower() for w in want):
                    try:
                        t = os.path.getmtime(p)
                    except OSError:
                        continue
                    if t >= since:
                        found.append((t, p))
            if seen > 60000 or time.time() > end:
                break
    return [Path(p) for _, p in sorted(found, reverse=True)[:limit]]


async def free_pictures(what: str, limit: int, folder: Path) -> tuple[list[Path], list[str]]:
    """Freely licensed pictures found through Openverse, fetched to this PC with their credit."""
    import httpx
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():                       # this folder is only ours; two weeks is long enough
        if old.is_file() and time.time() - old.stat().st_mtime > 14 * 86400:
            old.unlink(missing_ok=True)
    async with httpx.AsyncClient(headers=UA, timeout=20, follow_redirects=True) as c:
        r = await c.get("https://api.openverse.org/v1/images/", params={"q": what, "page_size": min(20, limit * 3), "mature": "false"})
        r.raise_for_status()
        rows = [x for x in r.json().get("results", []) if x.get("url") and not x.get("mature")]

        async def one(x):
            for url in (x["url"], x.get("thumbnail")):    # the picture itself; its small copy when that site refuses
                if not url:
                    continue
                try:
                    g = await c.get(url)
                    g.raise_for_status()
                except httpx.HTTPError:
                    continue
                ext = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif"}.get(g.headers.get("content-type", "").split(";")[0])
                if not ext or not 2000 < len(g.content) < 15_000_000:
                    continue
                f = folder / f"{re.sub(r'[^0-9a-f-]', '', str(x['id']))}{ext}"
                f.write_bytes(g.content)
                lic = f"{x.get('license', '')} {x.get('license_version') or ''}".strip().upper()
                return f, f"{str(x.get('title') or what)[:80]} · {str(x.get('creator') or 'unknown author')[:40]}, {'public domain' if lic.startswith(('CC0', 'PDM')) else 'CC ' + lic}, {x.get('source', 'Openverse')}"
            return None
        got = []
        for k in range(0, len(rows), limit):           # the best matches first, more only when some failed
            got += [x for x in await asyncio.gather(*(one(p) for p in rows[k:k + limit])) if x]
            if len(got) >= limit:
                break
    return [f for f, _ in got[:limit]], [t for _, t in got[:limit]]


def register_show(reg, ctx) -> None:
    @reg.tool("show_media", "Show photos, videos or sound right inside the chat. where=pc: the owner's own files, by path, folder or words "
              "(show my latest screenshots, show the video you made). where=web: free pictures of anything (show me a photo of the Taj Mahal, what does a neuron look like). "
              "days: only from the last so many days. The pictures appear by themselves; do not describe or list them.",
              {"type": "object", "properties": {"what": {"type": "string"}, "where": {"type": "string", "enum": ["pc", "web"]}, "kind": {"type": "string", "enum": ["photo", "video", "sound", "any"]},
                                                "count": {"type": "integer"}, "days": {"type": "integer"}}, "required": ["what", "where"]}, Tier.SAFE)
    async def show_media(what: str, where: str = "pc", kind: str = "any", count: int = 4, days: int = 0) -> ToolResult:
        n = max(1, min(int(count or 4), 12))
        if where == "web":
            if kind in ("video", "sound"):
                return ToolResult(False, "from the web only pictures can be shown inside the chat; for a video, open a YouTube search instead")
            try:
                files, names = await free_pictures(what, min(n, 6), Path(str(ctx.cfg.get("paths.logs"))).parent / "state" / "media")
            except Exception as e:
                return ToolResult(False, f"the picture search did not answer ({type(e).__name__})")
        else:
            kinds = {"photo": PICTURES, "video": VIDEOS, "sound": SOUNDS}.get(kind, ALL)
            one, home, names = allowed(what), Path.home(), None
            if one:
                files = [one]
            elif re.match(r"^[A-Za-z]:[\\/]", what.strip()) and Path(what.strip()).is_dir():
                files = await asyncio.to_thread(own, "", kinds, days, n, [Path(what.strip())])
            else:
                roots = [p for p in (home / "Pictures", home / "Videos", home / "Documents" / "Jan", home / "Desktop", home / "Downloads", home / "OneDrive" / "Pictures", home / "OneDrive" / "Desktop") if p.exists()]
                files = await asyncio.to_thread(own, what, kinds, days, n, roots)
        if not files:
            return ToolResult(False, f"nothing found for {what!r}" + (" on this PC (looked in Pictures, Videos, Desktop, Downloads and Documents\\Jan)" if where != "web" else " among the free pictures"))
        ctx.assistant._show_task = asyncio.create_task(ctx.assistant.duo._tell(shown(files, names), what))
        return ToolResult(True, f"{len(files)} shown in the chat: " + "; ".join((names or [f.name for f in files])) + ". The owner sees them; say one short sentence at most.")
