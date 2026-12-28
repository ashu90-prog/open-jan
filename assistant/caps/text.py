"""Working on text: cleaning, reshaping, checking, pulling things out."""
import re
import textwrap
import unicodedata
from collections import Counter, OrderedDict

from .core import Bad, cap, group, items, lines, num

group("text")
W = lambda t: re.findall(r"[^\W\d_]+(?:['’-][^\W\d_]+)*", t)
S = lambda t: [s.strip() for s in re.split(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'(\[]?[A-Z0-9])", t.strip()) if s.strip()]
SMALL = set("a an and as at but by for if in nor of on or per the to vs via with from into over".split())


@cap("Title Case that leaves small words alone, as publishers do.", "The Lord of the Rings", text="the lord of the rings")
def title_case(text: str):
    w = text.lower().split()
    return " ".join(x if x in SMALL and 0 < i < len(w) - 1 else x[:1].upper() + x[1:] for i, x in enumerate(w))


@cap("Sentence case: capitals only where sentences start.", "Hello there. How are you?", text="HELLO THERE. HOW ARE YOU?")
def sentence_case(text: str):
    t = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), text.lower())
    return re.sub(r"\bi\b", "I", t)


@cap("Fix text typed with caps lock on.", "Hello World", text="hELLO wORLD")
def fix_caps_lock(text: str):
    return text.swapcase()


@cap("Tidy spacing and punctuation: double spaces, spaces before commas, missing spaces after.", "Hello, world. Yes!", text="Hello ,world.  Yes !")
def tidy_punctuation(text: str):
    t = re.sub(r"[ \t]+", " ", text)
    t = re.sub(r"\s+([,.;:!?])", r"\1", t)
    t = re.sub(r"([,;!?])(?=[^\W\d_])", r"\1 ", t)
    return re.sub(r"\.(?=[A-Z][a-z])", ". ", t).strip()


@cap("Curly quotes and proper dashes from plain typing, or back again.", "“Hi” — it’s", text='"Hi" -- it\'s')
def smart_quotes(text: str, to_plain: bool = False):
    if to_plain:
        return text.translate(str.maketrans({"“": '"', "”": '"', "‘": "'", "’": "'", "—": "--", "–": "-", "…": "..."}))
    t = re.sub(r'(^|[\s(\[])"', r"\1“", text).replace('"', "”")
    t = re.sub(r"(^|[\s(\[])'", r"\1‘", t).replace("'", "’")
    return t.replace("---", "—").replace("--", "—").replace("...", "…")


@cap("Remove accents from letters.", "resume cafe", text="résumé café")
def remove_accents(text: str):
    return "".join(c for c in unicodedata.normalize("NFKD", text) if not unicodedata.combining(c))


@cap("Remove emoji from text.", "Hi there", text="Hi 👋 there 🎉")
def remove_emoji(text: str):
    return re.sub(r"\s{2,}", " ", re.sub("[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D\U0001F1E6-\U0001F1FF]", "", text)).strip()


@cap("Find invisible and look-alike characters that make text misbehave.", "zero width space", text="pass\u200bword")
def find_hidden_characters(text: str):
    o = []
    for i, c in enumerate(text):
        k = unicodedata.category(c)
        n = unicodedata.name(c, "control character").lower()
        if (k in ("Cf", "Cc", "Co", "Cn") and c not in "\n\r\t") or (k == "Zs" and c != " "):
            o.append(f"position {i}: {n} (U+{ord(c):04X})")
        elif ord(c) > 127 and re.match(r"(cyrillic|greek) (small|capital) letter", n) and re.search(r"[a-zA-Z]", text[max(0, i - 2):i + 3].replace(c, "")):
            o.append(f"position {i}: {c!r} is a {n}, not a Latin letter")
    return o[:60] or "nothing hidden"


@cap("Strip invisible characters and odd spaces out of text.", "password", text="pass\u200bword")
def clean_hidden_characters(text: str):
    return "".join(" " if unicodedata.category(c) == "Zs" else c for c in text if unicodedata.category(c) not in ("Cf", "Cc") or c in "\n\r\t")


@cap("Join lines broken by a PDF or email back into paragraphs, mending split words.", "information is here", text="infor-\nmation is\nhere")
def unwrap_paragraphs(text: str):
    t = re.sub(r"(\w)-\n(\w)", r"\1\2", text.replace("\r", ""))
    return "\n\n".join(" ".join(p.split()) for p in re.split(r"\n\s*\n", t) if p.strip())


