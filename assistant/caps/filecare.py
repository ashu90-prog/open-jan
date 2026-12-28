"""Keeping a disk clean and files safe.

Ideas from Czkawka, dupeGuru, BleachBit, kondo, organize, PowerRename, New+,
TeraCopy-like verified copying, Everything (a name index), restic and Kopia
(backups that store each piece of data once). Things are moved to the recycle
bin, never erased, and every bulk move can be undone.
"""
import fnmatch
import hashlib
import itertools
import json
import os
import re
import shutil
import sqlite3
import threading
import time
import zipfile
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from . import trackers as T
from .core import TRIAL, Bad, cap, group, items, num
from .files import P, SKIP, free, size, walk
from .fixtures import _LOCK, made, room

group("file care")
W = {"_tier": "write"}
D = made("tree")
NO = itertools.count(1)
HAS = lambda g: len(str(g)) > 3
on = lambda: getattr(TRIAL, "on", False)


def fresh(name, **files):
    """A new folder with these files, for one example."""
    def make():
        with _LOCK:
            d = room() / f"{name}-{next(NO)}"
            d.mkdir()
            for k, v in files.items():
                p = d / k.replace("__", "/").replace("_dot_", ".")
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(v if isinstance(v, bytes) else v.encode())
            return str(d)
    return make


def state(name) -> Path:
    r = room() / "state" / str(threading.get_ident()) if on() or T.ROOT is None else T.ROOT.parent
    p = r / name
    p.parent.mkdir(parents=True, exist_ok=True)
    return p


def bin_(paths):
    """To the recycle bin (deleted outright only for our own check files)."""
    paths = [Path(p) for p in paths]
    if on():
        for p in paths:
            shutil.rmtree(p) if p.is_dir() else patient(p.unlink)
        return
    from win32com.shell import shell, shellcon
    for i in range(0, len(paths), 200):
        shell.SHFileOperation((0, shellcon.FO_DELETE, "\0".join(map(str, paths[i:i + 200])) + "\0", None,
                               shellcon.FOF_ALLOWUNDO | shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI, None, None))


def patient(fn, *a):
    """A virus scanner often holds a new file for a moment."""
    for i in range(12):
        try:
            return fn(*a)
        except PermissionError:
            if i == 11:
                raise Bad("another program is using that file") from None
            time.sleep(.25)


def digest(p, whole=True):
    h = hashlib.blake2b(digest_size=20)
    with open(p, "rb") as f:
        if whole:
            while b := f.read(1 << 20):
                h.update(b)
        else:
            h.update(f.read(65536))
    return h.hexdigest()


def moves_save(pairs):
    T.put("file-moves", pairs=[[str(a), str(b)] for a, b in pairs])


MAGIC = ((b"\x89PNG", "png"), (b"\xff\xd8\xff", "jpg"), (b"GIF8", "gif"), (b"%PDF", "pdf"), (b"PK\x03\x04", "zip"), (b"Rar!", "rar"),
         (b"7z\xbc\xaf", "7z"), (b"\x1f\x8b", "gz"), (b"MZ", "exe"), (b"ID3", "mp3"), (b"fLaC", "flac"), (b"OggS", "ogg"), (b"BM", "bmp"),
         (b"\x1aE\xdf\xa3", "mkv"), (b"SQLite format 3", "db"), (b"\xd0\xcf\x11\xe0", "doc"))
SAME = {"jpg": {"jpeg", "jfif", "jpe"}, "zip": {"docx", "xlsx", "pptx", "apk", "jar", "epub", "odt", "ods", "xpi", "whl", "cbz", "vsix", "msix", "appx", "nupkg", "aar", "ipa", "kmz", "sb3", "aia", "pbix", "xlsm", "dotx", "crx"},
        "exe": {"dll", "sys", "pyd", "scr", "ocx", "node", "cpl", "mui", "msstyles", "efi", "ax", "winmd", "tlb"}, "mkv": {"webm", "mka"}, "ogg": {"opus", "oga", "ogv"},
        "doc": {"xls", "ppt", "msi", "msg", "suo", "db", "msp", "mst"}, "db": {"sqlite", "sqlite3", "db3", "dat"}, "gz": {"tgz", "svgz", "gzip"}, "pdf": {"ai"}, "bmp": {"dib"}}


def real_kind(p):
    with open(p, "rb") as f:
        b = f.read(16)
    if b[4:8] == b"ftyp":
        return "heic" if b[8:11] in (b"hei", b"mif") else "mp4"
    if b[:4] == b"RIFF":
        return {b"WEBP": "webp", b"WAVE": "wav", b"AVI ": "avi"}.get(b[8:12], "")
    return next((k for m, k in MAGIC if b.startswith(m)), "")


@cap("Files whose ending does not match what is really inside, such as a .jpg that is a program or a .png that is a WebP. fix=true renames them (undoable).", "really exe", folder=fresh("wx", a_dot_jpg=b"MZ" + b"0" * 60, b_dot_png=b"\x89PNG0000"), **W)
def wrong_extensions(folder: str, fix: bool = False):
    o, mv = [], []
    for p, _s in walk(folder):
        e = p.suffix.lower().lstrip(".")
        try:
            k = real_kind(p)
        except OSError:
            continue
        if k == "mp4" and e in ("mov", "m4a", "m4v", "3gp", "m4b", "avif", "cr3", "f4v") or not e:
            continue
        if k and e != k and e not in SAME.get(k, ()) and e in {x for _m, x in MAGIC} | {y for v in SAME.values() for y in v} | {"mp4", "wav", "webp", "avi", "heic", "txt", "csv"}:
            o.append(f"{p}: really {k}" + ("  <- a program pretending to be something else" if k == "exe" else ""))
            if fix and k != "exe":
                n = free(p.with_suffix("." + k))
                p.rename(n)
                mv.append((p, n))
    if mv:
        moves_save(mv)
    return "\n".join(o[:80]) + (f"\nrenamed {len(mv)}" if mv else "") if o else "every file is what its name says"


