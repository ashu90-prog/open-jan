"""Posting through Buffer (buffer.com). Its free plan takes three accounts, and one Short a day for each YouTube channel.

The owner connects the accounts at Buffer and gives Jan one key. Only official ways: no passwords, no browser tricks.
"""
from __future__ import annotations

import base64
import os
import re
from datetime import datetime, timezone
from pathlib import Path

import httpx

API, UP, KEY = "https://api.buffer.com", "https://uploads.buffer.com/uploads", "BUFFER_API_KEY"
MOST = 5                                              # Buffer accounts Jan can use side by side
CATEGORY = {"town": "24", "explainer": "27", "song": "10"}         # Entertainment, Education, Music


def name(box: str) -> str:
    """Where the key of a Buffer account is kept. The first has no number."""
    return KEY + (f"_{box}" if box else "")


def boxes() -> list[str]:
    """The Buffer accounts Jan has a key for."""
    return [b for b in ("", *map(str, range(2, MOST + 1))) if os.getenv(name(b))]


class Refused(Exception):
    """Buffer said no, in its words."""


class Buffer:
    left: int | None = None            # requests left this month (3000 on the free plan), as Buffer said last; of the key with the fewest
    lefts: dict = {}
    orgs: dict = {}                    # the organizations of a key do not change: asked once

    def __init__(self, key: str = "", box: str = ""):
        self.box, self.key = box, key or os.getenv(name(box), "")

    async def ask(self, query: str, variables: dict | None = None) -> dict:
        if not self.key:
            raise Refused("no Buffer key yet")
        async with httpx.AsyncClient(timeout=60) as c:
            r = await c.post(API, json={"query": query, "variables": variables or {}}, headers={"Authorization": f"Bearer {self.key}"})
        if m := re.search(r'"30d";\s*r=(\d+)', getattr(r, "headers", {}).get("RateLimit", "") or ""):
            Buffer.lefts[self.box] = int(m[1])
            Buffer.left = min(Buffer.lefts.values())
        if r.status_code in (401, 403):
            raise Refused("Buffer does not accept the key")
        if r.status_code == 429:
            raise Refused("Buffer wants a pause: its free number of requests is used up for now")
        try:
            d = r.json()
        except ValueError:
            raise Refused(f"Buffer answered with {r.status_code}") from None
        if d.get("errors"):
            raise Refused(str(d["errors"][0].get("message", "unknown"))[:300])
        if r.status_code >= 400:
            raise Refused(f"Buffer answered with {r.status_code}")
        return d.get("data") or {}

    async def accounts(self) -> list[dict]:
        """The connected Instagram and YouTube accounts."""
        out = []
        if self.key not in Buffer.orgs:
            Buffer.orgs[self.key] = (await self.ask("query { account { organizations { id name } } }"))["account"]["organizations"]
        for org in Buffer.orgs[self.key]:
            d = await self.ask("query($o: OrganizationId!) { channels(input: {organizationId: $o}) { id name service type isDisconnected } }", {"o": org["id"]})
            out += [{"id": c["id"], "name": c["name"], "service": str(c["service"]).lower(), "org": org["id"], "off": bool(c["isDisconnected"]), "box": self.box} for c in d["channels"]]
        return [c for c in out if c["service"] in ("instagram", "youtube")]

    async def upload(self, film: Path, org: str) -> str:
        size = film.stat().st_size
        if size > 98 * 1024 * 1024:
            raise Refused("the film is larger than 98 MB")
        meta = ",".join(f"{k} {base64.b64encode(v.encode()).decode()}" for k, v in {"filename": "short.mp4", "organizationId": org}.items())
        async with httpx.AsyncClient(timeout=httpx.Timeout(900, connect=30)) as c:
            r = await c.post(UP, content=film.read_bytes(), headers={"Authorization": f"Bearer {self.key}", "Tus-Resumable": "1.0.0", "Upload-Length": str(size), "Upload-Metadata": meta, "Content-Type": "application/offset+octet-stream"})
        if r.status_code not in (200, 201):
            raise Refused(f"the upload was refused ({r.status_code}): {r.text[:200]}")
        d = r.json()
        if d.get("status") == "failed" or not d.get("id"):
            raise Refused("Buffer could not use the film")
        return d["id"]

    async def post(self, account: dict, asset: str, title: str, text: str, style: str, due: float = 0) -> str:
        """Publish now, or put it into Buffer's own schedule for the time `due`: then it goes out even when this PC is off. Returns the id of the post. Both networks are told that the film is made by a computer."""
        meta = {"youtube": {"title": title[:100].replace("<", "").replace(">", ""), "categoryId": CATEGORY.get(style, "24"), "privacy": "public", "madeForKids": False, "isAiGenerated": True, "type": "short"}} \
            if account["service"] == "youtube" else {"instagram": {"type": "reel", "shouldShareToFeed": True, "isAiGenerated": True}}
        d = await self.ask("mutation($i: CreatePostInput!) { createPost(input: $i) { __typename ... on PostActionSuccess { post { id status } } ... on MutationError { message } } }",
                           {"i": {"text": text, "channelId": account["id"], "schedulingType": "automatic", **({"mode": "customScheduled", "dueAt": datetime.fromtimestamp(due, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")} if due else {"mode": "shareNow"}), "aiAssisted": True, "assets": [{"video": {"id": asset}}], "metadata": meta}})
        got = d.get("createPost") or {}
        if not got.get("post"):
            raise Refused(str(got.get("message") or got.get("__typename") or "no answer")[:300])
        return got["post"]["id"]

    async def state(self, post: str) -> dict:
        """{status, link, error}. status: sending, sent, error, ..."""
        p = (await self.ask("query($i: PostId!) { post(input: {id: $i}) { status externalLink error { message } } }", {"i": post}))["post"]
        return {"status": str(p["status"]).lower(), "link": p.get("externalLink") or "", "error": (p.get("error") or {}).get("message", "")}

    async def numbers(self, post: str) -> dict:
        """What viewers did with a post, in the same words as Instagram's."""
        p = (await self.ask("query($i: PostId!) { post(input: {id: $i}) { metrics { type value } } }", {"i": post}))["post"]
        names = {"views": "views", "reach": "reach", "reactions": "likes", "comments": "comments", "shares": "shares", "saves": "saves", "averageTimeWatched": "watched"}
        return {names[m["type"]]: m["value"] for m in p.get("metrics") or [] if m.get("type") in names and m.get("value")}
