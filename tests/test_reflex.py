"""Desktop control: eyes and hands together, the right program only, and no "stopped" while music plays.
No real key, window or player is touched: Windows' answers are faked."""
import asyncio, sys, tempfile, threading, time, types
from pathlib import Path
sys.path.insert(0, ".")
from assistant.desktop import input_win as win, media, monitors, operator as op, play, reflex, stage, tier2_uia as t2
from assistant.desktop.tier2_uia import Control

bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name} {'' if cond else extra}")

keys = []
win._send = lambda *a: keys.append(a)

# ---- what a sentence means
for s, want in {
    "Open Spotify and play hanuman chalisa": ("play", "hanuman chalisa"), "Stop it now": ("it", ""), "It's not stopped bro": ("still", ""),
    "Still not stopped you have to press space or smth": ("still", ""), "Still nothing": ("still", ""), "gaana band karo": ("stop", ""), "stop the music": ("stop", ""),
    "spotify pe tum hi ho chala do": ("play", "tum hi ho"), "play Shape of You by Ed Sheeran on spotify please": ("play", "Shape of You by Ed Sheeran"),
    "play my KsHana playlist": ("play", "my KsHana playlist"), "next song": ("next", ""), "agla gaana chalao": ("next", ""), "what's playing": ("what", ""), "resume": ("go", ""),
    "play chess with me": None, "stop the server": None, "stop the research": None, "stop talking": None, "Open spotify": None, "play a game": None,
    "open spotify and play despacito and then close brave": None, "how do I stop procrastinating": None, "stop the video render": None, "next week plan": None}.items():
    ok(f"means: {s[:50]}", play.asked(s) == want, play.asked(s))

# ---- players: said only when true
class Raw:
    def __init__(self, status=4, title="Song A", obeys=True): self.s, self.t, self.obeys, self.source_app_user_model_id = status, title, obeys, "Spotify.exe"
    def get_playback_info(self): return types.SimpleNamespace(playback_status=self.s)
    def try_get_media_properties_async(self): return types.SimpleNamespace(get=lambda: types.SimpleNamespace(title=self.t, artist="X"))
    def _to(self, s):
        if self.obeys: self.s = s
        return types.SimpleNamespace(get=lambda: True)
    def try_pause_async(self): return self._to(5)
    def try_stop_async(self): return self._to(3)
    def try_play_async(self): return self._to(4)
    def try_skip_next_async(self): self.t = "Song B"; return self._to(4)
now = [Raw()]
media._sessions = lambda: now
media._manager = types.SimpleNamespace(get_current_session=lambda: now[0])
media.loud = lambda: []
t = time.perf_counter(); r = media.pause(); ok("pause: done and checked", r[0] and now[0].s == 5 and "Paused" in r[1], r); ok("in well under a second", time.perf_counter() - t < .3)
r = media.pause(); ok("already paused is said so", r[0] and "already paused" in r[1], r)
r = media.resume(); ok("resume", r[0] and now[0].s == 4, r); r = media.skip(); ok("next names the new song", r[0] and "Song B" in r[1], r)
now[:] = [Raw(obeys=False)]; keys.clear()
r = media.pause(); ok("a player that ignores it: not called stopped", not r[0] and "still playing" in r[1], r); ok("the stop key was tried too", bool(keys))
play._last.update(what="play", at=time.time())
ok("'Stopped.' while it plays is caught", "still playing" in play.untrue("Stopped.", "Stop it now"), play.untrue("Stopped.", "Stop it now"))
ok("'Done.' as well", bool(play.untrue("Done.", "still not stopped, press space")))
ok("other work is not touched by that", not play.untrue("Done.", "add milk to my list"))
now[:] = [Raw(5)]; ok("true answers pass", not play.untrue("Paused.", "stop the music"))
play._last.update(what="", at=0)
ok("'stop it' without music is not about music", play.wants("stop it") is None); ok("'next' alone neither", play.wants("next") is None)
now[:] = [Raw(4)]; ok("'stop it' with music is", play.wants("stop it") == ("it", ""))

