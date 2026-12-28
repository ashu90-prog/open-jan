# How it is built

A desktop AI assistant for Windows. It controls the PC, launches headless
coding agents to do real work in the background, and keeps its own
Obsidian-compatible notebook as long-term memory.

**Typing is the primary interface. Voice is a toggle that costs nothing until
you switch it on.**

```
28 MB resident · 27 tools · 3 desktop control tiers · 4 agent runtimes · 0 cloud dependencies for the fast path
```

---

## Quick start

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
.\.venv\Scripts\python.exe -m assistant setup        # name, provider, key, permissions
.\.venv\Scripts\python.exe -m assistant bootstrap    # build the vault from your existing notes
.\.venv\Scripts\python.exe -m assistant doctor       # verify
.\.venv\Scripts\python.exe -m assistant              # go
```

| Command | What it does |
|---|---|
| `assistant` | the TUI — the normal way in |
| `assistant ask "..."` | one-shot, prints the answer |
| `assistant ask "..." --json` | one-shot, emits the NDJSON event stream |
| `assistant health` | providers, tools, index, memory, voice |
| `assistant doctor` | ordered diagnosis with exact fix commands |
| `assistant agents` | which coding agents are installed |
| `assistant commands` | the instant commands that never hit a model |
| `assistant index` | re-scan notes and context |
| `assistant enrol-voice` | record a voiceprint for speaker lock |
| `assistant serve` | local control API on 127.0.0.1 |

---

## How it thinks: the map, not the territory

The central design decision, and the reason this stays small.

A conventional assistant either stuffs everything into the prompt (expensive,
and it degrades as the corpus grows) or runs a vector database (keeps
embeddings resident and needs a model loaded to query).

This one gives the model a **map** and lets it open what it needs:

```
prompt   = identity + facts + commitments + MAP.md (~250 tokens) + a short window
on need  = vault_search(...) / vault_read(...)
```

`MAP.md` is generated from the vault: one line per note, with its one-line
description and tags. Search is SQLite **FTS5** — an on-disk inverted index,
no model, a few hundred KB of page cache.

The result is a prompt cost that stays **flat** whether the vault holds 40
notes or 4000.

Measured on a normal laptop: 54 documents indexed in 1.59 s cold, 0.01 s
incremental, 772 KB of index.

> Trade-off, stated plainly: FTS5 is lexical, so it matches words rather than
> meaning. In exchange it is instant, free, and never loads a model. The
> `Projects/` notes carry the meaning, and the map points at them.

### The vault

Plain markdown with YAML frontmatter and `[[wikilinks]]`, so the folder opens
in Obsidian with a working graph view.

```
vault/
  MAP.md            generated — the layout hint the model reads each turn
  Inbox/            quick captures
  Daily/            what happened, appended by the assistant
  People/           who you deal with
  Projects/         one note per project
  Systems/          machines, phones, servers, services
  Knowledge/        durable how-tos
  Decisions/        why something was chosen (append-only)
  Commitments/      things you said you would do
