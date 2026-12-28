"""Speaker verification, so only the owner's voice drives the machine.

Enrol once (`assistant enrol-voice`), and every later utterance is compared to
that embedding. An assistant that can run shell commands should not obey the
television.

Needs `resemblyzer`. Without it, speaker_lock degrades to "allow", and says so
rather than silently letting anyone through.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np

from ..kernel.config import CONFIG_DIR

PROFILE = CONFIG_DIR / "voiceprint.npy"
THRESHOLD = 0.72


def _encoder():
    from resemblyzer import VoiceEncoder
    return VoiceEncoder("cpu")


def enrol(samples: list[bytes]) -> str:
    try:
        enc = _encoder()
    except Exception:
        return "Speaker lock needs: pip install resemblyzer"
    vecs = []
    for pcm in samples:
        audio = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
        if len(audio) < 16000:
            continue
        vecs.append(enc.embed_utterance(audio))
    if not vecs:
        return "No usable audio — read a couple of sentences out loud."
    PROFILE.parent.mkdir(parents=True, exist_ok=True)
    np.save(PROFILE, np.mean(vecs, axis=0))
    return f"Voice enrolled from {len(vecs)} sample(s). speaker_lock will now apply."


def matches_owner(pcm16: bytes) -> tuple[bool, str]:
    if not PROFILE.exists():
        return True, "no voiceprint enrolled (run: assistant enrol-voice)"
    try:
        enc = _encoder()
    except Exception:
        return True, "resemblyzer not installed; speaker lock inactive"
    ref = np.load(PROFILE)
    audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
    if len(audio) < 16000:
        return False, "too short to verify"
    vec = enc.embed_utterance(audio)
    sim = float(np.dot(ref, vec) / (np.linalg.norm(ref) * np.linalg.norm(vec)))
    return (sim >= THRESHOLD), f"similarity {sim:.2f} (need {THRESHOLD})"
