"""Small utilities. Each is short because the job is small, not because it is
half-done: these are the things that are only worth having if they are
instant."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json
import os
import re
import secrets
import unicodedata
import urllib.parse
import uuid
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


# Letters with their vowel signs: \w alone cuts a Hindi word at every matra.
WORDS = re.compile(r"[\w\u0900-\u0963\u0980-\u0DFF']+")


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_util(reg: Registry, ctx) -> None:

    @reg.tool("url_encode", "Percent-encode or decode text for a URL or query string.",
              _obj({"text": STR, "decode": BOOL}, ["text"]), Tier.SAFE)
    def url_encode(text: str, decode: bool = False) -> ToolResult:
        if decode:
            return ToolResult(True, urllib.parse.unquote_plus(text))
        return ToolResult(True, urllib.parse.quote(text, safe=""))

    @reg.tool("parse_url", "Break a URL into its parts, including query parameters.",
              _obj({"url": STR}, ["url"]), Tier.SAFE)
    def parse_url(url: str) -> ToolResult:
        url = url.strip()
        if m := re.match(r"(mailto|tel|sms):([^?]+)", url, re.I):
            return ToolResult(True, f"  scheme:   {m[1].lower()}\n  to:       {m[2]}")
        u = urllib.parse.urlparse(url if "://" in url else "https://" + url)
        body = [f"  scheme:   {u.scheme}", f"  host:     {u.hostname or '(none)'}"]
        if u.port:
            body.append(f"  port:     {u.port}")
        body.append(f"  path:     {u.path or '/'}")
        if u.fragment:
            body.append(f"  fragment: {u.fragment}")
        params = urllib.parse.parse_qs(u.query)
        if params:
            body.append(f"  query ({len(params)} parameter(s)):")
            for k, v in params.items():
                body.append(f"    {k} = {', '.join(v)[:90]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("make_uuid", "Generate unique identifiers.",
              _obj({"count": INT, "short": BOOL}), Tier.SAFE)
    def make_uuid(count: int = 1, short: bool = False) -> ToolResult:
        n = max(1, min(int(count), 50))
        out = [(uuid.uuid4().hex[:12] if short else str(uuid.uuid4()))
               for _ in range(n)]
        return ToolResult(True, "\n".join(f"  {u}" for u in out))

    @reg.tool("hash_text", "Hash a piece of text with any common algorithm.",
              _obj({"text": STR, "algorithm": STR}, ["text"]), Tier.SAFE)
    def hash_text(text: str, algorithm: str = "sha256") -> ToolResult:
        alg = algorithm.lower().replace("-", "")
        if alg not in hashlib.algorithms_available:
            return ToolResult(False, f"unknown algorithm {algorithm!r}. "
                                     f"Try sha256, sha1, md5, blake2b.")
        h = hashlib.new(alg, text.encode("utf-8"))
        return ToolResult(True, f"{alg} of {len(text)} characters:\n  "
                          + h.hexdigest())

    @reg.tool("timestamp_convert",
              "Convert between a unix timestamp and a readable date, either way.",
              _obj({"value": STR}, ["value"]), Tier.SAFE)
    def timestamp_convert(value: str) -> ToolResult:
        v = value.strip()
        if re.fullmatch(r"-?\d{1,14}", v) and not re.fullmatch(r"(19|20)\d\d((0\d|1[0-2])([0-2]\d|3[01]))?", v):
            n = int(v)
            if n > 10 ** 12:
                n //= 1000          # milliseconds
            utc = datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(seconds=n)     # below 0 works too
            dt = utc.astimezone()
            return ToolResult(True, f"  {n}\n"
                                    f"  local: {dt:%Y-%m-%d %H:%M:%S} ({dt:%A})\n"
                                    f"  UTC:   {utc:%Y-%m-%d %H:%M:%S}")
        for fmt in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d",
                    "%d/%m/%Y", "%d %b %Y"):
            try:
                dt = datetime.strptime(v, fmt)
                return ToolResult(True, f"  {v}\n"
                                        f"  unix:   {int(dt.timestamp())}\n"
                                        f"  millis: {int(dt.timestamp() * 1000)}")
            except ValueError:
                continue
        return ToolResult(False, f"could not read {value!r} as either a "
                                 f"timestamp or a date.")

    @reg.tool("colour_convert",
              "Convert a colour between hex, RGB and HSL, and say what it looks like.",
              _obj({"colour": STR}, ["colour"]), Tier.SAFE)
    def colour_convert(colour: str) -> ToolResult:
        import colorsys
        c = colour.strip().lstrip("#")
        rgb = None
        try:
            from PIL import ImageColor
            c = "%02x%02x%02x" % ImageColor.getrgb(c.lower().replace(" ", ""))[:3] if c.isalpha() or " " in c and "," not in c else c
        except ValueError:
            pass
        if re.fullmatch(r"[0-9a-fA-F]{6}", c):
            rgb = tuple(int(c[i:i + 2], 16) for i in (0, 2, 4))
        elif re.fullmatch(r"[0-9a-fA-F]{3}", c):
            rgb = tuple(int(ch * 2, 16) for ch in c)
        else:
            nums = [int(x) for x in re.findall(r"\d+", colour)]
            if len(nums) >= 3:
                rgb = tuple(min(255, n) for n in nums[:3])
        if rgb is None:
            return ToolResult(False, f"could not read {colour!r} as a colour. "
                                     f"Try '#1a2b3c' or '26,43,60'.")
        h, l, s = colorsys.rgb_to_hls(*[v / 255 for v in rgb])
        lum = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255
        return ToolResult(True,
                          f"  hex:  #{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}\n"
                          f"  rgb:  {rgb}\n"
                          f"  hsl:  {h * 360:.0f}deg {s * 100:.0f}% {l * 100:.0f}%\n"
                          f"  it is {'light' if lum > 0.55 else 'dark' if lum < 0.3 else 'mid-tone'}; "
                          f"use {'dark' if lum > 0.55 else 'light'} text on it")

    @reg.tool("escape_text",
              "Escape or unescape text for JSON, HTML, a shell, or a regular expression.",
              _obj({"text": STR, "kind": STR, "unescape": BOOL},
                   ["text", "kind"]), Tier.SAFE)
    def escape_text(text: str, kind: str, unescape: bool = False) -> ToolResult:
        k = kind.lower()
        try:
            if k == "json":
                out = (json.loads(text) if unescape
                       else json.dumps(text)[1:-1])
            elif k == "html":
                import html as _h
                out = _h.unescape(text) if unescape else _h.escape(text)
            elif k in ("regex", "re"):
                out = text if unescape else re.escape(text)
            elif k in ("shell", "powershell", "ps"):
                from ...kernel.shellsafe import ps_literal
                out = text if unescape else ps_literal(text)
            else:
                return ToolResult(False, f"unknown kind {kind!r}. "
                                         f"Try json, html, regex, shell.")
        except Exception as e:
            return ToolResult(False, f"could not {'unescape' if unescape else 'escape'} it: {e}")
        return ToolResult(True, str(out))

    @reg.tool("word_count_target",
              "How far a piece of writing is from a word-count target, and what is left.",
              _obj({"text": STR, "path": STR, "target": INT}, ["target"]), Tier.SAFE)
    def word_count_target(target: int, text: str = "", path: str = "") -> ToolResult:
        if path:
            p = Path(path)
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            text = p.read_text(encoding="utf-8", errors="replace")
        words = len(re.findall(r"[\w'-]+", text or ""))
        t = max(1, int(target))
        pct = words / t * 100
        bar = "█" * int(min(pct, 100) / 5) + "·" * (20 - int(min(pct, 100) / 5))
        gap = t - words
        return ToolResult(True,
                          f"  [{bar[:20]}] {pct:.0f}%\n"
                          f"  {words:,} of {t:,} words\n"
                          + (f"  {gap:,} to go" if gap > 0 else
                             f"  {-gap:,} over the target"))

    @reg.tool("random_choice_weighted",
              "Choose between options with different likelihoods -- 'tea 3, coffee 1'.",
              _obj({"options": STR, "count": INT}, ["options"]), Tier.SAFE)
    def random_choice_weighted(options: str, count: int = 1) -> ToolResult:
        rows = []
        for part in re.split(r"[,\n]", options):
            part = part.strip()
            if not part:
                continue
            m = re.search(r"(\d+(?:\.\d+)?)\s*$", part)
            weight = float(m.group(1)) if m else 1.0
            label = (part[:m.start()] if m else part).strip(" :=") or part
            rows.append((label, weight))
        if not rows:
            return ToolResult(False, "give options like 'tea 3, coffee 1'.")
        total = sum(w for _l, w in rows)
        picks = []
        for _ in range(max(1, min(int(count), 20))):
            r = secrets.randbelow(10 ** 6) / 10 ** 6 * total
            acc = 0.0
            for label, w in rows:
                acc += w
                if r <= acc:
                    picks.append(label)
                    break
        body = [f"picked: {', '.join(picks)}", "", "the odds were:"]
        for label, w in rows:
            body.append(f"  {label[:28]:<28} {w / total * 100:5.1f}%")
        return ToolResult(True, "\n".join(body))

    @reg.tool("diff_json",
              "What differs between two JSON documents, by key path.",
              _obj({"left": STR, "right": STR}, ["left", "right"]), Tier.SAFE)
    def diff_json(left: str, right: str) -> ToolResult:
        def _read(s: str):
            p = Path(s)
            if p.is_file():
                s = p.read_text(encoding="utf-8", errors="replace")
            return json.loads(s)
        try:
            a, b = _read(left), _read(right)
        except Exception as e:
            return ToolResult(False, f"could not read both as JSON: {e}")
        diffs: list[str] = []

        def walk(x, y, path=""):
            if type(x) is not type(y):
                diffs.append(f"  {path or '(root)'}: {type(x).__name__} -> "
                             f"{type(y).__name__}")
                return
            if isinstance(x, dict):
                for k in sorted(set(x) | set(y)):
                    p2 = f"{path}.{k}" if path else k
                    if k not in x:
                        diffs.append(f"  + {p2} = {str(y[k])[:60]}")
                    elif k not in y:
                        diffs.append(f"  - {p2} (was {str(x[k])[:60]})")
                    else:
                        walk(x[k], y[k], p2)
            elif isinstance(x, list):
                if len(x) != len(y):
                    diffs.append(f"  {path}: {len(x)} items -> {len(y)} items")
                for i in range(min(len(x), len(y))):
                    walk(x[i], y[i], f"{path}[{i}]")
            elif x != y:
                diffs.append(f"  {path}: {str(x)[:50]} -> {str(y)[:50]}")

        walk(a, b)
        if not diffs:
            return ToolResult(True, "the two are identical.")
        return ToolResult(True, f"{len(diffs)} difference(s):\n"
                          + "\n".join(diffs[:60]))

    @reg.tool("pretty_bytes",
              "Turn byte counts into readable sizes, and back again.",
              _obj({"value": STR}, ["value"]), Tier.SAFE)
    def pretty_bytes(value: str) -> ToolResult:
        v = value.strip().lower()
        m = re.match(r"([\d.]+)\s*(b|kb|mb|gb|tb|kib|mib|gib|tib)?$", v)
        if not m:
            return ToolResult(False, "give a number, optionally with a unit.")
        num = float(m.group(1))
        unit = (m.group(2) or "b").rstrip("i" "b") + "b"
        mult = {"b": 1, "kb": 1024, "mb": 1024 ** 2, "gb": 1024 ** 3,
                "tb": 1024 ** 4}.get(unit, 1)
        total = num * mult
        out = []
        n = total
        for u in ("B", "KB", "MB", "GB", "TB"):
            out.append(f"  {n:,.2f} {u}")
            n /= 1024
        return ToolResult(True, f"{value} =\n" + "\n".join(out)
                          + f"\n  {int(total):,} bytes exactly")

    @reg.tool("slugify",
              "Turn a title into a safe file name or URL slug.",
              _obj({"text": STR, "for_filename": BOOL}, ["text"]), Tier.SAFE)
    def slugify(text: str, for_filename: bool = False) -> ToolResult:
        s = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
        if for_filename:
            # Windows forbids these outright, and a trailing dot or space breaks
            # explorer in ways that are hard to undo.
            s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", s).strip(" .")
            s = re.sub(r"\s+", " ", s)[:120] or "untitled"
            reserved = {"CON", "PRN", "AUX", "NUL"} | {
                f"{p}{i}" for p in ("COM", "LPT") for i in range(1, 10)}
            if s.upper().split(".")[0] in reserved:
                s = "_" + s
        else:
            s = re.sub(r"[^a-zA-Z0-9]+", "-", s).strip("-").lower()[:80]
            if not s:                          # Hindi and the like: keep the letters themselves
                s = "-".join(WORDS.findall(text.lower()))[:80]
        return ToolResult(True, s or "untitled")

    @reg.tool("line_endings",
              "Check or change a file's line endings between Windows and Unix style -- "
              "the cause of a whole class of odd diffs.",
              _obj({"path": STR, "to": STR}, ["path"]), Tier.WRITE)
    def line_endings(path: str, to: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        data = p.read_bytes()
        crlf = data.count(b"\r\n")
        lf = data.count(b"\n") - crlf
        cr = data.count(b"\r") - crlf
        if not to:
            kind = ("Windows (CRLF)" if crlf and not lf else
                    "Unix (LF)" if lf and not crlf else
                    "mixed -- this is what makes diffs look wrong"
                    if crlf and lf else "no line endings")
            return ToolResult(True, f"{p.name}: {kind}\n"
                                    f"  CRLF {crlf:,}, LF {lf:,}, CR {cr:,}")
        t = to.lower()
        if t in ("lf", "unix"):
            new = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n")
        elif t in ("crlf", "windows", "dos"):
            new = data.replace(b"\r\n", b"\n").replace(b"\r", b"\n") \
                .replace(b"\n", b"\r\n")
        else:
            return ToolResult(False, f"unknown style {to!r}. Try lf or crlf.")
        if new == data:
            return ToolResult(True, f"{p.name} already uses {t}.")
        p.write_bytes(new)
        return ToolResult(True, f"{p.name} converted to {t} "
                                f"({len(data):,} -> {len(new):,} bytes).")

    @reg.tool("detect_encoding",
              "What text encoding a file actually uses, and whether it has a byte-order "
              "mark. For files that open as gibberish.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    def detect_encoding(path: str) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        head = p.read_bytes()[:65536]
        boms = [(b"\xef\xbb\xbf", "UTF-8 with BOM"),
                (b"\xff\xfe\x00\x00", "UTF-32 LE"),
                (b"\x00\x00\xfe\xff", "UTF-32 BE"),
                (b"\xff\xfe", "UTF-16 LE"), (b"\xfe\xff", "UTF-16 BE")]
        for sig, name in boms:
            if head.startswith(sig):
                return ToolResult(True, f"{p.name}: {name}\n"
                                        f"  A byte-order mark is why some "
                                        f"parsers choke on the first character.")
        for enc in ("utf-8", "cp1252", "latin-1"):
            try:
                head.decode(enc)
                note = ("" if enc == "utf-8" else
                        f"\n  Not valid UTF-8, so it is probably {enc} from an "
                        f"older program.")
                return ToolResult(True, f"{p.name}: {enc}, no BOM{note}")
            except UnicodeDecodeError:
                continue
        nulls = head.count(0)
        return ToolResult(False, f"{p.name} does not decode as text "
                                 f"({nulls} null bytes in the first "
                                 f"{len(head):,}) -- it is probably binary.")

    @reg.tool("base_encode",
              "Encode or decode text as base64, base32, or hex.",
              _obj({"text": STR, "kind": STR, "decode": BOOL}, ["text"]), Tier.SAFE)
    def base_encode(text: str, kind: str = "base64",
                    decode: bool = False) -> ToolResult:
        k = kind.lower().replace("-", "")
        fns = {"base64": (base64.b64encode, base64.b64decode),
               "base32": (base64.b32encode, base64.b32decode),
               "base16": (base64.b16encode, base64.b16decode),
               "hex": (base64.b16encode, base64.b16decode),
               "url": (base64.urlsafe_b64encode, base64.urlsafe_b64decode)}
        if k not in fns:
            return ToolResult(False, f"unknown kind {kind!r}. "
                                     f"Try: {', '.join(fns)}")
        enc, dec = fns[k]
        try:
            if decode:
                data = "".join(text.split())
                if k in ("base64", "url"):
                    data += "=" * (-len(data) % 4)
                    if not re.fullmatch(r"[A-Za-z0-9+/_=-]*", data):
                        return ToolResult(False, "that is not valid base64.")
                if k in ("base16", "hex"):
                    data = data.upper()
                out = dec(data.encode()).decode("utf-8", "replace")
            else:
                out = enc(text.encode("utf-8")).decode()
        except (binascii.Error, ValueError) as e:
            return ToolResult(False, f"that is not valid {k}: {e}")
        return ToolResult(True, out)

    @reg.tool("count_characters",
              "Exact counts for a piece of text -- characters with and without spaces, "
              "words, lines -- for a limit that has to be met.",
              _obj({"text": STR}, ["text"]), Tier.SAFE)
    def count_characters(text: str) -> ToolResult:
        chars = len(text)
        no_space = len(re.sub(r"\s", "", text))
        words = len(re.findall(r"[\w'-]+", text))
        lines = len(text.splitlines()) or (1 if text else 0)
        sentences = len([s for s in re.split(r"[.!?]+", text) if s.strip()])
        limits = []
        for name, cap in (("a tweet", 280), ("an SMS", 160),
                          ("a meta description", 160),
                          ("a YouTube title", 100)):
            if chars <= cap:
                limits.append(f"fits {name} ({cap})")
            else:
                limits.append(f"{chars - cap} over {name} ({cap})")
        return ToolResult(True,
                          f"  characters:        {chars:,}\n"
                          f"  without spaces:    {no_space:,}\n"
                          f"  words:             {words:,}\n"
                          f"  lines:             {lines:,}\n"
                          f"  sentences:         {sentences:,}\n"
                          + "\n".join(f"  {l}" for l in limits))

    @reg.tool("temp_folder",
              "A clean scratch folder for work in progress, and a way to empty it.",
              _obj({"clear": BOOL}), Tier.WRITE)
    def temp_folder(clear: bool = False) -> ToolResult:
        import shutil
        d = Path.home() / "Documents" / "jan-scratch"
        d.mkdir(parents=True, exist_ok=True)
        files = [p for p in d.rglob("*") if p.is_file()]
        total = sum(p.stat().st_size for p in files)
        if clear:
            for p in d.iterdir():
                try:
                    shutil.rmtree(p) if p.is_dir() else p.unlink()
                except OSError:
                    continue
            return ToolResult(True, f"cleared {len(files)} file(s) "
                                    f"({total / 1024**2:.1f} MB) from {d}")
        return ToolResult(True, f"{d}\n  {len(files)} file(s), "
                                f"{total / 1024**2:.1f} MB\n"
                                f"  Safe to write working files here; "
                                f"clear it when done.")

    @reg.tool("random_name",
              "Generate readable names for files, branches or test data.",
              _obj({"count": INT, "style": STR}), Tier.SAFE)
    def random_name(count: int = 5, style: str = "words") -> ToolResult:
        adjectives = ("amber bright calm clever copper crisp deep eager fair "
                      "gentle glad keen light mellow noble plain quick quiet "
                      "rapid sharp silver smooth solid steady swift true warm "
                      "wise").split()
        nouns = ("anchor arrow badger basin beacon branch bridge cedar cliff "
                 "cove crane delta ember falcon fern forest harbour hazel "
                 "heron lantern meadow orchard otter pebble quarry ridge "
                 "river rowan summit thicket thistle vale willow").split()
        n = max(1, min(int(count), 50))
        out = []
        for _ in range(n):
            a = secrets.choice(adjectives)
            b = secrets.choice(nouns)
            if style.lower().startswith("slug"):
                out.append(f"{a}-{b}")
            elif style.lower().startswith("camel"):
                out.append(a + b.capitalize())
            else:
                out.append(f"{a}-{b}-{secrets.randbelow(900) + 100}")
        return ToolResult(True, "\n".join(f"  {o}" for o in out))

    @reg.tool("validate_json_schema",
              "Check JSON has the keys and types it should -- give the required shape as "
              "a simple map of key to type.",
              _obj({"text": STR, "shape": STR}, ["text", "shape"]), Tier.SAFE)
    def validate_json_schema(text: str, shape: str) -> ToolResult:
        try:
            data = json.loads(Path(text).read_text(encoding="utf-8")
                              if Path(text).is_file() else text)
        except Exception as e:
            return ToolResult(False, f"the data is not valid JSON: {e}")
        try:
            want = json.loads(shape)
        except Exception as e:
            return ToolResult(False, f"the shape is not valid JSON: {e}")
        if not isinstance(want, dict):
            return ToolResult(False, "the shape has to be an object of "
                                     "key -> type.")
        kinds = {"string": str, "number": (int, float), "integer": int,
                 "boolean": bool, "array": list, "object": dict}
        rows = [data] if isinstance(data, dict) else (
            data if isinstance(data, list) else [])
        if not rows:
            return ToolResult(False, "the data is neither an object nor a list.")
        problems = []
        for i, rec in enumerate(rows[:500]):
            if not isinstance(rec, dict):
                problems.append(f"  item {i} is not an object")
                continue
            for key, kind in want.items():
                want_type = kinds.get(str(kind).lower())
                if key not in rec:
                    problems.append(f"  item {i}: {key!r} is missing")
                elif want_type and not isinstance(rec[key], want_type):
                    problems.append(f"  item {i}: {key!r} is "
                                    f"{type(rec[key]).__name__}, expected {kind}")
        if not problems:
            return ToolResult(True, f"all {len(rows)} record(s) match the shape.")
        return ToolResult(False, f"{len(problems)} problem(s) in {len(rows)} "
                                 f"record(s):\n" + "\n".join(problems[:30]))
