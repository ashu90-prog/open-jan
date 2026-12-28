"""Numbers that come up in real life: money, measures, statistics, finance."""

from __future__ import annotations

import math
import re
import statistics
from datetime import date

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _nums(text: str) -> list[float]:
    return [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", text or "")]


# Unit conversion by way of a base unit per dimension.
UNITS = {
    "length": {"m": 1.0, "metre": 1.0, "meter": 1.0, "km": 1000.0, "cm": 0.01,
               "mm": 0.001, "mi": 1609.344, "mile": 1609.344, "yd": 0.9144,
               "ft": 0.3048, "foot": 0.3048, "feet": 0.3048, "in": 0.0254,
               "inch": 0.0254, "inche": 0.0254, "nmi": 1852.0, "kilometre": 1000.0, "kilometer": 1000.0,
               "centimetre": 0.01, "centimeter": 0.01, "millimetre": 0.001, "millimeter": 0.001,
               "yard": 0.9144, "micron": 1e-6, "nm": 1e-9, "lightyear": 9.4607e15},
    "mass": {"kg": 1.0, "g": 0.001, "mg": 1e-6, "t": 1000.0, "tonne": 1000.0,
             "lb": 0.45359237, "pound": 0.45359237, "oz": 0.028349523,
             "stone": 6.35029318, "gram": 0.001, "kilogram": 1.0, "kilo": 1.0, "ounce": 0.028349523,
             "milligram": 1e-6, "quintal": 100.0, "tola": 0.0116638},
    "volume": {"l": 1.0, "litre": 1.0, "liter": 1.0, "ml": 0.001,
               "m3": 1000.0, "gal": 3.785411784, "gallon": 3.785411784,
               "pint": 0.473176473, "cup": 0.2365882365, "tbsp": 0.0147868,
               "tsp": 0.00492892, "millilitre": 0.001, "milliliter": 0.001, "tablespoon": 0.0147868,
               "teaspoon": 0.00492892},
    "area": {"sqm": 1.0, "sqft": 0.09290304, "acre": 4046.8564224, "hectare": 10000.0, "sqkm": 1e6,
             "bigha": 2529.0, "gaj": 0.83612736},
    "energy": {"j": 1.0, "joule": 1.0, "kj": 1000.0, "cal": 4.184, "calorie": 4.184, "kcal": 4184.0,
               "kwh": 3.6e6, "wh": 3600.0, "ev": 1.602176634e-19},
    "pressure": {"pa": 1.0, "kpa": 1000.0, "bar": 1e5, "atm": 101325.0, "psi": 6894.757, "mmhg": 133.322},
    "time": {"s": 1.0, "sec": 1.0, "second": 1.0, "min": 60.0, "minute": 60.0,
             "h": 3600.0, "hour": 3600.0, "day": 86400.0, "week": 604800.0,
             "year": 31557600.0, "hr": 3600.0, "month": 2629800.0, "ms": 0.001, "millisecond": 0.001},
    "data": {"b": 1.0, "byte": 1.0, "kb": 1024.0, "mb": 1024.0 ** 2,
             "gb": 1024.0 ** 3, "tb": 1024.0 ** 4, "bit": 0.125},
    "speed": {"mps": 1.0, "m/s": 1.0, "km/h": 1 / 3.6, "kmph": 1 / 3.6, "kph": 1 / 3.6, "kmh": 1 / 3.6, "mph": 0.44704, "knot": 0.514444},
}


def _unit(table: dict, name: str):
    n = name.lower().replace("square ", "sq").replace("sq ", "sq").replace(" ", "").replace("²", "2")
    n = {"metres": "m", "meters": "m", "feets": "feet", "sqfeet": "sqft", "sqfoot": "sqft", "sqmetre": "sqm",
         "sqmeter": "sqm", "m2": "sqm", "km2": "sqkm", "ft2": "sqft", "kilometers/hour": "kmh"}.get(n.rstrip("s") if n.startswith("sq") else n, n)
    return next((table[k] for k in (n, n.rstrip("s"), n[:-2] if n.endswith("es") else n) if k in table), None)


def convert_text(expression: str) -> str | None:
    """'5 miles to km' worked out, or None when it is not two units of one kind."""
    m = re.fullmatch(r"\s*(-?[\d,]*\.?\d+)\s*([A-Za-z°µ²/][A-Za-z°µ²/ ]*?\d?)\s+(?:to|in|into|as)\s+([A-Za-z°µ²/][A-Za-z°µ²/ ]*\d?)\s*",
                     expression.replace("->", " to "), re.I)
    if not m:
        return None
    value, src, dst = float(m[1].replace(",", "")), m[2].strip(), m[3].strip()
    deg = {"c": "C", "f": "F", "k": "K"}
    a, b = (deg.get(re.sub(r"^(?:°|degrees?\s*)", "", x.lower())[:1], "") if re.fullmatch(
        r"(?:°|degrees?\s*)?(?:c|f|k|celsius|centigrade|fahrenheit|kelvin)", x.lower()) else "" for x in (src, dst))
    if a and b:
        c = value if a == "C" else (value - 32) * 5 / 9 if a == "F" else value - 273.15
        out = c if b == "C" else c * 9 / 5 + 32 if b == "F" else c + 273.15
        return f"{value:g} °{a} = {out:.6g} °{b}".replace("°K", "K")
    for dim, table in UNITS.items():
        x, y = _unit(table, src), _unit(table, dst)
        if x is not None and y is not None:
            out = value * x / y
            shown = f"{out:,.0f}" if out == int(out) and abs(out) >= 1 else f"{out:,.6g}" if abs(out) < 1e6 else f"{out:,.2f}"
            return f"{value:g} {src} = {shown} {dst}  ({dim})"
    return None


def register_calc(reg: Registry, ctx) -> None:

    @reg.tool("convert_units",
              "Convert between units of length, mass, volume, time, data, speed or "
              "temperature -- '5 miles to km', '180 lb in kg', '2.5 GB to MB'.",
              _obj({"expression": STR}, ["expression"]), Tier.SAFE)
    def convert_units(expression: str) -> ToolResult:
        text = convert_text(expression)
        if text is None:
            known = ", ".join(sorted({u for t in UNITS.values() for u in t})[:40])
            return ToolResult(False, f"cannot convert that. Write it as '5 miles to km'. Units include: {known}...")
        return ToolResult(True, text)

    @reg.tool("split_bill",
              "Divide a bill between people, with a tip and any uneven shares, to the "
              "nearest sensible amount.",
              _obj({"total": NUM, "people": INT, "tip_percent": NUM}, ["total"]),
              Tier.SAFE)
    def split_bill(total: float, people: int = 2,
                   tip_percent: float = 0) -> ToolResult:
        t, n = float(total), max(1, int(people))
        tip = t * float(tip_percent) / 100
        grand = t + tip
        each = grand / n
        rounded = math.ceil(each)
        return ToolResult(True,
                          f"  bill:     {t:,.2f}\n"
                          f"  tip:      {tip:,.2f} ({tip_percent:g}%)\n"
                          f"  total:    {grand:,.2f}\n"
                          f"  between:  {n} people\n"
                          f"  each:     {each:,.2f}  "
                          f"(round up to {rounded:,.0f} and "
                          f"{rounded * n - grand:,.2f} is left over)")

    @reg.tool("compound_interest",
              "What savings grow to, or what a debt becomes, with regular additions.",
              _obj({"principal": NUM, "rate_percent": NUM, "years": NUM,
                    "monthly_addition": NUM, "times_a_year": INT}, ["principal", "rate_percent", "years"]),
              Tier.SAFE)
    def compound_interest(principal: float, rate_percent: float, years: float,
                          monthly_addition: float = 0, times_a_year: int = 0) -> ToolResult:
        p, r, y = float(principal), float(rate_percent) / 100, float(years)
        add = float(monthly_addition)
        # School sums compound once a year; money added monthly grows monthly.
        n = int(times_a_year) or (12 if add else 1)
        if p < 0 or y < 0 or n < 1:
            return ToolResult(False, "the amount, the years and the times a year cannot be below zero.")
        months = round(y * 12)
        monthly_rate = (1 + r / n) ** (n / 12) - 1
        balance = p
        paid_in = p
        for _ in range(months):
            balance = balance * (1 + monthly_rate) + add
            paid_in += add
        earned = balance - paid_in
        return ToolResult(True,
                          f"  start:        {p:,.2f}\n"
                          f"  adding:       {add:,.2f} a month for {y:g} years\n"
                          f"  rate:         {rate_percent:g}% a year, added {'once' if n == 1 else f'{n} times'} a year\n"
                          f"  paid in:      {paid_in:,.2f}\n"
                          f"  final value:  {balance:,.2f}\n"
                          f"  interest:     {earned:,.2f} "
                          f"({earned / paid_in * 100 if paid_in else 0:.1f}% on what went in)")

    @reg.tool("loan_payment",
              "The monthly repayment on a loan, the total paid, and how much of it is "
              "interest.",
              _obj({"amount": NUM, "rate_percent": NUM, "years": NUM},
                   ["amount", "rate_percent", "years"]), Tier.SAFE)
    def loan_payment(amount: float, rate_percent: float,
                     years: float) -> ToolResult:
        p, r, y = float(amount), float(rate_percent) / 100 / 12, float(years)
        n = int(y * 12)
        if n <= 0:
            return ToolResult(False, "the term has to be more than zero.")
        pay = p / n if r == 0 else p * r / (1 - (1 + r) ** -n)
        total = pay * n
        return ToolResult(True,
                          f"  borrowed:   {p:,.2f} over {y:g} years "
                          f"({n} payments)\n"
                          f"  rate:       {rate_percent:g}% a year\n"
                          f"  monthly:    {pay:,.2f}\n"
                          f"  total paid: {total:,.2f}\n"
                          f"  interest:   {total - p:,.2f} "
                          f"({(total - p) / p * 100:.0f}% of what was borrowed)")

    @reg.tool("statistics_of",
              "Full statistics for a set of numbers: spread, quartiles, outliers.",
              _obj({"numbers": STR}, ["numbers"]), Tier.SAFE)
    def statistics_of(numbers: str) -> ToolResult:
        vals = _nums(numbers)
        if len(vals) < 2:
            return ToolResult(False, "give at least two numbers.")
        vals.sort()
        q1 = statistics.quantiles(vals, n=4)[0] if len(vals) >= 4 else vals[0]
        q3 = statistics.quantiles(vals, n=4)[2] if len(vals) >= 4 else vals[-1]
        iqr = q3 - q1
        outliers = [v for v in vals if v < q1 - 1.5 * iqr or v > q3 + 1.5 * iqr]
        try:
            mode = statistics.mode(vals)
        except statistics.StatisticsError:
            mode = None
        return ToolResult(True,
                          f"  count:    {len(vals)}\n"
                          f"  sum:      {sum(vals):,.6g}\n"
                          f"  mean:     {statistics.fmean(vals):,.6g}\n"
                          f"  median:   {statistics.median(vals):,.6g}\n"
                          + (f"  mode:     {mode:,.6g}\n" if mode is not None else "")
                          + f"  std dev:  {statistics.stdev(vals):,.6g}\n"
                          f"  min/max:  {min(vals):,.6g} / {max(vals):,.6g}\n"
                          f"  quartiles:{q1:,.6g}, {statistics.median(vals):,.6g}, "
                          f"{q3:,.6g}  (IQR {iqr:,.6g})\n"
                          + (f"  outliers: {', '.join(f'{v:g}' for v in outliers[:10])}"
                             if outliers else "  outliers: none"))

    @reg.tool("ratio_scale",
              "Scale a recipe or a mixture up or down, keeping the proportions.",
              _obj({"ingredients": STR, "factor": NUM, "from_serves": INT,
                    "to_serves": INT}, ["ingredients"]), Tier.SAFE)
    def ratio_scale(ingredients: str, factor: float = 0, from_serves: int = 0,
                    to_serves: int = 0) -> ToolResult:
        f = float(factor)
        if not f and from_serves and to_serves:
            f = int(to_serves) / int(from_serves)
        if not f:
            return ToolResult(False, "give a factor, or both from_serves and "
                                     "to_serves.")
        out = []
        for line in ingredients.splitlines():
            if not line.strip():
                continue
            def scale(m):
                v = float(m.group(0)) * f
                # Keep the result readable rather than exact to ten places.
                return f"{v:g}" if v >= 1 else f"{v:.2g}"
            out.append(re.sub(r"\d+(?:\.\d+)?", scale, line, count=1))
        return ToolResult(True, f"scaled by {f:g}:\n"
                          + "\n".join(f"  {l}" for l in out))

    @reg.tool("bmi_and_needs",
              "Body mass index and a rough daily calorie need, with the caveats that "
              "belong with both.",
              _obj({"kg": NUM, "cm": NUM, "age": INT, "active": STR, "male": BOOL},
                   ["kg", "cm"]), Tier.SAFE)
    def bmi_and_needs(kg: float, cm: float, age: int = 16,
                      active: str = "moderate", male: bool = True) -> ToolResult:
        w, cm = float(kg), float(cm)
        if 0.5 < cm < 2.6:                     # given in metres
            cm *= 100
        h = cm / 100
        if not 50 <= cm <= 260 or not 2 <= w <= 400:
            return ToolResult(False, "give the weight in kg and the height in cm, such as 60 and 170.")
        bmi = w / (h * h)
        band = ("under 18.5 -- underweight" if bmi < 18.5 else
                "18.5 to 25 -- in the usual range" if bmi < 25 else
                "25 to 30 -- overweight" if bmi < 30 else "over 30 -- obese")
        # Mifflin-St Jeor.
        bmr = 10 * w + 6.25 * float(cm) - 5 * int(age) + (5 if male else -161)
        mult = {"sedentary": 1.2, "light": 1.375, "moderate": 1.55,
                "active": 1.725, "very": 1.9}.get(active.lower(), 1.55)
        return ToolResult(True,
                          f"  BMI:      {bmi:.1f}  ({band})\n"
                          f"  resting:  {bmr:,.0f} kcal a day\n"
                          f"  with {active} activity: {bmr * mult:,.0f} kcal a day\n"
                          f"\n  BMI ignores muscle and frame, and these are "
                          f"population averages. For anything that matters, "
                          f"ask a doctor rather than a formula.")

    @reg.tool("gpa_calculator",
              "Work out a weighted average from subject marks and their credits.",
              _obj({"rows": STR, "scale": NUM}, ["rows"]), Tier.SAFE)
    def gpa_calculator(rows: str, scale: float = 100) -> ToolResult:
        parsed = []
        for line in rows.splitlines():
            if not line.strip():
                continue
            nums = _nums(line)
            name = re.sub(r"[\d.,:\-\t]+", " ", line).strip() or "subject"
            if len(nums) >= 2:
                parsed.append((name, nums[0], nums[1]))
            elif len(nums) == 1:
                parsed.append((name, nums[0], 1.0))
        if not parsed:
            return ToolResult(False, "give lines like 'Maths 88 4' "
                                     "(subject, mark, credits).")
        total_w = sum(c for _n, _m, c in parsed)
        avg = sum(m * c for _n, m, c in parsed) / total_w
        body = [f"{len(parsed)} subject(s), {total_w:g} credits:"]
        for name, mark, cred in parsed:
            body.append(f"  {name[:26]:<26} {mark:6.2f}  x{cred:g}")
        body.append("")
        body.append(f"  weighted average: {avg:.2f}"
                    + (f" / {scale:g}  ({avg / float(scale) * 100:.1f}%)"
                       if scale else ""))
        return ToolResult(True, "\n".join(body))

    @reg.tool("time_sheet",
              "Add up hours worked from start and finish times, with breaks.",
              _obj({"rows": STR, "rate": NUM}, ["rows"]), Tier.SAFE)
    def time_sheet(rows: str, rate: float = 0) -> ToolResult:
        total = 0.0
        out = []
        for line in rows.splitlines():
            if not line.strip():
                continue
            times = re.findall(r"(\d{1,2}):(\d{2})", line)
            if len(times) < 2:
                continue
            start = int(times[0][0]) * 60 + int(times[0][1])
            end = int(times[1][0]) * 60 + int(times[1][1])
            if end < start:
                end += 24 * 60          # a shift over midnight
            mins = end - start
            breaks = _nums(re.sub(r"\d{1,2}:\d{2}", "", line))
            if breaks:
                mins -= sum(breaks)
            total += mins / 60
            out.append(f"  {line.strip()[:40]:<42} {mins / 60:5.2f} h")
        if not out:
            return ToolResult(False, "give lines like '09:00 17:30 30' "
                                     "(start, end, break minutes).")
        body = out + ["", f"  total: {total:.2f} hours"]
        if rate:
            body.append(f"  at {rate:g} an hour: {total * float(rate):,.2f}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("fuel_cost",
              "What a journey costs in fuel, and per person if it is shared.",
              _obj({"km": NUM, "efficiency_kmpl": NUM, "price_per_litre": NUM,
                    "people": INT}, ["km", "efficiency_kmpl", "price_per_litre"]),
              Tier.SAFE)
    def fuel_cost(km: float, efficiency_kmpl: float, price_per_litre: float,
                  people: int = 1) -> ToolResult:
        d, e, p = float(km), float(efficiency_kmpl), float(price_per_litre)
        if e <= 0:
            return ToolResult(False, "efficiency has to be more than zero.")
        litres = d / e
        cost = litres * p
        n = max(1, int(people))
        return ToolResult(True,
                          f"  distance:  {d:,.0f} km\n"
                          f"  fuel:      {litres:,.1f} litres at {e:g} km/l\n"
                          f"  cost:      {cost:,.2f}"
                          + (f"\n  each:      {cost / n:,.2f} between {n}"
                             if n > 1 else "")
                          + f"\n  return:    {cost * 2:,.2f}")

    @reg.tool("probability",
              "Odds for common cases: dice, coins, at-least-one, and combinations.",
              _obj({"question": STR, "n": INT, "k": INT, "chance": NUM}), Tier.SAFE)
    def probability(question: str = "", n: int = 0, k: int = 0,
                    chance: float = 0) -> ToolResult:
        q = (question or "").lower()
        if "combination" in q or ("n" and n and k and "choose" in q):
            if not (n and k) or k > n:
                return ToolResult(False, "give n and k with k not above n.")
            c = math.comb(int(n), int(k))
            return ToolResult(True, f"{n} choose {k} = {c:,}\n"
                                    f"  permutations: {math.perm(int(n), int(k)):,}")
        if chance and n:
            p = float(chance) / 100 if float(chance) > 1 else float(chance)
            if not 0 < p <= 1 or n < 1 or k > n or k < 0:
                return ToolResult(False, "the chance is from 0 to 100%, and k cannot be more than n.")
            none = (1 - p) ** int(n)
            return ToolResult(True,
                              f"a {p * 100:g}% chance, tried {n} time(s):\n"
                              f"  at least once: {(1 - none) * 100:.2f}%\n"
                              f"  never:         {none * 100:.2f}%\n"
                              f"  expected count: {p * int(n):.2f}"
                              + (f"\n  exactly {k}: {math.comb(int(n), int(k)) * p ** k * (1 - p) ** (n - k) * 100:.2f}%"
                                 if k and n <= 2000 else ""))
        if "dice" in q or "die" in q:
            return ToolResult(True,
                              "one fair die: each face 16.67%\n"
                              "  two dice totals: 7 is 16.7%, 6 and 8 are 13.9%, "
                              "2 and 12 are 2.8%\n"
                              "  at least one six in n rolls: 1 - (5/6)^n")
        if "coin" in q:
            return ToolResult(True, "a fair coin: 50% each side, every time. "
                                    "Past flips change nothing.")
        return ToolResult(False, "ask about dice, coins, combinations "
                                 "(with n and k), or give a chance and n for "
                                 "at-least-once odds.")

    @reg.tool("number_sequence",
              "Work out what comes next in a sequence, and say which rule it follows.",
              _obj({"numbers": STR, "how_many": INT}, ["numbers"]), Tier.SAFE)
    def number_sequence(numbers: str, how_many: int = 3) -> ToolResult:
        vals = _nums(numbers)
        if len(vals) < 3:
            return ToolResult(False, "give at least three numbers.")
        n = max(1, min(int(how_many), 10))
        diffs = [vals[i + 1] - vals[i] for i in range(len(vals) - 1)]
        if len(set(round(d, 9) for d in diffs)) == 1:
            step = diffs[0]
            nxt = [vals[-1] + step * (i + 1) for i in range(n)]
            return ToolResult(True, f"arithmetic, step {step:g}\n"
                                    f"  next: {', '.join(f'{v:g}' for v in nxt)}")
        if all(v != 0 for v in vals[:-1]):
            ratios = [vals[i + 1] / vals[i] for i in range(len(vals) - 1)]
            if len(set(round(r, 9) for r in ratios)) == 1:
                r = ratios[0]
                nxt = [vals[-1] * r ** (i + 1) for i in range(n)]
                return ToolResult(True, f"geometric, ratio {r:g}\n"
                                        f"  next: {', '.join(f'{v:g}' for v in nxt)}")
        second = [diffs[i + 1] - diffs[i] for i in range(len(diffs) - 1)]
        if second and len(set(round(d, 9) for d in second)) == 1:
            acc = second[0]
            out, last_d, last = [], diffs[-1], vals[-1]
            for _ in range(n):
                last_d += acc
                last += last_d
                out.append(last)
            return ToolResult(True, f"quadratic: second difference {acc:g}\n"
                                    f"  next: {', '.join(f'{v:g}' for v in out)}")
        if len(vals) >= 3 and all(
                abs(vals[i + 2] - (vals[i] + vals[i + 1])) < 1e-9
                for i in range(len(vals) - 2)):
            out, a, b = [], vals[-2], vals[-1]
            for _ in range(n):
                a, b = b, a + b
                out.append(b)
            return ToolResult(True, f"each term is the sum of the two before it\n"
                                    f"  next: {', '.join(f'{v:g}' for v in out)}")
        return ToolResult(False, f"no simple rule fits. Differences: "
                                 f"{', '.join(f'{d:g}' for d in diffs[:8])}")

    @reg.tool("round_sensibly",
              "Round numbers the way a person would for a report -- to significant "
              "figures, or to a sensible unit.",
              _obj({"numbers": STR, "figures": INT}, ["numbers"]), Tier.SAFE)
    def round_sensibly(numbers: str, figures: int = 3) -> ToolResult:
        vals = _nums(numbers)
        if not vals:
            return ToolResult(False, "no numbers found.")
        sig = max(1, min(int(figures), 10))

        def rnd(v: float) -> str:
            if v == 0:
                return "0"
            digits = sig - int(math.floor(math.log10(abs(v)))) - 1
            r = round(v, digits)
            return f"{r:,.{max(0, digits)}f}" if digits > 0 else f"{int(r):,}"

        return ToolResult(True, "\n".join(
            f"  {v:<18,.6g} -> {rnd(v)}" for v in vals[:40]))

    @reg.tool("percent_table",
              "A table of a number's common percentages -- for working out discounts and "
              "shares at a glance.",
              _obj({"amount": NUM}, ["amount"]), Tier.SAFE)
    def percent_table(amount: float) -> ToolResult:
        a = float(amount)
        rows = [(p, a * p / 100) for p in (5, 10, 12.5, 15, 18, 20, 25, 30,
                                           33.3, 40, 50, 60, 75, 80, 90)]
        body = [f"percentages of {a:,.2f}:"]
        for p, v in rows:
            body.append(f"  {p:>5g}%  {v:>14,.2f}   (leaving {a - v:,.2f})")
        return ToolResult(True, "\n".join(body))
