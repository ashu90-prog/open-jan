"""Your own documents as a library that can be searched and turned into text.

Ideas from markitdown, docling, khoj, AnythingLLM, paperless-ngx, Recoll and
Obsidian tools. Search uses BM25, worked out here: no model, nothing leaves
the PC, and the index is one small SQLite file."""
import html
import json
import math
import os
import re
import sqlite3
import time
import zipfile
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from . import trackers as T
from .core import TRIAL, Bad, cap, group, items, lines, num
from .filecare import fresh, state
from .files import P, SKIP, free, size
from .fixtures import made, room

group("my documents")
W = {"_tier": "write"}
HAS = lambda g: len(str(g)) > 3
DOCS = fresh("docs", light_dot_md="# Light\n\nA lens bends light. The focal length of a convex lens is positive.\n\n# Mirrors\n\nA concave mirror can form a real image.", bill_dot_txt="Invoice 42\nCity Power\nDue 5 January 2027\nTotal Rs 1,240", sheet_dot_csv="name,marks\nAda,90\n")
KINDS = {".txt", ".md", ".pdf", ".docx", ".pptx", ".xlsx", ".html", ".htm", ".csv", ".epub", ".ipynb", ".eml", ".rtf", ".srt", ".vtt", ".json", ".tex", ".log", ".odt"}


