"""Checks on a live website: one address in, a plain answer out."""
import json
import re
import socket
import ssl
import time
from urllib.parse import urljoin, urlparse

from .core import Bad, cap, group, items
from .files import size

group("website checks")
EX = "https://example.com"
HAS = lambda g: len(str(g)) > 5


def fetch(url, method="GET", follow=True, **h):
    import httpx
    u = url.strip() if re.match(r"https?://", url.strip()) else "https://" + url.strip()
    try:
        from ..desktop.net import request
        return request(method, u, follow_redirects=follow, timeout=15, headers={"User-Agent": "Mozilla/5.0 (compatible; Jan-desktop-assistant/1.0)", **h})
    except (httpx.HTTPError, httpx.InvalidURL) as e:
        raise Bad(f"{urlparse(u).netloc or u} could not be opened ({type(e).__name__})") from None


def host(url):
    return urlparse(url if "://" in url else "https://" + url).hostname or url


def strip(h):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"(?is)<(script|style|noscript|svg)\b.*?</\1>", " ", h))).strip()


def attr(tag, a):
    m = re.search(rf"\b{a}\s*=\s*(?:\"([^\"]*)\"|'([^']*)'|([^\s>]+))", tag, re.I)
    return next((x for x in m.groups() if x is not None), "") if m else None


@cap("When a site's HTTPS certificate ends, who issued it and which names it covers.", "days left", site="example.com")
def certificate_check(site: str):
    import certifi
    h = host(site)
    try:
        with socket.create_connection((h, 443), 8) as s, ssl.create_default_context(cafile=certifi.where()).wrap_socket(s, server_hostname=h) as t:
            c, v = t.getpeercert(), t.version()
    except ssl.SSLCertVerificationError as e:
        return f"NOT trusted: {e.verify_message}"
    except OSError as e:
        raise Bad(f"{h} did not answer on HTTPS ({type(e).__name__})") from None
    d = int((ssl.cert_time_to_seconds(c["notAfter"]) - time.time()) / 86400)
    return f"{d} days left, ends {c['notAfter']}\nissued by {dict(x[0] for x in c['issuer']).get('organizationName')}\ncovers {', '.join(x[1] for x in c.get('subjectAltName', ())[:8])}\n{v}"


@cap("When a domain was registered, when it expires and with whom (RDAP).", "expir", domain="example.com")
def domain_expiry(domain: str):
    d = ".".join(host(domain).split(".")[-3 if re.search(r"\.(co|ac|gov|org|net)\.\w\w$", host(domain)) else -2:])
    r = fetch(f"https://rdap.org/domain/{d}")
    if r.status_code == 404:
        return f"{d} is not registered, or its registry does not share details"
    if r.status_code != 200:
        raise Bad(f"the registry answered {r.status_code}")
    j = r.json()
    e = {x["eventAction"]: x["eventDate"][:10] for x in j.get("events", [])}
    g = next((v[3] for n in j.get("entities", []) if "registrar" in n.get("roles", []) for v in n.get("vcardArray", [0, []])[1] if v[0] == "fn"), "unknown")
    return f"{d}: registered {e.get('registration', '?')}, expires {e.get('expiration', '?')}\nregistrar: {g}\nstatus: {', '.join(j.get('status', []))}"


@cap("Is a domain name free? Checks several endings.", "taken", name="google", endings="com, org")
def domain_free(name: str, endings: str = "com, in, dev, app, io, org"):
    n = re.sub(r"[^a-z0-9-]", "", name.lower().split(".")[0])
    if not n:
        raise Bad("give a name")
    o = []
    for e in items(endings)[:10]:
        r = fetch(f"https://rdap.org/domain/{n}.{e.strip('. ')}")
        o.append(f"{n}.{e.strip('. ')}: " + {200: "taken", 404: "looks free"}.get(r.status_code, "could not tell"))
    return "\n".join(o) + "\nConfirm with a registrar before you count on it."


