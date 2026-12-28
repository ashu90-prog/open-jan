"""Phone to PC and back over the home Wi-Fi, with nothing to install on the
phone: it opens a page. Ideas from LocalSend, PairDrop, qrcp and Snapdrop.

The address holds a random word, so only someone who sees the code can use it;
it answers only on the home network and closes by itself."""
import html
import re
import secrets
import threading
import time
from pathlib import Path

from .core import TRIAL, Bad, cap, group, items
from .files import P, free, size
from .fixtures import made, room

group("phone and PC")
E = {"_tier": "exec"}
on = lambda: getattr(TRIAL, "on", False)
NOW = {}
CSS = "<meta name=viewport content='width=device-width'><style>body{font:18px system-ui;background:#16141b;color:#eee;margin:0;padding:24px;max-width:520px}h1{font-size:22px}input,textarea,button,a.b{display:block;box-sizing:border-box;width:100%;font:inherit;margin:12px 0;padding:14px;border-radius:12px;border:1px solid #444;background:#211e29;color:#eee;text-decoration:none}button{background:#c8553d;border:0;font-weight:600}progress{width:100%}</style>"


_ONE = threading.RLock()


def alone(fn):
    """Examples run side by side but there is only one link, so they take turns."""
    import functools

    @functools.wraps(fn)
    def go(*a, **k):
        if on():
            with _ONE:
                return fn(*a, **k)
        return fn(*a, **k)
    return go


def close():
    s = NOW.pop("server", None)
    if s:
        s.shutdown()
        s.server_close()
    return bool(s)


