"""Live information from free public services that need no key.

Only what is being looked up is sent, with a plain program name and nothing
about the owner. A service that is down or refuses says so."""
import re
from urllib.parse import quote

from .core import Bad, cap, group, num

group("live information")
HAVE = lambda g: len(str(g)) > 15


def get(url, *, text=False, timeout=20, **params):
    import httpx

    from ..desktop.net import request
    try:
        r = request("GET", url, params=params or None, timeout=timeout, follow_redirects=True,
                      headers={"User-Agent": "Jan-desktop-assistant/1.0", "Accept": "*/*" if text else "application/json"})
    except httpx.HTTPError as e:
        raise Bad(f"{url.split('/')[2]} could not be reached ({type(e).__name__})") from None
    if r.status_code == 404:
        raise Bad("nothing found")
    if r.status_code in (403, 429):
        raise Bad(f"{url.split('/')[2]} is refusing requests just now ({r.status_code}); try later")
    if r.status_code >= 400:
        raise Bad(f"{url.split('/')[2]} answered with error {r.status_code}")
    if text:
        return r.text
    try:
        return r.json()
    except ValueError:
        raise Bad(f"{url.split('/')[2]} sent something unreadable") from None


def some(rows, empty="nothing found"):
    rows = [r for r in rows if r]
    if not rows:
        raise Bad(empty)
    return "\n".join(rows)


def cut(s, n=160):
    s = re.sub(r"<[^>]+>", " ", str(s or ""))
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"


def lim(n, top=25) -> int:
    return max(1, min(int(n), top))


# Where the biggest place of that name is not the one people mean.
MEANT = {"manali": "Himachal Pradesh", "aurangabad": "Maharashtra", "bilaspur": "Chhattisgarh", "hamirpur": "Himachal Pradesh", "pratapgarh": "Uttar Pradesh", "udaipur": "Rajasthan",
         "cambridge": "England", "birmingham": "England"}
# A state or region stands for its main town; Hindi names the service does not know.
STANDS = {"goa": "Panaji", "kashmir": "Srinagar", "ladakh": "Leh", "sikkim": "Gangtok", "himachal": "Shimla", "himachal pradesh": "Shimla", "uttarakhand": "Dehradun", "kerala": "Kochi", "rajasthan": "Jaipur",
          "punjab": "Ludhiana", "gujarat": "Ahmedabad", "bihar": "Patna", "assam": "Guwahati", "meghalaya": "Shillong", "andaman": "Port Blair", "गोवा": "Panaji",
          **dict(zip("मुंबई पुणे कोलकाता चेन्नई बेंगलुरु बैंगलोर हैदराबाद जयपुर लखनऊ पटना भोपाल इंदौर नागपुर अहमदाबाद सूरत शिमला मनाली श्रीनगर वाराणसी आगरा कानपुर रांची देहरादून चंडीगढ़ अमृतसर दिल्ली नोएडा गुड़गांव".split(),
                     "Mumbai Pune Kolkata Chennai Bengaluru Bengaluru Hyderabad Jaipur Lucknow Patna Bhopal Indore Nagpur Ahmedabad Surat Shimla Manali Srinagar Varanasi Agra Kanpur Ranchi Dehradun Chandigarh Amritsar Delhi Noida Gurugram".split()))}


def place(name):
    """A place by name; 'Manali, Himachal Pradesh' or 'Paris, Texas' picks among places of the same name."""
    first, *more = [x.strip() for x in re.split(r"[,]", str(name)) if x.strip()] or [""]
    first = STANDS.get(first.lower(), first)
    script = "hi" if re.search(r"[\u0900-\u097f]", first) else "en"
    r = get("https://geocoding-api.open-meteo.com/v1/search", name=first, count=10, language=script).get("results") or []
    if script == "hi" and r:            # found by its Hindi name; the rest is said in English
        r = [get("https://geocoding-api.open-meteo.com/v1/get", id=r[0]["id"], language="en")]
    if not r:
        raise Bad(f"I cannot find a place called {name!r}")
    where = more or ([MEANT[first.lower()]] if first.lower() in MEANT else [])
    fits = lambda p: all(any(w.lower() in str(p.get(k, "")).lower() or w.lower() == str(p.get("country_code", "")).lower() for k in ("admin1", "admin2", "country")) for w in where)
    got = next((p for p in r if fits(p)), None)
    if got is None and more:
        raise Bad(f"I know {first}, but not in {', '.join(more)}; I know it in " + "; ".join(dict.fromkeys(f"{p.get('admin1', '?')}, {p.get('country', '?')}" for p in r[:5])))
    return got or r[0]


# -- weather, sky and earth
@cap("Hour by hour weather for the rest of today and tonight.", HAVE, place_name="Lucknow")
def weather_hourly(place_name: str, hours: int = 12):
    p = place(place_name)
    d = get("https://api.open-meteo.com/v1/forecast", latitude=p["latitude"], longitude=p["longitude"], timezone="auto",
            hourly="temperature_2m,precipitation_probability,wind_speed_10m", forecast_hours=lim(hours, 48))["hourly"]
    return f"{p['name']}, {p.get('country', '')}\n" + "\n".join(
        f"{t[11:]}  {a:.0f} C  rain {b or 0}%  wind {w:.0f} km/h" for t, a, b, w in
        zip(d["time"], d["temperature_2m"], d["precipitation_probability"], d["wind_speed_10m"]))


@cap("Best hours today to go outside: dry, not too hot, little wind.", HAVE, place_name="Lucknow")
def best_time_outside(place_name: str):
    p = place(place_name)
    d = get("https://api.open-meteo.com/v1/forecast", latitude=p["latitude"], longitude=p["longitude"], timezone="auto",
            hourly="apparent_temperature,precipitation_probability,uv_index,wind_speed_10m", forecast_hours=18)["hourly"]
    r = sorted((abs(a - 22) + (b or 0) / 4 + (u or 0) * 1.5 + w / 10, t[11:], a, b or 0) for t, a, b, u, w in
               zip(d["time"], d["apparent_temperature"], d["precipitation_probability"], d["uv_index"], d["wind_speed_10m"]))
    return "\n".join(f"{t}: feels like {a:.0f} C, rain {b}%" for _s, t, a, b in r[:4])


