"""Local HTTP server: the control API *and* the desktop UI's backend.

One loopback server does three jobs:

1. **Serves the web UI** from `assistant/ui/web/` — which the desktop shell
   loads in a WebView2 window.
2. **The control API** (`/ask`, `/command`, `/agent`) so other programs on this
   machine can drive the assistant — the gap in every GUI assistant reviewed:
   Opensky's running app exposes nothing at all.
3. **A live event feed** at `/events` as NDJSON. The browser reads it with
   `fetch` + a streaming reader, so there is no WebSocket and no dependency.

Approval over HTTP
------------------
A tool needing approval cannot block on a terminal prompt here, so the server
keeps a pending-approval registry: the kernel's request becomes an event with
an id, the UI shows a dialog, and `POST /approve` resolves the waiting future.
A request that nobody answers times out and is denied, because a hung approval
would wedge the turn forever.

Bound to 127.0.0.1 and token-guarded. Loopback is not a security boundary: any
page in any browser can POST to localhost, and the other side of this one has
shell access.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import mimetypes
import os
import re
import secrets
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WEB_DIR = ROOT / "web"
# Not ROOT.parents[1]: in a PyInstaller build that lands inside the read-only
# _internal bundle, so the token would be written somewhere the owner cannot
# find and would be lost on every rebuild. CONFIG_DIR is frozen-aware.
from ..kernel.config import CONFIG_DIR as _CFG_DIR
TOKEN_FILE = _CFG_DIR / "control-token.txt"
APPROVAL_TIMEOUT = 300.0


def token() -> str:
    if TOKEN_FILE.exists():
        tok = TOKEN_FILE.read_text(encoding="utf-8").strip()
        if tok:
            return tok
    tok = secrets.token_urlsafe(24)
    TOKEN_FILE.parent.mkdir(parents=True, exist_ok=True)
    TOKEN_FILE.write_text(tok, encoding="utf-8")
    return tok


class Pending:
    """Approval requests waiting on a human."""

    def __init__(self) -> None:
        self._items: dict[str, dict] = {}

    def create(self, preview: str, code: str) -> tuple[str, asyncio.Future]:
        aid = uuid.uuid4().hex[:8]
        fut: asyncio.Future = asyncio.get_running_loop().create_future()
        self._items[aid] = {"future": fut, "preview": preview, "code": code,
                            "created": time.time()}
        return aid, fut

    def resolve(self, aid: str, approved: bool, code: str = "") -> tuple[bool, str]:
        item = self._items.get(aid)
        if item is None:
            return False, "no such approval (it may have timed out)"
        if approved and item["code"] and code.strip() != item["code"]:
            return False, "wrong confirmation code"
        fut = item["future"]
        if not fut.done():
            fut.set_result(approved)
        self._items.pop(aid, None)
        return True, "approved" if approved else "denied"

    def open_items(self) -> list[dict]:
        return [{"id": k, "preview": v["preview"], "code": bool(v["code"])}
                for k, v in self._items.items()]

    def discard(self, aid: str) -> None:
        self._items.pop(aid, None)


class ControlServer:
    def __init__(self, assistant, port: int = 8787):
        self.a = assistant
        self.port = port
        self.token = token()
        self.pending = Pending()
        self._posting: set[str] = set()
        self._server: asyncio.AbstractServer | None = None

    # -- approval bridge -------------------------------------------------
    async def approve(self, preview: str, code: str) -> bool:
        """Installed as the kernel's ask_approval when the GUI is in charge."""
        from ..kernel.events import EventType
        aid, fut = self.pending.create(preview, code)
        self.a.bus.emit(EventType.APPROVAL_REQUEST, approval_id=aid,
                        text=preview, code=code)
        try:
            return bool(await asyncio.wait_for(fut, timeout=APPROVAL_TIMEOUT))
        except asyncio.TimeoutError:
            self.pending.discard(aid)
            self.a.bus.emit(EventType.APPROVAL_RESULT, approval_id=aid,
                            approved=False, reason="timed out")
            return False

    # -- lifecycle -------------------------------------------------------
    async def start(self) -> None:
        """Bind, moving to a free port if ours is taken.

        A stale instance holding the port used to make this fail silently: the
        new process carried on, its window loaded the URL with the NEW token,
        and the OLD server answered it with {"error": "bad token"}. Binding is
        now explicit about the clash and simply moves up a port, so a leftover
        process can never hijack the UI.
        """
        self.a.live = True
        if self.a.cfg.get("ui.auto_remembered", False) is True:
            self.a.cfg.set("permissions.auto_approve", True)
        last: Exception | None = None
        for offset in range(0, 12):
            port = self.port + offset
            try:
                self._server = await asyncio.start_server(self._client, "127.0.0.1", port)
            except OSError as e:
                last = e
                continue
            if offset:
                print(f"port {self.port} was in use (another instance?); "
                      f"listening on {port} instead")
            self.port = port
            return
        raise RuntimeError(
            f"could not bind any port in {self.port}-{self.port + 11}: {last}")

    async def serve_forever(self) -> None:
        if self._server is None:
            await self.start()
        assert self._server is not None
        async with self._server:
            await self._server.serve_forever()

    async def stop(self) -> None:
        if self._server is not None:
            self._server.close()
            with contextlib.suppress(Exception):
                await self._server.wait_closed()

    # -- request handling --------------------------------------------------
    async def _client(self, reader: asyncio.StreamReader,
                      writer: asyncio.StreamWriter) -> None:
        try:
            await self._handle(reader, writer)
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            pass
        except Exception as e:
            with contextlib.suppress(Exception):
                _json(writer, 500, {"error": f"{type(e).__name__}: {e}"})
        finally:
            with contextlib.suppress(Exception):
                await writer.drain()
            with contextlib.suppress(Exception):
                writer.close()

    async def _handle(self, reader, writer) -> None:
        line = await asyncio.wait_for(reader.readline(), timeout=20)
        if not line:
            return
        try:
            method, target, _ = line.decode("latin-1").split(" ", 2)
        except ValueError:
            return _json(writer, 400, {"error": "malformed request line"})

        headers: dict[str, str] = {}
        for _ in range(60):
            h = await asyncio.wait_for(reader.readline(), timeout=20)
            if h in (b"\r\n", b"\n", b""):
                break
            k, _, v = h.decode("latin-1").partition(":")
            headers[k.strip().lower()] = v.strip()

        body = b""
        length = int(headers.get("content-length", "0") or 0)
        if target.startswith("/drop?") and method == "POST":
            return await self._drop(reader, writer, headers, _query(target), length)
        if length:
            body = await asyncio.wait_for(
                reader.readexactly(min(length, 4_000_000)), timeout=60)

        route = target.split("?")[0].rstrip("/") or "/"
        query = _query(target)

        # The UI itself is served without a token (it is a local file tree and
        # contains no data); everything that reads or changes state needs one.
        if route in ("/", "/index.html") or route.startswith("/static/"):
            return _static(writer, route)

        supplied = headers.get("x-token", "") or query.get("token", "")
        if not secrets.compare_digest(supplied, self.token):
            return _json(writer, 401, {"error": "bad or missing token",
                                       "hint": f"token lives in {TOKEN_FILE}"})

        if route == "/events":
            return await self._events(writer)
        if route == "/voice/live":
            return await self._live(writer)
        if route == "/health":
            return _json(writer, 200, self.a.health())
        if route == "/state":
            return _json(writer, 200, self._state())
        if route == "/media":
            return await _media(writer, query.get("path", ""), headers.get("range", ""))
        if route == "/schedule":
            self.a.plan.studio.live()                      # asks Buffer in the background: needs the loop, so not in the thread
            return _json(writer, 200, await asyncio.to_thread(self._schedule))
        if route == "/today":
            return _json(writer, 200, self._today())
        if route == "/recent":
            return _json(writer, 200, {"turns": [
                {"role": r, "text": t[:20000]} for r, t in self.a.store.recent_turns(30)
                if r in ("user", "assistant") and t]})
        if route == "/vault/list":
            root = self.a.vault.root
            return _json(writer, 200, {"notes": sorted(
                str(p.relative_to(root)).replace("\\", "/") for p in self.a.vault.all_paths())})
        if route == "/skills":
            book = self.a.skills
            return _json(writer, 200, {"skills": [s.public() for s in
                                                  book.refresh(force=True).values()],
                                       "folder": str(book.root)})
        if route == "/features":
            return _json(writer, 200, {"features": self._features()})
        if route == "/computer":
            b = self.a.ctx.browser
            out = await b.status()
            if out["on"]:
                import base64
                with contextlib.suppress(Exception):
                    shot = await b.page.screenshot(type="jpeg", quality=55, timeout=4000)
                    out["picture"] = base64.b64encode(shot).decode()
            return _json(writer, 200, out)
        if route == "/screens":
            return _json(writer, 200, self._screens())
        if route == "/token-check":
            return _json(writer, 200, {"ok": True})

        if method != "POST":
            return _json(writer, 405, {"error": f"{route} needs POST"})
        try:
            payload = json.loads(body.decode("utf-8")) if body else {}
        except json.JSONDecodeError:
            return _json(writer, 400, {"error": "body must be JSON"})
        if not isinstance(payload, dict):
            return _json(writer, 400, {"error": "body must be a JSON object"})

        return await self._post(writer, route, payload)

    def _screens(self) -> dict:
        from ..desktop import stage
        from ..desktop.monitors import monitors
        mine = stage.jan_screen()
        return {"beside": stage._Cfg.beside, "away": stage._Cfg.away, "jan_screen": stage._Cfg.screen,
                "screens": [{"index": m.index, "size": f"{m.width}x{m.height}", "jan": bool(mine and mine.index == m.index),
                             "laptop": m.name == stage.laptop_device()} for m in monitors()]}

    async def _post(self, writer, route: str, p: dict):
        if route == "/screens/show":
            from ..desktop import stage
            stage.big.show("Jan needs the mouse", "This is what it looks like. It goes away by itself.")
            asyncio.get_running_loop().call_later(3, stage.big.hide)
            return _json(writer, 200, {"ok": True})
        if route == "/ask":
            text = str(p.get("text", "")).strip()
            if not text:
                return _json(writer, 400, {"error": "'text' is required"})
            images = []
            for f in (p.get("pictures") or [])[:4]:
                try:
                    images.append(await asyncio.to_thread(self._picture, str(f)))
                except Exception as e:
                    return _json(writer, 400, {"error": f"that picture could not be opened: {e}"})
            answer = await self.a.ask(text, images or None)
            return _json(writer, 200, {"answer": answer, "provider": self.a.router.last_used})

        if route == "/reveal":                      # the folder of a file shown in an answer
            from ..tools.builtin.showpack import allowed
            f = allowed(str(p.get("path", "")))
            if f is None:
                return _json(writer, 404, {"error": "that file is gone"})
            import subprocess
            subprocess.Popen(f'explorer /select,"{f}"')
            return _json(writer, 200, {"ok": True})

        if route == "/stop":
            return _json(writer, 200, {"stopped": self.a.stop_turn()})

        if route == "/react":
            h = self.a.heart
            line = h.react(str(p.get("kind", ""))[:40], str(p.get("about", ""))) if h else ""
            return _json(writer, 200, {"line": line, "heart": h.public() if h else None})

        if route == "/approve":
            ok, msg = self.pending.resolve(str(p.get("id", "")),
                                           bool(p.get("approved")),
                                           str(p.get("code", "")))
            from ..kernel.events import EventType
            if ok:
                self.a.bus.emit(EventType.APPROVAL_RESULT,
                                approval_id=str(p.get("id")), approved=bool(p.get("approved")))
            return _json(writer, 200 if ok else 409, {"ok": ok, "message": msg})

        if route == "/command":
            res = await self.a.controller.command(str(p.get("command", "")))
            return _json(writer, 200, {"ok": res.ok, "text": res.text,
                                       "tier": res.tier, "ms": res.ms})

        if route == "/agent":
            try:
                job = await self.a.runner.launch(str(p.get("agent", "")),
                                                 str(p.get("prompt", "")),
                                                 str(p.get("cwd", "")))
            except ValueError as e:
                return _json(writer, 400, {"error": str(e)})
            return _json(writer, 200, {"job_id": job.id, "status": job.status})

        if route == "/job/stop":
            return _json(writer, 200,
                         {"message": await self.a.runner.stop(str(p.get("id", "")))})

        if route == "/vault/search":
            res = await self.a.tools.call("vault_search", {"query": str(p.get("query", "")),
                                                           "limit": int(p.get("limit", 8))})
            return _json(writer, 200, {"ok": res.ok, "text": res.content})

        if route == "/vault/read":
            res = await self.a.tools.call("vault_read", {"path": str(p.get("path", ""))})
            return _json(writer, 200, {"ok": res.ok, "text": res.content})

        if route == "/voice":
            on = bool(p.get("on"))
            v = self.a._voice
            if not on and v is not None and v.talking:
                self.a.cfg.set("voice.speak_replies", v.spoke_before)
            msg = await (self.a.enable_voice() if on else self.a.disable_voice())
            if "talk" in p and on and self.a.voice_on:
                v = self.a._voice
                if p["talk"] and not v.talking:            # a conversation is answered out loud
                    v.spoke_before = bool(self.a.cfg.get("voice.speak_replies"))
                    self.a.cfg.set("voice.speak_replies", True)
                elif not p["talk"] and v.talking:
                    self.a.cfg.set("voice.speak_replies", v.spoke_before)
                v.talk(bool(p["talk"]))
            return _json(writer, 200, {"message": msg, "active": self.a.voice_on})

        if route.startswith("/model/"):
            from ..brain.providers import manage
            what, pid = route[7:], str(p.get("id", ""))
            try:
                if what == "list":
                    return _json(writer, 200, {"providers": manage.listing(self.a.cfg, self.a.router),
                                               "main": f"{self.a.cfg.get('brain.provider')}:{self.a.cfg.get('brain.model')}",
                                               "last": self.a.router.last_used})
                if what == "key":
                    return _json(writer, 200, {"message": manage.set_key(self.a, pid, str(p.get("key", "")), str(p.get("account", "")))})
                if what == "switch":
                    return _json(writer, 200, {"message": manage.switch(self.a, pid, bool(p.get("on")))})
                if what == "test" and pid in manage.FREE:
                    return _json(writer, 200, await manage.test(pid))
            except ValueError as e:
                return _json(writer, 400, {"error": str(e)})
            return _json(writer, 404, {"error": "unknown"})

        if route == "/setting":
            key, value = str(p.get("key", "")), p.get("value")
            from ..desktop import stage
            allowed = {"permissions.auto_approve",
                       "voice.speak_replies", "permissions.write_files",
                       "permissions.run_commands", "permissions.control_desktop",
                       "permissions.launch_agents", "ui.theme"}
            kept = {"voice.persona_voice": ("friday", "jarvis", ""), "brain.duo.on": (True, False),
                    "identity.feelings": ("full", "quiet", "off"), "identity.tone": ("warm", "playful", "straight"),
                    "identity.check_ins": (True, False), "identity.call_me": None,
                    "desktop.beside": (True, False), "desktop.jan_screen": ("laptop", "0", "1", "2", "3", "off")}
            if key == "desktop.away":                 # this session only
                self.a.cfg.set(key, bool(value))
                stage.configure(self.a.cfg)
                return _json(writer, 200, {"ok": True, "key": key, "value": bool(value)})
            if key in kept:
                if kept[key] is not None and value not in kept[key]:
                    return _json(writer, 400, {"error": f"{key} can be {', '.join(map(str, kept[key]))}"})
                self.a.cfg.set(key, value if kept[key] else str(value)[:30].strip(), persist=True)
                stage.configure(self.a.cfg)
                if key == "voice.persona_voice" and self.a._voice is not None:
                    self.a._voice._tts = None            # the next sentence uses it
                return _json(writer, 200, {"ok": True, "key": key, "value": value})
            if key not in allowed:
                return _json(writer, 400, {"error": f"{key} is not settable from the UI",
                                           "allowed": sorted(allowed)})
            if key == "permissions.auto_approve":
                value = value is True
                # Remembered because the owner asked for it. Kept under its own name, so only this window brings it
                # back: a script or a test that loads the settings never runs without asking.
                self.a.cfg.set("ui.auto_remembered", value, persist=True)
            self.a.cfg.set(key, value)
            return _json(writer, 200, {"ok": True, "key": key, "value": value})

        if route.startswith("/schedule/"):
            try:
                return _json(writer, 200, await self._schedule_do(route[10:], p))
            except Exception as e:                    # noqa: BLE001 - said in the window, in plain words
                return _json(writer, 400, {"error": str(e)[:300] or type(e).__name__})

        if route == "/mission/start":
            if self.a.missions is None:
                return _json(writer, 503, {"error": "the mission runner is not running"})
            goal = str(p.get("goal", "")).strip()
            if not goal:
                return _json(writer, 400, {"error": "'goal' is required"})
            m = await self.a.missions.launch(goal, float(p.get("deadline_hours", 12)))
            return _json(writer, 200, {"mission_id": m.id, "status": m.status})

        if route == "/mission/cancel":
            if self.a.missions is None:
                return _json(writer, 503, {"error": "the mission runner is not running"})
            return _json(writer, 200,
                         {"message": await self.a.missions.cancel(str(p.get("id", "")))})

        if route == "/workflow/run":
            from ..workflows.store import WorkflowStore
            ws = WorkflowStore(self.a)
            return _json(writer, 200, await ws.run(str(p.get("name", ""))))

        if route.startswith("/skill/"):
            return await self._skill(writer, route[7:], p)

        if route == "/feature/run":
            name, args = str(p.get("name", "")), p.get("args") or {}
            tool = self.a.tools.get(name)
            if tool is None or not isinstance(args, dict):
                return _json(writer, 400, {"error": f"no feature called {name!r}"})
            try:
                args = _typed(tool, args)
            except ValueError as e:
                return _json(writer, 200, {"ok": False, "text": str(e)})
            res = await self.a.tools.call(name, args)
            return _json(writer, 200, {"ok": res.ok, "text": res.content[:60000],
                                       "image": res.data.get("image_b64") or ""})

        if route == "/reindex":
            rep = await asyncio.to_thread(self.a._reindex)
            self.a.vault.build_map()
            return _json(writer, 200, rep)

        return _json(writer, 404, {"error": f"no route {route}", "routes": [
            "/health", "/state", "/events", "/ask", "/stop", "/approve", "/command", "/agent",
            "/job/stop", "/vault/search", "/vault/read", "/voice", "/setting",
            "/workflow/run", "/reindex"]})

    def _dropped(self) -> Path:
        return Path(str(self.a.cfg.get("paths.logs"))).parent / "state" / "dropped"

    @staticmethod
    def _what_for(name: str) -> tuple[str, list]:
        """The kind of a file, and what is worth doing with it: [button, what to ask]."""
        from .dropmenu import menu
        return menu(name)

    async def _drop(self, reader, writer, headers: dict, query: dict, length: int):
        """A file dropped on or pasted into the window. Streamed to disk, so its size costs no memory."""
        import shutil
        if not secrets.compare_digest(headers.get("x-token", ""), self.token):
            return _json(writer, 401, {"error": "bad token"})
        name = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', "_", str(query.get("name", ""))).strip(" .")[-120:] or "file"
        if not 0 < length <= 300_000_000:
            return _json(writer, 413, {"error": "that file is empty or over 300 MB; give me its path instead"})
        d = self._dropped() / time.strftime("%Y%m%d-%H%M%S")
        d.mkdir(parents=True, exist_ok=True)
        f = d / name
        with f.open("wb") as h:
            left = length
            while left:
                b = await asyncio.wait_for(reader.read(min(left, 262_144)), timeout=60)
                if not b:
                    break
                h.write(b)
                left -= len(b)
        if left:
            shutil.rmtree(d, ignore_errors=True)
            return _json(writer, 400, {"error": "the file did not arrive whole"})
        old = sorted((x for x in self._dropped().iterdir() if x.is_dir()), key=lambda x: x.name)
        for x in old[:-40]:                        # these are copies; the originals are where they were
            shutil.rmtree(x, ignore_errors=True)
        kind, does = self._what_for(name)
        return _json(writer, 200, {"path": str(f), "name": name, "kind": kind, "does": does, "size": length})

    def _picture(self, path: str) -> str:
        from ..brain.jobs import Desk
        p = Path(path).resolve()
        if not p.is_relative_to(self._dropped().resolve()):
            raise ValueError("only pictures dropped here")
        return Desk(self.a.ctx).photo(str(p))

    async def _skill(self, writer, what: str, p: dict):
        """Skills from the window. Trusting code is only possible here."""
        book, name = self.a.skills, str(p.get("name", ""))
        try:
            if what == "get":
                sk = book.get(name)
                if sk is None:
                    return _json(writer, 404, {"error": f"no skill called {name!r}"})
                code = sk.path / "tools.py"
                return _json(writer, 200, {
                    **sk.public(), "body": sk.body(), "files": sk.files(),
                    "code": code.read_text(encoding="utf-8", errors="replace")[:60000]
                    if code.is_file() else ""})
            if what == "toggle":
                msg = book.set_enabled(name, bool(p.get("on")))
            elif what == "trust":
                msg = await asyncio.to_thread(book.trust, name, bool(p.get("on")))
            elif what == "remove":
                msg = book.remove(name)
            elif what == "install":
                got = await asyncio.to_thread(book.install, str(p.get("source", "")))
                msg = "installed " + ", ".join(s.name for s in got)
                if any(s.has_code for s in got):
                    msg += " (its code stays off until you press Trust)"
            elif what == "save":
                if not str(p.get("body", "")).strip() or not name.strip():
                    raise ValueError("a skill needs a name and some instructions")
                sk = book.create(name, str(p.get("description", "")), str(p["body"]),
                                 str(p.get("triggers", "")), str(p.get("tools", "")),
                                 overwrite=bool(p.get("overwrite")))
                msg = f"saved {sk.name}"
            else:
                return _json(writer, 404, {"error": f"no route /skill/{what}"})
        except Exception as e:
            return _json(writer, 400, {"error": str(e) or type(e).__name__})
        return _json(writer, 200, {"message": msg})

    def _features(self) -> list[dict]:
        out = []
        for t in self.a.tools._tools.values():
            props = (t.parameters or {}).get("properties") or {}
            need = set((t.parameters or {}).get("required") or [])
            out.append({"name": t.name, "about": t.description, "tier": t.tier.value,
                        "group": t.group or (f"skill: {t.skill}" if t.skill else
                                             GROUPS.get(t.handler.__module__.split(".")[-1],
                                                        "everyday tools")),
                        "params": [{"name": k, "type": v.get("type", "string"),
                                    "about": v.get("description", ""),
                                    "choices": v.get("enum") or [],
                                    "need": k in need} for k, v in props.items()]})
        out.sort(key=lambda f: (f["group"], f["name"]))
        return out

    def _video(self) -> dict | None:
        try:
            now = getattr(self.a, "video_now", None)
            return now() if now else None
        except Exception:                             # noqa: BLE001 - the window must not go blank over a progress bar
            return None

    # -- the Schedule page -------------------------------------------------
    _tubing, _tube_job = "", None                     # connecting a YouTube channel: what is happening

    def _ahead(self) -> list[dict]:
        """The next days. A mistake in foreseeing must not take the page away."""
        try:
            return self.a.plan.ahead()
        except Exception as e:                    # noqa: BLE001
            print(f"ahead: {type(e).__name__}: {e}", flush=True)
            return []

    def _schedule(self) -> dict:
        from ..studio.buffer import MOST, boxes
        from ..studio.makers import order
        st = self.a.plan.studio
        return {"tasks": self.a.plan.view(), "ahead": self._ahead(), "buffer": bool(boxes()), "boxes": boxes(), "more_boxes": len(boxes()) < MOST, "live": st.seen, "tubes": [{"id": i, "name": x["name"]} for i, x in st.d.get("tubes", {}).items()], "tubing": self._tubing, "insta": [{"id": i, "name": x["name"]} for i, x in st.d.get("insta", {}).items()], "telegram": self.a.telegram.view(), "maker": order(self.a.cfg), "cloud": self.a.runner.cloud.view(), "now": time.time(),
                "channels": [{"id": k, "name": c["name"], "about": c["about"], "wish": c.get("wish", ""), "voice": c["voice"], "seconds": c["fixed"], "rules": c.get("rules") or [], "trying": c.get("trying", ""), "accounts": {n: (x or {}).get("name", "") for n, x in c["accounts"].items()}, "ids": {n: (x or {}).get("id", "") for n, x in c["accounts"].items()}, "keys": sorted({("own" if x.get("via") else x.get("box", "") or "1") for x in c["accounts"].values() if x}),
                              "films": [{"id": p.get("id"), "title": p.get("title_full") or s["title"], "state": "scheduled" if any(x.get("state") == "scheduled" and x.get("at", 0) > time.time() for x in (p.get("posts") or {}).values()) else p.get("state", "new"), "film": str(Path(p["folder"]) / "post" / "short.mp4") if p.get("folder") else "", "mark": p.get("mark", ""),
                                         "posts": [{"service": n, **{q: x.get(q, "") for q in ("state", "link", "error")}, "views": (x.get("numbers") or {}).get("views", 0)} for n, x in (p.get("posts") or {}).items()]}
                                        for s in c["stories"] for p in s["parts"] if p.get("state", "new") not in ("new", "dropped")][-6:][::-1],
                              "coming": sum(p.get("state", "new") in ("new", "making") for s in c["stories"] for p in s["parts"])} for k, c in st.d["channels"].items()]}

    async def _schedule_do(self, what: str, p: dict) -> dict:
        """Buttons of the Schedule page. The only place where a task from Telegram can be allowed."""
        from ..kernel.config import save_key
        from ..studio.buffer import MOST, Buffer, boxes, name
        plan, tg, id_ = self.a.plan, self.a.telegram, str(p.get("id", ""))
        if what in ("allow", "pause", "delete"):
            t = plan.set_state(id_, {"allow": "on", "pause": "off", "delete": "gone"}[what])
            if t is None:
                raise ValueError("this task is not there any more")
            if what == "allow" and t["source"] == "telegram" and plan.phone:
                asyncio.create_task(tg.send(f"\"{t['title']}\" was allowed on the laptop."))
            return {"message": {"allow": "It is on.", "pause": "Paused.", "delete": "Deleted."}[what]}
        if what == "run":
            return {"message": plan.run_now(id_)}
        if what == "stop":
            return {"message": plan.stop_run(id_)}
        if what == "add":
            from ..tools.builtin.planpack import day
            now, rep = plan.time(), str(p.get("repeat", "daily"))
            from ..scheduler.plan import clock
            d = ""
            if rep == "once":
                d = day(str(p.get("date") or "today"), now)
                if not p.get("date") and f"{now:%H:%M}" >= clock(str(p.get("at", ""))):
                    d = day("tomorrow", now)
            plan.add(str(p.get("title", "")), str(p.get("at", "")), str(p.get("prompt", "")), days=rep if rep != "once" else "", date=d)
            return {"message": "It is in the schedule."}
        if what == "change":
            plan.change(id_, at=str(p.get("at", "")), by=str(p.get("by", "")), per_day=int(p.get("per_day") or 0), channels=p.get("channels") or None)
            return {"message": "Changed."}
        if what == "post":
            if id_ in self._posting:
                raise ValueError("it is being posted already")
            self._posting.add(id_)
            try:
                got = await plan.studio.publish(id_)
            finally:
                self._posting.discard(id_)
            return {"message": got["note"] or "Posted.", "bad": bool(got["note"])}
        if what == "buffer":
            key, have, st = str(p.get("key", "")).strip(), boxes(), plan.studio
            if key:                                    # one more Buffer account beside the others; a wrong key is not kept
                if any(os.getenv(name(b)) == key for b in have):
                    raise ValueError("this key is connected already")
                box = next((b for b in ("", *map(str, range(2, MOST + 1))) if b not in have), None)
                if box is None:
                    raise ValueError(f"{MOST} Buffer accounts are the most I can use")
                n = await Buffer(key, box).accounts()
                known = {x["id"] for x in st.seen["accounts"]}
                if n and all(x["id"] in known for x in n):      # another key of an account that is here already
                    raise ValueError("this key belongs to a Buffer account that is connected already. Sign in to the other one, and make the key there")
            else:
                box, n = str(p.get("box", "")), []
                if box not in have:
                    raise ValueError("this Buffer account is not connected")
            save_key(self.a.cfg.as_dict(), name(box), key)
            Buffer.lefts.pop(box, None)
            rest = [x for x in st.seen["accounts"] if x.get("box", "") != box] + n
            st.seen = {"at": time.time() if boxes() else 0, "accounts": rest, "error": ""}
            if key and (show := str(p.get("channel", ""))) in st.d["channels"]:
                return {"message": st.own_key(show, box, n)}
            return {"message": f"Connected. {len(n)} Instagram and YouTube account(s) found." if key else "Buffer is disconnected.", "accounts": None if have else n}
        if what == "accounts":
            got = await plan.studio.accounts()
            return {"accounts": got, "message": f"{len(got)} account{'s' * (len(got) != 1)} connected."}
        if what == "tube":
            from ..studio.youtube import client
            pasted = str(p.get("key", ""))
            client(pasted)                                 # both values are there, else it says what is missing
            if self._tube_job is not None and not self._tube_job.done():
                self._tube_job.cancel()
            async def show(url: str) -> None:
                import webbrowser
                self._tubing = "Google is asking in your browser. Choose the channel and allow both points"
                await asyncio.to_thread(webbrowser.open, url)
            async def go() -> None:
                try:
                    x = await plan.studio.tube_add(pasted, show)
                    self._tubing = f"Connected {x['name']}. Now choose it for a show above"
                except Exception as e:                     # noqa: BLE001 - said on the card
                    self._tubing = str(e)[:300]
            self._tubing, self._tube_job = "Opening Google", asyncio.create_task(go())
            return {"message": "Google opens in your browser now."}
        if what == "tube-off":
            plan.studio.tube_off(id_)
            self._tubing = ""
            return {"message": "Disconnected."}
        if what == "insta":
            x = await plan.studio.insta_add(str(p.get("key", "")).strip())
            return {"message": f"Connected {x['name']}. Now choose it for a channel above.", "accounts": await plan.studio.accounts()}
        if what == "insta-off":
            plan.studio.insta_off(id_)
            return {"message": "Disconnected."}
        if what == "mark":
            from ..studio.learn import mark
            good = p.get("good")
            mark(plan.studio, id_, good if isinstance(good, bool) else None, str(p.get("word", "")))
            return {"message": "Noted. The next one learns from it."}
        if what == "account":
            c, service, want = plan.studio.d["channels"][str(p.get("channel"))], str(p.get("service")), str(p.get("account", ""))
            if service not in ("instagram", "youtube"):
                raise ValueError("only Instagram and YouTube")
            x = next((x for x in await plan.studio.accounts() if x["id"] == want and x["service"] == service), None) if want else None
            if want and x is None:
                raise ValueError("this account is not connected any more")
            c["accounts"][service] = {q: x[q] for q in ("id", "name", "org", "via", "box") if x.get(q)} if x else None
            plan.studio.keep()
            return {"message": f"{c['name']} posts to {x['name']}. {plan.test_upload(str(p.get('channel')), service)}".strip() if x else "Nothing is posted there."}
        if what == "channel":
            plan.studio.configure(str(p.get("channel")), wish=p.get("wish"), voice=str(p.get("voice", "")), seconds=int(p["seconds"]) if p.get("seconds") is not None else None)
            return {"message": "Kept."}
        if what == "maker":
            first = "claude" if p.get("first") == "claude" else "antigravity"
            self.a.cfg.set("videos.makers", [first, "antigravity" if first == "claude" else "claude"], persist=True)
            return {"message": "Kept."}
        if what in ("kaggle", "colab", "cloud-test", "cloud-off"):
            from ..studio import cloud
            c = self.a.runner.cloud
            if what == "cloud-off":
                name = "kaggle" if p.get("name") == "kaggle" else "colab"
                if name == "kaggle":
                    save_key(self.a.cfg.as_dict(), cloud.KEY, "")
                c.off(name)
                return {"message": "It is not used any more."}
            if what == "kaggle":
                key = str(p.get("key", "")).strip()
                if not re.fullmatch(r"[\w.\-]{20,200}", key):
                    raise ValueError("this does not look like a Kaggle token")
                save_key(self.a.cfg.as_dict(), cloud.KEY, key)
                try:
                    await cloud.kaggle_user()
                except RuntimeError:
                    save_key(self.a.cfg.as_dict(), cloud.KEY, "")          # a wrong key is not kept
                    raise
                c.test_soon("kaggle")
            elif what == "colab":                      # Google's own sign-in, in a window the owner sees
                import subprocess
                subprocess.Popen(["cmd", "/c", "start", "Sign in to Google Colab", "cmd", "/k", cloud.exe("colab") or "colab", "sessions"], creationflags=0x08000000)
                return {"message": "A window opened. Sign in there, close it, then press Test."}
            else:
                c.test_soon("kaggle" if p.get("name") == "kaggle" else "colab")
            return {"message": "I'm trying it out now. That takes about ten minutes, in the background."}
        if what == "telegram":
            key = str(p.get("key", "")).strip()
            if key and not re.fullmatch(r"\d{6,12}:[\w-]{30,60}", key):
                raise ValueError("this does not look like the token BotFather gives")
            from ..telegram import KEY as TG
            await tg.stop()
            save_key(self.a.cfg.as_dict(), TG, key)
            if key:
                tg.new_code()
                if plan.hold():
                    tg.start()
            return {"message": "Now send the code to your bot." if key else "Telegram is disconnected."}
        if what == "telegram-free":
            tg.set_free(p.get("on") is True)
            return {"message": "Jan now does what you ask from Telegram without asking here." if tg.free else "What you ask from Telegram needs your yes here again."}
        if what == "telegram-code":
            tg.new_code()
            return {"message": "New code."}
        raise ValueError("unknown button")

    def _state(self) -> dict:
        jobs = [{"id": j.id, "agent": j.agent, "status": j.status,
                 "elapsed": round(j.elapsed, 1), "lines": j.lines,
                 "result": j.result[:300]}
                for j in sorted(self.a.runner.jobs.values(), key=lambda j: -j.started)][:20]
        from ..workflows.store import WorkflowStore
        missions = []
        if self.a.missions is not None:
            for m in self.a.missions.list()[:20]:
                mins = m.elapsed / 60
                missions.append({
                    "id": m.id, "goal": m.goal, "status": m.status, "phase": m.phase,
                    "elapsed": f"{mins:.0f}m" if mins < 90 else f"{mins/60:.1f}h",
                    "report": m.report[:600], "error": m.error[:300],
                    "cost": round(m.cost_usd, 2) or 0,
                    "title": self.a.missions._meta(m).get("title", ""),
                    "steps": [{"title": s["title"], "status": s["status"]} for s in self.a.missions._steps(m)],
                })
        return {
            "missions_list": missions,
            "plan": [{k: d.get(k) for k in ("id", "title", "kind", "state", "soon", "running", "out", "next", "ready", "began", "steps", "prompt", "when", "source")} for d in self.a.plan.view() if d["running"] or d["soon"] or d["state"] == "waiting"],
            "name": self.a.cfg.name,
            "owner": self.a.cfg.get("identity.owner"),
            "provider": self.a.router.last_used or "—",
            "providers": [f"{p.id}:{p.model}" for p in self.a.router.available()],
            "busy": self.a.busy,
            "video": self._video(),
            "working": "; ".join(w.text for w in self.a.duo.works if w.away),
            "thinking": [j.text for j in self.a.duo.jobs],
            "voice": {"active": self.a.voice_on,
                      "speak": bool(self.a.cfg.get("voice.speak_replies")),
                      "who": str(self.a.cfg.get("voice.persona_voice", "friday") or "")},
            "deep": bool(self.a.cfg.get("brain.duo.on", True)),
            "talking": self.a.duo.speaking,
            "lesson": self.a.tutor.public(),
            "jobs": jobs,
            "agents": self.a.runner.available_names(),
            "commitments": [{"id": c.id, "what": c.what, "due": c.due}
                            for c in self.a.store.open_commitments()],
            "facts": [{"key": f.key, "value": f.value} for f in self.a.store.facts(limit=30)],
            "workflows": WorkflowStore(self.a).catalogue(),
            "auto_approve": bool(self.a.cfg.get("permissions.auto_approve")),
            "permissions": {k: self.a.cfg.get(f"permissions.{k}")
                            for k in ("write_files", "run_commands", "control_desktop",
                                      "launch_agents")},
            "suggestions": self.a.suggestions(),
            "heart": self.a.heart.public() if getattr(self.a, "heart", None) else None,
            "pending_approvals": self.pending.open_items(),
            "index": self.a.index.stats(),
        }

    def _today(self) -> dict:
        """What the first screen shows. Local files only, so it is instant."""
        from datetime import date, timedelta
        from ..kernel.jsonstate import load
        state = Path(str(self.a.cfg.get("paths.logs"))).parent / "state"
        today = date.today()
        rows = []
        for t in load(state / "todo.json", []) or []:
            if not t.get("done"):
                rows.append({"kind": "to-do", "text": t["task"], "due": str(t.get("due") or "")[:10]})
        soon = (today + timedelta(days=7)).isoformat()
        for kind, word in (("bills", "bill"), ("assignments", "homework")):
            for r in load(state / "records" / f"{kind}.json", []) or []:
                due = str(r.get("due") or "")[:10]
                if due and due <= soon and not r.get("done"):
                    rows.append({"kind": word, "text": str(r.get("name", "")), "due": due})
        for e in self.a.calendar.upcoming(14):
            when = e.next_occurrence()
            rows.append({"kind": "event", "text": e.title, "due": when.isoformat(),
                         "at": str(getattr(e, "at_time", "") or "")})
        for c in self.a.store.open_commitments()[:3]:
            rows.append({"kind": "promise", "text": c.what, "due": str(c.due or "")[:10]})
        for r in rows:
            try:
                r["days"] = (date.fromisoformat(r["due"]) - today).days if r["due"] else None
            except ValueError:
                r["days"] = None
        rows.sort(key=lambda r: (r["days"] is None, r["days"] or 0))
        return {"rows": rows[:8], "more": max(0, len(rows) - 8)}

    async def _live(self, writer) -> None:
        """How loud it is, 20 times a second while the window shows it. Never logged or kept."""
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson\r\nCache-Control: no-cache\r\n"
                     b"Connection: close\r\n\r\n")
        with contextlib.suppress(ConnectionError, OSError):
            while self.a.voice_on:
                writer.write((json.dumps(self.a._voice.live()) + "\n").encode())
                await writer.drain()
                await asyncio.sleep(0.05)
        with contextlib.suppress(Exception):
            writer.close()

    async def _events(self, writer) -> None:
        sub = self.a.bus.subscribe(maxsize=300)
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: application/x-ndjson\r\n"
                     b"Cache-Control: no-cache\r\nX-Accel-Buffering: no\r\n"
                     b"Connection: close\r\n\r\n")
        await writer.drain()
        # Replay recent history so a window opening late is not blank.
        try:
            for past in self.a.bus.history(limit=60):
                writer.write((past.to_json() + "\n").encode("utf-8"))
            await writer.drain()
            async for event in sub:
                writer.write((event.to_json() + "\n").encode("utf-8"))
                await writer.drain()
        except (ConnectionResetError, BrokenPipeError):
            pass
        finally:
            sub.close()


