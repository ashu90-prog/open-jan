"""At least four more worked cases for each exact ability, on top of its built-in example.

    python tests/test_exact.py            everything
    python tests/test_exact.py 1/6        one share, to run several side by side
"""
import ast
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.caps import catalogue, core      # noqa: E402


class Shelf(dict):
    _tools = property(lambda s: s)

    def add(self, t):
        self[t.name] = t.handler


def value(text: str, want: str):
    if want in ("number", "integer", "boolean"):
        return ast.literal_eval(text)
    return text.replace("\\n", "\n")


def main() -> int:
    shelf = Shelf()
    catalogue.register_caps(shelf, types.SimpleNamespace(cfg={"paths.logs": str(ROOT / "logs")}))
    rows = [ln for f in sorted((ROOT / "tests/cases").glob("exact*.txt"))
            for ln in f.read_text(encoding="utf-8").splitlines() if ln.strip() and ln[0] != "#"]
    if len(sys.argv) > 1:
        i, n = map(int, sys.argv[1].split("/"))
        rows = rows[i - 1::n]
    bad, core.TRIAL.on = 0, True
    for row in rows:
        left, want = row.rsplit("=>", 1)
        name, *given = (x.strip() for x in left.split(" ~ "))
        c = core.CAPS.get(name)
        if c is None:
            print(f"  FAIL {name}: there is no such ability")
            bad += 1
            continue
        want = want.strip().replace("\\n", "\n")
        props = c.params()["properties"]
        try:
            kw = {k: value(v, p["type"]) for (k, p), v in zip(props.items(), given)}
            got = str(shelf[name](**kw).content)
        except Exception as e:
            got = f"{type(e).__name__}: {e}"
        if want.lower() not in got.lower():
            bad += 1
            print(f"  FAIL {left.strip()} => wanted {want!r}, got {got[:230]!r}")
    print(f"{len(rows) - bad} of {len(rows)} cases right")
    return 1 if bad else 0


if __name__ == "__main__":
    raise SystemExit(main())
