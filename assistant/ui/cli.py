"""Plain terminal REPL.

Three ways in, one assistant:

    assistant          the desktop window (tray, hotkey, orb)
    assistant tui      the full-screen Textual interface
    assistant cli      this -- a plain prompt

This one exists because the other two need something of their terminal or
desktop. This needs neither: it is line in, line out, so it works over SSH, in
a dumb console, piped from a script, or inside another tool. It is also the
only one that keeps working if Textual or pywebview fail to import.

Approvals are answered here at the prompt, with the same 4-digit code the
window uses, so nothing can be approved by accident.
"""

from __future__ import annotations

import asyncio
import json
import shutil
import sys
import time

BANNER = """\
{name} — type a message, or /help. Ctrl+C to stop a turn, /quit to exit.
"""

HELP = """\
  /help                 this
  /health               subsystems, providers, index, memory
  /agents               installed coding agents
  /jobs [id]            background agent jobs
  /logs <id>            a job's recent output
  /stop <id>            stop a job
  /mission <goal>       start a long background mission
  /missions [id]        mission status
  /cancel <id>          cancel a mission
  /workflows            saved workflows
  /run <name>           run a workflow
  /vault <query>        search notes and context
  /note <title> | body  quick capture to the vault Inbox
  /facts                what Jan remembers
  /todo                 open commitments
  /commands             instant desktop commands (no model)
  /voice on|off         listening
  /speak on|off         read replies aloud
  /reindex              re-scan notes
  /quit                 exit
Anything else is a message. Exact commands ("scroll down", "open downloads",
"lock", "time") answer instantly without a model.
"""


class Ansi:
    """Colour, but only when the terminal will actually render it."""
    def __init__(self) -> None:
        self.on = sys.stdout.isatty()
        if self.on and sys.platform == "win32":
            try:    # enable VT processing on older consoles
                import ctypes
                k = ctypes.windll.kernel32
                k.SetConsoleMode(k.GetStdHandle(-11), 7)
            except Exception:
                self.on = False

    def _w(self, code: str, s: str) -> str:
        return f"\033[{code}m{s}\033[0m" if self.on else s

    def dim(self, s):   return self._w("2", s)
    def bold(self, s):  return self._w("1", s)
    def cyan(self, s):  return self._w("36", s)
    def green(self, s): return self._w("32", s)
    def amber(self, s): return self._w("33", s)
    def red(self, s):   return self._w("31", s)


async def run_cli(a, show_events: bool = True) -> int:
    c = Ansi()
    name = a.cfg.name

    # Live activity, printed above the prompt rather than interleaved into it.
    if show_events:
        from ..kernel.events import EventType
        def on_event(ev) -> None:
            d, t = ev.data, ev.type
            if t is EventType.TOOL_CALL:
                print(c.dim(f"  · {d.get('name')}"), flush=True)
            elif t is EventType.TOOL_RESULT and not d.get("ok"):
                print(c.red(f"  ! {str(d.get('text',''))[:120]}"), flush=True)
            elif t is EventType.JOB_FINISHED:
                what = "mission" if d.get("mission") else "job"
                tag = c.green if d.get("status") == "done" else c.red
                print(tag(f"\n[{what} {d.get('job_id') or d.get('mission')} "
                          f"{d.get('status')}] {str(d.get('result',''))[:400]}\n"), flush=True)
            elif t is EventType.ERROR:
                print(c.red(f"  ! {str(d.get('text',''))[:160]}"), flush=True)
        a.bus.on(on_event)

    async def approve(preview: str, code: str) -> bool:
        print(c.amber("\n" + "─" * 60))
        print(c.amber("Jan needs approval:"))
        print(preview)
        want = f"type {code} to allow" if code else "y to allow"
        try:
            ans = await asyncio.to_thread(input, c.amber(f"  [{want}, anything else denies] "))
        except (EOFError, KeyboardInterrupt):
            return False
        ok = (ans.strip() == code) if code else ans.strip().lower() in ("y", "yes")
        print(c.amber("─" * 60 + "\n"))
        return ok

    a.ask_approval = approve
    print(c.bold(BANNER.format(name=name)))
    await a.start()

    h = a.health()
    print(c.dim(f"  providers: {', '.join(h['providers']) or 'none — run: assistant setup'}"))
    print(c.dim(f"  agents: {', '.join(h['agents']) or 'none'} · tools: {h['tools']} "
                f"· indexed: {h['index']['documents']} docs"))
    if a.missions is not None:
        resumed = a.missions.resume_report()
        if resumed:
            print(c.amber("  " + resumed.replace("\n", "\n  ")))
    print()

    while True:
        try:
            line = await asyncio.to_thread(input, c.cyan("you ▸ "))
        except (EOFError, KeyboardInterrupt):
            print()
            break
        line = line.strip()
        if not line:
            continue
        if line.startswith("/"):
            if await _slash(a, c, line):
                break
            continue
        t0 = time.time()
        try:
            answer = await a.ask(line)
        except KeyboardInterrupt:
            print(c.amber("  (interrupted)"))
            continue
        except Exception as e:
            print(c.red(f"  error: {type(e).__name__}: {e}"))
            continue
        print(f"\n{c.green(name.lower() + ' ▸ ')}{_wrap(answer)}")
        print(c.dim(f"  {time.time()-t0:.1f}s · {a.router.last_used or 'no model'}\n"))

    await a.shutdown()
    return 0


