"""Jan's feelings: they come from what happens, fade, survive a restart, and step aside when it is serious."""
import asyncio, json, sys, tempfile, time
from datetime import date, timedelta
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "tests")]
import test_deep as td
from assistant.brain.heart import CRISIS, EVENT, Heart
from assistant.brain.persona import Persona
from assistant.ui.dropmenu import menu

bad = []
def ok(c, what):
    if not c: bad.append(what)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
    a = td.make(Path(t)); a.persona = Persona(a); a.heart = h = Heart(a)
    ok(h.mood()["name"] in ("calm", "fresh", "sleepy"), "starts quiet")
    h.hear("I passed my maths exam!"); ok(h.mood()["name"] == "excited" and len(h.d["wins"]) == 1, "a win"); ok("win" in h.brief(), "win in brief")
    h.hear("i am so stressed about tomorrow"); ok(h.mood()["name"] == "concerned", "stress")
    h.hear("thanks jan"); ok(h.d["thanks"] == 1, "thanks")
    h.hear("I have a physics test tomorrow"); ok([x["what"] for x in h.d["ahead"]] == ["physics test"], f"ahead {h.d['ahead']}")
    h.hear("My chemistry practical is on Monday, help"); ok(len(h.d["ahead"]) == 2, "ahead 2")
    ok(h.follow_up() == "", "not before the day")
    h.d["ahead"][0]["on"] = (date.today() - timedelta(1)).isoformat()
    ok("physics test" in (h.small_talk("hi jan") or ""), "asks after"); ok(h.follow_up() == "", "asks once")
    h2 = Heart(a); ok(h2.d["talks"] == h.d["talks"] and h2.d["wins"] == h.d["wins"], "survives a restart")
    for x in h.d["feels"]: x["at"] -= 6 * 3600
    ok(h.mood()["name"] in ("calm", "fresh", "sleepy"), "fades")
    for s in ("hello", "how are you?", "good night", "thank you so much!", "Hey Jan"): ok(h.small_talk(s), f"small talk {s}")
    for s in ("hi can you open chrome", "good night mode on", "how are you able to click", "thanks, now delete it", "hello world in python"): ok(h.small_talk(s) is None, f"not small talk: {s}")
    for s in ("i want to die", "I want to kill myself", "thinking about suicide", "no reason to live"): ok(CRISIS.search(s), s)
    for s in ("this homework is killing me", "kill the process", "how do i end the call", "i'm going to die laughing", "cut the video myself"): ok(not CRISIS.search(s), "false alarm: " + s)
    h.hear("i want to die"); ok("14416" in h.safe("No model answered. x") and "14416" in h.safe("I am here with you, tell me more about what is happening."), "helplines")
    ok("This comes first" in h.brief(), "crisis brief")
    # Through the whole assistant, with a model that is down.
    class Down:
        last_used = ""
        def can(self, *_): return True
        async def stream(self, *a, **k):
            from assistant.brain.providers import ProviderError
            raise ProviderError("down")
            yield
    keep, a.router = a.router, Down()
    ok("14416" in asyncio.run(a.ask("i want to kill myself")), "answer in a crisis with no model")
    ok("open" not in asyncio.run(a.ask("how are you")).lower()[:4], "small talk through ask")
    a.router = keep
    h.hear("hey"); ok(not h.crisis, "crisis ends with the next message")
    h.react("too long", "x"); ok(a.persona.stats()["pending_observations"] > 0 and Persona(a).stats()["pending_observations"] == a.persona.stats()["pending_observations"], "learning kept")
    h.hear("my password is hunter2 today"); ok("hunter2" not in h.path.read_text(encoding="utf-8"), "no secrets kept")
    a.cfg.set("identity.feelings", "off"); ok(h.mood()["name"] == "calm" and "simple feelings" not in h.brief(), "off is off"); a.cfg.set("identity.feelings", "full")
    for _ in range(3): h._tools = [3, 0]; h.did(2, "Done")
    ok(h.mood()["name"] == "proud", "proud of a long job")
    b = time.time(); [h.brief() for _ in range(200)]; ok(time.time() - b < 1, "brief is quick")
    # every tool named in a drop menu exists
    import re
    for n in ("a.png", "a.pdf", "a.docx", "a.csv", "a.mp3", "a.mp4", "a.py", "a.zip", "a.bin"):
        k, does = menu(n); ok(does, n)
        for _t, q in does:
            for w in re.findall(r"\b[a-z]+_[a-z_]+\b", q): ok(a.tools.get(w), f"no tool {w}")
print("heart:", "all good" if not bad else "FAILED " + "; ".join(bad)); sys.exit(bool(bad))
