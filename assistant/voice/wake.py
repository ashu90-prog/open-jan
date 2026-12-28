"""Was Jan spoken to? Decided from the words, not a separate wake model.

There is no trained wake model for "Jan", and a recogniser writes a short name
many ways ("Jen", "John", "Jaan"). So the name is matched by sound, and only
where someone calling out would say it: at the start, after "hey", or at the
very end ("what's the time, Jan?").
"""

from __future__ import annotations

import re

CALLS = {"hey", "hi", "hello", "ok", "okay", "yo", "oye", "arey", "arre", "hay"}
# Near misses at the start count only in front of an order: "Tan, open the browser".
NEAR = {"jan": {"tan", "chen", "chan", "dan", "den", "shan", "yen", "ajan", "jam", "10", "ten"}}
# The commonest slip of all, "Then open the browser", only before a plain order.
THEN = re.compile(r"(?i)^(?:open|close|play|pause|remind|search|take|turn|show|set|lock|mute)$")
# Said by itself, any of these is far likelier to be the name than a whole remark.
ALONE = {"jan": {"then", "dan", "den", "chan", "jam", "damn", "tan", "yen", "chen", "gen", "shan"}}
ORDER = re.compile(r"(?i)^(?:open|close|play|pause|stop|start|run|show|tell|find|search|look|take|turn|set|remind|what|"
                   r"what's|how|who|when|where|why|can|could|make|write|read|send|check|click|type|scroll|mute|lock|call|"
                   r"add|note|remember|explain|help|give|go|download|create|delete|move|copy|switch|summari[sz]e)(?:ed|s)?$")
SLIPS = {"he", "a", "h", "hmm"}      # what "hey" is misheard as; not enough on their own
FILLER = {"um", "uh", "so", "and", "oh", "please", "well"}
# How recognisers have been seen to write the name in tests with Indian accents.
KNOWN = {"jan": {"jan", "jaan", "jaane", "jen", "jenn", "jenny", "john", "jon", "jahn", "jean", "gen", "jane",
                 "yan", "yann", "jann", "jens", "jeanne", "jian", "jaun", "zan",
                 "जन", "जान", "जैन", "जेन", "जॉन", "ज"}}
# Heard only straight after "hey", where an ordinary word would be odd.
LOOSE = {"jan": {"dan", "den", "chan", "ann", "shan", "than", "then", "sean", "shaun", "yen", "john", "january", "general",
                 "giant", "dawn", "don", "gym", "june", "james", "jim", "jam", "zen", "gyan"}}


def _sound(w: str) -> str:
    w = w.lower().replace("ph", "f")
    w = re.sub(r"^(?:g(?=[ei])|dj|zh|z|y)", "j", w)
    return w[:1] + re.sub(r"(.)\1+", r"\1", re.sub(r"[aeiouyh']", "", w[1:]))


def _is_name(word: str, name: str, after_call: bool) -> bool:
    w = re.sub(r"[^\w']", "", word.lower())
    if not w:
        return False
    if w == name or w in KNOWN.get(name, ()):
        return True
    if after_call and w in LOOSE.get(name, ()):
        return True
    # Other names, set by the owner: same sound and nearly the same length.
    return name not in KNOWN and len(name) > 2 and _sound(w) == _sound(name) and abs(len(w) - len(name)) <= 2


def maybe(text: str, name: str = "jan") -> bool:
    """Could the name be in there? Loose on purpose: a better recogniser decides next."""
    if called(text, name)[0]:
        return True
    words = [re.sub(r"[^\w']", "", w.lower()) for w in (text or "").split()]
    close = KNOWN.get(name, {name}) | LOOSE.get(name, set()) | NEAR.get(name, set()) | ALONE.get(name, set())
    return any(w in close or w.startswith(("jan", "jaan")) for w in words[:3] + words[-1:])


def called(text: str, name: str = "jan") -> tuple[bool, str]:
    """(was the name used to call Jan, what was asked with the name taken off)."""
    name = re.sub(r"^(?:hey|ok|okay|hi)\s+", "", (name or "jan").strip().lower())
    words = (text or "").strip().split()
    n = len(name.split())
    bare = lambda w: re.sub(r"[^\w']", "", w.lower())
    i, call = 0, False
    while i < len(words) and i < 3 and bare(words[i]) in CALLS | FILLER | SLIPS:
        call = call or bare(words[i]) in CALLS
        i += 1
    if n > 1:
        if [bare(w) for w in words[i:i + n]] == name.split():
            return True, _tidy(words[i + n:])
        return False, text
    # "Hey Jan" is sometimes run together.
    if words and re.fullmatch(rf"(?:hey|hay|okay|ok|hi)(?:{'|'.join(map(re.escape, KNOWN.get(name, {name})))})"
                              + ("|ha?e?jin|ha?e?jan" if name == "jan" else ""), bare(words[0])):
        return True, _tidy(words[1:])
    if i < len(words) and _is_name(words[i], name, call):
        j = i + 1
        while j < len(words) and _is_name(words[j], name, True) and bare(words[j]) not in ("then", "than"):
            j += 1                                    # "Jan, Jan, open ..."
        return True, _tidy(words[j:])
    if i + 1 < len(words) and bare(words[i]) in NEAR.get(name, ()) and ORDER.match(bare(words[i + 1])):
        return True, _tidy(words[i + 1:])
    if i + 1 < len(words) and bare(words[i]) == "then" and name == "jan" and THEN.match(bare(words[i + 1])):
        return True, _tidy(words[i + 1:])
    if len(words) == i + 1 and bare(words[i]) in ALONE.get(name, ()):
        return True, ""
    if len(words) > 2 and words[-2].endswith(",") and _is_name(words[-1], name, False):
        return True, _tidy(words[:-1]) + ("?" if words[-1].endswith("?") else "")
    return False, text


def _tidy(words: list[str]) -> str:
    s = " ".join(words).strip(" ,.;:-!")
    if words and words[-1].endswith("?") and s and not s.endswith("?"):
        s += "?"
    return s[:1].upper() + s[1:]