@cap("UV index today and whether to protect skin.", HAVE, place_name="Lucknow")
def uv_today(place_name: str):
    p = place(place_name)
    u = get("https://api.open-meteo.com/v1/forecast", latitude=p["latitude"], longitude=p["longitude"], timezone="auto",
            daily="uv_index_max", forecast_days=1)["daily"]["uv_index_max"][0]
    return f"highest UV index {u:.0f}: " + ("low, no protection needed" if u < 3 else "moderate, sunscreen and a hat at midday"
                                            if u < 6 else "high, cover up and avoid midday" if u < 8 else "very high, stay in shade at midday")


@cap("Weather for a place on one day: a past date, tomorrow, Friday, or up to two weeks ahead.", HAVE, place_name="Lucknow", date="2024-06-01")
def weather_on_date(place_name: str, date: str):
    import datetime
    from ..memory.when import day_of
    day = day_of(date)
    if not day:
        raise Bad(f"{date!r} is not a day I can read; try 2026-06-01, tomorrow or friday")
    ahead = (day - datetime.date.today()).days
    if ahead > 15:
        raise Bad("nobody can forecast that far; 15 days ahead is the most")
    p, date = place(place_name), day.isoformat()
    d = get("https://api.open-meteo.com/v1/forecast" if ahead > -80 else "https://archive-api.open-meteo.com/v1/archive", latitude=p["latitude"], longitude=p["longitude"],
            timezone="auto", start_date=date, end_date=date, daily="temperature_2m_max,temperature_2m_min,precipitation_sum")["daily"]
    if d["temperature_2m_max"][0] is None:
        raise Bad("there is no record for that date yet")
    return f"{p['name']} on {day:%a} {day.day} {day:%b %Y}{' (forecast)' if ahead >= 0 else ''}: {d['temperature_2m_min'][0]} to {d['temperature_2m_max'][0]} C, rain {d['precipitation_sum'][0]} mm"


@cap("Compare the weather in several places now, separated by commas.", HAVE, places="Lucknow, Delhi")
def compare_weather(places: str):
    out = []
    for n in places.split(",")[:8]:
        p = place(n.strip())
        c = get("https://api.open-meteo.com/v1/forecast", latitude=p["latitude"], longitude=p["longitude"],
                current="temperature_2m,relative_humidity_2m,wind_speed_10m")["current"]
        out.append(f"{p['name']}: {c['temperature_2m']:.0f} C, humidity {c['relative_humidity_2m']}%, wind {c['wind_speed_10m']:.0f} km/h")
    return "\n".join(out)


@cap("Waves and sea conditions at a coastal place.", HAVE, place_name="Goa")
def sea_conditions(place_name: str):
    p = place(place_name)
    c = get("https://marine-api.open-meteo.com/v1/marine", latitude=p["latitude"], longitude=p["longitude"],
            current="wave_height,wave_period")["current"]
    if c.get("wave_height") is None:
        raise Bad(f"{p['name']} is not on the sea")
    return f"{p['name']}: waves {c['wave_height']} m, every {c['wave_period']} s"


@cap("Latitude, longitude, height and time zone of a place.", "Asia/Kolkata", place_name="Lucknow")
def place_details(place_name: str):
    p = place(place_name)
    return (f"{p['name']}, {p.get('admin1', '')}, {p.get('country', '')}\n{p['latitude']}, {p['longitude']}\n"
            f"height {p.get('elevation', '?')} m, {p.get('timezone', '')}" + (f"\npopulation {p['population']:,}" if p.get("population") else ""))


@cap("Height above sea level at a latitude and longitude.", HAVE, latitude=27.988, longitude=86.925)
def elevation_at(latitude: float, longitude: float):
    return f"{get('https://api.open-meteo.com/v1/elevation', latitude=latitude, longitude=longitude)['elevation'][0]:.0f} m above sea level"


@cap("Recent strong earthquakes in the world.", HAVE, at_least=4.5)
def recent_earthquakes(at_least: float = 4.5, how_many: int = 8):
    import time
    f = get("https://earthquake.usgs.gov/fdsnws/event/1/query", format="geojson", minmagnitude=max(at_least, 2.5), orderby="time", limit=lim(how_many))
    return some([f"M{q['properties']['mag']:.1f} {q['properties']['place']}, {time.strftime('%d %b %H:%M', time.localtime(q['properties']['time'] / 1000))}"
                 for q in f["features"]])


@cap("Earthquakes near a place in the last month.", lambda g: True, place_name="Tokyo", within_km=300)
def earthquakes_near(place_name: str, within_km: float = 300):
    import datetime
    p = place(place_name)
    f = get("https://earthquake.usgs.gov/fdsnws/event/1/query", format="geojson", latitude=p["latitude"], longitude=p["longitude"],
            maxradiuskm=max(1, min(within_km, 2000)), minmagnitude=3, limit=10, orderby="time",
            starttime=(datetime.date.today() - datetime.timedelta(30)).isoformat())["features"]
    return "\n".join(f"M{q['properties']['mag']:.1f} {q['properties']['place']}" for q in f) or "none over magnitude 3 in the last month"


@cap("Where the space station is right now.", HAVE)
def space_station_now():
    d = get("https://api.wheretheiss.at/v1/satellites/25544")
    return f"over {d['latitude']:.1f}, {d['longitude']:.1f}, {d['altitude']:.0f} km up, moving {d['velocity']:,.0f} km/h"


@cap("Next rocket launches.", HAVE)
def next_launches(how_many: int = 5):
    d = get("https://ll.thespacedevs.com/2.2.0/launch/upcoming/", limit=lim(how_many, 10), mode="list")
    return some([f"{r['net'][:16].replace('T', ' ')} UTC  {r['name']}" for r in d["results"]])


