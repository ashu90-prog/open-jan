"""Each picture, sound, video, PDF and Office ability on several awkward files.

    python tests/test_media.py image|audio|video|pdf|office [share, like 1/3]

A result file that does not open again is a failure; a clear refusal is fine.
"""
import faulthandler
import inspect
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import warnings
from pathlib import Path

warnings.filterwarnings("ignore")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from assistant.caps import catalogue, core      # noqa: E402

KINDS = {"image": {".png", ".jpg", ".gif", ".webp", ".bmp"}, "audio": {".wav", ".mp3", ".m4a", ".flac", ".ogg"},
         "video": {".mp4", ".mkv", ".mov", ".webm"}, "pdf": {".pdf"}, "office": {".xlsx", ".docx", ".pptx"}}
SKIP = {"record_screen", "record_gif", "record_microphone", "scrolling_picture", "screenshots_timed", "screen_measure"}


def film(path: Path, seconds: float = 0, size=(320, 240), rate=15, codec="libx264", tones=(), sr=44100, black=False) -> None:
    """A test clip made with the same library Jan uses: moving squares and plain tones."""
    import av
    import numpy as np
    with av.open(str(path), "w") as box:
        v = None
        if seconds:
            v = box.add_stream(codec, rate=rate)
            v.width, v.height, v.pix_fmt = *size, "yuv420p"
        snd = None
        if tones:
            c = {".wav": "pcm_s16le", ".mp3": "libmp3lame"}.get(path.suffix, "aac")
            snd = box.add_stream(c, rate=sr, layout="stereo" if len(tones) == 2 else "mono")
        for i in range(int(seconds * rate)):
            im = np.zeros((size[1], size[0], 3), "uint8")
            if not black:
                im[:, :, 1] = np.linspace(0, 200, size[0], dtype="uint8")
                x = i * 5 % max(1, size[0] - 40)
                im[20:60, x:x + 40] = (250, 80, 40)
            for pk in v.encode(av.VideoFrame.from_ndarray(im, format="rgb24")):
                box.mux(pk)
        if v:
            box.mux(v.encode())
        if snd:
            n = int(sr * tones[0][1])
            t = np.arange(n) / sr
            w = np.concatenate([[(np.sin(6.2832 * hz * t) * 9000).astype("int16")] for hz, _ in tones])
            for k in range(0, n, 1024):
                part = np.ascontiguousarray(w[:, k:k + 1024].T.reshape(1, -1))
                f = av.AudioFrame.from_ndarray(part, format="s16", layout="stereo" if len(tones) == 2 else "mono")
                f.sample_rate, f.pts = sr, k
                box.mux(snd.encode(f))
            box.mux(snd.encode())


