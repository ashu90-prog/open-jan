"""Whole jobs written as data: one line each in assistant/jobs/*.txt.

    name | what it does | inputs | result | how it must be done

inputs   words from FIELDS; `?` marks an optional one, `source` is read (file, folder, web page,
         recording, text), `photo` is looked at
result   doc    a finished document, saved and shown
         chat   the answer itself
         table  rows checked for shape and saved as a spreadsheet
         cards  questions and answers added to the revision cards
flags    +web     searches first, and only sources that were really read may be cited
         +quotes  every quotation is looked up in the source; those not found are removed
         +me      sees the owner's open work, events and records

The lines hold what is different between jobs. Reading, searching, checking and saving is
the same code for all, so a repair here repairs every one of them.
"""
from __future__ import annotations

import asyncio
import json
import re
from datetime import date
from pathlib import Path

from ...brain.jobs import Desk, plain
from ...caps import trackers as T
from ...caps.core import Bad
from ..registry import Tier, ToolResult

HERE = Path(__file__).resolve().parents[2] / "jobs"
FIELDS = {
    "source": "what to work on: a file, folder, web address, recording, or the text itself", "photo": "a picture file; empty means the screen",
    "other": "the second one: a file, web address, or the text itself", "topic": "what it is about", "goal": "what it should achieve",
    "details": "the facts to use: names, dates, numbers, what happened", "audience": "who it is for", "level": "class, age or how much is already known",
    "tone": "how it should sound", "n": "how many", "length": "how long it should be", "language": "which language", "subject": "school subject",
    "name": "the name to use", "place": "where", "budget": "how much money there is", "when": "date, time or how long there is", "have": "what is already there or already done",
    "limits": "what must be respected: rules, allergies, size, things to avoid", "options": "the choices, separated by commas", "stack": "languages, frameworks and tools used",
    "question": "the question", "answer": "the answer or attempt so far", "product": "the product, app or business", "person": "who it is about, and how you know them",
    "error": "the full error message", "items": "the list, separated by commas or lines",
}
RESULTS, FLAGS = ("doc", "chat", "table", "cards"), ("web", "quotes", "me")


def load(folder: Path = HERE) -> list[dict]:
    out = []
    for f in sorted(folder.glob("*.txt")):
        kind = f.stem
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if line.startswith("#"):
                kind = line[1:].strip()
                continue
            if not line.strip():
                continue
            p = [x.strip() for x in line.split(" | ")]
            if len(p) != 5:
                raise ValueError(f"{f.name}:{i} has {len(p)} parts")
            res, *flags = re.split(r"\s*\+", p[3])
            fields = [(w.rstrip("?"), not w.endswith("?")) for w in p[2].split()]
            if res not in RESULTS or set(flags) - set(FLAGS) or any(k not in FIELDS for k, _ in fields):
                raise ValueError(f"{f.name}:{i} {p[0]}: unknown result, flag or input")
            out.append({"name": p[0], "about": p[1], "fields": fields, "result": res, "flags": flags, "how": p[4], "kind": kind})
    return out


def about_owner(a) -> str:
    """The little that helps: facts the owner gave. Never secrets, never a guess."""
    from ...brain.experience import SECRETISH
    facts = [f"{f.key}: {f.value}" for f in a.store.facts(limit=25) if not SECRETISH.search(f"{f.key} {f.value}")]
    return f"Today is {date.today():%A %d %B %Y}. " + (f"Known about the person asking ({a.cfg.get('identity.owner')}), use only if it matters: " + "; ".join(facts)[:900] if facts else "")


def my_things(a) -> str:
    from ...kernel.jsonstate import load as read
    st, o = Path(str(a.cfg.get("paths.logs"))).parent / "state", []
    todo = [t for t in read(st / "todo.json", []) or [] if not t.get("done")]
    o += [f"to-do: {t.get('task')}" + (f" (due {t['due']})" if t.get("due") else "") for t in todo[:40]]
    o += [f"event: {e.title} on {e.next_occurrence()}" for e in a.calendar.upcoming(60)[:20]]
    if (st / "records").is_dir():
        for f in sorted((st / "records").glob("*.json")):
            rows = read(f, []) or []
            for r in rows[-25:] if isinstance(rows, list) else []:
                o.append(f"{f.stem}: " + ", ".join(f"{k} {v}" for k, v in r.items() if k != "id" and v not in ("", None, False))[:160] if isinstance(r, dict) else f"{f.stem}: {str(r)[:160]}")
    if getattr(a, "heart", None):
        o.append(a.heart.story())
    return "\n".join(o)[:14000] or "(nothing is written down yet)"


