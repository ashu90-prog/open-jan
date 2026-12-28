"""The clipboard and typing. Ideas from PowerToys (Advanced Paste, Text
Extractor, Quick Accent), espanso, Ditto, CopyQ and Beeftext.

During a check nothing touches the owner's real clipboard."""
import json
import re
import time
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

from . import trackers as T
from .core import TRIAL, Bad, cap, group, items, lines, num
from .files import P, free, size
from .fixtures import made, room

group("clipboard and typing")
W = {"_tier": "write"}
I = {"_tier": "instant"}
HAS = lambda g: len(str(g)) > 1
on = lambda: getattr(TRIAL, "on", False)


def have(text="", **k):
    """Set the scene for an example."""
    def f():
        TRIAL.clip = {"text": text, **k}
    return f


def opened(fn):
    import win32clipboard as c
    for i in range(10):
        try:
            c.OpenClipboard()
            break
        except Exception:
            if i == 9:
                raise Bad("another program is holding the clipboard; try again") from None
            time.sleep(.05)
    try:
        return fn(c)
    finally:
        c.CloseClipboard()


def get_text(need=True):
    if on():
        t = TRIAL.clip.get("text", "")
    else:
        t = opened(lambda c: c.GetClipboardData(c.CF_UNICODETEXT) if c.IsClipboardFormatAvailable(c.CF_UNICODETEXT) else "")
    if need and not t.strip():
        raise Bad("there is no text on the clipboard")
    return t


def get_html():
    if on():
        return TRIAL.clip.get("html", "")

    def f(c):
        k = c.RegisterClipboardFormat("HTML Format")
        return c.GetClipboardData(k).decode("utf-8", "replace") if c.IsClipboardFormatAvailable(k) else ""
    h = opened(f)
    m = re.search(r"(?s)<!--StartFragment-->(.*?)<!--EndFragment-->", h)
    return m[1] if m else h


def put_text(t, html=""):
    if on():
        TRIAL.clip = {"text": t, "html": html}
        return

    def f(c):
        c.EmptyClipboard()
        c.SetClipboardData(c.CF_UNICODETEXT, t)
        if html:
            b = html.encode()
            h = "Version:0.9\r\nStartHTML:{:09}\r\nEndHTML:{:09}\r\nStartFragment:{:09}\r\nEndFragment:{:09}\r\n"
            pre, post = b"<html><body><!--StartFragment-->", b"<!--EndFragment--></body></html>"
            n = len(h.format(0, 0, 0, 0))
            c.SetClipboardData(c.RegisterClipboardFormat("HTML Format"), h.format(n, n + len(pre) + len(b) + len(post), n + len(pre), n + len(pre) + len(b)).encode() + pre + b + post)
    opened(f)


def get_pic():
    if on():
        from PIL import Image
        return Image.open(TRIAL.clip["pic"]) if TRIAL.clip.get("pic") else None
    from PIL import Image, ImageGrab
    x = ImageGrab.grabclipboard()
    if isinstance(x, list) and x and Path(x[0]).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".bmp"):
        return Image.open(x[0])
    return x if hasattr(x, "size") else None


def put_pic(im):
    if on():
        return
    import io
    b = io.BytesIO()
    im.convert("RGB").save(b, "BMP")
    opened(lambda c: (c.EmptyClipboard(), c.SetClipboardData(c.CF_DIB, b.getvalue()[14:])))


def paste_after(t, paste, html=""):
    put_text(t, html)
    if paste and not on():
        from ..desktop.input_win import press
        time.sleep(.15)
        press("ctrl+v")
    return t


@cap("Strip colours, fonts and links from what you copied, so it pastes as plain text. paste=true pastes it at the cursor at once.", "plain", _=have("Hello", html="<b>Hello</b>"), **I)
def clip_plain(paste: bool = False, _=None):
    t = get_text().replace("\xa0", " ").replace("\u200b", "")
    paste_after(t, paste)
    return f"plain text now, {len(t)} characters"