def files(kind: str, d: Path) -> list[Path]:
    from PIL import Image, ImageDraw
    if kind == "image":
        im = Image.effect_mandelbrot((640, 420), (-2, -1.2, 1, 1.2), 60).convert("RGB")
        ImageDraw.Draw(im).ellipse((200, 100, 400, 300), fill=(220, 40, 60))
        im.save(d / "photo.jpg")
        a = im.convert("RGBA").resize((300, 200))
        a.putalpha(Image.linear_gradient("L").resize((300, 200)))
        a.save(d / "see through.png")
        im.convert("L").save(d / "grey.png")
        im.resize((7, 9)).save(d / "tiny.png")
        im.convert("P").save(d / "पैलेट चित्र.gif")
        im.convert("CMYK").save(d / "print.jpg")
        bad = d / "damaged.png"
        bad.write_bytes((d / "grey.png").read_bytes()[:200])
        return [d / n for n in ("photo.jpg", "see through.png", "grey.png", "tiny.png", "पैलेट चित्र.gif", "print.jpg", "damaged.png")]
    if kind == "audio":
        film(d / "mono.wav", tones=[(440, 4)])
        film(d / "stereo.mp3", tones=[(300, 3), (500, 3)])
        film(d / "blip.wav", tones=[(600, 0.2)])
        film(d / "silent.wav", tones=[(0, 3)])
        film(d / "गाना नोट.m4a", tones=[(200, 5)], sr=22050)
        (d / "damaged.mp3").write_bytes(b"not sound at all" * 50)
        return [d / n for n in ("mono.wav", "stereo.mp3", "blip.wav", "silent.wav", "गाना नोट.m4a", "damaged.mp3")]
    if kind == "video":
        film(d / "normal.mp4", 3, tones=[(440, 3)])
        film(d / "no sound.mp4", 3)
        film(d / "सीधा वीडियो.mp4", 2, (180, 320), 24, tones=[(440, 2)])
        film(d / "short.mkv", 1, (160, 120), 10, black=True)
        film(d / "old.mov", 2, (322, 242), 10, "mpeg4")
        (d / "damaged.mp4").write_bytes(b"\0\0\0\x18ftypmp42" + b"x" * 500)
        return [d / n for n in ("normal.mp4", "no sound.mp4", "सीधा वीडियो.mp4", "short.mkv", "old.mov", "damaged.mp4")]
    if kind == "pdf":
        from pypdf import PdfReader, PdfWriter
        page = "Chapter {}: Water\nTotal 1,250 rupees\nmail me at someone@example.com\n" + "Water is wet. " * 30
        core.CAPS["text_to_pdf"].fn(text=page.format(1), title="One", out=str(d / "one.pdf"))
        def many(name, n, sideways=False, password=""):
            w = PdfWriter()
            for k in range(n):
                tmp = d / "part.pdf"
                core.CAPS["text_to_pdf"].fn(text=page.format(k + 1), title="", out=str(tmp))
                w.append(PdfReader(str(tmp)))
            if sideways:
                for q in w.pages:
                    q.rotate(90)
            if password:
                w.encrypt(password)
            w.write(str(d / name))
        many("पांच पन्ने.pdf", 5)
        many("sideways.pdf", 3, True)
        many("locked.pdf", 2, password="abcd")
        im = Image.new("RGB", (600, 850), "white")
        ImageDraw.Draw(im).text((60, 80), "Scanned words here", fill="black", font_size=40)
        im.save(d / "scan.pdf", save_all=True, append_images=[im])
        (d / "damaged.pdf").write_bytes((d / "one.pdf").read_bytes()[:300])
        return [d / n for n in ("one.pdf", "पांच पन्ने.pdf", "sideways.pdf", "scan.pdf", "locked.pdf", "damaged.pdf")]
    if kind == "office":
        import openpyxl
        def sheet(name, rows):
            w = openpyxl.Workbook()
            for r in rows:
                w.active.append(r)
            w.save(d / name)
        sheet("sales.xlsx", [["name", "city", "amount"], ["Asha", "Delhi", 10], ["Bo", "Pune", None], ["Asha", "Delhi", 10]])
        sheet("empty.xlsx", [])
        sheet("one row.xlsx", [["item", "n"], ["pen", 1]])
        sheet("हिंदी.xlsx", [["नाम", "अंक"], ["आशा", 90], ["रवि", 75]])
        word, deck = core.CAPS["make_word_document"].fn, core.CAPS["make_presentation"].fn
        word(text="# Report\n\nDear {name}, water is wet.\n\n- one\n- two", out=str(d / "report.docx"))
        word(text="# रिपोर्ट\n\nपानी गीला है।", out=str(d / "हिंदी.docx"))
        word(text="x", out=str(d / "tiny.docx"))
        word(text="long line " * 3000, out=str(d / "long.docx"))
        for n, t in (("talk", "# Hello\n- one\n- two\n# End\n- bye"), ("एक", "# नमस्ते\n- पानी"), ("one", "# Only"), ("many", "\n".join(f"# Slide {i}\n- a" for i in range(30)))):
            deck(outline=t, out=str(d / f"{n}.pptx"))
        for e in ("xlsx", "docx", "pptx"):
            (d / f"damaged.{e}").write_bytes(b"PK\x03\x04 broken")
        return sorted(q for q in d.iterdir())
    return []


