"""The workbench: real Python for Jan, sealed off.

CPython runs as WebAssembly in a worker of Jan's hidden browser. It has no internet, no access to this PC and no
other programs; it gets COPIES of the files it is given. So trying things out needs nobody's yes. Only putting a
result on the PC does, and that is a tool of its own (workbench_save): a "no" to saving never costs the work.

Everything made there is also kept in state/jan-computer/bench, so nothing is lost when the browser sleeps.
"""
from __future__ import annotations

import asyncio
import base64
import contextlib
import json
import mimetypes
import re
import shutil
import time
from pathlib import Path

from .. import guard
from ..registry import Registry, Tier, ToolResult
from .browser import _obj

HOME = Path(__file__).resolve().parents[2] / "workbench"
SITE = "https://bench.invalid"
CSP = f"default-src 'none'; script-src {SITE} 'unsafe-inline' 'unsafe-eval' 'wasm-unsafe-eval'; worker-src {SITE}; connect-src {SITE}"
PAGE_CSP = f"default-src {SITE} data: blob: 'unsafe-inline' 'unsafe-eval'; form-action 'none'"
STR, NUM, BOOL = {"type": "string"}, {"type": "number"}, {"type": "boolean"}
LIST = {"type": "array", "items": {"type": "string"}}
MOST_FILES, MOST_BYTES = 3000, 120_000_000
WINPATH = re.compile(r"[A-Za-z]:(?:\\\\|\\|/)[^\"'\n<>|*?]+")


def _name(s: str) -> str:
    """A name inside the workbench: never out of it, and usable on Windows."""
    parts = [re.sub(r'[<>:"|?*\x00-\x1f]', "_", p).strip(" .") for p in str(s).replace("\\", "/").removeprefix("/work/").split("/")]
    return "/".join(p for p in parts if p and p != "..")


def _plain(s: str) -> str:
    """Some models write 3:30 PM with a space no search ever finds."""
    return s.replace("\u202f", " ").replace("\u2011", "-")


def _words(p: Path) -> str:
    """Models guess lengths; here it is counted."""
    if p.suffix.lower() not in (".txt", ".md"):
        return ""
    with contextlib.suppress(OSError, UnicodeDecodeError):
        text = p.read_text("utf-8")
        return f", {len(text.split()):,} words, {sum(bool(b.strip()) for b in re.split(r'\n[ \t]*\n', text.replace(chr(13), ''))):,} blocks between empty lines"
    return ""