@cap("Files that are damaged and will not open: pictures, PDFs, zips, Office files, sound and video.", "b.zip", folder=fresh("bk", b_dot_zip=b"PK\x03\x04broken", ok_dot_txt="fine"))
def broken_files(folder: str, seconds: int = 40):
    o, n, end = [], 0, time.time() + max(5, min(seconds, 300))
    for p, s in walk(folder, seconds):
        e = p.suffix.lower()
        try:
            if s.st_size == 0:
                continue
            if e in (".jpg", ".jpeg", ".png", ".gif", ".webp", ".bmp", ".tiff"):
                from PIL import Image
                with Image.open(p) as im:
                    im.load()
            elif e in (".zip", ".docx", ".xlsx", ".pptx", ".epub", ".apk", ".jar"):
                with zipfile.ZipFile(p) as z:
                    if s.st_size < 300e6 and (b := z.testzip()):
                        raise ValueError(f"{b} inside is damaged")
            elif e == ".pdf":
                from pypdf import PdfReader
                len(PdfReader(str(p)).pages)
            elif e in (".mp4", ".mkv", ".mov", ".avi", ".webm", ".mp3", ".wav", ".flac", ".m4a", ".ogg"):
                import av
                with av.open(str(p)) as c:
                    next(c.decode(c.streams[0]))
            else:
                continue
        except Exception as x:
            o.append(f"{p}: {str(x)[:80] or type(x).__name__}")
        n += 1
        if time.time() > end:
            break
    return "\n".join(o[:80]) + f"\n{len(o)} damaged of {n} opened" if o else f"all {n} files that could be tested open properly"


@cap("The same song saved twice under different names or formats, matched by the tags inside and the length.", "no repeated songs", folder=D)
def same_music(folder: str):
    import av
    k = defaultdict(list)
    for p, s in walk(folder):
        if p.suffix.lower() in (".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav", ".wma"):
            try:
                with av.open(str(p)) as c:
                    m = {a.lower(): b for a, b in {**c.metadata, **c.streams[0].metadata}.items()}
                    d = round(float(c.duration or 0) / 1e6)
            except Exception:
                continue
            t = m.get("title") or re.sub(r"^\d+[\s.-]+|\(\d+\)|\bcopy\b|\b(320|128) ?kbps\b", "", p.stem, flags=re.I)
            k[re.sub(r"[^\w]", "", t.lower())].append((d, s.st_size, p, m.get("artist", "")))
    o = []
    for v in k.values():
        v.sort(key=lambda x: x[0])
        for i in range(len(v) - 1):
            if v[i + 1][0] - v[i][0] <= 3:
                o.append("\n".join(f"{size(x[1]):>9}  {x[0] // 60}:{x[0] % 60:02}  {x[2]}" for x in v[i:i + 2]))
    return "\n\n".join(o[:40]) or "no repeated songs found"


@cap("Videos that look the same though the files differ (other size, format or name). Compares pictures taken through each video.", "no videos", folder=D)
def similar_videos(folder: str, seconds: int = 60):
    import av
    pr = []
    end = time.time() + min(seconds, 300)
    for p, s in walk(folder):
        if p.suffix.lower() in (".mp4", ".mkv", ".mov", ".avi", ".webm", ".m4v", ".3gp") and time.time() < end:
            try:
                with av.open(str(p)) as c:
                    d, h = float(c.duration or 0) / 1e6, []
                    for f in (.2, .5, .8):
                        c.seek(int(d * f * 1e6))
                        im = next(c.decode(video=0)).to_image().convert("L").resize((9, 8))
                        b = im.tobytes()
                        h += [b[i] > b[i + 1] for y in range(8) for i in range(y * 9, y * 9 + 8)]
                pr.append((p, s.st_size, d, h))
            except Exception:
                continue
    if not pr:
        return "no videos there"
    o = [f"{size(a[1]):>9}  {a[0]}\n{size(b[1]):>9}  {b[0]}" for i, a in enumerate(pr) for b in pr[i + 1:]
         if abs(a[2] - b[2]) < max(2, a[2] * .03) and sum(x != y for x, y in zip(a[3], b[3])) < 26]
    return "\n\n".join(o[:30]) or f"{len(pr)} videos, none alike"


@cap("Whole folders that hold exactly the same files, so one of them can go.", "same", folder=fresh("df", x__a_dot_txt="1", x__b_dot_txt="2", y__a_dot_txt="1", y__b_dot_txt="2"))
def duplicate_folders(folder: str):
    f = defaultdict(list)
    root = P(folder, True)
    for p, s in walk(folder, 40):
        for q in p.parents:
            if q == root or root not in q.parents:
                break
            f[q].append((str(p.relative_to(q)), s.st_size, p))
    k = defaultdict(list)
    for q, v in f.items():
        k[tuple(sorted(x[:2] for x in v))].append(q)
    o, seen = [], set()
    for sig, v in sorted(k.items(), key=lambda x: -sum(y[1] for y in x[0])):
        if len(v) < 2 or not sum(x[1] for x in sig) or any(a in b.parents for a in v for b in v):
            continue
        g = defaultdict(list)
        for q in v:
            if any(z in seen for z in q.parents):
                continue
            g[hashlib.sha1("".join(digest(x[2], False) for x in sorted(f[q])).encode()).hexdigest()].append(q)
        for r in g.values():
            if len(r) > 1:
                seen.update(r)
                o.append(f"same {len(sig)} files, {size(sum(x[1] for x in sig))}:\n" + "\n".join(f"  {q}" for q in r))
    return "\n".join(o[:30]) or "no two folders hold the same files"


JUNK = (("temp files", "%TEMP%"), ("Windows temp", r"%WINDIR%\Temp"), ("Chrome cache", r"%LOCALAPPDATA%\Google\Chrome\User Data\Default\Cache"),
        ("Edge cache", r"%LOCALAPPDATA%\Microsoft\Edge\User Data\Default\Cache"), ("Brave cache", r"%LOCALAPPDATA%\BraveSoftware\Brave-Browser\User Data\Default\Cache"),
        ("crash dumps", r"%LOCALAPPDATA%\CrashDumps"), ("error reports", r"%PROGRAMDATA%\Microsoft\Windows\WER\ReportArchive"), ("pip cache", r"%LOCALAPPDATA%\pip\Cache"),
        ("npm cache", r"%LOCALAPPDATA%\npm-cache"), ("uv cache", r"%LOCALAPPDATA%\uv\cache"), ("Gradle cache", r"%USERPROFILE%\.gradle\caches"), ("thumbnail pictures", r"%LOCALAPPDATA%\Microsoft\Windows\Explorer"),
        ("shader cache", r"%LOCALAPPDATA%\D3DSCache"), ("NVIDIA shader cache", r"%LOCALAPPDATA%\NVIDIA\DXCache"), ("Teams cache", r"%APPDATA%\Microsoft\Teams\Cache"),
        ("Discord cache", r"%APPDATA%\discord\Cache"), ("Spotify cache", r"%LOCALAPPDATA%\Spotify\Storage"), ("VS Code cache", r"%APPDATA%\Code\CachedData"), ("Windows Update downloads", r"%WINDIR%\SoftwareDistribution\Download"))


