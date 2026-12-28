"""Song films and several Buffer keys. Nothing here reaches the web, and nothing is posted.

    python tests/test_songs.py
"""
import asyncio, json, os, sys, tempfile, time, wave
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from test_deep import BAD, check, make                                   # noqa: E402
import httpx                                                              # noqa: E402
import numpy as np                                                        # noqa: E402
from assistant.scheduler.plan import Plan                                  # noqa: E402
from assistant.studio import briefs, buffer as B, director, shorts, songs as S, writer      # noqa: E402
from assistant.ui import server as srv                                     # noqa: E402

REAL = httpx.AsyncClient


def fake(handler):
    """All web calls end here."""
    httpx.AsyncClient = lambda **k: REAL(transport=httpx.MockTransport(handler), **{q: v for q, v in k.items() if q == "timeout"})


def keep_off_disk(cfg):
    """The owner's settings file must not hear of this test."""
    real = cfg.set
    return lambda key, value, persist=False: real(key, value)


LINES = ["चाँद को मैंने बाल्टी में पकड़ा", "तारा बोला अरे ये क्या पंगा", "छत से उतरा गली में लाया", "सारा मोहल्ला देखने आया", "ओ चंदा रे मेरे घर रुक जा", "थोड़ी चाय पी थोड़ा सा झुक जा", "ओ चंदा रे रात अभी बाकी", "तू मेरा दोस्त मैं तेरा साथी",
         "अम्मा बोली इसको छोड़ के आ", "बिन चंदा के सूना है जहाँ", "सुबह हुई तो बाल्टी थी खाली", "पानी में हँसती थी तेरी लाली", "ओ चंदा रे मेरे घर रुक जा", "थोड़ी चाय पी थोड़ा सा झुक जा"]
SONG = {"title": "Moon in my bucket", "music": "cheerful Indian pop", "bpm": 104, "look": "a blocky lane at night", "people": [{"name": "Raju", "looks": "a red cap"}], "caption": "Chaand ghar laaoge?", "tags": ["hindi song", "#moon"],
        "lines": [{"part": "verse 1" if n < 4 else "chorus" if n < 8 else "outro", "sing": x, "see": "Raju runs through the blocky lane"} for n, x in enumerate(LINES)]}