def cited(text: str, n: int) -> str:
    """Only [1]..[n] may stand; a number with no source behind it is taken out."""
    return re.sub(r"\s?\[(\d+(?:\s*,\s*\d+)*)\]", lambda m: "".join(f" [{k}]" for k in re.findall(r"\d+", m[1]) if 1 <= int(k) <= n), text)


def quotes_only_real(text: str, material: str) -> tuple[str, int]:
    """Lines quoting the source keep the quotation only if those words are in it."""
    whole, bad = plain(material), 0

    def one(m):
        nonlocal bad
        k = plain(m[1])
        if len(k.split()) < 4 or k in whole:
            return m[0]
        bad += 1
        return "(quotation removed: not in the source)"
    return re.sub(r"[\u201c\"]([^\u201d\"\n]{12,600})[\u201d\"]", one, text), bad


def save_rows(desk: Desk, title: str, rows: list[dict]) -> str:
    from openpyxl import Workbook
    from openpyxl.styles import Font
    from openpyxl.utils import get_column_letter
    wb = Workbook()
    ws, cols = wb.active, list(dict.fromkeys(k for r in rows for k in r))
    ws.append(cols)
    for r in rows:
        ws.append([v if isinstance(v := r.get(c), (int, float)) and not isinstance(v, bool) else "" if v is None else str(v) for c in cols])
    for row in ws.iter_rows():
        for c in row:
            if c.data_type == "f":                    # text that begins with "=" stays text
                c.data_type = "s"
    for i, c in enumerate(cols, 1):
        ws.cell(1, i).font = Font(bold=True)
        ws.column_dimensions[get_column_letter(i)].width = min(60, max(10, *(len(str(r.get(c, ""))) + 2 for r in rows)))
    ws.freeze_panes = "A2"
    p = desk.file(title, "xlsx")
    wb.save(p)
    return str(p)


def rows_ok(d):
    d = d.get("rows") if isinstance(d, dict) and isinstance(d.get("rows"), list) else d
    if not isinstance(d, list) or not d or not all(isinstance(r, dict) and r for r in d):
        raise ValueError("expected a list of objects, one per row")
    empty = {"", "none", "n/a", "not found", "unknown", "-", "null", "not given", "not specified"}
    if all(str(v).strip().lower() in empty for r in d for v in r.values()):
        raise Bad("nothing of that kind is in what you gave me")
    return [{str(k): (", ".join(map(str, v)) if isinstance(v, list) else json.dumps(v, ensure_ascii=False) if isinstance(v, dict) else v) for k, v in r.items()} for r in d]


def show_rows(rows: list[dict], most: int = 40) -> str:
    cols = list(dict.fromkeys(k for r in rows for k in r))
    cell = lambda v: str("" if v is None else v).replace("|", "/").replace("\n", " ")
    t = "| " + " | ".join(cols) + " |\n|" + "---|" * len(cols) + "\n" + "\n".join("| " + " | ".join(cell(r.get(c)) for c in cols) + " |" for r in rows[:most])
    return t + (f"\n\n{len(rows) - most} more rows are in the file." if len(rows) > most else "")


