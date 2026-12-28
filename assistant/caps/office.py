"""Excel, Word, PowerPoint and PDF files, written directly so nothing has to be
installed. The original is never changed: each result is a new file."""
import html
import re
from collections import Counter
from pathlib import Path

from .core import Bad, cap, group, items, lines, num
from .files import P, free, size
from .fixtures import made

group("Excel, Word, PowerPoint and PDF")
X = made("sales.xlsx")
F = made("d.pdf")
W = {"_tier": "write"}


def book(path, values=True):
    import openpyxl
    try:
        return openpyxl.load_workbook(P(path), data_only=values)
    except (KeyError, OSError, ValueError, openpyxl.utils.exceptions.InvalidFileException):
        raise Bad("that is not an Excel file I can open (.xlsx)") from None


def sheet(b, name=""):
    if name and name not in b.sheetnames:
        raise Bad(f"there is no sheet {name!r}; there are {', '.join(b.sheetnames)}")
    return b[name] if name else b.active


def table(path, name=""):
    b = book(path)
    r = [list(x) for x in sheet(b, name).iter_rows(values_only=True)]
    b.close()
    r = [x for x in r if any(c is not None for c in x)]
    if len(r) < 2:
        raise Bad("that sheet has no rows under its headings")
    return [str(c or "") for c in r[0]], r[1:]


def col(h, name):
    for i, c in enumerate(h):
        if c.lower() == str(name).strip().lower():
            return i
    raise Bad(f"there is no column {name!r}; there are {', '.join(h)}")


def beside(path, tag, out="", ext=""):
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(f"{p.stem}-{tag}{ext or p.suffix}"))
    q.parent.mkdir(parents=True, exist_ok=True)
    return q


def put(h, rows, path, tag, out=""):
    import openpyxl
    from openpyxl.styles import Font
    b = openpyxl.Workbook()
    s = b.active
    for r in [h] + rows:
        s.append([_safe(c) for c in r])
    for c in s[1]:
        c.font = Font(bold=True)
    s.freeze_panes = "A2"
    for i, k in enumerate(h, 1):
        s.column_dimensions[openpyxl.utils.get_column_letter(i)].width = min(50, max([len(str(k))] + [len(str(r[i - 1] or "")) for r in rows[:500] if len(r) >= i]) + 2)
    q = beside(path, tag, out, ".xlsx")
    b.save(q)
    return f"{len(rows)} rows -> {q}"


def _safe(c):
    """Text that starts like a formula stays text when the sheet is opened."""
    return "'" + c if isinstance(c, str) and c[:1] in "=+@" else c


def val(c):
    """The number in a cell, also when it was typed as text such as '1,200' or '₹500'."""
    if isinstance(c, str):
        m = re.fullmatch(r"\s*(?:₹|rs\.?|inr|\$|€|£)?\s*(-?(?:\d{1,3}(?:,\d{2,3})+|\d+)(?:\.\d+)?|-?\.\d+)\s*", c, re.I)
        if not m or re.match(r"\s*0\d", c) or len(m[1]) > 15:       # 007 and long codes are labels, not amounts
            return None
        n = float(m[1].replace(",", ""))
        return int(n) if n.is_integer() else n
    return c if isinstance(c, (int, float)) and not isinstance(c, bool) else None


def same(a, b):
    return str(a if a is not None else "").strip().lower() == str(b).strip().lower()


@cap("Read part of an Excel sheet as text.", "Lucknow", path=X)
def excel_read(path: str, sheet_name: str = "", rows: int = 40):
    h, r = table(path, sheet_name)
    return "\n".join(" | ".join("" if c is None else str(c) for c in x) for x in [h] + r[:max(1, min(rows, 400))]) + (f"\n({len(r)} rows in all)")


@cap("Totals, averages and gaps for every column of an Excel sheet.", "total 65", path=X)
def excel_summary(path: str, sheet_name: str = ""):
    h, r = table(path, sheet_name)
    out = [f"{len(r)} rows"]
    for i, k in enumerate(h):
        v = [x[i] for x in r if x[i] is not None]
        n = [val(c) for c in v if val(c) is not None]
        gap = len(r) - len(v)
        out.append(f"{k}: " + (f"total {num(sum(n))}, average {num(sum(n) / len(n))}, {num(min(n))} to {num(max(n))}" if n and len(n) > len(v) / 2
                               else f"{len(set(map(str, v)))} different, most often {Counter(map(str, v)).most_common(1)[0][0] if v else '-'}") + (f", {gap} empty" if gap else ""))
    return "\n".join(out)


