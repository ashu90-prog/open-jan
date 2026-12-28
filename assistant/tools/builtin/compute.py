"""Compute: run real work somewhere, and watch it finish.

A mission like "train a classifier on this data" needs somewhere to run. What
is actually available on this machine, measured rather than assumed:

| Backend          | Free?            | Notes                                   |
|------------------|------------------|-----------------------------------------|
| local GPU        | yes, no quota    | RTX 3050 6 GB — small models, LoRA      |
| local CPU        | yes              | fine for data prep and classical ML     |
| Kaggle           | yes, 30 h/week   | T4 x2 / P100 — the best free GPU        |
| HF Jobs          | **NO, paid**     | t4-small $0.40/h ... a100 $2.50/h       |
| Colab            | yes, but no API  | cannot be automated; not wired up       |

Two rules this module enforces:

1. **Nothing spends money quietly.** `hf_job_run` is registered at the
   DANGEROUS tier, which always asks regardless of settings, and the prompt
   states the hourly rate and the flavour. The mission's running total is
   tracked in `cost_usd`.
2. **Long work returns a watch, not a wait.** A tool here hands back
   `{"watch": <ref>, "watch_kind": ...}` and returns immediately; the mission
   runner polls it. Nothing blocks for six hours.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import time
import uuid
from pathlib import Path

from ...kernel.procs import is_available, resolve
from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

HF_RATES = {  # USD/hour, from `hf jobs hardware`
    "cpu-basic": 0.01, "cpu-upgrade": 0.03, "cpu-performance": 1.90, "cpu-xl": 1.00,
    "t4-small": 0.40, "t4-medium": 0.60, "l4x1": 0.80, "l4x4": 3.80,
    "a10g-small": 1.00, "a10g-large": 1.50, "l40sx1": 1.80,
    "a100-large": 2.50, "h200": 5.00,
}

_local_jobs: dict[str, dict] = {}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


# ---------------------------------------------------------------- helpers
def gpu_info() -> dict:
    exe = shutil.which("nvidia-smi")
    if not exe:
        return {"gpu": None}
    try:
        out = subprocess.run(
            [exe, "--query-gpu=name,memory.total,memory.used,utilization.gpu",
             "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=20).stdout.strip()
    except Exception:
        return {"gpu": None}
    if not out:
        return {"gpu": None}
    name, total, used, util = [p.strip() for p in out.splitlines()[0].split(",")]
    return {"gpu": name, "vram_total_mb": int(total), "vram_used_mb": int(used),
            "util_pct": int(util), "vram_free_mb": int(total) - int(used)}


async def check_external(assistant, kind: str, ref: str) -> tuple[str, str]:
    """(running|done|failed, detail) for a watched external job."""
    if kind == "local":
        job = _local_jobs.get(ref)
        if job is None:
            return "failed", f"local job {ref} is unknown"
        proc: subprocess.Popen = job["proc"]
        if proc.poll() is None:
            return "running", ""
        tail = _tail(job["log"], 40)
        return ("done" if proc.returncode == 0 else "failed"), \
               f"exit {proc.returncode}\n{tail}"

    if kind == "hf_job":
        argv = [resolve("hf"), "jobs", "inspect", ref, "--format", "json"]
        if argv[0] is None:
            return "failed", "hf CLI is gone"
        out = await _run(argv, 60)
        try:
            data = json.loads(out or "{}")
            if isinstance(data, list):
                data = data[0] if data else {}
            status = str(data.get("status", {}).get("stage")
                         or data.get("status") or "").upper()
        except json.JSONDecodeError:
            status = ""
        if status in ("RUNNING", "SCHEDULING", "UPDATING", ""):
            return "running", ""
        logs = await _run([resolve("hf"), "jobs", "logs", ref, "--tail", "40"], 90)
        return ("done" if status == "COMPLETED" else "failed"), f"{status}\n{logs[-1500:]}"

    if kind == "kaggle":
        if not is_available("kaggle"):
            return "failed", "kaggle CLI is not installed"
        out = await _run([resolve("kaggle"), "kernels", "status", ref], 60)
        low = (out or "").lower()
        if "running" in low or "queued" in low:
            return "running", ""
        return ("done" if "complete" in low else "failed"), (out or "")[:800]

    return "done", "nothing to poll"


async def cancel_external(assistant, kind: str, ref: str) -> str:
    if kind == "local":
        job = _local_jobs.get(ref)
        if job:
            try:
                job["proc"].terminate()
            except Exception:
                pass
        return f"stopped local job {ref}"
    if kind == "hf_job" and is_available("hf"):
        await _run([resolve("hf"), "jobs", "cancel", ref], 60)
        return f"cancelled hf job {ref}"
    return f"nothing to cancel for {kind}:{ref}"


async def _run(argv: list[str], timeout: float) -> str:
    argv = [a for a in argv if a]
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
            stdin=asyncio.subprocess.DEVNULL,
            env={**os.environ, "NO_COLOR": "1"})
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return out.decode("utf-8", "replace")
    except Exception as e:
        return f"[command failed: {e}]"


def _tail(path: str, lines: int) -> str:
    try:
        return "\n".join(Path(path).read_text(encoding="utf-8",
                                              errors="replace").splitlines()[-lines:])
    except OSError:
        return ""


# ---------------------------------------------------------------- tools
def register_compute(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    @reg.tool("compute_options",
              "What compute is available for a training or heavy job, and what it costs. "
              "Check this BEFORE planning any training work.", _obj({}), Tier.SAFE)
    def compute_options() -> ToolResult:
        g = gpu_info()
        lines = ["Available compute:"]
        if g.get("gpu"):
            lines.append(f"- local GPU: {g['gpu']}, {g['vram_free_mb']} MB VRAM free of "
                         f"{g['vram_total_mb']} MB, {g['util_pct']}% busy. FREE, no quota. "
                         f"Good for small models and LoRA fine-tunes.")
        else:
            lines.append("- local GPU: none detected")
        lines.append(f"- local CPU: {os.cpu_count()} cores. FREE. Data prep, classical ML.")
        lines.append("- kaggle: " + ("ready (T4 x2 / P100, FREE, 30 GPU-h per week)"
                                     if is_available("kaggle") and
                                     (Path.home() / ".kaggle" / "kaggle.json").exists()
                                     else "NOT set up. `pip install kaggle` then put your "
                                          "API token at ~/.kaggle/kaggle.json. This is the "
                                          "best free GPU option."))
        lines.append("- hf jobs: " + ("available but PAID — "
                                      + ", ".join(f"{k} ${v}/h" for k, v in
                                                  list(HF_RATES.items())[:6])
                                      if is_available("hf") else "hf CLI not installed"))
        lines.append("- colab: free GPU but has no API, so it cannot be automated here.")
        return ToolResult(True, "\n".join(lines), {"gpu": g})

    @reg.tool("gpu_status", "Current local GPU utilisation and free VRAM.", _obj({}), Tier.SAFE)
    def gpu_status() -> ToolResult:
        g = gpu_info()
        if not g.get("gpu"):
            return ToolResult(True, "No NVIDIA GPU detected.")
        return ToolResult(True, f"{g['gpu']}: {g['vram_free_mb']}/{g['vram_total_mb']} MB free, "
                                f"{g['util_pct']}% utilisation", {"gpu": g})

    @reg.tool("find_dataset", "Search Hugging Face for a dataset to train on.",
              _obj({"query": STR, "limit": INT}, ["query"]), Tier.SAFE)
    async def find_dataset(query: str, limit: int = 8) -> ToolResult:
        if not is_available("hf"):
            return ToolResult(False, "hf CLI not installed: curl -LsSf https://hf.co/cli/install.sh | bash")
        out = await _run([resolve("hf"), "datasets", "list", "--search", query,
                          "--sort", "downloads", "--limit", str(min(int(limit), 25))], 90)
        return ToolResult(True, out[:3000] or "no datasets found")

    @reg.tool("find_model", "Search Hugging Face for a base model.",
              _obj({"query": STR, "pipeline_tag": STR, "limit": INT}, ["query"]), Tier.SAFE)
    async def find_model(query: str, pipeline_tag: str = "", limit: int = 8) -> ToolResult:
        if not is_available("hf"):
            return ToolResult(False, "hf CLI not installed")
        argv = [resolve("hf"), "models", "list", "--search", query,
                "--sort", "downloads", "--limit", str(min(int(limit), 25))]
        if pipeline_tag:
            argv += ["--pipeline-tag", pipeline_tag]
        return ToolResult(True, (await _run(argv, 90))[:3000] or "no models found")

    @reg.tool("run_script_local",
              "Run a Python script on THIS machine in the background (free, uses the local "
              "GPU if the script asks for it). Returns immediately with a job reference that "
              "a mission will watch until it finishes.",
              _obj({"script_path": STR, "args": STR, "cwd": STR}, ["script_path"]), Tier.EXEC)
    def run_script_local(script_path: str, args: str = "", cwd: str = "") -> ToolResult:
        p = Path(script_path).expanduser()
        if not p.is_file():
            return ToolResult(False, f"no such script: {p}")
        workdir = Path(cwd).expanduser() if cwd else p.parent
        logs = Path(str(cfg.get("paths.logs"))) / "compute"
        logs.mkdir(parents=True, exist_ok=True)
        ref = uuid.uuid4().hex[:6]
        log_path = logs / f"{ref}-{p.stem}.log"
        py = str(Path(os.sys.executable))
        fh = None
        try:
            fh = open(log_path, "w", encoding="utf-8")
            proc = subprocess.Popen(
                [py, str(p), *([a for a in args.split() if a])],
                cwd=str(workdir), stdout=fh, stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
        except Exception as e:
            if fh is not None:
                fh.close()
            return ToolResult(False, f"could not start: {e}")
        finally:
            # The child has its own copy of the descriptor now. Keeping ours
            # open leaks a handle for every job started, and on Windows holds
            # a lock on the log so it cannot be rotated or removed.
            if fh is not None:
                fh.close()
        _local_jobs[ref] = {"proc": proc, "log": str(log_path), "started": time.time()}
        return ToolResult(True, f"started locally as job {ref} (pid {proc.pid}); "
                                f"log: {log_path}",
                          {"watch": ref, "watch_kind": "local", "log": str(log_path)})

    @reg.tool("local_job_log", "Read the log of a local background compute job.",
              _obj({"ref": STR, "lines": INT}, ["ref"]), Tier.SAFE)
    def local_job_log(ref: str, lines: int = 40) -> ToolResult:
        job = _local_jobs.get(ref)
        if job is None:
            return ToolResult(False, f"no local job {ref}")
        state = "running" if job["proc"].poll() is None else f"exit {job['proc'].returncode}"
        return ToolResult(True, f"[{state}]\n{_tail(job['log'], int(lines))}")

    @reg.tool("hf_job_run",
              "Run a training script on Hugging Face GPU infrastructure. THIS COSTS REAL "
              "MONEY, billed per minute (t4-small $0.40/h, a10g-small $1.00/h, "
              "a100-large $2.50/h). Only use when the owner has agreed to pay, and say the "
              "flavour and estimated cost first. Prefer the free local GPU or Kaggle.",
              _obj({"script_path": STR, "flavor": STR, "timeout": STR, "packages": STR},
                   ["script_path", "flavor"]), Tier.DANGEROUS)
    async def hf_job_run(script_path: str, flavor: str, timeout: str = "1h",
                         packages: str = "") -> ToolResult:
        if not is_available("hf"):
            return ToolResult(False, "hf CLI not installed")
        if flavor not in HF_RATES:
            return ToolResult(False, f"unknown flavor {flavor!r}. Known: "
                                     f"{', '.join(HF_RATES)}")
        p = Path(script_path).expanduser()
        if not p.is_file():
            return ToolResult(False, f"no such script: {p}")
        argv = [resolve("hf"), "jobs", "uv", "run", str(p),
                "--flavor", flavor, "--timeout", timeout, "--detach", "--format", "json"]
        for pkg in [x for x in packages.split() if x]:
            argv += ["--with", pkg]
        out = await _run(argv, 180)
        job_id = ""
        try:
            data = json.loads(out)
            job_id = str(data.get("id") or data.get("job_id") or "")
        except json.JSONDecodeError:
            for tok in out.split():
                if len(tok) >= 12 and tok.isalnum():
                    job_id = tok
                    break
        if not job_id:
            return ToolResult(False, f"could not read a job id back:\n{out[:600]}")
        rate = HF_RATES[flavor]
        return ToolResult(True, f"submitted HF job {job_id} on {flavor} (${rate}/h). "
                                f"It will be watched until it finishes.",
                          {"watch": job_id, "watch_kind": "hf_job",
                           "cost_usd": rate * _hours(timeout)})

    @reg.tool("hf_job_logs", "Read the logs of a Hugging Face job.",
              _obj({"job_id": STR, "lines": INT}, ["job_id"]), Tier.SAFE)
    async def hf_job_logs(job_id: str, lines: int = 50) -> ToolResult:
        if not is_available("hf"):
            return ToolResult(False, "hf CLI not installed")
        out = await _run([resolve("hf"), "jobs", "logs", job_id, "--tail", str(int(lines))], 120)
        return ToolResult(True, out[-4000:] or "(no logs yet)")

    @reg.tool("kaggle_push",
              "Push a notebook/script to Kaggle and run it on their FREE GPU (T4 x2 or P100, "
              "30 GPU-hours a week). Needs the kaggle CLI and an API token.",
              _obj({"folder": STR}, ["folder"]), Tier.EXEC)
    async def kaggle_push(folder: str) -> ToolResult:
        if not is_available("kaggle"):
            return ToolResult(False, "Kaggle is not set up. Run:\n"
                                     "  pip install kaggle\n"
                                     "then download your API token from "
                                     "https://www.kaggle.com/settings and save it as "
                                     "%USERPROFILE%\\.kaggle\\kaggle.json")
        d = Path(folder).expanduser()
        meta = d / "kernel-metadata.json"
        if not meta.exists():
            return ToolResult(False, f"{meta} is missing. A Kaggle kernel folder needs "
                                     "kernel-metadata.json (set enable_gpu: true in it).")
        out = await _run([resolve("kaggle"), "kernels", "push", "-p", str(d)], 180)
        try:
            slug = json.loads(meta.read_text(encoding="utf-8")).get("id", "")
        except Exception:
            slug = ""
        if "error" in out.lower() or not slug:
            return ToolResult(False, out[:800] or "push failed")
        return ToolResult(True, f"pushed to Kaggle as {slug}. Watching until it finishes.\n"
                                f"{out[:400]}",
                          {"watch": slug, "watch_kind": "kaggle"})
    return None


def _hours(timeout: str) -> float:
    t = str(timeout).strip().lower()
    try:
        if t.endswith("h"):
            return float(t[:-1])
        if t.endswith("m"):
            return float(t[:-1]) / 60
        if t.endswith("s"):
            return float(t[:-1]) / 3600
        return float(t) / 3600
    except ValueError:
        return 1.0