@cap("Latest space news.", HAVE)
def space_news(how_many: int = 6):
    return some([f"{a['title']} ({a['news_site']})\n  {a['url']}" for a in
                 get("https://api.spaceflightnewsapi.net/v4/articles/", limit=lim(how_many))["results"]])


# -- money
@cap("Convert money at today's rate.", HAVE, amount=100, from_currency="USD", to_currency="INR")
def currency_now(amount: float, from_currency: str, to_currency: str):
    a, b = from_currency.upper().strip(), to_currency.upper().strip()
    d = get(f"https://open.er-api.com/v6/latest/{quote(a)}")
    if b not in d.get("rates", {}):
        raise Bad(f"I do not know the currency {b}")
    return f"{num(amount)} {a} = {amount * d['rates'][b]:,.2f} {b} (rate {d['rates'][b]}, {d['time_last_update_utc'][:16]})"


@cap("How an exchange rate moved over the last days.", HAVE, from_currency="USD", to_currency="INR", days=30)
def currency_history(from_currency: str, to_currency: str, days: int = 30):
    import datetime
    s = datetime.date.today() - datetime.timedelta(max(2, min(days, 365)))
    a, b = from_currency.upper(), to_currency.upper()
    r = get(f"https://api.frankfurter.dev/v1/{s}..", base=a, symbols=b).get("rates") or {}
    v = [(d, x[b]) for d, x in sorted(r.items()) if b in x]
    if not v:
        raise Bad("there is no history for that pair")
    lo, hi = min(v, key=lambda t: t[1]), max(v, key=lambda t: t[1])
    return (f"{a} to {b}: {v[0][1]} on {v[0][0]}, now {v[-1][1]} ({100 * (v[-1][1] / v[0][1] - 1):+.2f}%)\n"
            f"lowest {lo[1]} on {lo[0]}, highest {hi[1]} on {hi[0]}")


@cap("Price of a cryptocurrency, by its full name such as bitcoin. Not advice.", HAVE, coin="bitcoin", currency="inr")
def crypto_price(coin: str, currency: str = "inr"):
    c, k = coin.lower().strip().replace(" ", "-"), currency.lower()
    d = get("https://api.coingecko.com/api/v3/simple/price", ids=c, vs_currencies=k, include_24hr_change="true").get(c)
    if not d:
        raise Bad(f"no coin called {coin!r}")
    return f"{c}: {d[k]:,} {k.upper()} ({d.get(k + '_24h_change') or 0:+.1f}% in a day)"


# -- countries and calendars
_countries: list = []


def _country(name):
    """(three-letter code, two-letter code) for a country's name or code."""
    n = {"usa": "united states", "america": "united states", "uk": "united kingdom", "england": "united kingdom", "russia": "russian federation", "south korea": "korea, rep.",
         "uae": "united arab emirates", "egypt": "egypt, arab rep.", "iran": "iran, islamic rep.", "turkey": "turkiye", "vietnam": "viet nam"}.get(name.strip().lower(), name.strip().lower())
    if not _countries:                  # the list hardly ever changes: asked for once
        _countries.extend(r for r in get("https://api.worldbank.org/v2/country", format="json", per_page=400)[1] if r["region"]["id"] != "NA")
    rows = _countries
    r = next((r for r in rows if n in (r["name"].lower(), r["id"].lower(), r["iso2Code"].lower())), None) or next((r for r in rows if len(n) > 3 and r["name"].lower().startswith(n)), None)
    if not r:
        raise Bad(f"I do not know a country called {name!r}")
    return r["id"], r["iso2Code"]


@cap("Public holidays of a country (its name, or a code such as US, GB, DE).", HAVE, country_code="GB")
def public_holidays(country_code: str, year: int = 0):
    import datetime
    y = year or datetime.date.today().year
    c = country_code.strip().upper()
    if len(c) != 2:
        c = _country(country_code)[1]
    if c == "IN":           # the service has no Indian list
        return "\n".join(f"{y}-{k}  {n}" for k, n in (("01-26", "Republic Day"), ("08-15", "Independence Day"), ("10-02", "Gandhi Jayanti"), ("12-25", "Christmas"))) \
            + "\nHoli, Eid, Diwali and other festivals move each year and differ by state; search the web for this year's list."
    country_code = c
    d = get(f"https://date.nager.at/api/v3/PublicHolidays/{y}/{quote(country_code.upper())}")
    return some([f"{h['date']}  {h['localName']}" + (f" ({h['name']})" if h["name"] != h["localName"] else "") for h in d])


@cap("A figure for a country from the World Bank: population, gdp, gdp_per_person, life_expectancy, area, internet_users, literacy, co2, unemployment, inflation. The country by name or code.",
     HAVE, country="IND", figure="population")
def country_figure(country: str, figure: str):
    code = {"population": "SP.POP.TOTL", "gdp": "NY.GDP.MKTP.CD", "gdp_per_person": "NY.GDP.PCAP.CD", "life_expectancy": "SP.DYN.LE00.IN",
            "internet_users": "IT.NET.USER.ZS", "literacy": "SE.ADT.LITR.ZS", "co2": "EN.GHG.CO2.PC.CE.AR5", "unemployment": "SL.UEM.TOTL.ZS",
            "inflation": "FP.CPI.TOTL.ZG", "area": "AG.SRF.TOTL.K2", "gdp_per_capita": "NY.GDP.PCAP.CD", "people": "SP.POP.TOTL"}.get(figure.lower().strip().replace(" ", "_"))
    if not code:
        raise Bad("figure is one of: population, gdp, gdp_per_person, life_expectancy, area, internet_users, literacy, co2, unemployment, inflation")
    country = _country(country)[0]
    d = get(f"https://api.worldbank.org/v2/country/{quote(country)}/indicator/{code}", format="json", per_page=30)
    v = [(r["date"], r["value"]) for r in (d[1] if len(d) > 1 and d[1] else []) if r["value"] is not None]
    if not v:
        raise Bad("the World Bank has no figure for that")
    return f"{d[1][0]['country']['value']}, {d[1][0]['indicator']['value']}\n" + "\n".join(f"{y}: {x:,.4g}" if x < 1e4 else f"{y}: {x:,.0f}" for y, x in v[:6])


