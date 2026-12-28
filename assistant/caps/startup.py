"""Money and product decisions that need several steps."""
import math
import re

from .core import Bad, cap, group, items, num, nums

group("money and startup planning")
M = lambda x: num(round(x, 2))


def emi(p, r, n):
    i = r / 1200
    return p / n if not i else p * i * (1 + i)**n / ((1 + i)**n - 1)


@cap("Repayment table of a loan, year by year.", "year 1", amount=100000, rate=10, months=24)
def loan_schedule(amount: float, rate: float, months: int):
    if not 1 <= months <= 600:
        raise Bad("1 to 600 months")
    e, b, o, I, y = emi(amount, rate, months), amount, [], 0, [0, 0]
    for m in range(1, months + 1):
        i = b * rate / 1200
        b -= e - i
        y[0] += i
        y[1] += e - i
        I += i
        if m % 12 == 0 or m == months:
            o.append(f"year {math.ceil(m / 12)}: interest {M(y[0])}, repaid {M(y[1])}, still owed {M(max(0, b))}")
            y = [0, 0]
    return f"{M(e)} a month, {M(I)} interest in all\n" + "\n".join(o)


@cap("What paying extra each month saves on a loan.", "sooner", amount=1000000, rate=9, months=240, extra=2000)
def loan_extra_payment(amount: float, rate: float, months: int, extra: float):
    def run(x):
        b, n, t = amount, 0, 0.0
        e = emi(amount, rate, months) + x
        while b > .01 and n < 1200:
            i = b * rate / 1200
            if e <= i:
                raise Bad("the payment does not even cover the interest")
            t += i
            b += i - min(e, b + i)
            n += 1
        return n, t
    (a, s), (c, d) = run(0), run(extra)
    return f"finished {a - c} months sooner ({c} instead of {a})\ninterest saved {M(s - d)}"


@cap("Compare two loans by what they really cost, fees included.", "cheaper", amount=100000, rate_a=10, months_a=24, fee_a=2000, rate_b=11, months_b=24, fee_b=0)
def compare_loans(amount: float, rate_a: float, months_a: int, rate_b: float, months_b: int, fee_a: float = 0, fee_b: float = 0):
    f = lambda r, n, x: (emi(amount, r, n), emi(amount, r, n) * n + x)
    (a, s), (b, t) = f(rate_a, months_a, fee_a), f(rate_b, months_b, fee_b)
    return f"A: {M(a)} a month, {M(s)} in all\nB: {M(b)} a month, {M(t)} in all\n{'A' if s < t else 'B'} is cheaper by {M(abs(s - t))}"


@cap("Pay off several debts: order and time. 'card 20000 36, phone 8000 15' as name, balance, yearly rate.", "months", debts="card 20000 36, phone 8000 15", monthly=5000)
def debt_payoff_plan(debts: str, monthly: float, smallest_first: bool = False):
    d = [[m[1], float(m[2]), float(m[3])] for x in items(debts) if (m := re.match(r"(.+?)\s+([\d.]+)\s+([\d.]+)$", x))]
    if not d:
        raise Bad("write each as: name balance yearly-rate")
    if sum(b * r / 1200 for _, b, r in d) >= monthly:
        raise Bad("that does not cover the interest; the debt would keep growing")
    d.sort(key=lambda x: x[1] if smallest_first else -x[2])
    n, t, o = 0, 0.0, []
    while d and n < 1200:
        n += 1
        p = monthly
        for x in d:
            i = x[1] * x[2] / 1200
            x[1] += i
            t += i
        while d and p > 0:
            k = min(p, d[0][1])
            d[0][1] -= k
            p -= k
            if d[0][1] < .01:
                o.append(f"month {n}: {d.pop(0)[0]} is gone")
    return "\n".join(o) + f"\n{n} months, {M(t)} interest"


@cap("What to save each month to reach a goal by a date.", "a month", goal=100000, months=24, rate=7)
def savings_goal(goal: float, months: int, rate: float = 0, already: float = 0):
    i = rate / 1200
    left = goal - already * (1 + i)**months
    if left <= 0:
        return "what you have already gets there on its own"
    return f"{M(left / months if not i else left * i / ((1 + i)**months - 1))} a month for {months} months"


