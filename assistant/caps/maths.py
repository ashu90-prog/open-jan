"""Exact maths that needs a method rather than one formula. Shows working where
the working is what gets the marks."""
import math
import re
import statistics as st
from collections import Counter
from fractions import Fraction
from itertools import combinations, permutations, product

from .core import Bad, cap, group, items, num, nums
from .safe_eval import safe_eval

group("maths")


def F(x) -> Fraction:
    s = str(x).strip()
    m = re.fullmatch(r"(-?\d+)\s+(\d+)/(\d+)", s)
    if m:
        w = int(m[1])
        return w + (1 if w >= 0 else -1) * Fraction(int(m[2]), int(m[3]))
    try:
        return Fraction(s)
    except (ValueError, ZeroDivisionError):
        raise Bad(f"{s!r} is not a number or fraction") from None


def mixed(f: Fraction) -> str:
    if f.denominator == 1:
        return str(f.numerator)
    w, r = divmod(abs(f.numerator), f.denominator)
    s = "-" if f < 0 else ""
    return f"{f}" + (f" = {s}{w} {r}/{f.denominator}" if w else "")


def factors(n: int) -> Counter:
    n, out, d = abs(int(n)), Counter(), 2
    if n > 10**14:
        raise Bad("that number is too large to factor here")
    while d * d <= n:
        while n % d == 0:
            out[d] += 1
            n //= d
        d += 1 + (d > 2)
    if n > 1:
        out[n] += 1
    return out


def pf(n):
    return " x ".join(f"{p}^{e}" if e > 1 else str(p) for p, e in sorted(factors(n).items())) or str(n)


@cap("Add, subtract, multiply or divide fractions and mixed numbers exactly.", "17/12", a="2/3", op="+", b="3/4")
def fraction_calc(a: str, op: str, b: str):
    x, y = F(a), F(b)
    if op in "/÷" and y == 0:
        raise Bad("that divides by zero")
    r = {"+": x + y, "-": x - y, "*": x * y, "x": x * y, "/": x / y if y else 0, "÷": x / y if y else 0}.get(op)
    if r is None:
        raise Bad("op must be one of + - * /")
    return f"{a} {op} {b} = {mixed(r)} = {num(float(r))}"


@cap("Reduce a fraction to its lowest terms.", "3/4", fraction="18/24")
def simplify_fraction(fraction: str):
    return mixed(F(fraction))


@cap("Turn a decimal, recurring or not, into an exact fraction. Write recurring digits in brackets: 0.1(6).", "1/6", decimal="0.1(6)")
def decimal_to_fraction(decimal: str):
    m = re.fullmatch(r"(-?)(\d*)\.(\d*)\((\d+)\)", decimal.strip())
    if not m:
        return mixed(F(decimal))
    sign, w, a, r = m.groups()
    v = Fraction(int((w or "0") + a + r) - int((w or "0") + a), 10**len(a) * (10**len(r) - 1))
    return mixed(-v if sign else v)


