"""Being found and shared: page checks, markup, links and posts."""
import json
import re
import urllib.parse
from collections import Counter

from .core import Bad, cap, group, items, lines, num

group("web and search")
tag = lambda h, p: (re.search(p, h, re.I | re.S) or [None, ""])[1].strip()


@cap("Check a page's HTML for what search engines and social previews need.", "no meta description", html="<html><title>Hi</title><h1>A</h1><h1>B</h1></html>")
def seo_audit(html: str):
    t, d = tag(html, r"<title[^>]*>(.*?)</title>"), tag(html, r"<meta[^>]+name=[\"']description[\"'][^>]+content=[\"']([^\"']*)")
    h1 = re.findall(r"<h1\b", html, re.I)
    im = re.findall(r"<img\b[^>]*>", html, re.I)
    w = len(re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style)\b.*?</\1>", "", html)).split())
    o = []
    o.append("no title" if not t else f"title is {len(t)} characters; aim for 30 to 60" if not 30 <= len(t) <= 60 else "")
    o.append("no meta description" if not d else f"description is {len(d)} characters; aim for 70 to 160" if not 70 <= len(d) <= 160 else "")
    o.append("no h1" if not h1 else f"{len(h1)} h1 headings; use one" if len(h1) > 1 else "")
    b = sum("alt=" not in x.lower() for x in im)
    o.append(f"{b} of {len(im)} images have no alt text" if b else "")
    for p, m in ((r"rel=[\"']canonical", "no canonical link"), (r"name=[\"']viewport", "no viewport tag, so phones show it badly"), (r"<html[^>]+lang=", "no language on <html>"), (r"property=[\"']og:title", "no Open Graph title, so shared links look bare"), (r"property=[\"']og:image", "no Open Graph image"), (r"application/ld\+json", "no structured data"), (r"rel=[\"'](?:shortcut )?icon", "no favicon")):
        o.append("" if re.search(p, html, re.I) else m)
    o.append("noindex is set: search engines are told to stay away" if re.search(r"name=[\"']robots[\"'][^>]*noindex", html, re.I) else "")
    o.append(f"only {w} words of text" if w < 300 else "")
    return [x for x in o if x] or "all the basics are there"


@cap("Meta and social preview tags for a page.", 'property="og:title"', title="Jan", description="A desktop assistant", url="https://x.com", image="https://x.com/a.png")
def make_meta_tags(title: str, description: str, url: str = "", image: str = ""):
    import html
    e = lambda s: html.escape(s, True)
    o = [f"<title>{e(title)}</title>", f'<meta name="description" content="{e(description)}">']
    o += [f'<link rel="canonical" href="{e(url)}">'] if url else []
    for k, v in (("og:title", title), ("og:description", description), ("og:url", url), ("og:image", image), ("og:type", "website")):
        o += [f'<meta property="{k}" content="{e(v)}">'] if v else []
    o.append(f'<meta name="twitter:card" content="{"summary_large_image" if image else "summary"}">')
    return "\n".join(o)


@cap("Structured data so search engines know who somebody is.", '"@type": "Person"', name="Asha", job="Founder", url="https://x.com", profiles="https://github.com/x")
def person_schema(name: str, job: str = "", url: str = "", profiles: str = ""):
    d = {"@context": "https://schema.org", "@type": "Person", "name": name}
    d.update({k: v for k, v in (("jobTitle", job), ("url", url)) if v})
    if profiles:
        d["sameAs"] = items(profiles)
    return '<script type="application/ld+json">\n' + json.dumps(d, indent=2, ensure_ascii=False) + "\n</script>"


@cap("FAQ structured data from 'question? answer' lines.", '"FAQPage"', text="What is Jan? An assistant.")
def faq_schema(text: str):
    q = [{"@type": "Question", "name": m[1].strip(), "acceptedAnswer": {"@type": "Answer", "text": m[2].strip()}} for l in lines(text) if (m := re.match(r"(.+?\?)\s*(.+)", l))]
    if not q:
        raise Bad("write each line as: question? answer")
    return '<script type="application/ld+json">\n' + json.dumps({"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": q}, indent=2, ensure_ascii=False) + "\n</script>"


@cap("Article structured data for a blog post.", '"BlogPosting"', headline="Hello", author="Asha", published="2026-01-01")
def article_schema(headline: str, author: str, published: str, url: str = "", image: str = ""):
    d = {"@context": "https://schema.org", "@type": "BlogPosting", "headline": headline[:110], "author": {"@type": "Person", "name": author}, "datePublished": published}
    d.update({k: v for k, v in (("url", url), ("image", image)) if v})
    return '<script type="application/ld+json">\n' + json.dumps(d, indent=2, ensure_ascii=False) + "\n</script>"


@cap("A sitemap.xml from a list of addresses.", "<loc>https://x.com/</loc>", urls="https://x.com/, https://x.com/a")
def make_sitemap(urls: str, updated: str = ""):
    from datetime import date
    from xml.sax.saxutils import escape
    d = updated or date.today().isoformat()
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(f"  <url><loc>{escape(u)}</loc><lastmod>{d}</lastmod></url>" for u in items(urls)) + "\n</urlset>"