def total(d, end):
    t = n = 0
    st = [str(d)]
    while st and time.time() < end:
        try:
            for e in os.scandir(st.pop()):
                if e.is_dir(follow_symlinks=False):
                    st.append(e.path)
                elif e.is_file(follow_symlinks=False):
                    t += e.stat(follow_symlinks=False).st_size
                    n += 1
        except OSError:
            pass
    return t, n


@cap("How much space junk takes: temp files, browser, app and developer caches, crash dumps, update downloads. Only looks; junk_clean clears.", HAS, seconds=8)
def junk_report(seconds: int = 30):
    from concurrent.futures import ThreadPoolExecutor
    end = time.time() + max(3, min(seconds, 90))
    c = [(n, Path(os.path.expandvars(p))) for n, p in JUNK]
    c = [(n, p) for n, p in c if p.is_dir()]
    with ThreadPoolExecutor(6) as ex:
        r = list(ex.map(lambda x: (*total(x[1], end), x[0]), c))
    r.sort(reverse=True)
    return "\n".join(f"{size(t):>9}  {n}  ({k:,} files)" for t, k, n in r if t > 1e6) + f"\n{size(sum(x[0] for x in r))} in all" + ("; still counting when the time ran out" if time.time() > end else "")


@cap("Clear one kind of junk from junk_report by its name (such as 'temp files' or 'pip cache'). Only files older than the days given; files in use are left.", "cleared", kind="check", older_than_days=0, _tier="exec")
def junk_clean(kind: str, older_than_days: int = 2):
    if on():
        d = Path(fresh("jc", a_dot_tmp="xxxx")())
        c = [("check", d)]
    else:
        c = [(n, Path(os.path.expandvars(p))) for n, p in JUNK if kind.lower() in n.lower()]
        if len(c) != 1:
            raise Bad("say which one: " + ", ".join(n for n, _p in (c or JUNK)))
    n, d = c[0]
    from ..desktop import sizes
    sizes._kept.clear()
    t = k = 0
    old = time.time() - older_than_days * 86400
    for r, _s, fs in os.walk(d, topdown=False):
        for f in fs:
            p = Path(r) / f
            if n.startswith("thumbnail") and not f.startswith("thumbcache"):
                continue
            try:
                s = p.lstat()
                if s.st_mtime <= old:
                    p.unlink()
                    t, k = t + s.st_size, k + 1
            except OSError:
                continue
        try:
            if Path(r) != d:
                Path(r).rmdir()
        except OSError:
            pass
    return f"{n}: cleared {k:,} files, {size(t)}"


DEV = {"node_modules": "package.json", ".venv": "", "venv": "", "__pycache__": "", "target": "Cargo.toml", ".next": "", ".gradle": "", "build": "build.gradle|build.gradle.kts|pubspec.yaml|setup.py|pyproject.toml",
       "dist": "package.json", ".dart_tool": "", ".pytest_cache": "", ".mypy_cache": "", ".turbo": "", ".parcel-cache": "", ".nuxt": "", "bin": "*.csproj", "obj": "*.csproj"}


def dev_dirs(folder, seconds):
    end = time.time() + seconds
    for d, sub, _f in os.walk(P(folder, True)):
        for s in list(sub):
            if s in DEV:
                need = DEV[s]
                if not need or any(list(Path(d).glob(x)) for x in need.split("|")):
                    sub.remove(s)
                    yield Path(d) / s
            elif s in (".git", "AppData", "$RECYCLE.BIN"):
                sub.remove(s)
        if time.time() > end:
            return


@cap("Rebuildable developer folders (node_modules, virtual environments, build output) under a folder, with size and when the project was last worked on.", "node_modules", folder=fresh("dj", p__package_dot_json="{}", p__node_modules__a_dot_js="x" * 2000))
def dev_junk(folder: str, seconds: int = 40):
    o, end = [], time.time() + min(seconds, 200)
    for d in dev_dirs(folder, seconds):
        t = total(d, end)[0]
        try:
            last = max((x.stat().st_mtime for x in d.parent.iterdir() if x.is_file()), default=d.stat().st_mtime)
        except OSError:
            last = time.time()
        o.append((t, d, last))
    o.sort(key=lambda x: -x[0])
    return "\n".join(f"{size(t):>9}  {(time.time() - m) / 86400:4.0f} days  {d}" for t, d, m in o[:50]) + f"\n{size(sum(x[0] for x in o))} could be rebuilt" if o else "nothing rebuildable there"


@cap("Move rebuildable developer folders of projects untouched for some days to the recycle bin. Code is never touched.", "node_modules", folder=fresh("dk", p__package_dot_json="{}", p__node_modules__a_dot_js="x"), idle_days=0, _tier="exec")
def dev_junk_clean(folder: str, idle_days: int = 60):
    go = []
    for d in dev_dirs(folder, 60):
        try:
            m = max((x.stat().st_mtime for x in d.parent.iterdir() if x.is_file()), default=0)
        except OSError:
            continue
        if max(0, time.time() - m) / 86400 >= idle_days:
            go.append(d)
    if go:
        bin_(go)
    return f"{len(go)} folders in the recycle bin:\n" + "\n".join(map(str, go[:40])) if go else f"no project there has been idle for {idle_days} days"


@cap("Old versions of the same document lying side by side, such as report, report (1), report final, report v2. Shows the newest of each.", "newest", folder=fresh("ov", report_dot_txt="1", **{"report (1)_dot_txt": "2", "report final_dot_txt": "3"}))
def old_versions(folder: str):
    g = defaultdict(list)
    for p, s in walk(folder):
        k = p.stem
        for _ in range(3):
            k = re.sub(r"(?i)[\s_-]*(\(\d+\)|\bcopy\b( of)?|\bfinal\b|\bnew\b|\blatest\b|\bold\b|\bv ?\d+(\.\d+)*|\bdraft\b|\bedited\b|- copy)\s*$", "", k).strip(" _-")
        if k:
            g[(p.parent, k.lower(), p.suffix.lower())].append((s.st_mtime, s.st_size, p))
    o = []
    for v in g.values():
        if len(v) > 1:
            v.sort(reverse=True)
            o.append(f"newest {v[0][2]}\n" + "\n".join(f"  older {datetime.fromtimestamp(m):%d %b %Y}  {size(z)}  {p.name}" for m, z, p in v[1:]))
    return "\n".join(o[:50]) or "no document has older versions beside it"


@cap("Files and folders whose full path is too long for some Windows programs, longest first.", "no path", folder=D)
def long_paths(folder: str, limit: int = 240):
    o = sorted(((len(str(p)), p) for p, _s in walk(folder) if len(str(p)) >= limit), reverse=True)
    return "\n".join(f"{n}  {p}" for n, p in o[:40]) or f"no path is longer than {limit}"


