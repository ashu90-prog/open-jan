"""Working on code: tests, git, ports, logs, HTTP.

Jan is mostly used while something is being built, so the questions it gets
asked most are "did that break anything", "what is holding port 8787" and
"what does the log say". Each of these is a shell incantation the owner
should not have to remember.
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

from ...desktop.net import client as _client
from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _run(argv: list[str], cwd: str | None = None,
               timeout: float = 120.0) -> tuple[int, str]:
    """Run a command and return (code, combined output)."""
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=cwd, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT)
    except FileNotFoundError:
        return 127, f"{argv[0]} is not installed or not on PATH"
    except Exception as e:
        return 1, str(e)
    try:
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
    except asyncio.TimeoutError:
        proc.kill()
        return 124, f"timed out after {timeout:.0f}s"
    return proc.returncode or 0, (out or b"").decode("utf-8", "replace")


def _repo_root(start: Path) -> Path | None:
    """The git repository a path belongs to, never the home folder itself.

    There is a .git directory in this machine's home folder, left there by
    accident. Without this guard every project resolves to that repository,
    and `git add -A` from a project would stage the entire home directory.
    """
    home = Path.home().resolve()
    for p in [start, *start.parents]:
        try:
            here = p.resolve()
        except OSError:
            continue
        if (p / ".git").exists():
            return None if here == home else p
        if here == home:
            break
    return None


def register_dev(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    HOME = Path.home()

    def _resolve(project: str) -> Path:
        if project:
            p = Path(project)
            if not p.is_absolute():
                p = HOME / "Documents" / project
            return p
        return Path(str(cfg.get("paths.logs"))).parent

    # ---- 15 ------------------------------------------------------------
    @reg.tool("run_tests",
              "Run a project's tests and report what failed, not the whole wall of output. "
              "Finds pytest, npm test or a tests/ script by itself.",
              _obj({"project": STR, "pattern": STR}), Tier.EXEC)
    async def run_tests(project: str = "", pattern: str = "") -> ToolResult:
        root = _resolve(project)
        if not root.is_dir():
            return ToolResult(False, f"no such project: {root}")
        venv_py = root / ".venv" / "Scripts" / "python.exe"
        py = str(venv_py) if venv_py.exists() else "python"

        if (root / "package.json").is_file():
            argv = ["npm", "test", "--silent"]
        elif (root / "tests").is_dir() or list(root.glob("test_*.py")):
            smoke = root / "tests" / "test_smoke.py"
            if smoke.is_file() and not pattern:
                argv = [py, str(smoke)]
            else:
                argv = [py, "-m", "pytest", "-q"] + (["-k", pattern] if pattern else [])
        else:
            return ToolResult(False, f"no tests found under {root}")

        t0 = time.time()
        code, out = await _run(argv, cwd=str(root), timeout=600)
        dt = time.time() - t0
        lines = out.splitlines()
        fails = [l for l in lines
                 if re.search(r"\b(FAIL|FAILED|ERROR|AssertionError|Traceback)\b", l)]
        tail = lines[-12:] if lines else []
        body = [f"$ {' '.join(argv)}   ({dt:.1f}s, exit {code})"]
        if fails:
            body.append(f"\n{len(fails)} failure line(s):")
            body += [f"  {l[:160]}" for l in fails[:15]]
        body.append("\nlast lines:")
        body += [f"  {l[:160]}" for l in tail]
        return ToolResult(code == 0, "\n".join(body))

    # ---- 16 ------------------------------------------------------------
    @reg.tool("git_diff",
              "What has changed in a project but is not committed yet -- a summary by file, "
              "not the raw patch, unless full is asked for.",
              _obj({"project": STR, "full": BOOL}), Tier.SAFE)
    async def git_diff(project: str = "", full: bool = False) -> ToolResult:
        root = _repo_root(_resolve(project))
        if root is None:
            return ToolResult(False, f"{_resolve(project)} is not inside a git repo.")
        if full:
            code, out = await _run(["git", "diff"], cwd=str(root))
            return ToolResult(code == 0, out[:6000] or "no unstaged changes.")
        code, out = await _run(["git", "diff", "--stat"], cwd=str(root))
        code2, staged = await _run(["git", "diff", "--cached", "--stat"], cwd=str(root))
        body = [f"repo: {root}"]
        body.append("unstaged:\n" + (out.strip() or "  (nothing)"))
        body.append("staged:\n" + (staged.strip() or "  (nothing)"))
        return ToolResult(True, "\n".join(body))

    # ---- 17 ------------------------------------------------------------
    @reg.tool("git_commit",
              "Commit what is currently staged, or everything changed, with a message. "
              "Never pushes -- pushing is a separate, deliberate act.",
              _obj({"message": STR, "project": STR, "all": BOOL}, ["message"]), Tier.WRITE)
    async def git_commit(message: str, project: str = "", all: bool = True) -> ToolResult:
        root = _repo_root(_resolve(project))
        if root is None:
            return ToolResult(False, f"{_resolve(project)} is not inside a git repo.")
        if all:
            await _run(["git", "add", "-A"], cwd=str(root))
        code, out = await _run(["git", "commit", "-m", message], cwd=str(root))
        if code != 0:
            return ToolResult(False, out.strip()[:800] or "nothing to commit.")
        _, head = await _run(["git", "log", "-1", "--oneline"], cwd=str(root))
        return ToolResult(True, f"committed in {root.name}: {head.strip()}\n"
                                f"(not pushed)")

    # ---- 18 ------------------------------------------------------------
    @reg.tool("whats_on_port",
              "What is listening on a port, and which program it is. For when a server "
              "will not start because something already has the port.",
              _obj({"port": INT}, ["port"]), Tier.SAFE)
    async def whats_on_port(port: int) -> ToolResult:
        code, out = await _run(["netstat", "-ano", "-p", "TCP"], timeout=30)
        want = f":{int(port)} "
        rows = [l for l in out.splitlines() if want in l and "LISTEN" in l.upper()]
        if not rows:
            return ToolResult(True, f"nothing is listening on port {port}.")
        pids = {l.split()[-1] for l in rows}
        body = [f"port {port} is in use:"]
        for pid in sorted(pids):
            name = "?"
            try:
                _, t = await _run(["tasklist", "/FI", f"PID eq {pid}", "/FO", "CSV",
                                   "/NH"], timeout=20)
                if '"' in t:
                    name = t.split('"')[1]
            except Exception:
                pass
            body.append(f"  pid {pid}: {name}")
        body.append("Stop it with: stop_process, or free the port and retry.")
        return ToolResult(True, "\n".join(body))

    # ---- 19 ------------------------------------------------------------
    @reg.tool("tail_log",
              "The last lines of a log file, with the errors picked out. Takes a path, or "
              "the name of one of Jan's own logs.",
              _obj({"path": STR, "lines": INT, "errors_only": BOOL}), Tier.SAFE)
    def tail_log(path: str = "", lines: int = 40,
                 errors_only: bool = False) -> ToolResult:
        logs = Path(str(cfg.get("paths.logs")))
        target: Path | None = None
        if path:
            p = Path(path)
            target = p if p.is_file() else None
            if target is None:
                hits = sorted(logs.rglob(f"*{path}*"),
                              key=lambda f: f.stat().st_mtime if f.is_file() else 0)
                target = next((h for h in reversed(hits) if h.is_file()), None)
        else:
            cands = [f for f in logs.rglob("*") if f.is_file()
                     and f.suffix in (".log", ".ndjson", ".txt")]
            target = max(cands, key=lambda f: f.stat().st_mtime, default=None)
        if target is None:
            return ToolResult(False, f"no log file found for {path!r} under {logs}")
        try:
            text = target.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            return ToolResult(False, f"cannot read {target}: {e}")
        if errors_only:
            text = [l for l in text
                    if re.search(r"error|exception|traceback|fail|refused", l, re.I)]
        n = max(1, min(int(lines), 400))
        shown = text[-n:]
        age = (time.time() - target.stat().st_mtime) / 60
        return ToolResult(True, f"{target} ({len(text)} matching lines, "
                                f"last written {age:.0f} min ago)\n"
                          + "\n".join(f"  {l[:200]}" for l in shown))

    # ---- 20 ------------------------------------------------------------
    @reg.tool("http_request",
              "Make an HTTP request and show the status, headers and body. For poking at a "
              "local server or an API while building it.",
              _obj({"url": STR, "method": STR, "body": STR, "headers": STR},
                   ["url"]), Tier.SAFE)
    async def http_request(url: str, method: str = "GET", body: str = "",
                           headers: str = "") -> ToolResult:
        import httpx
        hdrs = {}
        if headers:
            try:
                hdrs = json.loads(headers)
            except Exception:
                for pair in headers.split(";"):
                    if ":" in pair:
                        k, v = pair.split(":", 1)
                        hdrs[k.strip()] = v.strip()
        try:
            async with _client(timeout=30.0, follow_redirects=True) as c:
                r = await c.request(method.upper(), url, headers=hdrs,
                                    content=body.encode() if body else None)
        except Exception as e:
            return ToolResult(False, f"{method.upper()} {url} failed: {e}")
        text = r.text
        interesting = {k: v for k, v in r.headers.items()
                       if k.lower() in ("content-type", "location", "server",
                                        "content-length", "retry-after")}
        return ToolResult(r.status_code < 400,
                          f"{method.upper()} {url}\nHTTP {r.status_code} "
                          f"({r.elapsed.total_seconds():.2f}s)\n"
                          + "\n".join(f"  {k}: {v}" for k, v in interesting.items())
                          + f"\n\n{text[:2500]}"
                          + ("\n... (truncated)" if len(text) > 2500 else ""))

    # ---- 21 ------------------------------------------------------------
    @reg.tool("project_tree",
              "The shape of a project: folders, file counts and the largest files. Use it "
              "to get oriented before reading anything.",
              _obj({"project": STR, "depth": INT}), Tier.SAFE)
    def project_tree(project: str = "", depth: int = 2) -> ToolResult:
        root = _resolve(project)
        if not root.is_dir():
            return ToolResult(False, f"no such project: {root}")
        skip = {".git", "node_modules", "__pycache__", ".venv", "dist", "build",
                ".pytest_cache", ".mypy_cache"}
        rows, big = [], []
        maxd = max(1, min(int(depth), 5))
        for dirpath, dirnames, filenames in os.walk(root):
            rel = Path(dirpath).relative_to(root)
            if any(part in skip for part in rel.parts):
                dirnames[:] = []
                continue
            dirnames[:] = [d for d in dirnames if d not in skip]
            level = len(rel.parts)
            if level > maxd:
                dirnames[:] = []
                continue
            if filenames or dirnames:
                rows.append(f"  {'  ' * level}{rel if rel.parts else '.'}/ "
                            f"({len(filenames)} files)")
            for f in filenames:
                try:
                    sz = (Path(dirpath) / f).stat().st_size
                    big.append((sz, str(rel / f)))
                except OSError:
                    pass
        big.sort(reverse=True)
        body = [f"{root}  ({len(big)} files)"]
        body += rows[:60]
        body.append("\nlargest files:")
        body += [f"  {sz // 1024:>7} KB  {name}" for sz, name in big[:10]]
        return ToolResult(True, "\n".join(body))

    # ---- 22 ------------------------------------------------------------
    @reg.tool("stop_process",
              "Stop a running program by name or pid. Asks before it does, because this "
              "can lose unsaved work.",
              _obj({"name": STR, "pid": INT}), Tier.DANGEROUS)
    async def stop_process(name: str = "", pid: int = 0) -> ToolResult:
        if not name and not pid:
            return ToolResult(False, "give a program name or a pid.")
        argv = ["taskkill", "/F"]
        argv += (["/PID", str(int(pid))] if pid else ["/IM", name])
        code, out = await _run(argv, timeout=30)
        return ToolResult(code == 0, out.strip()[:500] or
                          ("stopped" if code == 0 else "could not stop it"))