# -- books, words and knowledge
@cap("Find books by title, author or subject.", "Tolkien", search="the hobbit")
def find_books(search: str, how_many: int = 6):
    d = get("https://openlibrary.org/search.json", q=search, limit=lim(how_many), fields="title,author_name,first_publish_year")
    return some([f"{b['title']}, {', '.join(b.get('author_name', ['unknown'])[:2])} ({b.get('first_publish_year', '?')})" for b in d["docs"]])


@cap("Book details from its ISBN.", HAVE, isbn="9780140328721")
def book_by_isbn(isbn: str):
    k = re.sub(r"[^0-9Xx]", "", isbn)
    d = get("https://openlibrary.org/api/books", bibkeys=f"ISBN:{k}", format="json", jscmd="data").get(f"ISBN:{k}")
    if not d:
        raise Bad("no book has that ISBN there")
    return f"{d['title']}\n{', '.join(a['name'] for a in d.get('authors', []))}\n{d.get('publish_date', '')}, {d.get('number_of_pages', '?')} pages\n{d['url']}"


@cap("Reference details of a published paper from its DOI.", "Nature", doi="10.1038/171737a0")
def paper_by_doi(doi: str):
    d = get(f"https://api.crossref.org/works/{quote(re.sub(r'^https?://(dx[.])?doi.org/', '', doi.strip()))}")["message"]
    who = ", ".join(f"{a.get('family', '')} {a.get('given', '')[:1]}".strip() for a in d.get("author", [])[:6])
    return f"{who} ({d['issued']['date-parts'][0][0]}). {d['title'][0]}. {(d.get('container-title') or [''])[0]}, {d.get('volume', '')}, {d.get('page', '')}. cited {d.get('is-referenced-by-count', 0)} times"


@cap("Words that rhyme.", "cat", word="hat")
def rhyming_words(word: str):
    return some([", ".join(w["word"] for w in get("https://api.datamuse.com/words", rel_rhy=word, max=40))])


@cap("Words with a similar meaning.", HAVE, word="happy")
def similar_words(word: str):
    return some([", ".join(w["word"] for w in get("https://api.datamuse.com/words", ml=word, max=30))])


@cap("Words with the opposite meaning.", "cold", word="hot")
def opposite_words(word: str):
    return some([", ".join(w["word"] for w in get("https://api.datamuse.com/words", rel_ant=word, max=20))])


@cap("Adjectives people use for a thing.", HAVE, noun="ocean")
def describing_words(noun: str):
    return some([", ".join(w["word"] for w in get("https://api.datamuse.com/words", rel_jjb=noun, max=30))])


@cap("The word on the tip of your tongue: describe it.", HAVE, meaning="fear of small spaces")
def word_from_meaning(meaning: str):
    return some([", ".join(w["word"] for w in get("https://api.datamuse.com/words", ml=meaning, max=15))])


@cap("Words that sound alike.", "wear", word="where")
def sound_alike_words(word: str):
    return some([", ".join(w["word"] for w in get("https://api.datamuse.com/words", rel_hom=word, max=20))], "no other word sounds the same")


@cap("How to say a word, with its sounds.", "/", word="colonel")
def pronounce(word: str):
    d = get(f"https://api.dictionaryapi.dev/api/v2/entries/en/{quote(word)}")
    return some([" ".join(dict.fromkeys(p["text"] for e in d for p in e.get("phonetics", []) if p.get("text")))])


# -- code and packages
@cap("Details of a GitHub repository: stars, language, licence, last change.", "cpython", repository="python/cpython")
def github_repo(repository: str):
    d = get(f"https://api.github.com/repos/{repo(repository)}")
    return (f"{d['full_name']}: {d.get('description') or ''}\n{d['stargazers_count']:,} stars, {d['forks_count']:,} forks, {d['open_issues_count']:,} open issues\n"
            f"{d.get('language')}, {(d.get('license') or {}).get('spdx_id', 'no licence')}, last push {d['pushed_at'][:10]}\n{d['html_url']}")


def repo(s):
    m = re.search(r"(?:github\.com/)?([\w.-]+)/([\w.-]+)", s.strip())
    if not m:
        raise Bad("write it as owner/name")
    return f"{m[1]}/{m[2].removesuffix('.git')}"


@cap("Find GitHub repositories by what they do.", HAVE, search="tiny python web framework")
def find_repos(search: str, how_many: int = 6, language: str = ""):
    d = get("https://api.github.com/search/repositories", q=search + (f" language:{language}" if language else ""), sort="stars", per_page=lim(how_many))
    return some([f"{r['full_name']} ({r['stargazers_count']:,} stars): {cut(r.get('description'), 110)}" for r in d["items"]])


@cap("Latest release of a GitHub project, with its notes.", HAVE, repository="psf/black")
def latest_release(repository: str):
    d = get(f"https://api.github.com/repos/{repo(repository)}/releases/latest")
    return f"{d['tag_name']} on {d['published_at'][:10]}\n{cut(d.get('body'), 900)}\n{d['html_url']}"


@cap("Languages used in a GitHub project.", "Python", repository="psf/black")
def repo_languages(repository: str):
    d = get(f"https://api.github.com/repos/{repo(repository)}/languages")
    t = sum(d.values()) or 1
    return some([f"{k}: {100 * v / t:.1f}%" for k, v in list(d.items())[:12]])


@cap("Open issues that suit a newcomer in a GitHub project.", lambda g: True, repository="python/cpython")
def beginner_issues(repository: str):
    d = get("https://api.github.com/search/issues", q=f'repo:{repo(repository)} is:open is:issue label:"good first issue"', per_page=8)
    return "\n".join(f"#{i['number']} {i['title']}\n  {i['html_url']}" for i in d["items"]) or "none are marked for newcomers"


