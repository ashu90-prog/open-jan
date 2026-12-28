"""Task-graph planning, after microsoft/JARVIS (HuggingGPT).

The one genuinely reusable idea in that repo. Its planner does not emit a flat
list of steps -- it emits a **dependency graph**, where a task can declare
`dep: [1, 0]` and reference an earlier task's output with a `<GENERATED>-0`
placeholder. That buys three things a linear script cannot:

* **Chaining.** Step 3 consumes what step 1 produced, without the model having
  to hold it in context.
* **Parallelism.** Tasks whose dependencies are satisfied run together. A
  five-step plan with two independent branches finishes in the time of the
  longer branch.
* **Inspection.** JARVIS exposes planning separately from execution (its
  `/tasks` endpoint) so a plan can be read before anything runs. Here
  `plan()` and `execute()` are separate calls for the same reason -- the UI
  shows the graph and asks before touching anything.

What is deliberately NOT taken from JARVIS: the whole expert-model
orchestration (it wants 24 GB of VRAM and 284 GB of disk to run Hugging Face
models locally). Our "experts" are the tools and agent CLIs already on this
machine.

Plan shape the model is asked for:

    [
      {"id": 0, "tool": "vault_search", "args": {"query": "website"},     "dep": []},
      {"id": 1, "tool": "run_command",  "args": {"command": "..."},    "dep": []},
      {"id": 2, "tool": "vault_write",
       "args": {"folder": "Daily", "title": "state",
                "body": "<GENERATED>-0 and <GENERATED>-1"},            "dep": [0, 1]}
    ]
"""

from __future__ import annotations

import asyncio
import json
import re
from dataclasses import dataclass, field
from typing import Any

from ..brain.providers import Message
from ..kernel.events import EventType

GENERATED = re.compile(r"<GENERATED>-(\d+)")
MAX_TASKS = 12
MAX_PARALLEL = 3

PLAN_PROMPT = """Break this goal into the smallest correct set of tool calls.

GOAL: {goal}

Reply with ONLY a JSON array, no prose, no code fence. Each element:
  {{"id": <int from 0>, "tool": "<exact tool name>", "args": {{...}}, "dep": [<ids>]}}

Rules:
- `dep` lists the ids whose output this task needs. Use [] when independent.
- To use an earlier task's output inside a string argument, write
  <GENERATED>-<id>. It is replaced with that task's actual result.
- Independent tasks run in parallel, so do not add dependencies you do not need.
- At most {max_tasks} tasks. Use the fewest that do the job.
- Only these tools exist:
{tools}

If the goal needs no tools, reply with []."""


@dataclass
class Task:
    id: int
    tool: str
    args: dict[str, Any] = field(default_factory=dict)
    dep: list[int] = field(default_factory=list)
    result: str = ""
    status: str = "pending"      # pending | running | done | failed | skipped

    def describe(self) -> str:
        dep = f" ← {self.dep}" if self.dep else ""
        return f"[{self.id}] {self.tool}({_short(self.args)}){dep}"


@dataclass
class Plan:
    goal: str
    tasks: list[Task] = field(default_factory=list)
    error: str = ""

    @property
    def ok(self) -> bool:
        return not self.error and bool(self.tasks)

    def describe(self) -> str:
        if self.error:
            return f"no plan: {self.error}"
        if not self.tasks:
            return "no tools needed"
        lines = [f"Plan for: {self.goal}"]
        for wave_no, wave in enumerate(self.waves(), 1):
            marker = "parallel" if len(wave) > 1 else "then"
            lines.append(f"  wave {wave_no} ({marker}):")
            lines.extend(f"    {t.describe()}" for t in wave)
        return "\n".join(lines)

    def waves(self) -> list[list[Task]]:
        """Group tasks into dependency levels (topological layers).

        On a cycle the remaining tasks are emitted as a final wave so execution
        still terminates, but `has_cycle()` is what callers check first -- a
        cyclic plan is refused before it runs.
        """
        remaining = {t.id: t for t in self.tasks}
        done: set[int] = set()
        out: list[list[Task]] = []
        while remaining:
            ready = [t for t in remaining.values() if all(d in done for d in t.dep)]
            if not ready:
                out.append(list(remaining.values()))
                break
            out.append(ready)
            for t in ready:
                done.add(t.id)
                remaining.pop(t.id, None)
        return out

    def has_cycle(self) -> bool:
        """True when the dependencies cannot be topologically ordered.

        Counting the tasks that come back out of waves() does NOT detect this:
        its fallback emits every remaining task as one final wave, so the
        totals always match. This does a real Kahn pass instead.
        """
        remaining = {t.id: list(t.dep) for t in self.tasks}
        done: set[int] = set()
        while remaining:
            ready = [tid for tid, dep in remaining.items()
                     if all(d in done for d in dep)]
            if not ready:
                return True
            for tid in ready:
                done.add(tid)
                remaining.pop(tid)
        return False


