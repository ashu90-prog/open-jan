"""Reference lookups and small conversions that come up constantly."""

from __future__ import annotations

import json
import re
from datetime import date
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_ref(reg: Registry, ctx) -> None:

    @reg.tool("http_status",
              "What an HTTP status code means and what usually causes it.",
              _obj({"code": INT}, ["code"]), Tier.SAFE)
    def http_status(code: int) -> ToolResult:
        table = {
            200: ("OK", "the request worked"),
            201: ("Created", "a new thing was made"),
            204: ("No Content", "worked, with nothing to send back"),
            301: ("Moved Permanently", "the URL has changed for good -- "
                                       "follow redirects, or update the link"),
            302: ("Found", "a temporary redirect"),
            304: ("Not Modified", "your cached copy is still good"),
            400: ("Bad Request", "the server could not understand what was sent"),
            401: ("Unauthorized", "no credentials, or they were not accepted"),
            403: ("Forbidden", "credentials understood but access refused -- "
                               "often an anti-automation block"),
            404: ("Not Found", "no such path on this server"),
            405: ("Method Not Allowed", "right URL, wrong verb"),
            408: ("Request Timeout", "the client took too long to send"),
            409: ("Conflict", "it clashes with the current state"),
            410: ("Gone", "it existed and was deliberately removed"),
            413: ("Payload Too Large", "what you sent is over the limit"),
            418: ("I'm a teapot", "a joke from an April Fools' RFC, "
                                  "sometimes used for 'refused'"),
            422: ("Unprocessable", "understood, but the values are wrong"),
            429: ("Too Many Requests", "rate limited -- slow down and look for "
                                       "a Retry-After header"),
            451: ("Unavailable For Legal Reasons", "blocked by law"),
            500: ("Internal Server Error", "the server broke; nothing you sent "
                                           "can fix it"),
            502: ("Bad Gateway", "a proxy got a bad answer from behind it"),
            503: ("Service Unavailable", "overloaded or down for maintenance"),
            504: ("Gateway Timeout", "a proxy waited too long for the origin"),
            521: ("Web Server Is Down", "Cloudflare reached the origin and it "
                                        "refused"),
            530: ("Origin Error", "Cloudflare could not reach the origin at all "
                                  "-- with error 1033 this means a tunnel is "
                                  "not connected"),
        }
        c = int(code)
        if c in table:
            name, why = table[c]
            group = ("success" if 200 <= c < 300 else "redirect" if c < 400
                     else "your side" if c < 500 else "their side")
            return ToolResult(True, f"  {c} {name}\n  {why}\n"
                                    f"  this is a {group} problem"
                              if c >= 400 else f"  {c} {name}\n  {why}")
        group = ("informational" if c < 200 else "success" if c < 300 else
                 "redirect" if c < 400 else "a client error" if c < 500 else
                 "a server error")
        return ToolResult(True, f"{c} is not a common code. "
                                f"The {c // 100}xx range is {group}.")

    @reg.tool("exit_code",
              "What a program's exit code usually means on Windows.",
              _obj({"code": INT}, ["code"]), Tier.SAFE)
    def exit_code(code: int) -> ToolResult:
        c = int(code)
        table = {0: "success", 1: "a general failure -- look at the output",
                 2: "wrong usage, or a file was not found",
                 3: "a path was not found", 5: "access denied -- needs rights",
                 9: "killed", 126: "found but not executable",
                 127: "command not found -- usually not on PATH",
                 128: "an invalid argument to exit",
                 130: "stopped with Ctrl+C", 137: "killed (SIGKILL)",
                 143: "asked to stop (SIGTERM)",
                 -1073741819: "access violation -- a crash (0xC0000005)",
                 3221225477: "access violation -- a crash (0xC0000005)",
                 124: "timed out", 255: "an error outside the usual range"}
        if c in table:
            return ToolResult(c == 0, f"  exit {c}: {table[c]}")
        if c > 128:
            return ToolResult(False, f"  exit {c}: on Unix this would be signal "
                                     f"{c - 128}. On Windows it is usually just "
                                     f"the program's own error number.")
        return ToolResult(False, f"  exit {c}: not a standard code -- the "
                                 f"program chose it. Its documentation or "
                                 f"output will say what it means.")

    @reg.tool("keyboard_shortcut",
              "The Windows keyboard shortcut for something, or what a shortcut does.",
              _obj({"query": STR}, ["query"]), Tier.SAFE)
    def keyboard_shortcut(query: str) -> ToolResult:
        table = {
            "ctrl+c": "copy", "ctrl+x": "cut", "ctrl+v": "paste", "ctrl+z": "undo", "ctrl+y": "redo",
            "ctrl+a": "select all", "ctrl+s": "save", "ctrl+p": "print", "ctrl+f": "find on the page",
            "ctrl+n": "new window or file", "ctrl+t": "new tab", "ctrl+tab": "next tab", "ctrl+b": "bold",
            "ctrl+i": "italic", "ctrl+u": "underline", "ctrl++ / ctrl+-": "zoom in and out", "ctrl+h": "find and replace, or history",
            "win+r": "the Run box", "win+s": "search", "win+m": "minimise everything", "win+h": "voice typing",
            "win+printscreen": "screenshot of the whole screen, saved to Pictures", "win+g": "game bar and recording",
            "shift+delete": "delete for good, without the bin", "win+shift+esc": "", "win+space": "change keyboard language",
            "win+d": "show the desktop", "win+e": "open File Explorer",
            "win+l": "lock the computer", "win+i": "open Settings",
            "win+v": "clipboard history", "win+.": "emoji picker",
            "win+shift+s": "screenshot a region",
            "win+tab": "task view and virtual desktops",
            "win+ctrl+d": "new virtual desktop",
            "win+ctrl+left/right": "switch virtual desktop",
            "win+left/right": "snap the window to half the screen",
            "win+up": "maximise", "win+down": "restore or minimise",
            "win+shift+left/right": "move the window to the next monitor",
            "win+x": "the power-user menu",
            "win+p": "projection and multi-monitor mode",
            "alt+tab": "switch windows", "alt+f4": "close the window",
            "ctrl+shift+esc": "Task Manager directly",
            "ctrl+shift+t": "reopen the last closed tab",
            "ctrl+w": "close the tab", "ctrl+l": "focus the address bar",
            "ctrl+shift+n": "new incognito window",
            "f2": "rename", "f5": "refresh", "f11": "full screen",
            "ctrl+shift+v": "paste without formatting",
            "ctrl+k": "insert a link, or a command palette",
            "ctrl+`": "terminal in VS Code",
            "ctrl+shift+p": "command palette in VS Code",
        }
        q = query.strip().lower()
        if q in table:
            return ToolResult(True, f"  {q}  ->  {table[q]}")
        table.pop("win+shift+esc", None)
        hits = [(k, v) for k, v in table.items() if q in v.lower() or q in k]
        if not hits:                           # "task manager open", "take a screen shot"
            ws = [w for w in re.findall(r"[a-z]{3,}", q.replace("screen shot", "screenshot")) if w not in ("the", "for", "how", "open", "take", "shortcut", "key")]
            hits = [(k, v) for k, v in table.items() if ws and all(w in v.lower() for w in ws)]
        if not hits:
            return ToolResult(False, f"nothing known for {query!r}. "
                                     f"Try 'screenshot', 'lock', 'monitor'.")
        return ToolResult(True, f"{len(hits)} match(es):\n" + "\n".join(
            f"  {k:<22} {v}" for k, v in hits[:12]))

    @reg.tool("file_extension",
              "What a file extension is, what opens it, and whether it can run code.",
              _obj({"extension": STR}, ["extension"]), Tier.SAFE)
    def file_extension(extension: str) -> ToolResult:
        e = "." + extension.strip().lower().lstrip(".")
        table = {
            ".exe": ("a Windows program", "runs code -- only from a source you trust"),
            ".msi": ("a Windows installer", "runs code with elevated rights"),
            ".ps1": ("a PowerShell script", "runs code"),
            ".bat": ("a batch file", "runs code"),
            ".cmd": ("a batch file", "runs code"),
            ".vbs": ("a VBScript", "runs code -- common in malware"),
            ".jar": ("a Java archive", "runs code if Java is installed"),
            ".lnk": ("a shortcut", "points at something else -- check the target"),
            ".zip": ("a zip archive", "safe to inspect; what is inside may not be"),
            ".pdf": ("a document", "safe to read in a modern viewer"),
            ".docx": ("a Word document", "macros are the risk, not the file"),
            ".xlsx": ("an Excel workbook", "macros are the risk"),
            ".svg": ("a vector image", "can contain scripts -- safe in an "
                                       "image viewer, less so in a browser"),
            ".py": ("a Python script", "runs code"),
            ".json": ("structured data", "safe"),
            ".yaml": ("structured data", "safe"),
            ".md": ("markdown text", "safe"),
            ".mp4": ("a video", "safe"), ".mkv": ("a video", "safe"), ".mov": ("a video from an Apple device", "safe"),
            ".webm": ("a web video", "safe"), ".avi": ("an older video", "safe"),
            ".mp3": ("music or speech", "safe"), ".wav": ("uncompressed sound", "safe"), ".m4a": ("sound", "safe"),
            ".flac": ("lossless music", "safe"), ".jpg": ("a photo", "safe"), ".jpeg": ("a photo", "safe"),
            ".png": ("a picture, can be see-through", "safe"), ".gif": ("a moving picture", "safe"),
            ".webp": ("a web picture", "safe"), ".heic": ("an iPhone photo", "safe"), ".txt": ("plain text", "safe"),
            ".csv": ("a table as text, opens in Excel", "safe"), ".pptx": ("a PowerPoint presentation", "macros are the risk"),
            ".html": ("a web page", "scripts in it run in the browser"), ".js": ("JavaScript code", "runs code"),
            ".apk": ("an Android app", "installs a program -- only from a source you trust"),
            ".rar": ("an archive like zip", "safe to inspect; what is inside may not be"),
            ".7z": ("an archive like zip", "safe to inspect; what is inside may not be"),
            ".epub": ("an e-book", "safe"), ".ttf": ("a font", "safe"), ".db": ("a database", "safe"),
            ".log": ("a log, plain text", "safe"), ".torrent": ("a pointer to a download", "check what it fetches"),
            ".iso": ("a disc image", "mounts as a drive"),
            ".dll": ("a code library", "runs code when loaded"),
            ".onnx": ("a machine-learning model", "data, not code"),
            ".safetensors": ("model weights", "designed to be safe to load, "
                                              "unlike a pickle"),
            ".pkl": ("a Python pickle", "RUNS CODE when loaded -- never load an "
                                        "untrusted one"),
            ".apk": ("an Android package", "runs code on a phone"),
        }
        if e in table:
            what, risk = table[e]
            return ToolResult(True, f"  {e}  {what}\n  {risk}")
        return ToolResult(False, f"{e} is not in this list. "
                                 f"check_file_safety looks at what a file "
                                 f"actually is, which matters more than its name.")

    @reg.tool("ascii_table",
              "Character codes, for when a byte value needs turning into a character or "
              "the other way.",
              _obj({"value": STR}), Tier.SAFE)
    def ascii_table(value: str = "") -> ToolResult:
        if value:
            v = value.strip()
            if v.isdigit():
                n = int(v)
                if not 0 <= n <= 0x10FFFF:
                    return ToolResult(False, "that is outside the range of "
                                             "characters.")
                ch = chr(n)
                import unicodedata
                try:
                    nm = unicodedata.name(ch)
                except ValueError:
                    nm = "(control or unnamed)"
                return ToolResult(True, f"  {n} = {ch!r}  U+{n:04X}  {nm}")
            ch = v[0]
            import unicodedata
            try:
                nm = unicodedata.name(ch)
            except ValueError:
                nm = "(control or unnamed)"
            return ToolResult(True, f"  {ch!r} = {ord(ch)}  U+{ord(ch):04X}  {nm}")
        rows = []
        for n in range(32, 127):
            rows.append(f"{n:>3} {chr(n)}")
        body = ["printable ASCII:"]
        for i in range(0, len(rows), 8):
            body.append("  " + "   ".join(rows[i:i + 8]))
        body.append("\n  9 tab, 10 newline, 13 carriage return, 27 escape, "
                    "32 space, 127 delete")
        return ToolResult(True, "\n".join(body))

    @reg.tool("regex_cheatsheet",
              "What a piece of regular-expression syntax means, or the pattern for a "
              "common thing.",
              _obj({"query": STR}), Tier.SAFE)
    def regex_cheatsheet(query: str = "") -> ToolResult:
        syntax = {
            r"\d": "any digit", r"\w": "a letter, digit or underscore",
            r"\s": "any whitespace", r".": "any character except a newline",
            r"^": "start of the string (or line, with the M flag)",
            r"$": "end of the string (or line)",
            r"*": "zero or more", r"+": "one or more", r"?": "zero or one",
            r"{n,m}": "between n and m times",
            r"[abc]": "any one of a, b or c",
            r"[^abc]": "any character that is NOT a, b or c",
            r"(...)": "a group you can refer back to",
            r"(?:...)": "a group you cannot refer back to -- faster",
            r"(?=...)": "only if followed by this (not consumed)",
            r"(?!...)": "only if NOT followed by this",
            r"\b": "a word boundary -- the fix for matching 'pin' inside 'shopping'",
            r"|": "either side",
            r"*?": "as few as possible, rather than as many",
        }
        common = {
            "email": r"[\w.+-]+@[\w-]+\.[\w.]{2,}",
            "url": r"https?://[^\s<>\"')]+",
            "ip": r"(?:\d{1,3}\.){3}\d{1,3}",
            "date": r"\d{4}-\d{2}-\d{2}",
            "time": r"\d{1,2}:\d{2}(?::\d{2})?",
            "hex colour": r"#[0-9a-fA-F]{3,8}\b",
            "number": r"-?\d+(?:\.\d+)?",
            "whole word": r"\bword\b",
            "quoted": r"\"([^\"]*)\"",
            "trailing space": r"[ \t]+$",
            "blank line": r"^\s*$",
        }
        if not query:
            body = ["syntax:"]
            body += [f"  {k:<10} {v}" for k, v in syntax.items()]
            body.append("\ncommon patterns:")
            body += [f"  {k:<16} {v}" for k, v in common.items()]
            return ToolResult(True, "\n".join(body))
        q = query.strip().lower()
        hits = [f"  {k:<16} {v}" for k, v in {**syntax, **common}.items()
                if q in k.lower() or q in v.lower()]
        if not hits:
            return ToolResult(False, f"nothing about {query!r}. "
                                     f"Call with no argument for the whole sheet.")
        return ToolResult(True, "\n".join(hits[:15])
                          + "\n\ntest_regex tries a pattern against real text.")

    @reg.tool("git_cheatsheet",
              "The git command for a situation, in plain words.",
              _obj({"situation": STR}), Tier.SAFE)
    def git_cheatsheet(situation: str = "") -> ToolResult:
        table = {
            "see what changed": "git status, then git diff",
            "undo an uncommitted change": "git restore <file>  "
                                          "(this cannot be undone)",
            "unstage a file": "git restore --staged <file>",
            "undo the last commit but keep the work": "git reset --soft HEAD~1",
            "change the last commit message": "git commit --amend",
            "see the history": "git log --oneline --graph --decorate",
            "find who changed a line": "git blame <file>",
            "save work without committing": "git stash, then git stash pop",
            "switch branch": "git switch <branch>",
            "make a branch": "git switch -c <branch>",
            "bring in changes": "git pull --rebase",
            "undo a pushed commit": "git revert <sha>  "
                                    "(safe on a shared branch)",
            "find a lost commit": "git reflog",
            "see a file as it was": "git show <sha>:<path>",
            "stop tracking a file": "git rm --cached <file>, then add it to "
                                    ".gitignore",
            "find when a bug appeared": "git bisect start",
            "clean untracked files": "git clean -n first to see, then -f  "
                                     "(deletes files)",
        }
        if not situation:
            return ToolResult(True, "\n".join(
                f"  {k:<40} {v}" for k, v in table.items()))
        q = situation.strip().lower()
        hits = [(k, v) for k, v in table.items()
                if any(w in k for w in q.split()) or q in v]
        if not hits:
            return ToolResult(False, f"nothing for {situation!r}. "
                                     f"Call with no argument for the whole list.")
        return ToolResult(True, "\n".join(f"  {k}\n      {v}" for k, v in hits[:8]))

    @reg.tool("powershell_cheatsheet",
              "The PowerShell equivalent of a Unix command, which is most of the friction "
              "on this machine.",
              _obj({"command": STR}), Tier.SAFE)
    def powershell_cheatsheet(command: str = "") -> ToolResult:
        table = {
            "ls": "Get-ChildItem  (alias ls, dir)",
            "cat": "Get-Content  (alias cat, type)",
            "head": "Get-Content file -TotalCount 10",
            "tail": "Get-Content file -Tail 10  (-Wait to follow)",
            "grep": "Select-String -Pattern 'x' -Path *.txt",
            "find": "Get-ChildItem -Recurse -Filter *.py",
            "which": "(Get-Command name).Source",
            "wc -l": "(Get-Content file | Measure-Object -Line).Lines",
            "curl": "Invoke-WebRequest, or Invoke-RestMethod for JSON",
            "ps": "Get-Process",
            "kill": "Stop-Process -Name x -Force",
            "df": "Get-PSDrive, or Get-Volume",
            "du": "Get-ChildItem -Recurse | Measure-Object Length -Sum",
            "env": "Get-ChildItem Env:",
            "export X=1": "$env:X = '1'",
            "chmod": "icacls  (Windows uses ACLs, not modes)",
            "ln -s": "New-Item -ItemType SymbolicLink -Path link -Target target",
            "touch": "New-Item -ItemType File name",
            "mkdir -p": "New-Item -ItemType Directory -Force path",
            "rm -rf": "Remove-Item -Recurse -Force path",
            "&&": "; if ($?) { ... }   -- in Windows PowerShell 5.1 there is no &&",
            "2>/dev/null": "2>$null",
            "jq": "ConvertFrom-Json, then ordinary property access",
            "sed -i": "(Get-Content f) -replace 'a','b' | Set-Content f",
        }
        if not command:
            return ToolResult(True, "\n".join(
                f"  {k:<14} {v}" for k, v in table.items()))
        q = command.strip().lower()
        hits = [(k, v) for k, v in table.items() if q in k or q in v.lower()]
        if not hits:
            return ToolResult(False, f"nothing for {command!r}.")
        return ToolResult(True, "\n".join(f"  {k:<14} {v}" for k, v in hits[:10]))

    @reg.tool("icse_grade_bands",
              "What a percentage means as an ICSE grade, and what the bands are.",
              _obj({"percent": NUM}), Tier.SAFE)
    def icse_grade_bands(percent: float = 0) -> ToolResult:
        bands = [(90, "1", "distinction"), (80, "2", "distinction"),
                 (70, "3", "first division"), (60, "4", "pass"),
                 (50, "5", "pass"), (40, "6", "pass"), (0, "7-9", "fail")]
        if percent:
            p = float(percent)
            for floor, grade, label in bands:
                if p >= floor:
                    nxt = next((f for f, _g, _l in bands if f > floor), None)
                    extra = (f"\n  {nxt - p:.1f} more would reach grade "
                             f"{[g for f, g, _l in bands if f == nxt][0]}"
                             if nxt and nxt > p else "")
                    return ToolResult(True, f"  {p:.2f}% = grade {grade} "
                                            f"({label}){extra}")
        body = ["ICSE grade bands:"]
        for floor, grade, label in bands:
            body.append(f"  {floor}%+{'':<4} grade {grade:<4} {label}")
        body.append("\n  Pass is 40% in each subject, and 35% in some boards -- "
                    "check the current rules rather than trusting this.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("unit_reference",
              "Which units exist for a kind of measurement, and how they relate.",
              _obj({"kind": STR}), Tier.SAFE)
    def unit_reference(kind: str = "") -> ToolResult:
        from .calcpack import UNITS
        if not kind:
            return ToolResult(True, "kinds available: "
                              + ", ".join(sorted(UNITS))
                              + ", temperature\n  Ask about one for its units, "
                                "or use convert_units to convert.")
        k = kind.strip().lower()
        if k.startswith("temp"):
            return ToolResult(True, "temperature:\n"
                                    "  celsius, fahrenheit, kelvin\n"
                                    "  C to F: C x 9/5 + 32\n"
                                    "  C to K: C + 273.15\n"
                                    "  (these are offsets, not ratios, which is "
                                    "why they are handled separately)")
        table = UNITS.get(k)
        if table is None:
            near = [x for x in UNITS if k in x]
            return ToolResult(False, f"no kind called {kind!r}."
                              + (f" Did you mean {near[0]}?" if near else
                                 f" Have: {', '.join(sorted(UNITS))}"))
        base = min(table.items(), key=lambda kv: abs(kv[1] - 1.0))
        body = [f"{k} (base unit {base[0]}):"]
        for name, factor in sorted(table.items(), key=lambda kv: kv[1]):
            body.append(f"  {name:<10} {factor:,.6g} {base[0]}")
        return ToolResult(True, "\n".join(body))
