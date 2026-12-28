"""Working beside the owner: the shared mouse, Jan's screen, its own computer, site search and "said but not done".
No real input is sent and no window is touched: Windows' answers are faked."""
import asyncio, sys, time, types
sys.path.insert(0, ".")
from assistant.brain.experience import only_promised
from assistant.brain.router import _is_local
from assistant.desktop import input_win as win, sites, stage
from assistant.tools.builtin import browser as br

bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name} {'' if cond else extra}")

# ---- the mouse, with a pretend clock and pretend hands
class Pretend(stage.Mouse):
    def __init__(self):
        super().__init__(); self.hand = 0
    def _tick(self): return max(self.hand, getattr(self, "mine", 0))
    def sent(self):
        self.mine = stage.kernel32.GetTickCount(); self._own_until = max(self._own_until, self.mine + 16); self._used = time.time(); self._spot = (0, 0)
shown, gave = [], []
stage.big = types.SimpleNamespace(show=lambda *a: shown.append(a[0]), hide=lambda: shown.append("hide"), visible=False)
stage._give_back = lambda h: gave.append(h)
stage.front = lambda: 111
win.cursor_pos = lambda: (0, 0); win._move_raw = lambda x, y: None; win.key_is_down = lambda k: esc[0]
esc = [False]
stage.WARN_S, stage.HANDS_OFF_MS, stage.LINGER_S, stage.PATIENCE_S = .02, 80, .3, .6
now = stage.kernel32.GetTickCount
stage._Cfg.beside, stage._Cfg.away = True, False
m = Pretend(); m.hand = now() - 5000
stage.begin(); m.need(); ok("hands off: taken after the message", m.held and shown[0] == "Jan is using the mouse", shown)
m.sent(); shown.clear(); m.need(); ok("next input needs no second message", m.held and not shown, shown)
time.sleep(.05); m.hand = now() + 40; time.sleep(.2)
ok("let go the moment the owner touches it", not m.held and "hide" in shown, (m.held, shown))
m = Pretend(); m.hand = now() - 5000; m.need(); m.sent(); time.sleep(.55); ok("given back when no longer used", not m.held and 111 in gave, (m.held, gave))
m = Pretend(); m.hand = now(); shown.clear(); t = time.time(); m.need(); ok("busy hands: asked to let go, then taken", shown[0] == "Jan needs the mouse" and m.held and time.time() - t > .05, shown); m.done()
class Busy(Pretend):
    def _tick(self): return now()
m = Busy()
try: m.need(); ok("never grabbed from busy hands", False)
except stage.InUse as e: ok("never grabbed from busy hands", "using the mouse" in str(e) and not m.held, str(e))
esc[0] = True; stage.begin(); m = Busy()
try: m.need(); ok("Esc means not now", False)
except stage.InUse as e: ok("Esc means not now", "not now" in str(e))
esc[0] = False; m2 = Pretend(); m2.hand = now() - 9000
try: m2.need(); ok("and stays no for the whole request", False)
except stage.InUse: ok("and stays no for the whole request", not m2.held)
stage.begin(); m = Busy(); shown.clear()
with stage.direct(): m.need()
ok("a command typed by the owner is immediate", not shown and not m.held)
stage._Cfg.away = True; m.need(); ok("away: no message", not shown); stage._Cfg.away = False

# ---- searching a site
for q, want in {"open myntra for me do it fast but and search for co-ord dreses": ("myntra", "co-ord dreses"), "search youtube for lofi beats": ("youtube", "lofi beats"),
                "search for cats on google": ("google", "cats"), "open youtube": None, "search amazon for chargers and tell me the cheapest": None,
                "open amazon and find the cheapest charger": None, "search for my notes on physics": None, "look for my keys in x": ("x", "my keys")}.items():
    ok(f"site search: {q[:44]}", sites.asked(q) == want, sites.asked(q))
ok("address is escaped", sites.search_url("amazon.in", "a&b c") == "https://www.amazon.in/s?k=a%26b+c", sites.search_url("amazon.in", "a&b c"))

# ---- said, not done
for a, want in {"Updating it now.": True, "I'll do that for you.": True, "Sure, let me check.": True, "On it.": True, "Okay, opening the page now": True,
                "Already on the newest version, 0.6.5.": False, "Done. Opened Myntra.": False, "I'll remind you at 5.": False, "Which one do you mean?": False,
                "Paris.": False, "Running it takes about 2 minutes.": False}.items():
    ok(f"promise {want}: {a}", only_promised(a) is want)

# ---- its own computer
for h in ("localhost", "127.0.0.1", "127.1", "2130706433", "0x7f000001", "192.168.1.4", "10.0.0.2", "172.16.3.1", "169.254.169.254", "::1", "printer.local", "", "100.64.0.1"):
    ok(f"kept away from {h!r}", br.private_host(h))
ok("the internet is allowed", not br.private_host("1.1.1.1"))
ok("9Router is not a local model: secrets are removed first", not _is_local(types.SimpleNamespace(id="custom", base_url="http://127.0.0.1:20128/v1")))

async def downloads():
    import tempfile, pathlib
    b = br.Browser({"paths.logs": str(pathlib.Path(tempfile.mkdtemp()) / "logs")})
    class D:
        url = "https://x.test/f"; gone = False
        def __init__(s, n): s.suggested_filename = n
        async def cancel(s): s.gone = True
        async def save_as(s, p): open(p, "w").write("x")
    bad_one, good, sly = D("setup.exe"), D("notes.pdf"), D("..\\..\\evil.pdf")
    for d in (bad_one, good, sly): await b._arrived(d)
    ok("a program is not kept", bad_one.gone and not b.downloads[0]["path"])
    ok("a document stays in Jan's folder", b.downloads[1]["path"].startswith(str(b.folder)))
    ok("a name cannot leave the folder", pathlib.Path(b.downloads[2]["path"]).parent == b.folder / "downloads", b.downloads[2])
asyncio.run(downloads())
print("all checks passed" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