@cap("Number the lines or items of a list.", "2. b", text="a\nb")
def number_list(text: str, start: int = 1):
    return "\n".join(f"{i}. {x}" for i, x in enumerate(items(text), start))


@cap("Turn lines into bullet points.", "- b", text="a\nb")
def bullet_list(text: str, bullet: str = "-"):
    return "\n".join(f"{bullet} {x}" for x in items(text))


@cap("Take the numbering or bullets off a list.", "a\nb", text="1. a\n2) b")
def strip_list_markers(text: str):
    return "\n".join(re.sub(r"^\s*(?:[-*•‣–]|\(?\d+[.)]|\(?[a-zA-Z][.)])\s+", "", l) for l in lines(text))


@cap("Shuffle the lines of a list fairly.", lambda g: sorted(g.split("\n")) == ["a", "b", "c"], text="a\nb\nc")
def shuffle_lines(text: str):
    import secrets
    v = items(text)
    secrets.SystemRandom().shuffle(v)
    return "\n".join(v)


@cap("What is in one list and not the other, and what is in both.", "only in the first: b", first="a, b", second="a, c")
def compare_lists(first: str, second: str):
    a, b = items(first), items(second)
    A, B = {x.lower() for x in a}, {x.lower() for x in b}
    f = lambda v: ", ".join(OrderedDict.fromkeys(v)) or "(none)"
    return f"only in the first: {f(x for x in a if x.lower() not in B)}\nonly in the second: {f(x for x in b if x.lower() not in A)}\nin both: {f(x for x in a if x.lower() in B)}"


@cap("Join two lists side by side, line by line.", "a: 1", first="a\nb", second="1\n2", between=": ")
def zip_lists(first: str, second: str, between: str = "\t"):
    a, b = items(first), items(second)
    n = max(len(a), len(b))
    a += [""] * (n - len(a))
    b += [""] * (n - len(b))
    return "\n".join(x + between + y for x, y in zip(a, b))


@cap("Split a list into groups of a given size.", "group 2: c", text="a, b, c", size=2)
def chunk_list(text: str, size: int):
    v = items(text)
    return "\n".join(f"group {i // size + 1}: {', '.join(v[i:i + size])}" for i in range(0, len(v), size))


@cap("Sort lines the human way, so item 2 comes before item 10.", "item 2\nitem 10", text="item 10\nitem 2")
def natural_sort(text: str):
    return "\n".join(sorted(items(text), key=lambda s: [int(x) if x.isdigit() else x.lower() for x in re.split(r"(\d+)", s)]))


@cap("Sort lines by length.", "a\nbbb", text="bbb\na")
def sort_by_length(text: str, longest_first: bool = False):
    return "\n".join(sorted(items(text), key=len, reverse=longest_first))


@cap("Sort names by surname.", "Ada Lovelace\nAlan Turing", text="Alan Turing\nAda Lovelace")
def sort_by_surname(text: str):
    return "\n".join(sorted(items(text), key=lambda n: (n.split()[-1].lower(), n.lower())))


@cap("How often each line or item appears.", "2  a", text="a, b, a")
def count_repeats(text: str):
    return "\n".join(f"{n}  {x}" for x, n in Counter(items(text)).most_common())


@cap("Keep only the lines that contain something, or only those that do not.", "error one", text="ok\nerror one", contains="error")
def filter_lines(text: str, contains: str, exclude: bool = False):
    return "\n".join(l for l in lines(text) if (contains.lower() in l.lower()) != exclude) or "no lines match"


@cap("Pick one column out of text separated by spaces, commas or tabs.", "b\nd", text="a b\nc d", column=2)
def pick_column(text: str, column: int, separator: str = ""):
    o = []
    for l in lines(text):
        p = l.split(separator) if separator else re.split(r"[,\t]|\s+", l.strip())
        if len(p) >= column:
            o.append(p[column - 1].strip())
    return "\n".join(o)


@cap("Line columns up neatly.", "a    1", text="a,1\nbbb,2")
def align_columns(text: str, separator: str = ","):
    r = [[c.strip() for c in l.split(separator)] for l in lines(text) if l.strip()]
    n = max(map(len, r))
    w = [max(len(x[i]) if i < len(x) else 0 for x in r) for i in range(n)]
    return "\n".join("  ".join(c.ljust(w[i]) for i, c in enumerate(x)).rstrip() for x in r)


@cap("Add something to the start and end of every line.", "'a',", text="a\nb", before="'", after="',")
def wrap_lines(text: str, before: str = "", after: str = ""):
    return "\n".join(before + l + after for l in lines(text))


