"""Answers in shapes: the right look for each, plain text left alone, nothing lost, nothing run as HTML, and how it is read out."""
import json, os, re, subprocess, sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent; sys.path.insert(0, str(ROOT))
W = ROOT / "assistant" / "ui" / "web"; bad = []
def check(n, ok, why=""):
    print(("  ok   " if ok else "  FAIL ") + n, "" if ok else str(why)[:400])
    if not ok: bad.append(n)
CASES = [  # (name, text, classes wanted)
    ("steps", "Do this:\n\n1. Open it.\n2. Save it.\n3. Close it.", "v-steps"),
    ("a day", "- 4:30 PM: Physics\n- 6 PM - Food\n- 6:45 PM to 8:00 PM: Code", "v-time"),
    ("a day in ranges", "- **9:00 AM \u2013 11:00 AM:** Physics\n- 11:00 AM - 1 PM: Rest\n- 2 PM - 3 friends come", "v-time"),
    ("history", "- 1857: The revolt began\n- 1885: Congress was formed\n- 15 August 1947: Freedom", "v-time"),
    ("a week", "- **Monday:** Maths\n- **Tuesday:** Physics", "v-time"),
    ("facts", "- **Capital:** Tokyo\n- **Money:** Yen", "v-facts"),
    ("options", "- **Study first:** Two hours while you are fresh, then the startup.\n- **Startup first:** Only if a user is waiting for a fix.", "v-cards"),
    ("options with a dash", "- **Study first** — two hours while you are fresh, then rest a bit.\n- **Startup** — only if a user is waiting for a fix.", "v-cards"),
    ("two sides", "**Pros**\n- More time\n\n**Cons**\n- Less help", "v-two"),
    ("two sides as headings", "## Pros\n- More time\n\n## Cons\n- Less help", "v-two"),
    ("bars", "| Planet | Moons |\n|---|---|\n| Saturn | 293 |\n| Jupiter | 115 |\n| Mars | 2 |", "v-bars v-chart"),
    ("line", "| Month | Users |\n|---|---|\n| Jul | 1,200 |\n| Aug | 1,800 |\n| Sep | 1,700 |\n| Oct | 2,600 |", "v-chart v-line"),
    ("sizes of one kind make a chart", "| Thing | Size |\n|---|---|\n| A | 5 GB |\n| B | 500 MB |\n| C | 2 GB |", "v-bars v-chart"),
    ("rough numbers make a chart", "| Country | People |\n|---|---|\n| India | ~1.45\u202fbillion |\n| USA | ~335 million |\n| Goa | about 1.5 million |", "v-bars v-chart"),
    ("different measures stay a table", "| Thing | n |\n|---|---|\n| A | 5 km |\n| B | 5 kg |\n| C | 2 m |", "v-table"),
    ("a day written as a table", "| Time | What | Notes |\n|---|---|---|\n| 09:00\u202f\u2013\u202f11:00 | Physics | Light |\n| 11:00 | Rest | Walk |", "v-time"),
    ("a title over a list", "**What to take**\n\n- Pens\n- Card", "v-head"),
    ("words stay a table", "| Planet | Day |\n|---|---|\n| Saturn | 10h 33m |\n| Jupiter | 9h 55m |\n| Mars | 24h 37m |", "v-table"),
    ("below zero stays a table", "| City | Temp |\n|---|---|\n| Leh | -8 °C |\n| Pune | 24 °C |\n| Goa | 30 °C |", "v-table"),
    ("tick list", "- [ ] Pens\n- [x] Card", "v-ticks"),
    ("cards", "Q: What is it?\nA: A cell.\n\nQ: Where?\nA: In a leaf.", "v-quiz"),
    ("cards with a gap", "Q1. What is it?\n\nA1. A cell.\n\nQ2. Where?\n\nA2. A leaf.", "v-quiz"),
    ("a chain", "Sun -> Leaf -> Sugar", "v-flow"),
    ("one number", "**₹1,240**\n\nThat is 3 months of it.", "v-big"),
    ("my pick", "**My pick:** The second one.", "v-pick"),
    ("a danger", "> Warning: this deletes the folder.", "v-note"),
    ("a message", "```draft\nHi Rohan\n```", "v-letter"),
    ("small talk", "All good, the battery is at 81%.", ""),
    ("plain bullets", "- Milk\n- Bread and butter", ""),
    ("one bold word", "**Yes**, it works.", ""),
    ("a bold sentence", "**Do not** open it. It has 3 problems.", ""),
    ("code stays code", "```python\nx = 1 -> 2\n```", ""),
    ("a bare quote", "> To be or not to be", ""),
    ("a sum with an arrow", "Go to File -> Save.", ""),
    ("bullets that start with a number", "- 3 apples\n- 4 pears", ""),
    ("no HTML from a model", "1. <img src=x onerror=window.HIT=1>\n2. <script>window.HIT=1</script>", "v-steps"),
    ("no HTML in a chart", "| <b>x</b><img src=x onerror=window.HIT=1> | n |\n|---|---|\n| <i>a</i> | 3 |\n| b | 4 |\n| c | 5 |", "v-bars v-chart"),
]
src = (W / "app.js").read_text(encoding="utf-8")
head = src[src.index("const $ ="):src.index("async function post(")]
md = src[src.index("function inline(node"):src.index("/* -------------------------------------------------------------- the chat */")]
page = f"""<!doctype html><meta charset=utf-8><body><script>{head}{md}</script><script>{(W/'views.js').read_text(encoding='utf-8')}</script><script>
const flat=(n)=>{{n.querySelectorAll('.v-count,.v-cap,.v-tip,.v-base,.copy').forEach(x=>x.remove());return n.textContent.toLowerCase().replace(/[^\\p{{L}}\\p{{N}}]/gu,'')}};
const out={json.dumps([c[1] for c in CASES]).replace('</','<\\/')}.map(t=>{{const a=md(el('div'),t),b=md(el('div'),t);document.body.append(b);V.dress(b);
const c=[...new Set([...b.querySelectorAll('*')].flatMap(x=>[...x.classList]).filter(x=>/^v-(?!cap|count|tip|base)/.test(x)))].sort().join(' ');
const words=[...a.querySelectorAll('li,td,p')].map(x=>x.textContent.trim()).filter(Boolean);const B=flat(b);b.remove();
const lost=flat(a).split('').sort().join('').length-B.length;return [c,lost,[...b.querySelectorAll('time')].map(x=>x.textContent).join('|')]}});
setTimeout(()=>fetch('/r',{{method:'POST',body:JSON.stringify([out,!!window.HIT])}}),300);</script>"""
edge = next((p for p in (Path(os.environ.get(k, "")) / "Microsoft/Edge/Application/msedge.exe" for k in ("ProgramFiles(x86)", "ProgramFiles")) if p.exists()), None)
if edge:
    import http.server, threading
    done, res = threading.Event(), []
    class H(http.server.BaseHTTPRequestHandler):
        def log_message(self, *a): pass
        def do_GET(self):
            self.send_response(200); self.send_header("Content-Type", "text/html; charset=utf-8"); self.end_headers(); self.wfile.write(page.encode() if self.path == "/" else b"")
        def do_POST(self):
            res.append(json.loads(self.rfile.read(int(self.headers["Content-Length"])))); self.send_response(204); self.end_headers(); done.set()
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
        p = subprocess.Popen([str(edge), "--headless=new", "--disable-gpu", "--no-first-run", f"--user-data-dir={d}\\p", "--remote-debugging-port=0", f"http://127.0.0.1:{srv.server_port}/"], stdout=-3, stderr=-3)
        done.wait(40)
        # Edge hands over to another process, so close whatever uses this folder.
        import psutil
        for q in psutil.process_iter(["name", "cmdline"]):
            if q.info["name"] == "msedge.exe" and any(Path(d).name in x for x in q.info["cmdline"] or []):
                try: q.kill()
                except psutil.Error: pass
    check("the page ran", bool(res))
    if res:
        got, hit = res[0]
        for (n, _t, want), (c, lost, times) in zip(CASES, got):
            if n == "a day in ranges": check("a range of time stays whole", times == "9:00 AM \u2013 11:00 AM|11:00 AM - 1 PM|2 PM", times)
            check(n, c == want, f"got {c!r}, want {want!r}")
            # Labels (Q:, Warning) may go and a chart keeps its hidden table, but words of the answer may not vanish.
            check(n + ": nothing lost", lost <= (20 if n == "a day written as a table" else {"v-quiz": 8, "v-ticks": 1}.get(want, 0)), lost)
        check("no HTML from a model ever runs", not hit)
