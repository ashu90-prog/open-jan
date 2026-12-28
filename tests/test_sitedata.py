"""Data off a website, against a small website on this PC. The model is a stand-in. `a` or `b` runs one half."""
import ast, asyncio, http.server, json, os, pathlib, subprocess, sys, tempfile, threading, time, types, urllib.parse
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from assistant.desktop import sitedata as sd
from assistant.tools.builtin import browser as br, sitepack as sp

bad = 0
def ok(name, good, why=""):
    global bad
    if not good:
        bad += 1; print("  FAIL", name, "::", str(why)[:500])

LONG = "<p>" + "Words about the things on this page. " * 40 + "</p>"
THINGS = [{"id": n, "name": f"Lamp {n}", "price": {"value": n * 100, "currency": "INR"}, "tags": ["new", "led"], "token": "HUSH", "url": f"/p{n}"} for n in range(1, 96)]
EXTRA, HITS = [], []
def app(js): return f"<title>Shop</title><h1>Shop</h1>{LONG}<div id=a></div><script>const show = x => document.getElementById('a').insertAdjacentHTML('beforeend', x.map(i => '<div>' + i.name + '</div>').join(''));{js}</script>"
PAGES = {
    "/api": app("fetch('/i18n').then(r=>r.json());fetch('/things?page=1&size=20&api_key=SECRETKEY').then(r=>r.json()).then(d=>show(d.data.items))"),
    "/open": app("fetch('/things?page=1&size=20').then(r=>r.json()).then(d=>show(d.data.items))"),
    "/post": app("fetch('/find',{method:'POST',headers:{'content-type':'application/json','x-shop':'1'},body:JSON.stringify({query:'lamps',paging:{offset:0,limit:20}})}).then(r=>r.json()).then(d=>show(d.hits))"),
    "/scroll": app("let c='a',busy=0;const go=()=>{if(busy||!c)return;busy=1;fetch('/cursor?after='+c).then(r=>r.json()).then(d=>{show(d.rows);c=d.next;busy=0})};go();addEventListener('scroll',go)") + "<div style='height:3000px'></div>",
    "/next": f"<title>Next</title>{LONG}<script id=__NEXT_DATA__ type='application/json'>{json.dumps({'props': {'pageProps': {'jobs': [{'role': f'Cook {n}', 'city': 'Delhi', 'pay': n} for n in range(9)]}}})}</script>",
    "/table": f"<title>Table</title>{LONG}<table><caption>Teams</caption><thead><tr><th>Team<th>Points</tr></thead><tbody>" + "".join(f"<tr><td><a href='/t{n}'>Team {n}</a><td>{n}" for n in range(1, 12)) + "</tbody></table>",
    "/check": "<title>Just a moment...</title><p>Checking your browser</p>",
    "/login": "<title>Hello</title><p>Sign in to go on</p><form><input name=u><input type=password name=p><button>Go</button></form>",
    "/limit": app("fetch('/few?page=1').then(r=>r.json()).then(d=>show(d.items))"),
    "/search": app("") + "<form onsubmit=\"event.preventDefault();fetch('/things?page=1&size=20&q='+this.q.value).then(r=>r.json()).then(d=>show(d.data.items))\"><input name=q placeholder='Search the shop'></form>",
    "/bare": f"<title>Nothing</title>{LONG}",
}
for n in (1, 2, 3):
    PAGES[f"/books{n}"] = f"<title>Books</title>{LONG}<ol>" + "".join(f"<li class='col'><article class=book><img src='/{n}{i}.png'><h3><a href='/b{n}{i}' title='The whole title of book {n}{i}'>The whole...</a></h3><p class=price>₹{n}{i}</p><p class='stock'>In stock</p></article></li>" for i in range(5)) + "</ol>" + (f"<a class=x href='/books{n + 1}'>Next</a>" if n < 3 else "")

