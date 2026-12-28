"""Reading documents of every kind, and keeping folders in order."""
import json
import os
import re
import time
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from .core import Bad, cap, group, items, num
from .fixtures import made

group("files and documents")
SKIP = {".git", "node_modules", "__pycache__", ".venv", "$RECYCLE.BIN", "AppData"}
size = lambda n: f"{n:,.0f} B" if n < 1024 else f"{n / 1024:,.1f} KB" if n < 1048576 else f"{n / 1048576:,.1f} MB" if n < 1073741824 else f"{n / 1073741824:,.2f} GB"


def P(p, folder=False) -> Path:
    q = Path(os.path.expandvars(str(p))).expanduser()
    if folder and not q.is_dir():
        raise Bad(f"there is no folder {q}")
    if not folder and not q.is_file():
        raise Bad(f"there is no file {q}")
    return q


def walk(folder, seconds=25):
    """Files under a folder, with a time limit: C:\\ must not hang the tool."""
    end = time.time() + seconds
    todo = [str(P(folder, True))]
    while todo:
        try:
            with os.scandir(todo.pop()) as it:
                here = list(it)
        except OSError:
            continue
        for e in here:
            try:
                if e.is_dir():
                    if e.name not in SKIP and not (e.is_symlink() or e.is_junction()):
                        todo.append(e.path)
                else:
                    yield Path(e.path), e.stat()        # the listing already holds size and dates
            except OSError:
                continue
        if time.time() > end:
            return


def free(p: Path) -> Path:
    q, i = p, 1
    while q.exists():
        q = p.with_name(f"{p.stem} ({i}){p.suffix}")
        i += 1
    return q


def xmltext(z, name, tag, para):
    s = z.read(name).decode("utf-8", "replace")
    import html
    s = re.sub(rf"</{para}>", "\n", s)
    return html.unescape("".join(m[1] if m[1] is not None else "\n" for m in re.finditer(rf"<{tag}(?:\s[^>]*)?>([^<]*)</{tag}>|\n", s))).strip()


@cap("The text of a Word document.", "Hello docx\nSecond", path=made("d.docx"))
def read_docx(path: str, max_chars: int = 20000):
    with zipfile.ZipFile(P(path)) as z:
        t = xmltext(z, "word/document.xml", "w:t", "w:p")
    return t[:max_chars] + (f"\n... {len(t) - max_chars:,} more characters" if len(t) > max_chars else "")


@cap("The text of a PowerPoint, slide by slide.", "slide 1\nSlide one", path=made("d.pptx"))
def read_pptx(path: str):
    with zipfile.ZipFile(P(path)) as z:
        s = sorted((n for n in z.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)), key=lambda n: int(re.findall(r"\d+", n)[0]))
        return "\n\n".join(f"slide {i}\n{xmltext(z, n, 'a:t', 'a:p')}" for i, n in enumerate(s, 1))[:30000]


@cap("The text of an ebook (.epub).", "Chapter one", path=made("d.epub"))
def read_epub(path: str, max_chars: int = 20000):
    from .dev import html_to_markdown
    o, n = [], 0
    with zipfile.ZipFile(P(path)) as z:
        for f in sorted(z.namelist()):
            if f.endswith((".xhtml", ".html", ".htm")):
                o.append(html_to_markdown(z.read(f).decode("utf-8", "replace")))
                n += len(o[-1])
                if n > max_chars:
                    break
    return "\n\n".join(o)[:max_chars]


@cap("Sheets in an Excel file with their size and headings.", "Two", path=made("d.xlsx"))
def excel_sheets(path: str):
    import openpyxl
    w = openpyxl.load_workbook(P(path), read_only=True)
    try:
        return "\n".join(f"{s.title}: {s.max_row} rows x {s.max_column} columns; {', '.join(str(c) for c in next(s.iter_rows(values_only=True), ()) if c is not None)}" for s in w)
    finally:
        w.close()


