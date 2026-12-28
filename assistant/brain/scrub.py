"""Redact secrets before anything is sent to a remote model.

Taken from OpenUltron, and worth having regardless of provider: the assistant
reads the owner's files, shells and screen, so a key or an OTP can walk into a
prompt by accident. Redaction happens at the router boundary, which is the last
place everything funnels through.

This is a safety net, not a guarantee -- it catches shaped secrets, not a
password that looks like an ordinary word. The real protection is the deny_globs
in permissions, which stop the file being read at all.
"""

from __future__ import annotations

import os
import re

PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("api-key", re.compile(r"\b(sk-[A-Za-z0-9_\-]{16,}|sk-ant-[A-Za-z0-9_\-]{16,})\b")),
    ("api-key", re.compile(r"\b(gsk_|xai-|AIza)[A-Za-z0-9_\-]{16,}\b")),
    ("api-key", re.compile(r"\bagm_[A-Za-z0-9_\-]{16,}\b")),
    # Google AI Studio keys start AQ. and are not caught by the AIza pattern.
    # This is the shape of the key that was pasted into a chat on 21 December
    # and had to be rotated, so a tool result carrying it must never leave
    # the machine unredacted.
    ("api-key", re.compile(r"\bAQ\.[A-Za-z0-9_\-]{20,}")),
    ("api-key", re.compile(r"\bhf_[A-Za-z0-9]{30,}\b")),
    ("api-key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("token", re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{10,}")),
    ("token", re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}")),
    ("token", re.compile(r"\b(gh[pousr]_[A-Za-z0-9]{16,})\b")),
    ("bearer", re.compile(r"(?i)\b(bearer\s+)[A-Za-z0-9._\-]{20,}")),
    ("private-key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z ]*PRIVATE KEY-----")),
    ("assignment", re.compile(r"(?i)\b([A-Z0-9_]*(?:KEY|TOKEN|SECRET|PASSWORD|PASSWD|CREDENTIAL)[A-Z0-9_]*)\s*[=:]\s*['\"]?([^\s'\"]{8,})")),
    ("card", re.compile(r"\b(?:\d[ -]*?){13,19}\b")),
    ("otp", re.compile(r"(?i)\b(?:otp|code)\D{0,12}\b(\d{4,8})\b")),
]


_NAMES = re.compile(r"KEY|TOKEN|SECRET|PASSW|LOGIN|TELEGRAM_BOT")
# Jan's own accounts. A command it writes has no business with them: there are tools for posting and sending.
OWN = re.compile(r"^(?:BUFFER_|INSTAGRAM_|YOUTUBE_|KAGGLE_|JAN_TELEGRAM)")


def hide(text: str) -> str:
    """Take out the very keys Jan holds, whatever they look like and wherever they turn up."""
    for name, value in list(os.environ.items()):
        if len(value) >= 16 and _NAMES.search(name) and not re.search(r"[\\/\s]", value):
            for v in (value, *(x for x in value.split("|") if "|" in value and len(x) >= 16)):
                if v in text:
                    text = text.replace(v, f"[{name} hidden]")
    return text


def without_keys() -> dict[str, str]:
    """The environment for a command somebody wrote: without the keys of the owner's accounts."""
    return {k: v for k, v in os.environ.items() if not OWN.search(k)}


def scrub(text: str) -> tuple[str, list[str]]:
    """Return (redacted_text, list_of_kinds_found)."""
    if not text:
        return text, []
    found: list[str] = []
    out = hide(text)
    for kind, rx in PATTERNS:
        if kind == "card":
            def _card(m: re.Match) -> str:
                digits = re.sub(r"\D", "", m.group(0))
                if not 13 <= len(digits) <= 19 or not _luhn(digits):
                    return m.group(0)
                found.append(kind)
                return "[REDACTED-CARD]"
            out = rx.sub(_card, out)
            continue
        if kind == "assignment":
            def _assign(m: re.Match) -> str:
                found.append(kind)
                return f"{m.group(1)}=[REDACTED]"
            out = rx.sub(_assign, out)
            continue
        if rx.search(out):
            found.append(kind)
            out = rx.sub(lambda m: f"[REDACTED-{kind.upper()}]", out)
    return out, sorted(set(found))


def _luhn(digits: str) -> bool:
    total, alt = 0, False
    for ch in reversed(digits):
        d = ord(ch) - 48
        if alt:
            d *= 2
            if d > 9:
                d -= 9
        total += d
        alt = not alt
    return total % 10 == 0
