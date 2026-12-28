"""python tests/exam/goal.py <out folder>   One big goal from start to end, in a throw-away Jan. Nothing is approved."""
import asyncio, json, os, re, sys, time, zipfile
from pathlib import Path
sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).parent)]
GOAL = ("Compare the free plans of GitHub Pages, Netlify and Cloudflare Pages for my school startup. Look up the current limits (traffic per month, builds, size of a file or site) on their own web pages. "
        "Our site has 50,000 visits a month with 2 MB each, so work out the traffic and say for each host whether it fits. Make compare.xlsx (one row per host, with the page each number comes from), "
        "compare.html (one offline page for my phone with the table and a clear recommendation) and pitch.pptx with exactly 5 slides that explains the choice to my teammates.")


async def main(base: Path):
    from assistant.kernel.config import load_config
    from assistant.kernel.kernel import Assistant
    home = base / "jan"; cfg = load_config()
    for k, s in (("paths.logs", "logs"), ("paths.vault", "vault"), ("paths.skills", "skills"), ("paths.jobs", "docs")):
        (home / s).mkdir(parents=True, exist_ok=True); cfg.set(k, str(home / s))
    cfg.set("paths.db", str(home / "logs/a.db")); cfg.set("paths.context_sources", []); cfg.set("permissions.auto_approve", False)
    cfg.set("permissions.allow_roots", [str(home / "docs")]); cfg.set("scheduler.enabled", False); cfg.set("brain.duo.force", True); cfg.set("voice.enabled", False)
    a = Assistant(cfg); a.live = True; a.ask_approval = None
    for n in list(a.tools._tools):
        if re.match(r"desktop_|do_on_screen|click|type_|press|scroll|drag|focus_window|open_|media_|close_|show_|notify|speak", n): a.tools._tools.pop(n)
    t, log, emit = time.time(), (base / "trace.txt").open("w", encoding="utf-8"), a.bus.emit

    def spy(e, **k):
        v = str(getattr(e, "value", e)).lower()
        s = (f"CALL {k.get('name')} {json.dumps(k.get('arguments'), ensure_ascii=False, default=str)[:600]}" if "tool_call" in v else f"   -> {'ok' if k.get('ok') else 'FAIL'} {str(k.get('text'))[:300]!r}" if "tool_result" in v
             else f"== {k.get('describe')}" if k.get("describe") else f"CHAT {k['text']}" if k.get("later") else f". {str(k.get('text'))[:200]}" if k.get("text") and ("status" in v or "error" in v) else "")
        if s: log.write(f"[{time.time() - t:.0f}s] {s}\n"); log.flush()
        return emit(e, **k)
    a.bus.emit = spy
    from assistant.missions.runner import MissionRunner
    a.missions = a.ctx.missions = MissionRunner(a)
    m = await a.missions.launch(GOAL, 1)
    while (m := a.missions.get(m.id)).active and time.time() - t < 900: await asyncio.sleep(1)
    await asyncio.sleep(1)
    w, bad = a.ctx.bench.home, []
    import openpyxl
    try:
        rows = [r for r in openpyxl.load_workbook(w / "compare.xlsx").active.iter_rows(values_only=True) if any(r)]
        txt = " ".join(str(c) for r in rows for c in r)
        if not all(h in txt for h in ("GitHub", "Netlify", "Cloudflare")): bad.append("xlsx: hosts missing")
        if len(re.findall(r"https?://", txt)) < 3: bad.append("xlsx: sources missing")
        print("xlsx:", *rows[:5], sep="\n  ")
    except Exception as e: bad.append(f"xlsx {e}")
    try:
        n = len([x for x in zipfile.ZipFile(w / "pitch.pptx").namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", x)])
        if n != 5: bad.append(f"{n} slides")
    except Exception as e: bad.append(f"pptx {e}")
    h = (w / "compare.html").read_text("utf-8") if (w / "compare.html").exists() else ""
    if "Netlify" not in h or not re.search(r"\b(?:100|97\.\d+|98)\s*(?:GB|GiB)|100,000", h): bad.append("html: missing or without the traffic")
    print(f"{m.status} after {time.time() - t:.0f} s, {m.phase}\n"); print("\n".join(e["text"][:300] for e in m.log)); print("\nREPORT\n" + m.report); print("\nWRONG:" if bad else "\nALL RIGHT", bad or "")
    await a.ctx.browser.close(); sys.stdout.flush(); os._exit(0)
base = Path(sys.argv[1]).resolve(); base.mkdir(parents=True, exist_ok=True)
asyncio.run(main(base))