@cap("How fast a page answers, step by step, how big it is and what makes it heavy.", "first byte", url=EX)
def page_speed(url: str):
    t = time.perf_counter()
    r = fetch(url)
    full = time.perf_counter() - t
    h = r.text
    k = {n: len(re.findall(p, h, re.I)) for n, p in (("scripts", r"<script[^>]+src="), ("style sheets", r"<link[^>]+stylesheet"), ("pictures", r"<img\b"), ("frames", r"<iframe"))}
    o = [f"first byte {r.elapsed.total_seconds():.2f} s, page {full:.2f} s, {size(len(r.content))}" + (f" ({r.headers['content-encoding']})" if "content-encoding" in r.headers else ""), ", ".join(f"{v} {n}" for n, v in k.items())]
    b = sum(not re.search(r"async|defer|type=.module", x, re.I) for x in re.findall(r"<script[^>]+src=[^>]*>", h.split("</head>")[0], re.I))
    o += [f"{b} scripts in the head hold up the page: add defer"] * (b > 0) + ["text is not compressed: turn on gzip or brotli"] * ("content-encoding" not in r.headers and len(r.content) > 5000)
    z = sum(attr(x, "loading") is None for x in re.findall(r"<img\b[^>]*>", h, re.I)[3:])
    return "\n".join(o + [f"{z} pictures lower down could use loading=lazy"] * (z > 0) + ["The page only; pictures and scripts are not downloaded."])


@cap("Accessibility problems in a live page: missing alt text, labels, language, headings, empty links.", HAS, url=EX)
def accessibility_check(url: str):
    return access(fetch(url).text)


def access(h):
    o = []
    im = [x for x in re.findall(r"<img\b[^>]*>", h, re.I) if attr(x, "alt") is None]
    o += [f"{len(im)} pictures have no alt text, first: {im[0][:90]}"] if im else []
    ids = set(re.findall(r"<label[^>]+for=[\"']?([^\"'\s>]+)", h, re.I))
    wrap = " ".join(re.findall(r"(?is)<label\b.*?</label>", h))
    f = [x for x in re.findall(r"<(?:input|select|textarea)\b[^>]*>", h, re.I) if (attr(x, "type") or "").lower() not in ("hidden", "submit", "button", "image", "reset") and attr(x, "id") not in ids and not attr(x, "aria-label") and not attr(x, "aria-labelledby") and x not in wrap]
    o += [f"{len(f)} form fields have no label, first: {f[0][:90]}"] if f else []
    e = [a for a in re.findall(r"(?is)<(?:a|button)\b.*?</(?:a|button)>", h) if not re.sub(r"<[^>]+>", "", a).strip() and not re.search(r"aria-label|alt=[\"'][^\"']|title=", a)]
    o += [f"{len(e)} links or buttons have no words, first: {e[0][:90]}"] if e else []
    o += ["no language on <html>"] if not re.search(r"<html[^>]+lang=", h, re.I) else []
    n = [int(x) for x in re.findall(r"<h([1-6])\b", h, re.I)]
    o += ["no h1 heading"] if 1 not in n else []
    j = next((f"heading jumps from h{a} to h{b}" for a, b in zip(n, n[1:]) if b > a + 1), "")
    o += [j] if j else []
    o += ["zoom is blocked for phone users"] if re.search(r"user-scalable\s*=\s*no|maximum-scale\s*=\s*1(?!\d)", h, re.I) else []
    o += ["no <main> landmark"] if not re.search(r"<main\b|role=[\"']main", h, re.I) else []
    v = [x for x in re.findall(r"tabindex=[\"']?(\d+)", h) if int(x) > 0]
    o += [f"{len(v)} elements force their own tab order"] if v else []
    return "\n".join("- " + x for x in o) or "none of the problems I can see from the code; colours and keyboard use need a look by a person"