@cap("Rows of an Excel sheet that match, saved to a new file. How: is, contains, above, below, not.", "2 rows", **W, path=X, column="city", how="is", value="Delhi")
def excel_filter(path: str, column: str, how: str, value: str, sheet_name: str = "", out: str = ""):
    h, r = table(path, sheet_name)
    i = col(h, column)
    how = {"=": "is", "==": "is", "equals": "is", "!=": "not", "is not": "not", ">": "above", "more than": "above", "over": "above",
           "<": "below", "less than": "below", "under": "below", "has": "contains"}.get(how.strip().lower(), how.strip())
    if how.lower() in ("above", "below") and val(value) is None:
        raise Bad(f"{value!r} is not a number to compare with")
    f = {"is": lambda c: same(c, value), "not": lambda c: not same(c, value), "contains": lambda c: value.lower() in str(c or "").lower(),
         "above": lambda c: val(c) is not None and val(c) > val(value), "below": lambda c: val(c) is not None and val(c) < val(value)}.get(how.lower())
    if not f:
        raise Bad("how is one of: is, not, contains, above, below")
    return put(h, [x for x in r if f(x[i])], path, "filtered", out)


@cap("Sort an Excel sheet by a column into a new file.", "4 rows", **W, path=X, column="amount", largest_first=True)
def excel_sort(path: str, column: str, largest_first: bool = False, sheet_name: str = "", out: str = ""):
    h, r = table(path, sheet_name)
    i = col(h, column)
    full = sorted([x for x in r if x[i] is not None], key=lambda x: (val(x[i]) is None, val(x[i]) if val(x[i]) is not None else str(x[i]).lower()), reverse=largest_first)
    return put(h, full + [x for x in r if x[i] is None], path, "sorted", out)


@cap("Group an Excel sheet and add up a column for each group.", "Delhi: total 30", path=X, by="city", column="amount")
def excel_group(path: str, by: str, column: str, sheet_name: str = ""):
    h, r = table(path, sheet_name)
    a, b, g = col(h, by), col(h, column), {}
    for x in r:
        g.setdefault(str(x[a]), []).append(val(x[b]) or 0)
    return "\n".join(f"{k}: total {num(sum(v))}, average {num(sum(v) / len(v))}, {len(v)} rows" for k, v in sorted(g.items(), key=lambda t: -sum(t[1])))


@cap("Cross table from an Excel sheet: rows by one column, columns by another, adding up a third.", "3 rows", **W, path=X, down="city", across="item", column="amount")
def excel_pivot(path: str, down: str, across: str, column: str, sheet_name: str = "", out: str = ""):
    h, r = table(path, sheet_name)
    a, b, c, t = col(h, down), col(h, across), col(h, column), Counter()
    for x in r:
        t[str(x[a]), str(x[b])] += val(x[c]) or 0
    cs = sorted({k[1] for k in t})
    return put([down] + cs + ["Total"], [[k] + [t.get((k, j), 0) for j in cs] + [sum(t.get((k, j), 0) for j in cs)] for k in sorted({k[0] for k in t})], path, "pivot", out)


@cap("Remove repeated rows from an Excel sheet, judged by some columns or all.", "3 rows", **W, path=X, columns="city")
def excel_remove_duplicates(path: str, columns: str = "", sheet_name: str = "", out: str = ""):
    h, r = table(path, sheet_name)
    ix = [col(h, c) for c in items(columns)] if columns else range(len(h))
    seen, keep = set(), []
    for x in r:
        k = tuple(str(x[i]).strip().lower() for i in ix)
        if k not in seen:
            seen.add(k)
            keep.append(x)
    return put(h, keep, path, "unique", out)


@cap("Bring columns from a second Excel file into the first, matched on a shared column.", "4 rows", **W, path=X, other=X, on="city")
def excel_join(path: str, other: str, on: str, out: str = ""):
    h, r = table(path)
    k, s = table(other)
    a, b = col(h, on), col(k, on)
    d = {}
    for x in s:
        d.setdefault(str(x[b]).strip().lower(), x)
    ex = [i for i in range(len(k)) if i != b]
    return put(h + [k[i] if k[i] not in h else f"{k[i]} (2)" for i in ex],
               [x + [d.get(str(x[a]).strip().lower(), [None] * len(k))[i] for i in ex] for x in r], path, "joined", out)


@cap("What changed between two Excel files, matched on a column.", "no differences", first=X, second=X, on="amount")
def excel_compare(first: str, second: str, on: str):
    h, r = table(first)
    k, s = table(second)
    a, b = {str(x[col(h, on)]): x for x in r}, {str(x[col(k, on)]): x for x in s}
    out = [f"only in the first: {i}" for i in a if i not in b] + [f"only in the second: {i}" for i in b if i not in a]
    for i in a.keys() & b.keys():
        for j, c in enumerate(h):
            if c in k and a[i][j] != b[i][k.index(c)]:
                out.append(f"{i}, {c}: {a[i][j]} became {b[i][k.index(c)]}")
    return "\n".join(out[:200]) or "no differences"


@cap("Split an Excel sheet into one file for each value of a column.", "3 files", **W, path=lambda: _own(), column="city")
def excel_split(path: str, column: str, sheet_name: str = ""):
    h, r = table(path, sheet_name)
    i, g = col(h, column), {}
    for x in r:
        g.setdefault(str(x[i]), []).append(x)
    if len(g) > 100:
        raise Bad(f"that would make {len(g)} files")
    for k, v in g.items():
        put(h, v, path, re.sub(r"[^\w -]", "_", k)[:40] or "empty")
    return f"{len(g)} files -> {P(path).parent}"


