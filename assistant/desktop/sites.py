"""Search pages of well-known sites by address: one step instead of ten clicks."""
from __future__ import annotations

import re
from urllib.parse import quote, quote_plus

SITES = {
    "myntra": "https://www.myntra.com/{dash}?rawQuery={q}", "amazon": "https://www.amazon.in/s?k={plus}",
    "flipkart": "https://www.flipkart.com/search?q={q}", "meesho": "https://www.meesho.com/search?q={q}",
    "ajio": "https://www.ajio.com/search/?text={q}", "nykaa": "https://www.nykaa.com/search/result/?q={q}",
    "youtube": "https://www.youtube.com/results?search_query={plus}", "google": "https://www.google.com/search?q={plus}",
    "bing": "https://www.bing.com/search?q={plus}", "duckduckgo": "https://duckduckgo.com/?q={plus}",
    "wikipedia": "https://en.wikipedia.org/w/index.php?search={plus}", "github": "https://github.com/search?q={plus}",
    "reddit": "https://www.reddit.com/search/?q={q}", "stackoverflow": "https://stackoverflow.com/search?q={plus}",
    "pinterest": "https://www.pinterest.com/search/pins/?q={q}", "spotify": "https://open.spotify.com/search/{q}",
    "linkedin": "https://www.linkedin.com/search/results/all/?keywords={q}", "ebay": "https://www.ebay.com/sch/i.html?_nkw={plus}",
    "maps": "https://www.google.com/maps/search/{plus}", "google maps": "https://www.google.com/maps/search/{plus}",
    "images": "https://www.google.com/search?tbm=isch&q={plus}", "google images": "https://www.google.com/search?tbm=isch&q={plus}",
    "npm": "https://www.npmjs.com/search?q={q}", "pypi": "https://pypi.org/search/?q={plus}",
    "hugging face": "https://huggingface.co/models?search={q}", "swiggy": "https://www.swiggy.com/search?query={q}",
    "zomato": "https://www.zomato.com/search?q={q}", "imdb": "https://www.imdb.com/find/?q={plus}",
    "x": "https://x.com/search?q={q}", "twitter": "https://x.com/search?q={q}",
}


def search_url(site: str, query: str) -> str | None:
    key = re.sub(r"^(?:https?://)?(?:www\.)?|\.(?:com|in|org|net|co|io).*$", "", site.strip().lower())
    shape = SITES.get(key)
    q = " ".join(query.split())
    return shape.format(q=quote(q), plus=quote_plus(q), dash=quote(re.sub(r"[^a-z0-9]+", "-", q.lower()).strip("-"))) if shape and q else None


_NAMES = "|".join(sorted(map(re.escape, SITES), key=len, reverse=True))
_FILL = r"(?:\s+(?:for me|please|quickly|fast|do it fast|but|now|and|then)|\s*,)*"
ASKS = [re.compile(rf"(?i)^(?:please\s+)?(?:open|go to|launch)\s+(?:up\s+)?(?P<site>{_NAMES})(?:\.com|\.in)?{_FILL}\s+(?:search|look|find)(?:\s+(?:for|up))?\s+(?P<q>.+)$"),
        re.compile(rf"(?i)^(?:please\s+)?(?:search|look)\s+(?:for\s+)?(?P<q>.+?)\s+(?:on|in)\s+(?P<site>{_NAMES})(?:\s+(?:for me|please|fast))*$"),
        re.compile(rf"(?i)^(?:please\s+)?search\s+(?P<site>{_NAMES})\s+for\s+(?P<q>.+)$")]
MORE = re.compile(r"(?i)\b(?:and|then)\s+(?:then\s+)?(?:tell|give|show|click|open|buy|add|order|play|send|find|list|compare|pick|choose|download|summari[sz]e|read|save|get)\b"
                  r"|\b(?:cheapest|best|under|below)\b")


def asked(text: str) -> tuple[str, str] | None:
    """(site, what) when the whole request is one search on a known site; None when more is wanted."""
    t = text.strip().rstrip(".!")
    for rx in ASKS:
        m = rx.match(t)
        if m and not MORE.search(m["q"]) and len(m["q"].split()) <= 9:
            return m["site"], re.sub(r"(?i)\s+(?:for me|please|fast|quickly)$", "", m["q"]).strip(" \"'")
    return None
