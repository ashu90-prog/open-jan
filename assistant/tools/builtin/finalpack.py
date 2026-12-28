"""The remaining gaps: things that came up often enough to be worth a tool."""

from __future__ import annotations

import asyncio
import os
import re
import time
from collections import Counter
from datetime import date, datetime, timedelta
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update
from ...kernel.shellsafe import ps_literal

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _ps(script: str, timeout: float = 60.0) -> tuple[bool, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-NonInteractive", "-Command", script,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return (proc.returncode == 0), (out or b"").decode("utf-8", "replace").strip()
    except Exception as e:
        return False, str(e)


def register_final(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    A = ctx.assistant
    HOME = Path.home()

    def S(n: str) -> Path:
        d = Path(str(cfg.get("paths.logs"))).parent / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / n

    # ---- text -----------------------------------------------------------
    @reg.tool("reverse_text", "Reverse text by character, word or line.",
              _obj({"text": STR, "by": STR}, ["text"]), Tier.SAFE)
    def reverse_text(text: str, by: str = "character") -> ToolResult:
        b = by.lower()
        if b.startswith("word"):
            out = " ".join(reversed(text.split()))
        elif b.startswith("line"):
            out = "\n".join(reversed(text.splitlines()))
        else:
            out = text[::-1]
        return ToolResult(True, out)

    @reg.tool("remove_duplicates_text",
              "Remove repeated lines or words from text, keeping the first of each.",
              _obj({"text": STR, "by": STR}, ["text"]), Tier.SAFE)
    def remove_duplicates_text(text: str, by: str = "line") -> ToolResult:
        if by.lower().startswith("word"):
            words = text.split()
            kept = list(dict.fromkeys(words))
            return ToolResult(True, f"{len(words) - len(kept)} duplicate word(s) "
                                    f"removed:\n" + " ".join(kept))
        lines = text.splitlines()
        kept = list(dict.fromkeys(l.rstrip() for l in lines))
        return ToolResult(True, f"{len(lines) - len(kept)} duplicate line(s) "
                                f"removed:\n" + "\n".join(kept))

    @reg.tool("indent_text", "Add or remove indentation from every line.",
              _obj({"text": STR, "spaces": INT, "remove": BOOL}, ["text"]),
              Tier.SAFE)
    def indent_text(text: str, spaces: int = 2, remove: bool = False) -> ToolResult:
        n = max(1, min(int(spaces), 16))
        if remove:
            out = "\n".join(re.sub(rf"^ {{1,{n}}}", "", l)
                            for l in text.splitlines())
        else:
            out = "\n".join((" " * n + l) if l.strip() else l
                            for l in text.splitlines())
        return ToolResult(True, out)

    @reg.tool("join_lines", "Join lines together with a separator.",
              _obj({"text": STR, "with_separator": STR, "quote": BOOL},
                   ["text"]), Tier.SAFE)
    def join_lines(text: str, with_separator: str = ", ",
                   quote: bool = False) -> ToolResult:
        parts = [l.strip() for l in text.splitlines() if l.strip()]
        if quote:
            parts = [f'"{p}"' for p in parts]
        return ToolResult(True, with_separator.join(parts))

    @reg.tool("split_text", "Split text on a separator, one piece a line.",
              _obj({"text": STR, "on": STR}, ["text"]), Tier.SAFE)
    def split_text(text: str, on: str = ",") -> ToolResult:
        parts = [p.strip() for p in text.split(on) if p.strip()]
        return ToolResult(True, f"{len(parts)} piece(s):\n"
                          + "\n".join(f"  {p}" for p in parts))

    @reg.tool("highlight_words",
              "Show which lines of a text contain any of several words, with the words "
              "marked.",
              _obj({"text": STR, "words": ARR}, ["text", "words"]), Tier.SAFE)
    def highlight_words(text: str, words: list) -> ToolResult:
        terms = [str(w) for w in (words or []) if str(w).strip()]
        if not terms:
            return ToolResult(False, "give at least one word.")
        rx = re.compile("|".join(re.escape(t) for t in terms), re.I)
        rows = [(i, l) for i, l in enumerate(text.splitlines(), 1) if rx.search(l)]
        if not rows:
            return ToolResult(False, f"none of {terms} appear.")
        counts = Counter(m.group(0).lower() for m in rx.finditer(text))
        body = [f"{len(rows)} line(s) contain them:"]
        for i, l in rows[:40]:
            marked = rx.sub(lambda m: f"[{m.group(0)}]", l)
            body.append(f"  {i}: {marked[:150]}")
        body.append("\ncounts: " + ", ".join(f"{k} x{v}"
                                             for k, v in counts.most_common()))
        return ToolResult(True, "\n".join(body))

    # ---- dates ------------------------------------------------------------
    @reg.tool("working_days",
              "Count working days between two dates, so a deadline can be planned.",
              _obj({"from_date": STR, "to_date": STR, "holidays": INT},
                   ["from_date"]), Tier.SAFE)
    def working_days(from_date: str, to_date: str = "",
                     holidays: int = 0) -> ToolResult:
        from .datapack import _parse_day
        a = _parse_day(from_date)
        b = _parse_day(to_date) if to_date else date.today()
        if a is None or b is None:
            return ToolResult(False, "could not read both dates.")
        if a > b:
            a, b = b, a
        days = (b - a).days
        work = sum(1 for i in range(days)
                   if (a + timedelta(days=i)).weekday() < 5) - max(0, int(holidays))
        return ToolResult(True, f"  {a.isoformat()} to {b.isoformat()}\n"
                                f"  {days} calendar days\n"
                                f"  {max(0, work)} working days"
                                + (f" (after {holidays} holiday(s))"
                                   if holidays else ""))

    @reg.tool("date_pattern",
              "List every occurrence of a repeating date -- every Monday, the 1st of "
              "each month -- from a start date.",
              _obj({"every": STR, "from_date": STR, "until": STR, "limit": INT},
                   ["every"]), Tier.SAFE)
    def date_pattern(every: str, from_date: str = "", until: str = "",
                     limit: int = 20) -> ToolResult:
        from .datapack import _parse_day
        start = _parse_day(from_date) if from_date else date.today()
        end = _parse_day(until) if until else None
        if start is None:
            return ToolResult(False, "could not read the start date.")
        n = max(1, min(int(limit), 100))
        e = every.strip().lower()
        out: list[date] = []
        names = ["monday", "tuesday", "wednesday", "thursday", "friday",
                 "saturday", "sunday"]
        weekday = next((i for i, nm in enumerate(names)
                        if len(e) >= 3 and nm.startswith(e[:3])), None)
        if weekday is not None:
            d = start + timedelta(days=(weekday - start.weekday()) % 7)
            while len(out) < n and (end is None or d <= end):
                out.append(d)
                d += timedelta(weeks=1)
        elif "month" in e:
            m = re.search(r"(\d{1,2})", e)
            day = int(m.group(1)) if m else 1
            y, mo = start.year, start.month
            guard = 0
            while len(out) < n and guard < 400:
                guard += 1
                try:
                    d = date(y, mo, day)
                    if d >= start and (end is None or d <= end):
                        out.append(d)
                    elif end is not None and d > end:
                        break
                except ValueError:
                    pass
                mo += 1
                if mo > 12:
                    mo, y = 1, y + 1
        elif "day" in e:
            d = start
            while len(out) < n and (end is None or d <= end):
                out.append(d)
                d += timedelta(days=1)
        else:
            return ToolResult(False, f"could not read {every!r}. Try 'monday', "
                                     f"'day', or 'month 15'.")
        if not out:
            return ToolResult(False, "no dates in that range.")
        return ToolResult(True, f"{len(out)} date(s):\n" + "\n".join(
            f"  {d.isoformat()} ({d:%a})" for d in out))

    @reg.tool("timezone_meeting",
              "Find hours that suit people in two places -- the overlap of two working "
              "days.",
              _obj({"place_a": STR, "place_b": STR}, ["place_a", "place_b"]),
              Tier.SAFE)
    def timezone_meeting(place_a: str, place_b: str) -> ToolResult:
        zones = {
            "utc": 0, "london": 0, "uk": 0, "paris": 1, "berlin": 1, "cairo": 2,
            "moscow": 3, "dubai": 4, "india": 5.5, "delhi": 5.5, "mumbai": 5.5,
            "bangalore": 5.5, "dhaka": 6, "bangkok": 7, "singapore": 8,
            "beijing": 8, "hong kong": 8, "tokyo": 9, "seoul": 9, "sydney": 11,
            "auckland": 13, "los angeles": -8, "san francisco": -8,
            "denver": -7, "chicago": -6, "new york": -5, "toronto": -5,
            "sao paulo": -3,
        }
        a, b = place_a.strip().lower(), place_b.strip().lower()
        missing = [x for x in (a, b) if x not in zones]
        if missing:
            return ToolResult(False, f"no offset known for {', '.join(missing)}. "
                                     f"Known: {', '.join(sorted(zones)[:14])}...")
        oa, ob = zones[a], zones[b]
        rows = []
        for hour_utc in range(24):
            ha = (hour_utc + oa) % 24
            hb = (hour_utc + ob) % 24
            if 9 <= ha < 20 and 9 <= hb < 20:
                rows.append((hour_utc, ha, hb))
        if not rows:
            return ToolResult(False, f"{place_a} and {place_b} have no "
                                     f"overlapping daytime hours -- one of them "
                                     f"will have to take it early or late.")
        body = [f"hours that suit both ({len(rows)}):",
                f"  {'UTC':>5}  {place_a[:12]:>12}  {place_b[:12]:>12}"]
        for hu, ha, hb in rows:
            body.append(f"  {hu:>3}:00  {ha:>9}:00  {hb:>9}:00")
        return ToolResult(True, "\n".join(body))

    # ---- system -----------------------------------------------------------
    @reg.tool("mute_toggle", "Mute or unmute the system sound.",
              _obj({}), Tier.INSTANT)
    def mute_toggle() -> ToolResult:
        import ctypes
        u = ctypes.windll.user32
        u.keybd_event(0xAD, 0, 0, 0)
        u.keybd_event(0xAD, 0, 2, 0)
        return ToolResult(True, "toggled mute.")

    @reg.tool("empty_clipboard", "Clear whatever is on the clipboard.",
              _obj({}), Tier.SAFE)
    async def empty_clipboard() -> ToolResult:
        # Set-Clipboard rejects an empty string outright, so clear it through
        # the Windows Forms clipboard instead.
        ok, out = await _ps(
            "Add-Type -AssemblyName System.Windows.Forms; "
            "[System.Windows.Forms.Clipboard]::Clear()")
        return ToolResult(ok, "the clipboard is empty." if ok
                          else f"could not clear it: {out[:150]}")

    @reg.tool("current_user",
              "Who is logged in and whether they have administrator rights.",
              _obj({}), Tier.SAFE)
    async def current_user() -> ToolResult:
        ok, out = await _ps(
            "$id = [Security.Principal.WindowsIdentity]::GetCurrent(); "
            "$p = New-Object Security.Principal.WindowsPrincipal($id); "
            "Write-Output $id.Name; "
            "Write-Output $p.IsInRole("
            "[Security.Principal.WindowsBuiltInRole]::Administrator)")
        lines = out.splitlines()
        name = lines[0] if lines else os.environ.get("USERNAME", "?")
        admin = len(lines) > 1 and lines[1].strip().lower() == "true"
        return ToolResult(True, f"  user:  {name}\n"
                                f"  admin: {'yes' if admin else 'no'}"
                          + ("" if admin else
                             "\n  Some tools need administrator rights and "
                             "will say so when they do."))

    @reg.tool("reboot_required",
              "Whether Windows is waiting for a restart to finish something.",
              _obj({}), Tier.SAFE)
    async def reboot_required() -> ToolResult:
        keys = [
            ("HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate"
             "\\Auto Update\\RebootRequired", "a Windows update"),
            ("HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Component "
             "Based Servicing\\RebootPending", "a component install"),
        ]
        reasons = []
        for key, why in keys:
            ok, out = await _ps(f"Test-Path {ps_literal(key)}")
            if ok and out.strip().lower() == "true":
                reasons.append(why)
        sm = ("HKLM:\\SYSTEM\\CurrentControlSet\\Control\\Session Manager")
        ok, out = await _ps(
            f"(Get-ItemProperty -Path {ps_literal(sm)} "
            f"-Name PendingFileRenameOperations "
            f"-ErrorAction SilentlyContinue).PendingFileRenameOperations")
        if ok and out.strip():
            reasons.append("files waiting to be renamed on restart")
        if not reasons:
            return ToolResult(True, "no restart is pending.")
        return ToolResult(False, "a restart is pending for:\n"
                          + "\n".join(f"  - {r}" for r in reasons))

    @reg.tool("open_settings",
              "Open a particular Windows settings page directly, rather than hunting "
              "through menus.",
              _obj({"page": STR}, ["page"]), Tier.INSTANT)
    def open_settings(page: str) -> ToolResult:
        pages = {
            "display": "display", "sound": "sound",
            "notifications": "notifications", "power": "powersleep",
            "battery": "batterysaver", "storage": "storagesense",
            "apps": "appsfeatures", "startup": "startupapps",
            "privacy": "privacy", "location": "privacy-location",
            "camera": "privacy-webcam", "microphone": "privacy-microphone",
            "update": "windowsupdate", "network": "network",
            "wifi": "network-wifi", "bluetooth": "bluetooth",
            "defaults": "defaultapps", "mouse": "mousetouchpad",
            "nightlight": "nightlight", "about": "about",
            "developers": "developers", "fonts": "fonts",
        }
        key = page.strip().lower()
        target = pages.get(key)
        if not target:
            near = [k for k in pages if key in k]
            return ToolResult(False, f"no page called {page!r}."
                              + (f" Did you mean: {', '.join(near)}?" if near
                                 else f" Try: {', '.join(sorted(pages)[:14])}..."))
        try:
            os.startfile(f"ms-settings:{target}")
        except Exception as e:
            return ToolResult(False, f"could not open it: {e}")
        return ToolResult(True, f"opened Windows settings: {key}")

    # ---- files ------------------------------------------------------------
    @reg.tool("quick_note_to_file",
              "Append a timestamped line to a plain text file -- the simplest possible "
              "running log.",
              _obj({"text": STR, "file": STR}, ["text"]), Tier.WRITE)
    def quick_note_to_file(text: str, file: str = "") -> ToolResult:
        p = Path(file) if file else (HOME / "Documents" / "jan-notes.txt")
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a", encoding="utf-8") as fh:
            fh.write(f"{datetime.now():%Y-%m-%d %H:%M}  {text}\n")
        with p.open(encoding="utf-8", errors="replace") as fh:
            lines = sum(1 for _ in fh)
        return ToolResult(True, f"appended to {p} ({lines} line(s) now).")

    @reg.tool("count_files_by_type",
              "How many files of each type are under a folder, and how much space each "
              "type takes.",
              _obj({"folder": STR, "top": INT}, ["folder"]), Tier.SAFE)
    async def count_files_by_type(folder: str, top: int = 20) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        skip = {".git", "node_modules", "__pycache__", ".venv"}

        def _scan():
            counts: Counter = Counter()
            sizes: Counter = Counter()
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in skip]
                for f in filenames:
                    ext = Path(f).suffix.lower() or "(none)"
                    counts[ext] += 1
                    try:
                        sizes[ext] += (Path(dirpath) / f).stat().st_size
                    except OSError:
                        pass
            return counts, sizes

        counts, sizes = await asyncio.to_thread(_scan)
        if not counts:
            return ToolResult(True, f"no files under {root}.")
        n = max(1, min(int(top), 60))
        body = [f"{sum(counts.values()):,} files under {root}:"]
        for ext, c in counts.most_common(n):
            body.append(f"  {ext:<12} {c:>7,} files  "
                        f"{sizes[ext] / 1024**2:>9,.1f} MB")
        return ToolResult(True, "\n".join(body))

    @reg.tool("compare_folder_sizes",
              "Which of two folders is bigger, and by how much.",
              _obj({"left": STR, "right": STR}, ["left", "right"]), Tier.SAFE)
    async def compare_folder_sizes(left: str, right: str) -> ToolResult:
        a, b = Path(left), Path(right)
        for q in (a, b):
            if not q.is_dir():
                return ToolResult(False, f"no such folder: {q}")

        def _size(root: Path):
            total = files = 0
            for dirpath, _d, filenames in os.walk(root):
                for f in filenames:
                    try:
                        total += (Path(dirpath) / f).stat().st_size
                        files += 1
                    except OSError:
                        pass
            return total, files

        (sa, fa), (sb, fb) = await asyncio.gather(
            asyncio.to_thread(_size, a), asyncio.to_thread(_size, b))
        bigger = a.name if sa > sb else b.name
        diff = abs(sa - sb)
        return ToolResult(True,
                          f"  {a.name}: {sa / 1024**2:,.1f} MB, {fa:,} files\n"
                          f"  {b.name}: {sb / 1024**2:,.1f} MB, {fb:,} files\n"
                          f"  {bigger} is larger by {diff / 1024**2:,.1f} MB")

    @reg.tool("whats_new_in_folder",
              "What has appeared in a folder since you last asked -- Jan remembers the "
              "last listing.",
              _obj({"folder": STR}, ["folder"]), Tier.SAFE)
    def whats_new_in_folder(folder: str) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        p = S("folder_snapshots.json")
        key = str(root.resolve())
        now = sorted(x.name for x in root.iterdir())
        rows = _load(p, {}) or {}
        before = (rows.get(key) or {}).get("names")
        when = (rows.get(key) or {}).get("at", "last time")
        _update(p, lambda cur: {**(cur or {}), key: {
            "names": now,
            "at": datetime.now().isoformat(timespec="minutes")}}, {})
        if before is None:
            return ToolResult(True, f"noted {len(now)} item(s) in {root}. "
                                    f"Ask again to see what has changed.")
        added = sorted(set(now) - set(before))
        gone = sorted(set(before) - set(now))
        if not added and not gone:
            return ToolResult(True, f"nothing has changed in {root} since {when}.")
        body = [f"since {when}:"]
        if added:
            body.append(f"  appeared ({len(added)}):")
            body += [f"    + {x}" for x in added[:20]]
        if gone:
            body.append(f"  gone ({len(gone)}):")
            body += [f"    - {x}" for x in gone[:20]]
        return ToolResult(True, "\n".join(body))

    @reg.tool("rename_with_date",
              "Rename files to start with the date they were made, so a folder sorts "
              "chronologically by name.",
              _obj({"folder": STR, "pattern": STR, "confirm": BOOL},
                   ["folder"]), Tier.DANGEROUS)
    async def rename_with_date(folder: str, pattern: str = "*",
                               confirm: bool = False) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        plan = []
        for p in root.glob(pattern):
            if not p.is_file():
                continue
            try:
                when = datetime.fromtimestamp(p.stat().st_mtime)
            except OSError:
                continue
            prefix = f"{when:%Y-%m-%d}"
            if p.stem.startswith(prefix):
                continue
            plan.append((p, root / f"{prefix} {p.name}"))
        if not plan:
            return ToolResult(True, f"nothing to rename in {root} -- already "
                                    f"dated, or no matches.")
        if not confirm:
            body = [f"{len(plan)} file(s) would be renamed:"]
            body += [f"  {o.name}  ->  {n.name}" for o, n in plan[:12]]
            body.append("\nNothing renamed. Call again with confirm.")
            return ToolResult(True, "\n".join(body))
        done, failed = 0, 0
        for o, n in plan:
            try:
                if n.exists():
                    failed += 1
                    continue
                o.rename(n)
                done += 1
            except OSError:
                failed += 1
        return ToolResult(True, f"renamed {done} file(s)"
                          + (f"; {failed} skipped (name already taken)"
                             if failed else "") + ".")

    # ---- notes and reading ------------------------------------------------
    @reg.tool("summarise_notes",
              "Pull the headings and first lines out of every note changed recently -- a "
              "quick read of what has been written.",
              _obj({"days": INT, "limit": INT}), Tier.SAFE)
    def summarise_notes(days: int = 7, limit: int = 12) -> ToolResult:
        vault = getattr(A, "vault", None)
        if vault is None:
            return ToolResult(False, "no notebook is configured.")
        cutoff = time.time() - max(1, int(days)) * 86400
        rows = []
        for p in vault.all_paths():
            try:
                if p.stat().st_mtime < cutoff:
                    continue
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            heads = re.findall(r"^#{1,3}\s+(.+)$", text, re.M)
            first = next((l.strip() for l in text.splitlines()
                          if l.strip()
                          and not l.startswith(("#", "---", "title:", "tags:"))),
                         "")
            rows.append((p.stat().st_mtime, p.stem, heads, first))
        if not rows:
            return ToolResult(True, f"no notes changed in the last {days} days.")
        rows.sort(reverse=True)
        n = max(1, min(int(limit), 40))
        body = [f"{len(rows)} note(s) changed in the last {days} days:"]
        for mtime, stem, heads, first in rows[:n]:
            body.append(f"  {datetime.fromtimestamp(mtime):%d %b}  {stem}")
            if heads:
                body.append(f"      sections: {', '.join(heads[:5])}")
            elif first:
                body.append(f"      {first[:100]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("estimate_reading_time",
              "How long something takes to read, skim or say aloud.",
              _obj({"text": STR, "path": STR, "words_per_minute": INT}), Tier.SAFE)
    def estimate_reading_time(text: str = "", path: str = "",
                              words_per_minute: int = 220) -> ToolResult:
        if path:
            p = Path(path)
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            text = p.read_text(encoding="utf-8", errors="replace")
        if not text:
            return ToolResult(False, "give text or a file.")
        words = len(re.findall(r"[\w'-]+", text))
        wpm = max(60, min(int(words_per_minute), 1000))
        return ToolResult(True,
                          f"  {words:,} words\n"
                          f"  reading at {wpm} wpm: {words / wpm:.0f} min\n"
                          f"  reading aloud (150 wpm): {words / 150:.0f} min\n"
                          f"  skimming (500 wpm): {words / 500:.0f} min")

    @reg.tool("compare_vocabulary",
              "Compare the vocabulary of two texts -- what one uses that the other does "
              "not. For checking a rewrite kept the substance.",
              _obj({"left": STR, "right": STR}, ["left", "right"]), Tier.SAFE)
    def compare_vocabulary(left: str, right: str) -> ToolResult:
        def words(t: str) -> Counter:
            p = Path(t)
            if p.is_file():
                t = p.read_text(encoding="utf-8", errors="replace")
            stop = set("""the a an and or but of to in on at for with is are was
                were be been it its this that these those as by from not if then
                so we you they he she do does did have has had will would can
                could there their them""".split())
            return Counter(w for w in re.findall(r"[a-z']{3,}", t.lower())
                           if w not in stop)
        a, b = words(left), words(right)
        if not a or not b:
            return ToolResult(False, "one of them has no words to compare.")
        only_a = [w for w, _c in a.most_common() if w not in b][:15]
        only_b = [w for w, _c in b.most_common() if w not in a][:15]
        overlap = len(set(a) & set(b)) / len(set(a) | set(b)) * 100
        return ToolResult(True,
                          f"  left:  {sum(a.values()):,} words, "
                          f"{len(a):,} distinct\n"
                          f"  right: {sum(b.values()):,} words, "
                          f"{len(b):,} distinct\n"
                          f"  vocabulary overlap: {overlap:.0f}%\n"
                          f"  only on the left:  {', '.join(only_a)}\n"
                          f"  only on the right: {', '.join(only_b)}")

    @reg.tool("tool_shortcuts",
              "The tools worth remembering for everyday use, grouped -- a short list out "
              "of hundreds.",
              _obj({}), Tier.SAFE)
    def tool_shortcuts() -> ToolResult:
        picks = {
            "when something is wrong": ["self_check", "system_health",
                                        "what_is_slow", "recent_errors",
                                        "jan_stats"],
            "finding things": ["find_file", "grep_file", "find_in_notes",
                               "search_tools", "where_is"],
            "big files": ["tail_file", "file_summary", "top_lines",
                          "hash_large_file", "sort_file"],
            "the screen": ["see_screen", "find_text_on_screen",
                           "wait_for_screen", "desktop_snapshot"],
            "keeping track": ["todo_add", "todo_list", "project_note",
                              "weekly_review", "quick_capture"],
            "school": ["revision_plan", "review_schedule", "exam_readiness",
                       "grade_calc", "practice_questions"],
            "safety": ["scan_for_secrets", "check_file_safety", "backup_jan",
                       "photo_metadata"],
            "memory": ["memory_report", "trim_memory", "memory_hogs"],
        }
        body = [f"a short list out of {len(A.tools.names())}:"]
        for group, names in picks.items():
            body.append(f"  {group}:")
            body.append("      " + ", ".join(names))
        body.append("\nsearch_tools finds anything else by what it does.")
        return ToolResult(True, "\n".join(body))
