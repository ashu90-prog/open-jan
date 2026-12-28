"""Real answers from the free models for a sample of the writing skills, saved in a throw-away folder.

    python tests/try_skills.py <seed> [how many of each kind]      (uses model quota, so it is not part of a release)
"""
import asyncio
import random
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_deep as td                                  # noqa: E402
from assistant.tools.builtin.jobfamily import load      # noqa: E402

TEXT = ("Photosynthesis is how green plants make glucose from carbon dioxide and water using sunlight. It happens in chloroplasts, which hold chlorophyll. "
        "The light reaction splits water and releases oxygen; the dark reaction fixes carbon dioxide. In 1771 Joseph Priestley showed that a plant restores air. "
        "Rate depends on light, carbon dioxide and temperature, with an optimum near 30 C.")
GIVE = {"source": TEXT, "other": TEXT.replace("30 C", "35 C").replace("1771", "1772"), "topic": "rainwater harvesting at school", "goal": "raise 5,000 rupees for the science club by March",
        "details": "Science fair on 14 January 2027 at 10 am in the school hall; 12 stalls; entry free; run by the Class 10 science club; contact the club room", "audience": "parents",
        "level": "Class 10", "n": 5, "name": "Asha", "place": "Pune", "budget": "3000 rupees", "when": "two weeks", "options": "bus, train, car", "question": "Why does a pressure cooker cook faster?",
        "answer": "Because it is hotter inside", "product": "a homework reminder app for students", "person": "my class teacher, very strict but kind", "error": "TypeError: 'NoneType' object is not subscriptable in app.py line 12",
        "items": "rice, dal, tomatoes, onions, curd", "subject": "Physics", "stack": "Python, Flask, SQLite", "have": "nothing yet", "limits": "no nuts", "tone": "friendly", "length": "short", "language": "English"}


async def main() -> None:
    a = td.make(Path(tempfile.mkdtemp(prefix="jan-try-")))
    a.cfg.set("paths.jobs", str(a.cfg.get("paths.logs")))
    rnd, k = random.Random(int(sys.argv[1])), int((sys.argv[2:] or ["2"])[0])
    pick = []
    for kind in ("doc", "chat", "table", "cards"):
        ok = [s for s in load() if s["result"] == kind and not s["flags"] and all(f in GIVE for f, _ in s["fields"])]
        pick += rnd.sample(ok, min(k, len(ok)))
    if sys.argv[1] == "0":                      # by name: try_skills.py 0 1 name name ...
        pick = [s for n in sys.argv[3:] for s in load() if s["name"] == n]
    gate = asyncio.Semaphore(4)

    async def one(s):
        async with gate:
            t = time.time()
            try:
                r = await asyncio.wait_for(a.tools.get(s["name"]).handler(**{f: GIVE[f] for f, must in s["fields"] if must}), 80)
                ok, text = r.ok, r.content
            except Exception as e:
                ok, text = False, f"{type(e).__name__} {e}"
            print(f"\n=== {'ok  ' if ok else 'FAIL'} {s['name']} ({s['result']}, {time.time() - t:.0f}s): {s['about'][:110]}\n{str(text)[:650]}", flush=True)
    await asyncio.gather(*(one(s) for s in pick))
    import os
    os._exit(0)


asyncio.run(main())
