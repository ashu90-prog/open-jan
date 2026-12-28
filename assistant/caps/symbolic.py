"""Exact algebra and calculus. Text is parsed by our own walker, never by
sympy's parser, which would eval() whatever it was handed."""
import ast
import re
from functools import lru_cache

from .core import Bad, cap, group, items, nums

group("algebra and calculus")


@lru_cache(None)
def sp():
    import sympy
    return sympy


FN = ("sin cos tan cot sec csc asin acos atan sinh cosh tanh asinh acosh atanh exp sqrt log factorial "
      "gamma erf floor sign Max Min binomial Heaviside").split()


def sx(text, **known):
    """Text to an exact expression."""
    s = sp()
    t = str(text).strip().replace("^", "**").replace("−", "-").replace("×", "*").replace("÷", "/").replace("π", "pi")
    t = re.sub(r"(?<![A-Za-z_\d.])(\d+(?:\.\d+)?)\s*(?=[A-Za-z(])", r"\1*", t)
    t = re.sub(r"\)\s*(?=[A-Za-z\d(])", ")*", t)
    if len(t) > 600:
        raise Bad("that expression is too long")
    try:
        tree = ast.parse(t, mode="eval").body
    except SyntaxError:
        raise Bad(f"I cannot read {str(text)[:60]!r}; write it like 3*x**2 + sin(x)") from None

    def go(n):
        if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)):
            return s.Integer(n.value) if isinstance(n.value, int) else s.Rational(str(n.value))
        if isinstance(n, ast.Name):
            if n.id in known:
                return known[n.id]
            return {"pi": s.pi, "e": s.E, "E": s.E, "i": s.I, "I": s.I, "oo": s.oo, "inf": s.oo}.get(n.id) \
                or s.Symbol(n.id)
        if isinstance(n, ast.UnaryOp):
            v = go(n.operand)
            return -v if isinstance(n.op, ast.USub) else v
        if isinstance(n, ast.BinOp):
            a, b = go(n.left), go(n.right)
            if isinstance(n.op, ast.Pow):
                if b.is_number and abs(b) > 400:
                    raise Bad("that power is too large")
                return a ** b
            k = {ast.Add: lambda: a + b, ast.Sub: lambda: a - b, ast.Mult: lambda: a * b,
                 ast.Div: lambda: a / b, ast.Mod: lambda: a % b}.get(type(n.op))
            if k:
                return k()
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Name):
            f = {"ln": "log", "abs": "Abs", "arcsin": "asin", "arccos": "acos", "arctan": "atan",
                 "cbrt": "cbrt", "cosec": "csc"}.get(n.func.id, n.func.id)
            if f in FN + ["Abs", "cbrt"]:
                a = [go(x) for x in n.args]
                if f == "factorial" and a[0].is_number and a[0] > 500:
                    raise Bad("that factorial is too large")
                return getattr(s, f)(*a)
            if f == "log10":
                return s.log(go(n.args[0]), 10)
        raise Bad(f"I do not know how to read {ast.unparse(n)[:40]!r}")
    return go(tree)


def show(e) -> str:
    s = sp()
    return re.sub(r"\bexp\((\w+)\)", r"e^\1", str(e)) \
        .replace("exp(", "e^(").replace("**", "^").replace("log(", "ln(").replace("oo", "infinity") if not isinstance(e, (list, tuple, set)) \
        else ", ".join(show(x) for x in e)


def var(e, want=""):
    s = sp()
    if want:
        return s.Symbol(want)
    f = sorted(e.free_symbols, key=str)
    return next((x for x in f if str(x) == "x"), f[0] if f else s.Symbol("x"))


def eqn(text):
    """Either 'a = b' or an expression meant to be zero."""
    l, _, r = str(text).partition("=")
    return sx(l) - (sx(r) if r.strip() else 0)


def mat(text):
    s = sp()
    rows = [[sx(c) for c in re.split(r"[,\s]+", r.strip()) if c] for r in re.split(r"[;\n]", str(text)) if r.strip()]
    if not rows or len({len(r) for r in rows}) != 1:
        raise Bad("write the matrix as rows separated by ; such as 1 2; 3 4")
    if len(rows) > 8 or len(rows[0]) > 10:
        raise Bad("that matrix is larger than 8 by 10")
    return s.Matrix(rows)


