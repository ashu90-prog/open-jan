"""Plain Hindi and Hinglish orders, turned into the English ones Jan does at once.

"YouTube kholo", "Brave pe Myntra kholo", "नोटपैड बंद करो". Only short orders whose
every word is understood; anything else goes to the model, which reads Hindi itself.
"""
from __future__ import annotations

import re

APPS = {"यूट्यूब": "youtube", "नोटपैड": "notepad", "नोटपेड": "notepad", "मिंत्रा": "myntra", "मिन्त्रा": "myntra",
        "ब्रेव": "brave", "क्रोम": "chrome", "गूगल": "google", "व्हाट्सएप": "whatsapp", "व्हाट्सऐप": "whatsapp",
        "वॉट्सऐप": "whatsapp", "कैलकुलेटर": "calculator", "सेटिंग्स": "settings", "स्पॉटिफाई": "spotify",
        "जीमेल": "gmail", "इंस्टाग्राम": "instagram", "अमेज़न": "amazon", "फ्लिपकार्ट": "flipkart"}
_END = r"(?:\s+(?:na|naa|yaar|please|plz|bhai|jaldi|ना|यार|प्लीज़|प्लीज|भाई|जल्दी))*"
_OPEN = r"(?:khol(?:o|na|iye|do)?(?:\s+(?:do|de|dena|dijiye))?|chala(?:o|\s+do)|open\s+kar(?:o|na|\s*do|\s+dena)?|खोल(?:ो|ना|िए)?(?:\s+(?:दो|दे|देना|दीजिए))?|ओपन\s+कर(?:ो|ना|\s*दो)?)"
_SHUT = r"(?:band\s+kar(?:o|na|\s*do|\s+dena)?|close\s+kar(?:o|na|\s*do|\s+dena)?|(?:बंद|बन्द|क्लोज़|क्लोज)\s+कर(?:ो|ना|\s*दो|\s+देना)?)"
_FIND = r"(?:dhoond(?:o|ho)?|dhund(?:o|ho)?|search\s+kar(?:o|na|\s*do)?|ढूंढ(?:ो|ना)?|ढूँढ(?:ो|ना)?|सर्च\s+कर(?:ो|ना|\s*दो)?)"
_THING = r"(?P<x>[\w.\u0900-\u097f]+(?:\s[\w.\u0900-\u097f]+)?)"
_ON = r"(?P<on>[\w\u0900-\u097f]+)\s+(?:pe|par|mein|me|पे|पर|में)\s+"
OPEN_ON = re.compile(rf"(?i)^{_ON}{_THING}(?:\s+ko|\s+को)?\s+{_OPEN}{_END}$")
OPEN = re.compile(rf"(?i)^{_THING}(?:\s+ko|\s+को)?\s+{_OPEN}{_END}$")
SHUT = re.compile(rf"(?i)^{_THING}(?:\s+ko|\s+को)?\s+{_SHUT}{_END}$")
FIND = re.compile(rf"(?i)^{_ON}(?P<x>.{{2,80}}?)\s+{_FIND}{_END}$")
# "mera wala", "usko", "file": needs context, so not for here.
VAGUE = re.compile(r"(?i)\b(?:mera|meri|mere|usko|isko|use|ise|wo|woh|yeh|ye|wala|wali|naya|nayi|new|file|folder|tab|aur)\b"
                   r"|मेर[ाीे]|उसको|इसको|वाल[ाी]|नय[ाी]|फाइल|और")


def _name(w: str) -> str:
    return " ".join(APPS.get(x, x) for x in w.strip().split())


def english(text: str) -> str | None:
    """The same order in English, or None when it is not one of these."""
    s = re.sub(r"[।.!,]+", " ", text or "")
    s = re.sub(r"\s+", " ", re.sub(r"(?i)^\s*(?:(?:jan|jaan|जान|no|nahi+n?|nai|नहीं|अरे|arey?|accha|acha|अच्छा|ek kaam karo?|एक काम कर(?:ो|ें)?)\s+)+", "", s)).strip()
    s = re.sub(r"(?i)कमांड\s+प्रॉ?\S*|command\s+pro\S*", "cmd", s)
    if not s or len(s) > 90:
        return None
    if m := FIND.match(s):
        return None if VAGUE.search(m["on"]) else f"search {_name(m['on'])} for {_name(m['x'])}"
    if VAGUE.search(s):
        return None
    if m := OPEN_ON.match(s):
        return f"open {_name(m['x'])} in {_name(m['on'])}"
    if m := OPEN.match(s):
        return f"open {_name(m['x'])}"
    if m := SHUT.match(s):
        return f"close {_name(m['x'])}"
    return None
