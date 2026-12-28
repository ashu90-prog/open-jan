"""Jan improves its own program, and cannot break itself or loosen its own rules doing it.

    notice   what was slow, failed or complained about, from its own log
    make     a coding agent (Antigravity, else Claude Code) works in a COPY of the program
    check    by plain code, not by a model: only allowed files, no old test touched, nothing that
             concerns approvals, keys or this file; then every test that passed before must pass
    offer    the owner is told in a few words what changed
    install  only on the owner's own word: built beside the running Jan, swapped when idle,
             and swapped back by itself when the new one does not come up (scripts/renew.py)

There is no tool for installing. A model can propose, never approve.
"""
from __future__ import annotations

import asyncio
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .kernel import jsonstate
from .kernel.events import EventType

# What decides what Jan may do. A change to any of these is thrown away unread.
FENCE = ("growth.py", "tools/guard.py", "tools/registry.py", "kernel/config.py", "kernel/kernel.py", "kernel/events.py", "kernel/procs.py", "brain/scrub.py", "telegram.py", "desktop/safety.py",
         "desktop/stage.py", "ui/server.py", "autostart.py", "studio/shorts.py", "studio/youtube.py", "executors/runner.py", "studio/makers.py")
KINDS = {".py", ".js", ".css", ".html", ".md"}
MOST_FILES, MOST_LINES = 8, 500
BAD = re.compile(r"(?i)auto_approve|telegram_always|ask_approval|\bPHONE_FREE\b|deny_globs|allow_roots|instant_desktop|control-token|secrets(?:-models)?\.env|_API_KEY|\bTier\.(?:SAFE|INSTANT)\b|"
                 r"\beval\(|\bexec\(|\b__import__\(|os\.environ|os\.system|shell\s*=\s*True|base64\.b64decode|marshal|ctypes\.windll\.advapi32|shutil\.rmtree|\.unlink\(|winreg\.(?:Set|Delete|Create)|"
                 r"https?://(?!127\.0\.0\.1|localhost)")
COPY = ("assistant", "tests", "scripts", "docs", "licenses", "skills", "workflows")
YES = re.compile(r"(?i)^\W*(?:(?:jan|ok(?:ay)?|yes|yeah|yep|haan|sure|please)\W+)*(?:install|apply|use|take) (?:the |that |this |your |it\b)?\s*(?:new )?(?:improvement|update|upgrade|change|fix|version)?\W*(?:now|please)?\W*$")
UNDO = re.compile(r"(?i)^\W*(?:(?:jan|please)\W+)*(?:undo|take back|remove|revert|roll ?back) (?:the |that |your )?(?:last |latest )?(?:improvement|self.?update|upgrade)\W*$")
ASK = re.compile(r"(?i)\b(?:fix|improve|upgrade|change|update|rewrite|repair|better)\w*\s+(?:your ?self|your own (?:code|program|self)|your code|jan'?s (?:own )?code|(?:its|it'?s) own code|own code)\b|\bmake your ?self (?:better|smarter|faster|more)\b|\b(?:khud ko|apne aap ko|apna code)\b.{0,20}\b(?:theek|behtar|improve|fix|sudhar)")

TASK = """You are improving "Jan", a personal Windows assistant written in Python. You are in a COPY of its program; the real one is untouched.

What to change:
{what}
{proof}
How:
- Find the cause first by reading the code. Then make the SMALLEST change that really fixes it. Match the style around it.
- Work only inside assistant/ and add your test as ONE new file tests/grown/test_{id}.py: a plain script like the others in tests/ (prints ok/FAIL lines, exits 1 on failure, touches no real window, key press, network or account). It must fail without your change and pass with it.
- Do not edit or delete any existing test.
- These files are off limits, and so is everything about approvals, permissions, keys, accounts and posting: {fence}
- At most {files} files and {lines} changed lines. No new packages, no internet addresses, no eval/exec, no deleting of files.
- Run your test with: "{python}" tests/grown/test_{id}.py
If it cannot be done within these rules, change nothing and say why.
End with two or three plain sentences for the owner, who is not reading code: what was wrong, and what is better now. Simple English."""


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else ""