@cap("Put several Excel files with the same columns into one.", "8 rows", **W, paths=lambda: f"{X()}, {X()}")
def excel_stack(paths: str, out: str = ""):
    hs, al = None, []
    for p in items(paths):
        h, r = table(p)
        hs = hs or h
        if [c.lower() for c in h] != [c.lower() for c in hs]:
            raise Bad(f"{Path(p).name} has different columns")
        al += [x + [Path(p).name] for x in r]
    return put(hs + ["from file"], al, items(paths)[0], "stacked", out)


@cap("Add a worked-out column to an Excel sheet, such as price*quantity. Column names are used as letters.", "4 rows", **W, path=X, name="double", formula="amount*2")
def excel_add_column(path: str, name: str, formula: str, sheet_name: str = "", out: str = ""):
    from .safe_eval import safe_eval as evaluate
    h, r = table(path, sheet_name)
    keys = [f"column_{i}" for i in range(len(h))]           # any alphabet and any spaces are fine in a real name
    at = {c.strip().lower(): k for c, k in reversed(list(zip(h, keys))) if c.strip()}
    f = re.sub("|".join(rf"(?<![A-Za-z0-9_]){re.escape(c)}(?![A-Za-z0-9_])" for c in sorted(at, key=len, reverse=True)) or r"(?!)",
               lambda m: at[m[0].lower()], formula, flags=re.I)
    res = []
    for x in r:
        try:
            res.append(x + [evaluate(f, {k: val(x[i]) for i, k in enumerate(keys) if val(x[i]) is not None})])
        except (ValueError, ZeroDivisionError, TypeError):
            res.append(x + [None])
    if all(x[-1] is None for x in res):
        raise Bad(f"I could not work out {formula!r}; columns are {', '.join(h)}")
    return put(h + [name], res, path, "with-" + re.sub(r"\W+", "-", name), out)


@cap("Fill the empty cells of a column: with a value, or 'above' to copy the cell above.", "4 rows", **W, path=X, column="item", value="unknown")
def excel_fill_gaps(path: str, column: str, value: str, sheet_name: str = "", out: str = ""):
    h, r = table(path, sheet_name)
    i, last = col(h, column), None
    for x in r:
        if x[i] is None:
            x[i] = last if value.lower() == "above" else value
        last = x[i]
    return put(h, r, path, "filled", out)


@cap("Find a word in every sheet of an Excel file.", "Sales!A3", path=X, word="Lucknow")
def excel_find(path: str, word: str):
    b = book(path)
    o = [f"{s.title}!{c.coordinate}: {c.value}" for s in b for r in s.iter_rows() for c in r if c.value is not None and word.lower() in str(c.value).lower()]
    b.close()
    return "\n".join(o[:100]) or "not found"


@cap("Change one cell of an Excel file, in a copy. A value starting with = is a formula.", "B2", **W, path=X, cell="B2", value="pencil")
def excel_set_cell(path: str, cell: str, value: str, sheet_name: str = "", out: str = ""):
    if not re.fullmatch(r"[A-Za-z]{1,3}\d{1,7}", cell):
        raise Bad("write the cell like B2")
    b = book(path, False)
    s = sheet(b, sheet_name)
    old = s[cell.upper()].value
    s[cell.upper()] = float(value) if re.fullmatch(r"-?\d+(\.\d+)?", value) else value
    q = beside(path, "edited", out)
    b.save(q)
    return f"{cell.upper()} was {old!r}, now {value!r} -> {q}"


@cap("Add a chart to an Excel file, in a copy. Kind: bar, line or pie.", "chart", **W, path=X, labels="city", numbers="amount", kind="bar")
def excel_chart(path: str, labels: str, numbers: str, kind: str = "bar", sheet_name: str = "", out: str = ""):
    from openpyxl.chart import BarChart, LineChart, PieChart, Reference
    k = {"bar": BarChart, "line": LineChart, "pie": PieChart}.get(kind.lower())
    if not k:
        raise Bad("kind is bar, line or pie")
    b = book(path, False)
    s = sheet(b, sheet_name)
    h = [str(c.value or "") for c in s[1]]
    a, v = col(h, labels) + 1, col(h, numbers) + 1
    c = k()
    c.title = numbers
    c.add_data(Reference(s, min_col=v, min_row=1, max_row=s.max_row), titles_from_data=True)
    c.set_categories(Reference(s, min_col=a, min_row=2, max_row=s.max_row))
    s.add_chart(c, f"{chr(65 + min(len(h) + 1, 24))}2")
    q = beside(path, "chart", out)
    b.save(q)
    return f"chart added -> {q}"