def showm(m) -> str:
    c = [[show(x) for x in m.row(i)] for i in range(m.rows)]
    w = [max(len(r[j]) for r in c) for j in range(m.cols)]
    return "\n".join("[ " + "  ".join(x.rjust(w[j]) for j, x in enumerate(r)) + " ]" for r in c)


def square(m):
    if m.rows != m.cols:
        raise Bad("that needs a square matrix")
    return m


@cap("Simplify an algebraic or trigonometric expression exactly.", "x + 1", expression="(x^2-1)/(x-1)")
def simplify_expression(expression: str):
    return show(sp().simplify(sx(expression)))


@cap("Expand brackets.", "x^2 + 5*x + 6", expression="(x+2)(x+3)")
def expand_expression(expression: str):
    return show(sp().expand(sx(expression)))


@cap("Factorise any polynomial or expression completely.", "(x - 1)*(x + 1)*(x^2 + 1)", expression="x^4-1")
def factorise_expression(expression: str):
    return show(sp().factor(sx(expression)))


@cap("Solve any equation exactly for a letter: polynomials, exponentials, logs, trig.", "x = 2",
     equation="2^x = 4")
def solve_equation(equation: str, letter: str = ""):
    e = eqn(equation)
    x = var(e, letter)
    try:
        r = sp().solve(e, x)
    except NotImplementedError:
        raise Bad("there is no exact solution I can find; try solve_numerically") from None
    if not r:
        raise Bad("no solution found")
    real = [v for v in r if v.is_real is not False]
    if not real:
        return "no real solution\nwith imaginary numbers: " + ", ".join(f"{x} = {show(v)}" for v in r[:12])
    r = real + [v for v in r if v not in real]
    return "\n".join(f"{x} = {show(v)}" + ("" if v.is_Integer or not v.is_number else f"  (about {sp().N(v, 6)})") for v in r[:12])


@cap("Solve several equations together, linear or not. One per line or separated by ;", "x = 2, y = 3",
     equations="x + y = 5; x^2 + y = 7")
def solve_system(equations: str):
    es = [eqn(q) for q in re.split(r"[;\n]", equations) if q.strip()]
    xs = sorted(set().union(*[e.free_symbols for e in es]), key=str)
    r = sp().solve(es, xs, dict=True)
    if not r:
        raise Bad("these have no common solution")
    return "\n".join(", ".join(f"{k} = {show(v)}" for k, v in sorted(d.items(), key=lambda t: str(t[0]))) for d in r[:10])


@cap("Solve an equation numerically, near a starting guess, when there is no exact answer.", 0.739085,
     equation="cos(x) = x", near=1.0)
def solve_numerically(equation: str, near: float = 1.0):
    e = eqn(equation)
    try:
        return float(sp().nsolve(e, var(e), near))
    except (ValueError, ZeroDivisionError):
        raise Bad(f"nothing found near {near}; try another starting value") from None


@cap("Solve an inequality.", "(-2 < x) & (x < 2)", inequality="x^2 < 4")
def solve_inequality(inequality: str):
    s = sp()
    m = re.match(r"(.+?)(<=|>=|<|>|≤|≥)(.+)$", inequality)
    if not m:
        raise Bad("write it with < or >, such as x^2 < 4")
    e = sx(m[1]) - sx(m[3])
    op = {"<": s.Lt, ">": s.Gt, "<=": s.Le, ">=": s.Ge, "≤": s.Le, "≥": s.Ge}[m[2]]
    return show(s.reduce_inequalities(op(e, 0), var(e)))


@cap("Rearrange a formula to make another letter the subject.", "a = (-u + v)/t", formula="v = u + a*t", subject="a")
def change_subject(formula: str, subject: str):
    r = sp().solve(eqn(formula), sp().Symbol(subject))
    if not r:
        raise Bad(f"I cannot make {subject} the subject")
    return " or ".join(f"{subject} = {show(sp().simplify(v))}" for v in r)