def tone(f: Path, seconds: float, shift: float = 0.0, other: bool = False) -> Path:
    """Something with a loudness of its own, as a song has."""
    r, rnd = 8000, np.random.default_rng(5 if other else 1)
    beat = np.repeat(rnd.random(int(seconds * 4) + 9), r // 4)
    k = int(shift * r)
    x = np.concatenate([np.zeros(k), beat])[:int(seconds * r)] * np.sin(np.arange(int(seconds * r)) * .3) * .8
    with wave.open(str(f), "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(r)
        w.writeframes((x * 32000).astype("<i2").tobytes())
    return f


async def main():
    tmp = Path(tempfile.mkdtemp(prefix="songs-")).resolve()
    a = make(tmp); a.cfg.set("paths.jobs", str(tmp / "Jan")); a.cfg.set = keep_off_disk(a.cfg)
    a.plan = Plan(a); st = a.plan.studio
    print("what was sung")
    heard, t = [], 4.0
    for x in LINES:
        for w in x.split():
            if w not in ("में", "रे"): heard.append([w.replace("ँ", "ं"), round(t, 2), round(t + .4, 2)])
            t += .45
        t += .7
    sure, words = S.match(LINES, heard)
    check("every written word gets a time, in order", sure > .85 and len(words) == sum(len(x.split()) for x in LINES) and all(x["start"] < x["end"] for x in words) and all(x["end"] <= y["start"] + .001 for x, y in zip(words, words[1:])), sure)
    check("another song is noticed", S.match(LINES, [["hello", 1, 2], ["world", 2, 3]])[0] < .2 and S.match(LINES, [])[0] == 0)
    cut = [w for w in heard if w[1] < heard[-1][1] - 9]; _s, m_ = S.match(LINES, cut); check("lines nobody sang are left out", S.unsung(m_, cut[-1][2] + 1) and not S.unsung(words, 75), S.unsung(m_, cut[-1][2] + 1))
    check("lines end in a breath", [len(g) for g in S.group([["a", 0, 1], ["b", 1.1, 2], ["c", 3, 4]])] == [2, 1])
    b, e = S.window([[str(n), 40 + n * .5, 40 + n * .5 + .4] for n in range(200)], 200); check("of a long song the part that is sung", b >= 39 and 60 <= e - b <= S.HIGH, (b, e)); check("a short one stays whole", S.window([["a", 1, 2]], 58) == (0.0, 58))
    check("own song: all words stand in the picture", len(S.blocks(words, True)) == len(words) and S.blocks(words, True)[0]["rows"]); own = [{**w, "key": n % 5 == 0} for n, w in enumerate(words)]
    check("a song of others: only one word of each line", len(S.blocks(own, False)) == len(range(0, len(words), 5)))

    check("the wish is understood", S.wanted('song "The Nights" by Avicii, 45 seconds, the climax') == {"name": "The Nights", "by": "Avicii", "seconds": 45, "climax": True}, S.wanted('song "The Nights" by Avicii, 45 seconds, the climax'))
    check("said loosely too", S.wanted("make a video on the song The Nights by Avicii, 45s long") == {"name": "The Nights", "by": "Avicii", "seconds": 45}, S.wanted("make a video on the song The Nights by Avicii, 45s long"))
    check("no song named: none made up", all("name" not in S.wanted(x) for x in ("about the moon", "a song about a cat", "one song film, happy", "a song for my sister")), [S.wanted(x) for x in ("about the moon", "a song about a cat", "one song film, happy", "a song for my sister")])
    v_ = [[f"v{n}", 10 + n, 10.6 + n] for n in range(40)]; ch_ = [[f"c{n % 12}", 90 + n + (n // 6), 90.6 + n + (n // 6)] for n in range(36)]; pw_ = [.4] * 88 + [.95] * 50 + [.3] * 62
    b, e = S.climax([*v_, *ch_], 200, 45, pw_); check("the climax: loud, with the lines that come back, 45 s", 86 <= b <= 97 and 43 <= e - b <= 47, (b, e)); check("a short song stays whole", S.climax(v_, 45.5, 45, pw_) == (0.0, 45.5))
    h_ = Path(tempfile.mkdtemp(prefix="home-")); (h_ / "Downloads" / "x").mkdir(parents=True); (h_ / "Downloads" / "Late nights mix.mp3").write_bytes(b"1"); (h_ / "Downloads" / "x" / "Avicii - The Nights.m4a").write_bytes(b"2"); (h_ / "Downloads" / "Nights.txt").write_bytes(b"3")
    cfg_ = type("C", (), {"get": lambda self, k, d=None: str(h_ / "Documents" / "Jan") if k == "paths.jobs" else d})(); home_ = Path.home; Path.home = classmethod(lambda c: h_)
    f_ = S.seek(cfg_, {"name": "The Nights", "by": "Avicii"}); check("the named song is found on the PC and copied", f_ and f_.name == "Avicii - The Nights.m4a" and f_.parent.name == "Songs" and (h_ / "Downloads" / "x" / f_.name).is_file(), f_)
    try: await S.write(type("A", (), {"cfg": cfg_})(), {"stories": [], "used": []}, 'song "Levels" by Avicii'); check("not there: said so, no other song in its place", False)
    except RuntimeError as e_: check("not there: said so, no other song in its place", "Songs" in str(e_) and "Levels" in str(e_), e_)
    Path.home = home_

    print("Jan writes one")
    check("a good one passes", S.faults(SONG, []) == [], S.faults(SONG, []))
    check("Latin letters, too few lines and used titles do not", len(S.faults({**SONG, "lines": [{"sing": "chaand ko pakda", "see": "x"}]}, ["Moon in my bucket"])) >= 3)
    said = []
    async def say(_a, text, tokens=0): said.append(text); return json.dumps(SONG if len(said) > 1 else {**SONG, "lines": SONG["lines"][:3]}, ensure_ascii=False)
    keep, writer._say = writer._say, say; c = st.d["channels"]["song"]
    story = await S.write(a, c, "about the moon"); check("corrected once, then taken", len(said) == 2 and "14 to 16" in said[1] and story["song"]["mine"] and len(story["parts"][0]["sentences"]) == 14 and story["parts"][0]["tags"] == ["hindisong", "moon"], said[-1][-300:])
    ly = S.lyrics(story["parts"][0]["sentences"]); check("as the singer reads it", ly.startswith("[Verse 1]\nचाँद") and "\n[Chorus]\nओ" in ly)

    print("sung on a free computer")
    calls = []
    async def away(_a, song, file=None, minutes=0):
        calls.append(song); d = Path(tempfile.mkdtemp(prefix="sung-")); tone(d / "0.wav", 75); tone(d / "1.wav", 75, other=True)
        shorts.Studio._run(["ffmpeg", "-v", "error", "-y", "-i", str(d / "0.wav"), "-i", str(d / "1.wav"), "-map", "0:a", "-map", "1:a", "-c:a", "aac", str(d / "song.mp4")], 60)
        return d / "song.mp4", [{"take": 0, "words": [["la", 1, 2]], "seconds": 75}, {"take": 1, "words": heard, "seconds": 75}] if not file else [{"take": 0, "words": heard, "seconds": 75}]
    real, S.away = S.away, away; f = tmp / "film"; f.mkdir()
    await S.sing(a, story, story["parts"][0], f); w = json.loads((f / "voice" / "words.json").read_text("utf-8")); L = json.loads((f / "voice" / "letters.json").read_text("utf-8"))["words"]
    check("the best take, cut to where it is sung", w["song"] and 60 <= w["seconds"] <= 75 and abs(w["sentences"][0]["start"] - .6) < .1 and len(w["sentences"]) == 14 and len(L) == len(w["words"]) and calls[0]["lang"] == "hi", (w["seconds"], w["sentences"][0]))
    check("the film may have the song", S.same_sound(f / "voice" / "voice.wav", f / "voice" / "voice.wav") == ""); check("another sound is noticed", "missing" in S.same_sound(tone(tmp / "o.wav", w["seconds"], other=False), f / "voice" / "voice.wav"))
    late = tmp / "late.wav"; shorts.Studio._run(["ffmpeg", "-v", "error", "-y", "-i", str(f / "voice" / "voice.wav"), "-af", "adelay=300:all=1", str(late)], 60); check("a shifted one too", "late" in S.same_sound(late, f / "voice" / "voice.wav"), S.same_sound(late, f / "voice" / "voice.wav"))
    async def dumb(*x, **k): d = Path(tempfile.mkdtemp(prefix="sung-")); return d / "song.mp4", [{"take": 0, "words": [["la", 1, 2]], "seconds": 75}]
    S.away = dumb
    try: await S.sing(a, story, story["parts"][0], tmp / "film2"); check("mumbling is not used", False)
    except RuntimeError as x: check("mumbling is not used", "clearly" in str(x))
    S.away = real
    try: await S.away(a, {}); check("without a free computer it is said", False)
    except RuntimeError as x: check("without a free computer it is said", "Schedule page" in str(x))

    print("heard on this PC, no free computer")
    import numpy as np
    lines_ = [{"start": 0.0, "end": 3.0, "text": "One day my father told me"}, {"start": 4.0, "end": 6.0, "text": "run away now"}]
    w_ = S.timed_words(lines_, [["one", .5, .7], ["day", .8, 1.0], ["fader", 1.4, 1.6], ["told", 1.9, 2.1], ["me", 2.2, 2.4], ["run", 4.2, 4.4], ["now", 5.5, 5.8]])
    check("Whisper's words, the local model's times", [x[0] for x in w_] == "One day my father told me run away now".split() and w_[0][1] == .5 and w_[4][1] == 1.9 and w_[8][1] == 5.5 and 1.0 <= w_[2][1] < w_[3][1] < 1.9 and 4.4 <= w_[7][1] < 5.5, w_)
    w4_ = S.timed_words([{"start": 0, "end": 2, "text": "you go home"}, {"start": 2.2, "end": 5, "text": "and then we said that you stay"}], [["you", .2, .4], ["go", .7, .9], ["hum", 1.4, 1.8], ["and", 2.3, 2.5], ["you", 4.0, 4.2], ["stay", 4.4, 4.9]])
    check("no word is squeezed because the same one comes back later", min(y[1] - x[1] for x, y in zip(w4_, w4_[1:])) >= .15 and w4_[2][1] == 1.4 and w4_[8][1] == 4.0, w4_)
    check("in order, none on top of another", all(x[1] < x[2] and x[2] <= y[1] + 1e-6 for x, y in zip(w_, w_[1:]))); w2_ = S.timed_words(lines_, []); check("without the local model the lines give the times", len(w2_) == 9 and w2_[0][1] < .5 and 4 <= w2_[6][1] < 4.5, w2_)
    rw, rp, ra = S._whisper, S._parakeet, S.away; song_ = tone(tmp / "Quick.wav", 20); far_ = []
    async def far(*x, **k): far_.append(1); raise RuntimeError("the song could not be heard: all taken")
    S.away = far; S._whisper = lambda cfg, f: [{"start": k, "end": k + 1, "text": f"word{k} here"} for k in range(12)]; S._parakeet = lambda x: []
    got_ = await S.listen(a, song_); check("no cloud is asked when it is heard here", len(got_[0]) == 24 and abs(got_[1] - 20) < .1 and not far_, (len(got_[0]), got_[1]))
    def dead(*x): raise OSError("gone")
    S._whisper = dead; S._parakeet = lambda x: [[f"w{k}", k, k + .3] for k in range(14)]; check("without the gateway the PC hears alone", len((await S.listen(a, song_))[0]) == 14 and not far_)
    S._parakeet = dead
    try: await S.listen(a, song_); check("deaf everywhere: said why", False)
    except RuntimeError as x: check("deaf everywhere: said why", "Quick.wav" in str(x) and "all taken" in str(x) and far_, x)
    S._whisper, S._parakeet, S.away = rw, rp, ra
    from assistant.studio import motion as M
    rnd_ = np.random.default_rng(1); big = np.kron(rnd_.integers(40, 220, (40, 150)), np.ones((8, 8))).astype(np.float32)
    def ride(rests): return np.stack([big[20:20 + M.H, int(p):int(p) + M.W] for p in np.cumsum([0 if (n % 45) < 36 and rests else 7 if rests else 1 for n in range(300)])])
    pr_, M.pictures = M.pictures, lambda f: f; g_, h_ = M.look(ride(True)), M.look(ride(False))
    check("rest and rush are measured", 6 <= g_["rushes"] <= 7.5 and .6 < g_["calm"] < .85 and 1.2 < g_["top"] < 1.7, {k: v for k, v in g_.items() if k != "speeds"}); check("an even glide is not the example", "rushes only 0.0" in M.rhythm(ride(False)) and h_["rushes"] == 0, M.rhythm(ride(False)))
    M.look, lk_ = lambda f: {"seconds": 56, "calm": .53, "rushes": 7.1, "top": 1.78, "still": .11, "gap": 5.2}, M.look; check("the example itself passes", M.rhythm(None) == ""); M.look, M.pictures = lk_, pr_

    print("a song of the owner's")
    S.away = away; quick_, S.quick = S.quick, lambda cfg, f: {"words": heard, "seconds": 75}; d = S.folder(a.cfg); d.mkdir(parents=True, exist_ok=True); tone(d / "Tum Hi Ho.wav", 75)
    async def draw(_a, text, tokens=0): n = text.count("\n", text.index("wrong):"), text.index("Invent ONE")) - 1; return json.dumps({**SONG, "title": "The lamp that waited", "lines": [{"see": "a lamp grows", "word": "चाँद"}] * n}, ensure_ascii=False)
    writer._say = draw; mine = await S.write(a, c); s_ = mine["song"]; check("it goes first, and others own it", s_["mine"] is False and s_["name"] == "Tum Hi Ho" and all(0 <= x["key"] < len(x["words"]) for x in mine["parts"][0]["sentences"]), s_)
    await S.sing(a, mine, mine["parts"][0], tmp / "film3"); L = json.loads((tmp / "film3" / "voice" / "letters.json").read_text("utf-8"))["words"]; check("one word of each line in the picture", len(L) <= len(mine["parts"][0]["sentences"]), len(L))
    c["stories"].append(mine); check("not taken twice", S.waiting(a.cfg, c["stories"]) is None)
    part = mine["parts"][0]; part.update(id="song-1", folder=str(tmp / "film3"), state="ready"); c["accounts"]["instagram"] = {"id": "i9", "name": "@s", "org": "o"}
    fake(lambda q: (_ for _ in ()).throw(AssertionError("something was sent"))); got = await st.publish("song-1"); check("never posted with that sound, the owner is told how", got["posts"] == [] and "Instagram app" in got["note"] and "Tum Hi Ho" in got["note"], got)
    tone(d / "Lal Patang (mine).wav", 75); check("the owner's own may be posted", (await S.write(a, c))["song"]["mine"] is True); writer._say, S.away = keep, real

    print("the channel")
    check("only when it is asked for", st.daily() == ["town", "explainer"]); check("a weekly task", a.plan.add("Song film", "10 am", days="sun", kind="shorts", channels=["song"])["channels"] == ["song"])
    text = briefs.SONG_HEAD.format(plan="P", seconds=61.0, name="n", minutes=70, render=30, style=briefs.STYLES["song"], kit="", part=""); check("the builder is told", "word3d" in text and "letters.json" in text and "{" not in text)
    check("the director too", "{" not in director.PLAN.format(what="", seconds=60, shape=briefs.SONG_SHAPE, style=briefs.SONG_PLAN, lines="", look="", count="8", places=4, tech="", timing="").split("Reply with ONLY JSON")[0])

    c["stories"].clear(); plans, told_ = [], []; (S.folder(a.cfg) / "Lal Patang (mine).wav").unlink(); writer._say, S.away = say, away
    async def plan(cfg, folder, what, seconds, shape, style, lines, share, engine): plans.append((seconds, shape, style, lines, engine)); (folder / "PLAN.md").write_text("plan")
    async def maker(text, folder): told_.append(text); shorts.Studio._run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=270x480:r=60", "-i", str(folder / "voice" / "voice.wav"), "-shortest", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(folder / "Moon in my bucket.mp4")], 90); st._job = None
    async def see(sheet, story): told_.append(story); return ""
    kp, director.plan = director.plan, plan; st._maker, st._see = maker, see; pr, shorts.filmjoin.probe = shorts.filmjoin.probe, lambda f: {**pr(f), "width": 1080, "height": 1920}
    async def nothing(*x, **k): return ""
    fp, st._for_posting = st._for_posting, lambda film, out: (out.parent.mkdir(exist_ok=True), out.write_bytes(film.read_bytes())); lb, shorts.learn.look_back = shorts.learn.look_back, nothing
    c["accounts"]["instagram"] = None; got = await st.make("song", publish=False); part = c["stories"][0]["parts"][0]
    check("a song film from the first word to the finished reel", part["state"] == "ready" and Path(got["film"]).is_file() and plans[0][4] == "blender" and len(plans[0][3]) == 14 and "voice/letters.json" in told_[0] and "sung words stand" in told_[1], (got, part.get("state")))
    writer._say, S.away, director.plan, shorts.filmjoin.probe, st._for_posting, shorts.learn.look_back = keep, real, kp, pr, fp, lb

    print("several Buffer keys")
    asks, down = [], set()
    def web(q):
        key = q.headers["authorization"][-1]; asks.append(key)
        if key in down: return httpx.Response(429, json={})
        t = json.loads(q.content)["query"] if q.url.host == "api.buffer.com" else ""
        if q.url.host == "uploads.buffer.com": return httpx.Response(201, json={"id": "as", "status": "ready"})
        if "organizations" in t: return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "o" + key, "name": "O"}]}}})
        if "createPost" in t: return httpx.Response(200, json={"data": {"createPost": {"__typename": "PostActionSuccess", "post": {"id": "p" + key, "status": "sending"}}}})
        if "post(" in t: return httpx.Response(200, json={"data": {"post": {"id": "p" + key, "status": "sent", "externalLink": "https://x.test/" + key, "error": None}}})
        if key == "x": return httpx.Response(401, json={})
        return httpx.Response(200, json={"data": {"channels": [{"id": "i" + key, "name": "@" + key, "service": "instagram", "type": "x", "isDisconnected": False}]}}, headers={"RateLimit": f'"30d"; r={2000 if key == "a" else 900}; t=9'})
    for n in ("", "2", "3", "4", "5"): os.environ.pop(B.name(n), None)
    saved = {}
    import assistant.kernel.config as K
    def put(_d, name, value): saved[name] = value; os.environ.update({name: value}) if value else os.environ.pop(name, None)
    old, K.save_key = K.save_key, put; fake(web); s = srv.ControlServer.__new__(srv.ControlServer); s.a = a; s._posting = set()
    st.seen = {"at": 0, "accounts": [], "error": ""}; c["accounts"]["instagram"] = None
    await s._schedule_do("buffer", {"key": "key-a"}); await s._schedule_do("buffer", {"key": "key-b"}); check("the second is kept beside the first", B.boxes() == ["", "2"] and [x["name"] for x in st.seen["accounts"]] == ["@a", "@b"] and saved["BUFFER_API_KEY_2"] == "key-b", (B.boxes(), st.seen)); check("the smaller rest counts", B.Buffer.left == 900, B.Buffer.left)
    for key, why in (("key-b", "already"), ("other-b", "already")):
        try: await s._schedule_do("buffer", {"key": key}); check("the same account twice", False)
        except ValueError as x: check("the same account twice", why in str(x), x)
    try: await s._schedule_do("buffer", {"key": "bad-x"}); check("a wrong key is not kept", False)
    except B.Refused: check("a wrong key is not kept", B.boxes() == ["", "2"])
    await s._schedule_do("account", {"channel": "explainer", "service": "instagram", "account": "ib"}) if a.plan.studio.d["channels"]["explainer"]["stories"] == [] else None; acc = st.d["channels"]["explainer"]["accounts"]["instagram"]; check("a channel remembers whose account it is", acc["box"] == "2" and acc["org"] == "ob", acc)
    fd = tmp / "out" / "post"; fd.mkdir(parents=True); (fd / "short.mp4").write_bytes(b"x" * 999); st.d["channels"]["explainer"]["stories"].append({"title": "T", "parts": [{"id": "e1", "folder": str(tmp / "out"), "state": "ready", "caption": "c", "tags": [], "title_full": "T", "sentences": []}]})
    nap, asyncio.sleep = asyncio.sleep, lambda x, *r: nap(0); asks.clear(); got = await st.publish("e1"); asyncio.sleep = nap; check("posted and followed with the right key", set(asks) == {"b"} and got["posts"][0]["state"] == "sent" and got["posts"][0]["link"].endswith("/b"), (asks, got))
    down.add("a"); got = await st.accounts(); check("one that is silent keeps its accounts and is named", [x["name"] for x in st.seen["accounts"]] == ["@a", "@b"] and "account 1" in st.seen["error"] and not acc["off"], st.seen); down.clear()
    view = await asyncio.to_thread(s._schedule); check("the page knows both", view["boxes"] == ["", "2"] and view["more_boxes"] and view["buffer"])
    await s._schedule_do("buffer", {"key": "", "box": ""}); check("disconnecting one leaves the other", B.boxes() == ["2"] and [x["name"] for x in st.seen["accounts"]] == ["@b"]); check("a new one takes the free place", (await s._schedule_do("buffer", {"key": "key-c"})) and B.boxes() == ["", "2"])
    K.save_key = old

    print("a window that hangs")
    import threading
    from assistant.gui.app import DesktopApp
    from assistant.kernel.events import EventType
    d_, free, came = DesktopApp.__new__(DesktopApp), threading.Event(), threading.Event(); d_.bar = None; d_.tray = type("T", (), {"notify": lambda *x: None})(); d_.show_main = lambda: (came.set(), free.wait(5))
    t0 = time.time(); d_._on_event(type("E", (), {"type": EventType.APPROVAL_REQUEST, "data": {"text": "x"}})()); check("does not hold up Jan when an approval is asked", time.time() - t0 < 1 and came.wait(2)); free.set()
    print("\n" + (f"{len(BAD)} FAILED: {BAD}" if BAD else "all passed")); return bool(BAD)


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
