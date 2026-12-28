r"""Regression tests for the parts that are easy to break silently.

Run:  .\.venv\Scripts\python.exe tests\test_smoke.py

Deliberately covers the logic that has no visible failure mode: a scrubber that
stops redacting, a validator that starts accepting off-screen clicks, or an FTS
query builder that silently returns nothing are all invisible until something
bad happens.

Nothing here touches the network, moves the mouse, or writes outside a tmp dir.
"""

from __future__ import annotations

import pathlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from assistant.brain.scrub import scrub
from assistant.desktop import safety, tier1_commands as t1
from assistant.vault_ctx.index import SearchIndex, _fts_query
from assistant.vault_ctx.vault import Vault, slugify

FAILURES: list[str] = []


def check(name: str, cond: bool, detail: str = "") -> None:
    if cond:
        print(f"  ok   {name}")
    else:
        print(f"  FAIL {name} {detail}")
        FAILURES.append(name)


# ---------------------------------------------------------------- scrubbing
def test_scrub() -> None:
    print("scrub")
    out, kinds = scrub("key sk-ant-abcdefghijklmnopqrstuvwx here")
    check("redacts anthropic key", "sk-ant" not in out and "api-key" in kinds)
    out, kinds = scrub("ghp_0123456789abcdefghijklmnopqrstuvwx")
    check("redacts github token", "ghp_" not in out)
    out, kinds = scrub("card 4111 1111 1111 1111")
    check("redacts luhn-valid card", "4111" not in out)
    out, kinds = scrub("order 1234 5678 9012 3456 7")   # not luhn-valid
    check("leaves non-luhn digits alone", "1234" in out)
    out, kinds = scrub("nora runs on the pixel at port 8080")
    check("no false positive on ordinary text", kinds == [], f"got {kinds}")
    out, _ = scrub("OPENROUTER_API_KEY=or-v1-deadbeefdeadbeef")
    check("redacts KEY= assignment", "deadbeef" not in out)


# ------------------------------------------------------------- tier 1 match
def test_tier1() -> None:
    print("tier1 command matching")
    check("scroll down", t1.match("scroll down") == ("scroll_down", {}))
    check("scroll with count", t1.match("scroll down 7") == ("scroll_down", {"n": "7"}))
    check("open target", t1.match("open downloads") == ("open", {"target": "downloads"}))
    check("press combo", t1.match("press ctrl+shift+n")[0] == "press")
    check("type captures rest", t1.match("type hello world")[1]["text"] == "hello world")
    check("complex request declined", t1.match("summarise my changelog and email it") is None)
    check("empty declined", t1.match("") is None)
    check("trailing punctuation tolerated", t1.match("scroll down.") is not None)


# ---------------------------------------------------------------- validation
def test_validate() -> None:
    print("plan validation")
    b = safety.validate([{"action": "click", "x": 10, "y": 10},
                         {"action": "type", "text": "x"}], 12)
    check("accepts a good plan", len(b.steps) == 2)

    for name, plan in [
        ("rejects unknown action", [{"action": "nuke"}]),
        ("rejects off-screen click", [{"action": "click", "x": 10 ** 6, "y": 1}]),
        ("rejects unknown key", [{"action": "press", "combo": "ctrl+zz"}]),
        ("rejects empty plan", []),
        ("rejects click with no target", [{"action": "click"}]),
        ("rejects non-object step", ["click"]),
        ("rejects type without text", [{"action": "type"}]),
    ]:
        try:
            safety.validate(plan, 12)
            check(name, False, "it was accepted")
        except safety.Unsafe:
            check(name, True)

    try:
        safety.validate([{"action": "wait", "ms": 1}] * 50, 12)
        check("enforces the step cap", False)
    except safety.Unsafe:
        check("enforces the step cap", True)

    clamped = safety.validate([{"action": "wait", "ms": 999_999}], 5)
    check("clamps absurd waits", clamped.steps[0].args["ms"] == 10_000)

    code = safety.make_code()
    check("confirm code is 4 digits", len(code) == 4 and code.isdigit())


