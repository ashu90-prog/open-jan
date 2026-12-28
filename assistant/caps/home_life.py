"""Home, food, travel and health sums. Health answers are general and say when to see a doctor."""
import math
import re

from .core import Bad, cap, group, items, lines, num

group("home, travel and health")
R = lambda v, n=1: num(round(v, n))


@cap("Change a recipe for another number of people. Reads fractions like 1 1/2.", "3 cups flour", ingredients="1 1/2 cups flour\n2 eggs", from_people=2, to_people=4)
def scale_recipe(ingredients: str, from_people: float, to_people: float):
    from fractions import Fraction as F
    if from_people <= 0 or to_people <= 0:
        raise Bad("the number of people must be more than zero")
    k = F(to_people).limit_denominator(100) / F(from_people).limit_denominator(100)
    u = {"½": " 1/2", "¼": " 1/4", "¾": " 3/4", "⅓": " 1/3", "⅔": " 2/3"}

    def go(ln):
        for a, b in u.items():
            ln = ln.replace(a, b)
        m = re.match(r"\s*(\d+\s+\d+/\d+|\d+/\d+|\d+(?:\.\d+)?)\s*(.*)", ln)
        if not m:
            return ln
        v = sum(F(x) for x in m[1].split()) * k
        w, f = divmod(v, 1)
        f = min((F(n, d) for d in (1, 2, 3, 4, 8) for n in range(d + 1)), key=lambda x: abs(x - f)) if v < 20 else round(f)
        if f == 1:
            w, f = w + 1, 0
        return f"{' '.join(str(x) for x in (int(w), f) if x) or 0} {m[2]}"
    return "\n".join(map(go, lines(ingredients)))


@cap("Cups or spoons of an ingredient in grams.", "120", amount=1, unit="cup", ingredient="flour")
def cups_to_grams(amount: float, unit: str, ingredient: str):
    C = {"flour": 120, "atta": 120, "sugar": 200, "brown sugar": 215, "icing sugar": 120, "butter": 227, "ghee": 205, "oil": 218, "milk": 244, "water": 237, "curd": 245, "yogurt": 245, "honey": 340, "rice": 195, "dal": 200, "oats": 90, "cocoa": 85, "salt": 290, "poha": 60, "besan": 95, "semolina": 170, "suji": 170, "nuts": 130, "cheese": 113, "paneer": 225, "chocolate chips": 170, "cream": 240, "cornflour": 128}
    U = {"cup": 1, "tablespoon": 1 / 16, "tbsp": 1 / 16, "teaspoon": 1 / 48, "tsp": 1 / 48}
    u = unit.lower().rstrip("s")
    k = next((x for x in sorted(C, key=len, reverse=True) if x in ingredient.lower()), None)
    if not k or u not in U:
        raise Bad("units are cup, tablespoon, teaspoon; I know " + ", ".join(C))
    return f"about {R(amount * U[u] * C[k])} g of {k}"


@cap("Oven temperature between Celsius, Fahrenheit, gas mark and air fryer.", "356", value=180, unit="C")
def oven_temperature(value: float, unit: str = "C"):
    c = {"C": value, "F": (value - 32) * 5 / 9, "GAS": 121 + 14 * value}.get(unit.upper())
    if c is None:
        raise Bad("unit is C, F or gas")
    return f"{c:.0f}°C, {c * 9 / 5 + 32:.0f}°F, gas mark {max(.5, round((c - 121) / 14)):g}\nfan oven {c - 20:.0f}°C; air fryer {c - 20:.0f}°C and about a fifth less time"


