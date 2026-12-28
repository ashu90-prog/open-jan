"""Records for running a life: vehicle, things, money, time, projects, recipes,
body, journal and school work. Ideas from LubeLogger, Homebox, Firefly III,
ezBookkeeping, Actual, Kimai, Super Productivity, Vikunja, Mealie, Tandoor,
Memos, Monica and Anki-style study tools. Every record stays on this PC."""
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

from . import trackers as T
from .core import TRIAL, Bad, cap, group, items, lines, num
from .files import P, free
from .fixtures import made, room

group("life records")
W = {"_tier": "write"}
HAS = lambda g: len(str(g)) > 1
D = date.fromisoformat


def ask(kind, name, what):
    r = [x for x in T.rows(kind) if name.lower() in x["name"].lower()]
    if not r:
        have = ", ".join(dict.fromkeys(x["name"] for x in T.rows(kind)))
        raise Bad(f"there is no {what} called {name}" + (f"; there is {have}" if have else f"; add one first"))
    return r[-1]


# --- vehicle ------------------------------------------------------------------------------------------

@cap("Log a fuel fill for a scooter, bike or car: odometer, litres and price. Works out the mileage since the last full tank.", "km a litre", vehicle="Activa", odometer=1200, litres=4, cost=400, _=lambda: vehicle_fuel("Activa", 1000, 4, 400), **W)
def vehicle_fuel(vehicle: str, odometer: float, litres: float, cost: float = 0, full: bool = True, _=None):
    p = [x for x in T.rows("fuel") if x["name"].lower() == vehicle.lower()]
    if p and odometer <= p[-1]["odo"]:
        raise Bad(f"the last reading was {num(p[-1]['odo'])} km; this one should be higher")
    T.put("fuel", name=vehicle, odo=odometer, litres=litres, cost=cost, full=full)
    f = next((i for i in range(len(p) - 1, -1, -1) if p[i]["full"]), None)
    if not full or f is None:
        return "logged; the mileage shows after the next full tank"
    km, l = odometer - p[f]["odo"], litres + sum(x["litres"] for x in p[f + 1:])
    return f"{km / l:.1f} km a litre over {num(km)} km" + (f", {num(round(cost / km, 2))} a km" if cost else "")


@cap("Mileage and running cost of a vehicle over time, and whether it is getting worse.", "km a litre", vehicle="Activa", _=lambda: (vehicle_fuel("Activa", 1000, 4, 400), vehicle_fuel("Activa", 1200, 4, 420), vehicle_fuel("Activa", 1390, 4, 430)))
def vehicle_report(vehicle: str, _=None):
    r = [x for x in T.rows("fuel") if vehicle.lower() in x["name"].lower()]
    if len(r) < 2:
        raise Bad("there are not two fills logged yet")
    km = r[-1]["odo"] - r[0]["odo"]
    e = [(b["odo"] - a["odo"]) / b["litres"] for a, b in zip(r, r[1:]) if b["full"] and a["full"]]
    s = [x for x in T.rows("service") if vehicle.lower() in x["name"].lower()]
    c = sum(x["cost"] for x in r[1:])
    o = [f"{num(km)} km, {km / sum(x['litres'] for x in r[1:]):.1f} km a litre on average", f"fuel {num(c)}, that is {num(round(c / km, 2))} a km"]
    if len(e) > 3 and sum(e[-2:]) / 2 < sum(e[:-2]) / len(e[:-2]) * .9:
        o.append("the last fills are over 10% worse than before: check tyre pressure, air filter and brakes")
    return "\n".join(o + ([f"service and repairs {num(sum(x['cost'] for x in s))}"] if s else []))


@cap("Log a service or repair on a vehicle, with when the next one is due (km or months).", "next", vehicle="Activa", work="oil change", odometer=1200, cost=350, next_km=3000, **W)
def vehicle_service(vehicle: str, work: str, odometer: float, cost: float = 0, next_km: float = 0, next_months: int = 0):
    T.put("service", name=f"{vehicle}: {work}", odo=odometer, cost=cost, due_odo=odometer + next_km if next_km else 0, due=(date.today() + timedelta(days=30.4 * next_months)).isoformat() if next_months else "")
    return f"logged {work}" + (f"; next at {num(odometer + next_km)} km" if next_km else "") + (f"; next in {next_months} months" if next_months else "")


@cap("What service is due on your vehicles, by distance and date.", "oil", _=lambda: (vehicle_service("Activa", "oil change", 1000, 300, 3000), vehicle_fuel("Activa", 3900, 4)))
def vehicle_due(_=None):
    odo, last, o = {}, {}, []
    for x in T.rows("fuel"):
        odo[x["name"].lower()] = x["odo"]
    for x in T.rows("service"):
        last[x["name"].lower()] = x
    for x in last.values():
        k = odo.get(x["name"].split(":")[0].lower(), x["odo"])
        if x["due_odo"]:
            o.append((x["due_odo"] - k, f"{x['name']}: " + (f"in {num(x['due_odo'] - k)} km" if x["due_odo"] > k else f"overdue by {num(k - x['due_odo'])} km")))
        if x["due"]:
            n = (D(x["due"]) - date.today()).days
            o.append((n * 20, f"{x['name']}: " + (f"in {n} days" if n >= 0 else f"overdue by {-n} days")))
    return "\n".join(t for _n, t in sorted(o)) or "nothing is due; log services with their next date"


