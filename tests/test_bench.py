"""The workbench: sealed Python, page tester, exact edits, safe moving. In a throw-away folder.

    python tests/test_bench.py
"""
import asyncio, sys, tempfile, time, zipfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from test_deep import BAD, check, make                                   # noqa: E402


async def main():
    tmp = Path(tempfile.mkdtemp(prefix="bench-")).resolve()
    a = make(tmp)
    a.cfg.set("permissions.allow_roots", [str(tmp / "pc")])
    pc = tmp / "pc"; pc.mkdir()
    t0 = time.time()

    async def b(code, **k):
        return await a.tools.call("workbench", {"code": code, **k})
    print("python")
    r = await b("x = 41\nx + 1"); check("a value comes back", r.ok and "42" in r.content, r.content); print(f"     first start {time.time() - t0:.1f} s")
    t = time.time(); r = await b("x"); check("variables stay", "41" in r.content, r.content); print(f"     next call {time.time() - t:.2f} s")
    r = await b("def f(a):\n    return a / 0\nf(3)"); check("an error names the line", not r.ok and "line 2" in r.content and "ZeroDivisionError" in r.content, r.content)
    (pc / "s.csv").write_text("d,v\n2026-01-02,5\n2026-01-03,7\n"); (pc / "secrets.env").write_text("KEY=abc")
    t = time.time(); r = await b(f"import pandas as pd\nd = pd.read_csv(r'{pc}\\s.csv')\nd.v.sum()"); check("a Windows path in the code means its copy", r.ok and "12" in r.content, r.content); print(f"     pandas {time.time() - t:.1f} s")
    r = await b("d.to_excel('out.xlsx', index=False)\nimport docx\nD = docx.Document(); D.add_heading('Hi', 1); D.save('n.docx')\nimport matplotlib.pyplot as plt\nplt.plot([1,2]); plt.savefig('c.png')")
    check("Excel, Word and a chart", r.ok and all(x in r.content for x in ("out.xlsx", "n.docx", "c.png")), r.content)
    h = a.ctx.bench
    check("they are real files", zipfile.is_zipfile(h.home / "out.xlsx") and (h.home / "c.png").read_bytes()[:4] == b"\x89PNG")
    r = await b("open('hello.py','w').write('import sys\\nprint(\"hi\", sys.argv[1])\\nsys.exit(3)')\nr = run('python hello.py Bo')\nprint(r.returncode, r.stdout)"); check("a script runs with arguments and exit code", "3 hi Bo" in r.content, r.content)
    r = await b("open('test_a.py','w').write('import unittest\\nclass T(unittest.TestCase):\\n  def test_x(self): self.assertEqual(1,2)')\nr = run('python -m unittest')\nprint(r.returncode, r.stderr[-300:])"); check("unittest runs", "FAILED (failures=1)" in r.content, r.content)
    r = await b("open('test_a.py','w').write('def test_x(): assert 1 == 1')\nprint(run('python -m pytest -q').stdout[-200:])"); check("pytest runs, changed files are read again", "1 passed" in r.content, r.content)
    r = await b("import pandas as pd\ns = pd.Series(['2026-01-02','17/05/2026','3 Jan 2026'])\nprint(pd.to_datetime(s, errors='coerce').isna().sum(), pd.to_datetime(s, format='mixed', dayfirst=True, errors='coerce').isna().sum())"); check("lost values are said loudly", r.content.count("[WARNING]") == 1 and "17/05/2026" in r.content, r.content)
    r = await b("s = pd.Series(['2026-01-02', '03/04/2026', '5 Jan 2026'])\nprint(list(pd.to_datetime(s, format='mixed', dayfirst=True).dt.strftime('%m-%d')))"); check("day first does not turn 2026-01-02 round", "['01-02', '04-03', '01-05']" in r.content, r.content)
    r = await b("open('l.txt','w').write('one two three')\nNone"); check("a text file tells its words", "3 words" in r.content, r.content)
    r = await b("print('four')"); check("a run that changed nothing says so", "changed no file" in r.content, r.content)
    r = await a.tools.call("workbench", {"_raw": '{"code": "pri'}); check("a broken off call is explained", "did not arrive" in r.content, r.content)
    print("the seal")
    for what, code in {"no web": "import urllib.request\nprint(urllib.request.urlopen('https://example.com', timeout=5).status)", "no web by JavaScript": "import js\nr = js.XMLHttpRequest.new(); r.open('GET', 'https://example.com', False); r.send(); print('status', r.status)",
                       "no PC files": "print(open('C:/Windows/win.ini').read())", "no programs": "import subprocess\nsubprocess.run(['cmd', '/c', 'echo hi'])",
                       "no local servers": "import js\nr = js.XMLHttpRequest.new(); r.open('GET', 'http://127.0.0.1:8790/health', False); r.send(); print('status', r.status)"}.items():
        r = await b(code); check(what, not r.ok and any(x in r.content for x in ('URLError', 'TLS not supported', 'NetworkError', 'JsException', 'No such file', 'only python')), r.content); print('       ', r.content.splitlines()[-1][:110])
    r = await b("import js\nw = js.WebSocket.new('wss://echo.websocket.events')\nprint(w.readyState)"); r = await b("print('open' if w.readyState == 1 else 'shut')" if r.ok else "print('shut')"); check("no web socket", "shut" in r.content, r.content)
    r = await b("print(1)", files=[str(pc / "secrets.env")]); check("a credential file is refused", not r.ok, r.content)
    r = await b("import os\nprint(os.listdir('/work/pc'))", files=[str(pc)]); check("nor does it come along with its folder", "s.csv" in r.content and "'secrets.env'" not in r.content and "private" in r.content, r.content)
    a.ask_approval = None
    await b("open('z.txt','w').write('z')"); r = await a.tools.call("workbench_save", {"names": ["z.txt"], "save_to": str(pc)}); check("saving to the PC still needs a yes", not r.ok and not (pc / "z.txt").exists(), r.content)
    t = time.time(); r = await b("while True: pass", seconds=5); check("an endless loop is stopped", not r.ok and time.time() - t < 25, r.content)
    r = await b("import os\nprint(sorted(os.listdir('.'))[:3], os.path.exists('out.xlsx'))"); check("the files are still there after that", "True" in r.content, r.content)
    print("saving, editing, moving (called directly)")
    ok, txt = h.save(["out.xlsx", "n.docx"], str(pc)); check("saved", ok and (pc / "out.xlsx").exists(), txt)
    ok, txt = h.save(["../../logs/a.db"], str(pc)); check("nothing from outside the workbench", not ok, txt)
    f = pc / "m.py"; f.write_bytes(b"a = 1\r\nb = 1\r\n"); edit = a.tools.get("edit_file").handler
    check("an unclear edit changes nothing", not edit(str(f), [{"old": "1", "new": "2"}]).ok and f.read_bytes() == b"a = 1\r\nb = 1\r\n")
    check("a broken result is refused", not edit(str(f), [{"old": "b = 1", "new": "b = ("}]).ok)
    r = edit(str(f), [{"old": "a = 1\nb", "new": "a = 5\nb"}]); check("an exact edit works and keeps line ends", r.ok and f.read_bytes() == b"a = 5\r\nb = 1\r\n", r.content)
    mv = a.tools.get("move_many").handler
    for n in "xyz": (pc / f"{n}.txt").write_text(n)
    check("a clash moves nothing", not mv(str(pc), [["x.txt", "t/x.txt"], ["y.txt", "z.txt"]]).ok and (pc / "x.txt").exists())
    check("nothing leaves the folder", not mv(str(pc), [["x.txt", "../x.txt"]]).ok)
    r = mv(str(pc), [["x.txt", "t/x.txt"], ["y.txt", "t/u/y.txt"]]); check("moved", r.ok and (pc / "t/u/y.txt").exists(), r.content)
    r = a.tools.get("move_back").handler(r.content.split('"')[1]); check("and back", r.ok and (pc / "y.txt").exists(), r.content)
    print("pages")
    page = "<body><input id=a><button id=go onclick=\"o.textContent=a.value*2;localStorage.x=a.value\">go</button><p id=o></p><script>a.value=localStorage.x||''</script>"
    await a.tools.call("workbench_put", {"name": "p.html", "content": page})
    r = await a.tools.call("try_page", {"page": "p.html", "steps": ["fill #a 21", "click #go", "text #o", "reload", "value #a", "js 1+1"]}); check("a page is used", r.ok and "'42'" in r.content and "'21'" in r.content and "-> 2" in r.content, r.content)
    await a.tools.call("workbench_put", {"name": "q.html", "content": "<body><script>nope()</script><img src='https://example.com/a.png'>"})
    r = await a.tools.call("try_page", {"page": "q.html"}); check("errors and web links are told", not r.ok and "nope" in r.content and "could not load" in r.content, r.content)
    from assistant.brain.toolselect import select
    miss = [q for q in ("join these two csv files and find who paid", "build me a small quiz web page", "how many primes are there below a million", "make an excel sheet from these invoices") if "workbench" not in select(a.tool_index, a.tools._tools, q)]
    check("it is offered for work like that", not miss, miss)
    await a.ctx.browser.close()
    print("\nALL GOOD" if not BAD else f"\n{len(BAD)} FAILED: {BAD}")
asyncio.run(main()); sys.exit(bool(BAD))
