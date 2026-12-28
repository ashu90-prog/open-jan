"""Things to start from: names, test data, templates, letters."""
import json
import re
import secrets
import textwrap

from .core import Bad, cap, group, items, lines, num

group("templates and generators")
R = secrets.SystemRandom()
wrap = lambda s: "\n\n".join(textwrap.fill(p, 90) for p in s.split("\n\n"))


@cap("Placeholder text.", "Lorem ipsum", words=8)
def lorem_ipsum(words: int = 50):
    w = "lorem ipsum dolor sit amet consectetur adipiscing elit sed do eiusmod tempor incididunt ut labore et dolore magna aliqua enim ad minim veniam quis nostrud exercitation ullamco laboris nisi aliquip ex ea commodo consequat".split()
    o = w[:words] + [R.choice(w) for _ in range(max(0, min(words, 5000) - len(w)))]
    for i in range(12, len(o), 12):
        o[i - 1] += "."
        o[i] = o[i].capitalize()
    return " ".join(o).capitalize() + "."


FN = "Aarav Vihaan Ananya Diya Rohan Meera Kabir Isha Arjun Sara Dev Tara Neel Riya Zoya Omar Leo Maya Ada Alan".split()
LN = "Sharma Patel Iyer Khan Das Mehta Reddy Bose Nair Singh Gupta Joshi Roy Ali Menon Rao".split()


@cap("Made-up people for testing: name, email, phone, city. All invented.", lambda g: g.count("@example.com") == 3, count=3)
def fake_people(count: int = 5, as_json: bool = False):
    o = []
    for _ in range(max(1, min(count, 1000))):
        a, b = R.choice(FN), R.choice(LN)
        o.append({"name": f"{a} {b}", "email": f"{a}.{b}{R.randint(1, 99)}@example.com".lower(), "phone": f"+91 00000 {R.randint(0, 99999):05d}", "city": R.choice("Delhi Mumbai Pune Chennai Kolkata Jaipur Kochi Indore".split()), "age": R.randint(13, 70)})
    return json.dumps(o, indent=1) if as_json else "name,email,phone,city,age\n" + "\n".join(",".join(map(str, x.values())) for x in o)


@cap("Made-up table data from a description of columns: 'id:id, price:1-100, when:date, ok:bool, size:S|M|L'.", lambda g: g.startswith("id,size\n1,"), columns="id:id, size:S|M|L", rows=3)
def fake_table(columns: str, rows: int = 10):
    from datetime import date, timedelta
    c = [x.split(":", 1) for x in items(columns)]
    if any(len(x) < 2 for x in c):
        raise Bad("describe each column as name:kind")

    def v(k, i):
        k = k.strip()
        m = re.fullmatch(r"(-?\d+)-(\d+)", k)
        if m:
            return R.randint(int(m[1]), int(m[2]))
        if "|" in k:
            return R.choice(k.split("|"))
        return {"id": i, "name": f"{R.choice(FN)} {R.choice(LN)}", "bool": R.choice(["true", "false"]), "date": date.today() - timedelta(R.randint(0, 730)), "float": f"{R.uniform(0, 100):.2f}", "email": f"user{i}@example.com", "uuid": secrets.token_hex(8)}.get(k, k)
    return ",".join(x[0].strip() for x in c) + "\n" + "\n".join(",".join(str(v(x[1], i)) for x in c) for i in range(1, min(rows, 5000) + 1))


