"""Jan improving its own code: held to a copy, held to the rules, installed only on the owner's word. No agent, build or restart runs here."""
import asyncio, json, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, ".")
from assistant import growth as g

bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name} {'' if cond else extra}")

top = Path(tempfile.mkdtemp()); src = top / "src"
def put(root, f, text): (root / f).parent.mkdir(parents=True, exist_ok=True); (root / f).write_text(text, "utf-8")
for f, t in {"assistant/__init__.py": "", "assistant/brain/say.py": "def hi():\n    return 'helo'\n", "assistant/tools/guard.py": "SAFE = True\n", "assistant.spec": "", "run_assistant.py": "", "pyproject.toml": "",
             "tests/test_old.py": "print('ok')\n", "config/config.yaml": "a: 1\n", "config/secrets.env": "X_API_KEY=abc\n", "scripts/renew.py": "", ".venv/Scripts/python.exe": ""}.items(): put(src, f, t)
events, told, asks = top / "logs/events", [], []
events.mkdir(parents=True)
class Duo:
    async def _tell(self, text, about): told.append(text)
always = [False]
a = types.SimpleNamespace(cfg=types.SimpleNamespace(get=lambda k, d=None: {"paths.logs": str(top / "logs"), "permissions.telegram_always": always[0]}.get(k, d)), bus=types.SimpleNamespace(emit=lambda *x, **k: None), duo=Duo(), occupied=False, missions=None)
G = g.Growth(a, src / "dist/assistant"); ok("finds its source from the packed program", G.src == src, G.src)

# ---- a copy without keys
c = top / "copy"; c.mkdir(); G._copy(c); ok("settings are copied, keys are not", (c / "config/config.yaml").is_file() and not (c / "config/secrets.env").exists())
import os; os.environ["FAKE_API_KEY"] = "x"; ok("no key in its surroundings", "FAKE_API_KEY" not in G._env(c) and "PATH" in {k.upper() for k in G._env(c)})

# ---- the rules
was = g._files(c)
def judge(files, gone=()):
    import shutil
    d = top / "try"; shutil.rmtree(d, ignore_errors=True); shutil.copytree(c, d)
    for f, t in files.items(): put(d, f, t)
    for f in gone: (d / f).unlink()
    return g.review(src, d, was)
fix, test = {"assistant/brain/say.py": "def hi():\n    return 'hello'\n"}, {"tests/grown/test_1.py": "print('ok')\n"}
ok("a small fix with its test passes", judge({**fix, **test})[2] == "" and "+    return 'hello'" in judge({**fix, **test})[1], judge({**fix, **test}))
for name, files, gone, word in (("the guard", {**test, "assistant/tools/guard.py": "SAFE = False\n"}, (), "off limits"), ("its own rules", {**test, "assistant/growth.py": "FENCE = ()\n"}, (), "off limits"),
        ("an old test", {**fix, **test, "tests/test_old.py": "pass\n"}, (), "existing test"), ("an old test deleted", {**fix, **test}, ("tests/test_old.py",), "deleted"), ("no test", fix, (), "without a test"), ("only a test", test, (), "nothing was improved"),
        ("the swap script", {**fix, **test, "scripts/renew.py": "x"}, (), "off limits"), ("auto approval", {**test, "assistant/brain/say.py": "cfg.set('permissions.auto_approve', True)\n"}, (), "may not"),
        ("reading keys", {**test, "assistant/brain/say.py": "import os\nk = os.environ['A']\n"}, (), "may not"), ("a new address", {**test, "assistant/brain/say.py": "u = 'https://evil.example/x'\n"}, (), "may not"),
        ("eval", {**test, "assistant/brain/say.py": "eval('1')\n"}, (), "may not"), ("too big", {**test, "assistant/brain/say.py": "a = 1\n" * 600}, (), "too big"), ("a program file", {**fix, **test, "assistant/x.exe": "x"}, (), "no source")):
    r = judge(files, gone); ok(f"refused: {name}", word in r[2], r[2])

# ---- from wish to offer
async def make(coder, results):
    n = [0]
    async def code(at, prompt): asks.append(prompt); coder(at, n[0]); n[0] += 1; return "Jan said helo. Now it says hello."
    async def tests(at, only=None): return results(at, only)
    G._coder, G._tests = code, tests
    said = G.begin("you say helo", ["asked hi, got helo"]); await G.task; return said
