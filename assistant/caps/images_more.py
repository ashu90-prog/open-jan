"""More work on pictures and sound. Originals are never changed."""
import math
import re
from pathlib import Path

from .core import Bad, cap, group, items, lines, num
from .files import P, free, size
from .fixtures import made
from .media import save

group("pictures, sound and PDF")
I = made("img1.png")
A = made("a.wav")
W = {"_tier": "write"}


def pic(path, mode="RGB"):
    from PIL import Image, UnidentifiedImageError
    try:
        im = Image.open(P(path))
        im.load()
        return im.convert(mode) if mode else im
    except (UnidentifiedImageError, OSError):
        raise Bad("that is not a picture I can open") from None


def pct(v, lo=0, hi=100):
    return max(lo, min(hi, float(v)))


def fnt(px, bold=False):
    from PIL import ImageFont
    try:
        return ImageFont.truetype("segoeuib.ttf" if bold else "segoeui.ttf", max(8, int(px)))
    except OSError:
        return ImageFont.load_default(max(8, int(px)))


def rgb(c):
    from PIL import ImageColor
    try:
        return ImageColor.getrgb(str(c))[:3]
    except ValueError:
        raise Bad(f"{c!r} is not a colour; try red or #3366ff") from None


def new(im, out, name):
    q = free(Path(out).expanduser() if out else Path.home() / "Pictures" / name)
    q.parent.mkdir(parents=True, exist_ok=True)
    im.save(q)
    return f"{im.width} x {im.height}, {size(q.stat().st_size)} -> {q}"


def tmp(n):
    return lambda: str(Path(I()).parent / n)