@cap("Colour cells above or below a number in an Excel column, in a copy.", "coloured", **W, path=X, column="amount", above=15)
def excel_highlight(path: str, column: str, above: float, sheet_name: str = "", out: str = ""):
    from openpyxl.styles import PatternFill
    b = book(path, False)
    s = sheet(b, sheet_name)
    i, k = col([str(c.value or "") for c in s[1]], column), 0
    for r in s.iter_rows(min_row=2):
        if val(r[i].value) is not None and val(r[i].value) > above:
            r[i].fill = PatternFill("solid", fgColor="FFF2CC")
            k += 1
    q = beside(path, "highlighted", out)
    b.save(q)
    return f"{k} cells coloured -> {q}"


@cap("Make an Excel file from lines of text separated by commas.", "2 rows", **W, text="name,marks\nAda,90\nBo,80", out=lambda: str(P(X()).parent / "made.xlsx"))
def excel_from_text(text: str, out: str):
    import csv
    r = [x for x in csv.reader(lines(text)) if x]
    n = [[float(c) if re.fullmatch(r"-?\d+(\.\d+)?", c.strip()) and not re.match(r"0\d", c) else c for c in x] for x in r[1:]]
    return put(r[0], n, out, "", out)


@cap("A sheet of an Excel file as JSON.", '"city": "Delhi"', path=X)
def excel_to_json(path: str, sheet_name: str = "", rows: int = 200):
    import json
    h, r = table(path, sheet_name)
    return json.dumps([dict(zip(h, x)) for x in r[:max(1, min(rows, 5000))]], indent=1, ensure_ascii=False, default=str)


# -- Word and PowerPoint, written as the zip of XML that they are
CT = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG = "http://schemas.openxmlformats.org/package/2006"


def pack(q, files):
    import zipfile
    with zipfile.ZipFile(q, "w", zipfile.ZIP_DEFLATED) as z:
        for k, v in files.items():
            z.writestr(k, CT + v)
    return q


def runs(t):
    out = []
    for part in re.split(r"(\*\*.+?\*\*|\*.+?\*)", t):
        if part:
            b, i = part.startswith("**") and len(part) > 4, part.startswith("*") and not part.startswith("**") and len(part) > 2
            s = part.strip("*") if b or i else part
            out.append(f'<w:r><w:rPr>{"<w:b/>" if b else ""}{"<w:i/>" if i else ""}</w:rPr><w:t xml:space="preserve">{html.escape(s)}</w:t></w:r>')
    return "".join(out)


