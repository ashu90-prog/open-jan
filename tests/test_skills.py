"""Does the right skill open, and does nothing open when nothing should?"""
import sys, tempfile
from pathlib import Path
ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]
import test_deep as td

WANT = [("good morning, what's today looking like", "morning-start"), ("my exams are coming next week help", "exam-week"),
        ("my laptop is slow since yesterday", "pc-slow"), ("disk full, what can i delete", "free-space"),
        ("wifi keeps dropping", "wifi-doctor"), ("make a reel from this video clip.mp4", "video-ready"),
        ("where did my money go in december", "money-month"), ("is this true: whatsapp forward says banks close for 10 days", "truth-check"),
        ("plan a trip to manali for 4 days", "trip-planner"), ("humanize this paragraph", "humanizer"),
        ("write a prompt for midjourney of a red fort", "prompt-master"), ("write a cold email to a cafe owner", "cold-email"),
        ("poke holes in my plan", "the-fool"), ("i want a pricing strategy for my app", "pricing-strategy"),
        ("my landing page not converting", "page-cro"), ("help me write a readme for this repo", "readme-writer"),
        ("check my repo please", "repo-health"), ("mark my essay on pollution", "essay-feedback"),
        ("how do i say sorry to my friend", "hard-message"), ("why is my site not ranking", "seo-fix"),
        ("sort my photos folder", "tidy-photos"), ("i don't get how electrolysis works", "doubt-solver"),
        ("give feedback on user feedback i got from testers", "user-feedback"), ("should i buy the new iphone", "big-purchase"),
        ("build an mcp server for my notes", "mcp-builder"), ("automate this for me every day", "automate-this"),
        ("my tap is dripping", "hm-tap-drip"), ("arduino traffic light", "el-traffic-light"), ("dog bit me what do i do", "hl-dog-bite"),
        ("how do i become a lawyer in india", "cr-lawyer"), ("best time to go to ladakh", "tr-ladakh"), ("say hello in telugu", "lg-telugu"),
        ("delhi sultanate short note", "hs-delhi-sultanate"), ("write a statement of purpose", "lt-sop-college"),
        ("someone started a rumour about me", "pp-rumour"), ("recipe for gulab jamun", "cook-gulab-jamun"),
        ("what is procedural noise", "procedural-noise"), ("explain normal mapping", "normal-mapping"), ("what does a roughness map do", "roughness-map"),
        ("why do i need ambient occlusion", "ambient-occlusion"), ("how do soft directional shadows work", "soft-directional-shadow"), ("what is subsurface scattering", "subsurface-scattering"),
        ("explain planar reflection to me", "planar-reflection"), ("what are water caustics", "water-caustics"), ("what is fresnel rim light", "fresnel-rim-light"),
        ("tell me about volumetric fog", "volumetric-fog"), ("what is emissive bloom", "emissive-bloom"), ("what is aces filmic tone mapping", "aces-filmic-tone-mapping")]
NONE = ["open notepad", "what is the time", "turn the volume down", "what is 15% of 340", "play some music on youtube",
        "remind me to study chemistry at seven", "take a screenshot", "close this window", "how much battery is left",
        "what is the capital of peru", "differentiate x^3 sin x", "how are you", "read my clipboard", "tell me a joke",
        "add milk to my list", "convert 5 miles to km", "what's the weather tomorrow", "find my science notes",
        "lock the screen", "increase brightness", "set a timer for 10 minutes", "scroll down", "next song", "open youtube",
        "how old is virat kohli", "delete the file test.txt", "empty the recycle bin", "who won the match yesterday", "thanks",
        "what did i ask yesterday", "search google for best pizza", "what's on my calendar tomorrow", "turn on bluetooth",
        "send this file to my phone", "rename this file to report.pdf", "restart explorer", "spell necessary", "is there fog in delhi today", "turn on the main light"]


def main() -> int:
    bad = []
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        a = td.make(Path(t))
        a.skills.root = ROOT / "skills"
        a.skills.refresh(force=True)
        known = set(a.tools.names())
        for s in a.skills.skills.values():
            bad += [f"{s.slug} names a tool that does not exist: {x}" for x in s.tools if x not in known]
            if len(s.body()) < 80:
                bad.append(f"{s.slug} is empty")
        for q, w in WANT:
            got = [s.slug for s in a.skills.match(q)]
            if w not in got:
                bad.append(f"{q!r} wanted {w}, got {got}")
        for q in NONE:
            got = [s.slug for s in a.skills.match(q)]
            if got:
                bad.append(f"{q!r} should open nothing, got {got}")
        n = 0
        for s in a.skills.skills.values():          # every phrase a skill promises must open it
            for t in s.triggers:
                n += 1
                if s.slug not in [x.slug for x in a.skills.match("please help me with this: " + t, 3)]:
                    bad.append(f"{t!r} does not open {s.slug}")
        import time
        t0 = time.perf_counter()
        for q in NONE:
            a.skills.match(q)
        ms = (time.perf_counter() - t0) / len(NONE) * 1000
        if ms > 20:
            bad.append(f"choosing a skill takes {ms:.0f} ms")
        print(f"{n} trigger phrases checked, {ms:.2f} ms to choose")
        size = [len(a.skills.brief(q)) for q in NONE]
        print(f"{len(a.skills.skills)} skills, {len(WANT) + len(NONE)} requests; prompt cost when none fits: {max(size)} characters")
    print("\n".join(bad) or "all checks passed")
    return bool(bad)


if __name__ == "__main__":
    sys.exit(main())
