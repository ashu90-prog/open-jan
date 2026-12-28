"""Seeing and controlling what Jan, and the machine, are holding in memory."""

from __future__ import annotations

import asyncio

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_memory(reg: Registry, ctx) -> None:
    cfg = ctx.cfg

    # ---- 1 -------------------------------------------------------------
    @reg.tool("memory_report",
              "How much memory Jan itself is using, broken down by process. The embedded "
              "browser runs several of its own, so the Python figure alone understates it.",
              _obj({}), Tier.SAFE)
    def memory_report() -> ToolResult:
        from ...kernel.memory_trim import report
        return ToolResult(True, report())

    # ---- 2 -------------------------------------------------------------
    @reg.tool("trim_memory",
              "Hand idle memory back to Windows now. The pages given up are clean ones, so "
              "nothing is lost -- anything still wanted is read back in.",
              _obj({"children": BOOL}), Tier.SAFE)
    async def trim_memory(children: bool = True) -> ToolResult:
        from ...kernel.memory_trim import trim
        res = await asyncio.to_thread(trim, bool(children))
        return ToolResult(True, res.describe())

    # ---- 3 -------------------------------------------------------------
    @reg.tool("memory_hogs",
              "What is using the machine's memory, biggest first -- across everything, not "
              "just Jan. Use it when the computer feels slow.",
              _obj({"top": INT}), Tier.SAFE)
    async def memory_hogs(top: int = 12) -> ToolResult:
        from ...caps.pcwatch import memory_by_program
        return ToolResult(True, await asyncio.to_thread(memory_by_program, max(1, min(int(top), 40))))

    # ---- 4 -------------------------------------------------------------
    @reg.tool("free_models",
              "Unload the speech models from memory. They load again by themselves when "
              "next needed, so this costs a second later and frees a lot now.",
              _obj({}), Tier.SAFE)
    async def free_models() -> ToolResult:
        freed = []
        v = getattr(ctx.assistant, "_voice", None)
        if v is not None:
            had = [n for n, o in (("speech recognition", getattr(v, "_stt", None)),
                                  ("speech synthesis", getattr(v, "_tts", None)),
                                  ("wake word", getattr(v, "_wake", None)),
                                  ("vocabulary", getattr(v, "_lexicon", None)))
                   if o is not None]
            try:
                v._unload()
                freed += had
            except Exception as e:
                return ToolResult(False, f"could not unload: {e}")
        from ...kernel.memory_trim import trim
        res = await asyncio.to_thread(trim)
        if not freed:
            return ToolResult(True, f"no models were loaded. {res.describe()}")
        return ToolResult(True, f"unloaded: {', '.join(freed)}. {res.describe()}")

    # ---- 5 -------------------------------------------------------------
    @reg.tool("memory_settings",
              "Show, or change, how aggressively Jan gives memory back: whether it trims "
              "when idle, how quiet it must be first, and the browser's frugal mode.",
              _obj({"auto_trim": BOOL, "idle_seconds": INT}), Tier.SAFE)
    def memory_settings(auto_trim: bool | None = None,
                        idle_seconds: int = 0) -> ToolResult:
        changed = []
        if auto_trim is not None:
            cfg.set("memory.auto_trim", bool(auto_trim), persist=True)
            changed.append(f"auto_trim -> {bool(auto_trim)}")
        if idle_seconds:
            cfg.set("memory.trim_after_idle_s", int(idle_seconds), persist=True)
            changed.append(f"trim_after_idle_s -> {int(idle_seconds)}")
        body = [
            f"auto_trim:           {cfg.get('memory.auto_trim', True)}",
            f"trim_after_idle_s:   {cfg.get('memory.trim_after_idle_s', 120)}",
            f"trim_every_s:        {cfg.get('memory.trim_every_s', 300)}",
            f"browser low_memory:  {cfg.get('gui.low_memory', True)}",
            f"browser js_heap_mb:  {cfg.get('gui.js_heap_mb', 128)}",
        ]
        if changed:
            body.append("")
            body.append("changed: " + ", ".join(changed))
            body.append("(browser settings apply when Jan next starts)")
        return ToolResult(True, "\n".join(body))

    # ---- 6 -------------------------------------------------------------
    @reg.tool("watch_memory",
              "Watch a program's memory for a while and say whether it is growing -- for "
              "catching a leak rather than guessing at one.",
              _obj({"name": STR, "seconds": INT}, ["name"]), Tier.SAFE)
    async def watch_memory(name: str, seconds: int = 20) -> ToolResult:
        def _sample():
            import psutil
            total = 0.0
            found = 0
            for p in psutil.process_iter(["name", "memory_info"]):
                try:
                    if (p.info["name"] or "").lower().startswith(name.lower()):
                        total += p.info["memory_info"].rss / (1024 * 1024)
                        found += 1
                except Exception:
                    continue
            return total, found

        span = max(4, min(int(seconds), 300))
        samples: list[float] = []
        procs = 0
        steps = max(3, min(span // 2, 15))
        for _ in range(steps):
            try:
                mb, procs = await asyncio.to_thread(_sample)
            except ImportError:
                return ToolResult(False, "psutil is not installed.")
            if procs == 0:
                return ToolResult(False, f"nothing running matches {name!r}.")
            samples.append(mb)
            await asyncio.sleep(span / steps)
        first, last = samples[0], samples[-1]
        drift = last - first
        trend = ("growing" if drift > max(5.0, 0.03 * first) else
                 "shrinking" if drift < -max(5.0, 0.03 * first) else "steady")
        return ToolResult(True,
                          f"{name}: {procs} process(es), {trend} over {span}s\n"
                          f"  start {first:.0f} MB -> now {last:.0f} MB "
                          f"({drift:+.0f} MB)\n"
                          f"  low {min(samples):.0f} MB, high {max(samples):.0f} MB")