```

`Knowledge/How-I-keep-notes.md` is the standing rule the assistant follows when
writing context back — written into the vault itself, so the rule travels with
the data.

Other folders can be added under `paths.context_sources` as **read-only context**:
the assistant reads from them and never writes into them.

---

## Desktop control: cheap before expensive

| Tier | Mechanism | Latency | Model? |
|---|---|---|---|
| 1 | exact command match | **1.9 µs** | no |
| 2 | UI Automation — click controls by name | ~50 ms | no |
| 3 | screenshot + vision grounding | 2–8 s | yes |

Tier 1 covers most of what anyone actually asks: `scroll down`, `open
downloads`, `press ctrl+s`, `volume up`, `lock`, `time`. These answer in
microseconds, work with **no provider configured at all**, and keep working
when every API is rate-limited.

Tier 2 asks Windows where the controls are — the same API a screen reader
uses. Exact rectangles, no tokens, and your screen is never sent anywhere.
Vision is the last resort, for canvas-drawn UIs that expose nothing.

Input goes through `SendInput` via `ctypes` — no `pyautogui`, no PIL in the hot
path. Coordinates are normalised over the **virtual** desktop, so a
multi-monitor layout with a negative origin works correctly.

### Safety

Each rule below exists because a reviewed project learned it the hard way.

1. **The whole batch is validated first** — off-screen coordinates, unknown
   keys and unknown actions are rejected before the first click.
2. **Snapshot, then re-verify per step** — the screen can change between
   planning and acting.
3. **Typing is bound to the focused window.** If focus moved, it stops rather
   than typing into whatever took over.
4. **Never types into a password field,** and never screenshots while one has
   focus.
5. **Esc twice aborts** any run, always.
6. **Destructive verbs always ask** — delete, send, buy, install, shut down —
   regardless of settings. This tier is not downgradable.
7. **Secrets are redacted at the router boundary** before anything reaches a
   remote model (API keys, tokens, private keys, Luhn-valid card numbers, OTPs).
   Local providers skip redaction, since it is pointless noise there.

Multi-step plans are previewed with a fresh 4-digit code you must type back.
That is not a password — it stops a model approving itself, and it makes you
read what you are approving.

---

## Launching headless agents

Agents are spawned as **child processes, never imported as SDKs** — the same
rule on purpose: a hung agent is a process you
can kill, not a thread inside the assistant.

```
you: refactor the auth module in my-project and add tests
→   launches claude headless in that directory, returns job [a3f1c2]
→   you keep talking while it works
→   "how's a3f1c2 doing?"  →  live status, or /logs a3f1c2
```

Claude Code, Codex, opencode, Antigravity and Gemini CLI are registered in
`config/agents.yaml` and work once they are installed. Adding another agent is a YAML entry, not code.

stdout is streamed to the event bus as it arrives, while only the last 250
lines stay resident and the full transcript goes to `logs/jobs/`. A two-hour
refactor does not grow the assistant's memory.

---

## Voice (optional, and genuinely free)

Off by default. Nothing is imported and no model is constructed until you run
`/voice on`, and an idle timer unloads everything again. Verify it yourself
with `assistant health` before and after.

```
mic → VAD → [wake word] → [speaker check] → STT → kernel → TTS
```

### Recommended free, offline, open-source stack

| Stage | Choice | Licence | Cost |
|---|---|---|---|
| Speech → text | **faster-whisper** `base.en`, `int8` | MIT | ~1.5 GB RAM while loaded |
| Text → speech | **Piper** | MIT (dev moved to `OHF-Voice/piper1-gpl`) | small |
| Fallback TTS | Windows SAPI | built in | nil |
| Nicer voices | Kokoro | Apache-2.0 | heavier |
| Wake word | openWakeWord | ⚠️ see below | small |
| Speaker lock | Resemblyzer | MIT | small |

```powershell
.\.venv\Scripts\python.exe -m pip install sounddevice numpy faster-whisper piper-tts soundfile
```

Piper voices are listed at <https://rhasspy.github.io/piper-samples/>; set the
one you want as `voice.tts_voice` (default `en_US-amy-medium`).

`compute_type="int8"` is the main memory lever — faster-whisper's own benchmark
puts the small model at 1477 MB int8 against 2257 MB fp32 on CPU. `base.en` is
lighter again and accurate enough for commands.

> **Licence warning.** openWakeWord's *code* is Apache-2.0 but its
> *pre-trained models* are **CC BY-NC-SA 4.0 — non-commercial**. Fine for
> personal use, a blocker if you ever ship this. Its built-in phrases are also
> limited to `alexa`, `hey mycroft`, `hey jarvis`, `hey rhasspy`. If your
> assistant's name is not one of those, either train a custom model (their
> notebook does it in under an hour) or leave `voice.wake_word` empty for
> push-to-talk — which is why empty is the default rather than pretending any
> name works.

**Speaker lock** (`voice.speaker_lock`) compares each utterance to an enrolled
voiceprint and drops anything that does not match, so the television cannot
drive a machine that can run shell commands. Enrol with
`assistant enrol-voice`.

---

## Architecture

```
assistant/
  kernel/      event bus (NDJSON), typed events, layered config, the agent loop
  brain/       provider adapters, router (fallback + capability gating), scrub, prompt
  vault_ctx/   the notebook, FTS5 index, bootstrap importer
  memory/      SQLite: turns, facts, commitments
  tools/       registry with permission tiers + all built-in tools
  desktop/     SendInput, screen capture, 3 tiers, safety net, opensky adapter
  executors/   headless agent launcher and job supervision
  voice/       lazy STT / TTS / wake word / speaker id
  ui/          Textual TUI + loopback control API
  scheduler/   background routines
