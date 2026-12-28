"""Reading things off the web as text, without opening a browser."""

from __future__ import annotations

import re
import urllib.parse

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _strip_html(html: str) -> str:
    """Readable text out of a page, without pulling in a parser."""
    html = re.sub(r"(?is)<(script|style|noscript|svg|head)[^>]*>.*?</\1>", " ", html)
    html = re.sub(r"(?is)<!--.*?-->", " ", html)
    html = re.sub(r"(?i)<(br|/p|/div|/li|/h[1-6]|/tr)[^>]*>", "\n", html)
    text = re.sub(r"(?s)<[^>]+>", " ", html)
    import html as _h
    text = _h.unescape(text)
    text = re.sub(r"[ \t\xa0]+", " ", text)
    return re.sub(r"\n\s*\n\s*\n+", "\n\n", text).strip()


def register_web(reg: Registry, ctx) -> None:

    # ---- 14 ------------------------------------------------------------
    @reg.tool("read_page",
              "Fetch a web page and return its text. Far cheaper than opening a browser and "
              "looking at it, and the text is exact. Use it for articles, docs and prices.",
              _obj({"url": STR, "max_chars": INT}, ["url"]), Tier.SAFE)
    async def read_page(url: str, max_chars: int = 6000) -> ToolResult:
        import httpx
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        try:
            async with _client(timeout=30.0, follow_redirects=True,
                                         headers=UA) as c:
                r = await c.get(url)
        except Exception as e:
            return ToolResult(False, f"could not fetch {url}: {e}")
        if r.status_code >= 400:
            return ToolResult(False, f"{url} answered HTTP {r.status_code}. "
                                     f"The site may be blocking automated requests; "
                                     f"that is its decision, not something to work round.")
        ctype = r.headers.get("content-type", "")
        if "html" not in ctype and "text" not in ctype and "json" not in ctype:
            return ToolResult(False, f"{url} is {ctype or 'not text'}, not a readable page.")
        title = ""
        m = re.search(r"(?is)<title[^>]*>(.*?)</title>", r.text)
        if m:
            title = re.sub(r"\s+", " ", m.group(1)).strip()
        body = _strip_html(r.text) if "html" in ctype else r.text
        n = max(500, min(int(max_chars), 20000))
        return ToolResult(True, (f"{title}\n{url}\n\n" if title else f"{url}\n\n")
                          + body[:n]
                          + (f"\n\n... ({len(body) - n:,} more characters)"
                             if len(body) > n else ""))

    # ---- 15 ------------------------------------------------------------
    @reg.tool("page_links",
              "Every link on a page, with its text. Use it to find the one worth following "
              "instead of guessing at a URL.",
              _obj({"url": STR, "contains": STR, "limit": INT}, ["url"]), Tier.SAFE)
    async def page_links(url: str, contains: str = "", limit: int = 40) -> ToolResult:
        import httpx
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
        try:
            async with _client(timeout=30.0, follow_redirects=True,
                                         headers=UA) as c:
                r = await c.get(url)
        except Exception as e:
            return ToolResult(False, f"could not fetch {url}: {e}")
        if r.status_code >= 400:
            return ToolResult(False, f"{url} answered HTTP {r.status_code}.")
        seen, rows = set(), []
        for m in re.finditer(r'(?is)<a\s[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>',
                             r.text):
            href = urllib.parse.urljoin(str(r.url), m.group(1).strip())
            label = re.sub(r"\s+", " ", _strip_html(m.group(2))).strip()
            if not href.startswith("http") or href in seen:
                continue
            if contains and contains.lower() not in (href + " " + label).lower():
                continue
            seen.add(href)
            rows.append((label[:70] or "(no text)", href))
        if not rows:
            return ToolResult(False, "no matching links on that page.")
        n = max(1, min(int(limit), 150))
        body = [f"{len(rows)} link(s) on {url}:"]
        body += [f"  {label}\n      {href}" for label, href in rows[:n]]
        return ToolResult(True, "\n".join(body))

    # ---- 16 ------------------------------------------------------------
    @reg.tool("check_urls",
              "Check whether pages are up, and how fast they answer. Give one URL or several.",
              _obj({"urls": {"type": "array", "items": STR}}, ["urls"]), Tier.SAFE)
    async def check_urls(urls: list) -> ToolResult:
        import asyncio as _a
        import httpx
        targets = [u if str(u).startswith("http") else "https://" + str(u)
                   for u in (urls or []) if str(u).strip()]
        if not targets:
            return ToolResult(False, "give at least one URL.")

        async def one(u: str) -> str:
            try:
                async with _client(timeout=20.0, follow_redirects=True,
                                             headers=UA) as c:
                    r = await c.get(u)
                mark = "up " if r.status_code < 400 else "ERR"
                return (f"  {mark} {r.status_code} "
                        f"{r.elapsed.total_seconds() * 1000:5.0f} ms  {u}")
            except Exception as e:
                return f"  DOWN          {u}  ({type(e).__name__}: {e})"

        rows = await _a.gather(*(one(u) for u in targets[:20]))
        return ToolResult(True, "\n".join(rows))

    # ---- 17 ------------------------------------------------------------
    @reg.tool("rss_feed",
              "Latest items from an RSS or Atom feed -- a blog, a release feed, a news site.",
              _obj({"url": STR, "limit": INT}, ["url"]), Tier.SAFE)
    async def rss_feed(url: str, limit: int = 10) -> ToolResult:
        import httpx
        if not url.startswith("http"):
            url = "https://" + url
        try:
            async with _client(timeout=30.0, follow_redirects=True,
                                         headers=UA) as c:
                r = await c.get(url)
        except Exception as e:
            return ToolResult(False, f"could not fetch the feed: {e}")
        if r.status_code >= 400:
            return ToolResult(False, f"the feed answered HTTP {r.status_code}.")
        items = re.findall(r"(?is)<(item|entry)[^>]*>(.*?)</\1>", r.text)
        if not items:
            return ToolResult(False, "that does not look like an RSS or Atom feed.")
        n = max(1, min(int(limit), 40))
        body = [f"{len(items)} item(s) in the feed:"]
        for _tag, block in items[:n]:
            t = re.search(r"(?is)<title[^>]*>(.*?)</title>", block)
            d = re.search(r"(?is)<(pubDate|updated|published)[^>]*>(.*?)</\1>", block)
            link = re.search(r"(?is)<link[^>]*>(.*?)</link>", block) or \
                re.search(r'(?is)<link[^>]*href=["\']([^"\']+)', block)
            title = _strip_html(t.group(1)).strip() if t else "(untitled)"
            when = _strip_html(d.group(2)).strip()[:25] if d else ""
            href = _strip_html(link.group(1)).strip() if link else ""
            body.append(f"  {title[:90]}" + (f"\n      {when}" if when else "")
                        + (f"\n      {href}" if href else ""))
        return ToolResult(True, "\n".join(body))

    # ---- 18 ------------------------------------------------------------
    @reg.tool("shorten_text",
              "Cut a long piece of text down to its substance, locally and with no model: "
              "keeps the sentences that carry the most of the repeated words.",
              _obj({"text": STR, "sentences": INT}, ["text"]), Tier.SAFE)
    def shorten_text(text: str, sentences: int = 5) -> ToolResult:
        parts = re.split(r"(?<=[.!?])\s+", (text or "").strip())
        parts = [p.strip() for p in parts if len(p.split()) >= 4]
        if len(parts) <= sentences:
            return ToolResult(True, text.strip() or "(nothing to shorten)")
        stop = set("""the a an and or but of to in on at for with is are was were be
                      been it its this that these those as by from not no if then so
                      we you they he she i do does did have has had will would can
                      could there their them his her our your my me""".split())
        freq: dict[str, int] = {}
        for w in re.findall(r"[a-z']+", text.lower()):
            if w not in stop and len(w) > 2:
                freq[w] = freq.get(w, 0) + 1
        scored = []
        for i, p in enumerate(parts):
            words = [w for w in re.findall(r"[a-z']+", p.lower()) if w in freq]
            score = sum(freq[w] for w in words) / (len(words) or 1)
            scored.append((score, i, p))
        keep = sorted(sorted(scored, reverse=True)[:max(1, int(sentences))],
                      key=lambda t: t[1])
        return ToolResult(True, " ".join(p for _s, _i, p in keep))