class Site(http.server.BaseHTTPRequestHandler):
    def say(self, x, code=200, kind="application/json"):
        self.send_response(code); self.send_header("Content-Type", kind); self.end_headers(); self.wfile.write((x if isinstance(x, str) else json.dumps(x)).encode())
    def do_GET(self):
        u = urllib.parse.urlsplit(self.path); q = dict(urllib.parse.parse_qsl(u.query)); HITS.append(self.path)
        if u.path in PAGES: return self.say(PAGES[u.path], kind="text/html; charset=utf-8")
        if u.path == "/things":
            p, z = int(q["page"]), int(q["size"]); return self.say({"data": {"items": (EXTRA + THINGS)[(p - 1) * z:p * z], "total": 95}})
        if u.path == "/cursor":
            i = ord(q["after"]) - 97; return self.say({"rows": THINGS[i * 10:i * 10 + 10], "next": chr(98 + i) if i < 3 else ""})
        if u.path == "/few": return self.say({"items": THINGS[:10]}) if q["page"] == "1" else self.say({}, 429)
        if u.path == "/i18n": return self.say({"translations": [{"name": f"price word {n}", "price": "price"} for n in range(300)]})
        self.say("", 403 if u.path == "/no" else 404, "text/html")
    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["content-length"])))["paging"]
        self.say({"hits": THINGS[b["offset"]:b["offset"] + b["limit"]]} if self.headers.get("x-shop") else {}, 200)
    def log_message(self, *a): pass

class Reg:
    def __init__(s): s.t, s.tier = {}, {}
    def tool(s, name, about, spec, tier):
        def d(f): s.t[name] = f; s.tier[name] = tier.value; return f
        return d

ASKED = []
async def think(cfg, text):
    """Takes the list whose fields hold what is wanted, as a model would."""
    ASKED.append(text); want = text.split("THEY WANT: ")[1].split("\n")[0]
    if "helicopters" in want: return {"pick": 0}
    if "nonsense" in want: return {"pick": 99, "fields": "x"}
    first = text.split("\n1. ")[1].split("\n")[1]; keys = [k.split(" = ")[0].strip() for k in first.split(" | ")]
    return {"pick": 1, "fields": {k.split(".")[0].title(): k for k in keys if k not in ("id",)}}

def plain():
    ok("keys leave the address", sd.bare("https://me:pw@a.com/x?page=2&token=abc&api_key=9&q=lamp#z") == "https://a.com/x?page=2&q=lamp", sd.bare("https://me:pw@a.com/x?page=2&token=abc&api_key=9&q=lamp#z"))
    ok("things inside things", sd.flat({"a": {"b": 1}, "t": ["x", "y"], "o": [{"name": "N"}], "z": None, "csrfToken": "q"}) == {"a.b": 1, "t": "x, y", "o": "N"}, sd.flat({"a": {"b": 1}, "t": ["x", "y"], "o": [{"name": "N"}], "z": None, "csrfToken": "q"}))
    ok("even lists become rows", sd.at({"h": {"time": [1, 2], "temp": [5, 6]}}, ["h"]) == [{"time": 1, "temp": 5}, {"time": 2, "temp": 6}])
    ok("things by name", len(sd.at({"c": {k: {"v": 1} for k in "abcdef"}}, ["c"])) == 6)
    ok("one thing", sd.lists({"a": 1, "b": 2})[0][1] == [{"a": 1, "b": 2}]); ok("no things", not sd.lists([1, 2]) and not sd.lists({}) and not sd.lists("x"))
    ok("the next page", sd.turn("https://a/x?page=1&q=b", "", 2, 20) == ("https://a/x?page=3&q=b", "")); ok("the next rows", sd.turn("https://a/x?offset=0", "", 2, 20)[0].endswith("offset=40"))
    ok("in what is sent", json.loads(sd.turn("https://a/x", '{"v":{"page":1}}', 1, 9)[1]) == {"v": {"page": 2}}); ok("nothing counts pages", sd.turn("https://a/x?q=1", "", 1, 9) is None and sd.turn("https://a/x", "no json", 1, 9) is None)
    c = sd.as_csv([{"a": "=1+1", "b": "-5.2"}, {"a": "@x", "b": "-cmd"}, {"a": "नमस्ते, you", "b": None}]); ok("no formulas in Excel", "'=1+1,-5.2" in c and "'@x,'-cmd" in c and '"नमस्ते, you",' in c, c)