# ------------------------------------------------------------- dangerous verbs
def test_dangerous() -> None:
    print("dangerous-verb detection")
    b = safety.validate([{"action": "click", "x": 1, "y": 1}], 5)
    check("asks even when policy allows, for delete",
          safety.needs_confirmation(b, "delete the backups", "allow"))
    check("asks for send", safety.needs_confirmation(b, "send the email", "allow"))
    check("does not ask for a benign goal under allow",
          not safety.needs_confirmation(b, "scroll the page", "allow"))
    check("always asks when policy is ask",
          safety.needs_confirmation(b, "scroll the page", "ask"))


# ------------------------------------------------------------------- vault
def test_vault() -> None:
    print("vault")
    with tempfile.TemporaryDirectory() as td:
        v = Vault(Path(td) / "vault")
        p = v.write("Projects", "Test Note", "Body with a [[Link]].",
                    meta={"description": "d", "tags": ["t"]})
        check("note written", p.exists())
        n = v.read("Projects/Test-Note.md")
        check("round-trips frontmatter", n is not None and n.meta.get("description") == "d")
        check("parses wikilinks", n is not None and n.links == ["Link"])
        check("resolves by bare stem", v.read("Test Note") is not None)
        v.write("Projects", "Test Note", "Appended line.", append=True)
        n2 = v.read("Projects/Test-Note.md")
        check("append keeps old body", n2 is not None and "Body with" in n2.body
              and "Appended line." in n2.body)
        m = v.build_map()
        check("map lists the note", "Projects/Test-Note.md" in m)
        check("map is small", len(m) < 4000, f"{len(m)} chars")
        check("backlinks found", "Projects/Test-Note.md" in v.backlinks("Link"))
        # path traversal must not escape the vault
        check("rejects traversal", v._resolve("../../../../Windows/System32/x") is None)
        check("slugify strips separators", "/" not in slugify("a/b c"))


# ------------------------------------------------------------------- index
def test_index() -> None:
    print("search index")
    with tempfile.TemporaryDirectory() as td:
        root = Path(td) / "notes"
        root.mkdir()
        (root / "a.md").write_text("# Nora\nMira is the devops agent on the Pixel phone.",
                                   encoding="utf-8")
        (root / "b.md").write_text("# Router\n9Router failover between Tablet and Pixel.",
                                   encoding="utf-8")
        idx = SearchIndex(Path(td) / "t.db")
        rep = idx.scan([(root, "vault")])
        check("indexes both files", rep["added"] == 2, str(rep))

        hits = idx.search("nora devops")
        check("finds by content", any("a.md" in h.path for h in hits))
        check("snippet is produced", hits and len(hits[0].snippet) > 0)

        hits = idx.search("9router failover")
        check("finds the second note", any("b.md" in h.path for h in hits))

        rep2 = idx.scan([(root, "vault")])
        check("incremental scan skips unchanged", rep2["added"] == 0 and rep2["skipped"] == 2,
              str(rep2))

        (root / "a.md").write_text("# Nora\nNow about something else entirely.",
                                   encoding="utf-8")
        rep3 = idx.scan([(root, "vault")])
        check("detects a modified file", rep3["updated"] == 1, str(rep3))
        # Use a term unique to the OLD content. "Pixel" also appears in b.md,
        # and _fts_query OR-joins terms, so the obvious assertion passes for
        # the wrong reason.
        check("stale content is gone", not idx.search("devops"))
        check("new content is searchable", any("a.md" in h.path
                                               for h in idx.search("entirely")))
        check("no duplicate fts rows after update", idx._con.execute(
            "SELECT COUNT(*) FROM docs_fts WHERE path LIKE '%a.md'").fetchone()[0] == 1)

        (root / "b.md").unlink()
        rep4 = idx.scan([(root, "vault")])
        check("detects a deleted file", rep4["removed"] == 1, str(rep4))

        check("empty query is safe", idx.search("") == [])
        check("punctuation-only query is safe", idx.search("!!! ???") == [])
        check("fts query is quoted", '"nora"' in _fts_query("nora"))
        check("fts strips injection chars", '*' not in _fts_query('nora* OR "'))
        idx.close()