# --- where things are -----------------------------------------------------------------------------------

@cap("Remember where something is kept, with its price, serial number or a photo if you like.", "kept", thing="passport", where="blue folder, top drawer", **W)
def thing_put(thing: str, where: str, value: float = 0, serial: str = "", photo: str = ""):
    try:
        T.edit("things", thing, lambda r: {**r, "was": r["where"], "where": where, "moved": date.today().isoformat()} | ({"value": value} if value else {}) | ({"serial": serial} if serial else {}))
        return f"{thing} is now kept in {where}"
    except Bad:
        T.put("things", name=thing, where=where, value=value, serial=serial, photo=photo)
        return f"{thing} is kept in {where}"


TH = lambda: (thing_put("passport", "blue folder"), thing_put("charger", "desk, left drawer", 900, "SN1"))


@cap("Where did I keep it? Finds a thing, or lists everything in one place.", "blue folder", search="passport", _=TH)
def thing_where(search: str, _=None):
    r = [x for x in T.rows("things") if any(w in f"{x['name']} {x['where']}".lower() for w in [search.lower()] + [k for k in search.lower().split() if len(k) > 3])]
    return "\n".join(f"{x['name']}: {x['where']}" + (f" (before: {x['was']})" if x.get("was") else "") + (f", serial {x['serial']}" if x["serial"] else "") for x in r) or f"you have not told me where {search} is"


@cap("Everything you own on record with its value, as a list for insurance; can be saved as CSV.", "900", _=TH)
def things_list(save_to: str = "", _=None):
    r = T.rows("things")
    if save_to:
        q = free(Path(save_to).expanduser())
        q.write_text("thing,where,value,serial\n" + "\n".join(f'"{x["name"]}","{x["where"]}",{x["value"]},"{x["serial"]}"' for x in r), encoding="utf-8-sig")
        return f"{len(r)} things -> {q}"
    return "\n".join(f"{x['name']}: {x['where']}" + (f", {num(x['value'])}" if x["value"] else "") for x in r) + f"\ntotal value {num(sum(x['value'] for x in r))}" if r else "nothing recorded"


# --- money ------------------------------------------------------------------------------------------------

@cap("Add an account, wallet, cash or debt with its balance now (a debt as a minus). Same name again updates it.", "Cash", name="Cash", balance=500, **W)
def account_set(name: str, balance: float):
    try:
        T.edit("accounts", name, lambda r: {**r, "balance": balance, "log": r["log"] + [[date.today().isoformat(), balance]]})
    except Bad:
        T.put("accounts", name=name, balance=balance, log=[[date.today().isoformat(), balance]])
    return f"{name}: {num(balance)}"


AC = lambda: (account_set("Cash", 500), account_set("Bank", 12000), account_set("Owed to Sam", -300))


@cap("What you own minus what you owe, and how it has moved.", "12,200", _=AC)
def net_worth(_=None):
    r = T.rows("accounts")
    if not r:
        raise Bad("add your accounts first with account_set")
    ds = sorted({d for x in r for d, _b in x["log"]})
    at = lambda d: sum(next((b for k, b in reversed(x["log"]) if k <= d), 0) for x in r)
    return "\n".join(f"{x['name']}: {num(x['balance'])}" for x in sorted(r, key=lambda x: -x["balance"])) + f"\nnet worth {num(sum(x['balance'] for x in r))}" + ("\n" + "\n".join(f"{d}: {num(at(d))}" for d in ds[-8:]) if len(ds) > 1 else "")


@cap("Move money between two of your accounts.", "Bank", from_="Bank", to="Cash", amount=200, _=AC, **W)
def money_move(from_: str, to: str, amount: float, _=None):
    a, b = ask("accounts", from_, "account"), ask("accounts", to, "account")
    if amount <= 0 or a["id"] == b["id"]:
        raise Bad("give an amount above zero and two different accounts")
    return account_set(a["name"], a["balance"] - amount) + "\n" + account_set(b["name"], b["balance"] + amount)


@cap("Teach Jan which spending words belong to which kind, such as 'swiggy, zomato = food'. Used by spending_sort.", "food", rule="swiggy, zomato = food", **W)
def spending_rule(rule: str = ""):
    if rule:
        w, _s, k = rule.partition("=")
        if not k.strip():
            raise Bad("write it like: swiggy, zomato = food")
        T.put("spend-rules", name=w.strip().lower(), kind=k.strip().lower())
    return "\n".join(f"{x['name']} = {x['kind']}" for x in T.rows("spend-rules")) or "no rules yet"


