"""Everyday files and pasted tables: statements, contacts, calendars, emails, tracks, class lists."""
import csv
import io
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from .core import Bad, cap, group, items, lines, num, nums
from .files import P, free, size
from .fixtures import room

group("everyday files and tables")
W = {"_tier": "write"}
OK = lambda g: Path(g.split(" -> ")[-1].split("\n")[0]).is_file()


def T(name, text):
    def f():
        p = room() / name
        if not p.exists():
            p.write_text(text, encoding="utf-8")
        return str(p)
    return f


def table(src):
    """A table from a file path or pasted text. -> [dict]"""
    s = str(src)
    if len(s) < 400 and "\n" not in s and re.search(r"\.(csv|tsv|txt)$", s, re.I):
        b = P(s).read_bytes()
        try:
            s = b.decode("utf-8-sig")
        except UnicodeDecodeError:
            s = b.decode("cp1252", "replace")
    L = [x for x in s.splitlines() if x.strip()]
    if len(L) < 2:
        raise Bad("the table needs a heading row and at least one more row")
    d = max(",\t;|", key=lambda c: L[0].count(c))
    r = [[c.strip() for c in x] for x in csv.reader(L, delimiter=d)]
    return [dict(zip(r[0], x + [""] * (len(r[0]) - len(x)))) for x in r[1:]]


def col(rows, *names):
    for n in names:
        for k in rows[0]:
            if re.search(n, k, re.I):
                return k
    return None


def money(v):
    s = re.sub(r"[^\d.()-]", "", str(v))
    try:
        return -float(s.strip("()")) if s.startswith("(") else float(s or 0)
    except ValueError:
        return 0.0


def when(s):
    s = str(s).strip()
    for f in ("%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d/%m/%y", "%d-%m-%y", "%d %b %Y", "%d-%b-%Y", "%d-%b-%y", "%d %B %Y", "%d %b %y", "%d.%m.%Y"):
        try:
            return datetime.strptime(s[:20].split("T")[0].strip(), f).date()
        except ValueError:
            pass
    return None


CATS = {"food": "swiggy|zomato|restaurant|cafe|food|domino|pizza|mcdonald|kfc|bakery|starbucks", "groceries": "blinkit|zepto|instamart|bigbasket|dmart|grocer|kirana|supermarket|mart\\b", "shopping": "amazon|flipkart|myntra|ajio|meesho|nykaa|store", "travel": "uber|ola\\b|rapido|irctc|metro|petrol|fuel|hpcl|iocl|bpcl|makemytrip|redbus|indigo|fastag|toll",
        "bills": "electric|water bill|gas|airtel|jio|vodafone|vi\\b|broadband|recharge|dth|insurance|rent", "subscriptions": "netflix|spotify|prime|hotstar|youtube|google|apple|openai|anthropic|claude|github|adobe|microsoft", "health": "pharm|hospital|clinic|medic|apollo|1mg|doctor|lab", "education": "school|college|tuition|book|course|udemy|exam|fee\\b", "cash": "atm|cash wdl|withdrawal", "transfers": "upi|neft|imps|rtgs|transfer"}
ST = "Date,Narration,Debit,Credit\n01/11/2026,NETFLIX,199,\n03/11/2026,UPI SWIGGY,450,\n05/11/2026,SALARY,,30000\n01/12/2026,NETFLIX,199,\n04/12/2026,UPI SWIGGY,300,"


def statement(src):
    r = table(src)
    d, n = col(r, "date"), col(r, "narrat", "descr", "partic", "detail", "remark", "merchant", "name")
    o, i, a = col(r, "debit", "withdraw", "paid out"), col(r, "credit", "deposit", "paid in"), col(r, "amount", "amt")
    if not d or not (o or a):
        raise Bad("I need columns for date and for debit and credit, or amount; I see " + ", ".join(r[0]))
    out = []
    for x in r:
        w = when(x[d])
        if w:
            v = money(x[i]) - abs(money(x[o])) if o and i else -abs(money(x[o])) if o else money(x[a]) * (-1 if col(r, r"^type$|dr/cr|cr/dr") and re.search(r"^d", x[col(r, r"^type$|dr/cr|cr/dr")], re.I) else 1)
            out.append((w, x.get(n, "") if n else "", v))
    if not out:
        raise Bad("I could not read the dates")
    return out


