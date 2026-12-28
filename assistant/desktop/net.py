"""One way to fetch: a connection that hangs is dropped after four seconds and tried again, twice.

Only a connection that never came about is repeated, never a request the other side has seen.
"""
import asyncio
import time

import httpx

TRIES = 3
_LOST = (httpx.ConnectTimeout, httpx.ConnectError)


def _wait(timeout: float) -> httpx.Timeout:
    return httpx.Timeout(timeout, connect=4)


def request(method: str, url: str, *, timeout: float = 20, **k) -> httpx.Response:
    for i in range(TRIES):
        try:
            return httpx.request(method, url, timeout=_wait(timeout), **k)
        except _LOST as e:
            if i == TRIES - 1 or "getaddrinfo" in str(e):      # no such address: asking again will not help
                raise
            time.sleep(.3)


async def arequest(method: str, url: str, *, timeout: float = 20, follow_redirects: bool = True, **k) -> httpx.Response:
    for i in range(TRIES):
        try:
            async with httpx.AsyncClient(timeout=_wait(timeout), follow_redirects=follow_redirects) as c:
                return await c.request(method, url, **k)
        except _LOST as e:
            if i == TRIES - 1 or "getaddrinfo" in str(e):
                raise
            await asyncio.sleep(.3)


def client(timeout: float | None = 20, **k) -> httpx.AsyncClient:
    """An httpx client that gives up on a hanging connection quickly and tries it again."""
    return httpx.AsyncClient(timeout=httpx.Timeout(timeout, connect=4), transport=httpx.AsyncHTTPTransport(retries=TRIES - 1), **k)
