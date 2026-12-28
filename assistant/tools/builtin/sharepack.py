"""Getting things off this machine: QR codes, a LAN file share, drafts."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import threading
import urllib.parse
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _lan_ip() -> str:
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        s.close()


_shares: dict[int, dict] = {}


def register_share(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---- 38 ------------------------------------------------------------
    @reg.tool("qr_code",
              "Draw a QR code for a link, some text or wifi details, right in the reply, "
              "so a phone can read it off the screen. Nothing is uploaded.",
              _obj({"text": STR, "save_to": STR}, ["text"]), Tier.SAFE)
    def qr_code(text: str, save_to: str = "") -> ToolResult:
        try:
            import qrcode
        except ImportError:
            return ToolResult(False, "the qrcode package is not installed. "
                                     "Install it with: pip install qrcode")
        q = qrcode.QRCode(border=1, box_size=1)
        q.add_data(text)
        q.make(fit=True)
        m = q.get_matrix()
        # Two rows per line of text, using half-block characters, so the code
        # stays square in a terminal where characters are twice as tall as wide.
        lines = []
        for y in range(0, len(m), 2):
            row = ""
            for x in range(len(m[y])):
                top = m[y][x]
                bottom = m[y + 1][x] if y + 1 < len(m) else False
                row += ("█" if top and bottom else "▀" if top
                        else "▄" if bottom else " ")
            lines.append(row)
        out = "\n".join(lines)
        saved = ""
        if save_to:
            p = Path(save_to)
            p.parent.mkdir(parents=True, exist_ok=True)
            q.make_image(fill_color="black", back_color="white").save(p)
            saved = f"\nsaved to {p}"
        return ToolResult(True, f"{out}\n\n{text[:120]}{saved}")

    # ---- 39 ------------------------------------------------------------
    @reg.tool("share_on_lan",
              "Serve a file or folder over this network so a phone or another computer can "
              "download it from a browser. Stays up until stopped.",
              _obj({"path": STR, "port": INT}, ["path"]), Tier.WRITE)
    async def share_on_lan(path: str, port: int = 8008) -> ToolResult:
        target = Path(path)
        if not target.exists():
            return ToolResult(False, f"no such file or folder: {target}")
        root = target if target.is_dir() else target.parent
        p = int(port)
        if p in _shares:
            return ToolResult(False, f"port {p} is already serving "
                                     f"{_shares[p]['root']}. Stop it first.")

        import functools
        import http.server
        from ..guard import denied

        # Sharing one file used to serve its whole folder: handing someone a
        # PDF from Documents handed them Documents. Only what was named goes
        # out now, and credential files never do.
        only = target.resolve() if target.is_file() else None

        class _Handler(http.server.SimpleHTTPRequestHandler):
            def send_head(self):
                want = Path(self.translate_path(self.path)).resolve()
                if (only is not None and want != only) or denied(cfg, want):
                    self.send_error(404)
                    return None
                return super().send_head()

            def log_message(self, *a):
                pass

        handler = functools.partial(_Handler, directory=str(root))
        try:
            httpd = http.server.ThreadingHTTPServer(("0.0.0.0", p), handler)
        except OSError as e:
            return ToolResult(False, f"could not listen on port {p}: {e}")
        t = threading.Thread(target=httpd.serve_forever, daemon=True,
                             name=f"share-{p}")
        t.start()
        _shares[p] = {"server": httpd, "root": str(root)}
        ip = _lan_ip()
        url = f"http://{ip}:{p}/"
        if target.is_file():
            url += urllib.parse.quote(target.name)
        return ToolResult(True,
                          f"serving {root} at {url}\n"
                          f"  open that on any device on this network.\n"
                          f"  Anyone on the network can read these files while "
                          f"it is up -- stop it with stop_lan_share when done.")

    # ---- 40 ------------------------------------------------------------
    @reg.tool("stop_lan_share",
              "Stop sharing files over the network.",
              _obj({"port": INT}), Tier.WRITE)
    def stop_lan_share(port: int = 0) -> ToolResult:
        if not _shares:
            return ToolResult(True, "nothing is being shared.")
        ports = [int(port)] if port else list(_shares)
        stopped = []
        for p in ports:
            info = _shares.pop(p, None)
            if info:
                try:
                    info["server"].shutdown()
                    info["server"].server_close()
                except Exception:
                    pass
                stopped.append(f"{p} ({info['root']})")
        if not stopped:
            return ToolResult(False, f"nothing was being served on port {port}.")
        return ToolResult(True, "stopped sharing: " + ", ".join(stopped))

    # ---- 41 ------------------------------------------------------------
    @reg.tool("list_lan_shares",
              "What is currently being served over the network from this machine.",
              _obj({}), Tier.SAFE)
    def list_lan_shares() -> ToolResult:
        if not _shares:
            return ToolResult(True, "nothing is being shared.")
        ip = _lan_ip()
        return ToolResult(True, "\n".join(
            f"  http://{ip}:{p}/  -> {info['root']}"
            for p, info in sorted(_shares.items())))

    # ---- 42 ------------------------------------------------------------
    @reg.tool("draft_email",
              "Open a new email with the recipient, subject and body already filled in, in "
              "whatever mail program this machine uses. It is not sent -- it opens for "
              "checking first.",
              _obj({"to": STR, "subject": STR, "body": STR}, ["to"]), Tier.INSTANT)
    def draft_email(to: str, subject: str = "", body: str = "") -> ToolResult:
        q = urllib.parse.urlencode({"subject": subject, "body": body},
                                   quote_via=urllib.parse.quote)
        url = f"mailto:{urllib.parse.quote(to)}?{q}"
        if len(url) > 1800:
            return ToolResult(False, "that body is too long to pass through a "
                                     "mailto link. Put it on the clipboard with "
                                     "set_clipboard and paste it instead.")
        try:
            os.startfile(url)
        except Exception as e:
            return ToolResult(False, f"could not open a mail window: {e}")
        return ToolResult(True, f"opened a draft to {to}"
                          + (f" about {subject!r}" if subject else "")
                          + ". Nothing has been sent.")

    # ---- 43 ------------------------------------------------------------
    @reg.tool("open_url",
              "Open a link in the owner's browser.",
              _obj({"url": STR, "search": STR}, []), Tier.INSTANT)
    def open_url(url: str = "", search: str = "") -> ToolResult:
        if search and not url:
            url = "https://duckduckgo.com/?q=" + urllib.parse.quote(search)
        if not url:
            return ToolResult(False, "give a url, or something to search for.")
        if not url.startswith(("http://", "https://", "mailto:")):
            url = "https://" + url
        try:
            from ...desktop import tier1_commands as t1
            if url.startswith("http") and t1.web_address(url):
                return ToolResult((r := t1.execute("open", {"target": url})).ok, r.text)
            os.startfile(url)
        except Exception as e:
            return ToolResult(False, f"could not open it: {e}")
        return ToolResult(True, f"opened {url}")

    # ---- 44 ------------------------------------------------------------
    @reg.tool("send_to_phone",
              "Copy a file to the phone over ADB, into its Downloads folder.",
              _obj({"path": STR, "serial": STR}, ["path"]), Tier.WRITE)
    async def send_to_phone(path: str, serial: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")

        async def sh(argv):
            try:
                proc = await asyncio.create_subprocess_exec(
                    *argv, stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.STDOUT)
                out, _ = await asyncio.wait_for(proc.communicate(), timeout=180)
                return proc.returncode or 0, (out or b"").decode("utf-8", "replace")
            except FileNotFoundError:
                return 127, "adb is not installed or not on PATH"
            except asyncio.TimeoutError:
                return 124, "adb timed out"

        code, devs = await sh(["adb", "devices"])
        if code == 127:
            return ToolResult(False, devs)
        attached = [l.split()[0] for l in devs.splitlines()[1:]
                    if l.strip() and l.split()[-1] == "device"]
        if not attached:
            return ToolResult(False, "no authorised phone is connected. "
                                     "Unlock it and accept the USB debugging "
                                     "prompt.")
        target = serial or attached[0]
        if serial and serial not in attached:
            return ToolResult(False, f"{serial} is not attached. "
                                     f"Connected: {', '.join(attached)}")
        dest = f"/sdcard/Download/{p.name}"
        argv = ["adb"] + (["-s", target] if target else []) + \
            ["push", str(p), dest]
        code, out = await sh(argv)
        if code != 0:
            return ToolResult(False, f"could not copy it: {out.strip()[:300]}")
        return ToolResult(True, f"{p.name} ({p.stat().st_size / 1024**2:.1f} MB) "
                                f"-> {target}:{dest}")
