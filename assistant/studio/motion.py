"""How the camera of a film moves: how fast the picture goes, second by second, and whether it has the rhythm of rest and rush. numpy only."""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

W, H, FPS, P = 144, 256, 30, 48


def pictures(film: Path) -> np.ndarray:
    from ..kernel.procs import resolve
    from ..tools.builtin.videopack import find_ffmpeg
    find_ffmpeg()
    raw = subprocess.run([resolve("ffmpeg") or "ffmpeg", "-v", "error", "-i", str(film), "-vf", f"fps={FPS},scale={W}:{H}", "-pix_fmt", "gray", "-f", "rawvideo", "-"], capture_output=True, stdin=subprocess.DEVNULL, timeout=240,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
    return np.frombuffer(raw[:len(raw) // (W * H) * W * H], np.uint8).reshape(-1, H, W).astype(np.float32)


def speeds(v: np.ndarray) -> np.ndarray:
    """Picture widths a second between each two pictures: the middle one of the shifts of many patches."""
    ys, xs = range(0, H - P + 1, 26), range(0, W - P + 1, 24)
    win = np.outer(np.hanning(P), np.hanning(P)).astype(np.float32)
    cut = lambda f: np.stack([f[y:y + P, x:x + P] for y in ys for x in xs])      # noqa: E731
    out, last = [], None
    for f in v:
        p = cut(f)
        p = p - p.mean((1, 2), keepdims=True)
        now = (np.fft.rfft2(p * win), p.std((1, 2)))
        if last is not None:
            use = (now[1] > 5) & (last[1] > 5)
            if use.sum() < 4:
                out.append(0.0)
            else:
                x = now[0][use] * np.conj(last[0][use])
                c = np.fft.irfft2(x / (np.abs(x) + 60), s=(P, P))
                k = c.reshape(len(c), -1).argmax(1)
                dy, dx = (k // P + P // 2) % P - P // 2, (k % P + P // 2) % P - P // 2
                out.append(float(np.median(np.hypot(dx, dy))) / W * FPS)
        last = now
    return np.convolve(out, np.ones(3) / 3, "same") if len(out) > 3 else np.array(out)


def spans(on: np.ndarray, least: float) -> list[tuple[float, float]]:
    """(begin, length) in seconds of every stretch that is at least `least` long."""
    edge = np.flatnonzero(np.diff(np.r_[0, on.astype(int), 0]))
    return [(a / FPS, (b - a) / FPS) for a, b in zip(edge[::2], edge[1::2], strict=True) if (b - a) / FPS >= least]


def rhythm(film: Path) -> str:
    """'' when the film moves like the owner's example (rest 53 percent, 7 rushes in 10 s of a third of a second, up to 1.8 widths a second), else what is wrong. With room on every side."""
    d = look(film)
    if d["seconds"] < 8:
        return ""
    bad = []
    if d["rushes"] < 3 or d["top"] < .8:
        bad.append(f"the camera rushes only {d['rushes']:.1f} times in 10 seconds, 5 to 7 are right")
    if d["gap"] > 8:
        bad.append(f"for {d['gap']:.0f} seconds in a row it does not rush at all")
    if d["calm"] < .25:
        bad.append(f"it rests only {d['calm'] * 100:.0f} percent of the time, 45 to 65 are right")
    if d["still"] > .5:
        bad.append(f"the picture is quite still {d['still'] * 100:.0f} percent of the time: let the camera creep and the people act while it rests")
    return "the movement is not like the example: " + "; ".join(bad) + ". Correct the stops of travel()" if bad else ""


def look(film: Path) -> dict:
    s = speeds(pictures(film))
    n = max(1, len(s)) / FPS
    calm, rush = spans(s < .3, .4), spans(s > .8, .1)
    return {"seconds": n, "calm": sum(x[1] for x in calm) / n, "rushes": len(rush) / n * 10, "rush": float(np.median([x[1] for x in rush])) if rush else 0.0, "top": float(np.percentile(s, 97)) if len(s) else 0.0,
            "still": sum(x[1] for x in spans(s < .01, 1.0)) / n, "gap": max((b[0] - a[0] - a[1] for a, b in zip([(0, 0), *rush], [*rush, (n, 0)], strict=True)), default=n), "speeds": s}