BASE = {"food": "swiggy zomato restaurant cafe domino pizza kfc mcdonald bakery eats", "groceries": "blinkit zepto instamart bigbasket dmart grocery kirana mart", "travel": "uber ola rapido irctc petrol fuel metro redbus flight indigo", "shopping": "amazon flipkart myntra meesho ajio nykaa", "bills": "electricity airtel jio vodafone recharge broadband gas water bill", "fun": "netflix spotify hotstar prime steam bookmyshow youtube", "health": "pharmacy apollo medical hospital clinic pharmeasy 1mg", "study": "school tuition book udemy coursera fees", "money in": "salary refund cashback interest credited"}


@cap("Sort a bank or UPI statement (CSV) into kinds of spending by month, using your rules and common Indian shops, and list what it could not place.", "food", path=lambda: (lambda p: (p.write_text("Date,Description,Amount\n01/12/2026,UPI SWIGGY ORDER,250\n03/12/2026,UBER TRIP,120\n05/12/2026,XYZ,90\n"), str(p))[1])(room() / "st.csv"))
def spending_sort(path: str):
    import csv
    r = list(csv.reader(P(path).read_text(encoding="utf-8-sig", errors="replace").splitlines()))
    h = next((i for i, x in enumerate(r[:30]) if sum(bool(re.search(r"(?i)date|desc|narration|particular|amount|debit|withdraw|details", c)) for c in x) >= 2), None)
    if h is None:
        raise Bad("I cannot find the heading row; it needs date, description and amount")
    f = lambda *w: next((i for k in w for i, c in enumerate(r[h]) if re.search(k, c, re.I)), None)
    dt, ds, am = f(r"date"), f(r"desc|narration|particular|details|remark"), f(r"debit|withdraw", r"amount")
    if None in (ds, am):
        raise Bad("the description or amount column is missing")
    rules = [(w.strip(), x["kind"]) for x in T.rows("spend-rules")[::-1] for w in x["name"].split(",")] + [(w, k) for k, v in BASE.items() for w in v.split()]
    g, no = defaultdict(Counter), Counter()
    for x in r[h + 1:]:
        try:
            a = float(re.sub(r"[^\d.-]", "", x[am]) or 0)
        except (ValueError, IndexError):
            continue
        if not a:
            continue
        k = next((k for w, k in rules if w and w in x[ds].lower()), "not placed")
        m = re.search(r"(\d{4})-(\d\d)|\d{1,2}[/-](\d{1,2})[/-](\d{2,4})|\d{1,2}[ -]([A-Z][a-z]{2})[a-z]*[ -](\d{2,4})", x[dt] if dt is not None else "")
        mo = "all" if not m else f"{m[1]}-{m[2]}" if m[1] else f"{int(m[4]) % 100 + 2000}-{int(m[3]):02}" if m[3] else f"{int(m[6]) % 100 + 2000} {m[5]}"
        g[mo][k] += abs(a)
        if k == "not placed":
            no[re.sub(r"\d{4,}|UPI|[/*-]+", " ", x[ds]).strip()[:40]] += abs(a)
    return "\n".join(f"{m}: {num(sum(c.values()))}\n" + "\n".join(f"   {k}: {num(v)}" for k, v in c.most_common()) for m, c in sorted(g.items())) + ("\nnot placed: " + "; ".join(f"{k} {num(v)}" for k, v in no.most_common(8)) + "\nteach me with spending_rule" if no else "")


# --- time and work --------------------------------------------------------------------------------------------

@cap("Start timing a piece of work (a project or subject). Starting another one stops the last.", "started", work="physics", **W)
def work_start(work: str, note: str = ""):
    s = work_stop() if any(not x["end"] for x in T.rows("work-times")) else ""
    T.put("work-times", name=work, note=note, start=datetime.now().isoformat(timespec="seconds"), end="")
    return (s + "\n" if s else "") + f"started {work}"


@cap("Stop the running work timer and see how long it took.", "physics", _=lambda: work_start("physics"), **W)
def work_stop(_=None):
    r = next((x for x in T.rows("work-times") if not x["end"]), None)
    if not r:
        raise Bad("nothing is being timed")
    n = datetime.now()
    T.edit("work-times", r["id"], lambda x: {**x, "end": n.isoformat(timespec="seconds")})
    s = int((n - datetime.fromisoformat(r["start"])).total_seconds())
    return f"{r['name']}: {s // 3600} h {s // 60 % 60} min"


