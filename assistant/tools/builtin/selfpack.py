"""Jan knowing about Jan: its tools, its settings, its own history."""

from __future__ import annotations

import asyncio
import glob
import json
import os
import re
import sys
import time
from collections import Counter
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_self(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    A = ctx.assistant

    @reg.tool("search_tools",
              "Find which of Jan's own tools can do something. Use it before saying "
              "something is not possible.",
              _obj({"query": STR, "limit": INT}, ["query"]), Tier.SAFE)
    def search_tools(query: str, limit: int = 15) -> ToolResult:
        most = max(1, min(int(limit), 40))
        from ...brain.meaning import gloss
        query = f"{query} {gloss(query)}".strip()
        exact, whole, jobs = A.tool_index.split(A.tools._tools)
        found = sorted(A.tool_index.rank(exact, query, most) + jobs.rank(whole, query, most // 2 + 1), key=lambda t: -t[0])[:most]
        if not found:
            return ToolResult(False, f"no tool matches {query!r}. Try other words for it; "
                                     f"there are {len(A.tools._tools)} tools.")
        rows = []
        for _s, n in found:
            t = A.tools._tools[n]
            need = ", ".join((t.parameters or {}).get("required") or [])
            rows.append(f"  {n}({need})  {(t.description or '')[:110]}")
        return ToolResult(True, f"best {len(found)} for {query!r} (you can call these now):\n"
                          + "\n".join(rows), {"tools": [n for _s, n in found]})

    @reg.tool("explain_tool",
              "What one of Jan's tools does and what it needs, in full.",
              _obj({"name": STR}, ["name"]), Tier.SAFE)
    def explain_tool(name: str) -> ToolResult:
        tool = A.tools._tools.get(name.strip())
        if tool is None:
            near = [n for n in A.tools._tools if name.strip().lower() in n.lower()][:6]
            return ToolResult(False, f"no tool called {name!r}."
                              + (f" Did you mean: {', '.join(near)}?" if near else ""))
        params = tool.parameters or {}
        props = params.get("properties") or {}
        required = set(params.get("required") or [])
        body = [f"{tool.name}  [{tool.tier.value}]", "", tool.description or "", ""]
        if props:
            body.append("parameters:")
            for k, spec in props.items():
                mark = "required" if k in required else "optional"
                body.append(f"  {k} ({spec.get('type', 'any')}, {mark})")
        else:
            body.append("takes no parameters.")
        used = A.tools.stats.get(tool.name, 0)
        body.append("")
        body.append(f"called {used} time(s) this session.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("tool_usage",
              "Which of Jan's tools have been used this session, and how often.",
              _obj({"top": INT}), Tier.SAFE)
    def tool_usage(top: int = 20) -> ToolResult:
        stats = A.tools.stats
        if not stats:
            return ToolResult(True, "no tools used yet this session.")
        total = sum(stats.values())
        n = max(1, min(int(top), 60))
        rows = sorted(stats.items(), key=lambda kv: -kv[1])[:n]
        return ToolResult(True, f"{total} call(s) across {len(stats)} tool(s), "
                                f"out of {len(A.tools._tools)} available:\n"
                          + "\n".join(f"  {k:<26} {v}" for k, v in rows))

    @reg.tool("get_setting",
              "Read one of Jan's settings, or list a whole section.",
              _obj({"key": STR}), Tier.SAFE)
    def get_setting(key: str = "") -> ToolResult:
        if not key:
            return ToolResult(True, "sections: identity, brain, permissions, "
                                    "paths, desktop, voice, gui, memory, "
                                    "browser, missions, scheduler, ambient.\n"
                                    "Give one, or a full key like voice.lexicon.")
        value = cfg.get(key, "<not set>")
        if isinstance(value, dict):
            return ToolResult(True, f"{key}:\n" + "\n".join(
                f"  {k} = {v}" for k, v in value.items()))
        return ToolResult(True, f"{key} = {value!r}")

    @reg.tool("set_setting",
              "Change one of Jan's settings. Some take effect at once; others when Jan "
              "next starts, and it says which.",
              _obj({"key": STR, "value": STR}, ["key", "value"]), Tier.WRITE)
    def set_setting(key: str, value: str) -> ToolResult:
        if cfg.get(key, "<missing>") == "<missing>":
            return ToolResult(False, f"there is no setting called {key!r}. "
                                     f"get_setting lists the sections.")
        # A model that can loosen its own permissions has no permissions.
        if key.split(".")[0] in ("permissions", "paths") or "secret" in key:
            return ToolResult(False, f"{key} can only be changed by hand in "
                                     f"config.yaml or from the window.")
        raw = value.strip()
        parsed: object = raw
        if raw.lower() in ("true", "yes", "on"):
            parsed = True
        elif raw.lower() in ("false", "no", "off"):
            parsed = False
        elif re.fullmatch(r"-?\d+", raw):
            parsed = int(raw)
        elif re.fullmatch(r"-?\d*\.\d+", raw):
            parsed = float(raw)
        old = cfg.get(key)
        cfg.set(key, parsed, persist=True)
        restart = key.split(".")[0] in ("gui", "paths", "brain")
        return ToolResult(True, f"{key}: {old!r} -> {parsed!r}"
                          + ("\n(takes effect when Jan next starts)" if restart
                             else ""))

    @reg.tool("jan_version",
              "Which build of Jan this is, where it is running from, and what it is "
              "running on.",
              _obj({}), Tier.SAFE)
    def jan_version() -> ToolResult:
        root = Path(str(cfg.get("paths.logs"))).parent
        frozen = getattr(sys, "frozen", False)
        body = [f"{cfg.get('identity.name', 'Jan')} for "
                f"{cfg.get('identity.owner', 'its owner')}",
                f"  running from: {root}",
                f"  mode:         {'built executable' if frozen else 'source'}",
                f"  python:       {sys.version.split()[0]}",
                f"  tools:        {len(A.tools._tools)}"]
        exe = Path(sys.executable)
        try:
            body.append(f"  binary built: "
                        f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(exe.stat().st_mtime))}")
        except OSError:
            pass
        src = root / "assistant"
        if src.is_dir():
            try:
                newest = max((p.stat().st_mtime for p in src.rglob("*.py")),
                             default=0)
                body.append(f"  source last changed: "
                            f"{time.strftime('%Y-%m-%d %H:%M', time.localtime(newest))}")
            except Exception:
                pass
        return ToolResult(True, "\n".join(body))

    @reg.tool("recent_errors",
              "What has gone wrong for Jan lately, from its own event log.",
              _obj({"limit": INT, "days": INT}), Tier.SAFE)
    def recent_errors(limit: int = 15, days: int = 2) -> ToolResult:
        logs = Path(str(cfg.get("paths.logs"))) / "events"
        files = sorted(glob.glob(str(logs / "*.ndjson")))[-max(1, int(days)):]
        rows = []
        for f in files:
            try:
                with open(f, encoding="utf-8", errors="replace") as fh:
                    for line in fh:
                        try:
                            e = json.loads(line)
                        except Exception:
                            continue
                        if e.get("type") == "error":
                            d = e.get("data") or {}
                            rows.append((e.get("ts", 0),
                                         str(d.get("text") or d.get("message") or d)))
            except OSError:
                continue
        if not rows:
            return ToolResult(True, f"no errors logged in the last {days} day(s).")
        rows.sort(reverse=True)
        n = max(1, min(int(limit), 60))
        kinds = Counter(r[1][:40] for r in rows)
        body = [f"{len(rows)} error(s) in the last {days} day(s):"]
        for ts, text in rows[:n]:
            when = time.strftime("%d %b %H:%M", time.localtime(ts)) if ts else "?"
            body.append(f"  {when}  {text[:140]}")
        repeated = [(k, v) for k, v in kinds.most_common(3) if v > 1]
        if repeated:
            body.append("")
            body.append("happening repeatedly:")
            body += [f"  {v}x  {k}" for k, v in repeated]
        return ToolResult(True, "\n".join(body))

    @reg.tool("what_can_you_do",
              "A short account of what Jan can actually do, grouped by area -- rather "
              "than a list of two hundred tool names.",
              _obj({"area": STR}), Tier.SAFE)
    def what_can_you_do(area: str = "") -> ToolResult:
        groups = {
            "desktop": "see the screen, click, type, scroll, move and arrange "
                       "windows across three monitors, and work an app on its own",
            "files": "find, read, rename, sort, zip, compare, split and join "
                     "files; convert CSV, JSON and images; delete to the bin",
            "notes": "keep an Obsidian-style notebook: write, search, link, "
                     "outline, and a running daily note",
            "school": "to-do list, exam countdowns, revision plans, grade sums, "
                      "flashcards, quizzes from your own notes",
            "system": "memory, CPU, disk, services, startup items, scheduled "
                      "tasks, event-log errors, hardware and battery health",
            "network": "ping, DNS, speed test, what is listening, what else is "
                       "on the network, wifi passwords",
            "web": "read a page as text, follow links, check if sites are up, "
                   "read RSS, search",
            "voice": "listen and speak, with your own vocabulary so names come "
                     "out right",
            "agents": "launch headless coding agents and watch their output",
            "safety": "scan for leaked keys, back up the notebook and config, "
                      "verify checksums, make passwords",
            "time": "reminders, timers, stopwatches, calendars, world clocks, "
                    "and how long things actually took",
        }
        if area:
            key = area.strip().lower()
            hit = next((k for k in groups if key in k), None)
            if hit is None:
                return ToolResult(False, f"no area called {area!r}. "
                                         f"Try: {', '.join(groups)}")
            tools = [n for n, t in A.tools._tools.items()
                     if any(w in (t.description or "").lower()
                            for w in hit.rstrip("s").split())]
            return ToolResult(True, f"{hit}: {groups[hit]}\n\n"
                                    f"related tools: {', '.join(sorted(tools)[:25])}")
        body = [f"{len(A.tools._tools)} tools, in short:"]
        for k, v in groups.items():
            body.append(f"  {k:<10} {v}")
        body.append("")
        body.append("Ask about one area for the tools in it, or use search_tools.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("export_conversation",
              "Save this conversation to a file, so it can be kept or read later.",
              _obj({"path": STR, "turns": INT}), Tier.WRITE)
    def export_conversation(path: str = "", turns: int = 50) -> ToolResult:
        try:
            rows = A.store.recent_turns(limit=max(1, min(int(turns), 500)))
        except Exception as e:
            return ToolResult(False, f"could not read the conversation: {e}")
        if not rows:
            return ToolResult(True, "nothing has been said yet.")
        dest = Path(path) if path else (Path.home() / "Documents" /
                                        f"jan-conversation-"
                                        f"{time.strftime('%Y%m%d-%H%M')}.md")
        dest.parent.mkdir(parents=True, exist_ok=True)
        lines = [f"# Conversation with {cfg.get('identity.name', 'Jan')}",
                 f"_{time.strftime('%d %B %Y, %H:%M')}_", ""]
        for role, content in rows:
            who = cfg.get("identity.owner", "You") if role == "user" else \
                cfg.get("identity.name", "Jan")
            lines.append(f"**{who}:** {content}")
            lines.append("")
        dest.write_text("\n".join(lines), encoding="utf-8")
        return ToolResult(True, f"{len(rows)} turn(s) saved to {dest} "
                                f"({dest.stat().st_size // 1024} KB)")

    @reg.tool("tool_tiers",
              "Which of Jan's tools can act without asking, and which need approval. "
              "Worth knowing before turning approvals off.",
              _obj({"tier": STR}), Tier.SAFE)
    def tool_tiers(tier: str = "") -> ToolResult:
        by: dict[str, list[str]] = {}
        for name, t in A.tools._tools.items():
            by.setdefault(t.tier.value, []).append(name)
        if tier:
            key = tier.strip().lower()
            if key not in by:
                return ToolResult(False, f"no tier called {tier!r}. "
                                         f"Have: {', '.join(sorted(by))}")
            return ToolResult(True, f"{len(by[key])} {key} tool(s):\n  "
                              + ", ".join(sorted(by[key])))
        meaning = {
            "safe": "reads only -- never asks",
            "instant": "one reversible desktop action",
            "write": "writes a file or setting",
            "exec": "runs a command",
            "control": "a multi-step desktop plan",
            "dangerous": "can lose work -- asks every time unless Auto is on",
        }
        body = [f"{len(A.tools._tools)} tools by what they can do:"]
        for k in ("safe", "instant", "write", "exec", "control", "dangerous"):
            if k in by:
                perm = cfg.get(f"permissions.{ {'write': 'write_files', 'exec': 'run_commands', 'instant': 'instant_desktop', 'control': 'control_desktop'}.get(k, '') }", None) \
                    if k not in ("safe", "dangerous") else None
                body.append(f"  {k:<10} {len(by[k]):>4}  {meaning.get(k, '')}"
                            + (f"   [currently: {perm}]" if perm is not None else ""))
        return ToolResult(True, "\n".join(body))
