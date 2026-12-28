"""Colab end to end with Google's real server; only the browser page is played by this test."""
import asyncio, base64, json, os, sys, tempfile, types
from pathlib import Path
sys.path.insert(0, ".")
from assistant.desktop import colab as C
from assistant.tools.builtin.colabpack import register_colab
bad = 0
def ok(name, cond, extra=""):
    global bad
    bad += not cond; print(("ok   " if cond else "FAIL ") + name, extra if not cond else "")
tmp = Path(tempfile.mkdtemp(prefix="colab-")); (tmp / "logs").mkdir()
ok("names found by meaning", C.fill({"properties": {"cellIndex": {}, "language": {}, "code": {}}, "required": ["cellIndex", "code"]}, code="x", index=3, language="python") == {"code": "x", "cellIndex": 3, "language": "python"})
ok("other names too", C.fill({"properties": {"source": {}, "cell_id": {}}}, code="x", cell="a") == {"source": "x", "cell_id": "a"})
from assistant.brain.duo import role_for
for q in ("run this python code on colab", "connect to google colab", "train a small image classifier on colab with a gpu", "colab par ye code chala do", "can you install torch in colab and print the version"): ok("goes to the tools: " + q, role_for(q) == "do", role_for(q))
for q in ("what is colab", "how do i use colab"): ok("stays a question: " + q, role_for(q) != "do", role_for(q))
if not C.program(): print("the Colab server is not installed here: the rest is skipped"); sys.exit(bool(bad))
# The "browser": writes the address it was asked to open to a file. This is how the test takes the place of Colab's page.
note = tmp / "url.txt"; start = tmp / "start.py"
start.write_text(f"import webbrowser, pathlib\ndef keep(url, *a, **k):\n    pathlib.Path({str(note)!r}).write_text(url)\n    return True\nwebbrowser.open = webbrowser.open_new = webbrowser.open_new_tab = keep\nfrom colab_mcp import main\nmain()\n")
own = Path(os.environ["APPDATA"]) / "uv" / "tools" / "colab-mcp" / "Scripts" / "python.exe"
if not own.is_file(): print("Colab's own Python was not found: the rest is skipped"); sys.exit(bool(bad))
C.Colab.command = [str(own), str(start)]
PNG = base64.b64encode(b"\x89PNG" + bytes(300)).decode(); cells = []
TOOLS = [{"name": "add_code_cell", "description": "", "inputSchema": {"type": "object", "properties": {"cellIndex": {"type": "integer"}, "language": {"type": "string"}, "code": {"type": "string"}}, "required": ["cellIndex", "code"]}},
         {"name": "run_code_cell", "description": "", "inputSchema": {"type": "object", "properties": {"cellId": {"type": "string"}}, "required": ["cellId"]}}, {"name": "get_cells", "description": "", "inputSchema": {"type": "object", "properties": {}}}]
async def page():
    import re, websockets
    while not note.exists(): await asyncio.sleep(.05)
    await asyncio.sleep(.2); url = note.read_text(); ok("Colab's own address is opened", url.startswith("https://colab.research.google.com/"), url[:60])
    key, port = re.search(r"mcpProxyToken=([^&]+)&mcpProxyPort=(\d+)", url).groups()
    for origin, k in (("https://evil.example", key), ("https://colab.research.google.com", "wrong")):
        try:
            async with websockets.connect(f"ws://localhost:{port}/?access_token={k}", origin=origin, subprotocols=["mcp"]): ok("a stranger is let in", False)
        except websockets.exceptions.InvalidStatus: ok(f"refused: {origin if k == key else 'a wrong key'}", True)
    async with websockets.connect(f"ws://localhost:{port}/?access_token={key}", origin="https://colab.research.google.com", subprotocols=["mcp"], max_size=None) as ws:
        async for raw in ws:
            m = json.loads(raw); text = lambda s: {"content": [{"type": "text", "text": s}]}
            if "id" not in m: continue
            if m["method"] == "initialize": r = {"protocolVersion": m["params"]["protocolVersion"], "capabilities": {"tools": {}}, "serverInfo": {"name": "colab", "version": "1"}}
            elif m["method"] == "tools/list": r = {"tools": TOOLS}
            elif m["method"] == "tools/call":
                a, n = m["params"].get("arguments") or {}, m["params"]["name"]
                if n == "add_code_cell": cells.append(a["code"]); r = text(json.dumps({"newCellId": f"cell-{len(cells)}", "at": a["cellIndex"]}))
                elif n == "get_cells": r = text(json.dumps({"cells": [{"id": f"cell-{i + 1}", "source": c} for i, c in enumerate(cells)]}))
                else:
                    c = cells[int(a["cellId"].split("-")[1]) - 1]
                    if "slow" in c: await asyncio.sleep(3)
                    r = text(json.dumps({"outputs": [{"text": "42\n" if "42" in c else "x" * 200000}, *([{"data": {"image/png": PNG}}] if "plot" in c else [])]}))
            else: r = {}
            await ws.send(json.dumps({"jsonrpc": "2.0", "id": m["id"], "result": r}))
class Reg:
    t = {}
    def tool(s, n, *a): return lambda f: s.t.setdefault(n, f)
async def main():
    told = []
    async def tell(t, about): told.append(t)
    ctx = types.SimpleNamespace(cfg={"paths.logs": str(tmp / "logs")}, assistant=types.SimpleNamespace(duo=types.SimpleNamespace(_tell=tell))); r = Reg(); register_colab(r, ctx)
    p = asyncio.create_task(page()); job = asyncio.create_task(r.t["colab_connect"]()); await asyncio.wait({p, job}, timeout=30, return_when=asyncio.FIRST_COMPLETED)
    if p.done(): print("the page ended:", repr(p.exception()))
    out = job.result() if job.done() else types.SimpleNamespace(ok=False); ok("connected through Google's server", out.ok and "run_code_cell (cellId)" in str(out), out)
    if out.ok:
        out = await r.t["colab_run"]("print(42)"); ok("code runs and its output comes back", out.ok and "42" in str(out), out)
        out = await r.t["colab_run"]("plot 42"); await ctx.assistant._colab_show; ok("a chart is shown in the chat", out.ok and "Drawn in Colab" in told[0] and PNG not in str(out), str(out)[:200])
        ok("long output is cut", len(str(await r.t["colab_run"]("big"))) < 9000)
        c = next(x.cell_contents for x in r.t["colab_close"].__closure__ if callable(x.cell_contents))()
        try: await c.run("slow 42", 1); ok("a slow cell is reported", False)
        except C.ColabError as e: ok("a slow cell is reported", "may still be running" in str(e))
        ok("and the connection survives it", (await r.t["colab_run"]("print(42) again")).ok)
        out = await r.t["colab_use"]("get_cells"); ok("the notebook can be read", out.ok and "slow 42" in str(out)); ok("an unknown tool is named", not (await r.t["colab_use"]("fly")).ok); ok("bad arguments are explained", "must be JSON" in str(await r.t["colab_use"]("run_code_cell", "{oops")))
        ok("closed", "closed" in str(r.t["colab_close"]())); [await asyncio.sleep(.5) for _ in range(24) if c.alive]; ok("nothing is left running", not c.alive)
        import re, socket
        with socket.socket() as k: k.settimeout(1); ok("its port is closed", k.connect_ex(("127.0.0.1", int(re.search(r"Port=(\d+)", note.read_text())[1]))) != 0)
    p.cancel(); await asyncio.gather(p, return_exceptions=True); await asyncio.sleep(.2)
asyncio.run(main()); print("all checks passed" if not bad else f"{bad} FAILED"); sys.exit(bool(bad))