@cap("Turn a photo into blocky pixel art.", "pixel", **W, path=I, block=8)
def image_pixelate(path: str, block: int = 10, colours: int = 32, out: str = ""):
    im = pic(path)
    b = max(2, min(block, 200))
    s = im.resize((max(1, im.width // b), max(1, im.height // b))).quantize(max(2, min(colours, 256))).convert("RGB")
    return save(s.resize(im.size, 0), path, out, "pixel")


@cap("Turn a photo into a pencil sketch.", "sketch", **W, path=I)
def image_sketch(path: str, out: str = ""):
    from PIL import ImageFilter, ImageOps
    import numpy as np
    g = pic(path, "L")
    b = np.asarray(ImageOps.invert(g).filter(ImageFilter.GaussianBlur(max(3, g.width / 100))), float)
    from PIL import Image
    return save(Image.fromarray(np.clip(np.asarray(g, float) * 255 / (256 - b), 0, 255).astype("uint8")), path, out, "sketch")


@cap("Two-colour (duotone) version of a picture.", "duotone", **W, path=I, dark="#1a1a5e", light="#ffd166")
def image_duotone(path: str, dark: str = "#1a1a5e", light: str = "#ffd166", out: str = ""):
    from PIL import ImageOps
    return save(ImageOps.colorize(ImageOps.autocontrast(pic(path, "L")), rgb(dark), rgb(light)), path, out, "duotone")


@cap("Poster look: only a few flat colours.", "poster", **W, path=I, levels=3)
def image_posterise(path: str, levels: int = 4, out: str = ""):
    from PIL import ImageOps
    n = max(2, min(levels, 64))
    return save(pic(path).point([round(round(v / 255 * (n - 1)) * 255 / (n - 1)) for v in range(256)] * 3), path, out, "poster")


@cap("Darken the edges of a picture.", "vignette", **W, path=I, strength=60)
def image_vignette(path: str, strength: float = 50, out: str = ""):
    import numpy as np
    from PIL import Image
    a = np.asarray(pic(path), float)
    y, x = np.ogrid[-1:1:a.shape[0] * 1j, -1:1:a.shape[1] * 1j]
    m = 1 - pct(strength) / 100 * np.clip((x * x + y * y) / 2, 0, 1)
    return save(Image.fromarray((a * m[..., None]).astype("uint8")), path, out, "vignette")


@cap("Soft drop shadow round a picture, on white or see-through.", "shadow", **W, path=I)
def image_shadow(path: str, see_through: bool = False, out: str = ""):
    from PIL import Image, ImageFilter
    im = pic(path, "RGBA")
    p = max(12, im.width // 20)
    c = Image.new("RGBA", (im.width + 2 * p, im.height + 2 * p), (0, 0, 0, 0) if see_through else (255, 255, 255, 255))
    s = Image.new("RGBA", c.size, (0, 0, 0, 0))
    s.paste((0, 0, 0, 120), (p, p + p // 3, p + im.width, p + p // 3 + im.height))
    c.alpha_composite(s.filter(ImageFilter.GaussianBlur(p / 3)))
    c.alpha_composite(im, (p, p))
    return save(c, path, out, "shadow", ".png")


@cap("Put a screenshot on a colourful background with rounded corners, ready to post.", "framed", **W, path=I)
def image_showcase(path: str, first: str = "#5b7cfa", second: str = "#a978ff", out: str = ""):
    import numpy as np
    from PIL import Image, ImageDraw
    im = pic(path, "RGBA")
    p = max(24, im.width // 10)
    w, h = im.width + 2 * p, im.height + 2 * p
    t = np.add.outer(np.linspace(0, .5, h), np.linspace(0, .5, w))[..., None]
    b = Image.fromarray((np.array(rgb(first)) * (1 - t) + np.array(rgb(second)) * t).astype("uint8")).convert("RGBA")
    m = Image.new("L", im.size, 0)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, *im.size), max(8, im.width // 50), fill=255)
    b.paste(im, (p, p), m)
    return save(b.convert("RGB"), path, out, "framed", ".png")


@cap("Before and after of two pictures side by side with labels.", " x ", **W, first=I, second=I, out=tmp("ba.png"))
def before_after(first: str, second: str, left_label: str = "Before", right_label: str = "After", out: str = ""):
    from PIL import Image, ImageDraw
    a, b = pic(first), pic(second)
    h = min(a.height, b.height)
    a, b = (x.resize((max(1, x.width * h // x.height), h)) for x in (a, b))
    c = Image.new("RGB", (a.width + b.width + 6, h), "white")
    c.paste(a, (0, 0))
    c.paste(b, (a.width + 6, 0))
    d, f = ImageDraw.Draw(c), fnt(h / 14, True)
    for x, t in ((10, left_label), (a.width + 16, right_label)):
        d.text((x, 8), t, font=f, fill="white", stroke_width=3, stroke_fill="black")
    return new(c, out, "before-after.png")


@cap("Replace one colour in a picture with another.", "recoloured", **W, path=I, find="#c81e28", replace="green", closeness=20)
def image_replace_colour(path: str, find: str, replace: str, closeness: float = 15, out: str = ""):
    import numpy as np
    from PIL import Image
    a = np.asarray(pic(path)).copy()
    m = np.sqrt(((a.astype(float) - rgb(find)) ** 2).sum(-1)) <= pct(closeness) * 4.41
    if not m.any():
        raise Bad("that colour is not in the picture")
    a[m] = rgb(replace)
    return save(Image.fromarray(a), path, out, "recoloured")


@cap("What colour is at a point of a picture.", "#", path=I, x=100, y=100)
def image_colour_at(path: str, x: int, y: int):
    im = pic(path)
    if not (0 <= x < im.width and 0 <= y < im.height):
        raise Bad(f"that point is outside; the picture is {im.width} x {im.height}")
    c = im.getpixel((x, y))
    return "#%02x%02x%02x  rgb(%d, %d, %d)" % (*c, *c)


@cap("Is a photo too dark, too bright or washed out? With advice.", "average", path=I)
def image_exposure_check(path: str):
    import numpy as np
    a = np.asarray(pic(path, "L"))
    m, s, lo, hi = (float(v) for v in (a.mean(), a.std(), (a < 6).mean(), (a > 249).mean()))
    t = ["too dark"] * (m < 70) + ["too bright"] * (m > 190) + ["low contrast, looks washed out"] * (s < 35) + [f"{lo:.0%} is pure black"] * (lo > .1) + [f"{hi:.0%} is pure white"] * (hi > .1)
    return f"average brightness {m:.0f} of 255, contrast {s:.0f}\n" + ("; ".join(t) or "looks well exposed")


@cap("Hide a message inside a picture. Only a PNG keeps it.", "hidden", **W, path=I, message="hello")
def hide_message(path: str, message: str, out: str = ""):
    import numpy as np
    from PIL import Image
    a = np.asarray(pic(path)).copy()
    d = message.encode()
    b = np.unpackbits(np.frombuffer(len(d).to_bytes(4, "big") + d, "uint8"))
    if len(b) > a.size:
        raise Bad("the picture is too small for that message")
    f = a.reshape(-1)
    f[:len(b)] = f[:len(b)] & 254 | b
    return save(Image.fromarray(a), path, out, "hidden", ".png") + "\nThis hides it; it does not lock it."


@cap("Read a message hidden in a picture by hide_message.", "hello", path=lambda: hide_message(I(), "hello").split("-> ")[1].split("\n")[0])
def find_hidden_message(path: str):
    import numpy as np
    b = np.asarray(pic(path)).reshape(-1) & 1
    n = int.from_bytes(np.packbits(b[:32]).tobytes(), "big")
    if not 0 < n * 8 <= len(b) - 32:
        raise Bad("there is no hidden message")
    try:
        return np.packbits(b[32:32 + 8 * n]).tobytes().decode()
    except UnicodeDecodeError:
        raise Bad("there is no hidden message") from None


@cap("Write text on a picture where you want it. Position: top, middle, bottom.", "text", **W, path=I, text="Hello", position="bottom")
def image_add_text(path: str, text: str, position: str = "bottom", colour: str = "white", size_percent: float = 8, out: str = ""):
    from PIL import ImageDraw
    im = pic(path)
    f = fnt(im.height * pct(size_percent, 1, 60) / 100, True)
    y, a = {"top": (im.height * .05, "ma"), "middle": (im.height / 2, "mm"), "bottom": (im.height * .95, "md")}.get(position, (im.height * .95, "md"))
    ImageDraw.Draw(im).text((im.width / 2, y), text, font=f, fill=rgb(colour), anchor=a, stroke_width=max(1, im.height // 200), stroke_fill="black")
    return save(im, path, out, "text")


@cap("Draw a box or arrow on a picture to point something out. Numbers are percent of width and height.", "marked", **W, path=I, shape="box", x1=10, y1=10, x2=50, y2=50)
def image_point_out(path: str, x1: float, y1: float, x2: float, y2: float, shape: str = "box", colour: str = "red", out: str = ""):
    from PIL import ImageDraw
    im = pic(path)
    p = [im.width * x1 / 100, im.height * y1 / 100, im.width * x2 / 100, im.height * y2 / 100]
    d, w = ImageDraw.Draw(im), max(3, im.width // 150)
    if shape == "arrow":
        d.line(p, fill=rgb(colour), width=w)
        t = math.atan2(p[3] - p[1], p[2] - p[0])
        d.polygon([(p[2], p[3])] + [(p[2] - 5 * w * math.cos(t + s), p[3] - 5 * w * math.sin(t + s)) for s in (.45, -.45)], fill=rgb(colour))
    else:
        (d.ellipse if shape == "circle" else d.rectangle)((min(p[0], p[2]), min(p[1], p[3]), max(p[0], p[2]), max(p[1], p[3])), outline=rgb(colour), width=w)
    return save(im, path, out, "marked")


@cap("Blur part of a picture to hide it. Numbers are percent of width and height. A black box is safer for secrets.", "blurred", **W, path=I, x1=10, y1=10, x2=60, y2=60)
def image_blur_area(path: str, x1: float, y1: float, x2: float, y2: float, out: str = ""):
    from PIL import ImageFilter
    im = pic(path)
    b = tuple(int(v) for v in (im.width * min(x1, x2) / 100, im.height * min(y1, y2) / 100, im.width * max(x1, x2) / 100, im.height * max(y1, y2) / 100))
    if b[2] <= b[0] or b[3] <= b[1]:
        raise Bad("the area is empty")
    s = im.crop(b)
    s = s.resize((max(1, s.width // 24), max(1, s.height // 24))).resize(s.size).filter(ImageFilter.GaussianBlur(12))
    im.paste(s, b)
    return save(im, path, out, "blurred")


@cap("Placeholder picture of a size, with its size written on it.", "300 x 200", **W, width=300, height=200, out=tmp("ph.png"))
def placeholder_image(width: int, height: int, text: str = "", colour: str = "#cccccc", out: str = ""):
    from PIL import Image, ImageDraw
    if not (0 < width <= 8000 and 0 < height <= 8000):
        raise Bad("each side must be between 1 and 8000")
    im = Image.new("RGB", (width, height), rgb(colour))
    t = text or f"{width} x {height}"
    ImageDraw.Draw(im).text((width / 2, height / 2), t, fill="#555", font=fnt(min(width / max(4, len(t)) * 1.6, height / 3)), anchor="mm")
    return new(im, out, f"placeholder-{width}x{height}.png")


@cap("Repeating pattern picture: dots, stripes, checks, grid or waves.", "400 x 400", **W, kind="dots", out=tmp("pat.png"))
def pattern_image(kind: str = "dots", first: str = "#1b2030", second: str = "#5b7cfa", size_px: int = 400, spacing: int = 40, out: str = ""):
    import numpy as np
    from PIL import Image
    n, s = max(16, min(size_px, 6000)), max(4, spacing)
    y, x = np.mgrid[:n, :n]
    m = {"dots": lambda: (x % s - s / 2) ** 2 + (y % s - s / 2) ** 2 < (s / 5) ** 2, "stripes": lambda: (x + y) % s < s / 2,
         "checks": lambda: (x // s + y // s) % 2 == 0, "grid": lambda: (x % s < 2) | (y % s < 2),
         "waves": lambda: (y + s / 3 * np.sin(x * 2 * np.pi / (2 * s))) % s < s / 3}.get(kind)
    if not m:
        raise Bad("kind is dots, stripes, checks, grid or waves")
    return new(Image.fromarray(np.where(m()[..., None], rgb(second), rgb(first)).astype("uint8")), out, f"pattern-{kind}.png")


@cap("Abstract wallpaper made of soft blobs of colour. The same seed gives the same picture.", "640 x 360", **W, width=640, height=360, out=tmp("wp.png"))
def abstract_wallpaper(width: int = 1920, height: int = 1080, colours: str = "#1b2030,#5b7cfa,#a978ff,#3fd0d8", seed: int = 1, out: str = ""):
    import numpy as np
    from PIL import Image
    r = np.random.default_rng(seed)
    c = [rgb(x) for x in items(colours)]
    w, h = max(16, min(width, 7680)), max(16, min(height, 4320))
    y, x = np.mgrid[0:1:180j, 0:w / h:320j]
    a, t = np.zeros((180, 320, 3)), np.zeros((180, 320, 1))
    for k in range(9):
        g = np.exp(-((x - r.uniform(0, w / h)) ** 2 + (y - r.uniform()) ** 2) / r.uniform(.04, .2))[..., None]
        a += g * c[k % len(c)]
        t += g
    return new(Image.fromarray((a / np.maximum(t, 1e-9)).astype("uint8")).resize((w, h), 3), out, f"wallpaper-{seed}.png")


@cap("Certificate picture with a name on it.", " x ", **W, name="Ada", reason="winning the quiz", out=tmp("cert.png"))
def make_certificate(name: str, reason: str, title: str = "Certificate of Achievement", signed_by: str = "", date: str = "", out: str = ""):
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1754, 1240), "#fffdf6")
    d = ImageDraw.Draw(im)
    d.rectangle((40, 40, 1714, 1200), outline="#b08d3c", width=8)
    d.rectangle((60, 60, 1694, 1180), outline="#b08d3c", width=2)
    for y, t, s, b, c in ((230, title, 84, True, "#2b2b2b"), (390, "presented to", 36, False, "#666"), (520, name, 110, True, "#b08d3c"),
                          (680, "for " + reason, 42, False, "#333"), (1000, "   ".join(x for x in (signed_by, date) if x), 34, False, "#444")):
        f = fnt(s, b)
        while d.textlength(t, font=f) > 1500 and s > 16:
            s -= 4
            f = fnt(s, b)
        d.text((877, y), t, font=f, fill=c, anchor="mm")
    return new(im, out, f"certificate-{re.sub(r'\W+', '-', name)}.png")


@cap("Poster with a big headline and smaller lines under it.", " x ", **W, headline="Science Fair", details="Friday 10 am\nMain hall", out=tmp("post.png"))
def make_poster(headline: str, details: str = "", background: str = "#1b2030", colour: str = "#ffd166", out: str = ""):
    import textwrap
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1240, 1754), rgb(background))
    d = ImageDraw.Draw(im)
    s = max(60, min(230, int(1900 / max(6, max(len(w) for w in headline.split())))))
    y = 220
    for ln in textwrap.wrap(headline, max(4, int(1080 / (s * .56)))):
        d.text((80, y), ln, font=fnt(s, True), fill=rgb(colour))
        y += int(s * 1.15)
    y += 70
    for ln in [w for x in lines(details) for w in textwrap.wrap(x, 44) or [""]]:
        d.text((84, y), ln, font=fnt(50), fill="white")
        y += 74
    return new(im, out, "poster.png")


@cap("Chart picture from labels and numbers: bar, line or pie.", " x ", **W, labels="A,B,C", numbers="3,5,2", kind="bar", title="Marks", out=tmp("ch.png"))
def chart_picture(labels: str, numbers: str, kind: str = "bar", title: str = "", out: str = ""):
    from PIL import Image, ImageDraw
    from .core import nums
    a, v = items(labels), nums(numbers)
    if len(a) != len(v) or min(v) < 0 or not max(v):
        raise Bad("give one number, zero or more, for each label")
    im = Image.new("RGB", (1200, 750), "white")
    d = ImageDraw.Draw(im)
    d.text((60, 30), title, font=fnt(38, True), fill="#1a1d24")
    pal = ["#3e7bfa", "#e0a33e", "#2f9e62", "#a35cf0", "#1fa3ab", "#d9534d", "#6b7280", "#c2578f"]
    if kind == "pie":
        t, s = sum(v), -90
        for i, (k, x) in enumerate(zip(a, v)):
            d.pieslice((80, 130, 640, 690), s, s + 360 * x / t, fill=pal[i % 8], outline="white", width=3)
            s += 360 * x / t
            d.rectangle((720, 150 + 44 * i, 746, 176 + 44 * i), fill=pal[i % 8])
            d.text((760, 146 + 44 * i), f"{k[:26]}: {num(x)} ({100 * x / t:.0f}%)", font=fnt(24), fill="#333")
    else:
        m, w = max(v), 1060 / len(v)
        for g in range(5):
            y = 650 - 130 * g
            d.line((90, y, 1160, y), fill="#e3e6ec")
            d.text((82, y), num(round(m * g / 4, 2)), font=fnt(18), fill="#666", anchor="rm")
        p = [(100 + w * (i + .5), 650 - 520 * x / m) for i, x in enumerate(v)]
        if kind == "line":
            d.line(p, fill=pal[0], width=4)
        for i, (x, y) in enumerate(p):
            if kind == "line":
                d.ellipse((x - 6, y - 6, x + 6, y + 6), fill=pal[0])
            else:
                d.rectangle((x - w * .32, y, x + w * .32, 650), fill=pal[0])
            d.text((x, y - 18), num(v[i]), font=fnt(20), fill="#333", anchor="mm")
            d.text((x, 672), a[i][:max(3, int(w / 11))], font=fnt(20), fill="#333", anchor="mm")
    return new(im, out, "chart.png")


@cap("Turn a table into a clean picture for sharing.", " x ", **W, table="name,marks\nAda,90", out=tmp("tb.png"))
def table_picture(table: str, title: str = "", out: str = ""):
    import csv
    from PIL import Image, ImageDraw
    r = [x for x in csv.reader(lines(table)) if x][:60]
    n = max(map(len, r))
    r = [x + [""] * (n - len(x)) for x in r]
    f, b = fnt(24), fnt(24, True)
    w = [int(max((b if i == 0 else f).getlength(x[j]) for i, x in enumerate(r))) + 40 for j in range(n)]
    top = 70 if title else 20
    im = Image.new("RGB", (sum(w) + 40, top + 46 * len(r) + 20), "white")
    d = ImageDraw.Draw(im)
    d.text((24, 18), title, font=fnt(30, True), fill="#1a1d24")
    for i, x in enumerate(r):
        y = top + 46 * i
        if i % 2 == 0:
            d.rectangle((20, y, im.width - 20, y + 46), fill="#dfe6fb" if i == 0 else "#f5f6f9")
        for j, c in enumerate(x):
            d.text((40 + sum(w[:j]), y + 8), c, font=b if i == 0 else f, fill="#1a1d24")
    return new(im, out, "table.png")


@cap("Code as a neat picture with colours, for posts.", " x ", **W, code="print('hi')  # say hi", language="python", out=tmp("code.png"))
def code_picture(code: str, language: str = "python", out: str = ""):
    from PIL import Image, ImageDraw, ImageFont
    from pygments import lex
    from pygments.lexers import get_lexer_by_name, guess_lexer
    from pygments.token import Token
    from pygments.util import ClassNotFound
    try:
        lx = get_lexer_by_name(language)
    except ClassNotFound:
        lx = guess_lexer(code)
    try:
        f = ImageFont.truetype("consola.ttf", 26)
    except OSError:
        f = fnt(26)
    ls = code.expandtabs(4).splitlines()[:120]
    cw = f.getlength("m")
    im = Image.new("RGB", (int(max(400, max(map(len, ls)) * cw + 100)), 110 + 36 * len(ls)), "#1b2030")
    d = ImageDraw.Draw(im)
    for i, c in enumerate(("#e2605a", "#e0a33e", "#49c17a")):
        d.ellipse((40 + 30 * i, 30, 56 + 30 * i, 46), fill=c)
    pal = [(Token.Comment, "#7d879c"), (Token.Literal.String, "#9ad17b"), (Token.Literal.Number, "#f0a45d"), (Token.Keyword, "#c792ea"), (Token.Name.Function, "#6aa3ff"), (Token.Name.Builtin, "#3fd0d8"), (Token.Operator, "#89ddff")]
    x, y = 0, 0
    for t, v in lex("\n".join(ls), lx):
        c = next((k for p, k in pal if t in p), "#e8eaf0")
        for part in re.split(r"(\n)", v):
            if part == "\n":
                x, y = 0, y + 1
            elif part:
                d.text((44 + x * cw, 72 + 36 * y), part, font=f, fill=c)
                x += len(part)
    return new(im, out, "code.png")


@cap("Word cloud picture from text.", " x ", **W, text="apple apple apple pear pear plum", out=tmp("wc.png"))
def word_cloud(text: str, out: str = ""):
    from collections import Counter
    from PIL import Image, ImageDraw
    stop = set("the a an and or of to in is it for on with as at by be this that are was i you we they he she not but from have has".split())
    c = Counter(w for w in re.findall(r"[^\W\d_]{3,}", text.lower()) if w not in stop).most_common(60)
    if not c:
        raise Bad("there are no words to draw")
    im, used = Image.new("RGB", (1200, 750), "white"), []
    d = ImageDraw.Draw(im)
    for i, (w, k) in enumerate(c):
        f = fnt((20 + 90 * (k / c[0][1]) ** .7) * max(1, min(2, (40 / len(c)) ** .5)), True)
        for s in range(3000):
            t = s * .12
            x, y = 600 + 5 * t * math.cos(t) * .9, 375 + 3 * t * math.sin(t) * .9
            b = d.textbbox((x, y), w, font=f, anchor="mm")
            if b[0] > 8 and b[1] > 8 and b[2] < 1192 and b[3] < 742 and not any(b[0] < u[2] and u[0] < b[2] and b[1] < u[3] and u[1] < b[3] for u in used):
                d.text((x, y), w, font=f, fill=["#3e7bfa", "#2f9e62", "#a35cf0", "#d9534d", "#1fa3ab", "#b57a1c"][i % 6], anchor="mm")
                used.append(b)
                break
    return new(im, out, "words.png")


@cap("Slideshow GIF from pictures with a fade between them.", "GIF", **W, paths=lambda: f"{I()}, {made('img2.png')()}", seconds=1, out=tmp("sl.gif"))
def slideshow_gif(paths: str, seconds: float = 2, width: int = 480, out: str = ""):
    from PIL import Image, ImageOps
    ps = [pic(p) for p in items(paths)][:30]
    if len(ps) < 2:
        raise Bad("give at least two pictures")
    w = max(40, min(width, 1200))
    s = (w, w * ps[0].height // ps[0].width)
    ps = [ImageOps.pad(p, s) for p in ps]
    fr, du = [], []
    for a, b in zip(ps, ps[1:] + ps[:1]):
        fr.append(a)
        du.append(int(1000 * max(.1, seconds)))
        for k in range(1, 5):
            fr.append(Image.blend(a, b, k / 5))
            du.append(60)
    q = free(Path(out).expanduser() if out else Path.home() / "Pictures" / "slideshow.gif")
    fr[0].save(q, save_all=True, append_images=fr[1:], duration=du, loop=0)
    return f"GIF, {len(ps)} pictures, {size(q.stat().st_size)} -> {q}"


@cap("Collage of several pictures in a grid.", " x ", **W, paths=lambda: f"{I()}, {made('img2.png')()}, {I()}", across=2, out=tmp("col.png"))
def make_collage(paths: str, across: int = 3, gap: int = 12, out: str = ""):
    from PIL import Image, ImageOps
    ps = [pic(p) for p in items(paths)][:60]
    n = max(1, min(across, 10))
    s, r = max(60, 1800 // n), math.ceil(len(ps) / n)
    c = Image.new("RGB", (n * s + (n + 1) * gap, r * s + (r + 1) * gap), "white")
    for i, p in enumerate(ps):
        c.paste(ImageOps.fit(p, (s, s)), (gap + (i % n) * (s + gap), gap + i // n * (s + gap)))
    return new(c, out, "collage.png")


@cap("All pictures in a folder that are too small to print or post well.", lambda g: True, folder=lambda: str(Path(I()).parent), at_least_width=1000)
def small_pictures(folder: str, at_least_width: int = 1000):
    from PIL import Image
    o = []
    for p in sorted(P(folder, True).glob("*"))[:3000]:
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp"):
            try:
                with Image.open(p) as i:
                    if i.width < at_least_width:
                        o.append(f"{p.name}: {i.width} x {i.height}")
            except OSError:
                o.append(f"{p.name}: cannot be opened")
    return "\n".join(o[:100]) or "none"


@cap("Change every picture in a folder at once: width, and type jpg, png or webp. Results go in a new folder.", "done", **W, folder=lambda: _pics(), width=100, kind="jpg")
def images_convert_folder(folder: str, width: int = 0, kind: str = "jpg", quality: int = 85):
    from PIL import Image
    k = kind.lower().strip(".")
    if k not in ("jpg", "png", "webp"):
        raise Bad("kind is jpg, png or webp")
    f = P(folder, True)
    d, n, was, now = free(f / f"converted-{k}"), 0, 0, 0
    d.mkdir()
    for p in sorted(f.iterdir())[:5000]:
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp", ".tif", ".tiff"):
            im = Image.open(p)
            if width and im.width > width:
                im = im.resize((width, max(1, im.height * width // im.width)))
            q = free(d / f"{p.stem}.{k}")
            im.convert("RGB" if k == "jpg" else "RGBA" if im.mode in ("RGBA", "P", "LA") else "RGB").save(q, **({} if k == "png" else {"quality": int(pct(quality, 1))}))
            n, was, now = n + 1, was + p.stat().st_size, now + q.stat().st_size
    return f"done: {n} pictures, {size(was)} became {size(now)} -> {d}"


def _pics():
    import shutil
    import tempfile
    d = tempfile.mkdtemp(dir=Path(I()).parent)
    shutil.copy(I(), d)
    return d


# -- sound
def snd(path):
    from .media import rd
    return rd(path)


def wsave(x, r, path, tag, out=""):
    import numpy as np
    import soundfile as sf
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(f"{p.stem}-{tag}.wav"))
    q.parent.mkdir(parents=True, exist_ok=True)
    sf.write(q, np.clip(x, -1, 1), r)
    return f"{len(x) / r:.1f} s -> {q}"


@cap("Louder or quieter, in decibels. +6 is about twice the level.", " s -> ", **W, path=A, decibels=6)
def audio_volume(path: str, decibels: float, out: str = ""):
    x, r = snd(path)
    return wsave(x * 10 ** (max(-60, min(decibels, 40)) / 20), r, path, "volume", out)


@cap("Remove low rumble and hum below a pitch.", " s -> ", **W, path=A, below=100)
def audio_remove_rumble(path: str, below: float = 80, out: str = ""):
    return wsave(*_band(path, below, None), path, "clear", out)


@cap("Remove hiss above a pitch.", " s -> ", **W, path=A, above=6000)
def audio_remove_hiss(path: str, above: float = 8000, out: str = ""):
    return wsave(*_band(path, None, above), path, "soft", out)


@cap("Keep only the range of a voice, so speech is clearer.", " s -> ", **W, path=A)
def audio_voice_only(path: str, out: str = ""):
    return wsave(*_band(path, 120, 5000), path, "voice", out)


def _band(path, lo, hi):
    import numpy as np
    x, r = snd(path)
    f = np.fft.rfftfreq(len(x), 1 / r)
    g = np.ones(len(f))
    if lo:
        g *= 1 / (1 + (lo / np.maximum(f, 1e-6)) ** 8)
    if hi:
        g *= 1 / (1 + (f / hi) ** 8)
    return np.fft.irfft(np.fft.rfft(x, axis=0) * g[:, None], len(x), axis=0), r


@cap("Lay one sound over another, such as music under a voice.", " s -> ", **W, path=A, background=A, background_volume=20)
def audio_mix(path: str, background: str, background_volume: float = 25, out: str = ""):
    import numpy as np
    x, r = snd(path)
    y, s = snd(background)
    x, y = x.mean(1), y.mean(1)
    y = np.interp(np.arange(int(len(y) * r / s)) / r, np.arange(len(y)) / s, y)
    y = np.resize(y, len(x))
    m = x + y * pct(background_volume) / 100
    return wsave(m / max(1, abs(m).max()), r, path, "mixed", out)


@cap("Add an echo.", " s -> ", **W, path=A, delay=0.3)
def audio_echo(path: str, delay: float = 0.3, strength: float = 40, out: str = ""):
    import numpy as np
    x, r = snd(path)
    k = int(r * max(.01, min(delay, 3)))
    y = np.concatenate([x, np.zeros((k * 3, x.shape[1]))])
    for i in (1, 2, 3):
        y[k * i:k * i + len(x)] += x * (pct(strength) / 100) ** i
    return wsave(y / max(1, abs(y).max()), r, path, "echo", out)


@cap("Turn stereo into mono, or mono into stereo.", " s -> ", **W, path=A, to="stereo")
def audio_channels(path: str, to: str = "mono", out: str = ""):
    import numpy as np
    x, r = snd(path)
    return wsave(x.mean(1) if to == "mono" else np.column_stack([x.mean(1)] * 2), r, path, to, out)


@cap("Cut a long recording into pieces of so many minutes.", "2 pieces", **W, path=A, minutes=1 / 60)
def audio_split(path: str, minutes: float = 10):
    x, r = snd(path)
    n = max(1, int(r * 60 * minutes))
    k = math.ceil(len(x) / n)
    if k > 500:
        raise Bad(f"that would make {k} pieces")
    for i in range(k):
        wsave(x[i * n:(i + 1) * n], r, path, f"part{i + 1:02d}")
    return f"{k} pieces, beside the original"


@cap("Where the quiet gaps are in a recording.", "0.0", path=A)
def audio_find_gaps(path: str, at_least: float = 0.2):
    import numpy as np
    x, r = snd(path)
    n = max(1, r // 50)
    v = np.abs(x.mean(1))[:len(x) // n * n].reshape(-1, n).max(1)
    q, o, s = v < max(.005, v.max() * .03), [], None
    for i, z in enumerate(list(q) + [False]):
        if z and s is None:
            s = i
        elif not z and s is not None:
            if (i - s) / 50 >= at_least:
                o.append(f"{s / 50:.1f} to {i / 50:.1f} s")
            s = None
    return "\n".join(o[:200]) or "no gaps that long"


@cap("Speed of a song in beats a minute, roughly.", "beats a minute", path=lambda: _click())
def audio_tempo(path: str):
    import numpy as np
    x, r = snd(path)
    n = r // 100
    e = (x.mean(1)[:min(len(x), r * 90) // n * n].reshape(-1, n) ** 2).mean(1)
    d = np.maximum(0, np.diff(np.sqrt(e)))
    d = d - d.mean()
    if len(d) < 400 or not d.any():
        raise Bad("it is too short or too even to tell")
    k = range(30, 100)
    b = max(k, key=lambda i: float((d[:-i] * d[i:]).mean()))
    return f"about {6000 / b:.0f} beats a minute"


def _click():
    import numpy as np
    x = np.zeros(8000 * 10)
    x[::4000] = .9
    return wsave(x, 8000, tmp("click.wav")(), "c").split("-> ")[1]


@cap("Make a tone of a pitch, to test speakers or tune an instrument.", " s -> ", **W, pitch=440, seconds=1, out=tmp("tone.wav"))
def make_tone(pitch: float = 440, seconds: float = 2, out: str = ""):
    import numpy as np
    s = max(.05, min(seconds, 600))
    t = np.arange(int(44100 * s)) / 44100
    q = out or str(Path.home() / "Music" / f"tone-{pitch:g}.wav")
    return wsave(.4 * np.sin(2 * np.pi * max(20, min(pitch, 20000)) * t) * np.minimum(1, np.minimum(t, s - t) * 100), 44100, q, "", q)


@cap("Steady background noise for focus or sleep: white, pink or brown.", " s -> ", **W, kind="brown", minutes=0.05, out=tmp("noise.wav"))
def make_noise(kind: str = "brown", minutes: float = 10, out: str = ""):
    import numpy as np
    n = int(22050 * 60 * max(.01, min(minutes, 60)))
    f = np.fft.rfft(np.random.default_rng().standard_normal(n))
    p = {"white": 0, "pink": .5, "brown": 1}.get(kind)
    if p is None:
        raise Bad("kind is white, pink or brown")
    x = np.fft.irfft(f / np.maximum(np.arange(len(f)), 20) ** p, n)
    q = out or str(Path.home() / "Music" / f"{kind}-noise.wav")
    return wsave(x / abs(x).max() * .5, 22050, q, "", q)


@cap("Play a chord as a sound file: C, Am, G7 and so on.", "C E G", **W, chord="C", out=tmp("chord.wav"))
def make_chord(chord: str, out: str = ""):
    import numpy as np
    m = re.fullmatch(r"([A-G])([#b]?)(maj7|m7|dim|aug|sus4|sus2|m|7)?", chord.strip())
    if not m:
        raise Bad("write it like C, Am, F#m7 or G7")
    names = "C C# D D# E F F# G G# A A# B".split()
    b = (dict(C=0, D=2, E=4, F=5, G=7, A=9, B=11)[m[1]] + {"#": 1, "b": -1, "": 0}[m[2]]) % 12
    st = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10), "maj7": (0, 4, 7, 11), "dim": (0, 3, 6), "aug": (0, 4, 8), "sus4": (0, 5, 7), "sus2": (0, 2, 7)}[m[3] or ""]
    t = np.arange(44100 * 2) / 44100
    x = sum(np.sin(2 * np.pi * 261.63 * 2 ** ((b + s) / 12) * t) + .3 * np.sin(4 * np.pi * 261.63 * 2 ** ((b + s) / 12) * t) for s in st) * np.exp(-1.5 * t)
    q = out or str(Path.home() / "Music" / f"chord-{re.sub(r'#', 'sharp', chord)}.wav")
    return " ".join(names[(b + s) % 12] for s in st) + ", " + wsave(x / abs(x).max() * .6, 44100, q, "", q)


@cap("Notes in a scale and the chords that fit it.", "C D E F G A B", key="C", kind="major")
def music_scale(key: str, kind: str = "major"):
    names = "C C# D D# E F F# G G# A A# B".split()
    k = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}.get(key.strip().capitalize(), key.strip().capitalize())
    if k not in names:
        raise Bad("the key should be a note such as C or F#")
    s = {"major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10), "pentatonic": (0, 2, 4, 7, 9), "blues": (0, 3, 5, 6, 7, 10)}.get(kind.lower())
    if not s:
        raise Bad("kind is major, minor, pentatonic or blues")
    n = [names[(names.index(k) + i) % 12] for i in s]
    q = {"major": ["", "m", "m", "", "", "m", "dim"], "minor": ["m", "dim", "", "m", "m", "", ""]}.get(kind.lower())
    return " ".join(n) + ("\nchords: " + " ".join(a + b for a, b in zip(n, q)) if q else "")


@cap("Move chords of a song up or down so it suits a voice.", "D A Bm G", chords="C G Am F", steps=2)
def transpose_chords(chords: str, steps: int):
    n = "C C# D D# E F F# G G# A A# B".split()
    fl = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}
    return re.sub(r"\b([A-G][#b]?)(?=(?:maj7?|min|m|7|dim|aug|sus[24]|add9|[^A-Za-z]|$))",
                  lambda m: n[(n.index(fl.get(m[1], m[1])) + steps) % 12] if fl.get(m[1], m[1]) in n else m[1], chords)


@cap("Where to put a capo and which easy chords to play.", "capo", key="A#")
def guitar_capo(key: str):
    n = "C C# D D# E F F# G G# A A# B".split()
    k = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#"}.get(key.strip().capitalize(), key.strip().capitalize())
    if k not in n:
        raise Bad("the key should be a note such as C or F#")
    o = sorted(((n.index(k) - n.index(e)) % 12, e) for e in "CAGED")
    return "\n".join(f"play {e} shapes with " + (f"a capo on fret {f}" if f else "no capo") for f, e in o if f <= 7)
