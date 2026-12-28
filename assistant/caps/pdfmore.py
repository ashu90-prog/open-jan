"""The rest of the PDF jobs. Ideas from Stirling-PDF, paperless-ngx, OCRmyPDF,
pdf-arranger, booklet tools and dangerzone. Pages are drawn with PDFium (the
engine inside Chrome). The original is never changed."""
import re
from collections import Counter
from pathlib import Path

from .core import Bad, cap, group, items, num
from .files import P, free, size
from .fixtures import _LOCK, made, room

group("PDF tools")
W = {"_tier": "write"}
F = made("d.pdf")
OK = lambda s="": (lambda g: s in g and Path(g.split(" -> ")[-1].split("\n")[0]).exists())


def written(name, *pages, title=""):
    """A real PDF with real text, one string per page."""
    def make():
        with _LOCK:
            p = room() / f"{name}.pdf"
            if p.exists():
                return str(p)
            esc = lambda s: s.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
            o = ["<</Type/Catalog/Pages 2 0 R>>", None, "<</Type/Font/Subtype/Type1/BaseFont/Helvetica>>"]
            kids = []
            for t in pages:
                s = "BT /F1 14 Tf 60 760 Td 18 TL " + " ".join(f"({esc(x)}) Tj T*" for x in t.split("\n") if x) + " ET" if t else ""
                o.append(f"<</Length {len(s)}>>stream\n{s}\nendstream")
                kids.append(len(o) + 1)
                o.append(f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 595 842]/Contents {len(o)} 0 R/Resources<</Font<</F1 3 0 R>>>>>>")
            o[1] = f"<</Type/Pages/Count {len(pages)}/Kids[{' '.join(f'{k} 0 R' for k in kids)}]>>"
            b, at = b"%PDF-1.4\n", []
            for i, x in enumerate(o, 1):
                at.append(len(b))
                b += f"{i} 0 obj\n{x}\nendobj\n".encode("latin-1")
            x = len(b)
            b += f"xref\n0 {len(o) + 1}\n0000000000 65535 f \n".encode() + "".join(f"{a:010} 00000 n \n" for a in at).encode()
            b += f"trailer<</Size {len(o) + 1}/Root 1 0 R>>\nstartxref\n{x}\n%%EOF".encode()
            p.write_bytes(b)
            return str(p)
    return make


D = written("doc", "Chapter 1 Light\nThe speed of light is 299792458 m/s\nmail ada@example.com", "", "Chapter 2 Sound\nSound needs a medium\nName Marks City\nAda 90 Pune\nBo 50 Delhi")
D2 = written("doc2", "Chapter 1 Light\nThe speed of light is about 3e8 m/s\nmail ada@example.com", "", "Chapter 2 Sound\nSound needs a medium")


def rd(path):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        r = PdfReader(str(P(path)))
        if r.is_encrypted and not r.decrypt(""):
            raise Bad("that PDF has a password; unlock it first with pdf_unlock")
        len(r.pages)
        return r
    except (PyPdfError, OSError, ValueError) as e:
        if isinstance(e, Bad):
            raise
        raise Bad(f"that PDF cannot be read ({type(e).__name__}); try pdf_repair") from None


def wr(pages=()):
    from pypdf import PdfWriter
    w = PdfWriter()
    for p in pages:
        w.add_page(p)
    return w


def out_(w, path, tag, out="", note=""):
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(f"{p.stem}-{tag}.pdf"))
    q.parent.mkdir(parents=True, exist_ok=True)
    w.write(str(q))
    return f"{note or tag}, {len(w.pages)} pages, {size(q.stat().st_size)} -> {q}"


def which(s, n):
    """'1-3,5,last' as page numbers from 0; nothing means all."""
    if not str(s).strip():
        return list(range(n))
    o = []
    for x in str(s).replace("last", str(n)).split(","):
        a, d, b = x.strip().partition("-")
        try:
            o += range(int(a or 1) - 1, int(b or (n if d else a)))
        except ValueError:
            raise Bad("write pages like 1-3,5") from None
    if not o or min(o) < 0 or max(o) >= n:
        raise Bad(f"it has {n} page{'s' * (n != 1)}")
    return o


PDFIUM = __import__("threading").RLock()                 # PDFium must not be used by two threads at once


def draw(path, dpi=150, pages=None):
    """Pages as pictures, one at a time."""
    import pypdfium2 as m
    with PDFIUM:
        try:
            d = m.PdfDocument(str(P(path)))
        except m.PdfiumError:
            raise Bad("that PDF will not open; it may have a password or be damaged") from None
        try:
            for i in (range(len(d)) if pages is None else pages):
                g = d[i]
                yield i, g.render(scale=dpi / 72).to_pil().convert("RGB"), g.get_size()
                g.close()
        finally:
            d.close()


