"""One finished film on the web for a few minutes, because Instagram fetches a reel from an address instead of taking it.

A small server that knows a single, unguessable path is reached through a Cloudflare quick tunnel: no account, no storage
elsewhere, nothing else of this PC to be seen. Both are gone as soon as Instagram has the film.
"""
from __future__ import annotations

import contextlib
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path


def cloudflared() -> str | None:
    if got := shutil.which("cloudflared"):
        return got
    for base in (os.environ.get("ProgramFiles(x86)", ""), os.environ.get("ProgramFiles", "")):
        f = Path(base) / "cloudflared" / "cloudflared.exe"
        if base and f.is_file():
            return str(f)
    return None


def _server(film: Path, path: str) -> ThreadingHTTPServer:
    class One(BaseHTTPRequestHandler):
        def _go(self, body: bool) -> None:
            if not secrets.compare_digest(self.path.split("?")[0].encode(), path.encode()):
                self.send_error(404)
                return
            size = film.stat().st_size
            a, b, m = 0, size - 1, re.fullmatch(r"bytes=(\d+)-(\d*)", self.headers.get("Range", ""))
            if m and int(m[1]) < size:
                a, b = int(m[1]), min(int(m[2] or size - 1), size - 1)
            self.send_response(206 if m else 200)
            for k, v in (("Content-Type", "video/mp4"), ("Content-Length", str(b - a + 1)), ("Accept-Ranges", "bytes"), *([("Content-Range", f"bytes {a}-{b}/{size}")] if m else [])):
                self.send_header(k, v)
            self.end_headers()
            if body:
                with film.open("rb") as f, contextlib.suppress(OSError):
                    f.seek(a)
                    left = b - a + 1
                    while left > 0 and (x := f.read(min(left, 262_144))):
                        self.wfile.write(x)
                        left -= len(x)

        def do_GET(self) -> None:       # noqa: N802
            self._go(True)

        def do_HEAD(self) -> None:      # noqa: N802
            self._go(False)

        def log_message(self, *_a) -> None:
            pass
    return ThreadingHTTPServer(("127.0.0.1", 0), One)


@contextlib.contextmanager
def shown(film: Path, wait: float = 45):
    """with shown(film) as address: ... Raises RuntimeError when it cannot be reached."""
    exe = cloudflared()
    if exe is None:
        raise RuntimeError("cloudflared is not installed, so Instagram cannot fetch the film")
    path = f"/{secrets.token_urlsafe(24)}.mp4"
    srv, proc = _server(film, path), None
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        with tempfile.TemporaryDirectory(prefix="jan-shelf-", ignore_cleanup_errors=True) as d:
            own = Path(d) / "config.yml"                   # an empty one: the owner's own tunnels are not touched
            own.write_text("", "utf-8")
            log = Path(d) / "log.txt"
            with log.open("wb") as out:
                proc = subprocess.Popen([exe, "tunnel", "--config", str(own), "--no-autoupdate", "--url", f"http://127.0.0.1:{srv.server_port}"], stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, creationflags=0x08000000 if os.name == "nt" else 0)
                end, base, up = time.time() + wait, "", False
                while time.time() < end and proc.poll() is None and not up:
                    time.sleep(.5)
                    text = log.read_text("utf-8", errors="replace")
                    base = base or (m[0] if (m := re.search(r"https://[a-z0-9-]+\.trycloudflare\.com", text)) else "")
                    up = bool(base) and "Registered tunnel connection" in text
                if not up:
                    raise RuntimeError("the film could not be put on the web for Instagram just now")
                time.sleep(4)                              # the new name has to be known everywhere
                yield base + path
                proc.terminate()
                proc.wait(10)
    finally:
        if proc is not None and proc.poll() is None:
            proc.kill()
        srv.shutdown()
        srv.server_close()
