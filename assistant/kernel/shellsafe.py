"""Putting values into PowerShell commands without letting them become code.

Jan builds PowerShell from f-strings in a number of places, and the values
going in come from a language model -- which in turn reads web pages, files
and screens that Jan did not write. A service name of

    x'; Write-Output INJECTED; #

closes the quote the command opened and runs whatever follows. That was
demonstrated working against restart_service before this module existed.

PowerShell's own escape inside a single-quoted string is to double the
quote, so 'it''s' is the text "it's" and nothing else. Everything here uses
that, and the stricter helpers refuse values that have no business being in
a command at all.
"""

from __future__ import annotations

import re

# A name Windows would actually accept for a service, task or network. Being
# strict here is cheaper than being clever: anything outside this set is
# rejected rather than escaped.
SAFE_NAME = re.compile(r"^[A-Za-z0-9 ._\-()+&#@!]{1,128}$")


def ps_literal(value: object) -> str:
    """A PowerShell single-quoted literal for *value*, safe to interpolate.

    Doubling an embedded quote is PowerShell's documented escape, and inside
    a single-quoted string nothing else is special -- no $variable expansion,
    no backtick escapes, no subexpressions.
    """
    text = "" if value is None else str(value)
    # A null or newline cannot appear in a single-quoted literal usefully and
    # is never wanted in a command; drop them rather than pass them through.
    text = text.replace("\x00", "").replace("\r", "").replace("\n", " ")
    return "'" + text.replace("'", "''") + "'"


def ps_name(value: object, what: str = "name") -> str:
    """A literal for a Windows object name, or raise if it is not one.

    Used where the value names a service, scheduled task or network: these
    have a known shape, so a value outside it is a mistake or an attempt at
    something, and either way should stop here.
    """
    text = "" if value is None else str(value).strip()
    if not SAFE_NAME.fullmatch(text):
        raise ValueError(
            f"{what} {text[:60]!r} contains characters that are not allowed "
            f"here. Letters, digits, spaces and . _ - ( ) + & # @ ! only.")
    return ps_literal(text)


def ps_path(value: object) -> str:
    """A literal for a filesystem path, with the obvious nonsense refused."""
    text = "" if value is None else str(value)
    if "\x00" in text or "\n" in text or "\r" in text:
        raise ValueError("a path cannot contain line breaks or null bytes.")
    return ps_literal(text)


def ps_int(value: object, low: int | None = None,
           high: int | None = None) -> str:
    """A number for a command, checked to actually be one and in range."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{value!r} is not a whole number.") from None
    if low is not None and n < low:
        raise ValueError(f"{n} is below the minimum of {low}.")
    if high is not None and n > high:
        raise ValueError(f"{n} is above the maximum of {high}.")
    return str(n)