@cap("A GitHub user's public profile and top projects.", "torvalds", user="torvalds")
def github_user(user: str):
    u = quote(user.strip().lstrip("@"))
    d = get(f"https://api.github.com/users/{u}")
    r = sorted(get(f"https://api.github.com/users/{u}/repos", per_page=100), key=lambda x: -x["stargazers_count"])[:5]
    return f"{d['login']}: {d.get('bio') or ''}\n{d['public_repos']} projects, {d['followers']:,} followers\n" + "\n".join(f"  {x['name']} ({x['stargazers_count']:,} stars)" for x in r)


@cap("Details of a Python package: version, licence, what it needs.", "requests", package="requests")
def python_package(package: str):
    i = get(f"https://pypi.org/pypi/{quote(package)}/json")["info"]
    need = [re.split(r"[ ;<>=!~(\[]", r)[0] for r in i.get("requires_dist") or [] if "extra ==" not in r]
    return f"{i['name']} {i['version']}: {i['summary']}\nPython {i.get('requires_python') or 'any'}, {cut(i.get('license') or i.get('license_expression') or '?', 60)}\nneeds: {', '.join(need) or 'nothing'}\n{i['package_url']}"


@cap("Known security holes in a Python package version.", "PYSEC", package="requests", version="2.19.0")
def package_vulnerabilities(package: str, version: str):
    v = get(f"https://pypi.org/pypi/{quote(package)}/{quote(version)}/json").get("vulnerabilities") or []
    return "\n".join(f"{x['id']}: {cut(x.get('details'), 200)} (fixed in {', '.join(x.get('fixed_in') or ['?'])})" for x in v) or "none are known"


@cap("Details of a JavaScript package.", "react", package="react")
def npm_package(package: str):
    d = get(f"https://registry.npmjs.org/{quote(package, safe='@/')}/latest")
    n = get(f"https://api.npmjs.org/downloads/point/last-week/{quote(package, safe='@/')}")["downloads"]
    return f"{d['name']} {d['version']}: {d.get('description', '')}\n{d.get('license')}, {n:,} downloads a week\nneeds: {', '.join(d.get('dependencies', {})) or 'nothing'}"


@cap("Find JavaScript packages by what they do.", HAVE, search="date picker react")
def find_npm_packages(search: str, how_many: int = 6):
    d = get(f"https://registry.npmjs.org/-/v1/search?text={quote(search)}&size={lim(how_many)}")
    return some([f"{o['package']['name']} {o['package']['version']}: {cut(o['package'].get('description'), 110)}" for o in d["objects"]])


@cap("When each version of a tool stops being supported, such as python, nodejs, ubuntu, windows.", HAVE, product="python")
def end_of_life(product: str):
    name, _s, version = product.lower().strip().partition(" ")
    try:
        d = get(f"https://endoflife.date/api/{quote(product.lower().strip().replace(' ', '-'))}.json")
    except Bad:
        if not version:
            raise
        d = [v for v in get(f"https://endoflife.date/api/{quote(name)}.json") if version in str(v["cycle"]).lower() or version in str(v.get("releaseLabel", "")).lower()]
    return some([f"{v['cycle']}: latest {v.get('latest', '?')}, ends {v.get('eol') if isinstance(v.get('eol'), str) else 'already' if v.get('eol') else 'not set'}" for v in d[:10]])


@cap("Search programming questions and answers (Stack Overflow).", HAVE, search="python merge two dictionaries")
def programming_answers(search: str, how_many: int = 5):
    import html
    d = get("https://api.stackexchange.com/2.3/search/advanced", q=search, site="stackoverflow", order="desc", sort="relevance", pagesize=lim(how_many, 10))
    return some([f"{html.unescape(q['title'])} ({q['score']} votes{', answered' if q['is_answered'] else ''})\n  {q['link']}" for q in d["items"]])


@cap("Find free icons by name, as SVG links (Iconify).", "home", search="home")
def find_icons(search: str, how_many: int = 12):
    d = get("https://api.iconify.design/search", query=search, limit=max(32, lim(how_many)))
    return some([f"{i}  https://api.iconify.design/{i.replace(':', '/')}.svg" for i in d["icons"][:lim(how_many)]])


@cap("Search models on Hugging Face by task or name.", HAVE, search="whisper")
def hugging_face_models(search: str, how_many: int = 6):
    d = get("https://huggingface.co/api/models", search=search, sort="downloads", direction=-1, limit=lim(how_many))
    return some([f"{m['id']}: {m.get('pipeline_tag', '?')}, {m.get('downloads', 0):,} downloads, {m.get('likes', 0):,} likes" for m in d])


# -- news and communities
@cap("Top stories on Hacker News.", HAVE)
def hacker_news(how_many: int = 8):
    d = get("https://hn.algolia.com/api/v1/search", tags="front_page", hitsPerPage=lim(how_many))
    return some([f"{h['title']} ({h['points']} points)\n  {h.get('url') or 'https://news.ycombinator.com/item?id=' + h['objectID']}" for h in d["hits"]])


@cap("What Hacker News has said about a topic: useful for checking a startup idea.", HAVE, topic="note taking app")
def hacker_news_search(topic: str, how_many: int = 8):
    d = get("https://hn.algolia.com/api/v1/search", query=topic, tags="story", hitsPerPage=lim(how_many))
    return some([f"{h['title']} ({h['points']} points, {h['num_comments']} comments, {h['created_at'][:4]})\n  https://news.ycombinator.com/item?id={h['objectID']}" for h in d["hits"]])


@cap("Startups that launched on Hacker News in an area (Show HN).", HAVE, topic="ai assistant")
def show_hn(topic: str, how_many: int = 8):
    d = get("https://hn.algolia.com/api/v1/search", query=topic, tags="show_hn", hitsPerPage=lim(how_many))
    return some([f"{h['title']} ({h['points']} points, {h['created_at'][:10]})\n  {h.get('url') or ''}" for h in d["hits"]])