@cap("One Excel sheet as CSV text, ready for the table tools.", "Ada,90", path=made("d.xlsx"))
def excel_to_csv(path: str, sheet: str = "", rows: int = 500):
    import csv
    import io
    import openpyxl
    w = openpyxl.load_workbook(P(path), read_only=True, data_only=True)
    try:
        if sheet and sheet not in w.sheetnames:
            raise Bad(f"sheets: {', '.join(w.sheetnames)}")
        b = io.StringIO()
        c = csv.writer(b, lineterminator="\n")
        for _, r in zip(range(rows), (w[sheet] if sheet else w.worksheets[0]).iter_rows(values_only=True)):
            c.writerow(["" if x is None else x for x in r])
        return b.getvalue().rstrip()
    finally:
        w.close()


@cap("Every formula in an Excel file, and cells showing errors.", "C2: =B2*2", path=made("d.xlsx"))
def excel_formulas(path: str):
    import openpyxl
    w = openpyxl.load_workbook(P(path))
    o = []
    for s in w:
        for r in s.iter_rows():
            for c in r:
                if isinstance(c.value, str) and (c.value.startswith("=") or re.match(r"#(REF|DIV/0|N/A|NAME|VALUE)", c.value)):
                    o.append(f"{s.title}!{c.coordinate}: {c.value}")
                    if len(o) > 500:
                        return o
    return o or "no formulas"


@cap("A Jupyter notebook as a plain Python script.", "print(1)", path=made("d.ipynb"))
def notebook_to_python(path: str):
    d = json.loads(P(path).read_text(encoding="utf-8"))
    return "\n\n".join("".join(c["source"]) if c["cell_type"] == "code" else "\n".join("# " + l.rstrip("\n") for l in c["source"]) for c in d["cells"])


@cap("Tables in an SQLite database, with columns and row counts.", "t: 2 rows (id, n)", path=made("t.db"))
def sqlite_tables(path: str):
    c = _db(path)
    try:
        return "\n".join(f"{t}: {c.execute(f'select count(*) from {chr(34)}{t}{chr(34)}').fetchone()[0]:,} rows ({', '.join(x[1] for x in c.execute(f'pragma table_info({chr(34)}{t}{chr(34)})'))})" for (t,) in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall())
    finally:
        c.close()


def _db(p):
    import sqlite3
    c = sqlite3.connect(f"file:{P(p).resolve().as_posix()}?mode=ro", uri=True, timeout=5)
    return c


@cap("Ask an SQLite database a question in SQL. It is opened read-only.", "2 | Bo", path=made("t.db"), query="select * from t where id=2")
def sqlite_query(path: str, query: str, limit: int = 100):
    import sqlite3
    if not re.match(r"\s*(select|with|pragma|explain)\b", query, re.I):
        raise Bad("only questions, not changes")
    c = _db(path)
    try:
        r = c.execute(query)
        return " | ".join(x[0] for x in r.description or ()) + "\n" + "\n".join(" | ".join(str(v)[:200] for v in x) for x in r.fetchmany(limit))
    except sqlite3.Error as e:
        raise Bad(str(e)) from None
    finally:
        c.close()


@cap("What is inside a zip, without unpacking it.", "word/document.xml", path=made("d.docx"))
def zip_contents(path: str):
    with zipfile.ZipFile(P(path)) as z:
        i = z.infolist()
        o = [f"{size(x.file_size):>10}  {x.filename}" for x in i[:300]]
        w = [x.filename for x in i if x.filename.startswith("/") or ".." in x.filename.split("/")]
        return "\n".join(o) + f"\n{len(i)} files, {size(sum(x.file_size for x in i))} unpacked" + (f"\nWARNING: {len(w)} names try to escape the folder" if w else "")


@cap("Find text inside every document in a folder: Word, PowerPoint, PDF, Excel and text files.", "d.docx", folder=lambda: str(Path(made("d.docx")()).parent), text="hello docx")
def search_documents(folder: str, text: str, limit: int = 40):
    q, o = text.lower(), []
    for p, s in walk(folder, 40):
        x = p.suffix.lower()
        try:
            if x == ".docx":
                t = read_docx(str(p), 10**7)
            elif x == ".pptx":
                t = read_pptx(str(p))
            elif x == ".xlsx":
                t = excel_to_csv(str(p), rows=5000)
            elif x == ".pdf" and s.st_size < 3e7:
                import pypdf
                t = "\n".join(g.extract_text() or "" for g in pypdf.PdfReader(p).pages[:200])
            elif x in (".txt", ".md", ".csv", ".html", ".json", ".py", ".js", ".log", ".rtf") and s.st_size < 5e6 and "secret" not in p.name.lower():
                t = p.read_text(encoding="utf-8", errors="replace")
            else:
                continue
        except Exception:
            continue
        i = t.lower().find(q)
        if i >= 0:
            o.append(f"{p}: ...{' '.join(t[max(0, i - 40):i + len(q) + 60].split())}...")
            if len(o) >= limit:
                break
    return o or f"no document there mentions {text!r}"