def opens(p: Path) -> str:
    """Empty when the file is sound, else what is wrong with it."""
    e = p.suffix.lower()
    try:
        if p.stat().st_size == 0:
            return "empty file"
        if e in KINDS["image"] or e == ".ico":
            from PIL import Image
            with Image.open(p) as im:
                im.load()
        elif e == ".pdf":
            from pypdf import PdfReader
            x = PdfReader(str(p))
            if not x.is_encrypted and not len(x.pages):
                return "no pages"
        elif e in KINDS["audio"] | KINDS["video"]:
            import av
            with av.open(str(p)) as x:
                if next(x.decode(x.streams.video[0] if e in KINDS["video"] and x.streams.video else x.streams.audio[0]), None) is None:
                    return "nothing plays"
        elif e == ".xlsx":
            import openpyxl
            openpyxl.load_workbook(p).close()
        elif e == ".docx":
            assert core.CAPS["word_to_markdown"].fn(path=str(p)) is not None
        elif e == ".pptx":
            assert core.CAPS["read_pptx"].fn(path=str(p))
    except Exception as x:
        return f"{type(x).__name__}: {x}"
    return ""


def main() -> int:
    kind = sys.argv[1]
    i, n = map(int, sys.argv[2].split("/")) if len(sys.argv) > 2 else (1, 1)
    tmp = Path(tempfile.mkdtemp(prefix=f"jan-{kind}-"))
    os.chdir(tmp)
    shelf: dict = {}
    reg = types.SimpleNamespace(_tools=shelf, add=lambda t: shelf.__setitem__(t.name, t.handler))
    catalogue.register_caps(reg, types.SimpleNamespace(cfg={"paths.logs": str(tmp / "logs")}))
    (tmp / "in").mkdir()
    src = files(kind, tmp / "in")
    caps = []
    for name, c in core.CAPS.items():
        if name in SKIP or c.tier not in ("safe", "write") or c.group in core.ONLINE or c.want is None:
            continue
        if any(callable(v) for v in c.ex.values()) and ("path" in c.ex or "first" in c.ex) and callable(c.ex.get("path", c.ex.get("first"))):
            caps.append((name, c))
    ran = bad = calm = 0
    core.TRIAL.on = True
    for name, c in caps:
        key = "path" if "path" in c.ex else "first"
        try:
            ex = {k: v() if callable(v) else v for k, v in c.ex.items()}
        except Exception as e:
            continue
        if Path(str(ex[key])).suffix.lower() not in KINDS[kind]:
            continue
        if hash_(name) % n != i - 1:
            continue
        for f in src:
            if kind == "office" and f.suffix != Path(str(ex[key])).suffix:
                continue
            ran += 1
            box = tmp / f"{name}-{ran}"
            box.mkdir()
            shutil.copy2(f, box / f.name)
            args = {k: v for k, v in ex.items() if k not in ("_", "out")} | {key: str(box / f.name)}
            got: dict = {}

            def go():
                core.TRIAL.on = True
                try:
                    r = shelf[name](**args)
                    got.update(ok=r.ok, text=str(r.content))
                except BaseException as e:
                    got.update(ok=False, text=f"CRASH {type(e).__name__}: {e}")
            t0 = time.time()
            faulthandler.dump_traceback_later(75, exit=True)
            t = threading.Thread(target=go, daemon=True)
            t.start()
            t.join(40)
            if t.is_alive():
                bad += 1
                print(f"  FAIL {name} on {f.name}: still running after 40 s")
                continue
            made = [p for p in box.rglob("*") if p.is_file() and p.name != f.name]
            broken = [f"{p.name}: {w}" for p in made if (w := opens(p))]
            text = got["text"]
            vague = "I could not read that input" in text or text.startswith("CRASH") or "Traceback" in text
            if not got["ok"]:
                calm += not vague
            if vague or broken and got["ok"] or not got["ok"] and f.name not in ("damaged" + f.suffix, "locked.pdf", "tiny.png", "blip.wav", "silent.wav", "short.mkv", "print.jpg", "empty" + f.suffix):
                bad += 1
                print(f"  {'FAIL' if vague or broken else 'LOOK'} {name} on {f.name} ({time.time() - t0:.0f}s): {(broken or [text])[0][:230]}", flush=True)
            shutil.rmtree(box, ignore_errors=True)
    print(f"{kind}: {ran} cases, {bad} to look at, {calm} clear refusals")
    sys.stdout.flush()
    os._exit(1 if bad else 0)


def hash_(s: str) -> int:
    return sum(s.encode()) * 31 % 9973


if __name__ == "__main__":
    main()