@cap("Hours worked by project or subject, by day, over some days; can be saved as a CSV timesheet.", "physics", _=lambda: (work_start("physics"), work_stop()))
def work_report(days: int = 7, save_to: str = "", _=None):
    a, g, o = datetime.now() - timedelta(days=days), defaultdict(Counter), []
    for x in T.rows("work-times"):
        s = datetime.fromisoformat(x["start"])
        if s >= a:
            m = ((datetime.fromisoformat(x["end"]) if x["end"] else datetime.now()) - s).total_seconds() / 60
            g[x["name"]][f"{s:%Y-%m-%d}"] += m
            o.append(f"{s:%Y-%m-%d},{s:%H:%M},{x['end'][11:16]},{x['name']},{m / 60:.2f},{x['note']}")
    if save_to:
        q = free(Path(save_to).expanduser())
        q.write_text("date,start,end,work,hours,note\n" + "\n".join(o), encoding="utf-8-sig")
        return f"{len(o)} entries -> {q}"
    return "\n".join(f"{k}: {sum(v.values()) / 60:.1f} h  (" + ", ".join(f"{D(d):%a} {m / 60:.1f}" for d, m in sorted(v.items())) + ")" for k, v in sorted(g.items(), key=lambda x: -sum(x[1].values()))) or "no work was timed"


@cap("Add a card to a project board. Columns are to do, doing, waiting and done.", "to do", project="Rewiso", card="fix login", **W)
def board_add(project: str, card: str, column: str = "to do", due: str = "", needs: str = ""):
    r = T.put("boards", name=card, project=project, column=column.lower(), due=T.day(due).isoformat() if due else "", needs=needs)
    return f"#{r['id']} {card} in {column}"


BD = lambda: (board_add("Rewiso", "fix login"), board_add("Rewiso", "launch", needs="fix login"))


@cap("A project board as columns, showing what is late and what is held up by other cards.", "held up by", project="Rewiso", _=BD)
def board_show(project: str = "", _=None):
    r = [x for x in T.rows("boards") if project.lower() in x["project"].lower()]
    if not r:
        raise Bad("no cards there yet; add one with board_add")
    done = {x["name"].lower() for x in r if x["column"] == "done"}
    o = []
    for c in dict.fromkeys(["to do", "doing", "waiting", "done"] + [x["column"] for x in r]):
        v = [x for x in r if x["column"] == c]
        if v:
            o.append(f"{c.upper()} ({len(v)})")
            for x in v[-12:] if c == "done" else v:
                h = [n for n in items(x["needs"]) if n.lower() not in done] if x["needs"] and c != "done" else []
                o.append(f"  #{x['id']} {x['name']}" + (f"  LATE, was due {x['due']}" if x["due"] and x["due"] < date.today().isoformat() and c != "done" else f"  due {x['due']}" if x["due"] and c != "done" else "") + (f"  held up by {', '.join(h)}" if h else "") + ("" if project else f"  [{x['project']}]"))
    return "\n".join(o)


@cap("Move a card to another column, or delete it.", "doing", card="fix login", to="doing", _=BD, **W)
def board_move(card: str, to: str = "done", _=None):
    if to == "delete":
        return f"deleted {T.edit('boards', card, lambda r: None)['name']}"
    r = T.edit("boards", card, lambda x: {**x, "column": to.lower(), "moved": date.today().isoformat()})
    free_ = [x["name"] for x in T.rows("boards") if to == "done" and x["needs"] and r["name"].lower() in x["needs"].lower() and x["column"] != "done"]
    return f"{r['name']} is in {to}" + (f"; this frees up {', '.join(free_)}" if free_ else "")


@cap("A checklist you use again and again (packing, exam bag, release steps). Save it once with steps; opening it by name gives a fresh copy to tick.", "bag", name="exam bag", steps="pens\nadmit card\nwater", **W)
def checklist(name: str, steps: str = "", tick: str = ""):
    if steps:
        try:
            T.edit("checklists", name, lambda r: None)
        except Bad:
            pass
        T.put("checklists", name=name, steps=items(steps), done=[], day="")
    r = ask("checklists", name, "checklist")
    t = date.today().isoformat()
    d = r["done"] if r["day"] == t else []
    if tick:
        m = [s for s in r["steps"] if tick.lower() in s.lower()] or ([r["steps"][int(tick) - 1]] if tick.isdigit() and 0 < int(tick) <= len(r["steps"]) else [])
        if not m:
            raise Bad(f"no step is called {tick}")
        d = list(dict.fromkeys(d + m))
        T.edit("checklists", r["id"], lambda x: {**x, "done": d, "day": t})
    left = [s for s in r["steps"] if s not in d]
    return f"{r['name']}\n" + "\n".join(f"[{'x' if s in d else ' '}] {s}" for s in r["steps"]) + ("\nall done" if not left else "")


# --- recipes ----------------------------------------------------------------------------------------------------

RP = """<script type="application/ld+json">{"@type":"Recipe","name":"Dal","recipeYield":"2","recipeIngredient":["1 cup dal","2 cups water"],"recipeInstructions":[{"text":"Boil."}]}</script>"""


