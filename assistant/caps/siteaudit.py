"""What a website gives away about itself. Ideas from web-check, Wappalyzer-like
fingerprinting, testssl and observatory tools. Only public answers are read;
nothing is attacked, guessed at or logged into."""
import html
import json
import re
import socket
import ssl
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urljoin, urlparse

from .core import Bad, cap, group, items, num
from .files import size
from .webcheck import attr, fetch, host, strip

group("website checks")
HAS = lambda g: len(str(g)) > 5
EX = "example.com"


def dns(name, kind):
    r = fetch(f"https://dns.google/resolve?name={name}&type={kind}&do=1")
    try:
        return r.json()
    except ValueError:
        raise Bad("the DNS service did not answer properly") from None


def root(h):
    p = host(h).split(".")
    return ".".join(p[-3 if re.search(r"\.(co|ac|gov|org|net|com)\.\w\w$", host(h)) else -2:])


@cap("Cookies a site sets before you agree to anything, and whether each is safe (Secure, HttpOnly, SameSite) and how long it lasts.", HAS, site="github.com")
def site_cookies(site: str):
    r = fetch(site)
    c = [x for y in [*r.history, r] for x in y.headers.get_list("set-cookie")]
    o = []
    for x in c:
        n = x.split("=")[0]
        m = [w for w, k in (("not Secure", "secure"), ("scripts can read it", "httponly"), ("no SameSite", "samesite")) if k not in x.lower()]
        a = re.search(r"(?i)max-age=(\d+)", x)
        o.append(f"{n[:40]}: " + (", ".join(m) or "well set") + (f"; lasts {int(a[1]) / 86400:.0f} days" if a else ""))
    return "\n".join(o) or "it sets no cookies on the first visit"


TRACK = {"google-analytics.com": "Google Analytics", "googletagmanager.com": "Google Tag Manager", "doubleclick.net": "Google ads", "googlesyndication.com": "Google ads", "connect.facebook.net": "Facebook pixel", "hotjar.com": "Hotjar (records visits)",
         "clarity.ms": "Microsoft Clarity (records visits)", "segment.com": "Segment", "mixpanel.com": "Mixpanel", "amplitude.com": "Amplitude", "fullstory.com": "FullStory (records visits)", "tiktok.com": "TikTok pixel", "snap.licdn.com": "LinkedIn", "static.ads-twitter.com": "X ads",
         "criteo": "Criteo ads", "taboola": "Taboola ads", "outbrain": "Outbrain ads", "adnxs": "Xandr ads", "amazon-adsystem": "Amazon ads", "scorecardresearch": "Comscore", "quantserve": "Quantcast", "newrelic": "New Relic", "sentry": "Sentry (errors)", "intercom": "Intercom", "hubspot": "HubSpot", "plausible.io": "Plausible (private)", "posthog": "PostHog", "umami": "Umami (private)"}


@cap("Trackers and outside companies a web page loads: analytics, adverts, session recorders, fonts and more.", HAS, site=EX)
def site_trackers(site: str):
    r = fetch(site)
    me = root(str(r.url))
    hs = Counter(urlparse(urljoin(str(r.url), html.unescape(u))).hostname or "" for u in re.findall(r"(?i)<(?:script|img|iframe|link)[^>]+?(?:src|href)\s*=\s*[\"']([^\"']+)", r.text))
    t = {n for k, n in TRACK.items() if k in r.text.lower()}
    o = [h for h in hs if h and root(h) != me]
    return ("trackers: " + (", ".join(sorted(t)) or "none seen in the page itself")) + (f"\noutside servers ({len(o)}): " + ", ".join(sorted(o)[:40]) if o else "\nit loads nothing from other companies")


@cap("Is a domain signed with DNSSEC, so its addresses cannot be forged?", "DNSSEC", domain="cloudflare.com")
def site_dnssec(domain: str):
    d = root(domain)
    a, k = dns(d, "A"), dns(d, "DS")
    return f"{d}: DNSSEC is " + ("on and checked" if a.get("AD") else "set up but NOT passing" if k.get("Answer") else "off")


@cap("Which companies may issue certificates for a domain (CAA records).", HAS, domain="google.com")
def site_certificate_rules(domain: str):
    r = [x["data"] for x in dns(root(domain), "CAA").get("Answer", []) if x["type"] == 257]
    return "\n".join(r) or "any company may issue a certificate for it; adding a CAA record would limit that"


@cap("How to report a security problem to a site (its security.txt).", HAS, site="github.com")
def site_security_contact(site: str):
    for p in ("/.well-known/security.txt", "/security.txt"):
        r = fetch(f"https://{host(site)}{p}")
        if r.status_code == 200 and "contact:" in r.text.lower() and "<html" not in r.text[:300].lower():
            return "\n".join(x for x in r.text.splitlines() if x.strip() and not x.startswith("#") and ":" in x)[:1500]
    return "it has no security.txt; look for a contact page instead"


