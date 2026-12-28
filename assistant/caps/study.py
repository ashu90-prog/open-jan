"""Practice that marks itself, and the small rules worth having to hand."""
import random
import re

from .core import Bad, cap, group, items, lines, num, nums

group("study and practice")
R = random.SystemRandom()


def quiz(pairs, n, ask):
    v = R.sample(pairs, min(n, len(pairs)))
    return "\n".join(f"{i}. {ask.format(a)}" for i, (a, _) in enumerate(v, 1)) + "\n\nanswers\n" + "\n".join(f"{i}. {b}" for i, (_, b) in enumerate(v, 1))


CAP = [tuple(x.split(":")) for x in "Afghanistan:Kabul|Argentina:Buenos Aires|Australia:Canberra|Austria:Vienna|Bangladesh:Dhaka|Belgium:Brussels|Bhutan:Thimphu|Brazil:Brasilia|Canada:Ottawa|Chile:Santiago|China:Beijing|Colombia:Bogota|Cuba:Havana|Denmark:Copenhagen|Egypt:Cairo|Ethiopia:Addis Ababa|Finland:Helsinki|France:Paris|Germany:Berlin|Ghana:Accra|Greece:Athens|Hungary:Budapest|Iceland:Reykjavik|India:New Delhi|Indonesia:Jakarta|Iran:Tehran|Iraq:Baghdad|Ireland:Dublin|Israel:Jerusalem|Italy:Rome|Japan:Tokyo|Kenya:Nairobi|Malaysia:Kuala Lumpur|Maldives:Male|Mexico:Mexico City|Mongolia:Ulaanbaatar|Morocco:Rabat|Myanmar:Naypyidaw|Nepal:Kathmandu|Netherlands:Amsterdam|New Zealand:Wellington|Nigeria:Abuja|North Korea:Pyongyang|Norway:Oslo|Pakistan:Islamabad|Peru:Lima|Philippines:Manila|Poland:Warsaw|Portugal:Lisbon|Qatar:Doha|Romania:Bucharest|Russia:Moscow|Saudi Arabia:Riyadh|Singapore:Singapore|South Korea:Seoul|Spain:Madrid|Sri Lanka:Sri Jayawardenepura Kotte|Sweden:Stockholm|Switzerland:Bern|Thailand:Bangkok|Turkey:Ankara|Uganda:Kampala|Ukraine:Kyiv|United Arab Emirates:Abu Dhabi|United Kingdom:London|United States:Washington, D.C.|Vietnam:Hanoi|Zimbabwe:Harare".split("|")]
IND = [tuple(x.split(":")) for x in "Andhra Pradesh:Amaravati|Arunachal Pradesh:Itanagar|Assam:Dispur|Bihar:Patna|Chhattisgarh:Raipur|Goa:Panaji|Gujarat:Gandhinagar|Haryana:Chandigarh|Himachal Pradesh:Shimla|Jharkhand:Ranchi|Karnataka:Bengaluru|Kerala:Thiruvananthapuram|Madhya Pradesh:Bhopal|Maharashtra:Mumbai|Manipur:Imphal|Meghalaya:Shillong|Mizoram:Aizawl|Nagaland:Kohima|Odisha:Bhubaneswar|Punjab:Chandigarh|Rajasthan:Jaipur|Sikkim:Gangtok|Tamil Nadu:Chennai|Telangana:Hyderabad|Tripura:Agartala|Uttar Pradesh:Lucknow|Uttarakhand:Dehradun|West Bengal:Kolkata".split("|")]


@cap("The capital of a country or Indian state, or the place a capital belongs to.", "Canberra", place="Australia")
def capital_of(place: str):
    from difflib import get_close_matches
    a = {k.lower(): f"{v} is the capital of {k}" for k, v in CAP + IND} | {v.lower(): f"{v} is the capital of {k}" for k, v in CAP + IND}
    k = place.lower().strip()
    k = k if k in a else next(iter(get_close_matches(k, a, 1, .75)), None)
    if not k:
        raise Bad(f"I do not have {place!r}")
    return a[k]


@cap("A capitals quiz with answers: world or Indian states.", lambda g: g.count("\n") > 8, count=5)
def capitals_quiz(count: int = 10, india: bool = False):
    return quiz(IND if india else CAP, count, "What is the capital of {}?")


