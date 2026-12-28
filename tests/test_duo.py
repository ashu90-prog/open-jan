"""Two minds: who answers what, nothing is lost, nothing is made up. No network."""
import asyncio, sys, time, types
sys.path.insert(0, ".")
from assistant.brain import duo as D
from assistant.brain.experience import unearned
from assistant.voice.tts import pieces, sounds
bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond; print(("ok   " if cond else "FAIL ") + name, extra if not cond else "")

want = {"do": ["open youtube there", "उसमें मिंत्रा खोलो", "Amazon Pay kholo", "what's the weather today", "search Myntra for red dress", "close brave", "remind me to call mom at 6",
               "what did you do today", "read my notes on startup", "update 9router with npm", "volume kam karo aur chrome band karo", "what is my next exam", "how much battery is left", "how much space on C", "compare the best laptops under 60000, look them up on the web",
               "compare desk lamps on amazon and flipkart and tell me which one is the best value", "which is the cheapest usb hub", "best earphones under 2000", "how much does an iphone 17 cost now", "amazon aur flipkart par lamp compare karo", "what do people say about it on reddit"],
        "": ["yo", "I'm bored yaar", "haha nice", "A camper of commands from the planet of", "kya haal hai bhai", "I had a long day"],
        "jan-maths": ["solve x^2 - 5x + 6 = 0", "how many integers from 1 to 1000 are divisible by 3"],
        "jan-study": ["explain photosynthesis for icse class 10", "make a revision plan for chemistry", "should i study chemistry or physics first tomorrow"],
        "jan-startup": ["should I charge my first customers for the startup", "give me ideas for getting my first 10 users"],
        "jan-writer": ["write a short speech about honesty"],
        "jan-smart": ["why is the sky blue", "how do I stop wasting time after school", "should I sleep now or finish the work", "who was Tesla", "how do I make my laptop faster", "why did amazon become so big", "how do I sell on amazon", "mujhe samjhao ki inflation kya hota hai"]}
for r, qs in want.items():
    for q in qs: ok(f"{r or 'talk':11} {q}", D.role_for(q) == r, D.role_for(q))

class Store:
    def __init__(s): s.t = []
    def facts(s, limit=0): return []
    def open_commitments(s): return []
    def recent_turns(s, n): return s.t[-n:]
    def add_turn(s, r, c, meta=None): s.t.append((r, c))
class App:
    def __init__(s, wait=.3):
        s.cfg = {"brain.duo.force": True, "brain.duo.patience_s": wait, "brain.duo.great": ["x/great"], "brain.duo.great_wait_s": .1}; s.store = Store(); s.busy = False; s.out = []
        s.bus = types.SimpleNamespace(emit=lambda t, **d: s.out.append((t.value, d)))
    async def _maybe_speak(s, t): pass
def make(times, wait=.3):
    a = App(wait); d = D.Duo(a); calls = []
    async def say(model, msgs, limit, tokens, heat=.4):
        calls.append((model, msgs)); w, t = times.get(model, (0, "")); await asyncio.sleep(w); return t(msgs) if callable(t) else t
    d._say = say; return a, d, calls
async def quick():
    a, d, c = make({"jan-smart": (.05, "Rayleigh scattering.")}); r = await d.turn("why is the sky blue"); ok("a quick thinker answers at once", r == "Rayleigh scattering." and not d.jobs, r)
async def slow():
    a, d, c = make({"jan-smart": (.8, "It takes 42 days."), "jan-talk": (.05, lambda m: "About 42 days." if "expert worked" in m[0].content else "Good one, let me work it out.")})
    a.store.t = [("user", "earlier talk")]
    t = time.time(); r = await d.turn("how long should I plan for this"); ok("meanwhile the talker replies", r.startswith("Good one") and time.time() - t < .6, r)
    a.busy = True; ok("it is known what is pending", len(d.jobs) == 1 and "thought through" in d._about(1300))
    await asyncio.sleep(.9); ok("never interrupts a turn", not a.store.t[1:]); a.busy = False; await asyncio.sleep(.4)
    ok("then passes the answer on", a.store.t[-1] == ("assistant", "About 42 days.") and a.out[-1][1].get("later") and not d.jobs, a.store.t)
    ok("the thinker had the same chat", any(m.content == "earlier talk" for m in next(x for n, x in c if n == "jan-smart")))
