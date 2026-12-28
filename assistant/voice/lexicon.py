"""Phonetic correction of speech transcripts against a known vocabulary.

A general acoustic model cannot know that this machine's owner says
"Myntra" or "co-ord set": it renders them as the nearest
common English words ("mentor", "court"). The fix is not a
bigger model, it is a vocabulary. This module rewrites a transcript by
matching word n-grams against terms the owner actually uses -- installed
applications, vault note titles, and a hand-kept list -- comparing how
they *sound* rather than how they are spelt.
"""
from __future__ import annotations

import re
from pathlib import Path

_WORD = re.compile(r"[a-z0-9']+")

# Words that must never be swallowed into, or out of, a matched span: a
# transcript of "summarise the changelog" should not lose its article.
_STOP = {
    "a", "an", "the", "and", "or", "but", "of", "to", "in", "on", "at", "for",
    "with", "my", "me", "i", "it", "is", "are", "was", "be", "do", "does",
    "can", "you", "your", "that", "this", "then", "so", "if", "from", "by",
    "up", "out", "no", "not", "as", "has", "have", "will", "would",
}

# Everyday words a recogniser gets right. One of these may still be swapped
# for a lexicon term, but only on an exact phonetic match ("mentor" really
# is how "Myntra" is heard) -- never on a loose one, which is what stopped
# "navy blue" from becoming "navy BlueJ".
_COMMON = {
    # colours and sizes
    "red", "blue", "green", "black", "white", "grey", "gray", "navy", "pink",
    "brown", "purple", "orange", "yellow", "cream", "beige", "gold", "silver",
    "small", "medium", "large", "big", "little", "long", "short", "wide",
    # everyday verbs
    "open", "close", "find", "search", "look", "show", "tell", "make", "take",
    "give", "send", "write", "read", "play", "stop", "start", "turn", "put",
    "get", "set", "call", "check", "keep", "move", "save", "delete", "add",
    "buy", "order", "book", "pay", "send", "share", "copy", "paste", "click",
    "type", "press", "scroll", "wait", "help", "want", "need", "know", "see",
    # everyday nouns
    "car", "house", "home", "room", "door", "phone", "screen", "window",
    "page", "file", "folder", "name", "time", "day", "week", "month", "year",
    "today", "tomorrow", "night", "morning", "water", "food", "money",
    "work", "school", "exam", "test", "note", "list", "song", "video",
    "photo", "picture", "mail", "email", "message", "number", "price",
    "size", "dress", "shirt", "shoes", "set", "bag", "game", "link", "line",
    "word", "code", "data", "key", "light", "dark", "top", "back", "next",
    "last", "first", "new", "old", "good", "bad", "best", "fast", "slow",
    "browser", "computer", "laptop", "command", "terminal", "password",
    # adverbs and particles that attach to verbs; without these a span like
    # "car away" slips the guard and is heard as a coinage.
    "away", "again", "here", "there", "now", "later", "soon", "always",
    "never", "down", "over", "off", "all", "some", "more", "less", "very",
    "please", "just", "only", "also", "too", "well", "much", "many",
}

# Consonant-skeleton coding: drop vowels (after the first letter), collapse
# runs, and fold letters that are acoustically confusable. Cheap, dependency
# free, and enough to tie "mentor" to "myntra".
_FOLD = str.maketrans({
    "z": "s", "c": "k", "q": "k", "x": "ks", "v": "f",
    "j": "g", "y": "i", "w": "u",
})


def phonetic(word: str) -> str:
    """A rough consonant skeleton for *word*."""
    w = word.lower().replace("ph", "f").translate(_FOLD)
    w = re.sub(r"[^a-z0-9]", "", w)
    if not w:
        return ""
    head, tail = w[0], w[1:]
    tail = re.sub(r"[aeiouh]", "", tail)
    out = head + tail
    return re.sub(r"(.)\1+", r"\1", out)


