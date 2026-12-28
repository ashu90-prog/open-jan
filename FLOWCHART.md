# JAN — Input Routing & Classification Flowchart

This document defines how **JAN** receives every input, analyzes it, and classifies it into one of **5 categories** for its best usage (lowest latency, lowest cost, right tool/agent, right safety gate).

---

## Visual Flowchart (Mermaid)

```mermaid
flowchart TD
    IN["Input (Text / Voice / Hotkey / Scheduled Trigger)"] --> JAN["JAN (Intake & Gateway)"]

    JAN --> CTX["Attach Lightweight Context (Active App, Session Window, Vault MAP.md)"]
    CTX --> SCRUB["Privacy & Secret Check (Redact keys / tokens / passwords before cloud)"]
    SCRUB --> ANALYZE{"Analyze Input (Intent + Risk + Complexity + Multi-Step?)"}

    ANALYZE -->|"Code, bugs, refactor, repo, tests, build, CLI"| CODING["1. Coding"]
    ANALYZE -->|"Math, logic, planning, debugging theory, architecture, trade-offs"| REASON["2. Reasoning"]
    ANALYZE -->|"Click, type, open app, window, volume, screenshot, OS settings"| DESKTOP["3. Desktop Control"]
    ANALYZE -->|"Search web, compare sources, docs, facts, summarize vault/PDFs"| RESEARCH["4. Research"]
    ANALYZE -->|"Casual talk, quick Q&A, greetings, opinions, short reminders"| CHAT["5. Normal Chat"]

    CODING --> C_ROUTE["Best Usage: Headless Agent or Code Model"]
    C_ROUTE --> C_EXEC["Spawn Child Agent (Claude / Codex / OpenCode) or Focused Code Loop -> Tests / Diff"]

    REASON --> R_ROUTE["Best Usage: Deep Thinking / Strong Reasoning Model"]
    R_ROUTE --> R_EXEC["Structured Chain-of-Thought + Vault Context -> Plan / Decision / Proof"]

    DESKTOP --> D_ROUTE["Best Usage: Cheapest Control Tier First"]
    D_ROUTE --> D_T1{"Tier 1 Match? (Exact OS command)"}
    D_T1 -->|"Yes (~us, no model)"| D_RUN1["Execute Local Command Immediately"]
    D_T1 -->|"No"| D_T2{"Tier 2 UI Automation? (Click by name)"}
    D_T2 -->|"Yes (~50ms, no vision)"| D_RUN2["UIA Action + Safety Check"]
    D_T2 -->|"No"| D_RUN3["Tier 3 Vision (OmniParser / Screenshot + Guarded Approval)"]

    RESEARCH --> S_ROUTE["Best Usage: Grounded Retrieval Pipeline"]
    S_ROUTE --> S_EXEC["Vault FTS5 Search + Web/Browser Search -> Cross-Check -> Cited Summary"]

    CHAT --> N_ROUTE["Best Usage: Fast, Low-Cost Conversational Model"]
    N_ROUTE --> N_EXEC["Short Streaming Reply (Zero unnecessary tools or heavy agents)"]

    C_EXEC --> CHECK{"Compound Task? (Needs another category?)"}
    R_EXEC --> CHECK
    D_RUN1 --> OUT["Response / Action Output (HUD / TUI / Voice / Notification)"]
    D_RUN2 --> CHECK
    D_RUN3 --> CHECK
    S_EXEC --> CHECK
    N_EXEC --> OUT

    CHECK -->|"Yes (hand off sub-task)"| ANALYZE
    CHECK -->|"No (done)"| MEM["Update Vault / Memory / Event Log (if durable fact or decision)"]
    MEM --> OUT
```

---

## Plain-Text Overview

```text
Input (text / voice / hotkey / trigger)
  |
  v
JAN (intake, lightweight context, secret scrubbing)
  |
  v
Analyze Input (intent + complexity + risk + tool need)
  |
  +---> 1. Coding           -> Headless coding agent / code model (repo, edits, tests, CLI)
  +---> 2. Reasoning        -> Strong reasoning model (logic, plans, architecture, decisions)
  +---> 3. Desktop Control  -> Tier 1 exact cmd -> Tier 2 UIA -> Tier 3 vision (safety-gated)
  +---> 4. Research         -> Vault FTS5 + web/browser search -> cited synthesis
  +---> 5. Normal Chat      -> Fast, cheap conversational model (no heavy tools)
```