@cap("Differentiate any expression, as many times as wanted.", "2*x*cos(x^2)", expression="sin(x^2)")
def differentiate(expression: str, letter: str = "", times: int = 1):
    e = sx(expression)
    return show(sp().simplify(sp().diff(e, var(e, letter), max(1, min(times, 10)))))


@cap("Integrate any expression. Give from and to for a definite integral.", "x^3 + C", expression="3*x^2")
def integrate(expression: str, letter: str = "", lower: str = "", upper: str = ""):
    s = sp()
    e = sx(expression)
    x = var(e, letter)
    if lower and upper:
        r = s.integrate(e, (x, sx(lower), sx(upper)))
        return f"{show(s.simplify(r))}" + (f"  (about {s.N(r, 8)})" if r.is_number and not r.is_Integer else "")
    r = s.integrate(e, x)
    if r.has(s.Integral):
        raise Bad("this has no neat integral; give lower and upper limits for a number")
    return show(s.simplify(r)) + " + C"


@cap("Area between two curves, or a curve and the axis.", "4/3", first="2*x", second="x^2")
def area_between_curves(first: str, second: str = "0", lower: str = "", upper: str = ""):
    s = sp()
    d = sx(first) - sx(second)
    x = var(d)
    if lower and upper:
        lo, hi = sx(lower), sx(upper)
    else:
        r = sorted([v for v in s.solve(d, x) if v.is_real])
        if len(r) < 2:
            raise Bad("they do not cross twice, so give lower and upper")
        lo, hi = r[0], r[-1]
    cuts = [lo] + sorted(v for v in s.solve(d, x) if v.is_real and lo < v < hi) + [hi]
    a = sum(abs(s.integrate(d, (x, p, q))) for p, q in zip(cuts, cuts[1:]))
    return f"{show(s.simplify(a))} (from {show(lo)} to {show(hi)})"


@cap("Volume when a curve is spun around the x axis.", "8*pi", expression="sqrt(x)", lower="0", upper="4")
def volume_of_revolution(expression: str, lower: str, upper: str):
    s = sp()
    e = sx(expression)
    return show(s.simplify(s.pi * s.integrate(e ** 2, (var(e), sx(lower), sx(upper)))))


@cap("Length of a curve between two points.", "sqrt(5)", expression="2*x", lower="0", upper="1")
def curve_length(expression: str, lower: str, upper: str):
    s = sp()
    e = sx(expression)
    x = var(e)
    r = s.integrate(s.sqrt(1 + s.diff(e, x) ** 2), (x, sx(lower), sx(upper)))
    return show(s.simplify(r)) + f"  (about {s.N(r, 8)})"


@cap("Find a limit, including at infinity.", "1", expression="sin(x)/x", at="0")
def find_limit(expression: str, at: str = "0", side: str = "both"):
    e = sx(expression)
    d = {"left": "-", "right": "+"}.get(side, "+-")
    try:
        return show(sp().limit(e, var(e), sx(at), d))
    except ValueError:
        raise Bad("the two sides differ, so there is no single limit; ask for side left or right") from None


@cap("Taylor series of a function around a point.", "x - x^3/6 + x^5/120", expression="sin(x)", terms=6)
def taylor_series(expression: str, around: str = "0", terms: int = 6):
    e = sx(expression)
    return _series(e, around, terms)


def _series(e, around, terms):
    x = var(e)
    a = sx(around)
    out, d = [], e
    for k in range(max(1, min(terms, 14))):
        c = sp().simplify(d.subs(x, a) / sp().factorial(k))
        if c != 0:
            out.append(show(c * (x - a) ** k))
        d = sp().diff(d, x)
    return " + ".join(out).replace("+ -", "- ")