@cap("How long food keeps in the fridge and freezer.", "fridge", food="cooked rice")
def food_keeps(food: str):
    T = {"cooked rice": ("1 day; cool it within an hour", "1 month"), "cooked chicken": ("3 days", "3 months"), "raw chicken": ("1 to 2 days", "9 months"), "raw fish": ("1 to 2 days", "3 months"), "cooked dal or curry": ("3 days", "2 months"), "milk": ("5 days after opening", "3 months"), "paneer": ("3 to 5 days in water", "3 months"), "curd": ("7 days", "not good"), "egg": ("4 weeks in the shell", "1 year without the shell"), "boiled egg": ("7 days", "not good"), "bread": ("7 days", "3 months"), "cut fruit": ("3 days", "8 months"), "leafy vegetables": ("4 days", "8 months blanched"), "dough": ("2 days", "3 months"), "butter": ("1 month", "9 months"), "pizza": ("3 days", "2 months")}
    f = food.lower()
    k = next((x for x in T if x in f or f in x), None) or next((x for x in T if set(f.split()) & set(x.split())), None)
    return f"{k}: fridge {T[k][0]}; freezer {T[k][1]}\nThrow it away if it smells, feels slimy or was out for over 2 hours." if k else "I know: " + ", ".join(T)


@cap("Packing list for a trip by days, weather and what you will do.", "raincoat", days=4, weather="rain", activities="swim")
def packing_list(days: int, weather: str = "mild", activities: str = "", abroad: bool = False):
    n = max(1, days)
    o = ["ID and tickets", "phone and charger", "money and card", "medicines", "toothbrush and toiletries", f"{min(n + 1, 8)} sets of underwear and socks", f"{min(n, 6)} tops", f"{max(1, min(math.ceil(n / 2), 4))} bottoms", "night clothes", "water bottle"]
    for k, v in {"rain": ["raincoat or umbrella", "waterproof bag for the phone", "spare shoes"], "cold": ["warm jacket", "thermal layer", "cap and gloves"], "hot": ["sun hat", "sunscreen", "light cotton clothes", "ORS sachets"], "snow": ["snow boots", "gloves", "thermals", "sunglasses"]}.items():
        o += v if k in weather.lower() else []
    for k, v in {"swim": ["swimsuit", "towel", "slippers"], "trek": ["walking shoes", "first aid kit", "torch", "energy snacks"], "wedding": ["formal clothes", "dress shoes", "gift"], "work": ["laptop and charger", "notebook"], "study": ["books and notes", "stationery"], "photo": ["camera", "spare battery", "memory card"], "beach": ["swimsuit", "sunscreen", "slippers"]}.items():
        o += v if k in activities.lower() else []
    o += ["passport valid for 6 months more", "visa", "plug adapter", "copies of documents", "travel insurance"] if abroad else []
    return "\n".join("[ ] " + x for x in dict.fromkeys(o)) + (f"\nPlan to wash clothes once around day {min(n, 6)}." if n > 6 else "")


@cap("How to shift sleep before and after a flight across time zones.", "earlier", hours_ahead=5)
def jet_lag_plan(hours_ahead: float):
    h = hours_ahead
    if not -14 <= h <= 14:
        raise Bad("the difference is between -14 and 14 hours")
    if abs(h) < 3:
        return "under 3 hours: just follow the new clock from the first day"
    if h > 8:
        return f"{h:g} hours ahead is easier as {24 - h:g} hours behind: " + jet_lag_plan(h - 24)
    e = h > 0
    return f"about {math.ceil(abs(h) / (1 if e else 1.5))} days to adjust fully\nfor 3 days before: sleep and wake 1 hour {'earlier' if e else 'later'} each day\non the plane: set your watch to the new time and sleep only when it is night there\nafter landing: get daylight in the {'morning' if e else 'late afternoon'}, avoid it in the {'late evening' if e else 'early morning'}; no caffeine after 2 pm; naps under 30 minutes"


