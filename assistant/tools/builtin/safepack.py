"""Keeping things safe: secrets, backups, verification.

The secret scanner exists because a key was pasted into a chat on 21 December
and is now permanently in that transcript. The only fix was to rotate it. A
tool that finds keys sitting in files before they are shared is worth more
than advice after the fact.
"""

from __future__ import annotations

import asyncio
import hashlib
import os
import re
import shutil
import time
import zipfile
from datetime import datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal, ps_name, ps_path, ps_int

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "dist", "build",
             ".pytest_cache", "AppData", ".cache", "models"}

# Patterns for things that should never be in a file that gets shared. Each is
# anchored on a real prefix rather than entropy alone, which keeps the false
# positives down to something a person will actually read.
SECRET_PATTERNS = [
    ("Google AI Studio key", re.compile(r"\bAQ\.[A-Za-z0-9_-]{30,}")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}")),
    ("OpenAI key", re.compile(r"\bsk-(?:proj-)?[A-Za-z0-9_-]{20,}")),
    ("Anthropic key", re.compile(r"\bsk-ant-[A-Za-z0-9_-]{20,}")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{36,}")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("Hugging Face token", re.compile(r"\bhf_[A-Za-z0-9]{30,}")),
    ("private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
    ("JSON web token", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.")),
    ("password in a setting", re.compile(
        r"""(?i)\b(?:password|passwd|secret|api[_-]?key|token)\b\s*[:=]\s*["']?[^\s"'#,;]{8,}""")),
]

TEXTY = {".py", ".js", ".ts", ".json", ".yaml", ".yml", ".env", ".txt", ".md",
         ".ini", ".cfg", ".conf", ".toml", ".sh", ".ps1", ".bat", ".xml",
         ".html", ".jsx", ".tsx", ".rb", ".go", ".java", ".cs", ".sql", ""}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _mask(s: str) -> str:
    """Enough of a secret to recognise it, never enough to use it."""
    s = s.strip()
    return s[:6] + "..." + s[-3:] if len(s) > 12 else s[:3] + "..."


def register_safe(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    HOME = Path.home()

    # ---- 1 -------------------------------------------------------------
    @reg.tool("scan_for_secrets",
              "Search a folder for API keys, tokens and passwords sitting in files. Run it "
              "before sharing a project, pushing a repo, or pasting anything anywhere. "
              "Shows only enough of each to recognise it, never the whole key.",
              _obj({"where": STR, "limit": INT}), Tier.SAFE)
    async def scan_for_secrets(where: str = "", limit: int = 40) -> ToolResult:
        root = Path(where) if where else Path(str(cfg.get("paths.logs"))).parent
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")

        def _scan():
            hits, scanned = [], 0
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                for f in filenames:
                    p = Path(dirpath) / f
                    if p.suffix.lower() not in TEXTY:
                        continue
                    try:
                        if p.stat().st_size > 2_000_000:
                            continue
                        text = p.read_text(encoding="utf-8", errors="replace")
                    except OSError:
                        continue
                    scanned += 1
                    for label, rx in SECRET_PATTERNS:
                        for m in rx.finditer(text):
                            line_no = text.count("\n", 0, m.start()) + 1
                            hits.append((label, p, line_no, _mask(m.group(0))))
            return hits, scanned

        hits, scanned = await asyncio.to_thread(_scan)
        if not hits:
            return ToolResult(True, f"scanned {scanned} text files under {root} "
                                    f"-- nothing that looks like a key or password.")
        # Whether git ignores a file changes what the finding means entirely,
        # so ask git itself rather than parsing rules by hand. The rules that
        # matter may live in a .gitignore well above the folder being scanned,
        # which is why a naive check here reported a properly protected
        # secrets.env as exposed.
        async def _git_ignored(paths: list[Path]) -> set[Path]:
            if not paths:
                return set()
            try:
                proc = await asyncio.create_subprocess_exec(
                    "git", "-C", str(root), "check-ignore", "--stdin",
                    stdin=asyncio.subprocess.PIPE,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.DEVNULL)
                payload = "\n".join(str(p) for p in paths).encode()
                out, _ = await asyncio.wait_for(proc.communicate(payload),
                                                timeout=30)
            except Exception:
                return set()
            # Outside a repo git exits non-zero and says nothing; then the
            # question does not apply and nothing should be labelled either way.
            return {Path(l.strip()) for l in
                    (out or b"").decode("utf-8", "replace").splitlines()
                    if l.strip()}

        in_repo = False
        for cand in [root, *root.parents]:
            if (cand / ".git").exists():
                in_repo = True
                break
        ignored = await _git_ignored(sorted({h[1] for h in hits})) if in_repo else set()
        n = max(1, min(int(limit), 200))
        body = [f"{len(hits)} possible secret(s) in {scanned} files under {root}:"]
        for label, p, line_no, masked in hits[:n]:
            rel = p.relative_to(root) if root in p.parents else p
            if not in_repo:
                tag = ""          # not version controlled: the question does not arise
            elif p in ignored:
                tag = "  [git-ignored, so it will not be committed]"
            else:
                tag = "  [NOT ignored by git -- it WOULD be committed]"
            body.append(f"  {label}: {rel}:{line_no}  ({masked}){tag}")
        if len(hits) > n:
            body.append(f"  ... and {len(hits) - n} more")
        body.append("")
        if not in_repo:
            body.append(f"({root} is not a git repository, so nothing here is "
                        f"at risk of being committed. The keys are still on "
                        f"disk in plain text.)")
        body.append("A key that has been shared anywhere cannot be un-shared. "
                    "Rotate it rather than only deleting the line.")
        return ToolResult(False, "\n".join(body))

    # ---- 2 -------------------------------------------------------------
    @reg.tool("backup_folder",
              "Zip a folder somewhere safe, with the date in the name. Skips the junk "
              "(node_modules, .venv, caches) so the archive is the work, not the build.",
              _obj({"folder": STR, "to": STR, "include_junk": BOOL}, ["folder"]),
              Tier.WRITE)
    async def backup_folder(folder: str, to: str = "",
                            include_junk: bool = False) -> ToolResult:
        src = Path(folder)
        if not src.is_dir():
            return ToolResult(False, f"no such folder: {src}")
        dest_dir = Path(to) if to else HOME / "Backups"
        dest_dir.mkdir(parents=True, exist_ok=True)
        out = dest_dir / f"{src.name}-{datetime.now():%Y%m%d-%H%M}.zip"

        def _zip():
            files = skipped = 0
            total = 0
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED,
                                 compresslevel=6) as z:
                for dirpath, dirnames, filenames in os.walk(src):
                    if not include_junk:
                        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
                    for f in filenames:
                        p = Path(dirpath) / f
                        try:
                            total += p.stat().st_size
                            z.write(p, p.relative_to(src))
                            files += 1
                        except (OSError, ValueError):
                            skipped += 1
            return files, skipped, total

        t0 = time.time()
        files, skipped, total = await asyncio.to_thread(_zip)
        size = out.stat().st_size
        return ToolResult(True,
                          f"backed up {files:,} files to {out}\n"
                          f"  {total / 1024**2:.0f} MB of files -> "
                          f"{size / 1024**2:.0f} MB zipped "
                          f"({100 - size * 100 // max(total, 1)}% smaller), "
                          f"{time.time() - t0:.0f}s"
                          + (f"\n  {skipped} file(s) could not be read and "
                             f"were left out" if skipped else ""))

    # ---- 3 -------------------------------------------------------------
    @reg.tool("backup_jan",
              "Back up Jan's own notebook, config and memory -- the parts that cannot be "
              "rebuilt from the code.",
              _obj({"to": STR}), Tier.WRITE)
    async def backup_jan(to: str = "") -> ToolResult:
        root = Path(str(cfg.get("paths.logs"))).parent
        dest_dir = Path(to) if to else HOME / "Backups"
        dest_dir.mkdir(parents=True, exist_ok=True)
        out = dest_dir / f"jan-state-{datetime.now():%Y%m%d-%H%M}.zip"
        wanted = [Path(str(cfg.get("paths.vault"))), root / "config",
                  Path(str(cfg.get("paths.db"))), root / "state"]

        def _zip():
            files = 0
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                for item in wanted:
                    if item.is_file():
                        z.write(item, item.name)
                        files += 1
                    elif item.is_dir():
                        for p in item.rglob("*"):
                            if p.is_file():
                                try:
                                    z.write(p, str(item.name / p.relative_to(item)))
                                    files += 1
                                except (OSError, ValueError):
                                    continue
            return files

        files = await asyncio.to_thread(_zip)
        note = ""
        if (root / "config" / "secrets.env").is_file():
            note = ("\n  This archive contains config/secrets.env. Keep it off "
                    "any shared drive.")
        return ToolResult(True, f"saved {files} file(s) to {out} "
                                f"({out.stat().st_size / 1024:.0f} KB){note}")

    # ---- 4 -------------------------------------------------------------
    @reg.tool("hash_file",
              "The checksum of a file, for verifying a download really is what it claims.",
              _obj({"path": STR, "algorithm": STR, "expect": STR}, ["path"]), Tier.SAFE)
    async def hash_file(path: str, algorithm: str = "sha256",
                        expect: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        alg = algorithm.lower().replace("-", "")
        if alg not in hashlib.algorithms_available:
            return ToolResult(False, f"unknown algorithm {algorithm!r}.")

        def _hash():
            h = hashlib.new(alg)
            with open(p, "rb") as fh:
                for chunk in iter(lambda: fh.read(1024 * 1024), b""):
                    h.update(chunk)
            return h.hexdigest()

        digest = await asyncio.to_thread(_hash)
        body = [f"{p.name}  ({p.stat().st_size:,} bytes)",
                f"  {alg}: {digest}"]
        if expect:
            match = digest.lower() == expect.strip().lower()
            body.append("")
            body.append("MATCHES the expected checksum." if match else
                        "DOES NOT MATCH. The file is not what it should be -- "
                        "do not trust it.")
            return ToolResult(match, "\n".join(body))
        return ToolResult(True, "\n".join(body))

    # ---- 5 -------------------------------------------------------------
    @reg.tool("archive_old_files",
              "Find files nothing has touched in months, and optionally move them into a "
              "dated folder. Reports before it moves anything.",
              _obj({"where": STR, "months": INT, "move": BOOL}), Tier.DANGEROUS)
    async def archive_old_files(where: str = "", months: int = 12,
                                move: bool = False) -> ToolResult:
        root = Path(where) if where else HOME / "Downloads"
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        cutoff = time.time() - max(1, int(months)) * 30 * 86400

        def _find():
            old = []
            for p in root.iterdir():
                if p.name.startswith("_archive-"):
                    continue
                try:
                    if p.is_file() and p.stat().st_atime < cutoff:
                        old.append((p.stat().st_size, p))
                except OSError:
                    continue
            return sorted(old, reverse=True)

        old = await asyncio.to_thread(_find)
        if not old:
            return ToolResult(True, f"nothing under {root} has been untouched "
                                    f"for {months} months.")
        total = sum(sz for sz, _ in old)
        head = (f"{len(old)} file(s) under {root} untouched for {months}+ months, "
                f"{total / 1024**2:.0f} MB in all:")
        listing = [f"  {sz / 1024**2:7.1f} MB  {p.name}" for sz, p in old[:15]]
        if len(old) > 15:
            listing.append(f"  ... and {len(old) - 15} more")
        if not move:
            return ToolResult(True, head + "\n" + "\n".join(listing)
                              + "\n\nNothing moved. Call again with move to put "
                                "them in a dated folder (they stay on this disk).")
        dest = root / f"_archive-{datetime.now():%Y%m}"
        dest.mkdir(exist_ok=True)
        moved, failed = 0, 0
        for _sz, p in old:
            try:
                shutil.move(str(p), str(dest / p.name))
                moved += 1
            except Exception:
                failed += 1
        return ToolResult(True, f"moved {moved} file(s) into {dest}"
                          + (f"; {failed} could not be moved" if failed else "")
                          + ". Nothing was deleted.")

    # ---- 6 -------------------------------------------------------------
    @reg.tool("make_password",
              "Generate a strong passphrase or random password. Uses the system's secure "
              "random source, not a predictable one.",
              _obj({"words": INT, "length": INT, "style": STR}), Tier.SAFE)
    def make_password(words: int = 4, length: int = 20,
                      style: str = "words") -> ToolResult:
        import secrets
        s = (style or "words").lower()
        if s.startswith("word"):
            # A short, memorable list: enough entropy at four words, and every
            # word is easy to read back over the phone.
            vocab = ("amber anchor apple arrow autumn basin beacon birch bishop "
                     "bramble bridge bronze canyon cedar cinder cobalt copper coral "
                     "cotton crimson crystal dagger damson delta ember falcon fern "
                     "flint forest garnet gentle glacier granite harbour hazel heron "
                     "hollow indigo ivory jasper jetty kettle lantern lattice linen "
                     "marble meadow mercy mirror mortar nectar nimbus orchard osprey "
                     "pebble pewter pillar plover quarry quiver ravine ribbon rowan "
                     "saffron sandal sapphire shadow silver sorrel spruce stellar "
                     "summit thistle thunder timber topaz tundra velvet vessel "
                     "walnut willow window winter yonder zenith").split()
            n = max(3, min(int(words), 10))
            picked = [secrets.choice(vocab) for _ in range(n)]
            pw = "-".join(picked)
            bits = n * 6.6
        else:
            alphabet = ("abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ"
                        "23456789!@#$%^&*-_=+")
            n = max(8, min(int(length), 128))
            pw = "".join(secrets.choice(alphabet) for _ in range(n))
            bits = n * 5.9
        return ToolResult(True, f"{pw}\n\n  about {bits:.0f} bits of entropy"
                                f" -- {'very strong' if bits >= 70 else 'strong' if bits >= 50 else 'weak'}"
                                f"\n  (not stored anywhere; copy it now)")