@cap("Remember what a folder looks like now, under a name, so folder_changed_since can tell what was added, changed or removed later.", "remembered", name="docs", folder=D, **W)
def folder_remember(name: str, folder: str):
    f = {str(p.relative_to(P(folder, True))): [s.st_size, int(s.st_mtime)] for p, s in walk(folder, 60)}
    q = state(f"folder-marks/{re.sub(r'[^A-Za-z0-9-]+', '-', name)}.json")
    q.write_text(json.dumps({"folder": str(P(folder, True)), "on": time.time(), "files": f}), encoding="utf-8")
    return f"remembered {len(f)} files of {folder} as {name}"


@cap("What was added, changed or removed in a folder since folder_remember.", "added new.txt", name="mark", _=lambda: (lambda d: (folder_remember("mark", d), (Path(d) / "new.txt").write_text("x")))(fresh("fr", a_dot_txt="1")()))
def folder_changed_since(name: str, _=None):
    q = state(f"folder-marks/{re.sub(r'[^A-Za-z0-9-]+', '-', name)}.json")
    if not q.exists():
        raise Bad(f"no folder was remembered as {name}")
    d = json.loads(q.read_text(encoding="utf-8"))
    root, was = Path(d["folder"]), d["files"]
    now = {str(p.relative_to(root)): [s.st_size, int(s.st_mtime)] for p, s in walk(root, 60)}
    o = [f"added {k}" for k in now if k not in was] + [f"changed {k} ({size(was[k][0])} to {size(v[0])})" for k, v in now.items() if k in was and was[k] != v] + [f"removed {k}" for k in was if k not in now]
    return f"since {datetime.fromtimestamp(d['on']):%d %b %H:%M}: {len(o)} changes\n" + "\n".join(o[:100]) if o else "nothing has changed"


# --- rules, as in `organize` --------------------------------------------------------------------

@cap("Add a tidying rule for a folder: files matching a pattern (*.pdf, *invoice*) that are older than some days go to another folder. {year} {month} {kind} work in the target. Run them with tidy_rules_run.", "rule 1", folder=D, pattern="*.txt", to="Sorted/{kind}", **W)
def tidy_rule_add(folder: str, pattern: str, to: str, older_than_days: int = 0):
    r = T.put("tidy-rules", name=f"{pattern} in {P(folder, True)}", folder=str(P(folder, True)), pattern=pattern, to=to, days=older_than_days)
    return f"rule {r['id']}: {pattern} from {folder} to {to}" + (f" after {older_than_days} days" if older_than_days else "")


@cap("The tidying rules you have set.", HAS)
def tidy_rules():
    return "\n".join(f"#{r['id']} {r['pattern']} from {r['folder']} to {r['to']}" + (f" after {r['days']} days" if r["days"] else "") for r in T.rows("tidy-rules")) or "no rules yet; add one with tidy_rule_add"


@cap("Remove a tidying rule by its number.", "removed", rule="1", _=lambda: tidy_rule_add(D(), "*.x", "y"), **W)
def tidy_rule_remove(rule: str, _=None):
    return f"removed: {T.edit('tidy-rules', rule, lambda r: None)['name']}"


@cap("Run the tidying rules. preview=true (the default) only shows what would move. Undo with file_moves_undo.", "a.txt", preview=False, _=lambda: tidy_rule_add(fresh("tr", a_dot_txt="1")(), "*.txt", "Text/{year}"), **W)
def tidy_rules_run(preview: bool = True, _=None):
    mv = []
    for r in T.rows("tidy-rules"):
        d = Path(r["folder"])
        if not d.is_dir():
            continue
        for p in d.iterdir():
            if p.is_file() and any(fnmatch.fnmatch(p.name.lower(), x.strip().lower()) for x in r["pattern"].split(",")):
                m = datetime.fromtimestamp(p.stat().st_mtime)
                if (datetime.now() - m).days < r["days"]:
                    continue
                to = Path(os.path.expandvars(r["to"].replace("{year}", f"{m:%Y}").replace("{month}", f"{m:%m %B}").replace("{kind}", p.suffix.lstrip(".").lower() or "other"))).expanduser()
                to = to if to.is_absolute() else d / to
                if to != p.parent:
                    mv.append((p, to / p.name))
    if not mv:
        return "nothing matches the rules now"
    if not preview:
        done = []
        for a, b in mv:
            b.parent.mkdir(parents=True, exist_ok=True)
            b = free(b)
            try:
                shutil.move(str(a), b)
                done.append((a, b))
            except OSError:
                continue
        moves_save(done)
        mv = done
    return ("would move" if preview else "moved") + f" {len(mv)}:\n" + "\n".join(f"{a.name} -> {b.parent}" for a, b in mv[:60])


@cap("Undo the last bulk move or rename made by the tidying tools.", "put back", _=lambda: (tidy_rule_add(fresh("tu", z_dot_txt="1")(), "*.txt", "T"), tidy_rules_run(False)), **W)
def file_moves_undo(_=None):
    r = T.rows("file-moves")
    if not r:
        raise Bad("there is nothing to undo")
    n, left = 0, []
    for a, b in r[-1]["pairs"]:
        if Path(b).exists() and not Path(a).exists():
            Path(a).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(b, a)
            n += 1
        else:
            left.append(Path(b).name)
    T.edit("file-moves", r[-1]["id"], lambda x: None)
    return f"put back {n} files" + (f"; could not put back {', '.join(left[:5])}" if left else "")


# --- copying with proof --------------------------------------------------------------------------

@cap("Copy a file or folder and then read both sides back to prove every byte arrived. Carries on past files already copied.", "all match", source=fresh("cs2", a_dot_txt="1", e_dot_txt=""), to=lambda: str(room() / f"cv{next(NO)}"), **W)
def copy_verified(source: str, to: str):
    s = Path(os.path.expandvars(source)).expanduser()
    if not s.exists():
        raise Bad(f"there is no {s}")
    d = Path(os.path.expandvars(to)).expanduser() / s.name
    if s.is_dir() and (d == s or s in d.parents):
        raise Bad("the copy would land inside the folder being copied")
    fs = [(s, d)] if s.is_file() else [(Path(r) / f, d / (Path(r) / f).relative_to(s)) for r, _x, ff in os.walk(s) for f in ff]
    need = sum(a.stat().st_size for a, _b in fs)
    d.parent.mkdir(parents=True, exist_ok=True)
    if shutil.disk_usage(d.parent).free < need:
        raise Bad(f"{size(need)} will not fit there")
    t, bad, had = time.time(), [], 0
    for a, b in fs:
        b.parent.mkdir(parents=True, exist_ok=True)
        h = digest(a)
        if b.exists():
            if digest(b) == h:
                had += 1
                continue
            bad.append(f"{b} already exists and is different; left alone")
            continue
        try:
            shutil.copy2(a, b)
            if digest(b) != h:
                bad.append(f"{a} does not match after copying")
        except OSError as e:
            bad.append(f"{a}: {e.strerror}")
    return f"{len(fs)} files, {size(need)} in {time.time() - t:.0f} s, " + ("all match" if not bad else f"{len(bad)} problems:\n" + "\n".join(bad[:20])) + (f" ({had} were there already)" if had else "")