def serve(files=(), text="", folder=None, minutes=15):
    import http.server
    from urllib.parse import unquote

    from .pcwatch import lan
    close()
    k = secrets.token_urlsafe(9)
    NOW.update(got=[], key=k)
    fs = {str(i): Path(f) for i, f in enumerate(files)}

    class H(http.server.BaseHTTPRequestHandler):
        def say(self, b, t="text/html; charset=utf-8", c=200, **h):
            self.send_response(c)
            for a, v in {"Content-Type": t, "Content-Length": str(len(b)), "Cache-Control": "no-store", **h}.items():
                self.send_header(a, v)
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            p = self.path.split("?")[0].strip("/").split("/")
            if p[0] != k:
                return self.say(b"not here", c=404)
            if len(p) > 1 and p[1] in fs:
                from urllib.parse import quote
                f = fs[p[1]]
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(f.stat().st_size))
                self.send_header("Content-Disposition", f"attachment; filename*=UTF-8''{quote(f.name)}")
                self.end_headers()
                with open(f, "rb") as g:
                    while b := g.read(1 << 18):
                        self.wfile.write(b)
                NOW["got"].append(f"took {f.name}")
                return None
            h = CSS
            if fs:
                h += "<h1>From your PC</h1>" + "".join(f"<a class=b href='/{k}/{i}'>{html.escape(f.name)}<br><small>{size(f.stat().st_size)}</small></a>" for i, f in fs.items())
            if text:
                h += f"<h1>Text from your PC</h1><textarea rows=8 id=t readonly>{html.escape(text)}</textarea><button onclick=\"t.select();document.execCommand('copy');this.textContent='Copied'\">Copy</button>"
            if folder:
                h += f"""<h1>Send to your PC</h1><input type=file id=f multiple><textarea id=m rows=3 placeholder='or type or paste some text'></textarea><button onclick=go()>Send</button><progress id=p value=0 hidden></progress><p id=s></p>
<script>function put(n,b){{return new Promise((ok,no)=>{{let x=new XMLHttpRequest;x.open('PUT','/{k}/'+encodeURIComponent(n));x.upload.onprogress=e=>{{p.hidden=0;p.max=e.total;p.value=e.loaded}};x.onload=()=>x.status==200?ok():no();x.onerror=no;x.send(b)}})}}
async function go(){{let n=0;try{{for(const x of f.files){{s.textContent='Sending '+x.name;await put(x.name,x);n++}}if(m.value.trim()){{await put('note.txt',m.value);n++}}s.textContent=n?'Sent '+n:'Choose something first';m.value='';f.value='';p.hidden=1}}catch(e){{s.textContent='That did not arrive. Try again.'}}}}</script>"""
            return self.say(h.encode())

        def do_PUT(self):
            p = self.path.strip("/").split("/")
            if p[0] != k or not folder or len(p) != 2:
                return self.say(b"no", c=404)
            n = int(self.headers.get("Content-Length") or 0)
            if n > 8 << 30:
                return self.say(b"too big", c=413)
            q = free(folder / (re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", Path(unquote(p[1])).name).lstrip(".")[:120] or "file"))
            left = n
            with open(q, "wb") as f:
                while left:
                    b = self.rfile.read(min(left, 1 << 18))
                    if not b:
                        break
                    f.write(b)
                    left -= len(b)
            if left:
                q.unlink()
                return self.say(b"cut short", c=400)
            NOW["got"].append(f"{q.name}, {size(n)} -> {q}" if q.stem != "note" and not q.name.startswith("note") else "text: " + q.read_text(encoding="utf-8", errors="replace")[:500])
            return self.say(b"ok", "text/plain")

        def log_message(self, *a):
            pass
    ip = "127.0.0.1" if on() else lan()
    s = http.server.ThreadingHTTPServer((ip, 0), H)
    s.daemon_threads = True
    threading.Thread(target=s.serve_forever, daemon=True, name="phone-link").start()
    NOW["server"] = s
    t = threading.Timer(max(1, min(minutes, 60)) * 60, lambda: NOW.get("server") is s and close())
    t.daemon = True
    t.start()
    return f"http://{ip}:{s.server_port}/{k}"


def show(url):
    import qrcode
    q = room() / f"code{time.time_ns()}.png"
    qrcode.make(url, box_size=12, border=3).save(q)
    if not on():
        import os
        os.startfile(q)
    return f"scan the code that just opened, or type {url} on the phone (same Wi-Fi). It closes by itself"


@cap("Get photos, files or text from a phone: shows a code to scan, the phone picks files, and they land in Downloads\\From phone. No app or cable needed.", "note", folder=lambda: str(room() / "phone"), **E)
@alone
def phone_to_pc(folder: str = "", minutes: int = 15):
    d = Path(folder).expanduser() if folder else Path.home() / "Downloads" / "From phone"
    d.mkdir(parents=True, exist_ok=True)
    u = serve(folder=d, minutes=minutes)
    if on():
        import httpx
        r = httpx.put(u + "/note.txt", content=b"hi"), httpx.get(u), httpx.get(u.rsplit("/", 1)[0] + "/wrong")
        close()
        return f"note {[x.status_code for x in r]}" if [x.status_code for x in r] == [200, 200, 404] and (d / "note.txt").exists() else "failed"
    return show(u) + f"\nfiles go to {d}"


@cap("Send files from the PC to a phone: shows a code to scan and the phone downloads them.", "200", files=made("t.csv"), **E)
@alone
def pc_to_phone(files: str, minutes: int = 15):
    f = [P(x) for x in items(files)]
    u = serve(files=f, minutes=minutes)
    if on():
        import httpx
        r = httpx.get(u + "/0")
        close()
        return f"{r.status_code}" if r.content == f[0].read_bytes() else "failed"
    return show(u)


@cap("Put some text, a link or a password-free note on a phone's screen, ready to copy there.", "200", text="hello phone", **E)
@alone
def text_to_phone(text: str, minutes: int = 10):
    u = serve(text=text, minutes=minutes)
    if on():
        import httpx
        r = httpx.get(u)
        close()
        return f"{r.status_code}" if "hello phone" in r.text else "failed"
    return show(u)


@cap("What has arrived from or gone to the phone so far, or end the link with stop=true.", "")
def phone_link_status(stop: bool = False):
    if stop:
        return "the phone link is closed" if close() else "it was not open"
    return ("open" if "server" in NOW else "closed") + ("\n" + "\n".join(NOW.get("got", [])[-20:]) if NOW.get("got") else "; nothing yet")