# ------------------------------------------------------------------ registry
def test_registry() -> None:
    print("tool registry permissions")
    import asyncio

    from assistant.kernel.config import Config
    from assistant.tools.registry import Registry, Tier, Tool

    cfg = Config({"permissions": {"read_files": True, "write_files": False,
                                  "run_commands": "ask"}})
    asked: list[str] = []

    async def approver(tool, args):
        asked.append(tool.name)
        return True

    reg = Registry(cfg, None, approver=approver)
    reg.add(Tool("safe_t", "d", {"type": "object", "properties": {}},
                 lambda: "ok", Tier.SAFE))
    reg.add(Tool("write_t", "d", {"type": "object", "properties": {}},
                 lambda: "ok", Tier.WRITE))
    reg.add(Tool("exec_t", "d", {"type": "object", "properties": {}},
                 lambda: "ok", Tier.EXEC))
    reg.add(Tool("danger_t", "d", {"type": "object", "properties": {}},
                 lambda: "ok", Tier.DANGEROUS))

    r = asyncio.run(reg.call("safe_t", {}))
    check("safe runs without asking", r.ok and not asked)

    r = asyncio.run(reg.call("write_t", {}))
    check("write denied when config says false", not r.ok and "switched off" in r.content)

    r = asyncio.run(reg.call("exec_t", {}))
    check("exec asks when config says ask", r.ok and "exec_t" in asked)

    reg.grant_for_session("exec_t")
    asked.clear()
    r = asyncio.run(reg.call("exec_t", {}))
    check("session grant skips the second ask", r.ok and not asked)

    asked.clear()
    asyncio.run(reg.call("danger_t", {}))
    reg.grant_for_session("danger_t")
    asked.clear()
    asyncio.run(reg.call("danger_t", {}))
    check("dangerous tier ignores session grants", asked == ["danger_t"])

    r = asyncio.run(reg.call("nope", {}))
    check("unknown tool reports clearly", not r.ok and "No such tool" in r.content)

    def boom():
        raise ValueError("kaboom")
    reg.add(Tool("boom", "d", {"type": "object", "properties": {}}, boom, Tier.SAFE))
    r = asyncio.run(reg.call("boom", {}))
    check("tool exception is captured, not raised", not r.ok and "kaboom" in r.content)


# -------------------------------------------------------------------- bus
def test_bus() -> None:
    print("event bus")
    from assistant.kernel.bus import EventBus
    from assistant.kernel.events import EventType

    with tempfile.TemporaryDirectory() as td:
        bus = EventBus(Path(td), ring_size=5)
        seen: list[str] = []
        bus.on(lambda e: seen.append(e.type.value))
        for i in range(10):
            bus.emit(EventType.STATUS, text=f"n{i}")
        check("hook saw every event", len(seen) == 10)
        check("ring is bounded", len(bus.history(limit=100)) == 5)
        files = list(Path(td).glob("*.ndjson"))
        check("events persisted to ndjson", len(files) == 1)
        check("every line is valid json", all(
            __import__("json").loads(l) for l in
            files[0].read_text(encoding="utf-8").splitlines() if l.strip()))
        bus.close()


def test_secret_guard() -> None:
    """The password guard used substring matching, so "shopping" matched "pin"
    and typing was blocked on every shopping site. Never again."""
    print("secret-field guard")
    from assistant.desktop.tier2_uia import _SECRET_NAME
    for name, want in [("Shopping bag", False), ("shopping", False), ("Spinner", False),
                       ("Shipping address", False), ("Search", False),
                       ("Password", True), ("Enter your PIN", True), ("CVV", True),
                       ("card number", True), ("Pin tab", True)]:
        check(f"{name!r} blocks={want}", bool(_SECRET_NAME.search(name)) == want)


def test_tier1_whole_request() -> None:
    """An instant command must not claim a longer request and drop the rest."""
    print("tier1 leaves longer requests to the model")
    for q in ("open example.com in the browser tool and tell me the heading",
              "open https://example.com and summarise it", "open notepad and write a poem",
              "open downloads and find my marksheet", "press enter and then close the window",
              "type hello and press enter", "volume up and play a song", "scroll down and click next",
              "screenshot and send it to me", "copy the first line", "lock the folder"):
        check(f"left alone: {q}", t1.match(q) is None, str(t1.match(q)))
    for q, want in (("open example.com", "https://example.com"),
                    ("open docs.google.com", "https://docs.google.com"),
                    ("open https://youtu.be/AbC_dEf", "https://youtu.be/AbC_dEf")):
        check(f"instant: {q}", (t1.match(q) or ("",))[0] == "open"
              and t1.resolve_target(q[5:]) == want, str(t1.resolve_target(q[5:])))
    check("instant: type hello", (t1.match("type hello") or ("",))[0] == "type")


