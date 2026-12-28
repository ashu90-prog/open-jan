"""The narrator: Kokoro on this PC, sentence by sentence, listened to again before it is used.

What comes out is the clock of the film: voice.wav, words.json with the time of every word, captions.srt.
A sentence the listener does not understand is said again a little slower.
"""
from __future__ import annotations

import difflib
import json
import re
import wave
from pathlib import Path

RATE = 24000
# number in the voice file, speed, what espeak should speak
VOICES = {"michael": (6, 1.06, "en-us"), "adam": (5, 1.06, "en-us"), "bella": (1, 1.05, "en-us"), "nicole": (2, 1.1, "en-us"), "sarah": (3, 1.06, "en-us"), "sky": (4, 1.05, "en-us"),
          "emma": (7, 1.06, "en-gb-x-rp"), "isabella": (8, 1.06, "en-gb-x-rp"), "george": (9, 1.04, "en-gb-x-rp"), "lewis": (10, 1.04, "en-gb-x-rp")}
# the newer, livelier voices (Kokoro 1.0): speed, how much higher they are lifted. Narrators of the big story shorts speak at 170 to 213 Hz with a lot of melody
LIVELY = {"fenrir": ("am_fenrir", 1.2, 1.17), "sarah": ("af_sarah", 1.18, 1.0), "eric": ("am_eric", 1.15, 1.08), "puck": ("am_puck", 1.15, 1.2), "heart": ("af_heart", 1.18, 1.0)}
ONES = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
TENS = "x x twenty thirty forty fifty sixty seventy eighty ninety".split()


