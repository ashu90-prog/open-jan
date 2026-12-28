"""Shorts straight to YouTube with Google's own API. Free, official, for the owner's own channels, 100 uploads a day.

The owner makes a Google Cloud project once (audience "Personal": no check by Google, no sign-in that ends after a week), creates
a client for a desktop app there, and gives Jan its two values. Then Google asks in the browser which channel Jan may use.
Each show can have its own.
"""
from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import os
import re
import secrets
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from .buffer import CATEGORY, Refused

SIGN, TOKEN = "https://accounts.google.com/o/oauth2/v2/auth", "https://oauth2.googleapis.com/token"
API, UP, KEY = "https://www.googleapis.com/youtube/v3", "https://www.googleapis.com/upload/youtube/v3/videos", "YOUTUBE_LOGIN_"
MAY = "https://www.googleapis.com/auth/youtube.upload https://www.googleapis.com/auth/youtube.readonly"
MOST, WAIT = 5, 300                                   # channels; seconds the owner has to say yes in the browser
WORDS = {"quotaExceeded": "today's free uploads of this Google project are used up", "uploadLimitExceeded": "YouTube takes no more uploads on this channel today",
         "youtubeSignupRequired": "this Google account has no YouTube channel yet", "accessNotConfigured": "the YouTube Data API v3 is not switched on in this Google project yet",
         "SERVICE_DISABLED": "the YouTube Data API v3 is not switched on in this Google project yet"}
logging.getLogger("httpx").setLevel(logging.WARNING)       # an upload address is as good as a key: not into a log


def client(text: str) -> tuple[str, str]:
    """Client ID and secret out of what was pasted: both values, or the whole JSON file Google offers."""
    i, s = re.search(r"[\w-]+\.apps\.googleusercontent\.com", text), re.search(r"GOCSPX-[\w-]{10,}", text)
    if not i or not s:
        raise ValueError("I need both values from Google: the client ID (it ends in .apps.googleusercontent.com) and the client secret (it begins with GOCSPX-)")
    return i[0], s[0]


def why(r: httpx.Response) -> str:
    try:
        e = r.json().get("error")
    except ValueError:
        return f"YouTube answered with {r.status_code}"
    if isinstance(e, str):                                 # the sign-in speaks in another form
        return "Google does not accept the sign-in any more: connect this channel again" if e == "invalid_grant" else f"Google said: {e}"
    known = next((WORDS[x] for x in WORDS if x in json.dumps(e)), "")
    return known or str((e or {}).get("message") or f"YouTube answered with {r.status_code}")[:300]