@cap("Turning points, inflections, intercepts and asymptotes of a curve.", "minimum at (1, -2)", expression="x^3 - 3*x")
def analyse_curve(expression: str):
    s = sp()
    e = sx(expression)
    x = var(e)
    d1, d2 = s.diff(e, x), s.diff(e, x, 2)
    out = [f"slope: {show(s.simplify(d1))}", f"crosses y axis at {show(e.subs(x, 0))}"]
    roots = [r for r in s.solve(e, x) if r.is_real]
    out.append("crosses x axis at " + (show(roots) or "nowhere"))
    for r in s.solve(d1, x):
        if r.is_real:
            c = d2.subs(x, r)
            k = "minimum" if c > 0 else "maximum" if c < 0 else "flat point"
            out.append(f"{k} at ({show(r)}, {show(s.simplify(e.subs(x, r)))})")
    for r in s.solve(d2, x):
        if r.is_real:
            out.append(f"bends the other way at ({show(r)}, {show(s.simplify(e.subs(x, r)))})")
    den = s.denom(s.together(e))
    if den.has(x):
        out.append("vertical asymptotes: x = " + show([r for r in s.solve(den, x) if r.is_real]))
    return "\n".join(out)


@cap("Equation of the tangent and normal to a curve at a point.", "y = 4*x - 4", expression="x^2", at="2")
def tangent_and_normal(expression: str, at: str):
    s = sp()
    e, a = sx(expression), sx(at)
    x = var(e)
    m, y = s.diff(e, x).subs(x, a), e.subs(x, a)
    n = f"x = {show(a)}" if m == 0 else f"y = {show(s.expand(-(x - a) / m + y))}"
    return f"tangent: y = {show(s.expand(m * (x - a) + y))}\nnormal: {n}"


@cap("Partial derivatives of a function of several letters.", "d/dy = 2*x*y", expression="x*y^2 + x")
def partial_derivatives(expression: str):
    e = sx(expression)
    return "\n".join(f"d/d{v} = {show(sp().diff(e, v))}" for v in sorted(e.free_symbols, key=str))


@cap("Split a fraction into partial fractions.", "1/(x + 1)", expression="(2*x+3)/((x+1)*(x+2))")
def partial_fractions(expression: str):
    e = sx(expression)
    return show(sp().apart(e, var(e)))


@cap("Put fractions with letters over one denominator.", "(2*x + 3)/", expression="1/(x+1) + 1/(x+2)")
def combine_fractions(expression: str):
    return show(_over(sx(expression)))


def _over(e):
    n, d = sp().fraction(sp().together(e))
    return sp().expand(n) / sp().factor(d)


@cap("Solve a first or second order differential equation. Write y' and y''.", "C1*e^(2*x)", equation="y' = 2*y")
def solve_differential(equation: str):
    s = sp()
    x, y = s.Symbol("x"), s.Function("y")
    t = equation.replace("y''", " D2 ").replace("y'", " D1 ")
    e = eqn(t)
    e = e.subs({s.Symbol("D2"): y(x).diff(x, 2), s.Symbol("D1"): y(x).diff(x), s.Symbol("y"): y(x)})
    r = s.dsolve(e, y(x))
    return "\n".join(show(q.lhs) + " = " + show(q.rhs).replace("exp(", "e^(") for q in (r if isinstance(r, list) else [r]))


@cap("Laplace transform of f(t).", "1/(s^2 + 1)", expression="sin(t)")
def laplace_transform(expression: str):
    s = sp()
    t = s.Symbol("t", positive=True)
    return show(s.laplace_transform(sx(expression, t=t), t, s.Symbol("s"), noconds=True))


@cap("Inverse Laplace transform of F(s).", "e^(-2*t)", expression="1/(s+2)")
def inverse_laplace(expression: str):
    s = sp()
    t = s.Symbol("t", positive=True)
    return show(s.inverse_laplace_transform(sx(expression), s.Symbol("s"), t)).replace("exp(", "e^(")


@cap("Sum a series, finite or infinite: the term, the letter, where it starts and ends.", "pi^2/6", term="1/n^2", start="1", end="inf")
def sum_series(term: str, start: str = "1", end: str = "n", letter: str = "n"):
    s = sp()
    k = s.Symbol(letter)
    return show(s.simplify(s.summation(sx(term), (k, sx(start), sx(end)))))


