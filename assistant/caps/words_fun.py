"""Ciphers, word games, and things to play with."""
import re
import secrets
import string
from collections import Counter

from .core import Bad, cap, group, items, lines, num, nums

group("words and games")
R = secrets.SystemRandom()


@cap("Caesar cipher. Use a negative shift to undo it.", "Khoor", text="Hello", shift=3)
def caesar_cipher(text: str, shift: int):
    f = lambda c, b: chr((ord(c) - b + shift) % 26 + b)
    return "".join(f(c, 65) if "A" <= c <= "Z" else f(c, 97) if "a" <= c <= "z" else c for c in text)


@cap("Break a Caesar cipher without knowing the shift.", "the enemy attacks at dawn", text="wkh hqhpb dwwdfnv dw gdzq")
def break_caesar(text: str):
    fr = dict(zip("etaoinshrdlcumwfgypbvkjxqz", (12.7, 9.1, 8.2, 7.5, 7, 6.7, 6.3, 6.1, 6, 4.3, 4, 2.8, 2.8, 2.4, 2.4, 2.2, 2, 2, 1.9, 1.5, 1, .8, .15, .15, .1, .07)))
    common = {"the", "and", "at", "is", "to", "of", "in", "a", "it", "you", "that", "for", "on", "with", "as", "are", "this", "be", "we", "me"}

    def sc(t):
        l = [c for c in t.lower() if c.isalpha()]
        return sum(fr[c] for c in l if c in fr) / max(1, len(l)) + 3 * sum(w in common for w in re.findall("[a-z]+", t.lower()))
    k = max(range(26), key=lambda s: sc(caesar_cipher(text, -s)))
    return f"{caesar_cipher(text, -k)}\n(shift {k})"


@cap("Vigenere cipher with a keyword, to write or read.", "Rijvs", text="Hello", key="key")
def vigenere_cipher(text: str, key: str, decode: bool = False):
    k = [ord(c) - 97 for c in key.lower() if c.isalpha()]
    if not k:
        raise Bad("the key needs letters")
    o, i = [], 0
    for c in text:
        if c.isascii() and c.isalpha():
            o.append(caesar_cipher(c, -k[i % len(k)] if decode else k[i % len(k)]))
            i += 1
        else:
            o.append(c)
    return "".join(o)


@cap("Atbash: A becomes Z, B becomes Y. The same step undoes it.", "Svool", text="Hello")
def atbash_cipher(text: str):
    a, b = string.ascii_lowercase, string.ascii_uppercase
    return text.translate(str.maketrans(a + b, a[::-1] + b[::-1]))


@cap("Rail fence cipher.", "HOLELWRDLO", text="HELLOWORLD", rails=3)
def rail_fence_cipher(text: str, rails: int, decode: bool = False):
    if rails < 2:
        raise Bad("use two rails or more")
    p = list(range(rails)) + list(range(rails - 2, 0, -1))
    o = sorted(range(len(text)), key=lambda i: (p[i % len(p)], i))
    if not decode:
        return "".join(text[i] for i in o)
    r = [""] * len(text)
    for c, i in zip(text, o):
        r[i] = c
    return "".join(r)


@cap("Letters as numbers, A=1 to Z=26, and back.", "8 5 12 12 15", text="hello")
def letters_to_numbers(text: str):
    if re.fullmatch(r"[\d\s,-]+", text):
        return "".join(chr(int(n) + 64) if 1 <= int(n) <= 26 else "?" for n in re.findall(r"\d+", text))
    return " ".join(str(ord(c) - 64) for c in text.upper() if "A" <= c <= "Z")