@cap("Check the search basics of a live page: title, description, headings, sharing picture.", HAS, url=EX)
def seo_check_live(url: str):
    from .web_seo import seo_audit
    r = seo_audit(fetch(url).text)
    return "\n".join("- " + x for x in r) if isinstance(r, list) else r


@cap("Links on a page that are broken. Checks up to 60.", HAS, url=EX)
def broken_links(url: str, limit: int = 40):
    from concurrent.futures import ThreadPoolExecutor
    r = fetch(url)
    L = list(dict.fromkeys(urljoin(str(r.url), a).split("#")[0] for a in re.findall(r"<a\b[^>]+href=[\"']([^\"'#][^\"']*)", r.text, re.I)))
    L = [x for x in L if x.startswith("http")][:max(1, min(limit, 60))]

    def go(u):
        try:
            c = fetch(u, "HEAD").status_code
            c = fetch(u).status_code if c in (400, 403, 404, 405, 501) else c
            return u, c
        except Bad as e:
            return u, str(e)
    with ThreadPoolExecutor(8) as ex:
        g = list(ex.map(go, L))
    b = [f"{c}  {u}" for u, c in g if c not in (401, 403, 429, 999) and (isinstance(c, str) or c >= 400)]
    return f"{len(L)} links checked, {len(b)} broken" + "".join("\n" + x for x in b)


@cap("The path an address takes through redirects, with each step's code.", "200", url="http://example.com")
def redirect_path(url: str):
    r = fetch(url)
    return "\n".join(f"{x.status_code}  {x.url}" for x in [*r.history, r]) + (f"\n{len(r.history)} redirects; more than one slows visitors" if len(r.history) > 1 else "")


@cap("Security headers a live site sends, and which are missing.", HAS, url=EX)
def security_headers_live(url: str):
    h = {k.lower(): v for k, v in fetch(url).headers.items()}
    W = {"strict-transport-security": "forces HTTPS", "content-security-policy": "limits what scripts may run", "x-content-type-options": "stops file type guessing", "referrer-policy": "hides full addresses from other sites", "permissions-policy": "limits camera, microphone and so on"}
    o = [f"{'has    ' if k in h else 'MISSING'} {k}: {w}" for k, w in W.items()]
    if "x-frame-options" not in h and "frame-ancestors" not in h.get("content-security-policy", ""):
        o.append("MISSING x-frame-options or frame-ancestors: other sites can put this one in a frame")
    return "\n".join(o + [f"tells visitors its software: {k}: {h[k]}" for k in ("server", "x-powered-by") if re.search(r"\d", h.get(k, ""))])


@cap("What a website is built with: framework, host, analytics, from its code and headers.", HAS, url=EX)
def site_technology(url: str):
    r = fetch(url)
    s = r.text + " " + " ".join(f"{k}:{v}" for k, v in r.headers.items())
    T = {"WordPress": r"wp-content|wp-includes", "Next.js": r"/_next/|__NEXT_DATA__", "Nuxt": r"/_nuxt/", "React": r"react(?:-dom)?[.@-]|data-reactroot", "Vue": r"data-v-[0-9a-f]{8}|vue(?:\.min)?\.js", "Angular": r"ng-version", "Svelte": r"svelte-|_app/immutable", "Astro": r"astro-island|/_astro/", "Shopify": r"cdn\.shopify", "Wix": r"wixstatic", "Squarespace": r"squarespace", "Webflow": r"webflow", "Tailwind": r"tailwind|class=\"[^\"]*\b(?:px-\d|flex|mt-\d)[^\"]*\bmd:", "Bootstrap": r"bootstrap(?:\.min)?\.", "jQuery": r"jquery", "Google Analytics": r"googletagmanager|google-analytics", "Plausible": r"plausible\.io", "Cloudflare": r"cf-ray|cloudflare", "Vercel": r"x-vercel", "Netlify": r"netlify", "GitHub Pages": r"server:GitHub\.com", "nginx": r"server:nginx", "Apache": r"server:Apache", "Hugging Face": r"huggingface|x-proxied-host"}
    f = [k for k, p in T.items() if re.search(p, s, re.I)]
    g = re.search(r"<meta[^>]+name=[\"']generator[\"'][^>]+content=[\"']([^\"']+)", r.text, re.I)
    return ", ".join(f + ([g[1]] if g else [])) or "nothing I recognise"