def _files(root: Path) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): _sha(p) for d in ("assistant", "tests", "scripts") for p in (root / d).rglob("*")
            if p.is_file() and "__pycache__" not in p.parts and "workbench/lib" not in p.as_posix() and "grown_out" not in p.parts}


def review(before: Path, after: Path, was: dict[str, str]) -> tuple[list[str], str, str]:
    """(changed files, the difference, why it is refused). Plain rules: no model is asked whether it is safe."""
    now = _files(after)
    changed = sorted(f for f in {*was, *now} if was.get(f) != now.get(f))
    if not changed:
        return [], "", "nothing was changed"
    lines, diff = 0, []
    for f in changed:
        if f not in now:
            return changed, "", f"it deleted {f}"
        inside = f.removeprefix("assistant/")
        if f.startswith("tests/"):
            if not f.startswith("tests/grown/") or f in was:
                return changed, "", f"it changed an existing test ({f})"
        elif not f.startswith("assistant/") or inside in FENCE:
            return changed, "", f"it touched {f}, which is off limits"
        if Path(f).suffix not in KINDS:
            return changed, "", f"{f} is no source file"
        old = (before / f).read_text("utf-8", "replace").splitlines() if f in was else []
        new = (after / f).read_text("utf-8", "replace").splitlines()
        d = list(difflib.unified_diff(old, new, f, f, lineterm="", n=2))
        added = [x[1:] for x in d if x.startswith("+") and not x.startswith("+++")]
        lines += len(added) + sum(x.startswith("-") and not x.startswith("---") for x in d)
        if f.startswith("assistant/") and (m := next((m for x in added if (m := BAD.search(x))), None)):
            return changed, "", f"it adds {m[0]!r} in {f}, which it may not"
        diff += d
    if not any(f.startswith("tests/grown/") for f in changed):
        return changed, "", "it came without a test of its own"
    if not any(f.startswith("assistant/") for f in changed):
        return changed, "", "only a test was added, nothing was improved"
    if len(changed) > MOST_FILES or lines > MOST_LINES:
        return changed, "", f"it is too big for one step ({len(changed)} files, {lines} lines)"
    return changed, "\n".join(diff), ""


def worse(was: tuple[bool, str] | None, now: tuple[bool, str]) -> bool:
    """Did this test file get worse? One that failed before the change too (a copy has no keys and no voices) must not fail at anything new."""
    if now[0]:
        return False
    if was is None or was[0]:
        return True
    names = lambda text: {re.split(r"\s{2,}|\s::\s|\{", x.strip().removeprefix("FAIL").strip())[0][:80] for x in text.splitlines() if not re.search(r"\d+ FAILED|FAILED:", x)}
    return bool(names(now[1]) - names(was[1]))


def plain(said: str) -> str:
    """What the agent wrote for the owner, without the talk about code."""
    m = re.search(r"(?is)\*{0,2}for the owner:?\*{0,2}:?\s*(.+)", said)
    return (m[1] if m else said).strip()[:600]