@cap("Split income into needs, wants and savings.", "needs 50%", income=30000)
def budget_split(income: float, needs: float = 50, wants: float = 30):
    return f"needs {num(needs)}%: {M(income * needs / 100)}\nwants {num(wants)}%: {M(income * wants / 100)}\nsaving {num(100 - needs - wants)}%: {M(income * (100 - needs - wants) / 100)}"


@cap("What subscriptions cost a year: 'spotify 119, cloud 130y' (y for yearly).", "a year", subscriptions="spotify 119, cloud 1300y")
def subscription_cost(subscriptions: str):
    o, t = [], 0
    for x in items(subscriptions):
        m = re.match(r"(.+?)\s+([\d.]+)\s*(y|w)?", x)
        if not m:
            raise Bad(f"write {x!r} as: name price")
        y = float(m[2]) * {"y": 1, "w": 52, None: 12}[m[3]]
        t += y
        o.append((y, m[1]))
    return "\n".join(f"{n}: {M(y)} a year" for y, n in sorted(o, reverse=True)) + f"\ntotal {M(t)} a year, {M(t / 12)} a month"


@cap("Stacked discounts worked out properly, with cashback.", "36%", price=1000, discounts="20, 20")
def stacked_discount(price: float, discounts: str, cashback: float = 0):
    p = price
    for d in nums(discounts):
        p *= 1 - d / 100
    p -= cashback
    return f"you pay {M(p)}, saving {M(price - p)}: {num(round((1 - p / price) * 100, 2))}% off, not {num(sum(nums(discounts)))}%"


@cap("Which pack is the best value: '500g 120, 1kg 210'.", "best", packs="500g 120, 1kg 210")
def best_value(packs: str):
    u = {"kg": 1000, "g": 1, "l": 1000, "ml": 1, "pcs": 1, "": 1}
    o = []
    for x in items(packs):
        m = re.match(r"([\d.]+)\s*(kg|g|ml|l|pcs)?\s+([\d.]+)", x, re.I)
        if not m:
            raise Bad(f"write {x!r} as: size price")
        o.append((float(m[3]) / (float(m[1]) * u[(m[2] or "").lower()]), x))
    o.sort()
    return "\n".join(f"{n}: {num(round(p * 100, 3))} per 100{'  <- best' if i == 0 else f'  (+{p / o[0][0] - 1:.0%})'}" for i, (p, n) in enumerate(o))


@cap("GST on a price, split into CGST and SGST or IGST, inclusive or not.", "CGST 9", price=100, rate=18)
def gst_breakdown(price: float, rate: float, inclusive: bool = False, other_state: bool = False):
    b = price / (1 + rate / 100) if inclusive else price
    g = b * rate / 100
    return f"before tax {M(b)}\n" + (f"IGST {M(g)}" if other_state else f"CGST {M(g / 2)}\nSGST {M(g / 2)}") + f"\ntotal {M(b + g)}"


@cap("Indian income tax under the new regime, FY 2025-26 rates, for a salary.", "tax 0", income=1200000)
def income_tax_india(income: float, salaried: bool = True):
    t = max(0, income - (75000 if salaried else 0))
    x, o = 0.0, []
    for a, b, r in ((4, 8, 5), (8, 12, 10), (12, 16, 15), (16, 20, 20), (20, 24, 25), (24, 1e9, 30)):
        k = max(0, min(t, b * 1e5) - a * 1e5)
        if k:
            x += k * r / 100
            o.append(f"{r}% on {num(k)} = {num(k * r / 100)}")
    n = ""
    if t <= 12e5:
        x, n = 0, " (rebate: nothing is due up to 12 lakh of taxable income)"
    elif x > t - 12e5:
        x, n = t - 12e5, " (marginal relief: never more than you earn past 12 lakh)"
    s = " Surcharge above 50 lakh is not included." if t > 5e6 else ""
    return f"taxable {num(t)}\n" + "\n".join(o) + f"\ntax {num(round(x))}{n}, with 4% cess {num(round(x * 1.04))}\nThese are FY 2025-26 rates; check them if the year has moved on.{s}"