def _similar(a: str, b: str) -> float:
    """Ratio of a cheap edit-distance similarity between two codes."""
    if not a or not b:
        return 0.0
    if a == b:
        return 1.0
    la, lb = len(a), len(b)
    if abs(la - lb) > 2:
        return 0.0
    prev = list(range(lb + 1))
    for i in range(1, la + 1):
        cur = [i] + [0] * lb
        for j in range(1, lb + 1):
            cur[j] = min(prev[j] + 1, cur[j - 1] + 1,
                         prev[j - 1] + (a[i - 1] != b[j - 1]))
        prev = cur
    return 1.0 - prev[lb] / max(la, lb)


def vowel_shape(word: str) -> str:
    """A coding that keeps where the vowels fall, but not which they are.

    The consonant skeleton throws vowels away entirely, which is fatal for
    vowel-heavy coinages: what is left is too short to compare. Folding every vowel to one
    marker instead keeps the shape of the word -- `karaaan` against
    `karaaaa` -- which is close enough to match on.
    """
    w = word.lower().replace("ph", "f").translate(_FOLD)
    w = re.sub(r"[^a-z0-9]", "", w)
    if not w:
        return ""
    w = re.sub(r"h", "", w[0] + w[1:]) or w[:1]
    shaped = w[0] + re.sub(r"[aeiou]", "a", w[1:])
    return re.sub(r"(.)\1{2,}", r"\1\1", shaped)


def codes_for(words: list[str]) -> tuple[str, str, str]:
    """Both codings of a phrase: word by word, and as one run of letters.

    "co-ord set" codes word-wise as `kordst` but, run together, as `krdst` --
    and it is the latter that lines up with how a recogniser actually hears
    it ("court set" -> `krtst`). Indexing and querying both catches terms
    whose word boundaries the recogniser puts in a different place.
    """
    per_word = "".join(phonetic(w) for w in words)
    joined = phonetic("".join(words))
    shape = vowel_shape("".join(words))
    return per_word, joined, shape


# Heard the same wrong way again and again (from the owner's own log). A sound rule cannot reach these: they
# change several words at once. Each needs an opening word, an app name or "kholo" beside it, so ordinary talk is safe.
_APPS = r"(?:Myntra|Amazon|Flipkart|YouTube|Spotify|WhatsApp|Instagram|Brave|Chrome|Notepad|Gmail|Google|Netflix|VS Code|Obsidian|Notion|command prompt)"
_OPEN = r"(?:open|launch|start|close|go to|kholo|chalao)"
_PHRASES = [(re.compile(a, re.I), b) for a, b in (
    (r"\u092e\u093f\u0902\u091f\u094d\u0930\u093e|\u092e\u093f\u0928\u094d\u091f\u094d\u0930\u093e|\u092e\u0902\u0924\u094d\u0930\u093e(?=\s*(?:\u0916\u094b\u0932|\u092a\u0947|\u092a\u0930))", "Myntra"),
    (r"\u090f\u092e\u091c\u093c?\u093e\u0902\u0917|\u090f\u092e\u093e?\u091c\u093c?\u0928|\u0905\u092e\u0947\u091c\u093c?\u0928|\u090f\u092e\u0947\u091c\u093c?\u0928", "Amazon"),
    (r"\b(?:brave|break|breve|brief)\s+(?:pi|pe|pay|the|p)\s*(?:myntra|mentra|mintra|mantra|mentor)\b|\bbrave\s+pi?mentra\b", "Brave pe Myntra"),
    (rf"\b({_OPEN})\s+(?:not\s*(?:five|bad|pad|pat)|note\s+(?:pad|bad|pat)|no\s*pad)\b", r"\1 Notepad"),
    (rf"\b({_OPEN})\s+(?:what'?s\s+(?:up|app)|watts\s*(?:up|app)|what\s+sap)\b", r"\1 WhatsApp"),
    (rf"\b({_OPEN}|play(?:\s+\w+)?(?:\s+on)?)\s+(?:spot\s+if\s+i|spotty\s*fi|spot\s*a\s*fy)\b", r"\1 Spotify"),
    (r"\b(?:cloud|clod|clawed|claud)\s+code\b", "Claude Code"),
    (r"\b(?:court|cord|coord)\s+set(s?)\b", r"co-ord set\1"),
    (r"\bnine\s+(?:router|rooter|routers)\b", "9Router"),
    (rf"\b({_OPEN})\s+(?:you\s+tube|u\s+tube)\b", r"\1 YouTube"),
    (rf"\b({_OPEN})\s+(?:come\s+and|common|comment|command)\s+(?:prompt|front|promt)\b", r"\1 command prompt"),
    (rf"\b({_APPS})\s+(?:column|colon|cologne|kolo|cola|kola|pilot|polo|color|call\s+low)\W*$", r"\1 kholo"),
)]
_SETTLED = {"claude", "9router", "whatsapp", "spotify", "notepad", "youtube", "myntra", "amazon", "brave"}