def pics(ims, path, tag, out, dpi, note):
    """Pictures back into a PDF."""
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(f"{p.stem}-{tag}.pdf"))
    ims = iter(ims)
    a = next(ims)
    a.save(q, save_all=True, append_images=ims, resolution=dpi, quality=80)
    return f"{note}, {size(q.stat().st_size)} -> {q}"


def words_at(path, find, pages=None):
    """Where words stand: page -> boxes in PDF points from the bottom left."""
    import pypdfium2 as m
    with PDFIUM:
        d = m.PdfDocument(str(P(path)))
        try:
            o = {}
            for i in (range(len(d)) if pages is None else pages):
                g = d[i]
                t = g.get_textpage()
                for f in find:
                    s = t.search(f, match_case=False)
                    while hit := s.get_next():
                        for k in range(t.count_rects(*hit)):
                            o.setdefault(i, []).append(t.get_rect(k))
                t.close()
                g.close()
            return o
        finally:
            d.close()


@cap("Turn PDF pages into pictures (png or jpg), all or some pages.", "3 pictures", path=D, folder=lambda: str(room() / "pp"), **W)
def pdf_to_pictures(path: str, pages: str = "", dpi: int = 150, kind: str = "png", folder: str = ""):
    d = Path(folder).expanduser() if folder else Path(path).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for i, im, _s in draw(path, max(40, min(dpi, 400)), which(pages, len(rd(path).pages))):
        im.save(free(d / f"page-{i + 1:03}.{'jpg' if kind.lower().startswith('j') else 'png'}"))
        n += 1
    return f"{n} pictures in {d}"


def ink(im):
    g = im.convert("L").resize((200, 280))
    return sum(g.histogram()[:200]) / 56000


@cap("Remove the blank pages of a PDF, as scanners leave behind.", OK("2 pages"), path=D, **W)
def pdf_remove_blank_pages(path: str, out: str = ""):
    keep = [i for i, im, _s in draw(path, 40) if ink(im) > .0004]
    r = rd(path)
    if len(keep) == len(r.pages):
        return "there are no blank pages"
    if not keep:
        raise Bad("every page is blank")
    return out_(wr(r.pages[i] for i in keep), path, "no-blanks", out, f"removed {len(r.pages) - len(keep)} blank")


@cap("White text on black for reading a PDF at night, or a softer sepia (look=dark or sepia).", OK("dark"), path=D, **W)
def pdf_night_colours(path: str, look: str = "dark", out: str = ""):
    from PIL import ImageOps

    def go():
        for _i, im, _s in draw(path, 130):
            g = im.convert("L")
            yield ImageOps.colorize(g, "#e8e6e3", "#181a1b") if look != "sepia" else ImageOps.colorize(g, "#3b2f1e", "#f4ecd8")
    return pics(go(), path, look, out, 130, look)


@cap("Black and white copy of a PDF, which saves colour ink and room.", OK("grey"), path=F, **W)
def pdf_grey(path: str, out: str = ""):
    return pics((im.convert("L") for _i, im, _s in draw(path, 140)), path, "grey", out, 140, "grey")


@cap("Make a PDF look like it was printed and scanned: slightly tilted, grainy and grey.", OK("scanned"), path=D, **W)
def pdf_scanned_look(path: str, out: str = ""):
    import random

    import numpy as np
    from PIL import Image, ImageFilter

    def go():
        r = random.Random(7)
        for i, im, _s in draw(path, 130):
            a = np.asarray(im.convert("L").rotate(r.uniform(-.7, .7), fillcolor=250, resample=Image.BICUBIC).filter(ImageFilter.GaussianBlur(.5)), dtype="float32")
            a = a * .93 + 10 + np.random.default_rng(i).normal(0, 5, a.shape)
            yield Image.fromarray(np.clip(a, 0, 255).astype("uint8"))
    return pics(go(), path, "scanned", out, 130, "scanned look")


def texts(path):
    return [(g.extract_text() or "") for g in rd(path).pages]


@cap("Split a PDF wherever a page starts with some words, such as Chapter or Invoice. Each part is named after its first line.", "2 parts", path=D, starts_with="Chapter", folder=lambda: str(room() / "sp"), **W)
def pdf_split_at_words(path: str, starts_with: str, folder: str = ""):
    r, t = rd(path), texts(path)
    at = [i for i, x in enumerate(t) if starts_with.lower() in x.strip()[:200].lower()]
    if not at:
        raise Bad(f"no page starts with {starts_with}" + ("; the PDF is a scan with no text" if not any(t) else ""))
    if at[0]:
        at = [0] + at
    d = Path(folder).expanduser() if folder else Path(path).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    o = []
    for a, b in zip(at, at[1:] + [len(t)]):
        n = re.sub(r"[^\w \-]", "", (t[a].strip().splitlines() or ["part"])[0])[:50].strip() or "part"
        q = free(d / f"{len(o) + 1:02} {n}.pdf")
        wr(r.pages[i] for i in range(a, b)).write(str(q))
        o.append(f"{q.name}: pages {a + 1}-{b}")
    return f"{len(o)} parts in {d}\n" + "\n".join(o)


