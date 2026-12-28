"""Record a voiceprint so speaker_lock can tell the owner from the television."""

from __future__ import annotations

SENTENCES = [
    "The quick brown fox jumps over the lazy dog.",
    "I would like to check the status of my servers.",
    "Open the downloads folder and scroll down.",
]


def run_enrol(assistant) -> int:
    try:
        import sounddevice as sd
    except ImportError:
        print("Needs: pip install sounddevice numpy resemblyzer")
        return 1
    from .manager import SAMPLE_RATE
    from .speaker_id import enrol

    print("\nI will record three short sentences. Speak normally.\n")
    samples: list[bytes] = []
    for i, line in enumerate(SENTENCES, 1):
        input(f"  [{i}/3] Press Enter, then read: \"{line}\" ")
        rec = sd.rec(int(4.0 * SAMPLE_RATE), samplerate=SAMPLE_RATE,
                     channels=1, dtype="int16")
        sd.wait()
        samples.append(rec.tobytes())
        print("      captured")
    print()
    print(enrol(samples))
    assistant.cfg.set("voice.speaker_lock", True)
    assistant.cfg.save()
    print("speaker_lock is now on in config.")
    return 0
