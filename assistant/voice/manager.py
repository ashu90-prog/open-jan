"""Optional voice, loaded lazily and unloaded when idle.

The hard requirement: **typing is primary and voice must cost nothing until it
is switched on.** So nothing in this file is imported at startup, no model is
constructed until `enable()`, and an idle timer frees everything again. Check
it yourself with `assistant health` before and after `/voice on`.

Pipeline when enabled
---------------------
    mic -> ears (Silero) -> [speaker check] -> STT -> was it "Jan ..."? -> kernel -> TTS

The name is recognised from the words, so "Jan, open Notepad" works in one
breath. For a few seconds after switching on, after "Jan" alone, and after each
reply, the name can be left out. Everything runs on this PC; speech that was not
for Jan is dropped without being stored.
"""

from __future__ import annotations

import asyncio
import contextlib
import re
import threading
import time
from collections.abc import Awaitable, Callable

from ..kernel.events import EventType

SAMPLE_RATE = 16_000

MISSING = """Voice needs extra packages. Install only what you want:

  pip install sounddevice numpy            # microphone capture (required)
  pip install sherpa-onnx                  # speech to text and voice detection, offline
  pip install piper-tts                    # speech out, offline and free

Then: /voice on
"""


class VoiceManager:
    def __init__(self, cfg, bus, on_utterance: Callable[[str], Awaitable[None]],
                 vault=None, on_stop: Callable[[], object] = lambda: None):
        self.cfg = cfg
        self.bus = bus
        self.on_utterance = on_utterance
        self.vault = vault
        self.active = False
        self._task: asyncio.Task | None = None
        self._stt = None
        self._lexicon = None
        self._tts = None
        self._ears = None
        self.stage = "waiting"
        self.talking = False           # the talk screen is open: no name needed
        self._cloud = None
        self._last_use = 0.0
        self._speaking = False
        self._deaf_until = 0.0            # the tail of our own voice in the room
        self._open_until = 0.0            # until then the name is not needed
        self._loading = threading.Lock()
        self.on_stop = on_stop

    # -- control -------------------------------------------------------
    async def enable(self) -> str:
        if self.active:
            return "voice is already on"
        try:
            import sounddevice  # noqa: F401
        except Exception:
            return MISSING
        self.active = True
        self._task = asyncio.create_task(self._loop())
        self.bus.emit(EventType.VOICE_STATE, state="on")
        wake = self._name()
        return ("listening — say " + f'"{wake}, open Notepad". For the next few seconds you can leave the name out.'
                if wake else "listening to everything said")

    def talk(self, on: bool) -> None:
        """The talk screen is open: everything said is for Jan, until it closes or goes quiet."""
        self.talking = on
        self._open_until = time.time() + (TALK_QUIET if on else 0)

    def live(self) -> dict:
        """How loud it is right now and what is going on, for the talk screen."""
        if not self.active:
            return {"stage": "off", "level": 0.0, "open": False}
        now, stage, level = time.time(), self.stage, 0.0
        if self._speaking:
            stage = "speaking"
            start, loud = self._tts.meter if self._tts is not None else (0, [])
            i = int((now - start) * 20)
            level = loud[i] if 0 <= i < len(loud) else 0.0
        elif self._ears is not None:
            level = min(1.0, max(0.0, self._ears.level - self._ears.floor * 1.5) / max(self._ears.peak * 0.45, 0.02))
            if stage == "waiting" and self._ears.hearing:
                stage = "hearing"
        return {"stage": stage, "level": round(level, 3), "open": now < self._open_until}

    async def disable(self) -> str:
        self.active = self.talking = False
        if self._task:
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await self._task
            self._task = None
        self._unload()
        self.bus.emit(EventType.VOICE_STATE, state="off")
        return "voice off — models unloaded, RAM released"

    def _unload(self) -> None:
        """Drop every model reference so the allocator can return the pages."""
        self._stt = self._tts = None
        self._lexicon = None
        if self._cloud:
            self._cloud.close()
        self._cloud = None
        import gc
        gc.collect()

    # -- lazy engines ----------------------------------------------------
    def _get_lexicon(self):
        """The owner's vocabulary, built once and kept."""
        if self._lexicon is None:
            from .lexicon import build
            self._lexicon = build(vault=getattr(self, "vault", None))
        return self._lexicon

    def _correct(self, text: str) -> str:
        """Repair words the acoustic model had no way of knowing."""
        if not self.cfg.get("voice.lexicon", True):
            return text
        try:
            fixed = self._get_lexicon().correct(text)
        except Exception:
            return text
        if fixed != text:
            self.bus.emit(EventType.VOICE_STATE, state="corrected",
                          heard=text, text=fixed)
        return fixed

    def _get_stt(self):
        with self._loading:
            if self._stt is None:
                from .stt import SpeechToText
                self._stt = SpeechToText(
                    engine=str(self.cfg.get("voice.stt_engine", "auto")),
                    model=str(self.cfg.get("voice.stt_model", "")),
                    compute=str(self.cfg.get("voice.stt_compute", "int8")))
            self._last_use = time.time()
            return self._stt

    def _get_cloud(self):
        """Whisper through the gateway, or None when it is off or not set up."""
        base = str(self.cfg.get("brain.base_url", "") or "")
        if not self.cfg.get("voice.cloud", True) or not base:
            return None
        if self._cloud is None:
            import os
            from .stt import CloudWhisper
            self._cloud = CloudWhisper(base, os.environ.get("CUSTOM_API_KEY", ""),
                                       str(self.cfg.get("voice.cloud_model", "groq/whisper-large-v3")),
                                       names="Myntra, Brave, Notepad, WhatsApp, Spotify.")
        return self._cloud

    def _get_tts(self):
        if self._tts is None:
            from .tts import TextToSpeech
            self._tts = TextToSpeech(
                engine=str(self.cfg.get("voice.tts_engine", "piper")),
                voice=str(self.cfg.get("voice.tts_voice", "en_US-amy-medium")),
                hindi=str(self.cfg.get("voice.hindi_voice", "")),
                persona=str(self.cfg.get("voice.persona_voice", "") or ""))
        self._last_use = time.time()
        return self._tts

    # -- speaking ----------------------------------------------------------
    async def speak(self, text: str) -> None:
        if not text.strip():
            return
        try:
            tts = self._get_tts()
        except Exception as e:
            self.bus.emit(EventType.ERROR, text=f"tts unavailable: {e}")
            return
        self._speaking = True
        self.bus.emit(EventType.SPEAK, text=text[:200])
        try:
            await asyncio.to_thread(tts.say, _speakable(text))
        except Exception as e:
            self.bus.emit(EventType.ERROR, text=f"tts failed: {e}")
        finally:
            self._deaf_until = time.time() + 0.35
            self._speaking = False
            # Time to answer back, counted from the end of what was said.
            self._open_until = max(self._open_until, time.time() + (TALK_QUIET if self.talking else float(self.cfg.get("voice.follow_up_s", 8))))

    def hush(self) -> None:
        """Stop speaking in the middle of a sentence."""
        if self._speaking and self._tts is not None:
            with contextlib.suppress(Exception):
                self._tts.hush()

    # -- the listen loop --------------------------------------------------
    def _name(self) -> str:
        """What Jan answers to. 'name' means its own name, '' means everything said."""
        w = str(self.cfg.get("voice.wake_word", "name") or "").strip()
        return str(self.cfg.name) if w.lower() == "name" else w

    async def _loop(self) -> None:
        import queue

        import numpy as np
        import sounddevice as sd

        from .ears import RATE, Ears

        loop = asyncio.get_running_loop()
        sound: queue.Queue = queue.Queue(maxsize=400)       # ~20 s
        said: asyncio.Queue = asyncio.Queue()
        lost = threading.Event()

        def cb(indata, frames, timeinfo, status):            # runs on the audio thread
            if self._speaking or time.time() < self._deaf_until:
                return                                       # don't transcribe ourselves
            with contextlib.suppress(queue.Full):
                sound.put_nowait(np.frombuffer(indata, np.int16).astype(np.float32) / 32768)

        try:
            ears = await asyncio.to_thread(
                Ears, float(self.cfg.get("voice.pause_s", 0.7)), 0.4)
        except Exception as e:
            self.bus.emit(EventType.ERROR, text=f"listening could not start: {e}")
            self.active = False
            self.bus.emit(EventType.VOICE_STATE, state="off")
            return

        self._ears, self.stage = ears, "waiting"

        def hear():                                          # its own thread: never blocks Jan
            was = False
            while self.active and not lost.is_set():
                try:
                    x = sound.get(timeout=0.5)
                except queue.Empty:
                    continue
                for seg in ears.feed(x):
                    loop.call_soon_threadsafe(said.put_nowait, seg)
                if ears.hearing != was:
                    was = ears.hearing
                    if was:
                        # Load the recogniser while the sentence is still being said.
                        with contextlib.suppress(Exception):
                            self._get_stt()

        worker = answering = None
        idle_limit = float(self.cfg.get("voice.unload_after_idle_s", 180))
        self._open_until = time.time() + (TALK_QUIET if self.talking else 12)                  # just switched on: no name needed yet
        try:
            while self.active:
                # A headset that disconnects should not end listening for good.
                try:
                    stream = sd.RawInputStream(samplerate=RATE, blocksize=RATE // 20, dtype="int16", channels=1,
                                               device=self.cfg.get("voice.microphone") or None, callback=cb,
                                               finished_callback=lost.set)
                    lost.clear()
                    stream.start()
                except Exception as e:
                    self.bus.emit(EventType.ERROR, text=f"microphone unavailable: {e}")
                    await asyncio.sleep(10)
                    with contextlib.suppress(Exception):
                        sd._terminate()
                        sd._initialize()                     # sees newly connected devices
                    continue
                ears.reset()
                worker = threading.Thread(target=hear, name="ears", daemon=True)
                worker.start()
                self.bus.emit(EventType.VOICE_STATE, state="listening", name=self._name())
                try:
                    while self.active and not lost.is_set():
                        try:
                            seg = await asyncio.wait_for(said.get(), timeout=1.0)
                        except asyncio.TimeoutError:
                            if (self._stt or self._tts) and self._last_use and \
                                    time.time() - self._last_use > idle_limit and not ears.hearing:
                                self._unload()
                                self.bus.emit(EventType.VOICE_STATE, state="models-unloaded")
                            continue
                        busy = answering is not None and not answering.done()
                        if not busy:
                            self.stage = "writing"
                        try:
                            text = await self._understand(seg, busy)
                        finally:
                            if not busy:
                                self.stage = "waiting"
                        if text and not busy:
                            answering = asyncio.create_task(self._answer(text))
                finally:
                    lost.set()
                    with contextlib.suppress(Exception):
                        stream.close()
                    worker.join(1.0)                         # one listener at a time
        finally:
            lost.set()
            self._ears = None

    async def _answer(self, text: str) -> None:
        self.stage = "thinking"
        try:
            await self.on_utterance(text)
        except Exception as e:
            self.bus.emit(EventType.ERROR, text=f"could not answer: {e}")
        self.stage = "waiting"
        # A reply invites another question, so the name can be left out for a moment.
        self._open_until = time.time() + (TALK_QUIET if self.talking else float(self.cfg.get("voice.follow_up_s", 8)))

    async def _understand(self, seg, busy: bool) -> str:
        """The request in one utterance, or '' when it was not meant for Jan."""
        from .wake import called
        if len(seg) < SAMPLE_RATE * 0.3:
            return ""
        began = time.time() - len(seg) / SAMPLE_RATE
        pcm = (seg * 32767).astype("int16").tobytes()
        if self.cfg.get("voice.speaker_lock"):
            from .speaker_id import matches_owner
            ok, why = await asyncio.to_thread(matches_owner, pcm)
            if not ok:
                self.bus.emit(EventType.VOICE_STATE, state="ignored", reason=why)
                return ""
        try:
            text = await self._words(pcm, began, busy)
        except Exception as e:
            self.bus.emit(EventType.ERROR, text=f"stt failed: {e}")
            return ""
        if not any(c.isalnum() for c in text):
            return ""
        name = self._name()
        woken, rest = called(text, name) if name else (False, text)
        if busy:
            # Short and urgent, so a run-together "Janstop" or a bare "stop" counts too.
            if (woken and STOP.match(rest)) or (len(text.split()) <= 3 and STOPPING.search(text)):
                self.on_stop()
            return ""
        if name and not woken and began > self._open_until:
            # What other people say is not kept: only that something was said.
            self.bus.emit(EventType.VOICE_STATE, state="not-for-me")
            return ""
        rest = self._correct(rest).strip() if any(c.isalnum() for c in rest) else ""
        if not rest:
            if woken:
                self._open_until = time.time() + 8
                self.bus.emit(EventType.VOICE_STATE, state="woken")
                await asyncio.to_thread(_chime)
            return ""
        if not woken and len(rest) < 3:
            return ""
        return rest


    async def _words(self, pcm: bytes, began: float, busy: bool) -> str:
        """What was said. The offline model decides if it is for Jan; Whisper then writes it down.

        Right after a reply, or with no name set, everything is for Jan anyway and goes
        straight to Whisper, which is also the quicker of the two.
        """
        from .wake import maybe
        cloud, name, rough = None if busy else self._get_cloud(), self._name(), ""
        mine = not name or began <= self._open_until
        if cloud is None or not mine:
            stt = await asyncio.to_thread(self._get_stt)
            rough = (await asyncio.to_thread(stt.transcribe, pcm) or "").strip()
            if cloud is None or not maybe(rough, name):
                return rough
        text = await asyncio.to_thread(cloud.transcribe, pcm)
        self._last_use = time.time()
        if text:
            return text
        if not rough:
            stt = await asyncio.to_thread(self._get_stt)
            rough = (await asyncio.to_thread(stt.transcribe, pcm) or "").strip()
        return rough