@cap("A robots.txt, optionally keeping AI crawlers out.", "Disallow: /admin", site="https://x.com", hide="/admin", block_ai=True)
def make_robots_txt(site: str = "", hide: str = "", block_ai: bool = False):
    o = ["User-agent: *"] + ([f"Disallow: {x}" for x in items(hide)] if hide else ["Allow: /"])
    if block_ai:
        for b in ("GPTBot", "ClaudeBot", "CCBot", "Google-Extended", "PerplexityBot", "Bytespider"):
            o += ["", f"User-agent: {b}", "Disallow: /"]
    return "\n".join(o + (["", f"Sitemap: {site.rstrip('/')}/sitemap.xml"] if site else []))


@cap("Whether robots.txt lets a crawler visit a path.", "no", robots="User-agent: *\nDisallow: /private", path="/private/a")
def check_robots_txt(robots: str, path: str, agent: str = "*"):
    from urllib.robotparser import RobotFileParser
    r = RobotFileParser()
    r.parse(lines(robots))
    return "yes" if r.can_fetch(agent, path) else "no"


@cap("A link tagged for a campaign, so you can see where visitors came from.", "utm_source=insta", url="https://x.com", source="insta", medium="social", campaign="launch")
def make_utm_link(url: str, source: str, medium: str = "", campaign: str = ""):
    q = urllib.parse.urlencode({k: v for k, v in (("utm_source", source), ("utm_medium", medium), ("utm_campaign", campaign)) if v})
    return url + ("&" if "?" in url else "?") + q


@cap("Share links for a page on every main network.", "wa.me", url="https://x.com", text="Look")
def share_links(url: str, text: str = ""):
    q = urllib.parse.quote
    u, t = q(url, ""), q(text, "")
    return {"WhatsApp": f"https://wa.me/?text={t}%20{u}", "X": f"https://x.com/intent/post?text={t}&url={u}", "LinkedIn": f"https://www.linkedin.com/sharing/share-offsite/?url={u}", "Facebook": f"https://www.facebook.com/sharer/sharer.php?u={u}", "Telegram": f"https://t.me/share/url?url={u}&text={t}", "Reddit": f"https://www.reddit.com/submit?url={u}&title={t}", "email": f"mailto:?subject={t}&body={u}"}


@cap("A WhatsApp link that opens a chat with a message ready.", "https://wa.me/919876543210?text=Hi", phone="98765 43210", message="Hi")
def whatsapp_link(phone: str, message: str = ""):
    d = re.sub(r"\D", "", phone).lstrip("0")
    d = "91" + d if len(d) == 10 else d
    return f"https://wa.me/{d}" + (f"?text={urllib.parse.quote(message)}" if message else "")


@cap("A UPI payment link, which can be put in a QR code.", "upi://pay?pa=a%40upi", upi_id="a@upi", name="Asha", amount=100)
def upi_payment_link(upi_id: str, name: str, amount: float = 0, note: str = ""):
    if not re.fullmatch(r"[\w.-]+@[\w.-]+", upi_id):
        raise Bad("a UPI id looks like name@bank")
    d = {"pa": upi_id, "pn": name, "cu": "INR"} | ({"am": f"{amount:.2f}"} if amount else {}) | ({"tn": note} if note else {})
    return "upi://pay?" + urllib.parse.urlencode(d, quote_via=urllib.parse.quote)


@cap("Text for a wifi QR code, so guests join by scanning.", "WIFI:T:WPA;S:Home;P:abc;;", network="Home", password="abc")
def wifi_qr_text(network: str, password: str = "", hidden: bool = False):
    e = lambda s: re.sub(r'([\\;,:"])', r"\\\1", s)
    return f"WIFI:T:{'WPA' if password else 'nopass'};S:{e(network)};{'P:' + e(password) + ';' if password else ''}{'H:true;' if hidden else ''};"


@cap("A contact card (vCard) to save or put in a QR code.", "BEGIN:VCARD", name="Asha R", phone="9876543210", email="a@b.com")
def make_vcard(name: str, phone: str = "", email: str = "", company: str = "", website: str = ""):
    f = name.split()
    o = ["BEGIN:VCARD", "VERSION:3.0", f"FN:{name}", f"N:{f[-1] if len(f) > 1 else ''};{' '.join(f[:-1]) or name};;;"]
    o += [f"{k}:{v}" for k, v in (("ORG", company), ("TEL;TYPE=CELL", phone), ("EMAIL", email), ("URL", website)) if v]
    return "\n".join(o + ["END:VCARD"])


