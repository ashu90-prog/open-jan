"""Tools for missions and workflows -- the assistant's own long-horizon memory
of what it is doing."""

from __future__ import annotations

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_missions(reg: Registry, ctx) -> None:

    @reg.tool("start_mission",
              "Start a long-running background mission for a goal that cannot finish in this "
              "turn (training a model, migrating a repo, watching something for hours, "
              "researching and writing up). It plans itself, runs, waits on external jobs, "
              "survives a restart, and reports when done. Give a complete, self-contained "
              "goal. Returns a mission id immediately.",
              _obj({"goal": STR, "deadline_hours": NUM}, ["goal"]), Tier.EXEC)
    async def start_mission(goal: str, deadline_hours: float = 12.0) -> ToolResult:
        if ctx.missions is None:
            return ToolResult(False, "the mission runner is not available in this mode")
        m = await ctx.missions.launch(goal, float(deadline_hours))
        return ToolResult(True, f"Mission [{m.id}] accepted: {goal[:120]}\n"
                                f"It runs in the background; I'll report when it finishes.",
                          {"mission_id": m.id})

    @reg.tool("deep_research",
              "Research a question or problem in the background for as long as it needs, until there is a real, checked answer or solution: searches the web, papers, code and forums, "
              "reads pages and PDFs, reasons, calculates, doubts its own answer and goes on. For anything one search does not settle, or when asked to research, investigate, find a solution "
              "or not to stop until it is found, also for new ideas, products and strategies. If they are not content with the LAST research or want it longer, deeper or better, use research_control with what=add instead: it goes on with what is known. Give the whole question with all limits and what was said about it before; minutes only if they set a time limit. The report comes into the chat by itself.",
              _obj({"question": STR, "minutes": NUM}, ["question"]), Tier.SAFE)          # reads only; its report goes into Jan's own notes
    async def deep_research(question: str, minutes: float = 0) -> ToolResult:
        if ctx.missions is None:
            return ToolResult(False, "research needs Jan to stay running; it is not available in this mode")
        if len(question.split()) < 2:
            return ToolResult(False, "say what should be researched")
        same = next((m for m in ctx.missions.list(active_only=True) if m.goal.strip().lower() == question.strip().lower()), None)
        if same:
            return ToolResult(True, f"That research is already running: {same.phase}.")
        m = await ctx.missions.research.launch(question, max(0, float(minutes or 0)))
        return ToolResult(True, f"Research [{m.id}] has started and goes on by itself until it has a real answer. Nothing is found yet, so claim no result. The report comes into the chat.", {"mission_id": m.id})

    @reg.tool("research_control", "Steer a research that runs, or take up one that has ended. what: add (note = a hint, a limit or a further question; an ended one goes on with it, digs deeper and does not give the same answer again), "
              "finish (end now with what is known), stop (throw it away), status (how far it is and what it thinks). id is only needed when several run.",
              _obj({"what": {"type": "string", "enum": ["add", "finish", "stop", "status"]}, "note": STR, "id": STR}, ["what"]), Tier.SAFE)
    async def research_control(what: str, note: str = "", id: str = "") -> ToolResult:
        m = ctx.missions.research.which(id) if ctx.missions is not None else None
        if m is None:
            return ToolResult(False, "there is no research")
        if what == "stop":
            await ctx.missions.cancel(m.id)
            return ToolResult(True, f"Stopped the research: {m.goal[:100]}")
        if what == "status":
            return ToolResult(True, "\n".join([m.summary(), *(f"- {e['text']}" for e in m.log[-4:]), *([m.report[:3000]] if m.report else [])]))
        if what == "add" and not note.strip():
            return ToolResult(False, "say what to add")
        return ToolResult(True, ctx.missions.research.tell(m, note.strip(), what == "finish"))

    @reg.tool("mission_status", "Check background missions. Omit the id for all of them.",
              _obj({"mission_id": STR}), Tier.SAFE)
    def mission_status(mission_id: str = "") -> ToolResult:
        if ctx.missions is None:
            return ToolResult(False, "no mission runner")
        if mission_id:
            m = ctx.missions.get(mission_id)
            if m is None:
                return ToolResult(False, f"no mission {mission_id}")
            body = m.summary()
            if m.report:
                body += f"\n\nReport:\n{m.report[:1200]}"
            return ToolResult(True, body)
        ms = ctx.missions.list()
        if not ms:
            return ToolResult(True, "no missions yet")
        return ToolResult(True, "\n".join(m.summary() for m in ms[:12]))

    @reg.tool("mission_log", "Read a mission's step-by-step log.",
              _obj({"mission_id": STR, "lines": INT}, ["mission_id"]), Tier.SAFE)
    def mission_log(mission_id: str, lines: int = 25) -> ToolResult:
        if ctx.missions is None:
            return ToolResult(False, "no mission runner")
        m = ctx.missions.get(mission_id)
        if m is None:
            return ToolResult(False, f"no mission {mission_id}")
        import time as _t
        rows = [f"{_t.strftime('%H:%M', _t.localtime(e['t']))}  {e['text']}"
                for e in m.log[-int(lines):]]
        return ToolResult(True, "\n".join(rows) or "(nothing logged yet)")

    @reg.tool("cancel_mission", "Stop a running mission and cancel its external jobs.",
              _obj({"mission_id": STR}, ["mission_id"]), Tier.EXEC)
    async def cancel_mission(mission_id: str) -> ToolResult:
        if ctx.missions is None:
            return ToolResult(False, "no mission runner")
        return ToolResult(True, await ctx.missions.cancel(mission_id))

    # ---------------- workflows -------------------------------------
    @reg.tool("list_workflows", "List saved workflows (named, replayable sequences).",
              _obj({}), Tier.SAFE)
    def list_workflows() -> ToolResult:
        from ...workflows.store import WorkflowStore
        rows = WorkflowStore(ctx.assistant).catalogue()
        if not rows:
            return ToolResult(True, "no workflows saved yet")
        return ToolResult(True, "\n".join(
            f"- {r['name']} ({r['steps']} steps) — {r['description'] or 'no description'}"
            for r in rows))

    @reg.tool("run_workflow", "Run a saved workflow by name.",
              _obj({"name": STR, "dry_run": BOOL}, ["name"]), Tier.EXEC)
    async def run_workflow(name: str, dry_run: bool = False) -> ToolResult:
        from ...workflows.store import WorkflowStore
        res = await WorkflowStore(ctx.assistant).run(name, dry_run=bool(dry_run))
        if not res.get("ok"):
            return ToolResult(False, res.get("error") or _fmt(res))
        return ToolResult(True, res.get("plan") or _fmt(res))

    @reg.tool("save_workflow",
              "Save a reusable workflow. Steps are objects with a `do` of: command "
              "(an instant desktop command), tool (tool + args), ask (a prompt), "
              "agent (agent + prompt + cwd), plan (desktop steps), or wait (seconds).",
              _obj({"name": STR, "description": STR,
                    "steps": {"type": "array", "items": {"type": "object"}}},
                   ["name", "steps"]), Tier.WRITE)
    def save_workflow(name: str, steps: list, description: str = "") -> ToolResult:
        from ...workflows.store import WorkflowStore
        try:
            p = WorkflowStore(ctx.assistant).save(name, list(steps), description)
        except (ValueError, RuntimeError) as e:
            return ToolResult(False, str(e))
        return ToolResult(True, f"saved workflow '{name}' -> {p.name} ({len(steps)} steps)")

    # ---------------- planning (inspectable, JARVIS-style) -----------
    @reg.tool("make_plan",
              "Decompose a goal into a dependency graph of tool calls WITHOUT running it, so "
              "it can be checked first. Independent tasks are marked as parallel.",
              _obj({"goal": STR}, ["goal"]), Tier.SAFE)
    async def make_plan(goal: str) -> ToolResult:
        from ...workflows.planner import Planner
        plan = await Planner(ctx.assistant).plan(goal)
        if plan.error:
            return ToolResult(False, plan.error)
        return ToolResult(True, plan.describe())


def _fmt(res: dict) -> str:
    head = (f"workflow {res.get('workflow')}: "
            f"{'ok' if res.get('ok') else 'stopped'} in {res.get('seconds')}s")
    rows = [f"  {r['step']}. {r['describe']} -> "
            f"{'ok' if r['ok'] else 'FAILED'} {r['output'][:160]}"
            for r in res.get("results", [])]
    return head + "\n" + "\n".join(rows)
