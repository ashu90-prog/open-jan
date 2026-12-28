"""Jan on Telegram: talk to Jan from the phone, hear when tasks start and finish.

The owner makes a bot with @BotFather, gives its key in Jan's Schedule page, and sends the bot the code shown there. From
then on the bot answers that one private chat and nobody else. What comes from the phone can read, answer and plan, but
never act on this PC by itself: kernel/bus.py FROM marks it, and tools/registry.py asks on the laptop, also when Auto is on.
Only the owner can lift that, with "Always allow" for Telegram in Jan's window. A new pairing or key takes it back.
"""
from __future__ import annotations

import asyncio
import contextlib
import os
import re
import secrets
import time
from pathlib import Path

import httpx

from .kernel.bus import FROM
from .kernel.jsonstate import load, save

KEY = "JAN_TELEGRAM_BOT"
HELP = ("I'm Jan. Just write to me.\n\n/schedule - your scheduled tasks\n/status - what I'm doing now\n/screen - a picture of your laptop's screen\n/stop - stop what I am doing\n\nYou can also send me a voice note, a photo or a file, or say \"send me my physics notes\", \"send me a photo of the Taj Mahal\", \"every day at 7 am send me the weather\" or \"screenshot of spotify\".")
WAIT = " New tasks, and everything that does something on the laptop, wait for your yes there."
_PIC = r"(?:screen ?-?shots?|ss|(?:a |the )?(?:picture|photo|pic) of (?:my|the) (?:laptop|pc|screen|laptop'?s screen))"
_AT = r"(?:\s+(?:of|from|for)\s+(?:my |the )?(?P<of>.{1,40}?))?"
SHOT = re.compile(rf"(?i)^(?:(?:hey|jan|please|pls|can you|could you|now|ok)[\s,]+)*(?:(?:take|send|share|show|give|get|grab|capture)(?: and send)?(?: me)?\s+(?:a |an |the |my |another |new )*{_PIC}{_AT}"
                  rf"|(?:a )?{_PIC}{_AT.replace("of>", "of2>")}(?:\s+(?:bhej\w*|dikha\w*|le\w*|do|de|send|please|kar\w*))*|(?:show|send)(?: me)? (?:my|the) (?:laptop'?s? |pc )?screen)"
                  r"(?:\s+(?:and send(?: it)?(?: to me)?(?: here)?|here|now|please|pls|(?:on|over|to|via) (?:my )?(?:telegram|phone)))*[\s.!?]*$")


STOP = re.compile(r"(?i)^/?(?:(?:hey|jan|please|ok|no)[\s,]+)*(?:stop|cancel|abort|ruko|ruk ja\w*|bas)(?:\s+(?:it|that|this|now|please|jan|everything|karo))*[\s.!]*$")
DOCS = {".pdf", ".docx", ".doc", ".pptx", ".ppt", ".xlsx", ".xls", ".csv", ".txt", ".md", ".rtf", ".odt", ".epub", ".zip"}
PLACES = ("Documents", "Desktop", "Downloads", "Pictures", "Videos", "Music", "OneDrive")
PRIVATE = re.compile(r"(?i)secret|passw|token|credential|recovery|private.?key|api.?key|^\.|\.(?:env|key|pem|kdbx|pfx)$")
STREAMS = re.compile(r"(?i)https?://(?:[\w-]+\.)*(?:youtube\.com|youtu\.be|instagram\.com|spotify\.com|tiktok\.com|netflix\.com|primevideo\.com|hotstar\.com|facebook\.com|x\.com|twitter\.com)/")
TYPES = {"image/jpeg": ".jpg", "image/png": ".png", "image/webp": ".webp", "image/gif": ".gif", "video/mp4": ".mp4", "video/webm": ".webm", "video/quicktime": ".mov", "audio/mpeg": ".mp3", "audio/mp4": ".m4a", "audio/wav": ".wav",
         "audio/ogg": ".ogg", "application/pdf": ".pdf"}
