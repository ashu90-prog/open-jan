"""Solve a formula for whichever value is missing, showing the working.

Each row states one relationship. Given all values but one, the unknown is
isolated by undoing the operations around it -- exactly, and with the
rearranged formula to show for it -- so one row covers every question that can
be asked of it: V from I and R, I from V and R, R from V and I.
"""
from __future__ import annotations

import ast
import math

from .core import Bad, CAPS, Cap, num
from .safe_eval import FUNCS, _ev

INV = {"sqrt": lambda s: (f"({s})**2", None), "exp": lambda s: (f"ln({s})", None),
       "ln": lambda s: (f"exp({s})", None), "log": lambda s: (f"exp({s})", None),
       "log10": lambda s: (f"10**({s})", None), "log2": lambda s: (f"2**({s})", None),
       "sind": lambda s: (f"asind({s})", "the acute angle; 180 minus it also fits"),
       "cosd": lambda s: (f"acosd({s})", None), "tand": lambda s: (f"atand({s})", None),
       "asind": lambda s: (f"sind({s})", None), "acosd": lambda s: (f"cosd({s})", None),
       "atand": lambda s: (f"tand({s})", None), "cbrt": lambda s: (f"({s})**3", None)}


def _has(n: ast.AST, v: str) -> int:
    return sum(isinstance(x, ast.Name) and x.id == v for x in ast.walk(n))


def isolate(left: str, right: str, var: str) -> tuple[str, list[str]] | None:
    """`var = <expression>`, or None when it appears more than once."""
    a, b = ast.parse(left, mode="eval").body, ast.parse(right, mode="eval").body
    if _has(a, var) + _has(b, var) != 1:
        return None
    node, other = (a, right) if _has(a, var) else (b, left)
    notes: list[str] = []
    u = ast.unparse
    while not isinstance(node, ast.Name):
        if isinstance(node, ast.UnaryOp):
            other, node = f"-({other})", node.operand
        elif isinstance(node, ast.Call):
            f = INV.get(node.func.id)
            if f is None or len(node.args) != 1:
                return None
            other, note = f(other)
            if note:
                notes.append(note)
            node = node.args[0]
        elif isinstance(node, ast.BinOp):
            inl = bool(_has(node.left, var))
            k = f"({u(node.right if inl else node.left)})"
            t = type(node.op)
            if t is ast.Add:
                other = f"({other}) - {k}"
            elif t is ast.Mult:
                other = f"({other}) / {k}"
            elif t is ast.Sub:
                other = f"({other}) + {k}" if inl else f"{k} - ({other})"
            elif t is ast.Div:
                other = f"({other}) * {k}" if inl else f"{k} / ({other})"
            elif t is ast.Pow:
                if inl:
                    other = f"({other}) ** (1 / {k})"
                    try:
                        if float(ast.literal_eval(k)) % 2 == 0:
                            notes.append("the negative root fits the algebra too")
                    except (ValueError, SyntaxError):
                        pass
                else:
                    other = f"ln({other}) / ln({k})"
            else:
                return None
            node = node.left if inl else node.right
        else:
            return None
    return ast.unparse(ast.parse(other, mode="eval")), notes