@cap("Split a PDF at its bookmarks (chapters), one file each.", "bookmarks", path=D, **W)
def pdf_split_at_bookmarks(path: str, folder: str = ""):
    r = rd(path)
    m = [(r.get_destination_page_number(x), x.title) for x in r.outline if not isinstance(x, list)]
    if len(m) < 2:
        return "it has no bookmarks to split at; try pdf_split_at_words"
    d = Path(folder).expanduser() if folder else Path(path).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    for i, (a, t) in enumerate(m):
        b = m[i + 1][0] if i + 1 < len(m) else len(r.pages)
        wr(r.pages[k] for k in range(a, max(a + 1, b))).write(str(free(d / f"{i + 1:02} {re.sub(r'[^A-Za-z0-9 -]', '', t)[:50]}.pdf")))
    return f"{len(m)} parts in {d}"


@cap("Split a scanned stack at its blank pages, one PDF for each document between them.", "2 documents", path=D, folder=lambda: str(room() / "sb"), **W)
def pdf_split_at_blanks(path: str, folder: str = ""):
    r, cur, parts = rd(path), [], []
    for i, im, _s in draw(path, 40):
        if ink(im) > .0004:
            cur.append(i)
        elif cur:
            parts.append(cur)
            cur = []
    parts += [cur] if cur else []
    d = Path(folder).expanduser() if folder else Path(path).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    for k, v in enumerate(parts, 1):
        wr(r.pages[i] for i in v).write(str(free(d / f"document {k:02}.pdf")))
    return f"{len(parts)} documents in {d}"


@cap("Give a PDF a proper file name from its title, date and sender inside. rename=true does it; otherwise it only suggests.", "Chapter 1 Light", path=D, **W)
def pdf_name_it(path: str, rename: bool = False):
    r = rd(path)
    t = (r.pages[0].extract_text() or "").strip()
    m = str((r.metadata or {}).get("/Title") or "").strip()
    n = m if len(m) > 5 and not re.search(r"(?i)untitled|microsoft|\.docx?$|^doc\d", m) else next((x.strip() for x in t.splitlines() if len(re.sub(r"[^A-Za-z]", "", x)) > 4), "")
    if not n:
        raise Bad("there is no text in it to name it by; read the scan first with pdf_scan_to_text")
    d = re.search(r"\b(\d{4}-\d\d-\d\d|\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{1,2} [A-Z][a-z]{2,8},? \d{4})\b", t)
    n = (re.sub(r"[/.]", "-", d[1]) + " " if d else "") + re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", n)
    n = re.sub(r"\s+", " ", n)[:90].strip()
    if rename:
        q = free(P(path).with_name(n + ".pdf"))
        P(path).rename(q)
        return f"renamed -> {q}"
    return n + ".pdf"


@cap("Make a PDF's forms and notes a fixed part of the page, so they cannot be edited.", OK("flat"), path=D, **W)
def pdf_flatten(path: str, dpi: int = 170, out: str = ""):
    return pics((im for _i, im, _s in draw(path, max(72, min(dpi, 300)))), path, "flat", out, max(72, min(dpi, 300)), "flat")


@cap("Rescue a damaged PDF that will not open: reads whatever pages can still be read and writes a clean file.", OK("rescued"), path=D, **W)
def pdf_repair(path: str, out: str = ""):
    from pypdf import PdfReader
    w = wr()
    try:
        r = PdfReader(str(P(path)), strict=False)
        for i in range(len(r.pages)):
            try:
                w.add_page(r.pages[i])
            except Exception:
                continue
    except Exception:
        pass
    if len(w.pages):
        return out_(w, path, "rescued", out, "rescued")
    return pics((im for _i, im, _s in draw(path, 150)), path, "rescued", out, 150, "rescued as pictures")


def risks(r):
    o = Counter()
    c = r.trailer["/Root"]
    for k, n in (("/OpenAction", "does something when opened"), ("/AA", "does something when opened"), ("/AcroForm", "has a form")):
        if k in c:
            o[n] += 1
    if "/Names" in c:
        ns = c["/Names"].get_object()
        o["runs scripts"] += "/JavaScript" in ns
        o["has files inside"] += "/EmbeddedFiles" in ns
    for g in r.pages:
        for a in g.get("/Annots") or []:
            x = a.get_object().get("/A")
            s = x.get_object().get("/S") if x else ""
            if s in ("/JavaScript", "/Launch", "/SubmitForm", "/ImportData"):
                o[{"/JavaScript": "runs scripts", "/Launch": "tries to start a program", "/SubmitForm": "sends form data away", "/ImportData": "loads outside data"}[s]] += 1
            if s == "/URI":
                o["links to websites"] += 1
    return +o


