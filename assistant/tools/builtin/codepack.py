"""Reading and reasoning about code without running it."""

from __future__ import annotations

import ast
import asyncio
import json
import os
import re
from collections import Counter, defaultdict
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

SKIP = {".git", "node_modules", "__pycache__", ".venv", "dist", "build",
        ".pytest_cache", "site-packages"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _py_files(root: Path, limit: int = 4000):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP]
        for f in filenames:
            if f.endswith(".py"):
                yield Path(dirpath) / f
                limit -= 1
                if limit <= 0:
                    return


def register_code(reg: Registry, ctx) -> None:

    @reg.tool("list_functions",
              "Every function and class in a Python file or folder, with where it is and "
              "how big. For finding your way around unfamiliar code.",
              _obj({"path": STR, "filter": STR}, ["path"]), Tier.SAFE)
    async def list_functions(path: str, filter: str = "") -> ToolResult:
        p = Path(path)
        if not p.exists():
            return ToolResult(False, f"no such path: {p}")

        def _scan():
            rows = []
            files = [p] if p.is_file() else list(_py_files(p))
            for f in files:
                try:
                    tree = ast.parse(f.read_text(encoding="utf-8", errors="replace"))
                except (SyntaxError, OSError):
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                         ast.ClassDef)):
                        kind = ("class" if isinstance(node, ast.ClassDef)
                                else "async def" if isinstance(node, ast.AsyncFunctionDef)
                                else "def")
                        end = getattr(node, "end_lineno", node.lineno)
                        rows.append((f, node.lineno, kind, node.name,
                                     end - node.lineno + 1))
            return rows, len(files)

        rows, nfiles = await asyncio.to_thread(_scan)
        if filter:
            rows = [r for r in rows if filter.lower() in r[3].lower()]
        if not rows:
            return ToolResult(False, "nothing found." if filter
                              else f"no functions or classes in {p}.")
        body = [f"{len(rows)} definition(s) across {nfiles} file(s):"]
        for f, line, kind, name, size in rows[:120]:
            rel = f.relative_to(p) if p.is_dir() and p in f.parents else f.name
            body.append(f"  {rel}:{line}  {kind} {name}  ({size} lines)")
        return ToolResult(True, "\n".join(body))

    @reg.tool("find_definition",
              "Where a function, class or variable is defined, and everywhere it is used.",
              _obj({"name": STR, "folder": STR}, ["name", "folder"]), Tier.SAFE)
    async def find_definition(name: str, folder: str) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        def _scan():
            defined, used = [], []
            rx_def = re.compile(rf"^\s*(?:async\s+)?(?:def|class)\s+{re.escape(name)}\b")
            rx_assign = re.compile(rf"^\s*{re.escape(name)}\s*[:=]")
            rx_use = re.compile(rf"\b{re.escape(name)}\b")
            for f in _py_files(root):
                try:
                    lines = f.read_text(encoding="utf-8",
                                        errors="replace").splitlines()
                except OSError:
                    continue
                for i, line in enumerate(lines, 1):
                    if rx_def.match(line) or rx_assign.match(line):
                        defined.append((f, i, line.strip()))
                    elif rx_use.search(line):
                        used.append((f, i, line.strip()))
            return defined, used

        defined, used = await asyncio.to_thread(_scan)
        if not defined and not used:
            return ToolResult(False, f"{name!r} does not appear under {root}.")
        body = []
        if defined:
            body.append(f"defined in {len(defined)} place(s):")
            for f, i, line in defined[:10]:
                body.append(f"  {f.relative_to(root)}:{i}  {line[:100]}")
        else:
            body.append(f"{name!r} is used but never defined here -- "
                        f"it probably comes from an import.")
        body.append(f"used in {len(used)} other place(s):")
        for f, i, line in used[:25]:
            body.append(f"  {f.relative_to(root)}:{i}  {line[:100]}")
        if len(used) > 25:
            body.append(f"  ... and {len(used) - 25} more")
        return ToolResult(True, "\n".join(body))

    @reg.tool("unused_code",
              "Functions that are defined and never called anywhere in a project -- dead "
              "weight, or something that was forgotten.",
              _obj({"folder": STR, "limit": INT}, ["folder"]), Tier.SAFE)
    async def unused_code(folder: str, limit: int = 30) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        def _scan():
            defs: dict[str, tuple[Path, int]] = {}
            uses: Counter = Counter()
            for f in _py_files(root):
                try:
                    text = f.read_text(encoding="utf-8", errors="replace")
                    tree = ast.parse(text)
                except (SyntaxError, OSError):
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        # Dunders, tests and tool handlers are called by name
                        # from elsewhere, so they are never "unused".
                        if node.name.startswith("_") or node.name.startswith("test_"):
                            continue
                        defs.setdefault(node.name, (f, node.lineno))
                for m in re.finditer(r"\b(\w+)\s*\(", text):
                    uses[m.group(1)] += 1
                # A name mentioned as a string may be called dynamically.
                for m in re.finditer(r"[\"'](\w+)[\"']", text):
                    uses[m.group(1)] += 1
            return [(n, *defs[n]) for n in defs if uses[n] <= 1]

        rows = await asyncio.to_thread(_scan)
        if not rows:
            return ToolResult(True, f"every function under {root} is called "
                                    f"somewhere.")
        n = max(1, min(int(limit), 150))
        body = [f"{len(rows)} function(s) never called elsewhere:"]
        for name, f, line in rows[:n]:
            body.append(f"  {f.relative_to(root)}:{line}  {name}")
        body.append("\nSome may be called dynamically or form a public API -- "
                    "check before deleting.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("complexity_report",
              "Which functions are the most tangled, by branch count -- where bugs tend "
              "to live.",
              _obj({"path": STR, "top": INT}, ["path"]), Tier.SAFE)
    async def complexity_report(path: str, top: int = 20) -> ToolResult:
        p = Path(path)
        if not p.exists():
            return ToolResult(False, f"no such path: {p}")

        def _scan():
            rows = []
            files = [p] if p.is_file() else list(_py_files(p))
            for f in files:
                try:
                    tree = ast.parse(f.read_text(encoding="utf-8",
                                                 errors="replace"))
                except (SyntaxError, OSError):
                    continue
                for node in ast.walk(tree):
                    if not isinstance(node, (ast.FunctionDef,
                                             ast.AsyncFunctionDef)):
                        continue
                    branches = 1
                    for sub in ast.walk(node):
                        if isinstance(sub, (ast.If, ast.For, ast.While,
                                            ast.ExceptHandler, ast.With,
                                            ast.Assert, ast.IfExp)):
                            branches += 1
                        elif isinstance(sub, ast.BoolOp):
                            branches += len(sub.values) - 1
                    end = getattr(node, "end_lineno", node.lineno)
                    rows.append((branches, end - node.lineno + 1, f,
                                 node.lineno, node.name))
            rows.sort(reverse=True)
            return rows, len(files)

        rows, nfiles = await asyncio.to_thread(_scan)
        if not rows:
            return ToolResult(True, f"no functions found under {p}.")
        n = max(1, min(int(top), 60))
        body = [f"{len(rows)} function(s) in {nfiles} file(s), "
                f"most branching first:"]
        for branches, size, f, line, name in rows[:n]:
            flag = ("   <- worth splitting up" if branches > 15 or size > 120
                    else "")
            rel = f.relative_to(p) if p.is_dir() and p in f.parents else f.name
            body.append(f"  {branches:>3} branches  {size:>4} lines  "
                        f"{rel}:{line} {name}{flag}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("import_graph",
              "What a project imports, what is external, and which modules depend on "
              "which.",
              _obj({"folder": STR}, ["folder"]), Tier.SAFE)
    async def import_graph(folder: str) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        def _scan():
            external: Counter = Counter()
            internal: dict[str, set] = defaultdict(set)
            for f in _py_files(root):
                try:
                    tree = ast.parse(f.read_text(encoding="utf-8",
                                                 errors="replace"))
                except (SyntaxError, OSError):
                    continue
                mod = str(f.relative_to(root).with_suffix("")).replace(os.sep, ".")
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        for a in node.names:
                            external[a.name.split(".")[0]] += 1
                    elif isinstance(node, ast.ImportFrom):
                        if node.level:
                            internal[mod].add("." * node.level + (node.module or ""))
                        elif node.module:
                            external[node.module.split(".")[0]] += 1
            return external, internal

        external, internal = await asyncio.to_thread(_scan)
        import sys
        std = set(getattr(sys, "stdlib_module_names", ()))
        third = {k: v for k, v in external.items() if k not in std}
        body = [f"third-party imports ({len(third)}):"]
        for k, v in sorted(third.items(), key=lambda kv: -kv[1])[:25]:
            body.append(f"  {k:<24} used in {v} place(s)")
        body.append(f"\nstandard library ({len(external) - len(third)}): "
                    + ", ".join(sorted(k for k in external if k in std))[:300])
        heavy = sorted(internal.items(), key=lambda kv: -len(kv[1]))[:8]
        if heavy:
            body.append("\nmodules importing the most internally:")
            for mod, deps in heavy:
                body.append(f"  {mod}: {len(deps)}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("long_functions",
              "Functions longer than a threshold, which are usually doing more than one "
              "thing.",
              _obj({"folder": STR, "over": INT}, ["folder"]), Tier.SAFE)
    async def long_functions(folder: str, over: int = 80) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        limit = max(20, int(over))

        def _scan():
            rows = []
            for f in _py_files(root):
                try:
                    tree = ast.parse(f.read_text(encoding="utf-8",
                                                 errors="replace"))
                except (SyntaxError, OSError):
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        end = getattr(node, "end_lineno", node.lineno)
                        size = end - node.lineno + 1
                        if size > limit:
                            rows.append((size, f, node.lineno, node.name))
            rows.sort(reverse=True)
            return rows

        rows = await asyncio.to_thread(_scan)
        if not rows:
            return ToolResult(True, f"no function under {root} is longer than "
                                    f"{limit} lines.")
        body = [f"{len(rows)} function(s) over {limit} lines:"]
        for size, f, line, name in rows[:40]:
            body.append(f"  {size:>5} lines  {f.relative_to(root)}:{line} {name}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("docstring_coverage",
              "How much of a project is documented, and which public functions are not.",
              _obj({"folder": STR}, ["folder"]), Tier.SAFE)
    async def docstring_coverage(folder: str) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        def _scan():
            have = missing = 0
            gaps = []
            for f in _py_files(root):
                try:
                    tree = ast.parse(f.read_text(encoding="utf-8",
                                                 errors="replace"))
                except (SyntaxError, OSError):
                    continue
                for node in ast.walk(tree):
                    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                         ast.ClassDef)):
                        if node.name.startswith("_"):
                            continue
                        if ast.get_docstring(node):
                            have += 1
                        else:
                            missing += 1
                            gaps.append((f, node.lineno, node.name))
            return have, missing, gaps

        have, missing, gaps = await asyncio.to_thread(_scan)
        total = have + missing
        if not total:
            return ToolResult(True, f"no public definitions under {root}.")
        body = [f"{have} of {total} public definitions documented "
                f"({have / total * 100:.0f}%)"]
        if gaps:
            body.append(f"\n{len(gaps)} without a docstring:")
            for f, line, name in gaps[:25]:
                body.append(f"  {f.relative_to(root)}:{line}  {name}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("compare_code_files",
              "What changed between two versions of a file, as a readable diff.",
              _obj({"left": STR, "right": STR, "context": INT},
                   ["left", "right"]), Tier.SAFE)
    def compare_code_files(left: str, right: str, context: int = 2) -> ToolResult:
        import difflib
        a, b = Path(left), Path(right)
        for q in (a, b):
            if not q.is_file():
                return ToolResult(False, f"no such file: {q}")
        try:
            la = a.read_text(encoding="utf-8", errors="replace").splitlines()
            lb = b.read_text(encoding="utf-8", errors="replace").splitlines()
        except OSError as e:
            return ToolResult(False, str(e))
        diff = list(difflib.unified_diff(la, lb, a.name, b.name, lineterm="",
                                         n=max(0, min(int(context), 10))))
        if not diff:
            return ToolResult(True, f"{a.name} and {b.name} are identical.")
        added = sum(1 for l in diff if l.startswith("+") and not l.startswith("+++"))
        removed = sum(1 for l in diff if l.startswith("-") and not l.startswith("---"))
        return ToolResult(True, f"+{added} -{removed} lines\n"
                          + "\n".join(f"  {l[:160]}" for l in diff[:120]))

    @reg.tool("extract_strings",
              "Every text string in a source file -- for finding hard-coded messages, "
              "URLs or paths that should be settings.",
              _obj({"path": STR, "min_length": INT}, ["path"]), Tier.SAFE)
    def extract_strings(path: str, min_length: int = 8) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError as e:
            return ToolResult(False, f"{p.name} does not parse: {e}")
        n = max(1, int(min_length))
        rows = []
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str):
                s = node.value
                if len(s) >= n and "\n" not in s:
                    rows.append((node.lineno, s))
        if not rows:
            return ToolResult(True, f"no strings of {n}+ characters in {p.name}.")
        urls = [(l, s) for l, s in rows if s.startswith(("http", "www."))]
        paths = [(l, s) for l, s in rows
                 if re.match(r"^[A-Za-z]:[\\/]|^/|\\\\", s)]
        body = [f"{len(rows)} string(s) of {n}+ characters in {p.name}:"]
        if urls:
            body.append(f"  URLs ({len(urls)}):")
            body += [f"    {l}: {s[:90]}" for l, s in urls[:10]]
        if paths:
            body.append(f"  paths ({len(paths)}) -- often worth making settings:")
            body += [f"    {l}: {s[:90]}" for l, s in paths[:10]]
        body.append(f"  others:")
        other = [(l, s) for l, s in rows if (l, s) not in urls and (l, s) not in paths]
        body += [f"    {l}: {s[:90]}" for l, s in other[:20]]
        return ToolResult(True, "\n".join(body))

    @reg.tool("count_api_surface",
              "What a module offers the outside world: its public functions, classes and "
              "constants.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    def count_api_surface(path: str) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            tree = ast.parse(p.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError as e:
            return ToolResult(False, f"{p.name} does not parse: {e}")
        funcs, classes, consts = [], [], []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                if not node.name.startswith("_"):
                    args = [a.arg for a in node.args.args]
                    funcs.append(f"{node.name}({', '.join(args)})")
            elif isinstance(node, ast.ClassDef):
                if not node.name.startswith("_"):
                    methods = [n.name for n in node.body
                               if isinstance(n, (ast.FunctionDef,
                                                 ast.AsyncFunctionDef))
                               and not n.name.startswith("_")]
                    classes.append(f"{node.name}  ({len(methods)} methods)")
            elif isinstance(node, (ast.Assign, ast.AnnAssign)):
                targets = ([node.target] if isinstance(node, ast.AnnAssign)
                           else node.targets)
                for t in targets:
                    nm = getattr(t, "id", "")
                    if nm and not nm.startswith("_") and nm.isupper():
                        consts.append(nm)
        body = [f"{p.name} offers:"]
        if classes:
            body.append(f"  classes ({len(classes)}):")
            body += [f"    {c}" for c in classes[:20]]
        if funcs:
            body.append(f"  functions ({len(funcs)}):")
            body += [f"    {f[:100]}" for f in funcs[:25]]
        if consts:
            body.append(f"  constants: {', '.join(consts[:20])}")
        if len(body) == 1:
            body.append("  nothing public -- everything is underscore-prefixed.")
        return ToolResult(True, "\n".join(body))