def _numeric(left: str, right: str, var: str, env: dict) -> float:
    la, rb = ast.parse(left, mode="eval"), ast.parse(right, mode="eval")

    def f(x: float) -> float:
        try:
            v = _ev(la, {**env, var: x}) - _ev(rb, {**env, var: x})
            return v if isinstance(v, (int, float)) and v == v else math.nan
        except (ValueError, ArithmeticError):
            return math.nan
    grid = [10 ** (k / 12) for k in range(-108, 181)]
    for pts in (grid, [-g for g in grid]):
        prev, fp = None, math.nan
        for x in pts:
            fx = f(x)
            if fx == 0:
                return x
            if fx == fx and fp == fp and (fx > 0) != (fp > 0):
                lo, hi, flo = prev, x, fp
                for _ in range(200):
                    mid = (lo + hi) / 2
                    fm = f(mid)
                    if fm == 0 or abs(hi - lo) <= abs(mid) * 1e-14:
                        break
                    if (fm > 0) == (flo > 0):
                        lo, flo = mid, fm
                    else:
                        hi = mid
                if abs(f(mid)) < 1e-6 * max(1.0, abs(flo), abs(fp)):
                    return mid
            prev, fp = x, fx
    # No crossing: the curve may just touch zero (a right angle gives the
    # largest area two sides allow), so look for where it comes closest.
    for pts in (grid, [-g for g in grid]):
        good = [(abs(f(x)), i) for i, x in enumerate(pts) if f(x) == f(x)]
        if not good:
            continue
        i = min(good)[1]
        lo, hi = sorted((pts[max(i - 1, 0)], pts[min(i + 1, len(pts) - 1)]))
        for _ in range(200):
            a, b = lo + (hi - lo) / 3, hi - (hi - lo) / 3
            fa, fb = abs(f(a)), abs(f(b))
            if not fa <= math.inf or (fb <= math.inf and fb < fa):
                lo = a
            else:
                hi = b
        x = (lo + hi) / 2
        size = abs(_ev(la, {**env, var: x})) if f(x) == f(x) else 0
        if abs(f(x)) <= 1e-4 * max(1.0, size):
            return x
    raise Bad(f"no value of {var} satisfies that")


class Formula:
    def __init__(self, eq: str, spec: str):
        self.eq = eq
        self.left, self.right = (x.strip() for x in eq.split("=", 1))
        self.vars: dict[str, tuple[str, str]] = {}
        for part in spec.split(";"):
            k, label, *unit = (x.strip() for x in part.split(":"))
            self.vars[k] = (label, unit[0] if unit else "")

    def solve(self, given: dict) -> tuple[str, float, str]:
        env = {k: float(v) for k, v in given.items() if v is not None}
        unknown = [k for k in self.vars if k not in env]
        names = ", ".join(f"{k} = {lab}{f' ({u})' if u else ''}"
                          for k, (lab, u) in self.vars.items())
        if not unknown:
            zeros = [k for k, v in env.items() if v == 0]
            try:
                l = _ev(ast.parse(self.left, mode="eval"), env)
                r = _ev(ast.parse(self.right, mode="eval"), env)
                # An absolute allowance would swallow atomic-size values whole.
                ok = math.isclose(l, r, rel_tol=5e-3, abs_tol=1e-9 if "0" in (self.left, self.right) else 0.0)
            except (Bad, ArithmeticError, ValueError):
                if len(zeros) != 1:
                    raise
                ok = False
            if not ok and len(zeros) == 1:
                # A lone 0 that does not fit is a placeholder for the value wanted.
                return self.solve({k: v for k, v in env.items() if k != zeros[0]})
            return "", l - r, (f"{self.eq}: left {num(l)}, right {num(r)} -- "
                               + ("consistent" if ok else "these values do NOT fit together"))
        if len(unknown) > 1:
            raise Bad(f"leave out exactly one value to solve for. Still missing: "
                      f"{', '.join(unknown)}. In {self.eq}: {names}")
        x = unknown[0]
        iso = isolate(self.left, self.right, x)
        notes: list[str] = []
        try:
            if iso:
                expr, notes = iso
                val = _ev(ast.parse(expr, mode="eval"), env)
            else:
                expr, val = "", _numeric(self.left, self.right, x, env)
            if isinstance(val, complex):
                raise Bad(f"no real value of {x} fits those numbers")
        except ZeroDivisionError:
            raise Bad(f"that divides by zero, so {x} has no value here") from None
        except (OverflowError, ValueError) as e:
            raise Bad(str(e) if isinstance(e, Bad) else
                      f"those numbers are not possible together ({e})") from None
        # Undoing a square root loses its sign: put the answer back to be sure.
        try:
            l = _ev(ast.parse(self.left, mode="eval"), {**env, x: val})
            r = _ev(ast.parse(self.right, mode="eval"), {**env, x: val})
            fits = math.isclose(l, r, rel_tol=1e-4, abs_tol=1e-9) or not (
                math.isfinite(l) and math.isfinite(r))
        except (ArithmeticError, ValueError, TypeError):
            fits = True                        # an edge such as 0/0 cannot be tested this way
        if not fits:
            raise Bad(f"no value of {x} fits those numbers in {self.eq}; check their signs")
        lab, unit = self.vars[x]
        pretty = (expr or f"solved numerically from {self.eq}").replace("**", "^")
        text = (f"{lab} {x} = {num(val)}{' ' + unit if unit else ''}\n"
                f"  formula  {self.eq.replace('**', '^')}\n"
                f"  so       {x} = {pretty}\n  given    "
                + ", ".join(f"{k} = {num(v)}{' ' + self.vars[k][1] if self.vars[k][1] else ''}"
                            for k, v in env.items()))
        return x, val, text + "".join(f"\n  note     {n}" for n in notes)