@cap("Programming articles on a topic (dev.to).", HAVE, tag="python")
def dev_articles(tag: str, how_many: int = 6):
    d = get("https://dev.to/api/articles", tag=re.sub(r"\W", "", tag.lower()), per_page=lim(how_many), top=30)
    return some([f"{a['title']} ({a['reading_time_minutes']} min)\n  {a['url']}" for a in d])


@cap("News headlines on any topic, from Google News.", HAVE, topic="technology india")
def news_on(topic: str, how_many: int = 8):
    import html
    x = get("https://news.google.com/rss/search", text=True, q=topic, hl="en-IN", gl="IN", ceid="IN:en")
    return some([f"{html.unescape(t)} ({d[5:16]})" for t, d in re.findall(r"<item><title>(.*?)</title>.*?<pubDate>(.*?)</pubDate>", x, re.S)[:lim(how_many)]])


@cap("What people type after a phrase in Google: good for page titles and finding demand.", HAVE, phrase="how to learn python")
def search_suggestions(phrase: str):
    d = get("https://suggestqueries.google.com/complete/search", client="firefox", q=phrase)
    return some(d[1])


# -- films, music, games
@cap("Details of a TV show and when its next episode is.", "Breaking Bad", show="breaking bad")
def tv_show(show: str):
    d = get("https://api.tvmaze.com/singlesearch/shows", q=show, embed="nextepisode")
    n = (d.get("_embedded") or {}).get("nextepisode")
    return f"{d['name']} ({(d.get('premiered') or '?')[:4]}), {d['status']}, rated {(d.get('rating') or {}).get('average')}\n{cut(d.get('summary'), 300)}\n" + (f"next: {n['name']} on {n['airdate']}" if n else "no next episode is listed")


@cap("Episodes of one season of a TV show.", "Pilot", show="breaking bad", season=1)
def tv_episodes(show: str, season: int = 1):
    d = get("https://api.tvmaze.com/singlesearch/shows", q=show, embed="episodes")
    return some([f"{e['number']}. {e['name']} ({e['airdate']})" for e in d["_embedded"]["episodes"] if e["season"] == season], "there is no such season")


@cap("Find a song, album or artist (iTunes catalogue).", "Queen", search="bohemian rhapsody queen")
def find_song(search: str, how_many: int = 5):
    d = get("https://itunes.apple.com/search", term=search, media="music", entity="song", limit=lim(how_many))
    return some([f"{s['trackName']}, {s['artistName']}, {s.get('collectionName', '')} ({s['releaseDate'][:4]}), {s.get('trackTimeMillis', 0) // 60000}:{s.get('trackTimeMillis', 0) // 1000 % 60:02d}" for s in d["results"]])


@cap("Find podcasts on a topic.", HAVE, search="startups")
def find_podcasts(search: str, how_many: int = 6):
    d = get("https://itunes.apple.com/search", term=search, media="podcast", limit=lim(how_many))
    return some([f"{s['collectionName']}, {s['artistName']} ({s.get('trackCount', '?')} episodes)" for s in d["results"]])


@cap("Price of a game on Steam in India.", HAVE, game="portal 2")
def steam_game(game: str):
    d = get("https://store.steampowered.com/api/storesearch/", term=game, l="english", cc="IN")["items"]
    return some([f"{g['name']}: " + (f"{g['price']['final'] / 100:,.0f} {g['price']['currency']}" if g.get("price") else "free or not on sale") + f"  https://store.steampowered.com/app/{g['id']}" for g in d[:5]])


@cap("PC games being given away free now.", HAVE)
def free_games_now():
    d = get("https://www.gamerpower.com/api/giveaways", platform="pc", type="game")
    return some([f"{g['title']} (worth {g['worth']}), until {g['end_date'][:10]}\n  {g['open_giveaway_url']}" for g in d[:8]])


@cap("Cheapest shop for a PC game.", HAVE, game="hades")
def game_deals(game: str):
    d = get("https://www.cheapshark.com/api/1.0/games", title=game, limit=6)
    return some([f"{g['external']}: ${g['cheapest']}" for g in d])


@cap("A player's chess ratings on chess.com.", HAVE, user="hikaru")
def chess_ratings(user: str):
    d = get(f"https://api.chess.com/pub/player/{quote(user.lower())}/stats")
    return some([f"{k.replace('chess_', '')}: {v['last']['rating']} (best {v.get('best', {}).get('rating', '?')})" for k, v in d.items() if isinstance(v, dict) and "last" in v])


@cap("Today's chess puzzle (Lichess).", HAVE)
def chess_puzzle():
    d = get("https://lichess.org/api/puzzle/daily")
    return f"rating {d['puzzle']['rating']}, themes: {', '.join(d['puzzle']['themes'][:4])}\nhttps://lichess.org/training/{d['puzzle']['id']}"


@cap("Upcoming coding contests on Codeforces.", HAVE)
def coding_contests():
    import time
    d = [c for c in get("https://codeforces.com/api/contest.list")["result"] if c["phase"] == "BEFORE"]
    return some([f"{time.strftime('%a %d %b %H:%M', time.localtime(c['startTimeSeconds']))}  {c['name']} ({c['durationSeconds'] // 3600} h)" for c in reversed(d[-8:])], "none are announced")


# -- fun, food, learning
@cap("Trivia questions with answers. Difficulty easy, medium or hard.", "Answer", how_many=2)
def trivia(how_many: int = 5, difficulty: str = "easy"):
    import html
    d = get("https://opentdb.com/api.php", amount=lim(how_many, 20), difficulty=difficulty, type="multiple")
    return some([f"{html.unescape(q['question'])}\n  Answer: {html.unescape(q['correct_answer'])}; others: {html.unescape(', '.join(q['incorrect_answers']))}" for q in d["results"]])


@cap("A clean joke.", HAVE)
def tell_joke():
    return get("https://icanhazdadjoke.com/")["joke"]


@cap("A piece of advice.", HAVE)
def random_advice():
    import json
    return json.loads(get("https://api.adviceslip.com/advice", text=True))["slip"]["advice"]


@cap("An odd but true fact.", HAVE)
def random_fact():
    return get("https://uselessfacts.jsph.pl/api/v2/facts/random", language="en")["text"]