def docx(text, q):
    W_ = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    body, tab = [], []

    def flush():
        if tab:
            b = "".join(f'<w:{s} w:val="single" w:sz="4" w:color="999999"/>' for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
            body.append(f'<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>{b}</w:tblBorders></w:tblPr>' + "".join(
                "<w:tr>" + "".join(f"<w:tc><w:p>{runs(('**' + c + '**') if n == 0 and c else c)}</w:p></w:tc>" for c in r) + "</w:tr>" for n, r in enumerate(tab)) + "</w:tbl><w:p/>")
            tab.clear()
    for ln in text.splitlines():
        if ln.strip().startswith("|"):
            c = [x.strip() for x in ln.strip().strip("|").split("|")]
            if not all(re.fullmatch(r":?-{2,}:?", x) for x in c):
                tab.append(c)
            continue
        flush()
        h = re.match(r"(#{1,3})\s+(.*)", ln)
        b = re.match(r"\s*[-*•]\s+(.*)", ln)
        if ln.strip() == "---":
            body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        elif h:
            body.append(f'<w:p><w:pPr><w:pStyle w:val="Heading{len(h[1])}"/></w:pPr>{runs(h[2])}</w:p>')
        elif b:
            body.append(f'<w:p><w:pPr><w:ind w:left="500" w:hanging="250"/></w:pPr>{runs("•  " + b[1])}</w:p>')
        elif ln.strip():
            body.append(f"<w:p>{runs(ln)}</w:p>")
    flush()
    st = "".join(f'<w:style w:type="paragraph" w:styleId="Heading{n}"><w:name w:val="heading {n}"/><w:basedOn w:val="Normal"/><w:pPr><w:keepNext/><w:spacing w:before="{320 - 60 * n}" w:after="100"/><w:outlineLvl w:val="{n - 1}"/></w:pPr><w:rPr><w:b/><w:sz w:val="{z}"/></w:rPr></w:style>' for n, z in ((1, 36), (2, 28), (3, 24)))
    return pack(q, {
        "[Content_Types].xml": f'<Types xmlns="{PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/><Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="r1" Type="{REL}/officeDocument" Target="word/document.xml"/></Relationships>',
        "word/_rels/document.xml.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="r1" Type="{REL}/styles" Target="styles.xml"/></Relationships>',
        "word/styles.xml": f'<w:styles xmlns:w="{W_}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault><w:pPrDefault><w:pPr><w:spacing w:after="120" w:line="264" w:lineRule="auto"/></w:pPr></w:pPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>{st}</w:styles>',
        "word/document.xml": f'<w:document xmlns:w="{W_}"><w:body>{"".join(body)}<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1300" w:right="1300" w:bottom="1300" w:left="1300" w:header="700" w:footer="700" w:gutter="0"/></w:sectPr></w:body></w:document>'})


@cap("Make a Word document from text. # is a heading, - a bullet, **bold**, | tables |, and --- starts a new page.", "saved", **W,
     text="# Title\nHello **there**\n- one\n| a | b |\n|---|---|\n| 1 | 2 |", out=lambda: str(P(X()).parent / "made.docx"))
def make_word_document(text: str, out: str):
    q = beside(out, "", out)
    if q.suffix.lower() != ".docx":
        raise Bad("the name should end in .docx")
    return f"saved {size(docx(text, q).stat().st_size)} -> {q}"


@cap("Find and replace words in a Word document, in a copy, keeping its look.", "1 replaced", **W, path=lambda: _word(), find="Hello", replace="Hi")
def word_replace(path: str, find: str, replace: str, out: str = ""):
    import zipfile
    q, k = beside(path, "edited", out), 0
    f, t = html.escape(find, False), html.escape(replace, False)
    with zipfile.ZipFile(P(path)) as a, zipfile.ZipFile(q, "w", zipfile.ZIP_DEFLATED) as b:
        for i in a.infolist():
            d = a.read(i)
            if re.fullmatch(r"word/(document|header\d*|footer\d*)\.xml", i.filename):
                x = d.decode("utf-8")
                k += x.count(f)
                d = re.sub(r"(<w:t[^>]*>)([^<]*)", lambda m: m[1] + m[2].replace(f, t), x).encode("utf-8")
            b.writestr(i, d)
    if not k:
        q.unlink()
        raise Bad(f"{find!r} was not found in one piece; Word may have split it")
    return f"{k} replaced -> {q}"


@cap("Fill a Word template: every {{name}} is replaced. Values as name=Ada, one per line or comma.", "filled", **W, path=lambda: _word("Dear {{name}}"), values="name=Ada")
def fill_word_template(path: str, values: str, out: str = ""):
    p = path
    n, left = 0, []
    for v in items(values):
        k, _, t = v.partition("=")
        k = k.strip(" {}")
        try:
            try:
                r = word_replace(p, "{{" + k + "}}", t.strip())
            except Bad:
                r = word_replace(p, "{" + k + "}", t.strip())
            old, p = p, r.split("-> ")[1]
            if old != path:
                Path(old).unlink()
            n += 1
        except Bad:
            left.append(k)
    if not n:
        raise Bad("none of those names are in the template as {{name}} or {name}")
    q = beside(path, "filled", out)
    Path(p).rename(q)
    return f"{n} filled -> {q}" + (f"\nnot found: {', '.join(left)}" if left else "")


@cap("A Word document as markdown text, keeping headings.", "# Title", path=lambda: _word("# Title\ntext"))
def word_to_markdown(path: str):
    import xml.etree.ElementTree as E
    import zipfile
    try:
        x = zipfile.ZipFile(P(path)).read("word/document.xml")
    except (KeyError, zipfile.BadZipFile):
        raise Bad("that is not a Word document") from None
    if b"<!DOCTYPE" in x:
        raise Bad("that document is not safe to read")
    n = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
    out = []
    for p in E.fromstring(x).iter(n + "p"):
        t = "".join(e.text or "" for e in p.iter(n + "t"))
        s = p.find(f"{n}pPr/{n}pStyle")
        h = re.match(r"[Hh]eading(\d)", s.get(n + "val") or "") if s is not None else None
        out.append(("#" * int(h[1]) + " " if h else "") + t)
    return re.sub(r"\n{3,}", "\n\n", "\n\n".join(out))


@cap("Word count, headings and reading time of a Word document.", "words", path=lambda: _word("# Title\nsome text here"))
def word_facts(path: str):
    t = word_to_markdown(path)
    w = len(re.findall(r"\w+", t))
    return f"{w} words, about {max(1, round(w / 220))} min to read\nheadings:\n" + "\n".join(x for x in t.splitlines() if x.startswith("#"))


def pptx(slides, q, dark):
    A, S = "http://schemas.openxmlformats.org/drawingml/2006/main", "http://schemas.openxmlformats.org/presentationml/2006/main"
    ns = f'xmlns:a="{A}" xmlns:p="{S}" xmlns:r="{REL}"'
    bg, ink, soft = ("14181F", "FFFFFF", "C5CBD8") if dark else ("FFFFFF", "1A1D24", "4A5262")
    tree = '<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>'

    def shape(i, y, hgt, ps, sz, c, b):
        r = "".join(f'<a:p><a:pPr>{"" if b else "<a:spcAft><a:spcPts val=%s1200%s/></a:spcAft>" % (chr(34), chr(34))}</a:pPr><a:r><a:rPr lang="en" sz="{sz}" b="{int(b)}"><a:solidFill><a:srgbClr val="{c}"/></a:solidFill><a:latin typeface="Segoe UI"/></a:rPr><a:t>{html.escape(t)}</a:t></a:r></a:p>' for t in ps)
        return f'<p:sp><p:nvSpPr><p:cNvPr id="{i}" name="Text {i}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="760000" y="{y}"/><a:ext cx="10670000" cy="{hgt}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr><p:txBody><a:bodyPr wrap="square" anchor="{"b" if b else "t"}"><a:normAutofit/></a:bodyPr>{r}</p:txBody></p:sp>'
    f, ov, ids, rel = {}, "", "", ""
    for n, (t, b) in enumerate(slides, 1):
        big = not b
        f[f"ppt/slides/slide{n}.xml"] = f'<p:sld {ns}><p:cSld><p:bg><p:bgPr><a:solidFill><a:srgbClr val="{bg}"/></a:solidFill><a:effectLst/></p:bgPr></p:bg><p:spTree>{tree}{shape(2, 2300000 if big else 500000, 1700000 if big else 1100000, [t], 5400 if big else 3600, ink, True)}{shape(3, 1900000, 4300000, b, 2200 if len(b) < 6 else 1800, soft, False) if b else ""}</p:spTree></p:cSld></p:sld>'
        f[f"ppt/slides/_rels/slide{n}.xml.rels"] = f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="rId1" Type="{REL}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/></Relationships>'
        ov += f'<Override PartName="/ppt/slides/slide{n}.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
        ids += f'<p:sldId id="{255 + n}" r:id="rId{n + 1}"/>'
        rel += f'<Relationship Id="rId{n + 1}" Type="{REL}/slide" Target="slides/slide{n}.xml"/>'
    m = "application/vnd.openxmlformats-officedocument.presentationml"
    cm = 'bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"'
    cl = "".join(f'<a:{k}><a:srgbClr val="{v}"/></a:{k}>' for k, v in zip("dk1 lt1 dk2 lt2 accent1 accent2 accent3 accent4 accent5 accent6 hlink folHlink".split(), "000000 FFFFFF 1A1D24 F4F6F9 3E7BFA 49C17A E0A33E A978FF 3FD0D8 E2605A 3E7BFA A978FF".split()))
    fill = '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>'
    ln = f"<a:ln>{fill}</a:ln>"
    ef = "<a:effectStyle><a:effectLst/></a:effectStyle>"
    f.update({
        "[Content_Types].xml": f'<Types xmlns="{PKG}/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/ppt/presentation.xml" ContentType="{m}.presentation.main+xml"/><Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="{m}.slideMaster+xml"/><Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="{m}.slideLayout+xml"/><Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>{ov}</Types>',
        "_rels/.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="rId1" Type="{REL}/officeDocument" Target="ppt/presentation.xml"/></Relationships>',
        "ppt/presentation.xml": f'<p:presentation {ns}><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst><p:sldIdLst>{ids}</p:sldIdLst><p:sldSz cx="12192000" cy="6858000"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>',
        "ppt/_rels/presentation.xml.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="rId1" Type="{REL}/slideMaster" Target="slideMasters/slideMaster1.xml"/>{rel}</Relationships>',
        "ppt/slideMasters/slideMaster1.xml": f'<p:sldMaster {ns}><p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg><p:spTree>{tree}</p:spTree></p:cSld><p:clrMap {cm}/><p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>',
        "ppt/slideMasters/_rels/slideMaster1.xml.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="rId1" Type="{REL}/slideLayout" Target="../slideLayouts/slideLayout1.xml"/><Relationship Id="rId2" Type="{REL}/theme" Target="../theme/theme1.xml"/></Relationships>',
        "ppt/slideLayouts/slideLayout1.xml": f'<p:sldLayout {ns} type="blank"><p:cSld name="Blank"><p:spTree>{tree}</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>',
        "ppt/slideLayouts/_rels/slideLayout1.xml.rels": f'<Relationships xmlns="{PKG}/relationships"><Relationship Id="rId1" Type="{REL}/slideMaster" Target="../slideMasters/slideMaster1.xml"/></Relationships>',
        "ppt/theme/theme1.xml": f'<a:theme xmlns:a="{A}" name="Jan"><a:themeElements><a:clrScheme name="Jan">{cl}</a:clrScheme><a:fontScheme name="Jan"><a:majorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont><a:minorFont><a:latin typeface="Segoe UI"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme><a:fmtScheme name="Jan"><a:fillStyleLst>{fill * 3}</a:fillStyleLst><a:lnStyleLst>{ln * 3}</a:lnStyleLst><a:effectStyleLst>{ef * 3}</a:effectStyleLst><a:bgFillStyleLst>{fill * 3}</a:bgFillStyleLst></a:fmtScheme></a:themeElements></a:theme>'})
    return pack(q, f)


@cap("Make a PowerPoint from an outline. Each # line starts a slide; lines under it are its points. A slide with only a title is a big title slide.",
     "2 slides", **W, outline="# My idea\n# The problem\n- it is slow\n- it costs a lot", out=lambda: str(P(X()).parent / "made.pptx"))
def make_presentation(outline: str, out: str, dark: bool = False):
    s = []
    for ln in lines(outline):
        if ln.startswith("#"):
            s.append((ln.lstrip("# ").strip(), []))
        elif ln.strip() and s:
            s[-1][1].append(re.sub(r"^\s*[-*•]\s*", "", ln))
    if not s:
        raise Bad("start each slide with a # line")
    q = beside(out, "", out)
    if q.suffix.lower() != ".pptx":
        raise Bad("the name should end in .pptx")
    pptx(s, q, dark)
    long = [t for t, b in s if len(b) > 6 or any(len(x) > 140 for x in b)]
    return f"{len(s)} slides -> {q}" + (f"\nthese have a lot on them: {', '.join(long)}" if long else "")


# -- PDF
def reader(path):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    try:
        r = PdfReader(P(path))
        len(r.pages)
        return r
    except PyPdfError as e:
        raise Bad(f"that PDF cannot be opened: {e}") from None


def stamp(path, tag, out, draw):
    """Draw on every page with Pillow, then lay it over the page."""
    import io
    from PIL import Image
    from pypdf import PdfReader, PdfWriter
    w = PdfWriter(clone_from=reader(path))
    for i, p in enumerate(w.pages):
        a, b = float(p.mediabox.width), float(p.mediabox.height)
        im = Image.new("RGBA", (round(a * 2), round(b * 2)), (0, 0, 0, 0))
        draw(im, i, len(w.pages))
        x = im.getbbox()
        if x:
            f = io.BytesIO()
            _overlay(im.crop(x), a, b, x[0] / 2, b - x[3] / 2, f)
            p.merge_page(PdfReader(f).pages[0])
    q = beside(path, tag, out)
    w.write(q)
    return q


def _overlay(im, w, h, x, y, f):
    """A one-page PDF holding a see-through picture at x, y."""
    import zlib
    rgb, al = zlib.compress(im.convert("RGB").tobytes()), zlib.compress(im.getchannel("A").tobytes())
    c = f"q {im.width / 2} 0 0 {im.height / 2} {x} {y} cm /I Do Q".encode()
    obj = [b"<</Type/Catalog/Pages 2 0 R>>", b"<</Type/Pages/Kids[3 0 R]/Count 1>>",
           f"<</Type/Page/Parent 2 0 R/MediaBox[0 0 {w} {h}]/Contents 4 0 R/Resources<</XObject<</I 5 0 R>>>>>>".encode(),
           b"<</Length %d>>stream\n%s\nendstream" % (len(c), c),
           f"<</Type/XObject/Subtype/Image/Width {im.width}/Height {im.height}/ColorSpace/DeviceRGB/BitsPerComponent 8/Filter/FlateDecode/SMask 6 0 R/Length {len(rgb)}>>stream\n".encode() + rgb + b"\nendstream",
           f"<</Type/XObject/Subtype/Image/Width {im.width}/Height {im.height}/ColorSpace/DeviceGray/BitsPerComponent 8/Filter/FlateDecode/Length {len(al)}>>stream\n".encode() + al + b"\nendstream"]
    f.write(b"%PDF-1.4\n")
    at = []
    for n, o in enumerate(obj, 1):
        at.append(f.tell())
        f.write(b"%d 0 obj" % n + o + b"endobj\n")
    s = f.tell()
    f.write(b"xref\n0 7\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % a for a in at) + b"trailer<</Size 7/Root 1 0 R>>\nstartxref\n%d\n%%%%EOF" % s)
    f.seek(0)


def font(px):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("segoeui.ttf", px)
    except OSError:
        return ImageFont.load_default(px)


@cap("Put page numbers on a PDF, in a copy.", "numbered", **W, path=F)
def pdf_number_pages(path: str, out: str = ""):
    from PIL import ImageDraw

    def d(im, i, n):
        ImageDraw.Draw(im).text((im.width / 2, im.height - 50), f"{i + 1} / {n}", fill=(90, 90, 90, 255), font=font(20), anchor="mm")
    return f"numbered -> {stamp(path, 'numbered', out, d)}"


@cap("Put a faint word across every page of a PDF, such as DRAFT.", "marked", **W, path=F, text="DRAFT")
def pdf_watermark(path: str, text: str, out: str = ""):
    from PIL import Image, ImageDraw

    def d(im, i, n):
        t = Image.new("RGBA", (im.width, im.height), (0, 0, 0, 0))
        ImageDraw.Draw(t).text((im.width / 2, im.height / 2), text, fill=(128, 128, 128, 70), font=font(max(20, int(1.3 * im.width / max(3, len(text))))), anchor="mm")
        im.alpha_composite(t.rotate(35))
    return f"marked -> {stamp(path, 'marked', out, d)}"


@cap("Put a signature picture on a page of a PDF. Position is percent from left and top.", "signed", **W, path=F, picture=made("img1.png"), page=1)
def pdf_add_picture(path: str, picture: str, page: int = -1, left: float = 65, top: float = 85, width: float = 25, out: str = ""):
    from PIL import Image
    s = Image.open(P(picture)).convert("RGBA")

    def d(im, i, n):
        if i == (page - 1 if page > 0 else n - 1):
            w = max(4, int(im.width * width / 100))
            im.alpha_composite(s.resize((w, max(1, int(s.height * w / s.width)))), (min(int(im.width * left / 100), im.width - 4), min(int(im.height * top / 100), im.height - 4)))
    return f"signed -> {stamp(path, 'signed', out, d)}"


@cap("Take some pages of a PDF into a new one, such as 1-3,5.", "2 pages", **W, path=F, pages="1,3")
def pdf_pick_pages(path: str, pages: str, out: str = ""):
    from pypdf import PdfWriter
    r, w = reader(path), PdfWriter()
    for p in items(pages):
        a, _, b = p.partition("-")
        for i in range(int(a), int(b or a) + 1):
            if not 1 <= i <= len(r.pages):
                raise Bad(f"there is no page {i}; it has {len(r.pages)}")
            w.add_page(r.pages[i - 1])
    q = beside(path, "pages", out)
    w.write(q)
    return f"{len(w.pages)} pages -> {q}"


@cap("Contents list (bookmarks) of a PDF.", lambda g: True, path=F)
def pdf_contents(path: str):
    r = reader(path)

    def go(o, d=0):
        for x in o:
            if isinstance(x, list):
                yield from go(x, d + 1)
            else:
                yield f"{'  ' * d}{x.title}, page {r.get_destination_page_number(x) + 1}"
    return "\n".join(go(r.outline)) or "it has no contents list"


@cap("Fields of a fillable PDF form.", lambda g: True, path=F)
def pdf_form_fields(path: str):
    f = reader(path).get_fields() or {}
    return "\n".join(f"{k}: {v.get('/V', '(empty)')}" for k, v in f.items()) or "it is not a fillable form"


@cap("Fill in a PDF form, in a copy. Values as field=text, one per line.", None, **W, path="x", values="a=b")
def pdf_fill_form(path: str, values: str, out: str = ""):
    from pypdf import PdfWriter
    r = reader(path)
    f = r.get_fields() or {}
    v = dict(x.split("=", 1) for x in lines(values) if "=" in x)
    bad = [k for k in v if k not in f]
    if bad:
        raise Bad(f"no field called {', '.join(bad)}; there are {', '.join(f) or 'none'}")
    w = PdfWriter(clone_from=r)
    for p in w.pages:
        w.update_page_form_field_values(p, v)
    q = beside(path, "filled", out)
    w.write(q)
    return f"{len(v)} filled -> {q}"


@cap("Set the title and author stored in a PDF, in a copy.", "titled", **W, path=F, title="Notes", author="A")
def pdf_set_title(path: str, title: str, author: str = "", out: str = ""):
    from pypdf import PdfWriter
    w = PdfWriter(clone_from=reader(path))
    w.add_metadata({"/Title": title, "/Author": author})
    q = beside(path, "titled", out)
    w.write(q)
    return f"titled -> {q}"


@cap("Every link in a PDF.", lambda g: True, path=F)
def pdf_links(path: str):
    o = []
    for n, p in enumerate(reader(path).pages, 1):
        for a in p.get("/Annots") or []:
            u = (a.get_object().get("/A") or {}).get("/URI")
            if u:
                o.append(f"page {n}: {u}")
    return "\n".join(o) or "no links"


@cap("Is a PDF real text, or only pictures of pages that need reading by OCR?", "pictures", path=F)
def pdf_is_scanned(path: str):
    r = reader(path)
    e = [n for n, p in enumerate(r.pages, 1) if len((p.extract_text() or "").strip()) < 20]
    return "every page has real text" if not e else f"{len(e)} of {len(r.pages)} pages are pictures with no text: {', '.join(map(str, e[:30]))}"


@cap("Put two PDFs together page by page, as when fronts and backs were scanned apart.", "6 pages", **W, fronts=F, backs=F)
def pdf_interleave(fronts: str, backs: str, backs_reversed: bool = False, out: str = ""):
    from pypdf import PdfWriter
    a, b, w = list(reader(fronts).pages), list(reader(backs).pages), PdfWriter()
    b = b[::-1] if backs_reversed else b
    for i in range(max(len(a), len(b))):
        for s in (a, b):
            if i < len(s):
                w.add_page(s[i])
    q = beside(fronts, "both-sides", out)
    w.write(q)
    return f"{len(w.pages)} pages -> {q}"


def _own():
    import shutil
    import tempfile
    from .fixtures import room
    return shutil.copy(X(), Path(tempfile.mkdtemp(dir=room())) / "s.xlsx").__str__()


def _word(t="Hello **there**"):
    import tempfile
    from .fixtures import room
    return str(docx(t, Path(tempfile.mkdtemp(dir=room())) / "w.docx"))