@cap("Put text in a box.", "| hi |", text="hi")
def text_box(text: str):
    l = lines(text)
    w = max(map(len, l))
    b = "+" + "-" * (w + 2) + "+"
    return "\n".join([b] + [f"| {x.ljust(w)} |" for x in l] + [b])


@cap("Centre or right-align lines to a width.", "  hi", text="hi", width=6)
def align_text(text: str, width: int = 60, side: str = "centre"):
    return "\n".join(l.strip().rjust(width) if side.startswith("r") else l.strip().center(width).rstrip() for l in lines(text))


@cap("Cut text to a length without chopping a word in half.", "The quick…", text="The quick brown fox", length=12)
def truncate_text(text: str, length: int):
    return text if len(text) <= length else text[:length].rsplit(" ", 1)[0].rstrip(" ,.;:") + "…"


@cap("The first few sentences of a text.", "One. Two.", text="One. Two. Three.", count=2)
def first_sentences(text: str, count: int = 3):
    return " ".join(S(text)[:count])


@cap("Split text into numbered sentences.", "2. Go now.", text="Stop here. Go now.")
def split_sentences(text: str):
    return "\n".join(f"{i}. {s}" for i, s in enumerate(S(text), 1))


@cap("Split long text into parts that fit a limit, such as a tweet thread or SMS.", "1/3", text="one two three four", limit=14)
def split_into_messages(text: str, limit: int = 280):
    p = textwrap.wrap(text, max(5, limit - 6), break_long_words=True)
    return "\n---\n".join(f"{x} {i}/{len(p)}" for i, x in enumerate(p, 1))


@cap("Everything inside quotation marks.", "hello", text='She said "hello" twice')
def extract_quotes(text: str):
    return re.findall(r"[\"“]([^\"”]+)[\"”]", text) or "nothing is quoted"


@cap("Everything inside brackets.", "see note", text="It works (see note)")
def extract_brackets(text: str):
    return re.findall(r"\(([^()]+)\)|\[([^\[\]]+)\]", text) and [a or b for a, b in re.findall(r"\(([^()]+)\)|\[([^\[\]]+)\]", text)] or "no brackets"


@cap("Text between two markers.", "42", text="id=42;", after="id=", before=";")
def extract_between(text: str, after: str, before: str):
    return re.findall(re.escape(after) + r"(.*?)" + re.escape(before), text, re.S) or "not found"


@cap("Names of people, places and organisations: runs of capitalised words.", "Ada Lovelace", text="Yesterday Ada Lovelace met Charles Babbage in London.")
def extract_names(text: str):
    c = Counter()
    for s in S(text):
        for m in re.finditer(r"\b[A-Z][a-z'’]+(?:\s+(?:of|the|de|van|bin)?\s*[A-Z][a-z'’]+)*", s):
            if m.start() or len(m[0].split()) > 1:
                c[re.sub(r"^(?:Yesterday|Today|Tomorrow|The|When|After|Before|But|And|In|On|At)\s+", "", m[0])] += 1
    return [f"{n} ({k})" if k > 1 else n for n, k in c.most_common(40)] or "none found"


@cap("Sums of money in a text, in any common currency.", "₹1,500", text="It cost ₹1,500 and $20")
def extract_money(text: str):
    return re.findall(r"(?:₹|\$|€|£|Rs\.?|INR|USD)\s?\d[\d,]*(?:\.\d+)?(?:\s?(?:lakh|crore|k|m|million|billion))?", text, re.I) or "none"


@cap("Hashtags and @mentions in a text.", "#jan", text="built #jan with @asha")
def extract_tags(text: str):
    return re.findall(r"(?<!\w)[#@]\w+", text) or "none"


@cap("Questions asked in a text.", "Is it done?", text="Fine. Is it done? Yes.")
def extract_questions(text: str):
    return [s for s in S(text) if s.endswith("?")] or "no questions"


@cap("Likely action items in notes or a message: who has to do what.", "send the report", text="Good chat. Asha will send the report. We need to book a room.")
def extract_action_items(text: str):
    r = r"\b(will|need(?:s)? to|must|should|have to|has to|please|todo|to do|action|deadline|by (?:mon|tue|wed|thu|fri|sat|sun|tomorrow|tonight|eod))\b"
    return [f"- {s}" for l in lines(text) for s in S(l) if re.search(r, s, re.I)] or "nothing that reads like an action"