@cap("A chemical symbols quiz with answers.", "answers", count=5)
def elements_quiz(count: int = 10, first_twenty: bool = True):
    from .science import EL
    p = [(v[1], f"{k} (atomic number {v[0]})") for k, v in EL.items() if v[0] <= (20 if first_twenty else 118)]
    return quiz(p, count, "Symbol and atomic number of {}?")


@cap("A formula quiz from the whole formula book, by subject.", "answers", subject="physics", count=3)
def formula_quiz(subject: str = "", count: int = 10):
    from .core import CAPS
    from .solver import FORMULAS
    p = [(CAPS[n].about.split(":")[0], f.eq.replace("**", "^").replace("*", " x ")) for n, f in FORMULAS.items() if subject.lower() in CAPS[n].group]
    if not p:
        raise Bad("subjects: maths, physics, chemistry, money, startup")
    return quiz(p, count, "Write the formula: {}")


@cap("A practice question from any formula with fresh numbers, answer below.", "answer", formula="ohms_law")
def practice_problem(formula: str = "", subject: str = "physics"):
    from .core import CAPS
    from .solver import FORMULAS
    n = formula or R.choice([k for k in FORMULAS if subject.lower() in CAPS[k].group] or [""])
    if n not in FORMULAS:
        raise Bad(f"no formula called {n!r}; list_formulas shows them")
    f = FORMULAS[n]
    for _ in range(60):
        v = {k: float(f"{x * R.choice([.5, .8, 1, 1.25, 1.5, 2, 3]):.3g}") for k, x in CAPS[n].ex.items()}
        x = R.choice(list(f.vars))
        v.pop(x)
        try:
            _, a, w = f.solve(v)
            if a == a and abs(a) < 1e300:
                break
        except Bad:
            continue
    else:
        raise Bad("could not make sensible numbers for that one; try another")
    lab = lambda k: f.vars[k][0]
    return f"{CAPS[n].about.split(':')[0]}\nGiven " + ", ".join(f"{lab(k)} = {num(y)} {f.vars[k][1]}".strip() for k, y in v.items()) + f", find the {lab(x)}.\n\nanswer\n{w}"


@cap("Every formula Jan can solve, by subject or word.", "ohms_law", contains="ohm")
def list_formulas(contains: str = ""):
    from .core import CAPS
    from .solver import FORMULAS
    c = contains.lower()
    v = [f"{n}: {f.eq.replace('**', '^')}" for n, f in FORMULAS.items() if c in (n + CAPS[n].about + CAPS[n].group).lower()]
    return v[:150] or f"no formula mentions {contains!r}"


@cap("Find which formula fits what you are given and what you want.", "ohms_law", given="voltage, current", want="resistance")
def which_formula(given: str, want: str):
    from .solver import FORMULAS
    g, w = [x.lower() for x in items(given)], want.lower().strip()
    o = []
    for n, f in FORMULAS.items():
        l = [x[0].lower() for x in f.vars.values()]
        if any(w in x for x in l):
            s = sum(any(a in x or x in a for x in l) for a in g)
            if s:
                o.append((s - .5 * max(0, len(l) - 1 - s), n, f))
    return "\n".join(f"{n}: {f.eq.replace('**', '^')} (needs {', '.join(x[0] for x in f.vars.values())})" for _, n, f in sorted(o, key=lambda t: -t[0])[:6]) or "nothing fits exactly; try simpler words"


@cap("Arithmetic drill at a chosen level, with answers.", "answers", level=2, count=5)
def maths_drill(level: int = 1, count: int = 10):
    q = []
    for _ in range(min(count, 50)):
        a, b, c = R.randint(2, 12 * level), R.randint(2, 12 * level), R.randint(2, 9)
        t = R.choice("+-*/" if level < 3 else "+-*/^%")
        q.append({"+": (f"{a} + {b}", a + b), "-": (f"{a + b} - {b}", a), "*": (f"{a} x {b}", a * b), "/": (f"{a * b} / {b}", a), "^": (f"{a} squared", a * a), "%": (f"{c * 5}% of {a * 20}", c * a)}[t])
    return quiz(q, len(q), "{} =")


