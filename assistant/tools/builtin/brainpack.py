"""Tools over Jan's own memory, undo, automations, and chaining other tools."""
from __future__ import annotations

import re

from ..registry import Registry, Tier, ToolResult

STR, INT, BOOL = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}


def _obj(props, need=()):
    return {"type": "object", "properties": props, "required": list(need)}


def register_brain(reg: Registry, ctx) -> None:
    a = ctx.assistant

    # -- several tools, one round trip ------------------------------------
    @reg.tool("run_steps",
              "Run several tools one after another in a single call, passing results along. Each step "
              "is {tool, args}. In args, {{1}} is the text step 1 gave, {{last}} the previous one, and "
              "{{1:3}} line 3 of step 1. Stops at the first failure. Use it whenever the whole sequence "
              "is already clear: it saves a round trip per step.",
              _obj({"steps": {"type": "array", "items": {"type": "object", "properties": {
                  "tool": STR, "args": {"type": "object"}}, "required": ["tool"]}},
                  "keep_going": BOOL}, ["steps"]), Tier.SAFE)
    async def run_steps(steps: list, keep_going: bool = False) -> ToolResult:
        if len(steps) > 25:
            return ToolResult(False, "that is more than 25 steps; split it up")
        got: list[str] = []

        def fill(v):
            if isinstance(v, dict):
                return {k: fill(x) for k, x in v.items()}
            if isinstance(v, list):
                return [fill(x) for x in v]
            if not isinstance(v, str):
                return v

            def one(m):
                if m[1] != "last" and not 1 <= int(m[1]) <= len(got):
                    raise ValueError(f"step {m[1]} has not run yet")
                text = got[-1 if m[1] == "last" else int(m[1]) - 1] if got else ""
                if m[2]:
                    ln = text.splitlines()
                    text = ln[int(m[2]) - 1] if 0 < int(m[2]) <= len(ln) else ""
                return text.strip()
            return re.sub(r"\{\{(\d+|last)(?::(\d+))?\}\}", one, v)

        out = []
        for n, s in enumerate(steps, 1):
            name = str((s or {}).get("tool", "")) if isinstance(s, dict) else ""
            if name == "run_steps":
                return ToolResult(False, "steps cannot contain run_steps")
            try:
                res = await reg.call(name, fill(s.get("args") or {}) if name else {})
            except ValueError as e:
                res = ToolResult(False, str(e))
            got.append(res.content)
            out.append(f"{n}. {name}: {'ok' if res.ok else 'FAILED'}\n{res.content[:1500]}")
            if not res.ok and not keep_going:
                rest = len(steps) - n
                return ToolResult(False, "\n".join(out) + (f"\n({rest} later step(s) not run)" if rest else ""))
        return ToolResult(True, "\n".join(out))

    @reg.tool("more_output", "Read the rest of a long tool result that was cut short.",
              _obj({"id": STR, "start": INT}, ["id"]), Tier.SAFE)
    def more_output(id: str, start: int = 0) -> ToolResult:
        text = a.long_results.get(id)
        if text is None:
            return ToolResult(False, "that result is no longer kept; run the tool again")
        part = text[max(0, start):max(0, start) + 7000]
        left = len(text) - max(0, start) - len(part)
        return ToolResult(True, part + (f"\n[{left} characters left: start={start + len(part)}]" if left > 0 else ""))

    # -- memory ----------------------------------------------------------------
    @reg.tool("recall_conversation", "Search everything said in earlier conversations with Jan: what was "
              "talked about, asked or decided before, yesterday or last week.",
              _obj({"about": STR, "limit": INT}, ["about"]), Tier.SAFE)
    def recall_conversation(about: str, limit: int = 6) -> ToolResult:
        got = a.experience.recall(about, max(1, min(limit, 20)), skip_last=1)
        if not got:
            return ToolResult(True, "nothing earlier matches that")
        return ToolResult(True, "\n\n".join(f"{g['when']}\n  asked: {g['asked']}\n  answer: {g['answered'][:400]}"
                                            for g in got))

    @reg.tool("learned_recipes", "List the jobs Jan has learned to do from doing them before.",
              _obj({"about": STR}), Tier.SAFE)
    def learned_recipes(about: str = "") -> ToolResult:
        rows = a.experience.similar(about, 10, 0.2) if about else a.experience.recipes(25)
        return ToolResult(True, "\n".join(
            f"[{r['id']}] {r['ask'][:90]}: {' > '.join(n for n, _ in r['steps'])} (used {r['uses']}x)"
            for r in rows) or "none yet; they are kept when a job takes several tools and works")

    @reg.tool("forget_recipe", "Forget one learned recipe by its number.", _obj({"id": INT}, ["id"]), Tier.WRITE)
    def forget_recipe(id: int) -> ToolResult:
        ok = a.experience.forget_recipe(id)
        return ToolResult(ok, "forgotten" if ok else f"there is no recipe {id}")

    @reg.tool("recipe_to_workflow", "Turn something Jan learned to do into a saved workflow that runs by name.",
              _obj({"id": INT, "name": STR}, ["id", "name"]), Tier.WRITE)
    def recipe_to_workflow(id: int, name: str) -> ToolResult:
        r = next((x for x in a.experience.recipes() if x["id"] == id), None)
        if r is None:
            return ToolResult(False, f"there is no recipe {id}")
        if any(len(v) >= 80 for _n, args in r["steps"] for v in args.values()):
            return ToolResult(False, "that recipe has long inputs that were not kept whole, so it cannot be replayed exactly")
        from ...workflows.store import WorkflowStore
        steps = []
        for n, args in r["steps"]:
            props = (reg.get(n).parameters.get("properties") or {}) if reg.get(n) else {}
            from ...ui.server import _typed
            steps.append({"do": "tool", "tool": n, "args": _typed(reg.get(n), args) if props else args})
        p = WorkflowStore(a).save(name, steps, r["ask"][:120])
        return ToolResult(True, f"saved {name} with {len(steps)} steps -> {p}")

    # -- undo ---------------------------------------------------------------------
    @reg.tool("recent_changes", "List files Jan's tools changed or created lately, which can be undone.",
              _obj({"limit": INT}), Tier.SAFE)
    def recent_changes(limit: int = 15) -> ToolResult:
        import time
        rows = a.undo.list(max(1, min(limit, 50)))
        return ToolResult(True, "\n".join(
            f"{i}. {time.strftime('%d %b %H:%M', time.localtime(r['at']))} {r['tool']} "
            f"{'changed' if r['copy'] else 'created'} {r['path']}" for i, r in enumerate(rows, 1))
            or "no file changes are recorded")

    @reg.tool("undo_change", "Undo a file change a tool made: puts the earlier version back. 1 is the latest; "
              "see recent_changes.", _obj({"number": INT}), Tier.WRITE)
    def undo_change(number: int = 1) -> ToolResult:
        msg = a.undo.undo(number)
        return ToolResult(msg.startswith("put") or "moved to" in msg, msg)

    # -- automations -----------------------------------------------------------------
    from ...automations import ACTIONS, TRIGGERS, validate

    @reg.tool("add_automation",
              "Make something happen by itself when something else does: when a file is downloaded, an app "
              "opens, battery is low, every 30 minutes, the site goes down. when: "
              + "; ".join(f"{k} ({v})" for k, v in TRIGGERS.items()) + ". do: "
              + "; ".join(f"{k} ({v})" for k, v in ACTIONS.items())
              + ". what is the message, feature name, workflow name or request; {it} is replaced by what happened.",
              _obj({"when": {"type": "string", "enum": list(TRIGGERS)}, "value": STR,
                    "do": {"type": "string", "enum": list(ACTIONS)}, "what": STR,
                    "args": {"type": "object"}, "name": STR, "once": BOOL}, ["when", "do", "what"]), Tier.WRITE)
    def add_automation(when: str, do: str, what: str, value: str = "", args: dict | None = None,
                       name: str = "", once: bool = False) -> ToolResult:
        value = str(value)
        bad = validate(when, value, do, what)
        if not bad and do == "feature" and reg.get(what) is None:
            bad = f"there is no feature called {what!r}"
        if not bad and do == "workflow":
            from ...workflows.store import WorkflowStore
            if WorkflowStore(a).load(what) is None:
                bad = f"there is no workflow called {what!r}"
        if bad:
            return ToolResult(False, bad)
        r = a.automations.add(name, when, value, do, what, args, once)
        a.automations.start()
        note = " Anything that needs approval will still ask." if do != "say" else ""
        return ToolResult(True, f"[{r['id']}] {r['name']}: when {when} {value}, {do} {what}.{note}")

    @reg.tool("list_automations", "Show every automation: what triggers it, what it does, how often it ran.",
              _obj({}), Tier.SAFE)
    def list_automations() -> ToolResult:
        return ToolResult(True, "\n".join(
            f"[{r['id']}] {'on ' if r['on'] else 'off'} {r['name']}: {r['when']} {r['value']} -> {r['do']} "
            f"{r['what'][:80]} (ran {r['fired']}x{', last ' + r['last'] if r.get('last') else ''})"
            for r in a.automations.rules()) or "there are no automations yet")

    @reg.tool("switch_automation", "Turn an automation on or off by its number.",
              _obj({"id": INT, "on": BOOL}, ["id", "on"]), Tier.WRITE)
    def switch_automation(id: int, on: bool) -> ToolResult:
        ok = a.automations.change(id, on=bool(on))
        return ToolResult(ok, f"automation {id} is {'on' if on else 'off'}" if ok else f"there is no automation {id}")

    @reg.tool("remove_automation", "Delete an automation by its number.", _obj({"id": INT}, ["id"]), Tier.WRITE)
    def remove_automation(id: int) -> ToolResult:
        ok = a.automations.remove(id)
        return ToolResult(ok, "removed" if ok else f"there is no automation {id}")

    @reg.tool("try_automation", "Run an automation's action now, to see that it works.",
              _obj({"id": INT}, ["id"]), Tier.EXEC)
    async def try_automation(id: int) -> ToolResult:
        r = next((x for x in a.automations.rules() if x["id"] == id), None)
        if r is None:
            return ToolResult(False, f"there is no automation {id}")
        if r["do"] == "ask":
            return ToolResult(False, "that one asks Jan something, and Jan is answering you now; it will run by itself")
        return ToolResult(True, await a.automations.fire(r, "tried by hand"))

    @reg.tool("suggest_next", "What is worth doing now: overdue to-dos, events coming up, low space, open promises.",
              _obj({}), Tier.SAFE)
    def suggest_next() -> ToolResult:
        got = a.suggestions()
        return ToolResult(True, "\n".join(f"- {s['text']}" for s in got) or "nothing needs attention")
