"""What is playing on this PC, and stopping or starting it for certain.

Windows keeps a list of everything that plays (Spotify, a YouTube tab, VLC) with
its title and whether it is really running. Asking takes a few milliseconds and
needs no window, no focus, no key press and no model. Every action here is
checked against that list afterwards, so "paused" is only ever said when it is.
"""
from __future__ import annotations

import ctypes
import functools
import re
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

PLAYING, PAUSED = 4, 5
NAMES = {"spotify": "Spotify", "brave": "Brave", "chrome": "Chrome", "msedge": "Edge", "firefox": "Firefox", "vlc": "VLC", "zunemusic": "Media Player", "applemusic": "Apple Music",
         "itunes": "iTunes", "opera": "Opera", "vivaldi": "Vivaldi", "zunevideo": "Films & TV", "whatsapp": "WhatsApp", "telegram": "Telegram"}


@dataclass
class Player:
    app: str
    title: str = ""
    artist: str = ""
    status: int = 0
    raw: object = None

    @property
    def playing(self) -> bool:
        return self.status == PLAYING

    def song(self) -> str:
        return f"\"{self.title}\"" + (f" by {self.artist}" if self.artist else "") if self.title else ""


def _name(source: str) -> str:
    low = source.lower()
    return next((v for k, v in NAMES.items() if k in low), re.sub(r"(?i)\.exe$|_.*$", "", source.split("!")[0].split("\\")[-1]) or "the player")


def _start() -> None:
    sys.coinit_flags = 0                             # what comtypes reads when it is first imported
    ctypes.windll.ole32.CoInitializeEx(None, 0)


# One thread of its own: Windows' media list cannot be waited for on a thread another library has set up differently.
_pool = ThreadPoolExecutor(1, thread_name_prefix="media", initializer=_start)


def _own(fn):
    @functools.wraps(fn)
    def call(*a, **k):
        if threading.current_thread().name.startswith("media"):
            return fn(*a, **k)
        return _pool.submit(fn, *a, **k).result(12)
    return call


_manager = None


def _sessions() -> list:
    global _manager
    from winrt.windows.media.control import GlobalSystemMediaTransportControlsSessionManager as Manager
    if _manager is None:
        _manager = Manager.request_async().get()
    return list(_manager.get_sessions())


def _status(raw) -> int:
    try:
        return int(raw.get_playback_info().playback_status)
    except Exception:
        return 0


@_own
def players(app: str = "", titles: bool = True) -> list[Player]:
    """Everything that can play, what plays now first."""
    out = []
    try:
        found = _sessions()
    except Exception:
        return out
    for s in found:
        p = Player(_name(s.source_app_user_model_id), status=_status(s), raw=s)
        if titles:
            try:
                i = s.try_get_media_properties_async().get()
                p.title, p.artist = (i.title or "").strip(), (i.artist or "").strip()
            except Exception:
                pass
        if not app or app.lower() in p.app.lower() or p.app.lower() in app.lower():
            out.append(p)
    return sorted(out, key=lambda p: not p.playing)


@_own
def available() -> bool:
    try:
        _sessions()
        return True
    except Exception:
        return False


def _until(check, most: float) -> bool:
    end = time.perf_counter() + most
    while True:
        if check():
            return True
        if time.perf_counter() > end:
            return False
        time.sleep(0.008)


@_own
def loud() -> list[str]:
    """Programs really making sound this moment, measured, not believed."""
    out = []
    try:
        from pycaw.pycaw import AudioUtilities, IAudioMeterInformation
        rows = [(s, s._ctl.QueryInterface(IAudioMeterInformation)) for s in AudioUtilities.GetAllSessions() if s.Process]
        for _ in range(4):
            for s, m in rows:
                if m.GetPeakValue() > 0.0005 and (n := s.Process.name()) not in out:
                    out.append(n)
            time.sleep(0.03)
    except Exception:
        pass
    return out