async def lies():
    a, d, c = make({"jan-smart": (.5, "It is 42."), "jan-talk": (0, "It is 57."), "jan-fast": (0, "One sec.")}); await d.turn("why is that number so"); await asyncio.sleep(.8)
    ok("a changed number is refused", a.store.t[-1][1] == "It is 42.", a.store.t)
async def dead():
    async def worker(text, images=None): return "The worker's own answer."
    a, d, c = make({"jan-smart": (.5, ""), "jan-fast": (0, "On it.")}); a.heart, a._model_turn = None, worker; await d.turn("why is that number so"); await asyncio.sleep(.9); ok("no thinker answers: the worker does it", "own answer" in a.store.t[-1][1], a.store.t[-1:])
    async def broken(text, images=None): raise RuntimeError("no model")
    a, d, c = make({"jan-smart": (.5, ""), "jan-fast": (0, "On it.")}); a.heart, a._model_turn = None, broken; await d.turn("why is that number so"); await asyncio.sleep(.9); ok("failure is said plainly", "didn't work" in a.store.t[-1][1], a.store.t[-1:])
    for q in ("Which of my ideas were turned down and why?", "why did we decide to use buffer", "what have i told you about my team", "what do you know about me", "what did we decide about the startup so far"): ok("the notes are asked: " + q, D.role_for(q) == "do", D.role_for(q))
    for q in ("why did we evolve from apes", "should I tell my team about my plans", "why was our solar system formed", "how have we learned to fly"): ok("no notes needed: " + q, D.role_for(q) != "do", D.role_for(q))
    ok("sums go to real code", [D.role_for(x) for x in ("Use your workbench: the sum of the digits of 2 to the power 50", "calculate 18% of 2350")] == ["do", "do"] and D.role_for("how do i calculate the area of a circle") != "do")
async def hand():
    a, d, c = make({"jan-talk": (0, "DO")}); ok("talker hands work over", await d.turn("and the second one") is None)
    a, d, c = make({"jan-talk": (0, "THINK"), "jan-smart": (0, "Deep.")}); ok("talker hands thought over", await d.turn("I feel stuck") == "Deep.")
    a, d, c = make({"jan-talk": (0, "I don't have access to your calendar.")}); ok("a helpless talker hands over", await d.turn("yo yo") is None)
    for x in ("I don't have live weather data. Check a local app or site.", "I can't check that right now.", "No real-time data here.", "Nice. I can't mark it off here."):
        a, d, c = make({"jan-talk": (0, x)}); ok("helpless: " + x[:30], await d.turn("yo yo") is None)
    a, d, c = make({"jan-talk": (0, "Main theek hoon aur kaam kar raha hoon."), "jan-fast": (0, "I am fine and working.")}); ok("Hinglish answers come out in English", await d.turn("yo yo") == "I am fine and working.")
    a, d, c = make({}); ok("no talker: the main loop takes it", await d.turn("yo yo") is None)
    a, d, c = make({"jan-talk": (0, "Sure thing.")}); a.worked_at = time.time(); ok("a follow-up to a job goes to the tools", await d.turn("Amazon Pay") is None and await d.turn("haha nice") == "Sure thing.")
    a, d, c = make({"jan-talk": (4, "late"), "jan-fast": (.1, "Here.")}); t = time.time(); ok("a slow talker is overtaken", await d.turn("yo yo") == "Here." and time.time() - t < 2.5)
async def once_more():
    a, d, c = make({"jan-talk": (0, "Opening it now.")}); a.cfg["brain.duo.hands_s"] = .1; a.heart = None; ran = []
    async def loop(text, images):
        ran.append(text); await asyncio.sleep(5 if len(ran) < 3 else 0); return "It is open."
    a._model_turn = loop
    await d.hands("launch the hyperframes screen"); stuck = d.work.task
    for _ in range(2): r = await d.turn("no screen oin my braowser launched launch again")
    await asyncio.sleep(.1); ok("no screen, launch again: it is really tried again", stuck.cancelled() and len(ran) == 3 and r == "It is open." and not d.works, (r, ran))
    ok("the new try knows the first failed", ran[-1].startswith("launch the hyperframes screen") and "did not work" in ran[-1] and ran[-1].count("did not work") == 1, ran[-1])
    for q in ("no, only under 50000", "not that one, the blue one", "make it five instead", "no wait use brave"): ok("still a correction: " + q, not D.AGAIN.search(q))
    a.video_state = lambda: "\"Roblox\": 12 minutes so far. The scenes are being built."
    for q in ("how muh more time?", "how much longer", "is it done", "video ready?"): r = await d.turn(q); ok("the video's state is told: " + q, r and "12 minutes" in r, r)
    a.video_state = lambda: ""; ok("no video: as before", "minutes so far" not in str(await d.turn("how much more time?")))
    for q in ("atleast launch the screen of hyper frame that is rendering the video", "show me the video being rendered", "open hyperframes"): ok("goes to the tools: " + q, D.role_for(q) == "do")