class Planner:
    def __init__(self, assistant):
        self.a = assistant

    # -- planning ------------------------------------------------------
    async def plan(self, goal: str, allow: set[str] | None = None) -> Plan:
        schemas = self.a.tools.schemas(allow)
        listing = "\n".join(
            f"  - {s['function']['name']}("
            f"{', '.join((s['function'].get('parameters') or {}).get('properties', {}))})"
            for s in schemas)
        prompt = PLAN_PROMPT.format(goal=goal, tools=listing, max_tasks=MAX_TASKS)

        text = ""
        try:
            async for ch in self.a.router.stream(
                    [Message(role="system",
                             content="You are a task planner. You reply with JSON only."),
                     Message(role="user", content=prompt)],
                    tools=None, temperature=0.0):
                text += ch.text
        except Exception as e:
            return Plan(goal=goal, error=f"planner call failed: {e}")

        return self._parse(goal, text)

    def _parse(self, goal: str, text: str) -> Plan:
        raw = _extract_json_array(text)
        if raw is None:
            return Plan(goal=goal, error="the planner did not return a JSON array")
        try:
            items = json.loads(raw)
        except json.JSONDecodeError as e:
            return Plan(goal=goal, error=f"plan was not valid JSON: {e}")
        if not isinstance(items, list):
            return Plan(goal=goal, error="plan must be a JSON array")
        if not items:
            return Plan(goal=goal, tasks=[])
        if len(items) > MAX_TASKS:
            return Plan(goal=goal, error=f"plan has {len(items)} tasks; cap is {MAX_TASKS}")

        tasks: list[Task] = []
        seen: set[int] = set()
        for it in items:
            if not isinstance(it, dict):
                return Plan(goal=goal, error="every task must be an object")
            try:
                tid = int(it.get("id"))
            except (TypeError, ValueError):
                return Plan(goal=goal, error="every task needs an integer id")
            if tid in seen:
                return Plan(goal=goal, error=f"duplicate task id {tid}")
            seen.add(tid)
            tool = str(it.get("tool", "")).strip()
            if self.a.tools.get(tool) is None:
                return Plan(goal=goal, error=f"task {tid} names unknown tool {tool!r}")
            args = it.get("args")
            if not isinstance(args, dict):
                args = {}
            dep = it.get("dep") or []
            if not isinstance(dep, list):
                return Plan(goal=goal, error=f"task {tid}: dep must be a list")
            try:
                dep = [int(d) for d in dep]
            except (TypeError, ValueError):
                return Plan(goal=goal, error=f"task {tid}: dep must be integers")
            tasks.append(Task(id=tid, tool=tool, args=args, dep=dep))

        ids = {t.id for t in tasks}
        for t in tasks:
            for d in t.dep:
                if d not in ids:
                    return Plan(goal=goal, error=f"task {t.id} depends on unknown task {d}")
                if d == t.id:
                    return Plan(goal=goal, error=f"task {t.id} depends on itself")
        plan = Plan(goal=goal, tasks=tasks)
        if plan.has_cycle():
            return Plan(goal=goal, error="the plan contains a dependency cycle")
        return plan

    # -- execution -----------------------------------------------------
    async def execute(self, plan: Plan) -> dict:
        if plan.error:
            return {"ok": False, "error": plan.error}
        if not plan.tasks:
            return {"ok": True, "tasks": [], "note": "no tools were needed"}

        self.a.bus.emit(EventType.PLAN, goal=plan.goal, tasks=len(plan.tasks),
                        describe=plan.describe())
        by_id = {t.id: t for t in plan.tasks}

        for wave in plan.waves():
            runnable = []
            for task in wave:
                if any(by_id[d].status != "done" for d in task.dep):
                    task.status = "skipped"
                    task.result = "a dependency failed"
                    continue
                runnable.append(task)

            sem = asyncio.Semaphore(MAX_PARALLEL)

            async def run_one(task: Task) -> None:
                async with sem:
                    task.args = self._substitute(task.args, by_id)
                    task.status = "running"
                    self.a.bus.emit(EventType.STEP, task=task.id, tool=task.tool,
                                    describe=task.describe())
                    res = await self.a.tools.call(task.tool, task.args)
                    task.status = "done" if res.ok else "failed"
                    task.result = res.content

            if runnable:
                await asyncio.gather(*(run_one(t) for t in runnable))

        ok = all(t.status == "done" for t in plan.tasks)
        return {"ok": ok, "goal": plan.goal,
                "tasks": [{"id": t.id, "tool": t.tool, "status": t.status,
                           "result": t.result[:500]} for t in plan.tasks]}

    def _substitute(self, args: dict, by_id: dict[int, Task]) -> dict:
        """Replace <GENERATED>-N with task N's result, recursively."""
        def sub(value: Any) -> Any:
            if isinstance(value, str):
                def repl(m: re.Match) -> str:
                    tid = int(m.group(1))
                    task = by_id.get(tid)
                    return (task.result if task and task.status == "done"
                            else f"[task {tid} produced nothing]")
                return GENERATED.sub(repl, value)
            if isinstance(value, dict):
                return {k: sub(v) for k, v in value.items()}
            if isinstance(value, list):
                return [sub(v) for v in value]
            return value
        return {k: sub(v) for k, v in args.items()}


def _extract_json_array(text: str) -> str | None:
    t = text.strip()
    fence = re.search(r"```(?:json)?\s*\n([\s\S]*?)\n```", t)
    if fence:
        t = fence.group(1).strip()
    start = t.find("[")
    if start == -1:
        return None
    depth, in_str, esc = 0, False, False
    for i in range(start, len(t)):
        c = t[i]
        if in_str:
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            continue
        if c == '"':
            in_str = True
        elif c == "[":
            depth += 1
        elif c == "]":
            depth -= 1
            if depth == 0:
                return t[start:i + 1]
    return None


def _short(obj: Any, limit: int = 52) -> str:
    s = json.dumps(obj, default=str) if obj else ""
    return s if len(s) <= limit else s[:limit] + "…"