@cap("Bank statement (CSV) in plain words: in, out, by kind of spending, by month, biggest payments. Stays on this PC.", "subscriptions: 398", statement_=ST)
def bank_statement_summary(statement_: str):
    s = statement(statement_)
    out = [(d, n, -v) for d, n, v in s if v < 0]
    c, m = Counter(), defaultdict(float)
    for d, n, v in out:
        c[next((k for k, p in CATS.items() if re.search(p, n, re.I)), "other")] += v
        m[f"{d:%b %Y}"] += v
    t = sum(c.values())
    return f"{min(x[0] for x in s)} to {max(x[0] for x in s)}: in {num(round(sum(v for *_, v in s if v > 0), 2))}, out {num(round(t, 2))}\n" + "\n".join(f"{k}: {num(round(v, 2))} ({v / t:.0%})" for k, v in c.most_common()) + "\nby month: " + ", ".join(f"{k} {num(round(v))}" for k, v in m.items()) + "\nbiggest: " + "; ".join(f"{n[:40]} {num(v)}" for _, n, v in sorted(out, key=lambda x: -x[2])[:5])


@cap("Payments that repeat in a bank statement, such as subscriptions you forgot.", "NETFLIX", statement_=ST)
def recurring_payments(statement_: str):
    g = defaultdict(list)
    for d, n, v in statement(statement_):
        if v < 0:
            g[re.sub(r"[\d/*#-]+", " ", n).strip().upper()[:40]].append((d, -v))
    o = []
    for n, x in g.items():
        x.sort()
        a, gap = [v for _, v in x], [(b[0] - a[0]).days for a, b in zip(x, x[1:])]
        if gap and max(a) <= min(a) * 1.15 and (all(25 <= y <= 35 for y in gap) or all(5 <= y <= 9 for y in gap) and len(gap) > 1 or all(355 <= y <= 375 for y in gap)):
            k = 12 if gap[0] >= 25 and gap[0] < 100 else 52 if gap[0] < 10 else 1
            o.append((a[-1] * k, f"{n}: {num(a[-1])} every {'month' if k == 12 else 'week' if k == 52 else 'year'}, {num(round(a[-1] * k, 2))} a year, last {x[-1][0]}"))
    return "\n".join(t for _, t in sorted(o, reverse=True)) or "none that I can see"


