"""Statistics on plain lists of numbers, worked with numpy and mpmath."""
import math

from .core import Bad, cap, group, items, lines, num, nums

group("statistics and forecasting")


def np():
    import numpy
    return numpy


def arr(v, least=2):
    a = np().array(nums(v))
    if len(a) < least:
        raise Bad(f"at least {least} numbers are needed")
    return a


def groups(text):
    g = [arr(x, 2) for x in str(text).replace(";", "\n").splitlines() if x.strip()]
    if len(g) < 2:
        raise Bad("give each group on its own line")
    return g


def ibeta(a, b, x):
    import mpmath
    return float(mpmath.betainc(a, b, 0, x, regularized=True))


def p_t(t, df):
    return ibeta(df / 2, .5, df / (df + t * t))


def p_f(f, a, b):
    return ibeta(b / 2, a / 2, b / (b + a * f)) if f > 0 else 1.0


def p_chi(x, k):
    import mpmath
    return float(mpmath.gammainc(k / 2, x / 2, mpmath.inf, regularized=True))


def verdict(p):
    return f"p = {p:.4g}: " + ("a difference this big is unlikely to be chance" if p < .05
                               else "this could easily be chance")


@cap("Do two groups really differ? Welch's t-test on two lists of numbers.", "p = 0.01707", first="1 2 3 4 5", second="4 5 6 7 8")
def t_test(first: str, second: str):
    a, b = arr(first), arr(second)
    va, vb = a.var(ddof=1) / len(a), b.var(ddof=1) / len(b)
    if va + vb == 0:
        raise Bad("neither list varies at all")
    t = (a.mean() - b.mean()) / math.sqrt(va + vb)
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1))
    return f"averages {num(a.mean())} and {num(b.mean())}\nt = {t:.4g}, {verdict(p_t(t, df))}"


@cap("Did the same people change? Paired t-test on before and after.", "average change 1", before="1 2 3 4", after="2 3 4 5.0001")
def paired_t_test(before: str, after: str):
    a, b = arr(before), arr(after)
    if len(a) != len(b):
        raise Bad("before and after need the same number of values")
    d = b - a
    if d.std(ddof=1) == 0:
        raise Bad("everyone changed by exactly the same amount")
    t = d.mean() / (d.std(ddof=1) / math.sqrt(len(d)))
    return f"average change {d.mean():.4g}\nt = {t:.4g}, {verdict(p_t(t, len(d) - 1))}"


@cap("Do several groups differ? One-way ANOVA, one group per line.", "F = 27", groups_of_numbers="1 2 3\n4 5 6\n7 8 9")
def anova(groups_of_numbers: str):
    g = groups(groups_of_numbers)
    al = np().concatenate(g)
    sb = sum(len(x) * (x.mean() - al.mean()) ** 2 for x in g)
    sw = sum(((x - x.mean()) ** 2).sum() for x in g)
    a, b = len(g) - 1, len(al) - len(g)
    if sw == 0:
        raise Bad("nothing varies inside the groups")
    f = (sb / a) / (sw / b)
    return f"averages {', '.join(num(x.mean()) for x in g)}\nF = {f:.4g}, {verdict(p_f(f, a, b))}"


@cap("Do counts match what was expected? Chi-squared test.", "chi-squared = 4", observed="60 40", expected="50 50")
def chi_squared_test(observed: str, expected: str = ""):
    o = arr(observed)
    e = arr(expected) if expected else np().full(len(o), o.mean())
    if len(e) != len(o) or (e <= 0).any():
        raise Bad("give one positive expected count for each observed one")
    e = e * o.sum() / e.sum()
    x = ((o - e) ** 2 / e).sum()
    return f"chi-squared = {x:.4g}, {verdict(p_chi(x, len(o) - 1))}"


@cap("Are two things linked? Chi-squared test on a table of counts, one row per line.", "chi-squared = 12.15", table="30 10\n10 20")
def association_test(table: str):
    m = np().array([nums(r) for r in str(table).replace(";", "\n").splitlines() if r.strip()])
    if m.ndim != 2 or min(m.shape) < 2:
        raise Bad("give at least two rows and two columns")
    e = m.sum(1, keepdims=True) * m.sum(0, keepdims=True) / m.sum()
    x = ((m - e) ** 2 / e).sum()
    return f"chi-squared = {x:.4g}, {verdict(p_chi(x, (m.shape[0] - 1) * (m.shape[1] - 1)))}"