@cap("Equations to practise on, with answers: linear, quadratic or simultaneous.", "answers", kind="quadratic", count=3)
def equation_drill(kind: str = "linear", count: int = 6):
    q = []
    s = lambda v, x="": f"{'+' if v >= 0 else '-'} {'' if abs(v) == 1 and x else abs(v)}{x}"
    for _ in range(min(count, 40)):
        a, b, x, y = (R.choice([i for i in range(-9, 10) if i]) for _ in range(4))
        if kind.startswith("q"):
            q.append((f"x^2 {s(-(x + y), 'x') if x + y else ''} {s(x * y)} = 0".replace("  ", " "), f"x = {x} or {y}" if x != y else f"x = {x} twice"))
        elif kind.startswith("s"):
            c, d = R.randint(1, 5), R.randint(1, 5)
            if a * d == b * c:
                d += 1
            q.append((f"{a}x {s(b, 'y')} = {a * x + b * y}; {c}x {s(d, 'y')} = {c * x + d * y}", f"x = {x}, y = {y}"))
        else:
            q.append((f"{a}x {s(b)} = {a * x + b}", f"x = {x}"))
    return quiz(q, len(q), "Solve {}")


@cap("Fill-in-the-blank cards from notes, as text to import into Anki.", "____", text="Osmosis is the movement of water molecules through a membrane.")
def make_cloze_cards(text: str, count: int = 15):
    from .text import S, key_terms
    k = key_terms(text, 40)
    o = []
    for s in S(text):
        t = next((x for x in sorted(k, key=len, reverse=True) if re.search(rf"\b{re.escape(x)}\b", s, re.I)), None)
        if t and len(s.split()) > 4:
            o.append(re.sub(rf"\b{re.escape(t)}\b", "____", s, count=1, flags=re.I) + "\t" + t)
    return "\n".join(o[:count]) or "those notes have no full sentences to use"


@cap("Question and answer cards as a file Anki or Quizlet can import.", "Q1\tA1", text="Q1 | A1\nQ2 | A2")
def cards_for_anki(text: str):
    o = [re.split(r"\s*(?:\||\t| :: )\s*", l, maxsplit=1) for l in lines(text) if l.strip()]
    b = [l for l in o if len(l) < 2]
    if b:
        raise Bad(f"write each card as question | answer; this one is not: {b[0][0][:60]}")
    return "\n".join(f"{a}\t{c}" for a, c in o)


@cap("Cornell notes layout with questions drawn from your notes.", "CUES", notes="Osmosis is water moving through a membrane.", topic="Osmosis")
def cornell_notes(notes: str, topic: str):
    from .text import extract_definitions, key_terms
    d = extract_definitions(notes)
    c = [f"What is {x.split(' | ')[0]}?" for x in d] if isinstance(d, list) else [f"Explain: {k}" for k in key_terms(notes, 5)]
    return f"{topic}\n\nCUES\n" + "\n".join(f"- {x}" for x in c[:10]) + f"\n\nNOTES\n{notes.strip()}\n\nSUMMARY (two sentences, book closed)\n\n"


@cap("A weekly timetable that gives harder subjects more time: 'maths 3, physics 2'.", "Mon", subjects="maths 3, physics 2, history 1", hours_per_day=2)
def make_timetable(subjects: str, hours_per_day: float = 2, days: int = 6):
    w = []
    for x in items(subjects):
        m = re.match(r"(.+?)\s+(\d+)$", x)
        w.append([m[1] if m else x, int(m[2]) if m else 1])
    n = max(1, round(hours_per_day * 2)) * days
    t = sum(k for _, k in w)
    left = {s: max(1, round(n * k / t)) for s, k in w}
    o, last = [], None
    for _ in range(n):
        p = [s for s in left if left[s] > 0 and s != last] or [s for s in left if left[s] > 0] or [w[0][0]]
        s = max(p, key=lambda s: left[s])
        left[s] -= 1
        last = s
        o.append(s)
    k = n // days
    return "\n".join(f"{d}  " + ", ".join(o[i * k:(i + 1) * k]) for i, d in enumerate("Mon Tue Wed Thu Fri Sat Sun".split()[:days])) + "\n(half-hour blocks, never the same subject twice running)"


