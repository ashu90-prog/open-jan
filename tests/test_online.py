"""Abilities that ask the internet, on several inputs each: four good ones and one it should turn down.

    python tests/test_online.py [share, like 1/4]      (needs the internet, so it is not part of a release)
"""
import inspect
import re
import sys
import time
import types
import warnings
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.caps import catalogue, core      # noqa: E402

shelf = types.SimpleNamespace(_tools={}, tool=lambda *a, **k: (lambda f: f))
try:
    catalogue.register_caps(shelf, types.SimpleNamespace(cfg={"paths.logs": str(ROOT / "logs")}))
except Exception as e:
    print("shelf:", e)


def cast(v: str, like):
    if v in ("true", "false"):
        return v == "true"
    t = str(like.annotation)
    return int(v) if "int" in t else float(v) if "float" in t else v


def one(job):
    name, raw, good = job
    fn, t0 = core.CAPS[name].fn, time.time()
    ps = list(inspect.signature(fn).parameters.values())
    try:
        got, refused = str(fn(*[cast(v, p) for v, p in zip(raw.split("~"), ps)] if raw else [])), False
    except core.Bad as e:
        got, refused = str(e), True
    except Exception as e:
        got, refused = f"CRASH {type(e).__name__}: {e}", True
    return name, raw, good, got, refused, time.time() - t0


jobs = []
for ln in (ROOT / "tests/cases/online.lst").read_text(encoding="utf-8").splitlines():
    if ln[:1] in ("", "#"):
        continue
    ok, _s, no = ln.partition(";;")
    name, *vals = ok.split(";")
    if name not in core.CAPS:
        print("  no such ability:", name)
        continue
    jobs += [(name, v, True) for v in dict.fromkeys(vals)] + ([(name, no, False)] if no else [])
i, n = map(int, (sys.argv[1:] or ["1/1"])[0].split("/"))
names = list(dict.fromkeys(j[0] for j in jobs))[i - 1::n]
jobs = [j for j in jobs if j[0] in names]
odd = 0
with ThreadPoolExecutor(5) as ex:
    for name, raw, good, got, refused, s in ex.map(one, jobs):
        note = "CRASH" if got.startswith("CRASH") or re.search(r"Traceback|NoneType|object at 0x", got) else "refused a good one" if good and refused else \
            "empty" if not got.strip() else "took a bad one" if not good and not refused and len(got) > 160 else f"slow {s:.0f}s" if s > 15 else ""
        if note:
            odd += 1
            print(f"  {note}: {name}({raw}) -> {got[:170]!r}")
print(f"{len(jobs) - odd} of {len(jobs)} fine")
