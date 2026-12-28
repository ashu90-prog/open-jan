"""Where a finished film is: its place on the PC and its links. Answered from the studio's own list, without a model."""
from __future__ import annotations

import re
import time
from pathlib import Path

FILM = r"(?:videos?|films?|reels?|shorts?|mp4)"
ASKS = re.compile(rf"(?i)\bwhere(?:'?s| is| are| did| was| can i find)\b.*\b{FILM}\b|\b(?:address|path|location|folder|link)s?\b.*\b{FILM}\b|\b{FILM}\b.*\b(?:address|path|location|folder|link|kaha+n?|kidhar)\b|\b(?:kaha+n?|kidhar)\b.*\b{FILM}\b")
OTHER = re.compile(r"(?i)\byou ?tube video|\bplaying\b|\bwatching\b|\bdownload|\bopen\b|\bplay\b|\bmake\b|\bcreate\b|\bschedul|\bthis (?:video|page|tab)|\bchannel\b|\bsettings?\b|\bhow (?:do|to|can)\b|\bcopy\b|\bmove\b|\bchange\b|\bset\b")
IDLE = {"where", "is", "are", "the", "a", "of", "to", "my", "me", "give", "tell", "send", "address", "path", "location", "folder", "link", "links", "video", "videos", "film", "films", "reel", "reels", "short", "shorts", "mp4", "you", "made", "that", "it", "its", "last",
        "latest", "newest", "finished", "please", "jan", "for", "and", "on", "in", "did", "save", "saved", "put", "was", "just", "s", "whats", "what", "show", "can", "i", "find", "full", "file", "new", "about", "ka", "ki", "hai", "do", "kaha", "kahan", "kidhar", "mera", "wala", "daily", "today", "todays"}


def films(plan) -> list[dict]:
    """Every finished film, the newest last."""
    out = []
    for c in plan.studio.d["channels"].values():
        for story in c["stories"]:
            for p in story["parts"]:
                f = Path(p.get("folder") or ".") / "post" / "short.mp4"
                if p.get("folder") and p.get("state") in ("ready", "posted", "partly") and f.is_file():
                    out.append({"title": p.get("title_full") or story["title"], "channel": c["name"], "file": str(f), "at": f.stat().st_mtime, "song": (story.get("song") or {}).get("name", ""), "posts": p.get("posts") or {}})
    runner = getattr(plan.a, "runner", None)
    for j in list(getattr(runner, "jobs", {}).values()):       # films made in the chat
        if (m := re.search(r"(?m)^VIDEO: *(.+?\.mp4)\s*$", str(getattr(j, "result", "") or ""))) and (f := Path(m[1].strip())).is_file() and not any(Path(x["file"]).parent.parent == f.parent for x in out):
            out.append({"title": f.stem, "channel": "", "file": str(f), "at": f.stat().st_mtime, "song": "", "posts": {}})
    return sorted(out, key=lambda x: x["at"])


def failed(plan) -> dict | None:
    """The film that did not work out last: {title, why, at}."""
    bad = [{"title": t["title"], "channel": i.get("name", ""), "why": i.get("note", ""), "at": i.get("ended") or r.get("ended") or 0} for t in plan.tasks if t["kind"] == "shorts" for r in t["runs"][-3:] for i in r["items"] if i.get("failed") and i.get("note") != "stopped"]
    return max(bad, key=lambda x: x["at"], default=None)


def say(x: dict) -> str:
    rows = [f"\"{x['title']}\"" + (f" ({x['channel']})" if x["channel"] else "") + f", finished {time.strftime('%d %b, %H:%M', time.localtime(x['at']))}:", x["file"]]
    for name, p in x["posts"].items():
        if p.get("link"):
            rows.append(f"{name.title()}: {p['link']}")
        elif p.get("at", 0) > time.time():
            rows.append(f"{name.title()}: goes out {time.strftime('%d %b at %H:%M', time.localtime(p['at']))}")
    return "\n".join(rows)


def find(plan, name: str = "") -> str:
    """The address of the film with these words in its title, or of the newest one."""
    have, want = films(plan), [w for w in re.findall(r"[\w']+", name.lower()) if w not in IDLE]
    fits = lambda x: all(w in f"{x['title']} {x['channel']} {x['song']}".lower() for w in want)      # noqa: E731
    bad, hit = failed(plan), [x for x in have if fits(x)]
    if plan.studio.now and (not want or fits({"title": plan.studio.now.get("title", ""), "channel": plan.studio.d["channels"][plan.studio.now["channel"]]["name"], "song": ""})):
        now = plan.studio.left()
        first = f"\"{plan.studio.now.get('title') or 'The next film'}\" is still being made, {now['percent']} percent. It has no file yet."
        return first + (f"\nThe last finished one: {say(have[-1])}" if have and not want else "")
    if want and bad and fits(bad | {"song": bad["title"]}) and (not hit or bad["at"] > hit[-1]["at"]):
        return f"\"{bad['title']}\" has no film: it did not work. {bad['why']}"
    if want and not hit:
        return f"I have no finished film called \"{' '.join(want)}\"." + (" The newest are:\n" + "\n".join(say(x) for x in have[-3:][::-1]) if have else "")
    if not hit:
        return "There is no finished film yet."
    text = say(hit[-1])
    if not want and bad and bad["at"] > hit[-1]["at"]:
        text = f"\"{bad['title']}\" did not work, so it has no file: {bad['why']}\nThe last finished one: {text}"
    return text


def heard(plan, text: str) -> str | None:
    t = text.strip().rstrip("?.! ")
    if len(t.split()) > 14 or not ASKS.search(t) or OTHER.search(t):
        return None
    want = [w for w in re.findall(r"[\w']+", t.lower()) if w not in IDLE]
    got = find(plan, " ".join(want))
    return None if want and got.startswith("I have no finished film") else got      # perhaps some other video is meant: the model decides
