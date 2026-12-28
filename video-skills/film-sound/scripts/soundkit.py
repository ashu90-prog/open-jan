"""Sound for films, made from numbers only (numpy). Every maker returns a stereo float array, 48 kHz.

    from soundkit import *
    s = Score(24)                                  # seconds
    s.add(air(24), 0, -30)                         # sound, start in s, level in dB
    s.add(pad("A2 E3 C4", 12), 4, -20, fade=2)
    s.duck(voice("voice.wav"), 6)                  # music steps back under the voice
    s.save("sound.wav")                            # -16 LUFS-ish, no clipping
"""
from __future__ import annotations

import re
import wave
import numpy as np

SR = 48000
rng = np.random.default_rng(7)


def seed(n): globals()["rng"] = np.random.default_rng(n)
def t(sec): return np.arange(int(sec * SR)) / SR
def db(x): return 10 ** (x / 20)


def hz(note):
    """'A4', 'C#3', 'Bb2' or a number."""
    if not isinstance(note, str):
        return float(note)
    m = re.fullmatch(r"([A-Ga-g])([#b]?)(-?\d)", note)
    k = {"C": -9, "D": -7, "E": -5, "F": -4, "G": -2, "A": 0, "B": 2}[m[1].upper()] + {"#": 1, "b": -1, "": 0}[m[2]]
    return 440 * 2 ** ((k + 12 * (int(m[3]) - 4)) / 12)


def band(x, low=20, high=20000, soft=0.35):
    """Keep only what lies between two frequencies, with soft edges."""
    f = np.fft.rfftfreq(len(x), 1 / SR) + 1e-9
    g = 1 / (1 + (low / f) ** (2 / soft)) / (1 + (f / high) ** (2 / soft))
    return np.fft.irfft(np.fft.rfft(x, axis=0) * (g if x.ndim == 1 else g[:, None]), len(x), axis=0)


def noise(sec, low=20, high=20000):
    """Stereo noise, a little different left and right."""
    x = band(rng.standard_normal((int(sec * SR), 2)), low, high)
    return x / (np.abs(x).max() + 1e-9)


def env(n, a=.01, r=.3, hold=1.0):
    """Rise a, then fall over r (seconds), at the ends of n samples."""
    e = np.ones(n) * hold
    a, r = min(int(a * SR), n), min(int(r * SR), n)
    if a: e[:a] *= .5 - .5 * np.cos(np.linspace(0, np.pi, a))
    if r: e[-r:] *= .5 + .5 * np.cos(np.linspace(0, np.pi, r))
    return e


def wide(x, amount=.012):
    """A mono sound made a little broad."""
    d = int(amount * SR)
    return np.stack([x, np.concatenate([np.zeros(d), x[:-d]]) * .85 + x * .15], 1) if d and len(x) > d else np.stack([x, x], 1)


def pan(x, p):
    """p from -1 (left) to 1 (right)."""
    x = x if x.ndim == 2 else np.stack([x, x], 1)
    a = (p + 1) * np.pi / 4
    return x * np.array([np.cos(a), np.sin(a)]) * 1.41


def room(x, size=1.8, wet=.25, dark=5000):
    """Reverb: size in seconds, .4 a room, 1.8 a hall, 4 a temple."""
    x = x if x.ndim == 2 else np.stack([x, x], 1)
    n = int(size * SR)
    tail = band(rng.standard_normal((n, 2)), 120, dark) * np.exp(-6.9 * np.arange(n) / n)[:, None]
    tail /= np.sqrt((tail ** 2).sum(0)) + 1e-9
    m = 1 << int(np.ceil(np.log2(len(x) + n)))
    out = np.fft.irfft(np.fft.rfft(x, m, axis=0) * np.fft.rfft(tail, m, axis=0), m, axis=0)[:len(x) + n]
    out *= wet
    out[:len(x)] += x * (1 - wet * .5)
    return out


# -- places ------------------------------------------------------------------
def _slow(sec, speed=.2, low=.5):
    """A slow, uneven swell between low and 1."""
    k = max(4, int(sec * speed) + 4)
    p = np.interp(np.linspace(0, k - 1, int(sec * SR)), np.arange(k), rng.random(k))
    return low + (1 - low) * p


def air(sec): return noise(sec, 60, 500) * _slow(sec, .15, .7)[:, None]
def wind(sec): return noise(sec, 150, 900) * (_slow(sec, .5, .1) ** 2)[:, None] + .25 * noise(sec, 900, 3000) * (_slow(sec, .8, 0) ** 3)[:, None]
def water(sec): return .7 * noise(sec, 200, 1200) * _slow(sec, 1.2, .4)[:, None] + .35 * noise(sec, 1500, 6000) * (_slow(sec, 5, 0) ** 3)[:, None]
def waves(sec, every=7): return noise(sec, 150, 4000) * ((.5 + .5 * np.sin(2 * np.pi * t(sec) / every - 1.6)) ** 3 * .9 + .1)[:, None]