@cap("The largest files under a folder.", "big.bin", folder=made("tree"), count=3)
def largest_files(folder: str, count: int = 20):
    import heapq
    return "\n".join(f"{size(n):>10}  {p}" for n, p in heapq.nlargest(count, ((s.st_size, str(p)) for p, s in walk(folder))))


@cap("Files not opened or changed for a long time.", "nothing", folder=made("tree"), days=30)
def forgotten_files(folder: str, days: int = 365, min_mb: float = 0):
    c = time.time() - days * 86400
    v = sorted(((s.st_size, p) for p, s in walk(folder) if max(s.st_mtime, s.st_atime) < c and s.st_size >= min_mb * 1048576), reverse=True)
    return "\n".join(f"{size(n):>10}  {p}" for n, p in v[:60]) + f"\n{len(v)} files, {size(sum(n for n, _ in v))}" if v else "nothing that old"


@cap("Empty files under a folder.", "empty.txt", folder=made("tree"))
def empty_files(folder: str):
    return [str(p) for p, s in walk(folder) if s.st_size == 0][:200] or "none"


@cap("Paths too long for some Windows programs, and names with odd characters.", "none", folder=made("tree"))
def awkward_file_names(folder: str):
    return [f"{len(str(p))} characters: {p}" if len(str(p)) > 240 else f"odd name: {p}" for p, _ in walk(folder) if len(str(p)) > 240 or re.search(r"[^\x20-\x7e\u00a0-\u024f\u0900-\u097f]|\s\.|\s{2,}", p.name)][:100] or "none"


@cap("Shortcuts that point at something no longer there.", "none", folder=made("tree"))
def broken_shortcuts(folder: str = "~/Desktop"):
    o = []
    for p, _ in walk(folder):
        if p.suffix.lower() == ".lnk":
            m = re.search(rb"[A-Za-z]:\\[^\x00]{2,240}", p.read_bytes())
            if m and not Path(m[0].decode("mbcs", "replace")).exists():
                o.append(f"{p.name} -> {m[0].decode('mbcs', 'replace')}")
    return o or "none"


@cap("A picture of a folder's structure.", "one.txt", folder=made("tree"))
def folder_tree(folder: str, depth: int = 3, limit: int = 300):
    o = [P(folder, True).name + "/"]

    def f(d, pre, k):
        try:
            v = sorted((x for x in d.iterdir() if x.name not in SKIP), key=lambda x: (x.is_file(), x.name.lower()))
        except OSError:
            return
        for i, x in enumerate(v):
            if len(o) >= limit:
                return
            l = i == len(v) - 1
            o.append(f"{pre}{'└── ' if l else '├── '}{x.name}{'/' if x.is_dir() else ''}")
            if x.is_dir() and k > 1:
                f(x, pre + ("    " if l else "│   "), k - 1)
    f(P(folder, True), "", depth)
    return "\n".join(o)


@cap("Fingerprints of every file in a folder, to check later that nothing changed.", "sha256", folder=made("tree"))
def folder_fingerprint(folder: str, compare_with: str = ""):
    import hashlib
    r = P(folder, True)
    now = {}
    for p, s in walk(folder, 60):
        h = hashlib.sha256()
        try:
            with open(p, "rb") as f:
                while b := f.read(1 << 20):
                    h.update(b)
        except OSError:
            continue
        now[p.relative_to(r).as_posix()] = h.hexdigest()
    if compare_with:
        old = dict(l.split("  ", 1)[::-1] for l in compare_with.splitlines() if "  " in l and not l.startswith("sha256"))
        return [f"added {k}" for k in now if k not in old] + [f"gone {k}" for k in old if k not in now] + [f"changed {k}" for k in now if k in old and old[k] != now[k]] or "nothing has changed"
    return "sha256 list - keep this and pass it back as compare_with\n" + "\n".join(f"{v}  {k}" for k, v in now.items())


