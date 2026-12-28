"""The remainder: watching for things, routines, and looking back at a day."""

from __future__ import annotations

import asyncio
import glob
import json
import time
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_last(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    HOME = Path.home()

    @reg.tool("wait_for_file",
              "Wait until a file appears or stops growing -- for a download, an export, "
              "or something another program is writing.",
              _obj({"path": STR, "timeout": NUM, "settled": BOOL}, ["path"]),
              Tier.SAFE)
    async def wait_for_file(path: str, timeout: float = 60.0,
                            settled: bool = True) -> ToolResult:
        p = Path(path)
        deadline = time.time() + max(2.0, min(float(timeout), 900.0))
        appeared = p.exists()
        while time.time() < deadline:
            if p.exists():
                if not appeared:
                    appeared = True
                if not settled:
                    return ToolResult(True, f"{p.name} exists "
                                            f"({p.stat().st_size:,} bytes).")
                size1 = p.stat().st_size
                await asyncio.sleep(1.2)
                if not p.exists():
                    continue
                if p.stat().st_size == size1 and size1 > 0:
                    return ToolResult(True, f"{p.name} is finished writing "
                                            f"({size1:,} bytes).")
                continue
            await asyncio.sleep(0.6)
        if appeared:
            return ToolResult(False, f"{p.name} appeared but was still growing "
                                     f"after {timeout:.0f}s.")
        return ToolResult(False, f"{p.name} did not appear within {timeout:.0f}s.")

    @reg.tool("watch_downloads",
              "Wait for a new file to land in the Downloads folder and report what it is.",
              _obj({"timeout": NUM}), Tier.SAFE)
    async def watch_downloads(timeout: float = 120.0) -> ToolResult:
        d = HOME / "Downloads"
        if not d.is_dir():
            return ToolResult(False, "there is no Downloads folder.")
        before = {p.name for p in d.iterdir()}
        deadline = time.time() + max(5.0, min(float(timeout), 900.0))
        while time.time() < deadline:
            await asyncio.sleep(1.0)
            now = {p.name for p in d.iterdir()}
            fresh = [n for n in now - before
                     if not n.endswith((".crdownload", ".part", ".tmp"))]
            if fresh:
                rows = []
                for n in fresh:
                    q = d / n
                    try:
                        rows.append(f"  {n}  ({q.stat().st_size / 1024:.0f} KB)")
                    except OSError:
                        continue
                return ToolResult(True, f"{len(fresh)} new file(s) in Downloads:\n"
                                  + "\n".join(rows))
        return ToolResult(False, f"nothing new arrived within {timeout:.0f}s.")

    @reg.tool("list_routines",
              "Things Jan does on a schedule by itself.",
              _obj({}), Tier.SAFE)
    def list_routines() -> ToolResult:
        rows = cfg.get("scheduler.routines", []) or []
        if not rows:
            return ToolResult(True, "no routines are set up. "
                                    "schedule_task makes a scheduled task.")
        body = [f"{len(rows)} routine(s):"]
        for r in rows:
            if isinstance(r, dict):
                body.append(f"  {r.get('name', '?'):<20} {str(r.get('when') or r.get('at') or '?'):<14} "
                            f"{str(r.get('prompt', ''))[:60]}")
        enabled = cfg.get("scheduler.enabled", True)
        if not enabled:
            body.append("\n(the scheduler is switched off, so none of these run)")
        return ToolResult(True, "\n".join(body))

    @reg.tool("remove_routine", "Stop one of Jan's scheduled routines.",
              _obj({"name": STR}, ["name"]), Tier.WRITE)
    def remove_routine(name: str) -> ToolResult:
        rows = list(cfg.get("scheduler.routines", []) or [])
        keep = [r for r in rows
                if not (isinstance(r, dict) and r.get("name") == name.strip())]
        if len(keep) == len(rows):
            return ToolResult(False, f"no routine called {name!r}.")
        cfg.set("scheduler.routines", keep, persist=True)
        if ctx.assistant._scheduler is not None:
            ctx.assistant._scheduler.reload()
        return ToolResult(True, f"removed {name!r}. {len(keep)} left.")

    @reg.tool("day_review",
              "What happened today, from Jan's own record: what was asked, what was done, "
              "what failed, and how long it took.",
              _obj({"when": STR}), Tier.SAFE)
    def day_review(when: str = "") -> ToolResult:
        day = (when or date.today().isoformat())[:10]
        f = Path(str(cfg.get("paths.logs"))) / "events" / f"{day}.ndjson"
        if not f.is_file():
            return ToolResult(True, f"no record for {day}.")
        ev = []
        try:
            with open(f, encoding="utf-8", errors="replace") as fh:
                for line in fh:
                    try:
                        e = json.loads(line)
                        if "ts" in e:
                            ev.append(e)
                    except Exception:
                        continue
        except OSError as e:
            return ToolResult(False, f"could not read the record: {e}")
        if not ev:
            return ToolResult(True, f"the record for {day} is empty.")
        D = lambda e: e.get("data") or {}
        asks = [D(e).get("text", "") for e in ev if e["type"] == "user_input"]
        tools = Counter(D(e).get("name") for e in ev if e["type"] == "tool_call"
                        and D(e).get("name"))
        errs = [str(D(e).get("text", ""))[:90] for e in ev if e["type"] == "error"]
        first, last = ev[0]["ts"], ev[-1]["ts"]
        body = [f"{day}: {len(asks)} request(s) between "
                f"{datetime.fromtimestamp(first):%H:%M} and "
                f"{datetime.fromtimestamp(last):%H:%M}"]
        if asks:
            body.append("")
            body.append("asked for:")
            for a in asks[:12]:
                if a.strip():
                    body.append(f"  {a[:100]}")
            if len(asks) > 12:
                body.append(f"  ... and {len(asks) - 12} more")
        if tools:
            body.append("")
            body.append(f"used {sum(tools.values())} tool call(s), most often: "
                        + ", ".join(f"{k} ({v})" for k, v in tools.most_common(6)))
        if errs:
            body.append("")
            body.append(f"{len(errs)} error(s):")
            body += [f"  {e}" for e in errs[:6]]
        return ToolResult(True, "\n".join(body))

    @reg.tool("list_backups",
              "Backups Jan has made, newest first, with their size.",
              _obj({"where": STR}), Tier.SAFE)
    def list_backups(where: str = "") -> ToolResult:
        d = Path(where) if where else HOME / "Backups"
        if not d.is_dir():
            return ToolResult(True, f"no backups folder at {d}. "
                                    f"backup_folder and backup_jan create one.")
        rows = []
        for p in d.glob("*.zip"):
            try:
                rows.append((p.stat().st_mtime, p))
            except OSError:
                continue
        if not rows:
            return ToolResult(True, f"no backups in {d}.")
        rows.sort(reverse=True)
        total = sum(p.stat().st_size for _t, p in rows)
        body = [f"{len(rows)} backup(s) in {d}, {total / 1024**2:.0f} MB in all:"]
        for mtime, p in rows[:20]:
            age = (time.time() - mtime) / 86400
            body.append(f"  {datetime.fromtimestamp(mtime):%Y-%m-%d %H:%M}  "
                        f"{p.stat().st_size / 1024**2:7.1f} MB  {p.name}"
                        + (f"   ({age:.0f} days old)" if age > 7 else ""))
        newest = (time.time() - rows[0][0]) / 86400
        if newest > 7:
            body.append(f"\nThe newest is {newest:.0f} days old.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("contact_sheet",
              "Put the pictures in a folder onto one sheet, so a lot of them can be "
              "looked at together.",
              _obj({"folder": STR, "columns": INT, "out": STR}, ["folder"]),
              Tier.WRITE)
    async def contact_sheet(folder: str, columns: int = 4,
                            out: str = "") -> ToolResult:
        try:
            from PIL import Image
        except ImportError:
            return ToolResult(False, "Pillow is not installed.")
        d = Path(folder)
        if not d.is_dir():
            return ToolResult(False, f"no such folder: {d}")
        exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp", ".gif"}
        pics = sorted(p for p in d.iterdir()
                      if p.is_file() and p.suffix.lower() in exts
                      and "contact-sheet" not in p.stem)
        if not pics:
            return ToolResult(False, f"no pictures in {d}.")
        cols = max(1, min(int(columns), 8))
        cell = 320
        dest = Path(out) if out else d / "contact-sheet.jpg"

        def _do():
            n = len(pics)
            rows = (n + cols - 1) // cols
            sheet = Image.new("RGB", (cols * cell, rows * cell), (250, 250, 250))
            placed = 0
            for i, p in enumerate(pics):
                try:
                    with Image.open(p) as im:
                        im = im.convert("RGB")
                        im.thumbnail((cell - 8, cell - 8), Image.LANCZOS)
                        x = (i % cols) * cell + (cell - im.width) // 2
                        y = (i // cols) * cell + (cell - im.height) // 2
                        sheet.paste(im, (x, y))
                        placed += 1
                except Exception:
                    continue
            sheet.save(dest, quality=85, optimize=True)
            return placed, rows

        placed, rows = await asyncio.to_thread(_do)
        return ToolResult(True, f"{placed} of {len(pics)} picture(s) on a "
                                f"{cols}x{rows} sheet -> {dest} "
                                f"({dest.stat().st_size / 1024:.0f} KB)")

    @reg.tool("animate_images",
              "Make an animated GIF from the pictures in a folder, in name order.",
              _obj({"folder": STR, "ms_per_frame": INT, "width": INT, "out": STR},
                   ["folder"]), Tier.WRITE)
    async def animate_images(folder: str, ms_per_frame: int = 400,
                             width: int = 640, out: str = "") -> ToolResult:
        try:
            from PIL import Image
        except ImportError:
            return ToolResult(False, "Pillow is not installed.")
        d = Path(folder)
        if not d.is_dir():
            return ToolResult(False, f"no such folder: {d}")
        exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        pics = sorted(p for p in d.iterdir()
                      if p.is_file() and p.suffix.lower() in exts)
        if len(pics) < 2:
            return ToolResult(False, f"need at least two pictures; found "
                                     f"{len(pics)}.")
        dest = Path(out) if out else d / "animation.gif"

        def _do():
            frames = []
            for p in pics[:200]:
                try:
                    im = Image.open(p).convert("RGB")
                    if im.width > width:
                        im = im.resize((width, int(im.height * width / im.width)),
                                       Image.LANCZOS)
                    frames.append(im)
                except Exception:
                    continue
            if len(frames) < 2:
                return 0
            frames[0].save(dest, save_all=True, append_images=frames[1:],
                           duration=max(40, int(ms_per_frame)), loop=0,
                           optimize=True)
            return len(frames)

        n = await asyncio.to_thread(_do)
        if not n:
            return ToolResult(False, "the pictures could not be read.")
        return ToolResult(True, f"{n} frame(s) at {ms_per_frame}ms -> {dest} "
                                f"({dest.stat().st_size / 1024**2:.1f} MB)")

    @reg.tool("where_is",
              "Find where something lives on this machine -- a program, a folder, or one "
              "of Jan's own files. For 'where did that go'.",
              _obj({"what": STR}, ["what"]), Tier.SAFE)
    async def where_is(what: str) -> ToolResult:
        import shutil
        q = what.strip()
        body = []
        from ...kernel.jsonstate import load
        kept = load(Path(str(cfg.get("paths.logs"))).parent / "state" / "inventory.json", {}) or {}
        for name, v in kept.items():           # things the owner said where they keep
            if q and q.lower() in name.lower():
                v = v if isinstance(v, dict) else {"where": v}
                body.append(f"{name}: " + ", ".join(x for x in (str(v.get("where") or ""),
                            f"lent to {v['lent_to']}" if v.get("lent_to") else "") if x))
        from ...caps import trackers as T
        body += [f"{x['name']}: {x['where']}" for x in T.rows("things") if q and q.lower() in x["name"].lower()]
        exe = shutil.which(q)
        if exe:
            body.append(f"on PATH: {exe}")
        root = Path(str(cfg.get("paths.logs"))).parent
        known = {
            "config": root / "config", "vault": Path(str(cfg.get("paths.vault"))),
            "notebook": Path(str(cfg.get("paths.vault"))),
            "logs": Path(str(cfg.get("paths.logs"))),
            "database": Path(str(cfg.get("paths.db"))),
            "models": root / "models", "jan": root,
            "state": root / "state", "backups": Path.home() / "Backups",
            "secrets": root / "config" / "secrets.env",
            "vocabulary": root / "config" / "vocabulary.txt",
        }
        for name, p in known.items():
            if q.lower() in name:
                body.append(f"{name}: {p}" + ("" if p.exists() else "  (not there)"))
        places = [Path.home() / "Documents", Path.home() / "Downloads",
                  Path.home() / "Desktop", root]
        def _look():
            hits = []
            for d in places:
                if not d.is_dir():
                    continue
                try:
                    for p in list(d.glob(f"*{q}*"))[:6]:
                        hits.append(p)
                except OSError:
                    continue
            return hits
        hits = await asyncio.to_thread(_look)
        if hits:
            body.append("matching files and folders:")
            body += [f"  {p}" for p in hits[:10]]
        if not body:
            return ToolResult(False, f"could not find anything called {what!r}. "
                                     f"find_file searches the whole home folder.")
        return ToolResult(True, "\n".join(body))