@cap("A fact about cats.", HAVE)
def cat_fact():
    return get("https://catfact.ninja/fact")["fact"]


@cap("Recipe with ingredients and steps, by dish name.", "Ingredients", dish="chicken curry")
def find_recipe(dish: str):
    d = get("https://www.themealdb.com/api/json/v1/1/search.php", s=dish)["meals"]
    if not d:
        raise Bad("no recipe by that name")
    m = d[0]
    ing = [f"{(m.get(f'strMeasure{i}') or '').strip()} {m[f'strIngredient{i}'].strip()}".strip() for i in range(1, 21) if (m.get(f"strIngredient{i}") or "").strip()]
    return f"{m['strMeal']} ({m['strArea']})\nIngredients: {', '.join(ing)}\n\n{m['strInstructions'].strip()[:1800]}"


@cap("What can be cooked with one main ingredient.", HAVE, ingredient="potatoes")
def recipes_with(ingredient: str):
    d = get("https://www.themealdb.com/api/json/v1/1/filter.php", i=ingredient.strip().replace(" ", "_"))["meals"]
    return some([m["strMeal"] for m in (d or [])[:20]], "no recipe uses that")


@cap("Food details from a barcode: ingredients, sugar, salt.", HAVE, barcode="3017620422003")
def food_from_barcode(barcode: str):
    d = get(f"https://world.openfoodfacts.org/api/v2/product/{quote(re.sub(r'\D', '', barcode))}.json", fields="product_name,brands,nutriments,nutriscore_grade,ingredients_text_en")
    p, n = d.get("product") or {}, (d.get("product") or {}).get("nutriments", {})
    if not p:
        raise Bad("that barcode is not listed")
    return f"{p.get('product_name')} ({p.get('brands')}), grade {(p.get('nutriscore_grade') or '?').upper()}\nper 100 g: {n.get('energy-kcal_100g')} kcal, sugar {n.get('sugars_100g')} g, fat {n.get('fat_100g')} g, salt {n.get('salt_100g')} g\n{cut(p.get('ingredients_text_en'), 300)}"


@cap("Universities in a country, with their sites.", "Lucknow", country="India", name="Lucknow")
def find_universities(country: str, name: str = ""):
    d = get("http://universities.hipolabs.com/search", country=country, name=name)
    return some([f"{u['name']}: {u['web_pages'][0]}" for u in d[:25]])


@cap("Poems by an author or title.", "Shelley", search="Ozymandias")
def find_poem(search: str):
    d = get(f"https://poetrydb.org/title/{quote(search)}")
    if isinstance(d, dict):
        d = get(f"https://poetrydb.org/author/{quote(search)}")
    if isinstance(d, dict):
        d = get(f"https://poetrydb.org/lines/{quote(search)}")
    if isinstance(d, dict):
        raise Bad("not in this free collection of older English poems; try the exact title, the poet or a line of it")
    return f"{d[0]['title']}, {d[0]['author']}\n\n" + "\n".join(d[0]["lines"][:80])


@cap("A Bible verse by its reference.", "loved", reference="John 3:16")
def bible_verse(reference: str):
    return get(f"https://bible-api.com/{quote(reference)}")["text"].strip()


# -- the web itself
@cap("When a website's name was registered and when it runs out.", HAVE, domain="github.com")
def domain_age(domain: str):
    d = get(f"https://rdap.org/domain/{quote(re.sub(r'^https?://|/.*$', '', domain.strip().lower()))}")
    e = {x["eventAction"]: x["eventDate"][:10] for x in d.get("events", [])}
    return some([f"{k}: {v}" for k, v in e.items() if k in ("registration", "expiration", "last changed")])


@cap("Is a website name free to register?", "taken", domain="google.com")
def domain_available(domain: str):
    n = re.sub(r"^https?://|/.*$", "", domain.strip().lower())
    try:
        get(f"https://rdap.org/domain/{quote(n)}")
        return f"{n} is taken"
    except Bad as e:
        if "nothing found" in str(e):
            return f"{n} looks free (no registration record). Check with a registrar before counting on it."
        raise


@cap("Is a website down for everyone or only here? Checks its answer and speed.", "answers", site="example.com")
def is_site_up(site: str):
    import time
    import httpx
    u = site if "://" in site else "https://" + site
    t = time.time()
    try:
        from ..desktop.net import request
        r = request("GET", u, timeout=15, follow_redirects=True, headers={"User-Agent": "Jan-desktop-assistant/1.0"})
    except httpx.HTTPError as e:
        try:
            get("https://1.1.1.1/", text=True, timeout=6)
            return f"{site} does not answer ({type(e).__name__}), and your internet works, so the site is the problem"
        except Bad:
            return "nothing answers from here, so your internet is the problem"
    return f"{site} answers with {r.status_code} in {1000 * (time.time() - t):.0f} ms"


@cap("When a site's security certificate runs out.", "days left", site="github.com")
def certificate_expiry(site: str):
    import datetime
    import socket
    import ssl
    import certifi
    h = re.sub(r"^https?://|[/:].*$", "", site.strip())
    try:
        with socket.create_connection((h, 443), 10) as s, ssl.create_default_context(cafile=certifi.where()).wrap_socket(s, server_hostname=h) as t:
            c = t.getpeercert()
    except (OSError, ssl.SSLError) as e:
        raise Bad(f"{h}: {e}") from None
    end = datetime.datetime.strptime(c["notAfter"], "%b %d %H:%M:%S %Y %Z")
    return f"{h}: valid until {end:%d %b %Y}, {(end - datetime.datetime.now()).days} days left, issued by {dict(x[0] for x in c['issuer']).get('organizationName')}"


@cap("Has a password been leaked? Only the first 5 letters of its scrambled form are sent, never the password.", "seen in", password="password123")
def password_leaked(password: str):
    import hashlib
    h = hashlib.sha1(password.encode()).hexdigest().upper()
    for ln in get(f"https://api.pwnedpasswords.com/range/{h[:5]}", text=True).splitlines():
        a, _, n = ln.partition(":")
        if a == h[5:]:
            return f"yes: it was seen in leaks {int(n):,} times. Never use it."
    return "it is not in the known leaks"