@cap("Definitions in notes: 'X is ...', 'X: ...', 'X - ...', ready for flashcards.", "Osmosis | the movement of water", text="Osmosis is the movement of water.")
def extract_definitions(text: str):
    o = []
    for l in lines(text):
        for s in [l] if re.match(r"\s*[-*]?\s*[\w ]{2,40}\s*(?::| [-–] )", l) else S(l):
            m = re.match(r"\s*[-*]?\s*(?:The |An? )?([A-Z][\w' -]{1,45}?)\s*(?::| [-–] |\bis defined as\b|\bmeans\b|\brefers to\b|\bis\b|\bare\b)\s+(.{8,})", s)
            if m:
                o.append(f"{m[1]} | {m[2].rstrip('.')}")
    return o or "no definitions found"


@cap("The words that matter most in a text, against how common they are generally.", "photosynthesis", text="Photosynthesis makes glucose. Photosynthesis needs light and chlorophyll.")
def key_terms(text: str, count: int = 12):
    from ..brain.toolselect import STOP
    w = [x.lower() for x in W(text) if len(x) > 3 and x.lower() not in STOP]
    c = Counter(w)
    big = Counter(f"{a} {b}" for a, b in zip(w, w[1:]))
    s = {k: n * (1 + len(k) / 12) for k, n in c.items()}
    s.update({k: n * 2.4 for k, n in big.items() if n > 1})
    return [k for k, _ in sorted(s.items(), key=lambda t: -t[1])[:count]]


@cap("Summary made of a text's own most central sentences.", "Water", text="Water boils at 100 degrees. Cats are nice. Water freezes at zero degrees. Water covers most of the planet and water is vital.", sentences=2)
def key_sentences(text: str, sentences: int = 3):
    from ..brain.toolselect import STOP
    s = S(text)
    f = Counter(w.lower() for w in W(text) if w.lower() not in STOP and len(w) > 2)
    sc = [(sum(f[w.lower()] for w in W(x)) / (len(W(x)) + 4)**.6 + (.5 if i == 0 else 0), i) for i, x in enumerate(s)]
    return " ".join(s[i] for i in sorted(i for _, i in sorted(sc, reverse=True)[:sentences]))


@cap("Writing problems: long sentences, passive voice, weak words, repeats and adverbs.", "passive", text="The ball was kicked by him. It is very very good.")
def writing_check(text: str):
    o = []
    for i, s in enumerate(S(text), 1):
        n = len(W(s))
        if n > 28:
            o.append(f"sentence {i}: {n} words long")
        m = re.search(r"\b(am|is|are|was|were|been|being|be)\s+(\w+(?:ed|en|wn|nt|ught))\b", s)
        if m:
            o.append(f"sentence {i}: passive ({m[0]})")
        for m in re.finditer(r"\b(\w+)\s+\1\b", s, re.I):
            o.append(f"sentence {i}: '{m[1]}' twice in a row")
    c = Counter(x.lower() for x in re.findall(r"\b(?:very|really|quite|just|actually|basically|literally|simply|somewhat|rather|perhaps|things?|stuff|got|nice|good|bad)\b", text, re.I))
    if c:
        o.append("weak words: " + ", ".join(f"{k} ({n})" for k, n in c.most_common()))
    a = Counter(x.lower() for x in re.findall(r"\b\w{3,}ly\b", text) if x.lower() not in ("only", "family", "reply", "apply", "early", "daily", "july", "supply", "likely"))
    if a:
        o.append("adverbs: " + ", ".join(a))
    st = [W(s)[0].lower() for s in S(text) if W(s)]
    o += [f"three sentences in a row start with '{x}'" for x, y, z in zip(st, st[1:], st[2:]) if x == y == z][:3]
    return o or "nothing stands out"


@cap("Wordy phrases and what to write instead.", "because", text="We stopped due to the fact that it rained.")
def cut_wordiness(text: str):
    r = {"due to the fact that": "because", "in order to": "to", "at this point in time": "now", "in the event that": "if", "a large number of": "many", "has the ability to": "can", "with regard to": "about", "in spite of the fact that": "although", "on a daily basis": "daily", "prior to": "before", "subsequent to": "after", "it is important to note that": "", "the reason why is that": "because", "for the purpose of": "for", "in close proximity to": "near", "make a decision": "decide", "utilize": "use", "utilise": "use", "a majority of": "most", "end result": "result", "past history": "history", "each and every": "every", "completely eliminate": "eliminate", "in my opinion": "", "at the end of the day": ""}
    n, t = [], text
    for k, v in r.items():
        if re.search(rf"\b{k}\b", t, re.I):
            n.append(f"'{k}' -> '{v or '(cut)'}'")
            t = re.sub(rf"\b{k}\b,?\s*", v + (" " if v else ""), t, flags=re.I)
    t = re.sub(r"(^|[.!?]\s+)([a-z])", lambda m: m[1] + m[2].upper(), t).strip()
    return "\n".join(n) + "\n\n" + t if n else "nothing wordy found"


