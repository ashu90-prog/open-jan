"""Windows found and closed by the names people use, orders inside orders, and Jan's own program left alone."""
import asyncio
import ctypes
import subprocess
import sys
import time
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
bad = []


def check(n, ok, why=""):
    print(("  ok   " if ok else "  FAIL ") + n + ("" if ok else f"  {str(why)[:300]}"))
    ok or bad.append(n)


from assistant.desktop import monitors as mon, tier1_commands as t1  # noqa: E402
from assistant.tools.builtin import register as reg  # noqa: E402

keep = mon.windows
W = lambda h, t, e: types.SimpleNamespace(hwnd=h, title=t, exe=e, width=900, height=600)  # noqa: E731
mon.windows = lambda min_size=180, include_all=False: [W(1, "HyperFrames Studio - Brave", "brave.exe"), W(2, "Jan", "assistant.exe")] + ([W(3, "Notes", "notepad.exe")] if include_all else [])
for q, h in (("'HyperFrames Studio - Brave'", 1), ("\u201cjan\u201d", 2), ("assistant.exe", 2), ("Brave", 1), ("notepad", 3), ("nothing", 0)):
    w = mon.find_window(q)
    check(f"window {q}", (w.hwnd if w else 0) == h, w)
mon.windows = keep

u = reg.unwrapped
check("$_ inside a second PowerShell", u("powershell -Command \"Get-Process | Where-Object {$_.Name -like '*x*'}\"") == "Get-Process | Where-Object {$_.Name -like '*x*'}")
check("escaped quotes", u(r'powershell -NoProfile -c "echo \"hi\""') == 'echo "hi"', u(r'powershell -NoProfile -c "echo \"hi\""'))
for s in ("git status", "powershell -File x.ps1", 'powershell -Command "a"; Remove-Item b', "echo powershell"):
    check(f"left as it is: {s}", u(s) == s, u(s))
check("see_screen has what it needs", hasattr(reg, "asyncio"))

WIN = "import tkinter as tk,sys;r=tk.Tk();r.title(sys.argv[1]);r.geometry('300x200+-4000+-4000');r.protocol('WM_DELETE_WINDOW',(lambda:None) if sys.argv[2]=='1' else r.destroy);r.after(12000,r.destroy);r.mainloop()"
ps = [(n, s, subprocess.Popen([sys.executable, "-c", WIN, n, str(int(s))])) for n, s in (("jan test shuts", False), ("jan test stays", True))]
f = ctypes.windll.user32.FindWindowW
f.argtypes, f.restype = [ctypes.c_wchar_p, ctypes.c_wchar_p], ctypes.c_void_p
for n, stay, p in ps:
    end, h = time.time() + 10, 0
    while time.time() < end and not h:
        h = f(None, n) or 0
        time.sleep(.05)
    said = t1.close_and_see(h, n, 1.5) if h else "no window"
    check(f"closing says what came of it: {n}", h and said.startswith("I asked" if stay else "Closed"), said)
    p.kill()


async def own():
    tools = {}

    class R:
        def tool(self, name, *a, **k):
            return lambda fn: tools.setdefault(name, fn)

        def __getattr__(self, _):
            return lambda *a, **k: None
    begun, launched = [], []

    class Any:
        def __getattr__(self, _):
            return Any()

        def __call__(self, *a, **k):
            return Any()

    async def launch(*a):
        launched.append(a)
        return types.SimpleNamespace(id="1", cwd=a[2])
    ctx = types.SimpleNamespace(cfg=types.SimpleNamespace(get=lambda k, d=None: d, name="Jan"), growth=types.SimpleNamespace(src=ROOT, begin=lambda w: begun.append(w) or "I'm on it."), runner=types.SimpleNamespace(launch=launch),
                                **{k: Any() for k in ("vault", "store", "index", "controller", "bus", "missions", "assistant")})
    try:
        reg.register_all(R(), ctx)
    except Exception as e:  # noqa: BLE001 - later packs want more than this test needs
        print("       (stopped registering at", type(e).__name__, "- enough is there)")
    go = tools["launch_agent"]
    r = await go("claude", "faster", str(ROOT / "dist" / "assistant"))
    check("a coding agent for Jan itself works in a copy", r.ok and begun == ["faster"] and not launched, (r, launched))
    r = await go("claude", "a site", str(ROOT.parent))
    check("other folders as before", r.ok and launched and len(begun) == 1, r)
asyncio.run(own())
print("all good" if not bad else f"{len(bad)} FAILED: {bad}")
sys.exit(bool(bad))
