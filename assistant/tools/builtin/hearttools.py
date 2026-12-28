"""Everything Jan feels or remembers about its owner can be asked for, changed and removed."""
from __future__ import annotations

import random
import re
import time
from datetime import date, timedelta

from ..registry import Tier, ToolResult

STR, INT = {"type": "string"}, {"type": "integer"}


def register_heart(reg, ctx) -> None:
    def heart():
        return getattr(ctx.assistant, "heart", None)

    def tool(name, about, props=None, need=(), tier=Tier.SAFE):
        def deco(fn):
            def run(**k):
                h = heart()
                if h is None:
                    return ToolResult(False, "Jan is still starting; try again in a moment")
                r = fn(h, **k)
                h.save()
                return r if isinstance(r, ToolResult) else ToolResult(True, r)
            run.__name__ = name
            reg.tool(name, about, {"type": "object", "properties": props or {}, "required": list(need)}, tier)(run)
            return fn
        return deco

    no = lambda t: ToolResult(False, t)

    def setting(key, value):
        ctx.assistant.cfg.set(key, value, persist=True)

    @tool("how_jan_feels", "How Jan feels right now and why.")
    def _(h):
        m = h.mood()
        return f"{m['word']}" + (f", because {m['why']}" if m["why"] else "") + ". These are simple states of a program that come from what really happens, not a person's feelings."

    @tool("our_story", "How long we have worked together, jobs done, wins you told me and what is coming.")
    def _(h):
        return h.story()

    @tool("set_tone", "Change how Jan talks: warm, playful or straight.", {"tone": {"type": "string", "enum": ["warm", "playful", "straight"]}}, ["tone"])
    def _(h, tone):
        if tone not in ("warm", "playful", "straight"):
            return no("warm, playful or straight")
        setting("identity.tone", tone)
        return {"warm": "Warm it is.", "playful": "Playful. You asked for it.", "straight": "Straight. Done."}[tone]

    @tool("call_me", "Change the name Jan calls you by; empty goes back to your first name.", {"name": STR})
    def _(h, name=""):
        name = re.sub(r"[^\w .'-]", "", name).strip()[:30]
        setting("identity.call_me", name)
        return f"I'll call you {name}." if name else "Back to your first name."

    @tool("feelings_level", "Show Jan's feelings fully, quietly without reasons, or switch them off.", {"level": {"type": "string", "enum": ["full", "quiet", "off"]}}, ["level"])
    def _(h, level):
        if level not in ("full", "quiet", "off"):
            return no("full, quiet or off")
        setting("identity.feelings", level)
        return {"full": "My feelings show, with the reason.", "quiet": "They show, without reasons.", "off": "Off. Just the work."}[level]

    @tool("check_ins", "Let Jan ask once how an exam or event went, or stop it asking.", {"on": {"type": "boolean"}}, ["on"])
    def _(h, on):
        setting("identity.check_ins", bool(on))
        return "I'll ask once after something you said was coming." if on else "I won't ask how things went."

    @tool("tell_win", "Tell Jan about something you achieved so that it is kept with the date.", {"win": STR, "when": STR}, ["win"])
    def _(h, win, when=""):
        from ...brain.heart import when as day
        d = day(when) if when else date.today()
        if d is None or d > date.today():
            return no("give a day that has been, like yesterday or 12 March 2026")
        h.d["wins"] = sorted(h.d["wins"] + [{"at": d.isoformat(), "text": win[:160]}], key=lambda w: w["at"])[-200:]
        h.feel("excited", .9, "you had a win")
        return f"Kept: {win[:160]}. That is win number {len(h.d['wins'])}."

    @tool("wins_kept", "The wins Jan has kept for you, newest first.", {"find": STR})
    def _(h, find=""):
        w = [x for x in h.d["wins"] if find.lower() in x["text"].lower()]
        return "\n".join(f"- {x['at']}: {x['text']}" for x in reversed(w)) or "no wins kept yet; say \"I finished ...\" or use tell_win"

    @tool("a_win_from_before", "Reminds you of one thing you managed before.")
    def _(h):
        if not h.d["wins"]:
            return "You have not told me about a win yet. Tell me one, even a small one."
        w = random.choice(h.d["wins"])
        n = (date.today() - date.fromisoformat(w["at"])).days
        return f"{'Today' if n == 0 else 'Yesterday' if n == 1 else f'{n} days ago'} you told me: \u201c{w['text']}\u201d"

    @tool("forget_win", "Remove a win Jan kept.", {"find": STR}, ["find"])
    def _(h, find):
        hit = [x for x in h.d["wins"] if find.lower() in x["text"].lower()]
        if len(hit) != 1:
            return no(f"{len(hit)} wins match {find!r}" + (": " + "; ".join(x["text"][:50] for x in hit[:5]) if hit else ""))
        h.d["wins"].remove(hit[0])
        return f"Removed: {hit[0]['text']}"

    @tool("ask_me_later", "Have Jan ask how something went, once, after its day.", {"what": STR, "on": STR}, ["what", "on"])
    def _(h, what, on):
        from ...brain.heart import when as day
        d = day(on)
        if d is None or d < date.today():
            return no("give a day from today on, like tomorrow, on Friday or 4 March")
        h.d["ahead"] = [x for x in h.d["ahead"] if x["what"] != what.lower()] + [{"what": what.lower()[:60], "on": d.isoformat(), "asked": False}]
        return f"I'll ask how the {what} went after {d:%A %d %B}." + ("" if h.a.cfg.get("identity.check_ins", True) else " Check-ins are off now; turn them on with check_ins.")

    @tool("coming_up_for_me", "The exams and events you mentioned that Jan is keeping in mind.")
    def _(h):
        a = sorted((x for x in h.d["ahead"] if x["on"] >= date.today().isoformat()), key=lambda x: x["on"])
        return "\n".join(f"- {date.fromisoformat(x['on']):%A %d %B}: {x['what']}" for x in a) or "nothing you mentioned is coming up"

    @tool("forget_coming_up", "Make Jan forget an exam or event you mentioned.", {"what": STR}, ["what"])
    def _(h, what):
        n = len(h.d["ahead"])
        h.d["ahead"] = [x for x in h.d["ahead"] if what.lower() not in x["what"]]
        return f"Forgotten: {n - len(h.d['ahead'])}" if n > len(h.d["ahead"]) else no(f"nothing called {what!r} is kept")

    @tool("what_i_ask_often", "What you ask Jan most, with how often and around what time.")
    def _(h):
        r = sorted((a for a in h.d["asks"].values() if a["n"] > 1), key=lambda a: -a["n"])[:15]
        return "\n".join(f"- {a['t']}: {a['n']} times, last around {a['h'][-1]:02d}:00" for a in r) or "nothing has been asked twice yet"

    @tool("clear_often_asked", "Clear the list of what you ask often.", tier=Tier.WRITE)
    def _(h):
        n = len(h.d["asks"])
        h.d["asks"] = {}
        return f"cleared {n} entries"

    @tool("what_jan_noticed", "What Jan has noticed about how you like to work, before it is folded into its note.")
    def _(h):
        p = h.a.persona
        o = [f"- {x.kind}: {x.text}" for x in p._pending[-25:]]
        return ("The note I work from:\n" + (p.text() or "(empty so far)") + "\n\nNoticed since:\n" + ("\n".join(o) or "- nothing yet"))

    @tool("forget_noticed", "Remove things Jan noticed about you that contain some words; empty words remove all of them.", {"find": STR}, tier=Tier.WRITE)
    def _(h, find=""):
        p = h.a.persona
        n = len(p._pending)
        p._pending = [x for x in p._pending if find and find.lower() not in x.text.lower()]
        p._since_distil = len(p._pending)
        p._keep()
        return f"removed {n - len(p._pending)} of {n}"

    @tool("good_day_box_add", "Put something in your good-day box: what helps you on a bad day.", {"thing": STR}, ["thing"])
    def _(h, thing):
        b = h.d.setdefault("box", [])
        if thing[:160] not in b:
            b.append(thing[:160])
        h.d["box"] = b[-60:]
        return f"In the box ({len(b)} now): {thing[:160]}"

    @tool("good_day_box", "Takes things from your good-day box when a day is bad, with a win from before.")
    def _(h):
        b = h.d.get("box", [])
        if not b:
            return "The box is empty. Tell me what helps you on a bad day: a song, a person, a place, a walk."
        w = random.choice(h.d["wins"])["text"] if h.d["wins"] else ""
        return "From your box:\n" + "\n".join(f"- {x}" for x in random.sample(b, min(3, len(b)))) + (f"\n\nAnd you once told me: \u201c{w}\u201d" if w else "")

    @tool("days_we_talked", "On which days you talked with Jan, and the longest run of days.")
    def _(h):
        d = [date.fromisoformat(x) for x in h.d["days"]]
        best = run = 1 if d else 0
        for a, b in zip(d, d[1:]):
            run = run + 1 if b - a == timedelta(1) else 1
            best = max(best, run)
        return f"{len(d)} days since {d[0]:%d %B %Y}; longest run {best} days. Missing a day is fine." if d else "no days yet"

    @tool("jan_remembers", "Everything Jan keeps about you, in one place, with how to remove each part.")
    def _(h):
        f = [f"- {x.key}: {x.value}" for x in h.a.store.facts(limit=100)]
        return (h.story() + "\n\nFacts (remove with forget):\n" + ("\n".join(f) or "- none") + f"\n\nGood-day box: {len(h.d.get('box', []))} things. Questions counted: {len(h.d['asks'])} (clear_often_asked). "
                f"Noticed: {len(h.a.persona._pending)} (forget_noticed). All of it is on this PC, in {h.path}.")

    @tool("start_fresh_with_jan", "Clear Jan's feelings, wins, events and counts about you. Notes and facts stay.", {"sure": {"type": "boolean"}}, ["sure"], Tier.DANGEROUS)
    def _(h, sure):
        if not sure:
            return no("say that you are sure; this cannot be undone")
        keep = h.path.with_name(f"heart-before-{time.strftime('%Y%m%d-%H%M%S')}.json")
        h.save()
        keep.write_bytes(h.path.read_bytes())
        h.d.clear()
        h.fill()
        return f"We start fresh. A copy of what was there is in {keep.name}."
