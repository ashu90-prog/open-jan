"""The last dozen: small things that kept coming up while testing the rest."""

from __future__ import annotations

import asyncio
import os
import re
import time
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_extra(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    A = ctx.assistant
    HOME = Path.home()

    def S(n: str) -> Path:
        d = Path(str(cfg.get("paths.logs"))).parent / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / n

    @reg.tool("tools_by_tier",
              "Which tools can act without asking, so you know what the Auto button "
              "actually turns loose.",
              _obj({"tier": STR}), Tier.SAFE)
    def tools_by_tier(tier: str = "dangerous") -> ToolResult:
        want = tier.strip().lower()
        rows = [(n, t) for n, t in A.tools._tools.items()
                if t.tier.value == want]
        if not rows:
            kinds = sorted({t.tier.value for t in A.tools._tools.values()})
            return ToolResult(False, f"no tier called {want!r}. "
                                     f"Have: {', '.join(kinds)}")
        body = [f"{len(rows)} {want} tool(s) out of {len(A.tools._tools)}:"]
        for n, t in sorted(rows):
            body.append(f"  {n:<28} {(t.description or '')[:70]}")
        if want == "dangerous":
            body.append("\nThese ask every time -- EXCEPT while Auto is on, "
                        "when nothing asks at all, including these.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("describe_error",
              "What a Python or Windows error message usually means, in plain words.",
              _obj({"message": STR}, ["message"]), Tier.SAFE)
    def describe_error(message: str) -> ToolResult:
        m = message.lower()
        hints = [
            ("publickey", "host key verification",
             "The server does not have your SSH key. Check ssh-add -l, and that the public key (.pub) is added on the "
             "other side, for example under GitHub settings, SSH keys."),
            ("eaddrinuse", "address already in use", "10048",
             "Another program already uses that port. whats_on_port says which; stop it or pick another port."),
            ("cors",
             "The browser blocked the page from calling another site. The SERVER must send Access-Control-Allow-Origin; "
             "nothing in the page itself can fix it."),
            ("429", "rate limit", "too many requests", "quota",
             "Too many requests in a short time, or the free limit is used up. Wait, send fewer, or use another key or model."),
            ("401", "unauthorized", "invalid api key",
             "The key or login is missing, wrong or expired. Check it is set in this program's environment."),
            ("404",
             "The address does not exist on that server. Check the path, the spelling and http or https."),
            ("500", "internal server error",
             "The server itself broke. The reason is in the server's log, not in the browser."),
            ("enoent", "cannot find module",
             "A file or package is missing. Run npm install in the folder with package.json, and check the path."),
            ("not recognized as", "command not found",
             "The program is not installed, or its folder is not on PATH. check_path shows where it looks."),
            ("syntaxerror", "unexpected token", "indentationerror",
             "The code itself is mistyped at, or just before, the line named: often a missing bracket, quote or colon."),
            ("indexerror", "out of range",
             "It asked for a position past the end of the list. Check the length, and remember counting starts at 0."),
            ("cannot read propert", "is not a function", "undefined",
             "JavaScript used something that is undefined. Log it just before that line; often the data has not arrived yet."),
            ("out of memory", "heap",
             "It ran out of memory. Load less at once, or stream the file instead of reading it whole."),
            ("merge conflict", "conflict (content)",
             "Git cannot choose between two edits. Open the files with <<<<<<<, keep what is right, then git add and commit."),
            ("permissionerror", "winerror 5", "access is denied", "permission denied",
             "Something else has the file open, or it needs administrator "
             "rights. On Windows a running program locks its own files."),
            ("filenotfounderror", "no such file",
             "The path is wrong, or relative to a different folder than you "
             "think. Print the resolved absolute path to be sure."),
            ("modulenotfounderror", "no module named",
             "The package is not installed in THIS interpreter. A project with "
             "its own .venv needs it installed there, not globally."),
            ("unicodedecodeerror",
             "The file is not the encoding being assumed -- often cp1252 from "
             "an older program, or it is binary. detect_encoding says which."),
            ("jsondecodeerror", "expecting value",
             "The text is not valid JSON. Often it is an HTML error page that "
             "arrived where JSON was expected -- print the first 200 characters."),
            ("connectionrefused", "winerror 10061",
             "Nothing is listening on that port. The server is not running, or "
             "it is on a different port. whats_on_port checks."),
            ("timeout", "timed out",
             "The other end did not answer in time. Either it is slow, or the "
             "request is being blocked silently."),
            ("ssl", "certificate verify failed",
             "The certificate could not be checked. A wrong system clock "
             "causes this surprisingly often -- time_sync checks it."),
            ("recursionerror", "maximum recursion",
             "Something calls itself without a base case. The traceback "
             "repeats -- the repeating part is the loop."),
            ("keyerror",
             "A dictionary key that is not there. Print the keys that ARE "
             "there; it is usually a typo or a different shape than expected."),
            ("typeerror", "nonetype",
             "Something returned None where a value was expected. Find the call "
             "that returned nothing -- often a function with no return."),
            ("winerror 32", "being used by another process",
             "A file is locked. Close whatever has it open, or wait -- "
             "antivirus scanners hold new files briefly."),
            ("0xc0000005", "access violation",
             "A native crash, not a Python error. Usually a bad binary wheel "
             "for this machine -- try an older version of the package."),
        ]
        found = []
        for entry in hints:
            keys, explanation = entry[:-1], entry[-1]
            if any(k in m for k in keys):
                found.append(explanation)
        if not found:
            return ToolResult(False, "no note on that one. The first line of a "
                                     "traceback names the error type, and the "
                                     "LAST frame is usually where it happened.")
        return ToolResult(True, "\n\n".join(f"  {f}" for f in found[:3]))

    @reg.tool("note_template",
              "Start a note from a template -- a meeting, a decision, a chapter of "
              "revision -- so the shape is already right.",
              _obj({"kind": STR, "title": STR}, ["kind"]), Tier.WRITE)
    def note_template(kind: str, title: str = "") -> ToolResult:
        today = date.today().isoformat()
        name = title or f"{kind} {today}"
        templates = {
            "meeting": (f"# {name}\n\n_{today}_\n\n## Who\n\n## What was decided\n\n"
                        f"## What I have to do\n- [ ] \n\n## Open questions\n"),
            "decision": (f"# {name}\n\n_{today}_\n\n## What was decided\n\n"
                         f"## Why\n\n## What was rejected, and why\n\n"
                         f"## How we would know it was wrong\n"),
            "revision": (f"# {name}\n\n_{today}_\n\n## Key points\n\n"
                         f"## Definitions\n\n## Diagrams to redraw\n\n"
                         f"## Questions I got wrong\n"),
            "project": (f"# {name}\n\n_{today}_\n\n## What it is\n\n"
                        f"## Where it stands\n\n## Next step\n\n## Blocked by\n"),
            "bug": (f"# {name}\n\n_{today}_\n\n## What happens\n\n"
                    f"## What should happen\n\n## How to reproduce\n1. \n\n"
                    f"## What I have tried\n\n## Cause\n"),
            "daily": (f"# {today}\n\n## Done\n\n## Learned\n\n## Tomorrow\n"),
        }
        k = kind.strip().lower()
        body = templates.get(k)
        if body is None:
            return ToolResult(False, f"no template called {kind!r}. "
                                     f"Have: {', '.join(sorted(templates))}")
        vault = getattr(A, "vault", None)
        if vault is None:
            return ToolResult(True, body)
        try:
            p = vault.write(k, name, body)
        except Exception as e:
            return ToolResult(False, f"could not write the note: {e}")
        return ToolResult(True, f"created {p}\n\n{body[:400]}")

    @reg.tool("list_note_templates", "The note templates available.",
              _obj({}), Tier.SAFE)
    def list_note_templates() -> ToolResult:
        return ToolResult(True,
                          "  meeting   who, decisions, actions, questions\n"
                          "  decision  what, why, what was rejected\n"
                          "  revision  key points, definitions, diagrams\n"
                          "  project   what it is, where it stands, next step\n"
                          "  bug       symptom, expected, steps, cause\n"
                          "  daily     done, learned, tomorrow")

    @reg.tool("whats_running_since",
              "Programs started recently -- for working out what began at the moment "
              "something went wrong.",
              _obj({"minutes": INT}), Tier.SAFE)
    async def whats_running_since(minutes: int = 30) -> ToolResult:
        cutoff = time.time() - max(1, int(minutes)) * 60

        def _scan():
            import psutil
            rows = []
            for p in psutil.process_iter(["name", "create_time", "exe"]):
                try:
                    ct = p.info["create_time"]
                    if ct and ct >= cutoff:
                        rows.append((ct, p.info["name"] or "?",
                                     p.info["exe"] or ""))
                except Exception:
                    continue
            return sorted(rows, reverse=True)

        try:
            rows = await asyncio.to_thread(_scan)
        except ImportError:
            return ToolResult(False, "psutil is not installed.")
        if not rows:
            return ToolResult(True, f"nothing started in the last "
                                    f"{minutes} minute(s).")
        body = [f"{len(rows)} process(es) started in the last "
                f"{minutes} minute(s):"]
        for ct, name, exe in rows[:35]:
            ago = (time.time() - ct) / 60
            body.append(f"  {ago:5.1f} min ago  {name:<26} {exe[:50]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("bookmark_path",
              "Remember a folder or file under a short name, so it can be referred to "
              "later without typing the whole path.",
              _obj({"name": STR, "path": STR, "remove": BOOL}), Tier.SAFE)
    def bookmark_path(name: str = "", path: str = "",
                      remove: bool = False) -> ToolResult:
        p = S("bookmarks.json")
        if name and remove:
            _update(p, lambda cur: {k: v for k, v in (cur or {}).items()
                                    if k != name.strip()}, {})
            return ToolResult(True, f"removed {name}.")
        if name and path:
            target = Path(path)
            if not target.exists():
                return ToolResult(False, f"no such path: {target}")
            _update(p, lambda cur: {**(cur or {}),
                                    name.strip(): str(target.resolve())}, {})
            return ToolResult(True, f"{name} -> {target.resolve()}")
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "no bookmarks. Give a name and a path.")
        if name:
            hit = rows.get(name.strip())
            if not hit:
                near = [k for k in rows if name.strip().lower() in k.lower()]
                return ToolResult(False, f"no bookmark called {name!r}."
                                  + (f" Close: {', '.join(near)}" if near else ""))
            exists = Path(hit).exists()
            return ToolResult(exists, f"{name} -> {hit}"
                              + ("" if exists else "   (no longer there)"))
        body = [f"{len(rows)} bookmark(s):"]
        for k, v in sorted(rows.items()):
            gone = "" if Path(v).exists() else "   (missing)"
            body.append(f"  {k:<18} {v}{gone}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("recent_commands",
              "Shell commands Jan has run lately, from its own record -- for repeating "
              "one without retyping it.",
              _obj({"limit": INT}), Tier.SAFE)
    def recent_commands(limit: int = 20) -> ToolResult:
        import glob
        import json as _json
        logs = Path(str(cfg.get("paths.logs"))) / "events"
        files = sorted(glob.glob(str(logs / "*.ndjson")))[-3:]
        rows = []
        for f in files:
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        try:
                            e = _json.loads(line)
                        except Exception:
                            continue
                        d = e.get("data") or {}
                        if e.get("type") == "tool_call" and \
                                d.get("name") in ("run_command", "run_in_terminal",
                                                  "run_script_local"):
                            args = d.get("args") or {}
                            cmd = str(args.get("command") or args.get("script")
                                      or "")
                            if cmd:
                                rows.append((e.get("ts", 0), cmd))
            except OSError:
                continue
        if not rows:
            return ToolResult(True, "no shell commands in the recent record.")
        rows.sort(reverse=True)
        n = max(1, min(int(limit), 80))
        seen, body = set(), [f"{len(rows)} command(s) recently:"]
        for ts, cmd in rows:
            if cmd in seen:
                continue
            seen.add(cmd)
            when = time.strftime("%d %b %H:%M", time.localtime(ts)) if ts else "?"
            body.append(f"  {when}  {cmd[:110]}")
            if len(seen) >= n:
                break
        return ToolResult(True, "\n".join(body))

    @reg.tool("confirm_understanding",
              "Jan states back what it thinks it has been asked and what it is about to "
              "do, before doing it. For a long or costly task.",
              _obj({"task": STR, "steps": ARR, "risks": STR}, ["task"]), Tier.SAFE)
    def confirm_understanding(task: str, steps: list | None = None,
                              risks: str = "") -> ToolResult:
        body = [f"what I understand: {task}"]
        if steps:
            body.append("what I would do:")
            for i, s in enumerate([str(x) for x in steps if str(x).strip()], 1):
                body.append(f"  {i}. {s}")
        if risks:
            body.append(f"what could go wrong: {risks}")
        body.append("")
        body.append("Nothing has been done. Say go ahead, or correct me.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("file_preview",
              "A safe look at the start of any file -- text as text, binary as a hex "
              "dump -- without opening it in a program.",
              _obj({"path": STR, "lines": INT}, ["path"]), Tier.SAFE)
    def file_preview(path: str, lines: int = 20) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        head = p.read_bytes()[:8192]
        try:
            text = head.decode("utf-8")
            printable = sum(1 for c in text if c.isprintable() or c in "\n\r\t")
            if printable / max(len(text), 1) > 0.9:
                n = max(1, min(int(lines), 200))
                return ToolResult(True,
                                  f"{p.name} ({p.stat().st_size:,} bytes, text):\n"
                                  + "\n".join(f"  {l[:160]}"
                                              for l in text.splitlines()[:n]))
        except UnicodeDecodeError:
            pass
        rows = []
        for off in range(0, min(len(head), 256), 16):
            chunk = head[off:off + 16]
            hexed = " ".join(f"{b:02x}" for b in chunk)
            shown = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
            rows.append(f"  {off:08x}  {hexed:<47}  {shown}")
        return ToolResult(True, f"{p.name} ({p.stat().st_size:,} bytes, binary):\n"
                          + "\n".join(rows)
                          + "\n  check_file_safety says what kind of file it is.")

    @reg.tool("disk_write_test",
              "How fast this disk actually writes, measured rather than assumed. Writes "
              "a temporary file and removes it.",
              _obj({"mb": INT}), Tier.SAFE)
    async def disk_write_test(mb: int = 50) -> ToolResult:
        size = max(5, min(int(mb), 500))
        target = HOME / "Documents" / f".jan-disktest-{os.getpid()}.tmp"

        def _run():
            block = os.urandom(1 << 20)
            t0 = time.time()
            with open(target, "wb") as fh:
                for _ in range(size):
                    fh.write(block)
                fh.flush()
                os.fsync(fh.fileno())
            write = time.time() - t0
            t1 = time.time()
            total = 0
            with open(target, "rb") as fh:
                while True:
                    b = fh.read(1 << 20)
                    if not b:
                        break
                    total += len(b)
            read = time.time() - t1
            return write, read

        try:
            write, read = await asyncio.to_thread(_run)
        except Exception as e:
            return ToolResult(False, f"the test could not run: {e}")
        finally:
            try:
                target.unlink(missing_ok=True)
            except OSError:
                pass
        wspeed = size / write if write else 0
        rspeed = size / read if read else 0
        verdict = ("an SSD, and a fast one" if wspeed > 400 else
                   "an SSD" if wspeed > 150 else
                   "a slow SSD or a fast hard disk" if wspeed > 60 else
                   "a hard disk, or something is contending for it")
        return ToolResult(True,
                          f"  wrote {size} MB in {write:.2f}s -> "
                          f"{wspeed:,.0f} MB/s\n"
                          f"  read it back in {read:.2f}s -> "
                          f"{rspeed:,.0f} MB/s\n"
                          f"  that looks like {verdict}\n"
                          f"  (read speed is flattered by the cache; "
                          f"the write figure is the honest one)")

    @reg.tool("whoami_summary",
              "Everything Jan knows about its owner, from config and its own memory -- so "
              "it is visible rather than implied.",
              _obj({}), Tier.SAFE)
    def whoami_summary() -> ToolResult:
        body = [f"  name:    {cfg.get('identity.owner', '(not set)')}",
                f"  place:   {cfg.get('identity.place', '(not set)')}",
                f"  persona: {cfg.get('identity.persona', '(not set)')}"]
        try:
            facts = A.store.facts(limit=25)
            if facts:
                body.append(f"  remembered facts ({len(facts)}):")
                for f in facts[:18]:
                    body.append(f"    {f.key}: {str(f.value)[:70]}")
        except Exception:
            pass
        try:
            from ..builtin.orgpack import register_org  # noqa: F401
            projects = _load(S("projects.json"), {}) or {}
            live = [k for k, v in projects.items() if not v.get("done")]
            if live:
                body.append(f"  live projects: {', '.join(live[:8])}")
        except Exception:
            pass
        body.append("\n  forget removes a fact; remember adds one.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("sanity_check_number",
              "Is a number plausible? Checks it against what that kind of quantity "
              "usually is, so a slipped decimal point gets caught.",
              _obj({"value": NUM, "what": STR}, ["value", "what"]), Tier.SAFE)
    def sanity_check_number(value: float, what: str) -> ToolResult:
        v = float(value)
        ranges = {
            "age": (0, 120, "years"),
            "percent": (0, 100, "%"),
            "percentage": (0, 100, "%"),
            "temperature": (-60, 60, "C outdoors"),
            "marks": (0, 100, "out of 100"),
            "ram": (1, 256, "GB"),
            "disk": (16, 20000, "GB"),
            "price": (0, 10_000_000, "currency units"),
            "distance": (0, 20000, "km"),
            "weight": (0, 300, "kg for a person"),
            "height": (30, 250, "cm for a person"),
            "hours": (0, 24, "hours in a day"),
            "pulse": (30, 220, "beats a minute"),
        }
        key = next((k for k in ranges if k in what.lower()), None)
        if key is None:
            return ToolResult(True, f"no usual range known for {what!r}, "
                                    f"so {v:,.6g} cannot be checked. "
                                    f"Known kinds: {', '.join(sorted(ranges))}")
        lo, hi, unit = ranges[key]
        if lo <= v <= hi:
            return ToolResult(True, f"{v:,.6g} is a plausible {key} "
                                    f"({lo}-{hi} {unit}).")
        off_by_ten = any(lo <= v * f <= hi for f in (0.1, 10, 0.01, 100))
        note = ("\n  It would be in range if the decimal point moved -- "
                "that is the usual cause." if off_by_ten else "")
        return ToolResult(False, f"{v:,.6g} is OUTSIDE the usual range for "
                                 f"{key} ({lo}-{hi} {unit}).{note}")