@cap("Air conditioner size for a room, in tons.", "ton", length=4, width=4, people=2, top_floor=True)
def ac_size(length: float, width: float, people: int = 2, top_floor: bool = False, sunny: bool = False):
    b = length * width * 10.764 * 25 * (1.15 if top_floor else 1) * (1.1 if sunny else 1) + max(0, people - 2) * 600
    t = next((x for x in (.8, 1, 1.5, 2, 2.5) if x * 12000 >= b), None)
    return f"about {b:,.0f} BTU an hour, so " + (f"a {t} ton unit" if t else "more than one unit")


@cap("Inverter and battery for a power cut: size and how long it lasts.", "Ah", watts=400, hours=4)
def inverter_size(watts: float, hours: float, battery_volts: float = 12):
    ah = watts * hours / (battery_volts * .8 * .8)
    return f"inverter: {math.ceil(watts / .7 / 100) * 100} VA or more\nbattery: about {ah:.0f} Ah at {num(battery_volts)} V, so {math.ceil(ah / 150)} of 150 Ah\nAllows for 80% use of the battery and 80% efficiency."


@cap("Time to fill or empty a water tank, and what it holds.", "minutes", length=2, width=1, height=1, litres_per_minute=20)
def tank_fill_time(length: float, width: float, height: float, litres_per_minute: float):
    v = length * width * height * 1000
    return f"{num(round(v))} litres, {R(v / litres_per_minute)} minutes"


@cap("What a clothes label symbol or word means.", "30", symbol="tub 30")
def laundry_symbol(symbol: str):
    T = {"tub 30": "wash at up to 30°C", "tub 40": "wash at up to 40°C", "tub line": "gentle wash", "hand": "wash by hand only", "tub cross": "do not wash", "triangle": "bleach is fine", "triangle cross": "do not bleach", "square circle": "may be tumble dried", "square circle cross": "do not tumble dry", "one dot": "low heat (iron up to 110°C)", "two dots": "medium heat (iron up to 150°C)", "three dots": "high heat (iron up to 200°C)", "circle": "dry clean", "circle cross": "do not dry clean", "iron cross": "do not iron", "square line": "dry flat"}
    s = symbol.lower().strip()
    return T.get(s) or "\n".join(f"{k}: {v}" for k, v in T.items() if set(s.split()) & set(k.split())) or "\n".join(f"{k}: {v}" for k, v in T.items())


@cap("How to take out a stain.", "cold", stain="blood")
def stain_removal(stain: str):
    T = {"blood": "rinse in cold water (never hot), then soap or 3% hydrogen peroxide on white cloth", "ink": "dab with rubbing alcohol from the back on to tissue, then wash", "tea or coffee": "rinse, then white vinegar and water, then wash", "oil or curry": "washing-up liquid and warm water; for turmeric, dry it in strong sun after washing", "chewing gum": "freeze it with ice and scrape it off", "grass": "white vinegar or alcohol, then wash with enzyme powder", "sweat": "baking soda paste for 30 minutes, then wash", "mud": "let it dry, brush it off, then wash", "nail polish": "acetone, but not on acetate or silk", "paint": "water paint: rinse while wet; oil paint: turpentine", "chocolate": "scrape, cold water, then washing-up liquid", "rust": "lemon juice and salt in the sun"}
    s = stain.lower()
    k = next((x for x in T if s in x or any(w in s for w in x.split(" or "))), None)
    return f"{k}: {T[k]}\nTry it on a hidden spot first, and do not iron until it is gone." if k else "I know: " + ", ".join(T)


@cap("Emergency and help numbers in India.", "1098", need="child")
def india_helplines(need: str = ""):
    T = {"all emergencies": "112", "police": "100", "fire": "101", "ambulance": "102 or 108", "child in trouble (Childline)": "1098", "women in trouble": "181 or 1091", "cyber crime and money fraud": "1930", "mental health (Tele-MANAS)": "14416", "road accident on a highway": "1033", "railway": "139", "gas leak (LPG)": "1906", "disaster": "1078", "senior citizens": "14567", "consumer complaints": "1915"}
    r = {k: v for k, v in T.items() if need.lower() in k.lower()} or T
    return "\n".join(f"{v}: {k}" for k, v in r.items())