async def busy_hands():
    a, d, c = make({"jan-talk": (0, "Still opening the pages.")}); a.cfg["brain.duo.hands_s"] = .1; a.heart = None; ran = []
    async def loop(text, images):
        ran.append(text); j = D.JOB.get(); j.steps.append("browse"); await asyncio.sleep(.6); return "Result of " + text + " " + "/".join(j.notes)
    a._model_turn = loop; D.Work.__init__.__defaults__
    r = await d.hands("compare five laptops"); ok("a long job goes to the background", r == "Still opening the pages." and d.work and d.work.away, r)
    ok("how is it going: the talker knows", await d.turn("are you done yet") == "Still opening the pages." and "compare five laptops" in c[-1][1][0].content and "browse" in c[-1][1][0].content)
    ok("a correction reaches the job", "change that" in await d.turn("no, only under 50000") and d.work.notes == ["no, only under 50000"]); d.work.notes.clear()
    await d.turn("only laptops"); ok("a second correction gets its own words", "I'm still on: compare five laptops" in await d.turn("no, not used ones")); d.work.notes.clear()
    await d.hands("open youtube"); ok("a second job runs beside it", ran == ["compare five laptops", "open youtube"] and len(d.works) == 2)
    await d.hands("three"); ok("a fourth waits", "next" in await d.hands("four") and len(ran) == 3)
    await asyncio.sleep(2); said = [t for r, t in a.store.t]; ok("all results come", len(said) == 4 and not d.works, said)
    order = []
    async def acting(text, images):
        j = D.JOB.get(); await d.grip(j); order.append("in " + text); await asyncio.sleep(.3); order.append("out " + text); return text
    a._model_turn = acting; await asyncio.gather(d.hands("a"), d.hands("b")); await asyncio.sleep(1); ok("only one acts at a time", order == ["in a", "out a", "in b", "out b"] and not d._controls.locked(), order); a._model_turn = loop; a.store.t.clear(); a.store.t += [("assistant", "x")] * 2
    await d.hands("another long one"); n = d.stop(); await asyncio.sleep(.8); ok("stop ends the job, nothing is claimed", n == 1 and len(a.store.t) == 2 and d.work is None)
    ok("stop words", all(D.HALT.match(t) for t in ("stop", "Jan, stop it", "cancel that", "ruko", "never mind")) and not D.HALT.match("stop the music in spotify"))
async def look_up():
    a, d, c = make({"jan-smart": (0, "DO")}); ok("a thinker that needs live facts hands over at once", await d.turn("should i get the new pixel") is None and not d.jobs)
    a, d, c = make({"jan-smart": (.5, "DO."), "jan-talk": (0, "Let me see.")}); a.heart = None; ran = []
    async def loop(text, images): ran.append(text); await asyncio.sleep(.2); return "The Pixel is 60,000 rupees today."
    a._model_turn = loop; r = await d.turn("should i get the new pixel"); ok("... or later, behind the talk", r == "Let me see."); await asyncio.sleep(.9)
    ok("and the hands' result comes", ran == ["should i get the new pixel"] and a.store.t == [("assistant", "The Pixel is 60,000 rupees today.")] and not d.jobs and not d.works, a.store.t)
    a, d, c = make({"jan-smart": (.6, "x"), "jan-talk": (0, "Still on the sky one.")}); await d.turn("why is the sky blue"); r = await d.turn("how is it going")
    ok("how is it going is about the job", "still running" in c[-1][1][0].content and "sky" in c[-1][1][0].content.split("still running")[1], r); await d.turn("why is grass green")
    m = [x for n, x in c if n == "jan-smart"][-1][0].content; ok("a second thinker is not told of the first question", "sky" not in m)