@cap("Contractions expanded for formal writing, or made for casual writing.", "I do not think it is", text="I don't think it's")
def change_contractions(text: str, casual: bool = False):
    p = [("won't", "will not"), ("can't", "cannot"), ("shan't", "shall not"), ("n't", " not"), ("'re", " are"), ("'ve", " have"), ("'ll", " will"), ("'m", " am"), ("let's", "let us")]
    t = text.replace("’", "'")
    if casual:
        for a, b in (("do not", "don't"), ("does not", "doesn't"), ("did not", "didn't"), ("is not", "isn't"), ("are not", "aren't"), ("was not", "wasn't"), ("cannot", "can't"), ("will not", "won't"), ("I am", "I'm"), ("it is", "it's"), ("It is", "It's"), ("we are", "we're"), ("you are", "you're"), ("they are", "they're"), ("I have", "I've"), ("I will", "I'll")):
            t = re.sub(rf"\b{a}\b", b, t)
        return t
    for a, b in p:
        t = re.sub(re.escape(a) + r"\b", b, t, flags=re.I)
    return re.sub(r"\b(it|he|she|that|what|there|here|who|where)'s\b", r"\1 is", t, flags=re.I)


@cap("British spellings from American, or the reverse.", "colour", text="color")
def uk_us_spelling(text: str, to_us: bool = False):
    p = "colour color|favour favor|flavour flavor|honour honor|labour labor|neighbour neighbor|behaviour behavior|humour humor|centre center|metre meter|litre liter|theatre theater|fibre fiber|defence defense|licence license|offence offense|organise organize|organisation organization|realise realize|recognise recognize|analyse analyze|apologise apologize|summarise summarize|emphasise emphasize|travelling traveling|travelled traveled|cancelled canceled|modelling modeling|jewellery jewelry|programme program|catalogue catalog|dialogue dialog|grey gray|tyre tire|aluminium aluminum|maths math|plough plow|sceptical skeptical|enrol enroll|fulfil fulfill|skilful skillful|ageing aging|cheque check|sulphur sulfur"
    for x in p.split("|"):
        a, b = x.split() if to_us else x.split()[::-1]
        if a in ("check", "program", "meter", "license", "tire", "dialog") and not to_us:
            continue
        text = re.sub(rf"\b{a}(?=s?\b|ed\b|ing\b|ful\b|ite\b|able\b)", lambda m: b.capitalize() if m[0][0].isupper() else b, text, flags=re.I)
    return text


@cap("Swap I/you/he/she viewpoint in a passage.", "He said he lost his bag", text="I said I lost my bag", to="he")
def change_viewpoint(text: str, to: str = "he"):
    m = {"he": ("he", "him", "his", "his", "himself", "was", "is", "has"), "she": ("she", "her", "her", "hers", "herself", "was", "is", "has"), "they": ("they", "them", "their", "theirs", "themselves", "were", "are", "have"), "you": ("you", "you", "your", "yours", "yourself", "were", "are", "have")}.get(to)
    if not m:
        raise Bad("change to he, she, they or you")
    for a, b in ((r"\bI am\b|\bI'm\b", f"{m[0]} {m[6]}"), (r"\bI was\b", f"{m[0]} {m[5]}"), (r"\bI have\b|\bI've\b", f"{m[0]} {m[7]}"), (r"\bI\b", m[0]), (r"\bme\b", m[1]), (r"\bmy\b", m[2]), (r"\bmine\b", m[3]), (r"\bmyself\b", m[4])):
        text = re.sub(a, b, text)
    return re.sub(r"(^|[.!?]\s+)([a-z])", lambda x: x[1] + x[2].upper(), text)


@cap("Words used too often close together.", "result", text="The result was a good result because the result held.")
def repeated_words(text: str, within: int = 12):
    from ..brain.toolselect import STOP
    w = [x.lower() for x in W(text)]
    c, last = Counter(), {}
    for i, x in enumerate(w):
        if len(x) > 3 and x not in STOP:
            if x in last and i - last[x] <= within:
                c[x] += 1
            last[x] = i
    return [f"{k} ({n + 1} times close together)" for k, n in c.most_common(20)] or "no close repeats"


