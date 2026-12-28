"""Saving, following and searching the web on this PC.

Ideas from karakeep, Linkwarden, buku, ArchiveBox, monolith, FreshRSS,
CommaFeed, changedetection.io and Uptime Kuma. Everything is kept in files on
this machine; only the pages asked for are fetched.
"""
import base64
import html
import json
import os
import re
import shutil
import sqlite3
import subprocess
import time
import uuid
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import urljoin, urlparse

from . import trackers as T
from .core import TRIAL, Bad, cap, group, items, num
from .files import P, free, size
from .fixtures import _LOCK, room
from .webcheck import attr, fetch, host, strip

group("saved web pages and feeds")
W = {"_tier": "write"}
HAS = lambda g: len(str(g)) > 3
on = lambda: getattr(TRIAL, "on", False)
FEED = """<?xml version="1.0"?><rss version="2.0"><channel><title>Jan check</title><item><title>First post</title><link>http://x.test/1</link><pubDate>Mon, 21 Dec 2026 10:00:00 GMT</pubDate></item><item><title>Second post</title><link>http://x.test/2</link></item></channel></rss>"""
PAGE = """<html><head><title>Light and lenses</title><meta name="description" content="How lenses bend light"><link rel="alternate" type="application/rss+xml" href="/feed.xml"><style>body{color:#223344;font-family:Georgia}</style></head>
<body><nav>menu</nav><h1>Light</h1><p>A lens bends light. This paragraph is long enough to count as real writing on the page.</p><img src="/a.png" alt="A lens"><a href="/more">More</a><table><tr><th>Name</th><th>Marks</th></tr><tr><td>Ada</td><td>90</td></tr></table></body></html>"""


def SITE():
    """A tiny website on this PC, so the examples need no internet."""
    with _LOCK:
        if not hasattr(SITE, "url"):
            import http.server
            import io
            import threading

            from PIL import Image
            b = io.BytesIO()
            Image.new("RGB", (30, 20), "red").save(b, "PNG")

            class H(http.server.BaseHTTPRequestHandler):
                def do_GET(self):
                    k = self.path.split("?")[0]
                    d = {"/": ("text/html", PAGE.encode()), "/more": ("text/html", b"<title>More</title><p>more"), "/feed.xml": ("application/rss+xml", FEED.encode()), "/a.png": ("image/png", b.getvalue()),
                         "/api": ("application/json", b'{"ok": true, "items": [1, 2]}')}.get(k)
                    self.send_response(200 if d else 404)
                    self.send_header("Content-Type", d[0] if d else "text/plain")
                    self.end_headers()
                    self.wfile.write(d[1] if d else b"no")

                def log_message(self, *a):
                    pass
            s = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
            threading.Thread(target=s.serve_forever, daemon=True).start()
            SITE.url = f"http://127.0.0.1:{s.server_port}/"
    return SITE.url


FD = lambda: SITE() + "feed.xml"


def page(url):
    r = fetch(url)
    if r.status_code >= 400:
        raise Bad(f"{host(url)} does not let programs read its pages ({r.status_code}); open it in the browser instead" if r.status_code in (401, 403, 429) else f"{host(url)} answered {r.status_code}")
    return r


def title_of(h):
    m = re.search(r"(?is)<title[^>]*>(.*?)</title>", h)
    return html.unescape(re.sub(r"\s+", " ", m[1]).strip()) if m else ""


def meta(h, n):
    for t in re.findall(r"(?i)<meta\b[^>]*>", h):
        if (attr(t, "name") or attr(t, "property") or "").lower() == n:
            return html.unescape(attr(t, "content") or "")
    return ""


def soup(h):
    from bs4 import BeautifulSoup
    s = BeautifulSoup(h, "html.parser")
    for x in s(["script", "style", "nav", "footer", "aside", "noscript", "form", "iframe", "svg"]):
        x.decompose()
    return s


def body(h):
    """The article part of a page: the block with the most real sentences."""
    s = soup(h)
    c = s.find("article") or s.find("main")
    if not c or len(c.get_text()) < 200:
        best = Counter()
        for p in s.find_all(["p", "pre", "li"]):
            n = len(p.get_text(strip=True))
            if n > 40:
                for d, q in enumerate(p.parents):
                    if d < 3 and q.name not in ("[document]", "html"):
                        best[q] += n / (d + 1)
        c = best.most_common(1)[0][0] if best else s.body or s
    return c


# --- links -----------------------------------------------------------------------------------------