@cap("Do two groups differ, without assuming a bell curve? Mann-Whitney test.", "U = 0", first="1 2 3 4 5", second="6 7 8 9 10")
def mann_whitney(first: str, second: str):
    a, b = arr(first), arr(second)
    u = sum((x > y) + .5 * (x == y) for x in a for y in b)
    n, m = len(a), len(b)
    z = (u - n * m / 2) / math.sqrt(n * m * (n + m + 1) / 12)
    return f"U = {min(u, n * m - u):g}, {verdict(math.erfc(abs(z) / math.sqrt(2)))} (approximate for small groups)"


@cap("Correlation of two lists, with how sure it is.", "r = 1", first="1 2 3 4", second="2 4 6 8.001")
def correlation_test(first: str, second: str):
    a, b = arr(first, 3), arr(second, 3)
    if len(a) != len(b):
        raise Bad("both lists need the same length")
    r = float(np().corrcoef(a, b)[0, 1])
    if math.isnan(r):
        raise Bad("one of the lists never changes")
    t = r * math.sqrt((len(a) - 2) / max(1e-15, 1 - r * r))
    word = "very strong" if abs(r) > .8 else "strong" if abs(r) > .6 else "moderate" if abs(r) > .4 else "weak"
    return f"r = {r:.4g} ({word}, {'rising' if r > 0 else 'falling'} together)\n{verdict(p_t(t, len(a) - 2))}\nA link is not proof of a cause."


@cap("Fit a formula with several causes: last column is the result, one row per line.", "+ 2*a + 3*b", table="1 1 5\n2 1 7\n1 2 8\n3 3 15\n4 1 11")
def multiple_regression(table: str):
    n = np()
    m = n.array([nums(r) for r in lines(table) if r.strip()])
    if m.ndim != 2 or m.shape[0] <= m.shape[1]:
        raise Bad("there must be more rows than columns, all the same width")
    x = n.column_stack([n.ones(len(m)), m[:, :-1]])
    c, *_ = n.linalg.lstsq(x, m[:, -1], rcond=None)
    fit = x @ c
    ss = ((m[:, -1] - m[:, -1].mean()) ** 2).sum()
    r2 = 1 - ((m[:, -1] - fit) ** 2).sum() / ss if ss else 1
    return f"y = {c[0]:.4g} " + " ".join(f"+ {v:.4g}*{chr(97 + i)}" for i, v in enumerate(c[1:])).replace("+ -", "- ") + f"\nexplains {100 * r2:.1f}% of the variation"


@cap("Best fitting curve of a chosen degree through data.", "x^2", x="0 1 2 3", y="0 1 4 9", degree=2)
def fit_polynomial(x: str, y: str, degree: int = 2):
    a, b = arr(x), arr(y)
    if len(a) != len(b) or not 0 < degree < len(a) or degree > 8:
        raise Bad("the lists must match, and the degree must be below the number of points")
    c = np().polyfit(a, b, degree)
    big = max(abs(c))
    t = [f"{v:.4g}*x^{degree - i}" if degree - i else f"{v:.4g}" for i, v in enumerate(c) if abs(v) > big * 1e-9]
    return "y = " + " + ".join(t).replace("+ -", "- ").replace("1*x^", "x^")


@cap("Fit growth or decay: y = a * b^x.", "y = 3 * 2^x", x="0 1 2 3", y="3 6 12 24")
def fit_exponential(x: str, y: str):
    a, b = arr(x), arr(y)
    if len(a) != len(b) or (b <= 0).any():
        raise Bad("the lists must match and every y must be above zero")
    m, c = np().polyfit(a, np().log(b), 1)
    d = f"doubles every {math.log(2) / m:.4g}" if m > 0 else f"halves every {-math.log(2) / m:.4g}" if m < 0 else "flat"
    return f"y = {math.exp(c):.4g} * {math.exp(m):.4g}^x\n{d}"


@cap("Quartiles, spread and fences of a list: everything a box plot shows.", "median 5", numbers="1 2 3 4 5 6 7 8 9")
def five_number_summary(numbers: str):
    a = arr(numbers)
    q = np().percentile(a, [0, 25, 50, 75, 100])
    i = q[3] - q[1]
    out = [num(v) for v in a if v < q[1] - 1.5 * i or v > q[3] + 1.5 * i]
    return (f"smallest {num(q[0])}, lower quarter {num(q[1])}, median {num(q[2])}, upper quarter {num(q[3])}, largest {num(q[4])}\n"
            f"middle half spans {num(i)}" + (f"\nunusual: {', '.join(out)}" if out else ""))