@cap("ICSE result: percentage counting English plus the best subjects.", "best five", marks="English 80, Maths 95, Science 90, History 70, Computer 98, Hindi 60")
def icse_percentage(marks: str, best_of: int = 5):
    p = [(m[1], float(m[2])) for x in items(marks) if (m := re.match(r"(.+?)\s+([\d.]+)$", x))]
    if len(p) < best_of:
        raise Bad(f"give at least {best_of} subjects as: name marks")
    e = [x for x in p if x[0].lower().startswith("eng")]
    r = sorted((x for x in p if x not in e), key=lambda x: -x[1])
    b = e[:1] + r[:best_of - len(e[:1])]
    f = lambda v: sum(x[1] for x in v) / len(v)
    return f"best five with English: {f(b):.2f}% ({', '.join(x[0] for x in b)})\nall {len(p)} subjects: {f(p):.2f}%".replace("best five", f"best {'five' if best_of == 5 else best_of}")


@cap("Marks you need in what is left to finish on a target.", "92.5", done="80, 85, 90", remaining=2, target=88)
def marks_needed(done: str, remaining: int, target: float):
    v = nums(done)
    n = (target * (len(v) + remaining) - sum(v)) / remaining
    return f"{num(round(n, 2))} average in the remaining {remaining}" + (" - out of reach at 100 maximum" if n > 100 else " - already safe" if n <= 0 else "")


@cap("How many classes you can miss, or must attend, to keep an attendance rule.", "can miss", attended=80, held=100, required=75)
def attendance_planner(attended: int, held: int, required: float = 75):
    import math
    p, r = attended / held, required / 100
    if p >= r:
        return f"{p:.1%} now; you can miss the next {math.floor(attended / r - held + 1e-9)} in a row"
    return f"{p:.1%} now; attend the next {math.ceil((r * held - attended) / (1 - r) - 1e-9)} without a miss"


@cap("Split exam time across questions by marks: 'A 40, B1 10, B2 10'.", "check", questions="A 40, B1 10, B2 10", minutes=120)
def exam_time_plan(questions: str, minutes: int, start: str = "", checking: int = 10):
    from .dates import T, hm
    p = [(m[1], float(m[2])) for x in items(questions) if (m := re.match(r"(.+?)\s+([\d.]+)$", x))]
    t = sum(k for _, k in p)
    c, o = T(start) if start else 0, []
    for q, k in p:
        d = (minutes - checking) * k / t
        o.append(f"{hm(c)} to {hm(c + d)}  {q} ({num(k)} marks, {round(d)} min)")
        c += d
    return "\n".join(o) + f"\n{hm(c)} to {hm(c + checking)}  check\n{(minutes - checking) / t:.1f} minutes a mark: move on when it is up"


@cap("A memory phrase for a list, from its first letters.", lambda g: "V" in g, words="violet, indigo, blue, green")
def make_mnemonic(words: str):
    w = {c: v.split() for c, v in zip("abcdefghijklmnopqrstuvwxyz", "angry,brave,clever,dancing,eager,funny,giant,happy,icy,jolly,kind,lazy,mighty,noisy,old,purple,quick,red,silly,tiny,ugly,vain,wild,xenial,yellow,zany".split(","))}
    n = dict(zip("abcdefghijklmnopqrstuvwxyz", "apples bears cats dragons eagles frogs goats horses iguanas jackals kings lions monkeys newts owls pandas queens rabbits snakes tigers uncles vikings wolves xylophones yaks zebras".split()))
    v = dict(zip("abcdefghijklmnopqrstuvwxyz", "ate bought chased drew eat found grabbed hugged invited juggled kicked liked met need opened painted questioned rode saw took used visited washed x-rayed yelled-at zapped".split()))
    l = [x[0].lower() for x in items(words)]
    o = [(n if i % 3 == 1 else v if i % 3 == 2 else {k: x[0] for k, x in w.items()}).get(c, c) for i, c in enumerate(l)]
    return f"{''.join(l).upper()}\n{' '.join(o).capitalize()}.\n" + "\n".join(f"{a} = {b}" for a, b in zip(o, items(words)))


