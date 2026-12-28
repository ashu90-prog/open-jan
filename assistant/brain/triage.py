"""Work out what kind of request this is, before spending a model call on it.

Two problems this solves at once.

**Weak models drown in tools.** Jan has 66. Handing all of them to a free model
on every turn costs context and makes it pick badly -- it reaches for
PowerShell when it should click, or writes a patch when it should launch an
agent. Linguflex calls this "minimising the overload on the language model",
and narrowing the list first is the cheapest fix available.

**Different requests want different shapes.** "scroll down" wants no model at
all. "find me a navy co-ord set" wants eyes and a scroll loop. "refactor this
repo" wants a coding agent. "watch my servers overnight" wants a mission.
Deciding that locally -- in microseconds, with no tokens -- lets the prompt say
what is wanted instead of hoping the model infers it.

This is deliberately pattern-based, not a model call. It is a *hint*, never a
constraint: the full tool list is still available, the hint just puts the right
ones in front. Being wrong costs a slightly worse suggestion, not a failure.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import Enum


class Kind(str, Enum):
    INSTANT = "instant"       # exact command, no model
    DESKTOP = "desktop"       # drive the UI
    SCREEN_FIND = "screen_find"   # look at the screen and find something
    RECALL = "recall"         # about the owner, their notes, their systems
    CODE = "code"             # real code work -> an agent
    MISSION = "mission"       # long-running, cannot finish this turn
    SHELL = "shell"           # a command whose output is the point
    WEB = "web"               # browse or fetch something
    CHAT = "chat"             # just talk


@dataclass
class Triage:
    kind: Kind
    confidence: float
    tools: list[str] = field(default_factory=list)
    hint: str = ""

    def describe(self) -> str:
        return f"{self.kind.value} ({self.confidence:.0%})"


# Each entry: (regex, kind, weight)
RULES: list[tuple[re.Pattern[str], Kind, float]] = [
    # -- find something on screen
    (re.compile(r"(?i)\b(find|look for|search for|pick|choose|show me)\b.{0,60}"
                r"\b(on (the )?(screen|page)|in (brave|chrome|edge|the browser)|"
                r"here|this page|listing)\b"), Kind.SCREEN_FIND, 1.0),
    (re.compile(r"(?i)\b(scroll (through|down|until)|keep scrolling|look through)\b"),
     Kind.SCREEN_FIND, 0.9),
    (re.compile(r"(?i)\b(what('s| is) on (my |the )?(screen|page)|what am i looking at|"
                r"describe (the|my) (screen|page)|can you see)\b"), Kind.SCREEN_FIND, 1.0),
    (re.compile(r"(?i)\b(cheapest|best|highest rated|under \d|navy|blue|red|black|"
                r"size [sml]\b).{0,40}\b(one|item|product|dress|set|option)\b"),
     Kind.SCREEN_FIND, 0.6),

    # -- drive the UI
    (re.compile(r"(?i)\b(click|double.?click|right.?click|press|type|scroll|drag|"
                r"minimi[sz]e|maximi[sz]e|close the window|switch to|focus|"
                r"open (a |the )?(new )?(tab|window|app|browser))\b"), Kind.DESKTOP, 0.9),
    (re.compile(r"(?i)\b(open|launch|start|run)\b\s+\b(brave|chrome|edge|firefox|"
                r"notepad|spotify|explorer|settings|calculator|vs ?code|terminal|cmd|"
                r"powershell)\b"), Kind.DESKTOP, 1.0),

    # -- recall
    (re.compile(r"(?i)\b(what (is|was|do you know about)|remind me|when did|"
                r"my (notes|vault|changelog|servers?|phones?|projects?)|"
                r"do you remember|what did i)\b"), Kind.RECALL, 0.9),
    (re.compile(r"(?i)\b(9router|phone server)\b"),
     Kind.RECALL, 0.7),

    # -- code
    (re.compile(r"(?i)\b(refactor|implement|fix the bug|write (a |the )?(test|function|"
                r"script|module)|add a feature|debug|code review|migrate|rewrite)\b"),
     Kind.CODE, 0.9),
    (re.compile(r"(?i)\b(use|launch|with)\s+(claude|codex|opencode)\b"), Kind.CODE, 1.0),

    # -- mission
    (re.compile(r"(?i)\b(keep (an eye|watching)|monitor|every (hour|day|morning)|"
                r"overnight|until it('s| is) done|in the background|take your time|"
                r"and (then )?(tell|let) me when|train (a |the )?model)\b"),
     Kind.MISSION, 1.6),

    # -- shell
    (re.compile(r"(?i)\b(git|npm|pip|uv|adb|winget|docker|curl|ssh)\b"), Kind.SHELL, 0.7),
    (re.compile(r"(?i)\b(install|update|upgrade|uninstall)\b.{0,30}\b(package|global|"
                r"opencode|claude|node|python)\b"), Kind.SHELL, 0.8),

    # -- web
    (re.compile(r"(?i)\b(go to|browse|visit|look up online|google|fetch)\b"), Kind.WEB, 0.7),
]

TOOLS_FOR: dict[Kind, list[str]] = {
    Kind.SCREEN_FIND: ["do_on_screen", "read_controls", "click_name",
                       "list_windows", "focus_window", "see_screen",
                       "find_item_by_scrolling", "find_on_screen", "click_at",
                       "scroll_at"],
    Kind.DESKTOP: ["click_name", "read_controls", "desktop_command", "do_on_screen",
                   "list_windows", "focus_window", "desktop_sequence"],
    Kind.RECALL: ["vault_search", "vault_read", "vault_backlinks", "remember",
                  "mission_status", "job_status"],
    Kind.CODE: ["list_agents", "launch_agent", "job_status", "job_logs",
                "read_file", "find_files", "run_command"],
    Kind.MISSION: ["start_mission", "deep_research", "mission_status", "compute_options",
                   "list_agents", "mission_log"],
    Kind.SHELL: ["run_command", "run_in_terminal", "terminal_result", "system_info", "find_files"],
    Kind.WEB: ["browse", "browse_many", "search_site", "browser_to_screen", "browser_read", "browser_click", "browser_fill",
               "fetch_url", "desktop_command"],
}

HINTS: dict[Kind, str] = {
    Kind.SCREEN_FIND:
        "This needs your EYES and probably several clicks. Prefer ONE call to "
        "do_on_screen(goal=..., app=...) — it looks, clicks, looks again and "
        "keeps going until the task is done, so you do not have to chain tools "
        "or guess coordinates. Only fall back to list_windows / see_screen / "
        "find_item_by_scrolling / click_at if you need to inspect something "
        "without acting. You CAN see and you CAN click; never say otherwise.",
    Kind.DESKTOP:
        "A UI action. If it names a button/tab/menu -> click_name (under a "
        "second, no model). Unsure what is there -> read_controls (~300ms). "
        "One simple keyboard/app step -> desktop_command. Several simple steps "
        "you already know -> desktop_sequence. Anything that needs looking at "
        "the screen to decide what to click -> do_on_screen, which handles the "
        "whole thing itself. Never PowerShell for UI work.",
    Kind.RECALL:
        "This is about the owner or their systems. Search the vault BEFORE "
        "answering, and say plainly if you find nothing rather than guessing.",
    Kind.CODE:
        "This is real code work. Brief a coding agent with launch_agent and give "
        "it a complete, self-contained description, then report the job id.",
    Kind.MISSION:
        "This cannot finish in one turn. Use start_mission with a complete goal; "
        "it runs in the background and reports when done.",
    Kind.SHELL:
        "A command. Use run_command when you need the output, or run_in_terminal "
        "when the owner should watch it happen.",
    Kind.WEB:
        "Browsing. Prefer the browser tools over describing what they could do.",
    Kind.CHAT: "",
}


def triage(text: str) -> Triage:
    from ..desktop import tier1_commands as t1
    if t1.match(text) is not None:
        return Triage(Kind.INSTANT, 1.0, [], "")

    scores: dict[Kind, float] = {}
    for rx, kind, weight in RULES:
        if rx.search(text or ""):
            scores[kind] = scores.get(kind, 0.0) + weight

    if not scores:
        return Triage(Kind.CHAT, 0.5, [], "")

    # Ties go to the more specific kind. A request that is both "about my
    # servers" (recall) and "overnight" (mission) is a mission: the duration
    # decides the shape of the work, the subject only decides its content.
    priority = {Kind.MISSION: 5, Kind.SCREEN_FIND: 4, Kind.CODE: 3,
                Kind.DESKTOP: 2, Kind.SHELL: 1, Kind.WEB: 1, Kind.RECALL: 0}
    kind = max(scores, key=lambda k: (scores[k], priority.get(k, 0)))
    total = sum(scores.values()) or 1.0
    return Triage(kind=kind, confidence=min(scores[kind] / total, 1.0),
                  tools=TOOLS_FOR.get(kind, []), hint=HINTS.get(kind, ""))
