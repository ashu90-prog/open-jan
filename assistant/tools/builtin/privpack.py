"""Privacy and tidiness: what this machine is telling the world, and cleaning up."""

from __future__ import annotations

import asyncio
import json
import os
import re
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult
from ...kernel.shellsafe import ps_literal, ps_path

STR = {"type": "string"}
INT = {"type": "integer"}
NUM = {"type": "number"}
BOOL = {"type": "boolean"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


async def _ps(script: str, timeout: float = 90.0) -> tuple[bool, str]:
    try:
        proc = await asyncio.create_subprocess_exec(
            "powershell", "-NoProfile", "-NonInteractive", "-Command", script,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return (proc.returncode == 0), (out or b"").decode("utf-8", "replace").strip()
    except Exception as e:
        return False, str(e)


def register_priv(reg: Registry, ctx) -> None:
    HOME = Path.home()
    cfg = ctx.cfg

    @reg.tool("strip_metadata",
              "Remove the hidden information in a photograph -- where and when it was "
              "taken, and on what -- before sharing it. Writes a clean copy.",
              _obj({"path": STR, "out": STR}, ["path"]), Tier.WRITE)
    async def strip_metadata(path: str, out: str = "") -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")

        def _do():
            from PIL import Image
            with Image.open(p) as im:
                exif = getattr(im, "_getexif", lambda: None)() or {}
                had = len(exif)
                gps = any(k == 34853 for k in exif)
                clean = Image.new(im.mode, im.size)
                clean.putdata(list(im.getdata()))
                dest = Path(out) if out else p.with_name(f"{p.stem}-clean{p.suffix}")
                clean.save(dest)
                return had, gps, dest

        try:
            had, gps, dest = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not process it: {e}")
        note = ("  It contained GPS coordinates -- the exact place it was taken."
                if gps else "")
        return ToolResult(True, f"{had} metadata field(s) removed -> {dest}"
                          + (f"\n{note}" if note else "")
                          + "\n  The original still has them.")

    @reg.tool("photo_metadata",
              "What a photograph reveals: when, where and on what it was taken. Check "
              "before sharing.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    def photo_metadata(path: str) -> ToolResult:
        from PIL import Image, ExifTags
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            with Image.open(p) as im:
                exif = getattr(im, "_getexif", lambda: None)() or {}
        except Exception as e:
            return ToolResult(False, f"could not read it: {e}")
        if not exif:
            return ToolResult(True, f"{p.name} carries no metadata -- "
                                    f"nothing to reveal.")
        named = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
        body = [f"{p.name} reveals:"]
        for key in ("DateTimeOriginal", "Make", "Model", "LensModel", "Software",
                    "Artist", "Copyright"):
            if key in named:
                body.append(f"  {key}: {str(named[key])[:70]}")
        gps = named.get("GPSInfo")
        if gps:
            def _deg(vals):
                try:
                    d, m, s = [float(x) for x in vals]
                    return d + m / 60 + s / 3600
                except Exception:
                    return None
            lat = _deg(gps.get(2, ())) if 2 in gps else None
            lon = _deg(gps.get(4, ())) if 4 in gps else None
            if lat and lon:
                if str(gps.get(1, "N")).upper().startswith("S"):
                    lat = -lat
                if str(gps.get(3, "E")).upper().startswith("W"):
                    lon = -lon
                body.append(f"  LOCATION: {lat:.5f}, {lon:.5f}  "
                            f"<- the exact place it was taken")
                body.append(f"    https://www.openstreetmap.org/"
                            f"?mlat={lat:.5f}&mlon={lon:.5f}#map=16/{lat:.5f}/{lon:.5f}")
        body.append(f"\n  {len(exif)} field(s) in all. "
                    f"strip_metadata makes a clean copy.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("browser_data_size",
              "How much space each browser's cache and profile is taking, without "
              "touching any of it.",
              _obj({}), Tier.SAFE)
    async def browser_data_size() -> ToolResult:
        roots = {
            "Brave": HOME / "AppData/Local/BraveSoftware/Brave-Browser/User Data",
            "Chrome": HOME / "AppData/Local/Google/Chrome/User Data",
            "Edge": HOME / "AppData/Local/Microsoft/Edge/User Data",
            "Firefox": HOME / "AppData/Local/Mozilla/Firefox/Profiles",
        }

        def _size(root: Path) -> tuple[int, int]:
            total = files = 0
            try:
                for f in root.rglob("*"):
                    try:
                        if f.is_file():
                            total += f.stat().st_size
                            files += 1
                    except OSError:
                        pass
            except OSError:
                pass
            return total, files

        rows = []
        for name, root in roots.items():
            if not root.is_dir():
                continue
            total, files = await asyncio.to_thread(_size, root)
            rows.append((total, files, name, root))
        if not rows:
            return ToolResult(True, "no browser profiles found in the usual places.")
        rows.sort(reverse=True)
        body = [f"{len(rows)} browser(s):"]
        for total, files, name, root in rows:
            body.append(f"  {total / 1024**3:6.2f} GB  {files:>8,} files  {name}")
        body.append(f"\ntotal {sum(r[0] for r in rows) / 1024**3:.2f} GB")
        body.append("Clearing a cache is done from inside the browser -- "
                    "deleting these files while it runs corrupts the profile.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("recent_activity",
              "What this machine shows about recent use -- recent documents and jump "
              "lists. For knowing what a guest would see.",
              _obj({"limit": INT}), Tier.SAFE)
    def recent_activity(limit: int = 25) -> ToolResult:
        recent = HOME / "AppData/Roaming/Microsoft/Windows/Recent"
        if not recent.is_dir():
            return ToolResult(True, "no recent-items folder.")
        rows = []
        for p in recent.glob("*.lnk"):
            try:
                rows.append((p.stat().st_mtime, p.stem))
            except OSError:
                continue
        if not rows:
            return ToolResult(True, "nothing in the recent-items list.")
        rows.sort(reverse=True)
        n = max(1, min(int(limit), 100))
        body = [f"{len(rows)} recent item(s) Windows is remembering:"]
        for mtime, name in rows[:n]:
            body.append(f"  {datetime.fromtimestamp(mtime):%d %b %H:%M}  "
                        f"{name[:62]}")
        body.append("\nThese appear in File Explorer and jump lists. "
                    "Windows Settings > Personalisation > Start turns them off.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("whats_phoning_home",
              "Which programs currently have connections open to the internet, and where "
              "to. For noticing something you did not expect.",
              _obj({"limit": INT}), Tier.SAFE)
    async def whats_phoning_home(limit: int = 25) -> ToolResult:
        def _scan():
            import psutil
            rows: dict[str, set] = {}
            for c in psutil.net_connections(kind="inet"):
                if c.status != "ESTABLISHED" or not c.raddr:
                    continue
                ip = c.raddr.ip
                if ip.startswith(("127.", "::1", "192.168.", "10.")):
                    continue
                name = "?"
                try:
                    name = psutil.Process(c.pid).name() if c.pid else "?"
                except Exception:
                    pass
                rows.setdefault(name, set()).add(f"{ip}:{c.raddr.port}")
            return rows

        try:
            rows = await asyncio.to_thread(_scan)
        except Exception as e:
            return ToolResult(False, f"could not read the connections: {e} "
                                     f"(this often needs administrator rights).")
        if not rows:
            return ToolResult(True, "nothing has an open internet connection "
                                    "right now.")
        n = max(1, min(int(limit), 60))
        body = [f"{len(rows)} program(s) with open connections:"]
        for name, addrs in sorted(rows.items(), key=lambda kv: -len(kv[1]))[:n]:
            body.append(f"  {name:<26} {len(addrs)} connection(s)")
            for a in sorted(addrs)[:3]:
                body.append(f"      {a}")
        return ToolResult(True, "\n".join(body))

    @reg.tool("shred_file",
              "Overwrite a file before deleting it, so it cannot be recovered. Use only "
              "when that is genuinely wanted -- it cannot be undone.",
              _obj({"path": STR, "passes": INT}, ["path"]), Tier.DANGEROUS)
    async def shred_file(path: str, passes: int = 1) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        if not _in_documents(p):
            return ToolResult(False, f"{p} is outside Documents and Desktop. "
                                     f"Shredding is irreversible, so it is "
                                     f"confined to the same places writing is.")
        size = p.stat().st_size
        n = max(1, min(int(passes), 3))

        def _do():
            with open(p, "r+b") as fh:
                for _ in range(n):
                    fh.seek(0)
                    remaining = size
                    while remaining > 0:
                        block = os.urandom(min(1 << 20, remaining))
                        fh.write(block)
                        remaining -= len(block)
                    fh.flush()
                    os.fsync(fh.fileno())
            p.unlink()

        try:
            await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not shred it: {e}")
        return ToolResult(True, f"{p.name} ({size:,} bytes) overwritten {n} time(s) "
                                f"and deleted. It is not in the recycle bin and "
                                f"cannot be recovered.\n"
                                f"  Note: on an SSD, wear levelling means the old "
                                f"blocks may still exist physically. For real "
                                f"certainty, encryption is the answer, not "
                                f"overwriting.")

    def _in_documents(p: Path) -> bool:
        try:
            rp = p.resolve()
        except OSError:
            return False
        for root in (HOME / "Documents", HOME / "Desktop", HOME / "Downloads"):
            try:
                rp.relative_to(root.resolve())
                return True
            except ValueError:
                continue
        return False

    @reg.tool("check_file_safety",
              "Look at a downloaded file before opening it: what it really is, whether "
              "its extension matches, and whether Windows marked it as from the internet.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    async def check_file_safety(path: str) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        head = p.read_bytes()[:16]
        sigs = [(b"MZ", "a Windows program or library"),
                (b"PK\x03\x04", "a zip archive (also docx, xlsx, jar, apk)"),
                (b"%PDF", "a PDF"),
                (b"\x89PNG", "a PNG image"),
                (b"\xff\xd8\xff", "a JPEG image"),
                (b"GIF8", "a GIF image"),
                (b"\x1f\x8b", "a gzip archive"),
                (b"Rar!", "a RAR archive"),
                (b"7z\xbc\xaf", "a 7-zip archive"),
                (b"\x00\x00\x00", "an MP4 or similar container")]
        actual = next((desc for sig, desc in sigs if head.startswith(sig)),
                      "plain text or something unrecognised")
        suffix = p.suffix.lower()
        body = [f"{p.name}  ({p.stat().st_size:,} bytes)",
                f"  extension says: {suffix or '(none)'}",
                f"  contents are:   {actual}"]
        # A mismatch between the two is the oldest trick there is.
        mismatch = (
            (suffix in (".jpg", ".jpeg", ".png", ".pdf", ".txt", ".docx")
             and head.startswith(b"MZ"))
            or (suffix == ".pdf" and not head.startswith(b"%PDF"))
            or (suffix in (".png",) and not head.startswith(b"\x89PNG")))
        if mismatch:
            body.append("  MISMATCH: the contents do not match the extension. "
                        "A program disguised as a document is the oldest trick "
                        "there is -- do not open it.")
        # Windows marks downloads with a stream saying where they came from.
        ok, out = await _ps(f"Get-Content -LiteralPath {ps_path(p)} "
                            f"-Stream Zone.Identifier -ErrorAction SilentlyContinue")
        if ok and out.strip():
            zone = re.search(r"ZoneId=(\d)", out)
            host = re.search(r"HostUrl=(.+)", out)
            body.append("  marked as downloaded from the internet"
                        + (f" (zone {zone.group(1)})" if zone else ""))
            if host:
                body.append(f"      from: {host.group(1).strip()[:90]}")
        else:
            body.append("  no internet-download mark (local, or it was cleared)")
        if suffix in (".exe", ".msi", ".bat", ".cmd", ".ps1", ".scr", ".vbs",
                      ".js", ".jar"):
            body.append(f"  {suffix} files can run code. Only open it if you "
                        f"know what it is and where it came from.")
        return ToolResult(not mismatch, "\n".join(body))

    @reg.tool("privacy_checkup",
              "A look over the privacy settings that matter most, with what each one is "
              "currently set to.",
              _obj({}), Tier.SAFE)
    async def privacy_checkup() -> ToolResult:
        checks = [
            ("advertising id",
             r"HKCU:\Software\Microsoft\Windows\CurrentVersion\AdvertisingInfo",
             "Enabled", 0),
            ("app launch tracking",
             r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
             "Start_TrackProgs", 0),
            ("recent documents",
             r"HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced",
             "Start_TrackDocs", 0),
        ]
        body = []
        for label, key, name, want in checks:
            ok, out = await _ps(
                f"(Get-ItemProperty -Path {ps_literal(key)} -Name {ps_literal(name)} "
                f"-ErrorAction SilentlyContinue).{name}")
            val = out.strip()
            if not ok or not val:
                body.append(f"  {label:<24} not set (Windows default)")
                continue
            good = val == str(want)
            body.append(f"  {label:<24} {val}"
                        + ("" if good else "   <- on; turn off in Settings > Privacy"))
        loc_key = ("HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion"
                   "\\CapabilityAccessManager\\ConsentStore\\location")
        ok, loc = await _ps(
            f"(Get-ItemProperty -Path {ps_literal(loc_key)} -Name Value "
            f"-ErrorAction SilentlyContinue).Value")
        if ok and loc.strip():
            body.append(f"  {'location access':<24} {loc.strip()}")
        body.append("\nThese are the settings that leak the most. "
                    "Jan cannot change them safely without administrator "
                    "rights, so it reports rather than edits.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("find_personal_files",
              "Find files whose names suggest they hold personal information -- "
              "passwords, bank, aadhaar, passport -- so you know where they are.",
              _obj({"where": STR}), Tier.SAFE)
    async def find_personal_files(where: str = "") -> ToolResult:
        root = Path(where) if where else HOME
        if not root.is_dir():
            return ToolResult(False, f"no such folder: {root}")
        words = ("password", "passwd", "bank", "aadhaar", "aadhar", "pan-card",
                 "pancard", "passport", "licence", "license", "statement",
                 "salary", "payslip", "tax", "insurance", "medical", "secret",
                 "private", "confidential", "backup-codes", "recovery")
        skip = {".git", "node_modules", "__pycache__", ".venv", "AppData",
                "Windows", "Program Files"}

        def _scan():
            hits = []
            for dirpath, dirnames, filenames in os.walk(root):
                dirnames[:] = [d for d in dirnames if d not in skip]
                for f in filenames:
                    low = f.lower()
                    for w in words:
                        if w in low:
                            p = Path(dirpath) / f
                            try:
                                hits.append((w, p, p.stat().st_size))
                            except OSError:
                                pass
                            break
                if len(hits) > 400:
                    return hits
            return hits

        hits = await asyncio.to_thread(_scan)
        if not hits:
            return ToolResult(True, f"no files under {root} have names "
                                    f"suggesting personal information.")
        by_word = Counter(w for w, _p, _s in hits)
        body = [f"{len(hits)} file(s) with telling names under {root}:"]
        for w, p, size in hits[:30]:
            body.append(f"  [{w}] {str(p)[:88]}  ({size / 1024:.0f} KB)")
        if len(hits) > 30:
            body.append(f"  ... and {len(hits) - 30} more")
        body.append("\nby kind: " + ", ".join(f"{k} ({v})"
                                              for k, v in by_word.most_common(8)))
        body.append("This goes by file name only -- it has not read any of them.")
        return ToolResult(True, "\n".join(body))

    @reg.tool("secure_note",
              "Keep a short private note encrypted with a passphrase. Jan never stores "
              "the passphrase, so losing it means losing the note.",
              _obj({"name": STR, "text": STR, "passphrase": STR, "read": BOOL},
                   ["name", "passphrase"]), Tier.WRITE)
    def secure_note(name: str, passphrase: str, text: str = "",
                    read: bool = False) -> ToolResult:
        import hashlib
        import hmac
        d = Path(str(cfg.get("paths.logs"))).parent / "state" / "notes"
        d.mkdir(parents=True, exist_ok=True)
        f = d / (re.sub(r"[^A-Za-z0-9_-]", "_", name)[:60] + ".bin")

        def _key(salt: bytes) -> bytes:
            # A slow derivation, so guessing the passphrase is expensive.
            return hashlib.pbkdf2_hmac("sha256", passphrase.encode(), salt,
                                       200_000, dklen=32)

        if read or not text:
            if not f.is_file():
                have = [p.stem for p in d.glob("*.bin")]
                return ToolResult(False, f"no note called {name!r}."
                                  + (f" Have: {', '.join(have)}" if have else ""))
            blob = f.read_bytes()
            if blob.startswith(b"JAN2"):
                from ...caps.core import Bad
                from ...caps.security import decrypt_text
                try:
                    return ToolResult(True, decrypt_text(blob[4:].decode(), passphrase))
                except Bad as e:
                    return ToolResult(False, str(e))
            # Notes from before December 2026 used a cipher of our own; still readable.
            salt, tag, body = blob[:16], blob[16:48], blob[48:]
            key = _key(salt)
            stream = b""
            counter = 0
            while len(stream) < len(body):
                stream += hashlib.sha256(key + counter.to_bytes(8, "big")).digest()
                counter += 1
            plain = bytes(a ^ b for a, b in zip(body, stream))
            if not hmac.compare_digest(hmac.new(key, plain, "sha256").digest(), tag):
                return ToolResult(False, "that passphrase does not open this note.")
            return ToolResult(True, plain.decode("utf-8", "replace"))
        from ...caps.core import Bad
        from ...caps.security import encrypt_text
        try:
            f.write_bytes(b"JAN2" + encrypt_text(text, passphrase).encode())
        except Bad as e:
            return ToolResult(False, str(e))
        plain = text
        return ToolResult(True, f"saved {name!r} encrypted ({len(plain)} characters)."
                                f"\n  The passphrase is not stored anywhere. "
                                f"Without it the note cannot be read.")

    @reg.tool("list_secure_notes", "Which encrypted notes exist (names only).",
              _obj({}), Tier.SAFE)
    def list_secure_notes() -> ToolResult:
        d = Path(str(cfg.get("paths.logs"))).parent / "state" / "notes"
        if not d.is_dir():
            return ToolResult(True, "no encrypted notes.")
        rows = sorted(d.glob("*.bin"))
        if not rows:
            return ToolResult(True, "no encrypted notes.")
        return ToolResult(True, f"{len(rows)} encrypted note(s):\n" + "\n".join(
            f"  {p.stem:<30} {p.stat().st_size:,} bytes  "
            f"{datetime.fromtimestamp(p.stat().st_mtime):%Y-%m-%d}"
            for p in rows))