@cap("Is a PDF safe to open? Looks for scripts, programs it starts, files hidden inside and form data sent away.", "nothing", path=D)
def pdf_safety_check(path: str):
    o = risks(rd(path))
    bad = [k for k in o if k in ("runs scripts", "tries to start a program", "sends form data away", "loads outside data")]
    return ("CAREFUL: " if bad else "") + ("; ".join(f"{k} ({v})" if v > 1 else k for k, v in o.items()) or "nothing risky inside: no scripts, no hidden files, nothing it starts")


@cap("Make a PDF safe: drops scripts, auto-actions, hidden files and personal details from its properties.", OK("clean"), path=D, **W)
def pdf_make_safe(path: str, out: str = ""):
    from pypdf import PdfWriter
    r = rd(path)
    w = PdfWriter()
    for g in r.pages:                                     # only pages are carried over; the risky parts hang off the root
        if "/AA" in g:
            del g["/AA"]
        w.add_page(g)
    for g in w.pages:
        for a in list(g.get("/Annots") or []):
            x = a.get_object().get("/A")
            if x and x.get_object().get("/S") in ("/JavaScript", "/Launch", "/SubmitForm", "/ImportData"):
                del a.get_object()["/A"]
    w.metadata = None
    return out_(w, path, "clean", out, "clean")


@cap("Files hidden inside a PDF, saved out if you give a folder.", "no files", path=D)
def pdf_files_inside(path: str, folder: str = ""):
    a = rd(path).attachments
    if not a:
        return "there are no files inside"
    if folder:
        d = Path(folder).expanduser()
        d.mkdir(parents=True, exist_ok=True)
        for n, v in a.items():
            for b in v:
                free(d / Path(n).name).write_bytes(b)
    return "\n".join(f"{n}, {size(sum(map(len, v)))}" for n, v in a.items()) + (f"\nsaved in {folder}" if folder else "")


@cap("Put a file inside a PDF, such as the spreadsheet behind a report.", OK("attached"), path=D, file=made("t.csv"), **W)
def pdf_attach_file(path: str, file: str, out: str = ""):
    w = wr()
    w.append(rd(path))
    w.add_attachment(P(file).name, P(file).read_bytes())
    return out_(w, path, "with-file", out, f"attached {P(file).name}")


@cap("Remove all pictures from a PDF, for quick printing of only the words.", OK("without"), path=D, **W)
def pdf_without_pictures(path: str, out: str = ""):
    w = wr()
    w.append(rd(path))
    w.remove_images()
    return out_(w, path, "no-pictures", out, "without pictures")


@cap("Cut the empty margins off every page so the text is bigger on a phone or tablet.", OK("margins"), path=D, **W)
def pdf_trim_margins(path: str, keep: int = 12, out: str = ""):
    from PIL import ImageChops
    from pypdf.generic import RectangleObject
    w = wr()
    w.append(rd(path))
    for i, im, (pw, ph) in draw(path, 60):
        b = ImageChops.invert(im.convert("L")).point(lambda v: 255 if v > 25 else 0).getbbox()
        if b:
            s = 72 / 60
            m = w.pages[i].mediabox
            box = RectangleObject([max(float(m.left), float(m.left) + b[0] * s - keep), max(float(m.bottom), float(m.bottom) + ph - b[3] * s - keep),
                                   min(float(m.right), float(m.left) + b[2] * s + keep), min(float(m.top), float(m.bottom) + ph - b[1] * s + keep)])
            w.pages[i].cropbox = box
            w.pages[i].mediabox = box
    return out_(w, path, "trimmed", out, "margins cut")


SZ = {"a4": (595, 842), "a5": (420, 595), "a3": (842, 1191), "letter": (612, 792), "legal": (612, 1008)}


@cap("Make every page one paper size (A4, A5, A3, letter, legal), scaled to fit.", OK("a5"), path=D, paper="A5", **W)
def pdf_paper_size(path: str, paper: str = "A4", out: str = ""):
    from pypdf import Transformation
    from pypdf.generic import RectangleObject
    if paper.lower() not in SZ:
        raise Bad("paper is A4, A5, A3, letter or legal")
    w = wr()
    w.append(rd(path))
    for g in w.pages:
        g.transfer_rotation_to_content()
        pw, ph = float(g.mediabox.width), float(g.mediabox.height)
        a, b = SZ[paper.lower()] if pw <= ph else SZ[paper.lower()][::-1]
        k = min(a / pw, b / ph)
        g.add_transformation(Transformation().translate(-float(g.mediabox.left), -float(g.mediabox.bottom)).scale(k).translate((a - pw * k) / 2, (b - ph * k) / 2))
        g.mediabox = g.cropbox = RectangleObject([0, 0, a, b])
    return out_(w, path, paper.lower(), out, paper.lower())


