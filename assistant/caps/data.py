"""CSV and table work on files or pasted text, one row at a time where it can be."""
import csv
import io
import os
import re
import statistics as st
from collections import Counter, defaultdict
from pathlib import Path

from .core import Bad, cap, group, items, lines, num, nums

group("data and spreadsheets")
D = "name,city,marks,when\nAda,Delhi,90,2025-01-05\nBo,Pune,55,2025-01-20\nCy,Delhi,70,2025-02-03\n"


def src(data: str):
    """A path or the text itself -> (header, row iterator)."""
    s = str(data)
    if len(s) < 400 and "\n" not in s and Path(s).expanduser().is_file():
        f = open(Path(s).expanduser(), encoding="utf-8-sig", errors="replace", newline="")
    elif "\n" in s:
        f = io.StringIO(s.strip("\n") + "\n")
    else:
        raise Bad(f"{s[:80]!r} is neither a file nor CSV text")
    head = f.readline()
    d = max(",\t;|", key=head.count)
    f.seek(0)
    r = csv.reader(f, delimiter=d)
    h = [x.strip() for x in next(r)]
    return h, (x for x in r if any(c.strip() for c in x))


def ci(h, name):
    n = name.strip().lower()
    for i, x in enumerate(h):
        if x.lower() == n:
            return i
    raise Bad(f"there is no column {name!r}. Columns: {', '.join(h)}")


def fl(x):
    try:
        return float(re.sub(r"[,₹$€£%\s]", "", x))
    except ValueError:
        return None


def out(h, rows, limit=200) -> str:
    b = io.StringIO()
    w = csv.writer(b, lineterminator="\n")
    w.writerow(h)
    n = 0
    for r in rows:
        n += 1
        if n <= limit:
            w.writerow(r)
    return b.getvalue().rstrip() + (f"\n... {n - limit} more rows" if n > limit else "")


C = lambda r, i: r[i].strip() if i < len(r) else ""


def test(op, v, t):
    a, b = fl(v), fl(t)
    if op in (">", "<", ">=", "<="):
        x, y = (a, b) if a is not None and b is not None else (v, t)
        return {">": x > y, "<": x < y, ">=": x >= y, "<=": x <= y}[op]
    if op in ("=", "=="):
        return a == b if a is not None and b is not None else v.lower() == t.lower()
    if op == "!=":
        return not test("=", v, t)
    if op == "contains":
        return t.lower() in v.lower()
    if op == "empty":
        return not v
    raise Bad("op must be = != > < >= <= contains or empty")


@cap("Rows of a CSV that meet a condition. Data can be a file path or pasted text.", "Ada", data=D, column="marks", op=">", value="60")
def table_filter(data: str, column: str, op: str, value: str = ""):
    h, r = src(data)
    i = ci(h, column)
    return out(h, (x for x in r if test(op, C(x, i), value)))


@cap("Sort a CSV by a column, as numbers when they are numbers.", "Bo,Pune,55", data=D, column="marks")
def table_sort(data: str, column: str, descending: bool = False):
    h, r = src(data)
    i = ci(h, column)
    return out(h, sorted(r, key=lambda x: (fl(C(x, i)) is None, fl(C(x, i)) or 0, C(x, i).lower()), reverse=descending))


@cap("Keep, drop or reorder columns.", "marks,name", data=D, columns="marks, name")
def table_columns(data: str, columns: str, drop: bool = False):
    h, r = src(data)
    k = [ci(h, c) for c in items(columns)]
    k = [i for i in range(len(h)) if i not in k] if drop else k
    return out([h[i] for i in k], ([C(x, i) for i in k] for x in r))


@cap("Group rows and total, average or count them.", "Delhi,2,160,80", data=D, by="city", value="marks")
def table_group(data: str, by: str, value: str = ""):
    h, r = src(data)
    i, j = ci(h, by), ci(h, value) if value else None
    g = defaultdict(lambda: [0, 0.0])
    for x in r:
        a = g[C(x, i)]
        a[0] += 1
        a[1] += (fl(C(x, j)) or 0) if j is not None else 0
    s = sorted(g.items(), key=lambda t: -(t[1][1] if value else t[1][0]))
    return out([h[i], "count"] + ([f"total {h[j]}", "average"] if value else []), ([k, n] + ([num(round(t, 4)).replace(",", ""), num(round(t / n, 4)).replace(",", "")] if value else []) for k, (n, t) in s))


