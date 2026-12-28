"""Terminal UI. Typing is the primary interface; voice is a toggle.

Textual rather than a bare REPL because this assistant streams: model tokens,
tool calls, background job output and approval prompts all arrive at once, and
a print-based loop interleaves them into mush. A widget tree keeps the reply,
the activity log and the approval modal in their own places.

Layout:
    +--------------------------- header ---------------------------+
    |  conversation                        |  activity (events)     |
    |                                      |                        |
    +--------------------------------------+------------------------+
    |  > input                                                      |
    +------------------------------- footer ------------------------+
"""

from __future__ import annotations

import asyncio

from textual import on, work
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical
from textual.screen import ModalScreen
from textual.widgets import (Footer, Header, Input, Label, RichLog, Static)

from ..kernel.events import EventType

HELP = """[b]Commands[/b]
  /help                this list
  /voice on|off        toggle speech (models load only when on)
  /speak on|off        read replies aloud
  /health              subsystems, memory, index, providers
  /agents              which coding agents are installed
  /jobs [id]           background agent jobs
  /logs <id>           output of a job
  /stop <id>           stop a job
  /controls            clickable controls in the focused window
  /commands            instant desktop commands (no model)
  /vault [query]       search notes, or show the map
  /note <title> | body quick capture into the vault Inbox
  /facts               what I remember
  /todo                open commitments
  /reindex             re-scan notes and context
  /clear               clear the conversation pane
  /quit                exit

Anything else is a message. Exact desktop commands ("scroll down", "open
downloads", "lock") run instantly without a model.
"""


class ApprovalScreen(ModalScreen[bool]):
    """Blocking confirm. A code must be typed back when one is given, so the
    owner reads what they are approving instead of reflex-pressing enter."""

    BINDINGS = [Binding("escape", "deny", "Deny")]

    def __init__(self, preview: str, code: str):
        super().__init__()
        self.preview = preview
        self.code = code

    def compose(self) -> ComposeResult:
        with Vertical(id="approval"):
            yield Label("[b yellow]Approval needed[/b yellow]")
            yield Static(self.preview, id="preview")
            if self.code:
                yield Input(placeholder=f"type {self.code} to allow, Esc to deny",
                            id="code_input")
            else:
                yield Label("[dim]Enter = allow · Esc = deny[/dim]")
                yield Input(placeholder="press Enter to allow", id="code_input")

    def on_mount(self) -> None:
        self.query_one("#code_input", Input).focus()

    @on(Input.Submitted)
    def submitted(self, event: Input.Submitted) -> None:
        if self.code:
            self.dismiss(event.value.strip() == self.code)
        else:
            self.dismiss(True)

    def action_deny(self) -> None:
        self.dismiss(False)