@cap("All DNS records of a site: addresses, mail, text records.", "MX", domain="google.com")
def dns_records(domain: str):
    out = []
    for t in ("A", "AAAA", "MX", "NS", "TXT", "CNAME"):
        for a in get("https://dns.google/resolve", name=domain, type=t).get("Answer", []) or []:
            out.append(f"{t}: {cut(a['data'], 120)}")
    return some(out)


@cap("Is a site's email set up so others cannot fake it? Checks SPF and DMARC.", "SPF", domain="google.com")
def email_protection(domain: str):
    q = lambda n: [a["data"].strip('"') for a in get("https://dns.google/resolve", name=n, type="TXT").get("Answer", []) or []]
    s = next((x for x in q(domain) if x.startswith("v=spf1")), None)
    d = next((x for x in q("_dmarc." + domain) if x.lower().startswith("v=dmarc1")), None)
    return f"SPF: {s or 'missing'}\nDMARC: {d or 'missing'}" + ("" if s and d and "p=none" not in d else "\nothers may be able to send mail that looks like it comes from here")


@cap("My public internet address and provider.", HAVE)
def my_public_ip():
    d = get("https://ipwho.is/")
    return f"{d['ip']}, {d['connection']['isp']}, {d['city']}, {d['country']}"


# -- weather and air for the everyday tools -----------------------------------------------------
SKY = {0: "clear", 1: "mostly clear", 2: "partly cloudy", 3: "cloudy", 45: "fog", 48: "freezing fog", 51: "light drizzle", 53: "drizzle", 55: "heavy drizzle", 56: "freezing drizzle",
       57: "freezing drizzle", 61: "light rain", 63: "rain", 65: "heavy rain", 66: "freezing rain", 67: "freezing rain", 71: "light snow", 73: "snow", 75: "heavy snow", 77: "snow grains",
       80: "light showers", 81: "showers", 82: "heavy showers", 85: "snow showers", 86: "heavy snow showers", 95: "thunderstorm", 96: "thunderstorm with hail", 99: "thunderstorm with hail"}
AIR = ((50, "good", "fine for anything outdoors"), (100, "moderate", "fine for most people; very sensitive people may notice it"),
       (150, "unhealthy for sensitive people", "children, older people and anyone with asthma should cut long hard exercise outside"),
       (200, "unhealthy", "keep outdoor exercise short; a well-fitting N95 mask helps"), (300, "very unhealthy", "stay in where you can, windows shut; wear an N95 outside"),
       (9999, "hazardous", "avoid going out; keep windows shut and wear an N95 if you must"))


def named(p) -> str:
    return ", ".join(dict.fromkeys(x for x in (p["name"], p.get("admin1"), p.get("country")) if x))


def sky_now(where: str, days: int = 3) -> str:
    import datetime
    p = place(where)
    d = get("https://api.open-meteo.com/v1/forecast", latitude=p["latitude"], longitude=p["longitude"], timezone="auto", forecast_days=days,
            current="temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m",
            daily="weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max")
    c, w = d["current"], d["daily"]
    out = [f"{named(p)} now: {c['temperature_2m']:.0f}°C (feels {c['apparent_temperature']:.0f}°C), {SKY.get(c['weather_code'], 'unknown sky')}, "
           f"humidity {c['relative_humidity_2m']}%, wind {c['wind_speed_10m']:.0f} km/h"]
    for t, k, hi, lo, r in zip(w["time"], w["weather_code"], w["temperature_2m_max"], w["temperature_2m_min"], w["precipitation_probability_max"]):
        out.append(f"  {datetime.date.fromisoformat(t):%a %d %b}: {lo:.0f} to {hi:.0f}°C, {SKY.get(k, '?')}, rain {r or 0}%")
    return "\n".join(out)


def air_now(where: str) -> str:
    p = place(where)
    c = get("https://air-quality-api.open-meteo.com/v1/air-quality", latitude=p["latitude"], longitude=p["longitude"], timezone="auto",
            current="us_aqi,pm2_5,pm10,ozone,nitrogen_dioxide")["current"]
    if c.get("us_aqi") is None:
        raise Bad(f"there is no air reading for {named(p)} just now")
    _n, word, advice = next(a for a in AIR if c["us_aqi"] <= a[0])
    return f"{named(p)}: air quality index {c['us_aqi']:.0f} (US scale), {word}\n  PM2.5 {c['pm2_5']} µg/m³, PM10 {c['pm10']} µg/m³\n  {advice}\n  This is a model estimate; a station near you may differ."


def country_facts(name: str) -> str:
    code = _country(name)[0]
    r = next(x for x in _countries if x["id"] == code)
    out = [r["name"], f"  capital: {r['capitalCity'] or 'not given'}", f"  region: {r['region']['value'].strip()}", f"  income group: {r['incomeLevel']['value']}"]
    want = (("population", "SP.POP.TOTL"), ("area in km²", "AG.SRF.TOTL.K2"), ("GDP in US dollars", "NY.GDP.MKTP.CD"), ("life expectancy", "SP.DYN.LE00.IN"))

    def figure(k):
        try:
            d = get(f"https://api.worldbank.org/v2/country/{code}/indicator/{k}", format="json", per_page=12, timeout=9)
            return next(((x["value"], x["date"]) for x in (d[1] if len(d) > 1 and d[1] else []) if x["value"] is not None), None)
        except Bad:
            return None                 # one slow figure must not lose the rest
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        got = list(ex.map(figure, [k for _l, k in want]))
    for (label, _k), v in zip(want, got):
        if v:
            out.append(f"  {label}: {v[0]:,.0f} ({v[1]})" if v[0] > 1000 else f"  {label}: {v[0]:.1f} years ({v[1]})")
        else:
            out.append(f"  {label}: the World Bank did not answer")
    return "\n".join(out)