async def main():
    plain()
    tmp = pathlib.Path(tempfile.mkdtemp()); reg = Reg()
    cfg = {"paths.logs": str(tmp / "logs"), "paths.site_data": str(tmp / "data")}
    sp.register_site(reg, types.SimpleNamespace(cfg=cfg)); sp.think = think
    ok("saving asks first", reg.tier == {"site_data": "write", "site_data_again": "write", "site_data_saved": "safe"}, reg.tier)
    x = await reg.t["site_data"](want="x", url="http://127.0.0.1:8790/"); ok("this PC is out of reach", not x.ok and "home network" in x.content, x.content)
    x = await reg.t["site_data"](want="x"); ok("no address", not x.ok and "address" in x.content)
    real, br.private_host, br._LOCAL = br.private_host, lambda h: False, ()

    async def want(about, words, good=True, tool="site_data", n=None, **a):
        if "url" in a: a["url"] = U + a["url"]
        r = await reg.t[tool](**a); words = [words] if isinstance(words, str) else words
        rows = json.loads(pathlib.Path(r.data["file"]).with_suffix(".json").read_text("utf-8")) if r.ok and "file" in r.data else []
        ok(about, r.ok is good and all(w in r.content for w in words) and (n is None or len(rows) == n), f"{r.ok} {len(rows)} {r.content}"); return rows

    async def calls():
        rows = await want("the site's own call, all its pages", ["95 rows", "the call the site itself makes", "site_data_again"], n=95, want="lamps: name, price", url="api", name="Lamps")
        ok("the right fields", rows and rows[0] == {"Name": "Lamp 1", "Price": 100, "Tags": "new, led", "Url": "/p1"} or rows and rows[0].get("Price") in (100, "INR") and "Token" not in rows[0], rows[:1])
        kept = "".join(p.read_text("utf-8", "replace") for p in (tmp / "data" / "Lamps").iterdir()); ok("no keys are kept", "SECRETKEY" not in kept and "HUSH" not in kept and not (tmp / "data" / "Lamps" / "fetch.py").exists())
        ok("and none are shown to the model", not any("SECRETKEY" in t or "HUSH" in t for t in ASKED))
        n = len(ASKED); await want("again: nothing new", ["Nothing changed"], tool="site_data_again", n=95, name="lamps")
        EXTRA.append({"id": 0, "name": "Brand new lamp", "price": {"value": 5, "currency": "INR"}, "url": "/new"}); await want("again: one new", ["1 new or changed", "Brand new lamp"], tool="site_data_again", n=96, name="Lamps"); EXTRA.clear()
        ok("no thinking needed for that", not [t for t in ASKED[n:] if "/api" in t.split("PAGE: ")[1].split("\n")[0]], len(ASKED) - n)
    async def script():
        await want("only so many", ["30 rows", "fetch.py"], n=30, want="name, price", url="open", rows=30, name="Few"); f = tmp / "data" / "Few" / "fetch.py"
        ast.parse(f.read_text("utf-8")); r = await asyncio.to_thread(subprocess.run, [sys.executable, "-I", str(f)], capture_output=True, text=True, encoding="utf-8", timeout=30, env={**os.environ, "PYTHONIOENCODING": "utf-8"})
        got = json.loads(r.stdout or "[]"); ok("the small program works by itself", len(got) == 20 and got[0]["Name"] == "Lamp 1" and got[0]["Price"] in (100, "INR"), r.stderr or got[:1])
    async def rest1():
        await want("a call that sends its question", "95 rows", n=95, want="name", url="post"); await want("more comes while scrolling", "40 rows", n=40, want="name", url="scroll")
    async def rest2():
        await want("written into the page", ["9 rows", "written into the page", "Cook 3"], n=9, want="jobs: role, city, pay", url="next")
        r = await want("a table", ["11 rows", "a table on the page"], n=11, want="teams and points", url="table"); ok("its names and link", r and r[0]["Team"] == "Team 1" and r[0]["Points"] == "1" and r[0]["Link"].endswith("/t1"), r[:1])
        r = await want("things on the page, over three pages", ["15 rows", "listed on the page"], n=15, want="books: title, price", url="books1"); ok("whole titles", r and r[0]["Title"] == "The whole title of book 10" and r[0]["Price"] == "₹10", r[:1])
    async def rest3():
        n = len(HITS); await want("the site says stop", ["10 rows", "said stop"], n=10, want="name", url="limit"); ok("and it is asked no more", sum("/few" in h for h in HITS[n:]) == 2, [h for h in HITS[n:] if "/few" in h])
        await want("its own search box", "95 rows", n=95, want="name", url="search", search="lamp"); ok("the words were typed", any("q=lamp" in h for h in HITS))
        await want("no search box", "no search box", False, want="name", url="table", search="lamp")
    async def rest4():
        await want("a check", "does not let programs", False, want="name", url="check"); await want("refused", "does not let programs", False, want="name", url="no"); await want("no such page", "404", False, want="name", url="gone")
    async def rest5():
        await want("a sign-in", ["sign-in", "HAR"], False, want="name", url="login"); await want("no data there", "no lists", False, want="name", url="bare")
        await want("not what is wanted", "does not hold that", False, want="helicopters", url="table"); await want("a confused model", "11 rows", n=11, want="nonsense", url="table", name="odd")
    async def rest6():
        h = tmp / "x.har"; h.write_text(json.dumps({"log": {"entries": [{"request": {"url": "https://a.example/orders?token=HUSH2", "headers": [{"name": "cookie", "value": "HUSH3"}]}, "response": {"content": {"mimeType": "application/json", "text": json.dumps({"orders": THINGS[:7]})}}}]}}), "utf-8")
        await want("the owner's own recording", "7 rows", n=7, want="name", har=str(h), name="mine"); kept = "".join(p.read_text("utf-8", "replace") for p in (tmp / "data" / "mine").iterdir()); ok("nothing private from it", "HUSH" not in kept, kept[-300:])
        await want("not again without a recording", "recording", False, tool="site_data_again", name="mine"); await want("an unknown name", "nothing is saved", False, tool="site_data_again", name="zzz")
    half = (sys.argv + [""])[1]
    if half != "b":
        await asyncio.gather(calls(), script(), rest1(), rest6())
        x = reg.t["site_data_saved"](); ok("the list of what is saved", "Lamps" in x.content and "mine" in x.content, x.content)
    if half != "a": await asyncio.gather(rest2(), rest3(), rest4(), rest5())
    br.private_host = real

from assistant.brain.meaning import meaning
for q in ("get all the prices from www.flipkart.com for laptops", "scrape this website for me", "get data off any website", "iss site ka data excel mein chahiye"): ok(f"found by its words: {q}", "site_data" in meaning(q)[1], meaning(q)[1][:6])
for q in ("remind me to call mom at 5", "how do i back up my data", "open myntra"): ok(f"not for: {q}", "site_data" not in meaning(q)[1])
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site); threading.Thread(target=srv.serve_forever, daemon=True).start(); U = f"http://127.0.0.1:{srv.server_port}/"
t = time.time(); asyncio.run(main())
print(f"{time.time() - t:.0f}s", "all checks passed" if not bad else f"{bad} FAILED"); sys.stdout.flush(); os._exit(bool(bad))