@cap("Other names under a domain that are public in certificate logs, such as mail, shop or dev. Use it to find forgotten sites of your own.", None, domain=EX)
def site_subdomains(domain: str):
    r = fetch(f"https://crt.sh/?q=%25.{root(domain)}&output=json")
    try:
        s = {n.strip().lower().lstrip("*.") for x in r.json() for n in x["name_value"].splitlines()}
    except ValueError:
        raise Bad("the certificate log is busy just now; try again in a few minutes") from None
    return f"{len(s)} names\n" + "\n".join(sorted(s)[:150])


@cap("Where a site is hosted: address, company, city and country.", HAS, site=EX)
def site_hosting(site: str):
    h = host(site)
    try:
        ip = socket.gethostbyname(h)
    except OSError:
        raise Bad(f"{h} has no address") from None
    j = fetch(f"https://ipwho.is/{ip}").json()
    try:
        rv = socket.gethostbyaddr(ip)[0]
    except OSError:
        rv = "none"
    return {"address": ip, "company": (j.get("connection") or {}).get("org") or "?", "network": (j.get("connection") or {}).get("isp") or "?", "place": ", ".join(x for x in (j.get("city"), j.get("region"), j.get("country")) if x) or "?", "reverse name": rv}


@cap("How a site looked in the past: first and last copy in the Wayback Machine, copies by year, and links to open them.", None, site=EX)
def site_past(site: str):
    r = fetch(f"https://web.archive.org/cdx/search/cdx?url={host(site)}&output=json&fl=timestamp&collapse=timestamp:6&limit=2000")
    try:
        t = [x[0] for x in r.json()[1:]]
    except ValueError:
        raise Bad("the Wayback Machine is busy just now") from None
    if not t:
        return "no copies were kept"
    y = Counter(x[:4] for x in t)
    return f"first {t[0][:4]}-{t[0][4:6]}, last {t[-1][:4]}-{t[-1][4:6]}\n" + "\n".join(f"{k}: https://web.archive.org/web/{k}0701/{host(site)}" for k in sorted(y))


@cap("Is a site on well-known block lists for adverts, malware or adult content? Asks several filtering DNS services.", HAS, site=EX)
def site_blocked_by(site: str):
    h = host(site)
    S = {"Cloudflare malware filter": "https://security.cloudflare-dns.com/dns-query", "Cloudflare family filter": "https://family.cloudflare-dns.com/dns-query", "AdGuard": "https://dns.adguard-dns.com/resolve", "AdGuard family": "https://family.adguard-dns.com/resolve"}

    def go(x):
        try:
            j = fetch(f"{x[1]}?name={h}&type=A", accept="application/dns-json").json()
            a = [y["data"] for y in j.get("Answer", []) if y["type"] == 1]
            return x[0], "BLOCKED" if (not a and j.get("Status") in (3, 5)) or "0.0.0.0" in a or a == [] else "allowed"
        except (Bad, ValueError):
            return x[0], "did not answer"
    with ThreadPoolExecutor(4) as ex:
        return "\n".join(f"{n}: {v}" for n, v in ex.map(go, S.items()))


@cap("Which TLS versions a site accepts. Old ones (1.0, 1.1) are unsafe.", "TLS", site=EX)
def site_tls(site: str):
    import warnings
    h, o = host(site), []
    for n, v in (("TLS 1.0", ssl.TLSVersion.TLSv1), ("TLS 1.1", ssl.TLSVersion.TLSv1_1), ("TLS 1.2", ssl.TLSVersion.TLSv1_2), ("TLS 1.3", ssl.TLSVersion.TLSv1_3)):
        c = ssl.create_default_context()
        c.check_hostname, c.verify_mode = False, ssl.CERT_NONE
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            c.minimum_version = c.maximum_version = v
        try:
            c.set_ciphers("DEFAULT:@SECLEVEL=0")
            with socket.create_connection((h, 443), 6) as s, c.wrap_socket(s, server_hostname=h) as t:
                o.append(f"{n}: yes ({t.cipher()[0]})" + ("  <- turn this off" if n[-1] in "01" else ""))
        except (OSError, ssl.SSLError):
            o.append(f"{n}: no")
    return "\n".join(o)


@cap("Insecure parts on a secure page: pictures, scripts and links still loaded over plain http.", HAS, site=EX)
def site_insecure_parts(site: str):
    r = fetch(site)
    b = re.findall(r"(?i)<(script|img|iframe|link|audio|video|source|form)\b[^>]*?(?:src|href|action)\s*=\s*[\"'](http://[^\"']+)", r.text)
    return "\n".join(f"{t}: {u[:140]}" for t, u in b[:40]) or f"nothing on {r.url} is loaded insecurely"