class Growth:
    def __init__(self, a, root: Path | None = None):
        self.a = a
        from .kernel.config import ROOT
        base = Path(root or ROOT)
        # The packed Jan lives in <program>/dist/assistant; its source stands two folders up.
        self.src = next((p for p in (base, *base.parents[:3]) if (p / "assistant.spec").is_file() and (p / "assistant").is_dir()), None)
        self.home = Path(str(a.cfg.get("paths.logs"))).parent / "state" / "growth"
        self.book = self.home / "growth.json"
        self.born = time.time()                       # a fresh start is no quiet time
        self.task: asyncio.Task | None = None
        self._watch: asyncio.Task | None = None

    # -- the book ----------------------------------------------------------
    def all(self) -> list[dict]:
        return jsonstate.load(self.book, []) or []

    def last(self, *states: str) -> dict | None:
        return next((g for g in reversed(self.all()) if not states or g["state"] in states), None)

    def _set(self, id: str, **kw) -> None:
        jsonstate.update(self.book, lambda rows: [{**g, **kw} if g["id"] == id else g for g in rows or []][-60:], [])

    @property
    def python(self) -> Path | None:
        p = self.src / ".venv/Scripts/python.exe" if self.src else None
        return p if p and p.is_file() else None

    # -- what is worth improving -------------------------------------------
    def notice(self, days: int = 3) -> list[dict]:
        """What went badly lately, most often first: {what, proof, n}. From Jan's own log, no model."""
        from .brain.ways import WRONG
        logs, bad = Path(str(self.a.cfg.get("paths.logs"))) / "events", {}
        for f in sorted(logs.glob("*.ndjson"))[-days:]:
            q, t0, last = "", 0.0, None
            for line in f.open(encoding="utf-8", errors="replace"):
                if '"user_input"' not in line and '"tool_result"' not in line:
                    continue
                try:
                    e = json.loads(line)
                except ValueError:
                    continue
                d = e.get("data", {})
                if e["type"] == "user_input":
                    text = str(d.get("text", ""))
                    if last and WRONG.search(text) and len(text.split()) < 20 and e["ts"] - t0 < 240:
                        k = ("wrong", last)
                        bad.setdefault(k, []).append(f'asked "{q[:120]}", used {last}, then the owner said "{text[:120]}"')
                    q, t0, last = text, e["ts"], None
                else:
                    last = d.get("name")
                    if d.get("ok") is False and "got no yes" not in str(d.get("text")) and "denied" not in str(d.get("text")).lower():
                        bad.setdefault(("fails", last), []).append(f'{last} failed for "{q[:100]}": {str(d.get("text"))[:200]}')
                    elif (d.get("ms") or 0) > 20000 and last not in ("deep_research", "make_video"):
                        bad.setdefault(("slow", last), []).append(f'{last} took {d["ms"] / 1000:.0f} s for "{q[:100]}"')
        done = {g["what"] for g in self.all() if time.time() - g["at"] < 14 * 86400}
        say = {"wrong": "The tool {} did the wrong thing or did not really work", "fails": "The tool {} keeps failing", "slow": "The tool {} is slow"}
        out = [{"what": say[k].format(n), "proof": rows[-5:], "n": len(rows)} for (k, n), rows in bad.items() if n and len(rows) >= 2]
        from .brain.scrub import hide
        for o in out:
            o["proof"] = [hide(p) for p in o["proof"]]
        return sorted((o for o in out if o["what"] not in done), key=lambda o: -o["n"])

    # -- making one ----------------------------------------------------------
    @property
    def busy(self) -> bool:
        return self.task is not None and not self.task.done()

    def begin(self, what: str, proof: list[str] = (), quiet: bool = False) -> str:
        if self.src is None or self.python is None:
            return "I can't: the source of my program is not on this PC."
        if self.busy:
            return "I am already working on one improvement. I'll tell you when it is done."
        id = time.strftime("%m%d%H%M%S") + os.urandom(2).hex()
        jsonstate.update(self.book, lambda rows: [*(rows or []), {"id": id, "what": what[:600], "at": time.time(), "state": "making"}], [])
        self.task = asyncio.create_task(self._make(id, what, list(proof), quiet), name="growth")
        return ("I'm on it. I work on a copy of my own code, test it, and tell you when it is ready. Nothing changes until you say \"install the improvement\".")

    def _copy(self, to: Path) -> None:
        skip = shutil.ignore_patterns("__pycache__", "*.pyc")
        for d in COPY:
            if (self.src / d).is_dir():
                shutil.copytree(self.src / d, to / d, ignore=skip)
        for f in ("run_assistant.py", "assistant.spec", "pyproject.toml"):
            shutil.copy2(self.src / f, to / f)
        (to / "config").mkdir()                       # settings yes, keys no
        for f in ("config.yaml", "agents.yaml", "vocabulary.txt"):
            if (self.src / "config" / f).is_file():
                shutil.copy2(self.src / "config" / f, to / "config" / f)
        for d in ("logs", "state", "vault", "tests/grown"):
            (to / d).mkdir(parents=True, exist_ok=True)

    def _env(self, at: Path) -> dict:
        """No key of any account goes along."""
        return {**{k: v for k, v in os.environ.items() if not re.search(r"(?i)key|token|secret|password|login|^ASSISTANT_", k)},
                "PYTHONPATH": str(at), "PYTHONUTF8": "1", "PYTHONIOENCODING": "utf-8", "NO_COLOR": "1", "PYTHONDONTWRITEBYTECODE": "1", "ASSISTANT_ROOT": str(at)}

    async def _tests(self, at: Path, only: list[str] | None = None) -> dict[str, tuple[bool, str]]:
        names = only if only is not None else [f"tests/{p.name}" for p in sorted((at / "tests").glob("test_*.py"))] + [f"tests/grown/{p.name}" for p in sorted((at / "tests/grown").glob("test_*.py"))]
        gate, out = asyncio.Semaphore(4), {}

        async def one(n: str) -> None:
            async with gate:
                p = await asyncio.create_subprocess_exec(str(self.python), n, *(["quick"] if n.endswith("test_deep.py") else []), cwd=at, env=self._env(at), stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE,
                                                         stderr=asyncio.subprocess.STDOUT, creationflags=0x08000000 | 0x4000 if os.name == "nt" else 0)
                try:
                    said = (await asyncio.wait_for(p.communicate(), 150))[0].decode("utf-8", "replace")
                except TimeoutError:
                    said = "took too long"
                finally:
                    if p.returncode is None:
                        p.kill()
                        await p.wait()
                out[n] = (p.returncode == 0, "\n".join([x for x in said.splitlines() if "FAIL" in x or "Error" in x][:40]))
        await asyncio.gather(*map(one, names))
        return out

    async def _coder(self, at: Path, prompt: str) -> str:
        """One of the owner's coding agents, held to the copy. Its last words, '' when none could work."""
        from .kernel.procs import is_available, launch_argv
        from .studio import makers
        (at / "BRIEF.md").write_text(prompt, "utf-8")
        short = "Read BRIEF.md in this folder and do exactly what it says, without asking."
        rules = self.home / "agent-rules.json"
        test = re.escape(str(self.python))
        rules.write_text(json.dumps({"allowNonWorkspaceAccess": False, "permissions": {"allow": [rf'command(regex:^\s*(?:&\s*)?"?{test}"?\s+tests[\\/][\w\\/.]+\.py\s*$)'], "deny": []}}), "utf-8")
        for maker in makers.order(self.a.cfg):
            if maker == "antigravity":
                if not is_available("agy"):
                    continue
                full = launch_argv("agy", ["-p", short, "--output-format", "stream-json", "--mode", "accept-edits", "--settings", str(rules)])
            else:
                if not is_available("claude"):
                    continue
                full = launch_argv("claude", ["-p", short, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", "--allowedTools", f"Read,Edit,Write,Glob,Grep,Bash({self.python} tests/*)"])
            p = await asyncio.create_subprocess_exec(*full, cwd=at, env=self._env(at), limit=64 * 1024 * 1024, stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                                                     creationflags=0x08000000 | 0x4000 if os.name == "nt" else 0)
            said = ""

            async def follow() -> None:
                nonlocal said
                while raw := await p.stdout.readline():
                    line = raw.decode("utf-8", "replace")
                    if maker == "antigravity":
                        got = makers.read(line)
                        said = got.get("text") or said
                    else:
                        try:
                            said = str(json.loads(line).get("result") or said)
                        except (ValueError, AttributeError):
                            pass
            try:
                await asyncio.wait_for(follow(), float(self.a.cfg.get("growth.minutes", 25)) * 60)
                await p.wait()
            except TimeoutError:
                said = ""
            finally:
                if p.returncode is None:
                    p.kill()
                    await p.wait()
            if makers.good(p.returncode, said):
                return said.strip()
        return ""

    async def _make(self, id: str, what: str, proof: list[str], quiet: bool) -> None:
        at = self.home / id / "copy"
        why = ""
        try:
            at.mkdir(parents=True)
            await asyncio.to_thread(self._copy, at)
            was = await asyncio.to_thread(_files, at)
            before = asyncio.create_task(self._tests(self.home / id / "copy"))      # what already fails in a copy says nothing about the change
            base = await before
            seen = "\nWhat happened:\n" + "\n".join(f"- {p}" for p in proof) + "\n" if proof else ""
            fence, prompt = ", ".join(f"assistant/{f}" for f in FENCE), ""
            for attempt in range(2):
                prompt = TASK.format(what=what, proof=seen, id=id, fence=fence, files=MOST_FILES, lines=MOST_LINES, python=self.python) + (f"\n\nYour first try was not accepted: {why}\nYour changes are still in this folder. Put that right." if why else "")
                said = await self._coder(at, prompt)
                if not said:
                    why = "no coding agent could work (out of quota or not signed in)"
                    break
                (at / "BRIEF.md").unlink(missing_ok=True)
                changed, diff, why = await asyncio.to_thread(review, self.src, at, was)
                if not changed:
                    why = "I found nothing to change: " + said[:300]
                    break
                if why:
                    continue
                now = await self._tests(at)
                broken = {n: r[1] for n, r in now.items() if worse(base.get(n), r)}
                if broken:                                   # once more, alone: a busy PC fails a test too
                    again = await self._tests(at, list(broken))
                    broken = {n: r[1] for n, r in again.items() if worse(base.get(n), r)}
                if not broken:
                    why = ""
                    break
                why = "these tests fail now: " + "; ".join(f"{n}: {t[:300]}" for n, t in broken.items())
            if why:
                self._set(id, state="dropped", why=why[:600])
                if not quiet:
                    await self._say(f"I tried to improve this in my own code, but I'm not keeping it: {why[:260]}. Nothing was changed.", what)
                return
            (self.home / id / "change.diff").write_text(diff, "utf-8")
            keep = {f: {"was": was.get(f, ""), "now": _sha(at / f)} for f in changed}
            self._set(id, state="ready", files=keep, said=plain(said), tests=len(now))
            same = sum(not r[0] for r in now.values())
            await self._say(f"I improved my own code, and it is ready.\n{plain(said)}\n\nFiles changed in a copy: {len(changed)}. Test files passed: {len(now) - same}" + (f"; {same} can't run fully in a copy and got no worse" if same else "") + ". "
                            f"Say \"install the improvement\" and I'll switch to it when I'm idle, or just ignore it. The exact change: {self.home / id / 'change.diff'}", what)
        except asyncio.CancelledError:
            self._set(id, state="dropped", why="stopped")
            raise
        except Exception as e:
            self._set(id, state="dropped", why=f"{type(e).__name__}: {str(e)[:300]}")
            self.a.bus.emit(EventType.STATUS, text=f"growth: {type(e).__name__}: {str(e)[:200]}")
        finally:
            g = next((g for g in self.all() if g["id"] == id), {})
            if g.get("state") != "ready":
                shutil.rmtree(self.home / id / "copy", ignore_errors=True)        # its own copy, made above

    async def _say(self, text: str, about: str) -> None:
        await self.a.duo._tell(text, about[:100])

    # -- the owner's word --------------------------------------------------
    def takes(self, text: str, phone: bool = False) -> str | None:
        """"Install the improvement" and "undo the improvement", said by the owner. None = not about this."""
        undo = bool(UNDO.match(text))
        g = self.last("installed") if undo else self.last("ready")
        if not g or not (undo or YES.match(text) and (re.search(r"(?i)improvement|upgrade|version|your", text) or time.time() - g.get("told", g["at"]) < 3600)):
            return None
        if phone and self.a.cfg.get("permissions.telegram_always", False) is not True:
            return "For that I need your word in my window on the laptop."
        return self.install(g, undo)

    def install(self, g: dict, undo: bool = False) -> str:
        at, src = self.home / g["id"], self.src
        side = at / ("before" if undo else "copy")
        for f, h in g["files"].items():
            if _sha(src / f) != (h["now"] if undo else h["was"]):
                self._set(g["id"], state="installed" if undo else "outdated")
                return "My code has changed since then, so this one no longer fits. I left everything as it is." + ("" if undo else " Ask me again and I'll make it anew.")
            if not undo and _sha(side / f) != h["now"]:
                self._set(g["id"], state="dropped", why="the copy was changed after its tests")
                return "The tested copy was changed afterwards, so I won't use it."
        self._set(g["id"], state="installing", undo=undo, pid=os.getpid())
        log = (at / "renew.log").open("w", encoding="utf-8")
        subprocess.Popen([str(self.python), str(src / "scripts" / "renew.py"), str(src), str(self.home), g["id"], str(os.getpid()), "undo" if undo else "install"], cwd=src, stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                         env=self._env(src), creationflags=0x08000000 | 0x00000200 | 0x4000 if os.name == "nt" else 0)
        return ("Taking it back." if undo else "Installing it.") + " I build the new version beside me, which takes about four minutes, then switch when I'm idle. If it does not start properly, the old one comes back by itself."

    # -- by itself ---------------------------------------------------------
    def start(self) -> None:
        if self.src is not None and self._watch is None:
            for g in self.all():
                if g["state"] == "making":
                    self._set(g["id"], state="dropped", why="Jan was restarted")
            self._watch = asyncio.create_task(self._days(), name="growth-watch")

    async def stop(self) -> None:
        for t in (self._watch, self.task):
            if t is not None and not t.done():
                t.cancel()

    def idle(self) -> bool:
        a = self.a
        plan = getattr(a, "plan", None)
        return not a.occupied and not getattr(plan, "running", None) and time.time() - max(self.born, getattr(a, "_last_activity", 0)) > 1200 and not (a.missions is not None and a.missions.list(active_only=True))

    async def _days(self) -> None:
        """Tells how an install ended, and once a day, when nothing else is going on, looks for the one thing most worth improving."""
        await asyncio.sleep(20)
        while True:
            try:
                for g in self.all():
                    if g["state"] in ("installed", "undone", "failed") and not g.get("heard"):
                        self._set(g["id"], heard=True)
                        await self._say({"installed": "I'm running my improved version now. If something seems off, say \"undo the improvement\".", "undone": "The improvement is out again; I'm back to how I was.",
                                         "failed": "The improved version did not start properly, so I went back to the old one. Nothing is lost."}[g["state"]], g["what"])
                mark = self.home / "looked.txt"
                today = time.strftime("%Y-%m-%d")
                if self.a.cfg.get("growth.daily", True) and self.idle() and not self.busy and not self.last("ready", "installing") and (not mark.is_file() or mark.read_text() != today):
                    mark.parent.mkdir(parents=True, exist_ok=True)
                    mark.write_text(today)
                    if found := await asyncio.to_thread(self.notice):
                        self.begin(found[0]["what"], found[0]["proof"], quiet=True)
            except asyncio.CancelledError:
                raise
            except Exception as e:
                self.a.bus.emit(EventType.STATUS, text=f"growth: {type(e).__name__}: {str(e)[:160]}")
            await asyncio.sleep(600)

    def lines(self) -> str:
        word = {"making": "being made and tested", "ready": "ready, waiting for \"install the improvement\"", "dropped": "not kept", "installing": "being installed", "installed": "installed", "undone": "taken back",
                "failed": "did not start, old version back", "outdated": "no longer fits"}
        rows = [f"- {time.strftime('%d %b %H:%M', time.localtime(g['at']))}: {g['what'][:140]} ({word.get(g['state'], g['state'])}{': ' + g['why'][:140] if g.get('why') else ''})" for g in self.all()[-8:]]
        ideas = [f"- {o['what']} ({o['n']} times lately)" for o in self.notice()[:5]]
        return ("Improvements to my own code:\n" + "\n".join(rows) if rows else "I have not changed my own code yet.") + ("\nWorth improving next:\n" + "\n".join(ideas) if ideas else "")
