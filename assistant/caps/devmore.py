"""Whole developer jobs on a real project. Ideas from thefuck, tldr, hyperfine,
tokei, jscpd, knip, depcheck, bandit, gitleaks, semantic-release, lazygit,
Bruno/Hurl (saved requests with checks), json-server, act and repomix.

Code is only read, never run, except where a description says it runs
something."""
import ast
import json
import os
import re
import subprocess
import time
from collections import Counter, defaultdict
from datetime import datetime
from pathlib import Path

from . import trackers as T
from .core import TRIAL, Bad, cap, group, items, lines, num
from .filecare import fresh, state
from .files import P, SKIP, free, size
from .fixtures import made, room

group("developer jobs")
W = {"_tier": "write"}
E = {"_tier": "exec"}
R = made("repo")
HAS = lambda g: len(str(g)) > 3
on = lambda: getattr(TRIAL, "on", False)
NOT = SKIP | {"dist", "build", ".next", "target", "venv", "env", ".dart_tool", "coverage", ".idea", "vendor", ".turbo", "out", "site-packages"}
CODE = {".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".vue", ".svelte", ".go", ".rs", ".java", ".kt", ".cs", ".php", ".rb", ".dart", ".c", ".cpp", ".h", ".swift", ".sql", ".sh", ".ps1"}

PROJ = fresh("proj", package_dot_json='{"name":"shop","version":"1.2.0","scripts":{"dev":"vite --port 5199","test":"vitest"},"dependencies":{"react":"^18.0.0","lodash":"^4.0.0"}}',
             src__app_dot_ts='import React from "react";\nimport {add} from "./sum";\nconst key = process.env.API_KEY;\napp.get("/users/:id", h);\nexport function main(){ return add(1,2); }\n// TODO: handle errors\neval(input);\n',
             src__sum_dot_ts='import {main} from "./app";\nexport function add(a: number, b: number) {\n  const total = a + b;\n  console.log(total);\n  if (total > 100) {\n    return 100;\n  }\n  return total;\n}\nexport function unusedThing() { return 1; }\n',
             src__copy_dot_ts='export function add2(a: number, b: number) {\n  const total = a + b;\n  console.log(total);\n  if (total > 100) {\n    return 100;\n  }\n  return total;\n}\n',
             main_dot_py='import os, subprocess, requests\nfrom flask import Flask\napp = Flask(__name__)\n\n@app.route("/hello", methods=["GET", "POST"])\ndef hello(name, items=[]):\n    subprocess.run("ls " + name, shell=True)\n    return os.environ["SECRET_KEY"]\n\ndef never_called(x):\n    try:\n        return x\n    except:\n        pass\n',
             requirements_dot_txt="flask==3.0.0\nnumpy\n", style_dot_css=".used{color:red}\n.gone{color:blue}\n", index_dot_html='<div class="used">hi</div>\n', _dot_env="API_KEY=1\n")


def src(folder, ext=CODE, most=4000):
    n = 0
    for d, sub, fs in os.walk(P(folder, True)):
        sub[:] = [s for s in sub if s not in NOT and not s.startswith(".")]
        for f in fs:
            p = Path(d) / f
            if p.suffix.lower() in ext:
                try:
                    if p.stat().st_size < 600000:
                        n += 1
                        yield p, p.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    continue
                if n >= most:
                    return


def git(folder, *a, ok=False, inp=None):
    r = subprocess.run(["git", "-C", str(P(folder, True)), *a], capture_output=True, timeout=60, input=inp, creationflags=0x08000000)
    if r.returncode and not ok:
        e = r.stderr.decode("utf-8", "replace").strip()
        raise Bad(e.splitlines()[-1][:200] if e else "git could not do that")
    return r.stdout.decode("utf-8", "replace").strip()


rel = lambda p, f: p.relative_to(P(f, True)).as_posix()

# --- the command line --------------------------------------------------------------------------------

KNOWN = "git npm npx node python pip pytest docker kubectl flutter dart adb gh code cargo go java javac mvn gradle yarn pnpm uv ruff wrangler cloudflared ssh scp curl ping ipconfig cd dir mkdir copy move del type cls winget choco firebase vercel netlify psql sqlite3 ffmpeg".split()
SUBS = {"git": "add commit push pull status log diff checkout switch branch merge rebase stash clone fetch reset restore tag init remote show blame cherry-pick bisect worktree revert clean config rm mv".split(),
        "npm": "install run start test init publish update uninstall ci audit outdated link version list exec".split(), "docker": "run build ps images pull push stop rm rmi exec logs compose volume network inspect".split(),
        "pip": "install uninstall list show freeze check download".split(), "flutter": "run build doctor pub test clean create devices analyze upgrade".split(), "gh": "repo pr issue auth run release api gist browse".split()}


@cap("Fix a command that failed: give the command and, if you have it, the error. Answers with the command you probably meant.", "git status", command="gti sttaus")
def command_fix(command: str, error: str = ""):
    import difflib
    c, e, w = command.strip(), error.lower(), command.split()
    if not w:
        raise Bad("give the command")
    near = lambda x, k: (difflib.get_close_matches(x, k, 1, .55) or [x])[0]
    if m := re.search(r"(?:did you mean|the most similar command is)[\s:?]*\n?\s*['`]?([\w -]+)", error, re.I):
        return f"{w[0]} {m[1].strip()} {' '.join(w[2:])}".strip()
    if "set-upstream" in e and (m := re.search(r"git push --set-upstream \S+ \S+", error)):
        return m[0]
    if "no module named" in e and (m := re.search(r"no module named ['\"]?([\w.]+)", error, re.I)):
        k = {"cv2": "opencv-python", "PIL": "pillow", "yaml": "pyyaml", "bs4": "beautifulsoup4", "sklearn": "scikit-learn", "dotenv": "python-dotenv"}.get(m[1].split(".")[0], m[1].split(".")[0])
        return f"python -m pip install {k}"
    if "cannot find module" in e and (m := re.search(r"cannot find module ['\"]([^'\".][^'\"]*)", error, re.I)):
        return f"npm install {'/'.join(m[1].split('/')[:2 if m[1].startswith('@') else 1])}"
    if "eaddrinuse" in e or "address already in use" in e:
        m = re.search(r":(\d{3,5})", error)
        return f"another program holds port {m[1] if m else '?'}; ask me to free that port, or start on another one"
    if "running scripts is disabled" in e:
        return f"powershell -ExecutionPolicy Bypass -Command \"{c}\""
    if "divergent" in e or "non-fast-forward" in e or "fetch first" in e:
        return "git pull --rebase, then " + c
    if "eresolve" in e:
        return c + " --legacy-peer-deps"
    if w[0] not in KNOWN:
        w[0] = near(w[0].lower(), KNOWN)
    if w[0] in SUBS and len(w) > 1 and w[1] not in SUBS[w[0]] and not w[1].startswith("-"):
        w[1] = near(w[1].lower(), SUBS[w[0]])
    return " ".join(w) if " ".join(w) != c else "that command is spelled right; paste the error and I can say more"


@cap("Short real examples of any command-line tool, from the tldr pages.", None, command="tar")
def command_examples(command: str):
    from .live import get
    n = re.sub(r"[^a-z0-9.+-]", "", "-".join(command.lower().split()))
    for d in ("windows", "common", "linux"):
        try:
            return get(f"https://raw.githubusercontent.com/tldr-pages/tldr/main/pages/{d}/{n}.md", text=True).replace("{{", "<").replace("}}", ">")
        except Bad as e:
            if "nothing found" not in str(e):
                raise
    raise Bad(f"there is no page for {command}")


@cap("Time how long commands take, run several times each, and say which is faster. Separate commands with a line break. Runs them.", "ms", commands="cmd /c exit 0", runs=2, **E)
def command_benchmark(commands: str, runs: int = 10, folder: str = ""):
    import statistics
    o = []
    for c in lines(commands)[:6]:
        t = []
        for i in range(max(2, min(runs, 50)) + 1):
            a = time.perf_counter()
            r = subprocess.run(c, shell=True, capture_output=True, cwd=folder or None, timeout=60, creationflags=0x08000000)
            if i:                                      # the first is a warm-up
                t.append((time.perf_counter() - a) * 1000)
        o.append((statistics.mean(t), statistics.stdev(t) if len(t) > 1 else 0, min(t), c, r.returncode))
    o.sort()
    return "\n".join(f"{m:8.1f} ms  +/- {s:.1f}  best {b:.1f}  {c}" + (f"  (ended with code {k})" if k else "") for m, s, b, c, k in o) + (f"\nthe first is {o[-1][0] / o[0][0]:.1f} times as fast as the last" if len(o) > 1 else "")


# --- understanding a project -------------------------------------------------------------------------

@cap("What a project is, how to install, start and test it, which port it uses and what it needs, worked out from its files.", "npm run dev", folder=PROJ)
def project_how_to_run(folder: str):
    d = P(folder, True)
    o = []
    r = lambda n: (d / n).read_text(encoding="utf-8", errors="replace") if (d / n).exists() else ""
    if j := r("package.json"):
        try:
            j = json.loads(j)
        except ValueError:
            raise Bad("package.json is not valid JSON") from None
        pm = "pnpm" if (d / "pnpm-lock.yaml").exists() else "yarn" if (d / "yarn.lock").exists() else "bun" if (d / "bun.lockb").exists() else "npm"
        dp = {**j.get("dependencies", {}), **j.get("devDependencies", {})}
        k = [n for n in ("next", "react", "vue", "svelte", "astro", "express", "vite", "electron", "expo", "react-native", "@nestjs/core", "hono", "tailwindcss") if n in dp]
        o += [f"JavaScript project {j.get('name', '')} {j.get('version', '')}" + (f" with {', '.join(k)}" if k else ""), f"install: {pm} install"]
        o += [f"{n}: {pm} run {n}   ({c})" for n, c in j.get("scripts", {}).items()][:12]
        if m := re.search(r"(?:--port|-p|PORT=)\s*=?(\d{4,5})", json.dumps(j.get("scripts", {}))):
            o.append(f"port: {m[1]}")
        o.append("installed already" if (d / "node_modules").exists() else "not installed yet")
    if (d / "pyproject.toml").exists() or (d / "requirements.txt").exists():
        o.append("Python project; install: " + ("uv sync" if (d / "uv.lock").exists() else "python -m pip install -r requirements.txt" if (d / "requirements.txt").exists() else "python -m pip install -e ."))
        if (v := next((n for n in (".venv", "venv", "env") if (d / n / "Scripts" / "python.exe").exists() or (d / n / "bin" / "python").exists()), "")):
            o.append(f"its own Python is there already: {v}\\Scripts\\python.exe" if os.name == "nt" else f"its own Python is there already: {v}/bin/python")
        try:
            import tomllib
            for n, c in list((tomllib.loads(r("pyproject.toml")).get("project") or {}).get("scripts", {}).items())[:8]:
                o.append(f"start: {n}   (after installing; runs {c})")
        except ValueError:
            o.append("pyproject.toml has a mistake in it")
        for m in sorted(d.glob("*/__main__.py")) + sorted(d.glob("src/*/__main__.py")):
            o.append(f"start: python -m {m.parent.name}" + ("   (from the src folder)" if m.parent.parent != d else ""))
        for m in sorted(d.glob("run*.py"))[:3]:
            if m.name != "run.py":
                o.append(f"start: python {m.name}")
        for n in ("manage.py", "main.py", "app.py", "run.py", "server.py"):
            if t := r(n):
                o.append("start: " + ("python manage.py runserver" if n == "manage.py" else f"uvicorn {n[:-3]}:app --reload" if "FastAPI(" in t else f"streamlit run {n}" if "streamlit" in t else f"python {n}"))
                break
    for n, s in (("pubspec.yaml", "Flutter or Dart: flutter pub get, then flutter run"), ("Cargo.toml", "Rust: cargo run"), ("go.mod", "Go: go run ."), ("docker-compose.yml", "Docker: docker compose up"), ("compose.yaml", "Docker: docker compose up"), ("Dockerfile", "has a Dockerfile"),
                 ("build.gradle", "Gradle: gradlew build"), ("build.gradle.kts", "Gradle: gradlew build"), ("pom.xml", "Maven: mvn package"), ("wrangler.toml", "Cloudflare Worker: npx wrangler dev"), ("Makefile", "has a Makefile")):
        if (d / n).exists():
            o.append(s)
    ex = next((n for n in (".env.example", ".env.sample") if (d / n).exists()), "")
    if ex:
        need = set(re.findall(r"(?m)^([A-Z][A-Z0-9_]+)=", r(ex))) - set(re.findall(r"(?m)^([A-Z][A-Z0-9_]+)=", r(".env")))
        o.append(f"settings still missing from .env: {', '.join(sorted(need))}" if need else "all settings in " + ex + " are filled in")
    return "\n".join(o) or "I do not recognise this kind of project; it has " + ", ".join(sorted(x.name for x in d.iterdir())[:20])


DEFN = re.compile(r"^\s*(?:export\s+)?(?:default\s+)?(?:async\s+)?(?:pub\s+)?(?:(?:public|private|protected|static|final|override)\s+)*(function\*?|class|interface|type|enum|def|fn|func|struct|trait|impl)\s+([A-Za-z_]\w*)|^\s*(?:export\s+)?const\s+([A-Za-z_]\w*)\s*=\s*(?:async\s*)?(?:\([^)]*\)|\w+)\s*(?::[^=]+)?=>", re.M)


@cap("An outline of a code project: every file with the classes and functions in it. Good for getting to know a codebase.", "add", folder=PROJ)
def code_outline(folder: str, words: str = ""):
    o = []
    for p, t in src(folder):
        n = [f"{t.count(chr(10), 0, m.start(2) if m[2] else m.start(3)) + 1}:{m[2] or m[3]}" for m in DEFN.finditer(t)]
        if n and words.lower() in (rel(p, folder) + " ".join(n)).lower():
            o.append(f"{rel(p, folder)}\n   " + ", ".join(n[:40]))
    return "\n".join(o)[:18000] or "no code found there"


@cap("Everywhere a function, class or variable is used in a project, with the line, telling the definition apart from the uses.", "defined", folder=PROJ, name="add")
def code_uses(folder: str, name: str):
    if not re.fullmatch(r"[\w$]+", name):
        raise Bad("give one name, such as getUser")
    d, u = [], []
    for p, t in src(folder):
        if name in t:
            ds = {(m.start(2) if m[2] else m.start(3)) for m in DEFN.finditer(t) if name in (m[2], m[3])}
            for m in re.finditer(rf"(?<![\w$]){re.escape(name)}(?![\w$])", t):
                n = t.count("\n", 0, m.start()) + 1
                (d if m.start() in ds else u).append(f"{rel(p, folder)}:{n}  {t.splitlines()[n - 1].strip()[:110]}")
    if not d and not u:
        return f"{name} is not used there"
    return "\n".join([f"defined  {x}" for x in d] + [f"used     {x}" for x in u[:100]]) + f"\n{len(u)} uses"


@cap("Rename a function, class or variable across a whole project, as a whole word only. preview=true shows first; needs a clean git state so it can be undone with git.", "would change", folder=PROJ, old="add", new="plus", **W)
def code_rename(folder: str, old: str, new: str, preview: bool = True):
    if not re.fullmatch(r"[A-Za-z_$][\w$]*", old) or not re.fullmatch(r"[A-Za-z_$][\w$]*", new):
        raise Bad("both must be single names")
    hit, clash = [], 0
    for p, t in src(folder):
        clash += len(re.findall(rf"(?<![\w$]){re.escape(new)}(?![\w$])", t))
        n, k = re.subn(rf"(?<![\w$]){re.escape(old)}(?![\w$])", lambda m: new, t)
        if k:
            hit.append((p, n, k))
    if not hit:
        raise Bad(f"{old} is not used there")
    if not preview:
        if git(folder, "status", "--porcelain", ok=True) or not (P(folder, True) / ".git").exists():
            raise Bad("save your work in git first (commit it), so this can be undone")
        for p, n, _k in hit:
            b = p.read_bytes()
            p.write_bytes(n.replace("\n", "\r\n").encode() if b"\r\n" in b else n.encode())
    return ("would change " if preview else "changed ") + f"{sum(x[2] for x in hit)} places in {len(hit)} files" + (f"; careful, {new} is already used {clash} times" if clash else "") + "\n" + "\n".join(f"{rel(p, folder)}: {k}" for p, _n, k in hit[:40])


@cap("Pages and API addresses a web project answers, with the file and line: Express, Flask, FastAPI, Next.js, Django and others.", "/users/:id", folder=PROJ)
def code_routes(folder: str):
    o = []
    for p, t in src(folder, {".py", ".js", ".ts", ".tsx", ".jsx", ".go", ".php", ".rb", ".java", ".kt"}):
        r = rel(p, folder)
        if m := re.search(r"(?:^|/)app/(.*?)/?(page|route)\.[jt]sx?$", r):
            v = re.findall(r"export (?:async )?function (GET|POST|PUT|PATCH|DELETE)", t)
            o.append(f"{' '.join(v) or 'PAGE':8} /{re.sub(r'\([^)]*\)/?', '', m[1])}  {r}")
        elif m := re.search(r"(?:^|/)pages/(.*)\.[jt]sx?$", r):
            if not m[1].startswith("_"):
                o.append(f"{'API' if m[1].startswith('api') else 'PAGE':8} /{re.sub(r'(^|/)index$', '', m[1])}  {r}")
        for m in re.finditer(r"""(?:app|router|api|server|bp|blueprint|\w+_bp|r|e|mux)\.(get|post|put|patch|delete|all|use|route|websocket|GET|POST|PUT|DELETE|HandleFunc)\(\s*['"`](/[^'"`]*)['"`]([^)\n]*)""", t):
            v = " ".join(re.findall(r"['\"](GET|POST|PUT|PATCH|DELETE)['\"]", m[3])) or m[1].upper()
            o.append(f"{v:8} {m[2]}  {r}:{t.count(chr(10), 0, m.start()) + 1}")
        for m in re.finditer(r"(?m)^\s*(?:re_)?path\(\s*r?['\"]([^'\"]*)['\"]", t) if r.endswith("urls.py") else ():
            o.append(f"{'PATH':8} /{m[1]}  {r}")
    return "\n".join(o[:150]) or "no routes were recognised"


@cap("Every setting (environment variable) the code reads, whether your .env has it, and settings in .env that nothing reads.", "SECRET_KEY", folder=PROJ)
def code_settings_used(folder: str):
    g = defaultdict(set)
    for p, t in src(folder):
        for m in re.finditer(r"process\.env\.(\w+)|process\.env\[['\"](\w+)|import\.meta\.env\.(\w+)|os\.environ(?:\.get\(|\[)\s*['\"](\w+)|os\.getenv\(\s*['\"](\w+)|env\(['\"](\w+)|Platform\.environment\[['\"](\w+)", t):
            g[next(x for x in m.groups() if x)].add(rel(p, folder))
    have = set()
    for n in (".env", ".env.local", ".env.development"):
        f = P(folder, True) / n
        if f.exists():
            have |= set(re.findall(r"(?m)^\s*(?:export\s+)?(\w+)\s*=", f.read_text(encoding="utf-8", errors="replace")))
    skip = {"NODE_ENV", "PATH", "HOME", "DEV", "PROD", "MODE", "SSR", "BASE_URL", "CI"}
    o = [f"{'set    ' if k in have else 'MISSING'}  {k}  ({', '.join(sorted(v)[:3])})" for k, v in sorted(g.items()) if k not in skip]
    x = sorted(have - set(g))
    return "\n".join(o + ([f"in .env but never read: {', '.join(x)}"] if x else [])) or "the code reads no settings"


STD = set(__import__("sys").stdlib_module_names)
PIPN = {"cv2": "opencv-python", "PIL": "pillow", "yaml": "pyyaml", "bs4": "beautifulsoup4", "sklearn": "scikit-learn", "dotenv": "python-dotenv", "jwt": "pyjwt", "serial": "pyserial", "dateutil": "python-dateutil", "google": "google", "win32api": "pywin32", "win32gui": "pywin32", "win32con": "pywin32", "fitz": "pymupdf", "docx": "python-docx", "pptx": "python-pptx", "Crypto": "pycryptodome", "OpenSSL": "pyopenssl", "attr": "attrs", "discord": "discord.py", "telegram": "python-telegram-bot", "av": "av"}


@cap("Packages a project lists but never uses, and packages it uses but never lists (JavaScript and Python).", "lodash", folder=PROJ)
def code_unused_packages(folder: str):
    d, o = P(folder, True), []
    if (d / "package.json").exists():
        j = json.loads((d / "package.json").read_text(encoding="utf-8"))
        dp = set(j.get("dependencies", {}))
        dv = set(j.get("devDependencies", {}))
        t = "\n".join(x for _p, x in src(folder, {".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".vue", ".svelte"}))
        cf = "\n".join(p.read_text(encoding="utf-8", errors="replace") for p in d.iterdir() if p.is_file() and p.stat().st_size < 200000 and re.search(r"config|rc(\.|$)|\.json$|\.html$", p.name) and "lock" not in p.name and p.name != "package.json") + json.dumps(j.get("scripts", {}))
        use = {("/".join(x.split("/")[:2]) if x.startswith("@") else x.split("/")[0]) for x in re.findall(r"""(?:from|import|require\(|import\()\s*['"]([^'"./][^'"]*)['"]""", t)}
        bare = {x for x in dp if x not in use and x not in cf and not (x == "react-dom" and "next" in dp)}
        node = "fs path os http https url crypto util events stream child_process assert buffer zlib net tls dns readline querystring worker_threads module process timers perf_hooks async_hooks".split()
        o += [f"never used: {x}" for x in sorted(bare)] + [f"used but not listed: {x}" for x in sorted(use - dp - dv) if x not in node and not x.startswith(("node:", "@/", "~", "#", "virtual:", "$"))]
    rq = d / "requirements.txt"
    py = "\n".join(re.findall(r'"([A-Za-z][\w.-]*)[^"]*"', (re.search(r"(?s)\ndependencies\s*=\s*\[(.*?)\]", (d / "pyproject.toml").read_text(encoding="utf-8")) or ["", ""])[1])) if (d / "pyproject.toml").exists() else ""
    ls = {re.split(r"[\s=<>~!\[;]", x.strip())[0].lower().replace("_", "-") for x in ((rq.read_text(encoding="utf-8", errors="replace") if rq.exists() else "") + "\n" + py).splitlines() if x.strip() and x.strip()[0] not in "#-"}
    if ls:
        own = {p.stem for p in d.rglob("*.py") if not NOT & set(p.relative_to(d).parts)} | {p.name for p in d.iterdir() if p.is_dir()}
        im = set()
        for _p, t in src(folder, {".py"}):
            for m in re.finditer(r"(?m)^\s*(?:import\s+([\w., ]+)|from\s+(\w+)[\w.]*\s+import)", t):
                im |= {x.strip().split(" ")[0].split(".")[0] for x in (m[1] or m[2]).split(",")}
        us = {PIPN.get(x, x).lower().replace("_", "-") for x in im - STD - own if x}
        o += [f"never used: {x}" for x in sorted(ls - us) if x not in ("gunicorn", "uvicorn", "pytest", "ruff", "black", "mypy", "pip", "setuptools", "wheel")] + [f"used but not listed: {x}" for x in sorted(us - ls)]
    return "\n".join(o) or "every package listed is used, and every one used is listed"


@cap("Code that was copied and pasted: blocks that appear in more than one place.", "same", folder=PROJ, lines_long=5)
def code_copies(folder: str, lines_long: int = 8):
    n, g = max(4, lines_long), defaultdict(list)
    for p, t in src(folder):
        ls = [(i, re.sub(r"\s+", "", x)) for i, x in enumerate(t.splitlines(), 1)]
        ls = [(i, x) for i, x in ls if len(x) > 1 and not x.startswith(("//", "#", "*", "import", "from"))]
        for k in range(len(ls) - n + 1):
            b = "\n".join(x for _i, x in ls[k:k + n])
            if len(b) > n * 6:
                g[hash(b)].append((p, ls[k][0], ls[k + n - 1][0]))
    o, seen = [], set()
    for v in sorted(g.values(), key=lambda v: -len(v)):
        if len(v) > 1 and not any((p, s // n) in seen or (p, s // n - 1) in seen for p, s, _e in v):
            o.append(f"same {n}+ lines: " + "  =  ".join(f"{rel(p, folder)}:{s}-{e}" for p, s, e in v[:5]))
        seen.update((p, s // n) for p, s, _e in v if len(v) > 1)
    return f"{len(o)} copied blocks\n" + "\n".join(o[:40]) if o else "no copied blocks"


@cap("Functions and exports nothing else in the project mentions. Check before deleting: frameworks can call them by name.", "never_called", folder=PROJ)
def code_never_used(folder: str):
    df, al = [], Counter()
    for p, t in src(folder):
        al.update(re.findall(r"[A-Za-z_$][\w$]*", t))
        ln = t.splitlines()
        for m in DEFN.finditer(t):
            i = t.count("\n", 0, m.start(2) if m[2] else m.start(3))
            if i and ln[i - 1].strip().startswith("@"):
                continue                                # a decorator hands it to someone
            df.append((m[2] or m[3], f"{rel(p, folder)}:{i + 1}"))
    skip = {"main", "setup", "teardown", "default", "constructor", "render", "GET", "POST", "PUT", "DELETE", "PATCH", "generateMetadata", "middleware", "loader", "action", "handler"}
    r = [f"{n}  {w}" for n, w in df if al[n] == 1 and n not in skip and not n.startswith(("test", "__", "Test"))]
    return f"{len(r)} never mentioned again\n" + "\n".join(r[:80]) if r else "everything is mentioned somewhere"


@cap("Files that import each other in a circle, which causes odd start-up bugs.", "->", folder=PROJ)
def code_import_circles(folder: str):
    d = P(folder, True)
    g = {}
    for p, t in src(folder, {".py", ".js", ".ts", ".tsx", ".jsx", ".mjs"}):
        e = set()
        if p.suffix == ".py":
            for m in re.finditer(r"(?m)^(?:from\s+(\.*)([\w.]*)\s+import\s+([\w, ]+)|import\s+([\w.]+))", t):
                b = p.parent
                for _ in range(max(0, len(m[1] or "") - 1)):
                    b = b.parent
                b = b if m[1] else d
                k = b / (m[2] or m[4] or "").replace(".", "/")
                for q in [k.with_suffix(".py") if k.name else k, k / "__init__.py"] + [k / f"{x.strip().split(' ')[0]}.py" for x in (m[3] or "").split(",")]:
                    if q.is_file():
                        e.add(q)
        else:
            for m in re.findall(r"""(?:from|import|require\()\s*['"](\.[^'"]+)['"]""", t):
                q = Path(os.path.normpath(p.parent / m))
                e |= {x for x in [q, *(q.with_name(q.name + s) for s in (".ts", ".tsx", ".js", ".jsx")), q / "index.ts", q / "index.js", q / "index.tsx"] if x.is_file()}
        g[p] = e - {p}
    o, done = set(), set()

    def go(p, path):
        for q in g.get(p, ()):
            if q in path:
                c = path[path.index(q):]
                k = c.index(min(c))
                o.add(tuple(c[k:] + c[:k]))
            elif q not in done and len(path) < 60:
                go(q, path + [q])
        done.add(p)
    for p in g:
        if p not in done:
            go(p, [p])
    return f"{len(o)} circles\n" + "\n".join(" -> ".join(rel(x, folder) for x in (*c, c[0])) for c in sorted(o, key=len)[:30]) if o else "no circles"


PYRISK = ((r"shell\s*=\s*True", "a shell command built in code: someone's text could run commands"), (r"\b(eval|exec)\(", "runs text as code"), (r"pickle\.loads?\(", "loading a pickle can run hidden code"), (r"yaml\.load\((?!.*Safe)", "use yaml.safe_load"),
          (r"verify\s*=\s*False", "certificate checks are off"), (r"hashlib\.(md5|sha1)\(", "weak hash; not for passwords or signatures"), (r"except\s*:\s*(\n\s*pass)?", "hides every error, even Ctrl+C"), (r"debug\s*=\s*True", "debug mode shows secrets if it goes live"),
          (r"def \w+\([^)]*=\s*(\[\]|\{\})", "a default list or dict is shared between calls"), (r"f['\"]\s*(SELECT|INSERT|UPDATE|DELETE)\b[^'\"]*\{|execute\([^)]*(%\s*\(|\+)", "SQL built from text: use ? placeholders"), (r"tempfile\.mktemp\(", "use mkstemp"), (r"random\.(random|choice|randint)\([^)]*\).*(token|password|secret)", "use the secrets module for this"), (r"host\s*=\s*['\"]0\.0\.0\.0", "open to the whole network"))
JSRISK = ((r"\beval\(|new Function\(", "runs text as code"), (r"innerHTML\s*=|dangerouslySetInnerHTML", "text put in as HTML: could run someone's script"), (r"child_process|\bexecSync?\(", "runs a command: check what goes in"), (r"rejectUnauthorized\s*:\s*false", "certificate checks are off"), (r"localStorage\.setItem\([^)]*(token|jwt|password)", "a login token in localStorage can be stolen by any script"),
          (r"Math\.random\(\).*(token|id|secret|password)", "use crypto.randomUUID for this"), (r"(query|execute)\(\s*`[^`]*\$\{", "SQL built from text: use placeholders"), (r"cors\(\s*\)|Access-Control-Allow-Origin['\"]?\s*[,:]\s*['\"]\*", "any website may call this"), (r"catch\s*(\([^)]*\))?\s*\{\s*\}", "hides the error"), (r"==\s*null|!=\s*null", ""), (r"http://(?!localhost|127\.|www\.w3)", "not encrypted"))


@cap("Risky code in a project: commands built from text, SQL joins, switched-off certificate checks, hidden errors and more, each with why it matters.", "shell command", folder=PROJ)
def code_risks(folder: str):
    o = []
    for p, t in src(folder, {".py", ".js", ".ts", ".tsx", ".jsx", ".mjs", ".cjs", ".vue"}):
        if re.search(r"\.min\.js$|\.test\.|\.spec\.|/tests?/", rel(p, folder)):
            continue
        for r, why in PYRISK if p.suffix == ".py" else JSRISK:
            if why:
                for m in list(re.finditer(r, t))[:5]:
                    n = t.count("\n", 0, m.start()) + 1
                    s = t.splitlines()[n - 1].strip()
                    if not s.startswith(("#", "//", "*")):
                        o.append((why, f"{rel(p, folder)}:{n}  {s[:100]}"))
    g = defaultdict(list)
    for w, x in o:
        g[w].append(x)
    return "\n".join(f"{w}\n" + "\n".join(f"   {x}" for x in v[:12]) for w, v in sorted(g.items(), key=lambda x: len(x[1]))) or "nothing risky was recognised (this is a quick look, not an audit)"


@cap("CSS classes that no page or component uses any more.", ".gone", folder=PROJ)
def code_unused_css(folder: str):
    c = defaultdict(set)
    t = ""
    for p, x in src(folder, {".css", ".scss", ".html", ".js", ".ts", ".tsx", ".jsx", ".vue", ".svelte", ".php", ".py"}):
        if p.suffix in (".css", ".scss"):
            for m in re.findall(r"\.(-?[_a-zA-Z][\w-]*)(?=[^{}]*\{)", re.sub(r"/\*.*?\*/|\{[^{}]*\}", lambda k: "{}" if k[0][0] == "{" else "", x, flags=re.S)):
                c[m].add(rel(p, folder))
        else:
            t += x
    w = set(re.findall(r"[\w-]+", t))
    r = [k for k in c if k not in w and not any(k.startswith(a) for a in re.findall(r"['\"`\s]([\w-]+-)\$\{", t))]
    return f"{len(r)} of {len(c)} classes are not used\n" + "\n".join(f".{k}  ({', '.join(sorted(c[k]))})" for k in sorted(r)[:100]) if r else f"all {len(c)} classes are used"


@cap("Notes left in the code (TODO, FIXME, HACK) with who wrote each and how old it is, oldest first.", "TODO", folder=PROJ)
def code_todos_by_age(folder: str):
    o = []
    g = (P(folder, True) / ".git").exists()
    for p, t in src(folder):
        for i, x in enumerate(t.splitlines(), 1):
            if m := re.search(r"\b(TODO|FIXME|HACK|XXX)\b[:\s(]*(.*)", x):
                b = git(folder, "blame", "-L", f"{i},{i}", "--porcelain", "--", rel(p, folder), ok=True) if g and len(o) < 80 else ""
                a = re.search(r"author-time (\d+)", b)
                o.append((int(a[1]) if a else 9e9, f"{m[1]} {m[2].strip()[:90]}  {rel(p, folder)}:{i}" + (f"  ({(re.search(r'(?m)^author (.*)', b) or ['', '?'])[1]}, {(time.time() - int(a[1])) / 86400:.0f} days)" if a else "")))
    return "\n".join(x for _t, x in sorted(o)[:80]) or "no notes left in the code"


@cap("The licence of every installed package in a project, and any that force you to share your own code.", HAS, folder=PROJ)
def code_licences(folder: str):
    d, g = P(folder, True), defaultdict(list)
    for m in (d / "node_modules").glob("**/package.json") if (d / "node_modules").exists() else ():
        if m.parent.parent.name in ("node_modules",) or m.parent.parent.name.startswith("@"):
            try:
                j = json.loads(m.read_text(encoding="utf-8"))
                l = j.get("license") or "not stated"
                g[l if isinstance(l, str) else l.get("type", "?")].append(j.get("name", "?"))
            except (OSError, ValueError, AttributeError):
                continue
    for s in d.glob("*/Lib/site-packages/*.dist-info/METADATA"):
        t = s.read_text(encoding="utf-8", errors="replace")[:6000]
        l = re.search(r"(?m)^License-Expression: (.*)", t) or re.search(r"(?m)^Classifier: License :: (?:OSI Approved :: )?(.*)", t) or re.search(r"(?m)^License: (.{1,60})$", t)
        g[l[1].strip() if l else "not stated"].append(s.parent.name.split("-")[0])
    if not g:
        return "no installed packages were found there; install them first"
    w = [f"{k}: {', '.join(v[:10])}" for k, v in g.items() if re.search(r"(?i)\b(A?GPL|SSPL|copyleft)", k) and not re.search("LGPL|Lesser", k)]
    return "\n".join(f"{len(v):4}  {k}" for k, v in sorted(g.items(), key=lambda x: -len(x[1]))[:30]) + ("\nCAREFUL, these may make you share your source:\n" + "\n".join(w) if w else "\nnone of them forces you to share your code")


@cap("Put a whole project into one text file for giving to an AI, with a file tree and a token count. Leaves out secrets, pictures and installed packages.", "tokens", folder=PROJ, out=lambda: str(room() / "pack.md"), **W)
def project_to_one_file(folder: str, only: str = "", out: str = "", most_tokens: int = 200000):
    import fnmatch
    d, b, tr, n, left = P(folder, True), [], [], 0, []
    ig = set(git(folder, "ls-files", "-o", "-i", "--exclude-standard", "--directory", ok=True).splitlines()) if (d / ".git").exists() else set()
    for p, t in src(folder, CODE | {".md", ".json", ".toml", ".yaml", ".yml", ".html", ".css", ".scss", ".xml", ".gradle", ".txt"}):
        r = rel(p, folder)
        if r in ig or any(r.startswith(x) for x in ig if x.endswith("/")) or re.search(r"(?i)lock\.|\.lock|\.env|secret|credential|\.min\.", p.name) or (only and not any(fnmatch.fnmatch(r, x) for x in items(only))):
            continue
        t = re.sub(r"(?i)((?:api[_-]?key|secret|token|password)\w*[\"']?\s*[:=]\s*[\"'])[^\"'\s]{12,}", r"\1<hidden>", t)
        k = len(t) // 4
        if n + k > most_tokens:
            left.append(r)
            continue
        n += k
        tr.append(r)
        f = "`" * max(3, max((len(x) for x in re.findall(r"`{3,}", t)), default=0) + 1)
        b.append(f"## {r}\n\n{f}{p.suffix[1:]}\n{t.rstrip()}\n{f}\n")
    if not b:
        raise Bad("no code found there")
    q = free(Path(out).expanduser() if out else d.parent / f"{d.name}-for-ai.md")
    q.write_text(f"# {d.name}\n\n" + "\n".join(f"- {x}" for x in tr) + "\n\n" + "\n".join(b), encoding="utf-8")
    return f"{len(tr)} files, about {n:,} tokens -> {q}" + (f"; left out to stay under the limit: {', '.join(left[:8])}" if left else "")


@cap("Look for the tests that go with a file you changed, and files that have no tests at all.", HAS, folder=PROJ)
def code_untested(folder: str, file: str = ""):
    a = [(rel(p, folder), t) for p, t in src(folder)]
    is_t = lambda r: bool(re.search(r"(^|/)(tests?|__tests__|spec)/|(^|/)test_|[._](test|spec)\.|_test\.", r))
    ts = [(r, t) for r, t in a if is_t(r)]
    k = lambda r: Path(r).stem.split(".")[0]
    if file:
        s = k(file)
        return "\n".join(r for r, t in ts if s in r or re.search(rf"\b{re.escape(s)}\b", t)) or f"no test mentions {s}"
    al = "\n".join(t for _r, t in ts) + " ".join(r for r, _t in ts)
    u = [r for r, t in a if not is_t(r) and DEFN.search(t) and not re.search(rf"\b{re.escape(k(r))}\b", al)]
    return f"{len(u)} of {len(a) - len(ts)} code files are mentioned in no test\n" + "\n".join(u[:60]) if u else "every file is mentioned in a test"


# --- git jobs -----------------------------------------------------------------------------------------

def REPO():
    """A throwaway repository of its own for each example."""
    import shutil
    d = Path(fresh("gitx")())
    shutil.copytree(R(), d / "r")
    return str(d / "r")



def who():
    return ("-c", "user.name=Ada", "-c", "user.email=a@example.com", "-c", "commit.gpgsign=false") if on() else ()


@cap("Take back the last commit but keep all its changes ready to commit again. Refuses if it was already pushed.", "taken back", folder=REPO, **W)
def git_undo_commit(folder: str):
    if git(folder, "branch", "-r", "--contains", "HEAD", ok=True):
        raise Bad("that commit is already on the server; use git_reverse_commit, which undoes it openly")
    m = git(folder, "log", "-1", "--format=%s")
    git(folder, "reset", "--soft", "HEAD~1")
    return f"taken back: {m}. Its changes are still there, staged"


@cap("Add the changes you just made to the last commit, or reword it with message. Refuses if it was already pushed.", "last commit", folder=REPO, message="fix: say hello properly", **W)
def git_fix_last_commit(folder: str, message: str = "", add_changes: bool = True):
    if git(folder, "branch", "-r", "--contains", "HEAD", ok=True):
        raise Bad("that commit is already on the server; make a new commit instead")
    if add_changes:
        git(folder, "add", "-u")
    git(folder, *who(), "commit", "--amend", *(["-m", message] if message else ["--no-edit"]))
    return "last commit is now: " + git(folder, "log", "-1", "--format=%h %s")


@cap("Join the last few commits into one with a new message. Refuses if any was already pushed.", "joined 2", folder=lambda: (lambda d: (git(d, "add", "."), git(d, *who(), "commit", "-qm", "wip"), d)[2])(REPO()), count=2, message="feat: greeting", **W)
def git_join_commits(folder: str, count: int, message: str):
    if count < 2:
        raise Bad("count is 2 or more")
    if git(folder, "status", "--porcelain", "-uno"):
        raise Bad("commit or put aside your changes first")
    if git(folder, "branch", "-r", "--contains", f"HEAD~{count - 1}", ok=True):
        raise Bad("some of those are already on the server")
    keep = git(folder, "rev-parse", "HEAD")
    git(folder, "reset", "--soft", f"HEAD~{count}")
    git(folder, *who(), "commit", "-m", message)
    return f"joined {count} into: {git(folder, 'log', '-1', '--format=%h %s')}\n(the old ones are still at {keep[:10]} if you want them back)"


@cap("The next version number for a project from its commit messages (feat, fix, breaking), and why.", "1.0.1", folder=R)
def git_next_version(folder: str):
    t = git(folder, "describe", "--tags", "--abbrev=0", ok=True)
    ls = git(folder, "log", *([f"{t}..HEAD"] if t else []), "--format=%s%n%b%x00").split("\0")
    if on():
        ls = ["fix: x"]
    ls = [x.strip() for x in ls if x.strip()]
    if not ls:
        return f"nothing new since {t}"
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", t or "")
    a, b, c = (int(x or 0) for x in m.groups()) if m else (0, 0, 0)
    br = [x for x in ls if "BREAKING CHANGE" in x or re.match(r"\w+(\([^)]*\))?!:", x)]
    ft = [x for x in ls if re.match(r"feat", x)]
    v = (a + 1, 0, 0) if br and a else (a, b + 1, 0) if br or ft else (a, b, c + 1)
    return f"{'.'.join(map(str, v))} (now {t or 'no version'}): " + (f"{len(br)} breaking changes" if br else f"{len(ft)} new features" if ft else f"{len(ls)} fixes or small changes")


@cap("Write or refresh CHANGELOG.md from the commits since the last version, sorted into added, fixed and changed.", "first version", folder=REPO, **W)
def git_write_changelog(folder: str, version: str = "Unreleased"):
    t = git(folder, "describe", "--tags", "--abbrev=0", ok=True)
    ls = git(folder, "log", *([f"{t}..HEAD"] if t and not on() else []), "--no-merges", "--format=%s (%h)").splitlines()
    g = defaultdict(list)
    for x in ls:
        m = re.match(r"(\w+)(?:\(([^)]*)\))?!?:\s*(.*)", x)
        k = {"feat": "Added", "fix": "Fixed", "perf": "Faster", "docs": "", "chore": "", "ci": "", "test": "", "style": "", "build": ""}.get(m[1], "Changed") if m else "Changed"
        if k:
            g[k].append(m[3] if m else x)
    if not g:
        raise Bad("there is nothing worth listing since the last version")
    new = f"## {version} - {datetime.now():%Y-%m-%d}\n\n" + "\n".join(f"### {k}\n" + "\n".join(f"- {x}" for x in g[k]) + "\n" for k in ("Added", "Fixed", "Faster", "Changed") if k in g)
    f = P(folder, True) / "CHANGELOG.md"
    old = f.read_text(encoding="utf-8") if f.exists() else "# Changelog\n"
    h, _s, r = old.partition("\n## ")
    if r.startswith("Unreleased"):
        r = r.partition("\n## ")[2]
    f.write_text(f"{h.rstrip()}\n\n{new}" + (f"\n## {r}" if r else ""), encoding="utf-8")
    return new


HOOKS = {"no-secrets": ("pre-commit", "if git diff --cached -U0 | grep -E '^\\+' | grep -qE '(AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{35}|sk-[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{36}|-----BEGIN [A-Z ]*PRIVATE KEY)'; then echo 'A key or password is in this commit. Take it out first.'; exit 1; fi"),
         "no-big-files": ("pre-commit", "for f in $(git diff --cached --name-only --diff-filter=A); do s=$(git cat-file -s \":$f\" 2>/dev/null || echo 0); if [ \"$s\" -gt 5000000 ]; then echo \"$f is over 5 MB\"; exit 1; fi; done"),
         "good-messages": ("commit-msg", "head -1 \"$1\" | grep -qE '^(feat|fix|docs|style|refactor|perf|test|build|ci|chore|revert)(\\([^)]*\\))?!?: .{3,}|^Merge|^Revert' || { echo 'Start the message with feat: fix: docs: or the like'; exit 1; }"),
         "no-main-push": ("pre-push", "b=$(git rev-parse --abbrev-ref HEAD); if [ \"$b\" = main ] || [ \"$b\" = master ]; then echo 'Pushing straight to main is off. Make a branch.'; exit 1; fi")}


@cap("Add a safety check that runs before every commit or push: no-secrets, no-big-files, good-messages or no-main-push. Name none to see which are on.", "no-secrets", folder=REPO, check="no-secrets", **W)
def git_guard(folder: str, check: str = "", remove: bool = False):
    h = Path(git(folder, "rev-parse", "--git-path", "hooks"))
    h = h if h.is_absolute() else P(folder, True) / h
    if not check:
        return "\n".join(f"{'on ' if (h / k[0]).exists() and f'# jan:{n}' in (h / k[0]).read_text(encoding='utf-8') else 'off'}  {n}" for n, k in HOOKS.items())
    if check not in HOOKS:
        raise Bad("check is " + ", ".join(HOOKS))
    n, s = HOOKS[check]
    h.mkdir(parents=True, exist_ok=True)
    f = h / n
    t = f.read_text(encoding="utf-8") if f.exists() else "#!/bin/sh\n"
    if not t.startswith("#!") or ("sh" not in t.splitlines()[0]):
        raise Bad(f"there is already a {n} check written in another language; I will not touch it")
    t = re.sub(rf"# jan:{check}\n.*?# end:{check}\n", "", t, flags=re.S)
    if not remove:
        a, b = t.split("\n", 1)
        t = f"{a}\n# jan:{check}\n{s}\n# end:{check}\n{b}"
    f.write_text(t, encoding="utf-8", newline="\n")
    return f"{check} is {'off' if remove else 'on'} for {P(folder, True).name}"


@cap("Who knows which part of a project best, and parts only one person has ever touched.", "Ada", folder=R)
def git_who_knows(folder: str, part: str = ""):
    t = git(folder, "log", "--no-merges", "-n", "3000", "--format=@%an", "--name-only", "--", *([part] if part else []))
    g, a = defaultdict(Counter), ""
    for x in t.splitlines():
        if x.startswith("@"):
            a = x[1:]
        elif x:
            g["/".join(x.split("/")[:2]) if "/" in x else x][a] += 1
    r = sorted(g.items(), key=lambda x: -sum(x[1].values()))[:30]
    return "\n".join(f"{k}: " + ", ".join(f"{n} ({c})" for n, c in v.most_common(3)) + ("  <- only one person" if len(v) == 1 and len({n for w in g.values() for n in w}) > 1 else "") for k, v in r)


@cap("Work on two branches at once: opens a branch in its own folder beside the project (a worktree), without touching your current work. No branch lists them; remove=true takes one away.", "folder", folder=REPO, branch="old-idea", **W)
def git_second_folder(folder: str, branch: str = "", remove: bool = False):
    if not branch:
        return git(folder, "worktree", "list")
    d = P(folder, True)
    q = d.parent / f"{d.name}-{re.sub(r'[^A-Za-z0-9-]+', '-', branch)}"
    if remove:
        git(folder, "worktree", "remove", str(q))
        return f"removed the folder {q.name}; the branch is still there"
    has = git(folder, "branch", "--list", branch) or git(folder, "branch", "-r", "--list", f"origin/{branch}")
    git(folder, "worktree", "add", *([str(q), branch] if has else ["-b", branch, str(q)]))
    return f"{branch} is in its own folder: {q}"


@cap("Find the commit that broke something: runs your test command on commits between a good one and now, halving each time. Works in a separate copy, so your files are not touched. Runs the command.", "broke", folder=REPO, good="v1.0~1", test="cmd /c findstr hello app.py >nul && exit 1 || exit 0", **E)
def git_find_breaker(folder: str, good: str, test: str, bad: str = "HEAD"):
    import shutil
    import tempfile
    c = git(folder, "rev-list", "--reverse", "--first-parent", f"{good}..{bad}").split()
    if not c:
        raise Bad("there are no commits between those two")
    t = Path(tempfile.mkdtemp(prefix="jan-bisect-")) / "w"
    git(folder, "worktree", "add", "--detach", "-f", str(t), bad)
    end = time.time() + 540

    def fails(h):
        git(t, "checkout", "-q", "--detach", "-f", h)
        try:
            return subprocess.run(test, shell=True, cwd=t, capture_output=True, timeout=max(5, end - time.time()), creationflags=0x08000000).returncode != 0
        except subprocess.TimeoutExpired:
            raise Bad("the test took too long") from None
    try:
        if not fails(c[-1]):
            return f"the test passes at {bad}, so nothing is broken there"
        if fails(git(folder, "rev-parse", good)):
            return f"the test already fails at {good}; choose an older one"
        lo, hi, n = -1, len(c) - 1, 2
        while hi - lo > 1:
            m = (lo + hi) // 2
            n += 1
            lo, hi = (lo, m) if fails(c[m]) else (m, hi)
        return f"broke in: {git(folder, 'log', '-1', '--format=%h %s, %an, %ar', c[hi])}\nfound in {n} runs over {len(c)} commits\n" + git(folder, "show", "--stat", "--format=", c[hi])
    finally:
        git(folder, "worktree", "remove", "--force", str(t), ok=True)
        shutil.rmtree(t.parent, ignore_errors=True)


@cap("Bring a fork up to date with the original project it came from.", None, folder=R, **W)
def git_update_fork(folder: str, original: str = ""):
    r = git(folder, "remote").split()
    if "upstream" not in r:
        if not original:
            raise Bad("give the address of the original project once")
        git(folder, "remote", "add", "upstream", original)
    git(folder, "fetch", "upstream", "--quiet")
    b = git(folder, "rev-parse", "--abbrev-ref", "HEAD")
    if git(folder, "status", "--porcelain", "-uno"):
        raise Bad("commit or put aside your changes first")
    n = git(folder, "rev-list", "--count", f"HEAD..upstream/{b}")
    if n != "0":
        git(folder, "merge", "--ff-only", f"upstream/{b}")
    return f"{b}: {n} new commits from the original"


@cap("A pull request description from the commits and files on this branch, ready to paste.", "What changed", folder=lambda: (lambda d: (git(d, "switch", "-qc", "greet"), git(d, "add", "."), git(d, *who(), "commit", "-qm", "feat: new greeting"), d)[3])(REPO()), base="main")
def git_draft_pr(folder: str, base: str = ""):
    base = base or next((b for b in ("origin/main", "origin/master", "main", "master") if git(folder, "rev-parse", "--verify", "-q", b, ok=True)), "")
    c = git(folder, "log", f"{base}..HEAD", "--reverse", "--no-merges", "--format=%s").splitlines()
    if not c:
        raise Bad(f"this branch has nothing that {base} does not")
    f = [x.split("\t") for x in git(folder, "diff", "--numstat", f"{base}...HEAD").splitlines()]
    a, d = sum(int(x[0]) for x in f if x[0].isdigit()), sum(int(x[1]) for x in f if x[1].isdigit())
    tst = [x[2] for x in f if re.search(r"test|spec", x[2])]
    return f"{re.sub(r'^\w+(\([^)]*\))?!?:\s*', '', c[0]).capitalize() if len(c) == 1 else 'Title: say in one line what this does'}\n\n## What changed\n" + "\n".join(f"- {x}" for x in c) + f"\n\n## Size\n{len(f)} files, +{a} -{d}: " + ", ".join(x[2] for x in sorted(f, key=lambda x: -int(x[0]) if x[0].isdigit() else 0)[:8]) + f"\n\n## Tests\n" + (", ".join(tst) if tst else "No test files were changed. Say how you checked it.") + "\n\n## Look at closely\n- "


# --- databases -----------------------------------------------------------------------------------------

DB = made("t.db")


def db(p):
    import sqlite3
    return sqlite3.connect(f"file:{P(p).as_posix()}?mode=ro", uri=True)


@cap("The full plan of a SQLite database: tables, columns, links between them and row counts, as text and a Mermaid diagram.", "erDiagram", database=DB)
def sqlite_plan(database: str):
    c = db(database)
    try:
        t = [r[0] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
        o, m = [], ["erDiagram"]
        for x in t:
            q = x.replace('"', '""')
            col = c.execute(f'pragma table_info("{q}")').fetchall()
            o.append(f"{x} ({c.execute(f'select count(*) from \"{q}\"').fetchone()[0]:,} rows): " + ", ".join(f"{k[1]} {k[2].lower()}{' key' if k[5] else ''}" for k in col))
            m.append(f"  {re.sub(r'\W', '_', x)} {{\n" + "\n".join(f"    {re.sub(r'\W', '_', k[2]) or 'any'} {re.sub(r'\W', '_', k[1])}" for k in col) + "\n  }")
            for k in c.execute(f'pragma foreign_key_list("{q}")'):
                o.append(f"   {k[3]} points to {k[2]}.{k[4]}")
                m.append(f"  {re.sub(r'\W', '_', k[2])} ||--o{{ {re.sub(r'\W', '_', x)} : {k[3]}")
        return "\n".join(o + [""] + m)
    finally:
        c.close()


@cap("Is a SQLite database healthy? Checks for damage, broken links between tables, missing indexes and wasted room.", "no damage", database=DB)
def sqlite_checkup(database: str):
    c = db(database)
    try:
        o = []
        r = c.execute("pragma integrity_check").fetchone()[0]
        o.append("no damage" if r == "ok" else f"DAMAGED: {r[:200]}")
        f = c.execute("pragma foreign_key_check").fetchall()
        o += [f"{len(f)} rows point at something that is gone, first in {f[0][0]}"] if f else []
        w, n, z = (c.execute(f"pragma {x}").fetchone()[0] for x in ("freelist_count", "page_count", "page_size"))
        o += [f"{size(w * z)} of {size(n * z)} is empty; VACUUM would give it back"] if w * z > 1e6 else []
        for (t,) in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall():
            ix = {k[2] for i in c.execute(f'pragma index_list("{t}")').fetchall() for k in c.execute(f'pragma index_info("{i[1]}")')}
            for k in c.execute(f'pragma foreign_key_list("{t}")').fetchall():
                if k[3] not in ix:
                    o.append(f"{t}.{k[3]} has no index, so joins on it are slow")
        return "\n".join(o)
    except Exception as e:
        raise Bad(f"it cannot be read: {e}") from None
    finally:
        c.close()


@cap("What differs between two SQLite databases: tables, columns and how many rows were added, changed or removed.", "the same", first=DB, second=DB)
def sqlite_compare(first: str, second: str):
    a, b = db(first), db(second)
    try:
        s = lambda c: {r[0]: [k[1] for k in c.execute(f'pragma table_info("{r[0]}")')] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'").fetchall()}
        x, y, o = s(a), s(b), []
        o += [f"only in the first: table {t}" for t in x if t not in y] + [f"only in the second: table {t}" for t in y if t not in x]
        for t in x:
            if t not in y:
                continue
            if x[t] != y[t]:
                o.append(f"{t}: columns differ ({', '.join(set(x[t]) ^ set(y[t])) or 'order'})")
                continue
            pk = [k[1] for k in a.execute(f'pragma table_info("{t}")') if k[5]] or x[t][:1]
            i = [x[t].index(k) for k in pk]
            f = lambda c: {tuple(r[j] for j in i): hash(r) for r in c.execute(f'select * from "{t}" limit 500000')}
            p, q = f(a), f(b)
            n = (len(q.keys() - p.keys()), sum(p[k] != q[k] for k in p.keys() & q.keys()), len(p.keys() - q.keys()))
            if any(n):
                o.append(f"{t}: {n[0]} rows added, {n[1]} changed, {n[2]} removed")
        return "\n".join(o) or "they are the same"
    finally:
        a.close()
        b.close()


@cap("Every table of a SQLite database as CSV files in a folder.", "1 tables", database=DB, folder=lambda: str(room() / "csvs"), **W)
def sqlite_to_csv(database: str, folder: str = ""):
    import csv
    d = Path(folder).expanduser() if folder else P(database).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    c = db(database)
    try:
        t = [r[0] for r in c.execute("select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
        for x in t:
            r = c.execute(f'select * from "{x}"')
            with open(d / f"{re.sub(r'[^A-Za-z0-9 _-]', '_', x)}.csv", "w", newline="", encoding="utf-8-sig") as f:
                w = csv.writer(f)
                w.writerow([k[0] for k in r.description])
                w.writerows(r)
        return f"{len(t)} tables in {d}"
    finally:
        c.close()


# --- trying APIs ----------------------------------------------------------------------------------------

def API():
    from .webkeep import SITE
    return SITE() + "api"


@cap("Save an API request under a name, with what the answer should be, so it can be run again. expect is lines like: status 200, json ok = true, contains hello, under 500 ms. Use {{NAME}} for keys kept in environment variables.", "saved", name="health", url=API, expect="status 200\njson ok = true", **W)
def api_save(name: str, url: str, method: str = "GET", headers: str = "", body: str = "", expect: str = "status 200"):
    if re.search(r"(?i)(bearer|key|token|password)\s*[:=]?\s*[\"']?[A-Za-z0-9_\-.]{20,}", headers + url):
        raise Bad("do not save the key itself; put it in an environment variable and write {{MY_KEY}} here")
    try:
        T.edit("api-calls", name, lambda r: None)
    except Bad:
        pass
    T.put("api-calls", name=name, url=url, method=method.upper(), headers=headers, body=body, expect=expect)
    return f"saved {name}: {method.upper()} {url}"


def fill(s):
    def f(m):
        if m[1] not in os.environ:
            raise Bad(f"{m[1]} is not set in your environment")
        return os.environ[m[1]]
    return re.sub(r"\{\{(\w+)\}\}", f, s)


def dig(j, path):
    for k in re.findall(r"\w+", path):
        j = j[int(k)] if isinstance(j, list) else j[k]
    return j


def call(r):
    import httpx
    t = time.perf_counter()
    h = dict((a.strip(), b.strip()) for a, _s, b in (x.partition(":") for x in lines(fill(r["headers"])) if ":" in x))
    if r["body"] and not any(k.lower() == "content-type" for k in h):
        h["Content-Type"] = "application/json" if r["body"].lstrip()[:1] in "{[" else "application/x-www-form-urlencoded"
    try:
        x = httpx.request(r["method"], fill(r["url"]), headers=h, content=fill(r["body"]) or None, timeout=30, follow_redirects=True)
    except httpx.HTTPError as e:
        return None, 0, [f"no answer ({type(e).__name__})"]
    ms, bad = (time.perf_counter() - t) * 1000, []
    for e in lines(r["expect"]):
        e = e.strip()
        try:
            if m := re.match(r"status (\d+)", e):
                ok = x.status_code == int(m[1])
            elif m := re.match(r"json (\S+)\s*(=|!=|>|<|exists)\s*(.*)", e):
                v = dig(x.json(), m[1])
                w = m[3].strip()
                ok = True if m[2] == "exists" else (json.dumps(v) if not isinstance(v, str) else v) == w if m[2] == "=" else str(v) != w if m[2] == "!=" else float(v) > float(w) if m[2] == ">" else float(v) < float(w)
            elif m := re.match(r"contains (.+)", e):
                ok = m[1] in x.text
            elif m := re.match(r"under (\d+)", e):
                ok = ms < int(m[1])
            else:
                continue
        except (ValueError, KeyError, IndexError, TypeError):
            ok = False
        if not ok:
            bad.append(e)
    return x, ms, bad


AS = lambda: api_save("health", API(), expect="status 200\njson ok = true")


@cap("Run one saved API request, or all of them, and check each answer against what was expected.", "pass", name="health", _=AS, **E)
def api_run(name: str = "", show: bool = False, _=None):
    r = [x for x in T.rows("api-calls") if name.lower() in x["name"].lower()]
    if not r:
        raise Bad("no saved request is called that; save one with api_save")
    o = []
    for x in r:
        a, ms, bad = call(x)
        o.append(f"{'FAIL' if bad else 'pass'}  {x['name']}  {a.status_code if a is not None else '-'}  {ms:.0f} ms" + (f"\n      wanted: {'; '.join(bad)}" if bad else "") + (f"\n{a.text[:3000]}" if show and a is not None else ""))
    return "\n".join(o)


@cap("The API requests you have saved, or delete one.", "health", _=AS, **W)
def api_saved(delete: str = "", _=None):
    if delete:
        return f"deleted {T.edit('api-calls', delete, lambda r: None)['name']}"
    return "\n".join(f"{x['name']}: {x['method']} {x['url']}" for x in T.rows("api-calls")) or "none saved yet"


@cap("How an API or page of yours holds up when many people use it at once: speed at each step and where errors start. Only for servers you own; at most 20 at once.", "answers", url=API, people=3, seconds=1, i_own_it=True, **E)
def api_load_test(url: str, people: int = 10, seconds: int = 10, i_own_it: bool = False):
    from concurrent.futures import ThreadPoolExecutor

    import httpx
    if not i_own_it:
        raise Bad("run this only against a server that is yours; say so with i_own_it=true")
    n, s = max(1, min(people, 20)), max(1, min(seconds, 30))
    end = time.time() + s

    def go(_i):
        t = []
        with httpx.Client(timeout=15) as c:
            while time.time() < end:
                a = time.perf_counter()
                try:
                    k = c.get(url).status_code
                    t.append((0, k, time.perf_counter() - a))
                except httpx.HTTPError:
                    t.append((0, 0, time.perf_counter() - a))
        return t
    with ThreadPoolExecutor(n) as ex:
        r = [x for v in ex.map(go, range(n)) for x in v]
    d = sorted(x[2] * 1000 for x in r)
    e = Counter(x[1] for x in r if not 200 <= x[1] < 400)
    return f"{len(r)} answers in {s} s from {n} at once: {len(r) / s:.0f} a second\nhalf within {d[len(d) // 2]:.0f} ms, 95% within {d[int(len(d) * .95)]:.0f} ms, slowest {d[-1]:.0f} ms\n" + ("errors: " + ", ".join(f"{k or 'no answer'} x{v}" for k, v in e.items()) if e else "no errors")


SERVERS = {}


@cap("Start a pretend API from a JSON file or text, for building an app before the real server exists: GET, POST, PUT and DELETE on each list. Runs on this PC only. stop=true ends it.", "http://127.0.0.1", data='{"users":[{"id":1,"name":"Ada"}]}', port=0, **E)
def pretend_api(data: str = "", port: int = 4000, stop: bool = False):
    import http.server
    import threading
    if stop:
        for s in SERVERS.values():
            s.shutdown()
            s.server_close()
        n = len(SERVERS)
        SERVERS.clear()
        return f"stopped {n}"
    try:
        d = json.loads(data if data.lstrip()[:1] in "{[" else P(data).read_text(encoding="utf-8"))
    except ValueError:
        raise Bad("that is not valid JSON") from None
    if not isinstance(d, dict):
        d = {"items": d}
    lock = threading.Lock()

    class H(http.server.BaseHTTPRequestHandler):
        def go(self):
            from urllib.parse import parse_qsl, urlparse
            u = urlparse(self.path)
            p = [x for x in u.path.split("/") if x]
            b = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            c, r, m = 200, None, self.command
            with lock:
                try:
                    j = json.loads(b) if b else {}
                except ValueError:
                    j, c, r = {}, 400, {"error": "that body is not JSON"}
                if r is not None:
                    pass
                elif not p:
                    r = {k: f"/{k}" for k in d}
                elif p[0] not in d:
                    c, r = 404, {"error": "no such list"}
                elif not isinstance(d[p[0]], list):
                    r = d[p[0]]
                elif len(p) == 1:
                    if m == "POST":
                        j.setdefault("id", max([x.get("id", 0) for x in d[p[0]] if isinstance(x.get("id"), int)] or [0]) + 1)
                        d[p[0]].append(j)
                        c, r = 201, j
                    else:
                        r = [x for x in d[p[0]] if all(str(x.get(k)) == v for k, v in parse_qsl(u.query))]
                else:
                    x = next((x for x in d[p[0]] if str(x.get("id")) == p[1]), None)
                    if x is None:
                        c, r = 404, {"error": "not found"}
                    elif m == "DELETE":
                        d[p[0]].remove(x)
                        r = x
                    else:
                        if m in ("PUT", "PATCH"):
                            x.update(j)
                        r = x
            self.send_response(c)
            for k, v in (("Content-Type", "application/json"), ("Access-Control-Allow-Origin", "*"), ("Access-Control-Allow-Headers", "*"), ("Access-Control-Allow-Methods", "*")):
                self.send_header(k, v)
            self.end_headers()
            self.wfile.write(json.dumps(r).encode() if m != "OPTIONS" else b"")
        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = do_OPTIONS = go

        def log_message(self, *a):
            pass
    try:
        s = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    except OSError:
        raise Bad(f"port {port} is taken; choose another") from None
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True, name="pretend-api").start()
    a = f"http://127.0.0.1:{s.server_port}"
    if on():
        import httpx
        r = httpx.post(a + "/users", json={"name": "Bo"}).json()
        s.shutdown()
        s.server_close()
        return f"{a} {r}"
    SERVERS[s.server_port] = s
    return f"running at {a}\n" + "\n".join(f"{a}/{k}" for k in d) + "\nchanges last until it stops"


CAUGHT = []


@cap("Catch a webhook or any request on this PC to see exactly what is sent. Start it, point the sender at it, then call again with show=true. stop=true ends it.", "http://127.0.0.1", port=0, **E)
def catch_requests(port: int = 4100, show: bool = False, stop: bool = False):
    import http.server
    import threading
    if show:
        return "\n\n".join(CAUGHT[-10:]) or "nothing has arrived yet"
    if stop:
        s = SERVERS.pop("catch", None)
        if s:
            s.shutdown()
            s.server_close()
        return "stopped" if s else "it was not running"

    class H(http.server.BaseHTTPRequestHandler):
        def go(self):
            b = self.rfile.read(int(self.headers.get("Content-Length") or 0)).decode("utf-8", "replace")
            try:
                b = json.dumps(json.loads(b), indent=1)
            except ValueError:
                pass
            CAUGHT.append(f"{datetime.now():%H:%M:%S} {self.command} {self.path}\n" + "\n".join(f"  {k}: {v if k.lower() not in ('authorization', 'cookie') else v[:12] + '...'}" for k, v in self.headers.items()) + (f"\n{b[:4000]}" if b else ""))
            del CAUGHT[:-50]
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"ok")
        do_GET = do_POST = do_PUT = do_PATCH = do_DELETE = go

        def log_message(self, *a):
            pass
    try:
        s = http.server.ThreadingHTTPServer(("127.0.0.1", port), H)
    except OSError:
        raise Bad(f"port {port} is taken; choose another") from None
    threading.Thread(target=s.serve_forever, daemon=True, name="catch").start()
    a = f"http://127.0.0.1:{s.server_port}"
    if on():
        s.shutdown()
        s.server_close()
    else:
        SERVERS["catch"] = s
    return f"waiting at {a} (this PC only; for senders on the internet run: cloudflared tunnel --url {a})"


@cap("Read a HAR file saved from the browser's network tab: slowest and heaviest requests, errors, and calls to other companies.", "requests", path=lambda: (lambda p: (p.write_text(json.dumps({"log": {"entries": [{"time": 812, "request": {"method": "GET", "url": "https://a.test/x"}, "response": {"status": 500, "content": {"size": 2000}}}]}})), str(p))[1])(room() / "a.har"))
def har_read(path: str):
    try:
        e = json.loads(P(path).read_text(encoding="utf-8-sig"))["log"]["entries"]
    except (ValueError, KeyError):
        raise Bad("that is not a HAR file") from None
    r = [(x["time"], x["response"]["content"].get("size") or 0, x["response"]["status"], x["request"]["method"], x["request"]["url"][:120]) for x in e]
    b = [x for x in r if x[2] >= 400 or x[2] == 0]
    from urllib.parse import urlparse
    h = Counter(urlparse(x[4]).hostname for x in r)
    return f"{len(r)} requests, {size(sum(x[1] for x in r))}\nslowest\n" + "\n".join(f"  {x[0]:.0f} ms  {x[3]} {x[4]}" for x in sorted(r, reverse=True)[:8]) + "\nheaviest\n" + "\n".join(f"  {size(x[1])}  {x[4]}" for x in sorted(r, key=lambda x: -x[1])[:5]) + ("\nfailed\n" + "\n".join(f"  {x[2]}  {x[3]} {x[4]}" for x in b[:15]) if b else "\nnone failed") + "\nservers: " + ", ".join(f"{k} ({n})" for k, n in h.most_common(12))


@cap("What an API offers, read from its OpenAPI or Swagger file or address: every call, what it needs and an example curl.", "GET /pets", source=lambda: (lambda p: (p.write_text('{"openapi":"3.0.0","info":{"title":"Pets"},"servers":[{"url":"https://a.test"}],"paths":{"/pets":{"get":{"summary":"All pets","parameters":[{"name":"limit","in":"query"}]}}}}'), str(p))[1])(room() / "oa.json"))
def openapi_read(source: str, words: str = ""):
    import yaml
    from .webcheck import fetch
    t = fetch(source).text if source.startswith("http") else P(source).read_text(encoding="utf-8")
    try:
        j = yaml.safe_load(t)
        ps = j["paths"]
    except (yaml.YAMLError, KeyError, TypeError):
        raise Bad("that is not an OpenAPI file") from None
    b = (j.get("servers") or [{"url": ("https://" + j["host"] + j.get("basePath", "")) if "host" in j else ""}])[0]["url"]
    o = []
    for p, v in ps.items():
        for m, k in v.items():
            if m in ("get", "post", "put", "patch", "delete") and words.lower() in f"{p} {k.get('summary', '')} {k.get('operationId', '')}".lower():
                a = ", ".join(f"{x['name']}{'*' if x.get('required') else ''}" for x in k.get("parameters", []) if "name" in x)
                o.append(f"{m.upper()} {p}  {k.get('summary', '')}" + (f"\n   takes {a}" if a else "") + ("\n   takes a body" if "requestBody" in k else ""))
    return f"{j.get('info', {}).get('title', 'API')}: {len(o)} calls at {b or '?'}\n" + "\n".join(o[:80]) + ("\n* must be given" if any("*" in x for x in o) else "")


@cap("Pick values out of JSON (a file or text) with a path like users[*].name or items[0].price; [*] means every one and ..name finds a key anywhere.", "Ada", data='{"users":[{"name":"Ada"},{"name":"Bo"}]}', path="users[*].name")
def json_pick(data: str, path: str):
    try:
        j = json.loads(data if data.lstrip()[:1] in '{["' else P(data).read_text(encoding="utf-8-sig"))
    except ValueError as e:
        raise Bad(f"that is not valid JSON: {e}") from None

    def deep(x, k):
        if isinstance(x, dict):
            for a, b in x.items():
                if a == k:
                    yield b
                yield from deep(b, k)
        elif isinstance(x, list):
            for b in x:
                yield from deep(b, k)
    cur = [j]
    for dd, k, i in re.findall(r"(\.\.)?([\w$-]+)|\[(\*|-?\d+)\]", path.lstrip("$.") if not path.startswith("..") else path):
        n = []
        for x in cur:
            try:
                n += deep(x, k) if dd else [x[k]] if k else (list(x.values()) if isinstance(x, dict) else x) if i == "*" else [x[int(i)]]
            except (KeyError, IndexError, TypeError):
                continue
        cur = n
    return "\n".join(x if isinstance(x, str) else json.dumps(x, ensure_ascii=False) for x in cur[:300]) or "nothing is at that path"


@cap("Follow what a log file says over time: errors by hour, new kinds of error since a time ago, and the most common messages with numbers left out.", "ERROR", path=lambda: (lambda p: (p.write_text("2026-12-23 10:00:01 ERROR db 12 failed\n2026-12-23 11:00:01 ERROR db 13 failed\n2026-12-23 11:00:02 INFO ok\n"), str(p))[1])(room() / "x.log"))
def log_patterns(path: str):
    g, h, ex = Counter(), Counter(), {}
    with open(P(path), encoding="utf-8", errors="replace") as f:
        for i, x in enumerate(f):
            if i > 3000000:
                break
            m = re.search(r"\d{4}-\d\d-\d\d[T ]\d\d", x)
            bad = re.search(r"\b(ERROR|FATAL|CRITICAL|Exception|Traceback|panic|WARN(?:ING)?)\b", x)
            if bad and m:
                h[m[0]] += bad[1][:4] != "WARN"
            k = re.sub(r"0x[0-9a-f]+|\b[0-9a-f]{8,}\b|\d+", "#", re.sub(r"^[\[\]\d\-T:., Z+]+", "", x.strip()))[:140]
            g[(bad[1] if bad else "", k)] += 1
            ex.setdefault(k, i + 1)
    b = [(n, k) for k, n in g.items() if k[0]]
    top = max(h.values(), default=1) or 1
    return "problems, most common first\n" + ("\n".join(f"{n:6}  {k[1]}  (first at line {ex[k[1]]})" for n, k in sorted(b, reverse=True)[:20]) or "  none") + ("\nerrors by hour\n" + "\n".join(f"{t}  {'#' * max(1, round(30 * n / top)) if n else ''} {n}" for t, n in sorted(h.items())[-30:]) if h else "") + "\nmost common lines\n" + "\n".join(f"{n:6}  {k[1]}" for k, n in g.most_common(6))