def _key(name: str) -> None:
    from . import input_win as win
    win.press(name)


@_own
def pause(app: str = "") -> tuple[bool, str]:
    """Stop what plays, and only say so when Windows agrees that it stopped."""
    if not available():
        _key("mediastop")
        return False, "I sent the stop key, but on this PC I can't check whether the music obeyed."
    now = [p for p in players(app) if p.playing]
    if not now:
        rest = players(app)
        noisy = [n for n in loud() if not re.match(r"(?i)assistant|python", n) and (not app or app.lower() in n.lower())]
        if noisy:
            return False, f"{_name(noisy[0])} is making sound, but it gives me no pause button for it. I can mute the PC or close that window if you want."
        if rest:
            return True, f"{rest[0].app} is already {'paused' if rest[0].status == PAUSED else 'not playing'}" + (f", at {rest[0].song()}." if rest[0].title else ".")
        return True, "Nothing is playing" + (f" in {app}." if app else ".")
    stuck = []
    for p in now:
        for way in ("try_pause_async", "try_stop_async"):
            try:
                getattr(p.raw, way)().get()
            except Exception:
                continue
            if _until(lambda: _status(p.raw) != PLAYING, 0.7):
                break
        else:
            _key("mediastop")                        # the keyboard's own stop key: it can only stop, never start
            if not _until(lambda: _status(p.raw) != PLAYING, 0.7):
                stuck.append(p)
    if stuck:
        return False, f"{stuck[0].app} is still playing {stuck[0].song()}. It ignored pause and stop. I can close {stuck[0].app} if you want."
    return True, "Paused " + " and ".join(f"{p.song() or 'it'} in {p.app}" for p in now) + "."


@_own
def resume(app: str = "") -> tuple[bool, str]:
    have = players(app)
    if have and have[0].playing:
        return True, f"{have[0].app} is already playing {have[0].song()}."
    if not have:
        return False, f"{app or 'No player'} has nothing loaded to play" + (" right now." if app else ". Tell me a song.")
    p = have[0]
    try:
        cur = _manager.get_current_session()
        p = next((h for h in have if cur is not None and h.app == _name(cur.source_app_user_model_id)), p)
        p.raw.try_play_async().get()
    except Exception:
        pass
    if _until(lambda: _status(p.raw) == PLAYING, 1.2):
        return True, f"Playing {p.song() or 'again'} in {p.app}."
    return False, f"{p.app} did not start playing."


@_own
def skip(back: bool = False, app: str = "") -> tuple[bool, str]:
    have = players(app)
    if not have:
        return False, "Nothing is playing, so there is nothing to skip."
    p, was = have[0], (have[0].title, have[0].artist)
    now = lambda: next(((q.title, q.artist) for q in players(p.app)), was)
    for _ in range(2 if back else 1):                # the first "previous" only goes to the start of the song
        try:
            (p.raw.try_skip_previous_async if back else p.raw.try_skip_next_async)().get()
        except Exception:
            return False, f"{p.app} does not let me skip."
        if _until(lambda: now() != was and now()[0], 0.7 if back else 1.8):
            q = players(p.app)[0]
            return True, f"Now {'playing' if q.playing else 'at'} {q.song()}."
    return False, f"{p.app} is still on {p.song()}."


@_own
def now_playing() -> str:
    have = players()
    if not have:
        return "Nothing is playing."
    on = [p for p in have if p.playing]
    return ("Playing " + " and ".join(f"{p.song()} in {p.app}" for p in on) if on else f"Nothing is playing. {have[0].app} is paused" + (f" at {have[0].song()}" if have[0].title else "")) + "."


@_own
def state() -> str:
    """One short line for reports: did that key press really stop the music?"""
    have = players()
    return "; ".join(f"{p.app} is {'PLAYING' if p.playing else 'paused'}" + (f" {p.song()}" if p.title else "") for p in have[:2])