def as_text(p: Path) -> str:
    """Any document as Markdown-like text."""
    e = p.suffix.lower()
    if e == ".pdf":
        from .pdfmore import texts
        return "\n\n".join(f"[page {i}]\n{t}" for i, t in enumerate(texts(p), 1) if t.strip())
    if e == ".docx":
        from .office import word_to_markdown
        try:
            return word_to_markdown(str(p))
        except (Bad, KeyError, ValueError):
            from .files import read_docx
            return read_docx(str(p), 2000000)
    if e == ".pptx":
        from .files import read_pptx
        return read_pptx(str(p))
    if e == ".epub":
        from .files import read_epub
        return str(read_epub(str(p)))
    if e == ".odt":
        with zipfile.ZipFile(p) as z:
            return html.unescape(re.sub(r"<[^>]+>", "", re.sub(r"</text:(p|h)>", "\n", z.read("content.xml").decode("utf-8", "replace"))))
    if e == ".xlsx":
        import openpyxl
        b, o = openpyxl.load_workbook(p, data_only=True, read_only=True), []
        for s in b.worksheets:
            r = [["" if c is None else str(c) for c in x] for x in s.iter_rows(values_only=True, max_row=3000)]
            r = [x for x in r if any(x)]
            if r:
                o.append(f"## {s.title}\n\n" + "| " + " | ".join(r[0]) + " |\n|" + "---|" * len(r[0]) + "\n" + "\n".join("| " + " | ".join(x) + " |" for x in r[1:]))
        b.close()
        return "\n\n".join(o)
    if e in (".html", ".htm"):
        from markdownify import markdownify

        from .webkeep import soup
        return re.sub(r"\n{3,}", "\n\n", markdownify(str(soup(p.read_text(encoding="utf-8", errors="replace"))), heading_style="ATX")).strip()
    if e == ".csv":
        import csv
        r = list(csv.reader(p.read_text(encoding="utf-8-sig", errors="replace").splitlines()))[:5000]
        return "| " + " | ".join(r[0]) + " |\n|" + "---|" * len(r[0]) + "\n" + "\n".join("| " + " | ".join(x) + " |" for x in r[1:]) if r else ""
    if e == ".ipynb":
        j = json.loads(p.read_text(encoding="utf-8"))
        return "\n\n".join("".join(c["source"]) if c["cell_type"] == "markdown" else "```python\n" + "".join(c["source"]) + "\n```" for c in j["cells"])
    if e == ".eml":
        import email
        from email import policy
        m = email.message_from_bytes(p.read_bytes(), policy=policy.default)
        b = m.get_body(("plain", "html"))
        t = b.get_content() if b else ""
        return f"# {m['subject']}\n\nFrom {m['from']}, {m['date']}\n\n" + (re.sub(r"<[^>]+>", " ", t) if b and b.get_content_type() == "text/html" else t)
    if e == ".rtf":
        t = p.read_text(encoding="latin-1")
        t = re.sub(r"\\'([0-9a-f]{2})", lambda m: bytes.fromhex(m[1]).decode("cp1252", "replace"), re.sub(r"(?s)\{\\(?:fonttbl|colortbl|stylesheet|\*).*?\}\}?", "", t))
        return re.sub(r"\\par[d]?\b ?", "\n", t).replace("\\tab", "\t").translate({123: None, 125: None}) if "\\" not in t else re.sub(r"[{}]|\\[a-z]+-?\d* ?", "", re.sub(r"\\par[d]?\b ?", "\n", t)).strip()
    if e in (".srt", ".vtt"):
        return "\n".join(x for x in p.read_text(encoding="utf-8", errors="replace").splitlines() if x.strip() and "-->" not in x and not x.strip().isdigit() and x.strip() != "WEBVTT")
    if e in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"):
        from PIL import Image

        from .pdfmore import ocr
        return "\n".join(x.text for x in ocr(Image.open(p).convert("RGB")))
    b = p.read_bytes()
    if b"\0" in b[:4000] and b[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise Bad(f"I cannot read {e or 'that kind of'} files")
    return b.decode("utf-16" if b[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig", "replace")


PRINT = """body{font:11pt/1.55 'Segoe UI',system-ui,sans-serif;color:#1a1a1a;margin:0}h1,h2,h3{line-height:1.25;break-after:avoid}
pre{background:#f4f4f5;padding:.8em;white-space:pre-wrap;border-radius:5px}code{background:#f4f4f5;padding:.1em .3em;font-size:.92em}pre code{padding:0}
table{border-collapse:collapse;margin:1em 0;width:100%}td,th{border:1px solid #ccc;padding:.35em .6em;text-align:left;vertical-align:top}th{background:#f4f4f5}
tr,pre,img{break-inside:avoid}img{max-width:100%}a{color:#0b65c2}blockquote{border-left:3px solid #ccc;margin-left:0;padding-left:1em;color:#444}"""


def printed(q, body: str, title: str, base=None, landscape: bool = False) -> int:
    """Print a piece of HTML to a PDF with real text; gives the number of pages."""
    from pypdf import PdfReader

    from .webkeep import headless
    f = room() / f"print-{time.time_ns()}.html"
    f.write_text(f"<!doctype html><meta charset=utf-8><title>{html.escape(title)}</title>" + (f"<base href='{Path(base).as_uri()}/'>" if base else "")
                 + f"<style>@page{{size:A4{' landscape' if landscape else ''};margin:18mm}}{PRINT}</style>{body}", encoding="utf-8")
    try:
        headless(q, "--no-pdf-header-footer", f"--print-to-pdf={q}", f.as_uri())
    finally:
        f.unlink(missing_ok=True)
    return len(PdfReader(str(q)).pages)


@cap("Make a PDF from a document you already have: Markdown, text, Word, Excel, CSV, web page, e-book, notebook or e-mail. Tables and headings are laid out properly.", "->", path=lambda: DOCS() + "/light.md", out=lambda: str(room() / "doc.pdf"), **W)
def document_to_pdf(path: str, out: str = "", landscape: bool = False):
    from markdown_it import MarkdownIt

    p = P(path)
    if p.suffix.lower() == ".pdf":
        raise Bad("that is a PDF already")
    if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"):
        raise Bad("for pictures use images_to_pdf")
    if p.suffix.lower() in (".txt", ".log", ".srt"):
        body = f"<pre style='background:none;padding:0;font:inherit'>{html.escape(as_text(p))}</pre>"
    else:
        body = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"]).render(as_text(p))
    if not re.sub(r"<[^>]+>|\s", "", body):
        raise Bad("no text was found in it")
    q = free(Path(out).expanduser() if out else p.with_suffix(".pdf"))
    printed(q, body, p.stem, p.parent, landscape)
    return f"{size(q.stat().st_size)} -> {q}"


@cap("Turn any document into clean Markdown: Word, PowerPoint, Excel, PDF, web page, ebook, email, notebook, or a picture of text. Saved beside it, or shown with show=true.", "| Ada | 90 |", path=lambda: str(Path(DOCS()) / "sheet.csv"), show=True, **W)
def anything_to_markdown(path: str, show: bool = False, out: str = ""):
    p = P(path)
    t = as_text(p).strip()
    if not t:
        raise Bad("no text was found in it" + ("; it is a scan. Make it searchable first" if p.suffix.lower() == ".pdf" else ""))
    if show:
        return t[:20000]
    q = free(Path(out).expanduser() if out else p.with_suffix(".md"))
    q.write_text(t, encoding="utf-8")
    return f"{len(t.split()):,} words -> {q}"


@cap("Turn every document in a folder into Markdown in a new folder, for notes or for giving to an AI.", "3 documents", folder=DOCS, **W)
def folder_to_markdown(folder: str, one_file: bool = False):
    d, n, bad, al = P(folder, True), 0, [], []
    o = free(d.with_name(d.name + " markdown"))
    for p in sorted(d.rglob("*")):
        if p.is_file() and p.suffix.lower() in KINDS and not SKIP & set(p.relative_to(d).parts):
            try:
                t = as_text(p).strip()
            except Exception as e:
                bad.append(f"{p.name} ({e})")
                continue
            if t:
                n += 1
                if one_file:
                    al.append(f"# {p.relative_to(d)}\n\n{t}")
                else:
                    q = o / p.relative_to(d).with_suffix(".md")
                    q.parent.mkdir(parents=True, exist_ok=True)
                    free(q).write_text(t, encoding="utf-8")
    if one_file and al:
        o = o.with_suffix(".md")
        o.write_text("\n\n---\n\n".join(al), encoding="utf-8")
    return f"{n} documents -> {o}" + (f"\ncould not read {len(bad)}: " + "; ".join(bad[:5]) if bad else "")


# --- the library --------------------------------------------------------------------------------------

STOP = set("the a an of to in is are was were and or for on at by with it this that be as from i you he she we they what which who how when where why do does did my your can could will would has have had not no me about tell find".split())


def stem(w):
    for s in ("ations", "ation", "ingly", "ings", "ing", "edly", "ies", "ied", "ers", "er", "ed", "es", "s", "ly"):
        if w.endswith(s) and len(w) - len(s) > 2:
            return w[:-len(s)] + ("y" if s in ("ies", "ied") else "")
    return w


def terms(t):
    return [stem(w) for w in re.findall(r"[^\W_]{2,}", t.lower()) if w not in STOP]


def pieces(t, n=170):
    """Passages of about n words that start at headings and paragraph breaks."""
    o, cur, k, head = [], [], 0, ""
    for b in re.split(r"\n\s*\n|\n(?=#|\[page )", t):
        b = b.strip()
        if not b:
            continue
        m = re.match(r"(#+ .*|\[page \d+\])", b)
        w = len(b.split())
        if cur and (k + w > n or m and k > 40):
            o.append((head, "\n".join(cur)))
            cur, k = [], 0
        if m:
            head = m[1].lstrip("# ")
        while w > n * 2:
            x = b.split(" ")
            o.append((head, " ".join(x[:n])))
            b = " ".join(x[n:])
            w = len(b.split())
        cur.append(b)
        k += w
    return o + ([(head, "\n".join(cur))] if cur else [])


def lib():
    c = sqlite3.connect(state("library.db"), timeout=20)
    c.executescript("create table if not exists doc(id integer primary key, shelf text, path text unique, stamp int, size int);"
                    "create table if not exists part(id integer primary key, doc int, head text, body text, n int);"
                    "create table if not exists word(w text, part int, n int, primary key(w, part)) without rowid;"
                    "create index if not exists pd on part(doc);")
    return c


def drop(c, doc):
    c.execute("delete from word where part in (select id from part where doc=?)", (doc,))
    c.execute("delete from part where doc=?", (doc,))
    c.execute("delete from doc where id=?", (doc,))


@cap("Read a folder of your documents (PDF, Word, slides, sheets, notes, ebooks, web pages) into your library under a name, so library_search can answer from them. Run it again to pick up changes.", "3 documents", folder=DOCS, shelf="physics", **W)
def library_add(folder: str, shelf: str = "", seconds: int = 90):
    f = Path(os.path.expandvars(folder)).expanduser()
    if not f.exists():
        raise Bad(f"there is no {f}")
    shelf = (shelf or f.stem).lower()
    fs = [f] if f.is_file() else [p for p in f.rglob("*") if p.is_file() and p.suffix.lower() in KINDS - {".log", ".json"} and not SKIP & set(p.relative_to(f).parts) and p.stat().st_size < 60e6]
    end, c, new, bad, scans = time.time() + max(10, min(seconds, 540)), lib(), 0, [], []
    left = 0
    try:
        had = {r[0]: (r[1], r[2]) for r in c.execute("select path, id, stamp from doc")}
        for p in fs:
            s = p.stat()
            k = str(p)
            if k in had and had[k][1] == int(s.st_mtime):
                continue
            if time.time() > end:
                left += 1
                continue
            try:
                ps = pieces(as_text(p))
            except Exception as e:
                bad.append(f"{p.name}: {str(e)[:60]}")
                continue
            if not ps:
                scans.append(p.name)
                continue
            with c:
                if k in had:
                    drop(c, had[k][0])
                d = c.execute("insert into doc(shelf, path, stamp, size) values(?,?,?,?)", (shelf, k, int(s.st_mtime), s.st_size)).lastrowid
                for h, b in ps:
                    w = Counter(terms(f"{h} {b} {p.stem}"))
                    i = c.execute("insert into part(doc, head, body, n) values(?,?,?,?)", (d, h, b, sum(w.values()))).lastrowid
                    c.executemany("insert into word values(?,?,?)", [(x, i, n) for x, n in w.items()])
            new += 1
        gone = [r for r in c.execute("select id, path from doc where shelf=?", (shelf,)).fetchall() if not Path(r[1]).exists()]
        with c:
            for i, _p in gone:
                drop(c, i)
        n = c.execute("select count(*) from doc where shelf=?", (shelf,)).fetchone()[0]
    finally:
        c.close()
    return f"{shelf}: {n} documents, {new} read just now" + (f", {len(gone)} gone" if gone else "") + (f"; {left} still to read, run it again" if left else "") + (f"\nscans with no text: {', '.join(scans[:6])}" if scans else "") + (f"\ncould not read: {'; '.join(bad[:5])}" if bad else "")


LA = lambda: library_add(DOCS(), "physics")


@cap("Find the passages in your own documents that answer a question, best first, each with its file and page or heading. Use this before answering from general knowledge when the owner asks about their notes or files.", "focal length", question="focal length of a convex lens", _=LA)
def library_search(question: str, shelf: str = "", count: int = 5, _=None):
    q = list(dict.fromkeys(terms(question)))
    if not q:
        raise Bad("ask with a few real words")
    c = lib()
    try:
        N, avg = c.execute("select count(*), avg(n) from part").fetchone()
        if not N:
            raise Bad("the library is empty; add a folder with library_add")
        sc, hit = defaultdict(float), defaultdict(set)
        for w in q:
            r = c.execute("select word.part, word.n, part.n from word join part on part.id=word.part join doc on doc.id=part.doc where w=? and shelf like ?", (w, f"%{shelf.lower()}%")).fetchall()
            idf = math.log(1 + (N - len(r) + .5) / (len(r) + .5))
            for p, f, n in r:
                sc[p] += idf * f * 2.2 / (f + 1.2 * (.25 + .75 * n / avg))
                hit[p].add(w)
        top = sorted(sc, key=lambda p: -sc[p] * (len(hit[p]) / len(q)) ** .5)[:max(1, min(count, 12))]
        o = []
        for p in top:
            h, b, f = c.execute("select head, body, path from part join doc on doc.id=part.doc where part.id=?", (p,)).fetchone()
            o.append(f"[{Path(f).name}{', ' + h if h else ''}]  {f}\n{b[:1100]}")
        return "\n\n".join(o) or "nothing in your documents matches that"
    finally:
        c.close()


@cap("What is in your library: each shelf with its documents, or everything on one shelf.", "physics", _=LA)
def library_shelves(shelf: str = "", _=None):
    c = lib()
    try:
        if shelf:
            return "\n".join(f"{size(s):>9}  {Path(p).name}" for p, s in c.execute("select path, size from doc where shelf like ? order by path limit 300", (f"%{shelf.lower()}%",))) or "no such shelf"
        return "\n".join(f"{s}: {n} documents, {k} passages" for s, n, k in c.execute("select shelf, count(distinct doc.id), count(part.id) from doc left join part on part.doc=doc.id group by shelf")) or "the library is empty"
    finally:
        c.close()


@cap("Take a shelf out of the library. Your files are not touched.", "taken out", shelf="physics", _=LA, **W)
def library_remove(shelf: str, _=None):
    c = lib()
    try:
        with c:
            r = c.execute("select id from doc where shelf=?", (shelf.lower(),)).fetchall()
            for (i,) in r:
                drop(c, i)
        return f"{len(r)} documents taken out of the library" if r else "no such shelf"
    finally:
        c.close()


@cap("Documents most like this one: same subject, other versions, or related notes.", ".", path=lambda: str(Path(DOCS()) / "light.md"), _=LA)
def library_similar(path: str, _=None):
    w = [x for x, _n in Counter(terms(as_text(P(path)))).most_common(25)]
    c = lib()
    try:
        N = c.execute("select count(*) from doc").fetchone()[0] or 1
        s = Counter()
        for x in w:
            r = c.execute("select distinct doc.path from word join part on part.id=word.part join doc on doc.id=part.doc where w=?", (x,)).fetchall()
            for (p,) in r:
                s[p] += math.log(1 + N / len(r))
        return "\n".join(f"{Path(p).name}  {p}" for p, _v in s.most_common(9) if p != str(P(path))) or "nothing in the library is like it."
    finally:
        c.close()


# --- papers of the house, as in paperless --------------------------------------------------------------

def facts(t):
    d = [x for x in re.findall(r"\b(\d{1,2}[ /.-](?:\d{1,2}|[A-Z][a-z]{2,8})[ /.,-]+\d{4}|\d{4}-\d\d-\d\d|[A-Z][a-z]{2,8} \d{1,2}, \d{4})\b", t)]
    m = [float(x.replace(",", "")) for x in re.findall(r"(?:Rs\.?|₹|INR|\$|€|£)\s*([\d,]+(?:\.\d\d)?)", t) if x.strip(",")]
    k = next((n for n, r in (("bill", r"(?i)\binvoice|\bbill\b|amount due|total due"), ("receipt", r"(?i)receipt|paid with thanks"), ("warranty", r"(?i)warranty|guarantee"), ("insurance", r"(?i)insurance|policy no"), ("bank", r"(?i)account statement|ifsc"), ("certificate", r"(?i)certificate|certify"), ("marksheet", r"(?i)mark ?sheet|statement of marks|roll no"), ("ticket", r"(?i)\bpnr\b|boarding|e-?ticket"), ("identity", r"(?i)aadhaar|passport|permanent account"), ("contract", r"(?i)agreement|hereby"), ("letter", r"(?i)dear (sir|madam)|yours (sincerely|faithfully)")) if re.search(r, t)), "other")
    u = re.search(r"(?i)(?:due|expir\w*|valid (?:till|until|upto|up to)|renew\w*)[^\d\n]{0,25}(\d{1,2}[ /.-](?:\d{1,2}|[A-Z][a-z]{2,8})[ /.,-]+\d{4}|\d{4}-\d\d-\d\d)", t)
    return k, d[0] if d else "", max(m, default=0), u[1] if u else ""


@cap("File an important paper (bill, warranty, certificate, ticket): reads it, works out its kind, date, amount and due date, and keeps a searchable record. Works on PDFs, Word files and photos.", "bill", path=lambda: str(Path(DOCS()) / "bill.txt"), **W)
def paper_file(path: str, about: str = "", tags: str = "", ends: str = ""):
    p = P(path)
    t = as_text(p)
    if not t.strip() and p.suffix.lower() == ".pdf":
        from .pdfmore import pdf_scan_to_text
        t = pdf_scan_to_text(str(p), "1")
    k, d, a, u = facts(t)
    e = ends or u
    try:
        e = T.day(re.sub(r"[/.]", "-", e)).isoformat() if e else ""
    except Bad:
        e = ""
    who = next((x.strip() for x in t.splitlines() if len(re.sub(r"[^A-Za-z]", "", x)) > 5 and not re.match(r"(?i)invoice|bill|receipt|date|total|page|\[", x.strip())), "")
    r = T.put("papers", name=about or f"{k}: {who[:60] or p.stem}", path=str(p), sort=k, dated=d, amount=a, ends=e, tags=items(tags) if tags else [], text=re.sub(r"\s+", " ", t)[:6000])
    return f"#{r['id']} {r['name']}\nkind {k}" + (f", dated {d}" if d else "") + (f", amount {num(a)}" if a else "") + (f", ends or due {e}" if e else "")


PF = lambda: paper_file(str(Path(DOCS()) / "bill.txt"))


@cap("Find a filed paper by any words in it, its kind (bill, warranty ...) or tag.", "City Power", words="1,240", _=PF)
def papers_find(words: str = "", _=None):
    r = [x for x in T.rows("papers") if all(w in f"{x['name']} {x['sort']} {' '.join(x['tags'])} {x['text']}".lower() for w in words.lower().split())]
    return "\n".join(f"#{x['id']} {x['name']}" + (f", {x['dated']}" if x["dated"] else "") + (f", {num(x['amount'])}" if x["amount"] else "") + (f", ends {x['ends']}" if x["ends"] else "") + f"\n   {x['path']}" + ("" if Path(x["path"]).exists() else "  (the file has moved)") for x in r[::-1][:25]) or "no filed paper matches"


@cap("Filed papers that end, expire or fall due soon.", "City Power", days=4000, _=PF)
def papers_ending(days: int = 60, _=None):
    from datetime import date
    r = sorted((x["ends"], x["name"]) for x in T.rows("papers") if x["ends"])
    o = [(date.fromisoformat(e) - date.today()).days for e, _n in r]
    return "\n".join(f"{e}  ({'ended' if d < 0 else f'in {d} days'})  {n}" for d, (e, n) in zip(o, r) if d <= days) or "nothing ends soon"


@cap("Total of the amounts on filed papers, by kind or by month.", "1,240", _=PF)
def papers_totals(by: str = "kind", _=None):
    c = Counter()
    for x in T.rows("papers"):
        c[x["sort"] if by == "kind" else x["on"][:7]] += x["amount"]
    return "\n".join(f"{k}: {num(v)}" for k, v in c.most_common()) or "no papers filed yet"


# --- working with long text -----------------------------------------------------------------------------

@cap("Split a book or long document into one file per chapter.", "2 chapters", path=lambda: str(Path(DOCS()) / "light.md"), folder=lambda: str(room() / "chap"), **W)
def book_to_chapters(path: str, folder: str = ""):
    t = as_text(P(path))
    m = [x for x in re.finditer(r"(?m)^(?:#{1,2} .+|(?:CHAPTER|Chapter|UNIT|Unit|PART|Part|LESSON|Lesson)\s+[\dIVXLA-Z][^\n]{0,80})$", t)]
    if len(m) < 2:
        raise Bad("no chapter headings were found in it")
    d = Path(folder).expanduser() if folder else P(path).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    for i, x in enumerate(m):
        free(d / f"{i + 1:02} {re.sub(r'[^A-Za-z0-9 -]', '', x[0])[:60].strip()}.md").write_text(t[x.start():m[i + 1].start() if i + 1 < len(m) else None].strip(), encoding="utf-8")
    return f"{len(m)} chapters in {d}"


@cap("Read your exported ChatGPT or Claude chats (conversations.json) into separate Markdown files you can search, or find words in them.", "1 chats", path=lambda: (lambda p: (p.write_text(json.dumps([{"title": "Lens", "create_time": 1700000000, "mapping": {"a": {"message": {"author": {"role": "user"}, "content": {"parts": ["what is a lens"]}, "create_time": 1}}}}])), str(p))[1])(room() / "conversations.json"), folder=lambda: str(room() / "chats"), **W)
def ai_chats_import(path: str, folder: str = "", only_with: str = ""):
    try:
        j = json.loads(P(path).read_text(encoding="utf-8"))
    except ValueError:
        raise Bad("that is not the conversations.json from the export") from None
    d = Path(folder).expanduser() if folder else P(path).parent / "chats"
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for c in j if isinstance(j, list) else j.get("conversations", []):
        o = []
        if "mapping" in c:
            for m in sorted((x["message"] for x in c["mapping"].values() if x.get("message")), key=lambda m: m.get("create_time") or 0):
                t = "\n".join(x for x in (m.get("content") or {}).get("parts") or [] if isinstance(x, str)).strip()
                if t and m["author"]["role"] in ("user", "assistant"):
                    o.append(f"**{'Me' if m['author']['role'] == 'user' else 'AI'}:** {t}")
            when = datetime.fromtimestamp(c.get("create_time") or 0)
        else:
            o = [f"**{'Me' if m.get('sender') == 'human' else 'AI'}:** {m.get('text', '')}" for m in c.get("chat_messages", []) if m.get("text")]
            when = datetime.fromisoformat((c.get("created_at") or "2000-01-01").replace("Z", "+00:00"))
        t = "\n\n".join(o)
        if t and only_with.lower() in t.lower():
            free(d / f"{when:%Y-%m-%d} {re.sub(r'[^\w -]', '', c.get('title') or c.get('name') or 'chat')[:60].strip()}.md").write_text(t, encoding="utf-8")
            n += 1
    return f"{n} chats in {d}; add that folder to your library to search them"


@cap("Build a glossary from a document: words it defines, with the sentence that explains each.", "lens", path=lambda: (lambda p: (p.write_text("A lens is a piece of glass that bends light. Refraction means the bending of light."), str(p))[1])(room() / "g.txt"))
def glossary_from(path: str):
    t, o = re.sub(r"\s+", " ", as_text(P(path))), {}
    for s in re.split(r"(?<=[.!?])\s+", t):
        m = re.match(r"(?:An? |The )?([A-Z]?[\w' -]{2,40}?) (?:is|are|means|refers to|is defined as|is called|can be defined as) (?:an? |the |when |any )?\w+", s)
        if m and 5 < len(s.split()) < 45 and len(m[1].split()) < 5 and m[1].split()[0].lower() not in ("it", "this", "that", "there", "he", "she", "they", "we", "these", "what", "you", "i", "if", "which", "here"):
            o.setdefault(m[1].strip().lower(), s)
    return "\n".join(f"{k}: {v}" for k, v in sorted(o.items())[:80]) or "it defines no words in a way I can spot"


@cap("Split a long text file into pieces small enough for an AI chat, cut at paragraph ends, each saved as its own file.", "pieces", path=lambda: str(Path(DOCS()) / "light.md"), words_each=12, folder=lambda: str(room() / "pc"), **W)
def split_for_ai(path: str, words_each: int = 3000, folder: str = ""):
    t = as_text(P(path))
    o, cur = [], []
    for b in re.split(r"\n\s*\n", t):
        if cur and sum(len(x.split()) for x in cur) + len(b.split()) > words_each:
            o.append("\n\n".join(cur))
            cur = []
        cur.append(b)
    o += ["\n\n".join(cur)]
    d = Path(folder).expanduser() if folder else P(path).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    for i, x in enumerate(o, 1):
        (d / f"piece {i:02} of {len(o):02}.txt").write_text(f"[Piece {i} of {len(o)}]\n\n{x}", encoding="utf-8")
    return f"{len(o)} pieces in {d}"


@cap("Notes that say the same thing twice across a folder: near-identical paragraphs, so you can merge them.", "same", folder=fresh("nt", a_dot_md="A lens bends light because it slows down in glass and speeds up again.", b_dot_md="A lens bends light because it slows down in the glass and speeds up again."))
def notes_repeated(folder: str):
    g = []
    for p in sorted(P(folder, True).rglob("*")):
        if p.suffix.lower() in (".md", ".txt") and not SKIP & set(p.relative_to(P(folder, True)).parts):
            for b in re.split(r"\n\s*\n", p.read_text(encoding="utf-8", errors="replace")):
                w = terms(b)
                if len(w) >= 5:
                    g.append((p, b.strip(), {hash(tuple(w[i:i + 2])) for i in range(len(w) - 1)}))
    ix, o = defaultdict(list), []
    for i, (_p, _b, s) in enumerate(g):
        c = Counter(j for h in s for j in ix[h] if len(ix[h]) < 200)
        for j, n in c.items():
            if n / len(s | g[j][2]) > .55:
                o.append(f"{g[j][0].name} and {g[i][0].name} say the same:\n   {g[i][1][:160]}")
                break
        for h in s:
            ix[h].append(i)
    return f"{len(o)} repeats\n" + "\n".join(o[:40]) if o else "nothing is said twice"
