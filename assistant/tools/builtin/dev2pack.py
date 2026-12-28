"""More development work: git history, environments, running things."""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import sys
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _run(argv, cwd=None, timeout=120.0, stdin=None):
    try:
        proc = await asyncio.create_subprocess_exec(
            *argv, cwd=cwd, stdin=asyncio.subprocess.PIPE if stdin else None,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(
            proc.communicate(stdin.encode() if stdin else None), timeout=timeout)
        return proc.returncode or 0, (out or b"").decode("utf-8", "replace")
    except FileNotFoundError:
        return 127, f"{argv[0]} is not installed or not on PATH"
    except asyncio.TimeoutError:
        return 124, f"timed out after {timeout:.0f}s"
    except Exception as e:
        return 1, str(e)


def register_dev2(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    HOME = Path.home()

    def _proj(project: str) -> Path:
        if project:
            p = Path(project)
            return p if p.is_absolute() else HOME / "Documents" / project
        return Path(str(cfg.get("paths.logs"))).parent

    def _repo(start: Path):
        # Stop at the home folder. A .git directory left there by accident is common, and walking
        # into it would make every project look like part of one enormous
        # repository. `git add -A` there would stage the whole home directory.
        home = Path.home().resolve()
        for p in [start, *start.parents]:
            try:
                here = p.resolve()
            except OSError:
                continue
            if (p / ".git").exists():
                if here == home:
                    return None
                return p
            if here == home:
                break
        return None

    @reg.tool("git_log",
              "Recent commits in a project, one line each -- what has been happening.",
              _obj({"project": STR, "count": INT, "author": STR}), Tier.SAFE)
    async def git_log(project: str = "", count: int = 15,
                      author: str = "") -> ToolResult:
        root = _repo(_proj(project))
        if root is None:
            return ToolResult(False, f"{_proj(project)} is not inside a git repo.")
        argv = ["git", "log", f"-{max(1, min(int(count), 100))}",
                "--pretty=format:%h  %ad  %an  %s", "--date=short"]
        if author:
            argv += ["--author", author]
        code, out = await _run(argv, cwd=str(root))
        if code != 0:
            return ToolResult(False, out[:400] or "no commits yet.")
        return ToolResult(True, f"{root.name}:\n"
                          + "\n".join(f"  {l}" for l in out.splitlines()))

    @reg.tool("git_branches",
              "Branches in a project, which one is checked out, and how far each has "
              "drifted from the main one.",
              _obj({"project": STR}), Tier.SAFE)
    async def git_branches(project: str = "") -> ToolResult:
        root = _repo(_proj(project))
        if root is None:
            return ToolResult(False, f"{_proj(project)} is not inside a git repo.")
        code, out = await _run(["git", "branch", "-vv", "--all"], cwd=str(root))
        if code != 0:
            return ToolResult(False, out[:300])
        lines = [l.rstrip() for l in out.splitlines() if l.strip()]
        current = next((l[2:].split()[0] for l in lines if l.startswith("*")), "?")
        return ToolResult(True, f"{root.name}, on {current}:\n"
                          + "\n".join(f"  {l}" for l in lines[:30]))

    @reg.tool("git_undo_help",
              "What to type to undo the last git action safely -- shown, never run, "
              "because undoing the wrong thing loses work.",
              _obj({"what": STR, "project": STR}, ["what"]), Tier.SAFE)
    async def git_undo_help(what: str, project: str = "") -> ToolResult:
        root = _repo(_proj(project))
        where = f" (run in {root})" if root else ""
        w = what.strip().lower()
        advice = {
            "commit": ("git reset --soft HEAD~1",
                       "undoes the commit but keeps every change staged."),
            "add": ("git restore --staged <file>",
                    "unstages a file, leaving the file itself alone."),
            "change": ("git restore <file>",
                       "throws away edits to a file. THIS CANNOT BE UNDONE."),
            "merge": ("git merge --abort",
                      "backs out a merge that is still in progress."),
            "rebase": ("git rebase --abort", "backs out a rebase in progress."),
            "push": ("git revert <commit>",
                     "makes a new commit undoing an old one -- safe on a shared "
                     "branch, unlike force-pushing."),
            "branch": ("git reflog, then git checkout -b <name> <sha>",
                       "reflog lists where HEAD has been, so a deleted branch "
                       "can be recreated from its last commit."),
            "stash": ("git stash pop", "puts the most recent stash back."),
        }
        hit = next((v for k, v in advice.items() if k in w), None)
        if hit is None:
            return ToolResult(False, f"no advice for undoing {what!r}. "
                              f"Try: {', '.join(sorted(advice))}.")
        cmd, why = hit
        return ToolResult(True, f"to undo a {w}{where}:\n\n  {cmd}\n\n{why}\n\n"
                                f"Nothing has been run. Check the command "
                                f"before using it.")

    @reg.tool("venv_info",
              "Which Python a project uses, whether its virtual environment exists, and "
              "what it is missing.",
              _obj({"project": STR}), Tier.SAFE)
    async def venv_info(project: str = "") -> ToolResult:
        root = _proj(project)
        if not root.is_dir():
            return ToolResult(False, f"no such project: {root}")
        venv = root / ".venv"
        py = venv / "Scripts" / "python.exe"
        body = [f"{root}"]
        if py.exists():
            code, ver = await _run([str(py), "--version"], timeout=40)
            body.append(f"  .venv: {ver.strip() or 'present'}")
        else:
            body.append("  .venv: none -- the project has no environment of its own")
        req = next((root / n for n in ("requirements.txt", "pyproject.toml")
                    if (root / n).is_file()), None)
        if req:
            body.append(f"  declares dependencies in {req.name}")
            if py.exists() and req.name == "requirements.txt":
                wanted = [l.split("==")[0].split(">=")[0].strip()
                          for l in req.read_text(encoding="utf-8",
                                                 errors="replace").splitlines()
                          if l.strip() and not l.startswith("#")]
                code, out = await _run([str(py), "-m", "pip", "list",
                                        "--format=json"], timeout=90)
                if code == 0:
                    try:
                        have = {d["name"].lower() for d in json.loads(out)}
                        missing = [w for w in wanted if w.lower() not in have]
                        body.append(f"  {len(wanted)} declared, "
                                    f"{len(missing)} missing")
                        if missing:
                            body.append(f"  missing: {', '.join(missing[:12])}")
                    except Exception:
                        pass
        else:
            body.append("  no requirements.txt or pyproject.toml")
        return ToolResult(True, "\n".join(body))

    @reg.tool("outdated_packages",
              "Which Python packages in a project have newer versions.",
              _obj({"project": STR}), Tier.SAFE)
    async def outdated_packages(project: str = "") -> ToolResult:
        root = _proj(project)
        py = root / ".venv" / "Scripts" / "python.exe"
        exe = str(py) if py.exists() else sys.executable
        code, out = await _run([exe, "-m", "pip", "list", "--outdated",
                                "--format=json"], timeout=180)
        if code != 0:
            return ToolResult(False, f"pip could not check: {out[:250]}")
        try:
            rows = json.loads(out or "[]")
        except Exception:
            return ToolResult(True, "everything is up to date.")
        if not rows:
            return ToolResult(True, "everything is up to date.")
        body = [f"{len(rows)} package(s) have newer versions:"]
        for r in rows[:40]:
            body.append(f"  {r.get('name', ''):<28} {r.get('version', '')} "
                        f"-> {r.get('latest_version', '')}")
        body.append("\nNothing was upgraded -- an upgrade can break a project.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("open_in_editor",
              "Open a file or folder in VS Code, or whichever editor is installed.",
              _obj({"path": STR, "line": INT}, ["path"]), Tier.INSTANT)
    async def open_in_editor(path: str, line: int = 0) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return ToolResult(False, f"no such file: {p}")
        for exe, arg in (("code", "-g"), ("cursor", "-g"), ("subl", ""),
                         ("notepad++", "-n")):
            found = shutil.which(exe)
            if not found:
                continue
            target = f"{p}:{int(line)}" if line and arg == "-g" else str(p)
            argv = [found] + ([arg] if arg and line else []) + [target]
            try:
                await asyncio.create_subprocess_exec(*argv)
                return ToolResult(True, f"opened {p.name} in {exe}"
                                  + (f" at line {line}" if line else ""))
            except Exception:
                continue
        try:
            os.startfile(str(p))
            return ToolResult(True, f"opened {p.name} in the default program "
                                    f"(no code editor found on PATH)")
        except Exception as e:
            return ToolResult(False, f"could not open it: {e}")

    @reg.tool("run_npm_script",
              "List or run the scripts a Node project defines in package.json.",
              _obj({"project": STR, "script": STR}), Tier.EXEC)
    async def run_npm_script(project: str = "", script: str = "") -> ToolResult:
        root = _proj(project)
        pkg = root / "package.json"
        if not pkg.is_file():
            return ToolResult(False, f"{root} has no package.json.")
        try:
            data = json.loads(pkg.read_text(encoding="utf-8"))
        except Exception as e:
            return ToolResult(False, f"package.json is not valid JSON: {e}")
        scripts = data.get("scripts") or {}
        if not script:
            if not scripts:
                return ToolResult(True, "this project defines no scripts.")
            return ToolResult(True, f"{len(scripts)} script(s) in "
                                    f"{data.get('name', root.name)}:\n"
                              + "\n".join(f"  {k:<18} {v[:70]}"
                                          for k, v in scripts.items()))
        if script not in scripts:
            return ToolResult(False, f"no script called {script!r}. "
                                     f"Have: {', '.join(scripts)}")
        code, out = await _run(["npm", "run", script], cwd=str(root), timeout=600)
        tail = out.splitlines()[-25:]
        return ToolResult(code == 0, f"npm run {script} (exit {code}):\n"
                          + "\n".join(f"  {l[:160]}" for l in tail))

    @reg.tool("python_eval",
              "Work out a Python expression with no side effects -- arithmetic, string "
              "and list work. Cannot import, open files or call out.",
              _obj({"expression": STR}, ["expression"]), Tier.SAFE)
    def python_eval(expression: str) -> ToolResult:
        import ast as _ast
        import math
        # Parse first and refuse anything that is not a plain expression: no
        # imports, attribute access, calls to arbitrary names, or assignment.
        try:
            tree = _ast.parse(expression, mode="eval")
        except SyntaxError as e:
            return ToolResult(False, f"that is not a valid expression: {e}")
        allowed_calls = {
            "abs", "min", "max", "sum", "len", "round", "sorted", "set",
            "list", "dict", "tuple", "str", "int", "float", "bool", "any",
            "all", "range", "enumerate", "zip", "reversed", "pow", "divmod",
            "sqrt", "floor", "ceil", "log", "log2", "log10", "exp", "sin",
            "cos", "tan", "pi", "e", "hex", "oct", "bin", "chr", "ord",
        }
        for node in _ast.walk(tree):
            if isinstance(node, _ast.Pow):
                return ToolResult(False, "powers are not evaluated here because they can "
                                         "run forever; use calculate instead.")
            if isinstance(node, (_ast.Import, _ast.ImportFrom, _ast.Attribute,
                                 _ast.Lambda, _ast.Await, _ast.Subscript)) \
                    and isinstance(node, (_ast.Import, _ast.ImportFrom,
                                          _ast.Attribute, _ast.Lambda,
                                          _ast.Await)):
                return ToolResult(False, f"{type(node).__name__} is not allowed "
                                         f"here -- this only evaluates plain "
                                         f"expressions.")
            if isinstance(node, _ast.Call):
                fn = node.func
                name = getattr(fn, "id", None)
                if name not in allowed_calls:
                    return ToolResult(False, f"cannot call {name or 'that'} here. "
                                             f"Allowed: {', '.join(sorted(allowed_calls))}")
            if isinstance(node, _ast.Name) and node.id not in allowed_calls:
                return ToolResult(False, f"{node.id!r} is not available here.")
        env = {k: getattr(math, k, None) for k in
               ("sqrt", "floor", "ceil", "log", "log2", "log10", "exp",
                "sin", "cos", "tan", "pi", "e")}
        env.update({k: __builtins__[k] if isinstance(__builtins__, dict)
                    else getattr(__builtins__, k)
                    for k in ("abs", "min", "max", "sum", "len", "round",
                              "sorted", "set", "list", "dict", "tuple", "str",
                              "int", "float", "bool", "any", "all", "range",
                              "enumerate", "zip", "reversed", "pow", "divmod",
                              "hex", "oct", "bin", "chr", "ord")})
        try:
            value = eval(compile(tree, "<expr>", "eval"), {"__builtins__": {}}, env)
        except Exception as e:
            return ToolResult(False, f"{type(e).__name__}: {e}")
        return ToolResult(True, f"{expression} = {value!r}")

    @reg.tool("check_syntax",
              "Check a source file parses, and say exactly where it does not. Quicker "
              "than running it to find out.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    def check_syntax(path: str) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        text = p.read_text(encoding="utf-8", errors="replace")
        suffix = p.suffix.lower()
        if suffix == ".py":
            import ast as _ast
            try:
                _ast.parse(text)
            except SyntaxError as e:
                line = text.splitlines()[e.lineno - 1] if e.lineno and \
                    e.lineno <= len(text.splitlines()) else ""
                return ToolResult(False, f"{p.name}:{e.lineno}:{e.offset}  {e.msg}\n"
                                         f"  {line.strip()}")
            return ToolResult(True, f"{p.name} parses cleanly "
                                    f"({len(text.splitlines())} lines).")
        if suffix in (".json",):
            try:
                json.loads(text)
            except json.JSONDecodeError as e:
                return ToolResult(False, f"{p.name}:{e.lineno}:{e.colno}  {e.msg}")
            return ToolResult(True, f"{p.name} is valid JSON.")
        if suffix in (".yaml", ".yml"):
            try:
                import yaml
                yaml.safe_load(text)
            except Exception as e:
                return ToolResult(False, f"{p.name}: {e}")
            return ToolResult(True, f"{p.name} is valid YAML.")
        return ToolResult(False, f"cannot check {suffix} files -- "
                                 f"python, json and yaml only.")

    @reg.tool("project_health",
              "A quick verdict on a project: size, tests, git state, dependencies and "
              "anything obviously missing.",
              _obj({"project": STR}), Tier.SAFE)
    async def project_health(project: str = "") -> ToolResult:
        root = _proj(project)
        if not root.is_dir():
            return ToolResult(False, f"no such project: {root}")
        good, missing = [], []
        repo = _repo(root)
        if repo:
            code, st = await _run(["git", "status", "--porcelain"], cwd=str(repo))
            dirty = len([l for l in st.splitlines() if l.strip()])
            good.append(f"git repo, {dirty} uncommitted change(s)")
        else:
            missing.append("not under version control -- no way to undo a bad change")
        if (root / ".gitignore").is_file():
            good.append(".gitignore present")
        elif repo:
            missing.append("no .gitignore")
        tests = list(root.glob("test*")) + list(root.glob("tests"))
        (good if tests else missing).append(
            f"{len(tests)} test path(s)" if tests else "no tests")
        readme = next((f for f in ("README.md", "README.rst", "README.txt")
                       if (root / f).is_file()), None)
        (good if readme else missing).append(readme or "no README")
        if (root / "requirements.txt").is_file() or (root / "pyproject.toml").is_file() \
                or (root / "package.json").is_file():
            good.append("dependencies are declared")
        else:
            missing.append("dependencies are not declared anywhere")
        # Only the project's own files: **/secrets* otherwise matches
        # Python's standard-library secrets.py inside .venv and reports the
        # interpreter's own source as a leaked credential.
        ignore_dirs = {".venv", "node_modules", "__pycache__", ".git", "dist",
                       "build", "site-packages"}
        secrets = [p.name for p in root.glob("**/secrets*")
                   if p.is_file() and p.suffix.lower() not in (".py", ".pyc")
                   and not any(part in ignore_dirs for part in p.parts)][:3]
        if secrets and repo:
            code, ig = await _run(["git", "check-ignore"] + secrets, cwd=str(repo))
            if code != 0:
                missing.append(f"secret file(s) not git-ignored: "
                               f"{', '.join(secrets)}")
        body = []
        if missing:
            body.append("worth fixing:")
            body += [f"  - {m}" for m in missing]
            body.append("")
        body.append("fine:")
        body += [f"  - {g}" for g in good]
        return ToolResult(not missing, f"{root}\n" + "\n".join(body))
