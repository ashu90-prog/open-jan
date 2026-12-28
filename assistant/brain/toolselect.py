"""Pick the few tools a request needs, out of however many Jan has.

Sending every definition cost 42,000 tokens a round at 551 tools: slower,
dearer, and worse, because a model choosing from hundreds of near-synonyms
chooses badly. This ranks tools against the request locally in about a
millisecond and offers a small fixed core plus the best matches. The model can
still reach everything: `search_tools` finds any tool, and what it finds is
offered from the next round on.
"""
from __future__ import annotations

import math
import re
from collections import defaultdict

# Sent with every request, so only what nearly any job may need; the rest is ranked in.
CORE = ("search_tools", "workbench", "vault_search", "remember", "run_command", "read_file", "find_file",
        "do_on_screen", "desktop_command", "desktop_sequence", "list_windows",
        "web_search", "browse", "search_site", "calculate")

STOP = set("""a an the and or of to in on at for with is are was were be been it its this that
my me i you your we our do does did can could would will please jan hey just now some any what
how which who when where why from into about as by so if then than there here have has had let
lets want need make give get tell show use using up out not no yes one two all also more most
""".split())
SYN = {"delete": "remove bin", "erase": "remove", "picture": "image photo", "photo": "image",
       "pic": "image", "song": "media music", "music": "media", "sound": "volume audio",
       "loud": "volume", "quiet": "volume mute", "ram": "memory", "laggy": "slow",
       "internet": "network speed wifi", "wifi": "network", "marks": "grade percentage score",
       "exam": "revision syllabus study", "homework": "todo study", "money": "expense cost",
       "spend": "expense", "spent": "expense", "graph": "chart", "website": "site page url",
       "link": "url", "timer": "reminder countdown", "alarm": "reminder", "copy": "clipboard",
       "typo": "spell", "summary": "summarise", "summarize": "summarise", "summarise": "shorten",
       "battery": "power", "screenshot": "screen capture", "pdf": "pages document",
       "excel": "spreadsheet csv", "sheet": "spreadsheet", "loan": "emi interest",
       "todo": "task", "task": "todo", "tidy": "sort clean", "clean": "clear cache",
       "error": "errors failed", "broken": "check errors", "key": "secret", "password": "secret",
       "voice": "audio transcribe", "recording": "audio transcribe", "space": "disk large",
       "dropping": "network check", "disconnecting": "network check", "biggest": "large",
       "time": "world clock", "talk": "history conversation", "yesterday": "history recent",
       "notifications": "focus quiet", "extract": "read", "shutdown": "shut",
       "back": "backup", "chrome": "process memory", "using": "process", "fix": "repair",
       "app": "process program", "molar": "mole mass", "telemetry": "privacy tracking", "spying": "privacy tracking", "tracks": "privacy tracking", "copied": "clipboard", "cook": "recipe", "changes": "watch", "eggs": "ingredient", "connected": "network", "speed": "velocity", "force": "newton", "skill": "skills"}


def stem(w: str) -> str:
    if len(w) > 5:
        for suf in ("ations", "ation", "ings", "ing", "ies", "ers", "ed", "es", "er", "ly", "s"):
            if w.endswith(suf) and len(w) - len(suf) >= 3:
                w = w[:-len(suf)]
                break
    elif len(w) > 3 and w.endswith("s") and not w.endswith("ss"):
        w = w[:-1]
    return w[:-1] if len(w) > 4 and w.endswith("e") else w


def words(text: str) -> list[str]:
    raw = re.findall(r"[a-z][a-z0-9]+", text.lower().replace("_", " "))
    return [stem(w) for w in raw if w not in STOP]


class ToolIndex:
    def __init__(self) -> None:
        self._post: dict[str, dict[str, float]] = {}
        self._norm: dict[str, float] = {}
        self._size = -1
        self._jobs: ToolIndex | None = None

    def split(self, tools: dict) -> tuple[dict, dict, "ToolIndex"]:
        """Exact tools and whole jobs apart: a job must never push out the exact tool for a question."""
        if self._jobs is None or self._count != len(tools):
            self._count = len(tools)
            self._exact = {n: t for n, t in tools.items() if not getattr(t, "job", False)}
            self._whole = {n: t for n, t in tools.items() if getattr(t, "job", False)}
            self._jobs = ToolIndex()
        return self._exact, self._whole, self._jobs

    def build(self, tools: dict) -> None:
        post: dict[str, dict[str, float]] = defaultdict(dict)
        for name, t in tools.items():
            tf: dict[str, float] = defaultdict(float)
            for w in words(name):
                tf[w] += 3.0
            for w in words(t.description or ""):
                tf[w] += 1.0
            for w in words(" ".join((t.parameters or {}).get("properties", {}))):
                tf[w] += 0.5
            for w, f in tf.items():
                post[w][name] = f
            self._norm[name] = 0.6 + 0.4 * sum(tf.values()) / 25.0
        self._post, self._size = dict(post), len(tools)

    def rank(self, tools: dict, text: str, limit: int = 20) -> list[tuple[float, str]]:
        if len(tools) != self._size:
            self.build(tools)
        weights: dict[str, float] = {}
        for raw in re.findall(r"[a-z][a-z0-9]+", text.lower()):
            if raw in STOP:
                continue
            weights[stem(raw)] = 1.0
            for extra in SYN.get(raw, "").split():
                weights.setdefault(stem(extra), 0.45)
        total = max(len(tools), 1)
        scores: dict[str, float] = defaultdict(float)
        hits: dict[str, int] = defaultdict(int)
        for w, qw in weights.items():
            docs = self._post.get(w)
            if not docs:
                continue
            idf = math.log(1 + total / len(docs))
            for name, f in docs.items():
                scores[name] += qw * idf * f * 2.2 / (f + 1.2 * self._norm[name])
                hits[name] += 1
        # Matching several words of the request beats matching one rare word.
        out = [(s * (1 + 0.25 * (hits[n] - 1)), n) for n, s in scores.items() if n in tools]
        out.sort(key=lambda t: (-t[0], t[1]))
        return out[:limit]


def select(index: ToolIndex, tools: dict, text: str, *, hinted=(), sticky=(),
           limit: int = 18) -> set[str]:
    from .meaning import meaning
    text, wanted = meaning(text)
    chosen = {n for n in CORE if n in tools} | {n for n in wanted[:18] if n in tools}
    chosen |= {n for n in hinted if n in tools}
    chosen |= {n for n in sticky if n in tools}
    exact, whole, jobs = index.split(tools)
    for group, idx, most in ((exact, index, limit), (whole, jobs, 7)):
        ranked = idx.rank(group, text, most)
        if ranked:
            floor = ranked[0][0] * (0.22 if group is exact else 0.45)
            chosen |= {n for s, n in ranked if s >= floor}
    # A tool named outright is always offered.
    low = text.lower()
    chosen |= {n for n in tools if "_" in n and (n in low or n.replace("_", " ") in low)}
    return chosen
