"""Money sums for people in India. Rates that change are given by you, or shown with their year."""
import math
from .core import Bad, cap, group, items, lines, num, nums

group("Indian money")
R = lambda v: num(round(v, 2))


@cap("Bank fixed deposit with interest added every quarter.", "107185.90", amount=100000, rate=7, years=1)
def fixed_deposit(amount: float, rate: float, years: float, times_a_year: int = 4):
    v = amount * (1 + rate / 100 / times_a_year) ** (times_a_year * years)
    return f"{v:.2f}; interest {v - amount:.2f}, worth {100 * ((1 + rate / 100 / times_a_year) ** times_a_year - 1):.2f}% a year"


@cap("Take-home pay from yearly salary: PF, professional tax and income tax you give.", "a month", ctc=600000, basic_percent=50)
def take_home_pay(ctc: float, basic_percent: float = 50, yearly_tax: float = 0, employer_pf_inside: bool = True, professional_tax: float = 2400):
    b = ctc * basic_percent / 100
    pf = b * .12
    g = ctc - (pf if employer_pf_inside else 0)
    n = g - pf - professional_tax - yearly_tax
    return f"{R(n / 12)} a month in hand\nyearly: gross {R(g)}, your PF {R(pf)}, professional tax {R(professional_tax)}, income tax {R(yearly_tax)}\nIncome tax is only what you gave; work it out with income_tax_india."


@cap("Gratuity after five or more years in a job.", "144230.77", monthly_basic=50000, years=5)
def gratuity(monthly_basic: float, years: float):
    if years < 5:
        return "gratuity is normally paid only after 5 years of service"
    y = math.floor(years) + (1 if years % 1 > .5 else 0)
    return f"{monthly_basic * 15 / 26 * y:.2f} (15 days' basic pay for each of {y} years, month taken as 26 days)"


@cap("HRA that is free of tax under the old rules.", "120,000 is exempt", yearly_basic=600000, hra_received=240000, rent_paid=180000, metro=True)
def hra_exemption(yearly_basic: float, hra_received: float, rent_paid: float, metro: bool = False):
    c = {"HRA received": hra_received, "50%" if metro else "40%": yearly_basic * (.5 if metro else .4), "rent less 10% of basic": max(0, rent_paid - .1 * yearly_basic)}
    k = min(c, key=c.get)
    return f"{R(c[k])} is exempt, the least of: " + ", ".join(f"{a} {R(b)}" for a, b in c.items()) + "\nThis applies only in the old tax regime."


@cap("Is a GSTIN written correctly? Checks its last character and tells the state.", "Maharashtra", gstin="27AAPFU0939F1ZV")
def check_gstin(gstin: str):
    import re
    A = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    g = gstin.strip().upper()
    if not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", g):
        raise Bad("a GSTIN has 15 characters, like 27AAPFU0939F1ZV")
    t = 0
    for i, c in enumerate(g[:14]):
        p = A.index(c) * (1 + i % 2)
        t += p // 36 + p % 36
    if A[(36 - t % 36) % 36] != g[14]:
        return "not valid: the check character is wrong, so something is mistyped"
    S = {1: "Jammu and Kashmir", 2: "Himachal Pradesh", 3: "Punjab", 4: "Chandigarh", 5: "Uttarakhand", 6: "Haryana", 7: "Delhi", 8: "Rajasthan", 9: "Uttar Pradesh", 10: "Bihar", 11: "Sikkim", 12: "Arunachal Pradesh", 13: "Nagaland", 14: "Manipur", 15: "Mizoram", 16: "Tripura", 17: "Meghalaya", 18: "Assam", 19: "West Bengal", 20: "Jharkhand", 21: "Odisha", 22: "Chhattisgarh", 23: "Madhya Pradesh", 24: "Gujarat", 26: "Dadra and Nagar Haveli and Daman and Diu", 27: "Maharashtra", 29: "Karnataka", 30: "Goa", 31: "Lakshadweep", 32: "Kerala", 33: "Tamil Nadu", 34: "Puducherry", 35: "Andaman and Nicobar", 36: "Telangana", 37: "Andhra Pradesh", 38: "Ladakh"}
    return f"written correctly: {S.get(int(g[:2]), 'state ' + g[:2])}, PAN {g[2:12]}. This does not prove it is registered; check at gst.gov.in."


