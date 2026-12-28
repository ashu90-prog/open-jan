"""Lessons, learning from talk, the focus guard, audio files, and phrases that are always misheard. No network."""
import asyncio, json, os, sys, tempfile, time, types
from pathlib import Path
sys.path.insert(0, ".")
from assistant.brain.learn import Learner, checked
from assistant.brain.tutor import Tutor, question
from assistant.memory.store import Store
from assistant.tools.builtin.lessonpack import Guard, pulled, write_mp3
from assistant.voice.lexicon import build
bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond; print(("ok   " if cond else "FAIL ") + name, extra if not cond else "")

tmp = Path(tempfile.mkdtemp(prefix="learnmore-")); (tmp / "logs").mkdir()
class App:
    def __init__(s, replies):
        s.cfg = {"paths.logs": str(tmp / "logs"), "identity.owner": "Sam", "identity.name": "Jan"}; s.live = True
        s.store = Store(tmp / "logs" / f"t{time.time_ns()}.db"); s.notes = []; s.asked = []
        s.bus = types.SimpleNamespace(emit=lambda *a, **k: None); s.vault = types.SimpleNamespace(append_daily=s.notes.append)
        async def say(model, msgs, limit, tokens, heat=.4):
            s.asked.append((model, msgs)); return replies.pop(0) if replies else ""
        s.duo = types.SimpleNamespace(_say=say, talker="jan-talk"); s.tutor = Tutor(s)

# -- lessons
T = Tutor(App([])); T.d = {}
for q, t in {"teach me photosynthesis": "photosynthesis", "Jan, teach me about ohm's law step by step": "ohm's law", "let's learn trigonometry": "trigonometry", "tutor me on mole concept please": "mole concept",
             "mujhe refraction sikhao": "refraction", "give me a lesson on the French Revolution": "the French Revolution"}.items(): ok("starts: " + q, T._topic(q) == t, T._topic(q))
for q in ("teach me something today", "what is photosynthesis", "explain ohm's law", "let's study together", "open brave", "stop", "help me understand this error", "teach me a trick"): ok("no lesson: " + q, not T.takes(q))

async def lesson():
    a = App(["Plants make food. What do they need for it?\nMARK: none | |", "Yes, light. What gas goes in?\nMARK: right | inputs of photosynthesis | light, water and carbon dioxide",
             "Not quite. Hint: we breathe it out. Which gas?\n**MARK:** wrong | gas taken in | Plants take in carbon dioxide.", "", "Close. Which part of the leaf?MARK: part|stomata|Gas enters through stomata."])
    t = a.tutor; s = await t.turn("teach me photosynthesis")
    ok("first message, mark hidden", "MARK" not in s and "need for it?" in s and t.on, s)
    ok("answers belong to the lesson", t.takes("sunlight") and t.takes("it moves water up") and t.takes("i don't know"))
    ok("orders do not", not any(t.takes(q) for q in ("open brave", "remind me to call at 6", "play some music", "Jan, close chrome", "what's the time", "how much ram is free right now", "when is my exam")) and t.takes("what is a medium") and t.takes("is it the storage of energy"))
    await t.turn("sunlight"); s = await t.turn("oxygen"); ok("marks kept", [m["m"] for m in t.d["marks"]] == ["right", "wrong"] and "MARK" not in s, t.d["marks"])
    s = await t.turn("carbon"); ok("one model silent, the next answers", "Which part" in s and a.asked[-1][0] == "jan-worker", s)
    ok("the strip", t.public() == {"topic": "photosynthesis", "marks": ["right", "wrong", "part"]}, t.public())
    s = await t.turn("wait what"); ok("nobody answers: said so, turn not lost", "Say that again" in s and t.d["talk"][-1][0] == "assistant")
    ok("survives a restart", Tutor(a).on)
    s = await t.turn("end lesson"); cards = json.loads((tmp / "state" / "flashcards.json").read_text(encoding="utf-8"))["default"]
    ok("the end", "1 of 3 right" in s and "stomata" in s and not t.on, s); ok("cards from what wobbled", [c["q"] for c in cards] == ["What gas goes in?", "Which gas?"], cards); ok("daily note", len(a.notes) == 1)
    ok("after it, talk is talk", not t.takes("sunlight") and not t.takes("stop")); s = await t.turn("continue the lesson"); ok("picked up again", t.on and "Which part" in s, s)
    t.d["last"] = time.time() - 3000; ok("lets go by itself", not t.on)
