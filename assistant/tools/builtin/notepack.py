"""The notebook: daily notes, links between notes, and what is in there."""

from __future__ import annotations

import re
from collections import Counter
from datetime import date, timedelta

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_notes(reg: Registry, ctx) -> None:
    vault = ctx.assistant.vault

    # ---- 7 -------------------------------------------------------------
    @reg.tool("daily_note",
              "Add a line to today's note, or read it back. The running log of a day, "
              "which is where passing remarks should go rather than into a chat that ends.",
              _obj({"text": STR, "read": BOOL}), Tier.WRITE)
    def daily_note(text: str = "", read: bool = False) -> ToolResult:
        if read or not text:
            note = vault.read(f"daily/{date.today().isoformat()}")
            if note is None:
                return ToolResult(True, "today's note is empty.")
            return ToolResult(True, note.render()[:4000])
        path = vault.append_daily(text)
        return ToolResult(True, f"added to {path.name}: {text[:80]}")

    # ---- 8 -------------------------------------------------------------
    @reg.tool("note_links",
              "What a note links to, and what links back to it. Use it to find the notes "
              "around a subject rather than only the one named.",
              _obj({"note": STR}, ["note"]), Tier.SAFE)
    def note_links(note: str) -> ToolResult:
        n = vault.read(note)
        if n is None:
            return ToolResult(False, f"no note called {note!r}.")
        out = [f"{note}:"]
        links = n.links()
        out.append(f"  links out ({len(links)}): "
                   + (", ".join(links[:20]) if links else "none"))
        back = vault.backlinks(note)
        out.append(f"  linked from ({len(back)}): "
                   + (", ".join(back[:20]) if back else "none"))
        tags = n.tags()
        if tags:
            out.append(f"  tags: {', '.join(tags[:20])}")
        return ToolResult(True, "\n".join(out))

    # ---- 9 -------------------------------------------------------------
    @reg.tool("recent_notes",
              "Notes touched most recently, newest first -- what is actually being worked on.",
              _obj({"days": INT, "limit": INT}), Tier.SAFE)
    def recent_notes(days: int = 14, limit: int = 20) -> ToolResult:
        cutoff = (date.today() - timedelta(days=max(1, int(days))))
        rows = []
        for p in vault.all_paths():
            try:
                when = date.fromtimestamp(p.stat().st_mtime)
            except OSError:
                continue
            if when >= cutoff:
                rows.append((when, p))
        rows.sort(reverse=True)
        if not rows:
            return ToolResult(True, f"no notes touched in the last {days} days.")
        n = max(1, min(int(limit), 60))
        body = [f"{len(rows)} note(s) touched in the last {days} days:"]
        for when, p in rows[:n]:
            body.append(f"  {when.isoformat()}  {p.stem}")
        return ToolResult(True, "\n".join(body))

    # ---- 10 ------------------------------------------------------------
    @reg.tool("vault_stats",
              "The shape of the notebook: how many notes, which folders, the tags in use, "
              "and notes nothing links to.",
              _obj({}), Tier.SAFE)
    def vault_stats() -> ToolResult:
        paths = vault.all_paths()
        if not paths:
            return ToolResult(True, "the notebook is empty.")
        folders = Counter(p.parent.name for p in paths)
        words, tags = 0, Counter()
        linked: set[str] = set()
        for p in paths:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            words += len(text.split())
            tags.update(t.lower() for t in re.findall(r"(?<!\w)#([A-Za-z][\w-]{1,30})", text))
            linked.update(m.lower() for m in re.findall(r"\[\[([^\]]+)\]\]", text))
        orphans = [p.stem for p in paths if p.stem.lower() not in linked][:12]
        body = [f"{len(paths)} notes, about {words:,} words",
                "folders:"]
        body += [f"  {name or '(root)'}: {n}" for name, n in folders.most_common(12)]
        if tags:
            body.append("most used tags:")
            body += [f"  #{t}: {n}" for t, n in tags.most_common(10)]
        if orphans:
            body.append(f"nothing links to these ({len(orphans)} shown): "
                        + ", ".join(orphans))
        return ToolResult(True, "\n".join(body))

    # ---- 11 ------------------------------------------------------------
    @reg.tool("find_in_notes",
              "Search the notebook for a phrase and show the lines it appears on, with the "
              "note each came from. Exact, unlike asking a model to remember.",
              _obj({"query": STR, "limit": INT}, ["query"]), Tier.SAFE)
    def find_in_notes(query: str, limit: int = 20) -> ToolResult:
        q = query.strip().lower()
        if not q:
            return ToolResult(False, "give something to search for.")
        hits = []
        for p in vault.all_paths():
            try:
                for i, line in enumerate(
                        p.read_text(encoding="utf-8", errors="replace").splitlines(), 1):
                    if q in line.lower():
                        hits.append((p.stem, i, line.strip()))
            except OSError:
                continue
        if not hits:
            return ToolResult(False, f"{query!r} is not in any note.")
        n = max(1, min(int(limit), 80))
        body = [f"{len(hits)} line(s) mention {query!r}:"]
        for stem, i, line in hits[:n]:
            body.append(f"  {stem}:{i}  {line[:120]}")
        if len(hits) > n:
            body.append(f"  ... and {len(hits) - n} more")
        return ToolResult(True, "\n".join(body))

    # ---- 12 ------------------------------------------------------------
    @reg.tool("note_outline",
              "The headings of a note, so a long one can be navigated without reading it all.",
              _obj({"note": STR}, ["note"]), Tier.SAFE)
    def note_outline(note: str) -> ToolResult:
        n = vault.read(note)
        if n is None:
            return ToolResult(False, f"no note called {note!r}.")
        text = n.render()
        heads = [(len(m.group(1)), m.group(2).strip())
                 for m in re.finditer(r"^(#{1,6})\s+(.+)$", text, re.M)]
        if not heads:
            return ToolResult(True, f"{note} has no headings "
                                    f"({len(text.split())} words).")
        body = [f"{note} -- {len(heads)} heading(s), {len(text.split())} words:"]
        for level, title in heads:
            body.append("  " + "  " * (level - 1) + f"{'#' * level} {title[:80]}")
        return ToolResult(True, "\n".join(body))

    # ---- 13 ------------------------------------------------------------
    @reg.tool("orphan_notes",
              "Notes that nothing links to and that link to nothing -- the ones quietly "
              "rotting at the edge of the notebook.",
              _obj({"limit": INT}), Tier.SAFE)
    def orphan_notes(limit: int = 25) -> ToolResult:
        paths = vault.all_paths()
        linked: set[str] = set()
        has_out: set[str] = set()
        for p in paths:
            try:
                text = p.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue
            out = re.findall(r"\[\[([^\]]+)\]\]", text)
            if out:
                has_out.add(p.stem.lower())
            linked.update(m.lower() for m in out)
        lonely = [p for p in paths
                  if p.stem.lower() not in linked and p.stem.lower() not in has_out]
        if not lonely:
            return ToolResult(True, "every note is connected to something.")
        n = max(1, min(int(limit), 80))
        body = [f"{len(lonely)} note(s) with no links either way:"]
        body += [f"  {p.stem}" for p in lonely[:n]]
        return ToolResult(True, "\n".join(body))
