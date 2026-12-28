"""School jobs done from start to finish: a chapter in, a study pack, a paper or marks out."""
from __future__ import annotations

import asyncio
import functools
import html
import json
import re
from datetime import date, timedelta
from pathlib import Path

from ...brain.jobs import Desk, plain
from ...caps import trackers as T
from ...caps.core import Bad, num
from ..registry import Tier, ToolResult

STR, INT, NUM, BOOL = {"type": "string"}, {"type": "integer"}, {"type": "number"}, {"type": "boolean"}
SRC = {"type": "string", "description": "a file, folder, web address, recording, or the text itself"}


def maker(reg):
    """Register a job. Anything unusable is said plainly, not raised."""
    def job(name, about, props, need=(), tier=Tier.WRITE):
        def deco(fn):
            @functools.wraps(fn)
            async def run(**k):
                try:
                    return ToolResult(True, await fn(**k))
                except Bad as e:
                    return ToolResult(False, str(e))
            reg.tool(name, about, {"type": "object", "properties": props, "required": list(need)}, tier)(run)
            return fn
        return deco
    return job


def esc(d) -> str:
    return json.dumps(d, ensure_ascii=False).replace("<", "\\u003c")


STYLE = """:root{color-scheme:light dark;--b:#fff;--t:#1c1a22;--l:#ddd8e6;--a:#b97700;--g:#1d7a3c;--r:#b3261e}
@media(prefers-color-scheme:dark){:root{--b:#16141b;--t:#ece9f1;--l:#3a3644;--a:#f5b83d;--g:#6fcf8b;--r:#ff8a80}}
*{box-sizing:border-box}body{margin:0;background:var(--b);color:var(--t);font:17px/1.55 'Segoe UI',system-ui,sans-serif}
main{max-width:720px;margin:0 auto;padding:28px 18px}h1{font-size:1.5rem;line-height:1.25}
button{font:inherit;color:inherit;background:none;border:1px solid var(--l);border-radius:10px;padding:12px 16px;text-align:left;cursor:pointer;min-height:44px}
button:focus-visible{outline:3px solid var(--a)}.go{background:var(--a);color:#16141b;border:0;font-weight:600}"""

QUIZ = """<!doctype html><html lang=en><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1"><title>TITLE</title><style>STYLE
.o{display:block;width:100%;margin:8px 0}.ok{border-color:var(--g);color:var(--g)}.no{border-color:var(--r);color:var(--r)}#why{min-height:3.2em}#bar{height:6px;background:var(--l);border-radius:3px}#bar i{display:block;height:6px;background:var(--a);border-radius:3px;width:0}</style>
<main><h1>TITLE</h1><div id=bar><i></i></div><p id=n></p><h2 id=q></h2><div id=os></div><p id=why role=status></p><button class=go id=next hidden>Next</button></main>
<script>const D=DATA;let L=D.map((_,i)=>i),k=0,right=0,miss=[];const $=x=>document.getElementById(x);
function mix(a){for(let i=a.length-1;i>0;i--){const j=Math.random()*(i+1)|0;[a[i],a[j]]=[a[j],a[i]]}return a}
function show(){const c=D[L[k]];$('n').textContent=`Question ${k+1} of ${L.length}`;document.querySelector('#bar i').style.width=100*k/L.length+'%';$('q').textContent=c.q;$('why').textContent='';$('next').hidden=true;$('os').replaceChildren(...mix(c.options.map((t,i)=>({t,i}))).map(o=>{const b=document.createElement('button');b.className='o';b.textContent=o.t;b.r=o.i===c.answer;b.onclick=()=>{for(const x of $('os').children){x.disabled=true;if(x.r)x.classList.add('ok')}if(b.r)right++;else{b.classList.add('no');miss.push(L[k])}$('why').textContent=(b.r?'Right. ':'Not this one. ')+c.why;$('next').hidden=false;$('next').focus()};return b}))}
$('next').onclick=()=>{if(++k<L.length)return show();document.querySelector('#bar i').style.width='100%';$('n').textContent='';$('q').textContent=`${right} of ${L.length} right`;$('os').replaceChildren();$('why').textContent=miss.length?'Go again with the ones you missed.':'All of them. Come back in a few days to check they stayed.';$('next').textContent=miss.length?'Practise the missed ones':'Start again';L=miss.length?mix([...miss]):mix(D.map((_,i)=>i));k=-1;right=0;miss=[]};show()</script></html>"""


