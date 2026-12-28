"""Finding a button for certain: found wherever it is, "there is none" only after everything was looked at. Windows is faked."""
import asyncio
import json
import sys
import types
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from assistant.desktop import hunt, ocr, reflex, screen, stage, tier2_uia as t2, tier3_vision as v3  # noqa: E402

bad = 0


def ok(name, cond, extra=""):
    global bad
    bad += not cond
    print(f"  {'ok  ' if cond else 'FAIL'} {name} {'' if cond else str(extra)[:400]}")


for s, want in {"find the downloads button on my screen": ("downloads", "", False), "find this button (for example downloads) on my screen": ("downloads", "", False), "is there a download button here?": ("download", "", False),
                "where is the settings icon in spotify": ("settings", "spotify", False), "find the download button and click it": ("download", "", True), "click the sign in button": ("sign in", "", True), "download button kahan hai": ("download", "", False),
                "find my physics file": None, "where is my phone": None, "press enter key": None, "find the button to save": None, "search youtube for lofi": None, "find all the buttons": None}.items():
    ok(f"means: {s}", hunt.asked(s) == want, hunt.asked(s))
for n, yes in {"Downloads": 1, "Download": 1, "Download for Windows": 1, "Downloads (Ctrl+J)": 1, "Load more": 0, "Down": 0, "You can download many things on the web": 0}.items():
    ok(f"name: {n}", (hunt.choose([t2.Control(1, n, "Text" if len(n) > 30 else "Button", (0, 0, 9, 9))], "downloads")[0] is not None) == bool(yes))
ok("another word for the same", hunt.fits("Preferences", "settings") >= .6 and hunt.fits("Log in", "sign in") >= .6 and hunt.fits("Log out", "sign in") < .6)

C = lambda n, role="Button", x=10, on=True: t2.Control(1, n, role, (x, 10, x + 50, 40), on)  # noqa: E731
world = {"shown": {1: [C("Upload"), C("Menu"), C("Delete everything")], 2: [C("Print")]}, "away": {}, "menu": {}, "open": None}
pressed, folds, scrolled, polls = [], [], [], []
hunt.windows = lambda app: [(1, "Brave"), (2, "Word")] if not app else [(1, app)] if app == "Brave" else []
t2.enumerate_controls = lambda hwnd=None, **k: world["shown"].get(hwnd, []) + (world["menu"].get(world["open"], []) if hwnd == 1 else [])
hunt.hidden = lambda h: world["away"].get(h, [])
hunt.into_view = lambda c: (5, 5, 50, 50)


def fold(c, open_):
    if world.get("stiff"):
        return None
    folds.append((c.name, open_))
    world["open"] = c.name if open_ else None
    return True


hunt.fold = fold
hunt.scroller = lambda h: (h, 30.0, 50.0) if h == 1 else None
hunt.to = lambda p, at: scrolled.append(at) or True
stage.covered = lambda h: False
stage.work_on = lambda h: None
stage.is_jan = lambda h: False
stage._rect = lambda h: (0, 0, 800, 600)
stage.reveal = lambda h: True
t2._popups = lambda h: []
t2.has_password_field = lambda: world.get("secret", False)
t2.use = lambda c, h=None, *a: pressed.append(c.name) or "pressed"
t2.tap = lambda x, y, *a: pressed.append((x, y)) or "clicked"
reflex.press = lambda *a: polls.append(a)
hunt._mine = lambda p: p[0] < 0
framed = []
hunt.frame = lambda r, *a: framed.append(r)
hunt.places = lambda spots, app: [("screen 1", (0, 0, 800, 600)), ("screen 2", (800, 0, 800, 600))]
lines, answers = {"a": []}, []
ocr.available = lambda: True
ocr.read = lambda reg=None, **k: (lines["a"] if reg[0] == 0 else [], "")
screen.capture = lambda region=None, max_edge=0: types.SimpleNamespace(width=100, height=100, png_b64="x", scale=1, to_screen=lambda x, y: (region[0] + x, region[1] + y))


class Eye:
    available = True

    def __init__(self, a): pass

    async def _ask(self, prompt, shot):
        a = answers.pop(0) if answers else {"found": False}
        if isinstance(a, Exception):
            raise a
        return json.dumps(a)


v3.VisionTier = Eye
go = lambda want, app="", press=False: asyncio.run(hunt.search(None, want, app, press))  # noqa: E731

r = go("print")
ok("in another window on another screen", r[0] and "in Word" in r[1] and framed, r)
world["away"] = {1: [C("Downloads")]}
r = go("downloads")
ok("scrolled away: brought into sight", r[0] and "further down" in r[1], r)
ok("only searching presses nothing", not pressed, pressed)
r = go("downloads", press=True)
ok("find and press", r[0] and pressed == ["Downloads"], (r, pressed))
world["away"], world["menu"] = {}, {"Menu": [C("Downloads", "MenuItem")]}
r = go("downloads")
ok("inside a closed menu", r[0] and 'menu "Menu"' in r[1], r)
world["menu"], world["open"] = {}, None
folds.clear(), scrolled.clear(), pressed.clear()
r = go("downloads")
ok("not there: said for certain, with where it looked", not r[0] and r[1].startswith("There is no downloads button here") and all(x in r[1] for x in ("Brave", "Word", "top to bottom", "menus Menu", "lines of text", "pictures")), r)
ok("page put back, menu shut, nothing pressed", scrolled[-1] == 30.0 and 100 in scrolled and folds == [("Menu", True), ("Menu", False)] and not pressed, (scrolled, folds, pressed))
ok("nothing to click afterwards", hunt.last is None)
world["stiff"] = True
r = go("downloads")
ok("a menu it cannot open: not called certain", not r[0] and "There is no" not in r[1] and "Not certain" in r[1] and "Menu" in r[1], r)
world["stiff"] = False
answers[:] = [OSError("x"), OSError("x")]
r = go("downloads")
ok("the picture model failed: not called certain", not r[0] and "Not certain" in r[1], r)
world["secret"] = True
r = go("downloads")
ok("a password is being typed: no pictures", not r[0] and "password" in r[1], r)
world["secret"] = False
L = lambda t, x=10: ocr.TextLine(t, x, 20, 60, 14)  # noqa: E731
lines["a"] = [L("find the downloads button on my screen please now"), L("Downloads", -50), L("Downloads", 300)]
r = go("downloads")
ok("read as text; not my own chat, not a sentence", r[0] and hunt.last.how == "text" and hunt.last.center[0] == 330, (r, hunt.last))
lines["a"] = []
box = {"found": True, "box": [400, 400, 500, 500], "what": "a red heart"}
answers[:] = [box, {"found": False}, {"found": False}, {"found": False}]
r = go("like")
ok("a sighting that is not confirmed close up does not count", not r[0], r)
answers[:] = [box, box, box, box]
r = go("like")
ok("an icon without a name", r[0] and "no name" in r[1] and hunt.last.how == "picture", r)
ok("'click it' afterwards", bool(hunt.AGAIN.match("click it")) and bool(hunt.AGAIN.match("ok press that button now")) and not hunt.AGAIN.match("click it when the video ends"))
world["shown"][1].append(C("Save", on=False))
r = go("save", press=True)
ok("greyed out: said, not pressed", r[0] and "greyed out" in r[1] and "Save" not in pressed, r)
r = go("save", app="Photoshop")
ok("that program is not open", not r[0] and "no window called Photoshop" in r[1], r)
print("all good" if not bad else f"{bad} FAILED")
sys.exit(bool(bad))