@cap("Pivot table: one column down, one across, totals in the cells.", "x,1,2", data="a,b,v\nx,p,1\nx,q,2\n", down="a", across="b", value="v")
def table_pivot(data: str, down: str, across: str, value: str):
    h, r = src(data)
    i, j, k = ci(h, down), ci(h, across), ci(h, value)
    g, A = defaultdict(lambda: defaultdict(float)), []
    for x in r:
        a = C(x, j)
        if a not in A:
            A.append(a)
        g[C(x, i)][a] += fl(C(x, k)) or 0
    return out([h[i]] + A, ([d] + [num(v[a]).replace(",", "") for a in A] for d, v in g.items()))


@cap("Join two CSVs on a column they share.", "Ada,90,F", first="name,marks\nAda,90\n", second="name,house\nAda,F\n", on="name")
def table_join(first: str, second: str, on: str, keep_all: bool = False):
    h, r = src(first)
    k, s = src(second)
    i, j = ci(h, on), ci(k, on)
    m = defaultdict(list)
    for x in s:
        m[C(x, j).lower()].append([C(x, c) for c in range(len(k)) if c != j])

    def go():
        for x in r:
            for y in m.get(C(x, i).lower()) or ([[""] * (len(k) - 1)] if keep_all else []):
                yield x + y
    return out(h + [c for n, c in enumerate(k) if n != j], go())


@cap("Add a column worked out from the others, e.g. total = maths + physics.", "150", data="n,maths,physics\nA,70,80\n", name="total", formula="maths + physics")
def table_calculate(data: str, name: str, formula: str):
    from .safe_eval import safe_eval
    h, r = src(data)
    v = {re.sub(r"\W+", "_", x.lower()).strip("_"): i for i, x in enumerate(h)}
    f = re.sub(r"[A-Za-z_]\w*", lambda m: m[0].lower() if m[0].lower() in v else m[0], formula)

    def go():
        for x in r:
            try:
                yield x + [num(safe_eval(f, {k: fl(C(x, i)) or 0 for k, i in v.items()})).replace(",", "")]
            except ZeroDivisionError:
                yield x + [""]
    return out(h + [name], go())


@cap("Rows that appear more than once, by whole row or one column.", "a,1", data="n,v\na,1\nb,2\na,1\n")
def table_duplicates(data: str, column: str = ""):
    h, r = src(data)
    i = ci(h, column) if column else None
    g = defaultdict(list)
    for n, x in enumerate(r, 2):
        g[C(x, i).lower() if column else tuple(c.strip().lower() for c in x)].append((n, x))
    d = [(n, x) for v in g.values() if len(v) > 1 for n, x in v]
    return "\n".join(f"line {n}: {','.join(x)}" for n, x in d[:200]) or "no duplicates"


@cap("The top or bottom rows by a column.", "Ada", data=D, column="marks", count=1)
def table_top(data: str, column: str, count: int = 10, lowest: bool = False):
    import heapq
    h, r = src(data)
    i = ci(h, column)
    f = heapq.nsmallest if lowest else heapq.nlargest
    return out(h, f(count, (x for x in r if fl(C(x, i)) is not None), key=lambda x: fl(C(x, i))))


@cap("Rank and percentile of each row, ties sharing a rank.", "1,Ada", data=D, column="marks")
def table_rank(data: str, column: str):
    h, r = src(data)
    i = ci(h, column)
    v = sorted((x for x in r if fl(C(x, i)) is not None), key=lambda x: -fl(C(x, i)))
    s = [fl(C(x, i)) for x in v]
    return out(["rank", "percentile"][:1] + h + ["percentile"], ([s.index(a) + 1] + x + [f"{sum(b < a for b in s) / len(s):.0%}"] for a, x in zip(s, v)))