@cap("Save a link with its title and description fetched for you, plus tags. Say later=true to put it on the read-later pile.", "Light and lenses", url=SITE, tags="physics", **W)
def link_save(url: str, tags: str = "", note: str = "", later: bool = False):
    u = url if "://" in url else "https://" + url
    if any(r["url"] == u for r in T.rows("links")):
        return "that link is saved already"
    try:
        h = page(u).text
    except Bad:
        h = ""
    r = T.put("links", name=title_of(h) or u, url=u, about=meta(h, "description") or meta(h, "og:description"), tags=[x.lower() for x in items(tags)], note=note, unread=later)
    return f"#{r['id']} {r['name']}" + (f" [{', '.join(r['tags'])}]" if r["tags"] else "")


SAVED = lambda: link_save(SITE(), "physics", "", True)


@cap("Find saved links by words in the title, description, note, address or tag. #tag for only that tag; nothing for the newest.", "Light", search="#physics", _=SAVED)
def link_find(search: str = "", _=None):
    w = search.lower().split()
    r = [x for x in T.rows("links") if all((k[1:] in x["tags"]) if k.startswith("#") else k in f"{x['name']} {x['url']} {x['about']} {x['note']} {' '.join(x['tags'])}".lower() for k in w)]
    return "\n".join(f"#{x['id']} {x['name'][:80]}{' (unread)' if x.get('unread') else ''}\n   {x['url']}" + (f"  [{', '.join(x['tags'])}]" if x["tags"] else "") for x in r[::-1][:30]) or "no saved link matches"


@cap("Your read-later pile, oldest first, or mark one as read with done.", "Light", _=SAVED)
def links_to_read(done: str = "", _=None):
    if done:
        return f"read: {T.edit('links', done, lambda r: {**r, 'unread': False})['name']}"
    r = [x for x in T.rows("links") if x.get("unread")]
    return "\n".join(f"#{x['id']} {x['name'][:80]} ({x['on']})\n   {x['url']}" for x in r[:25]) or "nothing is waiting to be read"


@cap("Change the tags of a saved link, or see all tags with their counts if you name no link.", "physics", _=SAVED, **W)
def link_tags(link: str = "", tags: str = "", _=None):
    if link:
        r = T.edit("links", link, lambda x: {**x, "tags": [t.lower() for t in items(tags)]})
        return f"{r['name']}: {', '.join(r['tags'])}"
    return "\n".join(f"{n:4}  {t}" for t, n in Counter(t for x in T.rows("links") for t in x["tags"]).most_common()) or "no tags yet"


@cap("Delete a saved link.", "gone", link="1", _=SAVED, **W)
def link_delete(link: str, _=None):
    return f"{T.edit('links', link, lambda r: None)['name']} is gone"


@cap("Which saved links no longer work.", "work", _=SAVED)
def links_dead(_=None):
    from concurrent.futures import ThreadPoolExecutor

    def go(x):
        try:
            c = fetch(x["url"]).status_code
            return None if c < 400 or c in (401, 403, 405, 429, 999) else f"{c}  {x['name'][:60]}  {x['url']}"
        except Bad as e:
            return f"no answer  {x['name'][:60]}  {x['url']}"
    r = T.rows("links")[-300:]
    with ThreadPoolExecutor(12) as ex:
        b = [x for x in ex.map(go, r) if x]
    return "\n".join(b) or f"all {len(r)} links work"


@cap("Write all saved links to a file your browser can import (HTML), or as Markdown (kind=md) or CSV.", "1 links", out=lambda: str(room() / "links.html"), _=SAVED, **W)
def links_export(kind: str = "html", out: str = "", _=None):
    r = T.rows("links")
    e = html.escape
    t = {"html": lambda: "<!DOCTYPE NETSCAPE-Bookmark-file-1>\n<TITLE>Bookmarks</TITLE>\n<DL><p>\n" + "\n".join(f'<DT><A HREF="{e(x["url"])}" TAGS="{e(",".join(x["tags"]))}">{e(x["name"])}</A>' for x in r) + "\n</DL><p>",
         "md": lambda: "\n".join(f"- [{x['name']}]({x['url']})" + (f" #{' #'.join(x['tags'])}" if x["tags"] else "") for x in r),
         "csv": lambda: "title,url,tags\n" + "\n".join(f'"{x["name"].replace(chr(34), chr(39))}",{x["url"]},{" ".join(x["tags"])}' for x in r)}.get(kind)
    if not t:
        raise Bad("kind is html, md or csv")
    q = free(Path(out).expanduser() if out else Path.home() / "Documents" / f"links.{kind}")
    q.write_text(t(), encoding="utf-8")
    return f"{len(r)} links -> {q}"


