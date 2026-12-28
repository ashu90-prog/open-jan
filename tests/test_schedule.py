"""Scheduled tasks, the daily shorts, posting and Telegram. Nothing here reaches the web, and nothing is posted.

    python tests/test_schedule.py
"""
import asyncio, json, os, sys, tempfile, time
from datetime import datetime, timedelta
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from test_deep import BAD, check, make                                   # noqa: E402
import types as types_
import httpx                                                              # noqa: E402
from assistant.kernel.bus import FROM                                     # noqa: E402
from assistant.scheduler.plan import Plan, clock, days_of, next_time, when_words      # noqa: E402

REAL = httpx.AsyncClient


def fake(handler):
    """All web calls end here."""
    httpx.AsyncClient = lambda **k: REAL(transport=httpx.MockTransport(handler), **{q: v for q, v in k.items() if q == "timeout"})


async def until(ok, seconds=5):
    end = time.time() + seconds
    while time.time() < end and not ok():
        await asyncio.sleep(.02)
    return ok()


async def main():
    tmp = Path(tempfile.mkdtemp(prefix="plan-")).resolve()
    a = make(tmp); a.cfg.set("paths.jobs", str(tmp / "Jan")); a.cfg.set = keep_off_disk(a.cfg)
    print("times")
    check("clock words", [clock(x) for x in ("2 pm", "14:00", "5.30pm", "12 am", "12pm")] == ["14:00", "14:00", "17:30", "00:00", "12:00"])
    for bad in ("25:00", "13 pm", "soon"):
        try: clock(bad); check(f"{bad} is refused", False)
        except ValueError: pass
    check("days", days_of("weekdays") == [0, 1, 2, 3, 4] and days_of("mon wed") == [0, 2] and days_of("daily") == [])
    now = [datetime(2026, 12, 26, 13, 30)]                                 # a Saturday
    p = a.plan = Plan(a, lambda: now[0]); told, phone = [], []

    async def tell(text, about): told.append(text)
    async def send(text, film=""): phone.append(text)
    async def work(text, images=None): await asyncio.sleep(.05); return "did: " + text.split("\n")[0]
    a.duo._tell, p.phone, a._model_turn = tell, send, work
    t = p.add("News", "2 pm", "tell me the news", days="daily"); t["created"] = now[0].timestamp()
    check("in words", when_words(t) == "every day at 2 pm" and next_time(t, now[0]) == datetime(2026, 12, 26, 14))
    await p.look(); check("not before its time", not t["runs"] and not p.view()[0]["soon"])
    now[0] = datetime(2026, 12, 26, 13, 41); await p.look(); check("starting soon from 20 minutes before", p.view()[0]["soon"] and not t["runs"])
    now[0] = datetime(2026, 12, 26, 14, 0, 4); await p.look(); await until(lambda: not p.running)
    check("it ran and told", t["runs"][-1]["status"] == "done" and told == ["did: tell me the news"], (t["runs"], told))
    await p.look(); check("once a day only", len(t["runs"]) == 1 and not p.running)
    now[0] += timedelta(days=1, hours=2); await p.look(); await until(lambda: not p.running)
    check("missed while the PC was off: made up for", len(t["runs"]) == 2 and t["runs"][-1]["late"] == 120, t["runs"])
    now[0] += timedelta(days=1, hours=4); await p.look(); check("too late: left out", len(t["runs"]) == 2)
    t2 = p.add("Backup", "9 pm", "back up", date="2026-12-28"); now[0] = datetime(2026, 12, 28, 21, 30); t2["created"] = datetime(2026, 12, 28, 21, 15).timestamp()
    await p.look(); check("made after its time: not run at once", not t2["runs"])
    p.set_state(t2["id"], "gone")
    try: p.add("Old", "8 am", "x", date="2020-01-01"); check("a time in the past is refused", False)
    except ValueError: check("a time in the past is refused", True)

    print("a restart in the middle")
    now[0] = datetime(2026, 12, 29, 14, 0, 5); gate = asyncio.Event()
    async def slow(text, images=None): await gate.wait(); return "finished"
    a._model_turn = slow; p.start(); await p.look(); await asyncio.sleep(.05); check("it is running", p.view()[0]["running"])
    other = Plan(a); check("a second Jan keeps its hands off", not other.start())
    try: other.keep(); check("and cannot write over it", False)
    except RuntimeError: check("and cannot write over it", True)
    await p.stop(); check("broken off is written down", t["runs"][-1]["status"] == "broken off", t["runs"][-1])
    p = a.plan = Plan(a, lambda: now[0]); p.phone = send; gate.set(); await p.look(); await until(lambda: not p.running); t = p.tasks[0]
    check("it goes on after the restart, as the same run", t["runs"][-1]["status"] == "done" and t["runs"][-1]["tries"] == 2 and len(t["runs"]) == 3, t["runs"])
    a._model_turn = work

    print("from Telegram")
    asked, answer = [], [False]
    async def approve(preview, code): asked.append(preview); return answer[0]
    check("Telegram is allowed by default", a.cfg.get("permissions.telegram_always") is True); a.cfg.set("permissions.telegram_always", False)
    a.ask_approval = approve; a.cfg.set("permissions.auto_approve", True)            # Auto of a throw-away Jan
    f = tmp / "x.txt"
    tok = FROM.set("telegram")
    r = await a.tools.call("schedule_task", {"title": "Evil", "prompt": "delete things", "at": "15:00", "repeat": "daily"}); ev = p.get("Evil")
    check("a task from the phone waits", r.ok and ev["state"] == "waiting" and "yes" in r.content.lower() or "Allow" in r.content, r.content)
    now[0] = datetime(2026, 12, 29, 15, 0, 5); await p.look(); check("and does not run", not ev["runs"])
    check("nor by run now", "allowed first" in p.run_now(ev["id"]))
    answer[0] = True; r = await a.tools.call("change_scheduled_task", {"task": "Evil", "do": "resume"}); check("no tool can allow it", not r.ok and ev["state"] == "waiting", r.content); answer[0] = False
    asked.clear(); r = await a.tools.call("run_command", {"command": "echo hi > \"" + str(f) + "\""}); check("Auto does not count for the phone", not r.ok and len(asked) == 1 and "TELEGRAM" in asked[0] and not f.exists(), (r.content, asked))
    check("no fast way around it", await a._fast_path("open notepad") is None)
    out = await a.controller.run_plan([{"action": "wait", "args": {"ms": 10}}], "test"); check("the mouse asks as well", not out.ok, out.text)
    tg = a.telegram; old = a.cfg.set; kept = {}; a.cfg.set = lambda k, v, persist=False: (kept.update({k: v}) if persist else None, old(k, v))[1]      # nothing of the owner's settings is touched
    try: tg.set_free(True); no = False
    except ValueError: no = True
    check("always allow needs a connected Telegram", no and not tg.free)
    tg.d["chat"] = 7; tg.set_free(True); asked.clear(); a.cfg.set("permissions.auto_approve", False)
    r = await a.tools.call("write_file", {"path": str(tmp / "tg.txt"), "content": "x"}); r2 = await a.tools.call("run_command", {"command": "echo hi"}); check("always allow for Telegram: nothing is asked", r2.ok and not asked and tg.view()["free"], (r.content, r2.content, asked))
    r = await a.tools.call("schedule_task", {"title": "Phone news", "prompt": "news", "at": "15:30", "repeat": "daily"}); check("... and its tasks are on at once", r.ok and p.get("Phone news")["state"] == "on" and ev["state"] == "waiting", r.content); p.set_state(p.get("Phone news")["id"], "gone")
    FROM.reset(tok); await a.tools.call("run_command", {"command": "echo hi"}); check("the laptop still asks", len(asked) == 1, asked); tok = FROM.set("telegram")
    tg.new_code(); check("a new pairing keeps what the owner chose", tg.free); tg.set_free(False); check("switched off, it stays off", not tg.free and kept.get("permissions.telegram_always") is False and (tg.new_code(), not tg.free)[1]); asked.clear(); r = await a.tools.call("run_command", {"command": "echo hi"}); check("then it asks again", not r.ok and len(asked) == 1); a.cfg.set = old; a.cfg.set("permissions.auto_approve", True); tg.d.clear()
    FROM.reset(tok); asked.clear()
    r = await a.tools.call("schedule_task", {"title": "Mine", "prompt": "x", "at": "18:00", "repeat": "weekdays"}); check("from the laptop it is on", r.ok and p.get("Mine")["state"] == "on" and not asked, r.content)
    r = await a.tools.call("schedule_task", {"title": "Mine", "prompt": "x", "at": "18:00", "repeat": "daily"}); check("not twice", not r.ok)
    r = await a.tools.call("schedule_task", {"title": "Q", "prompt": "x", "at": "18:00", "repeat": "sometimes"}); check("unclear is asked back", not r.ok, r.content)
    r = await a.tools.call("change_scheduled_task", {"task": "Mine", "do": "change", "at": "7 pm"}); check("changed", r.ok and p.get("Mine")["at"] == "19:00")
    now[0] += timedelta(minutes=5); p.set_state(ev["id"], "on"); await p.look(); check("allowed after its time: the next day", not ev["runs"] and next_time(ev, now[0]).day == 30)
    a.cfg.set("permissions.auto_approve", False)

    print("the Telegram bridge")
    import os
    os.environ["JAN_TELEGRAM_BOT"] = "123456:" + "a" * 35
    sent, box, tg, pics, docs_, sent_in = [], asyncio.Queue(), a.telegram, [], [], {}
    web_ = {}
    def tele(req):
        if req.method == "GET" and str(req.url) in web_: return httpx.Response(200, headers={"content-type": web_[str(req.url)][0]}, content=web_[str(req.url)][1])
        what, d = req.url.path.rsplit("/", 1)[-1], json.loads(req.content or b"{}") if req.headers.get("content-type") == "application/json" else {}
        if what == "getMe": return httpx.Response(200, json={"ok": True, "result": {"username": "jan_bot"}})
        if what == "getUpdates":
            got = [box.get_nowait()] if not box.empty() else []
            return httpx.Response(200, json={"ok": True, "result": got})
        if what == "sendPhoto": pics.append(req.content)
        if what in ("sendDocument", "sendVideo", "sendAudio"): docs_.append((what, req.content))
        if what == "getFile": return httpx.Response(200, json={"ok": True, "result": {"file_path": d["file_id"]}})
        if "/file/bot" in req.url.path: return httpx.Response(200, content=sent_in[what])
        if what == "sendMessage": sent.append((d["chat_id"], d["text"]))
        return httpx.Response(200, json={"ok": True, "result": {}})
    fake(tele); n = [0]
    def write(chat, text): n[0] += 1; box.put_nowait({"update_id": n[0], "message": {"chat": {"id": chat, "type": "private", "first_name": "Bo"}, "text": text, "date": time.time()}})
    heard = []
    async def ask(text, images=None): heard.append((text, FROM.get())); return "answer to " + text
    a.ask = ask; call = tg._call
    async def slowly(*x, **k): await asyncio.sleep(.01); return await call(*x, **k)
    tg._call = slowly; tg.start(); code = tg.d["code"]
    write(66, "hello"); write(66, "000000"); await until(lambda: box.empty()); await asyncio.sleep(.1)
    check("strangers get nothing", not sent and not heard)
    write(7, code); await until(lambda: sent); check("the code connects one chat", tg.d["chat"] == 7 and "Connected" in sent[0][1], sent)
    write(66, "what is on my calendar"); write(7, "hi"); await until(lambda: len(sent) > 1); await asyncio.sleep(.1)
    check("only that one is answered", heard == [("hi", "telegram")] and sent[1] == (7, "answer to hi") and all(c == 7 for c, _ in sent), (heard, sent))
    write(7, "/schedule"); await until(lambda: len(sent) > 2); check("/schedule lists the tasks", "Mine" in sent[-1][1], sent[-1])
    (tmp / "secret.png").write_bytes(b"x"); await tg.send(f"look ![x]({tmp / 'secret.png'})"); check("a file from elsewhere is not sent, and that is said", sent[-2][1] == "look" and sent[-1][1].startswith("Not sent here: secret.png") and not pics, sent[-2:])
    from assistant.telegram import SHOT
    from assistant.desktop import monitors as mon_, screen as scr_
    from PIL import Image
    for x_, of_ in (("send me a screenshot", None), ("screenshot", None), ("Take a screenshot and send it to me", None), ("ss bhejo", None), ("screenshot of spotify", "spotify"), ("take a screenshot of my screen 2", "screen 2"), ("show me my screen", None), ("jan, please send a photo of my laptop", None), ("send me a screenshot over telegram", None)):
        m_ = SHOT.match(x_); check(f"a picture: {x_}", m_ and (m_["of"] or m_["of2"]) == of_, m_ and m_.groupdict())
    for x_ in ("open spotify and send me a screenshot", "how do i take a screenshot", "delete all screenshots", "find my last screenshot", "every day at 5 pm send me a screenshot"): check(f"more than a picture: {x_}", not SHOT.match(x_))
    keep_ = mon_.monitors, mon_.find_window, scr_._grab_raw; two = [types_.SimpleNamespace(region=(0, 0, 90, 50)), types_.SimpleNamespace(region=(90, 0, 90, 50))]; col = [(200, 10, 10)]
    mon_.monitors, mon_.find_window, scr_._grab_raw = lambda: two, lambda q: None, lambda r: (Image.new("RGB", (90, 50), col[0]), (0, 0)); k_ = len(heard); m0 = len(sent)
    write(7, "send me a screenshot"); await until(lambda: len(pics) > 1); check("each screen comes as a picture, no model asked", len(pics) == 2 and b"JFIF" in pics[0] and len(heard) == k_ and len(sent) == m0, (len(pics), sent[m0:]))
    write(7, "/screen 2"); write(66, "/screen"); await until(lambda: len(pics) > 2); await asyncio.sleep(.1); check("strangers get no picture", len(pics) == 3)
    write(7, "screenshot of paint"); await until(lambda: len(sent) > m0); check("no such window: said so", "no open window" in sent[-1][1] and len(pics) == 3, sent[-1])
    col[0] = (0, 0, 0); write(7, "/screen"); await until(lambda: len(sent) > m0 + 1); check("locked: said so instead of a black picture", "locked" in sent[-1][1] and len(pics) == 3, sent[-1]); col[0] = (9, 200, 9)
    tok = FROM.set("telegram"); r = await a.tools.call("save_screenshot", {}); FROM.reset(tok); check("in the middle of a job it goes to the phone too", r.ok and len(pics) == 5, r.content)
    real_ = scr_.capture, scr_.save_png; scr_.capture, scr_.save_png = lambda **k: types_.SimpleNamespace(width=9, height=5), lambda shot, out: None
    tok = FROM.set("telegram"); r = await a.tools.call("save_screenshot", {"path": str(Path.home() / "Pictures" / "jan-test-now.png")}); FROM.reset(tok); check("with a path of the model's own it still goes to the phone", r.ok and len(pics) == 7 and "sent" in r.content, (len(pics), r.content))
    r = await a.tools.call("save_screenshot", {"path": str(Path.home() / "Pictures" / "jan-test-pc.png")}); check("asked on the laptop: only the file", r.ok and len(pics) == 7 and "sent" not in r.content, r.content); scr_.capture, scr_.save_png = real_
    mon_.monitors, mon_.find_window, scr_._grab_raw = keep_
    # -- files both ways, voice notes, photos, stop
    import io as io_, wave as wave_
    def bring(chat, **m): n[0] += 1; box.put_nowait({"update_id": n[0], "message": {"chat": {"id": chat, "type": "private", "first_name": "Bo"}, "date": time.time(), **m}})
    home_, jobs_ = Path.home, a.cfg.get("paths.jobs"); fakehome = Path(__import__("tempfile").mkdtemp(prefix="home-")); (fakehome / "Documents").mkdir(parents=True); (fakehome / "Downloads").mkdir(); Path.home = classmethod(lambda c: fakehome); a.cfg.set("paths.jobs", str(fakehome / "Documents" / "Jan"))
    for f_ in ("physics notes ch 4.pdf", "my passwords.txt", "secrets.env", "tool.exe"): (fakehome / "Documents" / f_).write_bytes(b"data of " + f_.encode())
    ok_, said_ = await tg.give("physics notes"); check("a file by words goes to the phone", ok_ and docs_[-1][0] == "sendDocument" and b"data of physics" in docs_[-1][1], said_); k_ = len(docs_)
    for bad_ in ("my passwords.txt", "secrets.env", "tool.exe"):
        ok_, said_ = await tg.give(str(fakehome / "Documents" / bad_)); check(f"never sent: {bad_}", not ok_ and len(docs_) == k_, said_)
    ok_, said_ = await tg.give("passwords"); check("not found by words either", not ok_ and len(docs_) == k_, said_)
    ok_, said_ = await tg.give(str(tmp / "secret.png")); check("not from other folders", not ok_, said_)
    ok_, said_ = await tg.give("the file"); check("no name: asks which", not ok_ and "Which" in said_, said_)
    # from the web: a file by its link, a video as a link that plays in the chat, free pictures
    import socket as sock_
    from assistant.desktop import tube as tube_
    from assistant.tools.builtin import showpack as show_
    gai_, find_, free_ = sock_.getaddrinfo, tube_.find, show_.free_pictures
    sock_.getaddrinfo = lambda h, *x, **k: [(2, 1, 6, "", ("127.0.0.1" if h in ("localhost", "inside.test") else "93.184.216.34", 443))]
    web_.update({"https://pics.test/a/cat.jpg": ("image/jpeg", b"JPGDATA"), "https://pics.test/page": ("text/html", b"<html>"), "https://pics.test/clip.mp4": ("video/mp4", b"MP4DATA")}); k_ = len(pics)
    ok_, said_ = await tg.fetch("https://pics.test/a/cat.jpg"); check("a picture by its link", ok_ and len(pics) == k_ + 1 and b"JPGDATA" in pics[-1] and (fakehome / "Documents" / "Jan" / "From web" / "cat.jpg").is_file(), said_)
    ok_, said_ = await tg.fetch("https://pics.test/clip.mp4"); check("a video by its link", ok_ and docs_[-1][0] == "sendVideo", said_)
    ok_, said_ = await tg.fetch("https://pics.test/page"); check("a page is no file: said", not ok_ and "page" in said_, said_)
    ok_, said_ = await tg.fetch("https://inside.test/x.jpg"); check("nothing from inside the home network", not ok_ and "public" in said_, said_)
    m0 = len(sent); ok_, said_ = await tg.fetch("https://youtu.be/abcdefghijk"); check("YouTube stays a link", ok_ and sent[-1][1] == "https://youtu.be/abcdefghijk", said_)
    tube_.find = lambda q: [tube_.Video("abcdefghijk", "Avicii - The Nights", "Avicii", "3:11")]
    ok_, said_ = await tg.fetch("the nights official video", "video"); check("a video by words comes as a link that plays", ok_ and "watch?v=abcdefghijk" in sent[-1][1], said_)
    spot_ = tmp / "state" / "media"; spot_.mkdir(parents=True, exist_ok=True); (spot_ / "taj.jpg").write_bytes(b"TAJ")
    async def free(q, n, folder): asked_free.append(q); return [spot_ / "taj.jpg"], ["Taj Mahal, by A"]
    asked_free = []; show_.free_pictures = free; a.cfg.set("permissions.auto_approve", True); r = await a.tools.call("send_to_telegram", {"what": "photo of the Taj Mahal", "where": "web", "kind": "photo"}); check("a free picture by words", b"TAJ" in pics[-1] and asked_free == ["the Taj Mahal"], (r.content, asked_free)); a.cfg.set("permissions.auto_approve", False)
    sock_.getaddrinfo, tube_.find, show_.free_pictures = gai_, find_, free_
    asked_ = []; plain_ = a.ask
    async def ask2(text, images=None): asked_.append((text, images)); return "fine"
    a.ask = ask2; b_ = io_.BytesIO(); Image.new("RGB", (40, 30), (9, 9, 200)).save(b_, "JPEG"); sent_in["p.jpg"] = b_.getvalue()
    bring(7, photo=[{"file_id": "small"}, {"file_id": "p.jpg"}], caption="solve this"); await until(lambda: asked_); check("a photo is looked at", asked_[0][0].startswith("solve this") and asked_[0][1] and len(asked_[0][1]) == 1, asked_)
    sent_in["n.pdf"] = b"%PDF x"; bring(7, document={"file_id": "n.pdf", "file_name": "..\\..\\evil name.pdf"}, caption="summarise it"); await until(lambda: len(asked_) > 1); f_ = fakehome / "Documents" / "Jan" / "From phone"
    check("a file is saved in its folder and handed on", "[files given with this message:" in asked_[1][0] and [x.name for x in f_.glob("*.pdf")] == ["evil name.pdf"] and not list(tmp.glob("*evil*")), (asked_[1], list(f_.iterdir())))
    m0 = len(sent); bring(7, document={"file_id": "n.pdf", "file_name": "b.pdf"}); await until(lambda: any("Tell me what" in t for _c, t in sent[m0:])); check("a file without words: asks what to do", "Tell me what to do" in sent[-1][1], sent[-1])
    write(7, "summarise it"); await until(lambda: len(asked_) > 2); check("the next message is about that file", "b.pdf" in asked_[2][0], asked_[2])
    bring(66, document={"file_id": "n.pdf", "file_name": "stranger.pdf"}); await until(lambda: box.empty()); await asyncio.sleep(.1); check("a stranger's file is not even fetched", not (f_ / "stranger.pdf").exists())
    w_ = io_.BytesIO(); wv_ = wave_.open(w_, "wb"); wv_.setnchannels(2); wv_.setsampwidth(2); wv_.setframerate(48000); wv_.writeframes(b"\x01\x00" * 96000); wv_.close(); sent_in["v.oga"] = w_.getvalue(); got_ = []
    a_voice = a._voice; a._voice = types_.SimpleNamespace(_get_cloud=lambda: types_.SimpleNamespace(transcribe=lambda pcm: got_.append(len(pcm)) or "what is on my calendar"), _get_stt=None)
    bring(7, voice={"file_id": "v.oga"}); await until(lambda: len(asked_) > 3); check("a voice note is an order", asked_[3][0] == "what is on my calendar" and abs(got_[0] - 32000) < 800 and any("I heard: what is on" in t for _c, t in sent), (asked_[3], got_))
    k_ = len(asked_); bring(7, voice={"file_id": "v.oga"}, forward_origin={"type": "user"}); await until(lambda: any("It says: " in t for _c, t in sent)); await asyncio.sleep(.1); check("somebody else's voice note is written out, not obeyed", len(asked_) == k_); a._voice = a_voice
    halt_, held_ = [], asyncio.Event(); stop_ = a.stop_turn
    async def ask3(text, images=None): await held_.wait(); return "too late"
    a.ask, a.stop_turn = ask3, lambda: halt_.append(1) or held_.set() or True; bz_ = a.busy; a.busy = True
    from assistant.telegram import STOP
    tg._todo.put_nowait("x"); tg._todo.put_nowait("y"); write(7, "stop it now"); await until(lambda: halt_); check("stop works at once, in the middle of work", await until(lambda: any(t == "Stopped." for _c, t in sent[-3:])) is not False and any(t == "Stopped." for _c, t in sent[-3:]), sent[-3:]); a.busy = bz_; a.ask, a.stop_turn = plain_, stop_
    check("stop words", all(STOP.match(x) for x in ("stop", "/stop", "Stop it now", "jan stop", "ruko")) and not any(STOP.match(x) for x in ("stop the music at 5", "how do i stop a job", "stop research and open brave")))
    Path.home = home_; a.cfg.set("paths.jobs", jobs_); __import__("shutil").rmtree(fakehome, ignore_errors=True)
    await tg.stop(); check("no key in what is shown", "aaaa" not in json.dumps(tg.view()))
    tg.new_code(); [await tg._take({"chat": {"id": 5, "type": "private"}, "text": str(i)}) for i in range(5)]; await tg._take({"chat": {"id": 5, "type": "private"}, "text": tg.d["code"]}); check("guessing the code is stopped", not tg.d["chat"])

    print("the script decides the length")
    from assistant.studio import writer
    ask0, asked0 = writer._say, []
    def tale(n): return json.dumps({"title": f"The lantern that counted {n}", "look": "x", "people": [], "parts": [{"title": "One", "sentences": [{"say": "In this town, nobody owns a clock at all.", "see": "a square"}] + [{"say": "\"Hop home now!\" the baker told his shoes.", "see": "a street"}] * n, "caption": "Would you?", "tags": ["town"]}] * pieces[0]})
    size, pieces = [27], [2]
    ear = []
    async def says(a_, text, tokens=0):
        if text.startswith("You are twelve"): ear.append(text); return json.dumps({"retell": "a baker", "clear": 9, "fun": 5, "lost": [{"line": "Hop", "why": "who?"}], "better": "a joke"}) if len(ear) == 1 else json.dumps({"clear": 9, "fun": 9, "lost": []})
        asked0.append(text); return tale(size[0])
    writer._say = says
    try:
        got = []
        for size in ([27], [33]): got.append(sum(len(x["say"].split()) for x in (await writer.write(None, "town", 0, 180, []))["parts"][0]["sentences"]))
        check("a part lasts a minute or more", got == [225, 273], got); check("the writer is told to decide", "at least one minute: 203 to 280 spoken words" in asked0[0] and "{" not in asked0[0].split("HOW LONG")[1].split("Write something NEW")[0], asked0[0][:900])
        one = json.loads(tale(27)); one["parts"] = one["parts"][:1]
        check("a town story has parts", "parts, it must have 2" in str(writer.check(one, "town", 198, 285, [], 2)) and not writer.check(json.loads(tale(27)), "town", 198, 285, [], 2)); check("less than a minute is refused", "198 to 285" in str(writer.check(json.loads(tale(12)), "town", 198, 285, [], 2)))
        first = list(asked0); asked0.clear(); size = [16]; await writer.write(None, "town", 50, 180, []); check("a length the owner names still counts", "HOW LONG" not in asked0[0] and "122 to 167 spoken words" in asked0[0], asked0[0][600:1400])
        check("a first-time listener hears it, and what bored them goes back", len(ear) >= 2 and any("fun 5 of 10" in x and "a joke" in x and "who?" in x for x in asked0 + first), len(ear))
        hard = json.loads(tale(27)); hard["parts"] = json.loads(json.dumps(hard["parts"])); [x.update(say="Photosynthesis transforms atmospheric components into carbohydrates, therefore everything everywhere flourishes magnificently throughout springtime.") for x in hard["parts"][1]["sentences"][3:9]]
        said_ = str(writer.check(hard, "town", 100, 400, [], 2)); check("hard words are refused", "too many long words" in said_ and "photosynthesis" in said_, said_)
        mute = json.loads(tale(27)); [x.update(say=x["say"].replace('"', "")) for q in mute["parts"] for x in q["sentences"]]; check("somebody has to say something", "nobody says anything" in str(writer.check(mute, "town", 198, 285, [], 2)))
        async def bored(a_, text, tokens=0): return json.dumps({"clear": 3, "fun": 3, "lost": [], "better": "more"}) if text.startswith("You are twelve") else tale(27)
        writer._say = bored; check("a hard-to-please listener does not stop the day's reel", bool((await writer.write(None, "town", 0, 180, []))["parts"]))
    finally: writer._say = ask0
    from assistant.studio.shorts import CHANNELS as CH, Studio as St
    from assistant.studio.voice import LIVELY
    from assistant.kernel.config import ROOT as HOME_
    check("both channels have a lively narrator that is there", all(c_["voice"] in LIVELY for k_, c_ in CH.items() if k_ != "song") and all((HOME_ / "models/kokoro-v1/voices" / f"{v[0]}.bin").is_file() for v in LIVELY.values()))
    def after(voice):
        st_ = St.__new__(St); f_ = tmp / "state-voice"; f_.mkdir(exist_ok=True); (f_ / "state").mkdir(exist_ok=True); (f_ / "state" / "studio.json").write_text(json.dumps({"channels": {"town": {"voice": voice, "speed": 1.14, "wpm": 180}}}))
        import types; st_.__init__(types.SimpleNamespace(cfg=types.SimpleNamespace(get=lambda k, d=None: str(f_ / "logs") if k == "paths.logs" else d))); return st_.d["channels"]["town"]
    check("the old narrator gives way, one the owner chose stays", after("michael")["voice"] == CH["town"]["voice"] and after("michael")["wpm"] == CH["town"]["wpm"] and after("emma")["voice"] == "emma")
    print("a day of shorts")
    p.phone = send; s, stage = p.studio, []
    story = lambda title, parts: {"title": title, "look": "", "people": "", "parts": [{"sentences": [{"say": "In this town, nobody sleeps.", "show": "x"}], "caption": "c", "tags": ["a"]} for _ in range(parts)]}
    from assistant.studio import writer
    n_parts = {"town": 3, "explainer": 1}; w0 = writer.write
    async def wr(a_, style, *x): stage.append("write " + style); return story(f"{style} {len(stage)}", n_parts[style])
    writer.write = wr
    def voice(c, part, folder): (folder / "voice").mkdir(exist_ok=True); (folder / "voice" / "words.json").write_text('{"seconds": 40}')
    s._voice = voice
    async def film(key, c, story_, part, got, folder, seconds):
        s._stage("film"); stage.append(f"film {key} {got['n']}/{got['of']}"); await asyncio.sleep(.02); (folder / "post").mkdir(exist_ok=True); f = folder / "post" / "short.mp4"; f.write_bytes(b"v" * 100); s._stage("check"); return f
    s._film = film
    async def planned(*x): (x[4] / "PLAN.md").write_text("x")
    s._plan = planned; p.tick = .01
    now[0] = datetime(2026, 12, 30, 13, 45); d = p.add("Daily shorts", "14:00", kind="shorts", days="daily", channels=["town", "explainer"]); d["created"] = now[0].timestamp()
    v = next(x for x in p.view() if x["id"] == d["id"]); check("before it starts: two films with their times", v["soon"] and [x["state"] for x in v["steps"]] == ["waiting"] * 2 and v["steps"][1]["starts"] > v["steps"][0]["starts"], v)
    now[0] = datetime(2026, 12, 30, 14, 0, 3); phone.clear(); await p.look(); await until(lambda: d["id"] not in p.running)
    check("town first, then the explainer", [x for x in stage if x.startswith("film")] == ["film town 1/3", "film explainer 1/1"], stage)
    check("without accounts it is kept, not posted", [i["note"][:5] for i in d["runs"][-1]["items"]] == ["ready"] * 2 and any("ready" in x for x in phone), (d["runs"][-1], phone))
    now[0] += timedelta(days=1); await p.look(); await until(lambda: d["id"] not in p.running); check("the next part the next day", "film town 2/3" in stage and stage.count("write town") == 1, stage)
    d["per_day"] = 2; now[0] += timedelta(days=1); stage.clear(); await p.look(); await until(lambda: d["id"] not in p.running); check("two a day: last part, then a new story", [x for x in stage if "film town" in x] == ["film town 3/3", "film town 1/3"], stage)
    async def broken(*x): s._stage("film"); raise RuntimeError("no luck")
    s._film = broken; now[0] += timedelta(days=1); d["per_day"] = 1; await p.look(); await until(lambda: d["id"] not in p.running); check("a failed film is said, the other is still tried", d["runs"][-1]["status"] == "failed" and len(d["runs"][-1]["items"]) == 2 and any("did not work out" in x for x in phone))

    print("asked for once, and where a film is")
    from assistant.studio import where as WH
    tried = []; p.rest = .01
    async def bad_once(*x): s._stage("film"); tried.append(1); raise RuntimeError("all computers were taken")
    s._film = bad_once; phone.clear(); one = p.add("The Nights film", f"{now[0] + timedelta(minutes=2):%H:%M}", kind="shorts", date=f"{now[0]:%Y-%m-%d}", channels=["town"]); one["created"] = now[0].timestamp() - 5; p.run_now(one["id"]); await until(lambda: one["id"] not in p.running and one["runs"] and one["runs"][-1]["ended"], 8)
    v = next(v for v in p.view() if v["id"] == one["id"]); check("a film asked for once is tried twice by itself", len(tried) == 2 and len(one["runs"][-1]["items"]) == 1, (tried, one["runs"][-1]))
    check("then it is said that there is no film, not 'done'", v["failed"] and all(x["percent"] == 0 and x["state"] == "failed" for x in v["steps"]) and "DID NOT WORK" in p.text() and any("no finished film" in x and "next time" not in x for x in phone), (v, phone))
    check("where is it: it did not work, and the last finished one", (h := WH.heard(p, "where is the video?")) and "The Nights film" in h and "did not work" in h, h); check("by its name too", "has no film" in WH.find(p, "the nights"), WH.find(p, "the nights"))
    tried.clear(); real_film = film
    async def second(*x): tried.append(1); return await real_film(*x) if len(tried) > 1 else await bad_once()
    s._film = second; p.run_now(one["id"]); await until(lambda: one["id"] not in p.running and one["runs"][-1]["ended"], 8); check("the second try can work", one["runs"][-1]["status"] == "done" and not one["runs"][-1]["items"][0].get("failed"), one["runs"][-1])
    made_ = WH.films(p); h = WH.heard(p, "give me the address of the video") if made_ else ""; check("the address is the whole path", made_ and made_[-1]["file"] in h and Path(made_[-1]["file"]).is_file(), h)
    check("other questions are not taken", not any(WH.heard(p, x) for x in ("open the video", "download this video", "where is the youtube video", "play the film", "how do i make a video", "where is my phone", "make a video about the address of the queen", "where is the video of my birthday party")))
    p.delete(one["id"]) if hasattr(p, "delete") else p.tasks.remove(one)

    print("posting")
    os.environ["BUFFER_API_KEY"] = "k" * 20; posts, up, mode = [], [], ["sent"]
    def buf(req):
        if req.url.host == "uploads.buffer.com": up.append(1); return httpx.Response(201, json={"id": "as1", "status": "ready"})
        q = json.loads(req.content)["query"]
        if "createPost" in q:
            posts.append(json.loads(req.content)["variables"])
            if mode[0] == "lost": raise httpx.ReadTimeout("x")
            return httpx.Response(200, json={"data": {"createPost": {"__typename": "PostActionSuccess", "post": {"id": f"p{len(posts)}", "status": "sending"}}}})
        return httpx.Response(200, json={"data": {"post": {"id": "p1", "status": "sent", "externalLink": "https://x.test/1", "error": None}}})
    fake(buf); real = asyncio.sleep; asyncio.sleep = lambda x, *r: real(0)
    c = s.d["channels"]["town"]; c["accounts"].update(instagram={"id": "i1", "name": "@town", "org": "o"}, youtube={"id": "y1", "name": "Town", "org": "o"})
    from assistant.studio.buffer import Buffer
    there, asks = [{"id": "i1", "name": "@town-new", "service": "instagram", "type": "x", "isDisconnected": False}], []
    def list_(req):
        q = json.loads(req.content)["query"]; asks.append(q)
        if "organizations" in q: return httpx.Response(200, json={"data": {"account": {"organizations": [{"id": "o", "name": "O"}]}}})
        return httpx.Response(200, json={"data": {"channels": there}}, headers={"RateLimit": '"15m"; r=98; t=897, "24h"; r=500; t=9, "30d"; r=2900; t=99'})
    fake(list_); s.live(); await s._asking; v = s.live()
    check("what Buffer has shows up by itself", [x["name"] for x in v["accounts"]] == ["@town-new"] and Buffer.left == 2900, v); check("renamed and removed accounts are noticed", c["accounts"]["instagram"]["name"] == "@town-new" and not c["accounts"]["instagram"]["off"] and c["accounts"]["youtube"]["off"], c["accounts"])
    for _ in range(5): s.live()
    check("Buffer is not asked at every look", len(asks) == 2, len(asks)); s.seen["at"] -= 130; there.append({"id": "y1", "name": "Town", "service": "youtube", "type": "x", "isDisconnected": False}); s.live(); await s._asking
    check("a new one appears two minutes later", len(asks) == 3 and len(s.live()["accounts"]) == 2 and not c["accounts"]["youtube"]["off"], asks)
    s.seen["at"] -= 130; fake(lambda req: httpx.Response(429, json={})); s.live(); await s._asking; check("a pause is said, the list stays", "pause" in s.live()["error"] and len(s.live()["accounts"]) == 2, s.live())
    s.seen["at"] -= 130; Buffer.left = 300; s.live(); check("few requests left: they are kept for posting", s._asking.done()); Buffer.left = None; s.seen = {"at": time.time(), "accounts": [], "error": ""}; c["accounts"]["instagram"]["name"] = "@town"; fake(buf)
    def a_day():
        """A day goes by: everything that went out is a day older."""
        c["tube_at"]["y1"] -= 86400
        for x_ in (p_["posts"]["youtube"] for s_ in c["stories"] for p_ in s_["parts"] if "youtube" in (p_.get("posts") or {})): x_["at"] -= 86400
    st0 = c["stories"][0]; part = st0["parts"][0]; got = await s.publish(part["id"]); check("two posts", len(posts) == 2 and part["state"] == "posted" and st0["tube"], (got, posts))
    await s.publish(part["id"]); check("never posted twice", len(posts) == 2)
    two = st0["parts"][1]; got = await s.publish(two["id"]); check("one Short a day: part 2 waits for YouTube, Instagram has it", len(posts) == 3 and "youtube" not in two["posts"] and two["state"] == "posted" and "next free time" in got["note"], got)
    other = c["stories"][1]["parts"][0]; got = await s.publish(other["id"]); check("a new story waits behind it", len(posts) == 4 and c["stories"][1]["tube"] and "next free time" in got["note"], got)
    a_day(); three = st0["parts"][2]; got = await s.publish(three["id"]); check("next day the older part goes first", two["posts"]["youtube"]["state"] == "sent" and "youtube" not in three["posts"] and "went out first" in got["note"], got)
    a_day(); await s.publish(three["id"]); check("then the next part", three["posts"]["youtube"]["state"] == "sent"); c["stories"][1]["tube"] = False

    from datetime import UTC, date
    due = datetime.now().replace(hour=17, minute=0, second=0, microsecond=0) + timedelta(days=3); day = due.date()
    extra = {**json.loads(json.dumps(st0)), "tube": True}; extra["parts"] = extra["parts"][:2]
    for i, z in enumerate(extra["parts"]): z.update(id=f"due-{i}", state="ready", posts={})
    c["stories"].append(extra); k = len(posts); got = await s.publish("due-0", due.timestamp()); sent = [z["i"] for z in posts[k:]]
    check("handed to Buffer for the set time", len(sent) == 2 and all(z["mode"] == "customScheduled" and z["dueAt"] == datetime.fromtimestamp(due.timestamp(), UTC).strftime("%Y-%m-%dT%H:%M:%S.000Z") for z in sent) and all(z["state"] == "scheduled" and z["at"] == due.timestamp() for z in got["posts"]), (sent, got))
    await s.publish("due-0"); check("a scheduled one is not posted again", len(posts) == k + 2)
    check("that day has its film, nothing is owed", s.waits("town", day) == (1, None) and s.waits("town", day + timedelta(days=1))[0] == 0, s.waits("town", day))
    got = await s.publish("due-1", due.timestamp()); check("a second Short on that day is kept back", len(posts) == k + 3 and "next free time" in got["note"], got)
    n_, owed = s.waits("town", day + timedelta(days=1)); check("it is owed to YouTube the day after", n_ == 0 and owed is extra["parts"][1], owed)
    await s.publish("due-1", (due + timedelta(days=1)).timestamp()); check("24 hours later at the same time is fine", extra["parts"][1]["posts"]["youtube"]["state"] == "scheduled")
    c["stories"].remove(extra); c["tube_at"]["y1"] = time.time()
    from assistant.ui import server as web
    srv = object.__new__(next(v for v in vars(web).values() if isinstance(v, type) and hasattr(v, "_schedule"))); srv.a = a; keep_plan, a.plan = getattr(a, "plan", None), p; s.seen["at"] = 1
    try: view = await asyncio.to_thread(srv._schedule); check("the page also comes when Buffer was not asked for long", "live" in view and "channels" in view)
    except Exception as x_: check("the page also comes when Buffer was not asked for long", False, repr(x_))      # noqa: BLE001
    s.seen["at"] = time.time(); a.plan = keep_plan or p
    e = s.d["channels"]["explainer"]; e["accounts"]["instagram"] = {"id": "i2", "name": "@ex", "org": "o"}; part = e["stories"][0]["parts"][0]; mode[0] = "lost"; got = await s.publish(part["id"]); before = len(posts); await s.publish(part["id"]); check("no clear answer: not tried again blindly", len(posts) == before and "look at the account" in got["note"], got)

    print("Instagram's own API")
    import contextlib as cl
    from assistant.studio import insta, learn, shelf
    calls, shown0, state_ = [], shelf.shown, ["FINISHED"]
    @cl.contextmanager
    def shown(film): calls.append("open"); yield "https://x.test/f.mp4"; calls.append("closed")
    shelf.shown = shown
    def ig(req):
        path = req.url.path; body = json.loads(req.content) if req.content else {}
        calls.append((req.method, path, body))
        if path.endswith("/me"): return httpx.Response(200, json={"user_id": "178", "username": "town"})
        if path.endswith("/media"): return httpx.Response(200, json={"id": "box1"})
        if path.endswith("/media_publish"):
            if state_[0] == "lost": raise httpx.ReadTimeout("x")
            return httpx.Response(200, json={"id": "m1"})
        if path.endswith("/insights"): return httpx.Response(200, json={"data": [{"name": "views", "values": [{"value": 900}]}, {"name": "ig_reels_avg_watch_time", "values": [{"value": 21500}]}]})
        if path.endswith("/refresh_access_token"): return httpx.Response(200, json={"access_token": "N" * 60})
        return httpx.Response(200, json={"status_code": "ERROR" if state_[0] == "bad" else "FINISHED", "status": "too long", "permalink": "https://insta.test/m1"})
    fake(ig); a.cfg.as_dict = lambda d=a.cfg.as_dict(): {**d, "paths": {**d["paths"], "logs": str(tmp / "logs"), "state": str(tmp / "state")}}
    from assistant.kernel import config as K
    keep_key, K.save_key = K.save_key, lambda data, n, v: os.environ.__setitem__(n, v) if v else os.environ.pop(n, None)
    x = await s.insta_add("T" * 60); check("a token names its account", x["name"] == "@town" and os.environ["INSTAGRAM_TOKEN_178"] and "TTTT" not in json.dumps(s.d))
    try: await s.insta_add("short"); check("nonsense is refused", False)
    except ValueError: check("nonsense is refused", True)
    c["accounts"] = {"instagram": {"id": "178", "name": "@town", "via": "instagram"}}
    p1 = c["stories"][1]["parts"][1]; p1["folder"] = other["folder"]; p1.setdefault("title_full", "t"); calls.clear(); got = await s.publish(p1["id"])
    post = next(z[2] for z in calls if isinstance(z, tuple) and z[1].endswith("/media"))
    check("a reel is posted, said to be made by a computer", got["posts"][0]["link"] == "https://insta.test/m1" and post["media_type"] == "REELS" and post["is_ai_generated"] is True and p1["state"] == "posted", (got, post))
    check("the film is off the web before it is published", calls.index("closed") < next(i for i, z in enumerate(calls) if isinstance(z, tuple) and z[1].endswith("/media_publish")))
    k = len(calls); await s.publish(p1["id"]); check("not twice", len(calls) == k)
    p2 = c["stories"][1]["parts"][2]; p2["folder"] = other["folder"]; p2.setdefault("title_full", "t"); state_[0] = "bad"; got = await s.publish(p2["id"]); check("a refused film can be tried again", p2["posts"]["instagram"]["state"] == "error" and "too long" in got["note"], got)
    state_[0] = "lost"; got = await s.publish(p2["id"]); state_[0] = "FINISHED"; k = len(calls); await s.publish(p2["id"]); check("no answer when publishing: a person looks", p2["posts"]["instagram"]["state"] == "unclear" and len(calls) == k, got)
    s.d["insta"]["178"]["renewed"] -= 8 * 86400; await s.insta_renew(); check("tokens renew themselves", os.environ["INSTAGRAM_TOKEN_178"] == "N" * 60 and time.time() - s.d["insta"]["178"]["renewed"] < 60)

    print("learning")
    from assistant.studio import director
    check("fresh films have no numbers yet", await learn.collect(s) == 0); p1["posts"]["instagram"]["at"] -= 86400
    n = await learn.collect(s); check("numbers come a day later", n >= 1 and p1["posts"]["instagram"]["numbers"] == {"views": 900, "watched": 21.5}, (n, p1["posts"])); check("once a day", await learn.collect(s) == 0)
    asked = []
    async def mind(cfg, text, seconds=0): asked.append(text); return '{"rules": [{"do": "Begin with a person in trouble", "why": "2 of 2", "sure": "weak"}], "try_next": "a shorter ending"}'
    ask0, director.ask = director.ask, mind
    r = await a.tools.call("rate_short", {"film": "last", "good": False, "why": "too slow"}); check("the owner's word is kept", r.ok, r.content)
    learn.mark(s, p1["id"], False, "too slow"); check("rules are made", await learn.study(a.cfg, s, "town") and "too slow" in asked[-1] and "900" in asked[-1], asked[-1:])
    check("nothing new, nothing asked", not await learn.study(a.cfg, s, "town")); check("writer and director are told", "person in trouble (not proven yet)" in learn.advice(c) and "a shorter ending" in learn.advice(c))
    async def silent(cfg, text, seconds=0): return ""
    director.ask = silent; learn.mark(s, p1["id"], True); check("no answer: the old rules stay", not await learn.study(a.cfg, s, "town") and c["rules"])

    print("out at the set time")
    s._film = film; writer.write = wr; c["accounts"], e["accounts"] = {}, {}; asyncio.sleep = real
    now[0] = datetime(2027, 1, 5, 0, 30); g = p.add("Night shorts", "01:00", kind="shorts", days="daily", by="05:00", channels=["town", "explainer"]); g["created"] = now[0].timestamp(); d["state"] = "off"
    outs, pub = [], s.publish
    dues = []
    async def out(id_, due=0):
        (dues if due else outs).append((id_, due)); return {"posts": [{"service": "instagram", "state": "scheduled" if due else "sent", "link": "l", "account": "x"}], "note": ""}
    s.publish = out; now[0] = datetime(2027, 1, 5, 1, 0, 2); await p.look(); run = g["runs"][-1]; await until(lambda: len(run["items"]) == 2 and all(i.get("wait") for i in run["items"]))
    await until(lambda: len(dues) == 2); check("both are in Buffer's schedule for 5 am", not outs and len({i for i, _ in dues}) == 2 and {x for _, x in dues} == {datetime(2027, 1, 5, 5).timestamp()} and g["id"] in p.running and all("5 am" in x["says"] for x in next(v for v in p.view() if v["id"] == g["id"])["steps"][:2]), run["items"])
    await until(lambda: len(run.get("ahead", [])) == 2 and not any(i.get("open") for i in run["ahead"])); kept = {k: [z["id"] for z in s.stock(k)] for k in ("town", "explainer")}; nx = next(v for v in p.view() if v["id"] == g["id"])["steps"][2:]
    check("then those of the next day are made, and stay here", all(len(v) == 1 for v in kept.values()) and not {i for i, _ in dues} & {kept["town"][0], kept["explainer"][0]} and len(dues) == 2 and not outs and [x["state"] for x in nx] == ["ready", "ready"] and "next day at 5 am" in nx[0]["says"], (kept, nx))
    v = next(v for v in p.view() if v["id"] == g["id"]); check("made and waiting is not called running", v["out"] == datetime(2027, 1, 5, 5).timestamp() and "finished, goes out at 5 am" in p.text() and "running now" not in p.text() + p.now_text() and "finished, goes out at 5 am" in p.now_text(), (v["out"], p.text(), p.now_text()))
    run["items"][1]["open"] = True; v = next(v for v in p.view() if v["id"] == g["id"]); check("one still to make: running", v["running"] and not v["out"]); run["items"][1]["open"] = False
    p.running[g["id"]].cancel(); await until(lambda: g["id"] not in p.running); run["status"] = "broken off"; stage.clear(); now[0] = datetime(2027, 1, 5, 4, 50); await p.look(); await asyncio.sleep(.1); check("after a restart they are not made again", not stage and not outs)
    now[0] = datetime(2027, 1, 5, 5, 0, 1); await asyncio.sleep(.1); check("Buffer gets a moment first", not outs); now[0] = datetime(2027, 1, 5, 5, 0, 46); await until(lambda: g["id"] not in p.running); check("at 5 they go out, once", len(outs) == 2 and run["status"] == "done" and not any(i.get("wait") for i in run["items"]), (outs, run))
    s.publish = pub; asyncio.sleep = lambda x, *r: real(0 if x > 1 else x); fake(ig); state_[0] = "FINISHED"; calls.clear()
    c["accounts"]["instagram"] = {"id": "178", "name": "@town", "via": "instagram"}; note = p.test_upload("town", "instagram"); await p.testing
    sent_ = [z for z in calls if isinstance(z, tuple) and z[1].endswith("/media_publish")]
    check("a new account gets one finished film at once", "as a test" in note and len(sent_) == 1 and not s.early("town") and c["tested"] == ["178"], (note, sent_)); check("only once", p.test_upload("town", "instagram") == "")
    for z in e["stories"]: z["parts"][0]["state"] = "failed"
    e["accounts"]["instagram"] = {"id": "178", "name": "@ex", "via": "instagram"}; note = p.test_upload("explainer", "instagram"); check("without a finished film the next one goes early", "first finished video" in note and s.early("explainer"))
    now[0] = datetime(2027, 1, 6, 1, 0, 1); g["state"] = "on"; await p.look(); await until(lambda: len(g["runs"][-1]["items"]) == 2 and all(i.get("wait") for i in g["runs"][-1]["items"])); it = g["runs"][-1]["items"]
    await until(lambda: not s.episode(kept["town"][0])[2].get("ahead"))
    check("the next day takes the one made ahead", it[0]["id"] == kept["town"][0] and not s.episode(kept["town"][0])[2].get("ahead"), (it[0], kept))
    await until(lambda: len(s.stock("town")) == 1); check("and makes the one after it, never the same twice", s.stock("town")[0]["id"] != kept["town"][0])
    check("by hand, once and weekly tasks keep none in hand", p._tomorrow(g, {"due": "2027-01-06 01:00", "by_hand": True}) is None and p._tomorrow({**g, "days": [2]}, {"due": "2027-01-06 01:00"}) is None and p._tomorrow(g, {"due": "2027-01-06 01:00"}) == datetime(2027, 1, 7, 5))
    check("a new account keeps to the set time too", it[0]["wait"] and it[1]["wait"] and not any(q["state"] == "sent" for i in it for q in i.get("posts", [])), it); p.running[g["id"]].cancel(); await until(lambda: g["id"] not in p.running); asyncio.sleep = real
    check("evening: 1 pm to 5 pm", p.out_at({"by": "17:00"}, {"due": "2027-01-05 13:00"}) == datetime(2027, 1, 5, 17) and p.out_at({"by": "02:00"}, {"due": "2027-01-05 23:00"}) == datetime(2027, 1, 6, 2) and p.out_at({"by": "17:00"}, {"due": "2027-01-05 13:00:05", "by_hand": True}) is None)
    s.publish, shelf.shown, K.save_key = pub, shown0, keep_key; g["state"] = "off"; director.ask = ask0

    print("Jan plans, the builder builds")
    said = [{"text": f"Sentence number {i} is here.", "start": i * 3.0, "end": i * 3.0 + 2.8} for i in range(6)]
    shot = lambda a_, b_, frm: {"first_sentence": a_, "last_sentence": b_, "place": "square", "engine": "blender", "picture": "a boy stands left, a clock tower behind him", "camera": {"size": "wide", "from": frm, "move": "slow push"}, "acting": [{"at": 0, "who": "boy", "does": "waves"}], "techniques": ["fog", "nonsense"], "weight": 3}      # noqa: E731
    good = {"idea": "x", "places": [{"id": "square", "what": "a square"}], "shots": [shot(1, 2, "low"), shot(3, 4, "high"), shot(5, 6, "side")]}
    check("a good plan passes", director.problems(json.loads(json.dumps(good)), 6, 18, 4) == []); gap = json.loads(json.dumps(good)); gap["shots"][1]["first_sentence"] = 4; check("a gap is found", any("sentence 3" in b for b in director.problems(gap, 6, 18, 4)))
    tries = []
    async def plans(cfg, text, seconds=0): tries.append(text); return "no json" if len(tries) == 1 else json.dumps(gap if len(tries) == 2 else good)
    director.ask = plans; box = tmp / "plan"; got = await director.plan(a.cfg, box, "a story", 18.0, "9:16", "", said, .75); director.ask = ask0
    sh = got["shots"]; check("wrong plans go back, the right one is written", len(tries) == 3 and "sentence 3" in tries[2] and (box / "PLAN.md").is_file(), tries[-1][-300:])
    check("times without a gap", sh[0]["start"] == 0 and sh[-1]["end"] == 18 and all(x["end"] == y["start"] for x, y in zip(sh, sh[1:], strict=False)), sh)
    check("the free computers get their share, never the first shot", sh[0]["computer"] == "here" and [x["computer"] for x in sh].count("cloud") == 2 and sh[0]["techniques"] == ["volumetric fog"], [x["computer"] for x in sh])
    fake(buf); asyncio.sleep = lambda x, *r: real(0)
    asyncio.sleep = real; writer.write = w0; httpx.AsyncClient = REAL

    print("who builds")
    import re as _re
    from assistant.studio import makers
    line = _re.compile(makers.rule(makers.RUN)); check("Antigravity's list: films yes", all(line.search(x) for x in ("node a.mjs", 'python -c "print(1); x=2"', "Get-ChildItem | Select-Object Name", "cd x; node y.mjs && ffprobe z.mp4", "npx hyperframes render")))
    check("everything else no", not any(line.search(x) for x in ("curl x", "node a; curl x", "npx evil", "nodex", "git push", "node a | iex", "node a & curl b")))
    check("Antigravity first", makers.order(a.cfg) == ["antigravity", "claude"]); a.cfg.set("videos.makers", ["claude"]); check("the owner may choose", makers.order(a.cfg) == ["claude"])
    print("what comes next")
    import types
    from assistant.scheduler import ahead as look
    day0 = datetime(2027, 3, 1, 12, 0); q = Plan(a, lambda: day0); q.tasks, q._studio = [], None
    part_ = lambda i, title, state="new", posts=None, up=False: {"id": i, "title_full": title, "state": state, "posts": posts or {}, "ahead": up, "folder": str(tmp / "films" / i)}
    for i in ("r2",): (tmp / "films" / i / "post").mkdir(parents=True); (tmp / "films" / i / "post" / "short.mp4").write_bytes(b"x")
    acc = {"instagram": {"id": "i", "name": "@town"}, "youtube": {"id": "y", "name": "Town"}}
    chans = {"town": {"name": "In this town", "accounts": acc, "stories": [{"title": "Old", "tube": True, "parts": [part_("o2", "Old (part 2)", "posted")]}, {"title": "Rain", "tube": True, "parts": [part_("r2", "Rain (part 2)", "ready", up=True), part_("r3", "Rain (part 3)")]}]}}
    from assistant.studio.shorts import Studio
    fakes = types.SimpleNamespace(d={"channels": chans}, now=None, whole=lambda k: 3600, daily=lambda: ["town"], left=lambda: {"left": 600}); fakes.stock = lambda k, but=(): Studio.stock(fakes, k, but); q._studio = fakes
    old_day = day0.timestamp() - 86400
    q.tasks = [{"id": "s", "title": "Daily shorts", "kind": "shorts", "prompt": "", "at": "13:00", "days": [], "date": "", "by": "17:00", "channels": ["town"], "per_day": 1, "source": "laptop", "state": "on", "created": old_day, "runs": []},
               {"id": "n", "title": "News", "kind": "prompt", "prompt": "tell me the news", "at": "07:00", "days": [], "date": "", "by": "", "channels": [], "per_day": 1, "source": "laptop", "state": "on", "created": old_day, "runs": [{"due": "2027-02-28 07:00", "began": 100, "ended": 400, "status": "done"}]},
               {"id": "w", "title": "From the phone", "kind": "prompt", "prompt": "x", "at": "08:00", "days": [], "date": "", "by": "", "channels": [], "per_day": 1, "source": "telegram", "state": "waiting", "created": old_day, "runs": []}]
    before = json.dumps([q.tasks, chans]); rows = q.ahead(3); outs_ = [r for r in rows if r["kind"] == "out"]; makes = [r for r in rows if r["kind"] == "make"]
    check("looking changes nothing", json.dumps([q.tasks, chans]) == before)
    check("today: the finished film to Instagram, the older one to YouTube", outs_[0]["at"] == day0.replace(hour=17).timestamp() and outs_[0]["state"] == "ready" and [w["title"] for w in outs_[0]["where"]] == ["Rain (part 2)", "Old (part 2)"], outs_[0])
    check("it names the film it makes, for when, and when it is ready", makes[0]["films"] == [{"channel": "In this town", "title": "Rain (part 3)", "for": day0.replace(day=2, hour=17).timestamp()}] and makes[0]["end"] == day0.replace(hour=14).timestamp(), makes[0])
    check("tomorrow follows from that", [w["title"] for w in outs_[1]["where"]] == ["Rain (part 3)", "Rain (part 2)"] and outs_[2]["where"][0]["title"] == "", outs_[1:3])
    news = [r for r in rows if r["id"] == "n"]; check("how long a task takes comes from its last runs", len(news) == 3 and news[0]["end"] - news[0]["at"] == 300, news)
    check("what waits for a yes is not foreseen", not any(r["id"] == "w" for r in rows) and "From the phone" in q.tell())
    check("a task that is off is gone", (q.tasks[0].update(state="off"), len([r for r in q.ahead(3) if r["kind"] != "do"]) == 0)[1]); q.tasks[0]["state"] = "on"
    chans["town"]["stories"][1]["parts"][0].update(ahead=False, state="posted", posts={n: {"id": "b", "state": "scheduled", "at": day0.replace(hour=17).timestamp()} for n in ("instagram", "youtube")})
    rows = q.ahead(1); outs_ = [r for r in rows if r["kind"] == "out"]; check("in Buffer already: said once, not foreseen again", len(outs_) == 1 and outs_[0]["state"] == "set" and "Buffer" in look.say(outs_[0]), outs_)
    chans["town"]["stories"][1]["parts"][0].update(posts={}); chans["town"]["stories"][1]["tube"] = False; fakes.whole = lambda k: 5 * 3600
    late_ = [r for r in q.ahead(1) if r["kind"] == "out"][0]; check("too long for the set time: it says so before it happens", late_["state"] == "late" and late_["at"] == day0.replace(hour=18).timestamp(), late_)
    for x_, yes in (("what's scheduled tomorrow?", 1), ("what is scheduled for today", 1), ("when does the next reel go out", 1), ("scheduled tasks", 1), ("kal kaunsa reel aayega", 1), ("what will you do tonight", 1), ("show me the schedule", 1), ("which video is next today", 0),
                    ("what's my schedule today", 0), ("schedule a reel for tomorrow", 0), ("how do i make a scheduled task", 0), ("cancel the scheduled task", 0), ("when was the last video posted", 0), ("open spotify", 0), ("what's on my calendar tomorrow", 0)):
        got = look.heard(q, x_)
        if yes: check(f"asked: {x_}", bool(got), got)
        elif x_ != "which video is next today": check(f"not for it: {x_}", got is None, got)
    check("tomorrow only", look.heard(q, "what's scheduled tomorrow").startswith("Tomorrow") and "Today" not in look.heard(q, "what's scheduled tomorrow"))
    print("understood")
    from assistant.brain.duo import role_for
    from assistant.brain.toolselect import ToolIndex, select
    tools = a.tools._tools
    for q in ("and upload the reel to insta too", "upload the daily shorts reel on insta", "post the last short on youtube", "reel insta pe daal do"):
        check(q, role_for(q) == "do" and "post_reel" in select(ToolIndex(), tools, q), role_for(q))
    for q in ("every day at 7 am tell me the news", "schedule a task to post a reel daily at 5 pm", "from now on upload 2 shorts every day starting at 2 pm", "roz subah 8 baje mujhe news batao", "what are my scheduled tasks", "pause the daily shorts task", "har roz 2 baje reel banao"):
        got = select(ToolIndex(), tools, q); check(q, role_for(q) == "do" and "schedule_task" in got and "scheduled_tasks" in got, (role_for(q), "schedule_task" in got))
    check("a question is not a task", role_for("why do people sleep at night every day") != "do")
    await p.stop(); await a.shutdown()
    print("\nall passed" if not BAD else f"\n{len(BAD)} FAILED: {BAD}"); sys.exit(bool(BAD))


def keep_off_disk(cfg):
    """The owner's settings file must not hear of this test."""
    real = cfg.set
    return lambda key, value, persist=False: real(key, value)


asyncio.run(main())