@cap("Product or project name ideas from a couple of words.", lambda g: len(g) == 12, words="study, quick")
def name_ideas(words: str, count: int = 12):
    w = [x.lower() for x in items(words)]
    s, p = "ly ify hub kit flow nest wise loop deck mate spark lane forge pilot stack".split(), "go get try hey the open super neo".split()
    o = {a.capitalize() + x for a in w for x in s} | {(x + a).capitalize() for a in w for x in p} | {(a + b).capitalize() for a in w for b in w if a != b} | {(a[:max(2, len(a) * 2 // 3)] + b[len(b) // 3:]).capitalize() for a in w for b in w if a != b}
    return R.sample(sorted(o), min(count, len(o)))


@cap("Usernames from a real name.", "asha.r", name="Asha Rao")
def username_ideas(name: str):
    p = [re.sub(r"\W", "", x) for x in name.lower().split()]
    a, b = p[0], p[-1] if len(p) > 1 else "x"
    return list(dict.fromkeys([f"{a}.{b[0]}", f"{a}{b}", f"{a}_{b}", f"{a[0]}{b}", f"{b}.{a}", f"the{a}{b[0]}", f"{a}{b[0]}{R.randint(10, 99)}", f"{a}.builds", f"hey{a}", f"{a}hq"]))


@cap("A random colour palette that goes together.", lambda g: len(g) == 5, count=5)
def random_palette(count: int = 5):
    import colorsys
    h = R.random()
    return ["#" + "".join(f"{round(c * 255):02x}" for c in colorsys.hls_to_rgb((h + i * .08) % 1, .25 + .55 * i / max(1, count - 1), .55)) for i in range(max(2, min(count, 12)))]


@cap("A number plan or codes: prefix plus a counter with padding.", "INV-0003", prefix="INV-", start=1, count=3)
def sequence_codes(prefix: str, start: int = 1, count: int = 10, digits: int = 4):
    digits = max(1, min(digits, 20))
    return [f"{prefix}{i:0{digits}d}" for i in range(start, start + max(1, min(count, 1000)))]


@cap("One-time coupon or invite codes that are easy to read aloud.", lambda g: len(set(g)) == 5, count=5)
def coupon_codes(count: int = 10, length: int = 8, prefix: str = ""):
    a = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
    return [prefix + "".join(R.choice(a) for _ in range(max(4, min(length, 32)))) for _ in range(min(count, 1000))]


@cap("A question to journal or think about.", lambda g: g.endswith("?"), theme="")
def journal_prompt(theme: str = ""):
    q = {"study": ["What did you finally understand this week, and what made it click?", "Which topic are you avoiding, and what is the smallest first step?", "If the exam were tomorrow, what would worry you most?"], "work": ["What would you do if you could only work two hours a day?", "Which problem keeps coming back, and what would end it for good?", "What are you building that nobody has asked for?"], "life": ["What would you tell yourself a year ago?", "Who helped you lately, and have you told them?", "What gave you energy today, and what took it?"]}
    return R.choice(q.get(theme.lower()) or [x for v in q.values() for x in v])


@cap("A conversation starter or team icebreaker.", lambda g: g.endswith("?"))
def icebreaker():
    return R.choice(["What is something you changed your mind about recently?", "What could you talk about for an hour with no preparation?", "What is the most useful thing you own that cost almost nothing?", "What did you believe as a child that turned out to be wrong?", "If you had to teach a class tomorrow, what would it be on?", "What small thing makes a day better for you?", "What is the best mistake you have made?"])


@cap("A formal leave application for school.", "Respected", student="Asha", class_name="10-A", reason="a family function", from_date="12 March", to_date="13 March")
def leave_application(student: str, class_name: str, reason: str, from_date: str, to_date: str = "", school: str = ""):
    d = f"from {from_date} to {to_date}" if to_date and to_date != from_date else f"on {from_date}"
    return f"To\nThe Class Teacher\n{school or '[School name]'}\n\nSubject: Application for leave\n\nRespected Sir/Madam,\n\n" + wrap(f"I am {student} of Class {class_name}. I request you to grant me leave {d} because of {reason}. I will complete the work I miss and submit it when I return.\n\nThank you for your consideration.") + f"\n\nYours sincerely,\n{student}\nClass {class_name}"


@cap("ICSE formal letter layout with the marks-carrying parts in the right places.", "Subject:", kind="complaint", to="The Municipal Commissioner", about="Broken street lights in our colony")
def formal_letter_format(to: str, about: str, kind: str = "complaint", address: str = ""):
    b = {"complaint": ["State the problem, where it is and since when.", "Say what trouble it causes, with one or two real examples.", "Say what you have already done about it.", "Ask for a specific action by a specific time."], "request": ["Say who you are and what you are asking for.", "Give your reasons.", "Offer anything that makes it easier to say yes."], "editor": ["Name the issue and why it matters to readers.", "Causes and effects, with examples.", "What should be done, and by whom."], "application": ["The post or course, and where you heard of it.", "What makes you suitable, with evidence.", "When you are available; enclosures."]}.get(kind)
    if not b:
        raise Bad("complaint, request, editor or application")
    return f"{address or '[Your address]'}\n[Date]\n\n{to}\n[Their address]\n\nDear Sir/Madam,\n\nSubject: {about}\n\n" + "\n\n".join(f"[Paragraph {i}: {x}]" for i, x in enumerate(b, 1)) + "\n\nYours faithfully,\n[Your name]\n\n(Yours faithfully with Dear Sir/Madam; Yours sincerely with a name.)"


@cap("A polite email for a common situation.", "following up", kind="follow up", to="Riya", about="the design files", sender="Asha")
def email_template(kind: str, to: str, about: str, sender: str, detail: str = ""):
    t = {"follow up": f"I'm following up on {about}. {detail or 'Could you let me know where it stands?'}\n\nIf it is easier to talk, I am happy to call.", "thank you": f"Thank you for {about}. {detail or 'It made a real difference.'}", "sorry": f"I'm sorry about {about}. {detail or 'It was my mistake, and here is what I am doing so it does not happen again.'}", "introduction": f"I'm {sender}. {detail or '[One line on what you do.]'} I'm writing about {about}.\n\nWould you have fifteen minutes this week?", "decline": f"Thank you for thinking of me for {about}. I can't take it on right now. {detail or 'I hope it goes well.'}", "deadline": f"I need more time on {about}. {detail or '[The reason, in one line.]'}\n\nI can have it to you by [date]. Does that work?", "feedback": f"I'd value your view on {about}. {detail or 'Two things in particular: what is unclear, and what you would cut?'}"}
    if kind not in t:
        raise Bad("kinds: " + ", ".join(t))
    return f"Subject: {about[:1].upper() + about[1:]}\n\nHi {to},\n\n{t[kind]}\n\nBest,\n{sender}"


@cap("A cold email to a possible customer or investor, kept short.", "Subject:", to="Asha", their_problem="losing notes between classes", what_you_made="Jan, a desktop assistant", proof="40 students use it daily", ask="try it for a week", sender="Asha")
def cold_email(to: str, their_problem: str, what_you_made: str, proof: str, ask: str, sender: str):
    return f"Subject: {their_problem}\n\nHi {to},\n\n" + wrap(f"Are you still dealing with {their_problem}?\n\nI built {what_you_made} for exactly that. {proof[:1].upper() + proof[1:]}.\n\nWould you {ask}? A one-word reply is enough and I'll set it up.") + f"\n\n{sender}\n\n(Under 80 words, one question, no attachment: that is what gets answered.)"


@cap("Meeting agenda with times that add up.", "0-5", topic="Launch", minutes=30, points="progress, blockers, next week")
def meeting_agenda(topic: str, minutes: int, points: str):
    p = items(points)
    k = max(2, (minutes - 10) // len(p))
    o, c = [f"{topic} - {minutes} minutes", "0-5  why we are here, and what we must decide"], 5
    for x in p:
        o.append(f"{c}-{c + k}  {x}")
        c += k
    return "\n".join(o + [f"{c}-{minutes}  who does what by when"])


@cap("Job or internship application letter outline.", "I am applying", role="Design intern", company="Acme", name="Asha", strengths="built three apps; taught myself Figma")
def cover_letter(role: str, company: str, name: str, strengths: str):
    s = [x.strip() for x in strengths.split(";") if x.strip()]
    return f"Dear {company} team,\n\n" + wrap(f"I am applying for the {role} role.\n\n" + " ".join(f"I {x[0].lower() + x[1:] if not x.lower().startswith('i ') else x[2:]}." for x in s) + f"\n\n[One specific thing about {company} that made you apply. This is the sentence they remember.]\n\nI would welcome the chance to show you my work.") + f"\n\nYours sincerely,\n{name}"


@cap("A one-page resume layout filled with what you give.", "PROJECTS", name="Asha", headline="Student and founder", projects="Jan: desktop assistant; Notes: a small web app", skills="Python, design", education="Class 10, ICSE")
def make_resume(name: str, headline: str, projects: str = "", skills: str = "", education: str = "", contact: str = ""):
    b = lambda t: "\n".join(f"- {x.strip()}" for x in t.split(";"))
    o = [name.upper(), headline, contact]
    for k, v in (("PROJECTS", projects), ("SKILLS", skills), ("EDUCATION", education)):
        if v:
            o += ["", k, b(v) if k == "PROJECTS" else v]
    return "\n".join(x for x in o if x is not None) + "\n\n(Start each bullet with what you did and end with a number: 'Built X, used by Y people'.)"


@cap("An invoice in plain text with totals and GST.", "Total    590", client="Acme", lines_text="Design 2 250", gst=18, number="INV-1", sender="Asha")
def make_invoice(client: str, lines_text: str, sender: str, number: str = "INV-001", gst: float = 0, due_days: int = 15):
    from datetime import date, timedelta
    o, t = [f"INVOICE {number}", f"From {sender}", f"To   {client}", f"Date {date.today():%d %b %Y}, due {date.today() + timedelta(due_days):%d %b %Y}", ""], 0
    for l in re.split(r"[;\n]", lines_text):
        m = re.match(r"\s*(.+?)\s+([\d.]+)\s+([\d.]+)\s*$", l)
        if not m:
            raise Bad("write each line as: item quantity price")
        a = float(m[2]) * float(m[3])
        t += a
        o.append(f"{m[1]:<30} {m[2]:>6} x {m[3]:>9} = {num(a):>12}")
    return "\n".join(o + ["", f"Subtotal {num(t)}"] + ([f"GST {num(gst)}%  {num(round(t * gst / 100, 2))}"] if gst else []) + [f"Total    {num(round(t * (1 + gst / 100), 2))}"])


@cap("A privacy policy starter for a small app. Not legal advice.", "## What we collect", app="Jan", collects="email, usage counts", contact="a@b.com")
def privacy_policy_draft(app: str, collects: str, contact: str):
    return f"# Privacy policy for {app}\n\n## What we collect\n" + "\n".join(f"- {x}: [why you need it]" for x in items(collects)) + f"\n\n## What we do not do\nWe do not sell your data.\n\n## Who else sees it\n[Every service you send data to, by name.]\n\n## How long we keep it\n[A number of days or months.]\n\n## Your choices\nAsk us for a copy or to delete it: {contact}\n\n## Children\n[If anybody under 18 may use this, India's DPDP Act needs a parent's consent.]\n\n(A starting point, not legal advice. Have somebody who knows the law read it before you publish.)"


@cap("A launch post for Product Hunt, Reddit or X.", "Tagline", name="Jan", what="a desktop assistant", who="students", why="notes get lost", link="https://x.com")
def launch_post(name: str, what: str, who: str, why: str, link: str = ""):
    return f"Tagline: {name} - {what} for {who}\n\nPRODUCT HUNT\nHi! I made {name} because {why}. It is {what} for {who}. [What it does in three short lines.] I'd love to know what is confusing.\n\nREDDIT\nI kept hitting the same problem: {why}. So I built {what}. It's called {name}. What would you want it to do that it doesn't? {link}\n\nX\n{why[:1].upper() + why[1:]}. So I built {name}: {what} for {who}. {link}"


@cap("Short video script with a hook, three points and an ask, timed.", "0-3s", topic="How I built Jan", points="the problem, the first version, what broke", ask="follow for part two", seconds=45)
def video_script(topic: str, points: str, ask: str, seconds: int = 60):
    p = items(points)
    k = max(3, (seconds - 8) // len(p))
    o, t = [f"0-3s   HOOK: say the most surprising true thing about '{topic}'"], 3
    for x in p:
        o.append(f"{t}-{t + k}s  {x} - about {round(k * 2.5)} words")
        t += k
    return "\n".join(o + [f"{t}-{seconds}s  {ask}"])


@cap("An explanation of something as five levels, as a frame to fill in.", "to a child", topic="gravity")
def explain_five_levels(topic: str):
    return "\n".join(f"{i}. {w}: {h}" for i, (w, h) in enumerate((("to a child", f"what {topic} looks like in everyday life, no special words"), ("to a classmate", "the rule, and one example worked through"), ("to a senior student", "why the rule holds, and where it stops working"), ("to an expert", "the assumptions, and what is still argued about"), ("to yourself", "the one part you could not explain just now: study that")), 1))


@cap("A debate case with both sides laid out to prepare.", "FOR", motion="Phones should be banned in school")
def debate_outline(motion: str):
    f = lambda s: "\n".join(f"  {i}. [point] - because [reason] - for example [evidence] - so [why it wins]" for i in (1, 2, 3))
    return f"Motion: {motion}\n\nDefine the words first: who, where, how far.\n\nFOR\n{f(1)}\n\nAGAINST\n{f(2)}\n\nREBUTTAL\n  They will say ... / Even if that were true ... / But ...\n\nCLOSE\n  The one question the judge should be left with."


@cap("A story outline from a premise, in beats.", "turning point", premise="A boy builds an assistant that starts writing its own code")
def story_outline(premise: str):
    return f"{premise}\n\n" + "\n".join(f"{i}. {x}" for i, x in enumerate(("Normal life, and what the hero wants", "Something breaks it, and there is no going back", "First try; it half works and makes things worse", "The turning point: what they believed was wrong", "The price: they lose the thing they were protecting", "They act on what they learned, not what they wanted", "What is different now, shown in one image"), 1)) + "\n\nICSE composition: 300 to 350 words, so use beats 1, 2, 4 and 7."


@cap("Habit plan: cue, tiny version, and what to do on a bad day.", "After", habit="revise physics", after="dinner", minutes=20)
def habit_plan(habit: str, after: str, minutes: int = 20):
    return f"After {after}, I will {habit} for {minutes} minutes.\nBad-day version: {habit} for 2 minutes. That still counts.\nMake it easy: lay everything out beforehand.\nMissed once: nothing happens. Never miss twice.\nReview after two weeks: keep, shrink or drop it."


@cap("Pros and cons laid out, with a nudge towards deciding.", "one-way", decision="Switch to Linux", pros="faster, free", cons="no Photoshop")
def pros_and_cons(decision: str, pros: str, cons: str):
    a, b = items(pros), items(cons)
    n = max(len(a), len(b))
    w = max([len(x) for x in a] + [8]) + 2
    return f"{decision}\n\n{'FOR'.ljust(w)} AGAINST\n" + "\n".join(f"{(a[i] if i < len(a) else '').ljust(w)} {b[i] if i < len(b) else ''}" for i in range(n)) + "\n\nWhich single line would change your mind if it were not true?\nIs this a one-way door? If you can undo it, decide today."


@cap("SWOT or other planning grid to fill in.", "Threats", subject="Jan", kind="swot")
def planning_grid(subject: str, kind: str = "swot"):
    g = {"swot": {"Strengths": "what you do better than others", "Weaknesses": "what an honest rival would point at", "Opportunities": "what is changing in your favour", "Threats": "what could end this"}, "eisenhower": {"Urgent and important": "do now", "Important, not urgent": "book a time; this is where progress is", "Urgent, not important": "hand over or shorten", "Neither": "drop"}, "raci": {"Responsible": "does the work", "Accountable": "one person who answers for it", "Consulted": "asked before", "Informed": "told after"}, "smart": {"Specific": "what exactly", "Measurable": "what number", "Achievable": "what makes it possible", "Relevant": "why now", "Time-bound": "by when"}}
    if kind.lower() not in g:
        raise Bad("kinds: " + ", ".join(g))
    return f"{subject}\n\n" + "\n\n".join(f"{k} ({v})\n  -" for k, v in g[kind.lower()].items())


@cap("A clear bug report from what you know.", "Steps", title="Jan freezes", steps="open Jan; press Listen", expected="it listens", actual="the window hangs")
def bug_report(title: str, steps: str, expected: str, actual: str):
    import platform
    return f"## {title}\n\n**Steps**\n" + "\n".join(f"{i}. {x.strip()}" for i, x in enumerate(steps.split(";"), 1)) + f"\n\n**Expected** {expected}\n**Actual** {actual}\n**Happens** every time / sometimes / once\n**On** {platform.system()} {platform.release()}\n\n**Tried so far**\n-"


@cap("A well-formed prompt for an AI model from the pieces.", "You are", task="summarise this chapter", role="an ICSE teacher", audience="a Class 10 student", format="five bullets", avoid="jargon")
def build_prompt(task: str, role: str = "", audience: str = "", format: str = "", avoid: str = "", example: str = ""):
    o = ([f"You are {role}."] if role else []) + [f"Task: {task}"]
    o += [f"{k}: {v}" for k, v in (("Reader", audience), ("Format", format), ("Avoid", avoid), ("Example of a good answer", example)) if v]
    return "\n".join(o + ["If anything needed is missing, say what before answering. If you are not sure of a fact, say so."])
