"""Real use of the everyday tools, several cases each, in a throw-away folder.

    python tests/test_tools.py            everything
    python tests/test_tools.py records    one file from tests/cases
"""
import asyncio
import inspect
import json
import sys
import tempfile
import time
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_deep as td                      # noqa: E402


async def main() -> int:
    tmp = Path(tempfile.mkdtemp(prefix="jan-tools-"))
    a = td.make(tmp)
    (tmp / "work").mkdir()
    a.cfg.set("permissions.allow_roots", [str(tmp)])
    from assistant.brain.heart import Heart
    from assistant.brain.persona import Persona
    a.persona = Persona(a)
    a.heart = Heart(a)
    here, bad, n, slow = str(tmp / "work").replace("\\", "/"), 0, 0, []
    which = sys.argv[1:] or ["tools", "records"]
    for ln in [x for w in which for x in (ROOT / f"tests/cases/{w}.jsonl").read_text(encoding="utf-8").splitlines()]:
        if not ln.strip() or ln[0] == "#":
            continue
        name, args, want = json.loads(ln.replace("{T}", here))
        n += 1
        t0 = time.time()
        try:
            # The handler itself: approvals are tested elsewhere and stay on.
            h = a.tools.get(name).handler
            r = await asyncio.wait_for(h(**args) if inspect.iscoroutinefunction(h) else asyncio.to_thread(h, **args), 25)
            if inspect.isawaitable(r):
                r = await r
            got = str(getattr(r, "content", r))
        except Exception as e:
            got = f"CRASH {type(e).__name__}: {e}"
        if time.time() - t0 > 3:
            slow.append(f"{name} {time.time() - t0:.0f}s")
        if want.lower() not in got.lower() or got.startswith("CRASH") or not got.strip() and want:
            bad += 1
            print(f"  FAIL {name} {json.dumps(args, ensure_ascii=False)[:110]} => wanted {want!r}, got {got[:200]!r}".replace(here, "{T}"))
    print(f"{n - bad} of {n} cases right" + (f"; slow: {slow}" if slow else ""))
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
