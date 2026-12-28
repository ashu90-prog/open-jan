"""Plug-in skills.

A skill is a folder with a SKILL.md: a little front matter saying what it is
for, then instructions. It is the same layout Claude skills use, so one written
for that works here unchanged. Drop a folder into skills/ and it is live on the
next message; nothing restarts.

    skills/exam-answer/SKILL.md
        ---
        name: exam-answer
        description: Write answers the way ICSE examiners mark them.
        triggers: board answer, model answer
        tools: quiz_me, vault_search
        ---
        Instructions...

Only names and descriptions are kept in memory. The body is read when a message
matches, so a hundred skills cost about what one does.

A skill may also ship tools.py with `register(reg, ctx)`, which is real code
with Jan's access to this PC. That never runs until the owner presses Trust in
the window, and the trust is tied to the file's hash: change one byte and it
has to be trusted again. Jan itself has no tool that can grant it.
"""
from __future__ import annotations

import hashlib
import importlib.util
import io
import json
import math
import os
import re
import shutil
import sys
import time
import zipfile
from dataclasses import dataclass, field
from pathlib import Path

from ..brain.toolselect import words
from ..kernel.jsonstate import load, update

LOOK_EVERY = 10.0        # seconds between full looks at the skills folder

MAX_ZIP = 20 * 1024 * 1024
# An order for the PC, not a question: only an exact trigger opens a skill for these.
ORDER = re.compile(r"(?i)^(?:please |jan |hey jan |can you |could you )*(?:open|close|play|pause|send|rename|turn|take a|delete|move|copy|set|"
                   r"show|find|search|lock|scroll|launch|stop|increase|decrease|restart|download|type|click|press|mute|zoom|minimi[sz]e)\b")
SLUG = re.compile(r"[^a-z0-9]+")


def slugify(name: str) -> str:
    return SLUG.sub("-", name.lower()).strip("-")[:60] or "skill"


def parse(text: str) -> tuple[dict, str]:
    """Front matter and body. Tolerant: a bare markdown file is still a skill."""
    m = re.match(r"\ufeff?---\s*\r?\n(.*?)\r?\n---\s*\r?\n?", text, re.S)
    if not m:
        return {}, text
    meta: dict = {}
    try:
        import yaml
        got = yaml.safe_load(m.group(1))
        meta = got if isinstance(got, dict) else {}
    except Exception:
        for line in m.group(1).splitlines():
            k, sep, v = line.partition(":")
            if sep and re.fullmatch(r"[\w-]+", k.strip()):
                meta[k.strip()] = v.strip().strip("\"'")
    return meta, text[m.end():]


def _list(v) -> list[str]:
    if isinstance(v, str):
        v = v.split(",")
    return [str(x).strip() for x in (v or []) if str(x).strip()]