@cap("What a blood pressure reading means.", "raised", top=134, bottom=84)
def blood_pressure(top: int, bottom: int):
    if not (50 < top < 300 and 20 < bottom < 200 and bottom < top):
        raise Bad("give the top number first, such as 120 and 80")
    if top >= 180 or bottom >= 120:
        return "very high. Rest five minutes and measure again; if it is still this high, or there is chest pain, breathlessness or weakness, go to hospital now."
    k = "high (stage 2)" if top >= 140 or bottom >= 90 else "raised (stage 1)" if top >= 130 or bottom >= 80 else "slightly raised" if top >= 120 else "low" if top < 90 or bottom < 60 else "normal"
    return f"{k}, by the adult ranges. One reading means little: take it sitting, on different days. Children and teenagers have other ranges, so ask a doctor."


@cap("Plan to go from walking to running 5 km in some weeks.", "week 1", weeks=8)
def running_plan(weeks: int = 8):
    n = max(4, min(weeks, 16))
    o = []
    for w in range(1, n + 1):
        f = (w - 1) / (n - 1)
        r, k = 1 + 29 * f ** 1.6, max(1, round(8 - 7 * f))
        o.append(f"week {w}: 3 days, {k} x run {R(r / 1 if k == 1 else max(1, r), 0)} min" + (f", walk {max(1, round(2 - f))} min between" if k > 1 else " without stopping"))
    return "5 minutes of brisk walking before and after each. A rest day between runs.\n" + "\n".join(o) + "\nPain that changes how you run means stop and rest."


@cap("Home workout without equipment for the minutes you have.", "rest", minutes=15, level="easy")
def home_workout(minutes: int = 15, level: str = "medium"):
    w, r = {"easy": (30, 30), "medium": (40, 20), "hard": (45, 15)}.get(level) or (40, 20)
    E = ["squats", "push-ups (on knees if needed)", "plank", "lunges", "glute bridge", "mountain climbers", "superman hold", "side plank", "jumping jacks", "wall sit"]
    n = max(1, min(minutes, 60) - 4)
    return f"warm up 2 min: march, arm circles\n" + "\n".join(f"{i + 1}. {E[i % len(E)]}: {w} s, rest {r} s" for i in range(n)) + "\ncool down 2 min: stretch legs, chest and back"


@cap("Shoe size between India/UK, US and EU, or from foot length.", "EU 42", size_=8, system="uk")
def shoe_size(size_: float, system: str = "uk", women: bool = False):
    s = system.lower()
    uk = {"uk": size_, "india": size_, "us": size_ - (2 if women else 1), "eu": size_ - 34, "cm": (size_ + 1.5) / .8467 - 25}.get(s)
    if uk is None:
        raise Bad("system is uk, india, us, eu or cm (foot length)")
    uk = round(uk * 2) / 2
    return f"UK/India {uk:g}, US {uk + (2 if women else 1):g}, EU {uk + 34:g}, foot about {(uk + 25) * .8467 - 1.5:.1f} cm\nMakers differ by half a size."


@cap("Plug type and voltage in a country, and whether Indian plugs and chargers work.", "230", country="UK")
def plug_type(country: str):
    T = {"india": ("C, D, M", 230), "uk": ("G", 230), "united kingdom": ("G", 230), "usa": ("A, B", 120), "united states": ("A, B", 120), "canada": ("A, B", 120), "japan": ("A, B", 100), "germany": ("C, F", 230), "france": ("C, E", 230), "italy": ("C, F, L", 230), "spain": ("C, F", 230), "australia": ("I", 230), "china": ("A, C, I", 220), "singapore": ("G", 230), "uae": ("G", 230), "thailand": ("A, B, C, O", 230), "nepal": ("C, D, M", 230), "sri lanka": ("D, G", 230), "switzerland": ("C, J", 230), "south korea": ("C, F", 220), "malaysia": ("G", 240), "south africa": ("C, D, M, N", 230), "brazil": ("C, N", 127)}
    k = country.lower().strip()
    if k not in T:
        return "I know: " + ", ".join(x.title() for x in T)
    p, v = T[k]
    same = "C" in p or "D" in p
    return f"{country.upper() if len(k) < 4 else country.title()}: type {p}, {v} V\nIndian plugs: {'a two-pin plug usually fits' if same else 'need an adapter'}. Phone and laptop chargers work anywhere (they say 100-240 V)." + (" Heaters and hair dryers from India will not work properly." if v < 200 else "")