asyncio.run(lesson()); ok("question found", question("Good. **Why** is it so? \n\n*Answer in your own words. x*") == "Why is it so?")

# -- learning from talk
said = ["my chemistry board exam is on 3 march btw", "i am building a startup for school notes", "open youtube", "i really like short answers with examples"]
F = lambda k, v, q: {"key": k, "value": v, "quote": q}
ok("true facts kept", checked([F("chemistry exam", "3 march", "chemistry board exam is on 3 march"), F("startup", "building a startup for school notes", "i am building a startup for school notes")], said) == [("chemistry exam", "3 march"), ("startup", "building a startup for school notes")])
for n, f in {"made-up quote": F("city", "Delhi", "i live in delhi now"), "value not in the quote": F("goal", "wants to be a doctor", "i really like short answers"), "secret": F("password", "short answers", "i really like short answers"), "not a dict": "x", "two words": F("app", "youtube", "open youtube")}.items():
    ok("dropped: " + n, checked([f], said) == [], checked([f], said))
async def learn():
    a = App([json.dumps([F("chemistry exam", "3 march", said[0]), F("answer style", "short answers with examples", said[3])])]); a.store.remember("chemistry exam", "5 march", source="told me to remember", confidence=1.0)
    for i in range(30): a.store.add_turn("user", f"old test message number {i}")
    L = Learner(a); (tmp / "state" / "learned.json").write_text(json.dumps({"id": 30}))
    ok("too little: no model call", await L.look() == 0 and not a.asked)
    for s in [*said, "my password is hunter22 ok", "haan theek hai"]: a.store.add_turn("user", s)
    n = await L.look(); f = {x.key: (x.value, x.source) for x in a.store.facts(limit=50)}
    ok("learned one", n == 1 and f["answer style"][0] == "short answers with examples", f); ok("what was told stays", f["chemistry exam"][0] == "5 march")
    ok("secret and old talk never sent", "hunter22" not in a.asked[0][1][1].content and "old test" not in a.asked[0][1][1].content); ok("not read twice", await L.look() == 0 and len(a.asked) == 1)
asyncio.run(learn())

# -- drifting
for t, w in {"Funny cats - YouTube - Brave": "YouTube", "Instagram": "Instagram", "Class 10 Physics Light one shot - YouTube": "", "Refraction of light - YouTube": "", "main.py - Visual Studio Code": "", "Buy shoes | Myntra": "Myntra", "Chapter 4.pdf": ""}.items(): ok(f"window: {t}", pulled(t, "refraction") == w, pulled(t, "refraction"))
g, now, told = Guard("maths"), 1000.0, []
for i in range(60):
    now += 10; told.append(g.look("Reels - Instagram", now, 10))
ok("a nudge after half a minute, then rarely", [i for i, x in enumerate(told) if x] == [2, 26, 50], [i for i, x in enumerate(told) if x]); ok("summary", "10 min" in g.summary() and "Instagram" in g.summary(), g.summary())
g = Guard(); [g.look("Instagram" if i % 3 == 0 else "Notes", i * 10.0, 10) for i in range(5)]; ok("a quick look is no drift", "whole time" in g.summary())

# -- the sound file
import numpy as np
p = write_mp3(tmp / "x.mp3", np.sin(np.arange(24000 * 3) * .05).astype(np.float32) * .4, 24000); ok("sound file is an mp3", p.suffix == ".mp3" and 8000 < p.stat().st_size < 60000, (p, p.stat().st_size))
import av
with av.open(str(p)) as f: ok("and plays 3 s", abs(f.duration / 1e6 - 3) < .2, f.duration)

# -- hearing
lx = build()
for h, w in {"open not five": "open Notepad", "open note pad": "open Notepad", "open what's up": "open WhatsApp", "play spot if i": "play Spotify", "open cloud code": "open Claude Code", "open nine router": "open 9Router", "Brave Pimentra column": "Brave pe Myntra kholo",
             "Break the Myntra pilot": "Brave pe Myntra kholo", "मिंट्रा खोलो": "Myntra खोलो", "एमज़ांग खोलो": "Amazon खोलो"}.items(): ok("heard: " + h, lx.correct(h).strip(" .") == w, lx.correct(h))