@cap("What changed between two versions of a PDF, line by line with the page.", "299792458", old=D, new=D2)
def pdf_compare(old: str, new: str):
    import difflib
    a, b = ([(i, " ".join(x.split())) for i, t in enumerate(texts(p), 1) for x in t.splitlines() if x.strip()] for p in (old, new))
    if not a and not b:
        raise Bad("neither has any text; they are scans")
    o = []
    for k, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [x[1] for x in a], [x[1] for x in b], autojunk=False).get_opcodes():
        if k != "equal":
            o += [f"page {p} - {t}" for p, t in a[i1:i2]] + [f"page {p} + {t}" for p, t in b[j1:j2]]
    return "\n".join(o[:120]) or "the words are the same"


@cap("Black out words in a PDF for good: the page becomes a picture with the words covered, so nothing can be copied from underneath. Separate words with commas; 'emails' and 'phones' work too.", OK("covered 1"), path=D, words="emails", **W)
def pdf_black_out(path: str, words: str, out: str = ""):
    from PIL import ImageDraw
    t = "\n".join(texts(path))
    f = []
    for x in items(words):
        f += {"emails": re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", t), "phones": re.findall(r"\+?\d[\d -]{8,13}\d", t)}.get(x.lower(), [x])
    at = words_at(path, set(f))
    if not at:
        raise Bad("those words are not in its text" + ("; it is a scan" if not t.strip() else ""))

    def go():
        for i, im, (_w, h) in draw(path, 170):
            d = ImageDraw.Draw(im)
            for l, b, r, u in at.get(i, []):
                s = 170 / 72
                d.rectangle((l * s - 2, (h - u) * s - 3, r * s + 2, (h - b) * s + 3), fill="black")
            yield im
    return pics(go(), path, "blacked-out", out, 170, f"covered {sum(map(len, at.values()))}")


@cap("Highlight words wherever they appear in a PDF, in yellow or any colour.", OK("highlighted 2"), path=D, words="light", **W)
def pdf_highlight(path: str, words: str, colour: str = "yellow", out: str = ""):
    from pypdf.annotations import Highlight
    from pypdf.generic import ArrayObject, FloatObject

    from .media import col
    at = words_at(path, items(words))
    if not at:
        raise Bad("those words are not in it")
    w = wr()
    w.append(rd(path))
    for i, bs in at.items():
        for l, b, r, u in bs:
            w.add_annotation(i, Highlight(rect=(l, b, r, u), quad_points=ArrayObject([FloatObject(x) for x in (l, u, r, u, l, b, r, b)]), highlight_color="%02x%02x%02x" % col(colour)[:3]))
    return out_(w, path, "highlighted", out, f"highlighted {sum(map(len, at.values()))}")


@cap("Notes, comments and highlights people left in a PDF, with the page and author.", "no notes", path=D)
def pdf_notes_read(path: str):
    o = []
    for i, g in enumerate(rd(path).pages, 1):
        for a in g.get("/Annots") or []:
            a = a.get_object()
            if a.get("/Subtype") in ("/Text", "/Highlight", "/FreeText", "/Underline", "/StrikeOut", "/Squiggly"):
                o.append(f"page {i} {a['/Subtype'][1:].lower()}: {a.get('/Contents', '')}" + (f" ({a['/T']})" if "/T" in a else ""))
    return "\n".join(o[:200]) or "there are no notes in it"


@cap("Stick a note on a PDF page, at a place given in percent from the left and top.", OK("note"), path=D, page=1, text="Check this", **W)
def pdf_note_add(path: str, page: int, text: str, left: float = 80, top: float = 10, out: str = ""):
    from pypdf.annotations import Text
    w = wr()
    w.append(rd(path))
    i = which(page, len(w.pages))[0]
    m = w.pages[i].mediabox
    x, y = float(m.width) * left / 100, float(m.height) * (100 - top) / 100
    w.add_annotation(i, Text(text=text, rect=(x, y - 20, x + 20, y), open=True))
    return out_(w, path, "noted", out, "note added")


@cap("Stamp a word on a PDF page such as PAID, APPROVED or RECEIVED with today's date, in a coloured box.", OK("PAID"), path=D, word="PAID", **W)
def pdf_stamp(path: str, word: str = "RECEIVED", pages: str = "1", colour: str = "firebrick", out: str = ""):
    from datetime import date

    from PIL import Image, ImageDraw

    from .media import col, font
    from .office import stamp
    want = which(pages, len(rd(path).pages))

    def paint(im, i, n):
        if i not in want:
            return
        s = 2
        t = Image.new("RGBA", (190 * s, 62 * s), (0, 0, 0, 0))
        d = ImageDraw.Draw(t)
        c = (*col(colour)[:3], 215)
        d.rounded_rectangle((3, 3, t.width - 4, t.height - 4), 8 * s, outline=c, width=3 * s)
        d.text((t.width / 2, 24 * s), word.upper(), font=font(24 * s), fill=c, anchor="mm")
        d.text((t.width / 2, 47 * s), f"{date.today():%d %b %Y}", font=font(11 * s), fill=c, anchor="mm")
        t = t.rotate(12, expand=True, resample=Image.BICUBIC)
        im.alpha_composite(t, (max(0, im.width - t.width - 30 * s), 30 * s))
    return f"{word.upper()} -> {stamp(path, 'stamped', out, paint)}"


@cap("Put pages in booklet order, two to a sheet: print both sides (flip on short edge), fold in the middle.", OK("booklet"), path=D, **W)
def pdf_booklet(path: str, out: str = ""):
    from pypdf import PageObject, Transformation
    ps = list(rd(path).pages)
    n = -(-len(ps) // 4) * 4
    ps += [None] * (n - len(ps))
    a, b = float(ps[0].mediabox.width), float(ps[0].mediabox.height)
    w = wr()
    for i in range(n // 2):
        l, r = (ps[n - 1 - i], ps[i]) if i % 2 == 0 else (ps[i], ps[n - 1 - i])
        s = PageObject.create_blank_page(width=2 * a, height=b)
        for k, g in ((0, l), (a, r)):
            if g is not None:
                s.merge_transformed_page(g, Transformation().translate(k, 0))
        w.add_page(s)
    return out_(w, path, "booklet", out, f"booklet on {n // 4} sheets")


@cap("Cut double-page book scans into single pages, left then right.", OK("6 pages"), path=D, **W)
def pdf_split_spreads(path: str, out: str = ""):
    import copy

    from pypdf.generic import RectangleObject
    w = wr()
    for g in rd(path).pages:
        m = g.mediabox
        mid = (float(m.left) + float(m.right)) / 2
        for a, b in ((float(m.left), mid), (mid, float(m.right))):
            h = copy.copy(g)
            box = RectangleObject([a, float(m.bottom), b, float(m.top)])
            q = w.add_page(h)
            q.mediabox = q.cropbox = box
    return out_(w, path, "singles", out, "cut in half")


def ocr(im):
    import base64
    import io

    from ..desktop.ocr import read
    from ..desktop.screen import Shot
    b = io.BytesIO()
    im.save(b, "PNG")
    ls, err = read(shot=Shot(base64.b64encode(b.getvalue()).decode(), im.width, im.height, 1.0, (0, 0)))
    if err and not ls:
        raise Bad(f"the text reader said: {err}")
    return ls


@cap("Read a scanned PDF: the words on each page, using the text reader built into Windows. Nothing is uploaded.", "Light", path=D, pages="1")
def pdf_scan_to_text(path: str, pages: str = "", save_to: str = ""):
    o = []
    for i, im, _s in draw(path, 170, which(pages, len(rd(path).pages))[:60]):
        o.append(f"--- page {i + 1}\n" + "\n".join(x.text for x in ocr(im)))
    t = "\n".join(o)
    if save_to:
        q = free(Path(save_to).expanduser())
        q.write_text(t, encoding="utf-8")
        return f"{len(o)} pages read -> {q}"
    return t[:20000]


@cap("Make a scanned PDF searchable: lays unseen text over the picture so Ctrl+F and copy work.", OK("searchable"), path=D, **W)
def pdf_make_searchable(path: str, out: str = ""):
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, NameObject as N
    w = wr()
    w.append(rd(path))
    f = w._add_object(DictionaryObject({N("/Type"): N("/Font"), N("/Subtype"): N("/Type1"), N("/BaseFont"): N("/Helvetica"), N("/Encoding"): N("/WinAnsiEncoding")}))
    n = 0
    for i, im, (_w, h) in draw(path, 170):
        g = w.pages[i]
        if len((g.extract_text() or "").strip()) > 30:
            continue
        s, b = 72 / 170, []
        for x in ocr(im):
            t = x.text.encode("cp1252", "replace").decode("cp1252").replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
            z = max(4, x.h * s)
            b.append(f"BT 3 Tr /JanF {z:.1f} Tf {max(5, 100 * x.w * s / max(1, .5 * z * len(x.text))):.0f} Tz {x.x * s:.1f} {h - (x.y + x.h) * s:.1f} Td ({t}) Tj ET")
        if not b:
            continue
        n += 1
        r = g.get("/Resources")
        r = r.get_object() if r is not None else DictionaryObject()
        g[N("/Resources")] = r
        fs = r.get("/Font")
        fs = fs.get_object() if fs is not None else DictionaryObject()
        fs[N("/JanF")] = f
        r[N("/Font")] = fs
        st = DecodedStreamObject()
        st.set_data(("Q\n" + "\n".join(b)).encode("cp1252"))
        q0 = DecodedStreamObject()
        q0.set_data(b"q\n")
        c = g.get("/Contents")
        c = c.get_object() if c is not None else None
        old = list(c) if isinstance(c, ArrayObject) else [w._add_object(c)] if c is not None else []
        g[N("/Contents")] = ArrayObject([w._add_object(q0), *old, w._add_object(st)])
    return out_(w, path, "searchable", out, f"searchable, read {n} pages")


@cap("Turn pages that were scanned sideways or upside down the right way up, by trying which way reads best.", "", path=D, **W)
def pdf_fix_rotation(path: str, out: str = ""):
    w = wr()
    w.append(rd(path))
    k = []
    for i, im, _s in draw(path, 90):
        if ink(im) < .0004 or i >= 40:
            continue
        best, turn = -1, 0
        for a in (0, 90, 180, 270):
            sc = sum(len(re.findall(r"[A-Za-z]{3,}", x.text)) for x in ocr(im.rotate(-a, expand=True, fillcolor="white")))
            if sc > best * 1.3 or best < 0:
                best, turn = sc, a
            if a == 0 and sc >= 12:
                break
        if turn:
            w.pages[i].rotate(turn)
            k.append(str(i + 1))
    return out_(w, path, "upright", out, f"turned pages {', '.join(k)}") if k else "every page is already the right way up"


@cap("Who signed a PDF digitally, when, and whether the file was changed after signing. It does not prove the signer's identity.", "not signed", path=D)
def pdf_signatures(path: str):
    b, o = P(path).read_bytes(), []
    for f in (rd(path).get_fields() or {}).values():
        v = f.get("/V")
        v = v.get_object() if v is not None and hasattr(v, "get_object") else None
        if isinstance(v, dict) and "/ByteRange" in v:
            r = [int(x) for x in v["/ByteRange"]]
            who = v.get("/Name") or "?"
            try:
                from cryptography.hazmat.primitives.serialization.pkcs7 import load_der_pkcs7_certificates as ld
                who = "; ".join(c.subject.rfc4514_string() for c in ld(bytes(v["/Contents"]).rstrip(b"\0"))[:1]) or who
            except Exception:
                pass
            o.append(f"signed by {who}, {v.get('/M', 'no date')}: " + ("nothing added after signing" if r[2] + r[3] >= len(b) - 2 else "CHANGED or added to after signing"))
    return "\n".join(o) or "it is not signed digitally"


@cap("Lay a PDF on letterhead or a background PDF: its first page goes under every page.", OK("letterhead"), path=D, background=F, **W)
def pdf_on_letterhead(path: str, background: str, out: str = ""):
    bg = rd(background).pages[0]
    w = wr()
    w.append(rd(path))
    for g in w.pages:
        k = float(g.mediabox.width) / float(bg.mediabox.width)
        from pypdf import Transformation
        g.merge_transformed_page(bg, Transformation().scale(k, float(g.mediabox.height) / float(bg.mediabox.height)), over=False)
    return out_(w, path, "letterhead", out, "on letterhead")


@cap("Tables inside a PDF as CSV, read by where the words stand on the page. Saved beside the PDF, or shown if show=true.", "Ada,90,Pune", path=D, pages="3", show=True, **W)
def pdf_tables(path: str, pages: str = "", show: bool = False):
    import csv
    import io
    rs = []
    r = rd(path)
    for i in which(pages, len(r.pages)):
        for ln in (r.pages[i].extract_text(extraction_mode="layout") or "").splitlines():
            c = re.split(r"\s{2,}|\t", ln.strip())
            if len(c) == 1 and ln.count(" ") and re.search(r"\d", ln) or (len(c) == 1 and rs and len(ln.split()) == len(rs[-1]) > 1):
                c = ln.split()
            if len(c) > 1:
                rs.append(c)
    if not rs:
        raise Bad("no table could be made out; if it is a scan, make it searchable first")
    n = Counter(map(len, rs)).most_common(1)[0][0]
    keep = [x for x in rs if abs(len(x) - n) <= 1]
    f = io.StringIO()
    csv.writer(f, lineterminator="\n").writerows(keep)
    if show:
        return f.getvalue()[:12000]
    q = free(P(path).with_suffix(".csv"))
    q.write_text(f.getvalue(), encoding="utf-8-sig")
    return f"{len(keep)} rows of about {n} columns -> {q}"


@cap("The text of a PDF as a Word document you can edit, with headings guessed. Pictures and exact layout are not kept.", OK("Word"), path=D, **W)
def pdf_to_word(path: str, out: str = ""):
    from .office import make_word_document
    o = []
    for t in texts(path):
        buf = ""
        for ln in t.splitlines():
            ln = ln.strip()
            if not ln:
                continue
            if re.match(r"(?i)(chapter|section|unit|part) \d|^\d+(\.\d+)* [A-Z]", ln) and len(ln) < 80:
                o += [buf, "## " + ln] if buf else ["## " + ln]
                buf = ""
            else:
                buf = f"{buf} {ln}".strip()
                if ln.endswith((".", "!", "?", ":")):
                    o.append(buf)
                    buf = ""
        o += [buf] if buf else []
    if not o:
        raise Bad("there is no text in it; it is a scan. Use pdf_scan_to_text")
    q = free(Path(out).expanduser() if out else P(path).with_suffix(".docx"))
    make_word_document("\n\n".join(o), out=str(q))
    return f"Word document -> {q}"


@cap("Add a clickable contents list (bookmarks) to a PDF, from lines like 'Light = 1; Sound = 3' or found from chapter headings if you give none.", OK("2 bookmarks"), path=D, **W)
def pdf_add_bookmarks(path: str, entries: str = "", out: str = ""):
    w = wr()
    w.append(rd(path))
    if entries.strip():
        e = [(m[1].strip(), int(m[2])) for x in re.split(r"[;\n]", entries) if (m := re.match(r"(.+?)\s*[=:]\s*(\d+)\s*$", x.strip()))]
    else:
        e = [(ln.strip()[:80], i) for i, t in enumerate(texts(path), 1) for ln in t.splitlines()[:4] if re.match(r"(?i)\s*(chapter|section|unit|part|lesson|exercise)\s+\w+", ln)]
    if not e:
        raise Bad("no headings were found; write them like: Light = 1; Sound = 3")
    for t, p in e:
        w.add_outline_item(t, which(p, len(w.pages))[0])
    return out_(w, path, "bookmarked", out, f"{len(e)} bookmarks")


@cap("Pull out all the pages of a PDF that mention some words, into a new PDF.", OK("1 pages"), path=D, words="sound", **W)
def pdf_pages_about(path: str, words: str, out: str = ""):
    r = rd(path)
    k = [i for i, t in enumerate(texts(path)) if any(x.lower() in t.lower() for x in items(words))]
    if not k:
        raise Bad("no page mentions that")
    return out_(wr(r.pages[i] for i in k), path, "about-" + re.sub(r"\W+", "-", items(words)[0])[:20], out, "found on pages " + ", ".join(str(i + 1) for i in k))


@cap("One long picture of a whole PDF, pages one under the other, for sending in chat.", OK(), path=D, **W)
def pdf_as_long_picture(path: str, width: int = 900, out: str = ""):
    from PIL import Image
    ims = []
    for i, im, _s in draw(path, 110):
        ims.append(im.resize((width, int(im.height * width / im.width))))
        if sum(x.height for x in ims) > 60000:
            break
    t = Image.new("RGB", (width, sum(x.height for x in ims)), "white")
    y = 0
    for x in ims:
        t.paste(x, (0, y))
        y += x.height
    q = free(Path(out).expanduser() if out else P(path).with_suffix(".jpg"))
    t.save(q, quality=85)
    return f"{len(ims)} pages, {t.width} x {t.height} -> {q}"


@cap("Merge every PDF and picture in a folder into one PDF, in name order.", OK("2 files"), folder=lambda: (lambda d: (d.mkdir(exist_ok=True), __import__("shutil").copy(D(), d / "a.pdf"), __import__("shutil").copy(made("img1.png")(), d / "b.png"), str(d))[-1])(room() / "mrg"), out=lambda: str(room() / "merged.pdf"), **W)
def pdf_merge_folder(folder: str, out: str = ""):
    import io

    from PIL import Image

    from .text import natural_sort  # noqa: F401  (the same order Explorer shows)
    d = P(folder, True)
    fs = sorted((p for p in d.iterdir() if p.suffix.lower() in (".pdf", ".jpg", ".jpeg", ".png", ".webp", ".bmp")), key=lambda p: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", p.name.lower())])
    if not fs:
        raise Bad("there are no PDFs or pictures there")
    w = wr()
    for p in fs:
        if p.suffix.lower() == ".pdf":
            w.append(rd(p))
        else:
            b = io.BytesIO()
            im = Image.open(p).convert("RGB")
            im.save(b, "PDF", resolution=max(72, im.width / 8.27))
            w.append(b)
    q = free(Path(out).expanduser() if out else d / f"{d.name}.pdf")
    w.write(str(q))
    return f"{len(fs)} files, {len(w.pages)} pages -> {q}"