FORMULAS: dict[str, Formula] = {}


def _make(f: Formula):
    def run(**kw):
        extra = [k for k in kw if k not in f.vars]
        if extra:
            raise Bad(f"{extra[0]!r} is not in {f.eq}; it uses {', '.join(f.vars)}")
        return f.solve(kw)[2]
    return run


def table(group: str, rows: str) -> None:
    """name | title | equation | var:label:unit; ... | var=value,... (consistent)"""
    for row in rows.strip().splitlines():
        if not row.strip() or row.lstrip().startswith("#"):
            continue
        name, title, eq, spec, ex = (x.strip() for x in row.split("|"))
        if name in CAPS:
            raise ValueError(f"capability {name!r} is defined twice")
        f = Formula(eq, spec)
        for v in f.vars:
            if v in FUNCS or v == "e" or v == "pi":
                raise ValueError(f"{name}: {v} clashes with a function or constant")
        vals = {k.strip(): float(v) for k, v in (p.split("=") for p in ex.split(","))}
        FORMULAS[name] = f
        about = (f"{title}: {eq.replace('**', '^')}. Give all but one of "
                 + ", ".join(f"{k} ({lab}{', ' + u if u else ''})"
                             for k, (lab, u) in f.vars.items()) + " and it finds the other.")
        CAPS[name] = Cap(name, about, _make(f), vals, "consistent", group)


def formula_params(name: str) -> dict:
    f = FORMULAS[name]
    return {"type": "object", "required": [], "properties": {
        k: {"type": "number", "description": f"{lab}{' in ' + u if u else ''}"}
        for k, (lab, u) in f.vars.items()}}


def check_formulas() -> list[str]:
    """Every formula, solved for every one of its variables, must round-trip."""
    bad = []
    for n, f in FORMULAS.items():
        ex = CAPS[n].ex
        if set(ex) != set(f.vars):
            bad.append(f"{n}: example gives {sorted(ex)}, formula has {sorted(f.vars)}")
            continue
        # Start from an exact set: recompute the first variable from the rest.
        first = next(iter(f.vars))
        try:
            exact = dict(ex)
            exact[first] = f.solve({k: v for k, v in ex.items() if k != first})[1]
            if not math.isclose(exact[first], ex[first], rel_tol=5e-3, abs_tol=1e-6):
                bad.append(f"{n}: example says {first}={ex[first]}, formula gives {exact[first]}")
                continue
            for x in f.vars:
                got = f.solve({k: v for k, v in exact.items() if k != x})[1]
                back = {**exact, x: got}
                if "NOT fit" in f.solve(back)[2]:
                    bad.append(f"{n}: solving for {x} gave {got}, which does not fit")
        except Exception as e:
            bad.append(f"{n}: {type(e).__name__}: {e}")
    return bad
