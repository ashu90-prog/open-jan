"""Launch and supervise headless agent CLIs.

Design
------
* **Child processes, never SDKs.** Isolation is the point: an agent that hangs,
  crashes or eats memory is a process we can kill, not a thread inside us.
* **Streaming, bounded.** stdout is read line by line and pushed onto the event
  bus as it arrives, while only the last N lines stay in memory. The full
  transcript goes to a file. A two-hour refactor must not grow our RSS.
* **Jobs outlive the turn.** `launch` returns immediately with a job id. The
  owner can ask "how is job 3 doing", get a summary, and keep chatting. This is
  what makes "go do this while I work" real instead of a blocking spinner.
* **Fully detached option.** `detach=True` starts the agent in a new process
  group so closing the assistant leaves it running.
"""

from __future__ import annotations

import asyncio
import json
import os
import subprocess
import time
import uuid
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:
    yaml = None

TAIL_LINES = 250          # kept resident per job


@dataclass
class AgentSpec:
    name: str
    probe: str
    description: str
    command: list[str]
    stream: str = "text"
    text_keys: list[str] = field(default_factory=list)
    stdin_prompt: bool = False
    timeout: int = 1800
    good_for: list[str] = field(default_factory=list)
    makers: bool = False            # a video: done by the makers of studio/makers.py, one after another

    @property
    def available(self) -> bool:
        from ..kernel.procs import is_available
        return is_available(self.probe) or self.makers and is_available("agy")


@dataclass
class Job:
    id: str
    agent: str
    prompt: str
    cwd: str
    status: str = "starting"        # starting|running|done|failed|killed|timeout
    started: float = field(default_factory=time.time)
    ended: float = 0.0
    exit_code: int | None = None
    pid: int | None = None
    tail: deque[str] = field(default_factory=lambda: deque(maxlen=TAIL_LINES))
    log_path: str = ""
    result: str = ""
    lines: int = 0
    maker: str = ""                 # who is at it now, when several can
    stop: bool = False

    @property
    def elapsed(self) -> float:
        return (self.ended or time.time()) - self.started

    def summary(self) -> str:
        dur = f"{self.elapsed:.0f}s"
        base = f"[{self.id}] {self.agent} · {self.status} · {dur} · {self.lines} lines"
        if self.result:
            base += f"\n  → {self.result[:300]}"
        return base