# -- helpers ---------------------------------------------------------------
# Where the older tools are listed; the newer ones carry their own group.
GROUPS = {m: g for g, ms in {
    "controlling the PC": "desk deskpack2 autopack register winpack screenpack",
    "windows": "syspack sys2pack sys3pack envpack utilpack",
    "files and documents": "files_pack filepack2 file3pack docpack datapack",
    "web and search": "browser webpack webpack2 netpack watchpack knowpack",
    "developer": "devpack dev2pack codepack streampack",
    "text": "textpack text2pack refpack",
    "study and practice": "study schoolpack learnpack",
    "planning and tracking": "lifepack lifepack2 orgpack timepack notepack",
    "maths": "calcpack chartpack compute",
    "pictures, sound and PDF": "imgpack",
    "privacy and safety": "privpack safepack",
    "sharing and phones": "sharepack infra",
    "Jan itself": "selfpack mempack modelpack missions_tools skilltools features",
}.items() for m in ms.split()}


def _typed(tool, args: dict) -> dict:
    """A form sends text; turn it into what the tool declared."""
    props = (tool.parameters or {}).get("properties") or {}
    out = {}
    for k, v in args.items():
        kind = (props.get(k) or {}).get("type")
        if v is None or v == "":
            continue
        if isinstance(v, str) and kind in ("number", "integer", "boolean", "array", "object"):
            s = v.strip()
            try:
                if kind == "number":
                    v = float(s.replace(",", ""))
                elif kind == "integer":
                    v = int(s.replace(",", ""))
                elif kind == "boolean":
                    v = s.lower() in ("true", "yes", "on", "1")
                elif s[:1] in "[{":
                    v = json.loads(s)
                elif kind == "array":
                    v = [x.strip() for x in s.replace("\n", ",").split(",") if x.strip()]
                    if ((props[k].get("items") or {}).get("type")) in ("number", "integer"):
                        v = [float(x) for x in v]
            except ValueError:
                raise ValueError(f"{k} should be a {kind}; {s[:40]!r} is not") from None
        out[k] = v
    return out


