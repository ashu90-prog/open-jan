"""Scheduled tasks by chat: put one in, look at them, change them. And the settings of the daily shorts.

A task that comes from Telegram is kept as "waiting". No tool here can allow it: that is a button in Jan's window only,
or the switch "Always allow" for Telegram, which is there too.
"""
from __future__ import annotations

import asyncio

from datetime import datetime, timedelta

from ...kernel.bus import FROM
from ..registry import Tier, ToolResult

STR, INT, BOOL = {"type": "string"}, {"type": "integer"}, {"type": "boolean"}
CHANNEL = {"type": "string", "enum": ["town", "explainer", "song"]}


def _obj(props: dict, need=()) -> dict:
    return {"type": "object", "properties": props, "required": list(need)}


def day(word: str, now: datetime) -> str:
    """'today', 'tomorrow', 'friday', '2026-12-28' -> the date."""
    from ...scheduler.plan import DAYS
    w = (word or "").strip().lower()
    if w in ("", "today", "aaj"):
        return f"{now:%Y-%m-%d}"
    if w in ("tomorrow", "kal"):
        return f"{now + timedelta(days=1):%Y-%m-%d}"
    if w[:3] in DAYS and w.isalpha():
        return f"{now + timedelta(days=(DAYS.index(w[:3]) - now.weekday()) % 7 or 7):%Y-%m-%d}"
    return datetime.fromisoformat(w).strftime("%Y-%m-%d")


def p_title(part: dict) -> str:
    return part.get("title_full", "").lower()


