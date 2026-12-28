"""More of the web: searching, watching pages, downloading, APIs."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import urllib.parse
from pathlib import Path

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _text(html: str) -> str:
    html = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?i)<(br|/p|/div|/li|/h[1-6]|/tr)[^>]*>", "\n", html)
    import html as _h
    t = _h.unescape(re.sub(r"(?s)<[^>]+>", " ", html))
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", re.sub(r"[ \t\xa0]+", " ", t)).strip()


def register_web2(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    def S(n: str) -> Path:
        d = Path(str(cfg.get("paths.logs"))).parent / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / n

    @reg.tool("watch_page",
              "Remember a page as it is now, and tell you what changed next time you ask. "
              "For a price, a release note, an exam timetable.",
              _obj({"url": STR, "name": STR, "forget": BOOL}, ["url"]), Tier.SAFE)
    async def watch_page(url: str, name: str = "", forget: bool = False) -> ToolResult:
        import httpx
        if not url.startswith("http"):
            url = "https://" + url
        key = name.strip() or url
        p = S("watched_pages.json")
        if forget:
            _update(p, lambda cur: {k: v for k, v in (cur or {}).items()
                                    if k != key}, {})
            return ToolResult(True, f"no longer watching {key}.")
        try:
            async with _client(timeout=30.0, headers=UA,
                                         follow_redirects=True) as c:
                r = await c.get(url)
        except Exception as e:
            return ToolResult(False, f"could not fetch it: {e}")
        if r.status_code >= 400:
            return ToolResult(False, f"{url} answered HTTP {r.status_code}.")
        body = _text(r.text)
        # Only a digest and a short sample are stored, so watching a hundred
        # pages costs kilobytes rather than megabytes.
        digest = hashlib.blake2b(body.encode("utf-8", "replace"),
                                 digest_size=16).hexdigest()
        rows = _load(p, {}) or {}
        old = rows.get(key)
        import time as _t
        _update(p, lambda cur: {**(cur or {}), key: {
            "url": url, "digest": digest, "len": len(body),
            "checked": _t.strftime("%Y-%m-%d %H:%M")}}, {})
        if old is None:
            return ToolResult(True, f"now watching {key} ({len(body):,} characters). "
                                    f"Ask again to see what changed.")
        if old.get("digest") == digest:
            return ToolResult(True, f"{key} has not changed since "
                                    f"{old.get('checked', 'last time')}.")
        delta = len(body) - int(old.get("len", 0))
        return ToolResult(True, f"{key} HAS CHANGED since "
                                f"{old.get('checked', 'last time')}\n"
                                f"  {delta:+,} characters\n"
                                f"  read_page {url} to see what it says now.")

    @reg.tool("watched_pages", "Every page being watched for changes.",
              _obj({}), Tier.SAFE)
    def watched_pages() -> ToolResult:
        rows = _load(S("watched_pages.json"), {}) or {}
        if not rows:
            return ToolResult(True, "no pages are being watched.")
        return ToolResult(True, f"{len(rows)} page(s):\n" + "\n".join(
            f"  {k[:34]:<34} last checked {v.get('checked', '?')}"
            for k, v in sorted(rows.items())))

    @reg.tool("search_web",
              "Search the web and return the results as text, with the real links.",
              _obj({"query": STR, "limit": INT}, ["query"]), Tier.SAFE)
    async def search_web(query: str, limit: int = 8) -> ToolResult:
        import httpx
        try:
            async with _client(timeout=30.0, headers=UA,
                                         follow_redirects=True) as c:
                r = await c.post("https://html.duckduckgo.com/html/",
                                 data={"q": query})
        except Exception as e:
            return ToolResult(False, f"the search failed: {e}")
        if r.status_code in (202, 403, 429):
            # 202 here is a challenge, not an answer: the engine has decided
            # the request looks automated. Getting past that means pretending
            # to be a browser, which is not something to do.
            return ToolResult(False,
                              f"the search engine is challenging automated "
                              f"requests (HTTP {r.status_code}). Open the "
                              f"search instead:\n  https://duckduckgo.com/?q="
                              + urllib.parse.quote(query)
                              + "\nor use read_page on a known source.")
        if r.status_code != 200:
            return ToolResult(False, f"the search engine answered "
                                     f"HTTP {r.status_code}.")
        rows = []
        for m in re.finditer(
                r'(?is)<a[^>]+class="result__a"[^>]*href="([^"]+)"[^>]*>(.*?)</a>',
                r.text):
            href, title = m.group(1), _text(m.group(2)).strip()
            # DuckDuckGo wraps the real URL in a redirect.
            if "/l/?uddg=" in href:
                q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
                href = (q.get("uddg") or [href])[0]
            if href.startswith("http") and title:
                rows.append((title, href))
        if not rows:
            return ToolResult(False, f"no results for {query!r}.")
        n = max(1, min(int(limit), 25))
        return ToolResult(True, f"{len(rows)} result(s) for {query!r}:\n"
                          + "\n".join(f"  {t[:88]}\n      {u}"
                                      for t, u in rows[:n]))

    @reg.tool("download_file",
              "Download a file, checking it arrived whole. Streams to disk, so the size "
              "does not matter.",
              _obj({"url": STR, "to": STR}, ["url"]), Tier.WRITE)
    async def download_file(url: str, to: str = "") -> ToolResult:
        import httpx
        if not url.startswith("http"):
            url = "https://" + url
        name = urllib.parse.unquote(Path(urllib.parse.urlparse(url).path).name) \
            or "download.bin"
        dest = Path(to) if to else Path.home() / "Downloads" / name
        if dest.is_dir():
            dest = dest / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            async with _client(timeout=None, headers=UA,
                                         follow_redirects=True) as c:
                async with c.stream("GET", url) as r:
                    if r.status_code >= 400:
                        return ToolResult(False, f"{url} answered "
                                                 f"HTTP {r.status_code}.")
                    expect = int(r.headers.get("content-length") or 0)
                    got = 0
                    with open(dest, "wb") as fh:
                        async for block in r.aiter_bytes(1 << 18):
                            fh.write(block)
                            got += len(block)
        except Exception as e:
            return ToolResult(False, f"the download failed: {e}")
        # A truncated download that is never checked is the bug that wasted a
        # day on the speech models, so it is checked here.
        if expect and got != expect:
            return ToolResult(False, f"INCOMPLETE: got {got:,} of {expect:,} "
                                     f"bytes. {dest} is not the whole file; "
                                     f"delete it and try again.")
        return ToolResult(True, f"{dest}  ({got / 1024**2:.1f} MB)"
                          + ("  -- size confirmed against the server"
                             if expect else "  (the server gave no size to check)"))

    @reg.tool("api_get",
              "Call a JSON API and show the result, optionally just one field by path.",
              _obj({"url": STR, "path_expr": STR, "headers": STR}, ["url"]),
              Tier.SAFE)
    async def api_get(url: str, path_expr: str = "", headers: str = "") -> ToolResult:
        import httpx
        hdrs = dict(UA)
        if headers:
            try:
                hdrs.update(json.loads(headers))
            except Exception:
                for pair in headers.split(";"):
                    if ":" in pair:
                        k, v = pair.split(":", 1)
                        hdrs[k.strip()] = v.strip()
        try:
            async with _client(timeout=30.0, headers=hdrs,
                                         follow_redirects=True) as c:
                r = await c.get(url if url.startswith("http") else "https://" + url)
        except Exception as e:
            return ToolResult(False, f"the request failed: {e}")
        try:
            data = r.json()
        except Exception:
            return ToolResult(r.status_code < 400,
                              f"HTTP {r.status_code}, not JSON:\n{r.text[:1200]}")
        if path_expr:
            cur = data
            for part in [x for x in path_expr.replace("[", ".")
                         .replace("]", "").split(".") if x]:
                try:
                    cur = cur[int(part)] if part.lstrip("-").isdigit() else cur[part]
                except (KeyError, IndexError, TypeError):
                    opts = list(cur)[:10] if isinstance(cur, dict) else type(cur).__name__
                    return ToolResult(False, f"{part!r} is not there. Found: {opts}")
            data = cur
        return ToolResult(r.status_code < 400,
                          f"HTTP {r.status_code}\n"
                          + json.dumps(data, indent=2, ensure_ascii=False)[:3000])

    @reg.tool("expand_url",
              "Where a shortened link actually goes, without opening it.",
              _obj({"url": STR}, ["url"]), Tier.SAFE)
    async def expand_url(url: str) -> ToolResult:
        import httpx
        if not url.startswith("http"):
            url = "https://" + url
        chain = []
        try:
            async with _client(timeout=25.0, headers=UA,
                                         follow_redirects=False) as c:
                cur = url
                for _ in range(10):
                    r = await c.get(cur)
                    chain.append((r.status_code, cur))
                    nxt = r.headers.get("location")
                    if not nxt or r.status_code < 300 or r.status_code >= 400:
                        break
                    cur = urllib.parse.urljoin(cur, nxt)
        except Exception as e:
            return ToolResult(False, f"could not follow it: {e}")
        final = chain[-1][1] if chain else url
        body = [f"{len(chain)} hop(s):"]
        body += [f"  {code}  {u[:100]}" for code, u in chain]
        body.append(f"\nends at: {final}")
        host = urllib.parse.urlparse(final).netloc
        if host and urllib.parse.urlparse(url).netloc != host:
            body.append(f"The final host is {host}, not what the link showed.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("page_metadata",
              "A page's title, description, and social preview -- what it would look like "
              "when shared.",
              _obj({"url": STR}, ["url"]), Tier.SAFE)
    async def page_metadata(url: str) -> ToolResult:
        import httpx
        if not url.startswith("http"):
            url = "https://" + url
        try:
            async with _client(timeout=25.0, headers=UA,
                                         follow_redirects=True) as c:
                r = await c.get(url)
        except Exception as e:
            return ToolResult(False, f"could not fetch it: {e}")
        if r.status_code >= 400:
            return ToolResult(False, f"{url} answered HTTP {r.status_code}.")
        html = r.text
        def meta(*names):
            for n in names:
                m = re.search(rf'(?is)<meta[^>]+(?:property|name)=["\']{n}["\']'
                              rf'[^>]+content=["\']([^"\']*)', html)
                if m:
                    return m.group(1).strip()
                m = re.search(rf'(?is)<meta[^>]+content=["\']([^"\']*)["\']'
                              rf'[^>]+(?:property|name)=["\']{n}["\']', html)
                if m:
                    return m.group(1).strip()
            return ""
        title = meta("og:title", "twitter:title")
        if not title:
            m = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
            title = re.sub(r"\s+", " ", m.group(1)).strip() if m else ""
        body = [f"  title:       {title[:110] or '(none)'}",
                f"  description: {(meta('og:description', 'description') or '(none)')[:160]}",
                f"  site:        {meta('og:site_name') or urllib.parse.urlparse(str(r.url)).netloc}",
                f"  type:        {meta('og:type') or '(unset)'}",
                f"  image:       {meta('og:image', 'twitter:image')[:110] or '(none)'}",
                f"  canonical:   {str(r.url)[:110]}"]
        return ToolResult(True, "\n".join(body))

    @reg.tool("check_my_site",
              "Check the owner's own site is up and answering properly, with timings.",
              _obj({"url": STR}), Tier.SAFE)
    async def check_my_site(url: str = "") -> ToolResult:
        import httpx
        import time as _t
        target = url or str(cfg.get("identity.site", "") or cfg.get("infra.site", ""))
        if not target:
            return ToolResult(False, "I don't know your site yet. Give the address, or set identity.site in config/config.yaml.")
        if not target.startswith("http"):
            target = "https://" + target
        rows = []
        ok_all = True
        for path in ("", "/"):
            u = target.rstrip("/") + path
            if path == "" and u.endswith("/"):
                continue
            try:
                t0 = _t.time()
                async with _client(timeout=25.0, headers=UA,
                                             follow_redirects=True) as c:
                    r = await c.get(u)
                ms = (_t.time() - t0) * 1000
                mark = "up " if r.status_code < 400 else "ERR"
                if r.status_code >= 400:
                    ok_all = False
                rows.append(f"  {mark} {r.status_code}  {ms:6.0f} ms  {u}"
                            f"  ({len(r.content):,} bytes)")
            except Exception as e:
                ok_all = False
                rows.append(f"  DOWN           {u}  ({type(e).__name__})")
        return ToolResult(ok_all, "\n".join(rows))

    @reg.tool("fetch_many",
              "Fetch several pages at once and summarise each -- for comparing sources "
              "without doing it one at a time.",
              _obj({"urls": {"type": "array", "items": STR}, "chars": INT},
                   ["urls"]), Tier.SAFE)
    async def fetch_many(urls: list, chars: int = 400) -> ToolResult:
        import httpx
        targets = [u if str(u).startswith("http") else "https://" + str(u)
                   for u in (urls or []) if str(u).strip()][:8]
        if not targets:
            return ToolResult(False, "give at least one URL.")
        n = max(100, min(int(chars), 2000))

        async def one(u: str) -> str:
            try:
                async with _client(timeout=30.0, headers=UA,
                                             follow_redirects=True) as c:
                    r = await c.get(u)
                if r.status_code >= 400:
                    return f"  {u}\n      HTTP {r.status_code}"
                body = _text(r.text)
                return f"  {u}\n      " + body[:n].replace("\n", " ")
            except Exception as e:
                return f"  {u}\n      failed: {type(e).__name__}"

        out = await asyncio.gather(*(one(u) for u in targets))
        return ToolResult(True, f"{len(targets)} page(s):\n" + "\n".join(out))

    @reg.tool("web_archive",
              "Find an older copy of a page in the Internet Archive -- for something that "
              "has changed or gone.",
              _obj({"url": STR, "when": STR}, ["url"]), Tier.SAFE)
    async def web_archive(url: str, when: str = "") -> ToolResult:
        import httpx
        target = url if url.startswith("http") else "https://" + url
        params = {"url": target}
        if when:
            digits = re.sub(r"\D", "", when)
            if digits:
                params["timestamp"] = digits[:14]
        try:
            async with _client(timeout=30.0, headers=UA,
                                         follow_redirects=True) as c:
                r = await c.get("https://archive.org/wayback/available",
                                params=params)
            data = r.json()
        except Exception as e:
            return ToolResult(False, f"could not reach the archive: {e}")
        snap = ((data.get("archived_snapshots") or {}).get("closest") or {})
        if not snap.get("available"):
            return ToolResult(False, f"the archive has no copy of {target}.")
        ts = str(snap.get("timestamp", ""))
        pretty = (f"{ts[:4]}-{ts[4:6]}-{ts[6:8]} {ts[8:10]}:{ts[10:12]}"
                  if len(ts) >= 12 else ts)
        return ToolResult(True, f"archived copy from {pretty}:\n"
                                f"  {snap.get('url')}\n"
                                f"  read_page that URL to see it.")