@cap("Spread of sentence lengths, to see whether the rhythm is flat.", "shortest", text="Go. This one is a little longer than that. Stop now.")
def sentence_rhythm(text: str):
    n = [len(W(s)) for s in S(text)]
    if not n:
        raise Bad("there are no sentences")
    sp = max(n) - min(n)
    return "\n".join(f"{i:>3} {'#' * min(k, 60)} {k}" for i, k in enumerate(n[:60], 1)) + f"\naverage {sum(n) / len(n):.1f}, shortest {min(n)}, longest {max(n)}" + (" - very even; vary it" if len(n) > 4 and sp < 6 else "")


@cap("How alike two texts are, and the runs of words they share. For checking originality.", "shared", first="the quick brown fox jumps over", second="a quick brown fox jumps high")
def text_similarity(first: str, second: str):
    a, b = [x.lower() for x in W(first)], [x.lower() for x in W(second)]
    from difflib import SequenceMatcher
    m = SequenceMatcher(None, a, b, autojunk=False)
    r = sorted((x for x in m.get_matching_blocks() if x.size >= 4), key=lambda x: -x.size)[:12]
    return f"{m.ratio():.0%} alike word for word, {len(set(a) & set(b)) / max(1, len(set(a) | set(b))):.0%} of the vocabulary shared" + ("\nshared runs:\n" + "\n".join("  " + " ".join(a[x.a:x.a + x.size]) for x in r) if r else "")


@cap("How rich the vocabulary is, and the longest words.", "distinct", text="the cat and the dog")
def vocabulary_richness(text: str):
    w = [x.lower() for x in W(text)]
    u = set(w)
    return f"{len(w)} words, {len(u)} distinct ({len(u) / len(w):.0%}), used once: {sum(1 for v in Counter(w).values() if v == 1)}\nlongest: {', '.join(sorted(u, key=lambda x: (-len(x), x))[:8])}\naverage length {sum(map(len, w)) / len(w):.1f} letters"


@cap("The tone of a text: how positive or negative it reads, and which words did it.", "positive", text="I love this, it is wonderful and helpful.")
def text_tone(text: str):
    P = set("good great love lovely excellent wonderful amazing happy glad helpful best better beautiful brilliant enjoy enjoyed nice perfect pleased thanks thank fantastic impressive easy fast win success successful safe strong clear kind fun recommend".split())
    N = set("bad worst worse hate awful terrible horrible sad angry annoying annoyed broken slow poor problem problems fail failed failure error wrong useless waste difficult hard ugly disappointed disappointing unfair danger dangerous confusing late never lost pain rude".split())
    w = [x.lower() for x in W(text)]
    s, h = 0, []
    for i, x in enumerate(w):
        k = 1 if x in P else -1 if x in N else 0
        if k:
            if set(w[max(0, i - 3):i]) & {"not", "no", "never", "don't", "isn't", "wasn't", "hardly", "without"}:
                k = -k
            s += k
            h.append(("+" if k > 0 else "-") + x)
    v = s / max(1, len(h))
    return f"{'positive' if v > .2 else 'negative' if v < -.2 else 'neutral or mixed'} ({s:+d} from {len(h)} words)\n{' '.join(h[:30])}"


@cap("Table of contents from markdown headings, with links.", "- [One](#one)", markdown="# One\n## Two")
def markdown_toc(markdown: str):
    o, code = [], False
    for l in lines(markdown):
        code ^= l.startswith("```")
        m = re.match(r"(#{1,6})\s+(.+)", l)
        if m and not code:
            o.append(f"{'  ' * (len(m[1]) - 1)}- [{m[2]}](#{re.sub(r'[^a-z0-9 -]', '', m[2].lower()).replace(' ', '-')})")
    return "\n".join(o) or "no headings"


@cap("Markdown checklist from lines, or progress through an existing one.", "- [ ] b", text="a\nb")
def markdown_checklist(text: str):
    d = re.findall(r"- \[([ xX])\]", text)
    return f"{sum(x != ' ' for x in d)} of {len(d)} done\nleft:\n" + "\n".join(l for l in lines(text) if "- [ ]" in l) if d else "\n".join(f"- [ ] {x}" for x in items(text))


@cap("Move every markdown heading up or down a level.", "## One", markdown="# One", by=1)
def shift_headings(markdown: str, by: int = 1):
    return re.sub(r"^(#{1,6})(?=\s)", lambda m: "#" * max(1, min(6, len(m[1]) + by)), markdown, flags=re.M)


