"""The whole-job writing skills: each must be offered when it is asked for by what it does, in five wordings.

    python tests/test_skillpick.py
"""
import re
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_deep as td                                  # noqa: E402
from assistant.brain.toolselect import select           # noqa: E402

a = td.make(Path(tempfile.mkdtemp(prefix="jan-skills-")))
jobs = {n: t for n, t in a.tools._tools.items() if getattr(t, "job", False)}
FORMS = ("{}", "can you help me with this: {}", "i need {}", "please make {} for me", "jan, {} about my school project")
n = miss = 0
lost = {}
for name, t in jobs.items():
    about = re.split(r"[.:;(]", t.description or name)[0].strip().lower()
    for f in FORMS:
        n += 1
        if name not in select(a.tool_index, a.tools._tools, f.format(about)):
            miss += 1
            lost.setdefault(name, []).append(f.format(about)[:90])
always = [k for k, v in lost.items() if len(v) == len(FORMS)]
print(f"{len(jobs)} skills, {n - miss} of {n} wordings bring up the right one; never found: {len(always)}")
for k in always[:12]:
    print("  ", k, "|", lost[k][0])
empty = [k for k, t in jobs.items() if len(t.description or "") < 20]
print("without a proper description:", empty[:10] or "none")
raise SystemExit(miss > n * .05)