@cap("Write a checksum list for a folder, so checksums_check can later prove nothing has rotted or changed.", "SHA256SUMS", folder=fresh("cs", a_dot_txt="1"), **W)
def checksums_make(folder: str):
    d = P(folder, True)
    o = []
    for p, _s in walk(folder, 300):
        if p.name != "SHA256SUMS.txt":
            with open(p, "rb") as f:
                o.append(f"{hashlib.file_digest(f, 'sha256').hexdigest()}  {p.relative_to(d).as_posix()}")
    (d / "SHA256SUMS.txt").write_text("\n".join(o) + "\n", encoding="utf-8")
    return f"{len(o)} files listed in {d / 'SHA256SUMS.txt'}"


@cap("Check a folder against its checksum list: which files changed, are missing or are new.", "1 fine", folder=lambda: (lambda d: (checksums_make(d), d)[1])(fresh("cc", a_dot_txt="1")()))
def checksums_check(folder: str):
    d = P(folder, True)
    f = d / "SHA256SUMS.txt"
    if not f.exists():
        raise Bad("there is no SHA256SUMS.txt there; make one with checksums_make")
    ok, bad, seen = 0, [], set()
    for ln in f.read_text(encoding="utf-8").splitlines():
        h, _, n = ln.partition("  ")
        seen.add(n)
        p = d / n
        if not p.exists():
            bad.append(f"missing {n}")
            continue
        with open(p, "rb") as g:
            if hashlib.file_digest(g, "sha256").hexdigest() == h.lower():
                ok += 1
            else:
                bad.append(f"changed {n}")
    bad += [f"new {p.relative_to(d).as_posix()}" for p, _s in walk(folder) if p.name != "SHA256SUMS.txt" and p.relative_to(d).as_posix() not in seen]
    return f"{ok} fine" + ("\n" + "\n".join(bad[:60]) if bad else ", nothing changed")


# --- zips ------------------------------------------------------------------------------------------

def ZIP():
    p = room() / f"z{next(NO)}.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("a.txt", "hello")
        z.writestr("in/b.txt", "world")
    return str(p)


@cap("Take one file out of a zip without unpacking the rest.", "b.txt", archive=ZIP, name="b.txt", **W)
def zip_take(archive: str, name: str, to: str = ""):
    with zipfile.ZipFile(P(archive)) as z:
        m = [i for i in z.infolist() if not i.is_dir() and name.lower() in i.filename.lower()]
        if not m:
            raise Bad(f"nothing in it is called {name}")
        o = []
        for i in m[:20]:
            q = free((Path(to).expanduser() if to else Path(archive).parent) / Path(i.filename).name)
            q.parent.mkdir(parents=True, exist_ok=True)
            with z.open(i) as a, open(q, "wb") as b:
                shutil.copyfileobj(a, b)
            o.append(str(q))
    return "\n".join(o)


@cap("Add files to an existing zip.", "added", archive=ZIP, files=lambda: str(Path(D()) / "a" / "one.txt"), **W)
def zip_add(archive: str, files: str):
    fs = [P(x) for x in items(files)]
    with zipfile.ZipFile(P(archive), "a", zipfile.ZIP_DEFLATED) as z:
        have = set(z.namelist())
        for f in fs:
            n = f.name
            if n in have:
                raise Bad(f"{n} is in the zip already; take it out first with zip_drop")
            z.write(f, n)
    return f"added {len(fs)} to {archive}"


@cap("Remove files from a zip by name or pattern. The old zip goes to the recycle bin.", "removed 1", archive=ZIP, pattern="a.txt", **W)
def zip_drop(archive: str, pattern: str):
    p = P(archive)
    t = p.with_name(p.name + ".new")
    k = 0
    with zipfile.ZipFile(p) as z, zipfile.ZipFile(t, "w", zipfile.ZIP_DEFLATED) as o:
        for i in z.infolist():
            if fnmatch.fnmatch(i.filename, pattern) or Path(i.filename).name == pattern:
                k += 1
            else:
                o.writestr(i, z.read(i))
    if not k:
        t.unlink()
        raise Bad(f"nothing in it matches {pattern}")
    bin_([p])
    patient(t.rename, p)
    return f"removed {k} from {p.name}"


@cap("Compare a zip with a folder: is everything safely inside, and what differs. Good before deleting the folder.", "missing from the zip", archive=ZIP, folder=D)
def zip_compare(archive: str, folder: str):
    import zlib
    d = P(folder, True)
    with zipfile.ZipFile(P(archive)) as z:
        inside = {i.filename: i for i in z.infolist() if not i.is_dir()}
    lead = d.name + "/" if inside and all(n.startswith(d.name + "/") for n in inside) else ""
    miss, diff, n = [], [], 0
    for p, s in walk(folder, 60):
        r = lead + p.relative_to(d).as_posix()
        n += 1
        i = inside.pop(r, None)
        if i is None:
            miss.append(r)
        elif i.file_size != s.st_size or i.CRC != zlib.crc32(p.read_bytes()):
            diff.append(r)
    if not miss and not diff:
        return f"all {n} files are in the zip and identical"
    return "\n".join([f"missing from the zip: {x}" for x in miss[:30]] + [f"different: {x}" for x in diff[:30]] + [f"only in the zip: {x}" for x in list(inside)[:10]])


@cap("Open a .tar, .tar.gz, .tgz, .tar.xz or .gz file into a folder.", "1 files", archive=lambda: TAR(), **W)
def tar_open(archive: str, to: str = ""):
    import tarfile
    p = P(archive)
    d = free(Path(to).expanduser() if to else p.parent / re.sub(r"(\.tar)?(\.(gz|xz|bz2|tgz|tar))$", "", p.name))
    d.mkdir(parents=True)
    try:
        with tarfile.open(p) as t:
            m = [x for x in t.getmembers() if x.isfile()]
            t.extractall(d, filter="data")
        return f"{len(m)} files in {d}"
    except tarfile.ReadError:
        import gzip
        d.rmdir()
        q = free(p.with_suffix(""))
        with gzip.open(p) as a, open(q, "wb") as b:
            shutil.copyfileobj(a, b)
        return f"1 files: {q}"