def grains(sec, per_second, low, high, length=.004):
    """Many tiny clicks: rain, fire, gravel, paper."""
    out = np.zeros((int(sec * SR), 2))
    n = int(length * SR)
    for i in rng.integers(0, max(1, len(out) - n), int(sec * per_second)):
        out[i:i + n] += pan(rng.standard_normal(n) * np.exp(-6 * np.arange(n) / n), rng.uniform(-.8, .8)) * rng.random() ** 2
    out = band(out, low, high)
    return out / (np.abs(out).max() + 1e-9)


def rain(sec): return .5 * noise(sec, 900, 9000) * .5 + .8 * grains(sec, 260, 900, 9000)
def fire(sec): return .5 * noise(sec, 60, 500) * _slow(sec, 3, .4)[:, None] + .9 * grains(sec, 22, 600, 9000, .007)
def city(sec): return .8 * noise(sec, 50, 350) * _slow(sec, .3, .6)[:, None] + .12 * noise(sec, 700, 2500) * (_slow(sec, .4, 0) ** 3)[:, None]


def birds(sec, how_many=6):
    out = np.zeros((int(sec * SR), 2))
    for _ in range(how_many):
        x, at, f = t(rng.uniform(.06, .16)), rng.uniform(0, max(.1, sec - 1.5)), rng.uniform(2300, 4800)
        for k in range(rng.integers(2, 6)):
            s = np.sin(2 * np.pi * np.cumsum(f * (1 + .12 * np.sin(np.linspace(0, np.pi * rng.uniform(1, 3), len(x))))) / SR) * env(len(x), .01, .04)
            i = int((at + k * rng.uniform(.14, .22)) * SR)
            if i + len(s) < len(out): out[i:i + len(s)] += pan(s, rng.uniform(-.7, .7)) * rng.uniform(.3, 1)
    return out


# -- hits and moves ------------------------------------------------------------
def whoosh(sec=.7, low=300, high=5000, to=.6):
    """Something passing; to = where in the sound it is nearest."""
    x, n = noise(sec, low, high), int(sec * SR)
    p = np.linspace(0, 1, n)
    e = np.where(p < to, (p / to) ** 3, ((1 - p) / (1 - to)) ** 2)
    side = np.linspace(-.8, .8, n)
    return x * e[:, None] * np.stack([np.sqrt(.5 - side / 2), np.sqrt(.5 + side / 2)], 1) * 1.4


def boom(sec=2.5, note=42):
    x = t(sec)
    y = np.sin(2 * np.pi * np.cumsum(note * (1 + 2.2 * np.exp(-x * 18))) / SR) * np.exp(-x * 2.4)
    y[:int(.03 * SR)] += band(rng.standard_normal(int(.03 * SR)), 200, 4000) * np.linspace(1, 0, int(.03 * SR)) * .4
    return wide(np.tanh(y * 1.6))


def riser(sec=3, low=200, high=6000):
    p = np.linspace(0, 1, int(sec * SR))
    f = low * (high / low) ** p
    return .55 * noise(sec, 500, 9000) * (p ** 3)[:, None] + .3 * wide(np.sin(2 * np.pi * np.cumsum(f / 4) / SR) * p ** 2)


def click(note=1800): return wide(np.sin(2 * np.pi * note * t(.05)) * np.exp(-t(.05) * 110))
def pop(note=420): x = t(.12); return wide(np.sin(2 * np.pi * np.cumsum(note * (1 + 1.4 * x / .12)) / SR) * np.exp(-x * 32))


def step(hard=.5):
    x = t(.22)
    return wide(np.sin(2 * np.pi * 75 * x) * np.exp(-x * 40) + hard * band(rng.standard_normal(len(x)), 300, 3500) * np.exp(-x * 60))


# -- instruments -----------------------------------------------------------------
def pluck(note, sec=2.5, bright=.5):
    """A string (guitar, harp, sitar with bright near 1)."""
    f, x = hz(note), t(sec)
    y = sum(np.sin(2 * np.pi * f * k * np.sqrt(1 + .0003 * k * k) * x + k) * np.exp(-x * (1.2 + k * (1.6 - bright))) / k ** (1.7 - bright) for k in range(1, 16) if f * k < 16000)
    return wide(y * env(len(x), .002, .2) * .5)


def piano(note, sec=3, loud=.7):
    f, x = hz(note), t(sec)
    y = sum(np.sin(2 * np.pi * f * k * np.sqrt(1 + .0004 * k * k) * x) * np.exp(-x * (.9 + f / 600 + k * .55)) * loud ** (k * .6) / k for k in range(1, 12) if f * k < 14000)
    return wide(y * env(len(x), .004, .25) * .6)


def bell(note, sec=5, metal=(.5, 1, 1.19, 1.56, 2, 2.74, 3.76, 5.4)):
    f, x = hz(note), t(sec)
    return wide(sum(np.sin(2 * np.pi * f * m * x + i) * np.exp(-x * (.6 + m * .7)) / (1 + i * .5) for i, m in enumerate(metal)) * env(len(x), .002, .3) * .3)