class AssistantTUI(App):
    CSS = """
    Screen { layers: base modal; }
    #body { height: 1fr; }
    #convo { width: 2fr; border: round $primary; padding: 0 1; }
    #activity { width: 1fr; border: round $secondary; padding: 0 1; }
    #input { dock: bottom; }
    #approval {
        width: 72; height: auto; padding: 1 2; background: $surface;
        border: thick $warning; layer: modal; align: center middle;
    }
    #preview { height: auto; max-height: 18; margin: 1 0; }
    """
    BINDINGS = [
        Binding("ctrl+c", "quit", "Quit"),
        Binding("ctrl+l", "clear", "Clear"),
        Binding("f2", "toggle_voice", "Voice"),
        Binding("f1", "help", "Help"),
    ]

    def __init__(self, assistant):
        super().__init__()
        self.a = assistant
        self.title = assistant.cfg.name
        self.sub_title = "typing primary · voice optional"
        self._chars = 0

    # -- layout --------------------------------------------------------
    def compose(self) -> ComposeResult:
        yield Header(show_clock=True)
        with Horizontal(id="body"):
            yield RichLog(id="convo", wrap=True, markup=True, highlight=False)
            yield RichLog(id="activity", wrap=True, markup=True, max_lines=400)
        yield Input(placeholder="Ask, or type /help", id="input")
        yield Footer()

    async def on_mount(self) -> None:
        self.convo = self.query_one("#convo", RichLog)
        self.activity = self.query_one("#activity", RichLog)
        self.query_one("#input", Input).focus()

        self.a.ask_approval = self._approve
        self.a.on_text = self._on_delta
        self.a.bus.on(self._on_event)

        self.convo.write(f"[b]{self.a.cfg.name}[/b] ready. F1 help · F2 voice\n")
        self.run_worker(self._boot(), exclusive=False)

    async def _boot(self) -> None:
        await self.a.start()
        h = self.a.health()
        prov = ", ".join(h["providers"]) or "[red]none configured — run: assistant setup[/red]"
        self.convo.write(f"[dim]providers:[/dim] {prov}")
        self.convo.write(f"[dim]agents:[/dim] {', '.join(h['agents']) or 'none'}  "
                         f"[dim]tools:[/dim] {h['tools']}  "
                         f"[dim]indexed:[/dim] {h['index']['documents']} docs\n")

    # -- event plumbing ---------------------------------------------------
    def _on_event(self, ev) -> None:
        t, d = ev.type, ev.data
        if t is EventType.TOOL_CALL:
            self.activity.write(f"[cyan]tool[/cyan] {d.get('name')}")
        elif t is EventType.TOOL_RESULT:
            mark = "[green]ok[/green]" if d.get("ok") else "[red]fail[/red]"
            self.activity.write(f"  {mark} {str(d.get('text',''))[:120]}")
        elif t is EventType.ACTION:
            self.activity.write(f"[magenta]act[/magenta] {d.get('describe','')} "
                                f"({d.get('step')}/{d.get('of')})")
        elif t is EventType.JOB_STARTED:
            self.activity.write(f"[yellow]job[/yellow] {d.get('job_id')} {d.get('agent')} started")
        elif t is EventType.JOB_OUTPUT:
            self.activity.write(f"  [dim]{d.get('job_id')}:[/dim] {str(d.get('text',''))[:110]}")
        elif t is EventType.JOB_FINISHED:
            col = "green" if d.get("status") == "done" else "red"
            self.activity.write(f"[{col}]job {d.get('job_id')} {d.get('status')}[/{col}] "
                                f"({d.get('seconds')}s)")
            self.convo.write(f"\n[{col}]▸ job {d.get('job_id')} ({d.get('agent')}) "
                             f"{d.get('status')}[/{col}]: {str(d.get('result',''))[:400]}\n")
        elif t is EventType.VAULT_WRITE:
            self.activity.write(f"[blue]vault[/blue] {d.get('path')}")
        elif t is EventType.VOICE_STATE:
            self.activity.write(f"[magenta]voice[/magenta] {d.get('state')}")
        elif t is EventType.ERROR:
            self.activity.write(f"[red]err[/red] {str(d.get('text',''))[:160]}")
        elif t is EventType.STATUS:
            self.activity.write(f"[dim]{str(d.get('text',''))[:150]}[/dim]")

    def _on_delta(self, text: str) -> None:
        """Token deltas drive the status line, not the transcript.

        RichLog appends whole lines, so streaming partial tokens into it would
        produce one line per token. The full reply is written once, on
        completion; the subtitle is what shows that work is happening.
        """
        self._chars += len(text)
        self.sub_title = f"writing… {self._chars} chars"

    async def _approve(self, preview: str, code: str) -> bool:
        return bool(await self.push_screen_wait(ApprovalScreen(preview, code)))

    # -- input ------------------------------------------------------------
    @on(Input.Submitted, "#input")
    async def submitted(self, event: Input.Submitted) -> None:
        text = event.value.strip()
        event.input.value = ""
        if not text:
            return
        if text.startswith("/"):
            await self._slash(text)
            return
        self.convo.write(f"\n[b cyan]you[/b cyan] {text}")
        self._dispatch(text)

    @work(exclusive=False)
    async def _dispatch(self, text: str) -> None:
        self._chars = 0
        self.sub_title = "thinking…"
        try:
            reply = await self.a.ask(text)
        except Exception as e:
            self.convo.write(f"[red]error:[/red] {type(e).__name__}: {e}")
            return
        finally:
            self.sub_title = "typing primary · voice optional"
        self.convo.write(f"[b green]{self.a.cfg.name}[/b green] {reply}")

    # -- slash commands -------------------------------------------------------
    async def _slash(self, raw: str) -> None:
        parts = raw[1:].split(" ", 1)
        cmd = parts[0].lower()
        arg = parts[1].strip() if len(parts) > 1 else ""
        w = self.convo.write

        if cmd in ("help", "h", "?"):
            w(HELP)
        elif cmd in ("quit", "exit", "q"):
            await self.a.shutdown()
            self.exit()
        elif cmd == "clear":
            self.convo.clear()
        elif cmd == "voice":
            if arg == "off":
                w(await self.a.disable_voice())
            else:
                w(await self.a.enable_voice())
        elif cmd == "speak":
            on_ = arg != "off"
            self.a.cfg.set("voice.speak_replies", on_)
            if on_ and not self.a.voice_on:
                w(await self.a.enable_voice())
            w(f"speaking replies: {'on' if on_ else 'off'}")
        elif cmd == "health":
            import json
            w(json.dumps(self.a.health(), indent=2)[:3000])
        elif cmd == "agents":
            w((await self.a.tools.call("list_agents", {})).content)
        elif cmd == "jobs":
            w(self.a.runner.status(arg))
        elif cmd == "logs":
            w(self.a.runner.logs(arg) if arg else "usage: /logs <job id>")
        elif cmd == "stop":
            w(await self.a.runner.stop(arg) if arg else "usage: /stop <job id>")
        elif cmd == "controls":
            w("\n".join(self.a.controller.list_controls()))
        elif cmd == "commands":
            from ..desktop.tier1_commands import describe
            w("Instant commands (no model):\n  " + "\n  ".join(describe()))
        elif cmd == "vault":
            if arg:
                w((await self.a.tools.call("vault_search", {"query": arg})).content)
            else:
                w(self.a.vault.map_text()[:3000])
        elif cmd == "note":
            title, _, body = arg.partition("|")
            if not title.strip():
                w("usage: /note <title> | <body>")
            else:
                w((await self.a.tools.call("vault_write", {
                    "folder": "Inbox", "title": title.strip(),
                    "body": body.strip() or title.strip()})).content)
        elif cmd == "facts":
            facts = self.a.store.facts()
            w("\n".join(f"- {f.key}: {f.value}" for f in facts) or "nothing remembered yet")
        elif cmd == "todo":
            cs = self.a.store.open_commitments()
            w("\n".join(f"[{c.id}] {c.what}" + (f" (due {c.due})" if c.due else "")
                        for c in cs) or "no open commitments")
        elif cmd == "reindex":
            rep = await asyncio.to_thread(self.a._reindex)
            w(f"reindexed: {rep}")
        else:
            w(f"unknown command /{cmd} — try /help")

    # -- actions -----------------------------------------------------------
    async def action_toggle_voice(self) -> None:
        msg = await (self.a.disable_voice() if self.a.voice_on else self.a.enable_voice())
        self.convo.write(f"[magenta]{msg}[/magenta]")

    def action_help(self) -> None:
        self.convo.write(HELP)

    def action_clear(self) -> None:
        self.convo.clear()

    async def action_quit(self) -> None:
        await self.a.shutdown()
        self.exit()
