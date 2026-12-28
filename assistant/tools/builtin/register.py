"""Register every built-in tool against the registry.

Tiers are assigned here, deliberately in one readable list, so the risk surface
of the whole assistant can be audited by reading a single file.
"""

from __future__ import annotations

import asyncio
import fnmatch
import os
import platform
import re
import shutil
import subprocess
import time
from pathlib import Path

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult

RETIRED = ("pointer_info", "tools_by_tier", "search_web", "hash_large_file",
           "find_duplicates", "element_info", "loan_payment", "write_clipboard")

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _in_allowed_root(cfg, p: Path) -> bool:
    roots = [Path(r).resolve() for r in (cfg.get("permissions.allow_roots") or [])]
    try:
        rp = p.resolve()
    except OSError:
        return False
    return any(_is_within(rp, r) for r in roots)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.relative_to(parent)
        return True
    except ValueError:
        return False


_NESTED = re.compile(r"(?is)^\s*powershell(?:\.exe)?(?:\s+-(?:NoProfile|NonInteractive|NoLogo|ExecutionPolicy\s+\w+))*\s+-(?:Command|c)\s+(?:\"(?P<q>.*)\"|'(?P<s>[^']*)')\s*$")


def unwrapped(command: str) -> str:
    """The line inside `powershell -Command "..."`. Run as it stands, the outer PowerShell would empty every $_ first."""
    m = _NESTED.match(command)
    if m is None:
        return command
    return m["s"] if m["s"] is not None else re.sub(r'\\"|`"|""', '"', m["q"]).replace("`$", "$")


def _denied(cfg, p: Path) -> bool:
    s = str(p).replace("\\", "/")
    return any(fnmatch.fnmatch(s, pat) or fnmatch.fnmatch(p.name, pat)
               for pat in (cfg.get("permissions.deny_globs") or []))


