"""Measure a finished video and lay out its pictures, so that weak spots are seen and not guessed.

    python review.py film.mp4 [out folder]      -> sheet.jpg, cuts.jpg, big_*.png, report.json and a short text
"""
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def tool(name):
    if p := shutil.which(name):
        return p
    import os
    root = Path(os.environ.get("LOCALAPPDATA", "")) / "Microsoft" / "WinGet"
    for p in [root / "Links" / f"{name}.exe", *root.glob(f"Packages/Gyan.FFmpeg*/**/bin/{name}.exe")]:
        if p.exists():
            return str(p)
    sys.exit(f"{name} was not found")


def run(*a): return subprocess.run(a, capture_output=True, text=True, encoding="utf-8", errors="replace")


def main(film, out):
    ff, fp = tool("ffmpeg"), tool("ffprobe")
    info = json.loads(run(fp, "-v", "error", "-show_format", "-show_streams", "-of", "json", film).stdout or "{}")
    v = next((s for s in info.get("streams", []) if s["codec_type"] == "video"), None)
    if not v:
        sys.exit("this file has no picture track")
    a = next((s for s in info["streams"] if s["codec_type"] == "audio"), None)
    sec, W, H = float(info["format"]["duration"]), v["width"], v["height"]
    n, d = map(int, v["r_frame_rate"].split("/")); fps = n / d
    out.mkdir(parents=True, exist_ok=True)
    w = 240; h = round(w * H / W / 2) * 2
    step = 6 if sec <= 240 else 2                                  # pictures per second that are measured
    raw = subprocess.run([ff, "-v", "error", "-i", film, "-vf", f"fps={step},scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True).stdout
    F = np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32)
    Y = F @ np.array([.2126, .7152, .0722], np.float32)
    at = lambda i: round(i / step, 1)
    diff = np.abs(np.diff(Y, axis=0)).mean((1, 2))
    around = np.array([np.median(diff[max(0, i - 4):i + 5]) for i in range(len(diff))])
    cuts = [i + 1 for i in range(len(diff)) if diff[i] > 9 and diff[i] > 3.5 * around[i] + 2]
    # A dissolve changes the picture over about a second instead of at once: compare half a second before and after.
    k = max(2, step // 2 + 1)
    Z = Y - Y.mean((1, 2), keepdims=True); Z /= np.sqrt((Z ** 2).sum((1, 2), keepdims=True)) + 1e-6
    turn = np.array([1 - float((Z[max(0, i - k)] * Z[min(len(Z) - 1, i + k)]).sum()) for i in range(len(Z))])
    soft = [i for i in range(k, len(turn) - k) if turn[i] > .35 and turn[i] == turn[max(0, i - 2 * step):i + 2 * step + 1].max() and all(abs(i - c) > k + 1 for c in cuts)]
    edges = [0, *sorted({*cuts, *soft}), len(Y)]
    shots = [(p, q) for p, q in zip(edges, edges[1:]) if q - p >= 2]
    bad, note = [], []

    def spans(mask):
        i = 0
        while i < len(mask):
            if mask[i]:
                j = i
                while j < len(mask) and mask[j]: j += 1
                yield i, j
                i = j
            else:
                i += 1
    for i, j in spans(Y.mean((1, 2)) < 6):
        if (j - i) / step > .7 and j < len(Y) - 1: bad.append(f"{at(i)}-{at(j)} s: black picture")
    for i, j in spans(diff < .06):
        if (j - i) / step >= 1.5: bad.append(f"{at(i)}-{at(j)} s: nothing moves at all")
    rows = []
    for k, (p, q) in enumerate(shots, 1):
        mid = Y[(p + q) // 2]
        lo, hi = np.percentile(mid, [2, 98])
        g = np.abs(np.gradient(mid)[0]) + np.abs(np.gradient(mid)[1])
        c = g[:h // 8 * 8, :w // 8 * 8].reshape(h // 8, 8, w // 8, 8).mean((1, 3))
        empty = float((c < .8).mean())
        r = {"shot": k, "from": at(p), "to": at(q), "seconds": round((q - p) / step, 1), "darkest": round(float(lo)), "brightest": round(float(hi)), "empty": round(empty, 2), "black": round(float((mid < 8).mean()), 2),
             "movement": round(float(diff[p:max(p + 1, q - 1)].mean()), 2)}
        rows.append(r)
        name = f"shot {k} ({at(p)}-{at(q)} s)"
        if r["seconds"] < 1.2: continue                         # a fade or a flash
        if hi - lo < 60: bad.append(f"{name}: flat, brightness only runs from {lo:.0f} to {hi:.0f} of 255")
        if r["black"] > .6: note.append(f"{name}: {r['black']:.0%} of the picture is pure black")
        if empty > .7: note.append(f"{name}: {empty:.0%} of the picture has nothing in it")
        if r["seconds"] > 8 and r["movement"] < .8: note.append(f"{name}: {r['seconds']} s long with little movement")
    for x, y in zip(shots, shots[1:]):
        p, q = Y[(x[0] + x[1]) // 2], Y[(y[0] + y[1]) // 2]
        same = np.corrcoef(p.ravel(), q.ravel())[0, 1]
        if same > .9 and min(x[1] - x[0], y[1] - y[0]) >= 1.2 * step: note.append(f"the shots at {at(x[0])} s and {at(y[0])} s look nearly the same ({same:.2f})")
    if len(shots) < 2 and sec > 12: note.append("the whole film looks like one shot")
    size = 1080 if min(W, H) >= 1080 else min(W, H)
    if size < 1080: note.append(f"small picture: {W}x{H}")
    sound = {}
    if a:
        e = run(ff, "-hide_banner", "-nostats", "-i", film, "-vn", "-af", "ebur128=peak=true,silencedetect=n=-55dB:d=1.2", "-f", "null", "-").stderr
        s = e[e.rfind("Summary:"):]
        g = lambda rx: (float(m[1]) if (m := re.search(rx, s)) and m[1] != "-inf" else None)
        sound = {"loudness": g(r"I:\s+(-?[\d.]+|-inf) LUFS"), "range": g(r"LRA:\s+(-?[\d.]+)"), "peak": g(r"Peak:\s+(-?[\d.]+|-inf)")}
        if sound["loudness"] is None or sound["loudness"] < -45: bad.append("the sound track is silent")
        elif sound["loudness"] < -20: bad.append(f"too quiet: {sound['loudness']} LUFS, aim for -14 to -16")
        elif sound["loudness"] > -11: bad.append(f"too loud: {sound['loudness']} LUFS, aim for -14 to -16")
        if (sound["peak"] or -9) > -.3: bad.append(f"the sound clips: peak {sound['peak']} dB")
        for m in re.finditer(r"silence_start: (-?[\d.]+)[\s\S]*?silence_end: ([\d.]+)", e): note.append(f"silence from {max(0, float(m[1])):.1f} to {float(m[2]):.1f} s: meant?")
        if a.get("duration") and abs(float(a["duration"]) - sec) > .5: bad.append(f"sound is {a['duration']} s long, the film {sec:.1f} s")
    else:
        note.append("no sound track")

    def grab(sec_, to, width=None):
        run(ff, "-v", "error", "-y", "-ss", f"{max(0, min(sec_, sec - .08)):.3f}", "-i", film, "-frames:v", "1", *(["-vf", f"scale={width}:-2"] if width else []), str(to))
    cols = 4 if W >= H else 6
    tw = 480 if W >= H else 300; th = round(tw * H / W)
    num = min(24, max(cols * 2, math.ceil(sec / 2 / cols) * cols))
    sheet = Image.new("RGB", (cols * tw, math.ceil(num / cols) * th)); pen = ImageDraw.Draw(sheet)
    for i in range(num):
        s = (i + .5) * sec / num; p = out / "_x.png"; grab(s, p, tw)
        x, y = i % cols * tw, i // cols * th
        with Image.open(p) as im: sheet.paste(im.convert("RGB").resize((tw, th)), (x, y))
        pen.rectangle((x, y, x + 62, y + 16), fill=(0, 0, 0)); pen.text((x + 4, y + 2), f"{s:.1f} s", fill=(255, 255, 0))
    sheet.save(out / "sheet.jpg", quality=88)
    if cuts:                                                       # last and first picture at every cut
        some = cuts[:10]; pair = Image.new("RGB", (2 * tw, len(some) * th))
        for i, c in enumerate(some):
            for j, s in enumerate((c / step - 1.2 / step, c / step + .6 / step)):
                grab(s, out / "_x.png", tw)
                with Image.open(out / "_x.png") as im: pair.paste(im.convert("RGB").resize((tw, th)), (j * tw, i * th))
        pair.save(out / "cuts.jpg", quality=85)
    (out / "_x.png").unlink(missing_ok=True)
    busy = max(range(len(shots)), key=lambda i: Y[(shots[i][0] + shots[i][1]) // 2].std()) if shots else 0
    dark = min(range(len(shots)), key=lambda i: Y[(shots[i][0] + shots[i][1]) // 2].mean()) if shots else 0
    for name, i in {"big_busy": busy, "big_dark": dark}.items():
        if shots: grab((shots[i][0] + shots[i][1]) / 2 / step, out / f"{name}.png")
    rep = {"file": str(film), "seconds": round(sec, 2), "size": f"{W}x{H}", "fps": round(fps, 2), "sound": sound, "shots": rows, "faults": bad, "look_at": note}
    (out / "report.json").write_text(json.dumps(rep, indent=1), encoding="utf-8")
    print(f"{sec:.1f} s, {W}x{H}, {fps:.0f} fps, {len(shots)} shots ({len(cuts)} hard cuts, {len(soft)} soft), sound {sound or 'none'}")
    print("FAULTS (must be fixed):", *(bad or ["none measured"]), sep="\n  ")
    print("LOOK AT (may be meant):", *(note or ["nothing"]), sep="\n  ")
    print(f"Now open {out / 'sheet.jpg'}" + (f", {out / 'cuts.jpg'}" if cuts else "") + f" and {out / 'big_busy.png'}, big_dark.png. Numbers do not see ugliness.")


if __name__ == "__main__":
    if len(sys.argv) < 2: sys.exit(__doc__)
    f = Path(sys.argv[1]).resolve()
    if not f.is_file(): sys.exit(f"not found: {f}")
    main(str(f), Path(sys.argv[2]) if len(sys.argv) > 2 else f.parent / "review")
