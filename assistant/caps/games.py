"""Games and puzzles played in chat. A game's whole position is in its text, so nothing is stored."""
import random
import re

from .core import Bad, cap, group, items

group("games and puzzles")


@cap("Hangman: give the word and letters guessed; get the board, lives and whether it is won.", "_ a _ a", word="java", guessed="a, x")
def hangman(word: str, guessed: str = "", lives: int = 7):
    g = set(re.findall(r"[a-z]", guessed.lower()))
    wrong = sorted(g - set(word.lower()))
    b = " ".join(c if c.lower() in g or not c.isalpha() else "_" for c in word)
    return b + f"\nwrong: {' '.join(wrong) or 'none'}, lives {max(0, lives - len(wrong))}" + ("\nWon!" if "_" not in b else f"\nLost: it was {word}" if len(wrong) >= lives else "")


@cap("Pick a random word for hangman or charades: animals, food, science, places, films.", lambda g: len(g) > 2, kind="animals")
def game_word(kind: str = "animals", letters: int = 0):
    W = {"animals": "elephant giraffe kangaroo crocodile penguin octopus cheetah peacock dolphin hedgehog squirrel porcupine flamingo chameleon", "food": "samosa pancake broccoli spaghetti cinnamon avocado chocolate biryani pineapple omelette dumpling cucumber",
         "science": "gravity molecule electron photosynthesis velocity magnet nucleus volcano telescope catalyst enzyme galaxy", "places": "himalaya venice sahara tokyo amazon everest iceland jaipur antarctica pyramid niagara singapore", "films": "inception titanic lagaan frozen avatar interstellar dangal gladiator coco jaws matrix sholay"}
    if kind not in W:
        raise Bad("kind is " + ", ".join(W))
    c = [w for w in W[kind].split() if not letters or len(w) == letters]
    return random.choice(c) if c else "no word of that length"


@cap("Best Wordle guesses left. Clues like 'crane GY---' one a line (G right, Y elsewhere, - absent).", "words fit", clues="crane -----")
def wordle_helper(clues: str):
    from .wordlist import WORDS
    from .words_fun import score_word_guess
    pool = [w for w in WORDS if len(w) == 5]
    for ln in [x for x in clues.splitlines() if x.strip()]:
        m = re.fullmatch(r"\s*([A-Za-z]{5})\s+([GYgy\-.xX]{5})\s*", ln)
        if not m:
            raise Bad(f"write each clue like 'crane GY---', not {ln!r}")
        want = re.sub(r"[.xX]", "-", m[2].upper())
        pool = [w for w in pool if re.search(r"[GY-]{5}", str(score_word_guess(m[1].lower(), w)))[0] == want]
    from collections import Counter
    c = Counter(x for w in pool for x in set(w))
    return f"{len(pool)} words fit from my list of common words: " + ", ".join(sorted(pool, key=lambda w: -sum(c[x] for x in set(w)))[:12]) if pool else "none of my words fits; my list is small, so the answer may still exist"


@cap("Connect Four: give the moves so far as column numbers; get the board and a good move.", "play column", moves="4,4,3")
def connect_four(moves: str = ""):
    B = [[] for _ in range(7)]
    mv = [int(x) for x in re.findall(r"[1-7]", moves)]

    def won(b, p):
        g = {(c, r) for c in range(7) for r, v in enumerate(b[c]) if v == p}
        return any(all((c + i * dx, r + i * dy) in g for i in range(4)) for c, r in g for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)))
    for i, m in enumerate(mv):
        if len(B[m - 1]) > 5:
            raise Bad(f"column {m} is full")
        if won(B, "XO"[(i + 1) % 2]):
            raise Bad("the game was already over")
        B[m - 1].append("XO"[i % 2])
    me, op = "XO"[len(mv) % 2], "XO"[(len(mv) + 1) % 2]
    show = "\n".join(" ".join(B[c][r] if r < len(B[c]) else "." for c in range(7)) for r in range(5, -1, -1)) + "\n1 2 3 4 5 6 7"
    if won(B, op):
        return f"{show}\n{op} has won"

    def value(b, p):
        s = sum((3 - abs(c - 3)) * (1 if v == p else -1) for c in range(7) for v in b[c])
        return s

    def best(b, p, o, d, a, z):
        mvs = [c for c in (3, 2, 4, 1, 5, 0, 6) if len(b[c]) < 6]
        if won(b, o):
            return -1000 - d, None
        if not mvs or d == 0:
            return (value(b, p) if mvs else 0), None
        top = (-9999, mvs[0])
        for c in mvs:
            b[c].append(p)
            s = -best(b, o, p, d - 1, -z, -a)[0]
            b[c].pop()
            if s > top[0]:
                top = (s, c)
            a = max(a, s)
            if a >= z:
                break
        return top
    c = best(B, me, op, 4, -9999, 9999)[1]
    return f"{show}\n{me} to move" + (f": play column {c + 1}" if c is not None else ": it is a draw")