@cap("Does a site let search engines and AI crawlers in? Reads robots.txt and page tags.", HAS, url=EX)
def crawler_access(url: str):
    from urllib.robotparser import RobotFileParser
    r = fetch(url)
    b = f"{r.url.scheme}://{r.url.host}"
    t = fetch(b + "/robots.txt")
    p = RobotFileParser()
    p.parse(t.text.splitlines() if t.status_code == 200 and "<html" not in t.text[:200].lower() else [])
    o = [f"{a}: {'allowed' if p.can_fetch(a, str(r.url)) else 'blocked'}" for a in ("Googlebot", "Bingbot", "GPTBot", "ClaudeBot", "PerplexityBot", "CCBot")]
    if re.search(r"<meta[^>]+robots[^>]+noindex", r.text, re.I) or "noindex" in r.headers.get("x-robots-tag", ""):
        o.append("the page itself says noindex, so it stays out of search")
    return "\n".join(o)


@cap("Read a sitemap: how many pages, the newest, and any that look wrong.", None, url="https://www.python.org/sitemap.xml")
def sitemap_check(url: str):
    u = url if url.endswith(".xml") else url.rstrip("/") + "/sitemap.xml"
    r = fetch(u)
    L = re.findall(r"<loc>\s*(.*?)\s*</loc>", r.text)
    if not L and not url.endswith(".xml"):              # many sites name it in robots.txt instead
        named = re.findall(r"(?im)^sitemap:\s*(\S+)", fetch(f"https://{host(url)}/robots.txt").text)
        if named:
            u = named[0]
            r = fetch(u)
            L = re.findall(r"<loc>\s*(.*?)\s*</loc>", r.text)
    if r.status_code != 200 or not L:
        raise Bad(f"there is no sitemap at {u} and robots.txt names none")
    d = sorted(re.findall(r"<lastmod>\s*(\S+?)\s*</lastmod>", r.text))
    b = [x for x in L if host(x) != host(u)]
    return f"{len(L)} {'sitemaps' if '<sitemapindex' in r.text else 'pages'}" + (f", newest {d[-1][:10]}" if d else ", no dates") + (f"\n{len(b)} point at another site, first {b[0]}" if b else "") + (f"\n{len(L) - len(set(L))} repeated" if len(set(L)) < len(L) else "")


@cap("How a link will look when shared: title, text and picture found on the page.", HAS, url=EX)
def share_preview(url: str):
    r = fetch(url)
    m = {}
    for x in re.findall(r"<meta\b[^>]*>", r.text, re.I):
        k = attr(x, "property") or attr(x, "name")
        if k:
            m.setdefault(k.lower(), attr(x, "content") or "")
    t = m.get("og:title") or m.get("twitter:title") or (re.search(r"(?is)<title[^>]*>(.*?)</title>", r.text) or [0, ""])[1]
    p = m.get("og:image") or m.get("twitter:image")
    o = f"title: {t.strip() or 'none'}\ntext: {m.get('og:description') or m.get('description') or 'none'}\npicture: {p or 'none, so the link looks bare'}"
    if p:
        c = fetch(urljoin(str(r.url), p), "HEAD")
        o += "" if c.status_code < 400 else f"\nthe picture does not load ({c.status_code})"
    return o


@cap("Is a website down for everyone or only here? Tries it, then its name and port.", "is up", site="example.com")
def is_site_down(site: str):
    h = host(site)
    try:
        r = fetch(site)
        return f"{h} is up: answered {r.status_code} in {r.elapsed.total_seconds():.1f} s" if r.status_code < 500 else f"{h} answers but is broken: error {r.status_code}, so it is their server, not you"
    except Bad:
        pass
    try:
        fetch("https://example.com", "HEAD")
    except Bad:
        return "nothing opens from here, so it is your internet"
    try:
        socket.getaddrinfo(h, 443)
    except OSError:
        return f"{h} has no address: the name is wrong, expired or its DNS is down"
    return f"{h} has an address but does not answer, while other sites do: it is down, or it blocks you"