for s in ("what's up", "hey what's up with the exam", "add a column to the sheet", "the pilot landed safely", "break the problem into parts", "cloud storage is full", "I got five marks", "give me a brief", "what color is it", "note the date", "spot the error", "who is the pilot"):
    ok("left alone: " + s, lx.correct(s) == s, lx.correct(s))
for h, w in {"open mentor in brave": "open Myntra in brave", "launch spotifi": "launch Spotify", "search red dress on mintra": "search red dress on Myntra", "open flip cart": "open Flipkart"}.items(): ok("heard: " + h, lx.correct(h) == w, lx.correct(h))
import glob, re
t = {x.strip() for f in glob.glob("tests/cases/*") for l in open(f, encoding="utf-8", errors="ignore") for x in l.split("|") if 3 <= len(x.split()) <= 14 and x.isascii() and not re.search(r"[{}()=_<>\\]", x)}
t = {" ".join(x.split()) for x in t}; hurt = [(x, lx.correct(x)) for x in t if lx.correct(x).lower() != x.lower()]; ok(f"{len(t)} correct sentences stay as they were said", len(t) > 300 and len(hurt) <= 2, hurt[:8])
# -- videos made of code
from assistant.brain.duo import role_for
for q in ("make a 6 second wide video purely with code: a glowing procedural ocean at night", "make me a 20 second reel about gravity with shaders", "create a video about photosynthesis with code", "animate the word JAN", "ek video banao gravity par", "make a podcast from my notes"): ok("goes to the tools: " + q, role_for(q) == "do", role_for(q))
for q in ("how do I make a video", "who made the first film", "should I make a video about my startup"): ok("a question: " + q, role_for(q) != "do", role_for(q))
from assistant.tools.builtin import videopack as V
class Reg:
    def __init__(s): s.t = {}
    def tool(s, n, *a): return lambda f: s.t.setdefault(n, f)
    async def call(s, n, a): pass
async def film(makes):
    told, asked, job = [], [], types.SimpleNamespace(id="j", agent="claude-video", status="running", result="VIDEO: none - the shader did not compile", elapsed=70)
    async def launch(agent, prompt, cwd):
        asked.append((agent, prompt, Path(cwd)))
        if makes: (Path(cwd) / "x.mp4").write_bytes(b"0" * 30000)
        else: (Path(cwd) / "x.mp4").write_bytes(b"0")
        job.status = "done"; return job
    async def tell(t, about): told.append(t)
    ctx = types.SimpleNamespace(cfg={"paths.jobs": str(tmp / "jan")}, runner=types.SimpleNamespace(specs={}, jobs={}, launch=launch), assistant=types.SimpleNamespace(duo=types.SimpleNamespace(_tell=tell))); r = Reg()
    V.register_videos(r, ctx); V.find_ffmpeg = lambda: "ffmpeg"; V.SKILL = Path(__file__)
    out = await r.t["make_video"]("a glowing ocean: waves & foam?", "shader, texture", 8, "vertical"); await ctx.assistant._video_watch
    return out, asked, told, ctx