@cap("Rock, paper, scissors against Jan.", lambda g: "I chose" in g, choice="rock")
def rock_paper_scissors(choice: str):
    c = "rock paper scissors".split()
    if choice.lower() not in c:
        raise Bad("choose rock, paper or scissors")
    m = random.randrange(3)
    return f"I chose {c[m]}: " + ("a draw", "you win", "I win")[(c.index(choice.lower()) - m) % 3]


@cap("Nim: heaps of sticks, whoever takes the last one wins. Gives the winning move if there is one.", "take 1 from heap 3", heaps="1, 1, 1")
def nim_move(heaps: str):
    from functools import reduce
    from operator import xor
    h = [int(x) for x in re.findall(r"\d+", heaps)]
    if not any(h):
        return "there are no sticks left; whoever moved last has won"
    x = reduce(xor, h)
    if not x:
        return f"every move loses against perfect play; take 1 from heap {h.index(max(h)) + 1} and hope"
    i = max((i for i, v in enumerate(h) if v ^ x < v))
    return f"take {h[i] - (h[i] ^ x)} from heap {i + 1}; then you can always win"


@cap("Make a maze to print, with its way out marked if asked.", lambda g: g.count("\n") == 20, size=10, show_path=False)
def make_maze(size: int = 12, show_path: bool = False, seed: int = 0):
    n = max(3, min(size, 40))
    r = random.Random(seed or None)
    g = [["█"] * (2 * n + 1) for _ in range(2 * n + 1)]
    st, came = [(0, 0)], {(0, 0): None}
    g[1][1] = " "
    while st:
        x, y = st[-1]
        o = [(x + a, y + b) for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)) if 0 <= x + a < n and 0 <= y + b < n and (x + a, y + b) not in came]
        if not o:
            st.pop()
            continue
        c = r.choice(o)
        came[c] = (x, y)
        g[y + c[1] + 1][x + c[0] + 1] = g[2 * c[1] + 1][2 * c[0] + 1] = " "
        st.append(c)
    g[0][1] = g[2 * n][2 * n - 1] = " "
    c = (n - 1, n - 1)
    while show_path and c:
        g[2 * c[1] + 1][2 * c[0] + 1] = "·"
        if came[c]:
            g[c[1] + came[c][1] + 1][c[0] + came[c][0] + 1] = "·"
        c = came[c]
    return "\n".join("".join(x) for x in g)


