"""'What's scheduled on friday' answers with that weekday only. Touches nothing real.

    python tests/grown/test_1228124451a54a.py
"""
from __future__ import annotations

import sys
import types
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from assistant.scheduler import ahead as look                      # noqa: E402
from assistant.scheduler.plan import Plan                          # noqa: E402

BAD: list[str] = []


def check(what: str, ok, detail="") -> None:
    print(f"  {'ok  ' if ok else 'FAIL'} {what}" + ("" if ok else f"  {str(detail)[:300]}"))
    if not ok:
        BAD.append(what)


def task(i: str, title: str, at: str, days: list[int]) -> dict:
    return {"id": i, "title": title, "kind": "prompt", "prompt": title, "at": at, "days": days, "date": "", "by": "",
            "channels": [], "per_day": 1, "source": "laptop", "state": "on", "created": 0, "runs": []}


def main() -> int:
    day0 = datetime(2027, 3, 1, 12, 0)                             # a Monday
    plan = types.SimpleNamespace(time=lambda: day0, running=set(),
                                 studio=types.SimpleNamespace(d={"channels": {}}))
    plan.tasks = [task("m", "Monday report", "15:00", [0]), task("f", "Friday backup", "09:00", [4]),
                  task("w", "Wednesday clean", "10:00", [2]), task("t", "Tuesday mail", "11:00", [1])]
    plan.ahead, plan.tell = (lambda days=7: look.ahead(plan, days)), (lambda *a, **k: look.tell(plan, *a, **k))
    plan.out_at, plan._tomorrow = Plan.out_at.__get__(plan), Plan._tomorrow.__get__(plan)

    print("a weekday by name")
    fri = look.heard(plan, "what's scheduled on friday")
    check("friday is understood at all", bool(fri), fri)
    check("only friday is named", fri and "Friday backup" in fri and "Monday report" not in fri and "Wednesday clean" not in fri, fri)
    check("under the day it belongs to", fri and fri.startswith("Friday, 5 March"), fri)
    wed = look.heard(plan, "what is scheduled on wednesday")
    check("wednesday too", wed and "Wednesday clean" in wed and "Friday backup" not in wed, wed)
    mon = look.heard(plan, "what's scheduled on monday")
    check("today counts as that weekday", mon and "Monday report" in mon and mon.startswith("Next, in"), mon)

    print("the old answers still work")
    check("tomorrow only", look.heard(plan, "what's scheduled tomorrow").startswith("Tomorrow"))
    check("a week shows more than one day", "Friday backup" in look.heard(plan, "what's scheduled this week"))
    check("not a question about this", look.heard(plan, "what's on my calendar on friday") is None)
    return 1 if BAD else 0


if __name__ == "__main__":
    code = main()
    print("FAILED: " + ", ".join(BAD) if BAD else "all ok")
    sys.exit(code)
