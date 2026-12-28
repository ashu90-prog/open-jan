"""Looking in on a video: which one, how far, and its screen."""
import asyncio, json, os, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, ".")
from assistant.caps import filmwatch as W
bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond; print(("ok   " if cond else "FAIL ") + name, extra if not cond else "")
v = Path(tempfile.mkdtemp()) / "Videos"; one = v / "2026-12-25 1503 A ghat in Varanasi"; two = v / "2026-12-25 1518 A Roblox short"; film = v / "2026-12-25 1513 Why the sky is blue"
for p in (one, two, film): p.mkdir(parents=True)
ok("the newest, or the one named", W.latest(v) == two and W.latest(v, "the varanasi video") == one and W.latest(v, "video") == two and W.latest(v / "no") is None)
ok("planning", "planned" in W.stage(two)); (two / "compositions").mkdir(); (two / "index.html").write_text("x"); (two / "compositions" / "a.html").write_text("x")
ok("building", "built (1 so far)" in W.stage(two, time.time() - 600) and W.stage(two, time.time() - 600).startswith("10 minutes")); (two / ".hyperframes/artifacts/snapshots").mkdir(parents=True); ok("checking", "checked" in W.stage(two))
(two / ".hyperframes/render-outputs.json").write_text("{}"); ok("rendering", "rendered to MP4" in W.stage(two))
for r, _, fs in os.walk(two):
    for f in fs: os.utime(Path(r) / f, (time.time() - 1200,) * 2)
ok("a long silence is said", "20 minutes" in W.stage(two)); (two / "a.mp4").write_bytes(b"0" * 30000); ok("finished", "MP4 is written" in W.stage(two))
(film / "film.json").write_text(json.dumps({"parts": [1, 2]})); (film / "parts").mkdir(); (film / "parts/01.mp4").write_text("x"); ok("a film in parts", "1 of 2 parts" in W.stage(film))
for n in ("01", "02"): (film / "work" / n).mkdir(parents=True); (film / "work" / n / "index.html").write_text("x"); time.sleep(.05)
ok("its last part is shown", W.project(film) == film / "work" / "02" and W.project(one) is None)
opened = []; W.webbrowser = types.SimpleNamespace(open=lambda u: opened.append(u) or True); W.hyperframes = lambda: ["x"]
W._ask = lambda *a, **k: {"studioUrl": "http://127.0.0.1:3003/?hf_key=SECRET", "serverUrl": "http://127.0.0.1:3003"}; ok("the screen opens, its key is not told", "SECRET" not in W.show(two) and opened)
W._ask = lambda *a, **k: {"studioUrl": "https://evil.example/"}
try: W.show(two); ok("only this PC's address is opened", False)
except OSError: ok("only this PC's address is opened", len(opened) == 1)
# a Blender film in numbers
b = v / "2026-12-25 1717 Lies"; b.mkdir(); t0 = time.time() - 600
ok("numbers: planning", W.progress(b, t0, 45)["step"] == "Planning the shots"); (b / "shots" / "s1" / "frames").mkdir(parents=True); (b / "shots" / "s1" / "scene.py").write_text("x")
ok("numbers: building", W.progress(b, t0, 45)["step"] == "Building the scenes")
for i in range(100):
    f = b / "shots" / "s1" / "frames" / f"{i:05d}.png"; f.write_bytes(b"x"); os.utime(f, (t0 + 2 * i,) * 2)
p = W.progress(b, t0, 45); ok("numbers: rendering, with the time left", (p["step"], p["done"], p["total"]) == ("Rendering", 100, 2700) and abs(p["left"] - 5200) < 60, p)
ok("numbers: pictures of an earlier try do not count", W.progress(b, time.time() + 5, 45)["done"] == 0); ok("a speed test is not the render", not W.rendering(b, t0 + 150) and W.rendering(b, t0))
ok("said in words", "100 pictures" in W.stage(b, t0), W.stage(b, t0)); (film / "film.json").write_text(json.dumps({"parts": [{}, {}, {}]})); ok("numbers: parts", W.progress(film, t0)["total"] == 3)
# Stop ends what the job started too
async def stops():
    from assistant.executors.runner import AgentRunner as R
    import psutil
    kid = "import subprocess,sys,time; p=subprocess.Popen([sys.executable,'-c','import time;time.sleep(60)']); print(p.pid,flush=True); time.sleep(60)"
    pr = await asyncio.create_subprocess_exec(sys.executable, "-c", kid, stdout=asyncio.subprocess.PIPE); n = int(await pr.stdout.readline())
    await R._terminate(R.__new__(R), pr); end = time.time() + 15
    while psutil.pid_exists(n) and time.time() < end: await asyncio.sleep(.1)      # Windows needs a moment on a busy PC; the child itself would live for 60 s
    return not psutil.pid_exists(n)
ok("Stop ends the render as well", asyncio.run(stops()))
print("all checks passed" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
