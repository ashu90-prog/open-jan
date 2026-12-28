"""Automation: sequences, watchers, conditions and repeated work."""

from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.jsonstate import load as _load, update as _update

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}
OBJ = {"type": "object"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_auto(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    A = ctx.assistant

    def S(n: str) -> Path:
        d = Path(str(cfg.get("paths.logs"))).parent / "state"
        d.mkdir(parents=True, exist_ok=True)
        return d / n

    @reg.tool("run_tools",
              "Run several of Jan's own tools in order and report each result. For a "
              "routine you repeat -- check disk, check memory, check the site.",
              _obj({"steps": {"type": "array", "items": OBJ},
                    "stop_on_failure": BOOL}, ["steps"]), Tier.SAFE)
    async def run_tools(steps: list, stop_on_failure: bool = False) -> ToolResult:
        if not steps:
            return ToolResult(False, "give a list of steps like "
                                     "[{\"tool\": \"disk_space\"}].")
        body, failed = [], 0
        for i, step in enumerate(steps[:20], 1):
            if not isinstance(step, dict):
                body.append(f"  {i}. (not an object -- skipped)")
                continue
            name = str(step.get("tool") or step.get("name") or "")
            args = step.get("args") or {k: v for k, v in step.items()
                                        if k not in ("tool", "name", "args")}
            if not name:
                body.append(f"  {i}. (no tool named -- skipped)")
                continue
            t0 = time.time()
            try:
                r = await asyncio.wait_for(A.tools.call(name, args), timeout=120)
                ok, text = r.ok, str(r.content)
            except Exception as e:
                ok, text = False, f"{type(e).__name__}: {e}"
            if not ok:
                failed += 1
            body.append(f"  {i}. {name} [{'ok' if ok else 'FAILED'}] "
                        f"{time.time() - t0:.1f}s")
            body.append("      " + text[:220].replace("\n", "\n      "))
            if not ok and stop_on_failure:
                body.append(f"  stopped: {name} failed and stop_on_failure is set.")
                break
        return ToolResult(failed == 0, f"{len(steps)} step(s), {failed} failed:\n"
                          + "\n".join(body))

    @reg.tool("save_recipe",
              "Save a sequence of tool steps under a name, to run again later.",
              _obj({"name": STR, "steps": {"type": "array", "items": OBJ},
                    "about": STR}, ["name", "steps"]), Tier.WRITE)
    def save_recipe(name: str, steps: list, about: str = "") -> ToolResult:
        clean = [s for s in steps if isinstance(s, dict) and
                 (s.get("tool") or s.get("name"))]
        if not clean:
            return ToolResult(False, "no usable steps -- each needs a 'tool' key.")
        _update(S("recipes.json"), lambda cur: {**(cur or {}), name.strip(): {
            "steps": clean, "about": about,
            "saved": datetime.now().isoformat(timespec="minutes")}}, {})
        return ToolResult(True, f"saved {name!r} with {len(clean)} step(s). "
                                f"run_recipe runs it.")

    @reg.tool("run_recipe", "Run a saved sequence of steps by name.",
              _obj({"name": STR}, ["name"]), Tier.SAFE)
    async def run_recipe(name: str) -> ToolResult:
        rows = _load(S("recipes.json"), {}) or {}
        rec = rows.get(name.strip())
        if rec is None:
            near = [k for k in rows if name.strip().lower() in k.lower()]
            return ToolResult(False, f"no recipe called {name!r}."
                              + (f" Have: {', '.join(near or rows)}" if rows else ""))
        return await run_tools(rec["steps"])

    @reg.tool("list_recipes", "Saved sequences of steps.", _obj({}), Tier.SAFE)
    def list_recipes() -> ToolResult:
        rows = _load(S("recipes.json"), {}) or {}
        if not rows:
            return ToolResult(True, "no recipes saved.")
        body = [f"{len(rows)} recipe(s):"]
        for k, v in sorted(rows.items()):
            body.append(f"  {k:<22} {len(v.get('steps', []))} step(s)  "
                        f"{str(v.get('about', ''))[:50]}")
            body.append("      " + " -> ".join(
                str(s.get("tool") or s.get("name")) for s in v.get("steps", [])[:6]))
        return ToolResult(True, "\n".join(body))

    @reg.tool("delete_recipe", "Remove a saved sequence.",
              _obj({"name": STR}, ["name"]), Tier.WRITE)
    def delete_recipe(name: str) -> ToolResult:
        rows = _load(S("recipes.json"), {}) or {}
        if name.strip() not in rows:
            return ToolResult(False, f"no recipe called {name!r}.")
        _update(S("recipes.json"),
                lambda cur: {k: v for k, v in (cur or {}).items()
                             if k != name.strip()}, {})
        return ToolResult(True, f"removed {name!r}.")

    @reg.tool("retry_until",
              "Run a tool over and over until it succeeds, or until a time limit. For "
              "something that will come right on its own -- a service starting, a file "
              "arriving.",
              _obj({"tool": STR, "args": OBJ, "timeout": NUM, "every": NUM},
                   ["tool"]), Tier.SAFE)
    async def retry_until(tool: str, args: dict | None = None,
                          timeout: float = 60.0, every: float = 3.0) -> ToolResult:
        deadline = time.time() + max(5.0, min(float(timeout), 600.0))
        gap = max(0.5, min(float(every), 60.0))
        tries = 0
        last = ""
        while time.time() < deadline:
            tries += 1
            try:
                r = await asyncio.wait_for(A.tools.call(tool, args or {}),
                                           timeout=90)
                last = str(r.content)
                if r.ok:
                    return ToolResult(True, f"{tool} succeeded on try {tries} "
                                            f"after {tries * gap:.0f}s:\n"
                                      + "  " + last[:400].replace("\n", "\n  "))
            except Exception as e:
                last = f"{type(e).__name__}: {e}"
            await asyncio.sleep(gap)
        return ToolResult(False, f"{tool} did not succeed in {tries} tries over "
                                 f"{timeout:.0f}s. Last answer:\n  "
                          + last[:300].replace("\n", "\n  "))

    @reg.tool("when_changes",
              "Watch something and act when it changes -- a file, a window, or text on "
              "screen. Reports rather than guessing what to do next.",
              _obj({"watch": STR, "target": STR, "timeout": NUM},
                   ["watch", "target"]), Tier.SAFE)
    async def when_changes(watch: str, target: str,
                           timeout: float = 120.0) -> ToolResult:
        kind = watch.strip().lower()
        deadline = time.time() + max(5.0, min(float(timeout), 900.0))
        if kind == "file":
            p = Path(target)
            before = (p.stat().st_mtime, p.stat().st_size) if p.exists() else None
            while time.time() < deadline:
                await asyncio.sleep(1.0)
                now = (p.stat().st_mtime, p.stat().st_size) if p.exists() else None
                if now != before:
                    what = ("appeared" if before is None else
                            "was deleted" if now is None else "changed")
                    return ToolResult(True, f"{p.name} {what}"
                                      + (f" ({now[1]:,} bytes)" if now else ""))
            return ToolResult(False, f"{p.name} did not change within "
                                     f"{timeout:.0f}s.")
        if kind == "window":
            from ...desktop import monitors as mon
            before = {w.title for w in mon.windows()}
            while time.time() < deadline:
                await asyncio.sleep(1.0)
                now = {w.title for w in mon.windows()}
                opened = [t for t in now - before if target.lower() in t.lower()]
                closed = [t for t in before - now if target.lower() in t.lower()]
                if opened:
                    return ToolResult(True, f"a window opened: {opened[0][:70]}")
                if closed:
                    return ToolResult(True, f"a window closed: {closed[0][:70]}")
            return ToolResult(False, f"no window matching {target!r} opened or "
                                     f"closed within {timeout:.0f}s.")
        if kind in ("screen", "text"):
            return await A.tools.call("wait_for_screen",
                                      {"text": target, "timeout": timeout})
        return ToolResult(False, "watch has to be one of: file, window, screen.")

    @reg.tool("batch_over_files",
              "Run the same tool over every file matching a pattern, and report what "
              "happened to each.",
              _obj({"folder": STR, "pattern": STR, "tool": STR, "arg_name": STR,
                    "extra": OBJ, "limit": INT},
                   ["folder", "pattern", "tool"]), Tier.SAFE)
    async def batch_over_files(folder: str, pattern: str, tool: str,
                               arg_name: str = "path", extra: dict | None = None,
                               limit: int = 25) -> ToolResult:
        root = Path(folder)
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        files = sorted(p for p in root.glob(pattern) if p.is_file())
        if not files:
            return ToolResult(False, f"nothing matches {pattern!r} in {root}.")
        n = max(1, min(int(limit), 100))
        body, failed = [], 0
        for p in files[:n]:
            args = {arg_name: str(p), **(extra or {})}
            try:
                r = await asyncio.wait_for(A.tools.call(tool, args), timeout=120)
                ok, text = r.ok, str(r.content)
            except Exception as e:
                ok, text = False, f"{type(e).__name__}: {e}"
            if not ok:
                failed += 1
            body.append(f"  {p.name[:40]:<42} [{'ok' if ok else 'FAILED'}] "
                        + text[:90].replace("\n", " "))
        head = (f"{tool} over {min(len(files), n)} of {len(files)} file(s), "
                f"{failed} failed:")
        return ToolResult(failed == 0, head + "\n" + "\n".join(body))

    @reg.tool("if_then",
              "Run one tool only when a check passes -- 'if the disk is over 90% full, "
              "list the biggest folders'.",
              _obj({"check": STR, "check_args": OBJ, "then": STR,
                    "then_args": OBJ, "expect_text": STR},
                   ["check", "then"]), Tier.SAFE)
    async def if_then(check: str, then: str, check_args: dict | None = None,
                      then_args: dict | None = None,
                      expect_text: str = "") -> ToolResult:
        try:
            r = await asyncio.wait_for(A.tools.call(check, check_args or {}),
                                       timeout=120)
        except Exception as e:
            return ToolResult(False, f"the check ({check}) could not run: {e}")
        text = str(r.content)
        passed = r.ok if not expect_text else (expect_text.lower() in text.lower())
        head = (f"check {check}: {'passed' if passed else 'did not pass'}"
                + (f" (looked for {expect_text!r})" if expect_text else ""))
        if not passed:
            return ToolResult(True, head + f"\n  {then} was not run.\n  "
                              + text[:260].replace("\n", "\n  "))
        try:
            r2 = await asyncio.wait_for(A.tools.call(then, then_args or {}),
                                        timeout=180)
        except Exception as e:
            return ToolResult(False, head + f"\n  {then} failed to run: {e}")
        return ToolResult(r2.ok, head + f"\n  ran {then}:\n  "
                          + str(r2.content)[:900].replace("\n", "\n  "))

    @reg.tool("log_event",
              "Write a line into Jan's own record, so something that happened outside "
              "Jan is still part of the history.",
              _obj({"text": STR, "tag": STR}, ["text"]), Tier.SAFE)
    def log_event(text: str, tag: str = "note") -> ToolResult:
        _update(S("manual_log.json"), lambda cur: (cur or []) + [
            {"text": text, "tag": tag,
             "at": datetime.now().isoformat(timespec="seconds")}], [])
        rows = _load(S("manual_log.json"), []) or []
        return ToolResult(True, f"logged under {tag!r}. "
                                f"({len(rows)} entries in all)")

    @reg.tool("read_log",
              "Read back the lines written with log_event, newest last.",
              _obj({"tag": STR, "limit": INT}), Tier.SAFE)
    def read_log(tag: str = "", limit: int = 30) -> ToolResult:
        rows = _load(S("manual_log.json"), []) or []
        if tag:
            rows = [r for r in rows if r.get("tag") == tag]
        if not rows:
            return ToolResult(True, "nothing logged." if not tag
                              else f"nothing logged under {tag!r}.")
        n = max(1, min(int(limit), 200))
        body = [f"{len(rows)} entry(s):"]
        for r in rows[-n:]:
            body.append(f"  {str(r.get('at', ''))[5:16]}  [{r.get('tag')}]  "
                        f"{r.get('text', '')[:100]}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("time_tool",
              "Time how long one of Jan's tools takes, run several times -- for finding "
              "what is actually slow rather than guessing.",
              _obj({"tool": STR, "args": OBJ, "runs": INT}, ["tool"]), Tier.SAFE)
    async def time_tool(tool: str, args: dict | None = None,
                        runs: int = 3) -> ToolResult:
        n = max(1, min(int(runs), 10))
        times, oks = [], 0
        for _ in range(n):
            t0 = time.time()
            try:
                r = await asyncio.wait_for(A.tools.call(tool, args or {}),
                                           timeout=180)
                oks += 1 if r.ok else 0
            except Exception:
                pass
            times.append(time.time() - t0)
        import statistics
        return ToolResult(True,
                          f"{tool} over {n} run(s), {oks} succeeded:\n"
                          f"  median {statistics.median(times):.2f}s\n"
                          f"  fastest {min(times):.2f}s, slowest {max(times):.2f}s"
                          + (f"\n  (the first run is often slower -- "
                             f"imports and caches)" if n > 1 and
                             times[0] > statistics.median(times) * 1.5 else ""))