def test_tier1_ordering() -> None:
    """`press enter` was swallowed by the click-by-name pattern, which then
    failed to resolve a control called "enter"."""
    print("tier1 pattern ordering")
    from assistant.desktop import tier1_commands as t1
    m = t1.match("press enter")
    check("'press enter' is a press", m is not None and m[0] == "press")
    m = t1.match("press ctrl+t")
    check("'press ctrl+t' is a press", m is not None and m[0] == "press")
    check("'type hello' still types", t1.match("type hello")[0] == "type")


def test_calendar() -> None:
    print("calendar")
    import tempfile
    from assistant.memory.calendar import Calendar, parse_date
    check("parses '14 feb'", (parse_date("14 feb") or "").endswith("-02-14"))
    check("parses '25/12' day-first", (parse_date("25/12") or "").endswith("-12-25"))
    check("rejects nonsense", parse_date("gibberish") is None)
    with tempfile.TemporaryDirectory() as td:
        c = Calendar(Path(td) / "c.db")
        q = c.notice("my girlfriends birthday is coming up")
        check("asks once for a missing date", bool(q) and "birthday" in (q or ""))
        check("no double possessive", "s's" not in (q or ""))
        # "result" used to be enough on its own, so "tell me the result in
        # two lines" had Jan asking when the result was.
        check("an instruction is not an event",
              c.notice("tell me the result in two lines") is None)
        check("a past result is not an event",
              c.notice("what was the result of that") is None)
        check("a vague word with a future cue does count",
              c.notice("my ICSE result is coming") is not None)
        check("does not nag on a reword", c.notice("her birthday is coming up") is None)
        check("ignores a mention that has a date",
              c.notice("the exam is on 14 feb") is None)
        c.add("B", "14 feb", yearly=True)
        check("yearly event is in the future", c.all()[0].days_away() >= 0)
        c.close()


def test_lexicon() -> None:
    """A recogniser renders unknown names as common words; the lexicon has
    to put them back without touching words the owner really said."""
    print("speech lexicon")
    from assistant.voice.lexicon import Lexicon, build

    lex = Lexicon(["Myntra", "co-ord set", "Obsidian", "PowerShell",
                   "changelog", "screenshot"])
    check("mentor -> Myntra",
          lex.correct("open mentor") == "open Myntra")
    check("court set -> co-ord set",
          "co-ord set" in lex.correct("a navy blue court set"))
    check("keeps the article",
          lex.correct("summarise the change log") == "summarise the changelog")
    check("leaves a real word alone",
          lex.correct("open the browser") == "open the browser")
    check("does not restyle correct spelling",
          lex.correct("open Obsidian") == "open Obsidian")
    check("leaves plain speech untouched",
          lex.correct("what is the weather today") ==
          "what is the weather today")
    check("empty input is safe", lex.correct("") == "")
    full = build()
    check("builds a real vocabulary", len(full) > 20)
    check("vocabulary file is read", "Termux" in full.terms)
    # A vowel-heavy coinage survives being heard as a real word...
    check("mentor -> Myntra",
          "Myntra" in full.correct("open mentor in brave"))
    # ...but a short everyday word that merely rhymes with it does not.
    check("car is not a coinage",
          full.correct("put the car away") == "put the car away")
    check("an everyday word needs an exact match",
          full.correct("a navy blue shirt") == "a navy blue shirt")
    check("sizes are left alone",
          full.correct("a black dress in medium size") ==
          "a black dress in medium size")


def test_new_packs() -> None:
    """The thirty tools added on 22 Dec, checked for the mistakes that
    actually happened while writing them."""
    print("new tool packs")
    from assistant.tools.builtin.lifepack import parse_duration

    check("reads '20m'", parse_duration("20m") == 1200)
    check("reads '1h 30m'", parse_duration("1h 30m") == 5400)
    check("reads '90 seconds'", parse_duration("90 seconds") == 90)
    check("refuses 'whenever'", parse_duration("whenever") == 0)

    # The OCR matcher used to score any screen text contained in the query,
    # so a stray "q" answered a search for "qqzz" and the caller clicked it.
    import inspect
    from assistant.desktop import ocr
    src = inspect.getsource(ocr.find_text)
    check("short OCR matches are rejected", "0.6 * len(q)" in src)

    # Habits and reminders touch only Jan's own state; prompting for them is
    # friction with nothing behind it.
    from assistant.tools.builtin import lifepack
    check("life tools do not prompt", "Tier.WRITE" not in
          pathlib.Path(lifepack.__file__).read_text(encoding="utf-8"))