out, asked, told, ctx = asyncio.run(film(True)); ok("video: brief is complete", out.ok and "shader, texture" in asked[0][1] and "1080x1920" in asked[0][1] and "about 8 seconds" in asked[0][1], asked); ok("video: told where it is", "ready" in told[0] and "x.mp4" in told[0], told)
ok("video: approvals are not skipped", not any("dangerously" in c or "bypass" in c for c in ctx.runner.specs["claude-video"].command))
out, asked, told, ctx = asyncio.run(film(False)); ok("video: a failure is said, with the reason", "did not get finished" in told[0] and "did not compile" in told[0], told)
from assistant.tools.builtin.videopack import own_words
st = Store(tmp / "logs" / "own.db"); st.add_turn("user", "make a video of Milo. Narrator says: And my feet left the ground."); st.add_turn("user", "how is the weather"); oc = types.SimpleNamespace(assistant=types.SimpleNamespace(store=st))
got = own_words(oc, "A story about Milo"); ok("the maker gets the owner's own words", "And my feet left the ground." in got and "word for word" in got and "weather" not in got, got)
ok("nothing twice, and nothing invented", own_words(oc, "Make a video of Milo. Narrator says: And my feet left the ground.") == "" and own_words(types.SimpleNamespace(), "x") == "")
async def saved(state):
    from assistant.caps import filmwatch as W
    told, did, job = [], [], types.SimpleNamespace(id="s", agent="claude-video", status="running", result="Running the final check, then rendering:", elapsed=5400)
    async def launch(agent, prompt, cwd): (Path(cwd) / "index.html").write_text("<html>"); job.status = state; return job
    async def tell(t, about): told.append(t)
    def fake(place, out, ffmpeg=""): did.append(place); out.write_bytes(b"0" * 30000); return ""
    old, W.render = W.render, fake
    ctx = types.SimpleNamespace(cfg={"paths.jobs": str(tmp / f"sv{state}")}, runner=types.SimpleNamespace(specs={}, jobs={}, launch=launch), assistant=types.SimpleNamespace(duo=types.SimpleNamespace(_tell=tell))); r = Reg(); V.register_videos(r, ctx)
    await r.t["make_video"]("a red kite", "", 8, "wide"); await ctx.assistant._video_watch; W.render = old; return told, did
told, did = asyncio.run(saved("done")); ok("built scenes are rendered when the maker stops early", len(did) == 1 and "rendering them myself" in told[0] and "is ready" in told[1] and "without the last check" in told[1], told)
told, did = asyncio.run(saved("killed")); ok("a stopped video is not rendered after all", not did and "did not get finished" in told[-1], told)
async def change():
    told, asked, job = [], [], types.SimpleNamespace(id="k", agent="claude-video", status="running", result="", elapsed=70); box = tmp / "chg"; new = b"1" * 40000
    async def launch(agent, prompt, cwd):
        asked.append(prompt); f = Path(cwd) / "Aarti.mp4"
        if new: f.write_bytes(new); os.utime(f, (time.time() + 60,) * 2)
        job.status = "done"; return job
    async def tell(t, about): told.append(t)
    ctx = types.SimpleNamespace(cfg={"paths.jobs": str(box)}, runner=types.SimpleNamespace(specs={}, jobs={}, launch=launch), assistant=types.SimpleNamespace(duo=types.SimpleNamespace(_tell=tell))); r = Reg(); V.register_videos(r, ctx)
    none = await r.t["change_video"]("brighter"); from assistant.brain.jobs import Desk
    d = Desk(ctx).folder() / "Videos" / "2026-12-25 1503 Aarti"; d.mkdir(parents=True); (d / "Aarti.mp4").write_bytes(b"0" * 30000); os.utime(d / "Aarti.mp4", (time.time() - 900,) * 2)
    out = await r.t["change_video"]("make the priests real people", "aarti"); await ctx.assistant._video_watch; kept = list((d / "versions").glob("*.mp4"))
    ok("change: the order, the name and the old version are kept", not none.ok and out.ok and "real people" in asked[0] and '"Aarti.mp4"' in asked[0] and len(kept) == 1 and kept[0].read_bytes()[:1] == b"0" and "changed video is ready" in told[0], (none, out, told))
    new = b""; os.utime(d / "Aarti.mp4", (time.time() - 900,) * 2); job.status = "running"; await r.t["change_video"]("darker"); await ctx.assistant._video_watch; ok("change: the old film is not sold as the new one", "did not get finished" in told[1], told)
    ctx.runner.jobs["z"] = types.SimpleNamespace(agent="claude-video", status="running", cwd=str(d), started=time.time() - 300); ok("change: not while it is being made", not (await r.t["change_video"]("x")).ok); ok("its state can be told", "5 minutes" in ctx.assistant.video_state(), ctx.assistant.video_state())