def _plain(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", t.lower().replace("'", "")).strip()


@dataclass
class Skill:
    slug: str
    name: str
    description: str
    path: Path
    triggers: list[str] = field(default_factory=list)
    tools: list[str] = field(default_factory=list)
    enabled: bool = True
    has_code: bool = False
    trusted: bool = False
    code_error: str = ""
    added_tools: list[str] = field(default_factory=list)
    source: str = ""
    license: str = ""
    category: str = ""

    def body(self) -> str:
        return parse((self.path / "SKILL.md").read_text(encoding="utf-8",
                                                        errors="replace"))[1].strip()

    def files(self) -> list[str]:
        out = []
        for p in sorted(self.path.rglob("*")):
            if p.is_file() and p.name != "SKILL.md" and "__pycache__" not in p.parts:
                out.append(str(p.relative_to(self.path)).replace("\\", "/"))
        return out[:40]

    def public(self) -> dict:
        return {"slug": self.slug, "name": self.name, "description": self.description,
                "enabled": self.enabled, "has_code": self.has_code,
                "trusted": self.trusted, "code_error": self.code_error,
                "tools": self.tools, "added_tools": self.added_tools,
                "triggers": self.triggers, "path": str(self.path),
                "source": self.source, "license": self.license,
                "category": self.category or ("From GitHub" if self.source else "Your own")}


class SkillBook:
    def __init__(self, assistant):
        self.a = assistant
        self.root = Path(str(assistant.cfg.get("paths.skills")))
        self.state_file = Path(str(assistant.cfg.get("paths.logs"))).parent / "state" / "skills.json"
        self.skills: dict[str, Skill] = {}
        self._stamp: tuple = ()
        self._looked = 0.0
        self._roots: tuple = ()
        self._post: dict[str, list] = {}       # word -> [(slug, weight)]
        self._phrases: dict[str, list] = {}    # trigger phrase -> slugs
        self._sets: dict[str, list] = {}       # rarest word -> (all words of a trigger, slugs)
        self._longest = 0
        self._mods: dict[str, str] = {}        # slug -> hash of the code that is loaded
        self.last_used: list[str] = []

    # -- discovery ------------------------------------------------------
    def _dirs(self) -> list[Path]:
        roots = [self.root] + [Path(d).expanduser()
                               for d in (self.a.cfg.get("skills.extra_dirs") or [])]
        out = []
        for r in roots:
            if r.is_dir():
                out += [d for d in sorted(r.iterdir()) if (d / "SKILL.md").is_file()]
        return out

    def _roots_stamp(self) -> tuple:
        out = []
        for r in [self.root] + [Path(d).expanduser()
                                for d in (self.a.cfg.get("skills.extra_dirs") or [])]:
            try:
                out.append((str(r), r.stat().st_mtime))
            except OSError:
                out.append((str(r), 0))
        return tuple(out)

    def refresh(self, force: bool = False) -> dict[str, Skill]:
        """Re-read what changed on disk. Adding or removing a folder shows at
        once; an edit inside one within ten seconds. Looking at every file on
        every message was fine for thirty skills and is not for fifteen hundred."""
        roots = self._roots_stamp()
        if not force and roots == self._roots and time.monotonic() - self._looked < LOOK_EVERY:
            return self.skills
        self._roots, self._looked = roots, time.monotonic()
        rows = []
        for d in self._dirs():
            try:
                st = os.stat(f"{d}{os.sep}SKILL.md")
            except OSError:
                continue
            code = f"{d}{os.sep}tools.py"
            rows.append((d, [int(st.st_mtime), st.st_size], os.stat(code).st_mtime if os.path.exists(code) else 0))
        # Only compared, never read back: a digest does for three thousand paths.
        stamp = hashlib.sha256(repr([(str(d), m, c) for d, m, c in rows]).encode()).hexdigest()
        if stamp == self._stamp and not force:
            return self.skills
        state = load(self.state_file, {}) or {}
        off, trust = set(state.get("disabled", [])), state.get("trusted", {})
        old, new = self._cached(), {}
        found: dict[str, Skill] = {}
        for d, mark, code in rows:
            key = d.name if d.parent == self.root else str(d)
            row = old.get(key)
            if not row or row["m"] != mark:
                try:
                    row = {"m": mark, **self._read(d)}
                except OSError:
                    continue
            new[key] = row
            slug = slugify(d.name)
            sk = Skill(slug, row["name"], row["description"], d, list(row["triggers"]),
                       list(row["tools"]), enabled=slug not in off, has_code=bool(code),
                       source=row["source"], license=row["license"], category=row["category"])
            if sk.has_code:
                sk.trusted = trust.get(slug) == self.code_hash(sk)
            found[slug] = sk
        if new != old:
            self._keep(new)
        self.skills, self._stamp = found, stamp
        self._index()
        self._sync_code()
        return found

    @staticmethod
    def _read(d: Path) -> dict:
        meta, body = parse((d / "SKILL.md").read_text(encoding="utf-8", errors="replace"))
        desc = str(meta.get("description") or "").strip() or next(
            (ln.strip("# ").strip() for ln in body.splitlines() if ln.strip()), d.name)
        return {"name": str(meta.get("name") or d.name),
                "description": " ".join(desc.split())[:600],
                "triggers": _list(meta.get("triggers")), "tools": _list(meta.get("tools")),
                "source": str(meta.get("source") or "")[:200],
                "license": str(meta.get("license") or "")[:80],
                "category": str(meta.get("category") or "")[:40]}

    def _cached(self) -> dict:
        """Ours, or the one shipped beside the skills so a first start is quick."""
        for f in (self._cache_file(), self.root / "index.json"):
            try:
                got = json.loads(f.read_text(encoding="utf-8"))
                if got.get("v") == 2:
                    return got["skills"]
            except (OSError, ValueError, KeyError, AttributeError):
                continue
        return {}

    def _cache_file(self) -> Path:
        return self.state_file.with_name("skills-index.json")

    def _keep(self, rows: dict) -> None:
        f = self._cache_file()
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            tmp = f.with_name(f"{f.name}.{os.getpid()}")
            tmp.write_text(json.dumps({"v": 2, "skills": rows}, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, f)
        except OSError:
            pass                    # only a shortcut; the next start reads the files

    def _index(self) -> None:
        """Words and phrases to skills, so a message touches only what it names."""
        post: dict[str, list] = {}
        phrases: dict[str, list] = {}
        sets: dict[tuple, list] = {}
        for sk in self.skills.values():
            vocab: dict[str, float] = {}
            mine: dict[float, tuple] = {w: (sk.slug, w) for w in (1.0, 2.0, 3.0)}     # shared, not one per word
            only = (sk.slug,)
            for text, w in ((sk.description, 1.0), (" ".join(sk.triggers), 2.0),
                            (sk.name, 3.0)):
                for x in map(sys.intern, words(text)):
                    vocab[x] = max(vocab.get(x, 0), w)
            for x, w in vocab.items():
                post.setdefault(x, []).append(mine[w])
            named = _plain(sk.name)
            # "learn" or "offers" as a whole name says nothing; two words do.
            for t in {_plain(t) for t in sk.triggers} | ({named} if " " in named else set()):
                if t:
                    phrases[t] = phrases[t] + only if t in phrases else only
                    stems = tuple(sorted(sys.intern(x) for x in set(words(t))))
                    if len(stems) > 1:
                        have = sets.get(stems, ())
                        if sk.slug not in have:
                            sets[stems] = have + only if have else only
        # The same words in another order or form ("arduino traffic light" for
        # "a traffic light"), filed under the word fewest skills use.
        by_word: dict[str, list] = {}
        for stems, slugs in sets.items():
            if len(slugs) <= 3:
                by_word.setdefault(min(stems, key=lambda w: (len(post.get(w, ())), w)), []).append((stems, slugs))
        self._post = {k: tuple(v) for k, v in post.items()}
        self._phrases, self._sets = phrases, {k: tuple(v) for k, v in by_word.items()}
        self._longest = max((p.count(" ") + 1 for p in phrases), default=0)

    # -- code -----------------------------------------------------------
    @staticmethod
    def code_hash(sk: Skill) -> str:
        h = hashlib.sha256()
        for p in sorted(sk.path.rglob("*.py")):
            h.update(str(p.relative_to(sk.path)).encode())
            h.update(p.read_bytes())
        return h.hexdigest()

    def _sync_code(self) -> None:
        for slug in list(self._mods):
            sk = self.skills.get(slug)
            if sk is None or not (sk.enabled and sk.trusted) or \
                    self._mods[slug] != self.code_hash(sk):
                self._unload(slug)
        for slug, sk in self.skills.items():
            if sk.has_code and sk.enabled and sk.trusted and slug not in self._mods:
                self._load_code(sk)

    def _unload(self, slug: str) -> None:
        self._mods.pop(slug, None)
        for n in [n for n, t in self.a.tools._tools.items()
                  if getattr(t, "skill", "") == slug]:
            del self.a.tools._tools[n]

    def _load_code(self, sk: Skill) -> None:
        before = dict(self.a.tools._tools)
        try:
            spec = importlib.util.spec_from_file_location(
                f"jan_skill_{sk.slug.replace('-', '_')}", sk.path / "tools.py")
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            mod.register(self.a.tools, self.a.ctx)
        except Exception as e:
            self.a.tools._tools.clear()
            self.a.tools._tools.update(before)
            sk.code_error = f"{type(e).__name__}: {e}"
            return
        now = self.a.tools._tools
        for n in list(now):
            if n in before and now[n] is not before[n]:
                now[n] = before[n]              # a skill may add, never replace
                sk.code_error = f"it tried to replace the built-in tool {n}; refused"
            elif n not in before:
                now[n].skill = sk.slug
                sk.added_tools.append(n)
        self._mods[sk.slug] = self.code_hash(sk)

    # -- choosing -------------------------------------------------------
    def _score(self, text: str) -> list[tuple[float, bool, str]]:
        """(score, a phrase or name word matched, slug), best first."""
        toks = _plain(text).split()
        score: dict[str, float] = {}
        strong: set[str] = set()
        for i in range(len(toks)):
            for n in range(1, min(self._longest, len(toks) - i) + 1):
                for slug in self._phrases.get(" ".join(toks[i:i + n]), ()):
                    score[slug] = max(score.get(slug, 0), 6.0 + 1.5 * (n - 1))
                    strong.add(slug)
        total = max(len(self.skills), 2)
        said = set(words(text))
        for w in () if ORDER.match(text.strip()) else said:
            for stems, slugs in self._sets.get(w, ()):
                if said.issuperset(stems):
                    for slug in slugs:
                        score[slug] = max(score.get(slug, 0), 6.0 + 1.2 * (len(stems) - 2))
                        strong.add(slug)
        for w in said:
            hits = self._post.get(w, ())
            # A word every other skill uses ("write", "plan") decides nothing.
            rare = min(1.0, math.log(total / len(hits)) / math.log(max(total / 6, 2))) if hits else 0
            for slug, weight in hits:
                score[slug] = score.get(slug, 0) + weight * rare
                if weight >= 3:
                    strong.add(slug)
        return sorted(((v, s in strong, s) for s, v in score.items()
                       if self.skills[s].enabled), key=lambda t: (-t[0], t[2]))

    def match(self, text: str, limit: int = 2) -> list[Skill]:
        if not self.a.cfg.get("skills.enabled", True):
            return []
        self.refresh()
        got = [(v, s) for v, ok, s in self._score(text) if ok and v >= 6.0][:limit]
        # A second skill has to fit nearly as well as the first, or it is noise.
        return [self.skills[s] for v, s in got if v >= 0.75 * got[0][0]]

    def near(self, text: str, limit: int = 8) -> list[Skill]:
        """Looser than match: worth offering, not worth opening unasked."""
        self.refresh()
        return [self.skills[s] for v, _ok, s in self._score(text)[:limit] if v >= 2.5]

    def tools_for(self, text: str) -> list[str]:
        return [t for sk in self.match(text, int(self.a.cfg.get("skills.auto_load", 2)))
                for t in sk.tools + sk.added_tools]

    def brief(self, text: str) -> str:
        """What goes in the prompt: matched instructions, plus the menu."""
        hits = self.match(text, int(self.a.cfg.get("skills.auto_load", 2)))
        self.last_used = [s.slug for s in hits]
        on = [s for s in self.skills.values() if s.enabled]
        if not on:
            return ""
        out = []
        for sk in hits:
            out.append(f"## Skill in use: {sk.name}\nFollow this for the current request.\n\n"
                       + self.render(sk, 5000))
        rest = [s for s in self.near(text, 8) if s not in hits]
        if rest:
            out.append("## Other skills that may fit (open one with use_skill)\n"
                       + "\n".join(f"{s.slug}: {s.description[:90]}" for s in rest))
        out.append(f"You have {len(on)} skills in all; list_skills finds them by topic.")
        return "\n\n".join(out)

    def render(self, sk: Skill, cap: int = 12000) -> str:
        body = sk.body()
        if len(body) > cap:
            body = body[:cap] + "\n...(cut; use_skill reads the rest)"
        extra = sk.files()
        return body + (f"\n\nFiles in this skill ({sk.path}): " + ", ".join(extra)
                       if extra else "")

    def get(self, name: str) -> Skill | None:
        self.refresh()
        s = slugify(name)
        return self.skills.get(s) or next(
            (k for k in self.skills.values() if slugify(k.name) == s), None)

    # -- changing -------------------------------------------------------
    def set_enabled(self, name: str, on: bool) -> str:
        sk = self.get(name)
        if sk is None:
            return f"no skill called {name!r}"

        def change(cur):
            cur = cur or {}
            off = set(cur.get("disabled", []))
            off.discard(sk.slug) if on else off.add(sk.slug)
            return {**cur, "disabled": sorted(off)}
        update(self.state_file, change, {})
        self.refresh(force=True)
        return f"{sk.name} is {'on' if on else 'off'}"

    def trust(self, name: str, yes: bool = True) -> str:
        """The owner's decision only -- reachable from the window, not from a tool."""
        sk = self.get(name)
        if sk is None or not sk.has_code:
            return f"{name!r} has no code to trust"
        digest = self.code_hash(sk)

        def change(cur):
            cur = cur or {}
            t = dict(cur.get("trusted", {}))
            t[sk.slug] = digest
            if not yes:
                t.pop(sk.slug)
            return {**cur, "trusted": t}
        update(self.state_file, change, {})
        self.refresh(force=True)
        sk = self.skills[sk.slug]
        if not yes:
            return f"{sk.name}: its code will not run"
        return sk.code_error or f"{sk.name}: running, added {', '.join(sk.added_tools) or 'no tools'}"

    def create(self, name: str, description: str, body: str,
               triggers: str = "", tools: str = "", overwrite: bool = False) -> Skill:
        import yaml
        d = self.root / slugify(name)
        if (d / "SKILL.md").exists() and not overwrite:
            raise ValueError(f"a skill called {d.name!r} already exists")
        meta = {"name": slugify(name), "description": description.strip()}
        if triggers.strip():
            meta["triggers"] = triggers.strip()
        if tools.strip():
            meta["tools"] = tools.strip()
        if (d / "SKILL.md").exists():       # an edit keeps where it came from
            was = parse((d / "SKILL.md").read_text(encoding="utf-8", errors="replace"))[0]
            meta.update({k: was[k] for k in ("category", "source", "version", "license") if k in was})
        d.mkdir(parents=True, exist_ok=True)
        (d / "SKILL.md").write_text(
            "---\n" + yaml.safe_dump(meta, sort_keys=False, allow_unicode=True, width=1000)
            + "---\n\n" + body.strip() + "\n", encoding="utf-8")
        self.refresh(force=True)
        return self.skills[d.name]

    def remove(self, name: str) -> str:
        sk = self.get(name)
        if sk is None:
            return f"no skill called {name!r}"
        if self.root.resolve() not in sk.path.resolve().parents:
            return f"{sk.name} lives in {sk.path}, outside Jan's skills folder; remove it there"
        bin_ = self.root / ".removed"
        bin_.mkdir(exist_ok=True)
        dest = bin_ / f"{sk.slug}-{time.strftime('%Y%m%d-%H%M%S')}"
        self._unload(sk.slug)
        shutil.move(str(sk.path), str(dest))
        self.refresh(force=True)
        return f"removed {sk.name}; it is kept in {dest} in case you want it back"

    def install(self, source: str) -> list[Skill]:
        """From a folder, a .zip, or a GitHub address. Returns what was added."""
        source = source.strip().strip('"')
        if re.match(r"https?://", source):
            return self._from_zip(self._download(source), self._subpath(source))
        p = Path(source).expanduser()
        if p.is_file() and p.suffix.lower() == ".zip":
            if p.stat().st_size > MAX_ZIP:
                raise ValueError("that zip is over 20 MB")
            return self._from_zip(p.read_bytes(), "")
        if p.is_file() and p.name.lower() == "skill.md":
            p = p.parent
        if p.is_dir():
            found = [p] if (p / "SKILL.md").is_file() else \
                [d.parent for d in p.rglob("SKILL.md") if ".removed" not in d.parts][:100]
            if not found:
                raise ValueError(f"there is no SKILL.md under {p}")
            return [self._adopt(d.name, {str(f.relative_to(d)): f.read_bytes()
                                         for f in d.rglob("*")
                                         if f.is_file() and f.stat().st_size < 2_000_000
                                         and "__pycache__" not in f.parts})
                    for d in found]
        raise ValueError(f"{source!r} is not a folder, a .zip or a web address")

    @staticmethod
    def _subpath(url: str) -> str:
        m = re.match(r"https?://github\.com/[^/]+/[^/]+/(?:tree|blob)/[^/]+/(.+)", url)
        return re.sub(r"/?SKILL\.md$", "", m.group(1)).strip("/") if m else ""

    @staticmethod
    def _download(url: str) -> bytes:
        import httpx
        if not url.startswith("https://"):
            raise ValueError("skills are only downloaded over https")
        m = re.match(r"https://github\.com/([^/]+)/([^/#?]+?)(?:\.git)?(?:/(?:tree|blob)/([^/]+).*)?/?$",
                     url)
        if m:
            url = f"https://codeload.github.com/{m[1]}/{m[2]}/zip/{m[3] or 'HEAD'}"
        buf = io.BytesIO()
        with httpx.stream("GET", url, follow_redirects=True, timeout=60) as r:
            r.raise_for_status()
            for block in r.iter_bytes():
                buf.write(block)
                if buf.tell() > MAX_ZIP:
                    raise ValueError("that download is over 20 MB")
        return buf.getvalue()

    def _from_zip(self, data: bytes, sub: str) -> list[Skill]:
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            raise ValueError("that is not a zip file") from None
        infos = [i for i in z.infolist() if not i.is_dir()]
        if sum(i.file_size for i in infos) > 5 * MAX_ZIP or len(infos) > 20000:
            raise ValueError("that archive unpacks to something far too big")
        roots = sorted({i.filename.rsplit("/", 1)[0] if "/" in i.filename else ""
                        for i in infos if i.filename.rsplit("/", 1)[-1] == "SKILL.md"})
        if sub:
            roots = [r for r in roots if ("/" + r + "/").find("/" + sub + "/") >= 0]
        if not roots:
            raise ValueError("there is no SKILL.md in it")
        out = []
        for r in roots[:100]:
            pre = r + "/" if r else ""
            files = {i.filename[len(pre):]: z.read(i) for i in infos
                     if i.filename.startswith(pre) and i.file_size < 2_000_000}
            name = r.rsplit("/", 1)[-1] or str(parse(files["SKILL.md"].decode(
                "utf-8", "replace"))[0].get("name") or "skill")
            out.append(self._adopt(name, files))
        return out

    def _adopt(self, name: str, files: dict[str, bytes]) -> Skill:
        slug = slugify(name)
        dest = (self.root / slug).resolve()
        if dest.exists():
            raise ValueError(f"a skill called {slug!r} is already installed; remove it first")
        for rel in files:
            target = (dest / rel).resolve()
            if dest not in target.parents:          # ../../ in an archive name
                raise ValueError(f"refusing {rel!r}: it points outside the skill folder")
        for rel, data in files.items():
            target = dest / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        self.refresh(force=True)
        return self.skills[slug]