@cap("Turn what you copied from a web page or Word into Markdown, keeping headings, links, lists and tables.", "**Hi**", _=have("Hi", html="<p><b>Hi</b> <a href='http://a.b'>x</a></p>"), **I)
def clip_to_markdown(paste: bool = False, _=None):
    from markdownify import markdownify
    h = get_html()
    if not h:
        raise Bad("what you copied has no formatting; it is plain text already")
    t = re.sub(r"\n{3,}", "\n\n", markdownify(re.sub(r"(?is)<(style|script)\b.*?</\1>", "", h), heading_style="ATX")).strip()
    return paste_after(t, paste)


@cap("Turn Markdown on the clipboard into real formatting that pastes properly into Word, Docs or an email.", "formatted", _=have("# Hi\n\n- **a**\n- b"), **I)
def clip_markdown_to_rich(paste: bool = False, _=None):
    from markdown_it import MarkdownIt
    t = get_text()
    paste_after(t, paste, MarkdownIt("commonmark").enable("table").render(t))
    return "formatted; paste it where you want it"


@cap("Turn copied table cells, CSV or key: value lines into JSON on the clipboard.", '"Ada"', _=have("name\tmarks\nAda\t90"), **I)
def clip_to_json(_=None):
    import csv
    t = get_text().strip()
    ls = t.splitlines()
    if "\t" in ls[0] or "," in ls[0] and len(ls) > 1:
        r = list(csv.reader(ls, delimiter="\t" if "\t" in ls[0] else ","))
        j = [dict(zip(r[0], x)) for x in r[1:]]
    elif all(":" in x for x in ls):
        j = {a.strip(): b.strip() for a, _s, b in (x.partition(":") for x in ls)}
    else:
        j = ls
    return paste_after(json.dumps(j, indent=2, ensure_ascii=False), False)


@cap("Read the words in a copied picture or screenshot and put them on the clipboard as text.", None, _=have(pic=""), **I)
def clip_picture_to_text(_=None):
    from .pdfmore import ocr
    im = get_pic()
    if im is None:
        raise Bad("there is no picture on the clipboard; take one with Win+Shift+S first")
    t = "\n".join(x.text for x in ocr(im.convert("RGB")))
    if not t.strip():
        raise Bad("no words were found in that picture")
    return paste_after(t, False)


@cap("Save what you copied as a file: text as .txt or .md, tables as .csv, code as its own kind, pictures as .png. The name and kind are worked out for you.", "->", _=have("def add(a, b):\n    return a + b\n"), folder=lambda: str(room()), **W)
def clip_to_file(name: str = "", folder: str = "", _=None):
    d = Path(folder).expanduser() if folder else Path.home() / "Desktop"
    im = get_pic() if not get_text(False).strip() else None
    if im is not None:
        q = free(d / ((Path(name).stem or f"picture {datetime.now():%Y-%m-%d %H%M%S}") + ".png"))
        im.save(q)
        return f"{im.width} x {im.height} -> {q}"
    t = get_text()
    e = next((x for x, r in ((".json", r"^\s*[\[{][\s\S]*[\]}]\s*$"), (".html", r"(?i)<(!doctype|html|div|body)\b"), (".py", r"(?m)^(def |import |from \w+ import |class \w+.*:)"), (".js", r"(?m)^(const|let|function|import .* from|export )\b"), (".sql", r"(?i)^\s*(select|create table|insert into)\b"), (".sh", r"^#!"), (".md", r"(?m)^(#{1,4} |- \[|```)"), (".csv", r"\t")) if re.search(r, t)), ".txt")
    if e == ".csv":
        import csv
        import io
        f = io.StringIO()
        csv.writer(f, lineterminator="\n").writerows(x.split("\t") for x in t.splitlines())
        t = f.getvalue()
    n = name or re.sub(r"[^\w -]", "", next((x for x in t.splitlines() if x.strip()), "text"))[:40].strip() or "text"
    q = free(d / (n if Path(n).suffix else n + e))
    q.write_text(t, encoding="utf-8")
    return f"{size(q.stat().st_size)} -> {q}"