@cap("Prove or disprove that two expressions are equal.", "yes", first="sin(x)^2 + cos(x)^2", second="1")
def are_equal_expressions(first: str, second: str):
    s = sp()
    d = s.simplify(sx(first) - sx(second))
    if d == 0:
        return "yes, they are always equal"
    for k in range(3, 9):
        v = d.subs({f: s.Rational(k, 7) + i for i, f in enumerate(sorted(d.free_symbols, key=str))})
        if abs(s.N(v)) > 1e-9:
            return f"no: they differ by {show(d)}"
    return "they agree at every value tried, but I could not prove it"


@cap("Put numbers into an expression: values like x=2, y=3.", "11", expression="x^2 + 2*y + 1", values="x=2, y=3")
def substitute_values(expression: str, values: str):
    s = sp()
    d = {s.Symbol(k.strip()): sx(v) for k, v in (p.split("=") for p in items(values))}
    r = sx(expression).subs(d)
    return show(s.simplify(r)) + (f"  (about {s.N(r, 8)})" if r.is_number and not r.is_Rational else "")


@cap("Work out an exact value such as sin(75 degrees) or sqrt(50).", "5*sqrt(2)", expression="sqrt(50)")
def exact_value(expression: str):
    s = sp()
    r = s.nsimplify(s.simplify(sx(re.sub(r"(\d+(?:\.\d+)?)\s*(?:deg(?:rees)?|°)", r"(\1*pi/180)", expression))))
    return f"{show(r)}  (about {s.N(r, 12)})"


@cap("Many digits of pi, e, or any expression.", "3.14159265358979323846264338327950288", expression="pi", digits=36)
def many_digits(expression: str, digits: int = 50):
    return str(sp().N(sx(expression), max(1, min(digits, 2000))))


@cap("Rewrite a trig expression using angle sums, or combine it.", "2*sin(x)*cos(x)", expression="sin(2*x)")
def expand_trig(expression: str, combine: bool = False):
    return show((sp().trigsimp if combine else lambda e: sp().expand_trig(e))(sx(expression)))


@cap("Expand or combine logarithms.", "ln(x) + ln(y)", expression="log(x*y)")
def rewrite_logs(expression: str, combine: bool = False):
    s = sp()
    e = sx(expression)
    return show(s.logcombine(e, force=True) if combine else s.expand_log(e, force=True))


@cap("Real and imaginary parts, size and angle of a complex number.", "modulus: 5", number="3 + 4*i")
def complex_number(number: str):
    s = sp()
    z = s.simplify(sx(number))
    return (f"= {show(s.expand_complex(z)).replace('I', 'i')}\nmodulus: {show(s.simplify(abs(z)))}\n"
            f"argument: {s.N(s.arg(z) * 180 / s.pi, 6)} degrees\nconjugate: {show(s.conjugate(z)).replace('I', 'i')}")


@cap("All the nth roots of a number, complex ones included.", "-1", number="1", n=4)
def nth_roots(number: str, n: int):
    s = sp()
    if not 1 < n <= 12:
        raise Bad("n should be between 2 and 12")
    z = s.Symbol("z")
    return "\n".join(show(s.simplify(r)).replace("I", "i") for r in s.roots(z ** n - sx(number), z))


@cap("Roots of any polynomial, real and complex, as numbers.", "3", expression="x^3 - 6*x^2 + 11*x - 6")
def polynomial_roots(expression: str):
    p = sp().Poly(sx(expression))
    return "\n".join(str(sp().N(r, 8)).replace("I", "i").replace(".00000000", "").replace(".0000000", "") for r in p.nroots())


@cap("Build the polynomial that has given roots.", "x^2 - 5*x + 6", roots="2, 3")
def polynomial_from_roots(roots: str):
    x, p = sp().Symbol("x"), sp().Integer(1)
    for r in items(roots):
        p *= x - sx(r)
    return show(sp().expand(p))


@cap("The polynomial that passes exactly through given points.", "x^2", points="(0,0) (1,1) (2,4)")
def polynomial_through_points(points: str):
    v = nums(points)
    pts = list(zip(v[::2], v[1::2]))
    if len({a for a, _ in pts}) != len(pts):
        raise Bad("two points share the same x")
    s = sp()
    return show(s.expand(s.interpolate([(s.nsimplify(a), s.nsimplify(b)) for a, b in pts], s.Symbol("x"))))


