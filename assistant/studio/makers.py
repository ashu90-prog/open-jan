"""Who builds a video: Antigravity first, Claude Code when it cannot. The owner may turn the order round.

Both run as one job of the name "claude-video", so everything that watches a video being made works for both.
Neither may do everything: they get a list of commands for making films, and work in the film's folder.
"""
from __future__ import annotations

import asyncio
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path

NAMES = {"antigravity": "Antigravity", "claude": "Claude Code"}
RUN = ["node", "python", "npx hyperframes", "ffmpeg", "ffprobe", "blender", "ls", "dir", "cat", "type", "echo", "cd", "mkdir", "md", "cp", "copy", "mv", "move", "head", "tail", "find", "grep", "sed -n", "wc", "test", "pwd", "sleep", "where",
       "Get-ChildItem", "Get-Content", "Set-Content", "Out-File", "Select-Object", "Select-String", "New-Item", "Copy-Item", "Move-Item", "Rename-Item", "Test-Path", "Set-Location", "Write-Output", "Write-Host", "Start-Sleep",
       "Measure-Object", "ForEach-Object", "Where-Object", "Sort-Object", "Get-Item", "Get-Command", "Join-Path", "Resolve-Path", "Out-Null", "Format-Table", "Get-Date", "Get-Process", "Measure-Command"]
NOT = ["curl", "wget", "Invoke-WebRequest", "Invoke-RestMethod", "git push", "npm publish", "ssh", "scp", "shutdown", "reg", "schtasks", "winget", "pip install", "Start-Process"]
# The limit words count only when the run did not end well: a film may well be about a limit.
LIMIT = re.compile(r"(?i)quota|rate.?limit|usage limit|limit (?:reached|remaining)|resource.?exhausted|too many requests|\b429\b|not (?:signed|logged) in|please (?:log|sign) in|credit")
NONE = re.compile(r"(?im)^\W*(?:VIDEO|PART|STAGE)\W+none\b\W*(.*)$")


def order(cfg) -> list[str]:
    """The makers in the owner's order."""
    want = cfg.get("videos.makers") or ["antigravity", "claude"]
    want = [want] if isinstance(want, str) else list(want)
    return [m for m in want if m in NAMES] or ["antigravity", "claude"]


def rule(words: list[str]) -> str:
    """One pattern for a whole line: every command in it, also after ; | && or a new line, must be on the list.
    Antigravity since 1.6.4 understands only exact commands and patterns; `node *` is not taken any more."""
    one = "(?:" + "|".join(re.escape(w).replace(r"\ ", r"\s+") for w in sorted(words, key=len, reverse=True)) + r")(?:\.exe)?"
    rest = r"""(?:[\s:](?:[^;|&"'\n]|"[^"]*"|'[^']*'|\d?>&\d)*)?"""
    return rf"^\s*(?:&\s*)?{one}{rest}(?:(?:;|\|\|?|&&|\n)\s*(?:(?:&\s*)?{one}{rest})?)*$"


def rules_file(home: Path) -> Path:
    """What Antigravity may run by itself in this job. It is told on the command line and never saved as its setting."""
    f = home / "antigravity-video.json"
    skills = str(Path.home() / ".claude" / "skills")
    home.mkdir(parents=True, exist_ok=True)
    f.write_text(json.dumps({"allowNonWorkspaceAccess": False, "agentMode": "", "permissions": {
        "allow": [f"command(regex:{rule(RUN)})", f"read_file({skills}\\*)"], "deny": [f"command(regex:(?:^|[;|&\\s]){re.escape(c)}(?:\\s|$))" for c in NOT]}}, indent=1), "utf-8")
    return f


def quota(text: str) -> int | None:
    """The smallest share of Antigravity's own limits that is left, in percent."""
    left = [int(n) for n in re.findall(r"Remaining\s+(\d+)%", text)]
    return min(left) if left else None


def antigravity_left() -> int | None:
    try:
        got = subprocess.run(["agy", "usage"], capture_output=True, text=True, timeout=40, stdin=subprocess.DEVNULL, creationflags=0x08000000 | 0x4000 if os.name == "nt" else 0)      # no window, and the owner's own work goes first
        return quota(got.stdout)
    except (OSError, subprocess.SubprocessError):
        return None