@cap("What the letters of a PAN mean and whether its shape is right.", "a person", pan="ABCPK1234F")
def check_pan(pan: str):
    import re
    p = pan.strip().upper()
    if not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", p):
        raise Bad("a PAN is 5 letters, 4 digits and a letter")
    k = dict(P="a person", C="a company", H="a Hindu undivided family", F="a firm or LLP", A="an association of persons", T="a trust", B="a body of individuals", L="a local authority", J="an artificial juridical person", G="the government").get(p[3])
    return f"right shape; it belongs to {k}, name or surname starting with {p[4]}" if k else "not valid: the fourth letter is not one that is used"


@cap("Is a card number typed correctly, and which network is it? It is not stored.", "Visa", number="4111 1111 1111 1111")
def check_card_number(number: str):
    import re
    n = re.sub(r"\D", "", number)
    if not 12 <= len(n) <= 19:
        raise Bad("a card number has 12 to 19 digits")
    s = sum(sum(divmod(int(d) * (1 + i % 2), 10)) for i, d in enumerate(reversed(n)))
    w = next((k for r, k in ((r"^4", "Visa"), (r"^(5[1-5]|2[2-7])", "Mastercard"), (r"^3[47]", "American Express"), (r"^(60|65|81|82|508)", "RuPay"), (r"^3[068]", "Diners")) if re.match(r, n)), "unknown network")
    return f"{w}: " + ("typed correctly" if s % 10 == 0 else "a digit is wrong")


@cap("Is an IFSC written correctly, and which bank and branch? Looks it up in the open Razorpay list.", "HDFC", code="HDFC0000001")
def ifsc_lookup(code: str):
    import re
    import httpx
    c = code.strip().upper()
    if not re.fullmatch(r"[A-Z]{4}0[A-Z0-9]{6}", c):
        raise Bad("an IFSC is 4 letters, a zero, then 6 characters")
    from ..desktop.net import request
    r = request("GET", f"https://ifsc.razorpay.com/{c}", timeout=12)
    if r.status_code == 404:
        return "no branch has that code"
    r.raise_for_status()
    d = r.json()
    return f"{d['BANK']}, {d['BRANCH']}\n{d['ADDRESS']}\nUPI {'yes' if d.get('UPI') else 'no'}, NEFT {'yes' if d.get('NEFT') else 'no'}"


@cap("How much a SIP needs to be to reach a goal.", "a month", goal=1000000, years=10, rate=12)
def sip_for_goal(goal: float, years: float, rate: float):
    i, n = rate / 1200, round(years * 12)
    s = goal / (((1 + i) ** n - 1) / i * (1 + i)) if i else goal / n
    return f"{R(s)} a month for {n} months; you put in {R(s * n)}. Returns are not promised."


@cap("SIP that grows every year (step-up), against one that stays level.", "level", monthly=1000, step_up=10, years=10, rate=12)
def step_up_sip(monthly: float, step_up: float, years: int, rate: float):
    def run(g):
        b = p = 0.0
        for y in range(years):
            for _ in range(12):
                m = monthly * (1 + g / 100) ** y
                b, p = (b + m) * (1 + rate / 1200), p + m
        return b, p
    a, b = run(step_up), run(0)
    return f"step-up: {R(a[0])} from {R(a[1])}\nlevel:   {R(b[0])} from {R(b[1])}"


@cap("Monthly money you can draw from savings and how long it lasts.", "years", savings=1000000, monthly=10000, rate=7)
def withdrawal_plan(savings: float, monthly: float, rate: float, raise_each_year: float = 0):
    b, n, m = savings, 0, monthly
    while b > 0 and n < 1200:
        b = b * (1 + rate / 1200) - m
        n += 1
        if n % 12 == 0:
            m *= 1 + raise_each_year / 100
    return "it does not run out in 100 years" if n >= 1200 else f"lasts about {n // 12} years {n % 12} months"