async def _slash(a, c: Ansi, raw: str) -> bool:
    """Returns True to exit."""
    parts = raw[1:].split(" ", 1)
    cmd = parts[0].lower()
    arg = parts[1].strip() if len(parts) > 1 else ""
    p = print

    if cmd in ("quit", "exit", "q"):
        return True
    if cmd in ("help", "h", "?"):
        p(HELP); return False
    if cmd == "health":
        p(json.dumps(a.health(), indent=2)[:4000]); return False
    if cmd == "agents":
        p((await a.tools.call("list_agents", {})).content); return False
    if cmd == "jobs":
        p(a.runner.status(arg)); return False
    if cmd == "logs":
        p(a.runner.logs(arg) if arg else "usage: /logs <job id>"); return False
    if cmd == "stop":
        p(await a.runner.stop(arg) if arg else "usage: /stop <job id>"); return False
    if cmd == "mission":
        if not arg:
            p("usage: /mission <goal>"); return False
        m = await a.missions.launch(arg)
        p(c.green(f"  mission [{m.id}] started — it runs in the background")); return False
    if cmd == "missions":
        p((await a.tools.call("mission_status", {"mission_id": arg})).content); return False
    if cmd == "cancel":
        p(await a.missions.cancel(arg) if arg else "usage: /cancel <mission id>"); return False
    if cmd == "workflows":
        p((await a.tools.call("list_workflows", {})).content); return False
    if cmd == "run":
        p((await a.tools.call("run_workflow", {"name": arg})).content); return False
    if cmd == "vault":
        p((await a.tools.call("vault_search", {"query": arg})).content); return False
    if cmd == "note":
        title, _, body = arg.partition("|")
        if not title.strip():
            p("usage: /note <title> | <body>"); return False
        p((await a.tools.call("vault_write", {"folder": "Inbox", "title": title.strip(),
                                              "body": body.strip() or title.strip()})).content)
        return False
    if cmd == "facts":
        facts = a.store.facts()
        p("\n".join(f"  {f.key}: {f.value}" for f in facts) or "  nothing remembered yet")
        return False
    if cmd == "todo":
        cs = a.store.open_commitments()
        p("\n".join(f"  [{x.id}] {x.what}" + (f" (due {x.due})" if x.due else "") for x in cs)
          or "  no open commitments")
        return False
    if cmd == "commands":
        from ..desktop.tier1_commands import describe
        p("  " + "\n  ".join(describe())); return False
    if cmd == "voice":
        p(await (a.disable_voice() if arg == "off" else a.enable_voice())); return False
    if cmd == "speak":
        on = arg != "off"
        a.cfg.set("voice.speak_replies", on)
        if on and not a.voice_on:
            p(await a.enable_voice())
        p(f"  speaking replies: {'on' if on else 'off'}"); return False
    if cmd == "reindex":
        p(json.dumps(await asyncio.to_thread(a._reindex))); return False
    p(f"  unknown command /{cmd} — try /help")
    return False


def _wrap(text: str) -> str:
    """Wrap to the terminal, but never inside a fenced code block."""
    width = max(50, min(shutil.get_terminal_size((100, 25)).columns - 8, 100))
    out, in_code = [], False
    for para in str(text).split("\n"):
        if para.strip().startswith("```"):
            in_code = not in_code
            out.append(para)
            continue
        if in_code or len(para) <= width:
            out.append(para)
            continue
        line = ""
        for word in para.split(" "):
            if len(line) + len(word) + 1 > width:
                out.append(line)
                line = word
            else:
                line = f"{line} {word}".strip()
        if line:
            out.append(line)
    return "\n".join(out)