def whole_phrases(text: str) -> str:
    for rx, to in _PHRASES:
        text = rx.sub(to, text)
    return text


# A term may only replace what was heard when something points at it: an opening word before, "kholo" or "repo"
# behind, or nearly the same spelling. Without this, one correct sentence in four was spoiled ("karna" became
# "come" became "Chrome", "i know" became "Qwen").
_BEFORE = {"open", "launch", "start", "close", "quit", "restart", "reopen", "install", "uninstall", "minimize", "maximize", "kholo", "chalao"}
_BEHIND = {"kholo", "khol", "kholna", "chalao", "chala", "repo", "repository", "app", "website", "project"}
_AT = {"on", "in", "using", "from"}
_SKIP = {"the", "my", "a", "up", "to", "app"}


def _alike(a: str, b: str) -> float:
    """How alike two spellings are, 0 to 1."""
    from difflib import SequenceMatcher
    a, b = (re.sub(r"[^a-z0-9]", "", x.lower()) for x in (a, b))
    return SequenceMatcher(None, a, b).ratio()


def _pointed(tokens: list[str], i: int, span: int) -> str:
    """'strong' after an opening word or before "kholo"/"repo", 'weak' after on/in, else ''."""
    clean = [re.sub(r"\W+", "", t.lower()) for t in tokens]
    j = i - 1
    while j >= 0 and clean[j] in _SKIP:
        j -= 1
    if (j >= 0 and clean[j] in _BEFORE) or (i + span < len(clean) and clean[i + span] in _BEHIND):
        return "strong"
    return "weak" if j >= 0 and clean[j] in _AT else ""


