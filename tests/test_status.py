"""Every look-only ability that needs no input, run once on this PC in a throw-away profile.

    python tests/test_status.py [share, like 1/3] [all]

It shows what is empty, broken or slow. What was read is never printed, only
messages that look like a fault, because the answers are about this person's PC.
"""
import asyncio
import inspect
import re
import sys
import tempfile
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_deep as td                      # noqa: E402
from assistant.caps import core             # noqa: E402

# These change something the owner may be using, open a window, or ring a phone.
LEAVE = set("""empty_clipboard clipboard_watch call_me browser_close browser_links browser_read browser_screenshot trim_memory workspace_reset
 scan_lan disk_write_test speed_test find_personal_files watch_downloads jan_computer start_study stop_study study_timer stopwatch connect_four
 record_screen screen_measure pick_colour lost_phone_steps bookmarks_dead links_dead internet_drops""".split())
ODD = re.compile(r"traceback|\w+Error\b|exception|NoneType|not recognized|access is denied|\bnan\b|object at 0x|could not read that input", re.I)


async def main() -> int:
    a = td.make(Path(tempfile.mkdtemp(prefix="jan-status-")))
    from assistant.brain.heart import Heart
    from assistant.brain.persona import Persona
    a.persona = Persona(a)
    a.heart = Heart(a)
    share = next((x for x in sys.argv[1:] if "/" in x), "1/1")
    i, k = map(int, share.split("/"))
    todo = []
    for n in a.tools.names():
        t = a.tools.get(n)
        tier = getattr(t.tier, "value", t.tier)
        formula = n in core.CAPS and (t.parameters or {}).get("properties", {}).get("find") is not None
        if tier == "safe" and not (t.parameters or {}).get("required") and n not in LEAVE and not formula:
            todo.append(n)
    todo = todo[i - 1::k]
    gate, bad, slow, odd = asyncio.Semaphore(4), [], [], []

    async def one(n):
        async with gate:
            h, t0 = a.tools.get(n).handler, time.time()
            try:
                r = await asyncio.wait_for(h() if inspect.iscoroutinefunction(h) else asyncio.to_thread(h), 20)
                if inspect.isawaitable(r):
                    r = await r
                got = str(getattr(r, "content", r) or "")
            except asyncio.TimeoutError:
                return bad.append(f"{n}: still running after 20 s")
            except Exception as e:
                return bad.append(f"{n}: {type(e).__name__}: {str(e)[:150]}")
            if time.time() - t0 > 6:
                slow.append(f"{n} {time.time() - t0:.0f}s")
            if not got.strip():
                bad.append(f"{n}: empty answer")
            elif ODD.search(got[:3000]):
                m = ODD.search(got)
                odd.append(f"{n}: ...{got[max(0, m.start() - 60):m.end() + 60]!r}")
    await asyncio.gather(*(one(n) for n in todo))
    for x in sorted(bad):
        print("  FAIL", x)
    for x in sorted(odd):
        print("  LOOK", x)
    print(f"{len(todo) - len(bad)} of {len(todo)} answered; slow: {', '.join(slow) or 'none'}")
    sys.stdout.flush()
    import os
    os._exit(1 if bad else 0)


if __name__ == "__main__":
    asyncio.run(main())