@cap("Make a Sudoku with one answer: easy, medium or hard.", lambda g: sum(c == "." for c in g) >= 36 and "answer" in g, level="easy")
def make_sudoku(level: str = "medium", seed: int = 0):
    r = random.Random(seed or None)
    keep = {"easy": 42, "medium": 34, "hard": 28}.get(level)
    if not keep:
        raise Bad("level is easy, medium or hard")
    sh = lambda a: r.sample(a, len(a))
    rs, cs, ns = ([3 * b + i for b in sh([0, 1, 2]) for i in sh([0, 1, 2])] for _ in range(2)), None, sh(list(range(1, 10)))
    rs = list(rs)
    s = [[ns[(3 * (y % 3) + y // 3 + x) % 9] for x in rs[1]] for y in rs[0]]
    p = [row[:] for row in s]

    def count(b, limit=2):
        best = None
        for y in range(9):
            for x in range(9):
                if not b[y][x]:
                    c = set(range(1, 10)) - set(b[y]) - {b[k][x] for k in range(9)} - {b[y // 3 * 3 + i][x // 3 * 3 + j] for i in range(3) for j in range(3)}
                    if best is None or len(c) < len(best[2]):
                        best = (y, x, c)
        if best is None:
            return 1
        t = 0
        for v in best[2]:
            b[best[0]][best[1]] = v
            t += count(b, limit - t)
            b[best[0]][best[1]] = 0
            if t >= limit:
                break
        return t
    left = 81
    for k in r.sample(range(81), 81):
        if left <= keep:
            break
        y, x = divmod(k, 9)
        v, p[y][x] = p[y][x], 0
        if count(p) != 1:
            p[y][x] = v
        else:
            left -= 1
    f = lambda b: "\n".join(" ".join(str(v or ".") for v in w) for w in b)
    return f(p) + "\n\nanswer\n" + f(s)


@cap("A riddle or brain teaser, with the answer if asked.", "answer", number=1, show_answer=True)
def riddle(number: int = 0, show_answer: bool = False):
    R = [("What has keys but cannot open locks?", "a piano"), ("The more you take, the more you leave behind. What are they?", "footsteps"), ("What gets wetter as it dries?", "a towel"), ("I speak without a mouth and hear without ears. What am I?", "an echo"),
         ("A farmer has 17 sheep and all but 9 run away. How many are left?", "9"), ("What can you hold in your right hand but never in your left?", "your left elbow"), ("Which weighs more, a kilogram of iron or a kilogram of cotton?", "neither, they are equal"),
         ("You have two ropes that each burn for exactly 60 minutes but unevenly. How do you time 45 minutes?", "light one at both ends and the other at one end; when the first is gone (30 min) light the second's other end (15 min more)"),
         ("Three switches outside a closed room, one bulb inside. You may enter once. Which switch is it?", "turn the first on for a while, then off; turn the second on; go in: lit is the second, warm is the first, cold is the third"),
         ("A bat and a ball cost 110 together. The bat costs 100 more than the ball. What does the ball cost?", "5"), ("What five-letter word becomes shorter when you add two letters?", "short"), ("How many times can you subtract 5 from 25?", "once; after that it is 20"),
         ("If 5 machines make 5 toys in 5 minutes, how long do 100 machines take for 100 toys?", "5 minutes"), ("What has a neck but no head?", "a bottle"), ("How do you make seven even without adding anything?", "take away the s"),
         ("You are in a race and pass the person in second place. Which place are you in?", "second")]
    i = (number - 1) % len(R) if number else random.randrange(len(R))
    return f"{i + 1}. {R[i][0]}" + (f"\nanswer: {R[i][1]}" if show_answer else "")


@cap("Number guessing: say if a guess is high or low and the best next guess.", "too low", secret=60, guess=50)
def higher_lower(secret: int, guess: int, low: int = 1, high: int = 100):
    if guess == secret:
        return "right!"
    a, b = (guess + 1, high) if guess < secret else (low, guess - 1)
    return f"too {'low' if guess < secret else 'high'}; it is between {a} and {b}"


@cap("A dare, truth, would-you-rather or never-have-I-ever question fit for school friends.", lambda g: len(g) > 10, kind="would you rather")
def party_question(kind: str = "would you rather"):
    K = {"would you rather": ["Would you rather always be ten minutes late or twenty minutes early?", "Would you rather fly or be invisible?", "Would you rather have no phone for a month or no sweets for a year?", "Would you rather speak every language or play every instrument?", "Would you rather explore space or the deep sea?"],
         "truth": ["What is the last thing you searched for?", "What song do you know every word of but would not admit?", "What is the silliest thing you believed as a child?", "Who here would survive longest on an island?", "What is your most used emoji?"],
         "dare": ["Speak in rhyme for two minutes", "Do your best impression of a teacher", "Talk without the letter S until your next turn", "Sell the nearest object like a TV advert", "Balance a book on your head for a minute"],
         "never have i ever": ["Never have I ever fallen asleep in class", "Never have I ever sent a message to the wrong person", "Never have I ever finished homework on the bus", "Never have I ever walked into a glass door", "Never have I ever pretended to know a song"]}
    if kind.lower() not in K:
        raise Bad("kind is " + ", ".join(K))
    return random.choice(K[kind.lower()])


@cap("Trace how fast you typed a passage: words a minute and accuracy.", "accuracy", original="the quick brown fox", typed="the quikc brown fox", seconds=10)
def typing_score(original: str, typed: str, seconds: float):
    import difflib
    if seconds <= 0:
        raise Bad("the time must be more than zero")
    ok = sum(m.size for m in difflib.SequenceMatcher(None, original, typed, autojunk=False).get_matching_blocks())
    a = ok / max(len(original[:len(typed)]), len(typed), 1)
    return f"{len(typed) / 5 / (seconds / 60):.0f} words a minute, accuracy {a:.0%}, net {len(typed) / 5 / (seconds / 60) * a:.0f}"


@cap("A passage to practise typing: easy, code or numbers.", lambda g: len(g) > 60, kind="easy")
def typing_passage(kind: str = "easy"):
    from .wordlist import WORDS
    if kind == "numbers":
        return " ".join(str(random.randint(10, 99999)) for _ in range(20))
    if kind == "code":
        return random.choice(["for i in range(10):\n    if i % 2 == 0:\n        print(f\"{i} is even\")\n    else:\n        total += i ** 2", "const add = (a, b) => a + b;\nconst list = [1, 2, 3].map((x) => x * 2);\nconsole.log(`${add(...list.slice(0, 2))}`);"])
    return " ".join(random.sample(WORDS, 25))


@cap("Secret-code puzzle like Mastermind: how many digits are right and in place.", "1 in place, 2 elsewhere", secret="1234", guess="1325")
def code_breaker(secret: str, guess: str):
    from collections import Counter
    if len(secret) != len(guess):
        raise Bad("both need the same length")
    p = sum(a == b for a, b in zip(secret, guess))
    return f"{p} in place, {sum((Counter(secret) & Counter(guess)).values()) - p} elsewhere"


@cap("Bingo cards for a class or party, from numbers or your own words.", lambda g: g.count("FREE") == 2, cards=2)
def bingo_cards(cards: int = 1, words: str = ""):
    w = items(words)
    if w and len(w) < 24:
        raise Bad("give at least 24 words")
    o = []
    for _ in range(max(1, min(cards, 40))):
        if w:
            c = random.sample(w, 24)
            c.insert(12, "FREE")
            g = [c[i:i + 5] for i in range(0, 25, 5)]
        else:
            co = [random.sample(range(15 * i + 1, 15 * i + 16), 5) for i in range(5)]
            g = [[str(co[x][y]) for x in range(5)] for y in range(5)]
            g[2][2] = "FREE"
        n = max(len(x) for r in g for x in r) + 2
        o.append("\n".join("".join(x.ljust(n) for x in r).rstrip() for r in g))
    return "\n\n".join(o)


@cap("Chess: is a FEN position legal to read, whose move is it, and material count. Draws the board.", "White to move", fen="rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1")
def chess_board(fen: str):
    f = fen.split()
    r = [re.sub(r"\d", lambda m: "." * int(m[0]), x) for x in f[0].split("/")]
    if len(r) != 8 or any(not re.fullmatch(r"[prnbqkPRNBQK.]{8}", x) for x in r) or f[0].count("K") != 1 or f[0].count("k") != 1:
        raise Bad("that is not a proper FEN position")
    v = dict(p=1, n=3, b=3, r=5, q=9)
    w, b = (sum(v.get(c.lower(), 0) for x in r for c in x if c.isalpha() and c.isupper() == u) for u in (True, False))
    return "\n".join(f"{8 - i} " + " ".join(x.translate(str.maketrans("KQRBNPkqrbnp", "♔♕♖♗♘♙♚♛♜♝♞♟"))) for i, x in enumerate(r)) + f"\n  a b c d e f g h\n{'White' if len(f) < 2 or f[1] == 'w' else 'Black'} to move; material {w} to {b}"