@cap("Fix a table pasted from a spreadsheet into a markdown table.", "| a | b |", text="a\tb\n1\t2")
def spreadsheet_to_markdown(text: str):
    r = [[c.strip().replace("|", "\\|") for c in l.split("\t")] for l in lines(text) if l.strip()]
    n = max(map(len, r))
    r = [x + [""] * (n - len(x)) for x in r]
    f = lambda x: "| " + " | ".join(x) + " |"
    return "\n".join([f(r[0]), "|" + " --- |" * n] + [f(x) for x in r[1:]])


@cap("A markdown table back to tab-separated text for a spreadsheet.", "a\tb", markdown="| a | b |\n|---|---|\n| 1 | 2 |")
def markdown_to_spreadsheet(markdown: str):
    return "\n".join("\t".join(c.strip() for c in l.strip().strip("|").split("|")) for l in lines(markdown) if "|" in l and not re.fullmatch(r"[\s|:-]+", l))


@cap("Subtitles or a transcript with the timestamps taken out.", "Hello there", text="1\n00:00:01,000 --> 00:00:02,000\nHello there")
def strip_timestamps(text: str):
    o = [re.sub(r"^\s*[\[(]?\d{1,2}:\d{2}(?::\d{2})?(?:[.,]\d+)?[\])]?\s*[-–]?\s*", "", l) for l in lines(text) if not re.fullmatch(r"\s*\d+\s*", l) and "-->" not in l and l.strip() != "WEBVTT"]
    return " ".join(" ".join(OrderedDict.fromkeys(x.strip() for x in o if x.strip())).split())


@cap("Shift every subtitle by some seconds, forwards or back.", "00:00:03,500", srt="1\n00:00:01,000 --> 00:00:02,000\nHi", seconds=2.5)
def shift_subtitles(srt: str, seconds: float):
    def f(m):
        t = max(0, (int(m[1]) * 3600 + int(m[2]) * 60 + int(m[3])) * 1000 + int(m[4]) + round(seconds * 1000))
        return f"{t // 3600000:02d}:{t // 60000 % 60:02d}:{t // 1000 % 60:02d}{m[0][8]}{t % 1000:03d}"
    return re.sub(r"(\d{2}):(\d{2}):(\d{2})[,.](\d{3})", f, srt)


@cap("Clean up a pasted chat export into who said what, with counts.", "Asha: 1", text="12/12/24, 9:00 pm - Asha: hello\n12/12/24, 9:01 pm - Jan: hi")
def chat_export_stats(text: str):
    c, w = Counter(), Counter()
    for l in lines(text):
        m = re.match(r"\[?\d{1,2}/\d{1,2}/\d{2,4},?\s+\d{1,2}:\d{2}.*?\]?\s*(?:-\s*)?([^:]{1,40}):\s(.*)", l)
        if m:
            c[m[1].strip()] += 1
            w[m[1].strip()] += len(m[2].split())
    return "\n".join(f"{n}: {k} messages, {w[n]} words" for n, k in c.most_common()) or "that does not look like a chat export"


@cap("The quoted replies and signature stripped off an email.", "See you then.", text="See you then.\n\nOn Mon, X wrote:\n> old\n> text")
def clean_email(text: str):
    o = []
    for l in lines(text):
        if re.match(r"(On .+ wrote:|-{2,}\s*Original Message|From: .+@|_{10,}|-- ?$|Sent from my )", l):
            break
        if not l.startswith(">"):
            o.append(l)
    return "\n".join(o).strip()


@cap("Blank out names you list, emails, phones and numbers before sharing text.", "[EMAIL]", text="Mail asha@x.com or 98765 43210", names="Asha")
def redact_text(text: str, names: str = ""):
    t = re.sub(r"[\w.+-]+@[\w-]+\.[\w.]+", "[EMAIL]", text)
    t = re.sub(r"(?<!\d)(?:\+?\d{1,3}[ -]?)?\d{5}[ -]?\d{5}(?!\d)", "[PHONE]", t)
    t = re.sub(r"\b\d{4}[ -]?\d{4}[ -]?\d{4}(?:[ -]?\d{4})?\b", "[NUMBER]", t)
    t = re.sub(r"\b[A-Z]{5}\d{4}[A-Z]\b", "[PAN]", t)
    for n in items(names) if names else []:
        t = re.sub(rf"\b{re.escape(n)}\b", "[NAME]", t, flags=re.I)
    return t


@cap("Replace several words at once: 'cat=dog, red=blue'.", "a blue dog", text="a red cat", swaps="cat=dog, red=blue")
def replace_many(text: str, swaps: str):
    m = dict(x.split("=", 1) for x in items(swaps))
    return re.sub("|".join(re.escape(k) for k in sorted(m, key=len, reverse=True)), lambda x: m[x[0]], text)