# ---- choosing the song
def page(q, *rows):
    out = [Control(1, "Play Old List", "Button", (0, 0, 9, 9)), Control(2, "Play", "Button", (0, 0, 9, 9)), Control(3, f"Search for {q} | Spotify", "Group", (0, 0, 9, 9))]
    for i, (n, by) in enumerate(rows):
        out += [Control(0, n, "DataItem", (0, 0, 9, 9)), Control(0, by, "Hyperlink", (0, 0, 9, 9))] + [Control(0, "Play" if not i else f"Play {n}", "Button", (0, 0, 9, 9))] + ([Control(0, by, "Hyperlink", (0, 0, 9, 9))] if i else [])
    return out
pick = lambda q, *rows: play.best(page(q, *rows), q)[1]
ok("no lofi nobody asked for", pick("hanuman chalisa", ("Hanuman Chalisa (Lofi)", "Rasraj"), ("Shree Hanuman Chalisa", "Hariharan"), ("Bernie's Chalisa", "K")) == "Shree Hanuman Chalisa")
ok("the film song, not a longer name", pick("kesariya", ('Kesariya (From "Brahmastra")', "Pritam"), ("Kesariya Balam - Folk Fusion", "mame khan")).startswith("Kesariya (From"))
ok("the artist counts", pick("shape of you by ed sheeran", ("Shape of You", "Some Cover Band"), ("Shape of You", "Ed Sheeran")) == "Shape of You" and play.best(page("x", ("Shape of You", "Some Band"), ("Shape of You", "Ed Sheeran")), "shape of you by ed sheeran")[3].name != "Play")
ok("lofi when asked", pick("hanuman chalisa lofi", ("Hanuman Chalisa (Lofi)", "R"), ("Shree Hanuman Chalisa", "H")) == "Hanuman Chalisa (Lofi)")
ok("nonsense fits nothing", play.best(page("zzz", ("Something Else", "Y")), "qwxyz blorp")[0] < .4)
ok("spelt as heard", play.fits("Hanuman Chalisa", "", "hanuman chaleesa") > .8)

# ---- the accident of 28 December: Spotify is meant, WhatsApp has the keyboard
stage._Cfg.beside = False
SPOT, WHATS = 501, 502
front = [WHATS]
stage.front = lambda: front[0]; stage.root = lambda h: h; stage.pid_of = lambda h: {SPOT: 11, WHATS: 22}.get(h, 33); reflex.program = lambda h: {SPOT: "Spotify", WHATS: "WhatsApp"}.get(h, "")
stage._rect = lambda h: (0, 0, 100, 100); stage.look = lambda h=0: b""
monitors.focus = lambda h: False
t2.has_password_field = lambda: False
import assistant.desktop.operator as _o; _o._typing_target_ok = lambda: (True, "Edit 'Search or start a new chat'")
def refused(f):
    keys.clear()
    try: f(); return False
    except reflex.WrongPlace: return not keys
ok("no text into WhatsApp", refused(lambda: reflex.write("Spotify", SPOT))); ok("nor through the old way", refused(lambda: t2.write("Spotify", None, SPOT)))
ok("no key into WhatsApp", refused(lambda: reflex.press("space", SPOT))); ok("no Start menu", refused(lambda: reflex.press("win", SPOT)))
def comes(h): front[0] = h; return True
monitors.focus = comes; keys.clear(); reflex.press("enter", SPOT); ok("with the right one in front it goes through", len(keys) == 2 and front[0] == SPOT, len(keys))

# ---- eyes and hands side by side
screen = {"rows": [Control(1, "Open", "Button", (0, 0, 9, 9))]}
looks = []
def see(hwnd=None, max_items=0, use_cache=True, **k): looks.append(threading.current_thread().name); time.sleep(.01); return list(screen["rows"])
t2.enumerate_controls = see
did = []
def use(c, h=None, b="left", n=1):
    did.append((c.name, time.perf_counter()))
    if c.name == "Open": threading.Timer(.15, lambda: screen.update(rows=[Control(1, "Save", "Button", (0, 0, 9, 9))])).start()
    if c.name == "Save": screen["rows"] = [Control(1, "All saved", "Text", (0, 0, 9, 9))]
    return "pressed"