@cap("Net present value and yearly return of a project. Money in and out by year, first one negative.", "IRR", flows="-1000 400 400 400", rate=8)
def npv_irr(flows: str, rate: float):
    v = nums(flows)
    f = lambda r: sum(x / (1 + r)**i for i, x in enumerate(v))
    n = f(rate / 100)
    s = "no single value"
    if min(v) < 0 < max(v):
        lo, hi = -.99, 10.0
        if f(lo) * f(hi) < 0:
            for _ in range(200):
                m = (lo + hi) / 2
                lo, hi = (m, hi) if f(lo) * f(m) > 0 else (lo, m)
            s = f"{lo:.2%}"
    return f"NPV {M(n)} at {num(rate)}% - {'worth doing' if n > 0 else 'not worth it at that rate'}\nIRR {s}"


@cap("How many years until something pays for itself.", "2.5", cost=1000, yearly_saving=400)
def payback_period(cost: float, yearly_saving: float):
    if yearly_saving <= 0:
        raise Bad("it never pays back")
    return f"{num(round(cost / yearly_saving, 2))} years"


@cap("Cap table through funding rounds. Founders 'A 60, B 40'; rounds 'seed 20, series-a 15' as percent sold.", "A: 40.80%", founders="A 60, B 40", rounds="seed 20, series-a 15")
def cap_table(founders: str, rounds: str, option_pool: float = 0):
    r = lambda t: [(m[1], float(m[2])) for x in items(t) if (m := re.match(r"(.+?)\s+([\d.]+)%?$", x))]
    h = dict(r(founders))
    s = sum(h.values())
    h = {k: v / s * 100 for k, v in h.items()}
    if option_pool:
        h = {k: v * (1 - option_pool / 100) for k, v in h.items()} | {"option pool": option_pool}
    for n, p in r(rounds):
        h = {k: v * (1 - p / 100) for k, v in h.items()} | {n: p}
    return "\n".join(f"{k}: {v:.2f}%" for k, v in h.items())


@cap("Runway month by month when revenue grows and costs grow.", "month", cash=500000, revenue=20000, costs=80000, revenue_growth=15, cost_growth=2)
def runway_forecast(cash: float, revenue: float, costs: float, revenue_growth: float = 0, cost_growth: float = 0):
    o, m, low = [], 0, (cash, 0)
    while m < 60:
        m += 1
        cash += revenue - costs
        if cash < low[0]:
            low = (cash, m)
        if m <= 12 or cash < 0 or revenue >= costs:
            o.append(f"month {m}: in {M(revenue)}, out {M(costs)}, left {M(cash)}")
        if cash < 0:
            return "\n".join(o) + f"\nmoney runs out in month {m}"
        if revenue >= costs:
            return "\n".join(o) + f"\ncovers its own costs from month {m}; lowest point {M(low[0])} in month {low[1]}"
        revenue *= 1 + revenue_growth / 100
        costs *= 1 + cost_growth / 100
    return "\n".join(o) + "\nstill going after five years"


@cap("Where people drop out of a funnel: 'visit 1000, signup 200, pay 20'.", "biggest leak", steps="visit 1000, signup 200, pay 20")
def funnel_analysis(steps: str):
    s = [(m[1], float(m[2])) for x in items(steps) if (m := re.match(r"(.+?)\s+([\d.]+)$", x))]
    if len(s) < 2:
        raise Bad("give two steps or more as: name count")
    o = [f"{s[0][0]}: {num(s[0][1])}"]
    w = (2, "")
    for (a, x), (b, y) in zip(s, s[1:]):
        o.append(f"{b}: {num(y)} ({y / x:.1%} of the step before, {y / s[0][1]:.1%} of all)")
        w = min(w, (y / x, f"{a} to {b}"))
    return "\n".join(o) + f"\nbiggest leak: {w[1]}. Doubling that step doubles the result: {num(min(s[-1][1] * 2, s[-1][1] / w[0]))}"


@cap("Rank ideas by RICE. Rows 'idea: reach, impact, confidence%, effort'.", "1. B", ideas="A: 100, 1, 50, 5; B: 500, 2, 80, 2")
def rice_priority(ideas: str):
    o = []
    for x in re.split(r"[;\n]", ideas):
        if ":" in x:
            n, v = x.split(":", 1)
            r, i, c, e = nums(v)
            o.append((r * i * (c / 100 if c > 1 else c) / e, n.strip()))
    return "\n".join(f"{k}. {n} ({num(round(s, 1))})" for k, (s, n) in enumerate(sorted(o, reverse=True), 1)) or "write each as idea: reach, impact, confidence, effort"