@cap("Save a recipe from its web page: only the ingredients and steps, without the story and adverts. Or save your own with ingredients and steps.", "Dal", url=lambda: RP, **W)
def recipe_keep(url: str = "", name: str = "", ingredients: str = "", steps: str = "", serves: str = ""):
    if url:
        import html

        from .webcheck import fetch
        h = url if url.lstrip().startswith("<") else fetch(url).text
        j = None
        for x in re.findall(r"(?is)<script[^>]+ld\+json[^>]*>(.*?)</script>", h):
            try:
                st = [json.loads(x, strict=False)]
            except ValueError:
                continue
            while st:
                k = st.pop()
                if isinstance(k, list):
                    st += k
                elif isinstance(k, dict):
                    if "Recipe" in str(k.get("@type")):
                        j = k
                    st += [v for v in k.values() if isinstance(v, (list, dict))]
        if not j:
            raise Bad("that page does not mark its recipe in a way I can read; copy the ingredients and steps to me instead")
        c = lambda s: html.unescape(re.sub(r"<[^>]+>|\s+", " ", str(s))).strip()

        def ins(v):
            if isinstance(v, str):
                return [c(x) for x in re.split(r"\n|(?<=\.)\s+(?=[A-Z])", v) if x.strip()]
            return [y for x in (v if isinstance(v, list) else [v]) for y in (ins(x["itemListElement"]) if isinstance(x, dict) and "itemListElement" in x else [c(x.get("text") or x.get("name", "")) if isinstance(x, dict) else c(x)])]
        name, ing, stp = name or c(j.get("name", "Recipe")), [c(x) for x in j.get("recipeIngredient", [])], ins(j.get("recipeInstructions", []))
        y = j.get("recipeYield") or ""
        serves = serves or str(y[0] if isinstance(y, list) else y)
    else:
        ing, stp = items(ingredients), lines(steps)
    if not name or not ing:
        raise Bad("give a web page, or a name with ingredients")
    T.put("recipes", name=name, ing=ing, steps=stp, serves=serves, url=url if url.startswith("http") else "")
    return f"kept {name}: {len(ing)} ingredients, {len(stp)} steps"


RK = lambda: (recipe_keep(RP), recipe_keep("", "Rice", "1 cup rice\n2 cups water", "Boil"))


@cap("What to cook: show a kept recipe, or find recipes by name or by an ingredient you have.", "Boil", search="dal", _=RK)
def recipe_open(search: str = "", _=None):
    r = [x for x in T.rows("recipes") if search.lower() in (x["name"] + " " + " ".join(x["ing"])).lower()]
    if len(r) != 1:
        n = [x for x in r if x["name"].lower() == search.lower()]
        if not n:
            return "\n".join(f"{x['name']} ({len(x['ing'])} ingredients)" for x in r) or "no kept recipe matches"
        r = n
    x = r[0]
    return f"{x['name']}" + (f", serves {x['serves']}" if x["serves"] else "") + "\n" + "\n".join(f"- {i}" for i in x["ing"]) + "\n" + "\n".join(f"{i}. {s}" for i, s in enumerate(x["steps"], 1)) + (f"\n{x['url']}" if x["url"] else "")


def add_up(ings):
    """2 cups water + 1 cup water = 3 cups water."""
    F = {"½": .5, "¼": .25, "¾": .75, "⅓": 1 / 3, "⅔": 2 / 3}
    g = {}
    for i in ings:
        m = re.match(r"\s*(\d+(?:\.\d+)?(?:\s*/\s*\d+)?|[½¼¾⅓⅔])?\s*([½¼¾⅓⅔])?\s*(cups?|tbsps?|tsps?|tablespoons?|teaspoons?|kg|g|grams?|ml|l|litres?|cloves?|pinch|pieces?)?\b\.?\s*(?:of )?(.+)", i, re.I)
        a = m[1] or ""
        v = F.get(a) or (float(a.split("/")[0]) / float(a.split("/")[1]) if "/" in a else float(a) if a else 0)
        v += F.get(m[2] or "", 0)
        k = (re.sub(r"\s*[,(].*", "", m[4]).strip().lower(), (m[3] or "").lower().rstrip("s"))
        g[k] = g.get(k, 0) + v
    return [f"{num(round(v, 2)) + ' ' if v else ''}{u + ('s' if v > 1 and u in ('cup', 'clove', 'piece') else '') + ' ' if u else ''}{n}" for (n, u), v in sorted(g.items())]