@cap("How to look after a house plant: light, water and common trouble.", "water", plant="tulsi")
def plant_care(plant: str):
    T = {"tulsi": "6 hours of sun; water when the top is dry; pinch off flowers so it stays bushy", "money plant": "bright shade; water once a week; yellow leaves mean too much water", "snake plant": "any light; water every 2 to 3 weeks; rots if kept wet", "aloe vera": "sun; water every 2 weeks; soft brown leaves mean too much water", "rose": "6 hours of sun; water the soil, not the leaves; cut above a leaf after flowering", "mint": "part shade; keep moist; keep it in its own pot, it spreads", "jade": "sun; water when fully dry; wrinkled leaves mean thirsty", "peace lily": "shade; droops when thirsty; brown tips from hard water; harmful to cats and dogs", "tomato": "8 hours of sun; water daily in summer; tie to a stick", "curry leaf": "full sun; water when dry; buttermilk or iron for yellow leaves", "orchid": "bright shade; soak once a week and drain", "bamboo": "lucky bamboo: shade; change its water weekly"}
    k = next((x for x in T if x in plant.lower() or plant.lower() in x), None)
    return f"{k}: {T[k]}".replace("water", "water", 1) if k else "I know: " + ", ".join(T)


@cap("Screen-break and eye-rest times for a long session.", "20", hours=3, start="16:00")
def break_plan(hours: float, start: str = "09:00"):
    m = re.fullmatch(r"(\d{1,2}):(\d\d)", start)
    if not m or not 0 < hours <= 16:
        raise Bad("give a start like 16:00 and up to 16 hours")
    s = int(m[1]) * 60 + int(m[2])
    f = lambda x: f"{x // 60 % 24:02d}:{x % 60:02d}"
    o = [f"{f(s + t)}: " + ("stand and walk 10 minutes, drink water" if t % 120 == 0 else "stand and stretch 5 minutes") for t in range(60, int(hours * 60), 60)]
    return "every 20 minutes look at something 6 metres away for 20 seconds\n" + "\n".join(o + [f"{f(s + int(hours * 60))}: stop"])


@cap("Cost of driving against train or bus for a group trip.", "each", km=300, people=4, km_per_litre=15, fuel_price=100, ticket=350, tolls=300)
def trip_cost_compare(km: float, people: int, km_per_litre: float, fuel_price: float, ticket: float, tolls: float = 0):
    c = km / km_per_litre * fuel_price + tolls
    n = max(1, people)
    return f"car {R(c)}, {R(c / n)} each\ntickets {R(ticket * n)}, {R(ticket)} each\n{'the car' if c < ticket * n else 'tickets'} cost less by {R(abs(c - ticket * n))}; the car wins from {math.ceil(c / ticket)} people"


@cap("What electricity a device uses in a month and a year, and its cost.", "a year", watts=75, hours_a_day=12, price_per_unit=7)
def device_running_cost(watts: float, hours_a_day: float, price_per_unit: float, how_many: int = 1):
    u = watts * hours_a_day * how_many / 1000
    return f"{R(u * 30)} units a month, {R(u * 30 * price_per_unit)}; {R(u * 365 * price_per_unit)} a year"