@cap("Market size from the ground up.", "SOM", people=1000000, share_who_need_it=20, share_you_can_reach=5, yearly_price=1000)
def market_size(people: float, share_who_need_it: float, share_you_can_reach: float, yearly_price: float):
    a = people * share_who_need_it / 100
    b = a * share_you_can_reach / 100
    return f"TAM everyone: {num(people)} people, {num(people * yearly_price)} a year\nSAM who need it: {num(a)}, {num(a * yearly_price)}\nSOM you can reach: {num(b)}, {num(b * yearly_price)}\nInvestors believe the last line, if you can say who the first hundred are."


@cap("Users left each month from one group, and how long they stay on average.", "month 1", start=1000, monthly_churn=10, months=6)
def retention_curve(start: int, monthly_churn: float, months: int = 12):
    c = monthly_churn / 100
    if not 0 <= c <= 1:
        raise Bad("the share lost each month is from 0 to 100")
    return "\n".join(f"month {m}: {round(start * (1 - c)**m):>7,} {'#' * round((1 - c)**m * 40)}" for m in range(1, min(months, 60) + 1)) + f"\naverage stay {num(round(1 / c, 1)) if c else 'for ever'} months"


@cap("Try three prices and see which earns most, given how many would buy at each.", "most", options="99 200, 199 120, 299 60")
def price_test(options: str, cost_each: float = 0):
    o = [((p - cost_each) * n, p, n) for p, n in (nums(x)[:2] for x in items(options))]
    b = max(o)
    return "\n".join(f"{num(p)}: {num(n)} buyers, {num(round(t, 2))} earned{'  <- most' if (t, p, n) == b else ''}" for t, p, n in o)


@cap("Fixed fees and percentages taken by a payment gateway, and what to charge to receive an amount.", "you receive", amount=1000, percent=2, fixed=3)
def payment_fees(amount: float, percent: float = 2, fixed: float = 0, gst_on_fee: float = 18):
    f = (amount * percent / 100 + fixed) * (1 + gst_on_fee / 100)
    k = 1 + gst_on_fee / 100
    return f"fee {M(f)}, you receive {M(amount - f)}\nto receive {M(amount)}, charge {M((amount + fixed * k) / (1 - percent / 100 * k))}"


@cap("What a delay or a meeting costs in pay.", "3,000", people=6, minutes=60, hourly_pay=500)
def meeting_cost(people: int, minutes: float, hourly_pay: float):
    t = people * minutes / 60 * hourly_pay
    return f"{M(t)}, and {num(round(people * minutes / 60, 1))} hours of work. Weekly, that is {M(t * 48)} a year"


@cap("Estimate from best, likely and worst guesses, with a range you can promise.", "expect 5.3", best=2, likely=5, worst=10)
def three_point_estimate(best: float, likely: float, worst: float):
    e, s = (best + 4 * likely + worst) / 6, (worst - best) / 6
    return f"expect {num(round(e, 1))}; nine times in ten under {num(round(e + 1.3 * s, 1))}, which is the number to promise"


@cap("Longest chain of tasks in a project: 'a 3; b 2 after a; c 4 after a, b'.", "a > b > c", tasks="a 3; b 2 after a; c 4 after a, b")
def critical_path(tasks: str):
    t = {}
    for x in re.split(r"[;\n]", tasks):
        m = re.match(r"\s*(.+?)\s+([\d.]+)(?:\s+after\s+(.+))?\s*$", x)
        if m:
            t[m[1]] = (float(m[2]), [y.strip() for y in (m[3] or "").split(",") if y.strip()])
    done = {}

    def f(n, seen=()):
        if n in seen:
            raise Bad(f"{n} ends up waiting for itself")
        if n not in t:
            raise Bad(f"{n!r} is waited for but never listed")
        if n not in done:
            b = max((f(p, seen + (n,)) for p in t[n][1]), default=(0, []))
            done[n] = (b[0] + t[n][0], b[1] + [n])
        return done[n]
    e = max((f(n) for n in t), default=None)
    if not e:
        raise Bad("write each as: name days after other")
    return f"{num(e[0])} days at best: {' > '.join(e[1])}\nany delay in those delays everything; the rest have slack: {', '.join(n for n in t if n not in e[1]) or 'none'}"
