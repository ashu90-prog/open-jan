"""Keeping track: projects, contacts, decisions, reading, inventory."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timedelta
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_org(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    def S(name: str) -> Path:
        d = Path(str(cfg.get("paths.logs"))).parent / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / name

    @reg.tool("project_note",
              "Record where a project stands, so the next conversation starts from fact "
              "rather than memory. Call with no arguments to see them all.",
              _obj({"name": STR, "status": STR, "next_step": STR, "done": BOOL}),
              Tier.SAFE)
    def project_note(name: str = "", status: str = "", next_step: str = "",
                     done: bool = False) -> ToolResult:
        p = S("projects.json")
        if not name:
            rows = _load(p, {}) or {}
            if not rows:
                return ToolResult(True, "no projects recorded.")
            live = {k: v for k, v in rows.items() if not v.get("done")}
            body = [f"{len(live)} live project(s):"]
            for k, v in sorted(live.items(),
                               key=lambda kv: kv[1].get("updated", ""), reverse=True):
                body.append(f"  {k}")
                if v.get("status"):
                    body.append(f"      is: {v['status'][:90]}")
                if v.get("next_step"):
                    body.append(f"      next: {v['next_step'][:90]}")
                body.append(f"      updated {v.get('updated', '?')}")
            shut = len(rows) - len(live)
            if shut:
                body.append(f"\n{shut} finished: "
                            + ", ".join(k for k, v in rows.items() if v.get("done")))
            return ToolResult(True, "\n".join(body))
        key = name.strip()

        def _set(cur):
            cur = cur or {}
            rec = cur.get(key, {})
            if status:
                rec["status"] = status
            if next_step:
                rec["next_step"] = next_step
            if done:
                rec["done"] = True
            rec["updated"] = datetime.now().isoformat(timespec="minutes")
            cur[key] = rec
            return cur

        rows = _update(p, _set, {})
        rec = rows[key]
        return ToolResult(True, f"{key}: "
                          + ("marked finished." if done else
                             f"{rec.get('status', '(no status)')}"
                             + (f" / next: {rec['next_step']}"
                                if rec.get("next_step") else "")))

    @reg.tool("decision_log",
              "Write down a decision and why, so the reasoning survives. Looking back at "
              "why something was chosen is most of the value of writing it down.",
              _obj({"what": STR, "because": STR, "search": STR}), Tier.SAFE)
    def decision_log(what: str = "", because: str = "",
                     search: str = "") -> ToolResult:
        p = S("decisions.json")
        if what and because:
            _update(p, lambda cur: (cur or []) + [
                {"what": what, "because": because,
                 "on": date.today().isoformat()}], [])
            return ToolResult(True, f"recorded: {what}")
        rows = _load(p, []) or []
        if search:
            q = search.lower()
            rows = [r for r in rows
                    if q in r.get("what", "").lower()
                    or q in r.get("because", "").lower()]
        if not rows:
            return ToolResult(True, "nothing matching." if search
                              else "no decisions recorded yet.")
        body = [f"{len(rows)} decision(s):"]
        for r in rows[-20:]:
            body.append(f"  {r.get('on', '?')}  {r.get('what', '')[:90]}")
            body.append(f"      because {r.get('because', '')[:110]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("contact_note",
              "Keep a note on a person -- who they are, how to reach them, what was last "
              "said. Local only; nothing is uploaded.",
              _obj({"name": STR, "detail": STR, "search": STR}), Tier.SAFE)
    def contact_note(name: str = "", detail: str = "",
                     search: str = "") -> ToolResult:
        p = S("contacts.json")
        if name and detail:
            def _add(cur):
                cur = cur or {}
                rec = cur.setdefault(name.strip(), {"notes": []})
                rec["notes"].append({"on": date.today().isoformat(),
                                     "text": detail})
                rec["notes"] = rec["notes"][-20:]
                return cur
            _update(p, _add, {})
            return ToolResult(True, f"noted against {name.strip()}.")
        rows = _load(p, {}) or {}
        if name:
            rec = rows.get(name.strip())
            if not rec:
                near = [k for k in rows if name.strip().lower() in k.lower()]
                return ToolResult(False, f"nothing recorded for {name!r}."
                                  + (f" Close: {', '.join(near)}" if near else ""))
            body = [name.strip()]
            for nt in rec.get("notes", [])[-12:]:
                body.append(f"  {nt.get('on')}  {nt.get('text')[:110]}")
            return ToolResult(True, "\n".join(body))
        if search:
            q = search.lower()
            hits = [k for k, v in rows.items()
                    if q in k.lower() or any(q in n.get("text", "").lower()
                                             for n in v.get("notes", []))]
            return ToolResult(bool(hits), f"{len(hits)} match(es): "
                              + ", ".join(hits[:20]) if hits
                              else f"nothing matches {search!r}.")
        if not rows:
            return ToolResult(True, "no contacts recorded.")
        return ToolResult(True, f"{len(rows)} contact(s): "
                          + ", ".join(sorted(rows)[:40]))

    @reg.tool("reading_list",
              "Keep a list of things to read or watch, mark them done, and see what is "
              "still waiting.",
              _obj({"add": STR, "done": STR, "note": STR, "show": STR}), Tier.SAFE)
    def reading_list(add: str = "", done: str = "", note: str = "",
                     show: str = "") -> ToolResult:
        p = S("reading.json")
        if add:
            _update(p, lambda cur: (cur or []) + [
                {"what": add, "note": note, "added": date.today().isoformat(),
                 "done": False}], [])
            return ToolResult(True, f"added: {add[:80]}")
        if done:
            marked = {"n": 0}

            def _tick(cur):
                for r in (cur or []):
                    if not r.get("done") and done.lower() in r["what"].lower():
                        r["done"] = True
                        r["finished"] = date.today().isoformat()
                        marked["n"] += 1
                return cur or []
            _update(p, _tick, [])
            return ToolResult(bool(marked["n"]),
                              f"marked {marked['n']} item(s) read"
                              if marked["n"] else f"nothing matches {done!r}.")
        rows = _load(p, []) or []
        want_done = show.lower() in ("done", "read", "finished")
        rows = [r for r in rows if bool(r.get("done")) == want_done]
        if not rows:
            return ToolResult(True, "nothing on the list." if not want_done
                              else "nothing finished yet.")
        body = [f"{len(rows)} item(s) {'read' if want_done else 'to read'}:"]
        for r in rows[-30:]:
            body.append(f"  {r['what'][:95]}")
            if r.get("note"):
                body.append(f"      {r['note'][:90]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("inventory",
              "Track what you own or have lent out -- equipment, books, cables.",
              _obj({"item": STR, "where": STR, "lent_to": STR, "remove": BOOL}),
              Tier.SAFE)
    def inventory(item: str = "", where: str = "", lent_to: str = "",
                  remove: bool = False) -> ToolResult:
        p = S("inventory.json")
        if item and remove:
            _update(p, lambda cur: {k: v for k, v in (cur or {}).items()
                                    if k != item.strip()}, {})
            return ToolResult(True, f"removed {item}.")
        if item and (where or lent_to):
            _update(p, lambda cur: {**(cur or {}), item.strip(): {
                "where": where, "lent_to": lent_to,
                "updated": date.today().isoformat()}}, {})
            return ToolResult(True, f"{item}: "
                              + (f"lent to {lent_to}" if lent_to
                                 else f"kept in {where}"))
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "nothing tracked.")
        lent = {k: v for k, v in rows.items() if v.get("lent_to")}
        body = [f"{len(rows)} item(s):"]
        for k, v in sorted(rows.items()):
            if v.get("lent_to"):
                body.append(f"  {k:<24} LENT to {v['lent_to']} "
                            f"since {v.get('updated', '?')}")
            else:
                body.append(f"  {k:<24} {v.get('where', '?')}")
        if lent:
            body.append(f"\n{len(lent)} item(s) are out on loan.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("goal_tracker",
              "Set a goal with a number to reach, record progress, and see whether you "
              "are on pace.",
              _obj({"goal": STR, "target": NUM, "progress": NUM, "by": STR}),
              Tier.SAFE)
    def goal_tracker(goal: str = "", target: float = 0, progress: float = 0,
                     by: str = "") -> ToolResult:
        p = S("goals.json")
        if goal and target:
            from .datapack import _parse_day
            iso = _parse_day(by).isoformat() if by and _parse_day(by) else ""
            _update(p, lambda cur: {**(cur or {}), goal.strip(): {
                "target": float(target), "done": 0.0, "by": iso,
                "started": date.today().isoformat()}}, {})
            return ToolResult(True, f"goal set: {goal} -> {target:g}"
                              + (f" by {iso}" if iso else ""))
        if goal and progress:
            def _add(cur):
                cur = cur or {}
                if goal.strip() in cur:
                    cur[goal.strip()]["done"] = \
                        cur[goal.strip()].get("done", 0) + float(progress)
                return cur
            rows = _update(p, _add, {})
            if goal.strip() not in rows:
                return ToolResult(False, f"no goal called {goal!r}. "
                                         f"Set it with a target first.")
            rec = rows[goal.strip()]
        rows = _load(p, {}) or {}
        if not rows:
            return ToolResult(True, "no goals set.")
        body = []
        for name, rec in rows.items():
            tgt = rec.get("target", 0) or 1
            got = rec.get("done", 0)
            pct = got / tgt * 100
            bar = "#" * int(pct / 5) + "." * (20 - int(pct / 5))
            line = f"  {name[:26]:<26} [{bar[:20]}] {pct:5.1f}%  {got:g}/{tgt:g}"
            if rec.get("by"):
                try:
                    left = (date.fromisoformat(rec["by"]) - date.today()).days
                    start = date.fromisoformat(rec.get("started", rec["by"]))
                    span = max(1, (date.fromisoformat(rec["by"]) - start).days)
                    elapsed = max(0, (date.today() - start).days)
                    pace = elapsed / span * 100
                    line += (f"\n      {left} days left; "
                             + ("ahead of pace" if pct >= pace else
                                f"behind pace (should be ~{pace:.0f}%)"))
                except ValueError:
                    pass
            body.append(line)
        return ToolResult(True, "\n".join(body))

    @reg.tool("weekly_review",
              "Pull together the week: habits kept, tasks done, time logged, money "
              "spent -- from what Jan already recorded.",
              _obj({}), Tier.SAFE)
    def weekly_review() -> ToolResult:
        week = [(date.today() - timedelta(days=i)).isoformat() for i in range(7)]
        body = [f"week to {date.today().isoformat()}:"]
        habits = _load(S("habits.json"), {}) or {}
        if habits:
            body.append("  habits:")
            for name, days in sorted(habits.items()):
                kept = sum(1 for d in week if d in days)
                body.append(f"    {name:<20} {kept}/7"
                            + ("  (perfect)" if kept == 7 else ""))
        todos = _load(S("todo.json"), []) or []
        finished = [t for t in todos
                    if t.get("done") and str(t.get("finished", ""))[:10] in week]
        body.append(f"  tasks finished: {len(finished)}")
        for t in finished[:8]:
            body.append(f"    {t['task'][:80]}")
        still = [t for t in todos if not t.get("done")]
        if still:
            body.append(f"  still open: {len(still)}")
        times = _load(S("time_log.json"), []) or []
        secs = sum(float(t.get("seconds", 0)) for t in times
                   if t.get("on") in week)
        if secs:
            body.append(f"  time logged: {secs / 3600:.1f} hours")
        spend = _load(S("expenses.json"), []) or []
        money = sum(float(e.get("amount", 0)) for e in spend
                    if e.get("on") in week)
        if money:
            body.append(f"  spent: {money:,.2f}")
        if len(body) == 1:
            return ToolResult(True, "nothing recorded this week yet.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("someday_list",
              "Park an idea you are not acting on yet, and bring the list back later.",
              _obj({"idea": STR, "remove": STR}), Tier.SAFE)
    def someday_list(idea: str = "", remove: str = "") -> ToolResult:
        p = S("someday.json")
        if idea:
            _update(p, lambda cur: (cur or []) + [
                {"idea": idea, "on": date.today().isoformat()}], [])
            return ToolResult(True, f"parked: {idea[:90]}")
        if remove:
            gone = {"n": 0}

            def _drop(cur):
                keep = [r for r in (cur or [])
                        if remove.lower() not in r.get("idea", "").lower()]
                gone["n"] = len(cur or []) - len(keep)
                return keep
            _update(p, _drop, [])
            return ToolResult(bool(gone["n"]), f"removed {gone['n']} idea(s)")
        rows = _load(p, []) or []
        if not rows:
            return ToolResult(True, "nothing parked.")
        body = [f"{len(rows)} parked idea(s):"]
        for r in rows[-30:]:
            age = (date.today() - date.fromisoformat(r["on"])).days
            body.append(f"  {r['idea'][:88]}"
                        + (f"   ({age} days old)" if age > 30 else ""))
        return ToolResult(True, "\n".join(body))

    @reg.tool("quick_capture",
              "Write something down fast without deciding where it goes -- it lands in "
              "today's note and can be sorted later.",
              _obj({"text": STR, "show": BOOL}, []), Tier.SAFE)
    def quick_capture(text: str = "", show: bool = False) -> ToolResult:
        p = S("inbox.json")
        if text:
            _update(p, lambda cur: (cur or []) + [
                {"text": text, "at": datetime.now().isoformat(timespec="minutes")}],
                [])
            rows = _load(p, []) or []
            return ToolResult(True, f"captured. ({len(rows)} item(s) waiting "
                                    f"to be sorted)")
        rows = _load(p, []) or []
        if not rows:
            return ToolResult(True, "the inbox is empty.")
        body = [f"{len(rows)} captured item(s):"]
        for r in rows[-30:]:
            body.append(f"  {str(r.get('at', ''))[5:16]}  {r['text'][:95]}")
        body.append("\nClear it with clear_inbox once they are filed.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("clear_inbox", "Empty the quick-capture inbox once it has been sorted.",
              _obj({}), Tier.WRITE)
    def clear_inbox() -> ToolResult:
        p = S("inbox.json")
        n = len(_load(p, []) or [])
        _update(p, lambda cur: [], [])
        return ToolResult(True, f"cleared {n} item(s).")

    @reg.tool("streak_report",
              "Every streak being kept, longest first, with the ones about to break.",
              _obj({}), Tier.SAFE)
    def streak_report() -> ToolResult:
        habits = _load(S("habits.json"), {}) or {}
        if not habits:
            return ToolResult(True, "nothing tracked yet.")
        rows = []
        today = date.today()
        for name, days in habits.items():
            done = set(days)
            streak, d = 0, today
            if today.isoformat() not in done:
                d = today - timedelta(days=1)   # today is not over yet
            while d.isoformat() in done:
                streak += 1
                d -= timedelta(days=1)
            at_risk = today.isoformat() not in done and streak > 0
            rows.append((streak, name, at_risk))
        rows.sort(reverse=True)
        body = ["streaks:"]
        for streak, name, risk in rows:
            body.append(f"  {streak:>4} days  {name}"
                        + ("   <- not done today" if risk else ""))
        risky = [n for _s, n, r in rows if r]
        if risky:
            body.append(f"\nabout to break: {', '.join(risky)}")
        return ToolResult(True, "\n".join(body))