TALK_QUIET = 180          # seconds of silence after which the name is needed again
STOP = re.compile(r"(?i)^(?:please\s+)?(?:stop|cancel|quiet|shut up|enough|never ?mind|bas|ruk\w*)\b")


STOPPING = re.compile(r"(?i)(?:\bstop\b|\b(?:jan|jen|gen|john|chan)\s?sto(?:p|ck)\b|\bcancel\b)")


def _chime() -> None:
    """A short 'yes?' so you know the name was heard."""
    with contextlib.suppress(Exception):
        import numpy as np
        import sounddevice as sd
        t = np.arange(int(0.12 * 24000)) / 24000
        sd.play((0.12 * np.sin(2 * np.pi * 880 * t) * np.hanning(len(t))).astype("float32"), 24000)


def _speakable(text: str) -> str:
    """Strip things that sound wrong read aloud: code fences, markdown, paths."""
    import re
    text = re.sub(r"(?m)^[ \t]*!\[[^\]\n]*\]\(.+\)[ \t]*$", "", text)          # pictures are seen, not read out
    t = re.sub(r"```[\s\S]*?```", " (code omitted) ", text)
    t = re.sub(r"(?:^[ \t]*\|?[^\n]*\|[^\n]*(?:\n|$)){2,}", " The table is on your screen. ", t, flags=re.M)
    t = re.sub(r"(?m)^\s*[-*] \[[ xX]\] ", "", t)
    t = re.sub(r"\s*(?:->|\u2192)\s*", ", then ", t)
    t = re.sub(r"(?m)^(\s*(?:[-*]|\d+[.)]) .*[^.!?:;,\s])\s*$", r"\1.", t)      # a breath after each point
    t = re.sub(r"(?m)^\s*[-*] ", "", t)
    t = re.sub(r"`([^`]*)`", r"\1", t)
    t = re.sub(r"[*_#>|]", " ", t)
    t = re.sub(r"https?://\S+", " a link ", t)
    t = re.sub(r"\s+", " ", t).strip()
    return t[:1200]