@cap("Do one job on the copied text and put it back: upper, lower, title, sentence, trim (tidy spaces), one-line, sort, unique, reverse, number, quote, bullets, snake_case, camelCase, no-emoji, no-links.", "a b", _=have("  A   b "), job="lower", **I)
def clip_change(job: str, paste: bool = False, _=None):
    t = get_text()
    w = re.findall(r"[A-Za-z0-9]+", re.sub(r"([a-z])([A-Z])", r"\1 \2", t))
    k = {"upper": str.upper, "lower": lambda s: re.sub(r"[ \t]+", " ", s.lower()).strip(), "title": lambda s: re.sub(r"[A-Za-z']+", lambda m: m[0][0].upper() + m[0][1:].lower(), s), "sentence": lambda s: re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), s.lower()),
         "trim": lambda s: "\n".join(re.sub(r"[ \t]+", " ", x).strip() for x in s.splitlines()).strip(), "one-line": lambda s: re.sub(r"\s+", " ", s).strip(), "sort": lambda s: "\n".join(sorted(s.splitlines(), key=str.lower)), "unique": lambda s: "\n".join(dict.fromkeys(s.splitlines())),
         "reverse": lambda s: "\n".join(s.splitlines()[::-1]), "number": lambda s: "\n".join(f"{i}. {x}" for i, x in enumerate(s.splitlines(), 1)), "quote": lambda s: "\n".join("> " + x for x in s.splitlines()), "bullets": lambda s: "\n".join("- " + x.strip() for x in s.splitlines() if x.strip()),
         "snake_case": lambda s: "_".join(w).lower(), "camelcase": lambda s: (w[0].lower() + "".join(x.capitalize() for x in w[1:])) if w else "", "no-emoji": lambda s: re.sub(r"[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200d]", "", s), "no-links": lambda s: re.sub(r"https?://\S+", "", s)}.get(job.lower().replace(" ", "-"))
    if not k:
        raise Bad("job is upper, lower, title, sentence, trim, one-line, sort, unique, reverse, number, quote, bullets, snake_case, camelCase, no-emoji or no-links")
    return paste_after(k(t), paste)


@cap("Keep the clipboard under a name for later, or put a kept one back. With no name, shows what is kept.", "kept", _=have("my address"), keep_as="address", **W)
def clip_shelf(keep_as: str = "", put_back: str = "", forget: str = "", _=None):
    if keep_as:
        t = get_text()
        if re.search(r"(?i)-----BEGIN .*PRIVATE KEY|\b(sk-|ghp_|AKIA|AIza)[A-Za-z0-9_-]{16,}", t):
            raise Bad("that looks like a key or password; use secure_note for it")
        try:
            T.edit("clips", keep_as, lambda r: None)
        except Bad:
            pass
        T.put("clips", name=keep_as, text=t[:200000])
        return f"kept as {keep_as}"
    if forget:
        return f"forgot {T.edit('clips', forget, lambda r: None)['name']}"
    if put_back:
        r = next((x for x in T.rows("clips") if put_back.lower() in x["name"].lower()), None)
        if not r:
            raise Bad(f"nothing is kept as {put_back}")
        put_text(r["text"])
        return f"{r['name']} is on the clipboard"
    return "\n".join(f"{x['name']}: {x['text'][:60]!r}" for x in T.rows("clips")) or "nothing is kept"


@cap("Collect several copies into one: call it after each copy to add to the pile, then with finish=true to put the whole pile on the clipboard.", "2 pieces", _=lambda: (have("one")(), clip_collect(), have("two")()), **W)
def clip_collect(finish: bool = False, between: str = "\n", _=None):
    if finish:
        r = T.rows("clip-pile")
        if not r:
            raise Bad("the pile is empty")
        put_text(between.join(x["name"] for x in r))
        for x in r:
            T.edit("clip-pile", x["id"], lambda y: None)
        return f"{len(r)} pieces are on the clipboard as one"
    T.put("clip-pile", name=get_text())
    return f"{len(T.rows('clip-pile'))} pieces so far"