@cap("Principal parts of an irregular verb.", "went, gone", verb="go")
def irregular_verb(verb: str):
    v = {x.split()[0]: x.split()[1:] for x in "be was/were been,become became become,begin began begun,bite bit bitten,blow blew blown,break broke broken,bring brought brought,build built built,buy bought bought,catch caught caught,choose chose chosen,come came come,cost cost cost,cut cut cut,dig dug dug,do did done,draw drew drawn,drink drank drunk,drive drove driven,eat ate eaten,fall fell fallen,feed fed fed,feel felt felt,fight fought fought,find found found,flee fled fled,fly flew flown,forbid forbade forbidden,forget forgot forgotten,forgive forgave forgiven,freeze froze frozen,get got got,give gave given,go went gone,grow grew grown,hang hung hung,have had had,hear heard heard,hide hid hidden,hit hit hit,hold held held,hurt hurt hurt,keep kept kept,know knew known,lay laid laid,lead led led,leave left left,lend lent lent,let let let,lie lay lain,lose lost lost,make made made,mean meant meant,meet met met,pay paid paid,put put put,read read read,ride rode ridden,ring rang rung,rise rose risen,run ran run,say said said,see saw seen,seek sought sought,sell sold sold,send sent sent,shake shook shaken,shine shone shone,shoot shot shot,show showed shown,shrink shrank shrunk,shut shut shut,sing sang sung,sink sank sunk,sit sat sat,sleep slept slept,speak spoke spoken,spend spent spent,spread spread spread,stand stood stood,steal stole stolen,stick stuck stuck,sting stung stung,strike struck struck,swear swore sworn,sweep swept swept,swim swam swum,swing swung swung,take took taken,teach taught taught,tear tore torn,tell told told,think thought thought,throw threw thrown,understand understood understood,wake woke woken,wear wore worn,weave wove woven,weep wept wept,win won won,wind wound wound,write wrote written".split(",")}
    k = verb.lower().removeprefix("to ").strip()
    k = k if k in v else next((a for a, b in v.items() if k in "/".join(b).split("/")), k)
    if k not in v:
        return f"{k} is regular as far as I know: {k}{'d' if k.endswith('e') else 'ed'}"
    return f"{k}, {v[k][0]}, {v[k][1]} (I {v[k][0].split('/')[0]}; I have {v[k][1]})" + ("  - 'lie' is to rest; 'lay, laid, laid' is to put something down" if k == "lie" else "")


@cap("All twelve tenses of a verb.", "had been writing", verb="write", subject="she")
def verb_tenses(verb: str, subject: str = "I"):
    k = verb.lower().removeprefix("to ").strip()
    if k == "be":
        raise Bad("'be' does not follow the pattern")
    r = irregular_verb(k)
    if " is regular" in r:
        d = k + "d" if k.endswith("e") else k[:-1] + "ied" if re.search(r"[^aeiou]y$", k) else k + (k[-1] if re.fullmatch(r"[^aeiou]*[aeiou][^aeiouwxy]", k) else "") + "ed"
        p = pp = d
    else:
        k, p, pp = r.split(" (")[0].split(", ")
    ing = k[:-1] + "ing" if re.search(r"[^e]e$", k) else k + (k[-1] if re.fullmatch(r"[^aeiou]*[aeiou][^aeiouwxy]", k) else "") + "ing"
    s = subject.lower()
    t3 = s in ("he", "she", "it") or s not in ("i", "you", "we", "they")
    h, am, was = ("has", "is", "was") if t3 else ("have", "am" if s == "i" else "are", "was" if s == "i" else "were")
    pr = ("has" if k == "have" else k + "es" if re.search(r"(s|x|z|ch|sh|o)$", k) else k[:-1] + "ies" if re.search(r"[^aeiou]y$", k) else k + "s") if t3 else k
    S = subject
    return {"present": f"{S} {pr}", "present continuous": f"{S} {am} {ing}", "present perfect": f"{S} {h} {pp}", "present perfect continuous": f"{S} {h} been {ing}", "past": f"{S} {p}", "past continuous": f"{S} {was} {ing}", "past perfect": f"{S} had {pp}", "past perfect continuous": f"{S} had been {ing}", "future": f"{S} will {k}", "future continuous": f"{S} will be {ing}", "future perfect": f"{S} will have {pp}", "future perfect continuous": f"{S} will have been {ing}"}