```

Everything observable is an **event**. The UI is a projection of the event log
rather than a thing that gets mutated, so the TUI, the voice layer and a remote
client all stay in step for free, and a session can be replayed from
`logs/events/*.ndjson`.

### Providers

Any of: Anthropic, OpenAI, Gemini, OpenRouter, Groq, DeepSeek, Ollama, any
OpenAI-compatible gateway (9Router, LM Studio, vLLM, llama.cpp) — **or an
agent CLI you are already signed in to, with no API key at all.**

#### Keyless mode (the current default)

`opencode-cli`, `claude-cli` and `codex-cli` drive the CLIs already installed
and signed in on your PC. `opencode` answers from a free model, so the
whole assistant runs with no key, no card and no new account.

What you give up, stated honestly:

- **No native tool calling.** These are agent front-ends, not raw model APIs,
  so tools go through the text protocol in `brain/text_tools.py` — the model is
  asked to emit a fenced ```tool block, which is parsed back into the same
  `ToolCall` objects. It works (verified end to end against the vault), but a
  weak model will occasionally describe a call in prose instead of emitting one.
- **No token streaming.** One process, one answer.
- **~1 s of process startup** per turn.

The prompt is delivered on **stdin**, not as an argument: npm installs these as
`.cmd` shims, which must run through `cmd.exe`, whose command line is capped at
8191 characters and which mangles newlines and quotes.

Swap to a real API whenever you like — `assistant setup`, or edit
`brain.provider`. Nothing else in the project changes.

The router owns **fallback** and **capability gating**, not the providers. If
the primary returns 429 / 500 / an empty body, the next entry is tried. A model
that cannot call tools is never handed a tool list; one without vision is never
handed a screenshot — the feature degrades instead of failing mid-task.

```yaml
brain:
  provider: anthropic
  model: claude-sonnet-5
  fallbacks:
    - {provider: openrouter, model: anthropic/claude-sonnet-5}
    - {provider: ollama,     model: qwen2.5:7b}
```

### Control API

`assistant serve` opens `127.0.0.1:8787`, token-guarded
(`config/control-token.txt`), on the standard library alone:

```
GET  /health     subsystem status
GET  /events     live NDJSON event stream
POST /ask        {"text": "..."}
POST /command    {"command": "scroll down"}
POST /agent      {"agent": "claude", "prompt": "...", "cwd": "..."}
```

Loopback only, never `0.0.0.0` — and still token-guarded, because any page in
a browser can POST to localhost.

### Presets

`--preset coding` · `quiet` (read-only) · `voice` · `local` (nothing leaves the
machine). One flag swaps a whole behaviour profile.

---

## What was taken from where

15 repositories were read before any code was written. What each actually
contributed:

| Source | Taken |
|---|---|
| [saadkamal/opensky](https://github.com/saadkamal/opensky) | local-first command tier; batch validation with a one-time code, snapshot and per-step re-verification; NDJSON as the wire format |
| [KenKaiii/Roamies](https://github.com/KenKaiii/Roamies) | capability gating / Lite mode; CLI flags that drive a running app; **commitments** memory; walkthrough thinking *(AGPL-3.0 — ideas only, no code copied)* |
| [codeWithNitish01/OpenUltron](https://github.com/codeWithNitish01/OpenUltron) | UIA click-by-name before vision; never screenshot near a password field; **secret scrubbing before cloud calls**; voice ID gating |
| [szczyglis-dev/py-gpt](https://github.com/szczyglis-dev/py-gpt) | the `.agents/` convention — hand the model a layout hint, let it load on demand. **This is the whole vault design** |
| [open-jarvis/OpenJarvis](https://github.com/open-jarvis/openjarvis) | presets; a skills catalogue; local-first routing |
| [bytedance/UI-TARS-desktop](https://github.com/bytedance/UI-TARS-desktop) | the operator abstraction; a protocol-driven event stream as the single source of context, UI and debugging *(archived Nov 2026)* |
| [dnhkng/GLaDOS](https://github.com/dnhkng/GLaDOS) | background work yields to the user; a "worth speaking?" gate; shared context slots |
| [KoljaB/RealtimeTTS](https://github.com/KoljaB/RealtimeTTS) / [RealtimeSTT](https://github.com/KoljaB/RealtimeSTT) | engine interface with a fallback chain; app-owned audio capture |
| [SYSTRAN/faster-whisper](https://github.com/SYSTRAN/faster-whisper) | `int8` as the memory lever; built-in VAD |
| [h4ckf0r0day/obscura](https://github.com/h4ckf0r0day/obscura) | the light browser in Jan's own little computer, spoken to over MCP; not in this repository, see `docs/OBSCURA.md` *(Apache-2.0; normal build, not the stealth one)* |
| [dscripka/openWakeWord](https://github.com/dscripka/openWakeWord) | shared feature backbone; VAD-gated detection *(licence caveat above)* |
| [microsoft/JARVIS](https://github.com/microsoft/JARVIS) | the JSON task DAG with `dep` edges — little else; it needs 24 GB VRAM and 284 GB of disk |
| [aaif-goose/goose](https://github.com/aaif-goose/goose), [openinterpreter](https://github.com/openinterpreter/openinterpreter) | agent-as-subprocess over a protocol; sandboxed approval-gated execution |

Three of these have moved or died since their last release — `rhasspy/piper` is
archived, `block/goose` is now `aaif-goose/goose`, and Open Interpreter is now a
Rust Codex fork. Checked, not assumed.

---

## Renaming

The assistant's name lives in exactly one place:

```yaml
identity:
  name: Nova        # <- here
```

The Python package stays `assistant`, so renaming never touches an import.

---

## Configuration

`config/config.yaml`, with `config/presets/*.yaml` layered on top and
`ASSISTANT__BRAIN__MODEL=...` environment overrides above that.

Secrets live in `config/secrets.env` (git-ignored) or the environment — never
in `config.yaml`, never in shell history, never in a chat.

```yaml
permissions:
  read_files: true
  write_files: ask          # true | false | ask
  run_commands: ask
  control_desktop: ask
  launch_agents: ask
  allow_roots: [C:\Users\you\Documents, C:\Users\you\Desktop]
  deny_globs: ["**/.env", "**/secrets*", "**/*.key", "**/*.pem", "**/id_rsa*"]