@cap("Payments that look unusual in a statement: much bigger than normal for that place, or charged twice.", "charged twice", statement_="Date,Narration,Amount\n01/12/2026,SHOP,-500\n01/12/2026,SHOP,-500\n02/12/2026,TEA,-20")
def odd_payments(statement_: str):
    s = [(d, n, -v) for d, n, v in statement(statement_) if v < 0]
    o, seen, g = [], Counter((d, n, v) for d, n, v in s), defaultdict(list)
    for d, n, v in s:
        g[re.sub(r"\d+", "", n)].append(v)
    o += [f"{n} {num(v)} on {d}: charged {'twice' if k == 2 else f'{k} times'} the same day" for (d, n, v), k in seen.items() if k > 1]
    for d, n, v in s:
        w = sorted(g[re.sub(r"\d+", "", n)])
        if len(w) > 3 and v > 3 * w[len(w) // 2]:
            o.append(f"{n} {num(v)} on {d}: usually about {num(w[len(w) // 2])}")
    return "\n".join(o) or "nothing looks odd"


@cap("Class results from a table of names and marks: totals, percent, rank, average and who needs help in what.", "1. Bo", table_="Name,Maths,Science\nAda,80,70\nBo,90,95", out_of=100)
def class_results(table_: str, out_of: float = 100, pass_percent: float = 33):
    r = table(table_)
    n = col(r, "name", "student") or list(r[0])[0]
    sub = [k for k in r[0] if k != n and not re.search(r"roll|class|section|total|rank", k, re.I) and any(re.fullmatch(r"\s*[\d.]+\s*", x[k]) for x in r)]
    if not sub:
        raise Bad("there are no columns of marks")
    t = sorted(((sum(money(x[k]) for k in sub), x) for x in r), key=lambda y: -y[0])
    o, m = [], len(sub) * out_of
    for v, x in t:
        low = [k for k in sub if money(x[k]) < out_of * pass_percent / 100]
        o.append(f"{1 + sum(a > v for a, _ in t)}. {x[n]}: {num(v)} of {num(m)}, {100 * v / m:.1f}%" + (f", below pass in {', '.join(low)}" if low else ""))
    return "\n".join(o) + "\naverages: " + ", ".join(f"{k} {sum(money(x[k]) for x in r) / len(r):.1f}" for k in sub)


@cap("Fill a message for every row of a table: use {column} in the text.", "Dear Ada, you got 90", table_="name,marks\nAda,90\nBo,80", message="Dear {name}, you got {marks}.")
def mail_merge(table_: str, message: str):
    r = table(table_)
    k = {x.lower().strip(): x for x in r[0]}
    if bad := [f for f in re.findall(r"\{(.+?)\}", message) if f.lower().strip() not in k]:
        raise Bad(f"there is no column {bad[0]!r}; there is " + ", ".join(r[0]))
    return "\n---\n".join(re.sub(r"\{(.+?)\}", lambda m: x[k[m[1].lower().strip()]], message) for x in r)


@cap("Summary of survey answers: counts and percent for choices, average for numbers, common words for text.", "average 4.5", table_="Like it,Score\nYes,5\nYes,4")
def survey_summary(table_: str):
    r, o = table(table_), []
    for k in r[0]:
        if re.search(r"timestamp|email|^name$", k, re.I):
            continue
        v = [x[k] for x in r if x[k]]
        if v and all(re.fullmatch(r"-?[\d.]+", x) for x in v):
            f = [float(x) for x in v]
            o.append(f"{k}: average {sum(f) / len(f):.3g}, from {num(min(f))} to {num(max(f))}, {len(f)} answers")
        elif v and (len(set(v)) <= max(8, len(v) // 4) and max(map(len, v)) < 60):
            c = Counter(v)
            o.append(f"{k}:" + "".join(f"\n  {a}: {n} ({n / len(v):.0%})" for a, n in c.most_common()))
        elif v:
            c = Counter(w for x in v for w in set(re.findall(r"[a-z]{4,}", x.lower())) if w not in {"that", "this", "with", "have", "from", "they", "were", "very", "your", "would", "more"})
            o.append(f"{k}: {len(v)} written answers; common words: " + ", ".join(f"{a} {n}" for a, n in c.most_common(8)))
    return "\n".join(o)


@cap("Clean a list of Indian phone numbers to +91 form; shows which are wrong or repeated.", "+91 98765 43210", numbers="098765 43210\n12345")
def clean_phone_numbers(numbers: str):
    o, bad, seen = [], [], set()
    for x in items(numbers):
        d = re.sub(r"\D", "", x)
        d = d[-10:] if len(d) in (11, 12, 13) and d[:-10] in ("0", "91", "091") else d
        if re.fullmatch(r"[6-9]\d{9}", d):
            if d not in seen:
                o.append(f"+91 {d[:5]} {d[5:]}")
            seen.add(d)
        else:
            bad.append(x)
    return "\n".join(o) + (f"\nwrong: {', '.join(bad)}" if bad else "") + (f"\n{len(items(numbers)) - len(o) - len(bad)} repeated" if len(items(numbers)) - len(o) - len(bad) else "")


@cap("Clean a list of email addresses: wrong ones, repeats and likely typing slips such as gmial.com.", "gmail.com?", emails="a@gmial.com, b@x.com, b@x.com, nope")
def clean_email_list(emails: str):
    import difflib
    G = ["gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "icloud.com", "yahoo.co.in", "rediffmail.com"]
    ok, o = [], []
    for e in dict.fromkeys(x.strip().lower() for x in re.split(r"[\s,;]+", emails) if x.strip()):
        if not re.fullmatch(r"[\w.+%-]+@[\w-]+(\.[\w-]+)+", e) or ".." in e:
            o.append(f"wrong: {e}")
            continue
        d = e.split("@")[1]
        m = difflib.get_close_matches(d, G, 1, .82)
        if m and d not in G:
            o.append(f"{e}: did you mean {m[0]}?")
        ok.append(e)
    return "\n".join(o + [f"{len(ok)} usable: " + ", ".join(ok)])


def _vcf():
    return "BEGIN:VCARD\nVERSION:3.0\nFN:Ada\nTEL:+919876543210\nEND:VCARD\nBEGIN:VCARD\nVERSION:3.0\nFN:Ada L\nTEL:098765 43210\nEND:VCARD\n"


@cap("Read a contacts file (.vcf): how many, and people saved twice.", "same number", path=T("c.vcf", _vcf()))
def contacts_check(path: str):
    c = re.findall(r"(?s)BEGIN:VCARD(.*?)END:VCARD", P(path).read_text("utf-8", "replace"))
    g, no = defaultdict(list), []
    for x in c:
        n = (re.search(r"^FN[^:]*:(.*)$", x, re.M) or [0, "no name"])[1].strip()
        t = [re.sub(r"\D", "", y)[-10:] for y in re.findall(r"^(?:item\d+\.)?TEL[^:]*:(.*)$", x, re.M)]
        for y in set(t):
            g[y].append(n)
        if not t:
            no.append(n)
    d = [f"same number {k}: {', '.join(v)}" for k, v in g.items() if len(v) > 1]
    return f"{len(c)} contacts, {len(d)} numbers saved twice, {len(no)} without a number\n" + "\n".join(d[:40])


@cap("Turn a table with name, phone and email into a contacts file for a phone.", OK, **W, table_="name,phone,email\nAda,9876543210,a@b.co", out=lambda: str(room() / "out.vcf"))
def table_to_contacts(table_: str, out: str = ""):
    r = table(table_)
    n, t, e = col(r, "name") or list(r[0])[0], col(r, "phone|mobile|tel"), col(r, "mail")
    esc = lambda s: s.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;")
    q = free(Path(out).expanduser() if out else Path.home() / "Documents" / "contacts.vcf")
    q.write_text("".join("BEGIN:VCARD\r\nVERSION:3.0\r\n" + f"FN:{esc(x[n])}\r\nN:{esc(x[n])};;;;\r\n" + (f"TEL;TYPE=CELL:{x[t]}\r\n" if t and x[t] else "") + (f"EMAIL:{x[e]}\r\n" if e and x[e] else "") + "END:VCARD\r\n" for x in r), encoding="utf-8", newline="")
    return f"{len(r)} contacts -> {q}"


@cap("Turn a table of events (title, date, time, place) into a calendar file.", OK, **W, table_="title,date,time\nExam,15/02/2027,09:00", out=lambda: str(room() / "out.ics"))
def table_to_calendar(table_: str, out: str = "", minutes: int = 60):
    r = table(table_)
    n, d, t, p = col(r, "title|event|subject|name|exam") or list(r[0])[0], col(r, "date|day"), col(r, "time|start"), col(r, "place|location|room|venue")
    if not d:
        raise Bad("there is no date column")
    o = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jan//EN"]
    esc = lambda s: re.sub(r"([\\,;])", r"\\\1", s)
    for i, x in enumerate(r):
        w = when(x[d])
        if not w:
            raise Bad(f"I cannot read the date {x[d]!r}")
        o += ["BEGIN:VEVENT", f"UID:{w:%Y%m%d}-{i}-{abs(hash(x[n])) % 10 ** 8}@jan", f"DTSTAMP:{datetime.now():%Y%m%dT%H%M%S}", f"SUMMARY:{esc(x[n])}"]
        m = re.search(r"(\d{1,2})[:.](\d\d)\s*([ap]m)?", x[t], re.I) if t else None
        if m:
            h = int(m[1]) % 12 + 12 * (m[3].lower() == "pm") if m[3] else int(m[1])
            s = datetime(w.year, w.month, w.day, h, int(m[2]))
            o += [f"DTSTART:{s:%Y%m%dT%H%M%S}", f"DTEND:{s + timedelta(minutes=minutes):%Y%m%dT%H%M%S}"]
        else:
            o += [f"DTSTART;VALUE=DATE:{w:%Y%m%d}", f"DTEND;VALUE=DATE:{w + timedelta(1):%Y%m%d}"]
        o += ([f"LOCATION:{esc(x[p])}"] if p and x[p] else []) + ["END:VEVENT"]
    q = free(Path(out).expanduser() if out else Path.home() / "Documents" / "events.ics")
    q.write_text("\r\n".join(o + ["END:VCALENDAR", ""]), encoding="utf-8", newline="")
    return f"{len(r)} events -> {q}"


@cap("Read a calendar file (.ics): coming events in order.", "Exam", path=T("e.ics", "BEGIN:VCALENDAR\nBEGIN:VEVENT\nSUMMARY:Exam\nDTSTART:20991231T090000\nEND:VEVENT\nEND:VCALENDAR"))
def read_calendar_file(path: str, include_past: bool = False):
    t = re.sub(r"\r?\n[ \t]", "", P(path).read_text("utf-8", "replace"))
    o = []
    for x in re.findall(r"(?s)BEGIN:VEVENT(.*?)END:VEVENT", t):
        g = lambda k: (re.search(rf"^{k}[^:\n]*:(.*)$", x, re.M) or [0, ""])[1].strip()
        s = g("DTSTART")
        if len(s) >= 8 and (include_past or s[:8] >= f"{date.today():%Y%m%d}" or g("RRULE")):
            o.append((s, f"{s[:4]}-{s[4:6]}-{s[6:8]}" + (f" {s[9:11]}:{s[11:13]}" if "T" in s else "") + f"  {g('SUMMARY')}" + (f" at {g('LOCATION')}" if g("LOCATION") else "") + (" (repeats)" if g("RRULE") else "")))
    return "\n".join(y for _, y in sorted(o)[:100]) or "no coming events in it"


@cap("Read a saved email (.eml): who, when, subject, text and attachments.", "Hello", path=T("m.eml", "From: a@b.co\nTo: c@d.co\nSubject: Hello\nDate: Mon, 1 Jan 2024 10:00:00 +0000\n\nHi there"))
def read_email_file(path: str):
    from email import policy
    from email.parser import BytesParser
    m = BytesParser(policy=policy.default).parsebytes(P(path).read_bytes())
    b = m.get_body(("plain", "html"))
    t = b.get_content() if b else ""
    if b and b.get_content_type() == "text/html":
        t = re.sub(r"\s*\n\s*", "\n", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style).*?</\1>", "", t)))
    a = [x.get_filename() for x in m.iter_attachments()]
    return f"from: {m['from']}\nto: {m['to']}\ndate: {m['date']}\nsubject: {m['subject']}\n\n{t.strip()[:6000]}" + (f"\n\nattachments: {', '.join(filter(None, a))}" if a else "")


@cap("Did an email really come from its sender? Reads the SPF, DKIM and DMARC results in its headers.", "FAILED", path=T("spoof.eml", "From: bank <x@bank.com>\nReply-To: y@evil.ru\nAuthentication-Results: mx; spf=fail; dkim=none; dmarc=fail\nSubject: a\n\nb"))
def email_headers_check(path: str):
    from email import policy
    from email.parser import BytesParser
    m = BytesParser(policy=policy.default).parsebytes(P(path).read_bytes(), headersonly=True)
    a = " ".join(m.get_all("authentication-results") or [])
    o = [f"{k}: {'passed' if r == 'pass' else 'FAILED' if r in ('fail', 'softfail') else r or 'not checked'}" for k in ("spf", "dkim", "dmarc") for r in [(re.search(rf"\b{k}=(\w+)", a) or [0, ""])[1].lower()]]
    f, r = (re.search(r"@([\w.-]+)", str(m[h] or "")) for h in ("from", "reply-to"))
    if f and r and f[1].lower() != r[1].lower():
        o.append(f"replies go to {r[1]}, not {f[1]}: a warning sign")
    return "\n".join(o + [f"passed through {len(m.get_all('received') or [])} servers"])


GPX = '<gpx><trk><trkseg><trkpt lat="26.80" lon="80.90"><ele>100</ele><time>2026-01-01T06:00:00Z</time></trkpt><trkpt lat="26.81" lon="80.90"><ele>110</ele><time>2026-01-01T06:06:00Z</time></trkpt></trkseg></trk></gpx>'


@cap("Distance, time, speed and climb from a GPS track (.gpx).", "1.1", path=T("t.gpx", GPX))
def gps_track_stats(path: str):
    import math
    p = []
    for a, b in re.findall(r"(?s)<trkpt\b([^>]*)>(.*?)</trkpt>", P(path).read_text("utf-8", "replace")):
        g = lambda k: float(re.search(rf"{k}=[\"']([-\d.]+)", a)[1])
        e, t = re.search(r"<ele>([-\d.]+)", b), re.search(r"<time>([^<]+)", b)
        p.append((g("lat"), g("lon"), float(e[1]) if e else None, datetime.fromisoformat(t[1].replace("Z", "+00:00")) if t else None))
    if len(p) < 2:
        raise Bad("there is no track in that file")

    def d(a, b):
        x, y = math.radians(b[0] - a[0]), math.radians(b[1] - a[1])
        h = math.sin(x / 2) ** 2 + math.cos(math.radians(a[0])) * math.cos(math.radians(b[0])) * math.sin(y / 2) ** 2
        return 12742 * math.asin(math.sqrt(h))
    k = sum(d(a, b) for a, b in zip(p, p[1:]))
    up = sum(max(0, b[2] - a[2]) for a, b in zip(p, p[1:]) if a[2] is not None and b[2] is not None)
    o = f"{k:.2f} km, climbs {up:.0f} m"
    if p[0][3] and p[-1][3] and p[-1][3] > p[0][3]:
        h = (p[-1][3] - p[0][3]).total_seconds() / 3600
        o += f"\n{h * 60:.0f} minutes, {k / h:.1f} km an hour, {int(h * 60 / k)}:{int(h * 3600 / k % 60):02d} a km"
    return o


@cap("Browser bookmarks file into a tidy list by folder; finds repeats.", "saved twice", path=T("b.html", '<DL><DT><H3>Work</H3><DL><DT><A HREF="https://a.co">A</A><DT><A HREF="https://a.co">A2</A></DL></DL>'))
def bookmarks_file(path: str):
    f, o, c = [""], defaultdict(list), Counter()
    for m in re.finditer(r"(?is)<h3[^>]*>(.*?)</h3>|<a\b[^>]*href=\"([^\"]+)\"[^>]*>(.*?)</a>|(</dl>)", P(path).read_text("utf-8", "replace")):
        if m[1] is not None:
            f.append(m[1])
        elif m[2]:
            o[" / ".join(x for x in f if x) or "no folder"].append(f"{m[3]}: {m[2]}")
            c[m[2]] += 1
        elif len(f) > 1:
            f.pop()
    d = [f"saved twice: {u}" for u, n in c.items() if n > 1]
    return f"{sum(c.values())} bookmarks in {len(o)} folders\n" + "\n".join(d[:20] + [x for k, v in o.items() for x in [f"\n{k}", *("  " + y for y in v[:15])]])[:6000]


@cap("Subtitles (.srt) from plain text, timed at reading speed or spread over a length.", "00:00:00,000 -->", text="Hello there. This is a film.", seconds=6)
def text_to_subtitles(text: str, seconds: float = 0, words_a_minute: int = 150):
    import textwrap
    c = [y for s in re.split(r"(?<=[.!?।])\s+", " ".join(text.split())) for y in textwrap.wrap(s, 80)]
    if not c:
        raise Bad("there is no text")
    n = [max(1, len(x.split())) for x in c]
    k = seconds / sum(n) if seconds else 60 / words_a_minute
    f = lambda t: f"{int(t // 3600):02d}:{int(t // 60 % 60):02d}:{int(t % 60):02d},{int(round(t % 1 * 1000)) % 1000:03d}"
    t, o = 0.0, []
    for i, (x, m) in enumerate(zip(c, n), 1):
        o.append(f"{i}\n{f(t)} --> {f(t + m * k)}\n" + "\n".join(textwrap.wrap(x, 42)))
        t += m * k
    return "\n\n".join(o) + "\n"


@cap("Change subtitles between SRT and VTT.", "WEBVTT", text="1\n00:00:01,000 --> 00:00:02,000\nHi")
def convert_subtitles(text: str):
    if text.lstrip("\ufeff").startswith("WEBVTT"):
        b = re.split(r"\n\s*\n", text.split("\n", 1)[1].strip())
        b = [x for x in b if "-->" in x]
        return "\n\n".join(f"{i}\n" + re.sub(r"(\d)\.(\d{3})", r"\1,\2", re.sub(r"^(?!.*-->).*\n(?=.*-->)", "", x)) for i, x in enumerate(b, 1))
    return "WEBVTT\n\n" + re.sub(r"(\d\d:\d\d),(\d{3})|(:\d\d),(\d{3})", lambda m: f"{m[1] or m[3]}.{m[2] or m[4]}", re.sub(r"(?m)^\d+\s*\n(?=\d\d:)", "", text.strip().lstrip("\ufeff")))


@cap("Every date in a text, in order, with what is said beside it.", "2027-03-05", text="The fee is due on 5 March 2027 at school.")
def dates_in_text(text: str):
    M = "january february march april may june july august september october november december".split()
    o = []
    for m in re.finditer(r"\b(\d{1,2})(?:st|nd|rd|th)?\s+(?:of\s+)?([A-Z][a-z]{2,8})\.?,?\s*(\d{4})?|\b([A-Z][a-z]{2,8})\.?\s+(\d{1,2})(?:st|nd|rd|th)?,?\s*(\d{4})?|\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})|\b(\d{4})-(\d\d)-(\d\d)\b", text):
        g = m.groups()
        try:
            if g[9]:
                d = date(int(g[9]), int(g[10]), int(g[11]))
            elif g[6]:
                d = date(int(g[8]) + (2000 if len(g[8]) == 2 else 0), int(g[7]), int(g[6]))
            else:
                w = (g[1] or g[3]).lower()
                k = next(i for i, x in enumerate(M, 1) if x.startswith(w[:3]) and x.startswith(w))
                d = date(int(g[2] or g[5] or date.today().year), k, int(g[0] or g[4]))
        except (ValueError, StopIteration):
            continue
        o.append((d, f"{d}  …{' '.join(text[max(0, m.start() - 50):m.end() + 40].split())}…"))
    return "\n".join(x for _, x in sorted(o)) or "there are no dates in it"


@cap("Words written in different ways in one text: email and e-mail, colour and color, Web site and website.", "e-mail", text="Send an email. The e-mail is ready. Pick a color or colour.")
def inconsistent_words(text: str):
    g = defaultdict(Counter)
    for w in re.findall(r"[A-Za-z][A-Za-z-]+", text):
        k = w.lower().replace("-", "")
        k = re.sub(r"our\b", "or", re.sub(r"is(e|ed|ing|ation)\b", r"iz\1", re.sub(r"tre\b", "ter", k)))
        g[k][w.lower()] += 1
    return "\n".join(", ".join(f"{a} ({n})" for a, n in c.most_common()) for c in g.values() if len(c) > 1) or "every word is written one way"


@cap("Short forms in a text that are never explained, such as API or NGO.", "NGO", text="An NGO helped. The World Health Organization (WHO) agreed.")
def unexplained_short_forms(text: str):
    a = Counter(re.findall(r"\b[A-Z]{2,6}s?\b", text))
    ok = set(re.findall(r"\(([A-Z]{2,6})s?\)", text)) | set(re.findall(r"\b([A-Z]{2,6})\s*\([a-zA-Z ]{6,}\)", text))
    return ", ".join(f"{k} ({n})" for k, n in a.most_common() if k.rstrip("s") not in ok and k not in {"I", "OK", "AM", "PM", "TV", "ID", "UK", "US", "USA"}) or "all of them are explained"


@cap("Seat people at tables or in rows, keeping some apart: 'Ann-Bo' pairs.", "table 1", people="Ann, Bo, Cy, Di", per_table=2, apart="Ann-Bo")
def seating_plan(people: str, per_table: int, apart: str = ""):
    import random
    p = items(people)
    if len(p) > 2000:
        raise Bad("that is too many people; 2,000 is the most")
    bad = {frozenset(y.strip().lower() for y in x.split("-", 1)) for x in items(apart)} if apart else set()
    if per_table < 1:
        raise Bad("put at least one person at a table")
    best = None
    for _ in range((3000 if len(p) <= 200 else 40) if bad and per_table < 200 else 1):
        random.shuffle(p)
        t = [p[i:i + per_table] for i in range(0, len(p), per_table)]
        c = sum(frozenset((a.lower(), b.lower())) in bad for x in t for i, a in enumerate(x) for b in x[i + 1:])
        if best is None or c < best[0]:
            best = (c, t)
        if not c:
            break
    return "\n".join(f"table {i}: {', '.join(x)}" for i, x in enumerate(best[1], 1)) + (f"\n{best[0]} pairs could not be kept apart" if best[0] else "")


@cap("Fair duty rota: people take turns at jobs over some days.", "day 1", people="Ann, Bo", jobs="Sweep, Dishes", days=3)
def duty_rota(people: str, jobs: str, days: int = 7):
    p, j = items(people), items(jobs)
    n = max(1, min(days, 60))
    c = Counter()
    o = []
    for d in range(n):
        o.append(f"day {d + 1}: " + ", ".join(f"{x}: {p[(d * (1 if len(p) % len(j) == 0 or len(j) >= len(p) else len(j)) + i) % len(p)]}" for i, x in enumerate(j)))
        c.update(re.findall(r": ([^,:]+)(?:,|$)", o[-1].split(": ", 1)[1]))
    return "\n".join(o) + "\nturns each: " + ", ".join(f"{a} {c[a]}" for a in p)


@cap("Compare price quotes: 'name, price, delivery days, rating' a line, weighed by what matters to you.", "best: B", quotes="A, 100, 5, 4\nB, 90, 3, 5", price_matters=5, speed_matters=3, rating_matters=2)
def compare_quotes(quotes: str, price_matters: float = 5, speed_matters: float = 3, rating_matters: float = 2):
    r = [[y.strip() for y in x.split(",")] for x in lines(quotes) if x.strip()]
    if len(r) < 2 or any(len(x) != 4 for x in r):
        raise Bad("write at least two lines of 'name, price, days, rating'")
    v = [[money(y) for y in x[1:]] for x in r]
    def sc(i, x, low):
        c = [y[i] for y in v]
        return 1 if max(c) == min(c) else (max(c) - x) / (max(c) - min(c)) if low else (x - min(c)) / (max(c) - min(c))
    t = price_matters + speed_matters + rating_matters or 1
    s = sorted(((price_matters * sc(0, a, 1) + speed_matters * sc(1, b, 1) + rating_matters * sc(2, c, 0)) / t, x[0]) for x, (a, b, c) in zip(r, v))[::-1]
    return "\n".join(f"{100 * a:.0f}  {b}" for a, b in s) + f"\nbest: {s[0][1]}"


@cap("Put a CSV file or pasted table into an SQLite database, ready for queries.", OK, **W, table_="name,age\nAda,15", name="people", out=lambda: str(room() / "t.db"))
def table_to_database(table_: str, name: str = "data", out: str = ""):
    import sqlite3
    r = table(table_)
    q = Path(out).expanduser() if out else Path.home() / "Documents" / "data.db"
    n = re.sub(r"\W+", "_", name) or "data"
    k = list(r[0])
    c = sqlite3.connect(q)
    try:
        if c.execute("select 1 from sqlite_master where name=?", (n,)).fetchone():
            raise Bad(f"there is already a table called {n} in {q}; use another name")
        ty = ["REAL" if all(re.fullmatch(r"-?\d+(\.\d+)?", x[a]) for x in r if x[a]) else "TEXT" for a in k]
        qk = ['"' + a.replace('"', '""') + '"' for a in k]
        c.execute(f'create table "{n}" ({", ".join(f"{a} {b}" for a, b in zip(qk, ty))})')
        c.executemany(f'insert into "{n}" values ({",".join("?" * len(k))})', [[x[a] or None for a in k] for x in r])
        c.commit()
    finally:
        c.close()
    return f"{len(r)} rows in table {n} -> {q}"
