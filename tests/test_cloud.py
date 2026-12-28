"""Free computers that help to render. Kaggle and Colab are played by stand-ins: nothing reaches the web.

    python tests/test_cloud.py
"""
import asyncio, json, os, sys, tempfile, time, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from test_deep import BAD, check, make                                    # noqa: E402
from assistant.studio import cloud as C                                   # noqa: E402

SHOT = lambda i: {"id": f"s{i}", "run": ["python", "{blend}", "scene.py", "--movie", f"s{i}.mp4"], "file": f"s{i}.mp4"}      # noqa: E731


async def main():
    tmp = Path(tempfile.mkdtemp(prefix="cloud-")).resolve(); a = make(tmp); c = a.runner.cloud
    check("nobody connected: the brief says nothing", c.brief() == "" and not c.helpers())
    c.d = {"kaggle": {"on": True, "cycles": 1.0}, "colab": {"on": True, "eevee": .4}}
    check("a quarter here, the rest for the helpers", "a quarter" in c.brief() and "Kaggle and Google Colab" in c.brief() and '"{blend}"' in c.brief())
    c.d["colab"] = {"on": True, "why": "no"}; check("a helper that showed nothing is not used", c.helpers() == ["kaggle"] and "a quarter" in c.brief())
    home = tmp / "film"; p = home / "cloud" / "pack"; p.mkdir(parents=True); (p / "scene.py").write_text("x"); (p / "my_token.txt").write_text("k"); (p / ".env").write_text("k")
    print("what may be asked")
    good = {"engine": "blender", "minutes": 10, "shots": [SHOT(1), SHOT(2)]}
    check("a good one", len(c.check(good, home)["shots"]) == 2)
    check("enough time for all shots, never over 90 minutes", c.check({**good, "minutes": 25, "shots": [SHOT(i) for i in range(13)]}, home)["minutes"] == 88 and c.check({**good, "shots": [SHOT(i) for i in range(30)]}, home)["minutes"] == 90)
    for what, bad in {"no shots": {"engine": "blender", "shots": []}, "another program": {"engine": "blender", "shots": [{**SHOT(1), "run": ["curl", "x"]}]}, "a file elsewhere": {"engine": "blender", "shots": [{**SHOT(1), "file": "../x.mp4"}]}, "twice the same": {"engine": "web", "shots": [SHOT(1), SHOT(1)]}, "a strange id": {"engine": "web", "shots": [{**SHOT(1), "id": "a/b"}]}}.items():
        try: c.check(bad, home); check(what + " is refused", False)
        except ValueError: check(what + " is refused", True)
    f = tmp / "pack.bin"; C.pack(p, c.check(good, home), f); names = zipfile.ZipFile(f).namelist()
    check("the pack has the scene and the kit, and no keys", "pack/scene.py" in names and any(n.endswith("scripts/blend.py") for n in names) and not any("token" in n or ".env" in n for n in names), names)

    print("beside a maker")
    c.d = {"kaggle": {"on": True, "cycles": 1.0}, "colab": {"on": True, "eevee": .4}}; took = {}
    async def ka(job, folder, out, got):
        took["kaggle"] = [s["id"] for s in job["shots"]]; await asyncio.sleep(.1)
        for s in job["shots"]: (out / f"{s['id']}.mp4").write_bytes(b"v"); got(s["id"])
        return {"state": "done", "done": took["kaggle"], "bad": {}}
    async def co(job, folder, out, got): took["colab"] = [s["id"] for s in job["shots"]]; raise RuntimeError("Colab gave no computer: quota")
    C.RUN = {"kaggle": ka, "colab": co}; t = asyncio.create_task(c.serve(home)); ans = home / "cloud" / "answer.json"
    (home / "cloud" / "ask.json").write_text(json.dumps({**good, "shots": [SHOT(i) for i in range(1, 5)]}))
    for _ in range(100):
        await asyncio.sleep(.1)
        if ans.is_file(): break
    d = json.loads(ans.read_text())
    check("shared out", took == {"kaggle": ["s1", "s3"], "colab": ["s2", "s4"]}, took)
    check("finished ones are there, the rest is said", d["done"] == ["s1", "s3"] and set(d["bad"]) == {"s2", "s4"} and (home / "cloud" / "done" / "s3.mp4").is_file(), d)
    async def full(*x): raise RuntimeError(C.FULL)
    keep, C.RUN = C.RUN, {"kaggle": full, "colab": lambda job, p, o, g: co2(job, g)}; rest0, c.d["colab"]["rest"] = c.d["colab"].get("rest"), 0
    async def co2(job, g): [g(s["id"]) for s in job["shots"]]; return {"state": "done", "bad": {}}
    (home / "cloud" / "x").mkdir(exist_ok=True); await c._share({"engine": "blender", "minutes": 5, "shots": [{"id": f"s{n}"} for n in range(1, 5)]}, home / "cloud" / "x"); a_ = json.loads((home / "cloud" / "x" / "answer.json").read_text())
    check("no free card at Kaggle: the other one takes its shots too", a_ == {"done": ["s1", "s2", "s3", "s4"], "bad": {}} and "kaggle" in c.helpers(), a_); C.RUN = keep; c.d["colab"]["rest"] = rest0
    check("a helper without free hours rests", c.helpers() == ["kaggle"])
    (home / "cloud" / "ask.json").write_text("{oops")
    for _ in range(100):
        await asyncio.sleep(.1)
        if "why" in (ans.read_text() if ans.is_file() else ""): break
    check("a broken wish is explained", "why" in json.loads(ans.read_text())); ended = []
    async def slow(*x):
        try: await asyncio.sleep(60)
        finally: ended.append(1)
    C.RUN = {"kaggle": slow}; (home / "cloud" / "ask.json").write_text(json.dumps(good)); await asyncio.sleep(4); (home / "cloud" / "stop.txt").write_text("x"); await asyncio.sleep(2.5); check("stop.txt lets them go", ended == [1])
    t.cancel(); await asyncio.gather(t, return_exceptions=True)

    print("Kaggle and Colab, step by step, with stand-in tools")
    said, real_sleep = [], asyncio.sleep
    async def call(args, seconds=120, cwd=None, feed=None):
        x = " ".join(args[1:]); said.append(x)
        if x == "config view": return 0, "Configuration values\n- username: bo\n- path: None"
        if x.startswith("datasets status"): return 0, "ready"
        if x.startswith("kernels push"):
            m = json.loads((Path(args[4]) / "kernel-metadata.json").read_text()); check("the script is private, with card and internet", m["is_private"] == m["enable_gpu"] == m["enable_internet"] == "true" and (Path(args[4]) / "worker.py").is_file()); return 0, "Kernel version 1 successfully pushed."
        if x.startswith("kernels status"): return 0, 'bo/x has status "KernelWorkerStatus.COMPLETE"'
        if x.startswith("kernels output"): b = Path(args[5]) / "out"; b.mkdir(parents=True); (b / "s1.mp4").write_bytes(b"v"); (b / "report.json").write_text('{"state": "done", "done": ["s1"], "bad": {"s2": "no"}}'); return 0, "ok"
        if args[0] == "cmdkey": return 0, "Target: google-colab-cli"
        if x.startswith("download"): Path(args[5]).write_bytes(b"v"); return 0, "ok"
        if x.startswith("exec") and "REPORT" in (feed or ""): return 0, 'REPORT {"state": "done", "done": ["s2"], "bad": {}}\n'
        return 0, "ok"
    C.call = call; asyncio.sleep = lambda s, *r: real_sleep(0); o = tmp / "o"; o.mkdir(); got = []
    r = await C.on_kaggle(c.check(good, home), p, o, got.append); check("Kaggle: film back, its own things removed", got == ["s1"] and r["bad"] == {"s2": "no"} and sum("delete bo/jan-" in x for x in said) == 2, said)
    said.clear(); got.clear(); r = await C.on_colab(c.check(good, home), p, o, got.append); check("Colab: film back, computer let go", got == ["s2"] and said[-1].startswith("stop -s jan-"), said)
    asyncio.sleep = real_sleep
    await a.shutdown(); print("\nall passed" if not BAD else f"\n{len(BAD)} FAILED: {BAD}"); sys.exit(bool(BAD))


asyncio.run(main())