def _query(target: str) -> dict[str, str]:
    if "?" not in target:
        return {}
    from urllib.parse import parse_qs
    return {k: v[0] for k, v in parse_qs(target.split("?", 1)[1]).items()}


def _json(writer, status: int, obj: dict) -> None:
    payload = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
    _head(writer, status, "application/json; charset=utf-8", len(payload))
    writer.write(payload)


async def _media(writer, path: str, wanted: str) -> None:
    """A picture, video or sound file from this PC for the window. In parts, so a film can be wound forward
    and a big one never sits in memory."""
    from ..tools.builtin.showpack import allowed
    f = await asyncio.to_thread(allowed, path)
    if f is None:
        return _json(writer, 404, {"error": "that file is gone, or it is not a picture, video or sound file"})
    size = f.stat().st_size
    start, end, m = 0, size - 1, re.match(r"bytes=(\d*)-(\d*)$", wanted.strip())
    if m and (m[1] or m[2]):
        start = int(m[1]) if m[1] else max(0, size - int(m[2]))
        end = min(int(m[2]), size - 1) if m[1] and m[2] else size - 1
        if start > end:
            writer.write(f"HTTP/1.1 416 Range Not Satisfiable\r\nContent-Range: bytes */{size}\r\nContent-Length: 0\r\nConnection: close\r\n\r\n".encode())
            return
    part = f"Content-Range: bytes {start}-{end}/{size}\r\n" if m else ""
    writer.write((f"HTTP/1.1 {'206 Partial Content' if m else '200 OK'}\r\nContent-Type: {mimetypes.guess_type(f.name)[0] or 'application/octet-stream'}\r\n{part}"
                  f"Accept-Ranges: bytes\r\nX-Content-Type-Options: nosniff\r\nCache-Control: private, max-age=600\r\nContent-Length: {end - start + 1}\r\nConnection: close\r\n\r\n").encode())
    with open(f, "rb") as h:
        h.seek(start)
        left = end - start + 1
        while left > 0 and (b := await asyncio.to_thread(h.read, min(left, 262144))):
            left -= len(b)
            writer.write(b)
            try:
                await writer.drain()
            except (ConnectionError, OSError):
                return                                    # the player asked for another part