def number(n: int) -> str:
    if n < 20:
        return ONES[n]
    if n < 100:
        return TENS[n // 10] + (" " + ONES[n % 10] if n % 10 else "")
    if n < 1000:
        return ONES[n // 100] + " hundred" + (" " + number(n % 100) if n % 100 else "")
    for size, word in ((10 ** 9, "billion"), (10 ** 6, "million"), (1000, "thousand")):
        if n >= size:
            return number(n // size) + " " + word + (" " + number(n % size) if n % size else "")
    return str(n)


def plain(text: str) -> list[str]:
    """Words the way a listener writes them, for comparing."""
    t = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    t = re.sub(r"\d+", lambda m: number(int(m[0])) if len(m[0]) < 13 else m[0], t).replace("%", " percent ")
    return re.findall(r"[a-z]+", t.replace("’", "").replace("'", ""))


def heard_right(want: str, got: str) -> float:
    a, b = "".join(plain(want)), "".join(plain(got))
    return difflib.SequenceMatcher(None, a, b, autojunk=False).ratio() if a else 1.0


def word_times(text: str, tokens: list[str], stamps: list[float], start: float, end: float) -> list[dict]:
    """When each written word is spoken. From what the listener heard where the two agree, spread evenly between."""
    words = text.split()
    heard, now, at = [], "", 0.0
    for tok, t in zip(tokens, stamps):
        if tok[:1] in (" ", "▁") or not now:
            if now:
                heard.append((now, at))
            now, at = tok.strip(" ▁"), t
        else:
            now += tok
    if now:
        heard.append((now, at))
    key = lambda w: "".join(plain(w))                       # noqa: E731
    a, b = [key(w) for w in words], [key(w) for w, _t in heard]
    begins: list[float | None] = [None] * len(words)
    for i, j, n in difflib.SequenceMatcher(None, a, b, autojunk=False).get_matching_blocks():
        for k in range(n):
            if a[i + k]:
                begins[i + k] = min(end, max(start, heard[j + k][1]))
    if words and begins[0] is None:
        begins[0] = start
    size = [max(1, len(w)) for w in words]
    i = 0
    while i < len(words):
        if begins[i] is None:
            j = next((k for k in range(i, len(words)) if begins[k] is not None), len(words))
            a0, b0 = begins[i - 1], begins[j] if j < len(words) else end
            whole, run = sum(size[i - 1:j]), 0
            for k in range(i, j):
                run += size[k - 1]
                begins[k] = a0 + (b0 - a0) * run / whole
            i = j
        i += 1
    for i in range(1, len(words)):
        begins[i] = max(begins[i], begins[i - 1] + 0.02)
    return [{"word": w, "start": round(begins[i], 3), "end": round(begins[i + 1] if i + 1 < len(words) else end, 3)} for i, w in enumerate(words)]


class Narrator:
    def __init__(self, voice: str = "michael", speed: float = 1.0):
        from ..kernel.config import ROOT
        new, self.new = ROOT / "models" / "kokoro-v1", None
        if voice in LIVELY and (new / "model.onnx").is_file():
            import numpy as np
            import onnxruntime as ort
            from piper_tts.phonemize_espeak import EspeakPhonemizer
            name, own, self.lift = LIVELY[voice]
            o = ort.SessionOptions()
            o.intra_op_num_threads = 4
            self.new, self.esp = ort.InferenceSession(str(new / "model.onnx"), o, providers=["CPUExecutionProvider"]), EspeakPhonemizer()
            self.tok = json.loads((new / "tokenizer.json").read_text("utf-8"))["model"]["vocab"]
            self.styles = np.fromfile(new / "voices" / f"{name}.bin", np.float32).reshape(-1, 1, 256)
        else:
            from ..voice.tts import Kokoro
            self.k = Kokoro(ROOT / "models" / "kokoro")
            self.sid, own, self.lang = VOICES.get(voice, VOICES["michael"])
        self.speed, self.ear = own * speed, None

    def _lively(self, text: str, slower: float):
        """Spoken slower and played back faster by the same amount: the same pace, but higher. What somebody in the story says is higher still."""
        import unicodedata

        import numpy as np
        from piper_tts.phonemize_espeak import ESPEAK_LOCK

        from ..voice.tts import sounds
        lift = self.lift * (1.07 if text.lstrip()[:1] in "\"\u201c" else 1.0)
        with ESPEAK_LOCK:
            ph = " ".join("".join(p) for p in self.esp.phonemize("en-us", sounds(text)))
        ids = [self.tok[c] for c in unicodedata.normalize("NFC", ph) if c in self.tok][:509]
        if not ids:
            return np.zeros(0, np.float32)
        x = self.new.run(None, {"input_ids": np.array([[0, *ids, 0]], np.int64), "style": self.styles[min(len(ids), len(self.styles) - 1)], "speed": np.array([self.speed * slower / lift], np.float32)})[0].ravel()
        n = int(len(x) / lift)
        return np.interp(np.arange(n) * lift, np.arange(len(x)), x).astype(np.float32)

    def say(self, text: str, slower: float = 1.0):
        if self.new is not None:
            import numpy as np
            x = self._lively(text, slower)
            loud = np.flatnonzero(np.abs(x) > 0.012)
            return x[max(0, loud[0] - 480):loud[-1] + 1200] if len(loud) else x
        import unicodedata

        import numpy as np
        from piper_tts.phonemize_espeak import ESPEAK_LOCK

        from ..voice.tts import sounds
        with ESPEAK_LOCK:
            ph = " ".join("".join(p) for p in self.k.esp.phonemize(self.lang, sounds(text)))
        ids = [self.k.tok[c] for c in unicodedata.normalize("NFC", ph) if c in self.k.tok][:509]
        if not ids:
            return np.zeros(0, np.float32)
        x = self.k.net.run(None, {self.k.first: np.array([[0, *ids, 0]], np.int64), "style": self.k.styles[self.sid, len(ids)], "speed": np.array([self.speed * slower], np.float32)})[0].ravel()
        loud = np.flatnonzero(np.abs(x) > 0.012)              # the pauses are set by us, not by the model
        return x[max(0, loud[0] - 480):loud[-1] + 1200].astype(np.float32) if len(loud) else x

    def listen(self, x) -> tuple[str, list[str], list[float]]:
        import numpy as np
        if self.ear is None:
            from ..voice.stt import ParakeetSTT
            self.ear = ParakeetSTT()._r
        n = int(len(x) * 16000 / RATE)
        y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)
        st = self.ear.create_stream()
        st.accept_waveform(16000, np.pad(y, 4000))
        self.ear.decode_stream(st)
        return st.result.text, list(st.result.tokens), [t - 0.25 for t in st.result.timestamps]

    def make(self, sentences: list[str], folder: Path, pause: float = 0.22) -> dict:
        """Speak it all. Returns {seconds, words per minute, worst: how well the worst sentence was understood}."""
        import numpy as np
        out, words, rows, at, worst = [np.zeros(int(.05 * RATE), np.float32)], [], [], .05, 1.0
        for text in sentences:
            best = None
            for slower in (1.0, 0.94, 0.88):
                x = self.say(text, slower)
                got, toks, stamps = self.listen(x)
                score = heard_right(text, got)
                if best is None or score > best[0]:
                    best = (score, x, toks, stamps, got)
                if score >= 0.93:
                    break
            score, x, toks, stamps, got = best
            worst = min(worst, score)
            end = at + len(x) / RATE
            w = word_times(text, toks, [at + s for s in stamps], at, end - .04)
            words += w
            rows.append({"text": text, "start": round(at, 3), "end": round(end, 3), "understood": round(score, 2), "heard": got})
            out += [x, np.zeros(int(pause * RATE), np.float32)]
            at = end + pause
        x = np.concatenate(out[:-1] + [np.zeros(int(.25 * RATE), np.float32)])
        x = x / max(1e-6, float(np.abs(x).max())) * .89
        folder.mkdir(parents=True, exist_ok=True)
        with wave.open(str(folder / "voice.wav"), "wb") as f:
            f.setnchannels(1), f.setsampwidth(2), f.setframerate(RATE)
            f.writeframes((x * 32767).astype("<i2").tobytes())
        (folder / "words.json").write_text(json.dumps({"seconds": round(len(x) / RATE, 3), "sentences": rows, "words": words}, indent=1, ensure_ascii=False), "utf-8")
        (folder / "captions.srt").write_text(captions(words), "utf-8")
        return {"seconds": len(x) / RATE, "wpm": round(len(words) / (len(x) / RATE) * 60), "worst": round(worst, 2)}


def captions(words: list[dict], most: int = 3) -> str:
    """Up to three words at a time, never across the end of a sentence."""
    out, row = [], []
    stamp = lambda t: f"{int(t // 3600):02d}:{int(t % 3600 // 60):02d}:{int(t % 60):02d},{int(round(t % 1 * 1000)) % 1000:03d}"      # noqa: E731
    for w in words:
        row.append(w)
        if len(row) >= most or re.search(r"[.!?,;:]$", w["word"]):
            out.append(row)
            row = []
    if row:
        out.append(row)
    return "\n".join(f"{i}\n{stamp(r[0]['start'])} --> {stamp(r[-1]['end'])}\n{' '.join(w['word'] for w in r)}\n" for i, r in enumerate(out, 1))