class Lexicon:
    """Terms the owner uses, indexed by sound."""

    def __init__(self, terms: list[str] | None = None) -> None:
        self._by_code: dict[str, str] = {}
        self._terms: list[tuple[str, str]] = []   # (code, display)
        self._display: list[str] = []
        for t in terms or []:
            self.add(t)

    def add(self, term: str) -> None:
        term = term.strip()
        if not term or len(term) < 3:
            return
        words = _WORD.findall(term.lower())
        if not words:
            return
        seen = False
        for code in dict.fromkeys(codes_for(words)):
            if not code or code in self._by_code:
                continue
            self._by_code[code] = term
            self._terms.append((code, term))
            seen = True
        if seen:
            self._display.append(term)

    def __len__(self) -> int:
        return len(self._display)

    @property
    def terms(self) -> list[str]:
        return list(self._display)

    def correct(self, text: str, threshold: float = 0.72) -> str:
        """Rewrite *text*, replacing mis-heard spans with known terms."""
        text = whole_phrases(text)
        if not text or not self._terms:
            return text
        tokens = text.split()
        if not tokens:
            return text
        out: list[str] = []
        i = 0
        while i < len(tokens):
            best: tuple[float, int, str] | None = None
            # Prefer longer spans: a long wrong match should not beat a short right one
            # by accident, but "co ord set" must beat "co".
            for span in (3, 2, 1):
                if i + span > len(tokens):
                    continue
                chunk = " ".join(tokens[i:i + span])
                words = _WORD.findall(chunk.lower())
                if not words:
                    continue
                if any(w in _SETTLED for w in words):
                    continue
                # Never let a span begin or end on a function word.
                if span > 1 and (words[0] in _STOP or words[-1] in _STOP):
                    continue
                if span == 1 and words[0] in _STOP:
                    continue
                span_codes = [c for c in dict.fromkeys(codes_for(words)) if c]
                if not span_codes:
                    continue
                code = span_codes[0]
                hit = next((self._by_code[c] for c in span_codes
                            if c in self._by_code), None)
                cue = _pointed(tokens, i, span)
                everyday = all(w in _COMMON or w in _STOP for w in words)
                if hit is not None and hit.lower() != chunk.lower() and (
                        everyday or not (cue == "strong" or (len(chunk) > 4 and _alike(chunk, hit) > (0.6 if cue else 0.81)))):
                    continue
                if hit is not None:
                    # Already spelt right: leave the owner's own words alone
                    # rather than restyling them to the lexicon's casing.
                    if hit.lower() == chunk.lower():
                        break
                    best = (1.0, span, hit)
                    break
                # An everyday word the recogniser almost certainly heard
                # right: only an exact coding may displace it.
                guarded = cue != "strong" or any(w in _COMMON or w in _STOP for w in words)
                for cand_code, display in self._terms:
                    if display.lower() == chunk.lower():
                        continue
                    if guarded:
                        continue
                    # A word's opening consonant is rarely misheard outright.
                    # Requiring it to agree is what keeps "browser" from
                    # becoming "Cursor" while still allowing "mentor" to
                    # become "Myntra".
                    if code[0] != cand_code[0]:
                        continue
                    score = max(_similar(c, cand_code) for c in span_codes)
                    if score < 1 and _alike(chunk, display) < 0.4:
                        continue                   # the same skeleton, but no such word
                    if score >= threshold and (best is None or score > best[0]):
                        best = (score, span, display)
            if best and best[0] >= threshold:
                out.append(best[2])
                i += best[1]
            else:
                out.append(tokens[i])
                i += 1
        return " ".join(out)


# Terms that are always worth knowing: the tools this assistant drives.
_BUILTIN = [
    "Obsidian", "Myntra", "Gemini", "Claude", "Antigravity",
    "co-ord set", "Flipkart", "Spotify", "WhatsApp", "Termux", "Vosk",
    "Piper", "Kaggle", "GitHub", "Notion", "Blender", "Figma", "Postman",
    "localhost", "changelog", "screenshot", "Brave", "Chrome", "Firefox",
    "Explorer", "PowerShell", "VS Code", "Cursor", "Discord", "Telegram",
]


def _start_menu_apps() -> list[str]:
    """Names of installed applications, from the Start Menu shortcuts."""
    names: list[str] = []
    roots = [
        Path(r"C:\ProgramData\Microsoft\Windows\Start Menu\Programs"),
        Path.home() / r"AppData\Roaming\Microsoft\Windows\Start Menu\Programs",
    ]
    for root in roots:
        if not root.exists():
            continue
        try:
            for lnk in root.rglob("*.lnk"):
                stem = lnk.stem
                if stem and len(stem) < 40:
                    names.append(stem)
        except OSError:
            continue
    return names


def build(vault=None, extra: list[str] | None = None) -> Lexicon:
    """Assemble the owner's vocabulary from every cheap source."""
    lex = Lexicon(_BUILTIN)
    for name in _start_menu_apps():
        lex.add(name)
    if vault is not None:
        # Note titles are the owner's own coinages -- exactly the words a
        # general recogniser has never been trained on.
        try:
            for path in vault.all_paths():
                lex.add(path.stem.replace("-", " "))
        except Exception:
            pass
    for t in extra or []:
        lex.add(t)
    # A user-kept list always wins: one term per line.
    try:
        from ..kernel.config import ROOT
        words = ROOT / "config" / "vocabulary.txt"
        if words.exists():
            for line in words.read_text(encoding="utf-8").splitlines():
                line = line.split("#", 1)[0].strip()
                if line:
                    lex.add(line)
    except Exception:
        pass
    return lex