def _static(writer, route: str) -> None:
    name = "index.html" if route in ("/", "/index.html") else route[len("/static/"):]
    path = (WEB_DIR / name).resolve()
    try:
        path.relative_to(WEB_DIR.resolve())          # no traversal out of web/
    except ValueError:
        return _json(writer, 403, {"error": "forbidden"})
    if not path.is_file():
        return _json(writer, 404, {"error": f"no asset {name}"})
    data = path.read_bytes()
    ctype = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
    if ctype.startswith("text/") or ctype == "application/javascript":
        ctype += "; charset=utf-8"
    # no-store, because WebView2 caches aggressively: without this a CSS or JS
    # change does not show up until the cache is cleared, which looks exactly
    # like the fix not working. These are local files; there is nothing to gain
    # from caching them.
    _head(writer, 200, ctype, len(data), cache=False)
    writer.write(data)


def _head(writer, status: int, ctype: str, length: int, cache: bool = True) -> None:
    reason = {200: "OK", 400: "Bad Request", 401: "Unauthorized", 403: "Forbidden",
              404: "Not Found", 405: "Method Not Allowed", 409: "Conflict",
              500: "Server Error"}.get(status, "OK")
    extra = "" if cache else "Cache-Control: no-store, must-revalidate\r\n"
    writer.write(
        f"HTTP/1.1 {status} {reason}\r\nContent-Type: {ctype}\r\n"
        f"{extra}Content-Length: {length}\r\nConnection: close\r\n\r\n".encode())


async def serve(assistant, port: int = 8787) -> int:
    """Headless control API (no desktop window)."""
    srv = ControlServer(assistant, port)
    assistant.ask_approval = srv.approve
    await assistant.start()
    await srv.start()
    assistant.begin_plan()
    print(f"control API + UI on http://127.0.0.1:{port}")
    print(f"token: {TOKEN_FILE}")
    await srv.serve_forever()
    return 0