@cap("A calendar event file (.ics) that any calendar can import.", "BEGIN:VEVENT", title="Exam", start="2026-02-14 09:00", hours=3)
def make_calendar_event(title: str, start: str, hours: float = 1, place: str = "", notes: str = ""):
    import uuid
    from datetime import datetime, timedelta
    s = datetime.fromisoformat(start)
    f = "%Y%m%dT%H%M%S"
    e = lambda t: re.sub(r"([,;\\])", r"\\\1", t).replace("\n", "\\n")
    o = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Jan//EN", "BEGIN:VEVENT", f"UID:{uuid.uuid4()}", f"DTSTAMP:{datetime.now():{f}}", f"DTSTART:{s:{f}}", f"DTEND:{s + timedelta(hours=hours):{f}}", f"SUMMARY:{e(title)}"]
    o += [f"{k}:{e(v)}" for k, v in (("LOCATION", place), ("DESCRIPTION", notes)) if v]
    return "\r\n".join(o + ["END:VEVENT", "END:VCALENDAR"])


@cap("An 'add to Google Calendar' link.", "calendar.google.com", title="Exam", start="2026-02-14 09:00")
def google_calendar_link(title: str, start: str, hours: float = 1, place: str = ""):
    from datetime import datetime, timedelta
    s = datetime.fromisoformat(start)
    f = "%Y%m%dT%H%M%S"
    return "https://calendar.google.com/calendar/render?" + urllib.parse.urlencode({"action": "TEMPLATE", "text": title, "dates": f"{s:{f}}/{s + timedelta(hours=hours):{f}}", "location": place})


@cap("A search address with operators: exact phrase, one site, file type, words to leave out.", "site%3Agov.in", words="budget", site="gov.in", filetype="pdf")
def advanced_search_link(words: str, exact: str = "", site: str = "", filetype: str = "", without: str = "", after: str = ""):
    q = " ".join(x for x in (words, f'"{exact}"' if exact else "", f"site:{site}" if site else "", f"filetype:{filetype}" if filetype else "", " ".join(f"-{w}" for w in without.split()), f"after:{after}" if after else "") if x)
    return f"{q}\nhttps://www.google.com/search?q={urllib.parse.quote(q, '')}"


@cap("Whether a post fits each network's limit.", "X: 5 of 280", text="hello")
def post_length_check(text: str):
    n = len(re.sub(r"https?://\S+", "x" * 23, text))
    return "\n".join(f"{k}: {len(text) if k != 'X' else n} of {v}{'  TOO LONG' if (len(text) if k != 'X' else n) > v else ''}" for k, v in (("X", 280), ("Threads", 500), ("Bluesky", 300), ("Instagram caption", 2200), ("LinkedIn", 3000), ("YouTube title", 100), ("Reddit title", 300), ("SMS", 160)))


@cap("How strong a headline is: length, numbers, power and vague words.", "characters", headline="7 Ways to Learn Faster")
def headline_check(headline: str):
    w = headline.split()
    o = [f"{len(headline)} characters, {len(w)} words"]
    if len(headline) > 60:
        o.append("longer than 60, so search results cut it off")
    if re.search(r"\d", headline):
        o.append("has a number, which helps")
    if re.match(r"(how|why|what|when)\b", headline, re.I):
        o.append("starts with a question word, which helps")
    v = [x for x in w if x.lower().strip(".,!") in ("things", "stuff", "interesting", "amazing", "best", "ultimate", "thoughts")]
    if v:
        o.append(f"vague: {', '.join(v)} - say the specific thing")
    if headline.isupper() or headline.count("!") > 1:
        o.append("shouting puts people off")
    return "\n".join(o)


@cap("How often each phrase appears in page text, for spotting stuffing or gaps.", "desk lamp", text="desk lamp here. a desk lamp there. desk lamp", target="desk lamp")
def keyword_density(text: str, target: str = ""):
    w = re.findall(r"[a-z0-9']+", re.sub(r"<[^>]+>", " ", text).lower())
    from ..brain.toolselect import STOP
    c = Counter(" ".join(w[i:i + 2]) for i in range(len(w) - 1) if w[i] not in STOP and w[i + 1] not in STOP)
    o = [f"{k}: {n} ({n * 2 / max(1, len(w)):.1%})" for k, n in c.most_common(10)]
    if target:
        t = target.lower().split()
        n = sum(w[i:i + len(t)] == t for i in range(len(w)))
        o.insert(0, f"'{target}' appears {n} times ({n * len(t) / max(1, len(w)):.1%})" + (" - too often" if n * len(t) / max(1, len(w)) > .04 and len(w) > 100 else ""))
    return o


@cap("Links in a page that open unsafely, go nowhere, or say 'click here'.", "says only 'click here'", html="<a href='https://a.com'>click here</a>")
def audit_links(html: str):
    o = []
    for m in re.finditer(r"<a\b([^>]*)>(.*?)</a>", html, re.I | re.S):
        h = tag(m[1], r"href=[\"']([^\"']*)")
        t = re.sub(r"<[^>]+>", "", m[2]).strip()
        if not h or h == "#":
            o.append(f"'{t[:40]}' goes nowhere")
        if t.lower() in ("click here", "here", "read more", "link", "this"):
            o.append(f"{h[:60]} says only '{t}'")
        if not t and "aria-label" not in m[1] and "alt=" not in m[2]:
            o.append(f"{h[:60]} has no text for screen readers")
        if h.startswith("http://"):
            o.append(f"{h[:60]} is not https")
    return o or "all the links look fine"