@cap("What is on the clipboard now: what kind, how long, and a safe look at it; tells you what can be done with it.", "email", _=have("ada@example.com"))
def clip_what(_=None):
    t = get_text(False)
    if not t:
        im = get_pic()
        return f"a picture, {im.width} x {im.height}: I can read its words or save it" if im is not None else "the clipboard is empty or holds files"
    k = next((n for n, r in (("a web address: I can open, save or shorten it", r"^\s*https?://\S+\s*$"), ("an email address", r"^\s*[\w.+-]+@[\w-]+\.[\w.]+\s*$"), ("a phone number", r"^\s*\+?[\d ()-]{8,16}\s*$"), ("a colour", r"^\s*#[0-9a-fA-F]{3,8}\s*$"), ("a key or password: clear it when you are done", r"(?i)-----BEGIN|\b(sk-|ghp_|AKIA|AIza)\S{16,}"),
                               ("JSON", r"^\s*[\[{][\s\S]*[\]}]\s*$"), ("an error message: I can explain it", r"(?i)traceback|exception|error:"), ("a table: I can make CSV, JSON or Excel from it", r"\t.*\n"), ("a file path", r'^\s*"?[A-Za-z]:\\')) if re.search(r, t)), "text")
    return f"{k}\n{len(t)} characters, {len(t.split())} words" + ("" if "key or" in k else f"\n{t[:300]}")


@cap("Copy a file's contents, its full path, or the file itself (so it can be pasted into a chat or folder). what is text, path or file.", "path", path=made("t.csv"), what="path", **I)
def clip_file(path: str, what: str = "file"):
    p = P(path)
    if what == "text":
        put_text(p.read_text(encoding="utf-8", errors="replace"))
    elif what == "path":
        put_text(str(p))
    elif not on():
        import struct
        b = struct.pack("Iiiii", 20, 0, 0, 0, 1) + (str(p) + "\0\0").encode("utf-16-le")
        opened(lambda c: (c.EmptyClipboard(), c.SetClipboardData(c.CF_HDROP, b)))
    return f"copied the {what} of {p.name}"


@cap("Copy a picture file to the clipboard as a picture, ready to paste into a chat or document.", "copied", path=made("img1.png"), **I)
def clip_picture_file(path: str):
    from PIL import Image
    im = Image.open(P(path))
    put_pic(im)
    return f"copied {im.width} x {im.height}"


@cap("Fetch what you copied: open a copied address, search the web for copied words, or open a copied folder or file.", "open", _=have("https://example.com"), **I)
def clip_open(_=None):
    import os
    from urllib.parse import quote
    t = get_text().strip().strip('"')
    if re.match(r"https?://\S+$", t):
        go = t
    elif re.match(r"[A-Za-z]:\\", t) and Path(t).exists():
        if Path(t).suffix.lower() in (".exe", ".bat", ".cmd", ".ps1", ".vbs", ".msi", ".js", ".scr", ".lnk", ".reg"):
            raise Bad("that is a program; open it yourself if you trust it")
        go = t
    elif len(t) < 300:
        go = "https://www.google.com/search?q=" + quote(t)
    else:
        raise Bad("that is too long to search for")
    if not on():
        os.startfile(go)
    return f"open: {go[:120]}"


# --- expansions, as in espanso ------------------------------------------------------------------------

def expand(t):
    n = datetime.now()

    def f(m):
        k, _s, a = m[1].partition(":")
        k = k.strip().lower()
        if k in ("date", "time", "day", "month", "year"):
            d = n + timedelta(days=int(a)) if a.strip().lstrip("+-").isdigit() else n
            return {"date": f"{d:%d %B %Y}", "time": f"{d:%H:%M}", "day": f"{d:%A}", "month": f"{d:%B}", "year": f"{d:%Y}"}[k]
        if k == "clipboard":
            return get_text(False)
        if k == "random":
            import random
            return random.choice(a.split("|"))
        return m[0]
    return re.sub(r"\{([^{}\n]+)\}", f, t)


@cap("Save a piece of text you type often under a short word, with blanks: {date}, {date:+7}, {time}, {day}, {clipboard}, {random:Hi|Hello} and your own like {name}.", "saved", word="sign", text="Regards, {name}, {date}", **W)
def phrase_save(word: str, text: str):
    try:
        T.edit("phrases", word, lambda r: None)
    except Bad:
        pass
    T.put("phrases", name=word.strip().lower(), text=text)
    return f"saved {word}"


PS = lambda: (have("")(), phrase_save("sign", "Regards, {name}, {year}"))


