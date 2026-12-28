"""Named workflows: record a sequence once, replay it by name.

A workflow is a list of steps saved as YAML in `workflows/`. Steps are not
limited to mouse and keyboard -- a step can be a tool call, an agent launch, or
a prompt back to the model -- so "my morning setup" can open three apps, check
the servers, and summarise the changelog in one named thing.

    workflows/morning.yaml
      name: morning
      description: Open my working set and report overnight state
      steps:
        - {do: command, command: "open C:/Users/you/Documents"}
        - {do: tool, tool: run_command, args: {command: "git -C . log --oneline -5"}}
        - {do: ask, prompt: "Summarise yesterday's CHANGELOG entries."}
        - {do: agent, agent: claude, prompt: "...", cwd: "..."}

Why YAML on disk rather than rows in the database: a workflow is something the
owner will want to read, hand-edit and diff. The same reasoning as the vault.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

STEP_KINDS = {"command", "tool", "ask", "agent", "wait", "plan"}


@dataclass
class Step:
    do: str
    data: dict[str, Any] = field(default_factory=dict)

    def describe(self) -> str:
        d = self.data
        if self.do == "command":
            return f"command: {d.get('command')}"
        if self.do == "tool":
            return f"tool: {d.get('tool')}({_short(d.get('args'))})"
        if self.do == "ask":
            return f"ask: {str(d.get('prompt',''))[:60]}"
        if self.do == "agent":
            return f"agent {d.get('agent')}: {str(d.get('prompt',''))[:48]}"
        if self.do == "wait":
            return f"wait {d.get('seconds', 1)}s"
        if self.do == "plan":
            return f"desktop plan ({len(d.get('steps') or [])} steps)"
        return self.do


@dataclass
class Workflow:
    name: str
    description: str = ""
    steps: list[Step] = field(default_factory=list)
    path: Path | None = None

    def describe(self) -> str:
        head = f"{self.name} — {self.description or 'no description'}"
        body = "\n".join(f"  {i}. {s.describe()}" for i, s in enumerate(self.steps, 1))
        return f"{head}\n{body}"


def _short(obj: Any, limit: int = 48) -> str:
    s = str(obj or {})
    return s if len(s) <= limit else s[:limit] + "…"


class WorkflowStore:
    def __init__(self, assistant):
        self.a = assistant
        self.dir = Path(str(assistant.cfg.get("paths.workflows",
                                              Path(str(assistant.cfg.get("paths.vault"))).parent
                                              / "workflows")))
        self.dir.mkdir(parents=True, exist_ok=True)

    # -- reading -------------------------------------------------------
    def list_names(self) -> list[str]:
        return sorted(p.stem for p in self.dir.glob("*.yaml"))

    def load(self, name: str) -> Workflow | None:
        if yaml is None:
            return None
        p = self.dir / f"{_slug(name)}.yaml"
        if not p.exists():
            # tolerate being asked for "Morning Setup" when the file is morning-setup
            for cand in self.dir.glob("*.yaml"):
                if cand.stem.lower() == _slug(name).lower():
                    p = cand
                    break
            else:
                return None
        raw = yaml.safe_load(p.read_text(encoding="utf-8")) or {}
        steps = []
        for s in (raw.get("steps") or []):
            if not isinstance(s, dict):
                continue
            kind = str(s.get("do", "")).lower()
            if kind not in STEP_KINDS:
                continue
            steps.append(Step(do=kind, data={k: v for k, v in s.items() if k != "do"}))
        return Workflow(name=str(raw.get("name", p.stem)),
                        description=str(raw.get("description", "")), steps=steps, path=p)

    def catalogue(self) -> list[dict]:
        out = []
        for n in self.list_names():
            wf = self.load(n)
            if wf:
                out.append({"name": wf.name, "file": n, "description": wf.description,
                            "steps": len(wf.steps),
                            "summary": [s.describe() for s in wf.steps]})
        return out

    # -- writing -------------------------------------------------------
    def save(self, name: str, steps: list[dict], description: str = "") -> Path:
        if yaml is None:
            raise RuntimeError("pyyaml is not installed")
        clean: list[dict] = []
        if not steps:
            raise ValueError("a workflow needs at least one step")
        for s in steps:
            if isinstance(s, str):             # plain words: something to ask Jan
                s = {"do": "ask", "prompt": s}
            if not isinstance(s, dict):
                raise ValueError("each step is an object such as {'do': 'tool', 'name': 'weather'}")
            kind = str(s.get("do", "")).lower()
            if kind not in STEP_KINDS:
                raise ValueError(f"unknown step kind {kind!r}; "
                                 f"use one of {', '.join(sorted(STEP_KINDS))}")
            clean.append({"do": kind, **{k: v for k, v in s.items() if k != "do"}})
        p = self.dir / f"{_slug(name)}.yaml"
        p.write_text(yaml.safe_dump(
            {"name": name, "description": description, "steps": clean},
            sort_keys=False, allow_unicode=True), encoding="utf-8")
        return p

    def delete(self, name: str) -> bool:
        p = self.dir / f"{_slug(name)}.yaml"
        if p.exists():
            p.unlink()
            return True
        return False

    # -- running -------------------------------------------------------
    async def run(self, name: str, dry_run: bool = False) -> dict:
        from ..kernel.events import EventType
        wf = self.load(name)
        if wf is None:
            return {"ok": False, "error": f"no workflow {name!r}. "
                                          f"Have: {', '.join(self.list_names()) or 'none'}"}
        if dry_run:
            return {"ok": True, "dry_run": True, "plan": wf.describe()}

        started = time.time()
        results: list[dict] = []
        self.a.bus.emit(EventType.STATUS, text=f"workflow {wf.name}: {len(wf.steps)} steps")

        for i, step in enumerate(wf.steps, 1):
            self.a.bus.emit(EventType.STEP, index=i, of=len(wf.steps),
                            describe=step.describe())
            try:
                out = await self._step(step)
                ok = True
            except Exception as e:
                out, ok = f"{type(e).__name__}: {e}", False
            results.append({"step": i, "describe": step.describe(), "ok": ok,
                            "output": str(out)[:600]})
            if not ok:
                # Stop on failure: later steps usually assume earlier ones worked.
                self.a.bus.emit(EventType.ERROR,
                                text=f"workflow {wf.name} stopped at step {i}: {out}")
                break

        done = all(r["ok"] for r in results) and len(results) == len(wf.steps)
        return {"ok": done, "workflow": wf.name, "seconds": round(time.time() - started, 1),
                "results": results}

    async def _step(self, step: Step) -> str:
        d = step.data
        if step.do == "command":
            res = await self.a.controller.command(str(d.get("command", "")))
            if not res.ok:
                raise RuntimeError(res.text)
            return res.text
        if step.do == "tool":
            res = await self.a.tools.call(str(d.get("tool", "")), dict(d.get("args") or {}))
            if not res.ok:
                raise RuntimeError(res.content)
            return res.content
        if step.do == "ask":
            return await self.a.ask(str(d.get("prompt", "")))
        if step.do == "agent":
            job = await self.a.runner.launch(str(d.get("agent", "")), str(d.get("prompt", "")),
                                             str(d.get("cwd", "")))
            return f"launched job {job.id}"
        if step.do == "wait":
            import asyncio
            await asyncio.sleep(max(0, min(float(d.get("seconds", 1)), 300)))
            return "waited"
        if step.do == "plan":
            res = await self.a.controller.run_plan(list(d.get("steps") or []),
                                                   str(d.get("goal", "workflow plan")))
            if not res.ok:
                raise RuntimeError(res.text)
            return res.text
        raise RuntimeError(f"no handler for step kind {step.do!r}")


def _slug(name: str) -> str:
    import re
    s = re.sub(r"[^A-Za-z0-9 _-]", "", str(name)).strip()
    return re.sub(r"\s+", "-", s).lower()[:60] or "workflow"