@cap("Capital gains on listed shares or equity funds: which kind, and the tax. Rates from July 2024.", "long-term", bought=100000, sold=300000, months_held=14)
def capital_gains_equity(bought: float, sold: float, months_held: float, other_long_term_gains: float = 0):
    g = sold - bought
    if g <= 0:
        return f"a loss of {R(-g)}; it can be set against other gains and carried forward 8 years if you file on time"
    if months_held > 12:
        t = max(0, g + other_long_term_gains - 125000) - max(0, other_long_term_gains - 125000)
        return f"long-term gain {R(g)}; tax {R(t * .125)} at 12.5% on what is over 1,25,000 in the year\nWithout cess and surcharge. Check this year's rates."
    return f"short-term gain {R(g)}; tax {R(g * .2)} at 20%\nWithout cess and surcharge. Check this year's rates."


@cap("Gold price for jewellery: purity, making charge and GST.", "total", grams=10, rate_24k=7000, carat=22, making_percent=10)
def gold_jewellery_price(grams: float, rate_24k: float, carat: float = 22, making_percent: float = 10, gst: float = 3):
    g = grams * rate_24k * carat / 24
    m = g * making_percent / 100
    t = (g + m) * (1 + gst / 100)
    return f"gold {R(g)}, making {R(m)}, GST {R((g + m) * gst / 100)}, total {R(t)}\nresale is usually near the gold value only: {R(g)}"


@cap("Stamp duty and registration on a house, from the rates for your state.", "560,000", price=8000000, stamp_percent=6, registration_percent=1)
def stamp_duty(price: float, stamp_percent: float, registration_percent: float = 1, registration_limit: float = 0):
    s, r = price * stamp_percent / 100, price * registration_percent / 100
    r = min(r, registration_limit) if registration_limit else r
    return f"stamp duty {R(s)}, registration {R(r)}, together {R(s + r)}; house with these {R(price + s + r)}"


@cap("Should you rent or buy? Compares cost over years.", "cheaper", price=5000000, rent=15000, years=10)
def rent_or_buy(price: float, rent: float, years: int = 10, down_percent: float = 20, loan_rate: float = 8.5, loan_years: int = 20, rent_rise: float = 5, price_rise: float = 5, savings_return: float = 9, upkeep_percent: float = 1):
    d, L, i, n = price * down_percent / 100, price * (1 - down_percent / 100), loan_rate / 1200, loan_years * 12
    e = L * i * (1 + i) ** n / ((1 + i) ** n - 1) if i else L / n
    b, inv, r = L, d, rent
    for m in range(years * 12):
        own = (e if m < n else 0) + price * upkeep_percent / 1200
        b = max(0, b * (1 + i) - e)
        inv = inv * (1 + savings_return / 1200) + own - r
        if m % 12 == 11:
            r *= 1 + rent_rise / 100
    w = price * (1 + price_rise / 100) ** years - b
    return f"loan payment {R(e)} a month\nafter {years} years: buying leaves you {w:,.0f}, renting and investing the difference {inv:,.0f}\n{'buying' if w > inv else 'renting'} comes out cheaper by {abs(w - inv):,.0f}\nSmall changes in the rates can turn this round."


@cap("Rough cost to charge or fill a vehicle for a trip: electric against petrol.", "electric", km=100, units_per_100km=15, unit_price=8, petrol_kmpl=15, petrol_price=100)
def ev_or_petrol(km: float, units_per_100km: float, unit_price: float, petrol_kmpl: float, petrol_price: float):
    e, p = km * units_per_100km / 100 * unit_price, km / petrol_kmpl * petrol_price
    return f"electric {R(e)}, petrol {R(p)}: {'electric' if e < p else 'petrol'} saves {R(abs(p - e))} on {num(km)} km"


@cap("Buy now with no-cost EMI or pay at once with a discount? Shows the hidden interest.", "real interest", price=30000, months=6, cash_discount=2000, fee=199)
def no_cost_emi_check(price: float, months: int, cash_discount: float = 0, fee: float = 0, gst_on_interest: float = 0):
    cash, e = price - cash_discount, price / months
    extra = cash_discount + fee + gst_on_interest
    if extra <= 0:
        return "it costs nothing extra"
    lo, hi = 0.0, 1.0
    for _ in range(80):
        r = (lo + hi) / 2
        lo, hi = (r, hi) if sum(e / (1 + r) ** k for k in range(1, months + 1)) > cash - fee - gst_on_interest else (lo, r)
    return f"it costs {R(extra)} more than paying now; the real interest is about {1200 * r:.1f}% a year"