# --- the browsers' own data (read only, from a copy) -----------------------------------------------

def FAKE():
    d = room() / "browser"
    with _LOCK:
        if not d.exists():
            d.mkdir()
            c = sqlite3.connect(d / "History")
            c.executescript("create table urls(id integer primary key, url text, title text, visit_count int, last_visit_time int);create table visits(id integer primary key, url int, visit_time int);")
            t = int((time.time() + 11644473600) * 1e6)
            c.execute("insert into urls values(1,'https://lens.test/a','All about lenses',5,?)", (t,))
            c.execute("insert into visits values(1,1,?)", (t,))
            c.commit()
            c.close()
            (d / "Bookmarks").write_text(json.dumps({"roots": {"bar": {"children": [{"type": "url", "name": "Lens", "url": SITE()}, {"type": "folder", "name": "F", "children": [{"type": "url", "name": "Lens again", "url": SITE()}]}]}}}))
    return d


def profiles():
    from .winclean import browsers
    return [("Test", FAKE())] if on() else list(browsers())


def hist(sql, a=()):
    o = []
    for b, p in profiles():
        f = p / "History"
        if not f.exists():
            continue
        t = room() / f"h{uuid.uuid4().hex}"
        try:
            shutil.copy2(f, t)
            c = sqlite3.connect(t)
            o += [(b, *r) for r in c.execute(sql, a)]
            c.close()
        except (OSError, sqlite3.Error):
            continue
        finally:
            t.unlink(missing_ok=True)
    return o


WT = lambda t: datetime.fromtimestamp(max(0, t / 1e6 - 11644473600))
CT = lambda d: int((d.timestamp() + 11644473600) * 1e6)


@cap("Search what you visited before in every browser on this PC (Chrome, Edge, Brave, Vivaldi, Opera) by words in the title or address.", "lenses", search="lenses")
def history_search(search: str, days: int = 0):
    w = search.split()
    if not w:
        raise Bad("say what to look for")
    q = " and ".join("(title like ? or url like ?)" for _ in w)
    r = hist(f"select title, url, visit_count, last_visit_time from urls where {q} and last_visit_time > ? order by last_visit_time desc limit 60", [f"%{x}%" for x in w for _ in (0, 1)] + [CT(datetime.now() - timedelta(days=days)) if days else 0])
    seen, o = set(), []
    for b, t, u, n, at in sorted(r, key=lambda x: -x[4]):
        if (t or u) not in seen:
            seen.add(t or u)
            o.append(f"{WT(at):%d %b %H:%M}  {(t or u)[:80]}\n   {u[:140]}")
    return "\n".join(o[:25]) or "you have not visited anything like that, or the history was cleared"


@cap("The sites you open most, over some days, across all browsers.", "lens.test", days=7)
def history_top_sites(days: int = 30):
    c = Counter()
    for _b, u, n in hist("select u.url, count(*) from visits v join urls u on u.id=v.url where v.visit_time > ? group by u.id", (CT(datetime.now() - timedelta(days=days)),)):
        c[(urlparse(u).hostname or "").removeprefix("www.")] += n
    return "\n".join(f"{n:5}  {h}" for h, n in c.most_common(25) if h) or "no visits on record"


@cap("Everything you opened in your browsers on one day, by hour.", "lenses", day="today")
def history_on_day(day: str = "today"):
    d = T.day(day)
    a = datetime(d.year, d.month, d.day)
    r = sorted(hist("select v.visit_time, u.title, u.url from visits v join urls u on u.id=v.url where v.visit_time between ? and ?", (CT(a), CT(a + timedelta(days=1)))), key=lambda x: x[1])
    o, last = [], ""
    for _b, t, n, u in r:
        n = (n or u)[:90]
        if n != last:
            o.append(f"{WT(t):%H:%M}  {n}")
        last = n
    return f"{len(o)} pages\n" + "\n".join(o[-120:]) if o else "nothing on record for that day"