@cap("Write out a saved phrase with its blanks filled (blanks like name=Ada; city=Delhi) and copy it, or type it at the cursor with paste=true.", "Regards, Ada", word="sign", blanks="name=Ada", _=PS, **I)
def phrase_use(word: str, blanks: str = "", paste: bool = False, _=None):
    r = next((x for x in T.rows("phrases") if x["name"] == word.strip().lower()), None)
    if not r:
        raise Bad("saved phrases: " + (", ".join(x["name"] for x in T.rows("phrases")) or "none yet"))
    t = expand(r["text"])
    for a, _s, b in (x.partition("=") for x in re.split(r"[;\n]", blanks) if "=" in x):
        t = t.replace("{" + a.strip() + "}", b.strip())
    left = re.findall(r"\{([^{}\n]+)\}", t)
    if left:
        raise Bad("fill in: " + ", ".join(left))
    return paste_after(t, paste)


@cap("The phrases you have saved, or delete one.", "sign", _=PS, **W)
def phrases_list(delete: str = "", _=None):
    if delete:
        return f"deleted {T.edit('phrases', delete, lambda r: None)['name']}"
    return "\n".join(f"{x['name']}: {x['text'][:90]}" for x in T.rows("phrases")) or "none yet"


@cap("Find a symbol or emoji by what it is called (arrow, rupee, degree, alpha, tick, heart ...) and copy the first.", "₹", name="rupee", **I)
def symbol_find(name: str):
    import unicodedata
    w = {"tick": "check mark", "cross": "multiplication x", "pi": "small letter pi", "squared": "superscript two", "cubed": "superscript three", "not equal": "not equal to", "approx": "almost equal to", "root": "square root", "laugh": "tears of joy", "fire": "fire", "degree": "degree sign"}.get(name.lower(), name).upper().split()
    o = []
    for r in ((0xA0, 0x600), (0x2000, 0x2C00), (0x1F300, 0x1FB00)):
        for i in range(*r):
            n = unicodedata.name(chr(i), "")
            if n and all(re.search(rf"\b{re.escape(x)}", n) for x in w):
                o.append((len(n), chr(i), n.lower()))
    if not o:
        raise Bad("no symbol is called that")
    o.sort()
    put_text(o[0][1])
    return "\n".join(f"{c}  {n}" for _l, c, n in o[:20])


@cap("Letters with accents for a language, or every accented form of one letter, to copy.", "é", letter="e")
def accents(letter: str):
    import unicodedata
    L = {"french": "àâæçéèêëîïôœùûüÿ", "spanish": "áéíóúüñ¿¡", "german": "äöüß", "portuguese": "ãâáàçéêíõôóú", "italian": "àèéìòù", "turkish": "çğıöşü", "polish": "ąćęłńóśźż", "maths": "±×÷≠≈≤≥√∞∑∫πθαβγΔΩ°²³"}
    if letter.lower() in L:
        return " ".join(L[letter.lower()])
    if len(letter) != 1:
        raise Bad("give one letter, or a language: " + ", ".join(L))
    return " ".join(chr(i) for i in range(0xC0, 0x250) if unicodedata.normalize("NFD", chr(i))[0] == letter)


@cap("Keep details you fill into forms (name, school, address), then fill one into the box your cursor is in, or see them. Not for passwords.", "saved", field="school", value="City High", **W)
def form_details(field: str = "", value: str = "", type_it: bool = False):
    if value:
        if re.search(r"(?i)password|pin\b|cvv|otp|card", field):
            raise Bad("do not keep that here; use a password manager")
        try:
            T.edit("form-details", field, lambda r: None)
        except Bad:
            pass
        T.put("form-details", name=field.lower(), value=value)
        return f"saved {field}"
    r = T.rows("form-details")
    if not field:
        return "\n".join(f"{x['name']}: {x['value']}" for x in r) or "nothing saved yet"
    x = next((x for x in r if field.lower() in x["name"]), None)
    if not x:
        raise Bad(f"nothing is saved for {field}")
    if type_it and not on():
        from ..desktop.input_win import type_text
        type_text(x["value"])
    return x["value"]