from assistant.voice.manager import _speakable as say
t = say("Here:\n\n| A | B |\n|---|---|\n| x | 1 |\n| y | 2 |\n\nTake x."); check("a table is not read out cell by cell", "on your screen" in t and "Take x" in t and "x 1" not in t, t)
t = say("- [ ] Pens\n- [x] Card"); check("a tick list is read as words", "[" not in t and "Pens" in t, t)
t = say("Sun -> Leaf -> Sugar"); check("a chain is read as words", t == "Sun, then Leaf, then Sugar", t)
t = say("All good, 5 | 6 is fine."); check("one bar in a sentence is no table", "All good" in t, t)
from assistant.brain.shape import look_for
for q, w in (("How do I make masala chai?", "numbered"), ("Plan my Sunday with physics and rest", "time line"), ("Should I learn Rust or Go next?", "Pros"), ("Give me 4 flashcards on cells", "Q:"),
             ("populations of India and China", "two columns"), ("What should I pack for a school trip?", "tick list"), ("Draft a message to my teacher", "draft"), ("compare Vivobook and Victus", "one row per point"),
             ("give me ideas for a science project", "Name"), ("whats 15 percent of 240", ""), ("hey how are you", ""), ("open brave", ""), ("write an essay on trees", ""), ("compare them in one line", ""), ("how is it going?", "")):
    h = look_for(q); check("suited look: " + q, (w in h) if w else h == "", h)
from assistant.brain.duo import SHAPED
for n, x, w in (("table", "| a | b |\n|---|---|\n| 1 | 2 |", 1), ("steps", "1. a\n2. b", 1), ("tiles", "- **A:** b", 1), ("talk", "I would study first. Two hours is enough.", 0), ("one bullet word", "It is 3. That is all.", 0)):
    check(f"handed over as it is: {n}", bool(SHAPED.search(x)) == bool(w))
print("all checks passed" if not bad else f"{len(bad)} FAILED"); sys.exit(bool(bad))