@cap("What a figure of speech is, with an example, or which one fits.", "like", name="simile")
def literary_device(name: str):
    d = {"simile": "compares using like or as: 'brave as a lion'", "metaphor": "says one thing is another: 'time is a thief'", "personification": "gives human action to a thing: 'the wind whispered'", "alliteration": "repeats a starting sound: 'wild and whirling words'", "assonance": "repeats a vowel sound: 'the rain in Spain'", "onomatopoeia": "a word that sounds like its meaning: 'buzz', 'hiss'", "hyperbole": "exaggerates for effect: 'I've told you a million times'", "irony": "means the opposite of what is said or expected: a fire station burning down", "dramatic irony": "the audience knows what a character does not", "oxymoron": "two opposite words together: 'sweet sorrow'", "paradox": "seems to contradict itself but is true: 'the child is father of the man'", "antithesis": "balances opposites in one structure: 'to err is human, to forgive divine'", "apostrophe": "speaks to something absent or not alive: 'O Death, where is thy sting?'", "metonymy": "names something by what goes with it: 'the crown' for the king", "synecdoche": "names a part for the whole: 'all hands on deck'", "imagery": "words that call up the senses", "symbolism": "a thing stands for an idea: a dove for peace", "foreshadowing": "hints at what comes later", "allusion": "refers to a known story or person: 'a Herculean task'", "euphemism": "softens something harsh: 'passed away'", "pun": "plays on two meanings of a word", "repetition": "says it again for weight", "anaphora": "starts lines the same way: 'We shall fight... we shall fight...'", "enjambment": "a line of verse runs on without a pause", "soliloquy": "a character thinks aloud, alone on stage", "aside": "a remark only the audience is meant to hear", "blank verse": "unrhymed lines of ten syllables, as in Shakespeare", "sonnet": "fourteen lines with a set rhyme pattern"}
    k = name.lower().strip()
    if k not in d:
        from difflib import get_close_matches
        m = get_close_matches(k, d, 1, .7)
        if not m:
            raise Bad("I know: " + ", ".join(d))
        k = m[0]
    return f"{k}: {d[k]}"


@cap("What a common prefix, root or suffix means.", "life", part="bio")
def word_root(part: str):
    d = dict(x.split("=") for x in "ab=away from|ante=before|anti=against|auto=self|bene=good|bi=two|bio=life|cardio=heart|chrono=time|circum=around|con=together|contra=against|crypt=hidden|cycl=circle|dem=people|derm=skin|dict=say|dis=not, apart|duc=lead|dys=bad, difficult|ex=out|extra=beyond|geo=earth|graph=write|gen=birth, kind|hetero=different|homo=same|hydro=water|hyper=over, too much|hypo=under, too little|inter=between|intra=within|ism=belief or practice|itis=inflammation|ject=throw|logy=study of|macro=large|mal=bad|micro=small|mono=one|morph=shape|mort=death|multi=many|neo=new|omni=all|ortho=straight, correct|path=feeling, disease|ped=foot, or child|peri=around|phil=love|phobia=fear|phon=sound|photo=light|poly=many|port=carry|post=after|pre=before|pseudo=false|psych=mind|re=again, back|rupt=break|scope=look at|scrib=write|semi=half|spect=look|sub=under|super=above|sym=together|syn=together|tele=far|terra=land|therm=heat|trans=across|tri=three|uni=one|vac=empty|vid=see|voc=call|cide=killing|cracy=rule|ocracy=rule|ous=full of|less=without|able=can be".split("|"))
    k = part.lower().strip(" -")
    if k in d:
        return f"{k}: {d[k]}"
    f = [f"{r}: {m}" for r, m in d.items() if len(r) > 2 and r in k]
    if not f:
        raise Bad(f"I do not have {part!r}")
    return f"in {k}: " + "; ".join(f)


@cap("Reading speed and how well it went in: words, seconds, questions right.", "words a minute", words=500, seconds=120, correct=8, questions=10)
def reading_speed(words: int, seconds: float, correct: int = 0, questions: int = 0):
    w = words / seconds * 60
    return f"{w:.0f} words a minute" + (f", {correct / questions:.0%} understood, so {w * correct / questions:.0f} useful words a minute" if questions else "") + "\n(200 to 250 is usual for studying)"


@cap("Mark a short answer against the key points it should contain.", "2 of 3", answer="Osmosis is water moving across a membrane", points="water, membrane, concentration")
def mark_answer(answer: str, points: str):
    from ..brain.toolselect import words
    a, p = set(words(answer)), items(points)
    h = [x for x in p if set(words(x)) and set(words(x)) <= a or x.lower() in answer.lower()]
    m = [x for x in p if x not in h]
    return f"{len(h)} of {len(p)} points\nfound: {', '.join(h) or 'none'}\nmissing: {', '.join(m) or 'none'}\n(checks for the words, not whether the sense is right)"