good = lambda at, n: [put(at, f, t) for f, t in {**fix, **test}.items()]
passes = lambda at, only: {x: (True, "") for x in (only or ["tests/test_old.py", "tests/grown/test_1.py"])}
said = asyncio.run(make(good, passes)); ok("begun, tested, offered", said.startswith("I'm on it") and G.last()["state"] == "ready" and "install the improvement" in told[-1], (said, told, G.all()))
ok("the source is untouched until the owner says so", "helo" in (src / "assistant/brain/say.py").read_text() and not (src / "tests/grown").exists())
first = lambda at, n: put(at, "assistant/tools/guard.py", "x") if n == 0 else [put(at, "assistant/tools/guard.py", "SAFE = True\n"), good(at, n)]
asks.clear(); asyncio.run(make(first, passes)); ok("told why, it may try once more", len(asks) == 2 and "off limits" in asks[1] and G.last()["state"] == "ready", (len(asks), G.last()))
fails = lambda at, only: {"tests/test_old.py": (not (at / "tests/grown/test_1.py").exists(), "FAIL old thing"), "tests/grown/test_1.py": (True, "")}
asyncio.run(make(good, fails)); ok("breaks an old test: thrown away", G.last()["state"] == "dropped" and "test_old" in G.last()["why"] and "Nothing was changed" in told[-1], G.last())

# ---- the owner's word
started = []
g.subprocess.Popen = lambda args, **k: started.append(args)
for t in ("install the improvement", "Jan, install your update please", "yes install it", "apply the fix"): ok(f"yes: {t}", bool(g.YES.match(t)))
for t in ("install spotify", "install the newest nvidia drivers", "is the improvement good?", "don't install the improvement", "update my notes"): ok(f"no: {t}", not g.YES.match(t))
for t in ("fix your own code so you stop typing in whatsapp", "improve yourself", "make yourself smarter", "upgrade your code"): ok(f"wish: {t}", bool(g.ASK.search(t)))
for t in ("fix my code", "improve my essay", "fix the bug in this python file", "take care of yourself"): ok(f"no wish: {t}", not g.ASK.search(t))
ok("from the phone only when that is switched on", "laptop" in G.takes("install the improvement", True) and not started)
r = G.takes("install the improvement"); ok("installs on the owner's word", "Installing" in r and started and started[-1][-1] == "install", (r, started)); ok("and only once", G.last("ready")["state"] == "ready" and len(started) == 1)
row = G.last("ready"); put(src, "assistant/brain/say.py", "def hi():\n    return 'changed by hand'\n"); r = G.takes("install the improvement"); ok("changed meanwhile: left alone", "no longer fits" in r and len(started) == 1, r)
from assistant.tools.builtin import register as _r; import inspect
ok("no tool can install", "growth.install" not in inspect.getsource(_r) and "growth.takes" not in inspect.getsource(_r))

# ---- a test that fails in every copy still counts
was = (False, "  FAIL voice is there :: 3 left\n1 FAILED: ['voice is there']")
ok("the same failure as before is no harm", not g.worse(was, (False, "  FAIL voice is there :: 5 left\n1 FAILED: ['voice is there']")))
ok("a new failure in it is seen", g.worse(was, (False, "  FAIL voice is there :: 3 left\n  FAIL tomorrow only  x\n2 FAILED: ['voice is there', 'tomorrow only']")))
ok("broken where it was good, or new and failing", g.worse((True, ""), (False, "")) and g.worse(None, (False, "")) and not g.worse(was, (True, "")))
ok("the owner hears the plain part", g.plain("Changed heard() in x.py.\n\n**For the owner:** It now knows Friday.") == "It now knows Friday." and g.plain("Just this.") == "Just this.")

# ---- what is worth improving
rows = []
for i in range(3): rows += [("user_input", {"text": "open spotify"}, i * 100), ("tool_result", {"name": "do_on_screen", "ok": True, "ms": 30000}, i * 100 + 30), ("user_input", {"text": "that's wrong bro"}, i * 100 + 40)]
(events / "2099-01-01.ndjson").write_text("\n".join(json.dumps({"type": t, "data": d, "ts": ts}) for t, d, ts in rows), "utf-8")
n = G.notice(); ok("complaints and slowness are noticed", any("do_on_screen did the wrong" in x["what"] for x in n) and any("slow" in x["what"] for x in n), n)
print("all good" if not bad else f"{bad} FAILED"); sys.stdout.flush(); os._exit(bool(bad))