async def do(desk: Desk, j: dict, k: dict) -> str:
    title, notes, material, images = j["name"].replace("_", " ").capitalize(), [], [], None
    given = []
    for f, needed in j["fields"]:
        v = str(k.get(f, "") if k.get(f) is not None else "").strip()
        if f == "photo":
            images = await asyncio.to_thread(desk.photos, v) if v else [await asyncio.to_thread(desk.photo, "")]
        elif not v:
            if needed:
                raise Bad(f"{j['name']} needs {f}: {FIELDS[f]}")
        elif f in ("source", "other"):
            r = await desk.read(v)
            material.append(f"[{'first' if f == 'source' else 'second'}: {r.name}]\n{r.text}" if any(x == "other" for x, _ in j["fields"]) else r.text)
            title = f"{title} - {r.name}"
            if r.note:
                notes.append(r.note.strip())
        else:
            given.append(f"{f}: {v}")
            if f in ("topic", "name", "product", "goal", "question") and " - " not in title:
                title = f"{title} - {' '.join(v.split()[:7])}"
    if k.get("extra"):
        given.append(f"also: {k['extra']}")
    a = desk.ctx.assistant
    job = f"{about_owner(a)}\n\nJOB: {j['about']}.\nHOW: {j['how']}\n\n" + ("GIVEN:\n" + "\n".join(given) if given else "")
    if "me" in j["flags"]:
        material.append("[the owner's own records]\n" + my_things(a))
    srcs: list = []
    if "web" in j["flags"]:
        what = "; ".join(given) or title
        qs = await desk.ask_json(f"{about_owner(a)}\nWrite 3 short web searches that together find what this job needs: {j['about']}. {what[:1500]}\nReturn a JSON list of 3 strings.",
                                 check=lambda d: [str(x) for x in d][:3] if isinstance(d, list) and d else (_ for _ in ()).throw(ValueError("a list of strings")))
        srcs, missed = await desk.search(qs)
        if not srcs:
            raise Bad("pages were found but none could be read; try again in a few minutes")
        material.append("\n\n".join(f"[{i}] {s.name} ({s.where})\n{s.text}" for i, s in enumerate(srcs, 1)))
        job += ("\n\nThe material holds numbered web pages. Put the number after each fact taken from one, like [2]. Say when they disagree or are old. "
                "What the pages do not say may only be written if marked (my own knowledge, not checked).")
        if missed:
            notes.append(f"{len(missed)} pages could not be read.")
    text = "\n\n".join(material)
    desk.say(f"Working on: {j['name'].replace('_', ' ')}")
    if j["result"] == "table":
        rows = await desk.ask_json(job + "\n\nReturn a JSON list of objects, one per row, all with the same short keys in the same order. Numbers as numbers.", text, rows_ok, images)
        return "\n\n".join([show_rows(rows), f"Saved: {save_rows(desk, title, rows)}", *source_list(srcs), *notes])
    if j["result"] == "cards":
        def ok(d):
            d = [x for x in d if str(x.get("q", "")).strip() and str(x.get("a", "")).strip()]
            if not d:
                raise ValueError("no cards with q and a")
            return d
        cards = await desk.ask_json(job + '\n\nReturn a JSON list of {"q":"question","a":"answer"}. One fact each; the question must make sense by itself.', text, ok, images)
        for c in cards:
            T.card_add(one_line(c["q"]), one_line(c["a"]), title[:60])      # the job itself was already allowed
        return "\n".join([f"{len(cards)} cards added to {title[:60]}", *[f"- {c['q']}: {c['a']}" for c in cards[:12]], *notes])
    out = await desk.ask(job, text, images)
    if srcs:
        out = cited(out, len(srcs))
    if "quotes" in j["flags"]:
        out, bad = quotes_only_real(out, text)
        if bad:
            notes.append(f"{bad} quotation{'s' if bad > 1 else ''} did not match the source and {'were' if bad > 1 else 'was'} removed.")
    if j["result"] == "chat":
        return "\n\n".join([out, *source_list(srcs), *notes])
    whole = out if re.match(r"\s*#", out) else f"# {title}\n\n{out}"
    where = await desk.save(title, "\n\n".join([whole, *source_list(srcs)]))
    return "\n\n".join([out if len(out) < 3500 else out[:3000].rsplit("\n", 1)[0] + "\n\n(the rest is in the file)", f"Saved: {where}", *source_list(srcs), *notes])


def one_line(s) -> str:
    return re.sub(r"\s+", " ", str(s)).replace("|", "/").strip()


def source_list(srcs) -> list[str]:
    return ["## Sources\n" + "\n".join(f"{i}. [{s.name[:90].replace('[', '(').replace(']', ')')}]({s.where})" for i, s in enumerate(srcs, 1))] if srcs else []


def register_jobs(reg, ctx) -> int:
    desk, jobs = Desk(ctx), load()
    for j in jobs:
        props = {f: {"type": "string", "description": FIELDS[f]} for f, _ in j["fields"]}
        props["extra"] = {"type": "string", "description": "anything else that matters"}

        def make(j):
            async def run(**k):
                try:
                    return ToolResult(True, await do(desk, j, k))
                except Bad as e:
                    return ToolResult(False, str(e))
            return run
        if reg.get(j["name"]) is not None:
            raise ValueError(f"job {j['name']} has the name of a feature that already exists")
        reg.tool(j["name"], j["about"], {"type": "object", "properties": props, "required": [f for f, need in j["fields"] if need and f != "photo"]},
                 Tier.SAFE if j["result"] == "chat" else Tier.WRITE)(make(j))
        t = reg.get(j["name"])
        t.job, t.group = True, j["kind"]
    return len(jobs)