class Bench:
    def __init__(self, ctx):
        self.ctx, self.page, self.stamp = ctx, None, 0
        self.lock = asyncio.Lock()
        self.serve: dict[str, Path] = {}
        self.known: dict[str, str] = {}           # name here -> where it came from on the PC
        self.jobs: dict[str, tuple[list, list]] = {}      # job -> (files it made, files it was given)
        self._again = True
        self.seen: set[str] = set()               # files whose digest was already told

    @property
    def home(self) -> Path:
        d = Path(str(self.ctx.cfg.get("paths.logs"))).parent / "state" / "jan-computer" / "bench"
        d.mkdir(parents=True, exist_ok=True)
        return d

    async def _context(self, page_csp: str, answer):
        """A window of its own without internet: every address is answered from here or refused."""
        big = await self.ctx.browser.big()
        c = await big.context.browser.new_context(offline=True, service_workers="block", viewport={"width": 390, "height": 780} if page_csp is PAGE_CSP else None)

        async def route(r):
            url = r.request.url
            got = answer(url[len(SITE):].split("?")[0].split("#")[0]) if url.startswith(SITE + "/") else None
            if got is None:
                await r.abort()
                return
            body, kind = got
            await r.fulfill(status=200, body=body, headers={"content-type": kind, "content-security-policy": page_csp, "cache-control": "no-store"})
        await c.route("**/*", route)
        await c.route_web_socket("**/*", lambda ws: ws.close())
        return c

    def _answer(self, path: str):
        from urllib.parse import unquote
        path = unquote(path)
        if path.startswith("/in/"):
            p = self.serve.pop(path[4:], None)
            return (p.read_bytes(), "application/octet-stream") if p and p.is_file() else None
        if path == "/wheels":
            return json.dumps(sorted(f.name for f in (HOME / "lib").iterdir())).encode(), "application/json"
        p = HOME / ("lib/" + Path(path).name if path.startswith("/lib/") else "host.html" if path == "/" else Path(path).name)
        kind = {".mjs": "text/javascript", ".js": "text/javascript", ".wasm": "application/wasm", ".html": "text/html", ".json": "application/json"}.get(p.suffix, "application/octet-stream")
        return (p.read_bytes(), kind) if p.is_file() else None

    async def _open(self) -> None:
        if self.page is not None and not self.page.is_closed():
            return
        c = await self._context(CSP, self._answer)
        self.page = await c.new_page()
        await self.page.goto(SITE + "/")
        self._again = True

    def _put(self, files: list[tuple[str, Path]]) -> list[dict]:
        out = []
        for name, p in files:
            self.stamp += 1
            self.serve[str(self.stamp)] = p
            out.append({"key": str(self.stamp), "name": name})
        return out

    @staticmethod
    def space() -> str:
        from ...kernel.bus import JOB
        job = JOB.get()
        return str(id(job)) if job else "main"

    def of_job(self) -> tuple[list[str], list[str]]:
        made, src = self.jobs.get(self.space(), ([], []))
        return [n for n in made if (self.home / n).is_file()], [n for n in src if (self.home / n).is_file() and n not in made]

    def note(self, space: str, made=(), src=()) -> None:
        m, s = self.jobs.setdefault(space, ([], []))
        m += [n for n in made if n not in m]
        s += [n for n in src if n not in s]
        while len(self.jobs) > 12:
            self.jobs.pop(next(iter(self.jobs)))

    def stale(self) -> None:
        """The files changed outside of Python: it gets them again."""
        self._again = True

    def _kept(self) -> list[tuple[str, Path]]:
        return [(p.relative_to(self.home).as_posix(), p) for p in self.home.rglob("*") if p.is_file()]

    def tidy(self) -> None:
        """What nobody touched for a day goes; only copies and trials lie here."""
        with contextlib.suppress(OSError):
            files = [p for _n, p in self._kept()]
            if files and time.time() - max(p.stat().st_mtime for p in files) > 86400:
                shutil.rmtree(self.home, ignore_errors=True)
                self.known.clear()

    def take(self, paths: list[str]) -> tuple[list[tuple[str, Path]], list[str]]:
        """Files and folders of the PC, as (name here, where), and what could not be taken."""
        out, bad, size = [], [], 0
        for raw in paths:
            p = guard._resolve(str(raw).strip().strip("\"'"))
            if p is None or not p.exists():
                if (self.home / _name(raw)).exists():
                    continue                       # it lies here already
                bad.append(f"{raw}: no such file")
                continue
            root = p.name or "folder"
            for f in ([p] if p.is_file() else sorted(x for x in p.rglob("*") if x.is_file() and not {"node_modules", ".git", "__pycache__", ".venv"} & set(x.parts))):
                if guard.denied(self.ctx.cfg, f) or guard.protected(f):
                    bad.append(f"{f.name}: private, not taken")
                    continue
                size += f.stat().st_size
                if len(out) >= MOST_FILES or size > MOST_BYTES:
                    bad.append(f"stopped at {len(out)} files, the rest is too much")
                    return out, bad
                out.append((_name(root if p.is_file() else f"{root}/{f.relative_to(p).as_posix()}"), f))
            self.known[root] = str(p)
        return out, bad

    async def run(self, code: str, files: list[str], space: str, limit: float) -> dict:
        async with self.lock:
            await asyncio.to_thread(self.tidy)
            # A path of the PC written into the code means the copy of it.
            for hit in sorted(set(WINPATH.findall(code)), key=len, reverse=True):
                p = Path(hit.replace("\\\\", "\\").rstrip("\\/ ,)"))
                root = next((k for k, v in self.known.items() if str(p).lower() == v.lower() or str(p).lower().startswith(v.lower() + "\\")), None)
                if root is None and p.exists() and not any(str(f).lower() == str(p).lower() for f in files) and len(p.parts) > 3:
                    files = [*files, str(p)]
            new, bad = await asyncio.to_thread(self.take, files)
            for name, v in sorted(self.known.items(), key=lambda t: -len(t[1])):
                for form in (v.replace("\\", "\\\\"), v, v.replace("\\", "/")):
                    code = re.sub(re.escape(form) + r"(?=[\\/\"'\s),]|$)", lambda _m, n=name: "/work/" + n, code, flags=re.I)
            code = re.sub(r"(/work/[^\"'\n]*)", lambda m: m[1].replace("\\\\", "/").replace("\\", "/"), code) if "/work/" in code else code
            # What is outside any known folder is written here first; the reply says how it gets to the PC.
            code = re.sub(r"[rR]?([\"'])[A-Za-z]:(?:\\\\|\\|/)[^\"'\n]*?([^\"'\n\\/]+)\1", lambda m: f"{m[1]}/work/{m[2]}{m[1]}", code)
            self.ctx.browser._awake()
            await self._open()
            put = self._put(([*self._kept()] if self._again else []) + new)
            for name, p in new:
                to = self.home / name
                to.parent.mkdir(parents=True, exist_ok=True)
                await asyncio.to_thread(shutil.copyfile, p, to)
            fresh, self._again = self._again, False
            try:
                res = await asyncio.wait_for(self.page.evaluate("m => ask(m)", {"code": code, "put": put, "space": space}), limit + (15 if fresh else 0))
            except asyncio.TimeoutError:
                with contextlib.suppress(Exception):
                    await self.page.evaluate("stop()")
                self._again = True
                res = {"ok": False, "out": f"stopped after {limit:.0f} s: it takes too long or never ends. The variables are gone, the files are still here. Do it a smarter way.", "files": []}
            finally:
                self.ctx.browser._awake()
            for f in res.get("files", []):
                to = self.home / _name(f["name"])
                to.parent.mkdir(parents=True, exist_ok=True)
                to.write_bytes(base64.b64decode(f.pop("b64")))
            for f in res.get("gone") or []:
                (self.home / _name(f)).unlink(missing_ok=True)
            took = [n for n, _p in new]
            self.note(space, [f["name"] for f in res.get("files", []) if f["name"] not in took], took)
            from ...brain.digest import digests
            res["look"] = await asyncio.to_thread(digests, [(n, self.home / n) for n in took if n not in self.seen])
            self.seen |= set(took)
            res["bad"], res["code"], res["took"] = bad, code, took
            return res

    def save(self, names: list[str], folder: str) -> tuple[bool, str]:
        """From the workbench to the PC. An older file of that name is kept by undo first."""
        to, done, miss = guard._resolve(folder), [], []
        if to is None:
            return False, "that is no usable folder"
        for n in names:
            src = self.home / _name(n)
            # A single file may be given its new name with the folder.
            one = to if len(names) == 1 and to.suffix and to.suffix.lower() == src.suffix.lower() and not to.is_dir() else None
            for p in ([src] if src.is_file() else sorted(x for x in src.rglob("*") if x.is_file()) if src.is_dir() and _name(n) else []):
                rel = Path(_name(n)).name if src.is_file() else p.relative_to(src.parent).as_posix()
                dest = one or to / rel
                if guard.protected(dest.resolve()) or guard.denied(self.ctx.cfg, dest):
                    miss.append(f"{rel}: that place is Jan's own")
                    continue
                undo = getattr(self.ctx.assistant, "undo", None)
                if undo is not None:
                    undo.before("workbench_save", [str(dest)])
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(p, dest)
                done.append(f"{dest} ({dest.stat().st_size:,} bytes)")
            if not src.exists():
                miss.append(f"{n}: not on the workbench")
        txt = "saved:\n" + "\n".join(done[:30]) + (f"\nand {len(done) - 30} more" if len(done) > 30 else "") if done else "nothing saved"
        return bool(done) and not miss, txt + ("\nNOT saved: " + "; ".join(miss) if miss else "")


