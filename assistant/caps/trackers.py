"""Things worth keeping track of, each with the answer you would want from it.

Every kind is one small JSON file in state/records. Examples run on a throwaway
copy, never on the real records.
"""
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from ..kernel import jsonstate
from .core import TRIAL, Bad, cap, group, items, lines, num
from .fixtures import room

group("keeping track")
ROOT: Path | None = None
W = {"_tier": "write"}


def _file(kind):
    if getattr(TRIAL, "on", False) or ROOT is None:
        import threading                   # examples run side by side: each thread has its own records
        return room() / "records" / str(threading.get_ident()) / f"{kind}.json"
    return ROOT / f"{kind}.json"


def rows(kind) -> list[dict]:
    return jsonstate.load(_file(kind), []) or []


def put(kind, /, **f) -> dict:
    out = {}

    def go(cur):
        cur = cur or []
        out.update(id=max((r["id"] for r in cur), default=0) + 1, on=date.today().isoformat(), **f)
        return cur + [dict(out)]
    jsonstate.update(_file(kind), go, [])
    return out


def edit(kind, which, fn) -> dict:
    """Change the one record *which* names (its number or words from it). fn returns None to drop it."""
    hit = {}

    def go(cur):
        cur = cur or []
        w = str(which).strip().lower().lstrip("#")
        m = [r for r in cur if str(r["id"]) == w] or [r for r in cur if str(r.get("name", "")).lower() == w] or \
            [r for r in cur if w and w in str(r.get("name", "")).lower()]
        if not m:
            raise Bad(f"nothing here matches {which!r}" + (": there is " + ", ".join(str(r.get("name")) for r in cur[-8:]) if cur else "; nothing is recorded yet"))
        if len(m) > 1 and len({r.get("name") for r in m}) > 1:
            raise Bad("which one: " + ", ".join(f"#{r['id']} {r.get('name')}" for r in m[:8]) + "?")
        r = m[-1]
        n = fn(dict(r))
        hit.update(n or r)
        return [x for x in ((n if x is r else x) for x in cur) if x]
    jsonstate.update(_file(kind), go, [])
    return hit


def day(t="", default=None) -> date:
    t = str(t or "").strip().lower()
    now = date.today()
    if not t:
        return default or now
    if t in ("today", "tomorrow", "yesterday"):
        return now + timedelta({"today": 0, "tomorrow": 1, "yesterday": -1}[t])
    if m := re.fullmatch(r"in (\d+) (day|week|month|year)s?", t):
        return after(now, int(m[1]), m[2])
    wd = "monday tuesday wednesday thursday friday saturday sunday".split()
    if (w := t.removeprefix("next ").removeprefix("on ")) in wd:
        return now + timedelta((wd.index(w) - now.weekday() - 1) % 7 + 1)
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %B %Y", "%d %b %Y", "%B %d %Y", "%b %d %Y"):
        try:
            return datetime.strptime(t.replace(",", ""), f).date()
        except ValueError:
            pass
    for f in ("%d %B %Y", "%d %b %Y", "%d/%m %Y"):
        try:
            d = datetime.strptime(f"{t} {now.year}", f).date()
            return d if d >= now else d.replace(year=now.year + 1)
        except ValueError:
            pass
    raise Bad(f"I cannot read {t!r} as a date; try 2026-12-31 or 31/12/2026")