class Tube:
    short: dict = {}                                       # box -> (token, until): lives an hour, never written down

    def __init__(self, box: str):
        self.box = str(box)
        self.id, self.secret, self.refresh = (os.getenv(KEY + self.box, "").split("|") + ["", "", ""])[:3]

    async def _token(self) -> str:
        t, until = Tube.short.get(self.box, ("", 0))
        if t and time.time() < until:
            return t
        if not self.refresh:
            raise Refused("this YouTube channel is not connected any more")
        async with httpx.AsyncClient(timeout=40) as c:
            r = await c.post(TOKEN, data={"client_id": self.id, "client_secret": self.secret, "refresh_token": self.refresh, "grant_type": "refresh_token"})
        if r.status_code != 200:
            raise Refused(why(r))
        d = r.json()
        Tube.short[self.box] = d["access_token"], time.time() + int(d.get("expires_in", 3600)) - 120
        return d["access_token"]

    async def ask(self, path: str, **params) -> dict:
        head = {"Authorization": f"Bearer {await self._token()}"}
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.get(f"{API}/{path}", params=params, headers=head)
        if r.status_code != 200:
            raise Refused(why(r))
        return r.json()

    async def me(self) -> dict:
        x = next(iter((await self.ask("channels", part="snippet", mine="true")).get("items") or []), None)
        if x is None:
            raise Refused(WORDS["youtubeSignupRequired"])
        return {"id": x["id"], "name": x["snippet"]["title"]}

    async def upload(self, film: Path, title: str, text: str, style: str, due: float = 0) -> str:
        """Public now, or at the time `due`: YouTube itself opens it then, also when this PC is off. It is marked as made by a computer."""
        status = {"privacyStatus": "public", "selfDeclaredMadeForKids": False, "containsSyntheticMedia": True}
        if due > time.time() + 60:
            status.update(privacyStatus="private", publishAt=datetime.fromtimestamp(due, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))
        clean = lambda s: s.replace("<", "").replace(">", "")
        body = {"snippet": {"title": clean(title)[:100], "description": clean(text)[:4900], "categoryId": CATEGORY.get(style, "24")}, "status": status}
        size, head = film.stat().st_size, {"Authorization": f"Bearer {await self._token()}"}
        async with httpx.AsyncClient(timeout=httpx.Timeout(900, connect=30)) as c:
            r = await c.post(UP, params={"uploadType": "resumable", "part": "snippet,status"}, json=body, headers={**head, "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(size)})
            if r.status_code != 200 or not r.headers.get("location"):
                raise Refused(why(r))
            r = await c.put(r.headers["location"], content=await asyncio.to_thread(film.read_bytes), headers={**head, "Content-Type": "video/mp4"})
        if r.status_code not in (200, 201):
            raise Refused(why(r))
        return r.json()["id"]

    async def state(self, video: str) -> dict:
        """In the same words as Buffer's."""
        x = next(iter((await self.ask("videos", part="status", id=video)).get("items") or []), None)
        link = f"https://www.youtube.com/shorts/{video}"
        if x is None:
            return {"status": "error", "link": "", "error": "the video is not on YouTube any more"}
        s = x["status"]
        if s.get("uploadStatus") in ("rejected", "failed", "deleted"):
            return {"status": "error", "link": "", "error": f"YouTube did not take it: {s.get('rejectionReason') or s.get('failureReason') or s['uploadStatus']}"}
        return {"status": "sent" if s.get("privacyStatus") == "public" else "scheduled", "link": link, "error": ""}

    async def numbers(self, video: str) -> dict:
        x = next(iter((await self.ask("videos", part="statistics", id=video)).get("items") or []), {}).get("statistics", {})
        return {ours: int(x[k]) for k, ours in (("viewCount", "views"), ("likeCount", "likes"), ("commentCount", "comments")) if str(x.get(k, "")).isdigit()}


async def sign_in(id_: str, secret: str, show) -> str:
    """Google asks the owner in the browser. Returns the lasting key; only this PC hears the answer."""
    state, proof, got = secrets.token_urlsafe(24), secrets.token_urlsafe(48), asyncio.get_running_loop().create_future()

    async def hear(reader, writer) -> None:
        try:
            line = (await asyncio.wait_for(reader.readline(), 10)).decode("latin-1").split(" ")
            q = {k: v[0] for k, v in parse_qs(urlparse(line[1] if len(line) > 1 else "").query).items()}
            fits = secrets.compare_digest(q.get("state", ""), state)
            page = "Done. You can close this tab and go back to Jan." if fits and q.get("code") else "Nothing was connected. You can close this tab." if fits else "This is not the answer Jan waits for."
            body = f"<!doctype html><meta charset=utf-8><title>Jan</title><body style='font:18px system-ui;margin:15vh auto;max-width:30em;text-align:center'>{page}".encode()
            writer.write(b"HTTP/1.1 200 OK\r\nContent-Type: text/html; charset=utf-8\r\nConnection: close\r\nContent-Length: " + str(len(body)).encode() + b"\r\n\r\n" + body)
            await writer.drain()
            if fits and not got.done():
                got.set_result(q)
        except Exception:                                  # noqa: BLE001 - a broken knock is no answer
            pass
        finally:
            writer.close()
    server = await asyncio.start_server(hear, "127.0.0.1", 0)
    back = f"http://127.0.0.1:{server.sockets[0].getsockname()[1]}"
    try:
        mark = base64.urlsafe_b64encode(hashlib.sha256(proof.encode()).digest()).rstrip(b"=").decode()
        await show(SIGN + "?" + urlencode({"client_id": id_, "redirect_uri": back, "response_type": "code", "scope": MAY, "state": state, "code_challenge": mark, "code_challenge_method": "S256", "access_type": "offline", "prompt": "consent select_account"}))
        try:
            q = await asyncio.wait_for(got, WAIT)
        except TimeoutError:
            raise Refused("nobody said yes in the browser within five minutes. Press Connect again") from None
    finally:
        server.close()
    if not q.get("code"):
        raise Refused("Google was told no, so nothing is connected")
    async with httpx.AsyncClient(timeout=40) as c:
        r = await c.post(TOKEN, data={"client_id": id_, "client_secret": secret, "code": q["code"], "code_verifier": proof, "redirect_uri": back, "grant_type": "authorization_code"})
    if r.status_code != 200:
        raise Refused(why(r))
    d = r.json()
    if not d.get("refresh_token"):
        raise Refused("Google gave no lasting key. Remove Jan at myaccount.google.com/connections and connect again")
    if "youtube.upload" not in d.get("scope", MAY):
        raise Refused("the box for uploading videos was not ticked. Connect again and allow both points")
    return d["refresh_token"]