def register_plan(reg, ctx) -> None:
    a = ctx.assistant

    @reg.tool("schedule_task", "Put a task into Jan's schedule: Jan does it by itself at that time, once or again and again, in the background. For everything like 'every day at 7 am send me the news', 'at 5 pm back up my notes', "
              "'daily from 2 pm make and upload a short'. kind 'shorts' makes narrated vertical videos and posts them to the connected Instagram and YouTube accounts (channels: town = 'In this town' Roblox-like stories, explainer = small explainers in the Rick's style, song = song films: a Hindi song Jan writes and sings, or a named song of which a file is on this PC, as one travelling block world; put into prompt exactly: song \"<name>\" by <artist>, <n> seconds, the climax); "
              "kind 'prompt' does whatever `prompt` says. For just being reminded use remind_me.",
              _obj({"title": STR, "prompt": {**STR, "description": "What to do, complete, as if told to you at that time. For shorts: a wish for the stories, or empty."},
                    "at": {**STR, "description": "Start time, like 14:00 or 2 pm"}, "repeat": {**STR, "description": "'once', 'daily', 'weekdays', 'weekends', or days like 'mon wed fri'"},
                    "date": {**STR, "description": "Only for once: today, tomorrow or YYYY-MM-DD"}, "by": {**STR, "description": "When it should be finished, like 17:00, if the owner said so"},
                    "kind": {"type": "string", "enum": ["prompt", "shorts"]}, "channels": {"type": "array", "items": CHANNEL}, "per_day": {**INT, "description": "Shorts for each channel each day, 1 or 2"}},
                   ("title", "at", "repeat")), Tier.WRITE)
    def schedule_task(title: str, at: str, repeat: str, prompt: str = "", date: str = "", by: str = "", kind: str = "prompt", channels=None, per_day: int = 1) -> ToolResult:
        from ...scheduler.plan import clock, days_of, when_words
        try:
            now, once = a.plan.time(), repeat.strip().lower() in ("once", "", "one time", "no", "none")
            if once:
                d = day(date, now)
                if not date and f"{now:%H:%M}" >= clock(at):
                    d = day("tomorrow", now)
            elif not days_of(repeat) and not any(w in repeat.lower() for w in ("dai", "every", "day", "night", "morning", "evening", "roz", "sun")):
                return ToolResult(False, f"\"{repeat}\" is not clear. Use once, daily, weekdays, weekends, or days like 'mon wed'.")
            same = next((t for t in a.plan.tasks if t["title"].lower() == title.strip().lower() and t["state"] != "done"), None)
            if same:
                return ToolResult(False, f"A task with this name is there already (id {same['id']}, {when_words(same)}). Change that one with change_scheduled_task, or use another name.")
            t = a.plan.add(title, at, prompt, days="" if once else repeat, date=d if once else "", by=by, kind=kind, channels=channels or (), per_day=per_day, source="telegram" if FROM.get() == "telegram" else "laptop")
            if t["state"] == "waiting" and getattr(getattr(a, "telegram", None), "free", False):      # "Always allow" for Telegram is on
                a.plan.set_state(t["id"], "on")
        except (ValueError, RuntimeError) as e:
            return ToolResult(False, str(e))
        s = f"Scheduled \"{t['title']}\" (id {t['id']}): {when_words(t)}" + (f", to be finished by {t['by']}" if t["by"] else "") + "."
        if t["state"] == "waiting":
            s += " It came from the phone, so it does NOT run until the owner presses Allow on the Schedule page on the laptop. Tell them that."
        elif not once and f"{now:%H:%M}" >= t["at"]:
            s += " Today's time is over, so the first run is the next one."
        if kind == "shorts":
            miss = [c["name"] for k, c in a.plan.studio.d["channels"].items() if k in (channels or a.plan.studio.daily()) and not any(c["accounts"].values())]
            if miss:
                s += f" No account is connected yet for {' and '.join(miss)}: the videos are made and kept, and posted once accounts are chosen on the Schedule page."
        return ToolResult(True, s)

    @reg.tool("scheduled_tasks", "Show Jan's scheduled tasks: when each runs next, what is running now, how far it is, when it will be ready, how the last run went, and which wait to be allowed.", _obj({}), Tier.SAFE)
    async def scheduled_tasks() -> ToolResult:
        return ToolResult(True, f"{a.plan.text()}\n\nWHAT HAPPENS NEXT\n{await asyncio.to_thread(a.plan.tell, 3)}")

    @reg.tool("change_scheduled_task", "Change, pause, go on with, delete, stop or start now one of Jan's scheduled tasks. It cannot allow a task that waits for the owner's yes.",
              _obj({"task": {**STR, "description": "Its id or a part of its name"}, "do": {"type": "string", "enum": ["change", "pause", "resume", "delete", "run_now", "stop"]}, "title": STR, "prompt": STR, "at": STR, "repeat": STR, "date": STR, "by": STR,
                    "per_day": INT, "channels": {"type": "array", "items": CHANNEL}}, ("task", "do")), Tier.WRITE)
    async def change_scheduled_task(task: str, do: str, title: str = "", prompt: str = "", at: str = "", repeat: str = "", date: str = "", by: str = "", per_day: int = 0, channels=None) -> ToolResult:
        p, t = a.plan, a.plan.get(task)
        if t is None:
            return ToolResult(False, f"There is no task \"{task}\". These are there:\n{p.text()}")
        try:
            if do == "run_now":
                s = p.run_now(t["id"])
                return ToolResult(s.startswith("Started"), s)
            if do == "stop":
                s = p.stop_run(t["id"])
                return ToolResult(s.startswith("Stopped"), s)
            if do == "delete":
                p.set_state(t["id"], "gone")
                return ToolResult(True, f"Deleted \"{t['title']}\".")
            if t["state"] == "waiting" and do == "resume":
                return ToolResult(False, "It waits for the owner's yes. Only the Allow button on the Schedule page on the laptop can give it.")
            if do in ("pause", "resume"):
                p.set_state(t["id"], "off" if do == "pause" else "on")
                return ToolResult(True, f"\"{t['title']}\" is {'paused' if do == 'pause' else 'on again'}.")
            t = p.change(t["id"], title=title, prompt=prompt, at=at, repeat=repeat, date=day(date, p.time()) if date else "", by=by, per_day=per_day, channels=channels)
        except (ValueError, RuntimeError) as e:
            return ToolResult(False, str(e))
        from ...scheduler.plan import when_words
        return ToolResult(True, f"Changed: \"{t['title']}\", {when_words(t)}.")

    @reg.tool("shorts_settings", "Settings of the daily shorts: the wish for stories, the voice, the length, and who builds the videos (Antigravity or Claude Code first, for all videos). Without values it shows them.",
              _obj({"channel": CHANNEL, "wish": {**STR, "description": "What the stories should be like from now on"}, "voice": {"type": "string", "enum": ["fenrir", "sarah", "eric", "puck", "heart", "michael", "adam", "george", "emma"]}, "seconds": {**INT, "description": "A fixed length, only if the owner names one. 0: the script decides, which is normal"},
                    "maker_first": {"type": "string", "enum": ["antigravity", "claude"]}, "only_that_maker": BOOL}), Tier.WRITE)
    def shorts_settings(channel: str = "", wish: str | None = None, voice: str = "", seconds: int | None = None, maker_first: str = "", only_that_maker: bool = False) -> ToolResult:
        from ...studio.makers import NAMES, order
        s = a.plan.studio
        if maker_first:
            a.cfg.set("videos.makers", [maker_first] if only_that_maker else [maker_first, *(m for m in NAMES if m != maker_first)], persist=True)
        if channel:
            s.configure(channel, wish=wish, voice=voice, seconds=seconds)
        rows = ["Videos are built by " + ", then ".join(NAMES[m] for m in order(a.cfg)) + " if that one cannot."] if len(order(a.cfg)) > 1 else [f"Videos are built by {NAMES[order(a.cfg)[0]]} only."]
        for k, c in s.d["channels"].items():
            acc = ", ".join(f"{n}: {x['name']}" for n, x in c["accounts"].items() if x) or "no account connected"
            rows.append(f"{c['name']} ({k}): {str(c['fixed']) + ' seconds' if c['fixed'] else 'as long as the script needs'}, voice {c['voice']}, {acc}" + (f", wish: {c['wish']}" if c.get("wish") else ""))
            if c.get("rules"):
                rows.append("  learned: " + "; ".join(r["do"] + ("" if r["sure"] == "good" else " (not proven yet)") for r in c["rules"]) + (f". Trying next: {c['trying']}" if c.get("trying") else ""))
        for c in a.runner.cloud.view():
            rows.append(f"Free computer {c['name']}: " + (c["busy"] or ("helps with " + ", ".join(c["can"]) if c["can"] else c["why"] or "tested, cannot help") if c["on"] or c["busy"] else "not connected (Schedule page, Connections)"))
        return ToolResult(True, "\n".join(rows))

    @reg.tool("post_reel", "Upload, post or publish a finished reel, short or video that Jan ALREADY made in a shorts task to the connected Instagram or YouTube account now. For 'upload the reel to insta', 'post today's daily shorts on instagram', 'put the last one on youtube too'. It makes nothing new, and never posts one twice.",
              _obj({"film": {**STR, "description": "A part of its title, or 'last' for the newest one"}, "to": {"type": "string", "enum": ["instagram", "youtube", "both"]}, "channel": {**CHANNEL, "description": "town = Daily shorts, explainer = Night shorts, if the owner named the task or show"}}, ("to",)), Tier.EXEC)
    async def post_reel(to: str, film: str = "last", channel: str = "") -> ToolResult:
        s, only, want = a.plan.studio, "" if to == "both" else to, film.strip().lower()
        made = [(k, p) for k, c in s.d["channels"].items() if channel in ("", k) for x in c["stories"] for p in x["parts"] if p.get("state") in ("ready", "posted", "partly")]
        made.sort(key=lambda r: r[1]["id"].split("-", 1)[1])
        hit = made[-1:] if want in ("", "last", "latest", "newest", "the last one", "today") else [r for r in made if want in p_title(r[1])][-1:]
        if not hit:
            return ToolResult(False, "There is no finished reel like that. Finished are: " + ("; ".join(p.get("title_full", "") for _k, p in made[-6:]) or "none yet"))
        key, part = hit[0]
        name, had = part.get("title_full", ""), {n for n, x in (part.get("posts") or {}).items() if x.get("id") and x["state"] != "error"}
        if had >= ({only} if only else {n for n, x in s.d["channels"][key]["accounts"].items() if x}) and had:
            return ToolResult(True, f"\"{name}\" is there already: " + ", ".join(f"{n} {x.get('link') or 'goes out at ' + datetime.fromtimestamp(x['at']).strftime('%H:%M')}" for n, x in part["posts"].items() if only in ("", n)))
        got = await s.publish(part["id"], only=only)
        up = [p for p in got["posts"] if p["state"] in ("sent", "sending", "scheduled") and only in ("", p["service"])]
        rows = [f"{p['service'].title()}: {p.get('link') or 'handed over, it shows up in a few minutes'}" for p in up]
        return ToolResult(bool(up), (f"Posted \"{name}\".\n" if up else f"\"{name}\" was not posted.\n") + "\n".join([*rows, *([got["note"]] if got["note"] else [])]))

    @reg.tool("where_is_film", "The address (full path on this PC) and the YouTube and Instagram links of a finished video, film, reel or song film Jan made, or that it failed or is still being made. For 'where is the video', 'give me the path of the reel', 'did my film work'. To send it to the phone: send_to_telegram with that path.",
              _obj({"film": {**STR, "description": "Words of its title, the song or the channel; empty for the newest"}}, ()), Tier.SAFE)
    async def where_is_film(film: str = "") -> ToolResult:
        from ...studio import where
        return ToolResult(True, await asyncio.to_thread(where.find, a.plan, film))

    @reg.tool("rate_short", "Note what the owner thinks of a short Jan made (\"the pigeon reel was boring\", \"I love the last one\"), so the next ones get better. Also for what should be different from now on.",
              _obj({"film": {**STR, "description": "A part of its title, or 'last'"}, "good": BOOL, "why": {**STR, "description": "What was good or bad, in the owner's words"}, "channel": CHANNEL}, ("film", "good")), Tier.SAFE)
    def rate_short(film: str, good: bool, why: str = "", channel: str = "") -> ToolResult:
        from ...studio.learn import mark
        s = a.plan.studio
        made = [p for k, c in s.d["channels"].items() if not channel or k == channel for x in c["stories"] for p in x["parts"] if p.get("state") in ("ready", "posted", "partly")]
        want = film.strip().lower()
        hit = sorted(made, key=lambda p: p["id"].split("-", 1)[1])[-1:] if want in ("", "last", "the last one", "latest") else [p for p in made if want in p.get("title_full", "").lower()][-1:]
        if not hit:
            return ToolResult(False, "I don't know that video. The newest are: " + ("; ".join(p.get("title_full", "") for p in made[-6:]) or "none yet"))
        return ToolResult(True, f"Noted for \"{mark(s, hit[0]['id'], good, why)}\". The next videos of this channel learn from it.")