def test_dispatch_and_memory() -> None:
    """Two faults that were invisible until measured: sync tools running on
    the event loop, and a truncated handle making every memory trim fail."""
    print("dispatch and memory")
    import inspect
    from assistant.tools import registry as regmod

    src = inspect.getsource(regmod.Registry.call)
    # A sync handler called straight from the loop blocks everything else for
    # as long as it runs -- and several of them shell out for seconds.
    check("sync tools run off the event loop", "asyncio.to_thread" in src)

    from assistant.kernel import memory_trim
    api = inspect.getsource(memory_trim._api)
    # Without argtypes, ctypes truncates a 64-bit HANDLE to 32 bits and every
    # call fails silently.
    check("handles are declared as pointers", "c_void_p" in api)
    res = memory_trim.trim(include_children=False)
    check("a trim reports a real figure", res.before_mb > 0)
    check("memory report names a process", "MB" in memory_trim.report())


def test_arg_validation() -> None:
    """A call with a missing argument used to reach the handler and come back
    as a raw Python TypeError naming an internal closure."""
    print("argument validation")
    from assistant.tools.registry import Registry, Tier, _check_arguments

    reg = Registry.__new__(Registry)

    class T:
        name = "demo"
        parameters = {"type": "object",
                      "properties": {"a": {"type": "string"},
                                     "n": {"type": "array"}},
                      "required": ["a"]}
    check("missing required is reported",
          "needs a (string)" in _check_arguments(T, {}))
    check("blank string counts as missing",
          "needs a" in _check_arguments(T, {"a": "   "}))
    check("unknown parameter is reported",
          "no parameter 'zz'" in _check_arguments(T, {"a": "x", "zz": 1}))
    check("wrong type is reported",
          "has to be a list" in _check_arguments(T, {"a": "x", "n": "no"}))
    check("a good call passes", _check_arguments(T, {"a": "x"}) == "")
    check("no internals leak",
          "<locals>" not in _check_arguments(T, {}))


def test_secret_scanner() -> None:
    """The scanner has to catch real keys and not mislabel protected files."""
    print("secret scanner")
    from assistant.tools.builtin.safepack import SECRET_PATTERNS, _mask

    def finds(label_part, text):
        return any(rx.search(text) for label, rx in SECRET_PATTERNS
                   if label_part in label)

    check("finds a Google AI Studio key",
          finds("Google AI Studio", "key=AQ." + "A" * 40))
    check("finds an OpenAI key", finds("OpenAI", "sk-" + "a" * 30))
    check("finds a private key block",
          finds("private key", "-----BEGIN RSA PRIVATE KEY-----"))
    check("masks what it reports", _mask("AQ." + "x" * 40).count("...") == 1)
    check("a mask keeps no usable middle", "x" * 20 not in _mask("AQ." + "x" * 40))


def test_names_resolve() -> None:
    """Every module-level name a function uses must actually be importable.

    `time.time()` was added to kernel.ask() while kernel.py imported no time
    module. Nothing caught it: no test calls ask(), so it only surfaced when
    the built binary was asked a question and died with a NameError. This
    walks every module and checks the names its functions reference against
    what the module imports, defines, or gets from builtins.
    """
    print("names resolve")
    import ast
    import builtins

    known_builtins = set(dir(builtins))
    offenders: list[str] = []

    for path in sorted(pathlib.Path("assistant").rglob("*.py")):
        try:
            tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
        except SyntaxError:
            continue

        bound: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for a in node.names:
                    bound.add((a.asname or a.name).split(".")[0])
            elif isinstance(node, ast.ImportFrom):
                for a in node.names:
                    bound.add(a.asname or a.name)
            elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef,
                                   ast.ClassDef)):
                bound.add(node.name)
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bound.add(node.id)
            elif isinstance(node, (ast.arg,)):
                bound.add(node.arg)
            elif isinstance(node, ast.ExceptHandler) and node.name:
                bound.add(node.name)
            elif isinstance(node, (ast.Global, ast.Nonlocal)):
                bound.update(node.names)
            elif isinstance(node, (ast.comprehension,)):
                for t in ast.walk(node.target):
                    if isinstance(t, ast.Name):
                        bound.add(t.id)

        # Only check the handful of stdlib modules that are easy to use
        # without importing, which is where this mistake actually happens.
        watched = {"time", "os", "sys", "json", "re", "math", "random",
                   "shutil", "subprocess", "asyncio", "base64", "hashlib",
                   "tempfile", "platform", "socket", "threading", "zipfile",
                   "statistics", "textwrap", "unicodedata", "secrets"}
        used = {n.id for n in ast.walk(tree)
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load)}
        for name in sorted(used & watched):
            if name not in bound and name not in known_builtins:
                offenders.append(f"{path}: uses {name!r} but never imports it")

    import collections
    import re as _re
    once = collections.Counter(n for f in pathlib.Path("assistant").rglob("*.py") for n in _re.findall(r'reg\.tool\(\s*"(\w+)"', f.read_text(encoding="utf-8", errors="replace")))
    twice = sorted(n for n, k in once.items() if k > 1)      # the later one silently hides the earlier
    check("no two tools share a name", not twice, ", ".join(twice))

    check(f"module names resolve ({len(offenders)} problem(s))",
          not offenders, "; ".join(offenders[:6]))