def TAR():
    import tarfile
    p = room() / f"t{next(NO)}.tar.gz"
    with tarfile.open(p, "w:gz") as t:
        t.add(str(Path(D()) / "a" / "one.txt"), "one.txt")
    return str(p)


# --- folder templates, as in New+ -----------------------------------------------------------------

@cap("Save a folder's structure and starter files as a template you can stamp out again.", "saved", name="project", folder=D, **W)
def folder_template_save(name: str, folder: str):
    fs = {}
    for p, s in walk(folder):
        if s.st_size > 2e6:
            continue
        try:
            fs[p.relative_to(P(folder, True)).as_posix()] = p.read_text(encoding="utf-8")
        except (UnicodeDecodeError, OSError):
            continue
    ds = [Path(d).relative_to(P(folder, True)).as_posix() for d, _s, _f in os.walk(P(folder, True))][1:500]
    state(f"folder-templates/{re.sub(r'[^A-Za-z0-9-]+', '-', name)}.json").write_text(json.dumps({"dirs": ds, "files": fs}), encoding="utf-8")
    return f"saved {name}: {len(ds)} folders, {len(fs)} text files"


@cap("Make a new folder from a saved template. {name}, {date} and {year} are filled in inside file names and text.", "made", template="kit", name="Alpha", where=lambda: str(room()), _=lambda: folder_template_save("kit", D()), **W)
def folder_from_template(template: str, name: str, where: str, _=None):
    q = state(f"folder-templates/{re.sub(r'[^A-Za-z0-9-]+', '-', template)}.json")
    if not q.exists():
        raise Bad("saved templates: " + (", ".join(x.stem for x in q.parent.glob("*.json")) if q.parent.exists() else "none"))
    t = json.loads(q.read_text(encoding="utf-8"))
    f = lambda s: s.replace("{name}", name).replace("{date}", f"{datetime.now():%Y-%m-%d}").replace("{year}", f"{datetime.now():%Y}")
    d = free(Path(where).expanduser() / name)
    for x in t["dirs"]:
        (d / f(x)).mkdir(parents=True, exist_ok=True)
    for k, v in t["files"].items():
        p = d / f(k)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(f(v), encoding="utf-8")
    return f"made {d}"


# --- a name index, as in Everything ----------------------------------------------------------------

def index_db():
    c = sqlite3.connect(state("file-index.db"), timeout=20)
    c.execute("create table if not exists f(name text, folder text, size int, at int)")
    c.execute("create table if not exists about(k text primary key, v text)")
    return c


@cap("Build a quick index of file names on this PC so file_index_find answers at once. Leave folders empty for your home folder; it takes up to the seconds given.", "files indexed", folders=D, **W)
def file_index_build(folders: str = "", seconds: int = 60):
    fs = [P(x, True) for x in items(folders)] if folders.strip() else [Path.home()]
    end, n, buf, cut = time.time() + max(5, min(seconds, 600)), 0, [], False
    c = index_db()
    with c:
        c.execute("delete from f")
        for root in fs:
            st = [str(root)]
            while st:
                if time.time() > end:
                    cut = True
                    break
                d = st.pop()
                try:
                    with os.scandir(d) as it:
                        for e in it:
                            if e.is_dir(follow_symlinks=False):
                                if e.name not in SKIP:
                                    st.append(e.path)
                                buf.append((e.name, d, -1, 0))
                            else:
                                s = e.stat(follow_symlinks=False)
                                buf.append((e.name, d, s.st_size, int(s.st_mtime)))
                except OSError:
                    continue
                if len(buf) > 5000:
                    c.executemany("insert into f values(?,?,?,?)", buf)
                    n += len(buf)
                    buf.clear()
        c.executemany("insert into f values(?,?,?,?)", buf)
        n += len(buf)
        c.execute("insert or replace into about values('at',?)", (str(time.time()),))
    c.close()
    return f"{n:,} files indexed" + ("; time ran out, so give more seconds to cover the rest" if cut else "")


@cap("Find files and folders by name from the index, in well under a second. Words in any order; add ext:pdf, bigger:10mb, newer:7d or in:Downloads to narrow it.", "one.txt", search="one ext:txt", _=lambda: file_index_build(D()))
def file_index_find(search: str, _=None):
    c = index_db()
    try:
        at = c.execute("select v from about where k='at'").fetchone()
        if not at:
            raise Bad("there is no index yet; run file_index_build first")
        w, a = [], []
        for x in search.split():
            k, _s, v = x.partition(":")
            if k == "ext":
                w.append("name like ?"); a.append(f"%.{v}")
            elif k in ("bigger", "smaller"):
                m = re.match(r"([\d.]+)\s*([kmg]?)", v.lower())
                if not m:
                    raise Bad("write bigger:10mb")
                w.append(f"size {'>' if k == 'bigger' else '<'} ?"); a.append(float(m[1]) * {"": 1, "k": 1024, "m": 1048576, "g": 1073741824}[m[2]])
            elif k == "newer":
                w.append("at > ?"); a.append(time.time() - float(re.sub(r"\D", "", v) or 1) * 86400)
            elif k == "in" and v:
                w.append("folder like ?"); a.append(f"%{v}%")
            else:
                w.append("name like ?"); a.append(f"%{x}%")
        r = c.execute(f"select name, folder, size, at from f where {' and '.join(w) or '1'} order by length(name), at desc limit 40", a).fetchall()
    finally:
        c.close()
    old = (time.time() - float(at[0])) / 86400
    return ("\n".join(f"{size(s) if s >= 0 else 'folder':>9}  {os.path.join(d, n)}" for n, d, s, _t in r) or "nothing by that name") + (f"\n(the index is {old:.0f} days old)" if old > 3 else "")


# --- backups that keep every version but store each piece once --------------------------------------

def _repo(where):
    d = Path(os.path.expandvars(where)).expanduser() if where else Path.home() / "Jan Backups"
    if on() and not where:
        d = room() / "backups" / str(threading.get_ident())
    return d


def _shots(d):
    return sorted((d / "snapshots").glob("*.json")) if (d / "snapshots").is_dir() else []


def _shot(d, which):
    s = _shots(d)
    if not s:
        raise Bad(f"there are no backups in {d}")
    if not which or str(which) == "latest":
        return s[-1]
    m = [x for x in s if str(which) in x.stem]
    if not m:
        raise Bad("backups: " + ", ".join(x.stem for x in s[-10:]))
    return m[-1]