@cap("ICSE answers: what the command word in a question is asking for.", "similarities", question="Compare the alluvial and black soils.")
def command_word(question: str):
    d = {"compare": "similarities AND differences, point against point", "contrast": "differences only", "distinguish": "differences only, best as a table with a basis for each", "define": "the exact meaning in one sentence, with the unit if it has one", "explain": "how or why: every point needs a 'because'", "describe": "what it is like, in order; no reasons needed", "state": "a short fact, no explanation", "give reasons": "each reason linked to the statement, not just facts about the topic", "list": "short points, no sentences", "name": "one or two words", "discuss": "both sides, then a judgement", "evaluate": "strengths, weaknesses, then a decision", "justify": "why this and not something else", "calculate": "formula, substitution, answer, unit", "derive": "every step from a known starting point", "draw": "a pencil diagram with labels", "prove": "given, to prove, proof with reasons", "mention": "short points", "account for": "give the reasons", "illustrate": "with examples or a diagram", "outline": "the main points only", "suggest": "a sensible answer you may not have been taught"}
    q = question.lower()
    h = [f"{k}: {v}" for k, v in d.items() if re.search(rf"\b{k}\b", q)]
    m = re.search(r"\b(one|two|three|four|five|\d)\s+(?:\w+\s+)?(reasons?|points?|differences?|uses?|examples?|ways?|features?|advantages?)", q)
    return (h or ["no command word I know; answer exactly what is asked"]) + ([f"it wants {m[1]} {m[2]}: number them, and give no extras"] if m else [])


@cap("Roman history of a number system: count in Hindi, Sanskrit or French up to 20.", "paanch", number=5)
def number_word(number: int, language: str = "hindi"):
    d = {"hindi": "shunya ek do teen chaar paanch chhah saat aath nau das gyaarah baarah terah chaudah pandrah solah satrah atthaarah unnees bees ikkees baaees teis chaubees pachchees chhabbees sattaees atthaees untees tees ikattees battees taintees chauntees paintees chhattees saintees adtees untaalees chaalees iktaalees bayaalees taintaalees chauvaalees paintaalees chhiyaalees saintaalees adtaalees unchaas pachaas ikyaavan baavan tirpan chauvan pachpan chhappan sattaavan atthaavan unsath saath iksath baasath tirsath chaunsath painsath chhiyaasath sadsath adsath unhattar sattar ikhattar bahattar tihattar chauhattar pachhattar chhihattar satattar athattar unaasi assi ikyaasi bayaasi tiraasi chauraasi pachaasi chhiyaasi sataasi athaasi navaasi nabbe ikyaanve baanve tiraanve chauraanve pachaanve chhiyaanve sattaanve atthaanve ninyaanve sau", "french": "zéro un deux trois quatre cinq six sept huit neuf dix onze douze treize quatorze quinze seize dix-sept dix-huit dix-neuf vingt", "spanish": "cero uno dos tres cuatro cinco seis siete ocho nueve diez once doce trece catorce quince dieciséis diecisiete dieciocho diecinueve veinte", "german": "null eins zwei drei vier fünf sechs sieben acht neun zehn elf zwölf dreizehn vierzehn fünfzehn sechzehn siebzehn achtzehn neunzehn zwanzig", "japanese": "zero ichi ni san yon go roku nana hachi kyuu juu juuichi juuni juusan juuyon juugo juuroku juunana juuhachi juukyuu nijuu"}
    w = d.get(language.lower(), "").split()
    if not 0 <= number < len(w):
        raise Bad(f"0 to 100 in hindi, 0 to 20 in {', '.join(k for k in d if k != 'hindi')}")
    return w[number]


@cap("A mix of questions from your notes to answer out loud, hardest kinds last.", "Without looking", notes="Osmosis is water moving through a membrane. Diffusion is particles spreading out.")
def self_test_questions(notes: str, count: int = 8):
    from .text import extract_definitions, key_terms
    d = extract_definitions(notes)
    t = [x.split(" | ")[0] for x in d] if isinstance(d, list) else key_terms(notes, 8)
    o = [f"What is {x}?" for x in t[:3]] + [f"Why does {x} matter?" for x in t[:2]]
    o += [f"How is {a} different from {b}?" for a, b in zip(t, t[1:2])] + [f"Give your own example of {t[0]}."] if t else []
    return "\n".join(f"{i}. {x}" for i, x in enumerate((o + ["Without looking, write down everything you remember, then check."])[-count:], 1))
