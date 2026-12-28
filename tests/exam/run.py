"""python tests/exam/run.py <out folder> [task ...]   One Jan per task in a throw-away folder. Nobody approves anything:
whatever needs the owner's yes is refused, and results stay on the sealed workbench."""
import asyncio, json, os, re, sys, time, warnings
from pathlib import Path
warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).parent)]
from tasks import T


async def one(name, base: Path):
    from assistant.kernel.config import load_config
    from assistant.kernel.kernel import Assistant
    d, home = base / name / "work", base / name / "jan"; d.mkdir(parents=True)
    cfg = load_config()
    for k, s in (("paths.logs", "logs"), ("paths.vault", "vault"), ("paths.skills", "skills"), ("paths.jobs", "docs")):
        (home / s).mkdir(parents=True, exist_ok=True); cfg.set(k, str(home / s))
    cfg.set("paths.db", str(home / "logs/a.db")); cfg.set("paths.context_sources", [])
    cfg.set("permissions.auto_approve", False); cfg.set("permissions.allow_roots", [str(home / "docs")])
    cfg.set("scheduler.enabled", False); cfg.set("brain.duo.force", True)
    a = Assistant(cfg); a.live = True; a.ask_approval = None
    # The owner's screen, mouse and sound are not touched by an exam.
    for n in list(a.tools._tools):
        if re.match(r"desktop_|do_on_screen|click|type_|press|scroll|drag|focus_window|open_|media_|close_|show_|notify|speak", n):
            a.tools._tools.pop(n)
    said, trace, emit = [], [], a.bus.emit
    t = time.time()

    def spy(e, **k):
        v = str(getattr(e, "value", e)).lower()
        if "tool_call" in v:
            trace.append(f"[{time.time() - t:.0f}s] CALL {k.get('name')} {json.dumps(k.get('arguments'), ensure_ascii=False, default=str)[:900]}")
        elif "tool_result" in v:
            trace.append(f"   -> {'ok' if k.get('ok') else 'FAIL'} {str(k.get('text'))[:400]!r}")
        elif k.get("later"):
            said.append(k["text"])
        elif k.get("text") and ("status" in v or "error" in v):
            trace.append(f"[{time.time() - t:.0f}s] . {str(k['text'])[:200]}")
        return emit(e, **k)
    a.bus.emit = spy
    ask, make, check = T[name]
    make(d)
    limit = float(os.environ.get("EXAM_S", "300"))
    first = await a.ask(ask.format(d=d))
    t1 = time.time() - t
    while (a.duo.works or a.duo.jobs or a.duo.queue) and time.time() - t < limit:
        await asyncio.sleep(.3)
    while any(x.get_name() == "hands-result" for x in asyncio.all_tasks()) and time.time() - t < limit + 20:
        await asyncio.sleep(.2)                   # the answer is still being told
    late = bool(a.duo.works or a.duo.jobs)
    a.duo.stop(); await asyncio.sleep(.5)
    ans, secs, loop = "\n".join([first, *said]), time.time() - t, asyncio.get_running_loop()
    bench = getattr(a.ctx, "bench", None)
    w = bench.home if bench else home / "docs"
    py = lambda code: asyncio.run_coroutine_threadsafe(bench.run(code, [], "exam", 30), loop).result(60)["out"].strip() if bench else ""
    try:
        bad = await asyncio.to_thread(check, d, w, ans, py)
    except Exception as e:
        bad = [f"checker: {type(e).__name__}: {str(e)[:200]}"]
    if late:
        bad.append("not finished in time")
    calls = sum(" CALL " in x for x in trace)
    (base / f"{name}.json").write_text(json.dumps({"task": name, "ok": not bad, "bad": bad, "secs": round(secs), "first": round(t1, 1), "calls": calls, "answer": ans}, indent=1, ensure_ascii=False), encoding="utf-8")
    (base / f"{name}.trace.txt").write_text("\n".join([*trace, "", ans]), encoding="utf-8")
    print(f"{'PASS' if not bad else 'FAIL'} {name:<10} {secs:5.0f}s {calls:3} calls  {'; '.join(bad)[:230]}", flush=True)
    await a.ctx.browser.close()


if __name__ == "__main__":
    base = Path(sys.argv[1]).resolve(); base.mkdir(parents=True, exist_ok=True)
    names = sys.argv[2:] or list(T)
    if len(names) == 1:
        asyncio.run(one(names[0], base)); os._exit(0)
    import subprocess
    from concurrent.futures import ThreadPoolExecutor, as_completed
    with ThreadPoolExecutor(int(os.environ.get("EXAM_N", "3"))) as ex:
        for f in as_completed([ex.submit(subprocess.run, [sys.executable, __file__, str(base), n], capture_output=True, text=True, encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}) for n in names]):
            print(f.result().stdout.strip() or f.result().stderr[-600:], flush=True)
    res = [json.loads(p.read_text(encoding="utf-8")) for p in base.glob("*.json")]
    print(f"{sum(r['ok'] for r in res)} of {len(res)} passed")
