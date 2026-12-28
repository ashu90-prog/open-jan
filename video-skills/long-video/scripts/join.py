"""Join the parts of a film into one MP4. Standard library and ffmpeg only, so it also runs by itself:

    python join.py OUT.mp4 part1.mp4 part2.mp4 ...  [--size 1920x1080] [--fps 60]

Every part is first brought to the same size, speed and sound format (silence is added where there is none), with a
very short sound fade at both ends so no cut clicks. Then they are put together without another loss of quality.
A part that was prepared before is not prepared again, so joining after a repair is quick.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HIDE = {"creationflags": 0x08000000} if os.name == "nt" else {}


def _run(args: list[str], limit: int = 1800) -> str:
    r = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=limit, stdin=subprocess.DEVNULL, **HIDE)
    if r.returncode:
        raise RuntimeError(f"{Path(args[0]).stem} failed: {(r.stderr or '').strip()[-300:]}")
    return r.stdout


def probe(path) -> dict:
    """Length, size, speed and whether it has sound. Raises when the file is not a film."""
    d = json.loads(_run(["ffprobe", "-v", "error", "-show_streams", "-show_format", "-of", "json", str(path)], 60))
    v = next((s for s in d["streams"] if s["codec_type"] == "video"), None)
    if v is None:
        raise RuntimeError(f"{Path(path).name} has no picture")
    return {"seconds": float(d["format"].get("duration") or v.get("duration") or 0), "width": int(v["width"]), "height": int(v["height"]), "sound": any(s["codec_type"] == "audio" for s in d["streams"])}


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


def join(parts: list, out, size: str = "", fps: int = 60, threads: int = 6) -> dict:
    """Put *parts* together, in order, as *out*. Returns what the finished film is like."""
    parts, out = [Path(p).resolve() for p in parts], Path(out).resolve()
    if not parts:
        raise RuntimeError("there are no parts to join")
    for tool in ("ffmpeg", "ffprobe"):
        if not shutil.which(tool):
            raise RuntimeError(f"{tool} is not installed (winget install Gyan.FFmpeg)")
    facts = [probe(p) for p in parts]
    w, h = (int(x) for x in size.lower().split("x")) if size else (facts[0]["width"], facts[0]["height"])
    work = out.parent / "joined"
    work.mkdir(parents=True, exist_ok=True)
    ready = []
    video = encoder("ffmpeg")
    for p, f in zip(parts, facts):
        t = work / f"{p.stem}-{w}x{h}-{fps}-{int(p.stat().st_mtime)}.mp4"
        if not t.exists():
            half, end = t.with_suffix(".half.mp4"), max(0.0, f["seconds"] - 0.06)
            sound = ["-i", str(p)] if f["sound"] else ["-i", str(p), "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo"]
            _run(["ffmpeg", "-y", "-v", "error", *sound, "-map", "0:v:0", "-map", "0:a:0" if f["sound"] else "1:a:0", "-t", f"{f['seconds']:.3f}",
                  "-vf", f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps}",
                  "-af", f"aresample=48000,apad,afade=t=in:d=0.05,afade=t=out:st={end:.3f}:d=0.06", *video, "-threads", str(threads),
                  "-video_track_timescale", "90000", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2", str(half)])
            half.replace(t)
        ready.append(t)
    names = work / "list.txt"
    names.write_text("".join("file '" + p.as_posix().replace("'", "'\\''") + "'\n" for p in ready), encoding="utf-8")
    half = out.with_suffix(".half.mp4")
    _run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(names), "-c", "copy", "-movflags", "+faststart", str(half)])
    got, want = probe(half), sum(f["seconds"] for f in facts)
    if abs(got["seconds"] - want) > max(1.0, 0.1 * len(parts)):
        raise RuntimeError(f"the joined film is {got['seconds']:.1f} s long, but its parts add up to {want:.1f} s")
    half.replace(out)
    shutil.rmtree(work, ignore_errors=True)          # only the copies made here; the parts themselves stay
    return got


if __name__ == "__main__":
    a, opt = sys.argv[1:], {}
    for k in ("--size", "--fps"):
        if k in a:
            i = a.index(k)
            opt[k[2:]] = a[i + 1]
            del a[i:i + 2]
    if len(a) < 2:
        sys.exit(__doc__)
    r = join(a[1:], a[0], opt.get("size", ""), int(opt.get("fps", 60)))
    print(f"{a[0]}: {r['seconds']:.1f} s, {r['width']}x{r['height']}, {len(a) - 1} parts")
