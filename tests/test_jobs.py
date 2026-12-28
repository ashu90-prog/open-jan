"""Every whole-job feature is run once with a stand-in model: inputs, prompt, checking and saving."""
import asyncio, re, sys, tempfile, time
from pathlib import Path
R = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(R), str(R / "tests")]
import test_deep as td
from assistant.brain import jobs as J
from assistant.brain.heart import Heart
from assistant.brain.persona import Persona
from assistant.tools.builtin import jobfamily as F

bad, seen = [], []
async def main():
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        t = Path(t); a = td.make(t); a.persona = Persona(a); a.heart = Heart(a); a.cfg.set("paths.jobs", str(t / "out"))
        from PIL import Image
        Image.new("RGB", (60, 40), "white").save(t / "p.png")
        src = t / "chapter.txt"; src.write_text("Light bends when it enters glass because its speed changes. " * 6, encoding="utf-8")
        state = {"wrong": False}
        async def ask(self, job, material="", images=None, temperature=.2):
            seen.append((job, material, images))
            if "short web searches" in job: return '["a b", "c d", "e f"]'
            if "list of objects" in job:
                if not state["wrong"]: state["wrong"] = True; return "sorry"          # asked again once
                return '[{"a": 1, "b": "=cmd|x"}, {"a": 2, "b": ["x", "y"]}]'
            if '"q":"question"' in job: return '[{"q":"v = u + at gives?","a":"final | speed"}]'
            return 'Text [1] and [9]. It says "Light bends when it enters glass" and "this was never written there at all".'
        async def search(self, qs, **k): return [J.Read("A page about it.", "Page", where="https://example.com/a")], ["https://x"]
        async def save(self, name, text, pdf=True):
            q = self.file(name, "md"); q.write_text(text, encoding="utf-8"); return str(q)
        J.Desk.ask, J.Desk.search, J.Desk.save = ask, search, save
        jobs = F.load(); b = time.time()
        async def one(j):
            tool = a.tools.get(j["name"]); k = {f: (str(src) if f in ("source", "other") else str(t / "p.png") if f == "photo" else "three small things") for f, _ in j["fields"]}
            try: r = await tool.handler(**k)
            except Exception as e: return bad.append(f"{j['name']}: {type(e).__name__} {e}")
            if not r.ok: return bad.append(f"{j['name']}: {r.content[:90]}")
            c = r.content
            if j["result"] in ("doc", "table") and not Path(re.search(r"Saved: (.+)", c)[1]).exists(): bad.append(j["name"] + ": not saved")
            if j["result"] in ("doc", "chat") and "web" in j["flags"] and ("[9]" in c or "example.com" not in c): bad.append(j["name"] + ": sources")
            if "quotes" in j["flags"] and j["result"] in ("doc", "chat") and ("never written" in c or "Light bends when" not in c): bad.append(j["name"] + ": quotes")
            miss = [f for f, need in j["fields"] if need and f != "photo"]
            if miss:
                r = await tool.handler(**{f: v for f, v in k.items() if f != miss[0]})
                if r.ok or miss[0] not in r.content: bad.append(j["name"] + ": went on without " + miss[0])
        for i in range(0, len(jobs), 40): await asyncio.gather(*(one(j) for j in jobs[i:i + 40]))
        from openpyxl import load_workbook
        x = load_workbook(next((t / "out").glob("*.xlsx"))).active
        if x["B2"].value != "=cmd|x" or x["B2"].data_type == "f": bad.append(f"a formula got through: {x['B2'].data_type}")
        cards = await a.tools.call("cards_due", {"limit": 100})
        if "v = u + at gives?" not in cards.content: bad.append("cards: " + cards.content[:80])
        # the heart tools
        for n, k in [("how_jan_feels", {}), ("our_story", {}), ("set_tone", {"tone": "playful"}), ("call_me", {"name": "Ish"}), ("feelings_level", {"level": "quiet"}), ("check_ins", {"on": True}),
                     ("tell_win", {"win": "Finished the lab file", "when": "yesterday"}), ("wins_kept", {}), ("a_win_from_before", {}), ("ask_me_later", {"what": "Physics test", "on": "tomorrow"}), ("coming_up_for_me", {}),
                     ("forget_coming_up", {"what": "physics"}), ("what_i_ask_often", {}), ("what_jan_noticed", {}), ("good_day_box_add", {"thing": "call Dadi"}), ("good_day_box", {}), ("days_we_talked", {}), ("jan_remembers", {}),
                     ("forget_win", {"find": "lab"}), ("clear_often_asked", {}), ("forget_noticed", {}), ("start_fresh_with_jan", {"sure": True})]:
            r = await a.tools.get(n).handler(**k) if asyncio.iscoroutinefunction(a.tools.get(n).handler) else a.tools.get(n).handler(**k)
            if not r.ok or not r.content.strip(): bad.append(f"{n}: {r.content[:80]}")
        if a.heart.small_talk("hi").count("Ish") != 1: bad.append("call_me has no effect")
        print(f"jobs: {len(jobs)} run in {time.time() - b:.0f} s; {len(a.tools.names())} features in all")
asyncio.run(main())
print("all good" if not bad else f"FAILED {len(bad)}\n" + "\n".join(bad[:25])); sys.exit(bool(bad))
