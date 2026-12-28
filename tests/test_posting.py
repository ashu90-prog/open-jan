"""One Short in 24 hours, posts that were refused, a key for each show, YouTube's own API. Nothing here reaches the web.

    python tests/test_posting.py
"""
import asyncio, json, os, sys, tempfile, time
from datetime import datetime, timedelta
from pathlib import Path
from urllib.parse import parse_qs, urlparse
sys.path.insert(0, str(Path(__file__).parent))
from test_deep import BAD, check, make                                   # noqa: E402
import httpx                                                              # noqa: E402
import assistant.kernel.config as K                                       # noqa: E402
from assistant.scheduler.plan import Plan                                 # noqa: E402
from assistant.studio import youtube as yt                                # noqa: E402

REAL, H = httpx.AsyncClient, 3600
LIMIT = "This post would go over this channel's daily posting limit, so it wasn't published."


def fake(handler):
    httpx.AsyncClient = lambda **k: REAL(transport=httpx.MockTransport(handler), **{q: v for q, v in k.items() if q == "timeout"})


async def main():
    tmp = Path(tempfile.mkdtemp(prefix="post-")).resolve(); a = make(tmp); real_set = a.cfg.set; a.cfg.set = lambda k, v, persist=False: real_set(k, v)
    kept = {}; K.save_key = lambda _d, n, v: (kept.__setitem__(n, v), os.environ.__setitem__(n, v) if v else os.environ.pop(n, None))
    for n in list(os.environ):
        if n.startswith(("BUFFER_API", "YOUTUBE_LOGIN", "INSTAGRAM_TOKEN")): del os.environ[n]
    os.environ["BUFFER_API_KEY"] = "k" * 20
    p = Plan(a); a.plan = p; s = p.studio; told, phone = [], []
    async def tell(t, about): told.append(t)
    async def ring(t, film=""): phone.append(t)
    p._tell, p.phone = tell, ring; real = asyncio.sleep; asyncio.sleep = lambda x, *r: real(0)
    posts, status = [], {}
    def buf(req):
        if req.url.host == "uploads.buffer.com": return httpx.Response(201, json={"id": "as", "status": "ready"})
        d = json.loads(req.content)
        if "createPost" in d["query"]:
            posts.append(d["variables"]["i"]); return httpx.Response(200, json={"data": {"createPost": {"post": {"id": f"p{len(posts)}", "status": "x"}}}})
        i = d["variables"]["i"]; st = status.get(i, "sent"); return httpx.Response(200, json={"data": {"post": {"status": "error" if st == "limit" else st, "externalLink": "https://x.test/" + i, "error": {"message": LIMIT} if st == "limit" else None}}})
    fake(buf); c = s.d["channels"]["town"]
    c["accounts"] = {"youtube": {"id": "y1", "name": "Town", "org": "o"}, "instagram": {"id": "i1", "name": "@t", "org": "o"}}
    def story(name, n, **k):
        st = {"title": name, "parts": [{"title": name, "title_full": f"{name} {i + 1}", "id": f"town-{len(c['stories'])}{name}-0-{i}", "caption": "c", "tags": ["x"], "sentences": [], "state": "ready"} for i in range(n)], **k}
        for x in st["parts"]:
            f = tmp / x["id"] / "post"; f.mkdir(parents=True); (f / "short.mp4").write_bytes(b"x" * 99); x["folder"] = str(f.parent)
        c["stories"].append(st); return st

    print("24 hours, not a calendar day")
    acc, now = c["accounts"]["youtube"], time.time(); due = now + 5 * H
    for gap, want in ((17.5, 0), (24, due), (23.95, due), (30, due)):
        c["tube_at"] = {"y1": due - gap * H}; check(f"{gap} hours after the last one", s._free(c, acc, due) == want, s._free(c, acc, due) - due)
    c["tube_at"] = {"y1": due - 23.5 * H}; at = s._free(c, acc, due); check("a little too early: a little later", 1800 <= at - due <= 2100, at - due)
    s.seen["accounts"] = [{"id": "y9", "name": "Town", "service": "youtube"}]; s.d["channels"]["song"]["tube_at"] = {"y9": due - 3 * H}; c["tube_at"] = {}; check("one channel with two keys is one channel", s._free(c, acc, due) == 0); s.d["channels"]["song"]["tube_at"] = {}; s.seen["accounts"] = []

    print("refused when its time came, nobody looking")
    rain = story("Rain", 2); one, two = rain["parts"]; c["tube_at"] = {"y1": now - 18 * H}
    one.update(state="posted", posts={"youtube": {"acc": "y1", "state": "sent", "id": "a", "at": now - 18 * H}, "instagram": {"acc": "i1", "state": "sent", "id": "b", "at": now - 18 * H}}); rain["tube"] = True
    two.update(state="posted", posts={"instagram": {"acc": "i1", "state": "sent", "id": "d", "at": now - 17 * H}, "youtube": {"acc": "y1", "via": "buffer", "state": "scheduled", "id": "bad", "at": now - H}}); c["tube_at"]["y1"] = now - H; status["bad"] = "limit"
    await p.settle(); check("it is noticed and said", len(told) == 1 and "24 hours" in told[0] and phone == told, told); check("it does not count as a Short", c["tube_at"]["y1"] == now - 18 * H and "youtube" not in two["posts"], c["tube_at"])
    check("far too early: it waits for the next day", "again" not in two and "usual hour" in told[0]); await p.settle(); check("said once", len(told) == 1 and not posts)
    lunch = story("Lunch", 2); lunch["parts"][0].update(state="posted", posts={"instagram": {"acc": "i1", "state": "sent", "id": "e", "at": now}})
    tomorrow = now + 22 * H; n, owed = s.waits("town", datetime.fromtimestamp(tomorrow).date() + timedelta(days=5)); check("the next day the older one is owed", owed is two and lunch["tube"], owed)
    got = await s.publish(lunch["parts"][1]["id"], tomorrow); check("it takes the next slot, the new one goes to Instagram", two["posts"]["youtube"]["state"] == "scheduled" and two["posts"]["youtube"]["at"] == tomorrow and "youtube" not in lunch["parts"][1]["posts"] and [x["channelId"] for x in posts] == ["y1", "i1"], (got, posts))
    n, owed = s.waits("town", datetime.fromtimestamp(tomorrow).date() + timedelta(days=5)); check("then the story after it, from its beginning", owed is lunch["parts"][0], owed)

    print("just too early: tried again")
    two["again"] = time.time() - 1; y0 = two["posts"].pop("youtube"); k = len(posts); await p.settle(); check("a retry known to be too early is dropped", len(posts) == k and "again" not in two); two["posts"]["youtube"] = y0
    one["posts"]["youtube"]["at"] = now - 24 * H; y = two["posts"]["youtube"]; y.update(at=now - 200, before=now - 24 * H, id="bad"); c["tube_at"]["y1"] = now - 200; told.clear(); await p.settle(); check("again in a quarter of an hour", 800 < two.get("again", 0) - time.time() < 950 and "try it again at" in told[0], (two.get("again"), told))
    two["again"] = time.time() - 1; k = len(posts); await p.settle(); check("and it goes out by itself", len(posts) == k + 1 and two["posts"]["youtube"]["id"] == f"p{len(posts)}", two["posts"])
    two["posts"]["youtube"].update(at=now - 200); told.clear(); await p.settle(); check("that it is out is said too", told and "is out on Youtube" in told[0], told)

    print("only one network, and by chat")
    s.d["channels"]["town"]["stories"] = []; fox = story("Fox", 1); fox["parts"][0]["ahead"] = True; k = len(posts); r = await a.tools._tools["post_reel"].handler(to="instagram")
    x = fox["parts"][0]; check("the finished reel goes to Instagram only", r.ok and len(posts) == k + 1 and posts[-1]["channelId"] == "i1" and "youtube" not in x["posts"], (r.content, x["posts"]))
    r = await a.tools._tools["post_reel"].handler(to="instagram", film="fox"); check("not twice", r.ok and "already" in r.content and len(posts) == k + 1, r.content)
    r = await a.tools._tools["post_reel"].handler(to="youtube", film="zebra"); check("an unknown one is said", not r.ok and "Fox" in r.content); check("YouTube still gets it later", s.waits("town", datetime.now().date())[1] is x)
    check("it asks before it posts", a.tools._tools["post_reel"].tier.value == "exec")

    print("keys stay out of sight")
    os.environ["BUFFER_API_KEY"] = "Zq7" + "k" * 30; a.cfg.set("permissions.run_commands", True)
    r = await a.tools.call("run_command", {"command": "echo $env:BUFFER_API_KEY; echo end"}); check("a command does not get them", "end" in r.content and "Zq7" not in r.content, r.content)
    f = tmp / "note.txt"; f.write_text("the key is " + os.environ["BUFFER_API_KEY"]); r = await a.tools.call("run_command", {"command": f"Get-Content '{f}'"}); check("nor does an answer show them", "hidden" in r.content and "Zq7" not in r.content, r.content)

    print("a restart must not end the watching")
    due_ = datetime.now().replace(microsecond=0) - timedelta(hours=1); t = p.add("Daily", f"{due_:%H:%M}", "", days="daily", kind="shorts", channels=["town"]); t["since"] = t["created"] = 0; gone = []
    p._go = lambda t_, r_: gone.append(r_); mark = f"{due_:%Y-%m-%d %H:%M}"; run = {"due": mark, "began": 1, "ended": 0, "status": "broken off", "items": [{"wait": True, "open": False}], "tries": 9}; t["runs"] = [run]
    if due_.date() == datetime.now().date():
        await p.look(); check("a finished film that waits is watched after many restarts", gone == [run]); gone.clear(); run.update(status="broken off", tries=9, items=[{"open": True}]); await p.look(); check("a film that breaks off again and again is not", not gone)

    print("a key for each show")
    found = [{"id": "y2", "name": "Tiny", "service": "youtube", "org": "o2", "off": False, "box": "2"}, {"id": "i2", "name": "@other", "service": "instagram", "org": "o2", "off": False, "box": "2"}]
    said = s.own_key("explainer", "2", found); e = s.d["channels"]["explainer"]["accounts"]; check("the show uses it", e["youtube"]["box"] == "2" and "instagram" not in e and "Tiny" in said, (e, said))
    said = s.own_key("town", "3", [{"id": "y3", "name": "Town", "service": "youtube", "org": "o3", "off": False, "box": "3"}]); check("the same channel: honest about the limit", "24 hours stays" in said and c["accounts"]["instagram"]["id"] == "i1" and s.connected("town", "youtube") is None, said)

    print("YouTube's own API")
    ID, SEC = "12-ab.apps.googleusercontent.com", "GOCSPX-" + "s" * 20
    check("both values are found in what was pasted", yt.client(f"{ID} {SEC}") == (ID, SEC) == yt.client(json.dumps({"installed": {"client_id": ID, "client_secret": SEC}})))
    try: yt.client(ID); check("one is not enough", False)
    except ValueError as x_: check("one is not enough", "client secret" in str(x_))
    seen, answers = [], {"token": {"access_token": "t", "refresh_token": "r-lasting", "expires_in": 3600, "scope": yt.MAY}, "vis": "private"}
    def google(req):
        seen.append(req); u = str(req.url)
        if u.startswith(yt.TOKEN): return httpx.Response(200, json=answers["token"])
        if u.startswith(yt.UP) and req.method == "POST": return httpx.Response(200, headers={"location": yt.UP + "?upload_id=1"})
        if req.method == "PUT": return httpx.Response(200, json={"id": "vid1"})
        if "/channels" in u: return httpx.Response(200, json={"items": [{"id": "UC-one", "snippet": {"title": "Town"}}]})
        return httpx.Response(200, json={"items": [{"status": {"uploadStatus": "processed", "privacyStatus": answers["vis"]}, "statistics": {"viewCount": "12", "likeCount": "3"}}]})
    fake(google)
    async def yes(url):
        q = {k_: v[0] for k_, v in parse_qs(urlparse(url).query).items()}; yes.q = q; port = urlparse(q["redirect_uri"]).port
        async def knock(path):
            r_, w_ = await asyncio.open_connection("127.0.0.1", port); w_.write(f"GET {path} HTTP/1.1\r\nHost: x\r\n\r\n".encode()); await w_.drain(); out = await r_.read(); w_.close(); return out
        yes.wrong = await knock("/?code=evil&state=guess"); yes.right = await knock(f"/?code=good&state={q['state']}")
    asyncio.sleep = real; x = await s.tube_add(f"{ID} {SEC}", yes); asyncio.sleep = lambda q_, *r_: real(0)
    form = parse_qs(seen[0].content.decode()); check("a strange answer is not taken", b"not the answer" in yes.wrong and form["code"] == ["good"]); check("signed in with proof", yes.q["code_challenge_method"] == "S256" and len(form["code_verifier"][0]) >= 43 and yes.q["access_type"] == "offline")
    check("connected, the key only in the key file", x["name"] == "Town" and "r-lasting" in kept["YOUTUBE_LOGIN_1"] and "r-lasting" not in json.dumps(s.d), s.d.get("tubes"))
    c["accounts"]["youtube"] = {"id": "UC-one", "name": "Town", "via": "youtube", "box": "1"}; c["tube_at"] = {"UC-one": time.time() - 60}; hen = story("Hen", 1); hen["tube"] = True; fox["tube"] = False; when = time.time() + 7200; seen.clear(); c["accounts"]["instagram"] = None
    got = await s.publish(hen["parts"][0]["id"], when); body = json.loads(next(r_ for r_ in seen if r_.method == "POST" and "upload" in str(r_.url)).content)
    check("no 24 hour rule there, YouTube opens it at its time", got["posts"][0]["state"] == "scheduled" and body["status"]["privacyStatus"] == "private" and body["status"]["publishAt"].startswith(time.strftime("%Y-%m-%dT%H:%M", time.gmtime(when))), (got, body)); check("marked as made by a computer", body["status"]["containsSyntheticMedia"] is True)
    hen["parts"][0]["posts"]["youtube"]["at"] = time.time() - 200; await p.settle(); check("still closed: still waiting", hen["parts"][0]["posts"]["youtube"]["state"] == "scheduled"); answers["vis"] = "public"; await p.settle(); check("then it is out", hen["parts"][0]["posts"]["youtube"]["state"] == "sent")
    check("its numbers", await yt.Tube("1").numbers("vid1") == {"views": 12, "likes": 3})
    yt.Tube.short.clear(); fake(lambda r_: httpx.Response(400, json={"error": "invalid_grant"}))
    try: await yt.Tube("1").me(); check("an ended sign-in is said", False)
    except yt.Refused as x_: check("an ended sign-in is said", "connect this channel again" in str(x_))
    check("no API switched on is said in words", "not switched on" in yt.why(httpx.Response(403, json={"error": {"message": "x", "details": [{"reason": "SERVICE_DISABLED"}]}})))
    s.tube_off("UC-one"); check("disconnected", not s.d["tubes"] and c["accounts"]["youtube"] is None and kept["YOUTUBE_LOGIN_1"] == "")
    from assistant.ui import server as web
    srv = object.__new__(next(v for v in vars(web).values() if isinstance(v, type) and hasattr(v, "_schedule"))); srv.a, srv._tubing, srv._tube_job = a, "", None; s.seen["at"] = time.time()
    v = srv._schedule(); check("the page shows whose key a show has", v["channels"][1]["keys"] == ["2"] and v["tubes"] == [], v["channels"][1]["keys"])
    asyncio.sleep = real; httpx.AsyncClient = REAL; await p.stop(); await a.shutdown(); print("\nall passed" if not BAD else f"\n{len(BAD)} FAILED: {BAD}"); sys.stdout.flush(); os._exit(bool(BAD))

asyncio.run(main())