@cap("Problems in a CSV: blanks, mixed types, odd values, stray spaces, uneven rows.", "blank", data="a,b\n1,x\n,y\ntwo,z\n3,w\n4,q\n")
def table_check(data: str):
    h, r = src(data)
    n, bl, sp, ty, un, V = 0, Counter(), Counter(), defaultdict(Counter), 0, defaultdict(list)
    for x in r:
        n += 1
        un += len(x) != len(h)
        for i, k in enumerate(h):
            c = x[i] if i < len(x) else ""
            bl[k] += not c.strip()
            sp[k] += c != c.strip()
            if c.strip():
                f = fl(c)
                ty[k]["number" if f is not None else "text"] += 1
                if f is not None and len(V[k]) < 50000:
                    V[k].append(f)
    o = [f"{n} rows, {len(h)} columns"] + ([f"{un} rows have the wrong number of columns"] if un else [])
    o += [f"{k}: {v} blank" for k, v in bl.items() if v] + [f"{k}: {v} with stray spaces" for k, v in sp.items() if v]
    for k, c in ty.items():
        if len(c) > 1 and min(c.values()) / sum(c.values()) < .3:
            o.append(f"{k}: mostly {c.most_common(1)[0][0]}, but {min(c.values())} are not")
        v = V[k]
        if len(v) > 7:
            q = st.quantiles(v, n=4)
            w = [x for x in v if x < q[0] - 3 * (q[2] - q[0]) or x > q[2] + 3 * (q[2] - q[0])]
            if w and q[2] > q[0]:
                o.append(f"{k}: {len(w)} extreme values, such as {num(w[0])}")
    o += [f"two columns are both called {k}" for k, c in Counter(h).items() if c > 1]
    return o if len(o) > 1 else o + ["nothing wrong found"]


@cap("Clean a CSV: trims spaces, drops blank and repeated rows.", "a,1", data="n,v\n a ,1\na,1\n,\n")
def table_clean(data: str):
    h, r = src(data)
    seen = set()

    def go():
        for x in r:
            t = tuple(" ".join(c.split()) for c in x)
            if t not in seen:
                seen.add(t)
                yield t
    return out(h, go(), 1000)


@cap("Fill blank cells with a value, the one above, or the average.", "5", data="a,b\nx,4\ny,\nz,6\n", column="b", using="average")
def table_fill_blanks(data: str, column: str, using: str = "above"):
    h, r = src(data)
    i, r = ci(h, column), [list(x) + [""] * (len(h) - len(x)) for x in r]
    v = [fl(x[i]) for x in r if fl(x[i]) is not None]
    avg, last = num(round(sum(v) / len(v), 6)).replace(",", "") if v else "", ""
    for x in r:
        if not x[i].strip():
            x[i] = avg if using == "average" else last if using == "above" else using
        last = x[i]
    return out(h, r)


@cap("Turn columns into rows: one line per value.", "Ada,maths,9", data="name,maths,art\nAda,9,8\n", keep="name")
def table_unpivot(data: str, keep: str):
    h, r = src(data)
    k = [ci(h, c) for c in items(keep)]
    return out([h[i] for i in k] + ["field", "value"], ([C(x, i) for i in k] + [h[j], C(x, j)] for x in r for j in range(len(h)) if j not in k))


@cap("Rows become columns and columns become rows.", "name,Ada", data="name,marks\nAda,9\n")
def table_transpose(data: str):
    h, r = src(data)
    a = [h] + [list(x) + [""] * (len(h) - len(x)) for x in r]
    if len(a) > 300:
        raise Bad("too many rows to turn into columns")
    b = list(zip(*a))
    return out(b[0], b[1:])


@cap("Totals per day, month or year from a date column.", "2025-01,145", data=D, date_column="when", value="marks", per="month")
def table_by_period(data: str, date_column: str, value: str = "", per: str = "month"):
    from .dates import D as rd
    h, r = src(data)
    i, j = ci(h, date_column), ci(h, value) if value else None
    g = Counter()
    for x in r:
        try:
            d = rd(C(x, i)[:10] if re.match(r"\d{4}-", C(x, i)) else C(x, i))
        except Bad:
            continue
        k = {"day": d.isoformat(), "month": f"{d:%Y-%m}", "year": str(d.year), "week": f"{d.isocalendar()[0]}-W{d.isocalendar()[1]:02d}", "weekday": f"{d:%A}"}.get(per)
        if not k:
            raise Bad("per day, week, month, year or weekday")
        g[k] += (fl(C(x, j)) or 0) if value else 1
    return out([per, value or "count"], ([k, num(v).replace(",", "")] for k, v in sorted(g.items())))