def argv(maker: str, prompt: str, rules: Path, model: str = "", again: str = "") -> list[str]:
    if maker == "antigravity":
        # The brief is long: it lies in the folder, and the command line only points at it.
        return ["agy", "-p", prompt, "--output-format", "stream-json", "--mode", "accept-edits", "--settings", str(rules), *(["--model", model] if model else []), *(["--conversation", again] if again else [])]
    from ..tools.builtin.videopack import TOOLS
    return ["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", "--permission-mode", "acceptEdits", "--allowedTools", ",".join(TOOLS)]


def read(line: str) -> dict:
    """One line of Antigravity's report: {talk} to go on with, {text}, {refused}, {status}."""
    try:
        d = json.loads(line)
    except ValueError:
        return {}
    if not isinstance(d, dict) or "event" not in d:
        return {}
    out = {"talk": d.get("conversation_id", "")}
    r = d.get("result")
    if isinstance(r, dict):
        out.update(talk=r.get("conversation_id", ""), text=str(r.get("response") or "").strip(), status=r.get("status", ""), refused=[a for a in r.get("denied_actions") or []], end=True)
        if r.get("error"):
            out["text"] = (out["text"] + " " + str(r["error"])).strip()
    s = d.get("step_update")
    if isinstance(s, dict):
        info = s.get("tool_info") or {}
        if s.get("state") == "ERROR":
            out["wrong"] = f"{(info.get('parameters') or {}).get('CommandLine', info.get('name', ''))}: {str((info.get('error') or {}).get('message', ''))}"[:300]
    return out


def good(code: int | None, said: str) -> bool:
    return code == 0 and bool(said.strip()) and not NONE.search(said)


async def think(cfg, prompt: str, seconds: float = 170, who: list[str] | None = None) -> str:
    """A plain answer from the makers' own strong models, without tools. '' when none answers. The director asks Claude this way."""
    import tempfile
    from ..kernel.procs import is_available, launch_argv
    for maker in who or order(cfg):
        exe = "agy" if maker == "antigravity" else "claude"
        if not is_available(exe):
            continue
        with tempfile.TemporaryDirectory(prefix="jan-think-", ignore_cleanup_errors=True) as d:
            if maker == "antigravity":
                rules = Path(d) / "rules.json"
                rules.write_text(json.dumps({"allowNonWorkspaceAccess": False, "permissions": {"allow": [], "deny": ["command(*)"]}}), "utf-8")
                args = ["-p", prompt + "\n\nAnswer straight away, use no tools and write no files.", "--output-format", "stream-json", "--settings", str(rules)]
            else:
                args = ["-p", prompt + "\n\nAnswer straight away, use no tools.", "--output-format", "json", "--tools", ""]
            proc = None
            try:
                proc = await asyncio.create_subprocess_exec(*launch_argv(exe, args), cwd=d, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL, stdin=asyncio.subprocess.DEVNULL, limit=64 * 1024 * 1024,
                                                            env={**os.environ, "NO_COLOR": "1"}, creationflags=0x08000000 | 0x4000 if os.name == "nt" else 0)
                raw = (await asyncio.wait_for(proc.communicate(), seconds))[0].decode("utf-8", "replace")
                if proc.returncode:
                    continue
                said = next((g["text"] for g in map(read, reversed(raw.splitlines())) if g.get("end") and g.get("text")), "") if maker == "antigravity" else str(json.loads(raw).get("result") or "")
                if said.strip():
                    return said.strip()
            except (TimeoutError, ValueError, OSError):
                continue
            finally:
                if proc is not None and proc.returncode is None:
                    proc.kill()
                    await proc.wait()
    return ""