def register_all(reg: Registry, ctx) -> None:
    """ctx carries: cfg, vault, store, index, controller, runner, bus, missions,
    assistant."""
    cfg = ctx.cfg

    # ---------------- vault / context ---------------------------------
    @reg.tool("vault_search",
              "Search the owner's notes AND their mirrored Claude context "
              "(changelog, session logs, project memory). Use this FIRST for any "
              "question about the owner, their projects, servers or history.",
              _obj({"query": STR, "limit": INT,
                    "source": {"type": "string", "enum": ["vault", "context", "any"]}},
                   ["query"]), Tier.SAFE)
    def vault_search(query: str, limit: int = 6, source: str = "any") -> ToolResult:
        src = None if source in ("any", "", None) else source
        hits = ctx.index.search(query, limit=max(1, min(int(limit), 15)), source=src)
        if not hits:
            return ToolResult(True, f"No matches for {query!r}.")
        lines = [f"{len(hits)} match(es) for {query!r}:"]
        for h in hits:
            rel = h.path
            try:
                rel = str(Path(h.path).relative_to(Path.home()))
            except ValueError:
                pass
            lines.append(f"- [{h.source}] {rel}\n    {h.snippet[:240]}")
        return ToolResult(True, "\n".join(lines), {"hits": len(hits)})

    @reg.tool("vault_read", "Read one note or context file in full, by the path "
                            "vault_search or the vault map gave you.",
              _obj({"path": STR, "max_chars": INT}, ["path"]), Tier.SAFE)
    def vault_read(path: str, max_chars: int = 6000) -> ToolResult:
        note = ctx.vault.read(path)
        if note is not None and note.path.exists():
            body = note.body.strip()
            return ToolResult(True, f"# {note.title}\n{body[:max_chars]}")
        p = Path(path).expanduser()
        if not p.is_absolute():
            for root in (Path(str(cfg.get("paths.vault"))),
                         *[Path(r) for r in (cfg.get("paths.context_sources") or [])]):
                cand = root / path
                if cand.exists():
                    p = cand
                    break
        if not p.exists() or not p.is_file():
            return ToolResult(False, f"Not found: {path}")
        if _denied(cfg, p):
            return ToolResult(False, f"Refused: {p.name} matches a deny rule.")
        text = p.read_text(encoding="utf-8", errors="replace")
        return ToolResult(True, text[:max_chars])

    @reg.tool("vault_write",
              "Write or append a note in the vault. Use this for anything durable and "
              "narrative: a decision, a system description, what happened today, a person. "
              "Link related notes with [[Wiki Links]].",
              _obj({"folder": {"type": "string",
                               "enum": ["Inbox", "Daily", "People", "Projects",
                                        "Systems", "Knowledge", "Decisions", "Commitments"]},
                    "title": STR, "body": STR, "description": STR, "append": BOOL},
                   ["folder", "title", "body"]), Tier.WRITE)
    def vault_write(folder: str, title: str, body: str, description: str = "",
                    append: bool = False) -> ToolResult:
        meta = {"description": description} if description else {}
        p = ctx.vault.write(folder, title, body, meta=meta, append=append)
        ctx.vault.build_map()
        ctx.index.scan([(Path(str(cfg.get("paths.vault"))), "vault")])
        rel = p.relative_to(Path(str(cfg.get("paths.vault"))))
        from ...kernel.events import EventType
        if ctx.bus:
            ctx.bus.emit(EventType.VAULT_WRITE, path=str(rel), title=title)
        return ToolResult(True, f"{'Appended to' if append else 'Wrote'} {rel}")

    @reg.tool("vault_backlinks", "Find which notes link to a given note.",
              _obj({"title": STR}, ["title"]), Tier.SAFE)
    def vault_backlinks(title: str) -> ToolResult:
        links = ctx.vault.backlinks(title)
        return ToolResult(True, "\n".join(f"- {l}" for l in links) or f"Nothing links to {title}.")

    # ---------------- memory -------------------------------------------
    @reg.tool("remember", "Store a short durable fact as key: value. For narrative, "
                          "use vault_write instead.",
              _obj({"key": STR, "value": STR, "source": STR}, ["key", "value"]), Tier.WRITE)
    def remember(key: str, value: str, source: str = "conversation") -> ToolResult:
        from ...brain.heart import SECRETISH
        from ...brain.scrub import scrub
        if SECRETISH.search(key) or SECRETISH.search(value) or scrub(f"{key} {value}")[1]:
            return ToolResult(False, "That looks like a secret (a password, key, PIN or card), so I do not keep it in "
                                     "memory. secure_note stores it locked with a passphrase.")
        ctx.store.remember(key, value, source)
        return ToolResult(True, f"Remembered {key} = {value}")

    @reg.tool("forget", "Delete a stored fact by key.", _obj({"key": STR}, ["key"]), Tier.WRITE)
    def forget(key: str) -> ToolResult:
        return ToolResult(True, "Forgotten." if ctx.store.forget(key) else f"No fact {key!r}.")

    @reg.tool("commit_to", "Record something the owner said they would do, so it can be "
                           "brought up later.",
              _obj({"what": STR, "due": STR}, ["what"]), Tier.WRITE)
    def commit_to(what: str, due: str = "") -> ToolResult:
        cid = ctx.store.commit_to(what, due)
        return ToolResult(True, f"Noted as commitment [{cid}].")

    @reg.tool("complete_commitment", "Mark a commitment done.", _obj({"id": INT}, ["id"]),
              Tier.WRITE)
    def complete_commitment(id: int) -> ToolResult:
        return ToolResult(True, "Marked done." if ctx.store.complete(int(id)) else "No open commitment with that id.")

    # ---------------- files ---------------------------------------------
    @reg.tool("list_dir", "List a directory.", _obj({"path": STR}, ["path"]), Tier.SAFE)
    def list_dir(path: str) -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_dir():
            return ToolResult(False, f"Not a directory: {p}")
        rows = []
        for item in sorted(p.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))[:200]:
            if _denied(cfg, item):
                continue
            kind = "dir " if item.is_dir() else "file"
            size = "" if item.is_dir() else f" {item.stat().st_size:,}b"
            rows.append(f"{kind} {item.name}{size}")
        return ToolResult(True, f"{p}\n" + "\n".join(rows))

    @reg.tool("read_file", "Read a text file from disk.",
              _obj({"path": STR, "max_chars": INT}, ["path"]), Tier.SAFE)
    def read_file(path: str, max_chars: int = 6000) -> ToolResult:
        p = Path(path).expanduser()
        if not p.is_file():
            return ToolResult(False, f"{p} is a folder; list_dir shows what is in it." if p.is_dir() else f"Not a file: {p}")
        if _denied(cfg, p):
            return ToolResult(False, f"Refused: {p.name} matches a deny rule "
                                     "(secrets are never read).")
        try:
            return ToolResult(True, p.read_text(encoding="utf-8", errors="replace")[:max_chars])
        except OSError as e:
            return ToolResult(False, str(e))

    @reg.tool("write_file", "Write a text file. Only inside the allowed roots.",
              _obj({"path": STR, "content": STR, "append": BOOL}, ["path", "content"]),
              Tier.WRITE)
    def write_file(path: str, content: str, append: bool = False) -> ToolResult:
        p = Path(path).expanduser()
        if not _in_allowed_root(cfg, p):
            roots = ", ".join(str(r) for r in (cfg.get("permissions.allow_roots") or []))
            return ToolResult(False, f"Refused: {p} is outside the allowed roots ({roots}).")
        if _denied(cfg, p):
            return ToolResult(False, f"Refused: {p.name} matches a deny rule.")
        p.parent.mkdir(parents=True, exist_ok=True)
        with p.open("a" if append else "w", encoding="utf-8") as fh:
            fh.write(content)
        return ToolResult(True, f"{'Appended' if append else 'Wrote'} {len(content)} chars to {p}")

    @reg.tool("find_files", "Find files by glob under a directory.",
              _obj({"root": STR, "pattern": STR, "limit": INT}, ["root", "pattern"]), Tier.SAFE)
    def find_files(root: str, pattern: str, limit: int = 60) -> ToolResult:
        rp = Path(root).expanduser()
        if not rp.is_dir():
            return ToolResult(False, f"Not a directory: {rp}")
        out = []
        for i, m in enumerate(rp.rglob(pattern)):
            if i > 5000 or len(out) >= limit:
                break
            if not _denied(cfg, m):
                out.append(str(m))
        return ToolResult(True, "\n".join(out) or "No matches.")

    # ---------------- shell ----------------------------------------------
    @reg.tool("run_command",
              "Run a shell command on this PC and return its output. Use for git, npm, "
              "adb, python and other CLI work. Not for destructive commands without saying so.",
              _obj({"command": STR, "cwd": STR, "timeout": INT}, ["command"]), Tier.EXEC)
    def run_command(command: str, cwd: str = "", timeout: int = 120) -> ToolResult:
        workdir = Path(cwd).expanduser() if cwd else Path.home() / "Documents"
        if not workdir.is_dir():
            return ToolResult(False, f"No such directory: {workdir}")
        from ...brain.scrub import without_keys
        try:
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", unwrapped(command)], env=without_keys(),
                               cwd=str(workdir), capture_output=True, text=True,
                               timeout=max(1, min(int(timeout), 600)),
                               encoding="utf-8", errors="replace")
        except subprocess.TimeoutExpired:
            return ToolResult(False, f"Timed out after {timeout}s.")
        out = ((r.stdout or "") + (("\n[stderr]\n" + r.stderr) if r.stderr else "")).strip()
        from ...brain.scrub import scrub
        out, _ = scrub(out)
        return ToolResult(r.returncode == 0, out[:6000] or f"(exit {r.returncode}, no output)",
                          {"exit_code": r.returncode})

    # ---------------- agents ------------------------------------------------
    @reg.tool("list_agents", "List the headless coding agents installed on this PC.",
              _obj({}), Tier.SAFE)
    def list_agents() -> ToolResult:
        rows = [f"{'available' if a['available'] else 'missing  '}  {a['name']:12} "
                f"{a['description']}" for a in ctx.runner.catalogue()]
        return ToolResult(True, "\n".join(rows))

    @reg.tool("launch_agent",
              "Launch a headless coding agent to do a real task in the background. Give it a "
              "full, self-contained brief -- it cannot see this conversation. Returns a job id "
              "immediately; the owner can keep talking while it works.",
              _obj({"agent": {"type": "string",
                              "enum": ["claude", "codex", "opencode", "antigravity",
                                       "gemini"]},
                    "prompt": STR, "cwd": STR, "detach": BOOL}, ["agent", "prompt"]), Tier.EXEC)
    async def launch_agent(agent: str, prompt: str, cwd: str = "", detach: bool = False) -> ToolResult:
        own = getattr(getattr(ctx, "growth", None), "src", None)
        if own and cwd and _is_within(Path(cwd).expanduser().resolve(), Path(own).resolve()):
            # Jan's own program: never edited while it runs. The same wish, done in a tested copy.
            said = ctx.growth.begin(prompt)
            return ToolResult(said.startswith("I'm on it"), said)
        try:
            job = await ctx.runner.launch(agent, prompt, cwd, detach)
        except ValueError as e:
            return ToolResult(False, str(e))
        return ToolResult(True, f"Launched {agent} as job [{job.id}] in {job.cwd}. "
                                f"Ask for its status any time.", {"job_id": job.id})

    @reg.tool("job_status", "Check background agent jobs. Omit job_id for all of them.",
              _obj({"job_id": STR}), Tier.SAFE)
    def job_status(job_id: str = "") -> ToolResult:
        return ToolResult(True, ctx.runner.status(job_id))

    @reg.tool("job_logs", "Read the recent output of a background agent job.",
              _obj({"job_id": STR, "lines": INT}, ["job_id"]), Tier.SAFE)
    def job_logs(job_id: str, lines: int = 40) -> ToolResult:
        return ToolResult(True, ctx.runner.logs(job_id, int(lines)))

    @reg.tool("stop_job", "Stop a running background agent job.",
              _obj({"job_id": STR}, ["job_id"]), Tier.EXEC)
    async def stop_job(job_id: str) -> ToolResult:
        return ToolResult(True, await ctx.runner.stop(job_id))

    # ---------------- desktop -------------------------------------------------
    @reg.tool("desktop_command",
              "THE DEFAULT WAY TO DO ANYTHING ON THIS PC. Runs one real UI action "
              "immediately: 'open brave', 'open downloads', 'scroll down', 'press ctrl+t', "
              "'type hello world', 'click Save' (clicks a control by its name), "
              "'volume up', 'lock', 'screenshot', 'minimise'. Use this instead of shell "
              "commands for anything involving windows, apps, clicking or typing.",
              _obj({"command": STR}, ["command"]), Tier.INSTANT)
    async def desktop_command(command: str) -> ToolResult:
        res = await ctx.controller.command(command)
        if not res.ok and res.tier == "":
            return ToolResult(False, f"{command!r} is not a single UI action. Chain simple "
                                     "ones with desktop_sequence, or use desktop_plan.")
        return ToolResult(res.ok, f"{res.text} ({res.tier}, {res.ms}ms)")

    @reg.tool("improve_myself",
              "Fix or extend Jan's OWN program code (fix yourself, improve your code, you keep doing X wrong so repair it, add this ability to yourself). "
              "A coding agent works in a copy, everything is tested, and the owner is told; only the owner can install it afterwards. "
              "what: the fault or wish with every detail and example the owner gave.",
              _obj({"what": STR}, ["what"]), Tier.EXEC)
    async def improve_myself(what: str) -> ToolResult:
        said = ctx.growth.begin(what)
        return ToolResult(said.startswith("I'm on it"), said)

    @reg.tool("my_improvements", "What Jan changed in its own code, what is ready to install, and what goes wrong most often lately and is worth improving next.",
              _obj({}), Tier.SAFE)
    async def my_improvements() -> ToolResult:
        import asyncio as _a
        return ToolResult(True, await _a.to_thread(ctx.growth.lines))

    @reg.tool("act_now",
              "Carry out plain orders on the PC at once, one after another, each checked: open, close, switch to, "
              "minimise, maximise, snap <app> left, volume 40, mute, brightness 60, new tab, close tab, refresh, go back, "
              "scroll down, press ctrl+s, type <text>, click <words>, search <site> for <words>, play <song> on spotify, play <video> on youtube (never a search when play was said). "
              "The fastest way for anything it covers; several orders go in one call.",
              _obj({"orders": {"type": "array", "items": STR}}, ["orders"]), Tier.INSTANT)
    async def act_now(orders: list) -> ToolResult:
        import asyncio as _a
        from ...desktop import play as _play, stage as _stage, swift as _swift
        rows = [str(o) for o in (orders if isinstance(orders, list) else [orders])][:12]

        def go():
            acts = []
            for r in rows:
                got = _swift.plan(r, lambda do, name: True if len(rows) > 1 else _swift._known(do, name)) or ([_swift.Act("music", r)] if _play.asked(r) else None)
                if not got:
                    return False, f"{r!r} is not a plain order. Nothing was done."
                acts += got
            return _swift.run(acts)
        try:
            return ToolResult(*await _a.to_thread(go))
        except _stage.InUse as e:
            return ToolResult(False, str(e))

    @reg.tool("desktop_sequence",
              "Run several simple UI actions back to back, in order. Each item is the same "
              "kind of string desktop_command takes. Use this for ordinary multi-step UI "
              "work, e.g. ['focus brave', 'press ctrl+t', 'type github.com', 'press enter']. "
              "Steps are plain UI actions, NOT tool names. Extra verbs available here: "
              "'focus <window title or app>' and 'wait <milliseconds>'. "
              "Stops at the first failure and reports where.",
              _obj({"steps": {"type": "array", "items": STR}}, ["steps"]), Tier.INSTANT)
    async def desktop_sequence(steps: list) -> ToolResult:
        import asyncio as _a
        import re as _re
        done = []
        for i, raw in enumerate(list(steps)[:15], 1):
            cmd = str(raw).strip()
            m = _re.match(r"^wait\s+(\d+)\s*(ms)?$", cmd, _re.I)
            if m:
                ms = int(m.group(1))
                await _a.sleep(max(0, min(ms, 10_000)) / 1000)
                done.append(f"{i}. waited {ms}ms")
                continue
            fm = _re.match(r"^focus(?:_window)?\s+(.+)$", cmd, _re.I)
            if fm:
                from ...desktop import monitors as _mon
                from ...desktop import reflex as _reflex
                h = await _a.to_thread(_reflex.window_of, fm.group(1).strip())     # by program first: a player's title is its song
                w = next((x for x in _mon.windows() if x.hwnd == h), None) or _mon.find_window(fm.group(1).strip())
                if w is None:
                    return ToolResult(False, "\n".join(done)
                                      + f"\n{i}. FAILED: no window matching "
                                        f"{fm.group(1)!r}")
                from ...desktop import stage as _stage
                await _a.to_thread(_stage.reveal, w.hwnd)
                done.append(f"{i}. focused {w.title[:44]!r} (monitor {w.monitor})")
                continue

            from ...desktop import stage as _stage, tier1_commands as _t1
            seen = _stage.look()
            res = await ctx.controller.command(cmd)
            if not res.ok:
                from ...desktop.tier1_commands import describe as _describe
                return ToolResult(False, "\n".join(done)
                                  + f"\n{i}. FAILED {cmd!r}: {res.text}"
                                  + "\nEach step must be a plain UI action, not a tool "
                                    "name. Valid steps: focus <window>, wait <ms>, "
                                  + ", ".join(_describe()[:10]) + " …")
            done.append(f"{i}. {res.text}")
            if cmd.lower().startswith("open ") and _t1.last_opening:
                await _a.to_thread(_t1.last_opening.wait, 5)       # the next step needs its window
            else:
                await _a.to_thread(_stage.settle, seen, 0, 0.4, 0.12)
        return ToolResult(True, "\n".join(done))

    @reg.tool("desktop_plan",
              "Run a short multi-step desktop plan. Steps: "
              "{action: click|double_click|right_click|type|press|scroll|open|wait|focus, ...}. "
              "Prefer {action:'click', target:'Save'} (by control name) over raw x/y. "
              "The owner is shown the plan and must confirm it.",
              _obj({"goal": STR,
                    "steps": {"type": "array", "items": {"type": "object"}}},
                   ["goal", "steps"]), Tier.CONTROL)
    async def desktop_plan(goal: str, steps: list) -> ToolResult:
        res = await ctx.controller.run_plan(list(steps), goal)
        return ToolResult(res.ok, f"{res.text} ({res.tier}, {res.steps_run} steps, {res.ms}ms)")

    @reg.tool("listen",
              "Turn the MICROPHONE on or off, so the owner can talk to you instead of "
              "typing. Use this for 'listen', 'start listening', 'voice on', 'can you hear "
              "me'. This is about HEARING, not about watching the screen.",
              _obj({"on": BOOL}, ["on"]), Tier.SAFE)
    async def listen(on: bool) -> ToolResult:
        msg = await (ctx.assistant.enable_voice() if on
                     else ctx.assistant.disable_voice())
        return ToolResult(True, msg)

    @reg.tool("speak_replies", "Read replies aloud, or stop doing so.",
              _obj({"on": BOOL}, ["on"]), Tier.SAFE)
    async def speak_replies(on: bool) -> ToolResult:
        cfg.set("voice.speak_replies", bool(on))
        if on and not ctx.assistant.voice_on:
            await ctx.assistant.enable_voice()
        return ToolResult(True, f"speaking replies: {'on' if on else 'off'}")

    @reg.tool("watch_my_screen",
              "Turn AMBIENT SCREEN WATCHING on or off — Jan glancing at the screen now and "
              "then and speaking up unprompted when it spots something useful. This is "
              "about WATCHING, not about hearing; for the microphone use `listen`.",
              _obj({"on": BOOL}, ["on"]), Tier.SAFE)
    async def watch_my_screen(on: bool) -> ToolResult:
        amb = getattr(ctx.assistant, "ambient", None)
        if amb is None:
            return ToolResult(False, "ambient awareness is not available in this mode")
        if on:
            cfg.set("ambient.enabled", True)
            return ToolResult(True, amb.start())
        cfg.set("ambient.enabled", False)
        return ToolResult(True, await amb.stop())

    @reg.tool("click_name",
              "INSTANT click by control name — under a second, no model, no screenshot. "
              "Works on buttons, tabs, menu items and links in any app. Try this BEFORE "
              "anything visual: 'Lyrics', 'Save', 'Sign in', 'Settings'. Give `app` to "
              "target a window on another monitor.",
              _obj({"name": STR, "app": STR,
                    "button": {"type": "string", "enum": ["left", "right"]}}, ["name"]),
              Tier.INSTANT)
    async def click_name(name: str, app: str = "", button: str = "left") -> ToolResult:
        import asyncio as _a
        from ...desktop import fast_ui, monitors as mon, stage
        from ...desktop import tier2_uia as t2
        hwnd = None
        if app:
            w = mon.find_window(app)
            if w is None:
                return ToolResult(False, f"no window matching {app!r}")
            hwnd = w.hwnd
            stage.work_on(hwnd)
        t2.invalidate(hwnd)
        ok, msg, _ = await _a.to_thread(t2.click_named, name, button, hwnd)
        if not ok and app and "no control named" in msg and fast_ui.available():
            try:
                el = await fast_ui.find(app, name)
            except Exception:
                el = None
            if el is not None and el.enabled:
                await _a.to_thread(stage.reveal, hwnd)
                how = await _a.to_thread(t2.tap, *el.center, button)
                return ToolResult(True, f"{how} {el.role} {el.name!r} at {el.center}")
        return ToolResult(ok, msg if ok or "no control named" not in msg else msg + ". It may be scrolled away, in a menu or in another window: find_button searches all of that")

    @reg.tool("find_button",
              "Find a button, link, icon, tab or menu entry FOR CERTAIN: looks through every window and screen, scrolls the page to its end, opens closed menus, reads "
              "the text and looks at the pictures, until it is found or it is sure that there is none. Shows the owner where it is. press=true also presses it. "
              "Use it for 'find the X button', 'where is X', 'is there an X button', and whenever click_name did not find something.",
              _obj({"name": STR, "app": STR, "press": BOOL}, ["name"]), Tier.INSTANT)
    async def find_button(name: str, app: str = "", press: bool = False) -> ToolResult:
        from ...desktop import hunt
        from ...kernel.bus import FROM
        from ...kernel.events import EventType
        ok, said = await hunt.search(ctx.assistant, name, app, press, show=FROM.get() != "telegram", tick=lambda s: ctx.bus.emit(EventType.STATUS, text=s))
        return ToolResult(ok, said)

    @reg.tool("read_controls",
              "List the real controls in a window, read from the accessibility tree. "
              "~300ms, no model. Use this instead of a screenshot whenever you just need "
              "to know what is clickable.",
              _obj({"app": STR, "limit": INT}), Tier.SAFE)
    async def read_controls(app: str = "", limit: int = 50) -> ToolResult:
        import asyncio as _a
        from ...desktop import monitors as mon, stage
        from ...desktop import tier2_uia as t2
        hwnd = None
        if app:
            w = mon.find_window(app)
            if w is None:
                return ToolResult(False, f"no window matching {app!r}")
            hwnd = w.hwnd
            stage.work_on(hwnd)
        t2.invalidate(hwnd)
        ctrls = [c for c in t2.enumerate_controls(hwnd=hwnd, max_items=int(limit)) if c.name]
        if not ctrls:
            return ToolResult(True, "no named controls exposed — this app needs see_screen")
        return ToolResult(True, "\n".join(
            f"  {c.role}: {c.name[:70]}" + ("" if c.enabled else "  [disabled]")
            for c in ctrls))

    @reg.tool("read_screen_text",
              "Read ALL the text on screen with Windows' own OCR — about one second, "
              "offline, no model, no tokens. Use this instead of see_screen whenever you "
              "need to know what it SAYS (prices, titles, labels, errors, progress). "
              "see_screen is only for judging what things LOOK like.",
              _obj({"app": STR, "monitor": INT, "limit": INT}), Tier.SAFE)
    async def read_screen_text(app: str = "", monitor: int = -1, limit: int = 60) -> ToolResult:
        import asyncio as _a
        from ...desktop import monitors as mon, ocr, stage
        region = None
        if app:
            w = mon.find_window(app)
            if w is None:
                return ToolResult(False, f"no window matching {app!r}")
            await _a.to_thread(stage.reveal, w.hwnd)
            region = (mon.find_window(app) or w).region
        elif monitor >= 0:
            ms = mon.monitors()
            if monitor >= len(ms):
                return ToolResult(False, f"only {len(ms)} monitors")
            region = ms[monitor].region
        lines, err = await _a.to_thread(ocr.read, region)
        if err:
            return ToolResult(False, f"OCR failed: {err}")
        if not lines:
            return ToolResult(True, "no text found on screen")
        return ToolResult(True, "\n".join(
            f"  ({l.x},{l.y}) {l.text[:90]}" for l in lines[:int(limit)]))

    @reg.tool("click_text",
              "Find text on screen with OCR and click it — about a second, no model. Use "
              "for links, product names, prices, menu entries and anything else that is "
              "readable but has no accessibility name. Try click_name first for buttons.",
              _obj({"text": STR, "app": STR}, ["text"]), Tier.INSTANT)
    async def click_text(text: str, app: str = "") -> ToolResult:
        import asyncio as _a
        from ...desktop import monitors as mon, ocr, stage, tier2_uia as t2
        if t2.has_password_field():
            return ToolResult(False, "Refused: a password field has focus.")
        region = None
        if app:
            w = mon.find_window(app)
            if w is None:
                return ToolResult(False, f"no window matching {app!r}")
            await _a.to_thread(stage.reveal, w.hwnd)
            region = (mon.find_window(app) or w).region
        best, lines, err = await _a.to_thread(ocr.find_text, text, region)
        if err:
            return ToolResult(False, f"OCR failed: {err}")
        if best is None:
            seen = ", ".join(l.text[:28] for l in lines[:10])
            return ToolResult(False, f"no text matching {text!r} on screen. Saw: {seen}")
        await _a.to_thread(t2.tap, *best.center)
        return ToolResult(True, f"clicked {best.text[:60]!r} at {best.center}")

    @reg.tool("show_targets",
              "Number everything clickable on screen and list it. Combines the "
              "accessibility tree with OCR, so it catches size swatches, prices and "
              "product names that have no accessible name. USE THIS before clicking "
              "anything you cannot address by name — then click_label the number. Far "
              "more accurate than guessing coordinates from a screenshot.",
              _obj({"app": STR, "limit": INT}), Tier.SAFE)
    async def show_targets(app: str = "", limit: int = 70) -> ToolResult:
        import asyncio as _a
        from ...desktop import labels
        sheet = await _a.to_thread(labels.build, app, True, int(limit))
        ctx.label_sheet = sheet
        if not sheet.targets:
            return ToolResult(False, "nothing clickable found on screen")
        return ToolResult(True, f"{len(sheet.targets)} targets:\n" + sheet.listing())

    @reg.tool("click_label",
              "Click a numbered target from show_targets. Exact — it clicks the middle of "
              "a rectangle that was measured, not a coordinate you estimated.",
              _obj({"label": INT, "button": {"type": "string", "enum": ["left", "right"]},
                    "double": BOOL}, ["label"]), Tier.INSTANT)
    async def click_label(label: int, button: str = "left", double: bool = False) -> ToolResult:
        import asyncio as _a
        from ...desktop import labels, tier2_uia as t2
        sheet = getattr(ctx, "label_sheet", None)
        if sheet is None or sheet.age > 25:
            # Stale numbering is worse than none: the screen has moved on.
            sheet = await _a.to_thread(labels.build, "", True, 70)
            ctx.label_sheet = sheet
        t = sheet.get(int(label))
        if t is None:
            return ToolResult(False, f"no target {label}. Call show_targets again — the "
                                     f"numbering is per-listing.")
        if not t.enabled:
            return ToolResult(False, f"target {label} ({t.text[:50]}) is disabled")
        if t2.has_password_field():
            return ToolResult(False, "Refused: a password field has focus.")
        await _a.to_thread(t2.tap, *t.center, button, 2 if double else 1)
        return ToolResult(True, f"clicked [{label}] {t.text[:60]!r} at {t.center}")

    @reg.tool("do_on_screen",
              "DO A WHOLE TASK ON SCREEN BY YOURSELF. Give it a goal in plain words and "
              "optionally which app, and it looks at the screen, decides the next action, "
              "clicks or types it, looks again, and repeats until the task is done. "
              "USE THIS for anything multi-step and visual — 'play my Kshana playlist in "
              "Spotify', 'open the cheapest blue co-ord set', 'change the theme to dark'. "
              "It handles the looking and clicking itself, so you do not have to chain "
              "tools. Returns a step-by-step report of what it actually did.",
              _obj({"goal": STR, "app": STR, "max_steps": INT}, ["goal"]), Tier.INSTANT)
    async def do_on_screen(goal: str, app: str = "", max_steps: int = 25) -> ToolResult:
        from ...desktop.operator import Operator
        out = await Operator(ctx.assistant).run(goal, app=app, max_steps=int(max_steps))
        return ToolResult(out.done, out.report())

    # ---------------- screens & windows -------------------------------
    @reg.tool("list_monitors", "How many screens there are and where they are. Check this "
                               "before looking at the screen on a multi-monitor desktop.",
              _obj({}), Tier.SAFE)
    def list_monitors() -> ToolResult:
        from ...desktop.monitors import monitors
        ms = monitors()
        return ToolResult(True, f"{len(ms)} monitor(s):\n" +
                          "\n".join("  " + m.describe() for m in ms))

    @reg.tool("list_windows",
              "Every open window across ALL monitors, with which monitor each is on. Use "
              "this FIRST to find where an app actually is before looking at or clicking "
              "anything — the app you want is often not on the screen you are looking at.",
              _obj({"filter": STR}), Tier.SAFE)
    def list_windows(filter: str = "") -> ToolResult:
        from ...desktop.monitors import windows
        ws = windows()
        if filter:
            f = filter.lower()
            ws = [w for w in ws if f in w.title.lower() or f in w.exe.lower()]
        if not ws:
            return ToolResult(True, "no matching windows")
        return ToolResult(True, "\n".join("  " + w.describe() for w in ws[:30]))

    @reg.tool("focus_window",
              "Bring a window to the front by title or program name, anywhere on any "
              "monitor. Do this before typing into an app or clicking inside it.",
              _obj({"window": STR}, ["window"]), Tier.INSTANT)
    async def focus_window(window: str) -> ToolResult:
        import asyncio as _a
        from ...desktop import monitors as mon
        from ...desktop import reflex
        h = await _a.to_thread(reflex.window_of, window)
        w = next((x for x in mon.windows() if x.hwnd == h), None) or mon.find_window(window)
        if w is None:
            return ToolResult(False, f"no window matching {window!r}. Try list_windows.")
        from ...desktop import stage
        ok = await _a.to_thread(stage.reveal, w.hwnd)
        w = next((x for x in mon.windows() if x.hwnd == w.hwnd), w)
        return ToolResult(ok, (f"focused {w.title[:60]!r} on monitor {w.monitor}"
                               if ok else f"could not focus {w.title[:60]!r}"))

    @reg.tool("find_item_by_scrolling",
              "Scroll through a page looking for something that matches a description, and "
              "return where it is. Use this when the thing is probably NOT on screen yet — "
              "e.g. 'a navy blue crop co-ord set under 1500'. It looks, scrolls, looks "
              "again, and stops at the end of the page or when it finds a genuine match. "
              "Then click_at the coordinates it gives you.",
              _obj({"want": STR, "window": STR, "max_scrolls": INT}, ["want"]), Tier.SAFE)
    async def find_item_by_scrolling(want: str, window: str = "",
                                     max_scrolls: int = 8) -> ToolResult:
        from ...desktop.tier3_vision import VisionTier
        hit = await VisionTier(ctx.assistant).scroll_and_find(
            want, window=window, max_scrolls=int(max_scrolls))
        return ToolResult(hit.found, hit.describe(),
                          {"x": hit.x, "y": hit.y} if hit.found else {})

    @reg.tool("run_in_terminal",
              "Run a command in a real terminal window on Jan's screen, so the owner can watch, and return "
              "what it printed. For installing, updating or a long build. For a quick result nobody "
              "needs to watch, use run_command instead.",
              _obj({"command": STR, "shell": {"type": "string",
                                              "enum": ["powershell", "cmd", "wt"]}},
                   ["command"]), Tier.EXEC)
    async def run_in_terminal(command: str, shell: str = "powershell") -> ToolResult:
        import asyncio as _a
        import base64
        from ...desktop import stage
        import tempfile
        log = Path(tempfile.gettempdir()) / f"jan-terminal-{int(time.time() * 1000)}.txt"
        quoted = command.replace("'", "''")
        # Handed over as an argument, so nothing is typed and no focus is needed.
        inner = f"cmd /c '{quoted}'" if shell == "cmd" else command
        shown = (f"Write-Host '> {quoted}' -ForegroundColor Yellow; $global:LASTEXITCODE = 0; $ok = $true; "
                 f"try {{ & {{ {inner} }} 2>&1 | Tee-Object -FilePath '{log}' }} catch {{ $ok = $false; $_ | Tee-Object -FilePath '{log}' -Append }}; "
                 f"Add-Content -Encoding Unicode '{log}' \"[[finished $(if ($ok) {{$LASTEXITCODE}} else {{1}})]]\"")
        ps = ["powershell", "-NoExit", "-ExecutionPolicy", "Bypass", "-EncodedCommand", base64.b64encode(shown.encode("utf-16-le")).decode()]
        o = stage.Opening(["windowsterminal", "powershell", "conhost"])
        try:
            p = subprocess.Popen(["wt", *ps] if shell == "wt" else ps, creationflags=subprocess.CREATE_NEW_CONSOLE,
                                 startupinfo=subprocess.STARTUPINFO(dwFlags=1, wShowWindow=4))
        except OSError as e:
            return ToolResult(False, f"could not open {shell}: {e}")
        o.started(p.pid)
        ctx.terminals = {**getattr(ctx, "terminals", {}), str(p.pid): str(log)}
        return await _terminal(str(p.pid), 45)

    async def _terminal(tid: str, wait_s: float) -> ToolResult:
        import asyncio as _a
        import re as _re
        log, end, text = Path(ctx.terminals[tid]), time.time() + wait_s, ""
        while True:
            if log.exists():
                try:
                    text = log.read_bytes().decode("utf-16", "replace")
                except OSError:
                    pass
            m = _re.search(r"\[\[finished (-?\d+)\]\]", text)
            if m:
                body = text[:m.start()].strip()
                good = m[1] == "0"
                return ToolResult(good, f"{'finished' if good else 'FAILED with exit code ' + m[1]}. Output:\n{body[-5000:] or '(none)'}")
            if time.time() > end:
                return ToolResult(True, f"STILL RUNNING, not finished yet. terminal_result(id=\"{tid}\") waits for it. So far:\n{text[-2000:].strip() or '(nothing yet)'}")
            await _a.sleep(0.15)

    @reg.tool("terminal_result", "Wait for a command started with run_in_terminal and return what it printed.",
              _obj({"id": STR, "wait_s": INT}, ["id"]), Tier.SAFE)
    async def terminal_result(id: str, wait_s: int = 60) -> ToolResult:
        if str(id) not in getattr(ctx, "terminals", {}):
            return ToolResult(False, "no terminal with that id")
        return await _terminal(str(id), max(1, min(int(wait_s), 300)))

    @reg.tool("search_site", "Search inside a well-known site and show the results on Jan's screen in ONE step: myntra, amazon, flipkart, "
                             "youtube, google, maps, github, reddit, spotify, wikipedia and more. Much faster than clicking a search box. "
                             "read=true reads the results on Jan's own computer instead, so you can compare or answer from them.",
              _obj({"site": STR, "query": STR, "read": BOOL}, ["site", "query"]), Tier.INSTANT)
    async def search_site(site: str, query: str, read: bool = False) -> ToolResult:
        import asyncio as _a
        from ...desktop.sites import SITES, search_url
        url = search_url(site, query)
        if url is None:
            return ToolResult(False, f"I have no search address for {site!r}. Known: {', '.join(SITES)}")
        if read:
            return await reg.call("browse", {"url": url})
        from ...desktop import tier1_commands as t1
        res = await _a.to_thread(t1.execute, "open", {"target": url})
        return ToolResult(res.ok, f"{res.text}: {site} results for {query}")

    # ---------------- mouse ------------------------------------------
    @reg.tool("click_at",
              "Click the mouse at an exact screen position. Use this after see_screen or "
              "find_on_screen has told you where something is. Coordinates are real screen "
              "pixels on the whole virtual desktop.",
              _obj({"x": INT, "y": INT,
                    "button": {"type": "string", "enum": ["left", "right", "middle"]},
                    "double": BOOL}, ["x", "y"]), Tier.INSTANT)
    def click_at(x: int, y: int, button: str = "left", double: bool = False) -> ToolResult:
        from ...desktop import input_win as win
        from ...desktop import tier2_uia as t2
        if t2.has_password_field():
            return ToolResult(False, "Refused: a password field has focus.")
        vx, vy, vw, vh = win.virtual_screen()
        x, y = int(x), int(y)
        if not (vx <= x <= vx + vw and vy <= y <= vy + vh):
            return ToolResult(False, f"({x},{y}) is off every screen "
                                     f"(desktop is {vx},{vy} {vw}x{vh})")
        t2.tap(x, y, button, 2 if double else 1)
        return ToolResult(True, f"{'double-' if double else ''}{button}-clicked at ({x},{y})")

    @reg.tool("move_mouse", "Move the mouse pointer somewhere without clicking — useful to "
                            "reveal hover menus and tooltips.",
              _obj({"x": INT, "y": INT}, ["x", "y"]), Tier.INSTANT)
    def move_mouse(x: int, y: int) -> ToolResult:
        from ...desktop import input_win as win
        win.glide(int(x), int(y))
        return ToolResult(True, f"moved to ({x},{y})")

    @reg.tool("drag", "Press the mouse at one point, move, and release at another. For "
                      "sliders, reordering, selecting a region and drag-and-drop.",
              _obj({"from_x": INT, "from_y": INT, "to_x": INT, "to_y": INT}, 
                   ["from_x", "from_y", "to_x", "to_y"]), Tier.INSTANT)
    def drag(from_x: int, from_y: int, to_x: int, to_y: int) -> ToolResult:
        import time as _t
        from ...desktop import input_win as win
        win.glide(int(from_x), int(from_y)); _t.sleep(0.08)
        win._send(win.INPUT(type=win.INPUT_MOUSE,
                            mi=win.MOUSEINPUT(0, 0, 0, win.BUTTONS["left"][0], 0, 0)))
        _t.sleep(0.1)
        win.glide(int(to_x), int(to_y), ms=320)
        _t.sleep(0.1)
        win._send(win.INPUT(type=win.INPUT_MOUSE,
                            mi=win.MOUSEINPUT(0, 0, 0, win.BUTTONS["left"][1], 0, 0)))
        return ToolResult(True, f"dragged ({from_x},{from_y}) -> ({to_x},{to_y})")

    @reg.tool("scroll_at", "Move the pointer somewhere and scroll there. Needed when the "
                           "thing to scroll is not the focused pane.",
              _obj({"x": INT, "y": INT, "amount": INT}, ["x", "y", "amount"]), Tier.INSTANT)
    def scroll_at(x: int, y: int, amount: int) -> ToolResult:
        from ...desktop import input_win as win
        from ...desktop import stage, tier2_uia as t2
        h = stage.root(stage.user32.WindowFromPoint(stage.wintypes.POINT(int(x), int(y))))
        if not (stage.sharing() and h and t2.scroll_window(h, int(amount))):
            win.glide(int(x), int(y))
            win.scroll(int(amount))
        return ToolResult(True, f"scrolled {amount} at ({x},{y})")

    @reg.tool("mouse_position", "Where the mouse pointer is now.", _obj({}), Tier.SAFE)
    def mouse_position() -> ToolResult:
        from ...desktop.input_win import cursor_pos, virtual_screen
        return ToolResult(True, f"pointer at {cursor_pos()}, desktop is {virtual_screen()}")

    @reg.tool("find_on_screen",
              "Look at the screen and find something by description, returning its exact "
              "coordinates WITHOUT clicking. Use this to look before you act — e.g. find a "
              "product, a button, an icon — then click_at the coordinates it gives you.",
              _obj({"target": STR, "window_only": BOOL}, ["target"]), Tier.SAFE)
    async def find_on_screen(target: str, window_only: bool = False) -> ToolResult:
        from ...desktop.tier3_vision import VisionTier
        found = await VisionTier(ctx.assistant).locate(target, bool(window_only))
        if not found.found:
            return ToolResult(False, f"could not find {target!r}: {found.why}")
        return ToolResult(True, f"{target!r} is at ({found.x},{found.y}) — "
                                f"the model saw: {found.what}",
                          {"x": found.x, "y": found.y})

    @reg.tool("list_controls",
              "List the named, clickable controls in the window that currently has focus. "
              "Use this to find out what you can click by name before planning.",
              _obj({"limit": INT}), Tier.SAFE)
    def list_controls(limit: int = 40) -> ToolResult:
        rows = ctx.controller.list_controls(int(limit))
        return ToolResult(True, "\n".join(rows) or "No named controls visible.")

    @reg.tool("screenshot",
              "Capture the screen (or just the focused window) so you can see it. Only use "
              "when the accessibility tree is not enough -- it costs tokens and shows the "
              "owner's screen to the model.",
              _obj({"window_only": BOOL}), Tier.SAFE)
    def screenshot(window_only: bool = True) -> ToolResult:
        from ...desktop import tier2_uia as t2
        if t2.has_password_field():
            return ToolResult(False, "Refused: a password field has focus.")
        from ...desktop.screen import capture, capture_window
        shot = capture_window() if window_only else capture()
        return ToolResult(True, f"Captured {shot.width}x{shot.height}.",
                          {"image_b64": shot.png_b64, "scale": shot.scale,
                           "origin": list(shot.origin)})

    async def _describe_without_vision(region, hwnd=None) -> str:
        """Describe a screen from text sources alone, or return "".

        A screenshot through a vision model costs 10-20 s. The accessibility
        tree and the OS text recogniser between them already say what is on
        screen, as text, in about a second -- and they say it more exactly,
        because they report the real control names rather than a model's
        reading of pixels. Vision is still needed for genuinely pictorial
        questions ("is this dress navy?"), so this returns "" whenever what
        it found looks too thin to answer from, and the caller falls back.
        """
        import asyncio as _a
        from ...desktop import ocr as _ocr
        from ...desktop import tier2_uia as _t2

        def _controls():
            # Without a specific window the tree would report whatever is
            # focused, which is not what was asked about.
            if hwnd is None:
                return []
            try:
                _t2.invalidate(hwnd)
                return _t2.enumerate_controls(hwnd=hwnd, max_items=60)
            except Exception:
                return []

        def _text():
            # read() answers (lines, error); an error just means no text.
            try:
                if not _ocr.available():
                    return []
                lines, _err = _ocr.read(region=region)
                return lines
            except Exception:
                return []

        controls, lines = await _a.gather(_a.to_thread(_controls),
                                          _a.to_thread(_text))
        named = [c for c in controls if c.name and c.name.strip()]
        words = sum(len(l.text.split()) for l in lines)
        # Too little to go on: let the caller pay for vision instead.
        if len(named) < 4 and words < 12:
            return ""

        out: list[str] = []
        if named:
            out.append("Controls on screen (from the accessibility tree):")
            for c in named[:40]:
                flag = "" if c.enabled else "  [disabled]"
                out.append(f"  {c.role}: {c.name[:80]}{flag}")
        if lines:
            out.append("")
            out.append("Text on screen (read by the OS, exact):")
            for l in lines[:60]:
                t = l.text.strip()
                if t:
                    out.append(f"  {t[:100]}")
        out.append("")
        out.append("(Read from the accessibility tree and the OS text recogniser, "
                   "not from a picture. Ask for a vision look if you need to judge "
                   "colour, layout or anything pictorial.)")
        return "\n".join(out)

    @reg.tool("see_screen",
              "Look at a screen and describe what is on it. On this multi-monitor desktop, "
              "say WHICH: `window` (an app name or title — best, keeps the most detail), "
              "or `monitor` (0,1,2...), or leave both empty for the focused window. "
              "Looking at everything at once loses the detail needed to read text.",
              _obj({"window": STR, "monitor": INT, "whole_desktop": BOOL}), Tier.SAFE)
    async def see_screen(window: str = "", monitor: int = -1,
                         whole_desktop: bool = False) -> ToolResult:
        from ...desktop import monitors as mon
        from ...desktop import tier2_uia as t2
        from ...desktop.screen import capture
        from ...desktop.tier3_vision import VisionTier, DESCRIBE_PROMPT
        if t2.has_password_field():
            return ToolResult(False, "Refused: a password field has focus.")
        v = VisionTier(ctx.assistant)
        if not v.available:
            return ToolResult(False, "No vision-capable model is configured.")

        region, where, target_hwnd = None, "the focused window", None
        if window:
            w = mon.find_window(window)
            if w is None:
                return ToolResult(False, f"no window matching {window!r}. Try list_windows.")
            from ...desktop import stage
            await asyncio.to_thread(stage.reveal, w.hwnd)
            w = mon.find_window(window) or w
            region, where = w.region, f"{w.title[:50]!r} (monitor {w.monitor})"
            target_hwnd = w.hwnd
        elif monitor >= 0:
            ms = mon.monitors()
            if monitor >= len(ms):
                return ToolResult(False, f"there are only {len(ms)} monitors (0-{len(ms)-1})")
            region, where = ms[monitor].region, f"monitor {monitor}"
        elif whole_desktop:
            region, where = None, "the whole desktop"
        else:
            from ...desktop import stage
            target_hwnd = stage.target_window() or None
            if target_hwnd:
                l, t, r, b = stage._rect(target_hwnd)
                region = (l, t, max(1, r - l), max(1, b - t))

        quick = await _describe_without_vision(region, hwnd=target_hwnd)
        if quick:
            return ToolResult(True, f"[{where}]\n{quick}")
        shot = capture(region=region, max_edge=1280)
        return ToolResult(True, f"[{where}]\n" + await v._ask(DESCRIBE_PROMPT, shot))

    @reg.tool("click_visually",
              "Find something on screen by description and click it. LAST RESORT: it tries "
              "the accessibility tree first, and only falls back to a vision model for "
              "things with no accessible name (canvas apps, games).",
              _obj({"target": STR, "window_only": BOOL}, ["target"]), Tier.INSTANT)
    async def click_visually(target: str, window_only: bool = True) -> ToolResult:
        from ...desktop.tier3_vision import VisionTier
        ok, msg = await VisionTier(ctx.assistant).click(target, bool(window_only))
        return ToolResult(ok, msg)

    @reg.tool("active_window", "What window is in front right now.", _obj({}), Tier.SAFE)
    def active_window() -> ToolResult:
        from ...desktop.input_win import active_window as aw
        w = aw()
        return ToolResult(True, f"{w.get('title','(none)')} (pid {w.get('pid')}) "
                                f"rect={w.get('rect')}")

    # ---------------- system -----------------------------------------------
    @reg.tool("system_info", "Machine state: CPU, memory, disk, uptime.", _obj({}), Tier.SAFE)
    def system_info() -> ToolResult:
        lines = [f"host: {platform.node()}  Windows {platform.release()}",
                 f"python: {platform.python_version()}  cpu cores: {os.cpu_count()}"]
        try:
            r = subprocess.run(
                ["powershell", "-NoProfile", "-Command",
                 "$os=Get-CimInstance Win32_OperatingSystem;"
                 "'{0:N0} MB free of {1:N0} MB' -f ($os.FreePhysicalMemory/1KB),"
                 "($os.TotalVisibleMemorySize/1KB)"],
                capture_output=True, text=True, timeout=20)
            if r.stdout.strip():
                lines.append("memory: " + r.stdout.strip())
        except Exception:
            pass
        try:
            total, used, free = shutil.disk_usage("C:/")
            lines.append(f"disk C: {free // 2**30} GB free of {total // 2**30} GB")
        except Exception:
            pass
        return ToolResult(True, "\n".join(lines))

    @reg.tool("notify", "Show a Windows toast notification.",
              _obj({"title": STR, "message": STR}, ["message"]), Tier.SAFE)
    def notify(message: str, title: str = "") -> ToolResult:
        name = str(cfg.get("identity.name", "Assistant"))
        # The title and message come from a model, so they are values, never
        # code: a double quote in either used to end the string and let the
        # rest run as PowerShell.
        from ...kernel.shellsafe import ps_literal as _lit
        ps = (f'[Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications,'
              f' ContentType=WindowsRuntime] > $null; '
              f'$t=[Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent(1);'
              f'$t.GetElementsByTagName("text").Item(0).AppendChild('
              f'$t.CreateTextNode({_lit((title or name)[:60])})) > $null;'
              f'$t.GetElementsByTagName("text").Item(1).AppendChild('
              f'$t.CreateTextNode({_lit(message[:160])})) > $null;'
              f'[Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier('
              f'{_lit(name)}).Show([Windows.UI.Notifications.ToastNotification]::new($t))')
        try:
            subprocess.run(["powershell", "-NoProfile", "-Command", ps],
                           capture_output=True, timeout=15)
            return ToolResult(True, "Notified.")
        except Exception as e:
            return ToolResult(False, f"Could not notify: {e}")

    @reg.tool("fetch_url", "Fetch a web page or API as text.",
              _obj({"url": STR, "max_chars": INT}, ["url"]), Tier.SAFE)
    async def fetch_url(url: str, max_chars: int = 4000) -> ToolResult:
        if not cfg.get("permissions.network", True):
            return ToolResult(False, "Network access is switched off in config.")
        if "://" not in url and "." in url:
            url = "https://" + url.strip()
        if not url.startswith(("http://", "https://")):
            return ToolResult(False, "Only http(s) URLs.")
        try:
            import httpx
            async with _client(timeout=25, follow_redirects=True) as c:
                r = await c.get(url, headers={"User-Agent": f"{cfg.get('identity.name')}/1.0"})
            text = r.text
            if "html" in r.headers.get("content-type", ""):
                import re as _re
                text = _re.sub(r"<(script|style)[\s\S]*?</\1>", " ", text, flags=_re.I)
                text = _re.sub(r"<[^>]+>", " ", text)
                text = " ".join(text.split())
            return ToolResult(r.status_code < 400, f"HTTP {r.status_code}\n{text[:max_chars]}")
        except Exception as e:
            return ToolResult(False, f"Fetch failed: {e}")

    @reg.tool("wait", "Pause for a number of seconds (max 300).",
              _obj({"seconds": INT}, ["seconds"]), Tier.SAFE)
    async def wait_tool(seconds: int) -> ToolResult:
        import asyncio
        s = max(0, min(int(seconds), 300))
        await asyncio.sleep(s)
        return ToolResult(True, f"Waited {s}s.")

    # ---------------- extended capability packs ---------------------
    # Kept in their own modules so the risk surface of each stays readable.
    from .browser import register_browser
    from .compute import register_compute
    from .extras import register_extras
    from .features import register_features
    from .desk import register_desk
    from .files_pack import register_files
    from .infra import register_infra
    from .study import register_study
    from .missions_tools import register_missions
    from .modelpack import register_models
    from .screenpack import register_screens
    from .lifepack import register_life
    from .devpack import register_dev
    from .syspack import register_system
    from .mempack import register_memory
    from .notepack import register_notes
    from .webpack import register_web
    from .filepack2 import register_files2
    from .textpack import register_text
    from .watchpack import register_watch
    from .safepack import register_safe
    from .imgpack import register_images
    from .netpack import register_net
    from .datapack import register_data
    from .schoolpack import register_school
    from .sharepack import register_share
    from .envpack import register_env
    from .text2pack import register_text2
    from .timepack import register_time
    from .winpack import register_win
    from .file3pack import register_files3
    from .sys2pack import register_sys2
    from .dev2pack import register_dev2
    from .knowpack import register_know
    from .selfpack import register_self
    from .docpack import register_docs
    from .lastpack import register_last
    from .streampack import register_stream
    from .calcpack import register_calc
    from .orgpack import register_org
    from .webpack2 import register_web2
    from .codepack import register_code
    from .deskpack2 import register_desk2
    from .learnpack import register_learn
    from .sys3pack import register_sys3
    from .chartpack import register_chart
    from .utilpack import register_util
    from .privpack import register_priv
    from .autopack import register_auto
    from .lifepack2 import register_life2
    from .refpack import register_ref
    from .finalpack import register_final
    from .extrapack import register_extra
    from .skilltools import register_skills
    from ...caps.catalogue import register_caps

    register_browser(reg, ctx)
    from .sitepack import register_site
    register_site(reg, ctx)
    from .benchpack import register_bench
    register_bench(reg, ctx)
    register_compute(reg, ctx)
    register_missions(reg, ctx)
    register_extras(reg, ctx)
    register_features(reg, ctx)
    register_study(reg, ctx)
    register_infra(reg, ctx)
    register_files(reg, ctx)
    register_desk(reg, ctx)
    register_models(reg, ctx)
    register_screens(reg, ctx)
    register_life(reg, ctx)
    register_dev(reg, ctx)
    register_system(reg, ctx)
    register_memory(reg, ctx)
    register_notes(reg, ctx)
    register_web(reg, ctx)
    register_files2(reg, ctx)
    register_text(reg, ctx)
    register_watch(reg, ctx)
    register_safe(reg, ctx)
    register_images(reg, ctx)
    register_net(reg, ctx)
    register_data(reg, ctx)
    register_school(reg, ctx)
    register_share(reg, ctx)
    register_env(reg, ctx)
    register_text2(reg, ctx)
    register_time(reg, ctx)
    register_win(reg, ctx)
    register_files3(reg, ctx)
    register_sys2(reg, ctx)
    register_dev2(reg, ctx)
    register_know(reg, ctx)
    register_self(reg, ctx)
    register_docs(reg, ctx)
    register_last(reg, ctx)
    register_stream(reg, ctx)
    register_calc(reg, ctx)
    register_org(reg, ctx)
    register_web2(reg, ctx)
    register_code(reg, ctx)
    register_desk2(reg, ctx)
    register_learn(reg, ctx)
    register_sys3(reg, ctx)
    register_chart(reg, ctx)
    register_util(reg, ctx)
    register_priv(reg, ctx)
    register_auto(reg, ctx)
    register_life2(reg, ctx)
    register_ref(reg, ctx)
    register_final(reg, ctx)
    register_extra(reg, ctx)
    register_skills(reg, ctx)
    from .brainpack import register_brain
    register_brain(reg, ctx)
    register_caps(reg, ctx)
    from .jobstudy import register_jobstudy
    register_jobstudy(reg, ctx)
    from .jobfamily import register_jobs
    register_jobs(reg, ctx)
    from .hearttools import register_heart
    register_heart(reg, ctx)
    from .lessonpack import register_lessons
    register_lessons(reg, ctx)
    from .planpack import register_plan
    register_plan(reg, ctx)
    from .videopack import register_videos
    register_videos(reg, ctx)
    from .robloxpack import register_roblox
    register_roblox(reg, ctx)
    from .colabpack import register_colab
    register_colab(reg, ctx)
    from .showpack import register_show
    register_show(reg, ctx)
    # Near-identical twins make a model hesitate and pick badly, so where two
    # tools did one job the weaker is retired here.
    for old in RETIRED:
        reg._tools.pop(old, None)
