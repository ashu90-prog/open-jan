"""Planning, writing for other people, languages and older ciphers."""
import re

from .core import Bad, cap, group, items, lines, num

group("planning and communication")


@cap("Sort tasks into do now, plan, hand over and drop. Mark each with ! for urgent and * for important.", "do now: exam form", tasks="exam form !*\nlearn guitar *\nreply to spam !")
def urgent_important(tasks: str):
    g = {k: [] for k in ("do now", "plan a time", "hand over or do fast", "drop")}
    for t in items(tasks):
        g[("drop", "hand over or do fast", "plan a time", "do now")[("!" in t) + 2 * ("*" in t)]].append(t.replace("!", "").replace("*", "").strip())
    return "\n".join(f"{k}: {', '.join(v)}" for k, v in g.items() if v)


@cap("Fit tasks into the hours you have, most valuable first. Lines: 'task, hours, value 1-10'.", "do: B", tasks="A, 5, 6\nB, 2, 9", hours=4)
def fit_tasks(tasks: str, hours: float):
    T = []
    for ln in lines(tasks):
        if ln.strip():
            m = re.fullmatch(r"(.+?),\s*([\d.]+)\s*,\s*([\d.]+)\s*", ln)
            if not m or float(m[2]) <= 0:
                raise Bad(f"write each line as 'task, hours, value', not {ln!r}")
            T.append((m[1].strip(), max(1, round(float(m[2]) * 4)), float(m[3])))
    c = max(0, round(hours * 4))
    best = [(0.0, ())] * (c + 1)
    for i, (_, h, v) in enumerate(T):
        for k in range(c, h - 1, -1):
            if best[k - h][0] + v > best[k][0]:
                best[k] = (best[k - h][0] + v, best[k - h][1] + (i,))
    p = best[c][1]
    return f"do: {', '.join(T[i][0] for i in p) or 'nothing fits'} ({num(sum(T[i][1] for i in p) / 4)} h)\nleave: {', '.join(t[0] for i, t in enumerate(T) if i not in p) or 'nothing'}"