@cap("Highest common factor of two polynomials.", "x - 1", first="x^2-1", second="x^2-3*x+2")
def polynomial_hcf(first: str, second: str):
    return show(sp().gcd(sx(first), sx(second)))


@cap("Lowest common multiple of two polynomials.", "x^3", first="x^2-1", second="x^2-3*x+2")
def polynomial_lcm(first: str, second: str):
    return show(sp().expand(sp().lcm(sx(first), sx(second))))


@cap("The inverse of a function.", "x/2 - 3/2", function="2*x + 3")
def inverse_function(function: str):
    s = sp()
    e, y = sx(function), s.Symbol("y")
    x = var(e)
    r = s.solve(e - y, x)
    if not r:
        raise Bad("no inverse found")
    return " or ".join(show(s.expand(v.subs(y, x))) for v in r)


@cap("Put one function inside another: f(g(x)).", "(x + 1)^2", outer="x^2", inner="x+1")
def compose_functions(outer: str, inner: str):
    o = sx(outer)
    return show(o.subs(var(o), sx(inner)))


@cap("Where a function is defined: its domain.", "Interval(2, infinity)", function="sqrt(x-2)")
def function_domain(function: str):
    from sympy.calculus.util import continuous_domain
    e = sx(function)
    return show(continuous_domain(e, var(e), sp().S.Reals))


@cap("The values a function can take: its range.", "Interval(1, infinity)", function="x^2 + 1")
def function_range(function: str):
    from sympy.calculus.util import function_range as fr
    e = sx(function)
    return show(fr(e, var(e), sp().S.Reals))


@cap("Is a function even, odd or neither?", "odd", function="x^3 - x")
def function_symmetry(function: str):
    e = sx(function)
    x = var(e)
    f = sp().simplify(e.subs(x, -x))
    return "even" if sp().simplify(f - e) == 0 else "odd" if sp().simplify(f + e) == 0 else "neither even nor odd"


@cap("Fourier series of a function on -pi to pi.", "2*sin(x)", function="x", terms=2)
def fourier_series(function: str, terms: int = 3):
    s = sp()
    e = sx(function)
    x = var(e)
    return show(s.fourier_series(e, (x, -s.pi, s.pi)).truncate(max(1, min(terms, 8))))


@cap("Reduce a matrix to row echelon form.", "[ 1  0 ]", matrix="1 2; 3 4")
def matrix_row_reduce(matrix: str):
    m, piv = mat(matrix).rref()
    return showm(m) + f"\nrank {len(piv)}"


@cap("Rank of a matrix.", 1, matrix="1 2; 2 4")
def matrix_rank(matrix: str):
    return int(mat(matrix).rank())


@cap("Trace of a matrix.", "5", matrix="1 2; 3 4")
def matrix_trace(matrix: str):
    return show(square(mat(matrix)).trace())


@cap("Eigenvalues and eigenvectors of a matrix.", "eigenvalue 3", matrix="2 1; 1 2")
def matrix_eigen(matrix: str):
    out = []
    for v, k, vecs in square(mat(matrix)).eigenvects():
        out.append(f"eigenvalue {show(sp().simplify(v))}" + (f" (repeated {k}x)" if k > 1 else "") + ", vectors "
                   + "; ".join("(" + ", ".join(show(sp().simplify(c)) for c in w) + ")" for w in vecs))
    return "\n".join(out)


@cap("Null space of a matrix: what it sends to zero.", "(-2, 1)", matrix="1 2; 2 4")
def matrix_null_space(matrix: str):
    n = mat(matrix).nullspace()
    return "\n".join("(" + ", ".join(show(c) for c in v) + ")" for v in n) or "only the zero vector"


@cap("Split a matrix into lower and upper triangles (LU).", "L =", matrix="2 1; 4 5")
def matrix_lu(matrix: str):
    l, u, p = square(mat(matrix)).LUdecomposition()
    return f"L =\n{showm(l)}\nU =\n{showm(u)}" + (f"\nrows swapped: {p}" if p else "")