@cap("What copying one folder over another would do, without doing it.", "new: 0", source=made("tree"), target=made("tree"))
def sync_preview(source: str, target: str):
    a, b = P(source, True), P(target, True)
    f = lambda r: {p.relative_to(r).as_posix(): s for p, s in walk(r)}
    x, y = f(a), f(b)
    n = [k for k in x if k not in y]
    c = [k for k in x if k in y and x[k].st_mtime > y[k].st_mtime + 2]
    o = [k for k in x if k in y and x[k].st_mtime < y[k].st_mtime - 2]
    e = [k for k in y if k not in x]
    return f"new: {len(n)} ({size(sum(x[k].st_size for k in n))})\nnewer in the source: {len(c)}\nOLDER in the source, would be overwritten: {len(o)}\nonly in the target: {len(e)}\n" + "\n".join([f"+ {k}" for k in n[:30]] + [f"~ {k}" for k in c[:30]] + [f"! {k}" for k in o[:30]])


@cap("Copy only new and newer files from one folder to another. Never deletes.", "copied", source=made("tree"), to_folder=lambda: str(Path(made("tree")()).parent / "copy"), _tier="write")
def sync_folders(source: str, to_folder: str):
    import shutil
    a, b, n, t = P(source, True), Path(to_folder).expanduser(), 0, 0
    if a.resolve() == b.resolve() or a.resolve() in b.resolve().parents:
        raise Bad("the target is inside the source")
    for p, s in walk(a, 600):
        q = b / p.relative_to(a)
        if not q.exists() or s.st_mtime > q.stat().st_mtime + 2:
            q.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, q)
            n += 1
            t += s.st_size
    return f"copied {n} files, {size(t)}, to {b}"


REN = ("lower", "upper", "no spaces", "dashes", "title")


@cap("Rename many files by a rule: lower, upper, dashes, no spaces, title, or replace text. Shows a preview unless go is true.", "two-words.txt", folder=made("tree"), rule="dashes", _tier="write")
def rename_files(folder: str, rule: str = "", find: str = "", replace: str = "", go: bool = False):
    f = P(folder, True)
    ch = []
    for p in sorted(x for x in f.iterdir() if x.is_file()):
        s, e = p.stem, p.suffix.lower()
        n = s.replace(find, replace) if find else {"lower": s.lower(), "upper": s.upper(), "no spaces": re.sub(r"\s+", "", s), "dashes": re.sub(r"[\s_]+", "-", s.lower()), "title": s.title()}.get(rule)
        if n is None:
            raise Bad(f"give find and replace, or a rule: {', '.join(REN)}")
        if n + e != p.name:
            ch.append((p, f / (n + e)))
    t = Counter(str(b).lower() for _, b in ch)
    bad = [b.name for a, b in ch if t[str(b).lower()] > 1 or (b.exists() and str(a).lower() != str(b).lower())]
    if bad:
        raise Bad(f"that would give two files the same name: {', '.join(bad[:5])}. Nothing was renamed")
    if not go:
        return "would rename:\n" + ("\n".join(f"{a.name} -> {b.name}" for a, b in ch[:200]) or "nothing") + "\n(call again with go to do it)"
    for a, b in ch:
        a.rename(b)
    if ch:
        (f / ".jan-rename-undo.json").write_text(json.dumps([[a.name, b.name] for a, b in ch]), encoding="utf-8")
    return f"renamed {len(ch)} files; undo_rename puts them back"


@cap("Undo the last rename_files in a folder.", "nothing to undo", folder=lambda: str(Path(made("tree")()) / "a"), _tier="write")
def undo_rename(folder: str):
    f = P(folder, True)
    u = f / ".jan-rename-undo.json"
    if not u.exists():
        return "nothing to undo there"
    n = 0
    for a, b in json.loads(u.read_text(encoding="utf-8")):
        if (f / b).exists() and (not (f / a).exists() or a.lower() == b.lower()):
            (f / b).rename(f / a)
            n += 1
    u.unlink()
    return f"put back {n} names"