def register_bench(reg: Registry, ctx) -> None:
    bench = ctx.bench = Bench(ctx)

    @reg.tool("workbench",
              "Write and run real Python (3.14 with pandas, numpy, matplotlib, scipy, sympy, openpyxl, python-docx, python-pptx, pypdf, reportlab, Pillow, bs4, networkx, pytest). "
              "THE way to do anything exact or bigger: clean, count, compare or join data, read long files, solve and simulate, make xlsx, docx, pptx, pdf, charts, web pages, try out and test programs. "
              "It is sealed: no internet, no other programs, and only copies of the files named in `files` (files or whole folders of the PC; they appear under their own name in the working folder). "
              "Print what you need to see. Variables and files stay for the next call. run('python x.py ...') runs a script and gives returncode, stdout, stderr. "
              "Write results under a plain file name; they stay on the workbench until workbench_save puts them on the PC (you can call it in the same reply, right after).",
              _obj({"code": STR, "files": {**LIST, "description": "full paths on the PC to copy in"}, "seconds": NUM}, ["code"]), Tier.SAFE)
    async def workbench(code: str, files: list | None = None, seconds: float = 45) -> ToolResult:
        code = _plain(re.sub(r"^\s*```(?:python|py)?\s*\n|\n```\s*$", "", code))
        if isinstance(files, str):
            files = [files]
        try:
            r = await bench.run(code, [str(f) for f in files or []], bench.space(), max(5, min(float(seconds or 45), 150)))
        except Exception as e:
            return ToolResult(False, f"the workbench did not start: {type(e).__name__}: {str(e)[:300]}")
        out = r["out"].strip()
        made = [f for f in r["files"] if f["name"] not in r["took"]]
        says = [out or ("(it ran; nothing was printed)" if r["ok"] else "")]
        if r["bad"]:
            says.append("Not copied in: " + "; ".join(r["bad"][:8]))
        if made:
            says.append("On the workbench now: " + ", ".join(f"{f['name']} ({f['size']:,} bytes{_words(bench.home / _name(f['name']))})" for f in made[:25]) + (f" and {len(made) - 25} more" if len(made) > 25 else ""))
        elif r["ok"] and bench.of_job()[0]:
            says.append("(This run changed no file.)")
        if r["look"]:
            says.append(r["look"])
        if made and r["ok"]:
            says.append("(workbench_save puts them on the PC, if the owner wants them there.)")
        return ToolResult(r["ok"], "\n".join(s for s in says if s), {"tools": ["workbench_save", "try_page"]})

    @reg.tool("workbench_save", "Copy files or folders from the workbench to a folder of the PC (or name one file with its new full path). A file already there is replaced, and undo_change brings the old one back.",
              _obj({"names": LIST, "save_to": STR}, ["names", "save_to"]), Tier.WRITE)
    async def workbench_save(names: list, save_to: str) -> ToolResult:
        return ToolResult(*await asyncio.to_thread(bench.save, [names] if isinstance(names, str) else [str(n) for n in names], save_to))

    @reg.tool("workbench_put", "Put a text file on the workbench exactly as given (a web page, a program, a config), without wrapping it in Python. Then try it with try_page or workbench, and save it with workbench_save.",
              _obj({"name": STR, "content": STR}, ["name", "content"]), Tier.SAFE)
    async def workbench_put(name: str, content: str) -> ToolResult:
        n = _name(Path(name).name if re.match(r"[A-Za-z]:", name) else name)
        if not n:
            return ToolResult(False, "give it a name")
        async with bench.lock:
            to = bench.home / n
            to.parent.mkdir(parents=True, exist_ok=True)
            to.write_text(_plain(content), "utf-8", newline="\n")
            bench.stale()
            bench.note(bench.space(), [n])
        return ToolResult(True, f"{n} is on the workbench ({len(content):,} characters). Not on the PC yet.", {"tools": ["workbench_save", "try_page", "workbench"]})

    @reg.tool("try_page",
              "Really use a web page or game you made, in a hidden window without internet, and see what happens: script errors, texts, values. Do this before saying a page works. "
              "`page` is a file on the workbench or on the PC. `steps` in order, each like: 'fill #amount 1000', 'click #go', 'text #total', 'press ArrowRight', 'js window.game.score', 'wait 300', 'reload', 'size 1280 800'.",
              _obj({"page": STR, "steps": LIST}, ["page"]), Tier.SAFE)
    async def try_page(page: str, steps: list | None = None) -> ToolResult:
        p = bench.home / _name(page)
        if not p.is_file():
            p = guard._resolve(page)
        if p is None or not p.is_file():
            return ToolResult(False, f"there is no {page} on the workbench or the PC")
        root = p.parent.resolve()

        def answer(path):
            from urllib.parse import unquote
            f = (root / unquote(path).lstrip("/")).resolve()
            if root not in f.parents or not f.is_file() or guard.denied(ctx.cfg, f) or guard.protected(f) or f.stat().st_size > 30_000_000:
                return None
            return f.read_bytes(), (mimetypes.guess_type(f.name)[0] or "application/octet-stream") + ("; charset=utf-8" if f.suffix in (".html", ".js", ".css", ".json") else "")
        ctx.browser._awake()
        c = await bench._context(PAGE_CSP, answer)
        out, errs, bad = [], [], False
        try:
            await c.add_init_script("delete window.RTCPeerConnection; delete window.webkitRTCPeerConnection;")
            pg = await c.new_page()
            pg.set_default_timeout(3000)
            pg.on("pageerror", lambda e: errs.append(str(e)[:300]))
            pg.on("console", lambda m: errs.append("console: " + m.text[:200]) if m.type == "error" else None)
            pg.on("requestfailed", lambda r: errs.append("could not load " + r.url[:120]))

            async def talk(d):
                out.append(f"  a box said: {d.message[:200]!r}")
                await d.accept()
            pg.on("dialog", lambda d: asyncio.ensure_future(talk(d)))
            from urllib.parse import quote
            await pg.goto(f"{SITE}/{quote(p.name)}", timeout=10000)
            await pg.wait_for_timeout(250)
            wide = await pg.evaluate("document.documentElement.scrollWidth - innerWidth")
            if wide > 2:
                out.append(f"  on a phone it is {wide} px too wide")
            for s in (steps or [])[:60]:
                what, _, rest = str(s).strip().partition(" ")
                what, rest = what.lower(), rest.strip()
                try:
                    if what == "fill":
                        sel, _, v = rest.partition(" ")
                        await pg.fill(sel, v.strip("\"'"))
                        got = "ok"
                    elif what == "select":
                        sel, _, v = rest.partition(" ")
                        got = await pg.select_option(sel, v)
                    elif what in ("click", "check"):
                        await pg.click(rest)
                        got = "ok"
                    elif what == "press":
                        await pg.keyboard.press(rest)
                        got = "ok"
                    elif what == "text":
                        got = repr((await pg.locator(rest or "body").first.inner_text())[:600])
                    elif what == "value":
                        got = repr(await pg.input_value(rest))
                    elif what in ("js", "eval"):
                        v = await asyncio.wait_for(pg.evaluate(rest), 8)
                        got = json.dumps(v, ensure_ascii=False, default=str)[:900]
                    elif what == "wait":
                        await pg.wait_for_timeout(min(float(rest or 300), 5000))
                        got = "ok"
                    elif what == "reload":
                        await pg.reload()
                        got = "ok"
                    elif what == "size":
                        w, h = map(int, rest.split()[:2])
                        await pg.set_viewport_size({"width": w, "height": h})
                        got = "ok"
                    else:
                        got, bad = "unknown step; use fill, click, text, value, press, js, wait, reload, size, select", True
                except Exception as e:
                    got, bad = "FAILED: " + str(e).split("\n")[0][:220], True
                out.append(f"  {str(s)[:110]} -> {got}")
            if not steps:
                out.append("  it shows: " + repr((await pg.inner_text("body"))[:700]))
        except Exception as e:
            return ToolResult(False, f"the page did not open: {str(e)[:300]}")
        finally:
            await c.close()
            ctx.browser._awake()
        head = f"{len(errs)} error(s) in the page: " + " | ".join(dict.fromkeys(errs)) if errs else "no script errors"
        return ToolResult(not errs and not bad, head + "\n" + "\n".join(out))

    @reg.tool("edit_file",
              "Change parts of an existing text or code file on the PC: each edit replaces one exact piece of it. Read the file first. `old` must occur exactly once (add neighbouring lines), unless all=true. Nothing is written if one edit does not fit. undo_change takes it back.",
              _obj({"path": STR, "edits": {"type": "array", "items": _obj({"old": STR, "new": STR, "all": BOOL}, ["old", "new"])}}, ["path", "edits"]), Tier.WRITE)
    def edit_file(path: str, edits: list) -> ToolResult:
        import difflib
        p = guard._resolve(path)
        if p is None or not p.is_file():
            return ToolResult(False, f"no file {path}")
        raw = p.read_bytes()
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            return ToolResult(False, "that is not a text file in UTF-8")
        crlf, new = "\r\n" in text, text.replace("\r\n", "\n")
        old_text = new
        for i, e in enumerate(edits, 1):
            old, put = str(e.get("old", "")).replace("\r\n", "\n"), str(e.get("new", "")).replace("\r\n", "\n")
            n = new.count(old) if old else 0
            if n == 0 or n > 1 and not e.get("all"):
                near = difflib.get_close_matches(old.split("\n")[0], new.split("\n"), 2, 0.5) if old else []
                return ToolResult(False, f"nothing changed: `old` of edit {i} occurs {n} times" + (f". Close lines: {near}" if near and not n else ""))
            new = new.replace(old, put)
        if new == old_text:
            return ToolResult(False, "that changes nothing")
        if p.suffix == ".py":
            try:
                compile(new, p.name, "exec")
            except SyntaxError as e:
                return ToolResult(False, f"nothing changed: the file would no longer be valid Python (line {e.lineno}: {e.msg})")
        p.write_bytes((b"\xef\xbb\xbf" if raw.startswith(b"\xef\xbb\xbf") else b"") + (new.replace("\n", "\r\n") if crlf else new).encode())
        diff = [d for d in difflib.unified_diff(old_text.split("\n"), new.split("\n"), lineterm="", n=1)][2:]
        return ToolResult(True, f"changed {p}\n" + "\n".join(diff)[:3000])

    @reg.tool("move_many",
              "Move or rename many files by a list, in one go, inside one folder. `moves` is [[old, new], ...] with names relative to `folder`, or `plan` is a CSV on the workbench with the columns old,new. "
              "Folders are made as needed. Nothing is ever overwritten: if one name is taken or missing, nothing is moved at all. `check_only` just tests the list.",
              _obj({"folder": STR, "moves": {"type": "array", "items": LIST}, "plan": STR, "check_only": BOOL}, ["folder"]), Tier.EXEC)
    def move_many(folder: str, moves: list | None = None, plan: str = "", check_only: bool = False) -> ToolResult:
        import csv
        root = guard._resolve(folder)
        if root is None or not root.is_dir():
            return ToolResult(False, f"no folder {folder}")
        if not any(root == r or r in root.parents for r in guard.write_roots(ctx.cfg)) or guard.protected(root / "x"):
            return ToolResult(False, "Jan may not change that folder")
        if plan:
            f = bench.home / _name(plan)
            if not f.is_file():
                return ToolResult(False, f"no {plan} on the workbench")
            with f.open(encoding="utf-8-sig", newline="") as h:
                moves = [[r.get("old", ""), r.get("new", "")] for r in csv.DictReader(h)]
        pairs, wrong, seen = [], [], set()
        for m in moves or []:
            a, b = (root / str(m[0])).resolve(), (root / str(m[1])).resolve()
            if a == b:
                continue
            key = str(b).lower()
            why = ("outside the folder" if root not in a.parents or root not in b.parents else "no such file" if not a.exists() else
                   "two files get this name" if key in seen else "that name is taken" if b.exists() and key != str(a).lower() else "private" if guard.denied(ctx.cfg, a) else "")
            seen.add(key)
            (wrong if why else pairs).append((a, b, why))
        if wrong:
            return ToolResult(False, f"nothing moved, {len(wrong)} of {len(moves)} do not work: " + "; ".join(f"{a.name} -> {b.name}: {w}" for a, b, w in wrong[:10]))
        if check_only or not pairs:
            return ToolResult(True, f"{len(pairs)} moves would work, none was made")
        done = []
        try:
            for a, b, _w in pairs:
                b.parent.mkdir(parents=True, exist_ok=True)
                a.rename(b)
                done.append((a, b))
        except OSError as e:
            for a, b in reversed(done):
                b.rename(a)
            return ToolResult(False, f"nothing moved, all put back: {e}")
        log = bench.home.parent / "moves"
        log.mkdir(exist_ok=True)
        back = log / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
        back.write_text(json.dumps({"folder": str(root), "moves": [[str(b.relative_to(root)), str(a.relative_to(root))] for a, b in done]}, ensure_ascii=False), "utf-8")
        from collections import Counter
        where = Counter(b.parent.relative_to(root).as_posix() for _a, b in done)
        return ToolResult(True, f"moved {len(done)} files: " + ", ".join(f"{n} to {k}" for k, n in where.most_common(25)) + f"\nTo take it back: move_back(\"{back.stem}\")")

    @reg.tool("move_back", "Take back what move_many did, by the number it gave.", _obj({"number": STR}, ["number"]), Tier.EXEC)
    def move_back(number: str) -> ToolResult:
        f = bench.home.parent / "moves" / (re.sub(r"[^\d-]", "", number) + ".json")
        if not f.is_file():
            return ToolResult(False, "no such list of moves")
        d = json.loads(f.read_text("utf-8"))
        return move_many(d["folder"], d["moves"])
