"""Documents and media files: PDFs, spreadsheets, audio, and reading pictures."""

from __future__ import annotations

import asyncio
import base64
import json
import re
import subprocess
import time
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}
ARR = {"type": "array", "items": STR}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def register_docs(reg: Registry, ctx) -> None:
    cfg = ctx.cfg
    HOME = Path.home()

    # ---------------- PDFs ----------------------------------------------
    @reg.tool("merge_pdfs",
              "Join several PDFs into one, in the order given, or every PDF in a folder "
              "in name order.",
              _obj({"files": ARR, "folder": STR, "out": STR}), Tier.WRITE)
    async def merge_pdfs(files: list | None = None, folder: str = "",
                         out: str = "") -> ToolResult:
        try:
            from pypdf import PdfWriter, PdfReader
        except ImportError:
            return ToolResult(False, "pypdf is not installed.")
        paths: list[Path] = []
        if files:
            paths = [Path(str(f)) for f in files]
        elif folder:
            d = Path(folder)
            if not d.is_dir():
                return ToolResult(False, f"no such folder: {d}")
            paths = sorted(d.glob("*.pdf"))
        if not paths:
            return ToolResult(False, "give files, or a folder containing PDFs.")
        missing = [p for p in paths if not p.is_file()]
        if missing:
            return ToolResult(False, f"not found: {', '.join(p.name for p in missing)}")
        dest = Path(out) if out else paths[0].with_name("merged.pdf")

        def _do():
            w = PdfWriter()
            counts = []
            for p in paths:
                r = PdfReader(str(p))
                counts.append((p.name, len(r.pages)))
                for page in r.pages:
                    w.add_page(page)
            with open(dest, "wb") as fh:
                w.write(fh)
            return counts

        try:
            counts = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not merge: {e}")
        total = sum(n for _f, n in counts)
        return ToolResult(True, f"{len(paths)} PDF(s), {total} pages -> {dest} "
                                f"({dest.stat().st_size / 1024:.0f} KB)\n"
                          + "\n".join(f"  {f}  ({n} pages)" for f, n in counts[:12]))

    @reg.tool("split_pdf",
              "Take pages out of a PDF: a range like '1-5', single pages, or every page "
              "as its own file.",
              _obj({"path": STR, "pages": STR, "each": BOOL, "out": STR}, ["path"]),
              Tier.WRITE)
    async def split_pdf(path: str, pages: str = "", each: bool = False,
                        out: str = "") -> ToolResult:
        try:
            from pypdf import PdfReader, PdfWriter
        except ImportError:
            return ToolResult(False, "pypdf is not installed.")
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")

        def _do():
            r = PdfReader(str(p))
            n = len(r.pages)
            made = []
            if each:
                d = Path(out) if out else p.with_suffix("")
                d.mkdir(parents=True, exist_ok=True)
                for i, page in enumerate(r.pages, 1):
                    w = PdfWriter()
                    w.add_page(page)
                    q = d / f"{p.stem}-p{i:03d}.pdf"
                    with open(q, "wb") as fh:
                        w.write(fh)
                    made.append(q)
                return n, made
            wanted: list[int] = []
            for part in (pages or "").replace(" ", "").split(","):
                if not part:
                    continue
                if "-" in part:
                    a, b = part.split("-", 1)
                    wanted += list(range(int(a), int(b) + 1))
                else:
                    wanted.append(int(part))
            wanted = [i for i in wanted if 1 <= i <= n]
            if not wanted:
                return n, []
            w = PdfWriter()
            for i in wanted:
                w.add_page(r.pages[i - 1])
            q = Path(out) if out else p.with_name(f"{p.stem}-pages.pdf")
            with open(q, "wb") as fh:
                w.write(fh)
            made.append(q)
            return n, made

        try:
            total, made = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not split it: {e}")
        if not made:
            return ToolResult(False, f"no valid pages chosen. The PDF has "
                                     f"{total} page(s).")
        return ToolResult(True, f"{p.name} has {total} page(s); wrote "
                                f"{len(made)} file(s):\n"
                          + "\n".join(f"  {q}" for q in made[:12]))

    @reg.tool("pdf_text_search",
              "Find a phrase inside a PDF and say which pages it is on.",
              _obj({"path": STR, "find": STR}, ["path", "find"]), Tier.SAFE)
    async def pdf_text_search(path: str, find: str) -> ToolResult:
        try:
            from pypdf import PdfReader
        except ImportError:
            return ToolResult(False, "pypdf is not installed.")
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")

        def _do():
            r = PdfReader(str(p))
            hits = []
            for i, page in enumerate(r.pages, 1):
                try:
                    text = page.extract_text() or ""
                except Exception:
                    continue
                low = text.lower()
                if find.lower() in low:
                    at = low.index(find.lower())
                    snippet = re.sub(r"\s+", " ",
                                     text[max(0, at - 70):at + 90]).strip()
                    hits.append((i, snippet))
            return len(r.pages), hits

        total, hits = await asyncio.to_thread(_do)
        if not hits:
            return ToolResult(False, f"{find!r} is not in {p.name} "
                                     f"({total} pages searched). A scanned PDF "
                                     f"has no text layer -- try read_image_text.")
        return ToolResult(True, f"{find!r} on {len(hits)} of {total} page(s):\n"
                          + "\n".join(f"  p{i}: ...{s}..." for i, s in hits[:12]))

    # ---------------- spreadsheets ---------------------------------------
    @reg.tool("write_spreadsheet",
              "Make an Excel file from rows of data -- CSV text or JSON records.",
              _obj({"data": STR, "out": STR, "sheet": STR}, ["data"]), Tier.WRITE)
    async def write_spreadsheet(data: str, out: str = "",
                                sheet: str = "Sheet1") -> ToolResult:
        try:
            from openpyxl import Workbook
        except ImportError:
            return ToolResult(False, "openpyxl is not installed.")
        rows: list[list] = []
        stripped = data.strip()
        if stripped.startswith(("[", "{")):
            try:
                parsed = json.loads(stripped)
                if isinstance(parsed, dict):
                    parsed = [parsed]
                cols: list[str] = []
                for r in parsed:
                    for k in r:
                        if k not in cols:
                            cols.append(k)
                rows = [cols] + [[r.get(c, "") for c in cols] for r in parsed]
            except Exception as e:
                return ToolResult(False, f"not valid JSON: {e}")
        else:
            import csv
            import io
            rows = [r for r in csv.reader(io.StringIO(stripped)) if r]
        if not rows:
            return ToolResult(False, "no rows to write.")
        dest = Path(out) if out else HOME / "Documents" / \
            f"jan-{time.strftime('%Y%m%d-%H%M')}.xlsx"
        dest.parent.mkdir(parents=True, exist_ok=True)

        def _do():
            wb = Workbook()
            ws = wb.active
            ws.title = sheet[:31]
            for r in rows:
                ws.append(list(r))
            # Make the columns wide enough to read.
            for i, _c in enumerate(rows[0], 1):
                width = max(len(str(r[i - 1])) if i - 1 < len(r) else 0
                            for r in rows[:200])
                ws.column_dimensions[ws.cell(row=1, column=i).column_letter]\
                    .width = min(max(width + 2, 8), 50)
            wb.save(dest)

        try:
            await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not write it: {e}")
        return ToolResult(True, f"{len(rows) - 1} row(s), {len(rows[0])} column(s) "
                                f"-> {dest}")

    # ---------------- reading pictures ------------------------------------
    @reg.tool("read_image_text",
              "Read the text in a picture or a scanned page, using Windows' own "
              "recogniser. For screenshots, photographed notes and scans.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    async def read_image_text(path: str) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        from ...desktop import ocr
        if not ocr.available():
            return ToolResult(False, "the Windows text recogniser is not available.")
        from ...desktop.screen import Shot
        try:
            from PIL import Image
        except ImportError:
            return ToolResult(False, "Pillow is not installed.")
        # The helper reads a PNG, so convert anything else first.
        tmp = None
        target = p
        if p.suffix.lower() != ".png":
            tmp = p.with_suffix(".jan-ocr.png")
            await asyncio.to_thread(
                lambda: Image.open(p).convert("RGB").save(tmp))
            target = tmp
        try:
            def _read():
                out = subprocess.run(
                    ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
                     "-File", str(ocr.HELPER), "-Path", str(target)],
                    capture_output=True, text=True, timeout=60,
                    encoding="utf-8", errors="replace")
                return out.stdout or ""
            raw = await asyncio.to_thread(_read)
            data = json.loads(raw.strip() or "{}")
        except Exception as e:
            return ToolResult(False, f"could not read it: {e}")
        finally:
            if tmp is not None:
                try:
                    tmp.unlink(missing_ok=True)
                except OSError:
                    pass
        if not data.get("ok"):
            return ToolResult(False, f"the recogniser failed: "
                                     f"{data.get('error', 'unknown')}")
        lines = [str(l.get("text", "")).strip()
                 for l in (data.get("lines") or []) if str(l.get("text", "")).strip()]
        if not lines:
            return ToolResult(False, f"no text found in {p.name}.")
        return ToolResult(True, f"{len(lines)} line(s) of text in {p.name}:\n"
                          + "\n".join(f"  {l}" for l in lines[:120]))

    @reg.tool("speak_to_file",
              "Turn text into a spoken audio file, so it can be listened to later or "
              "sent to someone.",
              _obj({"text": STR, "out": STR}, ["text"]), Tier.WRITE)
    async def speak_to_file(text: str, out: str = "") -> ToolResult:
        from ...voice.tts import find_voice
        dest = Path(out) if out else HOME / "Documents" / \
            f"jan-speech-{time.strftime('%Y%m%d-%H%M%S')}.wav"
        dest.parent.mkdir(parents=True, exist_ok=True)
        voice = find_voice(str(cfg.get("voice.tts_voice", "en_US-amy-medium")))
        if voice is None:
            return ToolResult(False, "no speech voice is installed. "
                                     "Run: python -m assistant voice-setup")

        def _do():
            import wave
            from piper import PiperVoice
            v = PiperVoice.load(str(voice))
            with wave.open(str(dest), "wb") as wf:
                v.synthesize_wav(text, wf)

        try:
            await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not synthesise it: {e}")
        secs = 0.0
        try:
            import wave
            with wave.open(str(dest), "rb") as wf:
                secs = wf.getnframes() / wf.getframerate()
        except Exception:
            pass
        return ToolResult(True, f"{len(text)} characters -> {dest} "
                                f"({secs:.1f}s, {dest.stat().st_size // 1024} KB)")

    @reg.tool("transcribe_audio",
              "Write out what is said in an audio file, using the speech model already "
              "on this machine. Nothing is uploaded.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    async def transcribe_audio(path: str) -> ToolResult:
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        if p.suffix.lower() != ".wav":
            return ToolResult(False, f"{p.suffix} is not supported -- this reads "
                                     f".wav files. Convert it first.")

        def _do():
            import wave
            from ...voice.stt import SpeechToText
            with wave.open(str(p), "rb") as wf:
                rate = wf.getframerate()
                channels = wf.getnchannels()
                pcm = wf.readframes(wf.getnframes())
                secs = wf.getnframes() / rate
            if channels != 1:
                import numpy as np
                arr = np.frombuffer(pcm, dtype=np.int16)
                pcm = arr.reshape(-1, channels).mean(axis=1)\
                    .astype(np.int16).tobytes()
            stt = SpeechToText(engine=str(cfg.get("voice.stt_engine", "vosk")),
                               model=str(cfg.get("voice.stt_model", "")))
            return stt.transcribe(pcm, rate), secs

        try:
            text, secs = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not transcribe it: {e}")
        if not text.strip():
            return ToolResult(False, f"nothing recognisable in {p.name} "
                                     f"({secs:.0f}s of audio).")
        # Put names right, the same way spoken input is corrected.
        try:
            from ...voice.lexicon import build
            fixed = build(vault=getattr(ctx.assistant, "vault", None)).correct(text)
        except Exception:
            fixed = text
        return ToolResult(True, f"{p.name} ({secs:.0f}s):\n\n{fixed}")

    @reg.tool("audio_devices",
              "Which microphones and speakers this machine has, and which it would use.",
              _obj({}), Tier.SAFE)
    def audio_devices() -> ToolResult:
        try:
            import sounddevice as sd
        except ImportError:
            return ToolResult(False, "sounddevice is not installed.")
        try:
            devs = sd.query_devices()
            default_in, default_out = sd.default.device
        except Exception as e:
            return ToolResult(False, f"could not list audio devices: {e}")
        ins, outs = [], []
        for i, d in enumerate(devs):
            label = f"  [{i}] {d['name'][:46]}"
            if d.get("max_input_channels", 0) > 0:
                ins.append(label + ("   <- default" if i == default_in else ""))
            if d.get("max_output_channels", 0) > 0:
                outs.append(label + ("   <- default" if i == default_out else ""))
        return ToolResult(True, "microphones:\n" + "\n".join(ins[:12])
                          + "\n\nspeakers:\n" + "\n".join(outs[:12]))

    @reg.tool("markdown_to_html",
              "Turn markdown into a standalone HTML page that can be opened or sent.",
              _obj({"text": STR, "path": STR, "out": STR, "title": STR}), Tier.WRITE)
    def markdown_to_html(text: str = "", path: str = "", out: str = "",
                         title: str = "") -> ToolResult:
        if path:
            p = Path(path)
            if not p.is_file():
                return ToolResult(False, f"no such file: {p}")
            text = p.read_text(encoding="utf-8", errors="replace")
            title = title or p.stem
        if not text:
            return ToolResult(False, "give markdown text or a file.")
        from markdown_it import MarkdownIt
        body = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"]).render(text)
        page = (f"<!DOCTYPE html>\n<html><head><meta charset=\"utf-8\">"
                f"<title>{title or 'Document'}</title>\n<style>"
                f"body{{max-width:46rem;margin:3rem auto;padding:0 1rem;"
                f"font:16px/1.65 system-ui,-apple-system,Segoe UI,sans-serif;"
                f"color:#1a1a1a}}"
                f"pre{{background:#f4f4f5;padding:1rem;overflow:auto;"
                f"border-radius:6px}}code{{background:#f4f4f5;padding:.1em .3em;"
                f"border-radius:3px}}pre code{{background:none;padding:0}}"
                f"h1,h2,h3{{line-height:1.25}}hr{{border:0;border-top:1px solid #ddd}}"
                f"table{{border-collapse:collapse;margin:1rem 0}}td,th{{border:1px solid #ccc;padding:.35em .7em;text-align:left;vertical-align:top}}"
                f"th{{background:#f4f4f5}}img{{max-width:100%}}@media print{{body{{margin:0;max-width:none;font-size:11pt}}h1,h2,h3{{break-after:avoid}}tr,pre{{break-inside:avoid}}}}"
                f"a{{color:#0b65c2}}</style></head>\n<body>\n{body}\n</body></html>")
        dest = Path(out) if out else (Path(path).with_suffix(".html") if path
                                      else HOME / "Documents" / "jan-page.html")
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(page, encoding="utf-8")
        return ToolResult(True, f"-> {dest} ({len(page) // 1024 + 1} KB). "
                                f"Open it with open_with.")

    @reg.tool("file_to_base64",
              "Encode a file as base64 text, or decode base64 back into a file. For "
              "embedding small files where only text can go.",
              _obj({"path": STR, "decode_to": STR, "text": STR}), Tier.WRITE)
    def file_to_base64(path: str = "", decode_to: str = "",
                       text: str = "") -> ToolResult:
        if text and decode_to:
            dest = Path(decode_to)
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                dest.write_bytes(base64.b64decode(text, validate=True))
            except Exception as e:
                return ToolResult(False, f"that is not valid base64: {e}")
            return ToolResult(True, f"decoded {len(text)} characters -> {dest} "
                                    f"({dest.stat().st_size:,} bytes)")
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        size = p.stat().st_size
        if size > 2_000_000:
            return ToolResult(False, f"{p.name} is {size / 1024**2:.1f} MB -- too "
                                     f"big to turn into text usefully.")
        data = base64.b64encode(p.read_bytes()).decode()
        return ToolResult(True, f"{p.name} ({size:,} bytes) as base64 "
                                f"({len(data):,} characters):\n\n{data[:3000]}"
                          + ("\n... (truncated)" if len(data) > 3000 else ""))