@cap("Join several CSV files with the same columns into one.", "2 rows", files=lambda: [made("s.csv")()], out=lambda: str(Path(made("s.csv")()).parent / "all.csv"), _tier="write")
def merge_csv_files(files: list, out: str):
    import csv
    H, n = None, 0
    with open(free(Path(out).expanduser()), "w", newline="", encoding="utf-8") as g:
        w = csv.writer(g)
        for f in files:
            with open(P(f), newline="", encoding="utf-8-sig", errors="replace") as x:
                r = csv.reader(x)
                h = next(r, [])
                if H is None:
                    H = h
                    w.writerow(h)
                elif h != H:
                    raise Bad(f"{f} has different columns: {', '.join(h)}")
                for row in r:
                    w.writerow(row)
                    n += 1
        return f"{len(files)} files, {n} rows -> {g.name}"


@cap("A table of contents for a folder of markdown notes.", "- [[", folder=made("tree"))
def notes_index(folder: str):
    o = [f"- [[{p.stem}]]" + (f" - {t}" if (t := next((l.strip('# \n') for l in open(p, encoding='utf-8', errors='replace') if l.strip() and not l.startswith('---')), '')) else "") for p, _ in walk(folder) if p.suffix.lower() in (".md", ".txt")]
    return "\n".join(sorted(o)) or "no notes"


@cap("How the space in a folder divides between kinds of file.", "bin", folder=made("tree"))
def space_by_type(folder: str):
    c = defaultdict(lambda: [0, 0])
    for p, s in walk(folder):
        a = c[p.suffix.lower().lstrip(".") or "(none)"]
        a[0] += s.st_size
        a[1] += 1
    t = sum(v[0] for v in c.values()) or 1
    return "\n".join(f"{k:<10} {size(v[0]):>10} {v[0] / t:>5.0%} {'#' * round(v[0] / t * 30)} ({v[1]} files)" for k, v in sorted(c.items(), key=lambda x: -x[1][0])[:25])


@cap("When files in a folder were made: how many each month.", "files", folder=made("tree"))
def files_by_month(folder: str):
    c = Counter(time.strftime("%Y-%m", time.localtime(s.st_mtime)) for _, s in walk(folder))
    m = max(c.values())
    return "\n".join(f"{k} {'#' * max(1, round(v / m * 40))} {v} files" for k, v in sorted(c.items())[-36:])


@cap("Sort photos into folders by the month they were taken. Shows a preview unless go is true.", "would move", folder=lambda: str(Path(made("img1.png")()).parent), _tier="write")
def sort_photos_by_date(folder: str, go: bool = False):
    import shutil
    from PIL import Image
    f, o = P(folder, True), []
    for p in sorted(f.iterdir()):
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".heic", ".webp"):
            t = None
            try:
                with Image.open(p) as im:
                    t = im.getexif().get_ifd(0x8769).get(36867) or im.getexif().get(306)
            except Exception:
                pass
            m = re.match(r"(\d{4}):(\d\d)", str(t or "")) or re.search(r"(20\d\d)[-_]?(0[1-9]|1[0-2])[-_]?[0-3]\d", p.name)
            k = f"{m[1]}-{m[2]}" if m else time.strftime("%Y-%m", time.localtime(p.stat().st_mtime))
            o.append((p, f / k / p.name))
    if go:
        for a, b in o:
            b.parent.mkdir(exist_ok=True)
            shutil.move(str(a), str(free(b)))
    c = Counter(b.parent.name for _, b in o)
    return f"{'moved' if go else 'would move'} {len(o)} photos: " + ", ".join(f"{k} ({v})" for k, v in sorted(c.items()))


@cap("Change a text file's encoding to UTF-8.", "UTF-8", path=made("s.csv"), out=lambda: str(Path(made("s.csv")()).parent / "u.csv"), _tier="write")
def convert_to_utf8(path: str, out: str = ""):
    b = P(path).read_bytes()
    for e in ("utf-8-sig", "utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8", "cp1252", "latin-1"):
        try:
            t = b.decode(e)
            break
        except UnicodeDecodeError:
            continue
    q = free(Path(out).expanduser() if out else P(path).with_name(P(path).stem + "-utf8" + P(path).suffix))
    q.write_text(t, encoding="utf-8", newline="")
    return f"was {e}, saved as UTF-8 in {q}"
