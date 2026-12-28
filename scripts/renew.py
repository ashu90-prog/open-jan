"""Puts a tested improvement of Jan in place. Started by growth.py after the owner's word, runs on after Jan closes.

    renew.py <program folder> <state/growth> <id> <pid of the running Jan> install|undo

Builds beside the running Jan, waits until it is idle, swaps, and checks that the new one answers.
Anything that goes wrong puts the old program AND the old source back.
"""
import json, os, shutil, subprocess, sys, time, urllib.request
from pathlib import Path

src, home, gid, pid, what = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], int(sys.argv[4]), sys.argv[5]
at, dist, py = home / gid, src / "dist" / "assistant", str(src / ".venv/Scripts/python.exe")
new, keep = src / "build" / f"grown-{gid}-{what}", src / "build" / f"keep-{gid}-{what}"
undo = what == "undo"
QUIET = 0x08000000


def book(**kw):
    f = home / "growth.json"
    rows = [{**g, **kw} if g["id"] == gid else g for g in json.loads(f.read_text("utf-8"))]
    t = f.with_suffix(".new")
    t.write_text(json.dumps(rows, indent=1, ensure_ascii=False), "utf-8")
    os.replace(t, f)


def files():
    return next(g for g in json.loads((home / "growth.json").read_text("utf-8")) if g["id"] == gid)["files"]


def put(side: Path, names, save: Path | None = None):
    for f, h in names.items():
        if save is not None and (src / f).is_file():
            (save / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / f, save / f)
        if (side / f).is_file():
            (src / f).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(side / f, src / f)
        elif (src / f).is_file() and not h["was"]:           # new with the improvement: goes out with it
            (src / f).unlink()


def ask(path: str):
    token = (dist / "config" / "control-token.txt").read_text().strip()
    with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:8790{path}", headers={"x-token": token}), timeout=8) as r:
        return json.loads(r.read())


def idle() -> bool:
    try:
        s, d = ask("/state"), ask("/schedule")
    except Exception:
        return False
    return not s.get("busy") and not any(t["running"] and not t.get("out") for t in d["tasks"]) and not any(m.get("status") in ("running", "planning") for m in s.get("missions_list", [])) and not any(j.get("status") == "running" for j in s.get("jobs", []))


def path_of(p: int) -> str:
    out = subprocess.run(["powershell", "-NoProfile", "-Command", f"(Get-Process -Id {p} -ErrorAction SilentlyContinue).Path"], capture_output=True, text=True, creationflags=QUIET).stdout.strip()
    return out.lower()


def stop(p: int):
    if path_of(p) == str(dist / "assistant.exe").lower():
        subprocess.run(["taskkill", "/PID", str(p), "/T", "/F"], capture_output=True, creationflags=QUIET)
        time.sleep(3)


def move(a: Path, b: Path):
    for n in range(20):
        try:
            os.rename(a, b)
            return
        except OSError:
            if n == 19:
                raise
            time.sleep(1)


def begin() -> int:
    return subprocess.Popen([str(dist / "assistant.exe")], cwd=dist, creationflags=0x00000200, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).pid


def dress(old: Path):
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(src / "scripts" / "seed-dist.ps1")], capture_output=True, creationflags=QUIET)
    shutil.copy2(old / "config" / "control-token.txt", dist / "config")
    for d in ("config/browser", "logs"):
        if (old / d).is_dir():
            shutil.copytree(old / d, dist / d, dirs_exist_ok=True)


def lives(most: int = 90) -> bool:
    end = time.time() + most
    while time.time() < end:
        try:
            ask("/state")
            time.sleep(15)                       # and it still does a moment later
            ask("/state")
            return True
        except Exception:
            time.sleep(2)
    return False


names, before = files(), at / "before"
back = at / ("copy" if undo else "before")
put(before if undo else at / "copy", names, None if undo else before)
swapped = False
try:
    r = subprocess.run([py, "-m", "PyInstaller", "--noconfirm", "--distpath", str(new), "--workpath", str(src / "build" / "work"), "assistant.spec"], cwd=src, capture_output=True, text=True, creationflags=QUIET | 0x4000)
    if r.returncode or not (new / "assistant" / "assistant.exe").is_file():
        raise RuntimeError("the build failed: " + r.stderr[-400:])
    end = time.time() + 6 * 3600
    quiet = 0
    while quiet < 3:                             # idle three times in a row
        quiet = quiet + 1 if idle() else 0
        if time.time() > end:
            raise RuntimeError("Jan was never idle")
        time.sleep(5)
    stop(pid)
    move(dist, keep)
    swapped = True
    move(new / "assistant", dist)
    dress(keep)
    now = begin()
    if not lives():
        stop(now)
        raise RuntimeError("the new version did not answer")
    book(state="undone" if undo else "installed", heard=False, keep=str(keep))
    print("in place")
except Exception as e:
    print("back to the old one:", e)
    put(back, names)
    if swapped:
        if dist.is_dir():
            move(dist, src / "build" / f"broken-{gid}-{int(time.time())}")
        move(keep, dist)
        begin()
        lives(60)
    book(state="installed" if undo else "failed", heard=False, why=str(e)[:300])
