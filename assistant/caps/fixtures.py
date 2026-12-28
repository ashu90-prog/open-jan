"""Real files for the examples to work on, made the first time they are needed."""
import atexit
import shutil
import tempfile
import threading
from functools import lru_cache
from pathlib import Path


_LOCK = threading.RLock()


def room() -> Path:
    with _LOCK:                        # or two threads each make their own
        return _room()


@lru_cache(None)
def _room() -> Path:
    d = Path(tempfile.mkdtemp(prefix="jan-check-"))
    atexit.register(shutil.rmtree, d, ignore_errors=True)
    return d


def made(name: str):
    """A callable giving the path, so nothing is created just by importing."""
    def get():
        with _LOCK:                    # examples run in parallel
            return str(_make(name))
    return get


@lru_cache(None)
def _make(name: str) -> Path:
    p = room() / name
    if name.startswith("img"):
        from PIL import Image, ImageDraw
        im = Image.new("RGB", (320, 200), (250, 250, 250))
        d = ImageDraw.Draw(im)
        d.rectangle((60, 40, 200, 150), fill=(200, 30, 40))
        d.ellipse((180, 60, 290, 170), fill=(30, 80, 200))
        im.save(p)
    elif name.endswith(".gif"):
        from PIL import Image
        f = [Image.new("RGB", (40, 40), (i * 60, 0, 0)) for i in range(4)]
        f[0].save(p, save_all=True, append_images=f[1:], duration=100)
    elif name.endswith(".wav"):
        import numpy as np
        import soundfile as sf
        t = np.arange(16000 * 2) / 16000
        x = .4 * np.sin(2 * np.pi * 440 * t)
        x[:4000] = 0
        x[-4000:] = 0
        sf.write(p, x, 16000)
    elif name.endswith(".pdf"):
        from PIL import Image
        g = [Image.new("RGB", (300, 400), c) for c in ("white", "red", "blue")]
        g[0].save(p, save_all=True, append_images=g[1:])
    elif name == "tree":
        p.mkdir()
        (p / "a").mkdir()
        (p / "a" / "one.txt").write_text("hello jan\n", encoding="utf-8")
        (p / "two words.TXT").write_text("hello\nworld\n", encoding="utf-8")
        (p / "empty.txt").write_text("")
        (p / "big.bin").write_bytes(b"x" * 50000)
    elif name == "repo":
        import subprocess
        p.mkdir()
        g = lambda *a: subprocess.run(["git", "-C", str(p), "-c", "user.name=Ada", "-c", "user.email=a@example.com",
                                       "-c", "commit.gpgsign=false", *a], capture_output=True, check=True, creationflags=0x08000000)
        g("init", "-q", "-b", "main")
        (p / "app.py").write_text("print('hi')\n")
        g("add", ".")
        g("commit", "-qm", "feat: first version")
        (p / "app.py").write_text("print('hello')\nx = 1\n")
        g("commit", "-qam", "fix: say hello")
        g("tag", "v1.0")
        g("branch", "old-idea")
        (p / "app.py").write_text("print('hello')\nx = 2\n")
        (p / "new.txt").write_text("new\n")
    elif name == "t.db":
        import sqlite3
        c = sqlite3.connect(p)
        c.executescript("create table t(id integer, n text); insert into t values(1,'Ada'),(2,'Bo');")
        c.commit()
        c.close()
    elif name == "sales.xlsx":
        import openpyxl
        w = openpyxl.Workbook()
        s = w.active
        s.title = "Sales"
        for r in (("city", "item", "amount"), ("Delhi", "pen", 10), ("Lucknow", "book", 30), ("Delhi", "book", 20), ("Pune", None, 5)):
            s.append(r)
        w.create_sheet("Notes")["A1"] = "hello"
        w.save(p)
        w.close()
    elif name.endswith((".docx", ".pptx", ".epub")):
        import zipfile
        with zipfile.ZipFile(p, "w") as z:
            if name.endswith("docx"):
                z.writestr("word/document.xml", '<w:document xmlns:w="w"><w:p><w:r><w:t>Hello docx</w:t></w:r></w:p><w:p><w:r><w:t>Second</w:t></w:r></w:p></w:document>')
            elif name.endswith("pptx"):
                z.writestr("ppt/slides/slide1.xml", '<p xmlns:a="a"><a:p><a:t>Slide one</a:t></a:p></p>')
            else:
                z.writestr("a.xhtml", "<html><body><p>Chapter one</p></body></html>")
    elif name.endswith(".xlsx"):
        import openpyxl
        w = openpyxl.Workbook()
        w.active.append(["name", "marks"])
        w.active.append(["Ada", 90])
        w.active["C2"] = "=B2*2"
        w.create_sheet("Two").append(["x"])
        w.save(p)
    elif name.endswith(".ipynb"):
        p.write_text('{"cells":[{"cell_type":"markdown","source":["# T"]},{"cell_type":"code","source":["print(1)"]}]}')
    else:
        p.write_text("name,marks\nAda,90\nBo,50\n", encoding="utf-8")
    return p