@cap("A box plot drawn in text.", "|", numbers="1 2 3 4 5 6 7 8 9")
def box_plot(numbers: str):
    q = np().percentile(arr(numbers), [0, 25, 50, 75, 100])
    if q[4] == q[0]:
        raise Bad("every number is the same")
    p = [round((v - q[0]) / (q[4] - q[0]) * 50) for v in q]
    s = [" "] * 51
    s[p[0]:p[1]] = "-" * (p[1] - p[0])
    s[p[1]:p[3] + 1] = "=" * (p[3] - p[1] + 1)
    s[p[3] + 1:] = "-" * (50 - p[3])
    s[p[0]] = s[p[4]] = "|"
    s[p[2]] = "#"
    return "".join(s) + f"\n{num(q[0])}{num(q[4]).rjust(51 - len(num(q[0])))}"


@cap("Stem and leaf plot of whole numbers.", "1 | 2 5", numbers="12 15 21 34")
def stem_and_leaf(numbers: str):
    d = {}
    for v in sorted(int(x) for x in nums(numbers)):
        d.setdefault(v // 10, []).append(v % 10)
    return "\n".join(f"{k} | {' '.join(map(str, d.get(k, [])))}" for k in range(min(d), max(d) + 1))


@cap("Is a list roughly a bell curve? Skew, peakedness and a test.", "skew 0", numbers="1 2 3 4 5 6 7 8 9")
def normality_check(numbers: str):
    a = arr(numbers, 8)
    z = (a - a.mean()) / a.std()
    s, k = (z ** 3).mean(), (z ** 4).mean() - 3
    jb = len(a) / 6 * (s * s + k * k / 4)
    p = math.exp(-jb / 2)
    return f"skew {0 if abs(s) < 1e-9 else s:.3g}, extra peakedness {k:.3g}\n" + (
        "no sign that it is not a bell curve" if p > .05 else "it does not look like a bell curve") + f" (p = {p:.3g})"


@cap("Range for the true average, by resampling. Works for any shape of data.", "between", numbers="5 6 7 8 9 10", percent=95)
def bootstrap_interval(numbers: str, percent: float = 95):
    a = arr(numbers, 3)
    r = np().random.default_rng(1)
    m = r.choice(a, (4000, len(a))).mean(1)
    lo, hi = np().percentile(m, [(100 - percent) / 2, 50 + percent / 2])
    return f"the average is {num(a.mean())}, and probably between {lo:.4g} and {hi:.4g}"


@cap("How many people a test needs to notice a change: from and to in percent.", "each group", rate_from=10, rate_to=12)
def ab_sample_size(rate_from: float, rate_to: float):
    a, b = rate_from / 100, rate_to / 100
    if a == b or not (0 < a < 1 and 0 < b < 1):
        raise Bad("the two percentages must differ and lie between 0 and 100")
    n = (1.96 + .8416) ** 2 * (a * (1 - a) + b * (1 - b)) / (a - b) ** 2
    return f"{math.ceil(n):,} people in each group"


@cap("Sort numbers into groups by closeness (k-means).", "1, 2, 3", numbers="1 2 3 20 21 22", how_many=2)
def cluster_numbers(numbers: str, how_many: int = 3):
    a = np().sort(arr(numbers))
    if not 1 < how_many <= len(a):
        raise Bad("ask for at least 2 groups and no more than the count of numbers")
    c = np().quantile(a, [(i + .5) / how_many for i in range(how_many)])
    for _ in range(60):
        w = abs(a[:, None] - c).argmin(1)
        c = np().array([a[w == i].mean() if (w == i).any() else c[i] for i in range(how_many)])
    return "\n".join(", ".join(num(v) for v in a[w == i]) for i in range(how_many) if (w == i).any())


@cap("Group points on a map or chart by closeness.", "group 1: 2 points", points="(0,0) (1,0) (10,10) (11,10)", how_many=2)
def cluster_points(points: str, how_many: int = 3):
    v = arr(points, 4).reshape(-1, 2)
    if not 1 < how_many <= len(v):
        raise Bad("ask for at least 2 groups and no more than the count of points")
    c = [v[0]]
    for _ in range(how_many - 1):                 # start far apart, so it settles the same way each time
        c.append(v[np().argmax([min(((p - q) ** 2).sum() for q in c) for p in v])])
    c = np().array(c)
    for _ in range(60):
        w = ((v[:, None] - c) ** 2).sum(2).argmin(1)
        c = np().array([v[w == i].mean(0) if (w == i).any() else c[i] for i in range(how_many)])
    return "\n".join(f"group {i + 1}: {(w == i).sum()} points round ({num(c[i][0])}, {num(c[i][1])})" for i in range(how_many))


@cap("Continue a series with its trend and repeating season, such as monthly sales. season is how many steps before it repeats.",
     "14.67, 24.67", numbers="10 20 10 20 11 21 12 22 13 23 14 24", season=2, ahead=2)
def seasonal_forecast(numbers: str, season: int, ahead: int = 6):
    a = arr(numbers, 4)
    if not 1 < season <= len(a) // 2 or not 0 < ahead <= 60:
        raise Bad("there must be at least two full seasons of data")
    t = np().arange(len(a))
    # Trend and season are fitted together; one after the other, each leaks into the other.
    x = np().column_stack([t] + [(t % season == i).astype(float) for i in range(season)])
    c = np().linalg.lstsq(x, a, rcond=None)[0]
    return ", ".join(num(round(float(c[0] * k + c[1 + k % season]), 2)) for k in range(len(a), len(a) + ahead))


@cap("Find the point where a series changed level.", "after value 4", numbers="1 1 2 1 9 10 9 10")
def change_point(numbers: str):
    a = arr(numbers, 4)
    k = min(range(2, len(a) - 1), key=lambda i: ((a[:i] - a[:i].mean()) ** 2).sum() + ((a[i:] - a[i:].mean()) ** 2).sum())
    return f"after value {k}: average {num(round(a[:k].mean(), 4))} before, {num(round(a[k:].mean(), 4))} from there"


@cap("Does a series repeat? Finds the length of its cycle.", "every 3", numbers="1 5 2 1 5 2 1 5 2 1 5 2")
def find_cycle(numbers: str):
    a = arr(numbers, 6)
    a = a - a.mean()
    if not a.any():
        raise Bad("the numbers never change")
    r = {k: float((a[:-k] * a[k:]).mean() / (a * a).mean()) for k in range(1, len(a) // 2 + 1)}
    k = max((k for k in r if k > 1), key=lambda k: r[k])
    return f"it repeats about every {k} steps (match {r[k]:.2f})" if r[k] > .3 else "no clear repeat"


@cap("Simulate a plan many times: low, likely and high for each step, one per line. Gives the likely total and the risky end.",
     "nine times out of ten", steps="design 2 3 6\nbuild 5 8 15")
def simulate_total(steps: str):
    r = np().random.default_rng(1)
    t = np().zeros(20000)
    for ln in lines(steps):
        if ln.strip():
            v = nums(" ".join(ln.split()[-3:]))
            if len(v) != 3 or not v[0] <= v[1] <= v[2] or v[0] == v[2]:
                raise Bad(f"{ln[:40]!r} should end with low, likely, high")
            t += r.triangular(*v, 20000)
    q = np().percentile(t, [10, 50, 90])
    return f"half the time under {q[1]:.4g}\nnine times out of ten under {q[2]:.4g}\nbest case about {q[0]:.4g}"


@cap("Chance of an event by simulation: roll dice and count. Example: 2d6 >= 9.", "27.78%", roll="2d6", at_least=9)
def dice_probability(roll: str, at_least: int):
    import re
    m = re.fullmatch(r"\s*(\d{1,2})d(\d{1,3})\s*([+-]\s*\d+)?\s*", roll)
    if not m:
        raise Bad("write it like 2d6 or 1d20+3")
    ways = {0: 1}
    for _ in range(int(m[1])):
        new = {}
        for s, c in ways.items():
            for f in range(1, int(m[2]) + 1):
                new[s + f] = new.get(s + f, 0) + c
        ways = new
    add = int((m[3] or "0").replace(" ", ""))
    return f"{100 * sum(c for s, c in ways.items() if s + add >= at_least) / sum(ways.values()):.4g}%"


@cap("Moving average that favours recent values.", "2.25", numbers="1 2 3", weight=0.5)
def exponential_average(numbers: str, weight: float = 0.3):
    if not 0 < weight <= 1:
        raise Bad("the weight must be between 0 and 1")
    a = arr(numbers)
    s, out = a[0], []
    for v in a:
        s = weight * v + (1 - weight) * s
        out.append(num(round(float(s), 4)))
    return ", ".join(out)


@cap("Turn results into a confusion table: accuracy, precision, recall. Two lists, real then predicted.", "accuracy 75%",
     real="cat,cat,dog,dog", predicted="cat,dog,dog,dog")
def classifier_report(real: str, predicted: str):
    a, b = items(real), items(predicted)
    if len(a) != len(b):
        raise Bad("both lists need the same length")
    out = [f"accuracy {100 * sum(x == y for x, y in zip(a, b)) / len(a):.4g}%"]
    for k in sorted(set(a) | set(b)):
        t = sum(x == y == k for x, y in zip(a, b))
        p, r = t / max(1, b.count(k)), t / max(1, a.count(k))
        out.append(f"{k}: precision {p:.2f}, recall {r:.2f}, F1 {2 * p * r / (p + r) if p + r else 0:.2f}")
    return "\n".join(out)


@cap("How evenly something is shared: Gini coefficient and what the top fifth hold.", "Gini 0", numbers="10 10 10 10 10")
def inequality(numbers: str):
    a = np().sort(arr(numbers))
    if (a < 0).any() or not a.sum():
        raise Bad("the numbers must be positive")
    n = len(a)
    g = float((2 * np().arange(1, n + 1) - n - 1) @ a / (n * a.sum()))
    k = max(1, round(n / 5))
    return f"Gini {g:.3g} (0 is perfectly even, 1 is one person holding everything)\nthe top fifth hold {100 * a[-k:].sum() / a.sum():.3g}%"


@cap("Which few causes make up most of the total (Pareto).", "bugs", table="bugs, 80\ntypos, 10\nother, 10")
def pareto(table: str):
    r = []
    for ln in lines(table):
        if ln.strip():
            v = nums(ln)
            r.append((v[-1], ln.rsplit(",", 1)[0].strip()))
    r.sort(reverse=True)
    t, c, out = sum(v for v, _ in r), 0, []
    for v, n in r:
        c += v
        out.append(f"{n}: {num(v)} ({100 * c / t:.0f}% so far)")
        if c >= .8 * t and "-- these make up" not in "".join(out):
            out.append(f"-- these make up 80%")
    return "\n".join(out)


@cap("Rank things by several scores with weights. First line: names of the scores with weights, then one row per thing.", "1. B", table="price*2, quality*1\nA, 1, 5\nB, 5, 5")
def weighted_ranking(table: str):
    ls = [x for x in lines(table) if x.strip()]
    w = [float(h.split("*")[1]) if "*" in h else 1 for h in items(ls[0])]
    out = []
    for r in ls[1:]:
        c = items(r)
        if len(c) != len(w) + 1:
            raise Bad(f"{r[:40]!r} needs {len(w)} scores")
        out.append((sum(a * float(b) for a, b in zip(w, c[1:])) / sum(w), c[0]))
    return "\n".join(f"{i}. {n} ({s:.4g})" for i, (s, n) in enumerate(sorted(out, reverse=True), 1))


@cap("Elo ratings after a list of games, one per line as winner, loser.", "Ada", games="Ada, Bo\nAda, Cy\nBo, Cy")
def elo_table(games: str, k: float = 32):
    r = {}
    for ln in lines(games):
        if ln.strip():
            w, l = items(ln)[:2]
            a, b = r.get(w, 1500), r.get(l, 1500)
            g = k * (1 - 1 / (1 + 10 ** ((b - a) / 400)))
            r[w], r[l] = a + g, b - g
    return "\n".join(f"{i}. {n} {v:.0f}" for i, (n, v) in enumerate(sorted(r.items(), key=lambda t: -t[1]), 1))


@cap("Random numbers from a bell curve, a range, or by waiting time. kind: normal, uniform, exponential.", lambda g: len(g.split(",")) == 5,
     kind="normal", count=5, first=0, second=1)
def random_numbers(kind: str = "uniform", count: int = 10, first: float = 0, second: float = 1):
    r = np().random.default_rng()
    n = max(1, min(count, 5000))
    f = {"normal": lambda: r.normal(first, abs(second), n), "uniform": lambda: r.uniform(first, second, n),
         "exponential": lambda: r.exponential(abs(first) or 1, n)}.get(kind)
    if not f:
        raise Bad("kind is normal, uniform or exponential")
    return ", ".join(f"{v:.4g}" for v in f())


@cap("Queue waiting: arrivals an hour, served an hour by each person, how many serving.", "wait 5 min", arrivals=6, served=18 / 1.5, servers=1)
def queue_waiting(arrivals: float, served: float, servers: int = 1):
    a, r = arrivals / served, arrivals / (served * servers)
    if r >= 1:
        return f"the queue grows without end; at least {math.floor(a) + 1} are needed"
    b = a ** servers / math.factorial(servers) / (1 - r)
    pw = b / (sum(a ** k / math.factorial(k) for k in range(servers)) + b)
    return f"average wait {60 * pw / (served * servers - arrivals):.3g} min\nbusy {100 * r:.0f}% of the time"