t2.use = use
r = reflex.run(SPOT, [reflex.Do("click", "Open"), reflex.Do("click", "Save", then="all saved")])
ok("two steps, each when its target is there", r.ok and [d[0] for d in did] == ["Open", "Save"], r); ok("begun the moment it showed", .14 < did[1][1] - did[0][1] < .35, did[1][1] - did[0][1])
ok("read by its own thread", set(looks) == {"eye-look"}, set(looks))
r = reflex.run(SPOT, [reflex.Do("click", "Delete everything", wait=.2)]); ok("nothing there: nothing pressed", not r.ok and len(did) == 2, r)
time.sleep(.1); n = len(looks); time.sleep(.3); ok("the eye closes after the work", len(looks) == n, len(looks) - n)

# ---- the operator: plan once, check the end, know it next time
home = Path(tempfile.mkdtemp())
(home / "logs").mkdir()
class A:
    cfg = types.SimpleNamespace(get=lambda k, d=None: {"paths.logs": str(home / "logs")}.get(k, d)); bus = types.SimpleNamespace(emit=lambda *a, **k: None); failures = None; router = types.SimpleNamespace()
plans, asked_n = [], [0]
async def ask(self, prompt): asked_n[0] += 1; return plans.pop(0)
op.Operator._ask_fast = ask
op.__dict__["VisionTier"] = None
import assistant.desktop.tier3_vision as v3; v3.VisionTier = lambda a: types.SimpleNamespace(available=True)
stage.settle = lambda *a, **k: True
monitors.find_window = lambda q: None; reflex.bring = lambda app, most=0: (stage.work_on(SPOT), SPOT)[1]; reflex.window_of = lambda a: SPOT
reflex.named_app = lambda g: "editor" if "editor" in g else ""
stage.user32 = types.SimpleNamespace(IsWindow=lambda h: True, WindowFromPoint=lambda p: 0, GetWindow=lambda *a: 0)
def fresh(): screen["rows"] = [Control(1, "Open", "Button", (0, 0, 9, 9)), Control(2, "Close", "Button", (0, 0, 9, 9))]; did.clear(); stage.begin()
run = lambda g, **k: asyncio.run(op.Operator(A()).run(g, **k))
fresh(); plans[:] = ['{"steps":[{"action":"click","id":2,"name":"Open"},{"action":"click","name":"Save"},{"action":"done","sees":"All saved","why":"saved"}]}']
r = run("in editor open the file and save it"); ok("one plan, also for a button that comes later", r.done and [d[0] for d in did] == ["Open", "Save"] and asked_n[0] == 1, (r.report(), did)); ok("a wrong number is put right by the name", did and did[0][0] == "Open")
fresh(); r = run("in editor open the file and save it"); ok("second time: no model at all", r.done and asked_n[0] == 1 and len(did) == 2, (asked_n, r.report()))
fresh(); plans[:] = ['{"steps":[{"action":"click","id":1,"name":"Open"},{"action":"done","sees":"Printed","why":"printed"}]}', '{"steps":[{"action":"fail","why":"there is no printer here"}]}']
r = run("in editor print it twice and staple it"); ok("'done' is checked, not believed", not r.done and "printer" in r.reason, r.report())
fresh(); plans[:] = ['{"steps":[{"action":"press","combo":"win"},{"action":"type","text":"Spotify"}]}', '{"steps":[{"action":"fail","why":"needs another app"}]}', '{"steps":[{"action":"fail","why":"x"}]}']
keys.clear(); v3.VisionTier = lambda a: types.SimpleNamespace(available=False)
r = run("in editor do the thing and the other"); ok("win and typing into the wrong app never happen", not keys and not r.done, (len(keys), r.report()))
v3.VisionTier = lambda a: types.SimpleNamespace(available=True)
fresh(); plans[:] = ['{"steps":[{"action":"click","id":1,"name":"Open"},{"action":"done","sees":"Close","why":"sent"}]}'] * 2; n = asked_n[0]
run("in editor send the message and close"); fresh(); run("in editor send the message and close"); ok("sending is decided anew each time", asked_n[0] == n + 2, asked_n[0] - n)
ok("the program's own name is no click", op._without("open calculator and work out 12 times 7", "calculator") == "work out 12 times 7" and not op._is_single_action("work out 12 times 7"))
now[:] = [Raw(4)]; r = run("pause the music"); ok("music goals never touch the screen", r.done and now[0].s == 5, r.report())