def tree_svg(t: dict) -> str:
    """A mind map drawn sideways: {"name":..,"children":[..]}"""
    rows, out = [0], []
    W = (230, 290, 360)

    def place(n, d):
        kids = [place(c, d + 1) for c in n.get("children") or []] if d < 2 else []
        text, ln = str(n["name"]), []
        for w in text.split():
            if ln and len(ln[-1]) + len(w) < (26, 32, 42)[d]:
                ln[-1] += " " + w
            else:
                ln.append(w)
        ln = ln[:4] or ["?"]
        h = 14 + 18 * len(ln)
        if kids:
            y = (kids[0][1] + kids[-1][1]) / 2
        else:
            y = rows[0] + h / 2
            rows[0] += h + 10
        x = sum(W[:d]) + 50 * d + 10
        for kx, ky in kids:
            out.append(f'<path d="M{x + W[d]} {y}C{x + W[d] + 28} {y} {kx - 28} {ky} {kx} {ky}" fill="none" stroke="#b97700" stroke-width="{2.4 - d * .7}"/>')
        fill = ("#b97700", "#fbe3b0", "#f4f1f8")[d]
        out.append(f'<rect x="{x}" y="{y - h / 2}" width="{W[d]}" height="{h}" rx="9" fill="{fill}"/>' + "".join(
            f'<text x="{x + 12}" y="{y - h / 2 + 22 + 18 * i}" fill="{"#fff" if d == 0 else "#1c1a22"}" font-weight="{600 if d < 2 else 400}">{html.escape(s)}</text>' for i, s in enumerate(ln)))
        return x, y
    place(t, 0)
    w, h = sum(W) + 130, rows[0] + 20
    return f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 -10 {w} {h}" width="{w}" height="{h}" font-family="Segoe UI,sans-serif" font-size="14"><rect y="-10" width="{w}" height="{h}" fill="#fff"/>{"".join(out)}</svg>'


def share_days(chapters: list[dict], first: date, exam: date, hours: float) -> tuple[list[tuple[date, str, float]], float]:
    """Spread chapters over the days before an exam, keeping the last fifth for going over it all."""
    days = [first + timedelta(i) for i in range((exam - first).days)]
    if not days:
        raise Bad("the exam has to be after today")
    last = max(1, round(len(days) * .2)) if len(days) > 2 else 0
    learn = days[:len(days) - last]
    need = sum(c["hours"] for c in chapters)
    room = hours * len(learn)
    k = min(1.0, room / need)                          # not enough time: everything shrinks alike
    out, i, left = [], 0, hours
    for c in chapters:
        h = c["hours"] * k
        while h > 0.01 and i < len(learn):
            t = min(h, left)
            out.append((learn[i], c["name"], t))
            h, left = h - t, left - t
            if left < 0.01:
                i, left = i + 1, hours
    hard = [c["name"] for c in sorted(chapters, key=lambda c: -c["hours"])]
    for n, d in enumerate(days[len(learn):]):
        out.append((d, "Go over: " + ", ".join(hard[n::last][:3] or hard[:2]) + "; one timed paper", hours))
    return out, k


