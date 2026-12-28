"""Dates, times and schedules."""
import calendar as cal
import re
from datetime import date, datetime, timedelta

from .core import Bad, cap, group, items, num

group("dates and time")


def D(s="") -> date:
    s = str(s or "").strip().lower()
    t = date.today()
    if s in ("", "today", "now"):
        return t
    if s in ("tomorrow", "yesterday"):
        return t + timedelta(days=1 if s[0] == "t" else -1)
    m = re.fullmatch(r"in (\d+) (day|week|month|year)s?", s)
    if m:
        n = int(m[1])
        return t + timedelta(days=n * (1 if m[2] == "day" else 7)) if m[2] in ("day", "week") else addm(t, n * (12 if m[2] == "year" else 1))
    s = re.sub(r"(?<=\d)(st|nd|rd|th)\b", "", s).replace(",", " ")
    s = " ".join(s.split())
    for f in ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    for f in ("%d %b %Y", "%d %B %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(f"{s} {t.year}", f).date()
        except ValueError:
            pass
    from ..memory.when import day_of
    if d := day_of(s):
        return d
    d = [x.lower() for x in cal.day_name]
    w = s.replace("next ", "").replace("this ", "")
    for i, n in enumerate(d):
        if len(w) >= 3 and n.startswith(w):
            return t + timedelta(days=(i - t.weekday() - 1) % 7 + 1)
    raise Bad(f"I cannot read {s!r} as a date. Try 14 Feb 2027, 14/02/2027 or 2027-02-14")


def addm(d: date, n: int) -> date:
    y, m = divmod(d.year * 12 + d.month - 1 + n, 12)
    return date(y, m + 1, min(d.day, cal.monthrange(y, m + 1)[1]))


def T(s: str) -> int:
    m = re.fullmatch(r"\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*", str(s).lower().replace(".", ":"))
    if not m or int(m[1]) > 23 or int(m[2] or 0) > 59:
        raise Bad(f"I cannot read {s!r} as a time. Try 14:30 or 2:30pm")
    h = int(m[1])
    if m[3]:
        h = h % 12 + (12 if m[3] == "pm" else 0)
    return h * 60 + int(m[2] or 0)


hm = lambda m: f"{int(m) // 60 % 24:02d}:{int(m) % 60:02d}"
L = lambda d: f"{d:%A} {d.day} {d:%B %Y}"


@cap("What day of the week a date falls on.", "Friday", when="15 August 1947")
def day_of_week(when: str):
    return L(D(when))


@cap("Exact gap between two dates in years, months and days, and in total.", "1 year 1 month 1 day", start="2024-01-01", end="2025-02-02")
def date_gap(start: str, end: str = ""):
    a, b = sorted((D(start), D(end)))
    m = (b.year - a.year) * 12 + b.month - a.month
    if addm(a, m) > b:
        m -= 1
    d = (b - addm(a, m)).days
    y, m = divmod(m, 12)
    p = [f"{n} {u}{'s' if n != 1 else ''}" for n, u in ((y, "year"), (m, "month"), (d, "day")) if n]
    return f"{' '.join(p) or 'the same day'}\n{num((b - a).days)} days, {num(round((b - a).days / 7, 1))} weeks"


@cap("The date so many days, weeks, months or years before or after another.", "28 February 2025", when="2025-01-31", months=1)
def shift_date(when: str = "", days: int = 0, weeks: int = 0, months: int = 0, years: int = 0):
    return L(addm(D(when), months + 12 * years) + timedelta(days=days, weeks=weeks))


@cap("The date so many working days away, skipping weekends and any holidays listed.", "Monday 6 January 2025", when="2025-01-03", days=1)
def add_working_days(when: str, days: int, holidays: str = ""):
    d, h, s = D(when), {D(x) for x in items(holidays)} if holidays else set(), 1 if days >= 0 else -1
    n = abs(days)
    while n:
        d += timedelta(days=s)
        n -= d.weekday() < 5 and d not in h
    return L(d)


@cap("Whether a year is a leap year, and the ones around it.", "2028 is a leap year", year=2028)
def leap_year(year: int):
    n = lambda y, s: next(x for x in range(y + s, y + 9 * s, s) if cal.isleap(x))
    return f"{year} is {'' if cal.isleap(year) else 'not '}a leap year (nearest others {n(year, -1)} and {n(year, 1)})"


@cap("Easter, Good Friday and the days that move with it.", "20 April 2025", year=2025)
def easter_dates(year: int):
    a, b, c = year % 19, year // 100, year % 100
    h = (19 * a + b - b // 4 - (b - (b + 8) // 25 + 1) // 3 + 15) % 30
    l = (32 + 2 * (b % 4) + 2 * (c // 4) - h - c % 4) % 7
    m = (a + 11 * h + 22 * l) // 451
    e = date(year, (h + l - 7 * m + 114) // 31, (h + l - 7 * m + 114) % 31 + 1)
    return {"Easter Sunday": L(e), "Good Friday": L(e - timedelta(2)), "Ash Wednesday": L(e - timedelta(46)), "Pentecost": L(e + timedelta(49))}


@cap("The nth weekday of a month, such as the 2nd Sunday of May.", "11 May 2025", n=2, weekday="Sunday", month=5, year=2025)
def nth_weekday(n: int, weekday: str, month: int, year: int):
    w = next((i for i, x in enumerate(cal.day_name) if x.lower().startswith(weekday.lower()[:3])), None)
    if w is None:
        raise Bad("give a weekday name")
    d = [x for x in cal.Calendar().itermonthdates(year, month) if x.month == month and x.weekday() == w]
    try:
        return L(d[n - 1] if n > 0 else d[n])
    except IndexError:
        raise Bad(f"that month has only {len(d)} of them") from None


@cap("Every Friday the 13th in a year.", "June", year=2025)
def friday_the_13th(year: int):
    return [L(date(year, m, 13)) for m in range(1, 13) if date(year, m, 13).weekday() == 4]


@cap("Long weekends you could make in a year from the fixed Indian national holidays.", "take", year=2026)
def long_weekends(year: int):
    o = []
    for m, d, n in ((1, 26, "Republic Day"), (5, 1, "Labour Day"), (8, 15, "Independence Day"), (10, 2, "Gandhi Jayanti"), (12, 25, "Christmas")):
        x = date(year, m, d)
        w = x.weekday()
        o.append(f"{n} {x:%d %b}: " + {0: "Monday - three days, nothing to take", 1: "take the Monday for four days", 2: "midweek - take Monday and Tuesday (or Thursday and Friday) for five", 3: "take the Friday for four days", 4: "Friday - three days, nothing to take", 5: "falls on a Saturday", 6: "falls on a Sunday; take the Monday for three days"}[w])
    return o


@cap("Weekend dates left before a date.", "weekends", when="in 60 days")
def weekends_until(when: str):
    d, n = date.today(), 0
    e = D(when)
    while d < e:
        d += timedelta(1)
        n += d.weekday() == 5
    return f"{n} weekends before {L(e)} ({(e - date.today()).days} days)"


@cap("Your age and life in numbers: days lived, heartbeats, next big milestones.", "10,000th day", born="2000-01-01")
def life_in_numbers(born: str):
    b = D(born)
    n = (date.today() - b).days
    if n < 0:
        raise Bad("that date is in the future")
    m = next(k for k in range(1000, 60000, 1000) if k > n)
    t = b + timedelta(10000)
    return f"{num(n)} days, {num(n // 7)} weeks, about {num(round(n * 1440 * 75 / 1e6))} million heartbeats and {num(round(n * 8 / 24 / 365.25, 1))} years asleep\nday {num(m)} is {L(b + timedelta(m))}\n10,000th day: {L(t)}"


@cap("Star sign and Chinese zodiac for a birth date.", "Leo", born="2010-08-15")
def zodiac_signs(born: str):
    d = D(born)
    z = [(120, "Capricorn"), (219, "Aquarius"), (321, "Pisces"), (420, "Aries"), (521, "Taurus"), (621, "Gemini"), (723, "Cancer"), (823, "Leo"), (923, "Virgo"), (1023, "Libra"), (1122, "Scorpio"), (1222, "Sagittarius"), (1300, "Capricorn")]
    k = d.month * 100 + d.day
    a = "Monkey Rooster Dog Pig Rat Ox Tiger Rabbit Dragon Snake Horse Goat".split()[d.year % 12]
    return f"{next(n for l, n in z if k < l)}; {a}" + (" (or the one before, if it was before Chinese new year)" if d.month < 3 else "")


@cap("The school class and board-exam year for a birth date in India, starting Class 1 at six.", "Class 10 boards in", born="2010-08-15")
def school_year_for_age(born: str, class_one_age: int = 6):
    d = D(born)
    s = d.year + class_one_age + (1 if d.month > 6 else 0)
    n = date.today()
    c = (n.year if n.month >= 4 else n.year - 1) - s + 1
    return f"Class 10 boards in {s + 10}, Class 12 in {s + 12}" + (f"; now in Class {c}" if 1 <= c <= 12 else "")


@cap("The financial year and quarter a date falls in, Indian style.", "FY 2024-25, Q4", when="2025-02-01")
def financial_year(when: str = ""):
    d = D(when)
    y = d.year if d.month > 3 else d.year - 1
    return f"FY {y}-{str(y + 1)[2:]}, Q{(d.month - 4) % 12 // 3 + 1}; ends {L(date(y + 1, 3, 31))}"


@cap("Add up times or durations: '1:30, 0:45, 2:15'.", "4:30", durations="1:30, 0:45, 2:15")
def add_durations(durations: str):
    t = 0
    for x in items(durations):
        p = [int(v) for v in x.split(":")]
        t += p[0] * 3600 + p[1] * 60 + (p[2] if len(p) > 2 else 0) if len(p) > 1 else p[0] * 60
    return f"{t // 3600}:{t % 3600 // 60:02d}" + (f":{t % 60:02d}" if t % 60 else "") + f" ({num(round(t / 3600, 3))} hours)"


@cap("Time between two clock times, over midnight if needed.", "8 h 15 min", start="22:45", end="07:00")
def time_between(start: str, end: str):
    m = (T(end) - T(start)) % 1440
    return f"{m // 60} h {m % 60} min ({num(round(m / 60, 2))} hours)"


@cap("A clock time plus or minus some minutes.", "00:15", time="23:30", minutes=45)
def shift_time(time: str, minutes: int):
    m = T(time) + minutes
    return hm(m) + (" the next day" if m >= 1440 else " the day before" if m < 0 else "")


@cap("Convert between 12-hour and 24-hour time.", "14:30", time="2:30 pm")
def clock_format(time: str):
    m = T(time)
    return f"{hm(m)} = {(m // 60 - 1) % 12 + 1}:{m % 60:02d} {'am' if m < 720 else 'pm'}"


@cap("When to go to bed to wake between sleep cycles.", "22:16", wake="06:00", fall_asleep_minutes=14)
def bedtime_calculator(wake: str, fall_asleep_minutes: int = 14):
    w = T(wake)
    return "\n".join(f"{hm(w - 90 * c - fall_asleep_minutes)}  {c} cycles, {num(c * 1.5)} hours{' - best at 13 to 18' if c == 6 else ''}" for c in (6, 5, 4))


@cap("The angle between the hands of a clock.", 90.0, time="3:00")
def clock_angle(time: str):
    m = T(time)
    a = abs(30 * (m // 60 % 12) - 5.5 * (m % 60)) % 360
    return min(a, 360 - a)


@cap("Free gaps in a day, given what is already booked.", "09:00 to 10:00", busy="10:00-11:00, 13:00-14:30", start="09:00", end="17:00")
def find_free_slots(busy: str, start: str = "09:00", end: str = "17:00", minimum_minutes: int = 30):
    b = sorted((T(x.split("-")[0]), T(x.split("-")[1])) for x in items(busy))
    c, o = T(start), []
    for s, e in b + [(T(end), T(end))]:
        if s - c >= minimum_minutes:
            o.append(f"{hm(c)} to {hm(s)} ({s - c} min)")
        c = max(c, e)
    return o or "nothing free that long"


@cap("Which bookings overlap.", "10:00-11:00 clashes with 10:30-11:30", bookings="10:00-11:00, 10:30-11:30, 14:00-15:00")
def find_clashes(bookings: str):
    b = sorted((T(x.split("-")[0]), T(x.split("-")[1]), x) for x in items(bookings))
    return [f"{p[2]} clashes with {q[2]}" for i, p in enumerate(b) for q in b[i + 1:] if q[0] < p[1]] or "no clashes"


@cap("Fit tasks into a day one after another with breaks: 'maths 60, physics 45'.", "17:10  physics", tasks="maths 60, physics 45", start="16:00", break_minutes=10)
def plan_my_day(tasks: str, start: str = "", break_minutes: int = 10):
    c = T(start) if start else datetime.now().hour * 60 + datetime.now().minute
    o = []
    for x in items(tasks):
        m = re.match(r"(.+?)\s+(\d+)\s*(h|m)?", x)
        n, k = (m[1], int(m[2]) * (60 if m[3] == "h" else 1)) if m else (x, 30)
        o.append(f"{hm(c)}  {n} ({k} min)")
        c += k + break_minutes
    return "\n".join(o) + f"\n{hm(c - break_minutes)}  done"


@cap("A pomodoro timetable: study and break blocks with clock times.", "long break", start="16:00", blocks=4)
def pomodoro_plan(start: str = "", blocks: int = 4, work: int = 25, short_break: int = 5, long_break: int = 15):
    c = T(start) if start else datetime.now().hour * 60 + datetime.now().minute
    o = []
    for i in range(1, min(blocks, 24) + 1):
        o.append(f"{hm(c)}  work {i}")
        c += work
        l = i % 4 == 0
        o.append(f"{hm(c)}  {'long break' if l else 'break'}")
        c += long_break if l else short_break
    return "\n".join(o) + f"\n{num(blocks * work / 60)} hours of work, done at {hm(c)}"


@cap("Dates for spaced revision after learning something.", "+1 day", when="2025-01-01")
def spaced_revision_dates(when: str = "", exam: str = ""):
    d = D(when)
    e = D(exam) if exam else None
    return [f"+{n} day{'s' if n > 1 else ''}: {L(d + timedelta(n))}" for n in (1, 3, 7, 14, 30, 60, 120) if not e or d + timedelta(n) < e]


@cap("Work back from a deadline: when each stage has to start. 'research 3, write 5, check 2' in days.", "start by", stages="research 3, write 5, check 2", deadline="2030-01-20")
def backwards_plan(stages: str, deadline: str):
    d, o = D(deadline), []
    for x in reversed(items(stages)):
        m = re.match(r"(.+?)\s+(\d+)", x)
        if not m:
            raise Bad("write each stage as: name days")
        d -= timedelta(int(m[2]))
        o.append(f"{L(d)}  {m[1]} ({m[2]} days)")
    late = (date.today() - d).days
    return "start by\n" + "\n".join(reversed(o)) + (f"\nthat is {late} days ago: something has to be cut" if late > 0 else "")


@cap("Explain a cron schedule in words, with the next few times it runs.", "every 15 minutes", expression="*/15 * * * *")
def explain_cron(expression: str):
    f = expression.split()
    if len(f) != 5:
        raise Bad("a cron line has five parts: minute hour day month weekday")
    rg = [(0, 59), (0, 23), (1, 31), (1, 12), (0, 7)]
    nm = [{}, {}, {}, {m.lower(): i for i, m in enumerate(cal.month_abbr) if m}, {d: i for i, d in enumerate("sun mon tue wed thu fri sat".split())}]

    def ex(s, r, n):
        o = set()
        for p in s.lower().split(","):
            b, _, st = p.partition("/")
            for k, v in n.items():
                b = b.replace(k, str(v))
            if b == "*":
                a, z = r
            elif "-" in b:
                a, z = map(int, b.split("-"))
            else:
                a = int(b)
                z = r[1] if st else a
            if not r[0] <= a <= z <= r[1]:
                raise Bad(f"{p!r} is out of range")
            o |= set(range(a, z + 1, int(st or 1)))
        return o
    mi, h, d, m, w = (ex(a, b, c) for a, b, c in zip(f, rg, nm))
    w = {x % 7 for x in w}
    say = "every minute" if f[0] == "*" else f"every {f[0][2:]} minutes" if f[0].startswith("*/") else f"at minute {f[0]}"
    say = f"at {int(f[1]):02d}:{int(f[0]):02d}" if f[0].isdigit() and f[1].isdigit() else say + ("" if f[1] == "*" else f" every {f[1][2:]} hours" if f[1].startswith("*/") else f" during hours {f[1]}")
    say += ("" if f[2] == "*" else f" on day {f[2]} of the month") + ("" if f[3] == "*" else f" in month {f[3]}") + ("" if f[4] == "*" else " on " + ", ".join(["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"][x] for x in sorted(w)))
    t, o = datetime.now().replace(second=0, microsecond=0), []
    for _ in range(1500):
        t0 = t.date()
        dow = (t.weekday() + 1) % 7
        dm = (t.day in d and dow in w) if "*" in (f[2], f[4]) else (t.day in d or dow in w)
        if t.month in m and dm:
            while t.date() == t0 and len(o) < 4:
                t += timedelta(minutes=1)
                if t.date() == t0 and t.minute in mi and t.hour in h:
                    o.append(f"{t:%a %d %b %H:%M}")
        if len(o) >= 4:
            break
        t = datetime(t0.year, t0.month, t0.day) + timedelta(days=1) - timedelta(minutes=1)
    return say + "\nnext: " + ("; ".join(o) or "never")


@cap("Cron line for a schedule in words: 'every day at 08:00', 'weekdays at 18:30', 'every 10 minutes'.", "30 18 * * 1-5", schedule="weekdays at 18:30")
def make_cron(schedule: str):
    s = schedule.lower()
    m = re.search(r"every (\d+) (minute|hour)", s)
    if m:
        return f"*/{m[1]} * * * *" if m[2] == "minute" else f"0 */{m[1]} * * *"
    if re.search(r"every minute", s):
        return "* * * * *"
    if re.search(r"every hour|hourly", s):
        at = re.search(r"(\d{1,2}) (?:minutes? )?past", s)
        return f"{at[1] if at else 0} * * * *"
    t = re.search(r"\d{1,2}(?::\d{2})?\s*(?:am|pm)?(?=\s*$)|\d{1,2}:\d{2}\s*(?:am|pm)?", s)
    k = T(t[0]) if t else 0
    ds = [str(i) for i, d in enumerate("sun mon tue wed thu fri sat".split()) if re.search(rf"\b{d}(?:s|day|sday|nesday|rsday|urday)?s?\b", s)]
    dm = re.search(r"(?:on the )(\d+)", s)
    if not (t or ds or dm or re.search(r"day|week|month|midnight|noon", s)):
        raise Bad("say when, such as 'weekdays at 18:30', 'every 10 minutes' or 'monthly on the 5th at 9 am'")
    if not t and "noon" in s:
        k = 720
    w = "1-5" if "weekday" in s else "0,6" if "weekend" in s else ",".join(ds) or "*"
    return f"{k % 60} {k // 60} {dm[1] if dm else 1 if 'month' in s else '*'} * {w}"


@cap("Describe an ISO 8601 duration such as P3DT4H, or build one.", "3 days, 4 hours", duration="P3DT4H")
def iso_duration(duration: str):
    m = re.fullmatch(r"P(?:(\d+)Y)?(?:(\d+)M)?(?:(\d+)W)?(?:(\d+)D)?(?:T(?:(\d+)H)?(?:(\d+)M)?(?:([\d.]+)S)?)?", duration.upper())
    if not m or not any(m.groups()):
        raise Bad("that is not an ISO duration")
    return ", ".join(f"{v} {u}{'s' if v != '1' else ''}" for v, u in zip(m.groups(), ("year", "month", "week", "day", "hour", "minute", "second")) if v)


@cap("How long ago or how far off a moment is, in plain words.", "ago", when="2020-01-01")
def relative_time(when: str):
    n = (D(when) - date.today()).days
    a = abs(n)
    s = "today" if not n else f"{a} day{'s' * (a > 1)}" if a < 14 else f"{round(a / 7)} weeks" if a < 60 else f"{round(a / 30.44)} months" if a < 730 else f"{num(round(a / 365.25, 1))} years"
    return s if not n else f"{s} ago" if n < 0 else f"in {s}"


@cap("Read a date in any common style and give it in every other.", "2025-02-14", when="14th Feb 2025")
def date_formats(when: str):
    d = D(when)
    return {"ISO": d.isoformat(), "Indian": f"{d:%d/%m/%Y}", "American": f"{d:%m/%d/%Y}", "long": L(d), "day of year": d.timetuple().tm_yday, "ISO week": f"{d.isocalendar()[0]}-W{d.isocalendar()[1]:02d}", "unix": int(datetime(d.year, d.month, d.day).timestamp())}


@cap("How much of the day, week, month and year has gone.", "year")
def time_progress():
    n = datetime.now()
    y = date(n.year, 1, 1)
    f = {"day": (n.hour * 60 + n.minute) / 1440, "week": (n.weekday() + n.hour / 24) / 7, "month": (n.day - 1 + n.hour / 24) / cal.monthrange(n.year, n.month)[1], "year": (n.date() - y).days / (366 if cal.isleap(n.year) else 365)}
    return "\n".join(f"{k:<6}[{'#' * int(v * 20):<20}] {v:.0%}" for k, v in f.items())
