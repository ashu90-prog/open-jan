"""Finds speech in a stream of sound. No kernel, no microphone: tests feed it files.

Silero decides what is a voice, so a fan or a keyboard does not set it off and
quiet speech is not missed. The last moments are always kept, so the start of
the first word survives: a one-syllable name used to be cut off before it was
ever recognised.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

RATE = 16_000
WINDOW = 512


def vad_model() -> Path:
    from ..kernel.config import ROOT
    return ROOT / "models" / "vad" / "silero_vad.onnx"


class Ears:
    def __init__(self, pause_s: float = 0.7, pre_s: float = 0.4, longest_s: float = 25.0, threshold: float = 0.4):
        import sherpa_onnx as so
        c = so.VadModelConfig()
        c.silero_vad.model = str(vad_model())
        c.silero_vad.threshold = threshold
        c.silero_vad.min_silence_duration = pause_s
        c.silero_vad.min_speech_duration = 0.15
        c.silero_vad.max_speech_duration = longest_s
        c.silero_vad.window_size = WINDOW
        c.sample_rate = RATE
        self._vad = so.VoiceActivityDetector(c, buffer_size_in_seconds=60)
        self.pre = int(pre_s * RATE)
        self.keep = int((longest_s + 5) * RATE)
        self._left = np.zeros(0, np.float32)
        self._hist = np.zeros(0, np.float32)
        self._seen = 0                      # samples given to the detector
        self.floor = 0.003                  # room noise
        self.peak = 0.03                    # how loud the voice has been lately
        self.level = 0.0

    @property
    def hearing(self) -> bool:
        return self._vad.is_speech_detected()

    def reset(self) -> None:
        self._vad.reset()
        self._left = np.zeros(0, np.float32)
        self._hist = np.zeros(0, np.float32)
        self._seen = 0

    def feed(self, x: np.ndarray) -> list[np.ndarray]:
        """Give it sound (float, 16 kHz); get back every finished utterance."""
        x = np.concatenate([self._left, x.astype(np.float32, copy=False)])
        n = len(x) // WINDOW * WINDOW
        self._left = x[n:].copy()
        out: list[np.ndarray] = []
        for i in range(0, n, WINDOW):
            w = x[i:i + WINDOW]
            rms = float(np.sqrt(np.mean(w * w)))
            self.level = rms
            # Follow the room: down quickly, up slowly, so speech is not learnt as noise.
            self.floor += (rms - self.floor) * (0.05 if rms < self.floor else 0.002)
            top = float(np.abs(w).max())
            self.peak = max(top, self.peak * 0.998)
            # A far or quiet voice is lifted, a silent room is not lifted into noise.
            gain = float(np.clip(0.4 / max(self.peak, 1e-4), 1.0, 20.0))
            gain = min(gain, 0.03 / max(self.floor, 1e-5)) if gain > 1 else 1.0
            self._vad.accept_waveform(np.clip(w * max(gain, 1.0), -1, 1))
            self._hist = np.concatenate([self._hist, w])[-self.keep:]
            self._seen += WINDOW
            while not self._vad.empty():
                seg = self._vad.front
                out.append(self._cut(seg.start, len(seg.samples)))
                self._vad.pop()
        return out

    def _cut(self, start: int, length: int) -> np.ndarray:
        base = self._seen - len(self._hist)
        a = max(0, start - self.pre - base)
        b = min(len(self._hist), start + length + RATE // 10 - base)
        return louder(self._hist[a:b].copy())


def louder(x: np.ndarray) -> np.ndarray:
    """Bring speech to a normal level; recognisers do badly with faint sound."""
    if not len(x):
        return x
    x = x - x.mean()
    peak = float(np.percentile(np.abs(x), 99.8))
    return np.clip(x * min(0.6 / max(peak, 1e-4), 30.0), -1, 1).astype(np.float32)
