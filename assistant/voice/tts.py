"""Speech out, with a fallback chain.

Order: Piper (free, offline, good) -> Kokoro (free, offline, nicer voices,
heavier) -> Windows SAPI (always present, robotic). The chain means voice never
hard-fails: worst case the machine's own synthesiser answers.

Piper is the recommendation. Note the upstream repo rhasspy/piper is archived
and development moved to OHF-Voice/piper1-gpl, which is why the install hint
points at the `piper-tts` package rather than the old repo.
"""

from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import time
import wave
from pathlib import Path


def find_voice(name: str) -> Path | None:
    """Locate a Piper voice on disk.

    Piper voices are two files -- `<voice>.onnx` and `<voice>.onnx.json` -- and
    the library wants the path to the first. They are downloaded into
    `models/piper/` (see `assistant voice-setup`), so a config value of
    "en_US-amy-medium" resolves to a real file without the owner pasting paths.
    """
    from ..kernel.config import ROOT
    if not name:
        return None
    direct = Path(name)
    if direct.is_file():
        return direct
    base = ROOT / "models" / "piper"
    if not base.exists():
        return None
    exact = list(base.rglob(f"{name}.onnx"))
    if exact:
        return exact[0]
    loose = sorted(base.rglob("*.onnx"))
    return loose[0] if loose else None


class Kokoro:
    """A natural British voice, made on this PC (Kokoro 82M, Apache 2.0).

    Driven directly, with espeak giving the sounds: names and new words are then
    pronounced by rule instead of being skipped. About 0.8 s of work per second of
    speech here, so it speaks sentence by sentence and makes the next one meanwhile.
    """

    VOICES = {"friday": (7, 1.04), "jarvis": (9, 1.0)}      # calm British woman / man
    RATE = 24000

    def __init__(self, folder: Path):
        import numpy as np
        import onnxruntime as ort
        from piper_tts.phonemize_espeak import EspeakPhonemizer
        self.tok = {}
        for line in (folder / "tokens.txt").read_text(encoding="utf-8").splitlines():
            a, b = line.rsplit(" ", 1)
            self.tok[a or " "] = int(b)
        self.styles = np.fromfile(folder / "voices.bin", np.float32).reshape(-1, 511, 1, 256)
        o = ort.SessionOptions()
        o.intra_op_num_threads = 4
        self.net = ort.InferenceSession(str(folder / "model.int8.onnx"), o, providers=["CPUExecutionProvider"])
        self.first = self.net.get_inputs()[0].name
        self.esp = EspeakPhonemizer()

    def make(self, text: str, who: str):
        import unicodedata

        import numpy as np
        from piper_tts.phonemize_espeak import ESPEAK_LOCK
        sid, speed = self.VOICES.get(who, self.VOICES["friday"])
        with ESPEAK_LOCK:
            ph = " ".join("".join(p) for p in self.esp.phonemize("en-gb-x-rp", text))
        ids = [self.tok[c] for c in unicodedata.normalize("NFC", ph) if c in self.tok][:509]
        if not ids:
            return np.zeros(0, np.float32)
        return self.net.run(None, {self.first: np.array([[0, *ids, 0]], np.int64), "style": self.styles[sid, len(ids)],
                                   "speed": np.array([speed], np.float32)})[0].ravel()


# Said the way they are said here, not the way they are spelled.
SOUNDS = {"Jan": "Jaan", "Myntra": "Mintra", "9Router": "nine router", "npm": "N P M", "ICSE": "I C S E", "CBSE": "C B S E",
          "UI": "U I", "API": "A P I", "PC": "P C", "GB": "gigabytes", "MB": "megabytes", "WhatsApp": "Whats app", "YouTube": "You tube",
          "Diwali": "Dee-waali", "Groq": "Grock", "e.g.": "for example", "i.e.": "that is",
          "etc.": "and so on", "vs": "versus"}


def sounds(text: str) -> str:
    """Text as it should be read out."""
    t = re.sub(r"(?:₹|\bRs\.?)\s?([\d,.]*\d)", r"\1 rupees", text)
    t = re.sub(r"\$\s?([\d,.]*\d)", r"\1 dollars", t)
    t = re.sub(r"(\d)\s?°\s?C\b", r"\1 degrees", t)
    t = re.sub(r"(\d)\s?%", r"\1 percent", t)
    t = re.sub(r"\b(\d{1,2}):00\b", r"\1 o'clock", t)
    t = re.sub(r"(\d)\s*[x×]\s*(\d)", r"\1 times \2", t)
    t = re.sub(r"(\d)\s*[–-]\s*(\d)", r"\1 to \2", t)
    t = re.sub(r"[\u2190-\u2bff\U0001f000-\U0001faff]", " ", t).replace("&", " and ").replace("—", ", ").replace(" = ", " equals ")
    for w, s in SOUNDS.items():
        t = re.sub(rf"(?<!\w){re.escape(w)}(?!\w)", s, t)
    return re.sub(r"\s+", " ", t).strip()


def pieces(text: str) -> list[str]:
    """Sentences; the very first one is kept short, so speech starts sooner."""
    out: list[str] = []
    for s in re.split(r"(?<=[.!?])\s+", text.strip()):
        while len(s) > 220 or (not out and len(s) > 70):
            top = 220 if out else 70
            cut = max(s.rfind(p, 15, top) for p in (", ", "; ", ": "))
            if cut < 0:
                if len(s) <= 220:
                    break
                cut = s.rfind(" ", 0, 220)
            out.append(s[:cut + 1].strip())
            s = s[cut + 1:].strip()
        if s:
            out.append(s)
    return out