asyncio.run(change())
for q in ("change the video, make the sky darker", "improve the varanasi video", "fix the music in my film"): ok("goes to the tools: " + q, role_for(q) == "do", role_for(q))
ok("video names end well", [V.title(x) for x in ("a glowing procedural ocean at night with waves", "why the sky is blue: sunlight", "?!")] == ["A glowing procedural ocean at night", "Why the sky is blue", "Video"], V.title("a glowing procedural ocean at night with waves"))
ok("times are said plainly", (V.spell(40), V.spell(120), V.spell(200)) == ("40 minutes", "2 hours", "3.3 hours"))
# -- Auto is remembered by the window, and only by the window
from assistant.kernel.config import load_config
from assistant.ui.server import *
from assistant.ui import server as US
async def auto():
    (tmp / "state").mkdir(exist_ok=True)
    def fresh():
        c = load_config(None); c._d["paths"]["logs"] = str(tmp / "logs"); return c
    from assistant.kernel.config import overlay_file
    c = fresh(); f = overlay_file(c._d); ok("the test writes to its own settings", str(f).startswith(str(tmp)), f)
    if not str(f).startswith(str(tmp)): return
    kinds = [v for v in vars(US).values() if isinstance(v, type) and hasattr(v, "approve") and hasattr(v, "start")]; W = kinds[0]
    async def post(w, value):
        r, wr = await asyncio.open_connection("127.0.0.1", w.port); b = json.dumps({"key": "permissions.auto_approve", "value": value}).encode()
        wr.write(f"POST /setting HTTP/1.1\r\nx-token: {w.token}\r\nContent-Type: application/json\r\nContent-Length: {len(b)}\r\n\r\n".encode() + b); await wr.drain(); out = await r.read(); wr.close(); return b'"ok": true' in out
    async def window(remembered):
        c = fresh(); c.set("ui.auto_remembered", remembered); w = W(types.SimpleNamespace(cfg=c, live=False), port=8931); await w.start(); return c, w
    kept = lambda: json.loads(f.read_text(encoding="utf-8")).get("ui.auto_remembered") if f.exists() else None
    c, w = await window(False); ok("Auto is off at first", not c.get("permissions.auto_approve")); ok("switched on, and kept", await post(w, True) and c.get("permissions.auto_approve") is True and kept() is True, kept()); w._server.close()
    c, w = await window(True); ok("on again after a restart", c.get("permissions.auto_approve") is True); ok("switched off, and kept off", await post(w, False) and c.get("permissions.auto_approve") is False and kept() is False, kept()); w._server.close()
    c = fresh(); c.set("ui.auto_remembered", True); ok("a script still asks", not c.get("permissions.auto_approve"))
asyncio.run(auto())

# -- long films: planned, made in parts, repaired, continued, joined (real ffmpeg, small pictures)
from assistant.brain import film as FM
from assistant.caps import filmjoin as J
import importlib, subprocess
def clip(p, secs, size="320x180", colour="red", sound=True):
    a = ["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={colour}:s={size}:r=25:d={secs}"] + (["-f", "lavfi", "-i", f"sine=frequency=440:duration={secs}"] if sound else []) + ["-pix_fmt", "yuv420p", "-shortest", str(p)]
    subprocess.run(a, check=True)