@cap("Timeline chart in text from 'task, start day, days' lines.", "█", tasks="Design, 1, 3\nBuild, 4, 5")
def gantt_text(tasks: str):
    r = [[y.strip() for y in x.split(",")] for x in lines(tasks) if x.strip()]
    try:
        r = [(a, int(b), int(c)) for a, b, c in r]
    except ValueError:
        raise Bad("write each line as 'task, start day, days'") from None
    w, e = max(len(x[0]) for x in r), max(b + c for _, b, c in r) - 1
    if e > 400 or min(b for _, b, _ in r) < 1:
        raise Bad("days run from 1 to 400")
    k = max(1, -(-e // 60))
    return "\n".join(f"{a.ljust(w)} |{' ' * ((b - 1) // k)}{'█' * max(1, -(-c // k))}" for a, b, c in r) + f"\n{' ' * w}  day 1 to {e}" + (f", one mark is {k} days" if k > 1 else "")


@cap("Is a goal clear enough? Checks it for a number, a date, an action and being yours to control.", "no date", goal="Get better at maths")
def goal_check(goal: str):
    o = [m for p, m in ((r"\d", "no number: how will you know it is done?"), (r"\bby\b|\bbefore\b|\buntil\b|\d{4}|january|february|march|april|may\b|june|july|august|september|october|november|december|week|month|day", "no date: by when?"), (r"^(?:i will |to )?(?:write|build|run|read|finish|score|launch|solve|save|publish|learn|practi[sc]e|ship|get \d|reach|complete|make|send|sell|lose|gain)\b", "it does not start with something you do")) if not re.search(p, goal, re.I)]
    o += ["it depends on other people: aim at what you do instead"] if re.search(r"viral|win\b|be selected|famous|followers|accepted", goal, re.I) else []
    return "\n".join("- " + x for x in o) or "clear: it has an action, a number and a date"


@cap("Break a big goal down by month, week and day.", "a day", amount=300, unit="pages", days=60, rest_days_a_week=1)
def goal_breakdown(amount: float, unit: str, days: int, rest_days_a_week: int = 0):
    a = days * (7 - rest_days_a_week) / 7
    if a <= 0:
        raise Bad("there are no working days in that")
    return f"{num(round(amount / a, 1))} {unit} a day on {a:.0f} working days, {num(round(amount / days * 7, 1))} a week, {num(round(amount / days * 30, 1))} a month\nhalf done by day {days // 2}: {num(amount / 2)}"


@cap("Expected value of choices with chances: 'choice: chance% value, chance% value'.", "best: Safe", choices="Safe: 100% 50\nRisky: 20% 200, 80% 0")
def expected_value(choices: str):
    o = {}
    for ln in lines(choices):
        if ln.strip():
            n, _, t = ln.partition(":")
            p = [(float(a) / 100, float(b)) for a, b in re.findall(r"([\d.]+)%\s*(-?[\d.]+)", t)]
            if not p or abs(sum(a for a, _ in p) - 1) > .011:
                raise Bad(f"the chances of {n!r} must add up to 100%")
            o[n.strip()] = (sum(a * b for a, b in p), min(b for _, b in p))
    b = max(o, key=lambda k: o[k][0])
    return "\n".join(f"{k}: {num(round(v, 2))} on average, worst {num(w)}" for k, (v, w) in o.items()) + f"\nbest: {b}. Averages only help if you can bear the worst case or repeat it many times."


@cap("Who does what: check a responsibility table 'task: person=R, person=A'. Finds tasks with no owner.", "no one is accountable", table="Site: Ann=R\nPosts: Ann=A, Bo=R")
def raci_check(table: str):
    o, load = [], {}
    for ln in lines(table):
        if ln.strip():
            t, _, r = ln.partition(":")
            p = dict((a.strip(), b.strip().upper()) for a, b in re.findall(r"([^=,]+)=\s*([RACIraci])", r))
            v = list(p.values())
            o += [f"{t}: no one is accountable (A)"] * (v.count("A") == 0) + [f"{t}: {v.count('A')} people are accountable; choose one"] * (v.count("A") > 1) + [f"{t}: no one does the work (R)"] * ("R" not in v)
            for a, b in p.items():
                load[a] = load.get(a, 0) + (b == "R")
    return "\n".join(o or ["every task has one owner and someone doing it"]) + "\nwork each: " + ", ".join(f"{a} {b}" for a, b in load.items())


@cap("Turn rough meeting notes into decisions, actions with owners and dates, and open questions.", "actions", notes="Decided to launch Friday\nAnn will write the post by Thursday\nWho pays for ads?")
def tidy_meeting_notes(notes: str):
    g = {"decisions": [], "actions": [], "questions": [], "notes": []}
    for ln in lines(notes):
        t = ln.strip(" -*•\t")
        if t:
            g["questions" if t.endswith("?") else "decisions" if re.search(r"\b(decided|agreed|approved|we will go with|chose|final)\b", t, re.I) else "actions" if re.search(r"\b(will|to do|todo|needs? to|must|should|action|by (?:mon|tue|wed|thu|fri|sat|sun|tomorrow|\d))\b", t, re.I) else "notes"].append(t)
    return "\n\n".join(f"{k}\n" + "\n".join(("[ ] " if k == "actions" else "- ") + x for x in v) for k, v in g.items() if v)


@cap("Is a message clear and kind before you send it? Finds blame, vagueness, no request, shouting.", "blames", message="You never reply. FIX THIS ASAP!!!")
def message_check(message: str):
    o = [m for p, m, f in ((r"\byou (?:never|always|didn'?t|should have|failed)\b", "blames the reader; say what happened and what you need", re.I), (r"!!|\b[A-Z]{4,}\b.*\b[A-Z]{3,}\b", "reads like shouting", 0), (r"\basap\b|\bsoon\b|\bsometime\b", "vague about time; give a day and hour", re.I), (r"\b(?:obviously|clearly|as i said|per my last)\b", "sounds annoyed", re.I), (r"\b(?:sorry to bother|just wanted to|i was wondering if maybe)\b", "too apologetic; ask plainly", re.I)) if re.search(p, message, f)]
    n = len(message.split())
    o += [f"long ({n} words); put the request in the first line"] if n > 150 else []
    o += ["it has no clear request or question"] if not re.search(r"\?|please|could you|can you|let me know|need", message, re.I) else []
    return "\n".join("- " + x for x in o) or "clear and polite"


LET = {"apology": "Dear {to},\n\nI am sorry about {about}. It was my mistake, and I understand the trouble it caused you.\n\nI will put it right by [what you will do and when].\n\n{me}", "thank you": "Dear {to},\n\nThank you for {about}. It meant a lot, especially [one detail].\n\nWith thanks,\n{me}",
       "complaint": "To: {to}\nSubject: Complaint about {about}\n\nOn [date] I [what you bought or used]. The problem is: {about}.\n\nI would like [refund, repair or replacement] by [date, 14 days is usual]. Proof is attached. If this is not settled I will complain to the National Consumer Helpline (1915).\n\n{me}\n[contact]",
       "refund request": "Subject: Refund for {about}\n\nHello {to},\n\nPlease refund {about}, order [number], paid on [date]. Reason: [one line].\n\nPlease confirm the amount and the date it will arrive.\n\n{me}", "recommendation request": "Dear {to},\n\nI am applying for {about}, which closes on [date]. Would you be willing to write a recommendation for me? You taught me [subject or work], so your view would count.\n\nI can send my marks, work and a draft of points. If you are short of time I fully understand.\n\nThank you,\n{me}",
       "resignation": "Dear {to},\n\nI am resigning from my post as {about}. My last day will be [date], as my notice period asks.\n\nI will finish or hand over my work before then. Thank you for the chance to work here.\n\nYours sincerely,\n{me}", "invitation": "Dear {to},\n\nYou are invited to {about} on [day and date] at [time], at [place].\n\nPlease tell me by [date] if you can come.\n\n{me}",
       "sorry for your loss": "Dear {to},\n\nI am so sorry about {about}. I will always remember [a memory].\n\nI can [bring food, sit with you, help with calls] on [day]. You do not need to reply.\n\nWith love,\n{me}", "congratulations": "Dear {to},\n\nCongratulations on {about}! You earned it: [what you saw them do].\n\n{me}", "bonafide request": "To\n{to}\n\nSubject: Request for a bonafide certificate\n\nRespected Sir or Madam,\n\nI am {me}, of class [class and roll number]. I need a bonafide certificate for {about}. Please issue it by [date].\n\nYours obediently,\n{me}",
       "rti request": "To\nThe Public Information Officer\n{to}\n\nSubject: Request under the Right to Information Act, 2005\n\nPlease give me this information about {about}:\n1. [exact question with dates]\n2. [exact question]\n\nThe fee of Rs 10 is paid by [method].\n\n{me}\n[address, date]", "bank request": "To\nThe Branch Manager\n{to}\n\nSubject: {about}\n\nRespected Sir or Madam,\n\nMy account ends in [last 4 digits only]. Please [exact request]. Copies of my ID are attached.\n\nYours faithfully,\n{me}",
       "sponsorship request": "Dear {to},\n\nWe are running {about} on [date] for about [number] people, mostly [who].\n\nFor [amount or thing] we offer: [logo place, stall, mention]. May I call you on [day] for ten minutes?\n\n{me}", "feedback request": "Hi {to},\n\nCould you try {about} and tell me two things: what confused you, and what you would change first? Five minutes is enough, and blunt is helpful.\n\n{link}\n\nThanks,\n{me}", "saying no": "Hi {to},\n\nThank you for asking me about {about}. I cannot take it on, as [one honest reason]. [Someone or something else] may help.\n\n{me}", "asking to be paid": "Hello {to},\n\nInvoice [number] for {about}, [amount], was due on [date] and has not reached me. Please pay it by [date], or tell me if something is holding it up.\n\nPayment details are on the invoice.\n\n{me}"}


@cap("Letter or message ready to fill in. Kinds: " + ", ".join(LET), "refund", kind="refund request", to="Support", about="the red shoes", me="A. Student")
def letter_draft(kind: str, to: str = "[name]", about: str = "[what it is about]", me: str = "[your name]"):
    k = next((x for x in LET if x == kind.lower()), None) or next((x for x in LET if kind.lower() in x), None)
    if not k:
        raise Bad("kinds are " + ", ".join(LET))
    return LET[k].format(to=to, about=about, me=me, link="[link]") + "\n\n(Fill in the parts in [brackets].)"


@cap("Read a speech or script aloud plan: length in time, and marks for pauses.", "minutes", text="Good morning everyone. Today I will talk about water. " * 10, target_minutes=1)
def speech_plan(text: str, target_minutes: float = 0, words_a_minute: int = 130):
    n = len(text.split())
    t = n / words_a_minute
    o = f"{n} words, about {t:.1f} minutes"
    if target_minutes:
        d = round((t - target_minutes) * words_a_minute)
        o += f"; cut {d} words" if d > 10 else f"; room for {-d} more words" if d < -10 else "; the right length"
    L = [s for s in re.split(r"(?<=[.!?])\s+", text) if len(s.split()) > 25]
    return o + (f"\n{len(L)} sentences are too long to say in one breath, first: {L[0][:100]}" if L else "")


PH = {"hindi": "namaste|dhanyavaad|kripya|haan|nahin|maaf kijiye|kitne ka hai?|... kahan hai?|madad kijiye|main nahin samjha", "spanish": "hola|gracias|por favor|sí|no|perdón|¿cuánto cuesta?|¿dónde está ...?|¡ayuda!|no entiendo", "french": "bonjour|merci|s'il vous plaît|oui|non|excusez-moi|combien ça coûte ?|où est ... ?|au secours !|je ne comprends pas", "german": "hallo|danke|bitte|ja|nein|Entschuldigung|was kostet das?|wo ist ...?|Hilfe!|ich verstehe nicht",
      "japanese": "konnichiwa|arigatou gozaimasu|onegaishimasu|hai|iie|sumimasen|ikura desu ka?|... wa doko desu ka?|tasukete!|wakarimasen", "italian": "ciao|grazie|per favore|sì|no|mi scusi|quanto costa?|dov'è ...?|aiuto!|non capisco", "tamil": "vanakkam|nandri|dayavu seidhu|aam|illai|mannikkavum|evvalavu?|... enge irukku?|udhavi!|puriyavillai", "bengali": "nomoshkar|dhonnobad|doya kore|hyan|na|maaf korben|dam koto?|... kothay?|bachao!|bujhte parchhi na",
      "arabic": "marhaban|shukran|min fadlak|na'am|la|'afwan|bikam hadha?|ayna ...?|an-najda!|la afham", "mandarin": "nǐ hǎo|xièxie|qǐng|shì|bù|duìbuqǐ|duōshao qián?|... zài nǎlǐ?|jiùmìng!|wǒ bù dǒng", "korean": "annyeonghaseyo|gamsahamnida|juseyo|ne|aniyo|joesonghamnida|eolmayeyo?|... eodi isseoyo?|dowajuseyo!|moreugesseoyo", "russian": "zdravstvuyte|spasibo|pozhaluysta|da|net|izvinite|skol'ko stoit?|gde ...?|pomogite!|ya ne ponimayu", "portuguese": "olá|obrigado / obrigada|por favor|sim|não|com licença|quanto custa?|onde fica ...?|socorro!|não entendo"}


@cap("How to say thank you, hello, please, sorry, help and other travel phrases in Japanese, Hindi, Spanish, French, German, Tamil and more.", "gracias", language="Spanish")
def phrasebook(language: str):
    k = language.lower().strip()
    if k not in PH:
        raise Bad("I know " + ", ".join(x.title() for x in PH))
    return "\n".join(f"{a}: {b}" for a, b in zip(("hello", "thank you", "please", "yes", "no", "excuse me", "how much is it?", "where is ...?", "help!", "I do not understand"), PH[k].split("|")))


@cap("Hindi letters (Devanagari) into English letters.", "namaste", text="नमस्ते")
def hindi_to_roman(text: str):
    C = dict(zip("कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसहळ", "k kh g gh ng ch chh j jh n t th d dh n t th d dh n p ph b bh m y r l v sh sh s h l".split()))
    V = dict(zip("अआइईउऊऋएऐओऔऑ", "a aa i ee u oo ri e ai o au o".split()))
    M = dict(zip("ािीुूृेैोौॉ", "aa i ee u oo ri e ai o au o".split()))
    N = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r", "ढ": "rh", "फ": "f"}
    import unicodedata
    out = []
    for w in re.split(r"([^\u0900-\u097f]+)", unicodedata.normalize("NFD", text)):
        s, i = [], 0
        while i < len(w):
            c = w[i]
            if c in C:
                x = C[c]
                if i + 1 < len(w) and w[i + 1] == "़":
                    x, i = N.get(c, x), i + 1
                n = w[i + 1] if i + 1 < len(w) else ""
                if n in M:
                    s.append(x + M[n])
                    i += 1
                elif n == "्":
                    s.append(x)
                    i += 1
                else:
                    s.append(x + ("" if not n and s else "a"))
            else:
                s.append(V.get(c) or {"ं": "n", "ँ": "n", "ः": "h", "।": ".", "़": ""}.get(c) or (str("०१२३४५६७८९".index(c)) if c in "०१२३४५६७८९" else c if c not in "़्" else ""))
            i += 1
        out.append("".join(s))
    return "".join(out)


@cap("Numbers in Hindi digits and back.", "१२३", text="123")
def hindi_digits(text: str):
    a, b = "0123456789", "०१२३४५६७८९"
    return text.translate(str.maketrans(b, a) if any(c in b for c in text) else str.maketrans(a, b))


@cap("Japanese kana into English letters.", "konnichiha", text="こんにちは")
def kana_to_romaji(text: str):
    K = dict(zip("あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんがぎぐげござじずぜぞだぢづでどばびぶべぼぱぴぷぺぽ", "a i u e o ka ki ku ke ko sa shi su se so ta chi tsu te to na ni nu ne no ha hi fu he ho ma mi mu me mo ya yu yo ra ri ru re ro wa wo n ga gi gu ge go za ji zu ze zo da ji zu de do ba bi bu be bo pa pi pu pe po".split()))
    s = "".join(chr(ord(c) - 96) if "ァ" <= c <= "ヶ" else c for c in text)
    o, i = "", 0
    while i < len(s):
        c, n = s[i], s[i + 1:i + 2]
        if c == "っ" and K.get(n):
            o += "t" if K[n][:2] == "ch" else K[n][0]
        elif c in K and n and n in "ゃゅょ":
            b, v = K[c][:-1], "auo"["ゃゅょ".index(n)]
            o += b + ("" if b in ("sh", "ch", "j") else "y") + v
            i += 1
        elif c == "ー" and o:
            o += o[-1]
        else:
            o += K.get(c, c)
        i += 1
    return o


@cap("Text into Braille dots and back.", "⠓⠊", text="hi")
def braille(text: str):
    B = dict(zip("abcdefghijklmnopqrstuvwxyz", "⠁⠃⠉⠙⠑⠋⠛⠓⠊⠚⠅⠇⠍⠝⠕⠏⠟⠗⠎⠞⠥⠧⠺⠭⠽⠵"))
    P = {",": "⠂", ".": "⠲", "?": "⠦", "!": "⠖", "-": "⠤", "'": "⠄"}
    if any("⠀" <= c <= "⣿" for c in text):
        r = {v: k for k, v in {**B, **P}.items()}
        o, d = "", False
        for c in text:
            if c == "⠼":
                d = True
            elif c in r and d and r[c] in "abcdefghij":
                o += "1234567890"["abcdefghij".index(r[c])]
            elif c != "⠠":
                d = False
                o += r.get(c, " " if c == "⠀" else c)
        return o
    o, d = "", False
    for c in text:
        if c.isdigit() and c.isascii():
            o += ("" if d else "⠼") + B["jabcdefghi"[int(c)]]
            d = True
        else:
            d = False
            o += ("⠠" if c.isupper() and c.lower() in B else "") + (B.get(c.lower()) or P.get(c, c))
    return o


@cap("Playfair cipher: lock or open a message with a keyword.", "bmodzbxdnabekudmuixmmouvif", text="hide the gold in the tree stump", key="playfair example")
def playfair_cipher(text: str, key: str, decode: bool = False):
    sq = "".join(dict.fromkeys(re.sub("[^a-z]", "", key.lower().replace("j", "i")) + "abcdefghiklmnopqrstuvwxyz"))
    t, p, i = re.sub("[^a-z]", "", text.lower().replace("j", "i")), [], 0
    while i < len(t):
        a, b = t[i], t[i + 1] if i + 1 < len(t) else "x"
        if a == b and not decode:
            b, i = "x", i - 1
        p.append((a, b))
        i += 2
    d, o = -1 if decode else 1, ""
    for a, b in p:
        (r, c), (s, e) = divmod(sq.index(a), 5), divmod(sq.index(b), 5)
        o += sq[r * 5 + (c + d) % 5] + sq[s * 5 + (e + d) % 5] if r == s else sq[(r + d) % 5 * 5 + c] + sq[(s + d) % 5 * 5 + e] if c == e else sq[r * 5 + e] + sq[s * 5 + c]
    return o


@cap("Break a Vigenere cipher without the key, for messages of about 100 letters or more.", "lemon", text=lambda: _vig("it is a truth universally acknowledged that a single man in possession of a good fortune must be in want of a wife however little known the feelings or views of such a man may be on his first entering a neighbourhood this truth is so well fixed in the minds of the surrounding families", "lemon"))
def break_vigenere(text: str, longest_key: int = 12):
    t = re.sub("[^a-z]", "", text.lower())
    if len(t) < 60:
        raise Bad("it needs at least 60 letters, better 100 or more")
    F = [8.2, 1.5, 2.8, 4.3, 12.7, 2.2, 2, 6.1, 7, .15, .77, 4, 2.4, 6.7, 7.5, 1.9, .095, 6, 6.3, 9.1, 2.8, .98, 2.4, .15, 2, .074]

    def fit(s):
        n = len(s)
        c = [s.count(chr(97 + i)) for i in range(26)]
        return min((sum((c[(i + k) % 26] - n * F[i] / 100) ** 2 / (n * F[i] / 100) for i in range(26)), k) for k in range(26))
    best = None
    for n in range(1, min(longest_key, len(t) // 12) + 1):
        f = [fit(t[i::n]) for i in range(n)]
        s = sum(x[0] for x in f) / n * (1 + .02 * n) + 6 * n
        if best is None or s < best[0]:
            best = (s, "".join(chr(97 + x[1]) for x in f))
    k = best[1]
    k = next((k[:n] for n in range(1, len(k)) if len(k) % n == 0 and k[:n] * (len(k) // n) == k), k)
    return f"key is probably {k}\n{_vig(text, k, -1)}"


def _vig(t, k, d=1):
    o, i = "", 0
    for c in t:
        if c.isascii() and c.isalpha():
            b = 65 if c.isupper() else 97
            o += chr((ord(c) - b + d * (ord(k[i % len(k)]) - 97)) % 26 + b)
            i += 1
        else:
            o += c
    return o


@cap("Column cipher: write in rows, read by the keyword's column order.", "evlnacdtesearofodeecwiree", text="we are discovered flee at once", key="zebras")
def column_cipher(text: str, key: str, decode: bool = False):
    t, n = re.sub("[^a-z]", "", text.lower()), len(key)
    od = sorted(range(n), key=lambda i: (key[i].lower(), i))
    if not n:
        raise Bad("give a keyword")
    if not decode:
        return "".join(t[i::n] for i in od)
    full, ex = divmod(len(t), n)
    c, i = {}, 0
    for k in od:
        m = full + (k < ex)
        c[k], i = t[i:i + m], i + m
    return "".join(c[k][r] for r in range(full + 1) for k in range(n) if r < len(c[k]))