@cap("Text to binary and back.", "01001000 01101001", text="Hi")
def text_to_binary(text: str):
    if re.fullmatch(r"[01\s]+", text):
        b = re.sub(r"\s", "", text)
        return bytes(int(b[i:i + 8], 2) for i in range(0, len(b) // 8 * 8, 8)).decode("utf-8", "replace")
    return " ".join(f"{x:08b}" for x in text.encode())


@cap("NATO phonetic spelling, for reading things out on a phone.", "Juliett Alfa November", text="JAN")
def nato_spelling(text: str):
    n = dict(zip(string.ascii_uppercase + string.digits, "Alfa Bravo Charlie Delta Echo Foxtrot Golf Hotel India Juliett Kilo Lima Mike November Oscar Papa Quebec Romeo Sierra Tango Uniform Victor Whiskey X-ray Yankee Zulu Zero One Two Three Four Five Six Seven Eight Nine".split()))
    return " ".join(n.get(c, "(space)" if c == " " else c) for c in text.upper())


@cap("Pig Latin.", "ellohay", text="hello")
def pig_latin(text: str):
    def f(m):
        w = m[0]
        k = re.match(r"(?:qu|[^aeiouAEIOU])*", w).end()
        r = w[k:] + w[:k].lower() + ("ay" if k else "way")
        return r.capitalize() if w[0].isupper() else r
    return re.sub(r"[A-Za-z]+", f, text)


@cap("Whether two phrases are anagrams.", "yes", first="Listen", second="Silent")
def are_anagrams(first: str, second: str):
    k = lambda s: Counter(c for c in s.lower() if c.isalnum())
    a, b = k(first), k(second)
    return "yes" if a == b else f"no - left over: {''.join((a - b).elements())} against {''.join((b - a).elements())}"


@cap("Whether something reads the same backwards, and the longest part that does.", "yes", text="A man, a plan, a canal: Panama")
def is_palindrome(text: str):
    s = re.sub(r"[^a-z0-9]", "", text.lower())
    if s == s[::-1]:
        return "yes"
    b = ""
    for i in range(len(s)):
        for j in (i, i + 1):
            l, r = i, j
            while l >= 0 and r < len(s) and s[l] == s[r]:
                l, r = l - 1, r + 1
            b = max(b, s[l + 1:r], key=len)
    return f"no - the longest part that does is '{b}'"


@cap("How often each letter appears, as bars.", "l", text="hello")
def letter_frequency(text: str):
    c = Counter(x for x in text.lower() if x.isalpha())
    n = sum(c.values()) or 1
    return "\n".join(f"{k} {'#' * max(1, round(v / n * 60))} {v} ({v / n:.0%})" for k, v in c.most_common())


def syl(w):
    w = re.sub(r"[^a-z]", "", w.lower())
    if not w:
        return 0
    n = len(re.findall(r"[aeiouy]+", w))
    if w.endswith("e") and not re.search(r"[^aeiouy]le$", w) and n > 1:
        n -= 1
    if re.search(r"[^td]ed$", w) and n > 1:
        n -= 1
    return max(1, n)


@cap("Syllables in each line, for checking metre or song lyrics.", "2  water", text="water")
def count_syllables(text: str):
    return "\n".join(f"{sum(syl(w) for w in l.split())}  {l}" for l in lines(text) if l.strip())


@cap("Check a haiku's 5-7-5 pattern.", "yes", text="An old silent pond\nA frog jumps into the pond\nSplash silence again")
def check_haiku(text: str):
    n = [sum(syl(w) for w in l.split()) for l in lines(text) if l.strip()]
    return ("yes" if n == [5, 7, 5] else "not quite") + f" - {'-'.join(map(str, n))}"


@cap("The rhyme scheme of a poem, by how line endings look and sound.", "ABAB", text="The cat\nThe dog\nThe hat\nThe log")
def rhyme_scheme(text: str):
    k, o = {}, ""
    for l in lines(text):
        w = re.findall(r"[a-z]+", l.lower())
        if not w:
            o += " "
            continue
        m = re.search(r"[aeiouy]+[^aeiouy]*e?$", w[-1])
        e = re.sub(r"(ight|ite)$", "ite", m[0] if m else w[-1][-2:])
        e = {"ay": "ey", "ea": "ee", "y": "i", "igh": "i"}.get(e, e)
        k.setdefault(e, chr(65 + len(k) % 26))
        o += k[e]
    return o.strip()


@cap("Words hidden inside a word, using a list you give.", "art, tar", letters="art", words="art, tar, dog")
def words_from_letters(letters: str, words: str):
    c = Counter(letters.lower())
    return [w for w in items(words) if not Counter(w.lower()) - c] or "none of them"


@cap("Words from a list that fit a pattern, with ? or _ for unknown letters.", "crane", pattern="cr?ne", words="crane, crate, brine")
def match_word_pattern(pattern: str, words: str):
    r = re.compile("".join("." if c in "?_" else re.escape(c) for c in pattern.lower()))
    return [w for w in items(words) if r.fullmatch(w.lower())] or "nothing fits"


@cap("Score a Wordle-style guess: G right place, Y wrong place, - absent.", "GG--G", guess="crane", answer="crude")
def score_word_guess(guess: str, answer: str):
    g, a = guess.lower(), answer.lower()
    if len(g) != len(a):
        raise Bad("both words need the same length")
    left = Counter(y for x, y in zip(g, a) if x != y)
    o = []
    for x, y in zip(g, a):
        if x == y:
            o.append("G")
        elif left[x]:
            left[x] -= 1
            o.append("Y")
        else:
            o.append("-")
    return "".join(o)


@cap("Scrabble score of a word.", 22, word="quiz")
def scrabble_score(word: str):
    v = {c: p for p, s in ((1, "aeioulnstr"), (2, "dg"), (3, "bcmp"), (4, "fhvwy"), (5, "k"), (8, "jx"), (10, "qz")) for c in s}
    return sum(v.get(c, 0) for c in word.lower())


@cap("Make a word-search grid from your own words, with the answers.", "answers", words="cat, dog, bird", size=10)
def make_word_search(words: str, size: int = 12):
    w = [re.sub(r"[^A-Z]", "", x.upper()) for x in items(words)]
    w = [x for x in w if x][:40]
    if not w or max(map(len, w)) > 40:
        raise Bad("give up to 40 words in English letters, none over 40 letters")
    n = max(min(size, 40), max(map(len, w)))
    for _ in range(200):
        g, an, ok = [[""] * n for _ in range(n)], [], True
        for x in sorted(w, key=len, reverse=True):
            for _ in range(300):
                d, e = R.choice([(0, 1), (1, 0), (1, 1), (-1, 1)])
                r, c = R.randrange(n), R.randrange(n)
                if not (0 <= r + d * (len(x) - 1) < n and c + e * (len(x) - 1) < n):
                    continue
                if all(g[r + d * i][c + e * i] in ("", ch) for i, ch in enumerate(x)):
                    for i, ch in enumerate(x):
                        g[r + d * i][c + e * i] = ch
                    an.append(f"{x}: row {r + 1}, column {c + 1}, going {'across' if not d else 'down' if not e else 'diagonally ' + ('down' if d > 0 else 'up')}")
                    break
            else:
                ok = False
                break
        if ok:
            break
    return "\n".join(" ".join(c or R.choice(string.ascii_uppercase) for c in r) for r in g) + "\n\nanswers\n" + "\n".join(an)


@cap("Solve a sudoku. 81 digits, 0 or . for blanks.", "534678912", grid="530070000600195000098000060800060003400803001700020006060000280000419005000080079")
def solve_sudoku(grid: str):
    g = [int(c) if c.isdigit() else 0 for c in re.sub(r"[^\d.]", "", grid)]
    if len(g) != 81:
        raise Bad(f"a sudoku has 81 squares; that has {len(g)}")
    R_, C, B = [0] * 9, [0] * 9, [0] * 9
    for i, v in enumerate(g):
        if v:
            b = 1 << v
            r, c, k = i // 9, i % 9, i // 27 * 3 + i % 9 // 3
            if (R_[r] | C[c] | B[k]) & b:
                raise Bad(f"{v} is repeated, so this one cannot be solved")
            R_[r] |= b
            C[c] |= b
            B[k] |= b
    steps = [0]

    def go():
        steps[0] += 1
        if steps[0] > 200000:
            raise Bad("that is taking too long; check the grid was typed correctly")
        best = None
        for i in range(81):
            if not g[i]:
                r, c, k = i // 9, i % 9, i // 27 * 3 + i % 9 // 3
                m = ~(R_[r] | C[c] | B[k]) & 1022
                n = bin(m).count("1")
                if best is None or n < best[0]:
                    best = (n, i, m, r, c, k)
                    if n <= 1:
                        break
        if best is None:
            return True
        _, i, m, r, c, k = best
        for v in range(1, 10):
            b = 1 << v
            if m & b:
                g[i] = v
                R_[r] |= b
                C[c] |= b
                B[k] |= b
                if go():
                    return True
                g[i] = 0
                R_[r] ^= b
                C[c] ^= b
                B[k] ^= b
        return False
    if not go():
        raise Bad("it has no solution")
    s = "".join(map(str, g))
    return "\n".join(s[i:i + 9] for i in range(0, 81, 9))


@cap("Best move at noughts and crosses. Board as 9 characters, - for empty.", "position 3", board="XX-OO----", player="X")
def tic_tac_toe_move(board: str, player: str = "X"):
    b, p = list(board.upper().replace("_", "-").replace(".", "-")), player.upper()
    if len(b) != 9:
        raise Bad("the board needs 9 characters")
    L = [(0, 1, 2), (3, 4, 5), (6, 7, 8), (0, 3, 6), (1, 4, 7), (2, 5, 8), (0, 4, 8), (2, 4, 6)]
    win = lambda: next((b[x] for x, y, z in L if b[x] != "-" and b[x] == b[y] == b[z]), None)

    def mm(t):
        w = win()
        if w:
            return (10 if w == p else -10), None
        if "-" not in b:
            return 0, None
        r = []
        for i in range(9):
            if b[i] == "-":
                b[i] = t
                r.append((mm("O" if t == "X" else "X")[0] * .9, i))
                b[i] = "-"
        return max(r) if t == p else min(r)
    s, m = mm(p)
    if m is None:
        raise Bad("the game is already over")
    b[m] = p
    return f"position {m + 1} ({'winning' if s > 0 else 'losing' if s < 0 else 'a draw with best play'})\n" + "\n".join(" ".join(b[i:i + 3]) for i in (0, 3, 6))


@cap("Reach a target number from given ones with + - * /, as in Countdown or 24.", "= 24", numbers="4 7 8 8", target=24)
def make_target_number(numbers: str, target: float):
    v = nums(numbers)
    if len(v) > 6:
        raise Bad("six numbers at most")
    best, seen, n = [1e18, ""], set(), [0]

    def go(s):
        for x, e in s:
            if abs(x - target) < best[0] - 1e-9:
                best[:] = [abs(x - target), e]
        k = tuple(sorted(round(x, 6) for x, _ in s))
        n[0] += 1
        if best[0] < 1e-9 or len(s) < 2 or k in seen or n[0] > 400000:
            return
        seen.add(k)
        for i in range(len(s)):
            for j in range(i + 1, len(s)):
                (a, p), (b, q) = s[i], s[j]
                r = [x for m, x in enumerate(s) if m not in (i, j)]
                o = [(a + b, f"({p} + {q})"), (a * b, f"({p} * {q})"), (a - b, f"({p} - {q})"), (b - a, f"({q} - {p})")]
                if b:
                    o.append((a / b, f"({p} / {q})"))
                if a:
                    o.append((b / a, f"({q} / {p})"))
                for x in o:
                    go(r + [x])
                    if best[0] < 1e-9:
                        return
    go([(x, num(x)) for x in v])
    e = best[1]
    return f"{e[1:-1] if e.startswith('(') else e} = {num(target)}" if best[0] < 1e-9 else f"cannot be made exactly; the closest is {e}, off by {num(best[0])}"


@cap("Roll any dice, such as 3d6+2.", lambda g: "total" in g, dice="3d6+2")
def roll_dice(dice: str):
    m = re.fullmatch(r"(\d*)d(\d+)\s*([+-]\s*\d+)?", dice.lower().strip())
    if not m or not 1 <= int(m[1] or 1) <= 200 or not 2 <= int(m[2]) <= 10000:
        raise Bad("write it like 2d6 or d20+3")
    r = [R.randint(1, int(m[2])) for _ in range(int(m[1] or 1))]
    k = int((m[3] or "0").replace(" ", ""))
    return f"{', '.join(map(str, r))}{f' {k:+d}' if k else ''} - total {sum(r) + k}"


@cap("Flip coins.", lambda g: "heads" in g, times=5)
def flip_coin(times: int = 1):
    if not 1 <= times <= 100000:
        raise Bad("between 1 and 100,000 times")
    h = sum(R.getrandbits(1) for _ in range(times))
    return ("heads" if h else "tails, not heads") if times == 1 else f"{h} heads, {times - h} tails"


@cap("Deal cards from a shuffled pack.", lambda g: len(g.split(", ")) == 5, count=5)
def draw_cards(count: int = 1):
    d = [r + s for s in "♠♥♦♣" for r in "A 2 3 4 5 6 7 8 9 10 J Q K".split()]
    return ", ".join(R.sample(d, max(1, min(count, 52))))


@cap("Split people into fair random teams.", lambda g: g.count("team") == 2, names="a, b, c, d", teams=2)
def random_teams(names: str, teams: int):
    v = items(names)
    R.shuffle(v)
    return "\n".join(f"team {i + 1}: {', '.join(v[i::teams])}" for i in range(teams))


@cap("Secret Santa pairs: nobody gets themselves.", lambda g: g.count("gives") == 3, names="a, b, c")
def secret_santa(names: str):
    v = items(names)
    if len(v) < 2:
        raise Bad("at least two people")
    R.shuffle(v)
    return "\n".join(sorted(f"{a} gives to {b}" for a, b in zip(v, v[1:] + v[:1])))


@cap("Round-robin fixtures so everybody plays everybody.", "round 3", teams="a, b, c, d")
def round_robin(teams: str):
    v = items(teams)
    if len(v) % 2:
        v.append("bye")
    o = []
    for r in range(len(v) - 1):
        o.append(f"round {r + 1}: " + ", ".join(f"{a} v {b}" for a, b in zip(v[:len(v) // 2], reversed(v[len(v) // 2:]))))
        v = [v[0], v[-1]] + v[1:-1]
    return "\n".join(o)


@cap("Knockout bracket with byes where they are needed.", "bye", teams="a, b, c")
def knockout_bracket(teams: str):
    v = items(teams)
    n = 1
    while n < len(v):
        n *= 2
    s = [0]
    while len(s) < n:
        s = [x for y in s for x in (y, 2 * len(s) - 1 - y)]
    p = [v[i] if i < len(v) else "bye" for i in s]
    return "\n".join(f"match {i // 2 + 1}: {p[i]} v {p[i + 1]}" for i in range(0, n, 2)) + f"\n{len(v) - 1} matches in all"


@cap("Settle up after a trip: who pays whom, from 'name amount' lines.", "b pays a 50", spent="a 100, b 0")
def settle_up(spent: str):
    p = {}
    for x in items(spent):
        m = re.match(r"(.+?)[\s:]+([\d.]+)$", x)
        if not m:
            raise Bad(f"write {x!r} as: name amount")
        p[m[1]] = p.get(m[1], 0) + float(m[2])
    a = sum(p.values()) / len(p)
    b = sorted((round(v - a, 2), k) for k, v in p.items())
    o = []
    i, j = 0, len(b) - 1
    b = [list(x) for x in b]
    while i < j:
        k = min(-b[i][0], b[j][0])
        if k > .005:
            o.append(f"{b[i][1]} pays {b[j][1]} {num(round(k, 2))}")
        b[i][0] += k
        b[j][0] -= k
        if b[i][0] > -.005:
            i += 1
        if b[j][0] < .005:
            j -= 1
    return f"{num(round(a, 2))} each\n" + ("\n".join(o) or "everyone is square")


@cap("Rank options by weighted scores. Rows 'option: scores', weights in the same order.", "1. B", options="A: 5 3; B: 4 9", weights="1 2")
def decision_matrix(options: str, weights: str = ""):
    r = []
    for x in re.split(r"[;\n]", options):
        if ":" in x:
            n, s = x.split(":", 1)
            s = nums(s)
            w = nums(weights) if weights else [1] * len(s)
            if len(w) != len(s):
                raise Bad(f"{n.strip()} has {len(s)} scores but there are {len(w)} weights")
            r.append((sum(a * b for a, b in zip(s, w)) / sum(w), n.strip()))
    r.sort(reverse=True)
    return "\n".join(f"{i}. {n} - {v:.2f}" for i, (v, n) in enumerate(r, 1)) + ("\n(very close: the weights decide this, so check them)" if len(r) > 1 and r[0][0] - r[1][0] < .3 else "")


@cap("Big text from ordinary characters.", "#", text="JAN")
def big_text(text: str):
    f = {c: g for c, g in zip("ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789!?.- ", ".##.#..#####...# ###.#..####.#..##### .####...#...#....#### ###.#..##..##..####. #####...###.#...#### #####...###.#...#... .####...#.###..#.### #..##..######..##..# ###.#..#..#.###. ..##...#...##..#.##. #..##.#.##..#.#.#..# #...#...#...#...#### #..#######.##..##..# #..###.##.###..##..# .##.#..##..##..#.##. ###.#..####.#...#... .##.#..##..#.##....# ###.#..####.#.#.#..# .####....##....####. #####.#..#...#...#.. #..##..##..##..#.##. #..##..##..#.##..##. #..##..##.######.##. #..#.##..##..##.#..# #..##..#.###...#.##. ####..#..#..#...#### .##.#.####.##..#.##. .#..##...#...#..###. ###....#.##.#...#### ###....#.##....####. #..##..#####...#...# #####...###....####. .##.#...###.#..#.##. ####...#..#..#...#.. .##.#..#.##.#..#.##. .##.#..#.###...#.##. .#...#...#.......#.. ###....#.##......#.. .................#.. ........###......... ....................".split())}
    o = [""] * 5
    for c in text.upper()[:14]:
        g = f.get(c)
        if g:
            g = g.ljust(20, ".")
            for i in range(5):
                o[i] += g[i * 4:i * 4 + 4].replace(".", " ") + "  "
    return "\n".join(x.rstrip() for x in o)


@cap("Text upside down.", "oןןǝɥ", text="hello")
def upside_down(text: str):
    return text.lower()[::-1].translate(str.maketrans("abcdefghijklmnopqrstuvwxyz.?!'", "ɐqɔpǝɟƃɥᴉɾʞןɯuodbɹsʇnʌʍxʎz˙¿¡,"))


@cap("Fancy unicode letters: bold, italic, circled, monospace or small caps.", "𝐇𝐢", text="Hi", style="bold")
def fancy_text(text: str, style: str = "bold"):
    b = {"bold": (0x1D400, 0x1D41A), "italic": (0x1D608, 0x1D622), "monospace": (0x1D670, 0x1D68A), "circled": (0x24B6, 0x24D0), "double": (0x1D538, 0x1D552), "script": (0x1D4D0, 0x1D4EA)}
    if style.startswith("small"):
        return text.lower().translate(str.maketrans("abcdefghijklmnopqrstuvwyz", "ᴀʙᴄᴅᴇꜰɢʜɪᴊᴋʟᴍɴᴏᴘǫʀꜱᴛᴜᴠᴡʏᴢ"))
    if style not in b:
        raise Bad("styles: " + ", ".join(b) + ", small caps")
    ex = {"C": "ℂ", "H": "ℍ", "N": "ℕ", "P": "ℙ", "Q": "ℚ", "R": "ℝ", "Z": "ℤ"} if style == "double" else {}
    U, l = b[style]
    return "".join(ex.get(c) or chr(U + ord(c) - 65) if "A" <= c <= "Z" else chr(l + ord(c) - 97) if "a" <= c <= "z" else c for c in text)
