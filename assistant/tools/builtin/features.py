"""Behavioural features: the calendar, continuity, and Jan inspecting itself."""

from __future__ import annotations

import json
import time
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_features(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---------------- calendar ----------------------------------------
    @reg.tool("add_event",
              "Put a date in Jan's calendar: a birthday, exam, deadline, appointment. "
              "`when` takes everyday wording — '14 feb', 'tomorrow', '25/12', "
              "'next friday'. Set yearly:true for birthdays and anniversaries.",
              _obj({"title": STR, "when": STR, "at_time": STR, "yearly": BOOL,
                    "who": STR, "notes": STR, "remind_days": INT},
                   ["title", "when"]), Tier.WRITE)
    def add_event(title: str, when: str, at_time: str = "", yearly: bool = False,
                  who: str = "", notes: str = "", remind_days: int = 3) -> ToolResult:
        from ...memory.when import read
        if not title.strip():
            return ToolResult(False, "give the event a title.")
        got = read(when)
        iso = got.day.isoformat() if got else None
        if got and got.timed and not at_time:
            at_time = f"{got.at:%H:%M}"        # "friday at 5 pm" carries its own time
        elif at_time and (t := read(at_time)) and t.timed:
            at_time = f"{t.at:%H:%M}"
        if iso is None:
            return ToolResult(False, f"I can't read {when!r} as a date. Try '14 feb', "
                                     f"'2027-02-14', 'tomorrow' or 'next friday'.")
        eid = ctx.calendar.add(title, iso, at_time, yearly, who, notes, int(remind_days))
        ev = next((e for e in ctx.calendar.all() if e.id == eid), None)
        return ToolResult(True, f"saved: {ev.line() if ev else title}")

    @reg.tool("list_events", "What is coming up in Jan's calendar.",
              _obj({"within_days": INT}), Tier.SAFE)
    def list_events(within_days: int = 60) -> ToolResult:
        evs = ctx.calendar.upcoming(int(within_days))
        if not evs:
            return ToolResult(True, f"nothing in the next {within_days} days")
        pending = ctx.calendar.open_questions()
        out = "\n".join("  " + e.line() for e in evs)
        if pending:
            out += "\n\nStill waiting on a date for: " + ", ".join(pending)
        return ToolResult(True, out)

    @reg.tool("remove_event", "Delete a calendar event by its id.",
              _obj({"event_id": INT}, ["event_id"]), Tier.WRITE)
    def remove_event(event_id: int) -> ToolResult:
        gone = ctx.calendar.remove(int(event_id))
        return ToolResult(gone, "removed" if gone else f"no event {event_id}")

    @reg.tool("export_calendar",
              "Write the calendar out as a .ics file that Google Calendar, Outlook or "
              "the phone can import.", _obj({"path": STR}), Tier.WRITE)
    def export_calendar(path: str = "") -> ToolResult:
        out = Path(path) if path else Path(str(cfg.get("paths.vault"))) / "jan-calendar.ics"
        n = ctx.calendar.export_ics(out)
        return ToolResult(True, f"wrote {n} event(s) to {out}")

    # ---------------- continuity ----------------------------------------
    @reg.tool("what_were_we_doing",
              "Recall the thread of the current session — recent exchanges, running jobs "
              "and missions, open commitments. Use when {owner} comes back after a gap or "
              "asks where things stand.", _obj({"turns": INT}), Tier.SAFE)
    def what_were_we_doing(turns: int = 8) -> ToolResult:
        bits = []
        recent = ctx.store.recent_turns(int(turns) * 2)
        if recent:
            bits.append("Recent exchanges:")
            for role, content in recent[-int(turns):]:
                who = "you" if role == "user" else "me"
                bits.append(f"  {who}: {' '.join(str(content).split())[:110]}")
        a = ctx.assistant
        if a is not None:
            running = a.runner.running()
            if running:
                bits.append("\nAgent jobs running: " +
                            ", ".join(f"{j.id}({j.agent}, {j.elapsed:.0f}s)" for j in running))
            if a.missions is not None:
                live = [m for m in a.missions.list() if m.active]
                if live:
                    bits.append("Missions active: " +
                                ", ".join(f"{m.id} {m.status} — {m.goal[:50]}" for m in live))
        todo = ctx.store.open_commitments()
        if todo:
            bits.append("Open commitments: " + "; ".join(c.what[:60] for c in todo[:5]))
        up = ctx.calendar.upcoming(7) if ctx.calendar else []
        if up:
            bits.append("This week: " + "; ".join(e.line() for e in up[:4]))
        return ToolResult(True, "\n".join(bits) or "nothing on record for this session yet")

    # ---------------- self-diagnosis ---------------------------------------
    @reg.tool("diagnose_myself",
              "Read Jan's own event log and report what is actually going wrong: failing "
              "tools, slow turns, repeated errors. Use when {owner} says Jan is slow, "
              "broken or stupid — it finds the real cause instead of guessing.",
              _obj({"hours": INT}), Tier.SAFE)
    def diagnose_myself(hours: int = 24) -> ToolResult:
        import collections
        import glob
        cutoff = time.time() - int(hours) * 3600
        errs, failed, tools = (collections.Counter() for _ in range(3))
        lat, turns, last_user = [], 0, None
        for f in sorted(glob.glob(str(Path(str(cfg.get("paths.logs"))) / "events" / "*.ndjson"))):
            for line in Path(f).read_text(encoding="utf-8", errors="replace").splitlines():
                if not line.startswith("{"):
                    continue
                try:
                    e = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if e.get("ts", 0) < cutoff:
                    continue
                t, d = e.get("type"), e.get("data", {})
                if t == "user_input":
                    turns += 1
                    last_user = e["ts"]
                elif t == "error":
                    errs[str(d.get("text", ""))[:90]] += 1
                elif t == "tool_call":
                    tools[d.get("name", "?")] += 1
                elif t == "tool_result" and not d.get("ok"):
                    failed[str(d.get("text", ""))[:90]] += 1
                elif t == "assistant_text" and last_user:
                    lat.append(e["ts"] - last_user)
                    last_user = None
        if not turns:
            return ToolResult(True, f"no activity logged in the last {hours}h")
        lat.sort()
        n = len(lat)
        out = [f"Last {hours}h: {turns} turns."]
        if n:
            out.append(f"Latency: median {lat[n//2]:.1f}s, p90 {lat[int(n*0.9)]:.1f}s, "
                       f"slowest {lat[-1]:.1f}s")
        if errs:
            out.append("\nProvider/system errors:")
            out += [f"  {v}x {k}" for k, v in errs.most_common(5)]
        if failed:
            out.append("\nTools that failed:")
            out += [f"  {v}x {k}" for k, v in failed.most_common(5)]
        if tools:
            out.append("\nMost-used tools: " +
                       ", ".join(f"{k} x{v}" for k, v in tools.most_common(6)))
        a = ctx.assistant
        if a is not None and getattr(a, "failures", None):
            rep = a.failures.recent()
            if rep:
                out.append("\nKnown dead ends:")
                out += ["  " + f.line() for f in rep[:4]]
        return ToolResult(True, "\n".join(out))

    @reg.tool("usage_report",
              "What Jan has done and what it is costing: turns, tool calls, providers "
              "used, missions and their spend.", _obj({}), Tier.SAFE)
    def usage_report() -> ToolResult:
        a = ctx.assistant
        bits = [f"Turns on record: {ctx.store.turn_count()}"]
        if a is not None:
            counts = sorted(a.tools.stats.items(), key=lambda kv: -kv[1])[:8]
            if counts:
                bits.append("Tool calls this session: " +
                            ", ".join(f"{k} x{v}" for k, v in counts))
            bits.append(f"Provider in use: {a.router.last_used or 'none yet'}")
            if a.missions is not None:
                st = a.missions.store.stats()
                bits.append(f"Missions: {st.get('by_status', {})} "
                            f"spend ${st.get('total_spend_usd', 0):.2f}")
        bits.append(f"Index: {ctx.index.stats()}")
        bits.append(f"Memory: {ctx.store.stats()}")
        return ToolResult(True, "\n".join(bits))