def register_jobstudy(reg, ctx) -> None:
    D, job = Desk(ctx), maker(reg)

    def cards_ok(d):
        o = [{"q": str(c["q"]).strip(), "a": str(c["a"]).strip()} for c in d if str(c["q"]).strip() and str(c["a"]).strip()]
        if not o:
            raise ValueError("no cards")
        return o

    def quiz_ok(d):
        o = []
        for x in d:
            ops = [str(s) for s in x["options"]]
            if len(ops) < 3 or len(set(map(str.lower, ops))) != len(ops) or not 0 <= int(x["answer"]) < len(ops):
                continue
            o.append({"q": str(x["q"]), "options": ops, "answer": int(x["answer"]), "why": str(x.get("why", ""))})
        if not o:
            raise ValueError("each question needs different options and a valid answer number")
        return o

    async def quiz(r, count):
        d = await D.ask_json(f"Write {count} multiple-choice questions that test understanding of the material, not just memory. "
                             'Shape: [{"q": question, "options": [4 different answers], "answer": index of the right one from 0, "why": one sentence saying why it is right}]. '
                             "Wrong options must be believable mistakes and clearly wrong.", r.text, quiz_ok)
        q = D.file(r.name + " quiz", "html")
        t = html.escape(r.name + " quiz")
        q.write_text(QUIZ.replace("STYLE", STYLE).replace("TITLE", t).replace("DATA", esc(d)), encoding="utf-8")
        return len(d), q

    @job("study_pack", "Turn a chapter, PDF, web page or recorded lecture into a whole study pack: revision notes as a PDF, "
         "memory cards added to the card deck, and a quiz page to practise on.", {"source": SRC, "deck": STR, "cards": INT}, ["source"])
    async def study_pack(source, deck="", cards=20):
        r = await D.read(source)
        n = max(5, min(int(cards), 50))
        D.say("Writing notes, cards and a quiz")
        notes, cs, (qn, qp) = await asyncio.gather(
            D.ask("Write revision notes from the material: a two-sentence overview, then a heading for each topic with short points, "
                  "every definition, formula, law, reaction and date it gives, common mistakes, and a last section 'Likely exam questions' with five questions.", r.text),
            D.ask_json(f'Write {n} memory cards from the material. Shape: [{{"q": short question, "a": answer in at most 25 words}}]. One fact a card, most important first.', r.text, cards_ok),
            quiz(r, 12))
        name = deck or r.name[:40]
        have = {plain(c["name"]) for c in T.rows("cards")}
        new = [c for c in cs if plain(c["q"]) not in have]
        for c in new:
            T.put("cards", name=c["q"], answer=c["a"], deck=name, due=date.today().isoformat(), ease=2.5, gap=0, right=0)
        p = await D.save(f"{r.name} notes", f"# {r.name}\n\n{re.sub(r'^# .*', '', notes, count=1).strip()}\n")
        return f"notes -> {p}\nquiz, {qn} questions -> {qp}\n{len(new)} memory cards added to {name}; say 'cards due' to practise\n{r.note}".strip()

    @job("quiz_page", "Make a multiple-choice quiz from any material as a page that opens in the browser, marks itself, explains "
         "each answer and repeats the ones you missed. Works offline and can be sent to friends.", {"source": SRC, "count": INT}, ["source"])
    async def quiz_page(source, count=15):
        r = await D.read(source)
        n, p = await quiz(r, max(3, min(int(count), 40)))
        return f"{n} questions -> {p}\n{r.note}".strip()

    @job("mind_map", "Draw a mind map picture of a chapter, article or idea: the main topic, its branches and their key points.",
         {"source": SRC}, ["source"])
    async def mind_map(source):
        r = await D.read(source)

        def ok(d):
            if not d.get("name") or not 2 <= len(d["children"]) <= 12:
                raise ValueError("needs a name and 2 to 12 children")
            for c in d["children"]:
                c["name"], c["children"] = str(c["name"]), [{"name": str(x["name"] if isinstance(x, dict) else x)} for x in (c.get("children") or [])[:7]]
        t = await D.ask_json('Make a mind map of the material. Shape: {"name": topic, "children": [{"name": branch, "children": [{"name": key point in at most 12 words}]}]}. '
                             "4 to 8 branches, 2 to 6 points each.", r.text, ok)
        q = D.file(r.name + " mind map", "svg")
        q.write_text(tree_svg(t), encoding="utf-8")
        return f"{len(t['children'])} branches -> {q}\n" + "\n".join(f"- {c['name']}" for c in t["children"]) + (f"\n{r.note}" if r.note else "")

    @job("test_paper", "Write an exam-style question paper from a chapter or topic, with marks for each question, as a PDF, and the "
         "answers with a marking scheme as a second PDF. Then mark_answers can mark what you write.",
         {"source": SRC, "marks": INT, "minutes": INT, "board": STR, "subject": STR}, ["source"])
    async def test_paper(source, marks=40, minutes=0, board="ICSE Class 10", subject=""):
        r = await D.read(source)
        marks = max(5, min(int(marks), 100))

        def ok(d):
            qs = [q for s in d["sections"] for q in s["questions"]]
            for q in qs:
                q["marks"] = int(q["marks"])
                q["q"], q["answer"] = str(q["q"]), str(q["answer"])
                if q["marks"] < 1:
                    raise ValueError("every question needs marks")
            got = sum(q["marks"] for q in qs)
            if got != marks:
                raise ValueError(f"the marks add up to {got}, not {marks}")
        D.say("Writing the paper")
        try:
            d = await D.ask_json(f"Write a {marks}-mark question paper in the style of {board}{' ' + subject if subject else ''}, only on what the material (or the topic it names) covers. "
                                 'Shape: {"title": text, "sections": [{"name": "Section A", "note": instruction, "questions": [{"q": question, "marks": whole number, "answer": model answer with how each mark is earned}]}]}. '
                                 f"Mix short, reasoning, numerical and long questions as that board does. The marks must add up to exactly {marks}.", r.text, ok)
        except Bad as e:
            raise Bad(f"{e}. A smaller number of marks usually works.") from None
        mins = int(minutes) or round(marks * 1.5)
        n, qp, ap, flat = 0, [], [], []
        for s in d["sections"]:
            qp.append(f"\n## {s['name']}\n\n*{s.get('note', '')}*\n")
            ap.append(f"\n## {s['name']}\n")
            for q in s["questions"]:
                n += 1
                qp.append(f"**{n}.** {q['q']}  **[{q['marks']}]**\n")
                ap.append(f"**{n}.** [{q['marks']}] {q['answer']}\n")
                flat.append({"n": n, "q": q["q"], "marks": q["marks"], "answer": q["answer"]})
        name = str(d.get("title") or r.name)[:60]
        a = await D.save(f"{name} paper", f"# {name}\n\nTime: {mins} minutes. Marks: {marks}.\n" + "\n".join(qp))
        b = await D.save(f"{name} answers", f"# {name}: answers and marking\n" + "\n".join(ap))
        k = T.put("test-papers", name=name, subject=subject or name, marks=marks, minutes=mins, questions=flat)
        return f"paper {k['id']}: {n} questions, {marks} marks, {mins} minutes -> {a}\nanswers -> {b}\nWhen it is done, give me a photo or the text of your answers to mark.\n{r.note}".strip()

    @job("mark_answers", "Mark written answers against a paper made by test_paper, or against a question you give. Answers can be photos of "
         "handwriting, a PDF or typed text. Gives marks for each question, what was missing, and saves the score.",
         {"answers": {"type": "string", "description": "photo files (comma separated), a PDF, a document or typed text"},
          "paper": {"type": "string", "description": "paper number or name; the newest if left out"},
          "question": {"type": "string", "description": "for one question that is not from a saved paper"}, "marks": INT}, ["answers"])
    async def mark_answers(answers, paper="", question="", marks=5):
        if question:
            qs, name = [{"n": 1, "q": question, "marks": int(marks), "answer": "(use your own knowledge of the syllabus)"}], ""
        else:
            ps = T.rows("test-papers")
            ps = [x for x in ps if str(paper).lower() in (str(x["id"]), x["name"].lower()) or (paper and str(paper).lower() in x["name"].lower())] if paper else ps
            if not ps:
                raise Bad("there is no saved paper like that; make one with test_paper, or give the question itself")
            qs, name = ps[-1]["questions"], ps[-1]["name"]
        first = str(answers).split(",")[0].split("\n")[0].strip().strip('"')
        pics, text = [], ""
        if re.search(r"\.(png|jpe?g|webp|bmp|tiff?|pdf)$", first, re.I) or (len(first) < 300 and Path(first).expanduser().is_dir()):
            pics = await asyncio.to_thread(D.photos, answers)
        else:
            text = (await D.read(answers)).text
        want = {q["n"]: q["marks"] for q in qs}

        def ok(d):
            o = {int(x["n"]): x for x in d["marks"] if int(x["n"]) in want}
            if len(o) != len(want):
                raise ValueError(f"marks are needed for every question: {sorted(want)}")
            for n, x in o.items():
                x["got"] = max(0.0, min(float(want[n]), round(float(x["got"]) * 2) / 2))
            d["marks"] = [o[n] for n in sorted(o)]
        D.say("Marking")
        d = await D.ask_json("Mark this student's answers strictly but fairly, as a board examiner would. Give method marks. An unanswered question gets 0. "
                             'Shape: {"marks": [{"n": question number, "got": marks, "read": the answer as you read it in at most 15 words, "missing": what lost marks, or ""}], '
                             '"topics": [{"name": weak topic, "lost": marks}], "advice": the two most useful things to do next}.\n\n'
                             f"Questions and model answers:\n{json.dumps(qs, ensure_ascii=False)}" + ("\n\nThe student's answers are in the pictures." if pics else ""), text, ok, pics)
        got, of = sum(x["got"] for x in d["marks"]), sum(want.values())
        o = [f"{num(got)} of {of} ({100 * got / of:.0f}%)"] + [f"{x['n']}. {num(x['got'])}/{want[x['n']]}  {x.get('missing') or 'full marks' if x['got'] == want[x['n']] else x.get('missing') or ''}" for x in d["marks"]]
        if name:
            row = next(x for x in T.rows("test-papers") if x["name"] == name)
            T.put("past-papers", name=f"{row['subject']} {name}", subject=str(row["subject"]).lower(), got=got, of=of, minutes=0,
                  lost={str(t["name"]).lower(): float(t.get("lost") or 1) for t in d.get("topics") or [] if isinstance(t, dict) and t.get("name")})
        return "\n".join(o) + f"\n\nNext: {d.get('advice', '')}\nMarked by an AI, so check anything that looks wrong." + ("\nThe score is saved with your papers." if name else "")

    @job("exam_pattern", "Read a folder of past papers and work out which topics come up most, how many marks they carry, and which look due, "
         "so you know what to study first.", {"source": SRC, "subject": STR}, ["source"])
    async def exam_pattern(source, subject=""):
        r = await D.read(source)
        d = await D.ask_json("These are past exam papers. List the topics asked. "
                             'Shape: {"papers": [names or years], "topics": [{"name": topic, "in": [papers it is in], "marks": total marks over all papers, "kind": how it is usually asked}]}.', r.text,
                             lambda d: d["topics"][0]["in"] and None)
        ps, ts = [str(x) for x in d["papers"]], sorted(d["topics"], key=lambda t: (-len(t["in"]), -float(t.get("marks") or 0)))
        o = [f"# {subject or r.name}: what gets asked\n", f"{len(ps)} papers: {', '.join(ps)}\n", "| Topic | Papers | Marks in all | How it is asked |", "|---|---|---|---|"]
        o += [f"| {t['name']} | {len(set(map(str, t['in'])))} of {len(ps)} | {num(float(t.get('marks') or 0))} | {t.get('kind', '')} |" for t in ts]
        gone = [t["name"] for t in ts if len(ps) > 2 and len(t["in"]) >= 2 and ps[-1] not in map(str, t["in"])]
        if gone:
            o.append(f"\nCame up before but not in the last paper listed: {', '.join(gone)}.")
        o.append("\nA pattern is a guide, not a promise. Study every topic at least once.")
        p = await D.save(f"{subject or r.name} exam pattern", "\n".join(o))
        return "\n".join(f"{t['name']}: {len(set(map(str, t['in'])))} of {len(ps)} papers, {num(float(t.get('marks') or 0))} marks" for t in ts[:12]) + f"\n-> {p}\n{r.note}"

    @job("study_plan_from", "Make a day-by-day study plan from a syllabus or list of chapters up to an exam date, with more time for the harder "
         "ones and the last days for revision and timed papers.",
         {"source": SRC, "exam_date": {"type": "string", "description": "YYYY-MM-DD or words such as 'in 3 weeks'"}, "hours_a_day": NUM, "weak_at": STR}, ["source", "exam_date"])
    async def study_plan_from(source, exam_date, hours_a_day=2, weak_at=""):
        end = T.day(exam_date)
        h = max(.5, min(float(hours_a_day), 14))
        if end <= date.today():
            raise Bad("the exam has to be after today")
        r = await D.read(source)

        def ok(d):
            o = [{"name": str(c["name"]), "hours": max(.5, min(float(c["hours"]), 40))} for c in d]
            if not o:
                raise ValueError("no chapters")
            return o
        ch = await D.ask_json('List the chapters or topics to study, in a sensible order. Shape: [{"name": chapter, "hours": hours a good student needs to learn it and practise}].'
                              + (f" The student is weak at: {weak_at}. Give those more hours." if weak_at else ""), r.text, ok)
        plan, k = share_days(ch, date.today() + timedelta(1), end, h)
        days: dict[date, list] = {}
        for d, n, t in plan:
            days.setdefault(d, []).append(n if n.startswith("Go over") else f"{n} ({t:.1f} h)")
        body = "\n".join(f"| {d:%a %d %b} | {'; '.join(x)} | |" for d, x in days.items())
        p = await D.save(f"{r.name} study plan", f"# Study plan to {end:%d %B %Y}\n\n{num(h)} hours a day, {len(ch)} chapters.\n\n| Day | Work | Done |\n|---|---|---|\n{body}\n")
        first = "\n".join(f"{d:%a %d %b}: {'; '.join(x)}" for d, x in list(days.items())[:4])
        return f"{first}\n... to {end:%d %b} -> {p}" + (f"\nThere is only time for {100 * k:.0f}% of the hours these chapters need. More hours a day, or start with the topics worth most marks." if k < .95 else "")

    @job("solve_photo", "Help with a question in a photo or on the screen now. how is hints (a nudge, not the answer), steps (full working) or "
         "check (find the mistake in your own working).", {"source": {"type": "string", "description": "a picture file; left out means the screen"}, "how": STR, "note": STR}, tier=Tier.SAFE)
    async def solve_photo(source="", how="steps", note=""):
        ask = {"hints": "Give three hints for this question, each giving away a little more. Do not give the final answer.",
               "steps": "Read the question exactly, write it out, then solve it step by step with the reason for each step, units, and the final answer in bold. Check the answer by a second method and say if they agree.",
               "check": "This is a student's working. Say whether it is right. If not, point to the first wrong line, say why it is wrong, and give the corrected working from there."}.get(how)
        if not ask:
            raise Bad("how is hints, steps or check")
        pic = await asyncio.to_thread(D.photo, source)
        return await D.ask(ask + " If no question can be read in the picture, say so." + (f" The student adds: {note}" if note else ""), images=[pic])

    @job("handwriting_to_notes", "Turn photos or scans of handwritten pages into tidy typed notes, with tables, formulas and headings kept. "
         "Words it is unsure of are marked.", {"source": {"type": "string", "description": "photo files, a folder of photos or a PDF, up to 8 pages"}, "name": STR}, ["source"])
    async def handwriting_to_notes(source, name=""):
        pics = await asyncio.to_thread(D.photos, source)
        t = await D.ask("Copy out what is written on these pages in order, as Markdown. Keep the writer's own words, headings, lists, tables and formulas. "
                        "Do not add, explain or correct anything. Write [?] after a word you are not sure of, and [drawing: what it shows] for a sketch.", images=pics)
        p = await D.save(name or (Path(str(source).split(",")[0].strip().strip('"')).stem + " typed"), t)
        n = t.count("[?]")
        return f"{len(pics)} pages, {len(t.split())} words" + (f", {n} words to check" if n else "") + f" -> {p}\n\n{t[:1200]}"

    @job("essay_feedback", "Feedback on an essay, letter or story: a mark with reasons, what works, the three changes that would help most shown on your "
         "own sentences, and language slips. It does not rewrite it for you.", {"source": SRC, "task": STR, "out_of": INT}, ["source"], Tier.SAFE)
    async def essay_feedback(source, task="", out_of=20):
        r = await D.read(source)

        def ok(d):
            d["mark"] = max(0, min(float(out_of), float(d["mark"])))
            w = plain(r.text)
            d["changes"] = [c for c in d["changes"] if plain(str(c["yours"])) in w]
            d["slips"] = [s for s in d.get("slips") or [] if plain(str(s["yours"])) in w and str(s["yours"]).strip() != str(s["right"]).strip()]
        d = await D.ask_json(f"Give feedback on this writing{f' for the task: {task}' if task else ''}, as a board examiner in English would. "
                             f'Shape: {{"mark": number out of {out_of}, "why": two sentences, "works": [two or three real strengths], "changes": [{{"yours": an exact sentence from it, "better": how it could go, "because": reason}}], '
                             '"slips": [{"yours": exact words with the mistake, "right": corrected}]}. Three changes. Quote exactly.', r.text, ok)
        o = [f"{num(d['mark'])} of {out_of}: {d['why']}", "", "What works"] + [f"- {x}" for x in d["works"]] + ["", "Change first"]
        o += [f"- \"{c['yours']}\"\n  could be: {c['better']}\n  because {c['because']}" for c in d["changes"]]
        if d["slips"]:
            o += ["", "Slips"] + [f"- {s['yours']} -> {s['right']}" for s in d["slips"][:15]]
        return "\n".join(o)