```

`deny_globs` is enforced on read, not just on write — the real protection
against a key reaching a prompt is never opening the file.

---

## Tests

```powershell
.\.venv\Scripts\python.exe tests\test_smoke.py
```

62 checks over the parts with no visible failure mode: a scrubber that stops
redacting, a validator that starts accepting off-screen clicks, or an FTS query
builder that silently returns nothing are all invisible until something bad
happens. Nothing in the suite touches the network or moves the mouse.

They have already earned their place — writing them surfaced a real bug in
`Vault._resolve`, which compared raw titles against slugified filenames, so
`vault_read("Test Note")` could never find `Test-Note.md`.

---

## Known limits

- **Windows only.** `SendInput`, UI Automation and the toast notifier are
  Win32. The kernel, vault, brain and executors are portable; `desktop/` is not.
- **Cannot control elevated windows.** A non-elevated process cannot send
  input to an admin window. Same limit as Roamies and Opensky.
- **FTS5 is lexical**, not semantic (see the trade-off above).
- **Tier 3 vision is wired but only as good as the model behind it.** Models
  under ~7B generally point at the wrong place.
- **Opensky's CLI tier needs a git checkout**, not the packaged installer.
- **Test coverage is partial.** `tests/test_smoke.py` covers the logic that
  fails silently — the scrubber, the plan validator, the permission tiers, the
  FTS index lifecycle, the vault, the event bus (62 checks,
  `python tests\test_smoke.py`). The provider adapters, the TUI and the voice
  pipeline are verified by hand, not by tests.