async def run(runner, job, prompt: str, fh) -> None:
    """Let the makers try, one after another, until one ends well. Fills in the job."""
    from ..kernel.procs import is_available, launch_argv
    cfg = runner.cfg
    home = Path(str(cfg.get("paths.logs"))).parent / "state"
    rules, brief, why = rules_file(home), Path(job.cwd) / "BRIEF.md", []
    cloud, home_ = runner.cloud, Path(job.cwd)
    if (wish := home_ / "wish.json").is_file() and not (home_ / "PLAN.md").is_file():      # an ordinary film: Jan directs it now, before anybody builds
        from . import director
        runner._emit("job_output", job_id=job.id, agent=job.agent, text="Jan is planning the film")
        w = json.loads(wish.read_text("utf-8"))
        await director.plan(cfg, home_, w["what"], w["seconds"], w["shape"], w.get("style", ""), share=.75 if cloud.helpers() else 0)
        if job.stop:
            return
        prompt += director.BUILD.format(where="this folder")
    prompt += cloud.brief()
    brief.write_text(prompt, "utf-8")
    short = "Read BRIEF.md in this folder and do everything it says, from the first to the last step, without asking. It ends with the exact last line you must answer with."
    model, said, code = str(cfg.get("videos.antigravity_model") or ""), "", None

    async def once(args: list[str], seconds: float) -> tuple[int | None, str, dict]:
        full = launch_argv(args[0], args[1:])
        env = {**os.environ, "NO_COLOR": "1", "FORCE_COLOR": "0", "CI": "1"}
        proc = await asyncio.create_subprocess_exec(*full, cwd=job.cwd, limit=64 * 1024 * 1024, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT, stdin=asyncio.subprocess.DEVNULL, env=env,
                                                    creationflags=0x08000000 | 0x4000 if os.name == "nt" else 0)      # no window, and the owner's own work goes first
        job.pid, runner._procs[job.id] = proc.pid, proc
        last, saw = "", {}

        async def lines():
            nonlocal last
            while raw := await proc.stdout.readline():
                line = raw.decode("utf-8", "replace").rstrip("\r\n")
                job.lines += 1
                job.tail.append(line[:4000])
                if fh:
                    fh.write((line if len(line) < 20000 else line[:2000] + " ...[cut]") + "\n")
                    fh.flush()
                if args[0] == "agy":
                    got = read(line)
                    saw.update({k: v for k, v in got.items() if v})
                    text = got.get("text", "") if got else ("" if line.startswith("{") else line)
                else:
                    text = runner._extract(line, runner.specs["claude-video"])
                if text:
                    last = text
                    runner._emit("job_output", job_id=job.id, agent=job.agent, text=text[:600])
        try:
            await asyncio.wait_for(lines(), seconds)
            await proc.wait()
        except BaseException:
            await runner._terminate(proc)
            raise
        return proc.returncode, last, saw

    end = time.time() + runner.specs["claude-video"].timeout
    shutil.rmtree(Path(job.cwd) / "cloud", ignore_errors=True)          # leftovers of an earlier try would be taken for new
    helper = asyncio.create_task(cloud.serve(Path(job.cwd))) if cloud.helpers() else None
    try:
        for maker in order(cfg):
            if job.stop:
                break
            if not is_available("agy" if maker == "antigravity" else "claude"):
                why.append(f"{NAMES[maker]} is not installed")
                continue
            if maker == "antigravity":
                left = await asyncio.to_thread(antigravity_left)
                if left is not None and left < 5:
                    why.append(f"Antigravity has {left}% of its free use left")
                    continue
            job.maker = NAMES[maker]
            note = "" if not why else f"\n\nAnother program worked on this before you and stopped ({why[-1][:200]}). Look at what lies in this folder and use what is good."
            if note:
                brief.write_text(prompt + note, "utf-8")
            code, said, saw = await once(argv(maker, short, rules, model), end - time.time())
            tries = 0
            # One command it may not run ends its whole turn, without a word. Tell it, and it goes on where it was.
            while maker == "antigravity" and not job.stop and tries < 8 and saw.get("refused") and not NONE.search(said) and not re.search(r"(?m)^\W*(?:VIDEO|PART|STAGE):", said) and saw.get("talk"):
                tries += 1
                code, said, saw = await once(argv(maker, f"That command is not allowed here ({saw.get('wrong', 'not on the list')}). Nobody can approve it. Do the same with python, node, ffmpeg or plain file commands, "
                                                  "one command at a time, and go on with BRIEF.md to its end.", rules, model, saw["talk"]), end - time.time())
            if job.stop:
                break
            if good(code, said):
                job.status, job.exit_code, job.result = "done", 0, said
                return
            m = NONE.search(said)
            why.append(f"{NAMES[maker]}: " + (m[1].strip() if m and m[1].strip() else said.strip()[:300] or f"ended without a word (code {code})"))
            runner._emit("job_output", job_id=job.id, agent=job.agent, text=why[-1][:300])
        job.status, job.exit_code = ("killed" if job.stop else "failed"), code
        job.result = said if NONE.search(said) else (" / ".join(why)[:900] or "nobody could make it")
    except asyncio.TimeoutError:
        job.status, job.result = "timeout", job.result or "it took too long"
    finally:
        if helper is not None:                                          # also lets the free computers go
            helper.cancel()
            await asyncio.gather(helper, return_exceptions=True)