@cap("Characteristic polynomial of a matrix.", "x^2 - 5*x - 2", matrix="1 2; 3 4")
def characteristic_polynomial(matrix: str):
    return show(square(mat(matrix)).charpoly(sp().Symbol("x")).as_expr())


@cap("Cofactors and adjoint of a matrix.", "[  4  -2 ]", matrix="1 2; 3 4")
def matrix_adjoint(matrix: str):
    return showm(square(mat(matrix)).adjugate())


@cap("Make vectors perpendicular to each other (Gram-Schmidt). One vector per row.", "(1/2, -1/2)", vectors="1 1; 1 0")
def gram_schmidt(vectors: str):
    m = mat(vectors)
    r = sp().GramSchmidt([m.row(i).T for i in range(m.rows)])
    return "\n".join("(" + ", ".join(show(c) for c in v) + ")" for v in r)


@cap("Kind of matrix: symmetric, orthogonal, singular and so on.", "symmetric", matrix="2 1; 1 2")
def matrix_kind(matrix: str):
    m = mat(matrix)
    out = [f"{m.rows} by {m.cols}"]
    if m.rows == m.cols:
        for k, t in (("symmetric", m.is_symmetric()), ("skew-symmetric", m.is_anti_symmetric()), ("diagonal", m.is_diagonal()),
                     ("upper triangular", m.is_upper), ("lower triangular", m.is_lower),
                     ("orthogonal", (m * m.T).applyfunc(sp().simplify) == sp().eye(m.rows))):
            if t:
                out.append(k)
        out.append("singular (no inverse)" if m.det() == 0 else "invertible")
    return ", ".join(out)


@cap("Dot product, lengths and projection of two vectors.", "dot product: 11", first="1, 2", second="3, 4")
def vector_products(first: str, second: str):
    s = sp()
    a, b = s.Matrix([sx(v) for v in items(first)]), s.Matrix([sx(v) for v in items(second)])
    if a.shape != b.shape:
        raise Bad("the vectors have different sizes")
    d = a.dot(b)
    return (f"dot product: {show(d)}\nlengths: {show(a.norm())}, {show(b.norm())}\n"
            f"first projected on second: ({', '.join(show(c) for c in b * d / b.dot(b))})")


@cap("Gradient of a function of several letters.", "(2*x, 2*y)", expression="x^2 + y^2")
def gradient_vector(expression: str):
    e = sx(expression)
    return "(" + ", ".join(show(sp().diff(e, v)) for v in sorted(e.free_symbols, key=str)) + ")"


@cap("Divergence and curl of a vector field in x, y, z. Three parts separated by commas.", "divergence: 3", field="x, y, z")
def divergence_and_curl(field: str):
    s = sp()
    x, y, z = s.symbols("x y z")
    f = [sx(p) for p in items(field)]
    if len(f) != 3:
        raise Bad("give three parts, such as x*y, z, x")
    p, q, r = f
    c = (s.diff(r, y) - s.diff(q, z), s.diff(p, z) - s.diff(r, x), s.diff(q, x) - s.diff(p, y))
    return f"divergence: {show(s.diff(p, x) + s.diff(q, y) + s.diff(r, z))}\ncurl: ({', '.join(map(show, c))})"


@cap("Double integral over a rectangle of x and y.", "1/4", expression="x*y", x_from="0", x_to="1", y_from="0", y_to="1")
def double_integral(expression: str, x_from: str, x_to: str, y_from: str, y_to: str):
    s = sp()
    x, y = s.symbols("x y")
    return show(s.simplify(s.integrate(sx(expression), (x, sx(x_from), sx(x_to)), (y, sx(y_from), sx(y_to)))))