@cap("Turn a fraction into a decimal, showing which digits recur.", "0.(142857)", fraction="1/7")
def fraction_to_decimal(fraction: str):
    f = F(fraction)
    w, r = divmod(abs(f.numerator), f.denominator)
    seen, d = {}, ""
    while r and r not in seen and len(d) < 400:
        seen[r] = len(d)
        r *= 10
        d += str(r // f.denominator)
        r %= f.denominator
    if r and r in seen:
        d = d[:seen[r]] + "(" + d[seen[r]:] + ")"
    return ("-" if f < 0 else "") + str(w) + ("." + d if d else "")


@cap("Put fractions in order, smallest first.", "1/3 < 2/5 < 1/2", fractions="1/2, 1/3, 2/5")
def order_fractions(fractions: str):
    return " < ".join(items(fractions)[i] for i in sorted(range(len(items(fractions))), key=lambda i: F(items(fractions)[i])))


@cap("A number as a continued fraction, with the best simple fractions near it.", "355/113", number=math.pi)
def best_rational(number: float):
    out, seen = [], set()
    for d in (10, 100, 1000, 10000):
        f = Fraction(number).limit_denominator(d)
        if f not in seen:
            seen.add(f)
            out.append(f"{f} (off by {abs(float(f) - number):.2g})")
    return out


@cap("Highest common factor of several numbers, by prime factors.", "HCF = 12", numbers="24, 36, 60")
def hcf_working(numbers: str):
    v = [int(x) for x in nums(numbers)]
    return "\n".join(f"{n} = {pf(n)}" for n in v) + f"\nHCF = {math.gcd(*v)}"


@cap("Lowest common multiple of several numbers, by prime factors.", "LCM = 360", numbers="24, 36, 60")
def lcm_working(numbers: str):
    v = [int(x) for x in nums(numbers)]
    return "\n".join(f"{n} = {pf(n)}" for n in v) + f"\nLCM = {math.lcm(*v)}"


@cap("Prime factors of a number.", "2^3 x 3^2 x 5", number=360)
def prime_factors(number: int):
    return f"{number} = {pf(number)}"


@cap("Every divisor of a number, how many there are and what they add up to.", "count 8", number=24)
def divisors(number: int):
    n = abs(int(number))
    if not 0 < n <= 10**12:
        raise Bad("give a whole number between 1 and a million million")
    d = sorted({x for i in range(1, math.isqrt(n) + 1) if n % i == 0 for x in (i, n // i)})
    return f"{', '.join(map(str, d))}\ncount {len(d)}, sum {sum(d)}"


@cap("Prime numbers between two limits.", "11, 13, 17, 19", low=10, high=20)
def primes_between(low: int, high: int):
    if high > 5_000_000:
        raise Bad("keep the upper limit under five million")
    if high < low:
        low, high = high, low
    if high < 2:
        return "none: the first prime is 2"
    s = bytearray([1]) * (high + 1)
    s[0:2] = b"\0\0"
    for i in range(2, math.isqrt(high) + 1):
        if s[i]:
            s[i * i::i] = bytes(len(range(i * i, high + 1, i)))
    p = [i for i in range(max(low, 2), high + 1) if s[i]]
    if not p:
        return f"no primes from {low} to {high}"
    return ", ".join(map(str, p[:300])) + (f" ... {len(p)} in all" if len(p) > 300 else "")


@cap("The nearest primes either side of a number.", "97 and 101", number=100)
def nearest_primes(number: int):
    if number > 10**12:
        raise Bad("that is too large")
    ok = lambda n: n > 1 and all(n % i for i in range(2, math.isqrt(n) + 1))
    a, b = number - 1, number + 1
    while a > 1 and not ok(a):
        a -= 1
    while not ok(b):
        b += 1
    return f"{a if a > 1 else 'none'} and {b}" + (f" ({number} is prime itself)" if ok(number) else "")


@cap("Euler's totient: how many smaller numbers share no factor with this one.", 12, number=36)
def euler_totient(number: int):
    r = number
    for p in factors(number):
        r -= r // p
    return r


@cap("a to the power b, modulo m, however large b is.", 4, base=2, exponent=10, modulus=6)
def modular_power(base: int, exponent: int, modulus: int):
    if modulus == 0:
        raise Bad("the modulus cannot be 0")
    if exponent < 0 and math.gcd(base, modulus) != 1:
        raise Bad(f"{base} has no inverse modulo {modulus}, so a negative power has no value")
    return pow(base, exponent, modulus)


@cap("The inverse of a number modulo m.", 4, number=3, modulus=11)
def modular_inverse(number: int, modulus: int):
    try:
        return pow(number, -1, modulus)
    except ValueError:
        raise Bad(f"{number} has no inverse modulo {modulus}; they share a factor") from None


@cap("The last digits of a huge power, such as 7^2026.", "last digit 9", base=7, exponent=2026)
def last_digit_of_power(base: int, exponent: int):
    if exponent < 0:
        raise Bad("use a power of 0 or more")
    return f"last digit {pow(base, exponent, 10)}, last two {pow(base, exponent, 100):02d}"


@cap("Whether a number is divisible by 2 to 13, and why, using the school rules.", "3: yes", number=132)
def divisibility_tests(number: int):
    s = str(abs(number))
    why = {2: f"last digit {s[-1]}", 3: f"digits add to {sum(map(int, s))}", 4: f"last two digits {s[-2:]}", 5: f"last digit {s[-1]}",
           6: "needs both 2 and 3", 8: f"last three digits {s[-3:]}", 9: f"digits add to {sum(map(int, s))}", 10: f"last digit {s[-1]}",
           11: f"alternating digit sum {sum(int(c) * (-1)**i for i, c in enumerate(reversed(s)))}"}
    return "\n".join(f"{d}: {'yes' if number % d == 0 else 'no'}{' (' + why[d] + ')' if d in why else ''}" for d in range(2, 14))


@cap("Say what kind of number this is: prime, perfect, square, triangular, Armstrong, palindrome and more.", "perfect", number=28)
def number_properties(number: int):
    n = int(number)
    if not 0 < n < 10**12:
        raise Bad("give a whole number between 1 and a million million")
    dv = sum(x for i in range(1, math.isqrt(n) + 1) if n % i == 0 for x in {i, n // i}) - n
    s, r = str(n), math.isqrt(n)
    out = ["even" if n % 2 == 0 else "odd", "prime" if dv == 1 else "composite" if n > 1 else "neither prime nor composite"]
    tests = {"perfect": dv == n, "abundant": dv > n, "square": r * r == n, "cube": round(n ** (1 / 3))**3 == n,
             "triangular": math.isqrt(8 * n + 1)**2 == 8 * n + 1, "palindrome": s == s[::-1], "Armstrong": sum(int(c)**len(s) for c in s) == n,
             "Harshad": n % sum(map(int, s)) == 0, "Fibonacci": any(math.isqrt(5 * n * n + k)**2 == 5 * n * n + k for k in (4, -4)), "power of 2": n & (n - 1) == 0}
    return ", ".join(out + [k for k, v in tests.items() if v])


@cap("Solve two linear equations in two unknowns (any letters), with the elimination shown.", "x = 2, y = 1", first="2x + 3y = 7", second="x - y = 1")
def simultaneous_equations(first: str, second: str):
    ls = sorted(set(re.findall(r"[A-Za-z]", first + second)))
    if len(ls) != 2:
        raise Bad("give two equations that share two unknowns, like 2x + 3y = 7 and x - y = 1")
    p, q = ls
    term = rf"([+-]?)(\d*(?:\.\d+)?(?:/\d+)?)([{p}{q}]?)"

    def rd(e):
        e = e.replace(" ", "").replace("*", "").replace("−", "-")
        if e.count("=") != 1 or not re.fullmatch(rf"(?:{term})+=(?:{term})+", e):
            raise Bad(f"{e!r} is not a plain linear equation such as 2{p} + 3{q} = 7; solve_system handles others")
        l, r = e.split("=")
        t = [Fraction(0)] * 3
        for side, sg in ((l, 1), (r, -1)):
            for s, c, v in re.findall(term, side):
                if c or v:
                    k = Fraction(c or 1) * (-1 if s == "-" else 1) * sg
                    t[ls.index(v) if v else 2] += k
        return t[0], t[1], -t[2]
    a, b, c = rd(first)
    d, e, f = rd(second)
    D = a * e - b * d
    if D == 0:
        return "no single answer: " + ("the two equations are the same line" if a * f == c * d and b * f == c * e else "the lines are parallel")
    x, y = (c * e - b * f) / D, (a * f - c * d) / D
    return f"determinant = {a}*{e} - {b}*{d} = {D}\n{p} = {x}, {q} = {y}"


@cap("Solve three linear equations. Each row is the coefficients then the constant: '1 1 1 6; 0 2 5 -4; 2 5 -1 27'.", "5, 3, -2", rows="1 1 1 6; 0 2 5 -4; 2 5 -1 27")
def linear_system(rows: str):
    m = [[Fraction(str(x)) for x in nums(r)] for r in rows.split(";")]
    n = len(m)
    if any(len(r) != n + 1 for r in m):
        raise Bad(f"{n} equations need {n + 1} numbers each")
    for i in range(n):
        p = next((r for r in range(i, n) if m[r][i]), None)
        if p is None:
            raise Bad("there is no single solution")
        m[i], m[p] = m[p], m[i]
        m[i] = [x / m[i][i] for x in m[i]]
        for r in range(n):
            if r != i:
                m[r] = [x - m[r][i] * y for x, y in zip(m[r], m[i])]
    return ", ".join(str(r[-1]) for r in m)


@cap("Factorise ax^2 + bx + c into two brackets by splitting the middle term.", "(2x + 1)(x + 3)", a=2, b=7, c=3)
def factorise_quadratic(a: int, b: int, c: int):
    P = a * c
    if not a:
        raise Bad("a cannot be zero in a quadratic")
    disc = b * b - 4 * a * c
    if disc < 0 or math.isqrt(disc)**2 != disc:      # no need to hunt for factors
        return f"it does not factorise with whole numbers (discriminant {disc})"
    root = math.isqrt(disc)
    for m in ((b - root) // 2, (b + root) // 2):
        n = b - m
        if m * n == P:
            g = math.gcd(a, m) or 1
            g = -g if a < 0 else g
            p, q = a // g, m // g
            h = Fraction(n, p) if p else Fraction(0)
            if h.denominator == 1:
                br = lambda k, z: f"({'' if k == 1 else '-' if k == -1 else k}x {'+' if z >= 0 else '-'} {abs(z)})"
                return f"split {b}x as {m}x + {n}x (they multiply to {P})\n= {br(p, q)}{br(g, int(h))}"
    return f"it does not factorise with whole numbers (discriminant {b * b - 4 * a * c})"


@cap("Write a quadratic in completed-square form with its turning point.", "(x + 3)^2 - 4", a=1, b=6, c=5)
def complete_the_square(a: float, b: float, c: float):
    a, b, c = F(a), F(b), F(c)
    if not a:
        raise Bad("a cannot be zero")
    h, k = b / (2 * a), c - b * b / (4 * a)
    sq = f"(x {'+' if h >= 0 else '-'} {abs(h)})^2" if h else "x^2"
    return (f"{'' if a == 1 else '-' if a == -1 else a}{sq}{f' {chr(43) if k > 0 else chr(45)} {abs(k)}' if k else ''}\n"
            f"{'minimum' if a > 0 else 'maximum'} at ({-h}, {k})")


def poly(text) -> list[Fraction]:
    return [Fraction(str(x)) for x in nums(text)]


def show_poly(c) -> str:
    n, out = len(c) - 1, []
    for i, k in enumerate(c):
        if k:
            e = n - i
            body = ("" if abs(k) == 1 and e else str(abs(k))) + ("x" if e == 1 else f"x^{e}" if e else "")
            out.append((" - " if k < 0 else " + ") + body)
    s = "".join(out) or " + 0"
    return s[3:] if s.startswith(" + ") else "-" + s[3:]


@cap("Factor theorem: rational roots of a polynomial. Coefficients highest power first.", "(x - 1)(x - 2)(x - 3)", coefficients="1 -6 11 -6")
def polynomial_factors(coefficients: str):
    c, out = poly(coefficients), []
    mult = math.lcm(*[x.denominator for x in c])
    lead = int(c[0] * mult)
    while len(c) > 1:
        if c[-1] == 0:
            r = Fraction(0)
        else:
            d = lambda n: [i for i in range(1, abs(n) + 1) if n % i == 0] if abs(n) < 200000 else [1]
            cs = [int(x * mult) for x in c]
            r = next((s * Fraction(p, q) for p in d(cs[-1]) for q in d(cs[0]) for s in (1, -1)
                      if sum(k * (s * Fraction(p, q))**(len(c) - 1 - i) for i, k in enumerate(c)) == 0), None)
        if r is None:
            break
        out.append(r)
        q = [c[0]]
        for k in c[1:-1]:
            q.append(k + q[-1] * r)
        c = q
    br = "".join(f"(x {'-' if r >= 0 else '+'} {abs(r)})" if r else "x" for r in sorted(out))
    rest = "" if c == [1] else f"({show_poly(c)})" if len(c) > 1 else f"{c[0]}"
    return f"{rest if len(c) == 1 else ''}{br}{rest if len(c) > 1 else ''}\nroots: {', '.join(map(str, sorted(out))) or 'none rational'}"


@cap("Remainder theorem: the remainder when a polynomial is divided by (x - a).", "remainder 6", coefficients="1 0 0 -2", a=2)
def remainder_theorem(coefficients: str, a: float):
    c, r = poly(coefficients), F(a)
    v = sum(k * r**(len(c) - 1 - i) for i, k in enumerate(c))
    return f"f({r}) = {v}, so the remainder {v}" + (f" - (x - {r}) is a factor" if v == 0 else "")


@cap("Divide one polynomial by another. Coefficients highest power first.", "quotient x + 3", dividend="1 5 6", divisor="1 2")
def polynomial_division(dividend: str, divisor: str):
    a, b = poly(dividend), poly(divisor)
    q = []
    while len(a) >= len(b):
        k = a[0] / b[0]
        q.append(k)
        a = [x - k * (b[i] if i < len(b) else 0) for i, x in enumerate(a)][1:]
    return f"quotient {show_poly(q or [Fraction(0)])}, remainder {show_poly(a or [Fraction(0)])}"


@cap("Multiply two polynomials.", "x^2 - 1", first="1 1", second="1 -1")
def polynomial_multiply(first: str, second: str):
    a, b = poly(first), poly(second)
    r = [Fraction(0)] * (len(a) + len(b) - 1)
    for i, x in enumerate(a):
        for j, y in enumerate(b):
            r[i + j] += x * y
    return show_poly(r)


@cap("Differentiate a polynomial.", "3x^2 + 4x", coefficients="1 2 0 5")
def differentiate_polynomial(coefficients: str):
    c = poly(coefficients)
    return show_poly([k * (len(c) - 1 - i) for i, k in enumerate(c[:-1])] or [Fraction(0)])


@cap("Integrate a polynomial, and between two limits if they are given.", "area 9", coefficients="1 0 0", low=0, high=3)
def integrate_polynomial(coefficients: str, low: float = None, high: float = None):
    c = poly(coefficients)
    r = [k / (len(c) - i) for i, k in enumerate(c)] + [Fraction(0)]
    out = show_poly(r) + " + C"
    if low is not None and high is not None:
        at = lambda x: sum(k * F(x)**(len(r) - 1 - i) for i, k in enumerate(r))
        out += f"\narea {at(high) - at(low)}"
    return out


@cap("Slope of any function at a point, numerically. Use x as the variable.", lambda g: "gradient 6" in g, function="x^2", x=3)
def gradient_at(function: str, x: float):
    h = 1e-5 * max(1, abs(x))
    f = lambda t: safe_eval(function, {"x": t})
    return f"value {num(f(x))}, gradient {num(round((f(x + h) - f(x - h)) / (2 * h), 6))}"


@cap("Area under any curve between two limits, by Simpson's rule.", 2.0, function="sin(x)", low=0, high=math.pi)
def area_under_curve(function: str, low: float, high: float):
    n = 2000
    h = (high - low) / n
    f = lambda t: safe_eval(function, {"x": t})
    return round(h / 3 * sum((1 if i in (0, n) else 4 if i % 2 else 2) * f(low + i * h) for i in range(n + 1)), 8)


@cap("Where a function crosses zero between two limits.", "2", function="x^2 - 4", low=0, high=10)
def find_roots(function: str, low: float = -100, high: float = 100):
    f = lambda t: safe_eval(function, {"x": t})
    out, n = [], 2000
    xs = [low + (high - low) * i / n for i in range(n + 1)]
    for a, b in zip(xs, xs[1:]):
        try:
            fa, fb = f(a), f(b)
        except (ValueError, ArithmeticError):
            continue
        if fa == 0:
            out.append(a)
        elif fa * fb < 0:
            for _ in range(80):
                m = (a + b) / 2
                a, b = (m, b) if f(a) * f(m) > 0 else (a, m)
            out.append(m)
    return ", ".join(num(round(x, 8)) for x in out[:30]) or "it does not cross zero there"


@cap("A table of values for plotting a graph.", "3  9", function="x^2", low=0, high=4, step=1)
def table_of_values(function: str, low: float = -5, high: float = 5, step: float = 1):
    n = int((high - low) / step) + 1
    if not 0 < n <= 400:
        raise Bad("that would be too many rows; use a bigger step")
    return "\n".join(f"{num(low + i * step)}  {num(safe_eval(function, {'x': low + i * step}))}" for i in range(n))


@cap("Sketch the graph of a function in text.", "*", function="x^2 - 3", low=-3, high=3)
def plot_function(function: str, low: float = -10, high: float = 10):
    W, H, p = 61, 19, []
    for i in range(W):
        try:
            p.append(float(safe_eval(function, {"x": low + (high - low) * i / (W - 1)})))
        except (ValueError, ArithmeticError):
            p.append(None)
    v = sorted(y for y in p if y is not None)
    if not v:
        raise Bad("the function has no values there")
    lo, hi = v[int(len(v) * .02)], v[int(len(v) * .98) - (len(v) > 50)]
    hi = hi if hi > lo else lo + 1
    g = [[" "] * W for _ in range(H)]
    if lo <= 0 <= hi:
        g[round((hi - 0) / (hi - lo) * (H - 1))] = ["-"] * W
    if low <= 0 <= high:
        for r in g:
            r[round(-low / (high - low) * (W - 1))] = "|"
    for i, y in enumerate(p):
        if y is not None and lo <= y <= hi:
            g[round((hi - y) / (hi - lo) * (H - 1))][i] = "*"
    return f"y from {num(lo)} to {num(hi)}, x from {num(low)} to {num(high)}\n" + "\n".join("".join(r) for r in g)


def M(text) -> list[list[Fraction]]:
    r = [[Fraction(str(x)) for x in nums(l)] for l in str(text).replace("\n", ";").split(";") if l.strip()]
    if len({len(x) for x in r}) != 1:
        raise Bad("every row needs the same number of values")
    return r


def sm(m) -> str:
    s = [[str(x) for x in r] for r in m]
    w = max(len(x) for r in s for x in r)
    return "\n".join("[ " + "  ".join(x.rjust(w) for x in r) + " ]" for r in s)


@cap("Add or subtract matrices. Rows separated by ';'.", "6   8", a="1 2; 3 4", b="5 6; 7 8")
def matrix_add(a: str, b: str, subtract: bool = False):
    x, y = M(a), M(b)
    if (len(x), len(x[0])) != (len(y), len(y[0])):
        raise Bad("they are different sizes")
    return sm([[p - q if subtract else p + q for p, q in zip(r, s)] for r, s in zip(x, y)])


@cap("Multiply two matrices.", "[ 19  22 ]", a="1 2; 3 4", b="5 6; 7 8")
def matrix_multiply(a: str, b: str):
    x, y = M(a), M(b)
    if len(x[0]) != len(y):
        raise Bad(f"cannot multiply {len(x)}x{len(x[0])} by {len(y)}x{len(y[0])}: the inner sizes must match")
    return sm([[sum(p * q for p, q in zip(r, c)) for c in zip(*y)] for r in x])


def _det(m):
    if len(m) == 1:
        return m[0][0]
    return sum((-1)**j * m[0][j] * _det([r[:j] + r[j + 1:] for r in m[1:]]) for j in range(len(m)) if m[0][j])


@cap("Determinant of a square matrix.", "-2", matrix="1 2; 3 4")
def matrix_determinant(matrix: str):
    m = M(matrix)
    if len(m) != len(m[0]) or len(m) > 8:
        raise Bad("it has to be square, up to 8 by 8")
    return str(_det(m))


@cap("Inverse of a square matrix, as exact fractions.", "3/2", matrix="1 2; 3 4")
def matrix_inverse(matrix: str):
    m = M(matrix)
    n = len(m)
    if n != len(m[0]):
        raise Bad("it has to be square")
    a = [r + [Fraction(i == j) for j in range(n)] for i, r in enumerate(m)]
    for i in range(n):
        p = next((r for r in range(i, n) if a[r][i]), None)
        if p is None:
            raise Bad("its determinant is zero, so there is no inverse")
        a[i], a[p] = a[p], a[i]
        a[i] = [x / a[i][i] for x in a[i]]
        for r in range(n):
            if r != i:
                a[r] = [x - a[r][i] * y for x, y in zip(a[r], a[i])]
    return sm([r[n:] for r in a])


@cap("Swap the rows and columns of a matrix.", "[ 1  3 ]", matrix="1 2; 3 4")
def matrix_transpose(matrix: str):
    return sm(list(zip(*M(matrix))))


@cap("Raise a square matrix to a power.", "[ 1  5 ]", matrix="1 1; 0 1", power=5)
def matrix_power(matrix: str, power: int):
    m = M(matrix)
    if not 1 <= power <= 200:
        raise Bad("use a power from 1 to 200")
    r = m
    for _ in range(power - 1):
        r = [[sum(p * q for p, q in zip(x, c)) for c in zip(*m)] for x in r]
    return sm(r)


@cap("Eigenvalues of a 2 by 2 matrix.", "3 and 1", matrix="2 1; 1 2")
def eigenvalues_2x2(matrix: str):
    (a, b), (c, d) = [[float(x) for x in r] for r in M(matrix)]
    t, D = a + d, a * d - b * c
    q = t * t / 4 - D
    return f"{num(t / 2 + q**.5)} and {num(t / 2 - q**.5)}" if q >= 0 else f"{num(t / 2)} +/- {num((-q)**.5)}i"


@cap("Dot product, lengths and angle between two vectors.", "angle 90", a="1 0", b="0 2")
def vector_angle(a: str, b: str):
    x, y = nums(a), nums(b)
    d, p, q = sum(i * j for i, j in zip(x, y)), math.hypot(*x), math.hypot(*y)
    return f"dot {num(d)}, lengths {num(p)} and {num(q)}, angle {num(round(math.degrees(math.acos(max(-1, min(1, d / (p * q))))), 4))} degrees"


@cap("Cross product of two 3D vectors.", "0, 0, 1", a="1 0 0", b="0 1 0")
def vector_cross(a: str, b: str):
    x, y = nums(a), nums(b)
    return [x[1] * y[2] - x[2] * y[1], x[2] * y[0] - x[0] * y[2], x[0] * y[1] - x[1] * y[0]]


@cap("Reflect a point in an axis, the origin, or a line such as x=2 or y=-1.", "(1, 3)", x=3, y=3, line="x=2")
def reflect_point(x: float, y: float, line: str):
    l = line.lower().replace(" ", "")
    s = {"x-axis": (x, -y), "xaxis": (x, -y), "y=0": (x, -y), "y-axis": (-x, y), "yaxis": (-x, y), "x=0": (-x, y), "origin": (-x, -y), "y=x": (y, x), "y=-x": (-y, -x)}
    if l in s:
        p = s[l]
    else:
        m = re.fullmatch(r"([xy])=(-?[\d.]+)", l)
        if not m:
            raise Bad("give x-axis, y-axis, origin, y=x, or a line like x=2")
        k = float(m[2])
        p = (2 * k - x, y) if m[1] == "x" else (x, 2 * k - y)
    return f"({num(p[0])}, {num(p[1])})"


@cap("Rotate a point about another point, anticlockwise.", "(0, 1)", x=1, y=0, degrees=90)
def rotate_point(x: float, y: float, degrees: float, about_x: float = 0, about_y: float = 0):
    a = math.radians(degrees)
    dx, dy = x - about_x, y - about_y
    return f"({num(round(about_x + dx * math.cos(a) - dy * math.sin(a), 6) + 0.0)}, {num(round(about_y + dx * math.sin(a) + dy * math.cos(a), 6) + 0.0)})"


@cap("Equation of the line through two points, in both common forms.", "y = 2x + 1", x1=0, y1=1, x2=2, y2=5)
def line_through_points(x1: float, y1: float, x2: float, y2: float):
    a, b, c, d = map(F, (x1, y1, x2, y2))
    if a == c:
        return f"x = {a} (vertical, so it has no gradient)"
    m = (d - b) / (c - a)
    k = b - m * a
    if not m:
        return f"y = {b} (flat)\ngradient 0, y-intercept {b}, x-intercept none"
    return f"y = {'' if m == 1 else '-' if m == -1 else m}x {'+' if k >= 0 else '-'} {abs(k)}\ngradient {m}, y-intercept {k}, x-intercept {-k / m if m else 'none'}"


@cap("Area of a polygon from its corner points in order.", 12.0, points="0 0, 4 0, 4 3, 0 3")
def polygon_area_from_points(points: str):
    v = nums(points)
    p = list(zip(v[::2], v[1::2]))
    return abs(sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(p, p[1:] + p[:1]))) / 2


@cap("Circle through three points: its centre and radius.", "centre (1, 1)", points="0 0, 2 0, 0 2")
def circle_through_points(points: str):
    a, b, c, d, e, f = nums(points)
    D = 2 * (a * (d - f) + c * (f - b) + e * (b - d))
    if not D:
        raise Bad("the three points are in a straight line")
    A, B, C = a * a + b * b, c * c + d * d, e * e + f * f
    x, y = (A * (d - f) + B * (f - b) + C * (b - d)) / D, (A * (e - c) + B * (a - e) + C * (c - a)) / D
    return f"centre ({num(x)}, {num(y)}), radius {num(math.hypot(x - a, y - b))}"


@cap("Solve a triangle from any three of its sides and angles, including the two-answer case.", "right-angled", a=3, b=4, c=5)
def solve_triangle(a: float = 0, b: float = 0, c: float = 0, A: float = 0, B: float = 0, C: float = 0):
    s, g = [a, b, c], [A, B, C]
    sd, cs = lambda d: math.sin(math.radians(d)), lambda d: math.cos(math.radians(d))
    if sum(bool(x) for x in s + g) < 3 or not any(s):
        raise Bad("give three values with at least one side")
    sols = []
    if all(s):
        ang = []
        for i in range(3):
            x, y, z = s[i], s[(i + 1) % 3], s[(i + 2) % 3]
            q = (y * y + z * z - x * x) / (2 * y * z)
            if abs(q) >= 1:
                raise Bad("those three lengths cannot make a triangle")
            ang.append(math.degrees(math.acos(q)))
        sols.append((s, ang))
    elif sum(map(bool, g)) >= 2:
        i = g.index(0) if 0 in g else 2
        g[i] = g[i] or 180 - sum(g)
        k = next(j for j in range(3) if s[j])
        r = s[k] / sd(g[k])
        sols.append(([r * sd(x) for x in g], g))
    else:
        k = next(j for j in range(3) if g[j])
        o = [j for j in range(3) if j != k]
        if s[o[0]] and s[o[1]]:
            s[k] = math.sqrt(s[o[0]]**2 + s[o[1]]**2 - 2 * s[o[0]] * s[o[1]] * cs(g[k]))
            return solve_triangle(*s)
        j = next(x for x in o if s[x])
        q = s[j] * sd(g[k]) / s[k]
        if q > 1:
            raise Bad("no triangle fits those values")
        for cand in {round(math.degrees(math.asin(q)), 9), round(180 - math.degrees(math.asin(q)), 9)}:
            t = 180 - g[k] - cand
            if t > 0:
                gg, m = [0] * 3, 3 - k - j
                gg[k], gg[j], gg[m] = g[k], cand, t
                sols.append(([s[k] / sd(g[k]) * sd(x) for x in gg], gg))
    out = []
    for ss, gg in sols:
        p = sum(ss) / 2
        kind = ("equilateral" if max(ss) - min(ss) < 1e-9 else "isosceles" if len({round(x, 6) for x in ss}) == 2 else "scalene") + (", right-angled" if abs(max(gg) - 90) < 1e-6 else ", obtuse" if max(gg) > 90 else ", acute")
        out.append(f"sides {', '.join(num(round(x, 4)) for x in ss)}; angles {', '.join(num(round(x, 3)) for x in gg)}; area {num(round(math.sqrt(max(0, p * (p - ss[0]) * (p - ss[1]) * (p - ss[2]))), 4))}; {kind}")
    return ("two triangles fit:\n" if len(out) > 1 else "") + "\n".join(out)


@cap("Trig values of an angle, with exact surds for the standard ones.", "1/2", degrees=30)
def trig_values(degrees: float):
    ex = {0: "0", .5: "1/2", round(2**-.5, 9): "1/√2", round(3**.5 / 2, 9): "√3/2", 1: "1", round(3**-.5, 9): "1/√3", round(3**.5, 9): "√3"}
    r = math.radians(degrees)
    out = {}
    for n, v in (("sin", math.sin(r)), ("cos", math.cos(r)), ("tan", math.tan(r) if abs(math.cos(r)) > 1e-12 else None)):
        out[n] = "undefined" if v is None else ("-" if v < -1e-12 else "") + ex[round(abs(v), 9)] + f" = {num(round(v, 6))}" if round(abs(v), 9) in ex else num(round(v, 6))
    return out


@cap("Degrees to radians as a multiple of pi, or back again.", "π/3", degrees=60)
def degrees_radians(degrees: float = None, radians: float = None):
    if degrees is not None:
        f = F(degrees) / 180
        return f"{num(degrees)}° = {'' if f.numerator == 1 else f.numerator}π{'/' + str(f.denominator) if f.denominator > 1 else ''} = {num(math.radians(degrees))} rad"
    if radians is None:
        raise Bad("give degrees or radians")
    return f"{num(radians)} rad = {num(math.degrees(radians))}°"


@cap("Simplify a square root into surd form.", "6√2", number=72)
def simplify_surd(number: int):
    o = i = 1
    for p, e in factors(number).items():
        o *= p**(e // 2)
        i *= p**(e % 2)
    return f"√{number} = {'' if o == 1 and i > 1 else o}{'√' + str(i) if i > 1 else ''} = {num(math.sqrt(number))}"


@cap("Rationalise a/(b + √c).", "(2 - √3)", a=1, b=2, c=3)
def rationalise_surd(a: int, b: int, c: int):
    d = b * b - c
    if d == 0:
        raise Bad("the denominator is zero")
    f = Fraction(a, d)
    return f"{a}/({b} + √{c}) = {'' if f == 1 else str(f)}({b} - √{c}) = {num(a / (b + math.sqrt(c)))}"


@cap("A number in standard form, and to how many significant figures.", "3.2 x 10^-4", number="0.00032")
def standard_form(number: str):
    v = float(number)
    if not v:
        return "0"
    e = math.floor(math.log10(abs(v)))
    d = re.sub(r"[-.]|e.*", "", str(number).lower()).lstrip("0")
    return f"{num(round(v / 10**e, 10))} x 10^{e} ({len(d)} significant figures as written)"


@cap("Expand (a + b)^n with the binomial theorem.", "x^3 + 6x^2 + 12x + 8", a=1, b=2, n=3)
def binomial_expansion(a: int, b: int, n: int):
    if not 0 <= n <= 40:
        raise Bad("use a power from 0 to 40")
    return show_poly([Fraction(math.comb(n, k) * a**(n - k) * b**k) for k in range(n + 1)])


@cap("Rows of Pascal's triangle.", "1 4 6 4 1", rows=5)
def pascals_triangle(rows: int):
    rows = max(1, min(rows, 20))
    return "\n".join(" ".join(str(math.comb(n, k)) for k in range(n + 1)).center(4 * rows) for n in range(rows))


@cap("The first Fibonacci numbers.", "0, 1, 1, 2, 3, 5, 8", count=7)
def fibonacci(count: int):
    a, b, o = 0, 1, []
    for _ in range(max(1, min(count, 300))):
        o.append(a)
        a, b = b, a + b
    return ", ".join(map(str, o))


@cap("Follow the Collatz rule from a number down to 1.", "16 steps", number=7)
def collatz_steps(number: int):
    if number < 1:
        raise Bad("start from 1 or more")
    s = [number]
    while s[-1] != 1 and len(s) < 5000:
        s.append(s[-1] // 2 if s[-1] % 2 == 0 else 3 * s[-1] + 1)
    return f"{len(s) - 1} steps, peak {max(s)}\n{' '.join(map(str, s[:60]))}"


@cap("List every way to arrange some items.", "6 arrangements", things="a, b, c")
def list_arrangements(things: str, choose: int = 0):
    t = items(things)
    p = [", ".join(x) for x in permutations(t, choose or len(t))] if len(t) <= 7 else None
    if p is None:
        return f"{math.perm(len(t), choose or len(t)):,} arrangements - too many to list"
    return f"{len(p)} arrangements\n" + "\n".join(p[:200])


@cap("List every way to choose some of the items.", "3 choices", things="a, b, c", choose=2)
def list_choices(things: str, choose: int):
    t = items(things)
    if not 0 <= choose <= len(t):
        raise Bad(f"choose from 0 to {len(t)}, as there are {len(t)} items")
    n = math.comb(len(t), choose)
    return f"{n:,} choices\n" + ("\n".join(", ".join(x) for x in combinations(t, choose)) if n <= 300 else "too many to list")


@cap("How many different arrangements a word's letters have, repeats allowed for.", 34650, word="MISSISSIPPI")
def word_arrangements(word: str):
    word = "".join(c for c in word if c.isalnum())
    if not 0 < len(word) <= 200:
        raise Bad("give one word of up to 200 letters")
    n = math.factorial(len(word))
    for c in Counter(word.upper()).values():
        n //= math.factorial(c)
    return n


@cap("Chance of exactly, at most and at least k successes in n tries.", "exactly 3: 0.117", n=10, k=3, chance=0.5)
def binomial_probability(n: int, k: int, chance: float):
    if not 0 <= chance <= 1:
        raise Bad("write the chance from 0 to 1, for example 0.3 for 30%")
    if not 0 <= k <= n:
        raise Bad(f"k must be from 0 to {n}")
    if n > 100_000:
        raise Bad("keep n at 100,000 or less")
    if chance in (0, 1):
        p = [float(i == n * chance) for i in range(n + 1)]
    else:                              # through logarithms, so large n stays quick
        a, b, top = math.log(chance), math.log1p(-chance), math.lgamma(n + 1)
        p = [math.exp(top - math.lgamma(i + 1) - math.lgamma(n - i + 1) + i * a + (n - i) * b)
             for i in range(n + 1)]
    return f"exactly {k}: {p[k]:.4f}\nat most {k}: {sum(p[:k + 1]):.4f}\nat least {k}: {sum(p[k:]):.4f}\nexpected: {num(n * chance)}"


@cap("Chance of k events when they average a certain rate.", "exactly 2: 0.2240", rate=3, k=2)
def poisson_probability(rate: float, k: int):
    if rate <= 0 or not 0 <= k <= 100_000:
        raise Bad("the average must be above 0 and k from 0 to 100,000")
    p = [math.exp(i * math.log(rate) - rate - math.lgamma(i + 1)) for i in range(k + 1)]
    return f"exactly {k}: {p[-1]:.4f}\nat most {k}: {sum(p):.4f}"


@cap("Share of a normal distribution below, above or between values.", "between: 68.27%", mean=0, sd=1, low=-1, high=1)
def normal_probability(mean: float, sd: float, low: float = None, high: float = None):
    d = st.NormalDist(mean, sd)
    o = [f"below {num(x)}: {d.cdf(x):.2%}" for x in (low, high) if x is not None]
    if low is not None and high is not None:
        o.append(f"between: {d.cdf(high) - d.cdf(low):.2%}")
    return o


@cap("Confidence interval for an average, from the data.", "95%", numbers="12 15 14 10 13 16 11 14", confidence=95)
def confidence_interval(numbers: str, confidence: float = 95):
    v = nums(numbers)
    z, m = st.NormalDist().inv_cdf(.5 + confidence / 200), st.mean(v)
    e = z * st.stdev(v) / math.sqrt(len(v))
    return f"{num(round(m, 4))} +/- {num(round(e, 4))} ({num(confidence)}%): {num(round(m - e, 4))} to {num(round(m + e, 4))}" + (" (small sample, so really a little wider)" if len(v) < 30 else "")


@cap("Did version B really beat version A? Compares two conversion rates.", "real difference", a_visitors=1000, a_conversions=50, b_visitors=1000, b_conversions=80)
def ab_test(a_visitors: int, a_conversions: int, b_visitors: int, b_conversions: int):
    p, q = a_conversions / a_visitors, b_conversions / b_visitors
    m = (a_conversions + b_conversions) / (a_visitors + b_visitors)
    z = (q - p) / math.sqrt(m * (1 - m) * (1 / a_visitors + 1 / b_visitors))
    pv = 2 * (1 - st.NormalDist().cdf(abs(z)))
    return f"A {p:.2%}, B {q:.2%} ({(q - p) / p:+.1%})\np = {pv:.4f}: " + ("a real difference" if pv < .05 else "this could easily be chance; keep testing")


@cap("Correlation and best-fit line for paired data.", "r = 1", x="1 2 3 4", y="2 4 6 8")
def linear_regression(x: str, y: str):
    a, b = nums(x), nums(y)
    if len(a) != len(b):
        raise Bad(f"there are {len(a)} x values and {len(b)} y values")
    s, i = st.linear_regression(a, b)
    r = st.correlation(a, b)
    return f"y = {num(round(s, 6))}x {'+' if i >= 0 else '-'} {num(round(abs(i), 6))}\nr = {num(round(r, 4))}, r squared = {num(round(r * r, 4))}"


@cap("Rank correlation, for data where only the order matters.", 1.0, x="1 5 9", y="2 30 400")
def rank_correlation(x: str, y: str):
    return round(st.correlation(nums(x), nums(y), method="ranked"), 6)


@cap("Mean of a frequency table with the f times x column shown.", "mean = 3", values="1 2 3 4 5", frequencies="1 2 4 2 1")
def frequency_table_mean(values: str, frequencies: str):
    v, f = nums(values), nums(frequencies)
    r = [f"{num(a):>8} {num(b):>8} {num(a * b):>10}" for a, b in zip(v, f)]
    return f"{'x':>8} {'f':>8} {'fx':>10}\n" + "\n".join(r) + f"\n{'':8} {num(sum(f)):>8} {num(sum(a * b for a, b in zip(v, f))):>10}\nmean = {num(sum(a * b for a, b in zip(v, f)) / sum(f))}"


@cap("Cumulative frequencies with median and quartiles read off them, as for an ogive.", "median 25", classes="0-10, 10-20, 20-30, 30-40, 40-50", frequencies="5 10 20 10 5")
def cumulative_frequency(classes: str, frequencies: str):
    c = [tuple(map(float, re.findall(r"[\d.]+", x))) for x in items(classes)]
    f = nums(frequencies)
    n, run, rows = sum(f), 0, []
    cum = []
    for (a, b), k in zip(c, f):
        run += k
        cum.append(run)
        rows.append(f"{num(a)}-{num(b)}  {num(k)}  {num(run)}")

    def at(q):
        i = next(i for i, x in enumerate(cum) if x >= q)
        return c[i][0] + (q - (cum[i - 1] if i else 0)) / f[i] * (c[i][1] - c[i][0])
    return "class  f  cumulative\n" + "\n".join(rows) + f"\nmedian {num(at(n / 2))}, Q1 {num(at(n / 4))}, Q3 {num(at(3 * n / 4))}, interquartile range {num(at(3 * n / 4) - at(n / 4))}"


@cap("The value below which a given percentage of the data falls.", 4.6, numbers="1 2 3 4 5", percent=90)
def percentile(numbers: str, percent: float):
    v = sorted(nums(numbers))
    k = (len(v) - 1) * percent / 100
    i = int(k)
    return v[i] + (v[min(i + 1, len(v) - 1)] - v[i]) * (k - i)


@cap("Moving average of a series.", "2, 3, 4", numbers="1 2 3 4 5", window=3)
def moving_average(numbers: str, window: int):
    v = nums(numbers)
    if not 1 <= window <= len(v):
        raise Bad(f"the window must be from 1 to {len(v)}, at most the count of numbers")
    return [sum(v[i:i + window]) / window for i in range(len(v) - window + 1)]


@cap("Geometric and harmonic means beside the ordinary one.", "geometric 4", numbers="2 8")
def three_means(numbers: str):
    v = nums(numbers)
    return f"arithmetic {num(st.mean(v))}, geometric {num(round(st.geometric_mean(v), 9))}, harmonic {num(round(st.harmonic_mean(v), 9))}"


@cap("Average where some values count for more.", 85.0, values="80 90", weights="1 1")
def weighted_average(values: str, weights: str):
    v, w = nums(values), nums(weights)
    return sum(a * b for a, b in zip(v, w)) / sum(w)


@cap("Share an amount in a ratio.", "20, 30, 50", amount=100, ratio="2:3:5")
def divide_in_ratio(amount: float, ratio: str):
    r = nums(ratio.replace(":", " "))
    return [amount * x / sum(r) for x in r]


@cap("Simplify a ratio, decimals and fractions included.", "3 : 4", ratio="0.75 : 1")
def simplify_ratio(ratio: str):
    f = [F(x) for x in ratio.split(":")]
    m = math.lcm(*[x.denominator for x in f])
    v = [int(x * m) for x in f]
    g = math.gcd(*v)
    return " : ".join(str(x // g) for x in v)


@cap("Union, intersection and differences of two sets.", "both: 2, 3", a="1, 2, 3", b="2, 3, 4")
def set_operations(a: str, b: str):
    x, y = list(dict.fromkeys(items(a))), list(dict.fromkeys(items(b)))
    j = lambda z: ", ".join(z) or "(none)"
    return f"either: {j(x + [i for i in y if i not in x])}\nboth: {j([i for i in x if i in y])}\nonly first: {j([i for i in x if i not in y])}\nonly second: {j([i for i in y if i not in x])}"


@cap("Every subset of a small set.", "8 subsets", things="a, b, c")
def power_set(things: str):
    t = items(things)
    if len(t) > 10:
        return f"{2**len(t):,} subsets - too many to list"
    s = ["{" + ", ".join(c) + "}" for k in range(len(t) + 1) for c in combinations(t, k)]
    return f"{len(s)} subsets\n" + "\n".join(s)


@cap("Truth table for a logic expression using and, or, not, ->, ==.", "T F | F", expression="p and q")
def truth_table(expression: str):
    import ast
    e = re.sub(r"\s*(?:->|→|=>)\s*", " <= ", expression)
    e = e.replace("∧", " and ").replace("∨", " or ").replace("¬", " not ").replace("~", " not ")
    tree = ast.parse(e, mode="eval")
    ok = (ast.Expression, ast.BoolOp, ast.And, ast.Or, ast.UnaryOp, ast.Not, ast.Name, ast.Load, ast.Compare, ast.LtE, ast.Eq, ast.NotEq)
    if any(not isinstance(n, ok) for n in ast.walk(tree)):
        raise Bad("use only letters with and, or, not, -> and ==")
    v = sorted({n.id for n in ast.walk(tree) if isinstance(n, ast.Name)})
    if len(v) > 6:
        raise Bad("six letters at most")

    def ev(n, env):
        if isinstance(n, ast.Name):
            return env[n.id]
        if isinstance(n, ast.UnaryOp):
            return not ev(n.operand, env)
        if isinstance(n, ast.BoolOp):
            r = [ev(x, env) for x in n.values]
            return all(r) if isinstance(n.op, ast.And) else any(r)
        a, b = ev(n.left, env), ev(n.comparators[0], env)
        return {ast.LtE: a <= b, ast.Eq: a == b, ast.NotEq: a != b}[type(n.ops[0])]
    rows, res = [], []
    for c in product((True, False), repeat=len(v)):
        r = ev(tree.body, dict(zip(v, c)))
        res.append(r)
        rows.append(" ".join("T" if x else "F" for x in c) + " | " + ("T" if r else "F"))
    return " ".join(v) + " | " + expression + "\n" + "\n".join(rows) + ("\nalways true" if all(res) else "\nalways false" if not any(res) else "")


@cap("Long division with the steps written out.", "remainder 4", dividend=1234, divisor=5)
def long_division(dividend: int, divisor: int):
    if not divisor:
        raise Bad("nothing divides by zero")
    r, q, o = 0, "", []
    for d in str(abs(dividend)):
        c = r * 10 + int(d)
        k = c // abs(divisor)
        q += str(k)
        if k or q.strip("0"):
            o.append(f"{c} / {abs(divisor)} = {k}, {k} x {abs(divisor)} = {k * abs(divisor)}, leaves {c - k * abs(divisor)}")
        r = c - k * abs(divisor)
    return "\n".join(o) + f"\n= {int(q)} remainder {r}"


@cap("A multiplication table.", "7 x 8 = 56", number=7)
def times_table(number: int, up_to: int = 12):
    return "\n".join(f"{number} x {i} = {number * i}" for i in range(1, min(up_to, 100) + 1))


@cap("Quick mental route for squaring or multiplying two-digit numbers.", "2,021", a=43, b=47)
def mental_multiplication(a: int, b: int):
    m, d = (a + b) / 2, abs(a - b) / 2
    way = f"halfway is {num(m)}, each is {num(d)} away: {num(m)}² - {num(d)}² = {num(m * m)} - {num(d * d)}"
    return f"{way}\n{a} x {b} = {a * b:,}"


@cap("Write a number in words, in Indian or international style.", "twelve lakh thirty-four thousand", number=1234000)
def number_in_words(number: int, style: str = "indian"):
    n = abs(int(number))
    if n >= 10**15:
        raise Bad("that is too large to write out")
    ones = "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen".split()
    tens = "- - twenty thirty forty fifty sixty seventy eighty ninety".split()

    def u(k):
        if k < 20:
            return ones[k]
        if k < 100:
            return tens[k // 10] + ("-" + ones[k % 10] if k % 10 else "")
        return ones[k // 100] + " hundred" + (" and " + u(k % 100) if k % 100 else "")
    sc = [(10**7, "crore"), (10**5, "lakh"), (1000, "thousand")] if style.lower().startswith("ind") else [(10**12, "trillion"), (10**9, "billion"), (10**6, "million"), (1000, "thousand")]

    def w(k):
        for s, l in sc:
            if k >= s:
                return w(k // s) + f" {l}" + (" " + ("and " if k % s < 100 else "") + w(k % s) if k % s else "")
        return u(k)
    return ("minus " if number < 0 else "") + w(n)


@cap("A sum of money in words, as written on a cheque.", "Rupees One Thousand Five Hundred and Fifty Paise Only", amount=1500.50)
def amount_in_words(amount: float):
    r, p = divmod(round(amount * 100), 100)
    t = "Rupees " + number_in_words(r) + (f" and {number_in_words(p)} paise" if p else "") + " only"
    return " ".join(x if x == "and" else x[:1].upper() + x[1:] for x in t.split())


@cap("Group digits the Indian way (lakh, crore) and the international way.", "12,34,567", number=1234567)
def indian_number_format(number: float):
    s, _, d = f"{abs(number):.2f}".partition(".")
    h, t = s[:-3], s[-3:]
    g = re.sub(r"(?<=\d)(?=(?:\d\d)+$)", ",", h)
    z = abs(number)
    big = f"{num(z / 1e7)} crore" if z >= 1e7 else f"{num(z / 1e5)} lakh" if z >= 1e5 else ""
    return f"{'-' if number < 0 else ''}{g + ',' if g else ''}{t}{'.' + d if d != '00' else ''} (international {number:,.2f}{'; ' + big if big else ''})"
