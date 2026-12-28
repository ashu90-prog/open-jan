"""Run Blender without a window, from any shell.

    python blend.py scene.py --stills 0.5,3,7        pictures at these seconds, small and quick -> stills/
    python blend.py scene.py --movie out.mp4         every frame -> frames/, then the MP4; a second start goes on where it stopped
    options: --scale 50   --samples 32   --engine eevee|cycles   --sound score.wav   --from 0 --to 4 (seconds)
The scene script says `from filmkit import *`, builds everything, and calls nothing to render.
"""
import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def blender():
    if p := os.environ.get("BLENDER"):
        return p
    found = sorted((Path.home() / ".local" / "blender").glob("blender-*/blender.exe")) + sorted(Path("C:/Program Files/Blender Foundation").glob("*/blender.exe"))
    p = str(found[-1]) if found else shutil.which("blender")
    return p or sys.exit("Blender is not installed. Get the portable zip from https://download.blender.org/release/ and unpack it into ~/.local/blender/")


def ffmpeg():
    p = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft/WinGet/Links/ffmpeg.exe"
    return shutil.which("ffmpeg") or (str(p) if p.exists() else sys.exit("ffmpeg was not found"))


def encoder(ff: str) -> list[str]:
    """The graphics card writes the film when it can: NVIDIA first, then Intel; otherwise the processor."""
    for args in (["-c:v", "h264_nvenc", "-preset", "p5", "-cq", "19", "-b:v", "0"], ["-c:v", "h264_qsv", "-preset", "medium", "-global_quality", "19"]):
        test = [ff, "-v", "error", "-f", "lavfi", "-i", "color=s=640x360:r=30:d=0.2", *args, "-pix_fmt", "nv12", "-f", "null", "-"]
        try:
            if subprocess.run(test, capture_output=True, stdin=subprocess.DEVNULL, timeout=20, creationflags=0x08000000 if os.name == "nt" else 0).returncode == 0:
                return [*args, "-pix_fmt", "nv12"]
        except (OSError, subprocess.TimeoutExpired):
            pass
    return ["-c:v", "libx264", "-preset", "veryfast", "-crf", "17", "-pix_fmt", "yuv420p"]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("scene"); a.add_argument("--stills"); a.add_argument("--movie"); a.add_argument("--scale", type=int); a.add_argument("--samples", type=int)
    a.add_argument("--engine", choices=["eevee", "cycles"]); a.add_argument("--sound"); a.add_argument("--from", dest="start", type=float); a.add_argument("--to", dest="end", type=float)
    o = a.parse_args()
    scene = Path(o.scene).resolve()
    if not scene.is_file() or not (o.stills or o.movie):
        a.error("give a scene script, and --stills or --movie")
    cmd = [blender(), "-b", "--factory-startup", "-noaudio", "--python-exit-code", "1", "--python", str(HERE / "_run.py"), "--", str(scene)]
    for k in ("stills", "movie", "scale", "samples", "engine", "start", "end"):
        if getattr(o, k) is not None:
            cmd += [f"--{k}", str(getattr(o, k))]
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.Popen(cmd, cwd=scene.parent, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace", creationflags=0x00004000 if os.name == "nt" else 0)   # below normal: the PC stays usable
    last = []
    for line in p.stdout:
        last = (last + [line.rstrip()])[-40:]
        if line.startswith(("KIT ", "Traceback", "  File", "Error")) or "Error:" in line:
            print(line.rstrip(), flush=True)
    if p.wait():
        sys.exit("\n".join(["Blender stopped with an error:", *last[-25:]]))
    if o.movie:
        fps = next((x.split("=")[1] for x in last if x.startswith("KIT fps=")), "24")
        frames = scene.parent / "frames"
        first = min(int(f.stem) for f in frames.glob("*.png"))
        out = Path(o.movie).resolve(); out.parent.mkdir(parents=True, exist_ok=True)
        sound = ["-i", str(Path(o.sound).resolve()), "-c:a", "aac", "-b:a", "192k", "-shortest"] if o.sound else []
        c = [ffmpeg(), "-v", "error", "-y", "-framerate", fps, "-start_number", str(first), "-i", str(frames / "%05d.png"), *sound, *encoder(ffmpeg()), "-movflags", "+faststart", str(out)]
        if subprocess.run(c).returncode or not out.is_file():
            sys.exit("ffmpeg could not write the film")
        print(f"MOVIE {out}")


if __name__ == "__main__":
    main()
