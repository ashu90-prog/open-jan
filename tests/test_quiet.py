"""Programs Jan starts show no terminal window. Checked for real: a program without a console starts others and looks for windows.

    python tests/test_quiet.py
"""
import json, os, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.kernel.quiet import flags                                  # noqa: E402

INNER = r'''
import asyncio, ctypes, ctypes.wintypes as W, json, subprocess, sys, threading, time
sys.path.insert(0, sys.argv[2])
from assistant.kernel.quiet import install
out, u = {"installed": install()}, ctypes.windll.user32
P = ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
def consoles():
    got = []
    def cb(h, _):
        c = ctypes.create_unicode_buffer(99); u.GetClassNameW(h, c, 99)
        if u.IsWindowVisible(h) and ("Console" in c.value or "CASCADIA" in c.value): got.append(h)
        return True
    u.EnumWindows(P(cb), 0); return set(got)
was, new, on = consoles(), set(), [1]
def look():
    while on: new.update(consoles() - was); time.sleep(.03)
threading.Thread(target=look, daemon=True).start()
CMD = ["powershell", "-NoProfile", "-Command", "Start-Sleep 1; cmd /c echo inner; 'said'"]
out["run"] = subprocess.run(CMD, capture_output=True, text=True).stdout.split()
async def go():
    p = await asyncio.create_subprocess_exec(*CMD, stdout=-1); return (await p.communicate())[0].decode().split()
out["async"] = asyncio.run(go())
out["group"] = subprocess.run(CMD, capture_output=True, text=True, creationflags=0x200).stdout.split()
on.clear(); out["windows"] = len(new); json.dump(out, open(sys.argv[1], "w"))
'''
BAD = []


def check(name, ok, got=""):
    print("  ok  " if ok else "  FAIL", name, "" if ok else got)
    if not ok: BAD.append(name)


check("a wanted window stays", flags({"creationflags": 0x10}) == {"creationflags": 0x10} and flags({"startupinfo": 1}) == {"startupinfo": 1} and flags({"creationflags": 8}) == {"creationflags": 8})
check("others are hidden", flags({}) == {"creationflags": 0x08000000} and flags({"creationflags": 0x200})["creationflags"] == 0x08000200)
if os.name == "nt":
    d = Path(tempfile.mkdtemp(prefix="quiet-")); (d / "i.py").write_text(INNER, "utf-8"); w = Path(sys.executable).with_name("pythonw.exe")
    subprocess.run([str(w), str(d / "i.py"), str(d / "o.json"), str(ROOT)], timeout=60)
    o = json.loads((d / "o.json").read_text()); check("switched on without a console", o["installed"], o)
    check("no terminal window appeared", o["windows"] == 0, o); check("what they print is the same", o["run"] == o["async"] == o["group"] == ["inner", "said"], o)
print("\nall passed" if not BAD else f"\n{len(BAD)} FAILED: {BAD}"); sys.exit(bool(BAD))