@cap("Plan meals: write 'Mon: Dal, Rice; Tue: ...' to save the week, or see it. The shopping list adds up the ingredients of your kept recipes.", "4 cups water", plan="Mon: Dal, Rice", _=RK, **W)
def meals_week(plan: str = "", _=None):
    if plan:
        T.put("meal-weeks", name=date.today().isoformat(), plan={a.strip().title(): items(b) for a, _s, b in (x.partition(":") for x in re.split(r"[;\n]", plan) if ":" in x)})
    r = T.rows("meal-weeks")
    if not r:
        raise Bad("nothing is planned; write it like: Mon: Dal, Rice; Tue: Pasta")
    p = r[-1]["plan"]
    want, no = [], []
    for v in p.values():
        for m in v:
            x = next((x for x in T.rows("recipes") if x["name"].lower() == m.lower()), None) or next((x for x in T.rows("recipes") if m.lower() in x["name"].lower()), None)
            if x:
                want += x["ing"]
            else:
                no.append(m)
    return "\n".join(f"{d}: {', '.join(v)}" for d, v in p.items()) + ("\n\nto buy\n" + "\n".join("- " + x for x in add_up(want)) if want else "") + (f"\nno recipe kept for {', '.join(dict.fromkeys(no))}" if no else "")


# --- body, journal ------------------------------------------------------------------------------------------------

@cap("Log any body or life number (weight, sleep hours, water, steps, screen time) and see its average and direction.", "average", what="sleep hours", value=7.5, _=lambda: measure_log("sleep hours", 6), **W)
def measure_log(what: str, value: float, on_day: str = "", _=None):
    T.put("measures", name=what.lower(), value=value, day=T.day(on_day).isoformat())
    r = sorted((x["day"], x["value"]) for x in T.rows("measures") if x["name"] == what.lower())
    v = [x[1] for x in r]
    a = sum(v[-7:]) / len(v[-7:])
    b = v[-14:-7]
    return f"{what}: {num(value)}; average of the last {len(v[-7:])} is {num(round(a, 2))}" + (f" ({'up' if a > sum(b) / len(b) else 'down'} from {num(round(sum(b) / len(b), 2))})" if b else "")


@cap("How two things you log go together, such as sleep and mood, or screen time and marks.", "together", first="sleep", second="mood", _=lambda: [measure_log(n, v, f"2026-01-0{i}") for i, (a, b) in enumerate(((6, 3), (7, 5), (8, 6), (5, 2), (9, 8)), 1) for n, v in (("sleep", a), ("mood", b))])
def measures_compare(first: str, second: str, _=None):
    f = lambda n: {x["day"]: x["value"] for x in T.rows("measures") if n.lower() in x["name"]}
    a, b = f(first), f(second)
    k = sorted(a.keys() & b.keys())
    if len(k) < 5:
        raise Bad(f"both were logged on only {len(k)} days; 5 are needed")
    import statistics as s
    x, y = [a[d] for d in k], [b[d] for d in k]
    if not s.pstdev(x) or not s.pstdev(y):
        raise Bad("one of them never changes")
    c = s.correlation(x, y)
    m = s.median(x)
    hi, lo = [q for p, q in zip(x, y) if p > m], [q for p, q in zip(x, y) if p <= m]
    return f"over {len(k)} days they {'rise together' if c > .3 else 'go opposite ways' if c < -.3 else 'have little to do with each other'} ({c:.2f})" + (f"\n{second} averages {s.mean(hi):.1f} when {first} is above {num(m)}, and {s.mean(lo):.1f} otherwise" if hi and lo else "") + ("" if len(k) > 20 else "\nthat is few days, so treat it as a hint") + ("" if abs(c) > .3 else "\n(they were compared together day by day)")


@cap("Write today's journal entry, or read back a day, or entries with some words. One more line is added if today has one already.", "lens", text="Learned about the lens today", **W)
def journal(text: str = "", day: str = "", search: str = ""):
    d = T.day(day).isoformat()
    if text:
        if any(x["name"] == d for x in T.rows("journal")):
            T.edit("journal", d, lambda r: {**r, "text": f"{r['text']}\n{datetime.now():%H:%M} {text}"})
        else:
            T.put("journal", name=d, text=f"{datetime.now():%H:%M} {text}")
        return f"written: {text[:80]}"
    r = [x for x in T.rows("journal") if (search.lower() in x["text"].lower() if search else x["name"] == d)]
    return "\n\n".join(f"{D(x['name']):%A %d %B %Y}\n{x['text']}" for x in r[-10:]) or "nothing written"


@cap("What you wrote on this day a week, a month and a year ago.", HAS, _=lambda: T.put("journal", name=(date.today() - timedelta(days=7)).isoformat(), text="09:00 a week ago"))
def journal_look_back(_=None):
    t = date.today()
    k = {(t - timedelta(days=7)).isoformat(): "a week ago", (t - timedelta(days=30)).isoformat(): "a month ago", (t - timedelta(days=182)).isoformat(): "half a year ago", (t - timedelta(days=365)).isoformat(): "a year ago", (t - timedelta(days=730)).isoformat(): "two years ago"}
    return "\n\n".join(f"{k[x['name']]}\n{x['text']}" for x in T.rows("journal") if x["name"] in k) or "nothing from those days yet"


