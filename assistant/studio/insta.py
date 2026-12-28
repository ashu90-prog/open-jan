"""Reels straight to Instagram with Meta's own API (Instagram login). Free, official, for the owner's own accounts.

The owner makes a Meta app once and gives Jan one token for each account. A token lives 60 days; Jan renews it by itself.
Instagram fetches the film from an address, so it is shown on the web for the few minutes that takes (see shelf.py).
"""
from __future__ import annotations

import asyncio
import logging
import os
import re
import time
from pathlib import Path

import httpx

from .buffer import Refused

HOST, VERSION, KEY = "https://graph.instagram.com", "v27.0", "INSTAGRAM_TOKEN_"
RENEW = 7 * 86400
NUMBERS = {"views": "views", "reach": "reach", "likes": "likes", "comments": "comments", "shares": "shares", "saved": "saves", "ig_reels_avg_watch_time": "watched", "reels_skip_rate": "skipped"}
logging.getLogger("httpx").setLevel(logging.WARNING)       # one address carries the token: it must not land in a log


class Insta:
    def __init__(self, account: str = "", token: str = ""):
        self.id, self.token = str(account), token or os.getenv(KEY + str(account), "")

    async def ask(self, method: str, path: str, **data) -> dict:
        if not self.token:
            raise Refused("this Instagram account is not connected any more")
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.request(method, f"{HOST}/{VERSION}/{path}", params=data if method == "GET" else None, json=data if method != "GET" else None, headers={"Authorization": f"Bearer {self.token}"})
        try:
            d = r.json()
        except ValueError:
            raise Refused(f"Instagram answered with {r.status_code}") from None
        if d.get("error") or r.status_code >= 400:
            e = d.get("error") if isinstance(d.get("error"), dict) else {}
            if e.get("code") == 190:
                raise Refused("Instagram does not accept the token any more: make a new one in the Meta app and paste it on the Schedule page")
            raise Refused(str(e.get("error_user_msg") or e.get("message") or f"Instagram answered with {r.status_code}")[:300])
        return d

    async def me(self) -> dict:
        d = await self.ask("GET", "me", fields="user_id,username,account_type")
        d = d["data"][0] if isinstance(d.get("data"), list) and d["data"] else d
        if not str(d.get("user_id", "")).isdigit():
            raise Refused("Instagram did not say whose token this is")
        return {"id": str(d["user_id"]), "name": "@" + str(d.get("username", "")), "service": "instagram", "via": "instagram"}

    async def renew(self) -> str:
        """A fresh token for another 60 days."""
        async with httpx.AsyncClient(timeout=40) as c:
            r = await c.get(f"{HOST}/refresh_access_token", params={"grant_type": "ig_refresh_token", "access_token": self.token})
        got = r.json().get("access_token") if r.status_code == 200 else None
        if not got:
            raise Refused("the Instagram token could not be renewed")
        self.token = got
        return got

    async def ready(self, film: Path, text: str, wait: float = 420) -> str:
        """Let Instagram fetch the film. Nothing is public yet; the id is what gets published."""
        from .shelf import shown
        show = shown(film)
        address = await asyncio.to_thread(show.__enter__)
        try:
            box = str((await self.ask("POST", f"{self.id}/media", media_type="REELS", video_url=address, caption=text[:2200], share_to_feed=True, is_ai_generated=True))["id"])
            end = time.time() + wait
            while time.time() < end:
                d = await self.ask("GET", box, fields="status_code,status")
                if d.get("status_code") == "FINISHED":
                    return box
                if d.get("status_code") in ("ERROR", "EXPIRED"):
                    raise Refused(f"Instagram could not use the film: {str(d.get('status', ''))[:200]}")
                await asyncio.sleep(6)
            raise Refused("Instagram took too long to fetch the film")
        finally:
            await asyncio.to_thread(show.__exit__, None, None, None)

    async def publish(self, box: str) -> str:
        return str((await self.ask("POST", f"{self.id}/media_publish", creation_id=box))["id"])

    async def link(self, media: str) -> str:
        return str((await self.ask("GET", media, fields="permalink")).get("permalink") or "")

    async def numbers(self, media: str) -> dict:
        """{views, reach, likes, comments, shares, saves, watched (seconds on average), skipped (percent)}"""
        out = {}
        try:
            d = await self.ask("GET", f"{media}/insights", metric=",".join(NUMBERS))
        except Refused:                                    # one number an account does not have refuses them all
            d = await self.ask("GET", f"{media}/insights", metric="views,reach,likes,comments,shares,saved")
        for m in d.get("data") or []:
            v = (m.get("values") or [{}])[0].get("value", (m.get("total_value") or {}).get("value"))
            if m.get("name") in NUMBERS and isinstance(v, (int, float)):
                out[NUMBERS[m["name"]]] = round(v / 1000, 1) if m["name"] == "ig_reels_avg_watch_time" else v
        return out


def usable(token: str) -> bool:
    return bool(re.fullmatch(r"[A-Za-z0-9_\-.|]{40,600}", token))