def flute(note, sec=2):
    f, x = hz(note), t(sec)
    v = f * (1 + .006 * np.sin(2 * np.pi * 5 * x) * np.clip(x * 2 - .4, 0, 1))
    p = 2 * np.pi * np.cumsum(v) / SR
    return wide((np.sin(p) + .3 * np.sin(2 * p) + .1 * np.sin(3 * p) + .05 * band(rng.standard_normal(len(x)), 1500, 6000)) * env(len(x), .09, .22) * .5)


def pad(notes, sec=8, bright=.4):
    """A soft chord: 'A2 E3 C4'. Slightly detuned voices, slow start and end."""
    x, out = t(sec), np.zeros((int(sec * SR), 2))
    for note in (notes.split() if isinstance(notes, str) else notes):
        f = hz(note)
        for side in (0, 1):
            for d in (-.003, .0015, .004):
                p = rng.uniform(0, 6.3)
                out[:, side] += sum(np.sin(2 * np.pi * f * (1 + d) * k * x + p * k) / k ** (2.4 - bright) for k in range(1, 9) if f * k < 9000)
    return out / (np.abs(out).max() + 1e-9) * env(len(x), min(1.5, sec / 3), min(2, sec / 3))[:, None]


def drone(note, sec): return pad([hz(note), hz(note) * 1.5, hz(note) * 2], sec, .55) * _slow(sec, .4, .75)[:, None]
def kick(): return boom(.45, 48)
def snare(): x = t(.22); return wide(np.sin(2 * np.pi * 185 * x) * np.exp(-x * 26) * .6 + band(rng.standard_normal(len(x)), 900, 9000) * np.exp(-x * 20) * .5)
def hat(open_=False): x = t(.3 if open_ else .06); return wide(band(rng.standard_normal(len(x)), 6500, 16000) * np.exp(-x * (11 if open_ else 70)) * .5)


def drum(note=95, sec=.7):
    """A hand drum, low (note 70) to high (note 220)."""
    x = t(sec)
    y = np.sin(2 * np.pi * np.cumsum(note * (1 + .5 * np.exp(-x * 30))) / SR) * np.exp(-x * 8)
    y[:600] += rng.standard_normal(600) * np.linspace(.4, 0, 600)
    return wide(y)


def voice(path):
    """A WAV file (any speed, mono or stereo) as an array."""
    with wave.open(str(path)) as w:
        assert w.getsampwidth() == 2, "16 bit WAV expected: ffmpeg -i in -c:a pcm_s16le -ar 48000 out.wav"
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, w.getnchannels()) / 32768
        r = w.getframerate()
    if r != SR:
        n = int(len(x) * SR / r)
        x = np.stack([np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x[:, c]) for c in range(x.shape[1])], 1)
    return np.repeat(x, 2, 1) if x.shape[1] == 1 else x[:, :2]


class Score:
    def __init__(self, sec): self.x = np.zeros((int(sec * SR), 2))

    def add(self, s, at=0.0, level=-12.0, fade=0.0, side=None):
        s = np.asarray(s, float)
        s = pan(s, side) if side is not None else s if s.ndim == 2 else np.stack([s, s], 1)
        if fade: s = s * env(len(s), fade, fade)[:, None]
        s = s / (np.abs(s).max() + 1e-9)
        i = max(0, int(at * SR)); s = s[:max(0, len(self.x) - i)]
        self.x[i:i + len(s)] += s * db(level)
        return self

    def duck(self, s, at=0.0, level=-3.0, under=-9.0):
        """Add a voice and let everything already there step back while it speaks."""
        i = int(at * SR); s = s[:max(0, len(self.x) - i)]
        on = np.zeros(len(self.x)); on[i:i + len(s)] = np.abs(s).max(1) > .02
        w = int(.35 * SR); c = np.cumsum(np.concatenate([np.zeros(w), on, np.zeros(w)]))
        near = np.clip((c[2 * w:] - c[:-2 * w]) / w * 3, 0, 1)
        self.x *= (1 - near * (1 - db(under)))[:, None]
        return self.add(s, at, level)

    def silence(self, start, end, edge=.08):
        n = len(self.x); g = np.ones(n); a, b = int(start * SR), min(n, int(end * SR)); g[a:b] = 0
        w = max(1, int(edge * SR)); g = np.convolve(g, np.ones(w) / w, "same") if n < 4e6 else g
        self.x *= g[:, None]
        return self

    def save(self, path, loud=-17.0):
        x = band(self.x - self.x.mean(0), 25, 19000)
        r = np.sqrt((x ** 2).mean(1)); live = r > r.max() * .05
        x *= db(loud) / (np.sqrt((x[live] ** 2).mean()) + 1e-9)
        x = np.where(np.abs(x) > .7, np.sign(x) * (.7 + .19 * np.tanh((np.abs(x) - .7) / .19)), x)
        e = int(.03 * SR); x[:e] *= np.linspace(0, 1, e)[:, None]; x[-e:] *= np.linspace(1, 0, e)[:, None]
        with wave.open(str(path), "wb") as w:
            w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes((x * 32767).astype("<i2").tobytes())
        return str(path)
