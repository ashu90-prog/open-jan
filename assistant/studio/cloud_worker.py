"""Runs on Kaggle or Colab, not on the PC: unpacks pack.bin, renders the shots in job.json, leaves them in OUT. Standard library only."""
import concurrent.futures as cf
import glob
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path("/kaggle/working") if Path("/kaggle/working").is_dir() else Path("/content")
OUT, WORK = HERE / "out", Path("/tmp/jan")
BLENDER = "5.2.6"
T0 = time.time()


def note(**k):
    d = json.loads((OUT / "report.json").read_text()) if (OUT / "report.json").is_file() else {}
    d.update(k, seconds=round(time.time() - T0))
    tmp = OUT / "report.tmp"; tmp.write_text(json.dumps(d)); tmp.replace(OUT / "report.json")


def sh(cmd, limit=900, **k):
    return subprocess.run(cmd, shell=isinstance(cmd, str), capture_output=True, text=True, errors="replace", timeout=limit, **k)


def screenless():
    """What a computer without a screen needs before a program may draw on its graphics card."""
    sh("apt-get update -qq; apt-get install -y -qq libegl1 libgl1 libglx0 libopengl0 libxkbcommon0 libxi6 libxrender1 libxxf86vm1 libxfixes3 libsm6 libice6 libvulkan1 xz-utils ffmpeg")
    icd = Path("/usr/share/glvnd/egl_vendor.d/10_nvidia.json")
    if not icd.is_file() and glob.glob("/usr/lib*/**/libEGL_nvidia.so.0", recursive=True):
        icd.parent.mkdir(parents=True, exist_ok=True)
        icd.write_text('{"file_format_version": "1.0.0", "ICD": {"library_path": "libEGL_nvidia.so.0"}}')


def blender():
    home = Path("/opt/blender")
    if not (home / "blender").is_file():
        home.mkdir(parents=True, exist_ok=True)
        r = sh(f"curl -sL --retry 3 https://download.blender.org/release/Blender{BLENDER.rsplit('.', 1)[0]}/blender-{BLENDER}-linux-x64.tar.xz | tar xJ -C /opt/blender --strip-components=1")
        if not (home / "blender").is_file():
            raise RuntimeError("Blender could not be fetched: " + r.stderr[-200:] + " (is the internet switched on for this account?)")
    return str(home / "blender")


def web():
    if not shutil.which("node") or int(sh("node -v").stdout.strip().lstrip("v").split(".")[0] or 0) < 22:
        sh("curl -fsSL https://deb.nodesource.com/setup_22.x | bash - ; apt-get install -y -qq nodejs", 600)
    sh("apt-get install -y -qq libnss3 libatk-bridge2.0-0 libcups2 libdrm2 libxkbcommon0 libxcomposite1 libxdamage1 libxrandr2 libgbm1 libasound2* fonts-liberation")


def ok(f):
    r = sh(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)], 60)
    return Path(f).is_file() and r.returncode == 0 and float(r.stdout.strip() or 0) > .05


def shot(s, env, card, end):
    """One shot in its own copy of the folder, so that several can run side by side."""
    home = WORK / ("s_" + "".join(c for c in s["id"] if c.isalnum() or c in "-_"))
    shutil.copytree(WORK / "pack", home)
    run = [str(x).replace("{blend}", str(WORK / "kit" / "scripts" / "blend.py")) for x in s["run"]]
    if run[0] in ("python", "python3"):
        run[0] = sys.executable
    try:
        r = subprocess.run(run, cwd=home, env={**env, **({"CUDA_VISIBLE_DEVICES": str(card)} if card is not None else {})}, capture_output=True, text=True, errors="replace", timeout=max(30, end - time.time()))
        f = home / s["file"]
        if ok(f):
            shutil.copyfile(f, OUT / (s["id"] + ".mp4"))
            return s["id"], ""
        return s["id"], (r.stderr + r.stdout)[-600:] or "no film came out"
    except subprocess.TimeoutExpired:
        return s["id"], "it took too long"
    finally:
        shutil.rmtree(home, ignore_errors=True)


def main():
    OUT.mkdir(parents=True, exist_ok=True); WORK.mkdir(parents=True, exist_ok=True)
    note(state="starting")
    pack = next(iter(glob.glob("/kaggle/input/**/pack.bin", recursive=True) + glob.glob(str(HERE / "pack.bin"))), None)
    if not pack:
        raise RuntimeError("the pack did not arrive")
    shutil.unpack_archive(pack, WORK, "zip")
    job = json.loads((WORK / "job.json").read_text())
    cards = [x for x in sh("nvidia-smi --query-gpu=name --format=csv,noheader").stdout.splitlines() if x.strip()]
    note(state="installing", cards=cards)
    screenless()
    env = dict(os.environ)
    if job["engine"] in ("blender", "test"):
        env["BLENDER"] = blender()
    if job["engine"] in ("web", "test"):
        web()
    note(state="rendering", done=[], bad={})
    if job["engine"] == "test":
        times = {}
        for name, engine in (("eevee", "BLENDER_EEVEE"), ("cycles", "CYCLES")):
            code = ("import bpy,time\ns=bpy.context.scene\ns.render.engine='%s'\ns.render.resolution_x,s.render.resolution_y=720,1280\n"
                    "if s.render.engine=='CYCLES':\n p=bpy.context.preferences.addons['cycles'].preferences; p.compute_device_type='CUDA'; p.get_devices(); [setattr(d,'use',d.type!='CPU') for d in p.devices]; s.cycles.device='GPU'; s.cycles.samples=32\n"
                    "s.render.filepath='/tmp/jan/%s.png'\nbpy.ops.render.render(write_still=True)\nt=time.time()\nfor i in range(3): bpy.ops.render.render(write_still=True)\nprint('EACH',(time.time()-t)/3)\n"
                    "import gpu\nprint('CARD',gpu.platform.renderer_get() if s.render.engine!='CYCLES' else 'cuda')") % (engine, name)
            try:
                r = sh([env["BLENDER"], "-b", "-noaudio", "--python-expr", code], 300)
                each = [float(x.split()[1]) for x in r.stdout.splitlines() if x.startswith("EACH")]
                card = next((x[5:] for x in r.stdout.splitlines() if x.startswith("CARD")), "")
                if each and Path(f"/tmp/jan/{name}.png").stat().st_size > 1000 and "llvmpipe" not in card:      # llvmpipe: the processor pretends to be a card
                    times[name] = round(each[0], 2)
                else:
                    times[name + "_why"] = (card + " " + r.stdout[-200:] + r.stderr[-300:]).strip()
            except Exception as e:                       # noqa: BLE001
                times[name + "_why"] = str(e)[:300]
        r = sh("npx --yes hyperframes --version", 240)
        times["web"] = r.returncode == 0
        note(state="done", test=times)
        return
    end, done, bad = T0 + job["minutes"] * 60, [], {}
    side = max(1, len(cards)) if job["engine"] == "blender" else 2
    with cf.ThreadPoolExecutor(side) as pool:
        for f in cf.as_completed([pool.submit(shot, s, env, i % len(cards) if len(cards) > 1 else None, end) for i, s in enumerate(job["shots"])]):
            name, why = f.result()
            done, bad = (done + [name], bad) if not why else (done, {**bad, name: why})
            note(done=done, bad=bad)
    note(state="done")


try:
    main()
except Exception as e:                                   # noqa: BLE001
    OUT.mkdir(parents=True, exist_ok=True)
    note(state="failed", why=f"{type(e).__name__}: {e}"[:500])
shutil.rmtree(WORK, ignore_errors=True)
