"""Five or more ways of asking for each everyday thing: is the right ability offered to the model?

    python tests/test_say.py
"""
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_deep as td                                  # noqa: E402
from assistant.brain.toolselect import select           # noqa: E402
from assistant.brain.triage import triage               # noqa: E402

SETS = ("say", "say_new", "say_third", "say_fourth")


def main() -> int:
    a = td.make(Path(tempfile.mkdtemp(prefix="jan-say-")))
    n = miss = 0
    known = set(a.tools.names())
    from assistant.brain import meaning
    ghosts = {t for _rx, ts in meaning._WANTS for t in ts} - known
    if ghosts:
        print("  no such ability:", *sorted(ghosts))
    for ln in [x for f in sys.argv[1:] or SETS for x in [f"#= {f}"] + (ROOT / f"tests/cases/{f}.txt").read_text(encoding="utf-8").splitlines()]:
        if ln.startswith("#= "):
            print(ln[3:])
        if not ln.strip() or ln[0] == "#":
            continue
        want, *asked = [x.strip() for x in ln.split(" | ")]
        good = set(want.split()) & known
        if not good:
            print("  no such tools:", want)
        for q in asked:
            n += 1
            got = select(a.tool_index, a.tools._tools, q, hinted=triage(q).tools)
            if not good & got:
                miss += 1
                print(f"  MISS {min(good, default='?')}: {q}")
    print(f"{n - miss} of {n} requests get the right ability offered")
    return 1 if miss > n * .02 else 0


if __name__ == "__main__":
    raise SystemExit(main())
