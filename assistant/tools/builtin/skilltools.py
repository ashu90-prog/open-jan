"""What Jan itself may do with skills. Trusting code is deliberately absent."""
from __future__ import annotations

import asyncio

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
BOOL = {"type": "boolean"}


def _obj(props, required=None):
    return {"type": "object", "properties": props, "required": required or []}


def register_skills(reg: Registry, ctx) -> None:
    book = lambda: ctx.assistant.skills  # noqa: E731

    @reg.tool("use_skill", "Open a skill's full instructions by name and follow them. Use it "
              "when a listed skill fits what was asked.", _obj({"name": STR}, ["name"]))
    def use_skill(name: str) -> ToolResult:
        sk = book().get(name)
        if sk is None:
            near = [s.slug for s in book().near(name, 5)]
            return ToolResult(False, f"no skill called {name!r}."
                              + (f" Close: {', '.join(near)}" if near else ""))
        if not sk.enabled:
            return ToolResult(False, f"{sk.name} is switched off.")
        return ToolResult(True, book().render(sk), {"tools": sk.tools + sk.added_tools})

    @reg.tool("list_skills", "Find skills by topic: what each is for and whether it is on. With no "
              "filter, how many there are of each kind.",
              _obj({"filter": STR}))
    def list_skills(filter: str = "") -> ToolResult:
        every = list(book().refresh().values())
        if not filter.strip():
            kinds: dict[str, int] = {}
            for s in every:
                k = s.public()["category"]
                kinds[k] = kinds.get(k, 0) + 1
            return ToolResult(True, f"{len(every)} skills. Give a topic to see some.\n" + "\n".join(
                f"  {k}: {n}" for k, n in sorted(kinds.items(), key=lambda t: -t[1])))
        f = filter.lower()
        rows = [s for s in every if f in (s.name + " " + s.description + " "
                                          + s.public()["category"]).lower()]
        rows += [s for s in book().near(filter, 15) if s not in rows]
        return ToolResult(True, f"{len(rows)} skill(s)"
                          + (", first 60" if len(rows) > 60 else "") + ":\n" + "\n".join(
            f"  {s.slug}{'' if s.enabled else ' [off]'}"
            f"{' [has code, NOT trusted]' if s.has_code and not s.trusted else ''}"
            f" - {s.description[:130]}" for s in rows[:60]))

    @reg.tool("create_skill", "Write a new skill, so a way of working the owner has just "
              "explained is followed every time from now on. `body` is the instructions in "
              "markdown; `triggers` is comma-separated phrases that should bring it up.",
              _obj({"name": STR, "description": STR, "body": STR, "triggers": STR, "tools": STR},
                   ["name", "description", "body"]), Tier.WRITE)
    def create_skill(name: str, description: str, body: str, triggers: str = "",
                     tools: str = "") -> ToolResult:
        try:
            sk = book().create(name, description, body, triggers, tools)
        except (ValueError, OSError) as e:
            return ToolResult(False, str(e))
        return ToolResult(True, f"skill {sk.slug} is live: {sk.path}")

    @reg.tool("install_skill", "Install skills from a folder, a .zip, or a GitHub address. Any "
              "code they contain stays switched off until the owner trusts it in the Skills tab.",
              _obj({"source": STR}, ["source"]), Tier.DANGEROUS)
    async def install_skill(source: str) -> ToolResult:
        try:
            got = await asyncio.to_thread(book().install, source)
        except Exception as e:
            return ToolResult(False, f"could not install it: {e}")
        code = [s.name for s in got if s.has_code]
        return ToolResult(True, f"installed {', '.join(s.slug for s in got)}."
                          + (f" {', '.join(code)} contains code: the owner has to press Trust "
                             f"in the Skills tab before it runs." if code else ""))

    @reg.tool("toggle_skill", "Switch a skill on or off.",
              _obj({"name": STR, "on": BOOL}, ["name", "on"]), Tier.WRITE)
    def toggle_skill(name: str, on: bool) -> ToolResult:
        msg = book().set_enabled(name, on)
        return ToolResult(not msg.startswith("no skill"), msg)

    @reg.tool("remove_skill", "Remove a skill. It is moved aside, not destroyed.",
              _obj({"name": STR}, ["name"]), Tier.DANGEROUS)
    def remove_skill(name: str) -> ToolResult:
        msg = book().remove(name)
        return ToolResult(msg.startswith("removed"), msg)