def test_state_is_atomic() -> None:
    """Shared JSON state must not lose writes when written at once.

    Twenty-five to-dos added together left six in the file: every tool did
    read-modify-write with nothing in between. That was safe only while
    synchronous handlers ran on the event loop; moving them to worker threads
    to stop them freezing the UI made it a data-loss bug.
    """
    print("atomic state")
    import tempfile
    import threading
    from assistant.kernel import jsonstate

    d = pathlib.Path(tempfile.mkdtemp())
    f = d / "s.json"

    def add(i):
        jsonstate.update(f, lambda cur: (cur or []) + [i], [])

    threads = [threading.Thread(target=add, args=(i,)) for i in range(40)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    got = jsonstate.load(f, [])
    check(f"40 concurrent writes all survive (got {len(got)})", len(got) == 40)
    check("every value is there", sorted(got) == list(range(40)))

    # A crash mid-write must not leave a half-written file.
    jsonstate.save(f, {"a": 1})
    check("a rewrite leaves valid JSON", jsonstate.load(f, None) == {"a": 1})
    check("a missing file gives the default",
          jsonstate.load(d / "nope.json", "fallback") == "fallback")
    (d / "bad.json").write_text("{not json", encoding="utf-8")
    check("a corrupt file gives the default",
          jsonstate.load(d / "bad.json", "fallback") == "fallback")


def test_repo_guard() -> None:
    """A project must never resolve to the home folder's repository.

    There is a .git directory in this machine's home folder. Without a guard,
    every project walks up into it, and `git add -A` from a project would
    stage the entire home directory.
    """
    print("git repo guard")
    import inspect
    from assistant.tools.builtin import devpack

    src = inspect.getsource(devpack._repo_root)
    check("the home folder is excluded", "Path.home()" in src)
    home = pathlib.Path.home()
    check("home itself is not a repo root", devpack._repo_root(home) is None)
    if (home / ".git").exists():
        check("home really does have a .git (so the guard matters)", True)


def test_shell_injection() -> None:
    """A value going into a PowerShell command must stay a value.

    restart_service built its command with an f-string, so a service name of
    "x'; Write-Output INJECTED; #" closed the quote and ran arbitrary
    PowerShell. That was demonstrated working before this was fixed. The
    values come from a model that reads web pages, so this is reachable.
    """
    print("shell injection")
    from assistant.kernel.shellsafe import ps_literal, ps_name, ps_path, ps_int

    attack = "x'; Write-Output INJECTED; #"
    quoted = ps_literal(attack)
    check("the quote is doubled, not closed", quoted.count("''") == 1)
    check("the payload stays inside one literal",
          quoted.startswith("'") and quoted.endswith("'")
          and quoted.count("'") % 2 == 0)
    check("a strict name refuses it outright",
          _raises(ValueError, ps_name, attack))
    check("an ordinary name is allowed", ps_name("Spooler") == "'Spooler'")
    check("an apostrophe survives as text", ps_literal("it's") == "'it''s'")
    check("newlines cannot break the line", "\n" not in ps_literal("a\nb"))
    check("a path with a quote is escaped",
          ps_path("C:/x'/y.txt") == "'C:/x''/y.txt'")
    check("a non-number is refused", _raises(ValueError, ps_int, "abc"))
    check("a number out of range is refused",
          _raises(ValueError, ps_int, 500, 1, 100))


def test_secret_scrubbing() -> None:
    """Secrets must not leave the machine inside a tool result.

    Every value below is invented for the test: a real key never belongs in
    a file that lives in the project.
    """
    print("secret scrubbing")
    from assistant.brain.scrub import scrub

    def redacted(text: str) -> bool:
        out, kinds = scrub(text)
        return bool(kinds) and "REDACTED" in out

    # Same shapes as the real thing, none of them real.
    check("a Google AI Studio key is redacted",
          redacted("key AQ." + "Xx9" * 14))
    check("an OpenAI key is redacted", redacted("sk-" + "abcd" * 6))
    check("a Hugging Face token is redacted", redacted("hf_" + "qrst" * 9))
    check("an AWS key is redacted", redacted("AKIA" + "ABCDEFGH12345678"))
    check("a JWT is redacted",
          redacted("eyJ" + "abcdefghij" + "." + "klmnopqrst" + "." + "uvwxyz1234"))
    _out, kinds = scrub("the aquarium opens at 9 and costs 20")
    check("ordinary text is left alone", not kinds)
    _out, kinds = scrub("AQUARIUM VISIT")
    check("a word starting AQ is not a key", not kinds)


def test_path_containment() -> None:
    """Writes stay inside the allowed roots, even with approvals off."""
    print("path containment")
    from assistant.kernel.config import load_config
    from assistant.tools.builtin.register import _in_allowed_root, _denied

    cfg = load_config()
    home = pathlib.Path.home()

    def writable(p) -> bool:
        q = pathlib.Path(p)
        return _in_allowed_root(cfg, q) and not _denied(cfg, q)

    check("an ordinary file in Documents is writable",
          writable(home / "Documents" / "notes.txt"))
    check("the secrets file is not",
          not writable(home / "Documents" / "assistant" / "config" / "secrets.env"))
    check("a .env is not", not writable(home / "Documents" / "x" / ".env"))
    check("a private key is not", not writable(home / "Documents" / "k.pem"))
    check("an ssh key outside Documents is not",
          not writable(home / ".ssh" / "id_rsa"))
    check("a system file is not",
          not writable("C:/Windows/System32/drivers/etc/hosts"))
    # resolve() is what defeats this one.
    check("traversal out of Documents is not",
          not writable(home / "Documents" / ".." / ".." / "Windows" / "Temp" / "x"))


def test_config_complete() -> None:
    """Every config key the code reads should have a default, or it is
    invisible and un-editable in config.yaml."""
    print("config completeness")
    import re as _re
    from assistant.kernel.config import DEFAULTS

    def flat(d, pre=""):
        out = set()
        for k, v in d.items():
            out.add(pre + k)
            if isinstance(v, dict):
                out |= flat(v, pre + k + ".")
        return out

    known = flat(DEFAULTS)
    used = set()
    root = Path(__file__).resolve().parents[1] / "assistant"
    for f in root.rglob("*.py"):
        for m in _re.finditer(r'cfg\.get\(\s*["\']([a-z_]+(?:\.[a-z_]+)+)["\']',
                              f.read_text(encoding="utf-8", errors="replace")):
            used.add(m.group(1))
    missing = sorted(u for u in used if u not in known)
    check(f"all config keys defaulted ({len(used)} read)", not missing, str(missing))


def _raises(exc, fn, *args) -> bool:
    """True if calling fn(*args) raises exc -- for checks about refusal."""
    try:
        fn(*args)
    except exc:
        return True
    except Exception:
        return False
    return False


def main() -> int:
    for fn in (test_scrub, test_tier1, test_validate, test_dangerous, test_vault,
               test_index, test_registry, test_bus, test_secret_guard,
               test_tier1_ordering, test_tier1_whole_request, test_calendar, test_lexicon,
               test_new_packs, test_dispatch_and_memory,
               test_arg_validation, test_secret_scanner,
               test_names_resolve, test_state_is_atomic, test_repo_guard,
               test_shell_injection, test_secret_scrubbing,
               test_path_containment, test_config_complete):
        fn()
    print()
    if FAILURES:
        print(f"{len(FAILURES)} FAILED: {', '.join(FAILURES)}")
        return 1
    print("all checks passed")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