# --- school ----------------------------------------------------------------------------------------------------------

@cap("Save your class timetable: a line for each day like 'Mon: 8:00 Physics, 8:45 Maths'. Then ask class_now.", "Physics", table="Mon: 8:00 Physics, 8:45 Maths\nTue: 8:00 English", **W)
def class_timetable(table: str = ""):
    if table:
        o = {}
        for x in lines(table):
            m = re.match(r"\s*(mon|tue|wed|thu|fri|sat|sun)[a-z]*\s*[:,-]?\s*(.+)", x, re.I)
            if m:                                   # a day may be on one line or on several
                b = m[2]
                o[m[1].title()] = o.get(m[1].title(), []) + [[f"{int(m[0]):02}:{m[1]}", m[2].strip()] for m in re.findall(r"(\d{1,2})[:.](\d\d)\s*([^,]+)", b)]
        if not any(o.values()):
            raise Bad("write it like: Mon: 8:00 Physics, 8:45 Maths")
        T.put("timetables", name=date.today().isoformat(), days=o)
    r = T.rows("timetables")
    return "\n".join(f"{d}: " + ", ".join(f"{t} {s}" for t, s in v) for d, v in r[-1]["days"].items()) if r else "no timetable is saved"


@cap("Which class is on now and next, and which books to pack for tomorrow, from your saved timetable.", "tomorrow", _=lambda: class_timetable("Mon: 8:00 Physics\nTue: 8:00 English\nWed: 8:00 Maths"))
def class_now(at: str = "", _=None):
    r = T.rows("timetables")
    if not r:
        raise Bad("save your timetable first with class_timetable")
    n = datetime.now()
    if at.strip():
        day = re.search(r"\b(mon|tue|wed|thu|fri|sat|sun)", at, re.I)
        clock = re.search(r"(\d{1,2})(?:[:.](\d\d))?\s*([ap]m)?", at, re.I)
        if day:
            n += timedelta(days=(["mon", "tue", "wed", "thu", "fri", "sat", "sun"].index(day[1].lower()) - n.weekday()) % 7)
        if clock:
            n = n.replace(hour=(int(clock[1]) % 12 + 12 * (clock[3].lower() == "pm")) if clock[3] else min(23, int(clock[1])), minute=min(59, int(clock[2] or 0)))
        if not (day or clock):
            raise Bad("give a time like 9:30 or Mon 9:30")
    t = f"{n:%H:%M}"
    d = sorted(r[-1]["days"].get(f"{n:%a}", []))
    late = d and f"{n - timedelta(hours=1):%H:%M}" <= d[-1][0] <= t       # the last class has no next one to end it
    cur, nxt = [x for x in d if x[0] <= t], [x for x in d if x[0] > t]
    m = r[-1]["days"].get(f"{n + timedelta(days=1):%a}", [])
    return (f"now: {cur[-1][1]} (since {cur[-1][0]})" if cur and (nxt or late) else "no class now") + (f"\nnext: {nxt[0][1]} at {nxt[0][0]}" if nxt else "") + "\ntomorrow: " + (", ".join(dict.fromkeys(x[1] for x in m)) or "no classes")


@cap("Log a past or mock paper you did: subject, year, marks and which topics lost marks.", "%", subject="Physics", paper="2024", got=62, out_of=80, lost_on="lenses 6, circuits 8", **W)
def paper_done(subject: str, paper: str, got: float, out_of: float = 80, lost_on: str = "", minutes: int = 0):
    if not 0 <= got <= out_of:
        raise Bad("the marks are above the total")
    T.put("past-papers", name=f"{subject} {paper}", subject=subject.lower(), got=got, of=out_of, minutes=minutes, lost={m[0].strip().lower(): float(m[1] or 1) for m in re.findall(r"([^\s\d,;][^\d,;\n]*?)\s*(\d+(?:\.\d+)?)?\s*(?:,|;|\n|$)", lost_on)})
    r = [x for x in T.rows("past-papers") if x["subject"] == subject.lower()]
    return f"{subject} {paper}: {100 * got / out_of:.0f}%" + (f", {100 * (got / out_of - r[-2]['got'] / r[-2]['of']):+.0f} from the one before" if len(r) > 1 else "")


PD = lambda: (paper_done("Physics", "2023", 55, 80, "lenses 9, circuits 8"), paper_done("Physics", "2024", 62, 80, "lenses 6"))


@cap("Your past papers by subject: how marks are moving, and which topics cost you the most, so you know what to study next.", "lenses", _=PD)
def papers_report(subject: str = "", _=None):
    g = defaultdict(list)
    for x in T.rows("past-papers"):
        if subject.lower() in x["subject"]:
            g[x["subject"]].append(x)
    o = []
    for s, v in g.items():
        l = Counter()
        for x in v:
            l.update(x["lost"])
        p = [100 * x["got"] / x["of"] for x in v]
        o.append(f"{s.title()}: {', '.join(f'{x:.0f}%' for x in p[-8:])}\n   study next: " + (", ".join(f"{k} (lost {num(n)})" for k, n in l.most_common(5)) or "you logged no topics"))
    return "\n".join(o) or "no papers logged"