def marks():
    for b, p in profiles():
        try:
            j = json.loads((p / "Bookmarks").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        st = [(v, "") for v in j["roots"].values() if isinstance(v, dict)]
        while st:
            n, w = st.pop()
            if n.get("type") == "url":
                yield b, w, n.get("name", ""), n["url"]
            for c in n.get("children", []):
                st.append((c, f"{w}/{n.get('name', '')}".strip("/")))


@cap("Search the bookmarks saved in all your browsers.", "Lens", search="lens")
def browser_bookmarks(search: str = ""):
    r = [x for x in marks() if all(k in f"{x[2]} {x[3]} {x[1]}".lower() for k in search.lower().split())]
    return f"{len(r)} bookmarks\n" + "\n".join(f"{n[:70]} ({b}, {w})\n   {u[:140]}" for b, w, n, u in r[:30]) if r else "no bookmark matches"


@cap("The same page bookmarked more than once, with the folders it is in.", "2 times")
def bookmarks_repeated():
    g = defaultdict(list)
    for b, w, n, u in marks():
        g[re.sub(r"^https?://(www\.)?|/$|#.*$", "", u)].append(f"{b}/{w}")
    return "\n".join(f"{len(v)} times: {u[:100]}  in {', '.join(v)}" for u, v in sorted(g.items(), key=lambda x: -len(x[1])) if len(v) > 1) or "none is there twice"


@cap("Bookmarks in your browsers that lead nowhere any more.", "work")
def bookmarks_dead(limit: int = 200):
    from concurrent.futures import ThreadPoolExecutor
    r = [x for x in marks() if x[3].startswith("http")][:limit]

    def go(x):
        try:
            c = fetch(x[3]).status_code
            return f"{c}  {x[2][:60]}  {x[3][:120]}" if c in (404, 410) or c >= 500 else None
        except Bad:
            return f"no answer  {x[2][:60]}  {x[3][:120]}"
    with ThreadPoolExecutor(16) as ex:
        b = [x for x in ex.map(go, r) if x]
    return "\n".join(b) or f"all {len(r)} bookmarks work"


@cap("Bring your browser bookmarks into Jan's saved links, keeping folder names as tags.", "brought in", **W)
def bookmarks_to_links():
    have = {r["url"] for r in T.rows("links")}
    n = 0
    for _b, w, name, u in marks():
        if u.startswith("http") and u not in have:
            have.add(u)
            T.put("links", name=name or u, url=u, about="", tags=[re.sub(r"\s+", "-", x.lower()) for x in w.split("/")[1:] if x][:3], note="", unread=False)
            n += 1
    return f"brought in {n} links"


# --- keeping pages ---------------------------------------------------------------------------------

def shelf(out, name, ext):
    q = free(Path(out).expanduser() if out else Path.home() / "Documents" / "Saved pages" / f"{re.sub(r'[^A-Za-z0-9 _-]+', '', name)[:70].strip() or 'page'}.{ext}")
    q.parent.mkdir(parents=True, exist_ok=True)
    return q


@cap("Save a web page as one file that opens offline, with its pictures and styles inside. Good for pages that may vanish.", "saved", url=SITE, out=lambda: str(room() / "p.html"), **W)
def page_save_offline(url: str, out: str = ""):
    from concurrent.futures import ThreadPoolExecutor
    r = page(url)
    h, base = r.text, str(r.url)

    def data(u):
        try:
            x = fetch(urljoin(base, html.unescape(u)))
            if x.status_code == 200 and len(x.content) < 8e6:
                return u, x
        except Bad:
            pass
        return u, None
    im = {m for m in re.findall(r"(?i)<img[^>]+?src\s*=\s*[\"']([^\"']+)", h) if not m.startswith("data:")}
    cs = {attr(t, "href") for t in re.findall(r"(?i)<link[^>]+stylesheet[^>]*>", h)} - {None, ""}
    with ThreadPoolExecutor(8) as ex:
        got = {u: x for u, x in ex.map(data, list(im)[:150] + list(cs)[:30]) if x}
    for t in set(re.findall(r"(?i)<link[^>]+stylesheet[^>]*>", h)):
        x = got.get(attr(t, "href"))
        if x:
            h = h.replace(t, "<style>" + x.text.replace("</", "<\\/") + "</style>")
    for u in im:
        if u in got:
            x = got[u]
            d = f"data:{x.headers.get('content-type', 'image/png').split(';')[0]};base64,{base64.b64encode(x.content).decode()}"
            h = re.sub(rf"(src\s*=\s*[\"']){re.escape(u)}", lambda m: m[1] + d, h, flags=re.I)
    h = re.sub(r"(?is)<script\b.*?</script>|\ssrcset\s*=\s*(\"[^\"]*\"|'[^']*')", "", h)
    h = re.sub(r"(?i)(<head[^>]*>)", lambda m: f'{m[1]}<meta charset="utf-8"><base href="{html.escape(base)}"><!-- saved {datetime.now():%Y-%m-%d %H:%M} from {html.escape(base)} -->', h, count=1)
    q = shelf(out, title_of(h) or host(url), "html")
    q.write_text(h, encoding="utf-8")
    return f"saved {title_of(h) or url}, {size(q.stat().st_size)}, {len(got)} pictures and styles inside -> {q}"


@cap("The article on a web page as clean Markdown, without menus and adverts. Saved to a file, or shown with show=true.", "bends light", url=SITE, show=True, **W)
def page_to_markdown(url: str, show: bool = False, out: str = ""):
    from markdownify import markdownify
    h = page(url).text
    t = title_of(h)
    m = f"# {t}\n\n{url}\n\n" + re.sub(r"\n{3,}", "\n\n", markdownify(str(body(h)), heading_style="ATX")).strip()
    if show:
        return m[:20000]
    q = shelf(out, t or host(url), "md")
    q.write_text(m, encoding="utf-8")
    return f"{len(m.split())} words -> {q}"


def edge():
    for p in (r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe", r"%ProgramFiles%\Google\Chrome\Application\chrome.exe"):
        q = Path(os.path.expandvars(p))
        if q.exists():
            return str(q)
    raise Bad("neither Edge nor Chrome was found")


def headless(made_, *a, wait=45):
    """Run the browser unseen and wait for its file: Edge's starter returns before the work is done."""
    import tempfile

    import psutil
    d = tempfile.mkdtemp(prefix="jan-page-")
    end, last = time.time() + wait, -1
    try:
        subprocess.Popen([edge(), "--headless=new", "--disable-gpu", "--no-first-run", "--hide-scrollbars", f"--user-data-dir={d}", *a], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=0x08000000)
        while time.time() < end:
            time.sleep(.3)
            n = made_.stat().st_size if made_.exists() else -1
            if n > 0 and n == last:
                return
            last = n
        raise Bad("the browser took too long over that page")
    finally:
        for p in psutil.process_iter(["name"]):            # only the ones started here, known by our own folder
            try:
                if p.info["name"] in ("msedge.exe", "chrome.exe") and any(d in x for x in p.cmdline()):
                    p.kill()
            except psutil.Error:
                pass
        time.sleep(.2)
        shutil.rmtree(d, ignore_errors=True)


@cap("Save a web page as a PDF, the way the browser would print it.", "->", url=SITE, out=lambda: str(room() / "web.pdf"), **W)
def page_to_pdf(url: str, out: str = ""):
    u = url if "://" in url else "https://" + url
    q = shelf(out, host(u), "pdf")
    headless(q, "--no-pdf-header-footer", f"--print-to-pdf={q}", u)
    if not q.exists():
        raise Bad("the browser could not print that page")
    return f"{size(q.stat().st_size)} -> {q}"


@cap("A picture of a web page as seen on a computer, phone or tablet, without opening it on screen. tall gives how much of the page to take, in pixels.", "->", url=SITE, device="phone", out=lambda: str(room() / "web.png"), **W)
def page_picture(url: str, device: str = "computer", tall: int = 2000, out: str = ""):
    u = url if "://" in url else "https://" + url
    w = {"phone": 390, "tablet": 820, "computer": 1366}.get(device.lower())
    if not w:
        raise Bad("device is computer, phone or tablet")
    q = shelf(out, f"{host(u)} {device}", "png")
    headless(q, f"--window-size={w},{max(400, min(tall, 16000))}", "--virtual-time-budget=6000", f"--screenshot={q}", u)
    if not q.exists():
        raise Bad("the browser could not take a picture of that page")
    return f"{size(q.stat().st_size)} -> {q}"


@cap("Every table on a web page as CSV files, or shown if show=true.", "Ada,90", url=SITE, show=True, **W)
def page_tables(url: str, show: bool = False, folder: str = ""):
    import csv
    import io
    o = []
    for t in soup(page(url).text).find_all("table"):
        r = [[re.sub(r"\s+", " ", c.get_text(" ", strip=True)) for c in x.find_all(["td", "th"])] for x in t.find_all("tr")]
        r = [x for x in r if any(x)]
        if len(r) > 1:
            f = io.StringIO()
            csv.writer(f, lineterminator="\n").writerows(r)
            o.append(f.getvalue())
    if not o:
        raise Bad("there are no tables on that page")
    if show:
        return "\n".join(o)[:15000]
    d = Path(folder).expanduser() if folder else Path.home() / "Documents" / "Saved pages"
    d.mkdir(parents=True, exist_ok=True)
    return "\n".join(str(q) for i, t in enumerate(o, 1) if (q := free(d / f"{host(url)} table {i}.csv")).write_text(t, encoding="utf-8-sig") is not None)


@cap("Download every picture on a web page that is bigger than a small icon.", "1 pictures", url=SITE, folder=lambda: str(room() / "pics"), smallest_kb=0, **W)
def page_pictures(url: str, folder: str = "", smallest_kb: int = 15):
    r = page(url)
    s = {urljoin(str(r.url), html.unescape(x)) for x in re.findall(r"(?i)<img[^>]+?src\s*=\s*[\"']([^\"']+)", r.text) if not x.startswith("data:")}
    s |= {urljoin(str(r.url), x) for x in [meta(r.text, "og:image")] if x}
    d = Path(folder).expanduser() if folder else Path.home() / "Pictures" / host(url)
    d.mkdir(parents=True, exist_ok=True)
    n = 0
    for u in list(s)[:200]:
        try:
            x = fetch(u)
        except Bad:
            continue
        t = x.headers.get("content-type", "")
        if x.status_code == 200 and t.startswith("image") and len(x.content) >= smallest_kb * 1024:
            e = {"image/jpeg": ".jpg", "image/svg+xml": ".svg"}.get(t.split(";")[0], "." + t.split("/")[1].split(";")[0])
            free(d / (re.sub(r"[^\w-]", "", Path(urlparse(u).path).stem)[:60] + e if Path(urlparse(u).path).stem else f"picture{e}")).write_bytes(x.content)
            n += 1
    return f"{n} pictures in {d}"


# --- highlights -------------------------------------------------------------------------------------

@cap("Keep a passage worth remembering from a page, book or video, with where it came from.", "kept", text="Light bends in a lens", source="Physics book", **W)
def highlight_add(text: str, source: str = "", tags: str = ""):
    r = T.put("highlights", name=text.strip()[:2000], source=source, tags=items(tags) if tags else [])
    return f"kept #{r['id']}"


@cap("Find kept passages by words or source; with nothing, gives a few to look at again, oldest seen first.", "lens", _=lambda: highlight_add("Light bends in a lens", "Physics"))
def highlights_review(search: str = "", count: int = 5, _=None):
    r = T.rows("highlights")
    if search:
        r = [x for x in r if search.lower() in f"{x['name']} {x['source']} {' '.join(x['tags'])}".lower()][-30:]
    else:
        r = sorted(r, key=lambda x: x.get("seen", ""))[:max(1, count)]
        for x in r:
            T.edit("highlights", x["id"], lambda y: {**y, "seen": datetime.now().isoformat()})
    return "\n\n".join(f"{x['name']}" + (f"\n   ({x['source']})" if x["source"] else "") for x in r) or "nothing kept yet"


# --- feeds -------------------------------------------------------------------------------------------

def feed(url):
    r = page(url)
    try:
        x = ET.fromstring(r.content)
    except ET.ParseError:
        raise Bad("that is not a feed; try feed_discover with the site's address") from None
    for e in x.iter():
        e.tag = e.tag.split("}")[-1]
    ch = x.find("channel")
    ch = x if ch is None else ch
    o = []
    for i in [*x.iter("item"), *x.iter("entry")]:
        l = i.findtext("link") or next((k.get("href") for k in i.findall("link") if k.get("rel", "alternate") == "alternate"), "")
        d = i.findtext("pubDate") or i.findtext("published") or i.findtext("updated") or i.findtext("date") or ""
        try:
            from email.utils import parsedate_to_datetime
            t = parsedate_to_datetime(d) if "," in d or d[:1].isalpha() else datetime.fromisoformat(d.replace("Z", "+00:00"))
            t = t.timestamp()
        except (ValueError, TypeError, IndexError):
            t = 0
        o.append({"title": html.unescape(re.sub(r"<[^>]+>|\s+", " ", i.findtext("title") or "").strip()) or l, "link": l.strip(), "at": t})
    return (ch.findtext("title") or host(url)).strip(), o


@cap("Find the feeds a website offers, so you can follow it. Works for blogs, news, YouTube channels, GitHub and Reddit.", "feed.xml", site=SITE)
def feed_discover(site: str):
    u = site if "://" in site else "https://" + site
    if m := re.match(r"https?://github\.com/([\w-]+/[\w.-]+)", u):
        return f"releases: https://github.com/{m[1]}/releases.atom\ncommits: https://github.com/{m[1]}/commits.atom"
    if m := re.match(r"https?://(?:www\.)?reddit\.com/r/(\w+)", u):
        return f"https://www.reddit.com/r/{m[1]}/.rss"
    r = page(u)
    if re.search(rb"<(rss|feed|rdf)", r.content[:600]):
        return str(r.url)                                # it is a feed itself
    if m := re.search(r'"(?:channelId|externalId)":"(UC[\w-]{22})"', r.text):
        return f"https://www.youtube.com/feeds/videos.xml?channel_id={m[1]}"
    o = {urljoin(str(r.url), attr(t, "href") or "") for t in re.findall(r"(?i)<link\b[^>]*>", r.text) if re.search(r"rss|atom", attr(t, "type") or "")}
    for p in () if o else ("feed", "rss", "feed.xml", "rss.xml", "atom.xml", "index.xml"):
        try:
            x = fetch(urljoin(str(r.url), "/" + p))
            if x.status_code == 200 and re.search(rb"<(rss|feed|rdf)", x.content[:600]):
                o.add(str(x.url))
                break
        except Bad:
            break
    return "\n".join(sorted(o)) or "that site offers no feed"


@cap("Follow a feed. A website address works too; its feed is found for you.", "following", url=FD, folder="study", **W)
def feed_follow(url: str, folder: str = ""):
    try:
        t, e = feed(url)
    except Bad:
        url = feed_discover(url).splitlines()[0].split(": ")[-1]
        if "://" not in url:
            raise Bad("that site offers no feed") from None
        t, e = feed(url)
    if any(r["url"] == url for r in T.rows("feeds")):
        return f"you follow {t} already"
    T.put("feeds", name=t, url=url, folder=folder, seen=[x["link"] for x in e[3:200]])
    return f"following {t}: {len(e)} posts now, the newest 3 count as new"


FOL = lambda: feed_follow(FD(), "study")


@cap("New posts from every feed you follow since you last looked, newest first. mark=false leaves them as new.", "First post", _=FOL)
def feeds_new(folder: str = "", mark: bool = True, _=None):
    from concurrent.futures import ThreadPoolExecutor
    fs = [r for r in T.rows("feeds") if folder.lower() in r["folder"].lower()]
    if not fs:
        raise Bad("you follow no feeds yet; use feed_follow")

    def go(r):
        try:
            return r, feed(r["url"])[1], ""
        except Bad as e:
            return r, [], str(e)
    o, bad = [], []
    with ThreadPoolExecutor(12) as ex:
        for r, e, er in ex.map(go, fs):
            if er:
                bad.append(f"{r['name']}: {er}")
            s = set(r["seen"])
            new = [x for x in e if x["link"] not in s]
            o += [(x["at"], r["name"], x) for x in new]
            if new and mark:
                T.edit("feeds", r["id"], lambda y: {**y, "seen": ([x["link"] for x in e] + y["seen"])[:400]})
    o.sort(key=lambda x: -x[0])
    return ("\n".join(f"{x['title'][:110]} ({n})\n   {x['link']}" for _t, n, x in o[:40]) or "nothing new") + ("\ncould not read: " + "; ".join(bad) if bad else "")


@cap("The feeds you follow, or stop following one with stop.", "Jan check", _=FOL, **W)
def feeds_followed(stop: str = "", _=None):
    if stop:
        return f"no longer following {T.edit('feeds', stop, lambda r: None)['name']}"
    return "\n".join(f"#{r['id']} {r['name']}" + (f" [{r['folder']}]" if r["folder"] else "") + f"\n   {r['url']}" for r in T.rows("feeds")) or "none yet"


@cap("Search the posts now in all your feeds for words.", "Second post", words="second", _=FOL)
def feeds_search(words: str, _=None):
    from concurrent.futures import ThreadPoolExecutor

    def go(r):
        try:
            return [(r["name"], x) for x in feed(r["url"])[1]]
        except Bad:
            return []
    with ThreadPoolExecutor(12) as ex:
        o = [(n, x) for v in ex.map(go, T.rows("feeds")) for n, x in v if all(w in x["title"].lower() for w in words.lower().split())]
    return "\n".join(f"{x['title']} ({n})\n   {x['link']}" for n, x in o[:30]) or "no post mentions that"


@cap("Move feeds between readers: write your list as an OPML file, or bring one in with bring_in.", "1 feeds", file=lambda: str(room() / f"f{time.time_ns()}.opml"), _=FOL, **W)
def feeds_opml(file: str = "", bring_in: bool = False, _=None):
    if bring_in:
        n, have = 0, {r["url"] for r in T.rows("feeds")}
        for e in ET.parse(P(file)).iter("outline"):
            u = e.get("xmlUrl")
            if u and u not in have:
                T.put("feeds", name=e.get("title") or e.get("text") or u, url=u, folder="", seen=[])
                n += 1
        return f"brought in {n} feeds"
    q = free(Path(file).expanduser() if file else Path.home() / "Documents" / "feeds.opml")
    r = T.rows("feeds")
    q.write_text('<?xml version="1.0"?>\n<opml version="2.0"><body>\n' + "\n".join(f'<outline type="rss" text={json.dumps(html.escape(x["name"]))} xmlUrl="{html.escape(x["url"])}"/>' for x in r) + "\n</body></opml>", encoding="utf-8")
    return f"{len(r)} feeds -> {q}"


# --- watching sites ----------------------------------------------------------------------------------

@cap("Add a website or address to keep an eye on. It should answer, and may have to contain some words. sites_check tests them all.", "watching", url=SITE, must_say="lens", **W)
def site_watch(url: str, must_say: str = "", name: str = ""):
    u = url if "://" in url else "https://" + url
    r = T.put("sites", name=name or host(u), url=u, say=must_say, log=[])
    return f"watching {r['name']}"


SW = lambda: site_watch(SITE(), "lens")


@cap("Test every watched site now: up or down, how fast, and whether the words are there. Each result is remembered.", "up", _=SW, **W)
def sites_check(_=None):
    from concurrent.futures import ThreadPoolExecutor

    def go(r):
        t = time.time()
        try:
            x = fetch(r["url"])
            ms = int((time.time() - t) * 1000)
            e = f"answered {x.status_code}" if x.status_code >= 400 else f"does not say {r['say']!r}" if r["say"] and r["say"].lower() not in x.text.lower() else ""
        except Bad as b:
            ms, e = 0, str(b)
        return r["id"], [int(time.time()), ms, e], f"{'DOWN' if e else 'up  '} {r['name']}" + (f": {e}" if e else f" {ms} ms")
    r = T.rows("sites")
    if not r:
        raise Bad("no site is being watched; add one with site_watch")
    with ThreadPoolExecutor(8) as ex:
        got = list(ex.map(go, r))
    for i, g, _s in got:                                # here, not in the threads: only this one knows if it is a check
        T.edit("sites", i, lambda y: {**y, "log": (y["log"] + [g])[-500:]})
    return "\n".join(sorted(x[2] for x in got))


@cap("How reliable your watched sites have been: percent up, usual speed, and when each was last down.", "100", _=lambda: (SW(), sites_check()))
def sites_report(_=None):
    o = []
    for r in T.rows("sites"):
        g = r["log"]
        if g:
            up = [x for x in g if not x[2]]
            dn = [x for x in g if x[2]]
            o.append(f"{r['name']}: up {100 * len(up) / len(g):.4g}% of {len(g)} checks" + (f", usually {sorted(x[1] for x in up)[len(up) // 2]} ms" if up else "") + (f"; last down {datetime.fromtimestamp(dn[-1][0]):%d %b %H:%M} ({dn[-1][2]})" if dn else ""))
    return "\n".join(o) or "nothing has been checked yet"


@cap("Stop watching a site.", "no longer", site="1", _=SW, **W)
def site_unwatch(site: str, _=None):
    return f"no longer watching {T.edit('sites', site, lambda r: None)['name']}"


@cap("Collect everything linked from one page of a site as a reading list or archive: titles and addresses of its own pages.", "More", url=SITE)
def site_pages(url: str, limit: int = 40):
    from concurrent.futures import ThreadPoolExecutor
    r = page(url)
    b = str(r.url)
    u = [x for x in dict.fromkeys(urljoin(b, html.unescape(h)).split("#")[0] for h in re.findall(r"(?i)<a\b[^>]*?href\s*=\s*[\"']([^\"'#]+)", r.text)) if host(x) == host(b) and x.startswith("http") and x != b][:max(1, min(limit, 100))]

    def go(x):
        try:
            k = fetch(x)
            return f"{title_of(k.text) or '(no title)'}\n   {x}" if k.status_code == 200 else None
        except Bad:
            return None
    with ThreadPoolExecutor(6) as ex:
        return "\n".join(x for x in ex.map(go, u) if x) or "it links to no other page of its own"