@cap("Citation for a book or web page in APA, MLA or Harvard style.", "Orwell, G. (1949).", author="George Orwell", title="1984", year="1949", publisher="Secker & Warburg")
def make_citation(author: str, title: str, year: str, publisher: str = "", url: str = "", style: str = "apa"):
    *f, l = author.split()
    i = " ".join(x[0] + "." for x in f)
    e = (f" {publisher}." if publisher else "") + (f" {url}" if url else "")
    s = style.lower()
    if s == "mla":
        return f"{l}, {' '.join(f)}. {title}.{e.rstrip('.')}, {year}."
    if s.startswith("h"):
        return f"{l}, {i} {year}, {title},{e}"
    return f"{l}, {i} ({year}). {title}.{e}"


@cap("Initials and an acronym from a phrase.", "ICSE", phrase="Indian Certificate of Secondary Education")
def make_acronym(phrase: str):
    return "".join(w[0].upper() for w in W(phrase) if w.lower() not in SMALL)


@cap("The plural of a word, or several.", "children, boxes, cities", words="child, box, city")
def pluralise(words: str):
    ir = dict(x.split(":") for x in "child:children man:men woman:women foot:feet tooth:teeth goose:geese mouse:mice person:people ox:oxen sheep:sheep fish:fish deer:deer series:series species:species cactus:cacti analysis:analyses crisis:crises thesis:theses datum:data criterion:criteria phenomenon:phenomena leaf:leaves knife:knives life:lives wife:wives half:halves wolf:wolves shelf:shelves loaf:loaves thief:thieves potato:potatoes tomato:tomatoes hero:heroes echo:echoes index:indices matrix:matrices".split())

    def p(w):
        if w.lower() in ir:
            return ir[w.lower()]
        if re.search(r"(s|x|z|ch|sh)$", w):
            return w + "es"
        return w[:-1] + "ies" if re.search(r"[^aeiou]y$", w) else w + "s"
    return ", ".join(p(w) for w in items(words))


@cap("'A' or 'an' for a word, by how it sounds.", "an hour", word="hour")
def a_or_an(word: str):
    w = word.lower()
    v = w[0] in "aeiou" and not re.match(r"(uni([^n]|$)|use|user|usu|euro|one|once|ewe|eu)", w) or re.match(r"(hour|honest|honou?r|heir)", w)
    if word.isupper() and len(word) > 1:
        v = word[0] in "AEFHILMNORSX"
    return f"{'an' if v else 'a'} {word}"


@cap("Ordinal form of a number.", "23rd", number=23)
def ordinal(number: int):
    return f"{number}{'th' if number % 100 in (11, 12, 13) else {1: 'st', 2: 'nd', 3: 'rd'}.get(number % 10, 'th')}"


@cap("Common mix-ups in a text: their/there, its/it's, then/than, loose/lose and so on.", "than", text="She is taller then me.")
def confused_words(text: str):
    r = [(r"\b(\w+er|more|less|rather|other)\s+then\b", "'than' for comparing, 'then' for time"), (r"\bits\s+(a|an|the|not|been|going|very|so)\b", "'it's' = it is"), (r"\bit's\s+(own|name|size|colour|color|tail)\b", "'its' = belonging to it"), (r"\byour\s+(a|an|the|welcome|going|not|right|wrong)\b", "'you're' = you are"), (r"\btheir\s+(is|are|was|were)\b", "'there is/are'"), (r"\bthere\s+(own|house|car|names?|friends?|parents?)\b", "'their' = belonging to them"), (r"\bloose\s+(the|my|your|a|weight|money|it)\b", "'lose' = stop having"), (r"\b(should|could|would|must|might)\s+of\b", "'have', not 'of'"), (r"\balot\b", "'a lot' is two words"), (r"\beffect\s+(me|you|him|her|us|them|the)\b", "'affect' is usually the verb"), (r"\bthe\s+affects?\b", "'effect' is usually the noun"), (r"\bless\s+(people|items|students|days|mistakes)\b", "'fewer' for things you can count"), (r"\bbetween\s+you\s+and\s+I\b", "'between you and me'"), (r"\bdefinately|\bseperate|\brecieve|\boccured|\buntill|\bwich\b|\bteh\b", "misspelling")]
    return [f"'{m[0]}': {w}" for p, w in r for m in re.finditer(p, text, re.I)] or "no common mix-ups found"
