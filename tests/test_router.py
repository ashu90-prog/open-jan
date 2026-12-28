"""The model chain: order, switching, hedging, and not repeating itself."""
import asyncio, sys, time
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from assistant.brain.providers import Capability, Chunk, Message, Provider, ProviderError, ToolCall
from assistant.brain.router import Route, Router
bad = []
def check(n, ok, why=""):
    print(("  ok   " if ok else "  FAIL ") + n, "" if ok else why)
    if not ok: bad.append(n)

class Fake(Provider):
    capabilities = {Capability.TOOLS, Capability.STREAMING}
    def __init__(self, id, plan): self.id, self.model, self.plan, self.calls, self.closed = id, "m", plan, 0, False; self.base_url = ""
    configured = True
    async def stream(self, messages, tools=None, **kw):
        self.calls += 1
        try:
            for step in self.plan:
                if isinstance(step, float): await asyncio.sleep(step)
                elif isinstance(step, Exception): raise step
                elif isinstance(step, dict): yield Chunk(tool_call=ToolCall("1", step["name"], {}))
                elif step is None: yield Chunk(usage={"n": 1})
                else: yield Chunk(text=step)
        finally: self.closed = True

async def run(*fakes, hedge=1.0, msgs=None, last=""):
    r = Router(Route("a", "m"), [], hedge_s=hedge); r.last_used = last
    r.available = lambda: [f for f in fakes if r.failures.get(f"{f.id}:m", 0) < time.time()]
    out, t = [], time.time()
    try:
        async for c in r.stream(msgs or [Message("user", "x")], [{"function": {"name": "t"}}]): out.append(c)
        err = ""
    except ProviderError as e: err = str(e)
    return "".join(c.text for c in out), [c.tool_call.name for c in out if c.tool_call], err, time.time() - t, r

async def main():
    a, b = Fake("a", ["hi ", "there"]), Fake("b", ["no"])
    t, _, e, _, r = await run(a, b); check("the first one answers and the next is not asked", t == "hi there" and not b.calls and r.last_used == "a:m", (t, e))
    a, b = Fake("a", [ProviderError("limit", status=429)]), Fake("b", ["ok"])
    t, _, e, s, r = await run(a, b); check("a limit moves on at once", t == "ok" and s < .5 and r.failures["a:m"] > time.time() + 30, (t, e, s))
    a = Fake("a", [ProviderError("limit", status=429, wait=500)])
    *_, r = await run(a, Fake("b", ["ok"])); check("the server's own waiting time is kept", 490 < r.failures["a:m"] - time.time() < 510)
    a, b = Fake("a", [5.0, "late"]), Fake("b", [0.1, "fast"])
    t, _, e, s, r = await run(a, b); check("a slow start is overtaken", t == "fast" and s < 2 and a.closed and r.last_used == "b:m", (t, e, s, a.closed))
    a, b = Fake("a", [1.3, "mine"]), Fake("b", [3.0, "other"])
    t, _, e, s, r = await run(a, b); check("the slow one still wins if it speaks first", t == "mine" and s < 2 and b.closed, (t, s))
    a, b = Fake("a", [None]), Fake("b", [{"name": "tool"}])
    t, c, e, s, r = await run(a, b); check("an empty answer moves on, and tool calls pass", c == ["tool"], (c, e))
    class Cut(Fake):                       # breaks off once, then goes on
        async def stream(self, messages, tools=None, **kw):
            self.calls += 1; self.got = messages
            for x in self.plan[min(self.calls, len(self.plan)) - 1]:
                if isinstance(x, Exception): raise x
                yield Chunk(tool_call=ToolCall("1", x["name"], {})) if isinstance(x, dict) else Chunk(text=x)
    a, b = Cut("a", [["The shop opens ", "at nine ", ProviderError("cut")], ["opens at nine and closes at five."]]), Fake("b", ["whole"])
    t, _, e, s, r = await run(a, b); check("a cut answer goes on from the last word, nothing twice", t == "The shop opens at nine and closes at five." and not e and not b.calls and a.got[-2].content == "The shop opens at nine ", (t, e))
    a = Cut("a", [["Let me look. ", ProviderError("cut")], [{"name": "tool"}]])
    t, c, e, s, r = await run(a); check("cut before a tool: the tool is still used, once", (t, c, e) == ("Let me look. ", ["tool"], ""), (t, c, e))
    a, b = Cut("a", [["Half ", ProviderError("cut")], [ProviderError("gone")]]), Fake("b", ["the rest of it"])
    t, _, e, s, r = await run(a, b); check("if it stays away another helper finishes", t == "Half the rest of it", (t, e))
    a = Cut("a", [["Half ", ProviderError("cut")], [ProviderError("gone")]])
    t, _, e, s, r = await run(a); check("nobody left: it says so", t.startswith("Half ") and "dropped" in t, t)
    a, b = Fake("a", [ProviderError("bad", retryable=False, status=401)]), Fake("b", [ProviderError("also")])
    t, _, e, s, r = await run(a, b); check("all failing says why", "bad" in e and "also" in e and r.failures["a:m"] > time.time() + 600, e)
    a, b = Fake("a", ["A"]), Fake("b", ["B"])
    t, *_ = await run(a, b, msgs=[Message("user", "x"), Message("tool", "r")], last="b:m"); check("a job stays with the model that began it", t == "B", t)
    a, b = Fake("a", ["tiny"]), Fake("b", ["ok"]); a.max_chars = 1000
    t, *_ = await run(a, b, msgs=[Message("user", "x" * 5000)]); check("a provider that only takes short prompts is skipped", t == "ok" and not a.calls, t)
    from assistant.brain.providers.gemini import _limit_wait as lw
    check("limit times are read", (lw(429, '"retryDelay": "7s"'), lw(429, 'PerDay "retryDelay": "7s"'), lw(503, "")) == (7.0, 3600.0, 0.0))
    from assistant.brain.providers.openai_compat import _arguments as args
    check("small slips in a call are forgiven", (args('{"a": "x\ny"}'), args(r'{"a": "C:\Docs \\d \n"}'), args('{"a": 1}\n}'), args('')) == ({"a": "x\ny"}, {"a": "C:\\Docs \\d \n"}, {"a": 1}, {}), args(r'{"a": "C:\Docs \\d \n"}'))
    check("a broken off call is not guessed", "_raw" in args('{"code": "print(1'))
    full = lambda: ProviderError("[429]: You exceeded your current quota", status=429, wait=4)
    a, b = Fake("a", [full()]), Fake("b", ["ok"])
    t, _, e, s, r = await run(a, b); left = r.failures["a:m"] - time.time(); r._failed(a, full(), []); again = r.failures["a:m"] - time.time()
    check("a used-up day rests longer than the server's few seconds, and longer each time", 100 < left < 130 and again > 300, (left, again))
    a = Fake("a", [9.0, "x"]); 
    task = asyncio.ensure_future(run(a)); await asyncio.sleep(.2); task.cancel()
    try: await task
    except asyncio.CancelledError: pass
    check("stopping closes the connection", a.closed)
asyncio.run(main()); print("all checks passed" if not bad else f"{len(bad)} FAILED"); sys.exit(bool(bad))