class TextToSpeech:
    def __init__(self, engine: str = "piper", voice: str = "en_US-amy-medium",
                 hindi: str = "", persona: str = ""):
        self.persona = persona
        self._kok = None
        self.stopped = False
        self.hindi = hindi
        self.meter: list = [0.0, []]
        self.requested = engine
        self.voice = voice
        self._loaded = None            # a resident PiperVoice, once used
        self._loaded_path: Path | None = None
        self.engine = self._pick(engine)

    def _pick(self, engine: str) -> str:
        if engine == "piper" and self._piper_ok():
            return "piper"
        if engine == "kokoro":
            try:
                import kokoro  # noqa: F401
                return "kokoro"
            except Exception:
                pass
        if self._piper_ok():
            return "piper"
        return "sapi"

    def _piper_ok(self) -> bool:
        """Piper is usable only if BOTH the library and a voice file exist."""
        have_lib = bool(shutil.which("piper"))
        if not have_lib:
            try:
                import piper  # noqa: F401
                have_lib = True
            except Exception:
                have_lib = False
        return have_lib and find_voice(self.voice) is not None

    def say(self, text: str) -> None:
        if not text.strip():
            return
        self.stopped = False
        if self.persona and not re.search(r"[\u0900-\u097f]", text):
            from ..kernel.config import ROOT
            folder = ROOT / "models" / "kokoro"
            if (folder / "model.int8.onnx").is_file():
                try:
                    return self._natural(sounds(text), folder)
                except Exception:
                    self.persona = ""              # the light voice from now on
        text = sounds(text)
        if self.engine == "piper":
            try:
                return self._piper(text)
            except Exception:
                self.engine = "sapi"
        if self.engine == "kokoro":
            try:
                return self._kokoro(text)
            except Exception:
                self.engine = "sapi"
        self._sapi(text)

    def _natural(self, text: str, folder: Path) -> None:
        import queue
        import threading

        import numpy as np
        import sounddevice as sd
        if self._kok is None:
            self._kok = Kokoro(folder)
        ready: queue.Queue = queue.Queue(maxsize=3)

        def make():
            try:
                for p in pieces(text):
                    if self.stopped:
                        break
                    ready.put(self._kok.make(p, self.persona))
            except Exception as e:
                ready.put(e)
            ready.put(None)
        threading.Thread(target=make, name="voice", daemon=True).start()
        said = False
        while (a := ready.get()) is not None:
            if isinstance(a, Exception):
                if said:
                    return
                raise a
            if self.stopped or not len(a):
                continue
            said, step = True, Kokoro.RATE // 20
            self.meter[:] = [time.time(), [min(1.0, float(np.abs(a[i:i + step]).mean()) * 6) for i in range(0, len(a), step)]]
            sd.play(a, Kokoro.RATE)
            sd.wait()

    def hush(self) -> None:
        """Stop talking now."""
        import sounddevice as sd
        self.stopped = True
        sd.stop()

    # -- engines -------------------------------------------------------
    def _piper(self, text: str) -> None:
        out = Path(tempfile.gettempdir()) / "assistant_tts.wav"
        # Hindi letters read by an English voice are noise.
        model = (find_voice(self.hindi) if re.search(r"[\u0900-\u097f]", text) else None) or find_voice(self.voice)
        if model is None:
            raise RuntimeError(
                f"No Piper voice found for {self.voice!r}. "
                "Run: python -m assistant voice-setup")
        # The Python API is preferred: it keeps the model resident between
        # sentences, so a spoken reply does not pay model load per sentence.
        try:
            from piper import PiperVoice
            if self._loaded is None or self._loaded_path != model:
                self._loaded = PiperVoice.load(str(model))
                self._loaded_path = model
            with wave.open(str(out), "wb") as wf:
                self._loaded.synthesize_wav(text, wf)
        except ImportError:
            exe = shutil.which("piper")
            if not exe:
                raise RuntimeError("piper is not installed: pip install piper-tts") from None
            subprocess.run([exe, "--model", str(model), "--output_file", str(out)],
                           input=text.encode("utf-8"), check=True,
                           capture_output=True, timeout=120)
        _play(out, self.meter)

    def _kokoro(self, text: str) -> None:
        import soundfile as sf
        from kokoro import KPipeline
        pipe = KPipeline(lang_code="a")
        out = Path(tempfile.gettempdir()) / "assistant_tts.wav"
        for _, _, audio in pipe(text, voice=self.voice or "af_bella"):
            sf.write(str(out), audio, 24000)
            break
        _play(out, self.meter)

    def _sapi(self, text: str) -> None:
        safe = text.replace("'", "''")
        subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             f"Add-Type -AssemblyName System.Speech; "
             f"(New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe}')"],
            capture_output=True, timeout=180)


def _play(path: Path, meter: list | None = None) -> None:
    try:
        import numpy as np
        import sounddevice as sd
        import soundfile as sf
        data, rate = sf.read(str(path), dtype="float32")
        if meter is not None:                    # how loud it is, 20 times a second, for the window
            step = max(1, rate // 20)
            meter[:] = [time.time(), [min(1.0, float(np.abs(data[i:i + step]).mean()) * 6)
                                      for i in range(0, len(data), step)]]
        sd.play(data, rate)
        sd.wait()
        return
    except Exception:
        pass
    subprocess.run(["powershell", "-NoProfile", "-Command",
                    f"(New-Object Media.SoundPlayer '{path}').PlaySync()"],
                   capture_output=True, timeout=180)