---

## Input Classification Guide (Best Usage Matrix)

| Category | Signals / Examples | Best Engine & Tier | Context Attached | Safety Gate | Target Latency |
|---|---|---|---|---|---|
| **1. Coding** | *"fix this bug"*, *"refactor auth"*, *"write tests"*, *"run build"*, file paths, stack traces, git/PR tasks | Spawned headless coding agent (`claude`, `codex`, `opencode`) or dedicated code model; isolated workspace/branch when risky | Target repo path, relevant files, git diff, project notes | File writes/shell commands follow permission tier; destructive ops always ask | Async job (seconds–minutes) |
| **2. Reasoning** | *"why is this failing?"*, *"design the architecture"*, *"compare A vs B"*, math/logic proofs, trade-off analysis, multi-step planning | Strong reasoning/thinking model (higher effort/budget); no mouse/browser unless needed | Vault `MAP.md`, relevant `Decisions/` and `Projects/` notes | Read-only by default; outputs plan/options before execution | 2–15 s |
| **3. Desktop Control** | *"open Downloads"*, *"scroll down"*, *"volume up"*, *"click Save"*, *"screenshot"*, *"type this into Notepad"* | **Tier 1:** exact local command (`SendInput`/OS API, no LLM) -> **Tier 2:** UI Automation by control name -> **Tier 3:** screenshot/vision grounding | Active window title, UI element tree (screen only on Tier 3) | Validate batch first; never type/screenshot in password fields; 4-digit confirm for multi-step; destructive verbs always ask | 1 ms (T1) / ~50 ms (T2) / 2–8 s (T3) |
| **4. Research** | *"search for..."*, *"what's the latest version of..."*, *"compare 20 repos"*, *"find in my notes"*, docs/PDF/paper lookup | Retrieval-first pipeline: Vault SQLite **FTS5** first for personal knowledge -> web search / browser agent for external info -> synthesis model | Vault `MAP.md`, existing notes, cited URLs/files | Read-only web/file access; strip secrets before external queries; cite sources | 3–30 s |
| **5. Normal Chat** | *"hey"*, *"how are you?"*, *"explain that simply"*, *"quick reminder"*, casual banter, short factual recall | Fast, lightweight, low-cost model (local or cheap cloud tier) with tool calling skipped unless requested | Short recent turn window + user persona/name | None needed unless a reply tries to trigger an action | <1–2 s |

---

## Tie-Breaker Rules (How JAN Picks the Best Category)

1. **Deterministic first:** If the input matches a Tier-1 exact command (`time`, `date`, `scroll down`, `lock`, `volume up`, `open <app>`), route straight to **Desktop Control (Tier 1)** with zero LLM call.
2. **Action beats talk:** If a message mixes chat with an action (e.g., *"hey bro can you fix the login bug in app.py"*), classify by the **primary executable intent** (**Coding**, not Normal Chat).
3. **Research before Reasoning / Coding when facts are missing:** If the task depends on unknown external info (library docs, versions, live status), run **Research** first, then hand the gathered facts back into `Analyze Input` for **Reasoning** or **Coding**.
4. **Plan before risky execution:** For ambiguous or high-risk requests (e.g., *"reorganize my whole Documents folder"*), route to **Reasoning** first to draft a plan, get confirmation, then execute via **Desktop Control** or **Coding**.
5. **Escalate only when needed:** Never spin up a coding agent or heavy reasoning model for **Normal Chat**; never call a vision model when Tier 1 or Tier 2 handles **Desktop Control**.
6. **Compound inputs decompose cleanly:** Multi-part requests execute as a small ordered chain (e.g., `Research -> Reasoning -> Coding -> Desktop Control`), returning to `Analyze Input` only to dispatch the next sub-task.