# ---- plain orders: read whole, or left alone
from assistant.desktop import swift
there = {"brave", "spotify", "notepad", "whatsapp", "youtube", "settings", "calculator", "github.com", "downloads"}
know = lambda do, n: n.lower() in there
for s, want in {"Open whatsapp": "open whatsapp", "open brave and spotify": "open brave; open spotify", "volume 30": "volume 30", "awaaz kam karo": "quieter", "set brightness to 60%": "brightness 60",
                "naya tab kholo aur github.com kholo": "keys ctrl+t; open github.com", "close spotify and open notepad": "close spotify; open notepad", "calculator kholo aur volume 54": "open calculator; volume 54",
                "open notepad, type hello and goodbye and press enter": "open notepad; type hello and goodbye; press enter", "search youtube for lofi beats": "site youtube|lofi beats", "snap brave to the left": "snap left brave",
                "minimize everything": "desktop", "spotify band karo": "close spotify", "jan please open settings": "open settings", "stop the music and close spotify": "music stop the music; close spotify",
                "Close all the unnecessary tabs on my brave": None, "send hello to mom": None, "open the file I made yesterday": None, "close it": None, "what is open": None, "run the tests": None,
                "search my notes for physics": None, "start the video render": None, "open brave and buy milk": None, "delete notepad": None, "open notepad when I am back": None, "shut down the pc": None}.items():
    got = swift.plan(s, know); got = "; ".join(a.line() for a in got) if got else None
    ok(f"orders: {s[:48]}", got == want, got)
done_ = []
swift._alone = lambda a, opened: done_.append(a.do) or (_ for _ in ()).throw(LookupError("no such window")) if a.x == "gone" else (done_.append(a.do), f"{a.do} ok.")[1]
r = swift.run([swift.Act("open", "a"), swift.Act("close", "gone"), swift.Act("open", "b")]); ok("a failure stops the rest and is told", not r[0] and done_ == ["open", "close"] and "no such window" in r[1].lower(), (r, done_))

# ---- what worked once
from assistant.brain.ways import Ways
called = []
class T:
    good = True
    async def call(self, n, a): called.append((n, a)); return types.SimpleNamespace(ok=self.good, content="Brave is on the left half.")
wa = A(); wa.tools = T(); w = Ways(wa)
go = lambda t: asyncio.run(w.again(t))
steps = [("act_now", {"orders": ["snap brave left"]})]
w.worked("get brave out of my way", steps, "Brave is on the left now."); ok("kept only after the verdict", go("get brave out of my way") is None)
w.heard("thanks"); ok("then done without a model", go("Jan, get brave out of my way please") == "Brave is on the left now." and called == steps, called)
w.heard("no, that's wrong"); ok("a complaint forgets it", go("get brave out of my way") is None)
w.worked("get brave out of my way", steps, "x"); w.heard("it did not work"); ok("a complaint right away: never kept", go("get brave out of my way") is None)
for t, c in (("send the report to mom", steps), ("open that again", steps), ("tidy up my downloads", [("run_command", {"command": "x"})]), ("log me in", [("act_now", {"orders": ["type my password 123"]})])):
    w.worked(t, c, "ok"); w.heard("nice"); ok(f"never kept: {t}", go(t) is None)
w.worked("tidy my desktop windows", steps, "Tidy."); w.heard("cool"); T.good = False
ok("does not fit any more: thought about anew", go("tidy my desktop windows") is None and w.known("tidy my desktop windows") is None)

# ---- the very first thing after a start is a look at a window: that once made Jan blind until the next start
import subprocess
code = "from assistant.desktop import reflex, tier2_uia as t2\nh = reflex.user32.FindWindowW('Shell_TrayWnd', None)\nwith reflex.Eye(h) as e: e.until(len, 1)\nprint('sees', t2._MOD is not None and t2._raw is not None)"
r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=60, cwd=str(__import__("pathlib").Path(__file__).parents[1]), env={**__import__("os").environ, "PYTHONPATH": "."})
ok("a fresh start: the eye sees at once", r.stdout.strip() == "sees True", r.stdout + r.stderr[-300:])

print("all good" if not bad else f"{bad} FAILED")
sys.stdout.flush(); import os; os._exit(bool(bad))