@cap("Has text on a page changed or does it have certain words? Good for stock and results pages.", "found", url=EX, words="domain")
def page_has_words(url: str, words: str):
    t = strip(fetch(url).text)
    i = t.lower().find(words.lower())
    return f"found: …{t[max(0, i - 80):i + 120]}…" if i >= 0 else "not on the page (text added by scripts is not seen)"


@cap("Contact details a site publishes: email addresses, phone numbers and social pages.", HAS, url=EX)
def site_contacts(url: str):
    h = fetch(url).text
    e = sorted({x.lower() for x in re.findall(r"[\w.+-]+@[\w-]+\.[\w.]{2,}", h) if not re.search(r"\.(png|jpg|webp|svg)$|sentry|example\.", x)})
    p = sorted(set(re.findall(r"tel:([+\d() -]{7,})", h)))
    s = sorted(set(re.findall(r"https?://(?:www\.)?(?:twitter|x|instagram|facebook|linkedin|youtube|github|t)\.(?:com|me)/[\w@./-]+", h)))
    return "\n".join([f"email: {x}" for x in e[:10]] + [f"phone: {x}" for x in p[:10]] + s[:15]) or "none are published on that page"


@cap("Email set-up of a domain: who handles its mail, SPF, DMARC, so mail does not go to spam.", "SPF", domain="google.com")
def email_setup_check(domain: str):
    d = host(domain).removeprefix("www.")

    def dns(n, t):
        r = fetch(f"https://dns.google/resolve?name={n}&type={t}")
        return [x["data"].strip('"') for x in r.json().get("Answer", [])] if r.status_code == 200 else []
    mx, s, m = dns(d, "MX"), [x for x in dns(d, "TXT") if "v=spf1" in x], [x for x in dns("_dmarc." + d, "TXT") if "DMARC1" in x]
    return "\n".join([f"mail goes to: {', '.join(mx[:4]) or 'nowhere, it cannot receive mail'}", f"SPF: {s[0][:150] if s else 'MISSING; others can pretend to send from it'}" + (" (more than one SPF record, which breaks it)" if len(s) > 1 else ""), f"DMARC: {m[0][:120] if m else 'MISSING; add one starting with p=none'}"])


@cap("Compare two pages by size, speed, words, headings and links.", "words", first=EX, second="https://example.org")
def compare_pages(first: str, second: str):
    def f(u):
        t = time.perf_counter()
        r = fetch(u)
        return [host(u)[:24], f"{time.perf_counter() - t:.2f} s", size(len(r.content)), len(strip(r.text).split()), len(re.findall(r"<h[1-6]\b", r.text, re.I)), len(re.findall(r"<a\b", r.text, re.I)), "yes" if "ld+json" in r.text else "no"]
    return "\n".join(f"{n:<16}{str(a):<26}{b}" for n, a, b in zip(("site", "time", "size", "words", "headings", "links", "structured data"), f(first), f(second)))


@cap("Structured data (JSON-LD) on a page and whether it is valid.", HAS, url=EX)
def structured_data_check(url: str):
    o = []
    for x in re.findall(r"(?is)<script[^>]+ld\+json[^>]*>(.*?)</script>", fetch(url).text):
        try:
            d = json.loads(x)
        except ValueError as e:
            o.append(f"BROKEN: {e}")
            continue
        for y in d if isinstance(d, list) else d.get("@graph", [d]):
            o.append(f"{y.get('@type')}: {', '.join(k for k in y if not k.startswith('@'))[:160]}")
    return "\n".join(o) or "none; add some so search engines know what the page is about"