@cap("How two number columns move together.", "r = 1", data="a,b\n1,2\n2,4\n3,6\n", first="a", second="b")
def table_correlation(data: str, first: str, second: str):
    h, r = src(data)
    i, j = ci(h, first), ci(h, second)
    p = [(a, b) for x in r if (a := fl(C(x, i))) is not None and (b := fl(C(x, j))) is not None]
    if len(p) < 3:
        raise Bad("there are too few rows with both numbers")
    k = st.correlation(*zip(*p))
    w = "no real link" if abs(k) < .2 else ("weak" if abs(k) < .4 else "moderate" if abs(k) < .7 else "strong") + (" - they rise together" if k > 0 else " - one rises as the other falls")
    return f"r = {num(round(k, 4))} over {len(p)} rows: {w}. This does not show that one causes the other."


@cap("Running total down a column.", "145", data=D, column="marks")
def table_running_total(data: str, column: str):
    h, r = src(data)
    i, t = ci(h, column), 0.0

    def go():
        nonlocal t
        for x in r:
            t += fl(C(x, i)) or 0
            yield x + [num(round(t, 6)).replace(",", "")]
    return out(h + ["running total"], go())


@cap("Change from one row to the next, as an amount and a percentage.", "-35", data=D, column="marks")
def table_changes(data: str, column: str):
    h, r = src(data)
    i, p, o = ci(h, column), None, []
    for x in r:
        v = fl(C(x, i))
        o.append(x + (["", ""] if p is None or v is None else [f"{v - p:g}", f"{(v - p) / p:.1%}" if p else ""]))
        p = v if v is not None else p
    return out(h + ["change", "change %"], o)


@cap("A random sample of rows.", lambda g: g.count("\n") == 2, data=D, count=2)
def table_sample(data: str, count: int = 10):
    import random
    h, r = src(data)
    k = []
    for n, x in enumerate(r):
        if n < count:
            k.append(x)
        elif (j := random.randrange(n + 1)) < count:
            k[j] = x
    return out(h, k)


@cap("What changed between two versions of a table, matched on an id column.", "changed 1: v 5 -> 6", old="id,v\n1,5\n2,7\n", new="id,v\n1,6\n3,8\n", key="id")
def table_diff(old: str, new: str, key: str):
    h, r = src(old)
    k, s = src(new)
    i, j = ci(h, key), ci(k, key)
    a, b = {C(x, i): x for x in r}, {C(x, j): x for x in s}
    o = [f"added {n}: {','.join(b[n])}" for n in b if n not in a] + [f"removed {n}: {','.join(a[n])}" for n in a if n not in b]
    for n in a:
        if n in b:
            c = [f"{x} {C(a[n], h.index(x))} -> {C(b[n], k.index(x))}" for x in h if x in k and C(a[n], h.index(x)) != C(b[n], k.index(x))]
            if c:
                o.append(f"changed {n}: {'; '.join(c)}")
    return o[:300] or "they are the same"


@cap("An aligned text table from CSV, for reading or pasting.", "Ada  | Delhi", data=D)
def table_pretty(data: str, rows: int = 40):
    h, r = src(data)
    a = [h] + [list(x)[:len(h)] + [""] * (len(h) - len(x)) for _, x in zip(range(rows), r)]
    w = [min(40, max(len(x[i]) for x in a)) for i in range(len(h))]
    f = lambda x: " | ".join(c[:40].rjust(n) if fl(c) is not None else c[:40].ljust(n) for c, n in zip(x, w)).rstrip()
    return "\n".join([f(a[0]), "-+-".join("-" * n for n in w)] + [f(x) for x in a[1:]])


@cap("CSV as an HTML table for a web page or email.", "<td>Ada</td>", data=D)
def table_to_html(data: str):
    import html
    h, r = src(data)
    c = lambda t, x: "<tr>" + "".join(f"<{t}>{html.escape(v)}</{t}>" for v in x) + "</tr>"
    return "<table>\n<thead>" + c("th", h) + "</thead>\n<tbody>\n" + "\n".join(c("td", x) for x in r) + "\n</tbody>\n</table>"


@cap("Split one column into several on a separator.", "Ada,L", data="name\nAda L\n", column="name", separator=" ", names="first, last")
def table_split_column(data: str, column: str, separator: str, names: str):
    h, r = src(data)
    i, n = ci(h, column), items(names)
    f = lambda v: (v.split(separator, len(n) - 1) + [""] * len(n))[:len(n)]
    return out(h[:i] + n + h[i + 1:], (x[:i] + [y.strip() for y in f(C(x, i))] + x[i + 1:] for x in r))