import os, glob as _g
if not __import__("shutil").which("ffmpeg"):
    for b in _g.glob(os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Packages\Gyan.FFmpeg*\**\bin"), recursive=True): os.environ["PATH"] = b + os.pathsep + os.environ["PATH"]
async def long_film(script, seconds=60):
    """script(prompt, folder, tries) plays Claude Code."""
    box = Path(tempfile.mkdtemp(prefix="film-", dir=tmp)); told, tries = [], []
    async def launch(agent, prompt, cwd):
        tries.append(prompt); st, res = script(prompt, Path(cwd), tries); return types.SimpleNamespace(id="x", status=st, result=res)
    a = types.SimpleNamespace(cfg={}, runner=types.SimpleNamespace(launch=launch, cloud=types.SimpleNamespace(helpers=lambda: [])))
    async def tell(t): told.append(t)
    return a, box, told, tries, tell
PARTS = [{"n": i, "title": f"P{i}", "seconds": 20, "what": "x", "starts": "a", "ends": "b"} for i in (1, 2, 3)]
def number(prompt): return int(re.search(r"make part (\d+)", prompt)[1])
def good(prompt, folder, tries):
    n = number(prompt); clip(folder / "parts" / f"{n:02d}.mp4", 2, *[("320x180", "red", True), ("640x360", "blue", False), ("180x320", "green", True)][n - 1]); return "done", "PART: ready"
ORDER = {"what": "gravity", "style": "", "seconds": 60, "count": 3, "shape": "16:9, 320x180", "sound": True, "name": "Gravity"}
async def _parts(cfg, what, seconds, count, shape, style): return {"bible": "one look for all", "parts": PARTS}
async def _plan(cfg, folder, what, *x, **k): planned.append(what); folder.mkdir(parents=True, exist_ok=True); (folder / "PLAN.md").write_text(what)
planned = []; FM.director.parts, FM.director.plan = _parts, _plan
async def films():
    a, box, told, tries, tell = await long_film(good); out = await FM.Film(a, box, ORDER).make(tell); got = J.probe(out)
    ok("long film joined from unlike parts", abs(got["seconds"] - 6) < .4 and (got["width"], got["height"]) == (320, 180) and got["sound"], got); ok("the parts stay, the scraps go", len(list((box / "parts").glob("*.mp4"))) == 3 and not (box / "joined").exists())
    ok("each part once, planned first", len(tries) == 3 and "planned in 3 parts" in told[0] and len(planned) == 3 and "one look for all" in planned[0], (len(tries), told)); ok("later parts look at the one before", "parts/01.mp4" in tries[1])
    def limited(prompt, folder, tries): return ("failed", "You've hit your usage limit, resets 8pm") if "make part 2" in prompt and len(tries) < 3 else good(prompt, folder, tries)
    a, box, told, tries, tell = await long_film(limited)
    try: await FM.Film(a, box, ORDER).make(tell); ok("a limit pauses", False)
    except FM.Paused as e: ok("a limit pauses", "limit" in str(e))
    ok("found again", FM.unfinished(box.parent)[0] == box); k = len(tries); out = await FM.Film(a, box).make(tell); ok("goes on from part 2", out.exists() and ["make part 1" in t for t in tries[k:]].count(True) == 0 and len(tries) - k == 2, len(tries) - k); ok("finished is finished", box not in FM.unfinished(box.parent))
    def clumsy(prompt, folder, tries): return ("done", "PART: none - shader error") if "make part 3" in prompt and "earlier try" not in prompt else good(prompt, folder, tries)
    a, box, told, tries, tell = await long_film(clumsy); out = await FM.Film(a, box, ORDER).make(tell); ok("a bad part is repaired once", out.exists() and "shader error" in tries[-1])
    def broken(prompt, folder, tries): return "done", "PART: none - no GPU"
    a, box, told, tries, tell = await long_film(broken)
    try: await FM.Film(a, box, ORDER).make(tell); ok("two failures stop it", False)
    except RuntimeError as e: ok("two failures stop it, with the reason", "part 1" in str(e) and "no GPU" in str(e) and len(tries) == 2, e)
asyncio.run(films())
(tmp / "p.json").write_text(json.dumps(PARTS)); ok("lengths are fitted", sum(p["seconds"] for p in FM.check_plan(tmp / "p.json", 90)) == 90)
try: FM.check_plan(tmp / "p.json", 600); ok("a plan far too short is refused", False)
except ValueError: ok("a plan far too short is refused", True)
(tmp / "bad.mp4").write_bytes(b"not a film")
try: J.join([tmp / "bad.mp4"], tmp / "o.mp4"); ok("a broken part is named", False)
except RuntimeError: ok("a broken part is refused", not (tmp / "o.mp4").exists())
ok("the skill has the same joiner", not (Path.home() / ".claude/skills/long-video").exists() or (Path.home() / ".claude/skills/long-video/scripts/join.py").read_bytes() == Path("assistant/caps/filmjoin.py").read_bytes())
for q in ("make a 5 minute video about black holes", "continue the video", "join these clips into one", "merge my videos"): ok("goes to the tools: " + q, role_for(q) == "do", role_for(q))

from assistant.executors.runner import AgentRunner, AgentSpec
async def big_line():
    r = AgentRunner({"paths.logs": str(tmp / "logs")}); prog = "import json;print(json.dumps({'type':'user','x':'A'*3000000}));print(json.dumps({'type':'result','result':'VIDEO: fine'}))"
    r.specs["t"] = AgentSpec(name="t", probe="python", description="", command=[sys.executable, "-c", prog], stream="ndjson", text_keys=["result"], timeout=30); j = await r.launch("t", "x", str(tmp))
    for _ in range(200):
        if j.status not in ("starting", "running"): break
        await asyncio.sleep(.1)
    ok("a picture in the agent's output does not break the job", j.status == "done" and j.result == "VIDEO: fine", (j.status, j.result)); ok("and does not fill the log", Path(j.log_path).stat().st_size < 10000)
asyncio.run(big_line())

# -- Roblox shorts: a yes from the owner between the stages
from assistant.tools.builtin import robloxpack as RB
async def roblox():
    box = Path(tempfile.mkdtemp(prefix="rbx-", dir=tmp)); told, asked = [], []
    async def launch(agent, prompt, cwd):
        asked.append(prompt); v = Path(cwd) / re.search(r"This video lives in (.+?)\.\n", prompt)[1]; await asyncio.sleep(.02)
        if "STAGE 1" in prompt: (v / "script.md").write_text(f"In this town, nobody blinks. {len(asked)}")
        elif "STAGE 2" in prompt: (v / "place1.mp4").write_bytes(b"x")
        else: (v / (json.loads((v / "short.json").read_text())["name"] + ".mp4")).write_bytes(b"x")
        return types.SimpleNamespace(id="r", status="done", result="STAGE: ready")
    async def tell(t, about): told.append(t)
    ctx = types.SimpleNamespace(cfg={"paths.jobs": str(box)}, runner=types.SimpleNamespace(launch=launch, specs={}, jobs={}), assistant=types.SimpleNamespace(duo=types.SimpleNamespace(_tell=tell))); r = Reg(); RB.register_roblox(r, ctx); RB.SKILL = Path(__file__)
    start, answer = r.t["make_roblox_short"], r.t["roblox_short_answer"]; done = lambda: ctx.assistant._roblox_task
    out = await start("In this town nobody is allowed to blink"); again = await start("another"); await done(); ok("roblox: script shown, one at a time", out.ok and not again.ok and "nobody blinks" in told[0] and "Shall I go on" in told[0], told)
    ok("roblox: no yes, no next stage", not (await answer()).ok and len(asked) == 1); await answer(changes="make the ending funnier"); await done(); ok("roblox: a change repeats the stage", "STAGE 1" in asked[1] and "ending funnier" in asked[1])
    RB.studio_mcp = lambda: ""; out = await answer(approved=True); ok("roblox: says what is missing", not out.ok and "Roblox Studio is needed" in str(out) and len(asked) == 2, out)
    RB.studio_mcp = lambda: "C:/S/StudioMCP.exe"; import assistant.tools.builtin.videopack as _v; _v.find_ffmpeg = lambda: "ffmpeg"; out = await answer(); await done(); ok("roblox: goes on after the install", out.ok and "STAGE 2" in asked[2] and "place1.mp4" in told[-1] and "build the small toolkit first" in asked[2], out)
    await answer(approved=True); await done(); ok("roblox: finished", "finished" in told[-1] and not (await answer(approved=True)).ok, told[-1])
asyncio.run(roblox())
for q in ("make a roblox short about a town where nobody blinks", "continue the roblox short", "make a youtube short about my school"): ok("goes to the tools: " + q, role_for(q) == "do", role_for(q))

# -- photos and videos in answers
from assistant.tools.builtin import showpack as SH
(tmp / "Pictures" / "Goa").mkdir(parents=True); pic = tmp / "Pictures" / "Goa" / "beach (1).jpg"; pic.write_bytes(b"x"); (tmp / "Pictures" / "notes.txt").write_text("x")
ok("only media files, only this PC", SH.allowed(str(pic)) and not any(SH.allowed(x) for x in (str(tmp / "Pictures" / "notes.txt"), r"\\server\share\a.jpg", "//server/a.jpg", "a.jpg", str(tmp / "no.jpg"), "C:\\Windows\\win.ini", "")))
ok("own pictures by word", SH.own("my goa photos", SH.PICTURES, 0, 4, [tmp / "Pictures"]) == [pic] and not SH.own("paris", SH.PICTURES, 0, 4, [tmp / "Pictures"]))
from assistant.voice.manager import _speakable
line = SH.shown([pic], ["The [beach]"]); ok("caption is safe", line == f"![The beach]({pic})", line); ok("pictures are not read out", _speakable("Here it is.\n" + line).strip() == "Here it is.", _speakable("Here it is.\n" + line))
print("all checks passed" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