@cap("Keep a doubt to ask your teacher or look up, or mark it solved with what you found.", "doubt", doubt="Why is the sky blue?", subject="Physics", **W)
def doubt_keep(doubt: str = "", subject: str = "", solved: str = "", answer: str = ""):
    if solved:
        return f"solved: {T.edit('doubts', solved, lambda r: {**r, 'answer': answer or 'solved'})['name']}"
    if doubt:
        r = T.put("doubts", name=doubt, subject=subject, answer="")
        return f"kept doubt #{r['id']}"
    r = [x for x in T.rows("doubts") if not x["answer"] and subject.lower() in x["subject"].lower()]
    return "\n".join(f"#{x['id']} {x['name']}" + (f" ({x['subject']})" if x["subject"] else "") for x in r) or "no open doubts"


@cap("Build your own question bank: add a question with its answer, topic and marks.", "question", question="State Ohm's law", answer="V = IR at constant temperature", topic="current", marks=2, **W)
def question_add(question: str, answer: str, topic: str = "", marks: int = 1, subject: str = ""):
    r = T.put("question-bank", name=question, answer=answer, topic=topic.lower(), marks=marks, subject=subject.lower(), right=0, asked=0)
    return f"question #{r['id']} kept"


QB = lambda: [question_add(f"Question {i}", f"A{i}", "current" if i % 2 else "light", 2 + i % 3) for i in range(8)]


@cap("Make a test paper from your question bank adding up to some marks, spread over topics, preferring questions you get wrong. The answers are saved apart.", "marks", marks=10, _=QB, folder=lambda: str(room()), **W)
def question_paper(marks: int = 20, topic: str = "", subject: str = "", folder: str = "", _=None):
    import random
    r = [x for x in T.rows("question-bank") if topic.lower() in x["topic"] and subject.lower() in x["subject"]]
    if not r:
        raise Bad("your question bank has nothing on that; add some with question_add")
    r.sort(key=lambda x: (x["right"] / x["asked"] if x["asked"] else .5) + random.random() * .5)
    got, t, seen = [], 0, Counter()
    while r and t < marks:
        c = [x for x in r if x["marks"] <= marks - t]
        if not c:
            break
        x = min(c, key=lambda x: seen[x["topic"]])
        r.remove(x)
        got.append(x)
        seen[x["topic"]] += 1
        t += x["marks"]
    d = Path(folder).expanduser() if folder else Path.home() / "Documents"
    q = free(d / f"test {date.today()}.md")
    q.write_text(f"# Test, {t} marks\n\n" + "\n\n".join(f"{i}. {x['name']}  [{x['marks']}]" for i, x in enumerate(got, 1)), encoding="utf-8")
    a = free(d / f"{q.stem} answers.md")
    a.write_text("\n\n".join(f"{i}. {x['answer']}" for i, x in enumerate(got, 1)), encoding="utf-8")
    return f"{len(got)} questions, {t} marks -> {q}\nanswers in {a.name}"


@cap("Everything you did in a week from your records: work hours, cards finished, papers, journal days, money and measures, in one page.", "week", _=lambda: (PD(), BD(), journal("x")))
def week_in_review(days: int = 7, _=None):
    a = (date.today() - timedelta(days=days)).isoformat()
    new = lambda k: [x for x in T.rows(k) if x["on"] >= a]
    o = [f"your week since {a}"]
    if any(x["start"][:10] >= a for x in T.rows("work-times")):
        o.append("time\n   " + work_report(days).replace("\n", "\n   "))
    d = [x["name"] for x in T.rows("boards") if x["column"] == "done" and x.get("moved", "") >= a]
    late = [x["name"] for x in T.rows("boards") if x["column"] != "done" and x["due"] and x["due"] < date.today().isoformat()]
    o += [f"finished: {', '.join(d)}"] if d else []
    o += [f"late: {', '.join(late)}"] if late else []
    p = new("past-papers")
    o += [f"papers: " + ", ".join(f"{x['name']} {100 * x['got'] / x['of']:.0f}%" for x in p)] if p else []
    m = defaultdict(list)
    for x in T.rows("measures"):
        if x["day"] >= a:
            m[x["name"]].append(x["value"])
    o += [f"{k}: average {num(round(sum(v) / len(v), 1))}" for k, v in m.items()]
    o += [f"open doubts: {len([x for x in T.rows('doubts') if not x['answer']])}"] if T.rows("doubts") else []
    o += [f"journal written on {len([x for x in T.rows('journal') if x['name'] >= a])} days"]
    return "\n".join(o)