@cap("How often each value appears in a column.", "Delhi,2,67%", data=D, column="city")
def table_value_counts(data: str, column: str):
    h, r = src(data)
    i = ci(h, column)
    c = Counter(C(x, i) or "(blank)" for x in r)
    n = sum(c.values())
    return out([h[i], "count", "share"], ([k, v, f"{v / n:.0%}"] for k, v in c.most_common()))


@cap("Find near-duplicate names in a list: typos, spacing, swapped order.", "Jon Smith ~ John Smith", names="John Smith, Jon Smith, Ada")
def fuzzy_duplicates(names: str, threshold: float = 0.84):
    from difflib import SequenceMatcher
    v = list(dict.fromkeys(items(names)))
    if len(v) > 1500:
        raise Bad("1,500 names at most")
    k = [" ".join(sorted(re.sub(r"[^a-z0-9 ]", "", x.lower()).split())) for x in v]
    o = []
    for i in range(len(v)):
        for j in range(i):
            m = SequenceMatcher(None, k[i], k[j])
            if m.real_quick_ratio() >= threshold and (s := m.ratio()) >= threshold:
                o.append(f"{v[i]} ~ {v[j]} ({s:.0%})")
    return o or "nothing close"


@cap("The closest matches to a word in a list, for typos and half-remembered names.", "Spotify", word="spotfy", choices="Spotify, Notepad, Brave")
def closest_match(word: str, choices: str):
    from difflib import SequenceMatcher
    s = sorted(((SequenceMatcher(None, word.lower(), c.lower()).ratio() + (.2 if word.lower() in c.lower() else 0), c) for c in items(choices)), reverse=True)
    return [f"{c} ({min(1, v):.0%})" for v, c in s[:5]]


@cap("Forecast the next values, allowing for trend and a repeating season.", "next", numbers="10 20 30 12 22 32 14 24 34", ahead=3, season=3)
def forecast_series(numbers: str, ahead: int = 5, season: int = 0):
    v = nums(numbers)
    n = len(v)
    if n < 4:
        raise Bad("give at least four values")
    ahead = max(1, min(ahead, 500))
    m, b = st.linear_regression(range(n), v)
    d = [y - (m * i + b) for i, y in enumerate(v)]
    s = [st.mean(d[k::season]) for k in range(season)] if season > 1 and n >= 2 * season else [0]
    e = st.pstdev([x - s[i % len(s)] for i, x in enumerate(d)])
    return f"next {ahead}: " + ", ".join(num(round(m * i + b + s[i % len(s)], 2)) for i in range(n, n + ahead)) + f"\nusual error about {num(round(e, 2))}" + ("; too few points to lean on this" if n < 10 else "")


@cap("Points in a series that stand out from the rest.", "position 6: 50", numbers="10 11 9 10 12 50 11")
def find_outliers(numbers: str):
    v = nums(numbers)
    m = st.median(v)
    a = st.median(abs(x - m) for x in v) or st.pstdev(v) or 1
    return [f"position {i}: {num(x)} ({(x - m) / a / 1.4826:+.1f} times the usual spread)" for i, x in enumerate(v, 1) if abs(x - m) / a / 1.4826 > 3.5] or "nothing stands out"


@cap("Rescale numbers to run from 0 to 1, or as standard scores.", "0, 0.5, 1", numbers="10 20 30")
def normalise_numbers(numbers: str, method: str = "range"):
    v = nums(numbers)
    if method.startswith("z") or method.startswith("st"):
        return [round((x - st.mean(v)) / st.stdev(v), 4) for x in v]
    if max(v) == min(v):
        raise Bad("all the numbers are the same, so there is no range to scale by")
    return [round((x - min(v)) / (max(v) - min(v)), 4) for x in v]


@cap("Sort numbers into equal-width or equal-size groups.", "group 1", numbers="1 2 3 4 5 6", groups=2)
def bin_numbers(numbers: str, groups: int = 4, equal_size: bool = False):
    v = sorted(nums(numbers))
    groups = max(1, min(groups, 100, len(v)))
    if equal_size:
        k = [v[len(v) * i // groups:len(v) * (i + 1) // groups] for i in range(groups)]
    else:
        w = (v[-1] - v[0]) / groups or 1
        k = [[x for x in v if min(groups - 1, int((x - v[0]) / w)) == i] for i in range(groups)]
    return "\n".join(f"group {i}: {num(g[0])} to {num(g[-1])}, {len(g)} values" if g else f"group {i}: empty" for i, g in enumerate(k, 1))