@cap("How heavy a page is and roughly how much CO2 one visit makes, with the heaviest files.", "per visit", site=EX)
def site_weight(site: str):
    r = fetch(site)
    u = {urljoin(str(r.url), html.unescape(x)) for x in re.findall(r"(?i)<(?:script|img|source)[^>]+?src\s*=\s*[\"']([^\"']+)", r.text) + [attr(t, "href") or "" for t in re.findall(r"(?i)<link[^>]+stylesheet[^>]*>", r.text)] if x and not x.startswith("data:")}

    def go(x):
        try:
            return len(fetch(x).content), x
        except Bad:
            return 0, x
    with ThreadPoolExecutor(12) as ex:
        g = sorted(ex.map(go, list(u)[:120]), reverse=True)
    t = len(r.content) + sum(x[0] for x in g)
    return f"{size(t)} per visit in {len(g) + 1} files, about {t / 1073741824 * .15 * 442:.2f} g of CO2 (rough)\n" + "\n".join(f"{size(n):>9}  {x[:110]}" for n, x in g[:12])


@cap("The fonts and colours a website uses, to copy its look or check your own brand.", HAS, site=EX)
def site_look(site: str):
    r = fetch(site)
    css = r.text
    for t in re.findall(r"(?i)<link[^>]+stylesheet[^>]*>", r.text)[:12]:
        try:
            css += fetch(urljoin(str(r.url), html.unescape(attr(t, "href") or ""))).text
        except Bad:
            pass
    c = Counter(x.lower() for x in re.findall(r"#(?:[0-9a-fA-F]{6}|[0-9a-fA-F]{3})\b", css))
    f = Counter(x.split(",")[0].strip(" '\"") for x in re.findall(r"(?i)font-family\s*:\s*([^;}\"]+)", css))
    v = dict(re.findall(r"(--[\w-]*(?:color|colour|primary|accent|bg|background)[\w-]*)\s*:\s*([^;}]+)", css))
    return "colours: " + (", ".join(f"{k} ({n})" for k, n in c.most_common(12)) or "none found") + "\nfonts: " + (", ".join(k for k, _n in f.most_common(8) if k and "var(" not in k) or "none found") + ("\nnamed: " + "; ".join(f"{k} {x.strip()[:30]}" for k, x in list(v.items())[:15]) if v else "")


@cap("Files a site should never show the public (.env, .git, backups, phpinfo). Only for a site you own: it asks for each address once.", None, site=EX, i_own_it=True)
def site_exposed_files(site: str, i_own_it: bool = False):
    if not i_own_it:
        raise Bad("run this only on a site that is yours; say so with i_own_it=true")
    b = f"https://{host(site)}"
    sig = {"/.env": r"(?m)^[A-Z_]+=", "/.git/config": r"\[core\]", "/.git/HEAD": r"^ref:", "/phpinfo.php": "PHP Version", "/backup.zip": "^PK", "/backup.sql": "(?i)create table", "/.DS_Store": "Bud1", "/config.json": r"^\s*\{", "/wp-config.php.bak": "DB_NAME", "/server-status": "Apache Server Status", "/.vscode/settings.json": r"^\s*\{", "/package.json": r'"dependencies"', "/docker-compose.yml": "services:"}
    o = []
    for p, s in sig.items():
        try:
            r = fetch(b + p, follow=False)
        except Bad:
            continue
        if r.status_code == 200 and re.search(s, r.text[:3000]):
            o.append(f"SHOWN TO EVERYONE: {b}{p}")
    return "\n".join(o) or f"none of {len(sig)} usual mistakes is open on {host(site)}"


@cap("One full check-up of a website: certificate, speed, safety headers, cookies, trackers, DNSSEC, hosting, search and sharing tags, with what to fix first.", "fix", site=EX)
def site_full_report(site: str):
    from . import webcheck as w
    jobs = {"certificate": lambda: w.certificate_check(site).splitlines()[0], "safety headers": lambda: str(w.security_headers_live(site))[:600], "cookies": lambda: site_cookies(site), "trackers": lambda: site_trackers(site), "DNSSEC": lambda: site_dnssec(site),
            "old TLS": lambda: "; ".join(x for x in site_tls(site).splitlines() if "turn this off" in x) or "none accepted", "insecure parts": lambda: site_insecure_parts(site), "hosting": lambda: ", ".join(f"{k} {v}" for k, v in site_hosting(site).items()), "sharing": lambda: str(w.share_preview(site))[:400]}

    def go(k):
        try:
            return k, jobs[k]()
        except Exception as e:
            return k, f"could not check: {e}"
    with ThreadPoolExecutor(5) as ex:
        r = dict(ex.map(go, jobs))
    f = []
    if "NOT trusted" in r["certificate"]:
        f.append("the certificate")
    if "turn this off" in r["old TLS"]:
        f.append("turn off TLS 1.0 and 1.1")
    if "http://" in r["insecure parts"]:
        f.append("load everything over https")
    if "not Secure" in r["cookies"]:
        f.append("mark cookies Secure")
    if "missing" in r["safety headers"].lower():
        f.append("add the missing safety headers")
    return "fix first: " + ("; ".join(f) or "nothing urgent") + "\n\n" + "\n\n".join(f"{k.upper()}\n{v}" for k, v in r.items())