@cap("Largest and smallest value of a function on an interval.", "largest 4 at x = 2", expression="x^2", lower="-1", upper="2")
def extremes_on_interval(expression: str, lower: str, upper: str):
    s = sp()
    e, lo, hi = sx(expression), sx(lower), sx(upper)
    x = var(e)
    pts = [lo, hi] + [r for r in s.solve(s.diff(e, x), x) if r.is_real and lo < r < hi]
    v = sorted(((e.subs(x, p), p) for p in pts), key=lambda t: float(t[0]))
    return f"largest {show(v[-1][0])} at {x} = {show(v[-1][1])}\nsmallest {show(v[0][0])} at {x} = {show(v[0][1])}"


@cap("Simplify a true or false expression written with and, or, not.", "a", expression="(a and b) or (a and not b)")
def simplify_logic(expression: str):
    s = sp()

    def go(n):
        if isinstance(n, ast.BoolOp):
            return (s.And if isinstance(n.op, ast.And) else s.Or)(*map(go, n.values))
        if isinstance(n, ast.UnaryOp) and isinstance(n.op, ast.Not):
            return s.Not(go(n.operand))
        if isinstance(n, ast.Name):
            return s.Symbol(n.id)
        raise Bad("use only names with and, or, not")
    try:
        r = s.simplify_logic(go(ast.parse(expression.strip().lower(), mode="eval").body))
    except SyntaxError:
        raise Bad("write it like (a and b) or not c") from None
    return str(r).replace("&", "and").replace("|", "or").replace("~", "not ")


@cap("Whole-number solutions of a*x + b*y = c.", "x = ", a=3, b=5, c=1)
def whole_number_solutions(a: int, b: int, c: int):
    s = sp()
    x0, y0, g = map(int, s.gcdex(a, b))
    if g == 0 or c % g:
        return f"none: {c} is not a multiple of {g}"
    x0, y0 = x0 * c // g, y0 * c // g
    return f"x = {x0} + {b // g}*k, y = {y0} - {a // g}*k, for any whole k"


@cap("Solve remainders together (Chinese remainder theorem): remainders and what they are divided by.", "23", remainders="2,3,2", divisors="3,5,7")
def chinese_remainder(remainders: str, divisors: str):
    from sympy.ntheory.modular import crt
    r = crt([int(v) for v in nums(divisors)], [int(v) for v in nums(remainders)])
    if r is None:
        raise Bad("no number does that")
    return f"{r[0]}, and every {r[1]} after it"


@cap("Continued fraction of a number and its best fractions.", "22/7", number="pi", terms=5)
def continued_fraction(number: str, terms: int = 8):
    s = sp()
    from itertools import islice
    c = list(islice(s.continued_fraction_iterator(sx(number)), max(1, min(terms, 30))))
    return f"[{', '.join(map(str, c))}]\n" + ", ".join(str(f) for f in s.continued_fraction_convergents(c))


@cap("Turn an expression into LaTeX for a document.", "\\frac{1}{x}", expression="1/x")
def to_latex(expression: str):
    s = sp()
    return s.latex(sx(expression.split("=")[0])) + (
        " = " + s.latex(sx(expression.split("=")[1])) if "=" in expression else "")


@cap("Check your own algebra line by line: each line should equal the one before.", "line 3 is where it goes wrong",
     lines_of_working="(x+1)^2\nx^2+2*x+1\nx^2+2*x+2")
def check_working(lines_of_working: str):
    s = sp()
    ls = [ln for ln in lines_of_working.splitlines() if ln.strip()]
    if len(ls) < 2:
        raise Bad("give at least two lines")
    if "=" in ls[0]:
        sets = []
        for ln in ls:
            e = eqn(ln)
            sets.append((var(e), set(s.solve(e, var(e)))))
        for i in range(1, len(sets)):
            if sets[i][1] != sets[0][1]:
                return f"line {i + 1} is where it goes wrong: its solutions are {show(list(sets[i][1]))}, not {show(list(sets[0][1]))}"
        return f"every line has the same solution: {show(list(sets[0][1]))}"
    for i in range(1, len(ls)):
        if s.simplify(sx(ls[i]) - sx(ls[i - 1])) != 0:
            return f"line {i + 1} is where it goes wrong: it differs from line {i} by {show(s.simplify(sx(ls[i]) - sx(ls[i - 1])))}"
    return "every line follows from the one before"