SRC = fresh("src", a_dot_txt="one", sub__b_dot_txt="two")


@cap("Back up a folder as a dated snapshot. Every version is kept, but unchanged files take no extra room. where is the backup folder (a USB drive is best); default Jan Backups in your home.", "snapshot", folder=SRC, **W)
def snapshot_make(folder: str, where: str = "", note: str = ""):
    import gzip
    src, d = P(folder, True), _repo(where)
    if d == src or src in d.parents:
        raise Bad("keep the backup outside the folder being backed up")
    (d / "snapshots").mkdir(parents=True, exist_ok=True)
    last = {}
    for s in reversed(_shots(d)):
        j = json.loads(s.read_text(encoding="utf-8"))
        if j["folder"] == str(src):
            last = j["files"]
            break
    f, new, skipped = {}, 0, []
    for r, sub, ff in os.walk(src):
        sub[:] = [x for x in sub if x not in SKIP]
        for x in ff:
            p = Path(r) / x
            try:
                s = p.stat()
                k = p.relative_to(src).as_posix()
                o = last.get(k)
                if o and o[1] == s.st_size and o[2] == s.st_mtime_ns:
                    f[k] = o
                    continue
                h = digest(p)
                q = d / "data" / h[:2] / h
                if not q.exists():
                    q.parent.mkdir(parents=True, exist_ok=True)
                    t = q.with_suffix(".part")
                    with open(p, "rb") as a, gzip.open(t, "wb", 4) as b:
                        shutil.copyfileobj(a, b, 1 << 20)
                    os.replace(t, q)
                    new += q.stat().st_size
                f[k] = [h, s.st_size, s.st_mtime_ns]
            except OSError:
                skipped.append(x)
    q = free(d / "snapshots" / f"{datetime.now():%Y-%m-%d %H%M%S} {src.name}.json")
    q.write_text(json.dumps({"folder": str(src), "note": note, "files": f}), encoding="utf-8")
    return f"snapshot {q.stem}: {len(f)} files, {size(sum(x[1] for x in f.values()))}, {size(new)} new in {d}" + (f"; in use and skipped: {', '.join(skipped[:5])}" if skipped else "")


SM = lambda: snapshot_make(SRC())


@cap("The snapshots in the backup folder, with how many files each holds.", "files", _=SM)
def snapshot_list(where: str = "", _=None):
    o = []
    for s in _shots(_repo(where))[-40:]:
        j = json.loads(s.read_text(encoding="utf-8"))
        o.append(f"{s.stem}: {len(j['files'])} files, {size(sum(x[1] for x in j['files'].values()))}" + (f" ({j['note']})" if j["note"] else ""))
    return "\n".join(o) or "no backups yet"


@cap("Every saved version of one file across all snapshots, with date and size.", "a.txt", name="a.txt", _=SM)
def snapshot_versions(name: str, where: str = "", _=None):
    seen, o = set(), []
    for s in _shots(_repo(where)):
        for k, v in json.loads(s.read_text(encoding="utf-8"))["files"].items():
            if name.lower() in k.lower() and (k, v[0]) not in seen:
                seen.add((k, v[0]))
                o.append(f"{s.stem}: {k}, {size(v[1])}, changed {datetime.fromtimestamp(v[2] / 1e9):%d %b %Y %H:%M}")
    return "\n".join(o[-60:]) or f"no backup holds a file called {name}"


@cap("Bring files back from a snapshot (latest if you name none) into a new folder; nothing of yours is overwritten. Give a name to bring back only matching files.", "restored", files="a.txt", to=lambda: str(room() / f"rs{next(NO)}"), _=SM, **W)
def snapshot_restore(files: str = "", snapshot: str = "latest", to: str = "", where: str = "", _=None):
    import gzip
    d = _repo(where)
    s = _shot(d, snapshot)
    j = json.loads(s.read_text(encoding="utf-8"))["files"]
    m = {k: v for k, v in j.items() if files.lower() in k.lower()}
    if not m:
        raise Bad(f"{s.stem} holds nothing called {files}")
    q = free(Path(to).expanduser() if to else Path.home() / "Desktop" / f"restored {s.stem}")
    bad = []
    for k, v in m.items():
        p = q / k
        if q.resolve() not in p.resolve().parents:
            bad.append(k)
            continue
        p.parent.mkdir(parents=True, exist_ok=True)
        try:
            with gzip.open(d / "data" / v[0][:2] / v[0]) as a, open(p, "wb") as b:
                shutil.copyfileobj(a, b, 1 << 20)
            os.utime(p, ns=(v[2], v[2]))
            if digest(p) != v[0]:
                bad.append(k)
        except OSError:
            bad.append(k)
    return f"restored {len(m) - len(bad)} files to {q}" + (f"; could not restore {', '.join(bad[:8])}" if bad else "")


@cap("What changed between two snapshots (default: the last two).", HAS, _=lambda: (SM(), SM()))
def snapshot_compare(older: str = "", newer: str = "", where: str = "", _=None):
    d = _repo(where)
    s = _shots(d)
    if len(s) < 2:
        raise Bad("there is only one snapshot")
    a, b = (json.loads(x.read_text(encoding="utf-8"))["files"] for x in (_shot(d, older) if older else s[-2], _shot(d, newer) if newer else s[-1]))
    o = [f"added {k}" for k in b if k not in a] + [f"changed {k}" for k in b if k in a and a[k][0] != b[k][0]] + [f"removed {k}" for k in a if k not in b]
    return "\n".join(o[:80]) or "the two are the same"


@cap("Prove a backup is sound by reading every stored piece back.", "sound", _=SM)
def snapshot_check(snapshot: str = "latest", where: str = "", _=None):
    import gzip
    d = _repo(where)
    j = json.loads(_shot(d, snapshot).read_text(encoding="utf-8"))["files"]
    bad = []
    for k, v in j.items():
        h = hashlib.blake2b(digest_size=20)
        try:
            with gzip.open(d / "data" / v[0][:2] / v[0]) as f:
                while b := f.read(1 << 20):
                    h.update(b)
        except (OSError, EOFError):
            pass
        if h.hexdigest() != v[0]:
            bad.append(k)
    return f"all {len(j)} files are sound" if not bad else f"{len(bad)} of {len(j)} are damaged: " + ", ".join(bad[:10])