class AgentRunner:
    def __init__(self, cfg, bus=None):
        self.cfg = cfg
        self.bus = bus
        self.jobs: dict[str, Job] = {}
        self._procs: dict[str, asyncio.subprocess.Process] = {}
        self._tasks: set[asyncio.Task] = set()
        self.specs: dict[str, AgentSpec] = self._load_specs()
        from ..studio.cloud import Cloud
        self.cloud = Cloud(cfg)                  # free computers that help to render

    # -- registry ------------------------------------------------------
    def _load_specs(self) -> dict[str, AgentSpec]:
        from ..kernel.config import CONFIG_DIR
        f = CONFIG_DIR / "agents.yaml"
        if not f.exists() or yaml is None:
            return {}
        raw = yaml.safe_load(f.read_text(encoding="utf-8")) or {}
        out: dict[str, AgentSpec] = {}
        for name, d in (raw.get("agents") or {}).items():
            out[name] = AgentSpec(
                name=name, probe=d.get("probe", name),
                description=d.get("description", ""), command=list(d.get("command") or []),
                stream=d.get("stream", "text"), text_keys=list(d.get("text_keys") or []),
                stdin_prompt=bool(d.get("stdin_prompt")), timeout=int(d.get("timeout", 1800)),
                good_for=list(d.get("good_for") or []))
        return out

    def catalogue(self) -> list[dict]:
        return [{"name": s.name, "available": s.available, "description": s.description,
                 "good_for": s.good_for} for s in self.specs.values()]

    def available_names(self) -> list[str]:
        return [n for n, s in self.specs.items() if s.available]

    # -- launching -----------------------------------------------------
    async def launch(self, agent: str, prompt: str, cwd: str = "",
                     detach: bool = False) -> Job:
        spec = self.specs.get(agent)
        if spec is None:
            raise ValueError(f"unknown agent {agent!r}; known: {', '.join(self.specs)}")
        if not spec.available:
            raise ValueError(
                f"`{agent}` is not installed (looked for `{spec.probe}` on PATH). "
                f"Installed: {', '.join(self.available_names()) or 'none'}")

        workdir = Path(cwd).expanduser() if cwd else Path.home() / "Documents"
        if not workdir.exists():
            raise ValueError(f"working directory does not exist: {workdir}")

        job = Job(id=uuid.uuid4().hex[:6], agent=agent, prompt=prompt, cwd=str(workdir))
        logs = Path(str(self.cfg.get("paths.logs"))) / "jobs"
        logs.mkdir(parents=True, exist_ok=True)
        job.log_path = str(logs / f"{job.id}-{agent}.log")
        self.jobs[job.id] = job

        if spec.makers:
            job.status = "running"
            self._emit("job_started", job_id=job.id, agent=agent, cwd=str(workdir), prompt=prompt[:200], pid=0)
            self._tasks.add(t := asyncio.create_task(self._make(job, prompt), name=f"makers-{job.id}"))
            t.add_done_callback(self._tasks.discard)
            return job

        from ..kernel.procs import launch_argv
        raw = [a.replace("{prompt}", prompt).replace("{cwd}", str(workdir))
               for a in spec.command if not (spec.stdin_prompt and a == "{prompt}")]
        # raw[0] is the command name; resolve it (PATHEXT + .cmd shims).
        argv = launch_argv(raw[0], raw[1:])
        if argv is None:
            job.status = "failed"
            job.result = f"`{raw[0]}` is not on PATH"
            return job

        kwargs: dict[str, Any] = {
            "cwd": str(workdir),
            "limit": 64 * 1024 * 1024,      # an agent that looks at a picture prints it as one line, far over the usual 64 KB
            "stdout": asyncio.subprocess.PIPE,
            "stderr": asyncio.subprocess.STDOUT,
            "stdin": asyncio.subprocess.PIPE if spec.stdin_prompt else asyncio.subprocess.DEVNULL,
            "env": {**os.environ, "NO_COLOR": "1", "FORCE_COLOR": "0", "CI": "1"},
        }
        if detach and os.name == "nt":
            kwargs["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP | 0x08000000       # and no terminal window

        try:
            proc = await asyncio.create_subprocess_exec(*argv, **kwargs)
        except FileNotFoundError:
            job.status = "failed"
            job.result = f"could not execute {argv[0]!r}"
            return job

        job.pid = proc.pid
        job.status = "running"
        self._procs[job.id] = proc
        self._emit("job_started", job_id=job.id, agent=agent, cwd=str(workdir),
                   prompt=prompt[:200], pid=proc.pid)

        if spec.stdin_prompt and proc.stdin:
            try:
                proc.stdin.write(prompt.encode("utf-8"))
                await proc.stdin.drain()
                proc.stdin.close()
            except Exception:
                pass

        asyncio.create_task(self._pump(job, spec, proc))
        return job

    async def _make(self, job: Job, prompt: str) -> None:
        from ..studio.makers import run
        fh = None
        try:
            with open(job.log_path, "w", encoding="utf-8", errors="replace") as fh:
                await run(self, job, prompt, fh)
        except asyncio.CancelledError:
            job.status = "killed"
            raise
        except Exception as e:                     # noqa: BLE001 - whoever waits for the job must hear that it ended
            job.status, job.result = "killed" if job.stop else "failed", f"{type(e).__name__}: {e}"
        finally:
            if job.stop:
                job.status = "killed"
            job.ended = time.time()
            self._procs.pop(job.id, None)
            self._emit("job_finished", job_id=job.id, agent=job.agent, status=job.status, exit_code=job.exit_code, seconds=round(job.elapsed, 1), result=job.result[:600])

    async def _pump(self, job: Job, spec: AgentSpec, proc) -> None:
        fh = None
        try:
            fh = open(job.log_path, "w", encoding="utf-8", errors="replace")
        except OSError:
            pass
        last_text = ""
        try:
            async def read_all():
                nonlocal last_text
                assert proc.stdout is not None
                while True:
                    raw = await proc.stdout.readline()
                    if not raw:
                        break
                    line = raw.decode("utf-8", "replace").rstrip("\r\n")
                    job.lines += 1
                    job.tail.append(line[:4000])
                    if fh:
                        fh.write((line if len(line) < 20000 else line[:2000] + " ...[cut]") + "\n")
                        fh.flush()
                    text = self._extract(line, spec)
                    if text:
                        last_text = text
                        self._emit("job_output", job_id=job.id, agent=job.agent, text=text[:600])

            await asyncio.wait_for(read_all(), timeout=spec.timeout)
            await proc.wait()
            job.exit_code = proc.returncode
            job.status = "done" if proc.returncode == 0 else "failed"
        except asyncio.TimeoutError:
            job.status = "timeout"
            await self._terminate(proc)
        except asyncio.CancelledError:
            job.status = "killed"
            await self._terminate(proc)
            raise
        except Exception as e:
            job.status = "failed"
            job.result = f"{type(e).__name__}: {e}"
            await self._terminate(proc)          # nobody reads it any more: left alone it would hang for ever
        finally:
            job.ended = time.time()
            if fh:
                fh.close()
            self._procs.pop(job.id, None)
            if not job.result:
                job.result = last_text or (job.tail[-1] if job.tail else "")
            self._emit("job_finished", job_id=job.id, agent=job.agent, status=job.status,
                       exit_code=job.exit_code, seconds=round(job.elapsed, 1),
                       result=job.result[:600])

    def _extract(self, line: str, spec: AgentSpec) -> str:
        """Pull human text out of an agent's stdout line."""
        line = line.strip()
        if not line:
            return ""
        if spec.stream != "ndjson" or not line.startswith("{"):
            return line
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            return line
        for key in spec.text_keys or ("text", "result", "content", "message"):
            val = obj.get(key)
            if isinstance(val, str) and val.strip():
                return val.strip()
            if isinstance(val, list):
                parts = [p.get("text", "") for p in val if isinstance(p, dict)]
                joined = " ".join(x for x in parts if x).strip()
                if joined:
                    return joined
        if obj.get("type") in ("assistant", "result", "message"):
            msg = obj.get("message") or {}
            content = msg.get("content") if isinstance(msg, dict) else None
            if isinstance(content, list):
                parts = [c.get("text", "") for c in content if isinstance(c, dict)]
                joined = " ".join(x for x in parts if x).strip()
                if joined:
                    return joined
        return ""

    async def _terminate(self, proc) -> None:
        with_suppress = (ProcessLookupError, OSError)
        kids = []
        try:                                           # what the agent started (a render, a server) ends with it
            import psutil
            kids = psutil.Process(proc.pid).children(recursive=True)
        except Exception:                              # noqa: BLE001 - already gone, or psutil is missing
            pass
        try:
            await self._end_agent(proc, with_suppress)
        finally:
            for k in kids:
                try:
                    k.kill()                           # psutil checks that the number still belongs to the same process
                except Exception:                      # noqa: BLE001
                    pass

    async def _end_agent(self, proc, with_suppress) -> None:
        try:
            proc.terminate()
            await asyncio.wait_for(proc.wait(), timeout=5)
        except asyncio.TimeoutError:
            try:
                proc.kill()
            except with_suppress:
                pass
        except with_suppress:
            pass

    # -- control -------------------------------------------------------
    async def stop(self, job_id: str) -> str:
        proc = self._procs.get(job_id)
        job = self.jobs.get(job_id)
        if job is None:
            return f"no job {job_id}"
        if job.status in ("starting", "running"):
            job.stop = True
        if proc is None and self.specs.get(job.agent) and self.specs[job.agent].makers and job.stop:
            return f"stopping job {job_id}"
        if proc is None:
            return f"job {job_id} is already {job.status}"
        await self._terminate(proc)
        job.status = "killed"
        job.ended = time.time()
        return f"stopped job {job_id} ({job.agent})"

    def status(self, job_id: str = "") -> str:
        if job_id:
            job = self.jobs.get(job_id)
            return job.summary() if job else f"no job {job_id}"
        if not self.jobs:
            return "no agent jobs this session"
        return "\n".join(j.summary() for j in sorted(self.jobs.values(),
                                                     key=lambda j: -j.started))

    def logs(self, job_id: str, lines: int = 40) -> str:
        job = self.jobs.get(job_id)
        if job is None:
            return f"no job {job_id}"
        tail = list(job.tail)[-lines:]
        return "\n".join(tail) or "(no output yet)"

    def running(self) -> list[Job]:
        return [j for j in self.jobs.values() if j.status == "running"]

    def _emit(self, kind: str, **data) -> None:
        if self.bus is None:
            return
        from ..kernel.events import EventType
        mapping = {"job_started": EventType.JOB_STARTED, "job_output": EventType.JOB_OUTPUT,
                   "job_finished": EventType.JOB_FINISHED}
        self.bus.emit(mapping.get(kind, EventType.STATUS), **data)
