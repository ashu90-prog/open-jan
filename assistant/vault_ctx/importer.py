"""Bootstrap the vault from the owner's existing data.

Rather than starting empty, read what is already on disk -- the Claude memory
mirror, its CHANGELOG and session logs, the project memories -- and lay
down a starter set of notes with real content and real [[links]].

Two rules:
  * The mirror is read-only. It is regenerated hourly by a scheduled task, so
    anything written there is lost. We copy out, never in.
  * Notes are seeds, not a dump. The index already searches the whole mirror;
    these notes exist to give the model a map with meaning on it.
"""

from __future__ import annotations

import re
from pathlib import Path


def bootstrap(assistant) -> str:
    cfg = assistant.cfg
    vault = assistant.vault
    sources = [Path(s) for s in (cfg.get("paths.context_sources") or [])]
    made: list[str] = []

    claude = next((s for s in sources if s.name.lower() == "claude" and s.exists()), None)

    # -- the owner -------------------------------------------------
    owner = str(cfg.get("identity.owner", "Owner"))
    profile_bits: list[str] = []
    if claude:
        for note in (claude / "Projects").rglob("*.md"):
            if note.name.lower() in ("user-profile.md", "user.md"):
                text = _strip_frontmatter(note.read_text(encoding="utf-8", errors="replace"))
                profile_bits.append(f"From `{note.name}`:\n{text.strip()[:900]}")
    if profile_bits:
        vault.write("People", owner,
                    "\n\n".join(profile_bits) + "\n\nRelated: [[Machine]], [[Assistant]]",
                    meta={"description": f"who {owner} is, imported from existing notes",
                          "tags": ["owner"]})
        made.append(f"People/{owner}")

    # -- machine ----------------------------------------------------
    import platform
    vault.write("Systems", "Machine",
                f"- host: {platform.node()}\n"
                f"- os: Windows {platform.release()}\n"
                f"- the assistant lives at `{Path(__file__).resolve().parents[2]}`\n"
                f"- context is mirrored into `{claude}` hourly by the Task Scheduler job "
                f'"Claude memory copy" — read-only, never edit it there.\n\n'
                f"Related: [[{owner}]]",
                meta={"description": "this laptop", "tags": ["infra"]})
    made.append("Systems/Machine")

    # -- projects from the mirror ------------------------------------
    if claude:
        proj_dir = claude / "Projects"
        if proj_dir.exists():
            for child in sorted(p for p in proj_dir.iterdir() if p.is_dir()):
                summary = _summarise_project(child)
                if not summary:
                    continue
                vault.write("Projects", child.name, summary,
                            meta={"description": f"imported from {child.name}",
                                  "tags": ["project", "imported"]})
                made.append(f"Projects/{child.name}")

        # -- decisions from the changelog --------------------------------
        cl = claude / "CHANGELOG.md"
        if cl.exists():
            recent = _recent_changelog(cl, days=3)
            if recent:
                vault.write("Decisions", "Recent changes",
                            "Most recent entries from the mirrored CHANGELOG. The full "
                            "history is searchable with `vault_search`.\n\n" + recent,
                            meta={"description": "latest system changes", "tags": ["log"]})
                made.append("Decisions/Recent-changes")

    # -- how the assistant should keep notes --------------------------
    vault.write("Knowledge", "How I keep notes",
                _RULE_NOTE.format(owner=owner, name=cfg.get("identity.name")),
                meta={"description": "the rule for writing context into this vault",
                      "tags": ["meta"]})
    made.append("Knowledge/How-I-keep-notes")

    vault.build_map()
    rep = assistant._reindex()
    return (f"Created {len(made)} starter notes:\n  " + "\n  ".join(made) +
            f"\n\nIndex: {rep}\nMap: {Path(str(cfg.get('paths.vault'))) / 'MAP.md'}")


_RULE_NOTE = """# The note-keeping rule

{name} writes context here so that knowing things costs almost no memory.

## What goes where
- `Daily/` — what happened today. One block per topic, newest appended.
- `Projects/` — one note per project. What it is, where it lives, its state.
- `Systems/` — machines, phones, servers, services. Addresses, ports, paths.
- `People/` — who {owner} deals with and what matters about them.
- `Decisions/` — why something was chosen. Append-only; never rewrite history.
- `Knowledge/` — durable how-tos and facts worth keeping.
- `Commitments/` — things {owner} said they would do.
- `Inbox/` — quick captures to file later.

## Rules
1. Write it down **right after** it is learned, not at the end of a session.
2. Link generously with `[[Wiki Links]]`. The graph is how things are found.
3. Give every note a one-line `description:` in its frontmatter — that line is
   what goes in the map, and the map is what {name} reads every turn.
4. Never write a secret: no keys, tokens, passwords. Write "key is in .env".
5. Never delete or rewrite an old entry. Add a correction as a new line.
6. Short structured truths go in `remember` (key: value), not here.

## Why
The prompt carries the **map**, not the territory: a few hundred tokens listing
what exists. Anything needed is opened on demand with `vault_read`, or found
with `vault_search` over a SQLite FTS5 index. That cost stays flat whether this
vault holds 40 notes or 4000, with no embedding model resident.
"""


def _strip_frontmatter(text: str) -> str:
    return re.sub(r"\A---\r?\n.*?\r?\n---\r?\n?", "", text, flags=re.DOTALL)


def _summarise_project(d: Path) -> str:
    parts: list[str] = []
    mem = d / "Claude-Notes" / "MEMORY.md"
    if mem.exists():
        parts.append("## Memory index\n" + mem.read_text(encoding="utf-8",
                                                          errors="replace").strip()[:1200])
    for extra in ("CLAUDE.md", "Project-Memory/Active_Context.md"):
        f = d / extra
        if f.exists():
            body = _strip_frontmatter(f.read_text(encoding="utf-8", errors="replace"))
            parts.append(f"## {extra}\n{body.strip()[:1200]}")
    if not parts:
        return ""
    parts.append(f"\n_Source: `{d}` (mirror, read-only). Search the full text with "
                 f"`vault_search`._")
    return "\n\n".join(parts)


def _recent_changelog(path: Path, days: int = 3) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    blocks = re.split(r"^## (\d{4}-\d{2}-\d{2})\s*$", text, flags=re.M)
    out: list[str] = []
    # blocks = [preamble, date, body, date, body, ...]
    for i in range(1, len(blocks) - 1, 2):
        out.append(f"## {blocks[i]}\n{blocks[i + 1].strip()[:1500]}")
        if len(out) >= days:
            break
    return "\n\n".join(out)
