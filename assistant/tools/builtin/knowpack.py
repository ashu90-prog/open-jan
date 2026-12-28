"""Reference answers: words, facts, conversions, puzzles. Mostly offline."""

from __future__ import annotations

import asyncio

import re
import unicodedata

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}

UA = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_know(reg: Registry, ctx) -> None:

    @reg.tool("define_word",
              "What a word means, how it is said, and examples -- from a free dictionary.",
              _obj({"word": STR}, ["word"]), Tier.SAFE)
    async def define_word(word: str) -> ToolResult:
        import httpx
        w = word.strip().split()[0] if word.strip() else ""
        if not w:
            return ToolResult(False, "give a word.")
        try:
            async with _client(timeout=20.0, headers=UA,
                                         follow_redirects=True) as c:
                r = await c.get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{w}")
        except Exception as e:
            return ToolResult(False, f"could not look it up: {e}")
        if r.status_code == 404:
            return ToolResult(False, f"{w!r} is not in the dictionary.")
        if r.status_code != 200:
            return ToolResult(False, f"the dictionary answered HTTP {r.status_code}.")
        try:
            entries = r.json()
        except Exception:
            return ToolResult(False, "the dictionary sent something unreadable.")
        body = []
        for entry in entries[:2]:
            head = entry.get("word", w)
            phon = entry.get("phonetic") or ""
            body.append(f"{head}  {phon}")
            for m in (entry.get("meanings") or [])[:4]:
                body.append(f"  ({m.get('partOfSpeech', '')})")
                for d in (m.get("definitions") or [])[:2]:
                    body.append(f"    {d.get('definition', '')}")
                    if d.get("example"):
                        body.append(f"      e.g. {d['example']}")
                syn = (m.get("synonyms") or [])[:6]
                if syn:
                    body.append(f"    similar: {', '.join(syn)}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("wikipedia",
              "The opening summary of a Wikipedia article -- enough to know what "
              "something is without opening a browser.",
              _obj({"topic": STR, "sentences": INT}, ["topic"]), Tier.SAFE)
    async def wikipedia(topic: str, sentences: int = 4) -> ToolResult:
        import httpx
        import urllib.parse
        slug = urllib.parse.quote(topic.strip().replace(" ", "_"))
        try:
            async with _client(timeout=20.0, headers=UA,
                                         follow_redirects=True) as c:
                r = await c.get("https://en.wikipedia.org/api/rest_v1/page/summary/"
                                + slug)
        except Exception as e:
            return ToolResult(False, f"could not reach Wikipedia: {e}")
        if r.status_code == 404:
            return ToolResult(False, f"Wikipedia has no article called {topic!r}.")
        if r.status_code == 403:
            # Wikipedia refuses this HTTP client from this machine, whatever
            # user-agent it sends -- the block is below the headers. Disguising
            # the client to get past it is not something to do, so say so.
            return ToolResult(False,
                              "Wikipedia is refusing automated requests from "
                              "this machine. Open the article instead:\n"
                              f"  https://en.wikipedia.org/wiki/"
                              f"{topic.strip().replace(' ', '_')}")
        if r.status_code != 200:
            return ToolResult(False, f"Wikipedia answered HTTP {r.status_code}.")
        d = r.json()
        if d.get("type") == "disambiguation":
            return ToolResult(False, f"{topic!r} could mean several things. "
                                     f"Be more specific.")
        text = d.get("extract", "")
        parts = re.split(r"(?<=[.!?])\s+", text)
        n = max(1, min(int(sentences), 12))
        return ToolResult(True, f"{d.get('title', topic)}\n"
                          + " ".join(parts[:n])
                          + f"\n\n{d.get('content_urls', {}).get('desktop', {}).get('page', '')}")

    @reg.tool("spell_check",
              "Words in a text that are probably misspelt, checked against the words "
              "already used on this machine plus a built-in list.",
              _obj({"text": STR}, ["text"]), Tier.SAFE)
    def spell_check(text: str) -> ToolResult:
        try:
            from ...desktop.spelling import check
            wrong = check(text[:20000])
        except Exception:
            wrong = None
        n = len(re.findall(r"[A-Za-z']{2,}", text))
        if wrong is not None:
            if not wrong:
                return ToolResult(True, f"{n} words, no spelling mistakes.")
            return ToolResult(True, f"{len(wrong)} to check in {n} words:\n" + "\n".join(
                f"  {w} -> {', '.join(h) or 'no suggestion'}" for w, h in wrong[:60]))
        # No Windows checker here: only flag words that look wrong.
        common = set("""the be to of and a in that have i it for not on with he as you do at
            this but his by from they we say her she or an will my one all would there their
            what so up out if about who get which go me when make can like time no just him
            know take people into year your good some could them see other than then now look
            only come its over think also back after use two how our work first well way even
            new want because any these give day most us is are was were been has had did does
            said made many such very through where much before right too own same tell does
            while should those both few those here own between under again never always
            each other every something nothing someone anything everyone""".split())
        words = re.findall(r"[A-Za-z']{2,}", text)
        suspects = []
        for w in words:
            lw = w.lower().strip("'")
            if lw in common or len(lw) <= 2:
                continue
            # Patterns that are nearly always typos.
            if re.search(r"(.)\1\1", lw) or re.search(r"[bcdfghjklmnpqrstvwxz]{5,}", lw) \
                    or not re.search(r"[aeiouy]", lw):
                suspects.append(w)
        if not suspects:
            return ToolResult(True, f"{len(words)} words; nothing looks obviously "
                                    f"misspelt. (This only catches typo-shaped "
                                    f"words, not real misspellings.)")
        return ToolResult(True, f"{len(suspects)} word(s) look like typos:\n"
                          + "\n".join(f"  {w}" for w in dict.fromkeys(suspects))
                          + "\n(shape-based, so check before trusting)")

    @reg.tool("roman_numerals",
              "Convert to or from Roman numerals.",
              _obj({"value": STR}, ["value"]), Tier.SAFE)
    def roman_numerals(value: str) -> ToolResult:
        v = value.strip().upper()
        table = [(1000, "M"), (900, "CM"), (500, "D"), (400, "CD"), (100, "C"),
                 (90, "XC"), (50, "L"), (40, "XL"), (10, "X"), (9, "IX"),
                 (5, "V"), (4, "IV"), (1, "I")]
        if v.isdigit():
            n = int(v)
            if not 1 <= n <= 3999:
                return ToolResult(False, "Roman numerals run from 1 to 3999.")
            out = ""
            for num, sym in table:
                while n >= num:
                    out += sym
                    n -= num
            return ToolResult(True, f"{value} = {out}")
        if not re.fullmatch(r"[MDCLXVI]+", v):
            return ToolResult(False, f"{value!r} is neither a number nor a "
                                     f"Roman numeral.")
        vals = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
        total, prev = 0, 0
        for ch in reversed(v):
            cur = vals[ch]
            total += cur if cur >= prev else -cur
            prev = max(prev, cur)
        return ToolResult(True, f"{v} = {total}")

    @reg.tool("morse_code", "Convert text to Morse code, or Morse back to text.",
              _obj({"text": STR}, ["text"]), Tier.SAFE)
    def morse_code(text: str) -> ToolResult:
        table = {
            "a": ".-", "b": "-...", "c": "-.-.", "d": "-..", "e": ".", "f": "..-.",
            "g": "--.", "h": "....", "i": "..", "j": ".---", "k": "-.-", "l": ".-..",
            "m": "--", "n": "-.", "o": "---", "p": ".--.", "q": "--.-", "r": ".-.",
            "s": "...", "t": "-", "u": "..-", "v": "...-", "w": ".--", "x": "-..-",
            "y": "-.--", "z": "--..", "0": "-----", "1": ".----", "2": "..---",
            "3": "...--", "4": "....-", "5": ".....", "6": "-....", "7": "--...",
            "8": "---..", "9": "----.", ".": ".-.-.-", ",": "--..--", "?": "..--..",
            "/": "-..-.", "-": "-....-",
            "@": ".--.-.", "!": "-.-.--", "'": ".----.", ":": "---...", "=": "-...-", "+": ".-.-.", "(": "-.--.", ")": "-.--.-",
        }
        back = {v: k for k, v in table.items()}
        if set(text.strip()) <= set(".- /"):
            words = text.strip().split("/")
            out = " ".join("".join(back.get(c, "?") for c in w.split())
                           for w in words)
            return ToolResult(True, out.strip())
        out = " ".join(table.get(c, "") for c in text.lower() if c in table or c == " ")
        return ToolResult(True, re.sub(r"\s{2,}", " / ", out).strip())

    @reg.tool("element_info",
              "A chemical element by name, symbol or atomic number -- for chemistry "
              "homework.",
              _obj({"which": STR}, ["which"]), Tier.SAFE)
    def element_info(which: str) -> ToolResult:
        # The first twenty plus the ones that come up most: enough for school
        # chemistry without shipping a database.
        E = [
            ("H", "Hydrogen", 1.008, 1, "non-metal"),
            ("He", "Helium", 4.003, 18, "noble gas"),
            ("Li", "Lithium", 6.94, 1, "alkali metal"),
            ("Be", "Beryllium", 9.012, 2, "alkaline earth"),
            ("B", "Boron", 10.81, 13, "metalloid"),
            ("C", "Carbon", 12.011, 14, "non-metal"),
            ("N", "Nitrogen", 14.007, 15, "non-metal"),
            ("O", "Oxygen", 15.999, 16, "non-metal"),
            ("F", "Fluorine", 18.998, 17, "halogen"),
            ("Ne", "Neon", 20.180, 18, "noble gas"),
            ("Na", "Sodium", 22.990, 1, "alkali metal"),
            ("Mg", "Magnesium", 24.305, 2, "alkaline earth"),
            ("Al", "Aluminium", 26.982, 13, "post-transition metal"),
            ("Si", "Silicon", 28.085, 14, "metalloid"),
            ("P", "Phosphorus", 30.974, 15, "non-metal"),
            ("S", "Sulfur", 32.06, 16, "non-metal"),
            ("Cl", "Chlorine", 35.45, 17, "halogen"),
            ("Ar", "Argon", 39.948, 18, "noble gas"),
            ("K", "Potassium", 39.098, 1, "alkali metal"),
            ("Ca", "Calcium", 40.078, 2, "alkaline earth"),
            ("Fe", "Iron", 55.845, 8, "transition metal"),
            ("Cu", "Copper", 63.546, 11, "transition metal"),
            ("Zn", "Zinc", 65.38, 12, "transition metal"),
            ("Ag", "Silver", 107.868, 11, "transition metal"),
            ("Sn", "Tin", 118.710, 14, "post-transition metal"),
            ("I", "Iodine", 126.904, 17, "halogen"),
            ("Pt", "Platinum", 195.084, 10, "transition metal"),
            ("Au", "Gold", 196.967, 11, "transition metal"),
            ("Hg", "Mercury", 200.592, 12, "transition metal"),
            ("Pb", "Lead", 207.2, 14, "post-transition metal"),
            ("U", "Uranium", 238.029, 3, "actinide"),
        ]
        q = which.strip().lower()
        for i, (sym, name, mass, group, kind) in enumerate(E, 1):
            num = i if i <= 20 else {"Fe": 26, "Cu": 29, "Zn": 30, "Ag": 47,
                                     "Sn": 50, "I": 53, "Pt": 78, "Au": 79,
                                     "Hg": 80, "Pb": 82, "U": 92}.get(sym, i)
            if q in (sym.lower(), name.lower(), str(num)):
                return ToolResult(True,
                                  f"{name} ({sym})\n"
                                  f"  atomic number: {num}\n"
                                  f"  atomic mass:   {mass}\n"
                                  f"  group:         {group}\n"
                                  f"  type:          {kind}")
        return ToolResult(False, f"{which!r} is not in this table. It covers the "
                                 f"first twenty elements plus the common metals.")

    @reg.tool("prime_check",
              "Whether a number is prime, and its factors if it is not.",
              _obj({"number": INT}, ["number"]), Tier.SAFE)
    def prime_check(number: int) -> ToolResult:
        n = int(number)
        if n < 2:
            return ToolResult(True, f"{n} is not prime (primes start at 2).")
        if n > 10 ** 12:
            return ToolResult(False, "that number is too large to factor here.")
        f = []
        m, d = n, 2
        while d * d <= m:
            while m % d == 0:
                f.append(d)
                m //= d
            d += 1 if d == 2 else 2
        if m > 1:
            f.append(m)
        if len(f) == 1:
            return ToolResult(True, f"{n} is prime.")
        from collections import Counter
        c = Counter(f)
        pretty = " x ".join(f"{p}^{e}" if e > 1 else str(p)
                            for p, e in sorted(c.items()))
        return ToolResult(True, f"{n} is not prime.\n  {n} = {pretty}\n"
                                f"  factors: {', '.join(str(x) for x in sorted(c))}")

    @reg.tool("solve_quadratic",
              "Solve ax^2 + bx + c = 0, showing the discriminant and what it means.",
              _obj({"a": NUM, "b": NUM, "c": NUM}, ["a", "b", "c"]), Tier.SAFE)
    def solve_quadratic(a: float, b: float, c: float) -> ToolResult:
        import math
        a, b, c = float(a), float(b), float(c)
        if a == 0:
            if b == 0:
                return ToolResult(False, "with a and b both zero this is not an "
                                         "equation in x.")
            return ToolResult(True, f"a is 0, so this is linear: "
                                    f"x = {-c / b:.6g}")
        d = b * b - 4 * a * c
        body = [f"{a:g}x^2 + {b:g}x + {c:g} = 0",
                f"  discriminant = {b:g}^2 - 4({a:g})({c:g}) = {d:g}"]
        if d > 0:
            r = math.sqrt(d)
            body.append(f"  positive, so two real roots:")
            body.append(f"    x = {(-b + r) / (2 * a):.6g}  and  "
                        f"x = {(-b - r) / (2 * a):.6g}")
        elif d == 0:
            body.append(f"  zero, so one repeated root:")
            body.append(f"    x = {-b / (2 * a):.6g}")
        else:
            r = math.sqrt(-d)
            body.append(f"  negative, so no real roots. Complex:")
            body.append(f"    x = {-b / (2 * a):.6g} +/- {r / (2 * a):.6g}i")
        return ToolResult(True, "\n".join(body))

    @reg.tool("describe_character",
              "What a character actually is -- its name, code point and category. For "
              "tracking down the invisible thing breaking a file.",
              _obj({"text": STR}, ["text"]), Tier.SAFE)
    def describe_character(text: str) -> ToolResult:
        if not text:
            return ToolResult(False, "give some text.")
        body = [f"{len(text)} character(s):"]
        odd = 0
        for ch in text[:40]:
            cat = unicodedata.category(ch)
            try:
                name = unicodedata.name(ch)
            except ValueError:
                name = "(no name)"
            flag = ""
            if cat.startswith("C") or ch in " ​‎‏﻿":
                flag = "   <- invisible or control; often the cause of trouble"
                odd += 1
            body.append(f"  {ch!r:<8} U+{ord(ch):04X}  {cat}  {name}{flag}")
        if odd:
            body.append(f"\n{odd} character(s) are invisible or control codes.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("country_info",
              "Facts about a country: capital, region, population, area, GDP, life expectancy.",
              _obj({"name": STR}, ["name"]), Tier.SAFE)
    async def country_info(name: str) -> ToolResult:
        from ...caps.core import Bad
        from ...caps.live import country_facts
        try:
            return ToolResult(True, await asyncio.to_thread(country_facts, name))
        except Bad as e:
            return ToolResult(False, str(e))