MOST = 49_000_000                                      # Telegram takes at most 50 MB from a bot


class Telegram:
    def __init__(self, a):
        self.a = a
        self.path = Path(str(a.cfg.get("paths.logs"))).parent / "state" / "telegram.json"
        self.d = load(self.path, {}) or {}
        self.state, self.bot = "off", self.d.get("bot", "")        # off | connecting | pairing | on | an error in plain words
        self._tasks: list[asyncio.Task] = []
        self._todo: asyncio.Queue = asyncio.Queue(maxsize=20)
        self._wrong = 0
        self._last: Path | None = None

    @property
    def key(self) -> str:
        return os.getenv(KEY, "")

    def keep(self) -> None:
        save(self.path, self.d)

    def start(self) -> None:
        if not self.key or any(not t.done() for t in self._tasks):
            return
        if not self.d.get("chat") and not self.d.get("code"):
            self.new_code()
        self.state = "connecting"
        self._tasks = [asyncio.create_task(f(), name=f"telegram-{f.__name__}") for f in (self._listen, self._answer, self._later)]
        self.a.plan.phone = self.send

    async def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)
        self._tasks, self.state = [], "off"
        self.a.plan.phone = None

    @property
    def free(self) -> bool:
        from .tools.registry import PHONE_FREE
        return self.a.cfg.get(PHONE_FREE, False) is True

    def set_free(self, on: bool) -> None:
        from .tools.registry import PHONE_FREE
        if on and not self.d.get("chat"):
            raise ValueError("connect your Telegram first")
        self.a.cfg.set(PHONE_FREE, on is True, persist=True)

    def new_code(self) -> str:
        self.d.update(chat=0, code=str(secrets.randbelow(900000) + 100000), who="")
        self._wrong = 0
        self.keep()
        return self.d["code"]

    def view(self) -> dict:
        return {"key": bool(self.key), "free": self.free, "state": "pairing" if self.state == "on" and not self.d.get("chat") else self.state, "bot": self.bot, "who": self.d.get("who", ""), "code": self.d.get("code", "") if not self.d.get("chat") else ""}

    # -- talking to Telegram ---------------------------------------------------
    async def _call(self, method: str, wait: float = 30, files=None, **data):
        async with httpx.AsyncClient(timeout=httpx.Timeout(wait + 15, connect=20)) as c:
            r = await (c.post(f"https://api.telegram.org/bot{self.key}/{method}", data={k: str(v) for k, v in data.items()}, files=files) if files else c.post(f"https://api.telegram.org/bot{self.key}/{method}", json=data))
        d = r.json()
        if not d.get("ok"):
            raise RuntimeError(f"{d.get('error_code')} {d.get('description', '')}"[:200])
        return d["result"]

    async def send(self, text: str, film: str = "") -> None:
        """To the owner's chat only."""
        chat = self.d.get("chat")
        if not chat or not self.key:
            return
        shown = re.findall(r"!\[[^\]]*\]\(([^)\n]+)\)", text)
        text = re.sub(r"!\[[^\]]*\]\([^)\n]+\)", "", text)
        text = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r"\1: \2", re.sub(r"[*_`#]{2,}|`", "", text)).strip()
        for i in range(0, min(len(text), 12000), 3900):
            await self._call("sendMessage", chat_id=chat, text=text[i:i + 3900], disable_web_page_preview=True)
        home = Path(str(self.a.cfg.get("paths.jobs") or "") or Path.home() / "Documents" / "Jan").resolve()
        web = (Path(str(self.a.cfg.get("paths.logs"))).parent / "state" / "media").resolve()      # free pictures fetched to be shown
        kept = []                                      # what did not go out is said, never passed over
        for f in [film, *shown][:6]:
            p = Path(f) if f else None
            # What Jan made itself, or an ordinary file of the owner's own folders. It only ever goes to the owner's chat.
            if p is None or not p.is_file() or not (home in p.resolve().parents or web in p.resolve().parents or self.may(p)) or p.stat().st_size > MOST:
                if p is not None:
                    kept.append(p.name)
                continue
            try:
                await self._file(p)
            except Exception:                          # noqa: BLE001
                kept.append(p.name)
        if kept:
            await self._call("sendMessage", chat_id=chat, text="Not sent here: " + ", ".join(kept)[:300] + ". I send ordinary files from your own folders, up to 49 MB, never ones that look like passwords or keys. For a picture of the screen write /screen.")

    async def _file(self, p: Path) -> None:
        end, big = p.suffix.lower(), p.stat().st_size > 9_500_000
        kind = "video" if end == ".mp4" else "photo" if end in (".png", ".jpg", ".jpeg") and not big else "audio" if end in (".mp3", ".m4a") else "document"
        data = await asyncio.to_thread(p.read_bytes)
        try:
            await self._call("send" + kind.title(), wait=300, files={kind: (p.name, data)}, chat_id=self.d["chat"])
        except RuntimeError:
            if kind != "photo":
                raise                                  # a very long or wide picture is only taken as a file
            await self._call("sendDocument", wait=300, files={"document": (p.name, data)}, chat_id=self.d["chat"])

    def may(self, p: Path) -> bool:
        """An ordinary file in the owner's own folders: nothing of Jan's program, nothing that looks like a key."""
        from .tools.builtin.showpack import ALL
        from .tools.builtin.register import _denied
        try:
            p = p.resolve(strict=True)
        except OSError:
            return False
        own = Path(str(self.a.cfg.get("paths.logs"))).resolve().parent
        spots = [(Path.home() / x).resolve() for x in PLACES]
        return p.is_file() and p.suffix.lower() in ALL | DOCS and any(s in p.parents for s in spots) and own not in p.parents \
            and not any(PRIVATE.search(x) for x in p.parts[len(Path.home().parts):]) and not _denied(self.a.cfg, p)

    async def give(self, what: str) -> tuple[bool, str]:
        """A file by path or by words of its name, to the owner's phone."""
        if not self.d.get("chat") or not self.key:
            return False, "Telegram is not connected yet: that is on the Schedule page."
        from .tools.builtin.showpack import ALL, own
        s, more = what.strip().strip('"'), []
        if re.match(r"^[A-Za-z]:[\\/]", s):
            p = Path(s)
        else:
            words = re.sub(r"(?i)\b(?:files?|documents?|send|please)\b", " ", s)
            kinds = {f".{m[1].lower()}"} if (m := re.search(r"(?i)\.?\b(pdf|docx|pptx|xlsx|csv|txt|zip)\b", words)) else {".mp4", ".mov", ".webm", ".m4v"} if re.search(r"(?i)\bvideos?\b", words) else ALL | DOCS
            words = re.sub(r"(?i)\.?\b(?:pdf|docx|pptx|xlsx|csv|txt|zip|newest)\b", " ", words)
            if not re.sub(r"(?i)\b(?:my|the|a|an|latest|last|recent|it|this|that)\b|\W", "", words) and kinds == ALL | DOCS:
                return False, "Which file? Give me words from its name, or its path."
            roots = [r for r in (Path.home() / x for x in PLACES) if r.is_dir()]
            found = [f for f in await asyncio.to_thread(own, words, kinds, 0, 12, roots) if self.may(f)]
            if not found:
                return False, f"I found no file called {what} in your folders. Try find_file with fewer words, then give the path."
            p, more = found[0], [f.name for f in found[1:4]]
        if not p.is_file():
            return False, f"there is no file {p}"
        if not self.may(p):
            return False, f"I do not send {p.name}: only ordinary files from your own folders, nothing that looks like a password or key."
        if p.stat().st_size > MOST:
            return False, f"{p.name} is {p.stat().st_size // 1_000_000} MB; Telegram takes at most 49 MB from me."
        try:
            await self._file(p)
        except Exception as e:                         # noqa: BLE001
            return False, "Telegram did not take the file: " + str(e).replace(self.key, "***")[:120]
        return True, f"Sent {p.name} to the owner's Telegram." + (" Other files that fit: " + ", ".join(more) if more else "")

    async def fetch(self, what: str, kind: str = "any", count: int = 1) -> tuple[bool, str]:
        """Something from the web to the owner's phone: a file by its link, free pictures by words, a video as a link that plays in the chat."""
        if not self.d.get("chat") or not self.key:
            return False, "Telegram is not connected yet: that is on the Schedule page."
        s = what.strip()
        base = Path(str(self.a.cfg.get("paths.logs"))).parent / "state" / "media"
        try:
            if re.match(r"(?i)https?://", s):
                if STREAMS.match(s):                   # these sites give no file away: their own player opens in the chat
                    await self._call("sendMessage", chat_id=self.d["chat"], text=s)
                    return True, "Sent the link; it plays inside Telegram."
                f = await self._load(s)
                await self._file(f)
                return True, f"Sent {f.name} to the owner's Telegram. It is kept in Documents, Jan, From web."
            if kind == "video" or kind == "any" and re.search(r"(?i)\b(?:videos?|trailer|clip|song)\b", s):
                from .desktop import tube
                v = tube.pick(await asyncio.to_thread(tube.find, s), s)
                if v is None:
                    return False, f"I found no video of {s}."
                await self._call("sendMessage", chat_id=self.d["chat"], text=f"{v.title}\n{v.url}")
                return True, f"Sent \"{v.title}\" by {v.by} as a YouTube link; it plays inside Telegram."
            from .tools.builtin.showpack import free_pictures
            files, names = await free_pictures(re.sub(r"(?i)\b(?:photos?|pictures?|images?|pics?)(?:\s+of)?\b", " ", s).strip() or s, max(1, min(int(count or 1), 6)), base)
            for f in files:
                await self._file(f)
            return (True, f"Sent {len(files)} picture{'s' * (len(files) != 1)}: " + "; ".join(names)) if files else (False, f"I found no free picture of {s}.")
        except ValueError as e:
            return False, str(e)
        except Exception as e:                         # noqa: BLE001
            return False, f"That did not work: {type(e).__name__} {str(e).replace(self.key, '***')[:120]}"

    async def _load(self, url: str) -> Path:
        """A picture, video, sound or document behind a public link, at most 49 MB."""
        import ipaddress
        import socket
        from urllib.parse import unquote, urljoin, urlsplit
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=8), headers={"User-Agent": "Jan-desktop-assistant/1.0"}) as c:
            for _ in range(6):
                u = urlsplit(url)
                try:
                    spots = await asyncio.to_thread(socket.getaddrinfo, u.hostname or "", u.port or 443)
                except OSError:
                    raise ValueError("That address does not exist.") from None
                if u.scheme not in ("http", "https") or not all(ipaddress.ip_address(x[4][0].split("%")[0]).is_global for x in spots):
                    raise ValueError("I only fetch from public web addresses.")
                async with c.stream("GET", url) as r:
                    if r.is_redirect:
                        url = urljoin(url, r.headers.get("location", ""))
                        continue
                    if r.status_code != 200:
                        raise ValueError(f"That site answered {r.status_code}, so I could not get the file.")
                    end = TYPES.get(r.headers.get("content-type", "").split(";")[0].strip().lower())
                    if end is None:
                        raise ValueError("That link is a page, not a picture, video, sound or document. Give me the link of the file itself.")
                    data = bytearray()
                    async for b in r.aiter_bytes():
                        data += b
                        if len(data) > MOST:
                            raise ValueError("That file is over 49 MB, more than Telegram takes from me.")
                home = Path(str(self.a.cfg.get("paths.jobs") or "") or Path.home() / "Documents" / "Jan") / "From web"
                home.mkdir(parents=True, exist_ok=True)
                name = re.sub(r"[^\w .()-]+", "_", Path(unquote(u.path)).stem).strip(" ._")[-80:] or "file"
                p, n = home / (name + end), 1
                while p.exists():
                    n += 1
                    p = home / f"{name} ({n}){end}"
                await asyncio.to_thread(p.write_bytes, bytes(data))
                return p
        raise ValueError("That link goes round in circles.")

    # -- what comes from the phone besides words ---------------------------------
    @staticmethod
    def _part(m: dict) -> tuple[str, dict] | None:
        for kind in ("voice", "audio", "photo", "video", "document"):
            if m.get(kind):
                return kind, m[kind][-1] if kind == "photo" else m[kind]
        return None

    async def _fetch(self, kind: str, part: dict) -> Path:
        if int(part.get("file_size") or 0) > 20_000_000:
            raise ValueError("That file is over 20 MB, and Telegram gives me nothing bigger.")
        at = (await self._call("getFile", file_id=part["file_id"]))["file_path"]
        async with httpx.AsyncClient(timeout=httpx.Timeout(120, connect=20)) as c:
            r = await c.get(f"https://api.telegram.org/file/bot{self.key}/{at}")
            r.raise_for_status()
        home = Path(str(self.a.cfg.get("paths.jobs") or "") or Path.home() / "Documents" / "Jan") / "From phone"
        home.mkdir(parents=True, exist_ok=True)
        name = re.sub(r"[^\w .()-]+", "_", Path(str(part.get("file_name") or "")).name).strip(" .")[-90:]
        name = name or f"{kind} {time.strftime('%Y-%m-%d %H%M%S')}{Path(at).suffix or '.bin'}"
        p, n = home / name, 1
        while p.exists():
            n += 1
            p = home / f"{Path(name).stem} ({n}){Path(name).suffix}"
        await asyncio.to_thread(p.write_bytes, r.content)
        return p

    def _words(self, p: Path) -> str:
        """What is said in a recording: Whisper through the gateway as for the microphone, else the model on this PC."""
        import av
        from .voice.stt import SpeechToText
        pcm = b""
        with av.open(str(p)) as box:
            to = av.audio.resampler.AudioResampler(format="s16", layout="mono", rate=16000)
            for f in box.decode(audio=0):
                pcm += b"".join(x.to_ndarray().tobytes() for x in to.resample(f))
                if len(pcm) > 32000 * 600:
                    break                              # ten minutes are enough for an order
            pcm += b"".join(x.to_ndarray().tobytes() for x in to.resample(None))
        v = self.a._voice
        if v is None:
            from .voice.manager import VoiceManager
            v = VoiceManager(self.a.cfg, self.a.bus, None)
        cloud = v._get_cloud()
        return (cloud.transcribe(pcm) if cloud else "") or v._get_stt().transcribe(pcm)

    async def _open(self, m: dict) -> tuple[str, list[str] | None]:
        """A message with a file, as an order: (words, pictures). No words = it is answered already."""
        kind, part = self._part(m)
        says, foreign = str(m.get("caption") or "").strip(), bool(m.get("forward_origin") or m.get("forward_date"))
        p = await self._fetch(kind, part)
        if kind == "voice" or kind == "audio" and not says:
            said = await asyncio.to_thread(self._words, p)
            if kind == "voice":
                p.unlink(missing_ok=True)              # a voice note is an order, not a file to keep
            if not said:
                await self.send("I could not make out any words in that.")
            elif foreign or kind == "audio":
                await self.send(f"It says: {said}")    # somebody else's words are not the owner's orders
            else:
                await self.send(f"I heard: {said}")
                return said, None
            return "", None
        if kind == "photo" or p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"):
            from .brain.jobs import Desk
            pic = await asyncio.to_thread(Desk(self.a.ctx).photo, str(p))
            return (says or "What is in this picture? If it is a question or exercise, solve it.") + f"\n\n(The picture is saved as {p}.)", [pic]
        if says:
            return f"{says}\n\n[files given with this message: {p}]", None
        await self.send(f"Saved as {p.name} in Documents, Jan, From phone. Tell me what to do with it.")
        self._last = p
        return "", None

    async def screens(self, of: str = "") -> str:
        """Pictures of the screen to the owner's phone. '' = sent; else why not. They are not kept."""
        if not self.d.get("chat") or not self.key:
            return "Telegram is not connected yet: that is on the Schedule page."
        import io
        from .desktop import monitors as mon
        from .desktop.screen import _grab_raw
        of = re.sub(r"(?i)^(?:laptop|pc|computer|desktop|screen|all(?: the)? screens?|everything|(?:laptop|pc)'?s? screen)$", "", of.strip())
        n = re.search(r"(?i)^(?:(?:screen|monitor|display)\s*)?(\d)$|^(\d|first|second|third) (?:screen|monitor|display)$", of)

        def take() -> list[tuple[str, bytes]] | str:
            all_ = mon.monitors()
            if n:
                i = {"first": 1, "second": 2, "third": 3}.get((n[1] or n[2]).lower()) or int(n[1] or n[2])
                if not 0 < i <= len(all_):
                    return f"There are {len(all_)} screens." if len(all_) != 1 else "There is only one screen."
                spots = [(f"Screen {i}", all_[i - 1].region)]
            elif of:
                w = mon.find_window(of)
                if w is None:
                    return f"I found no open window called {of}."
                mon.focus(w.hwnd)
                time.sleep(.5)
                w = mon.find_window(of) or w                   # it was minimised: only now it has its place
                spots = [(of[:1].upper() + of[1:], w.region)]
            else:
                spots = [(f"Screen {i}" if len(all_) > 1 else "Your screen", m.region) for i, m in enumerate(all_, 1)][:4]
            out = []
            for name, region in spots:
                img = _grab_raw(region)[0]
                if max(hi for _lo, hi in img.convert("RGB").getextrema()) < 10:
                    continue                                   # off or locked: a black picture helps nobody
                img.thumbnail((2560, 2560))
                b = io.BytesIO()
                img.save(b, "JPEG", quality=90)
                out.append((name, b.getvalue()))
            return out or "The screen is black: the laptop is locked or its screen is off."
        try:
            got = await asyncio.to_thread(take)
        except Exception as e:                         # noqa: BLE001 - Windows gives no picture of a locked PC
            return f"I could not take a picture: the laptop may be locked ({type(e).__name__})."
        if isinstance(got, str):
            return got
        try:
            for name, b in got:
                await self._call("sendPhoto", wait=60, files={"photo": ("screen.jpg", b)}, chat_id=self.d["chat"], caption=f"{name}, {time.strftime('%H:%M')}")
        except Exception as e:                         # noqa: BLE001
            return "Telegram did not take the picture: " + str(e).replace(self.key, "***")[:120]
        return ""

    async def _listen(self) -> None:
        at, pause = int(self.d.get("at", 0)), 2
        while True:
            try:
                if self.state != "on":
                    me = await self._call("getMe")
                    self.bot, self.state = me.get("username", ""), "on"
                    self.d["bot"] = self.bot
                    self.keep()
                for u in await self._call("getUpdates", wait=50, offset=at, timeout=50, allowed_updates=["message"]):
                    at = u["update_id"] + 1
                    await self._take(u.get("message") or {})
                if at != self.d.get("at"):
                    self.d["at"] = at
                    self.keep()
                pause = 2
            except asyncio.CancelledError:
                raise
            except Exception as e:                     # noqa: BLE001 - no internet, or a wrong key: say it in the window and try on
                s = str(e).replace(self.key, "***")
                self.state = "the key is not right" if s.startswith(("401", "404")) else "another program is using this bot at the same time" if s.startswith("409") else "no connection just now"
                await asyncio.sleep(pause)
                pause = min(pause * 2, 300)

    async def _take(self, m: dict) -> None:
        chat, text = m.get("chat") or {}, str(m.get("text") or "").strip()
        if chat.get("type") != "private":
            return
        if not self.d.get("chat"):
            code = self.d.get("code") or ""
            if code and self._wrong < 5 and secrets.compare_digest(re.sub(r"\D", "", text).encode(), code.encode()):
                self.d.update(chat=chat["id"], who=str(chat.get("first_name") or chat.get("username") or "you")[:40], code="")
                self.keep()
                await self.send("Connected. " + HELP + ("" if self.free else WAIT))
            elif text:
                self._wrong += 1
            return
        if chat.get("id") != self.d["chat"]:
            return                                     # nobody else gets an answer
        part = self._part(m)
        if not text and not part:
            await self.send("I can read words, voice notes, photos and files here, but not that.")
        elif time.time() - float(m.get("date") or time.time()) > 6 * 3600:
            return                                     # written while the PC was off long ago
        elif STOP.match(text) and (self.a.busy or not self._todo.empty()):
            while not self._todo.empty():              # at once, not after the work it is meant to end
                self._todo.get_nowait()
            self.a.stop_turn()
            await self.send("Stopped.")
        elif self._todo.full():
            await self.send("One moment, I'm still busy with your earlier messages.")
        else:
            self._todo.put_nowait(m if part else text)

    async def _answer(self) -> None:
        FROM.set("telegram")                           # everything done from here on is marked
        while True:
            text, pics = await self._todo.get(), None
            try:
                if isinstance(text, dict):
                    text, pics = await self._open(text)
                    if not text:
                        continue
                elif self._last is not None:           # the file sent just before, without a word
                    if self._last.is_file() and re.search(r"(?i)\b(?:it|this|that|file|pdf|document|isko|ise|yeh?)\b", text):
                        text += f"\n\n[files given with this message: {self._last}]"
                    self._last = None
                word = text.lower().split()[0]
                if word in ("/start", "/help"):
                    await self.send(HELP + ("" if self.free else WAIT))
                elif word in ("/screen", "/screenshot", "/ss") or SHOT.match(text):
                    m = SHOT.match(text)
                    if no := await self.screens((m["of"] or m["of2"] or "") if m else text.partition(" ")[2]):
                        await self.send(no)
                elif word == "/schedule":
                    await self.send(await asyncio.to_thread(self.a.plan.tell))
                elif word == "/status":
                    await self.send(self.a.plan.now_text())
                else:
                    end = time.time() + 180
                    while self.a.busy and time.time() < end:
                        await asyncio.sleep(.3)
                    with contextlib.suppress(Exception):
                        await self._call("sendChatAction", chat_id=self.d["chat"], action="typing")
                    await self.send(await (self.a.ask(text, pics) if pics else self.a.ask(text)) or "Done.")
            except asyncio.CancelledError:
                raise
            except Exception as e:                     # noqa: BLE001
                with contextlib.suppress(Exception):
                    await self.send(str(e) if type(e) is ValueError else f"That did not work: {type(e).__name__}.")

    async def _later(self) -> None:
        """Answers that come after the turn, for questions asked here."""
        from .kernel.events import EventType
        sub = self.a.bus.subscribe(types={EventType.ASSISTANT_TEXT, EventType.APPROVAL_REQUEST})
        try:
            async for e in sub:
                if e.data.get("origin") != "telegram" or not (e.data.get("later") or e.data.get("approval_id")):
                    continue
                with contextlib.suppress(Exception):
                    await self.send(e.data.get("text", "") if e.type is EventType.ASSISTANT_TEXT else "This needs your yes on the laptop in the next 5 minutes:\n" + e.data.get("text", "")[:600])
        finally:
            sub.close()