@cap("Forget old snapshots, keeping the newest few of each folder, and free the space only they used.", "kept", keep=1, _=lambda: (SM(), SM()), _tier="exec")
def snapshot_prune(keep: int = 10, where: str = "", _=None):
    d = _repo(where)
    g = defaultdict(list)
    for s in _shots(d):
        g[json.loads(s.read_text(encoding="utf-8"))["folder"]].append(s)
    drop = [s for v in g.values() for s in v[:-max(1, keep)]]
    for s in drop:
        s.unlink()
    need = {v[0] for s in _shots(d) for v in json.loads(s.read_text(encoding="utf-8"))["files"].values()}
    t = 0
    for p in (d / "data").glob("*/*"):
        if p.name not in need:
            t += p.stat().st_size
            p.unlink()
    return f"kept {len(_shots(d))}, forgot {len(drop)}, freed {size(t)}"


# --- a few whole jobs --------------------------------------------------------------------------------

@cap("Rename many files at once with a pattern: {n} number, {name} old name, {date} date taken or changed, {ext}. Undo with file_moves_undo. preview shows without doing.", "trip-001", folder=fresh("rp", x_dot_txt="1", y_dot_txt="2"), match="*.txt", pattern="trip-{n:3}", preview=True, **W)
def rename_by_pattern(folder: str, match: str, pattern: str, preview: bool = True, start: int = 1):
    fs = sorted(p for p in P(folder, True).glob(match) if p.is_file())
    if not fs:
        raise Bad(f"nothing in there matches {match}")
    mv, taken = [], set()
    for i, p in enumerate(fs, start):
        m = datetime.fromtimestamp(p.stat().st_mtime)
        n = re.sub(r"\{n(?::(\d+))?\}", lambda k: str(i).zfill(int(k[1] or 1)), pattern)
        n = n.replace("{name}", p.stem).replace("{date}", f"{m:%Y-%m-%d}").replace("{ext}", p.suffix.lstrip("."))
        n = re.sub(r'[<>:"/\\|?*]', "-", n) + ("" if "{ext}" in pattern else p.suffix)
        if n.lower() in taken:
            raise Bad(f"two files would both be called {n}; put {{n}} in the pattern")
        taken.add(n.lower())
        mv.append((p, p.with_name(n)))
    if not preview:
        tmp = [(a, a.with_name(f"~jan{i}{a.suffix}"), b) for i, (a, b) in enumerate(mv)]
        clash = [b.name for _a, b in mv if b.exists() and b not in fs]
        if clash:
            raise Bad(f"{clash[0]} exists already")
        for a, t, _b in tmp:
            a.rename(t)
        for _a, t, b in tmp:
            t.rename(b)
        moves_save(mv)
    return ("would rename" if preview else "renamed") + f" {len(mv)}:\n" + "\n".join(f"{a.name} -> {b.name}" for a, b in mv[:50])


@cap("What you worked on, from files saved on one day (today, yesterday or a date), by folder.", "one.txt", day="today", folder=lambda: fresh("wd", one_dot_txt="1")())
def files_worked_on(day: str = "today", folder: str = ""):
    d = T.day(day)
    g = defaultdict(list)
    for p, s in walk(folder or Path.home(), 25):
        m = datetime.fromtimestamp(s.st_mtime)
        if m.date() == d and not p.name.startswith((".", "~")):
            g[p.parent].append((m, p.name))
    return "\n".join(f"{k}\n" + "\n".join(f"  {m:%H:%M} {n}" for m, n in sorted(v)[-12:]) for k, v in sorted(g.items(), key=lambda x: -len(x[1]))[:20]) or "nothing was saved that day"


@cap("Split a folder with too many files into numbered subfolders of so many files each. Undo with file_moves_undo.", "2 folders", folder=fresh("sf", a_dot_txt="1", b_dot_txt="1", c_dot_txt="1"), per_folder=2, **W)
def folder_split(folder: str, per_folder: int = 500):
    d = P(folder, True)
    fs = sorted(p for p in d.iterdir() if p.is_file())
    mv = []
    for i, p in enumerate(fs):
        q = d / f"part {i // max(1, per_folder) + 1:03}"
        q.mkdir(exist_ok=True)
        p.rename(q / p.name)
        mv.append((p, q / p.name))
    if mv:
        moves_save(mv)
    return f"{len(fs)} files in {len({b.parent for _a, b in mv})} folders"


@cap("A picture of a file's life: when it was made, changed and opened, where it was downloaded from, whether other copies are nearby, and its fingerprint.", "made", path=lambda: str(Path(D()) / "a" / "one.txt"))
def file_story(path: str):
    p = P(path)
    s = p.stat()
    f = lambda t: f"{datetime.fromtimestamp(t):%d %b %Y %H:%M}"
    o = [f"{p.name}, {size(s.st_size)}, inside it is {real_kind(p) or 'text or data'}", f"made {f(getattr(s, 'st_birthtime', s.st_ctime))}, changed {f(s.st_mtime)}, opened {f(s.st_atime)}"]
    try:
        z = open(str(p) + ":Zone.Identifier", encoding="utf-8", errors="replace").read()
        if m := re.search(r"HostUrl=(\S+)", z):
            o.append(f"downloaded from {m[1][:120]}")
    except OSError:
        pass
    h = digest(p)
    c = [x for x, y in walk(p.parent, 5) if x != p and y.st_size == s.st_size and s.st_size and digest(x) == h]
    return "\n".join(o + ([f"same as {', '.join(x.name for x in c[:5])}"] if c else []) + [f"fingerprint {h}"])


@cap("Is a drive or USB stick real and healthy? Writes test data in free space, reads it back and removes it, which catches fake-size sticks.", "read back", drive=lambda: str(room()), megabytes=4, **W)
def drive_honesty_test(drive: str, megabytes: int = 512):
    d = P(drive if len(drive) > 2 else drive.rstrip(":\\/") + ":\\", True)
    n = max(1, min(megabytes, 200000))
    if shutil.disk_usage(d).free < (n + 50) * 1048576:
        raise Bad("there is not enough free space for that")
    q = d / f"jan-test-{time.time_ns()}.bin"
    mk = lambda i: hashlib.shake_256(str(i).encode()).digest(1048576)
    try:
        t = time.time()
        with open(q, "wb", 0) as f:
            for i in range(n):
                f.write(mk(i))
            os.fsync(f.fileno())
        w = n / max(.001, time.time() - t)
        t, bad = time.time(), 0
        with open(q, "rb", 0) as f:
            for i in range(n):
                bad += f.read(1048576) != mk(i)
        r = n / max(.001, time.time() - t)
    finally:
        q.unlink(missing_ok=True)
    return f"{n} MB written ({w:.0f} MB/s) and read back ({r:.0f} MB/s): " + ("every byte is right" if not bad else f"{bad} MB came back WRONG. The drive is failing or fake; copy your files off it")
