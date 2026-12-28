"""Command line entry point.

    python -m assistant                 open the desktop app (window + tray + hotkey)
    python -m assistant cli             a plain terminal prompt (works anywhere)
    python -m assistant tui             the full-screen terminal UI
    python -m assistant ask "..."       one-shot, prints the answer
    python -m assistant setup           pick a provider and name, write config
    python -m assistant health          what is wired up
    python -m assistant doctor          diagnose a broken install
    python -m assistant index           re-scan notes and context
    python -m assistant bootstrap       build the starter vault from your data
    python -m assistant agents          list headless agents
    python -m assistant commands        list instant desktop commands
    python -m assistant enrol-voice     record a voiceprint for speaker lock
    python -m assistant serve           local control API on 127.0.0.1
    python -m assistant service         background mode: tray only, no window
    python -m assistant autostart on    start automatically at login
    python -m assistant mission "..."   start a background mission and exit
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys


def _force_utf8() -> None:
    """Windows consoles default to cp1252, which crashes on the first emoji or
    box-drawing character coming out of the owner's own notes. Learned the hard
    way during the first index run."""
    os.environ.setdefault("PYTHONIOENCODING", "utf-8")
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:
            pass


def main(argv: list[str] | None = None) -> int:
    _force_utf8()
    from .kernel.quiet import install
    install()                    # no terminal windows on the taskbar
    words = sys.argv[1:] if argv is None else argv
    if words[:1] == ["open-files"]:
        return _open_files(words[1:])
    ap = argparse.ArgumentParser(prog="assistant", description=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--preset", help="config preset from config/presets/")
    sub = ap.add_subparsers(dest="cmd")

    p_ask = sub.add_parser("ask", help="one-shot question")
    p_ask.add_argument("text", nargs="+")
    p_ask.add_argument("--json", action="store_true", help="emit the event stream as NDJSON")

    sub.add_parser("setup", help="interactive first-run setup")
    sub.add_parser("health", help="show subsystem status")
    sub.add_parser("doctor", help="diagnose problems")
    p_hear = sub.add_parser("hear", help="what Jan makes of a recording: words, and whether it was called")
    p_hear.add_argument("file")
    p_cf = sub.add_parser("check-features", help="run every feature's own example and list what fails")
    p_cf.add_argument("share", nargs="?", default="1/1", help="offline share such as 1/3, or 'online'")
    sub.add_parser("index", help="re-scan notes and context sources")
    sub.add_parser("bootstrap", help="create the starter vault from your existing data")
    sub.add_parser("agents", help="list headless coding agents")
    sub.add_parser("commands", help="list instant desktop commands")
    sub.add_parser("enrol-voice", help="record a voiceprint")
    p_serve = sub.add_parser("serve", help="run the local control API")
    p_serve.add_argument("--port", type=int, default=0)

    sub.add_parser("tui", help="full-screen terminal UI")
    p_cli = sub.add_parser("cli", help="plain terminal prompt (works over SSH)")
    p_cli.add_argument("--quiet", action="store_true", help="hide live activity lines")
    p_gui = sub.add_parser("gui", help="desktop app (default)")
    p_gui.add_argument("--port", type=int, default=0)
    p_gui.add_argument("--minimised", action="store_true", help="start in the tray")
    p_svc = sub.add_parser("service", help="background mode: tray only, no window")
    p_svc.add_argument("--port", type=int, default=0)
    p_auto = sub.add_parser("autostart", help="run at login")
    p_auto.add_argument("state", choices=["on", "off", "status"], nargs="?", default="status")
    p_mis = sub.add_parser("mission", help="start a background mission and exit")
    p_mis.add_argument("goal", nargs="+")
    sub.add_parser("missions", help="list missions")
    p_wf = sub.add_parser("workflow", help="run a saved workflow")
    p_wf.add_argument("name")
    p_wf.add_argument("--dry-run", action="store_true")

    args = ap.parse_args(argv)

    if args.cmd == "setup":
        from .setup_wizard import run_setup
        return run_setup()
    if args.cmd == "doctor":
        from .doctor import run_doctor
        return run_doctor()
    if args.cmd == "hear":
        from .kernel.config import load_config
        return _hear(args.file, str(load_config().name))
    if args.cmd == "check-features":
        return _check_features(args.share)
    if args.cmd == "autostart":
        from .autostart import autostart
        return autostart(args.state)
    if args.cmd == "commands":
        from .desktop.tier1_commands import describe
        print("Instant commands (matched locally, no model, ~2 microseconds):")
        for line in describe():
            print("  " + line)
        return 0

    from .kernel.kernel import Assistant
    a = Assistant(preset=args.preset)

    if args.cmd == "health":
        asyncio.run(a.start(reindex=False))
        print(json.dumps(a.health(), indent=2))
        return 0
    if args.cmd == "index":
        print(json.dumps(a._reindex(), indent=2))
        a.vault.build_map()
        print("map rebuilt")
        return 0
    if args.cmd == "bootstrap":
        from .vault_ctx.importer import bootstrap
        print(bootstrap(a))
        return 0
    if args.cmd == "agents":
        for row in a.runner.catalogue():
            mark = "available" if row["available"] else "missing  "
            print(f"{mark}  {row['name']:12} {row['description']}")
        return 0
    if args.cmd == "enrol-voice":
        from .voice.enrol import run_enrol
        return run_enrol(a)
    if args.cmd == "serve":
        from .ui.server import serve
        port = args.port or int(a.cfg.get("ui.control_port", 8787))
        return asyncio.run(serve(a, port))
    if args.cmd == "ask":
        return _one_shot(a, " ".join(args.text), getattr(args, "json", False))
    if args.cmd == "mission":
        return _start_mission(a, " ".join(args.goal))
    if args.cmd == "missions":
        return _list_missions(a)
    if args.cmd == "workflow":
        return _run_workflow(a, args.name, args.dry_run)

    if args.cmd == "cli":
        from .ui.cli import run_cli
        try:
            return asyncio.run(run_cli(a, show_events=not args.quiet))
        except KeyboardInterrupt:
            return 130

    if args.cmd == "tui":
        from .ui.tui import AssistantTUI
        AssistantTUI(a).run()
        return 0

    # default, and `gui` / `service`: the desktop application
    from .gui.app import DesktopApp
    minimised = args.cmd == "service" or getattr(args, "minimised", False)
    try:
        return DesktopApp(a, port=getattr(args, "port", 0),
                          start_minimised=minimised).run()
    except ImportError as e:
        print(f"The desktop UI needs pywebview: pip install pywebview pystray\n({e})")
        print("Falling back to the terminal UI.")
        from .ui.tui import AssistantTUI
        AssistantTUI(a).run()
        return 0


def _start_mission(a, goal: str) -> int:
    """Fire a mission and exit. It is picked up by whichever instance runs
    next, because mission state lives in SQLite rather than in memory."""
    async def go() -> int:
        await a.start(reindex=False)
        m = await a.missions.launch(goal)
        print(f"mission [{m.id}] accepted: {goal}")
        print("It will run when the assistant is running "
              "(`assistant service` keeps it going in the background).")
        await a.shutdown()
        return 0
    return asyncio.run(go())


def _list_missions(a) -> int:
    from .missions.mission import MissionStore
    from pathlib import Path as _P
    store = MissionStore(_P(str(a.cfg.get("paths.db"))))
    ms = store.all()
    if not ms:
        print("no missions yet")
    for m in ms:
        print(m.summary())
    store.close()
    return 0


def _run_workflow(a, name: str, dry: bool) -> int:
    from .workflows.store import WorkflowStore
    async def go() -> int:
        await a.start(reindex=False)
        async def deny(preview: str, code: str) -> bool:
            print(f"[needs approval, refused in CLI mode]\n{preview}", file=sys.stderr)
            return False
        a.ask_approval = deny
        res = await WorkflowStore(a).run(name, dry_run=dry)
        print(json.dumps(res, indent=2, default=str))
        await a.shutdown()
        return 0 if res.get("ok") else 1
    return asyncio.run(go())


def _hear(file: str, name: str) -> int:
    import time
    import av
    import numpy as np
    from .voice.ears import Ears
    from .voice.stt import SpeechToText
    from .voice.wake import called
    rs = av.AudioResampler(format="flt", layout="mono", rate=16000)
    with av.open(file) as f:
        x = np.concatenate([p.to_ndarray().ravel() for fr in f.decode(audio=0) for p in rs.resample(fr)])
    t = time.time()
    stt = SpeechToText()
    print(f"{stt.engine} ready in {time.time() - t:.1f} s")
    ears, n = Ears(), 0
    for seg in ears.feed(np.pad(x, 16000)):
        n += 1
        t = time.time()
        text = stt.transcribe((seg * 32767).astype(np.int16).tobytes())
        woken, rest = called(text, name)
        print(f"{text!r} -> {'called: ' + repr(rest) if woken else 'not for ' + name} ({time.time() - t:.2f} s)")
    if not n:
        print("no speech found")
    return 0


def _open_files(pids: list[str]) -> int:
    """For program_open_files: run on its own because psutil can freeze here."""
    import json
    import psutil
    out = {}
    for p in pids:
        try:
            out[p] = [f.path for f in psutil.Process(int(p)).open_files()]
        except (psutil.Error, OSError, ValueError):
            out[p] = []
    print(json.dumps(out), flush=True)
    return 0


def _check_features(share: str) -> int:
    """Works in the packaged app too, where a library left out of the build would show."""
    import faulthandler
    import warnings
    from concurrent.futures import ThreadPoolExecutor
    from .caps import core
    # If a check hangs, say where every thread is and stop, rather than wait for ever.
    faulthandler.dump_traceback_later(int(os.environ.get("JAN_CHECK_LIMIT", "170")), exit=True)
    from .caps.catalogue import load_all
    warnings.filterwarnings("ignore")
    load_all()
    names = [n for n, c in core.CAPS.items() if (c.group in core.ONLINE) == (share == "online")]
    if "/" in share:
        i, n = map(int, share.split("/"))
        names = names[i - 1::n]
    with ThreadPoolExecutor(16) as ex:
        bad = [b for r in ex.map(lambda k: core.check_all(names[k::16]) if names[k::16] else [], range(16)) for b in r]
    bad = core.check_all([b.split(":")[0] for b in bad]) if bad else []
    faulthandler.cancel_dump_traceback_later()
    skipped = sum(core.CAPS[n].want is None for n in names)
    print("\n".join(bad))
    print(f"{len(names) - skipped - len(bad)} work, {len(bad)} do not, {skipped} are never run because they change or publish things")
    return 1 if bad else 0


def _one_shot(a, text: str, as_json: bool) -> int:
    async def go() -> int:
        if as_json:
            a.bus.on(lambda ev: print(ev.to_json(), flush=True))
        else:
            # Non-interactive: auto-deny anything needing approval rather than
            # hanging on a prompt nobody can answer. Opensky's lesson about
            # piped approval, applied to ourselves.
            a.bus.on(lambda ev: None)
        async def deny(preview: str, code: str) -> bool:
            print(f"[needs approval, refused in one-shot mode]\n{preview}", file=sys.stderr)
            return False
        a.ask_approval = deny
        await a.start()
        answer = await a.ask(text)
        if not as_json:
            print(answer)
        await a.shutdown()
        return 0
    try:
        return asyncio.run(go())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
