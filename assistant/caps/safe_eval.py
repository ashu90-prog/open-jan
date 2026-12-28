"""Arithmetic from text, with no eval() and no way to hang the machine.

`9**9**9` is a valid sum with 370 million digits: handed to eval() it pins a
core until the process is killed. Sizes are checked before the work is done.
"""
from __future__ import annotations

import ast
import math
import operator as op

BIN = {ast.Add: op.add, ast.Sub: op.sub, ast.Mult: op.mul, ast.Div: op.truediv,
       ast.FloorDiv: op.floordiv, ast.Mod: op.mod}
CMP = {ast.Lt: op.lt, ast.LtE: op.le, ast.Gt: op.gt, ast.GtE: op.ge,
       ast.Eq: op.eq, ast.NotEq: op.ne}


def _fact(n):
    if n > 2000:
        raise ValueError("that factorial is too large")
    return math.factorial(int(n))


FUNCS = {k: getattr(math, k) for k in
         ("sqrt", "sin", "cos", "tan", "asin", "acos", "atan", "atan2", "sinh", "cosh",
          "tanh", "log", "log2", "log10", "exp", "floor", "ceil", "gcd", "lcm", "degrees",
          "radians", "hypot", "cbrt")}
FUNCS.update(abs=abs, round=round, min=min, max=max, sum=lambda *a: sum(a),
             ln=math.log, factorial=_fact, sind=lambda d: math.sin(math.radians(d)),
             cosd=lambda d: math.cos(math.radians(d)), tand=lambda d: math.tan(math.radians(d)),
             asind=lambda v: math.degrees(math.asin(v)), acosd=lambda v: math.degrees(math.acos(v)),
             atand=lambda v: math.degrees(math.atan(v)))
CONST = {"pi": math.pi, "e": math.e, "tau": math.tau}


def power(a, b):
    if isinstance(a, int) and isinstance(b, int) and b > 0 and abs(a) > 1 \
            and b * math.log10(abs(a)) > 4000:
        raise ValueError("that power has more than 4,000 digits")
    return a ** b


def _ev(n, env):
    if isinstance(n, ast.Expression):
        return _ev(n.body, env)
    if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
        return n.value
    if isinstance(n, ast.Name):
        if n.id in env:
            return env[n.id]
        if n.id in CONST:
            return CONST[n.id]
        raise ValueError(f"I do not know what {n.id!r} is")
    if isinstance(n, ast.BinOp):
        a, b = _ev(n.left, env), _ev(n.right, env)
        if isinstance(n.op, ast.Pow):
            return power(a, b)
        if type(n.op) in BIN:
            return BIN[type(n.op)](a, b)
    if isinstance(n, ast.UnaryOp):
        v = _ev(n.operand, env)
        return -v if isinstance(n.op, ast.USub) else +v
    if isinstance(n, ast.Compare) and len(n.ops) == 1 and type(n.ops[0]) in CMP:
        return CMP[type(n.ops[0])](_ev(n.left, env), _ev(n.comparators[0], env))
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name) and n.func.id in FUNCS \
            and not n.keywords:
        return FUNCS[n.func.id](*[_ev(a, env) for a in n.args])
    raise ValueError("only arithmetic is allowed here")


def tidy(expr: str) -> str:
    import re
    s = expr.strip().rstrip("=?").replace("^", "**").replace("×", "*").replace("÷", "/") \
        .replace("−", "-").replace("√", "sqrt")
    s = re.sub(r"(?<=\d),(?=\d{3}\b)", "", s)
    s = re.sub(r"(\d+|\([^()]*\))!(?!=)", r"factorial(\1)", s)
    s = re.sub(r"(?<=\d)\s*[xX]\s*(?=[\d(])", "*", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*%\s*of\s*", r"\1/100*", s)
    s = re.sub(r"(\d+(?:\.\d+)?)\s*%(?!\s*[\d(])", r"(\1/100)", s)
    s = re.sub(r"(?<![A-Za-z\d.])(\d+(?:\.\d+)?)\s*(?=\()", r"\1*", s)      # 2(3) but not log10(3)
    s = re.sub(r"(?<=\))\s*(?=[\d(])", "*", s)
    return s


def safe_eval(expr: str, env: dict | None = None):
    if len(expr) > 2000:
        raise ValueError("that expression is too long")
    return _ev(ast.parse(tidy(expr), mode="eval"), env or {})


def show(v) -> str:
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, int):
        s = f"{v:,}"
        return s if len(s) < 400 else s[:200] + f"... ({len(str(v))} digits)"
    if isinstance(v, float):
        if v != v or v in (math.inf, -math.inf):
            return str(v)
        if abs(v) < 1e15 and abs(v) >= 1e-4 and round(v, 6) == int(round(v, 6)):
            return f"{int(round(v, 6)):,}"
        if v == 0:
            return "0"
        if v and (abs(v) >= 1e15 or abs(v) < 1e-4):
            return f"{v:.6g}"
        return f"{round(v, 6):,}"
    return str(v)
