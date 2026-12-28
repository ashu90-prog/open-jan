"""Who answers: the tools for the owner's things and live facts, the talker or the thinker for the rest. And always in English."""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.brain.duo import role_for                               # noqa: E402
from assistant.brain.meaning import in_hindi, spoke_hindi              # noqa: E402

# Wordings whose answer can come from the head.
FREE = {"translate", "calculate", "convert_units", "solve_equation", "quiz_me", "summarise", "bar_chart", "web_search"}
HEAD = """yo | haha nice | i'm so bored yaar | kya haal hai bhai | thanks a lot | you are funny | good night | what's the capital of japan | why is the sky blue | explain gravity to me
who invented the telephone | what is photosynthesis | give me ideas for a school project | is python better than java | tell me about black holes | how do planes fly | i feel like quitting
how do i get better at chess | what's the difference between speed and velocity | i won the match! | my friend is being rude to me | how to be confident on stage | what is an atom""".replace("\n", " | ").split(" | ")
bad = n = 0
for f in ("say", "say_new", "say_third", "say_fourth"):
    for ln in (ROOT / f"tests/cases/{f}.txt").read_text(encoding="utf-8").splitlines():
        if ln[:1] in ("", "#"):
            continue
        want, *asked = ln.split(" | ")
        if set(want.split()) & FREE:
            continue
        for q in asked:
            n += 1
            if role_for(q.strip()) != "do":
                bad += 1
                print("  not sent to the tools:", q.strip(), "->", role_for(q.strip()) or "talker (it may still say DO)")
for q in HEAD:
    n += 1
    if role_for(q) == "do":
        bad += 1
        print("  sent to the tools for nothing:", q)
for text, hindi in (("C drive mein 212.3 GB free space bachi hai (total 376 GB).", True), ("Battery 100% hai aur charging ho rahi hai.", True), ("8.20 feet.", False),
                    ("The kernel is ke7 and ki9, so do it to me.", False), ("Your meeting with Rahul ka gang is at 5.", False), ("कल मौसम साफ रहेगा", True),
                    ("\"Namaste\" (नमस्ते) means hello.", False), ("Laptop slow check chal raha hai. CPU dekh raha hoon.", True)):
    n += 1
    if in_hindi(text) != hindi:
        bad += 1
        print("  language misread:", text)
assert spoke_hindi("kal kya hai") and not spoke_hindi("what is on tomorrow")
print(f"{n - bad} of {n} routed right")
raise SystemExit(bad > n * .06)