async def levels():
    for q in ("compare desk lamps on amazon and flipkart and put the best one in my calendar", "find the cheapest usb hub and tell me why it is good", "organise my downloads and then write a short report of what you moved",
              "check all my reminders, pick the most important and add it to my calendar", "amazon aur flipkart par sabse sasta lamp compare karo aur mujhe batao", "research three schools near me and make a plan"): ok("hard: " + q[:45], D.hard(q))
    for q in ("open youtube", "open amazon and search for a lamp", "set volume to 30", "remind me to call mom at 6", "what is the weather today", "play a song on spotify", "close brave", "read my notes on startup", "how much battery is left", "add milk to my list", "brave kholo"): ok("easy: " + q[:45], not D.hard(q))
    a, d, c = make({"jan-talk": (0, lambda m: "Lamp C at 749 rupees is your best pick, and it is in your calendar for Tuesday." if "expert worked" in m[0].content else "On the lamps now.")}); a.cfg["brain.duo.hands_s"] = .1; a.heart = None
    long = "Best value is Lamp C on Flipkart for 749 rupees with 4.5 stars. I added order lamp to the calendar for Tuesday."
    async def loop(text, images): await asyncio.sleep(.4); return long if "lamp" in text else text
    a._model_turn = loop; t = time.time(); r = await d.hands("compare lamps"); ok("the talker speaks while the worker works", r == "On the lamps now." and time.time() - t < .3, r)
    await asyncio.sleep(.7); ok("the worker reports, the talker tells it", a.store.t[-1][1].startswith("Lamp C at 749"), a.store.t)
    for bad_news, twist in (("I found Lamp C for 749 rupees on Flipkart, but I could not add it to the calendar, because it did not open.", "Lamp C is 749 rupees and it is all in your calendar."), (long, "Lamp C costs 799 rupees, nice and simple, all done for you.")):
        a, d, c = make({"jan-talk": (0, twist)}); ok("a changed report is refused", await d._report(D.Work("compare lamps"), bad_news) == bad_news)
    a, d, c = make({"jan-talk": (0, "short")}); ok("a list goes as it is", await d._report(D.Work("x"), "1. A\n" + long) == "1. A\n" + long and not c)
    a, d, c = make({}); ok("no talker: the report goes as it is", await d._report(D.Work("x"), long) == long)
    a, d, c = make({"jan-talk": (0, "Hey.")}); a.store.facts = lambda limit=0: [types.SimpleNamespace(key=f"k{i}", value="v" * 90) for i in range(25)]; await d.turn("yo yo"); short = len(c[-1][1][0].content)
    b, e, g = make({"jan-talk": (0, "The lamp is 949 rupees.")}); ok("an answer while still working is not said", "949" not in await e._ack_work(D.Work("how much is that one")))
    ok("the talker gets less to read than the thinker", len(d._messages(D.THINKER, "x", 4, 900)[0].content) - len(D.THINKER) > 1.8 * (short - len(D.TALKER)), short)
async def stop():
    a, d, c = make({"jan-smart": (5, "x"), "jan-fast": (0, "Thinking.")}); await d.turn("why is that so"); n = d.stop(); await asyncio.sleep(.1); ok("stop ends the thinking", n == 1 and not d.jobs and not a.store.t)
for f in (quick, slow, lies, dead, hand, once_more, busy_hands, look_up, levels, stop): asyncio.run(f())

from assistant.brain.instant import keep
kept = {}; S = types.SimpleNamespace(store=types.SimpleNamespace(remember=lambda k, v, **o: kept.update({k: v})))
ok("remember at once", keep(S, "remember that my test marker is blue-otter-77") and kept == {"test marker": "blue-otter-77"} and keep(S, "remember to call mom") is None and keep(S, "do you remember my marker?") is None and keep(S, "remember my password is x1234") is None, kept)
from assistant.brain.instant import DATE
ok("calendar wording", DATE.fullmatch("add my chemistry exam to the calendar for 5 January 2027")["w"] == "5 January 2027" and not DATE.fullmatch("add milk to my list"))
ok("claims without a tool are caught", unearned('Amazon par "x" search kar diya hai.', "blah") and unearned("Opened Amazon.", "open amazon") and unearned("Done, I've saved it.", "save it"))
ok("honest replies pass", not any(unearned(t, q) for t, q in [("Couldn't open it.", "open x"), ("You opened Brave at 5.", "what did you open"), ("The sky is blue because of scattering.", "why"), ("I didn't catch that.", "zzz")]))
ok("read out right", sounds("Myntra has 20% off: ₹499 at 6:00") == "Mintra has 20 percent off: 499 rupees at 6 o'clock", sounds("Myntra has 20% off: ₹499 at 6:00"))
p = pieces("I've opened Myntra on your laptop screen, and your chemistry revision starts at six today. Two things are due."); ok("speech starts with a short piece", len(p) == 3 and len(p[0]) < 71, p)
print("ALL GOOD" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