def after(d: date, n: int, unit: str) -> date:
    if unit.startswith("day"):
        return d + timedelta(n)
    if unit.startswith("week"):
        return d + timedelta(7 * n)
    m = d.month - 1 + n * (12 if unit.startswith("year") else 1)
    y, m = d.year + m // 12, m % 12 + 1
    last = (date(y + m // 12, m % 12 + 1, 1) - timedelta(1)).day
    return date(y, m, min(d.day, last))


def away(d: date) -> str:
    n = (d - date.today()).days
    return "today" if n == 0 else "tomorrow" if n == 1 else f"in {n} days" if n > 0 else "yesterday" if n == -1 else f"{-n} days ago"


def D(s):
    return date.fromisoformat(s)


def every(text):
    m = re.fullmatch(r"(?:every )?(?:(\d+) )?(day|week|fortnight|month|quarter|year)s?|(daily|weekly|monthly|quarterly|yearly|annual)", str(text).strip().lower())
    if not m:
        raise Bad("say how often like: weekly, monthly, yearly or every 10 days")
    u = m[2] or {"daily": "day", "weekly": "week", "monthly": "month", "quarterly": "quarter", "yearly": "year", "annual": "year"}[m[3]]
    n = int(m[1] or 1)
    return {"fortnight": (14 * n, "day"), "quarter": (3 * n, "month")}.get(u, (n, u))


def per_month(amount, text):
    n, u = every(text)
    return amount * {"day": 30.4375, "week": 30.4375 / 7, "month": 1, "year": 1 / 12}[u] / n


def positive(v, what="amount"):
    v = float(v)
    if v <= 0:
        raise Bad(f"the {what} must be more than zero")
    return v


OK = lambda *w: (lambda g: all(x in g for x in w))
SEED = lambda fn, back, **k: (lambda: (fn(**k), back)[1])


# -- people
@cap("Save or update a person: how you know them, birthday, contact, how often to keep in touch.", OK("Ada"), **W, name="Ada", about="maths club", birthday="10 December 2010", keep_in_touch="monthly")
def save_person(name: str, about: str = "", birthday: str = "", contact: str = "", keep_in_touch: str = ""):
    new = {k: v for k, v in dict(about=about, birthday=day(birthday).isoformat() if birthday else "", contact=contact, every=keep_in_touch and " ".join(map(str, every(keep_in_touch)))).items() if v}
    if any(r["name"].lower() == name.strip().lower() for r in rows("people")):
        r = edit("people", name, lambda r: {**r, **new})
    else:
        r = put("people", name=name.strip(), talks=[], **new)
    return f"saved {r['name']}"


@cap("Everything known about a person: who they are and what you last talked about.", OK("Bo", "chess"), name=SEED(save_person, "Bo", name="Bo", about="chess friend"))
def about_person(name: str):
    r = edit("people", name, lambda r: r)
    t = r.get("talks", [])
    return "\n".join([r["name"]] + [f"{k}: {r[k]}" for k in ("about", "birthday", "contact") if r.get(k)] + [f"{x['on']}: {x['note']}" for x in t[-8:][::-1]])


@cap("Note a conversation with someone and anything you promised.", OK("noted"), **W, name=SEED(save_person, "Cy", name="Cy"), note="promised to send the notes")
def log_conversation(name: str, note: str):
    r = edit("people", name, lambda r: {**r, "talks": r.get("talks", []) + [{"on": date.today().isoformat(), "note": note}]})
    return f"noted; {len(r['talks'])} conversations with {r['name']}"


@cap("Who you have not spoken to for longer than you meant to.", OK("Di"), today=lambda: (save_person("Di", keep_in_touch="weekly"), "in 30 days")[1])
def people_to_catch_up(today: str = ""):
    t, o = day(today), []
    for r in rows("people"):
        if r.get("every"):
            n, u = r["every"].split()
            last = D(r["talks"][-1]["on"] if r.get("talks") else r["on"])
            due = after(last, int(n), u)
            if due <= t:
                o.append((due, f"{r['name']}: last {last}, meant every {n} {u}"))
    return "\n".join(x for _, x in sorted(o)) or "nobody is overdue"


@cap("Birthdays coming up, with the age they turn.", OK("Ed", "turns"), days=lambda: (save_person("Ed", birthday="1 March 2011"), 366)[1])
def birthdays_coming(days: int = 60):
    o, t = [], date.today()
    for r in rows("people"):
        if r.get("birthday"):
            b = D(r["birthday"])
            n = next(after(b, y - b.year, "year") for y in (t.year, t.year + 1) if after(b, y - b.year, "year") >= t)
            if (n - t).days <= days:
                o.append((n, f"{n:%d %b}, {away(n)}: {r['name']} turns {n.year - b.year}"))
    return "\n".join(x for _, x in sorted(o)) or "none in that time"


# -- money that repeats, and money owed
@cap("Track a subscription: price, how often, when it next renews.", OK("a month"), **W, name="Music", price=119, every_="monthly", next_payment="in 5 days")
def add_subscription(name: str, price: float, every_: str = "monthly", next_payment: str = ""):
    every(every_)
    r = put("subscriptions", name=name, price=positive(price, "price"), every=every_, due=day(next_payment).isoformat())
    return f"tracking {name}: {num(round(per_month(r['price'], every_), 2))} a month, next on {r['due']}"


def _roll(r, t):
    n, u = every(r["every"])
    d0, k, d = D(r["due"]), 1, D(r["due"])
    while d < t:
        d, k = after(d0, n * k, u), k + 1
    return d


@cap("What all subscriptions cost a month and a year, and what renews next.", OK("a year"), _=SEED(add_subscription, "", name="Cloud", price=1200, every_="yearly", next_payment="in 3 days"))
def subscriptions(_: str = ""):
    rs = rows("subscriptions")
    if not rs:
        return "no subscriptions are recorded"
    m = sum(per_month(r["price"], r["every"]) for r in rs)
    o = sorted(((_roll(r, date.today()), r) for r in rs), key=lambda x: x[0])
    return "\n".join([f"{num(round(m, 2))} a month, {num(round(12 * m, 2))} a year"] + [f"{d}, {away(d)}: {r['name']} {num(r['price'])} {r['every']}" for d, r in o])


@cap("Stop tracking a subscription, and see what that saves.", OK("saves"), **W, name=SEED(add_subscription, "Old app", name="Old app", price=50))
def end_subscription(name: str):
    r = edit("subscriptions", name, lambda r: None)
    return f"removed {r['name']}; that saves {num(round(12 * per_month(r['price'], r['every']), 2))} a year. Cancel it with the company too; I only stopped tracking it."


@cap("Track a bill that repeats or is due once.", OK("due"), **W, name="Electricity", amount=900, due="in 4 days", every_="monthly")
def add_bill(name: str, amount: float, due: str, every_: str = ""):
    if every_:
        every(every_)
    r = put("bills", name=name, price=positive(amount), due=day(due).isoformat(), every=every_)
    return f"{name}, {num(amount)}, due {r['due']} ({away(D(r['due']))})"


@cap("Bills due soon or late, and their total.", OK("Water", "total"), days=SEED(add_bill, 10, name="Water", amount=300, due="in 2 days"))
def bills_due(days: int = 14):
    r = sorted((x for x in rows("bills") if D(x["due"]) <= date.today() + timedelta(days)), key=lambda x: x["due"])
    return "\n".join(f"{x['due']}, {'LATE, ' if D(x['due']) < date.today() else ''}{away(D(x['due']))}: {x['name']} {num(x['price'])}" for x in r) + f"\ntotal {num(sum(x['price'] for x in r))}" if r else "nothing is due"


@cap("Mark a bill paid; a repeating one moves to its next date.", OK("paid", "next"), **W, name=SEED(add_bill, "Phone", name="Phone", amount=299, due="today", every_="monthly"))
def pay_bill(name: str):
    def go(r):
        if not r["every"]:
            return None
        return {**r, "due": after(D(r["due"]), *every(r["every"])).isoformat()}
    r = edit("bills", name, go)
    return f"{r['name']} paid" + (f"; next on {r['due']}" if r["every"] else "")


@cap("Record money someone owes you (plus) or you owe them (minus).", OK("owes you"), **W, person="Finn", amount=200, reason="lunch")
def record_debt(person: str, amount: float, reason: str = ""):
    if not amount:
        raise Bad("the amount cannot be zero")
    put("debts", name=person.strip(), price=float(amount), reason=reason)
    return _debt(person)


def _debt(person):
    b = round(sum(r["price"] for r in rows("debts") if r["name"].lower() == person.strip().lower()), 2)
    return f"{person} is all square" if not b else f"{person} owes you {num(b)}" if b > 0 else f"you owe {person} {num(-b)}"


@cap("Who owes whom, added up per person.", OK("you owe Gia 50"), _=SEED(record_debt, "", person="Gia", amount=-50))
def who_owes_whom(_: str = ""):
    return "\n".join(_debt(p) for p in {r["name"].lower(): r["name"] for r in rows("debts")}.values()) or "no debts are recorded"


@cap("Set a monthly limit for a kind of spending.", OK("limit"), **W, name="Food", limit=3000)
def set_budget(name: str, limit: float):
    positive(limit, "limit")
    if any(r["name"].lower() == name.lower() for r in rows("budgets")):
        edit("budgets", name, lambda r: {**r, "price": limit})
    else:
        put("budgets", name=name, price=limit, spent=[])
    return f"{name}: limit {num(limit)} a month"


@cap("Take a spend off a budget and see what is left this month and per day.", OK("left"), **W, name=SEED(set_budget, "Fun", name="Fun", limit=500), amount=120)
def spend_from_budget(name: str, amount: float, on_what: str = ""):
    r = edit("budgets", name, lambda r: {**r, "spent": r["spent"] + [[date.today().isoformat(), float(amount), on_what]]})
    return _budget(r)


def _budget(r):
    t = date.today()
    s = sum(x[1] for x in r["spent"] if x[0][:7] == t.isoformat()[:7])
    left, d = r["price"] - s, (after(t.replace(day=1), 1, "month") - t).days
    return f"{r['name']}: {num(round(s, 2))} of {num(r['price'])} spent, " + (f"{num(round(left, 2))} left, {num(round(left / d, 2))} a day for {d} days" if left >= 0 else f"over by {num(round(-left, 2))}")


@cap("What is left in every budget this month.", OK("Books"), _=SEED(set_budget, "", name="Books", limit=400))
def budgets_left(_: str = ""):
    return "\n".join(map(_budget, rows("budgets"))) or "no budgets are set"


# -- things
@cap("Record a warranty or guarantee so it is not missed.", OK("ends"), **W, name="Headphones", bought="yesterday", lasts="1 year", where="shop bill in drawer")
def add_warranty(name: str, bought: str, lasts: str = "1 year", where: str = ""):
    e = after(day(bought), *every(lasts))
    put("expiries", name=name, due=e.isoformat(), kind="warranty", where=where)
    return f"{name}: warranty ends {e}, {away(e)}"


@cap("Record when a document, food, medicine or licence expires.", OK("expires"), **W, name="Passport", expires="2031-05-01")
def add_expiry(name: str, expires: str, where: str = ""):
    e = day(expires)
    put("expiries", name=name, due=e.isoformat(), kind="", where=where)
    return f"{name} expires {e}, {away(e)}"


@cap("Warranties and documents that end soon or have ended.", OK("Milk"), days=SEED(add_expiry, 30, name="Milk", expires="in 3 days"))
def expiring_soon(days: int = 60):
    r = sorted((x for x in rows("expiries") if D(x["due"]) <= date.today() + timedelta(days)), key=lambda x: x["due"])
    return "\n".join(f"{x['due']}, {away(D(x['due']))}: {x['name']} {x['kind']} {x['where'] and '(' + x['where'] + ')'}".rstrip() for x in r) or "nothing ends in that time"


@cap("Remember something you lent out, or borrowed.", OK("lent"), **W, name="Calculator", person="Hana", back_by="in 7 days")
def lend_item(name: str, person: str, back_by: str = "", borrowed: bool = False):
    put("loans", name=name, person=person, due=day(back_by).isoformat() if back_by else "", borrowed=borrowed)
    return f"{name} {'borrowed from' if borrowed else 'lent to'} {person}"


@cap("What is lent out or borrowed, oldest first.", OK("Novel", "Ivo"), _=SEED(lend_item, "", name="Novel", person="Ivo"))
def lent_items(_: str = ""):
    return "\n".join(f"#{r['id']} {r['name']} {'from' if r['borrowed'] else 'with'} {r['person']} since {r['on']}" + (f", back {away(D(r['due']))}" if r["due"] else "") for r in rows("loans")) or "nothing is lent out"


@cap("Mark a lent or borrowed thing as returned.", OK("returned"), **W, name=SEED(lend_item, "Umbrella", name="Umbrella", person="Jo"))
def item_returned(name: str):
    return f"{edit('loans', name, lambda r: None)['name']} returned"


@cap("Add a job that repeats: watering plants, cleaning, servicing a bike, backing up.", OK("every"), **W, name="Water plants", every_="3 days")
def add_chore(name: str, every_: str):
    every(every_)
    put("chores", name=name, every=every_, last="")
    return f"{name}: every {every_.lower().removeprefix('every ')}"


def _chore_due(r):
    return after(D(r["last"]), *every(r["every"])) if r["last"] else D(r["on"])


@cap("Repeating jobs that are due now.", OK("Bins"), _=SEED(add_chore, "", name="Bins", every_="weekly"))
def chores_due(_: str = ""):
    r = sorted((x for x in rows("chores") if _chore_due(x) <= date.today()), key=_chore_due)
    return "\n".join(f"{x['name']}: due {away(_chore_due(x))}" for x in r) or "nothing is due"


@cap("Mark a repeating job as done and see when it is next due.", OK("next"), **W, name=SEED(add_chore, "Dust shelf", name="Dust shelf", every_="monthly"))
def chore_done(name: str):
    r = edit("chores", name, lambda r: {**r, "last": date.today().isoformat()})
    return f"{r['name']} done; next {_chore_due(r)}"


@cap("Add a medicine: how many times a day and how many are left.", OK("lasts"), **W, name="Vitamin D", times_a_day=1, left=30)
def add_medicine(name: str, times_a_day: int, left: int, amount: str = ""):
    if times_a_day < 1 or left < 0:
        raise Bad("give at least one time a day and how many are left")
    put("medicines", name=name, a_day=times_a_day, left=left, amount=amount, taken=[])
    return f"{name}: {left} lasts {left // times_a_day} days"


@cap("Record a dose taken. Says if today's doses are already done.", OK("today"), **W, name=SEED(add_medicine, "Iron", name="Iron", times_a_day=2, left=10))
def take_medicine(name: str):
    t = date.today().isoformat()

    def go(r):
        if sum(x[:10] == t for x in r["taken"]) >= r["a_day"]:
            raise Bad(f"{r['name']} is already recorded {r['a_day']} times today, which is all of today's doses. Nothing was added.")
        return {**r, "left": max(0, r["left"] - 1), "taken": (r["taken"] + [datetime.now().isoformat(timespec="minutes")])[-400:]}
    r = edit("medicines", name, go)
    n = sum(x[:10] == t for x in r["taken"])
    return f"{r['name']}: {n} of {r['a_day']} today, {r['left']} left" + (" - time to get more" if r["left"] < 7 * r["a_day"] else "")


@cap("Medicines still to take today and what is running out.", OK("Zinc"), _=SEED(add_medicine, "", name="Zinc", times_a_day=1, left=3))
def medicines_today(_: str = ""):
    t = date.today().isoformat()
    return "\n".join(f"{r['name']} {r['amount']}".strip() + f": {max(0, r['a_day'] - sum(x[:10] == t for x in r['taken']))} to take, {r['left']} left ({r['left'] // r['a_day']} days)" for r in rows("medicines")) or "no medicines are recorded"


# -- school
@cap("Add homework, a project or an assignment with its due date.", OK("due"), **W, name="Physics numericals", subject="Physics", due="in 3 days", hours=2)
def add_assignment(name: str, due: str, subject: str = "", hours: float = 1):
    d = day(due)
    put("assignments", name=name, subject=subject, due=d.isoformat(), hours=positive(hours, "time"))
    return f"{name} due {d}, {away(d)}"


@cap("Assignments left, in the order to do them, with hours needed a day.", OK("Essay", "hours a day"), _=SEED(add_assignment, "", name="Essay", due="in 2 days", hours=3))
def assignments_left(_: str = ""):
    r = sorted(rows("assignments"), key=lambda x: x["due"])
    if not r:
        return "nothing is due"
    need, tot = 0, 0
    for x in r:
        tot += x["hours"]
        need = max(need, tot / max(1, (D(x["due"]) - date.today()).days))
    return "\n".join(f"{x['due']}, {away(D(x['due']))}: {x['name']} {x['subject'] and '[' + x['subject'] + ']'} {num(x['hours'])} h".replace("  ", " ") for x in r) + f"\nabout {num(round(need, 1))} hours a day to finish all on time"


@cap("Mark an assignment as done.", OK("done"), **W, name=SEED(add_assignment, "Map work", name="Map work", due="tomorrow"))
def assignment_done(name: str):
    r = edit("assignments", name, lambda r: None)
    return f"{r['name']} done; {len(rows('assignments'))} left"


@cap("Record a test mark.", OK("80%"), **W, subject="Maths", got=40, out_of=50, test="Unit 1")
def record_mark(subject: str, got: float, out_of: float = 100, test: str = "", date_: str = ""):
    if not 0 <= got <= out_of or not out_of:
        raise Bad("the mark must be between 0 and the full marks")
    put("marks", name=subject.strip().title(), got=got, of=out_of, test=test, day=day(date_).isoformat())
    return f"{subject} {num(got)}/{num(out_of)} = {num(round(100 * got / out_of, 1))}%"


@cap("Marks by subject: average, latest, whether each is rising, and the weakest.", OK("weakest"), _=lambda: (record_mark("Biology", 60), record_mark("Biology", 70), "")[2])
def marks_report(_: str = ""):
    by = defaultdict(list)
    for r in sorted(rows("marks"), key=lambda r: r["day"]):
        by[r["name"]].append(100 * r["got"] / r["of"])
    if not by:
        return "no marks are recorded"
    a = {k: sum(v) / len(v) for k, v in by.items()}
    return "\n".join(f"{k}: average {a[k]:.1f}%, latest {v[-1]:.0f}%" + (f", {'up' if v[-1] > v[0] else 'down' if v[-1] < v[0] else 'level'} {abs(v[-1] - v[0]):.0f} since the first" if len(v) > 1 else "") for k, v in sorted(by.items(), key=lambda x: a[x[0]])) + f"\nweakest: {min(a, key=a.get)}; overall {sum(a.values()) / len(a):.1f}%"


@cap("Add a memory card. It comes back just before you would forget it.", OK("card"), **W, question="Unit of force?", answer="newton", deck="Physics")
def card_add(question: str, answer: str, deck: str = "General"):
    r = put("cards", name=question, answer=answer, deck=deck, due=date.today().isoformat(), ease=2.5, gap=0, right=0)
    return f"card #{r['id']} added to {deck}"


@cap("Add many memory cards at once, one 'question = answer' a line.", OK("2 cards"), **W, text="H2O = water\nNaCl = salt", deck="Chemistry")
def cards_add_many(text: str, deck: str = "General"):
    ps = [[x.strip() for x in re.split(r"\s*(?:=|\t|\|)\s*", ln, maxsplit=1)] for ln in lines(text) if ln.strip()]
    bad = [p[0] for p in ps if len(p) < 2 or not p[1]]
    if bad or not ps:
        raise Bad("each line needs 'question = answer'" + (f"; this one does not have it: {bad[0]}" if bad else ""))
    for q, a in ps:
        card_add(q, a, deck)
    return f"{len(ps)} cards added to {deck}"


@cap("Memory cards to revise now.", OK("Capital of Peru?"), deck=SEED(card_add, "", question="Capital of Peru?", answer="Lima", deck="Geo"))
def cards_due(deck: str = "", limit: int = 20):
    r = [x for x in rows("cards") if D(x["due"]) <= date.today() and deck.lower() in x["deck"].lower()]
    return f"{len(r)} due\n" + "\n".join(f"#{x['id']} [{x['deck']}] {x['name']}" for x in sorted(r, key=lambda x: x["due"])[:limit]) if r else "no cards are due"


@cap("Say how well you knew a card, 0 (blank) to 5 (easy). Shows the answer and the next date.", OK("next"), **W, card=SEED(card_add, "2 + 2?", question="2 + 2?", answer="4"), score=4)
def card_answered(card: str, score: int):
    if not 0 <= score <= 5:
        raise Bad("the score is 0 to 5")

    def go(r):                              # the SM-2 schedule
        if score < 3:
            r.update(right=0, gap=1)
        else:
            r["right"] += 1
            r["gap"] = 1 if r["right"] == 1 else 6 if r["right"] == 2 else round(r["gap"] * r["ease"])
        r["ease"] = max(1.3, r["ease"] + .1 - (5 - score) * (.08 + (5 - score) * .02))
        r["due"] = (date.today() + timedelta(r["gap"])).isoformat()
        return r
    r = edit("cards", card, go)
    return f"answer: {r['answer']}\nnext {r['due']}, {away(D(r['due']))}"


@cap("How each deck is going: new, learning, known, and cards due over the next week.", OK("known"), _=SEED(card_add, "", question="Q", answer="A", deck="Trial"))
def cards_progress(_: str = ""):
    by = defaultdict(list)
    for r in rows("cards"):
        by[r["deck"]].append(r)
    wk = Counter(max(0, (D(r["due"]) - date.today()).days) for r in rows("cards"))
    return "\n".join(f"{k}: {sum(not x['gap'] for x in v)} new, {sum(0 < x['gap'] < 21 for x in v)} learning, {sum(x['gap'] >= 21 for x in v)} known" for k, v in by.items()) + "\nnext 7 days: " + ", ".join(str(wk[i]) for i in range(7)) if by else "there are no cards"


# -- building and work
STAGES = "wishlist applied shortlisted interview offer rejected".split()


@cap("Track an application, contest, hackathon, scholarship or grant.", OK("wishlist"), **W, name="Science fair", deadline="in 20 days")
def add_application(name: str, stage: str = "wishlist", deadline: str = "", link: str = "", notes: str = ""):
    if stage not in STAGES:
        raise Bad("stage is one of " + ", ".join(STAGES))
    put("applications", name=name, stage=stage, due=day(deadline).isoformat() if deadline else "", link=link, notes=notes)
    return f"{name}: {stage}" + (f", closes {away(day(deadline))}" if deadline else "")


@cap("Move an application to its next stage.", OK("applied"), **W, name=SEED(add_application, "YC", name="YC"), stage="applied")
def move_application(name: str, stage: str, note: str = ""):
    if stage not in STAGES:
        raise Bad("stage is one of " + ", ".join(STAGES))
    r = edit("applications", name, lambda r: {**r, "stage": stage, "notes": "; ".join(x for x in (r["notes"], note) if x)})
    return f"{r['name']}: {stage}"


@cap("All applications by stage, and the deadlines closing first.", OK("wishlist (", "closes"), _=SEED(add_application, "", name="Grant", deadline="in 9 days"))
def applications_board(_: str = ""):
    rs = rows("applications")
    o = [f"{s} ({len(x)}): " + ", ".join(r["name"] for r in x) for s in STAGES if (x := [r for r in rs if r["stage"] == s])]
    d = sorted((r["due"], r["name"]) for r in rs if r["due"] >= date.today().isoformat() and r["stage"] == "wishlist")
    return "\n".join(o + [f"closes {away(D(a))}: {b}" for a, b in d[:8]]) or "no applications are recorded"


@cap("Record what a user or customer said about a product.", OK("saved"), **W, said="It is slow to load on my phone", who="tester", product="Site")
def log_feedback(said: str, who: str = "", product: str = ""):
    return f"feedback #{put('feedback', name=said, who=who, product=product)['id']} saved"


@cap("Themes in the feedback: what comes up most, with an example of each.", OK("slow"), product=lambda: (log_feedback("too slow", product="App"), log_feedback("slow login and crash", product="App"), "App")[2])
def feedback_themes(product: str = ""):
    T = {"slow": "slow|lag|load|wait|fast", "bugs": "bug|crash|broke|error|fail|not work|doesn't work|stuck|freez", "confusing": "confus|understand|unclear|hard to|find|where|lost",
         "price": "price|expens|cost|pay|cheap|free|money", "missing feature": "wish|need|should|could you|add |missing|want|if only", "looks": "design|look|ugly|colou?r|font|beautiful|pretty",
         "sign in and account": "log ?in|sign|password|account|otp", "liked it": "love|great|nice|good|amazing|helpful|useful|awesome"}
    r = [x for x in rows("feedback") if product.lower() in x["product"].lower()]
    g = {k: [x["name"] for x in r if re.search(v, x["name"], re.I)] for k, v in T.items()}
    return f"{len(r)} pieces of feedback\n" + "\n".join(f"{len(v)} x {k}: \"{v[-1][:90]}\"" for k, v in sorted(g.items(), key=lambda x: -len(x[1])) if v) if r else "no feedback is recorded"


@cap("Record a number you care about: users, revenue, weight, followers, screen time.", OK("Users"), **W, name="Users", value=120)
def log_metric(name: str, value: float, date_: str = ""):
    d = day(date_).isoformat()
    old = [r for r in rows("metrics") if r["name"].lower() == name.lower()]
    put("metrics", name=old[0]["name"] if old else name, value=float(value), day=d)
    return f"{name}: {num(value)}" + (f", {num(round(value - old[-1]['value'], 2))} since {old[-1]['day']}" if old else "")


def _series(name):
    s = {r["day"]: r["value"] for r in sorted(rows("metrics"), key=lambda r: (r["day"], r["id"])) if r["name"].lower() == name.strip().lower()}
    if not s:
        raise Bad(f"nothing is recorded as {name!r}; there is: " + (", ".join(sorted({r['name'] for r in rows('metrics')})) or "nothing yet"))
    return [(D(k), v) for k, v in s.items()]


@cap("How a number is going: change, best, and change a week.", OK("a week"), name=lambda: (log_metric("Fans", 10, "yesterday"), log_metric("Fans", 14), "Fans")[2])
def metric_report(name: str):
    s = _series(name)
    v = [x[1] for x in s]
    d = (s[-1][0] - s[0][0]).days
    bar = "".join("▁▂▃▄▅▆▇█"[int(7 * (x - min(v)) / ((max(v) - min(v)) or 1))] for x in v[-40:])
    return f"{name}: now {num(v[-1])}, from {num(v[0])} on {s[0][0]}\nhighest {num(max(v))}, lowest {num(min(v))}\n{bar}" + (f"\n{(v[-1] - v[0]) * 7 / d:+.2f} a week" if d else "")


@cap("When a number will reach a target at the present rate.", OK("reach"), name=lambda: (log_metric("Stars", 10, "yesterday"), log_metric("Stars", 20), "Stars")[2], target=50)
def metric_target_date(name: str, target: float):
    s = _series(name)
    x = [(d - s[0][0]).days for d, _ in s]
    v = [b for _, b in s]
    if x[-1] == 0:
        raise Bad("it needs readings on at least two different days")
    mx, mv = sum(x) / len(x), sum(v) / len(v)
    k = sum((a - mx) * (b - mv) for a, b in zip(x, v)) / sum((a - mx) ** 2 for a in x)
    if (target - v[-1]) * k <= 0:
        return f"already there: {num(v[-1])}" if target == v[-1] else f"{name} is moving {k:+.2f} a day, so it will not reach {num(target)} this way"
    n = (target - v[-1]) / k
    if n > 36500:
        return "more than 100 years at this rate"
    return f"at {k:+.2f} a day it will reach {num(target)} about {date.today() + timedelta(int(n + .999))}, {away(date.today() + timedelta(int(n + .999)))}. A straight line from {len(s)} readings, so treat it as rough."


@cap("Set an objective with measurable results: 'result: from -> to' lines.", OK("objective"), **W, name="Grow the site", results="signups: 0 -> 100\nposts: 0 -> 10")
def set_objective(name: str, results: str, by: str = ""):
    k = []
    for ln in items(results):
        m = re.fullmatch(r"(.+?):\s*(-?[\d.]+)\s*(?:->|to)\s*(-?[\d.]+)", ln)
        if not m or float(m[2]) == float(m[3]):
            raise Bad(f"write each result like 'signups: 0 -> 100', not {ln!r}")
        k.append({"name": m[1], "from": float(m[2]), "to": float(m[3]), "now": float(m[2])})
    put("objectives", name=name, results=k, due=day(by).isoformat() if by else "")
    return f"objective set with {len(k)} results"


@cap("Update one result of an objective.", OK("50%"), **W, name=SEED(set_objective, "Learn", name="Learn", results="chapters: 0 -> 10"), result="chapters", now=5)
def update_objective(name: str, result: str, now: float):
    def go(r):
        m = [k for k in r["results"] if result.lower() in k["name"].lower()]
        if len(m) != 1:
            raise Bad("which result: " + ", ".join(k["name"] for k in r["results"]) + "?")
        m[0]["now"] = now
        return r
    return _objective(edit("objectives", name, go))


def _objective(r):
    p = [max(0, min(1, (k["now"] - k["from"]) / (k["to"] - k["from"]))) for k in r["results"]]
    o = f"{r['name']}: {sum(p) / len(p):.0%}"
    if r["due"]:
        a, b = D(r["on"]), D(r["due"])
        t = min(1, (date.today() - a).days / max(1, (b - a).days))
        o += f", due {away(b)}, {'on track' if sum(p) / len(p) >= t - .1 else 'behind'}"
    return o + "".join(f"\n  {k['name']}: {num(k['now'])} of {num(k['to'])} ({x:.0%})" for k, x in zip(r["results"], p))


@cap("How every objective is going.", OK("Fit"), _=SEED(set_objective, "", name="Fit", results="runs: 0 -> 12", by="in 30 days"))
def objectives_report(_: str = ""):
    return "\n".join(map(_objective, rows("objectives"))) or "no objectives are set"


@cap("Start an experiment: what you will change, what you expect, how you will tell.", OK("experiment"), **W, name="Shorter headline", expect="more sign-ups", measure="sign-up rate", days=7)
def start_experiment(name: str, expect: str, measure: str, days: int = 14):
    e = date.today() + timedelta(max(1, days))
    put("experiments", name=name, expect=expect, measure=measure, due=e.isoformat(), result="")
    return f"experiment started; look at {measure} on {e}"


@cap("Record how an experiment ended and what was learnt.", OK("learnt"), **W, name=SEED(start_experiment, "New logo", name="New logo", expect="trust", measure="clicks"), result="no change", worked=False, learnt="logo does not matter")
def finish_experiment(name: str, result: str, worked: bool, learnt: str = ""):
    r = edit("experiments", name, lambda r: {**r, "result": result, "worked": worked, "learnt": learnt})
    return f"{r['name']}: {'worked' if worked else 'did not work'}, {result}; learnt: {learnt or '-'}"


@cap("Experiments running, ready to judge, and finished, with the win rate.", OK("running"), _=SEED(start_experiment, "", name="Dark page", expect="longer visits", measure="time"))
def experiments_list(_: str = ""):
    o, f = [], [r for r in rows("experiments") if r["result"]]
    for r in rows("experiments"):
        o.append(f"{r['name']}: " + (("worked" if r["worked"] else "did not work") + f", {r['learnt'] or r['result']}" if r["result"] else "ready to judge: " + r["measure"] if D(r["due"]) <= date.today() else f"running, judge {away(D(r['due']))}"))
    return "\n".join(o) + (f"\n{sum(r['worked'] for r in f)} of {len(f)} worked" if f else "") if o else "no experiments"


@cap("Score an idea for impact, confidence and ease, 1 to 10 each, so ideas can be ranked.", OK("score"), **W, name="Referral link", impact=8, confidence=6, ease=7)
def score_idea(name: str, impact: float, confidence: float, ease: float, notes: str = ""):
    if not all(1 <= x <= 10 for x in (impact, confidence, ease)):
        raise Bad("each score is 1 to 10")
    s = impact * confidence * ease / 10
    put("ideas", name=name, score=round(s, 1), notes=notes)
    return f"{name}: score {num(round(s, 1))} of 100, place {sum(r['score'] > s for r in rows('ideas')) + 1} of {len(rows('ideas'))}"


@cap("The best scored ideas, highest first.", OK("Blog"), _=SEED(score_idea, "", name="Blog", impact=5, confidence=9, ease=9))
def best_ideas(_: str = "", limit: int = 10):
    return "\n".join(f"{num(r['score'])}  {r['name']}" + (f" ({r['notes']})" if r["notes"] else "") for r in sorted(rows("ideas"), key=lambda r: -r["score"])[:limit]) or "no ideas are scored"


@cap("Write down a prediction with how sure you are, to learn how good your guesses are.", OK("70%"), **W, name="It rains on Friday", sure_percent=70, decide_on="in 3 days")
def make_prediction(name: str, sure_percent: float, decide_on: str = ""):
    if not 0 <= sure_percent <= 100:
        raise Bad("how sure is 0 to 100")
    r = put("predictions", name=name, sure=sure_percent / 100, due=day(decide_on).isoformat() if decide_on else "", happened=None)
    return f"prediction #{r['id']}: {num(sure_percent)}% sure"


@cap("Record whether a prediction came true.", OK("came true"), **W, name=SEED(make_prediction, "I finish early", name="I finish early", sure_percent=80), happened=True)
def settle_prediction(name: str, happened: bool):
    r = edit("predictions", name, lambda r: {**r, "happened": happened})
    return f"{r['name']}: {'came true' if happened else 'did not happen'}; you were {r['sure']:.0%} sure"


@cap("How good your predictions are: whether 70% sure really means 70%.", OK("Brier"), _=lambda: (make_prediction("p one", 90), settle_prediction("p one", True), "")[2])
def prediction_score(_: str = ""):
    r = [x for x in rows("predictions") if x["happened"] is not None]
    if not r:
        return "no prediction has been settled yet"
    b = sum((x["sure"] - x["happened"]) ** 2 for x in r) / len(r)
    g = defaultdict(list)
    for x in r:
        g[min(4, int(x["sure"] * 5))].append(x)
    return f"{len(r)} settled, Brier score {b:.2f} (0 is perfect, 0.25 is a coin toss)\n" + "\n".join(f"{20 * k}-{20 * k + 20}% sure: came true {sum(x['happened'] for x in v) / len(v):.0%} of {len(v)}" for k, v in sorted(g.items()))


@cap("Write down something that went well, big or small.", OK("win"), **W, name="Fixed the login bug", area="coding")
def log_win(name: str, area: str = ""):
    put("wins", name=name, area=area)
    return f"win saved; {sum(D(r['on']) > date.today() - timedelta(7) for r in rows('wins'))} this week"


@cap("Wins over the last days, for a review, a report or a bad day.", OK("Won a race"), days=SEED(log_win, 30, name="Won a race"))
def wins_report(days: int = 30):
    r = [x for x in rows("wins") if (date.today() - D(x["on"])).days <= days]
    return f"{len(r)} wins\n" + "\n".join(f"{x['on']}  {x['name']}" + (f" [{x['area']}]" if x["area"] else "") for x in r[::-1]) if r else "none yet in that time"


# -- body, books, food, words
@cap("Record a strength exercise and see if it is a personal best.", OK("best"), **W, name="Push-ups", reps=20)
def log_exercise(name: str, reps: int, weight: float = 0, sets: int = 1):
    if reps < 1 or weight < 0 or sets < 1:
        raise Bad("reps and sets must be at least 1")
    score = weight * (1 + min(reps, 12) / 30) if weight else reps
    old = [r["score"] for r in rows("exercise") if r["name"].lower() == name.lower() and bool(r["weight"]) == bool(weight)]
    put("exercise", name=name, reps=reps, weight=weight, sets=sets, score=score)
    return f"{name}: {sets} x {reps}" + (f" at {num(weight)} kg, about {score:.0f} kg for one" if weight else "") + (". New personal best!" if not old or score > max(old) else f". Personal best is still {max(old):.0f}")


@cap("Record a run, walk or ride, with the pace and how it compares.", OK("a km"), **W, km=3, minutes=18, kind="run")
def log_run(km: float, minutes: float, kind: str = "run"):
    p = positive(minutes, "time") / positive(km, "distance")
    old = [r["minutes"] / r["km"] for r in rows("runs") if r["name"] == kind and r["km"] >= km * .9]
    put("runs", name=kind, km=km, minutes=minutes)
    wk = sum(r["km"] for r in rows("runs") if r["name"] == kind and (date.today() - D(r["on"])).days < 7)
    return f"{kind} {num(km)} km at {int(p)}:{int(p % 1 * 60):02d} a km" + (", fastest at this distance" if old and p < min(old) else "") + f"; {num(round(wk, 1))} km in 7 days"


@cap("Training so far: sessions a week, distance and best lifts.", OK("sessions"), days=SEED(log_run, 28, km=2, minutes=12))
def training_report(days: int = 28):
    n = lambda k: [r for r in rows(k) if (date.today() - D(r["on"])).days < days]
    a, b = n("runs"), n("exercise")
    s = len({r["on"] for r in a + b})
    best = {}
    for r in b:
        best[r["name"]] = max(best.get(r["name"], 0), r["score"])
    return f"{s} days with sessions in {days} days ({7 * s / days:.1f} a week)\ndistance {num(round(sum(r['km'] for r in a), 1))} km" + "".join(f"\n{k}: best {v:.0f}" for k, v in best.items())


@cap("Record a book, film, series or game with a rating out of 10.", OK("rated"), **W, name="Dune", kind="book", rating=9, thoughts="big ideas")
def log_finished(name: str, kind: str = "book", rating: float = 0, thoughts: str = ""):
    if not 0 <= rating <= 10:
        raise Bad("the rating is out of 10")
    put("finished", name=name, kind=kind.lower(), rating=rating, thoughts=thoughts)
    return f"{kind} {name}" + (f" rated {num(rating)}" if rating else " saved") + f"; {sum(r['kind'] == kind.lower() and r['on'][:4] == str(date.today().year) for r in rows('finished'))} this year"


@cap("Books, films and games finished: count this year and the favourites.", OK("Up"), kind=SEED(log_finished, "film", name="Up", kind="film", rating=8))
def finished_report(kind: str = ""):
    r = [x for x in rows("finished") if kind.lower() in x["kind"]]
    return f"{sum(x['on'][:4] == str(date.today().year) for x in r)} this year, {len(r)} in all\n" + "\n".join(f"{num(x['rating'])}  {x['name']} ({x['kind']}) {x['thoughts']}".rstrip() for x in sorted(r, key=lambda x: -x["rating"])[:12]) if r else "nothing is recorded"


@cap("Save a dish and its ingredients, so I can say what you can cook.", OK("saved"), **W, name="Poha", ingredients="flattened rice, onion, peanuts", minutes=15)
def save_dish(name: str, ingredients: str, minutes: int = 30, steps: str = ""):
    put("dishes", name=name, ingredients=[x.lower() for x in items(ingredients)], minutes=minutes, steps=steps)
    return f"{name} saved with {len(items(ingredients))} ingredients"


@cap("What can be cooked from what is in the kitchen, and what is missing.", OK("Omelette"), have=SEED(save_dish, "eggs, onion", name="Omelette", ingredients="egg, onion"))
def what_can_i_cook(have: str, most_missing: int = 2):
    h, o = [re.sub(r"(es|s)$", "", x.lower()) for x in items(have)], []
    for r in rows("dishes"):
        m = [i for i in r["ingredients"] if not any(x and (x in i or i in x) for x in h)]
        if len(m) <= most_missing:
            o.append((len(m), r["minutes"], f"{r['name']}, {r['minutes']} min" + (f", missing {', '.join(m)}" if m else ", you have everything")))
    return "\n".join(x[2] for x in sorted(o)) or "none of the saved dishes; save some with save_dish"


@cap("Save a line worth keeping, with who said it.", OK("saved"), **W, quote="Stay hungry, stay foolish.", who="Stewart Brand", topic="work")
def save_quote(quote: str, who: str = "", topic: str = ""):
    put("quotes", name=quote, who=who, topic=topic)
    return f"saved; {len(rows('quotes'))} quotes"


@cap("Give one of your saved quotes, on a topic if you like.", OK("Less is more"), topic=SEED(save_quote, "design", quote="Less is more", topic="design"))
def saved_quote(topic: str = ""):
    import random
    r = [x for x in rows("quotes") if topic.lower() in (x["topic"] + x["name"]).lower()]
    if not r:
        raise Bad("no saved quote matches")
    x = random.choice(r)
    return f"\"{x['name']}\"" + (f" - {x['who']}" if x["who"] else "")


# -- across all of them
@cap("Everything tracked that needs attention: bills, assignments, chores, expiries, people, cards, medicines.", OK("Rent"), days=SEED(add_bill, 7, name="Rent", amount=9000, due="in 2 days"))
def needs_attention(days: int = 7):
    parts = [("Bills", bills_due(days), "nothing is due"), ("Assignments", assignments_left(), "nothing is due"), ("Jobs", chores_due(), "nothing is due"),
             ("Ending", expiring_soon(days), "nothing ends in that time"), ("Birthdays", birthdays_coming(days), "none in that time"),
             ("Catch up", people_to_catch_up(), "nobody is overdue"), ("Medicines", medicines_today(), "no medicines are recorded"),
             ("Memory cards", cards_due(limit=0).split("\n")[0], "no cards are due")]
    return "\n\n".join(f"{t}\n{x}" for t, x, e in parts if x != e) or "nothing needs you"


KINDS = "people subscriptions bills debts budgets expiries loans chores medicines assignments marks cards applications feedback metrics objectives experiments ideas predictions wins exercise runs finished dishes quotes".split()


@cap("What is being tracked and how many of each.", OK("wins"), _=SEED(log_win, "", name="x"))
def tracked_records(_: str = ""):
    return "\n".join(f"{k}: {n}" for k in KINDS if (n := len(rows(k)))) or "nothing is tracked yet"


@cap("Show the records of one kind with their numbers, newest first. Kinds: " + ", ".join(KINDS), OK("#"), kind=SEED(log_win, "wins", name="y"))
def show_records(kind: str, find: str = "", limit: int = 40):
    if kind not in KINDS:
        raise Bad("kind is one of " + ", ".join(KINDS))
    r = [x for x in rows(kind) if find.lower() in str(x).lower()][::-1][:limit]
    return "\n".join(f"#{x['id']} " + ", ".join(f"{k}: {v}" for k, v in x.items() if k != "id" and v not in ("", [], None)) for x in r) or "nothing there"


@cap("Remove one tracked record that was wrong, by its number.", OK("removed"), **W, kind="wins", number=lambda: put("wins", name="z", area="")["id"])
def remove_record(kind: str, number: int):
    if kind not in KINDS:
        raise Bad("kind is one of " + ", ".join(KINDS))
    return f"removed {edit(kind, number, lambda r: None).get('name')}"


@cap("Save one kind of record as a spreadsheet file.", OK(".csv"), **W, kind=SEED(log_win, "wins", name="q"), out=lambda: str(room() / "wins.csv"))
def export_records(kind: str, out: str = ""):
    import csv
    from .files import free
    r = rows(kind) if kind in KINDS else []
    if not r:
        raise Bad("there is nothing of that kind; kinds are " + ", ".join(KINDS))
    q = free(Path(out).expanduser() if out else Path.home() / "Documents" / f"{kind}.csv")
    cols = list(dict.fromkeys(k for x in r for k in x))
    with q.open("w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        w.writerows(r)
    return f"{len(r)} rows -> {q}"
