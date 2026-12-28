"""Speech to text, offline.

Parakeet (NVIDIA, through sherpa-onnx) is the default. Measured on this PC with
60 real recordings of 9 Indian English speakers: 10.2 % of words wrong, against
15.8 % for Moonshine. Vosk, the old default, wrote "Jan" as "jen", "then" or
"don't" and dropped to about real-time speed. Parakeet takes 3 s and ~720 MB to
load, which is why it is loaded when speech starts and dropped when idle.

faster-whisper segfaults on this machine (ctranslate2 crashes on model load), so
it stays opt-in. Every engine has the same `transcribe(pcm16) -> str`.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16_000


def _resample(pcm: np.ndarray, src_rate: int, dst_rate: int = SAMPLE_RATE) -> np.ndarray:
    if src_rate == dst_rate:
        return pcm
    idx = (np.arange(int(len(pcm) * dst_rate / src_rate)) * src_rate / dst_rate)
    return pcm[np.clip(idx.astype(np.int64), 0, len(pcm) - 1)]


def find_vosk_model(name: str = "") -> Path | None:
    """Locate the Vosk model folder under models/vosk/."""
    from ..kernel.config import ROOT
    base = ROOT / "models" / "vosk"
    if name:
        direct = Path(name)
        if direct.is_dir():
            return direct
        cand = base / name
        if cand.is_dir():
            return cand
    if not base.exists():
        return None
    # A Vosk model is a directory containing `am` or `conf`.
    for d in sorted(base.iterdir()):
        if d.is_dir() and ((d / "conf").exists() or (d / "am").exists()):
            return d
    return None


class VoskSTT:
    """Offline recogniser. Keeps one model resident and a recogniser per call."""

    engine = "vosk"

    def __init__(self, model: str = "", **_ignored):
        from vosk import Model, SetLogLevel
        SetLogLevel(-1)                      # Kaldi is extremely chatty otherwise
        path = find_vosk_model(model)
        if path is None:
            raise RuntimeError(
                "No Vosk model found. Download the small English model:\n"
                "  https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip\n"
                "and unzip it into models/vosk/")
        self.path = path
        self._model = Model(str(path))

    def transcribe(self, pcm16: bytes, rate: int = SAMPLE_RATE) -> str:
        from vosk import KaldiRecognizer
        audio = np.frombuffer(pcm16, dtype=np.int16)
        if rate != SAMPLE_RATE:
            audio = _resample(audio, rate)
        rec = KaldiRecognizer(self._model, SAMPLE_RATE)
        rec.SetWords(False)
        rec.AcceptWaveform(audio.tobytes())
        try:
            return str(json.loads(rec.FinalResult()).get("text", "")).strip()
        except json.JSONDecodeError:
            return ""


def _speech_dir(name: str) -> Path | None:
    from ..kernel.config import ROOT
    d = ROOT / "models" / "speech" / name
    return d if (d / "tokens.txt").is_file() else None


class ParakeetSTT:
    engine = "parakeet"

    def __init__(self, **_ignored):
        import sherpa_onnx as so
        d = _speech_dir("parakeet")
        if d is None:
            raise RuntimeError("the Parakeet speech model is not in models/speech/parakeet")
        self._r = so.OfflineRecognizer.from_transducer(
            encoder=str(d / "encoder.int8.onnx"), decoder=str(d / "decoder.int8.onnx"),
            joiner=str(d / "joiner.int8.onnx"), tokens=str(d / "tokens.txt"),
            num_threads=4, model_type="nemo_transducer")

    def transcribe(self, pcm16: bytes, rate: int = SAMPLE_RATE) -> str:
        audio = np.frombuffer(pcm16, dtype=np.int16)
        if rate != SAMPLE_RATE:
            audio = _resample(audio, rate)
        out = []
        for i in range(0, len(audio), 60 * SAMPLE_RATE):     # long recordings in minutes
            x = np.pad(audio[i:i + 60 * SAMPLE_RATE].astype(np.float32) / 32768, 4000)
            st = self._r.create_stream()
            st.accept_waveform(SAMPLE_RATE, x)
            self._r.decode_stream(st)
            out.append(st.result.text.strip())
        return " ".join(t for t in out if t)


class WhisperSTT:
    """faster-whisper. More accurate, but it segfaults on some machines
    (including this one) -- opt in deliberately."""

    engine = "faster-whisper"

    def __init__(self, model: str = "tiny.en", compute: str = "int8",
                 device: str = "cpu", **_ignored):
        from faster_whisper import WhisperModel
        from ..kernel.config import ROOT
        local = ROOT / "models" / "whisper" / model
        self._m = WhisperModel(str(local) if local.is_dir() else model,
                               device=device, compute_type=compute)

    def transcribe(self, pcm16: bytes, rate: int = SAMPLE_RATE) -> str:
        audio = np.frombuffer(pcm16, dtype=np.int16).astype(np.float32) / 32768.0
        if rate != SAMPLE_RATE:
            audio = _resample(np.frombuffer(pcm16, dtype=np.int16),
                              rate).astype(np.float32) / 32768.0
        segments, _ = self._m.transcribe(
            audio, beam_size=1, vad_filter=True, language="en",
            vad_parameters={"min_silence_duration_ms": 400},
            condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segments).strip()


class CloudWhisper:
    """Whisper large v3 through the owner's own gateway: English, Hindi and the mix of both.

    The offline recogniser knows English only: "Brave pe Myntra kholo" came out as
    "Brave Pimentra column". It still listens first and decides whether Jan was
    spoken to, so what other people in the room say never leaves the PC.
    """

    engine = "whisper-cloud"
    HINT = ("Jan, open Notepad. Jan, YouTube kholo. Brave pe Myntra kholo. Jan, mera homework check karo. "
            "Jan, aaj kya karna hai? {names}")

    def __init__(self, base_url: str, api_key: str, model: str = "groq/whisper-large-v3", names: str = ""):
        import httpx
        self.url = base_url.rstrip("/") + "/audio/transcriptions"
        self.model, self.hint = model, self.HINT.format(names=names).strip()[:800]
        self._http = httpx.Client(timeout=httpx.Timeout(7.0, connect=2.0),
                                  headers={"Authorization": f"Bearer {api_key}"} if api_key else {})
        self._rest_until = 0.0

    def close(self) -> None:
        self._http.close()

    def transcribe(self, pcm16: bytes) -> str:
        """The words, or '' when the service cannot be used just now."""
        import io
        import time
        import wave
        if time.time() < self._rest_until:
            return ""
        buf = io.BytesIO()
        with wave.open(buf, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SAMPLE_RATE)
            w.writeframes(pcm16)
        try:
            text = self._ask(buf.getvalue())
            if ODD.search(text):              # guessed Urdu, Chinese...: ask for Hindi outright
                text = self._ask(buf.getvalue(), language="hi")
        except Exception:
            self._rest_until = time.time() + 20      # use the offline one meanwhile
            return ""
        return "" if GHOST.match(text) or text.strip(" .") in self.hint and len(text) > 45 else text

    def _ask(self, wav: bytes, **more) -> str:
        r = self._http.post(self.url, files={"file": ("say.wav", wav, "audio/wav")},
                            data={"model": self.model, "response_format": "json", "temperature": "0",
                                  "prompt": self.hint, **more})
        r.raise_for_status()
        return str(r.json().get("text") or "").strip()


# Letters of neither English nor Hindi, and what Whisper "hears" in silence.
ODD = re.compile(r"[\u0400-\u06ff\u0980-\u0dff\u3040-\u9fff\uac00-\ud7af]")
GHOST = re.compile(r"(?i)^\W*(?:thank you(?: for watching| so much)?|thanks for watching|please subscribe.*|bye|"
                   r"subtitles? by.*|you|धन्यवाद)\W*$")


def SpeechToText(model: str = "", compute: str = "int8", device: str = "cpu",
                 engine: str = "auto"):
    """Build the configured recogniser, falling back to Vosk if the other
    engine cannot even be constructed."""
    engine = (engine or "auto").lower()
    if engine in ("auto", "parakeet"):
        try:
            return ParakeetSTT()
        except Exception:
            if engine == "parakeet":
                raise
            return VoskSTT(model=model)
    if engine in ("whisper", "faster-whisper"):
        try:
            return WhisperSTT(model=model or "tiny.en", compute=compute, device=device)
        except Exception as e:
            raise RuntimeError(
                f"faster-whisper could not start ({e}). It segfaults on some "
                f"machines; set voice.stt_engine: vosk in config.") from e
    return VoskSTT(model=model)
