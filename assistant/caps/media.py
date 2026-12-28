"""Pictures, sound and PDFs, edited on this machine. Originals are never changed:
every result is a new file beside the old one."""
import math
import re
from pathlib import Path

from .core import Bad, cap, group, items, num
from .files import P, free, size
from .fixtures import made

group("pictures, sound and PDF")
I = made("img1.png")
A = made("a.wav")
F = made("d.pdf")


def save(im, path, out, tag, ext=""):
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(f"{p.stem}-{tag}{ext or p.suffix}"))
    q.parent.mkdir(parents=True, exist_ok=True)
    if q.suffix.lower() in (".jpg", ".jpeg") and im.mode != "RGB":
        from PIL import Image
        b = Image.new("RGB", im.size, "white")
        r = im.convert("RGBA")
        b.paste(r, mask=r.split()[-1])
        im = b
    im.save(q, **({"quality": 92} if q.suffix.lower() in (".jpg", ".jpeg", ".webp") else {}))
    return f"{im.width} x {im.height}, {size(q.stat().st_size)} -> {q}"


def op(path):
    from PIL import Image, ImageOps
    try:
        im = Image.open(P(path))
        im.load()
    except OSError as e:
        raise Bad(f"that is not a picture I can open: {e}") from None
    return ImageOps.exif_transpose(im)


def font(n):
    from PIL import ImageFont
    for f in ("segoeuib.ttf", "arialbd.ttf", "arial.ttf"):
        try:
            return ImageFont.truetype(f, max(8, int(n)))
        except OSError:
            continue
    return ImageFont.load_default(max(8, int(n)))


def col(c):
    from PIL import ImageColor
    try:
        return ImageColor.getrgb(c)
    except ValueError:
        raise Bad(f"{c!r} is not a colour; try red or #ff8800") from None


OK = lambda s: (lambda g: s in g and Path(g.split(" -> ")[-1].split("\n")[0]).is_file())


@cap("Rotate a picture.", OK("200 x 320"), path=I, degrees=90, _tier="write")
def image_rotate(path: str, degrees: float, out: str = ""):
    return save(op(path).rotate(-degrees, expand=True, fillcolor=None), path, out, "rotated")


@cap("Mirror a picture, left to right or top to bottom.", OK("320 x 200"), path=I, _tier="write")
def image_flip(path: str, vertical: bool = False, out: str = ""):
    from PIL import ImageOps
    return save((ImageOps.flip if vertical else ImageOps.mirror)(op(path)), path, out, "flipped")


@cap("Turn a picture black and white, sepia or negative.", OK("320 x 200"), path=I, style="grey", _tier="write")
def image_filter(path: str, style: str = "grey", out: str = ""):
    from PIL import ImageFilter, ImageOps
    im = op(path).convert("RGB")
    g = ImageOps.grayscale(im)
    f = {"grey": lambda: g, "gray": lambda: g, "sepia": lambda: ImageOps.colorize(g, "#1c1206", "#fff0d0"), "negative": lambda: ImageOps.invert(im), "blur": lambda: im.filter(ImageFilter.GaussianBlur(max(im.size) / 150)), "sharpen": lambda: im.filter(ImageFilter.UnsharpMask(2, 150)), "outline": lambda: ImageOps.invert(g.filter(ImageFilter.FIND_EDGES)), "poster": lambda: ImageOps.posterize(im, 3), "sketch": lambda: _sketch(g)}
    if style not in f:
        raise Bad("styles: " + ", ".join(f))
    return save(f[style](), path, out, style)


def _sketch(g):
    from PIL import ImageChops, ImageFilter, ImageOps
    import numpy as np
    from PIL import Image
    b = np.asarray(ImageOps.invert(g).filter(ImageFilter.GaussianBlur(8)), float)
    return Image.fromarray(np.clip(np.asarray(g, float) * 255 / (256 - b), 0, 255).astype("uint8"))


@cap("Change brightness, contrast, colour strength and sharpness. 1 means unchanged.", OK("320 x 200"), path=I, brightness=1.2, _tier="write")
def image_adjust(path: str, brightness: float = 1, contrast: float = 1, colour: float = 1, sharpness: float = 1, out: str = ""):
    from PIL import ImageEnhance as E
    im = op(path).convert("RGB")
    for k, v in ((E.Brightness, brightness), (E.Contrast, contrast), (E.Color, colour), (E.Sharpness, sharpness)):
        if v != 1:
            im = k(im).enhance(v)
    return save(im, path, out, "adjusted")


@cap("Fix a dull photo automatically.", OK("320 x 200"), path=I, _tier="write")
def image_auto_enhance(path: str, out: str = ""):
    from PIL import ImageEnhance as E, ImageOps
    return save(E.Sharpness(E.Color(ImageOps.autocontrast(op(path).convert("RGB"), cutoff=.5)).enhance(1.1)).enhance(1.3), path, out, "enhanced")


@cap("Make a photo of a page look like a clean scan.", OK("320 x 200"), path=I, _tier="write")
def image_clean_scan(path: str, out: str = ""):
    from PIL import Image, ImageFilter, ImageOps
    import numpy as np
    g = ImageOps.grayscale(op(path))
    # Divide by the local background, so shadows go and ink stays.
    small = g.resize((max(1, g.width // 8), max(1, g.height // 8)))
    b = small.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.GaussianBlur(6)).resize(g.size)
    v = np.asarray(g, float) / np.maximum(np.asarray(b, float), 1) * 255
    return save(Image.fromarray(np.clip((v - 110) * 1.9, 0, 255).astype("uint8")), path, out, "scan")


@cap("Shrink a picture file until it is under a size, for upload limits.", lambda g: "KB" in g, path=I, max_kb=20, _tier="write")
def image_under_size(path: str, max_kb: float, out: str = ""):
    import io
    im = op(path).convert("RGB")
    while True:
        lo, hi, best = 10, 95, None
        while lo <= hi:
            q = (lo + hi) // 2
            b = io.BytesIO()
            im.save(b, "JPEG", quality=q, optimize=True)
            if b.tell() <= max_kb * 1024:
                best, lo = (q, b.getvalue()), q + 1
            else:
                hi = q - 1
        if best and (best[0] >= 40 or max(im.size) < 500):
            break
        if max(im.size) < 60:
            raise Bad("it cannot be made that small")
        im = im.resize((int(im.width * .85), int(im.height * .85)))
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(p.stem + "-small.jpg"))
    q.write_bytes(best[1])
    return f"{size(len(best[1]))}, {im.width} x {im.height} -> {q}"


@cap("Put a text watermark on a picture, in a corner or tiled.", OK("320 x 200"), path=I, text="Asha", _tier="write")
def image_watermark(path: str, text: str, tiled: bool = False, opacity: float = 0.4, out: str = ""):
    from PIL import Image, ImageDraw
    im = op(path).convert("RGBA")
    l = Image.new("RGBA", im.size)
    d, f = ImageDraw.Draw(l), font(im.width / (22 if tiled else 18))
    w, h = d.textbbox((0, 0), text, font=f)[2:]
    a = int(255 * max(.05, min(opacity, 1)))
    for x, y in ([(x, y) for y in range(0, im.height, h * 4) for x in range(-(y // (h * 4) % 2) * w, im.width, w * 2)] if tiled else [(im.width - w - 12, im.height - h - 12)]):
        d.text((x, y), text, font=f, fill=(255, 255, 255, a), stroke_width=1, stroke_fill=(0, 0, 0, a))
    return save(Image.alpha_composite(im, l), path, out, "marked")


@cap("Add a border or frame.", OK("360 x 240"), path=I, width=20, _tier="write")
def image_border(path: str, width: int = 20, colour: str = "white", out: str = ""):
    from PIL import ImageOps
    return save(ImageOps.expand(op(path).convert("RGB"), width, col(colour)), path, out, "framed")


@cap("Round picture for a profile photo.", OK("200 x 200"), path=I, _tier="write")
def image_circle(path: str, out: str = ""):
    from PIL import Image, ImageDraw, ImageOps
    im = op(path).convert("RGBA")
    n = min(im.size)
    im = ImageOps.fit(im, (n, n), centering=(.5, .4))
    m = Image.new("L", (n * 2, n * 2))
    ImageDraw.Draw(m).ellipse((0, 0, n * 2, n * 2), fill=255)
    im.putalpha(m.resize((n, n)))
    return save(im, path, out, "circle", ".png")


@cap("Rounded corners.", OK("320 x 200"), path=I, _tier="write")
def image_round_corners(path: str, radius: int = 30, out: str = ""):
    from PIL import Image, ImageDraw
    im = op(path).convert("RGBA")
    m = Image.new("L", im.size)
    ImageDraw.Draw(m).rounded_rectangle((0, 0, im.width, im.height), radius, fill=255)
    im.putalpha(m)
    return save(im, path, out, "rounded", ".png")


@cap("Join pictures side by side or one above another.", OK("640 x 200"), files=lambda: [I(), I()], out=lambda: str(Path(I()).parent / "j.png"), _tier="write")
def image_join(files: list, vertical: bool = False, out: str = ""):
    from PIL import Image
    v = [op(f).convert("RGB") for f in files]
    if vertical:
        w = min(x.width for x in v)
        v = [x.resize((w, round(x.height * w / x.width))) for x in v]
        c = Image.new("RGB", (w, sum(x.height for x in v)), "white")
    else:
        h = min(x.height for x in v)
        v = [x.resize((round(x.width * h / x.height), h)) for x in v]
        c = Image.new("RGB", (sum(x.width for x in v), h), "white")
    n = 0
    for x in v:
        c.paste(x, (0, n) if vertical else (n, 0))
        n += x.height if vertical else x.width
    return save(c, files[0], out, "joined")


@cap("Cut a picture into a grid, as for an Instagram profile.", lambda g: "6 pieces" in g, path=I, columns=3, rows=2, _tier="write")
def image_split_grid(path: str, columns: int = 3, rows: int = 1):
    im, p = op(path), Path(path)
    im = im.convert("RGB") if im.mode in ("CMYK", "YCbCr", "LAB") else im      # PNG cannot hold print colours
    columns, rows = max(1, min(columns, 40)), max(1, min(rows, 40))
    d = p.with_name(p.stem + "-pieces")
    d.mkdir(exist_ok=True)
    for r in range(rows):
        for c in range(columns):
            im.crop((im.width * c // columns, im.height * r // rows, im.width * (c + 1) // columns, im.height * (r + 1) // rows)).save(d / f"{r + 1}-{c + 1}.png")
    return f"{rows * columns} pieces in {d}"


@cap("Meme captions, top and bottom.", OK("320 x 200"), path=I, top="when it", bottom="finally works", _tier="write")
def image_meme(path: str, top: str = "", bottom: str = "", out: str = ""):
    import textwrap
    from PIL import ImageDraw
    im = op(path).convert("RGB")
    d = ImageDraw.Draw(im)
    for t, y, a in ((top, 8, "ma"), (bottom, im.height - 8, "md")):
        if t:
            f = font(im.width / 11)
            d.multiline_text((im.width / 2, y), textwrap.fill(t.upper(), 20), font=f, fill="white", stroke_width=max(1, im.width // 200), stroke_fill="black", anchor=a, align="center")
    return save(im, path, out, "meme")


@cap("Hide part of a picture by blurring or pixelating it: a face, a number plate, an address.", OK("320 x 200"), path=I, left=10, top=10, right=100, bottom=60, _tier="write")
def image_hide_area(path: str, left: int, top: int, right: int, bottom: int, out: str = ""):
    im = op(path).convert("RGB")
    b = (max(0, left), max(0, top), min(im.width, right), min(im.height, bottom))
    if b[2] <= b[0] or b[3] <= b[1]:
        raise Bad("that area is empty")
    c = im.crop(b)
    # Few enough blocks that the original cannot be worked back out.
    n = max(2, min(8, c.width // 12))
    im.paste(c.resize((n, max(2, n * c.height // c.width))).resize(c.size, 0), b)
    return save(im, path, out, "hidden")


@cap("Make one colour transparent, such as a white background.", OK("320 x 200"), path=I, colour="#fafafa", _tier="write")
def image_remove_colour(path: str, colour: str = "white", tolerance: int = 30, out: str = ""):
    import numpy as np
    from PIL import Image
    a = np.array(op(path).convert("RGBA"))
    d = np.abs(a[..., :3].astype(int) - np.array(col(colour)[:3])).max(axis=2)
    a[..., 3] = np.where(d <= tolerance, 0, np.where(d <= tolerance * 2, (d - tolerance) * 255 // max(1, tolerance), a[..., 3]))
    return save(Image.fromarray(a), path, out, "cutout", ".png")


@cap("Trim plain borders off a picture or screenshot.", OK("231 x 131"), path=I, _tier="write")
def image_trim(path: str, out: str = ""):
    from PIL import Image, ImageChops
    im = op(path).convert("RGB")
    b = ImageChops.difference(im, Image.new("RGB", im.size, im.getpixel((0, 0)))).convert("L").point(lambda v: 255 if v > 12 else 0).getbbox()
    if not b:
        raise Bad("the whole picture is one colour")
    return save(im.crop(b), path, out, "trimmed")


@cap("Fit a picture to an exact size: wallpaper, story, banner, thumbnail or WxH.", OK("1080 x 1920"), path=I, size_name="story", _tier="write")
def image_fit(path: str, size_name: str, fill: str = "", out: str = ""):
    from PIL import Image, ImageOps
    s = {"story": (1080, 1920), "post": (1080, 1080), "portrait": (1080, 1350), "youtube": (1280, 720), "wallpaper": (1920, 1080), "banner": (1500, 500), "linkedin": (1584, 396), "social": (1200, 630), "a4": (2480, 3508)}.get(size_name.lower())
    m = re.fullmatch(r"(\d+)\s*[xX]\s*(\d+)", size_name)
    s = s or (m and (int(m[1]), int(m[2])))
    if not s or max(s) > 12000:
        raise Bad("use story, post, portrait, youtube, wallpaper, banner, linkedin, social, a4 or 800x600")
    im = op(path).convert("RGB")
    return save(ImageOps.pad(im, s, color=col(fill)) if fill else ImageOps.fit(im, s), path, out, size_name.lower().replace(" ", ""))


@cap("Passport photos laid out on a 4x6 inch sheet for printing.", OK("1800 x 1200"), path=I, _tier="write")
def passport_photo_sheet(path: str, width_mm: float = 35, height_mm: float = 45, out: str = ""):
    from PIL import Image, ImageOps
    k = 300 / 25.4
    w, h = round(width_mm * k), round(height_mm * k)
    im = ImageOps.expand(ImageOps.fit(op(path).convert("RGB"), (w, h), centering=(.5, .3)), 2, "#ccc")
    s = Image.new("RGB", (1800, 1200), "white")
    for y in range(25, 1200 - im.height, im.height + 25):
        for x in range(25, 1800 - im.width, im.width + 25):
            s.paste(im, (x, y))
    return save(s, path, out, "passport", ".jpg") + "\n(print at 100%, not 'fit to page')"


@cap("A favicon and app icons at every size a website needs.", lambda g: "favicon.ico" in g, path=I, _tier="write")
def make_icons(path: str):
    from PIL import ImageOps
    p = Path(path)
    im = ImageOps.fit(op(path).convert("RGBA"), (512, 512))
    d = p.with_name(p.stem + "-icons")
    d.mkdir(exist_ok=True)
    im.save(d / "favicon.ico", sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
    for n, k in (("apple-touch-icon", 180), ("icon-192", 192), ("icon-512", 512)):
        im.resize((k, k)).save(d / f"{n}.png")
    return f'favicon.ico and three PNGs in {d}\n<link rel="icon" href="/favicon.ico">\n<link rel="apple-touch-icon" href="/apple-touch-icon.png">'


@cap("The main colours in a picture.", "#", path=I, count=4)
def image_palette(path: str, count: int = 6):
    q = op(path).convert("RGB").resize((160, 160)).quantize(max(2, min(count, 24)))
    p, t = q.getpalette(), 160 * 160
    return [f"#{p[i * 3]:02x}{p[i * 3 + 1]:02x}{p[i * 3 + 2]:02x} {n / t:.0%}" for n, i in sorted(q.getcolors(), reverse=True)]


@cap("A picture as text characters.", lambda g: len(g.splitlines()) > 5, path=I, width=40)
def image_to_ascii(path: str, width: int = 80):
    g = op(path).convert("L")
    w = max(10, min(width, 200))
    g = g.resize((w, max(1, round(g.height * w / g.width * .5))))
    c = "@%#*+=-:. "
    b = g.tobytes()
    return "\n".join("".join(c[v * 9 // 255] for v in b[i:i + w]) for i in range(0, len(b), w))


@cap("Compare two pictures: how alike, and where they differ.", "100", first=I, second=I)
def image_compare(first: str, second: str):
    import numpy as np
    from PIL import ImageChops
    a, b = op(first).convert("RGB"), op(second).convert("RGB")
    n = "" if a.size == b.size else f"different sizes ({a.width}x{a.height}, {b.width}x{b.height}); compared after resizing\n"
    d = ImageChops.difference(a, b.resize(a.size)).convert("L")
    v = np.asarray(d)
    x = d.point(lambda k: 255 if k > 20 else 0).getbbox()
    return f"{n}{100 - v.mean() / 2.55:.1f}% the same, {(v > 20).mean():.1%} of pixels differ" + (f"\nall inside the box {x}" if x else "")


@cap("Photos in a folder that are nearly the same: resized copies, bursts, re-saves.", lambda g: True, folder=lambda: str(Path(I()).parent))
def similar_photos(folder: str, strictness: int = 5):
    from PIL import Image
    h = []
    from .files import walk
    for p, _ in walk(folder, 60):
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp", ".bmp") and len(h) < 5000:
            try:
                with Image.open(p) as im:
                    im.draft("L", (64, 64))
                    b = im.convert("L").resize((9, 8)).tobytes()
            except Exception:
                continue
            h.append((sum((b[r * 9 + c] > b[r * 9 + c + 1]) << (r * 8 + c) for r in range(8) for c in range(8)), p))
    o, used = [], set()
    for i, (a, p) in enumerate(h):
        if i in used:
            continue
        g = [j for j in range(i + 1, len(h)) if j not in used and bin(a ^ h[j][0]).count("1") <= strictness]
        if g:
            used.update(g)
            o.append(str(p) + "".join(f"\n   ~ {h[j][1]}" for j in g))
    return "\n".join(o[:60]) or f"no near-copies among {len(h)} pictures"


@cap("Blurry photos in a folder, worst first.", lambda g: True, folder=lambda: str(Path(I()).parent))
def find_blurry_photos(folder: str):
    import numpy as np
    from PIL import Image
    from .files import walk
    o = []
    for p, _ in walk(folder, 60):
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp"):
            try:
                with Image.open(p) as im:
                    a = np.asarray(im.convert("L").resize((400, 300)), float)
            except Exception:
                continue
            o.append(((4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:]).var(), p.name))
    return [f"{n} (sharpness {v:.0f})" for v, n in sorted(o)[:20] if v < 120] or "none look blurry"


@cap("A quote or announcement as a picture, ready to post.", OK("1080 x 1080"), text="Ship it", out=lambda: str(Path(I()).parent / "q.png"), _tier="write")
def quote_card(text: str, author: str = "", background: str = "#141821", colour: str = "#ffffff", out: str = ""):
    import textwrap
    from PIL import Image, ImageDraw
    im = Image.new("RGB", (1080, 1080), col(background))
    d = ImageDraw.Draw(im)
    for n in range(110, 30, -6):
        t = textwrap.fill(text, max(8, int(1500 / n)))
        b = d.multiline_textbbox((0, 0), t, font=font(n), spacing=n // 3)
        if b[2] < 880 and b[3] < 760:
            break
    d.multiline_text((540, 520), t, font=font(n), fill=col(colour), anchor="mm", align="center", spacing=n // 3)
    if author:
        d.text((540, 980), author, font=font(36), fill=col(colour), anchor="mm")
    return save(im, str(Path.home() / "Pictures" / "quote.png"), out, "card")


@cap("A smooth gradient wallpaper.", OK("640 x 360"), colours="#0c0e13, #6aa3ff", width=640, height=360, out=lambda: str(Path(I()).parent / "g.png"), _tier="write")
def gradient_wallpaper(colours: str, width: int = 1920, height: int = 1080, out: str = ""):
    import numpy as np
    from PIL import Image
    c = np.array([col(x)[:3] for x in items(colours)], float)
    if len(c) < 2 or width * height > 5e7:
        raise Bad("give two or more colours, and a sensible size")
    y, x = np.mgrid[0:height, 0:width]
    t = (x / width + y / height) / 2 * (len(c) - 1)
    i = np.minimum(t.astype(int), len(c) - 2)
    a = c[i] + (c[i + 1] - c[i]) * (t - i)[..., None]
    a += np.random.default_rng(0).uniform(-1, 1, a.shape)         # breaks up banding
    return save(Image.fromarray(np.clip(a, 0, 255).astype("uint8")), str(Path.home() / "Pictures" / "wallpaper.png"), out, "gradient")


@cap("A QR code saved as a picture, in any colours.", OK(" x "), text="https://x.com", out=lambda: str(Path(I()).parent / "qr.png"), _tier="write")
def qr_picture(text: str, colour: str = "black", background: str = "white", out: str = ""):
    import qrcode
    q = qrcode.QRCode(error_correction=qrcode.constants.ERROR_CORRECT_Q, box_size=12, border=4)
    q.add_data(text)
    im = q.make_image(fill_color=col(colour), back_color=col(background)).convert("RGB")
    return save(im, str(Path.home() / "Pictures" / "qr.png"), out, "code")


@cap("Every frame of a GIF as pictures.", lambda g: "4 frames" in g, path=made("a.gif"), _tier="write")
def gif_frames(path: str):
    from PIL import Image, ImageSequence
    p = P(path)
    d = p.with_name(p.stem + "-frames")
    d.mkdir(exist_ok=True)
    with Image.open(p) as im:
        for n, f in enumerate(ImageSequence.Iterator(im), 1):
            f.convert("RGBA").save(d / f"{n:03d}.png")
    return f"{n} frames in {d}"


@cap("Change a GIF's speed, or play it backwards.", lambda g: "->" in g, path=made("a.gif"), speed=2, _tier="write")
def gif_speed(path: str, speed: float = 1, reverse: bool = False, out: str = ""):
    from PIL import Image, ImageSequence
    with Image.open(P(path)) as im:
        f = [(x.convert("RGBA"), x.info.get("duration", 100)) for x in ImageSequence.Iterator(im)]
    f = f[::-1] if reverse else f
    q = free(Path(out) if out else Path(path).with_name(Path(path).stem + "-new.gif"))
    f[0][0].save(q, save_all=True, append_images=[x for x, _ in f[1:]], duration=[max(20, int(d / speed)) for _, d in f], loop=0, disposal=2)
    return f"{len(f)} frames -> {q}"


# ------------------------------------------------------------------ sound
def rd(path):
    import soundfile as sf
    p = P(path)
    try:
        x, r = sf.read(p, always_2d=True)
    except Exception:
        x, r = _decode(p)                      # phone recordings (m4a, aac, amr, opus) and the sound of videos
    if not len(x):
        raise Bad("that file has no sound in it")
    return x, r


def _decode(p):
    import av
    import numpy as np
    try:
        with av.open(str(p)) as c:
            if not c.streams.audio:
                raise Bad("that file has no sound in it")
            s = c.streams.audio[0]
            r, n = s.rate or 44100, min(s.channels or 1, 2)
            if c.duration and c.duration / 1e6 > 4 * 3600:
                raise Bad("that is over four hours long; split it first")
            to = av.AudioResampler("fltp", "mono" if n == 1 else "stereo", r)
            x = [g.to_ndarray() for f in c.decode(s) for g in to.resample(f)]
        return (np.concatenate(x, axis=1).T.astype("float64") if x else np.zeros((0, n))), r
    except (av.FFmpegError, OSError):
        raise Bad("that is not a sound file I can open, or it is damaged") from None


def wr(x, r, path, out, tag):
    import numpy as np
    import soundfile as sf
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(f"{p.stem}-{tag}{p.suffix if p.suffix.lower() in ('.wav', '.flac', '.ogg', '.mp3') else '.wav'}"))
    sf.write(q, np.clip(x, -1, 1), r)
    return f"{len(x) / r:.2f} s -> {q}"


@cap("Length, loudness and quality of a sound file, with anything wrong.", "2.00 s", path=A)
def audio_info(path: str):
    import numpy as np
    x, r = rd(path)
    pk, rms = np.abs(x).max(), np.sqrt((x**2).mean())
    db = lambda v: 20 * math.log10(max(v, 1e-9))
    n = [w for t, w in ((pk > .999, "it clips: too loud at the peaks"), (pk < .1, "very quiet"), (abs(x.mean()) > .02, "off-centre signal")) if t]
    return f"{len(x) / r:.2f} s, {r} Hz, {'mono' if x.shape[1] == 1 else 'stereo'}, {size(P(path).stat().st_size)}\npeak {db(pk):.1f} dB, average {db(rms):.1f} dB" + "".join(f"\n{w}" for w in n)


@cap("Cut out part of a sound file.", OK("1.00 s"), path=A, start=0.5, end=1.5, _tier="write")
def audio_trim(path: str, start: float, end: float, out: str = ""):
    x, r = rd(path)
    if not 0 <= start < min(end, len(x) / r + .01):
        raise Bad(f"it is {len(x) / r:.1f} seconds long")
    return wr(x[int(start * r):int(end * r)], r, path, out, "cut")


@cap("Join sound files one after another.", OK("4.00 s"), files=lambda: [A(), A()], out=lambda: str(Path(A()).parent / "j.wav"), _tier="write")
def audio_join(files: list, gap_seconds: float = 0, out: str = ""):
    import numpy as np
    v = [rd(f) for f in files]
    r = v[0][1]
    if any(s != r for _, s in v):
        raise Bad("they have different sample rates; convert them to match first")
    c = min(x.shape[1] for x, _ in v)
    o = []
    for x, _ in v:
        o += [x[:, :c], np.zeros((int(gap_seconds * r), c))]
    return wr(np.concatenate(o[:-1]), r, files[0], out, "joined")


@cap("Even out loudness so the peak is just below full.", OK("2.00 s"), path=A, _tier="write")
def audio_normalise(path: str, out: str = ""):
    import numpy as np
    x, r = rd(path)
    return wr(x / max(np.abs(x).max(), 1e-6) * .97, r, path, out, "loud")


@cap("Fade a sound in and out.", OK("2.00 s"), path=A, _tier="write")
def audio_fade(path: str, fade_in: float = 1, fade_out: float = 1, out: str = ""):
    import numpy as np
    x, r = rd(path)
    a, b = min(len(x), int(fade_in * r)), min(len(x), int(fade_out * r))
    if a:
        x[:a] *= np.linspace(0, 1, a)[:, None]
    if b:
        x[-b:] *= np.linspace(1, 0, b)[:, None]
    return wr(x, r, path, out, "faded")


@cap("Cut silence out of a recording.", lambda g: float(g.split()[0]) < 1.9, path=A, _tier="write")
def audio_remove_silence(path: str, threshold_db: float = -40, keep_seconds: float = 0.15, out: str = ""):
    import numpy as np
    x, r = rd(path)
    w = max(1, r // 50)
    n = len(x) // w
    if n < 5:
        raise Bad("that recording is too short to have pauses")
    e = np.sqrt((x[:n * w].mean(axis=1).reshape(n, w)**2).mean(axis=1))
    on = e > 10**(threshold_db / 20)
    k = int(keep_seconds * 50)
    on = np.convolve(on, np.ones(2 * k + 1), "full")[k:k + n] > 0      # "same" grows when the sound is shorter
    if not on.any():
        raise Bad("the whole recording is quieter than that")
    return wr(x[:n * w][np.repeat(on, w)], r, path, out, "tight") + f"\nwas {len(x) / r:.2f} s"


@cap("Speed a recording up or slow it down, keeping the pitch natural.", lambda g: .9 < float(g.split()[0]) < 1.1, path=A, speed=2, _tier="write")
def audio_speed(path: str, speed: float, out: str = ""):
    import numpy as np
    if not .25 <= speed <= 4:
        raise Bad("use a speed from 0.25 to 4")
    x, r = rd(path)
    N, h = 2048, 512                                   # overlap-add with best-match alignment
    n = int(len(x) / speed)
    y, w, g = np.zeros((n + 2 * N, x.shape[1])), np.hanning(N)[:, None], np.zeros((n + 2 * N, 1))
    m, prev = x.mean(axis=1), None
    for o in range(0, n, h):
        s = int(o * speed)
        if prev is not None and s + N + 256 < len(m):
            t = m[prev + h:prev + h + 512]
            c = range(max(0, s - 256), s + 256, 8)
            if len(t) == 512:
                s = max(c, key=lambda k: float(np.dot(m[k:k + 512], t)))
        f = x[s:s + N]
        if len(f) < N:
            f = np.pad(f, ((0, N - len(f)), (0, 0)))
        y[o:o + N] += f * w
        g[o:o + N] += w
        prev = s
    return wr((y / np.maximum(g, 1e-3))[:n], r, path, out, f"x{speed:g}")


@cap("Convert sound between wav, flac, ogg and mp3.", OK("2.00 s"), path=A, format="flac", _tier="write")
def audio_convert(path: str, format: str, mono: bool = False):
    f = format.lower().strip(".")
    if f not in ("wav", "flac", "ogg", "mp3"):
        raise Bad("wav, flac, ogg or mp3")
    x, r = rd(path)
    return wr(x.mean(axis=1, keepdims=True) if mono else x, r, path, str(Path(path).with_suffix("." + f)), "")


@cap("Play a recording backwards.", OK("2.00 s"), path=A, _tier="write")
def audio_reverse(path: str, out: str = ""):
    x, r = rd(path)
    return wr(x[::-1], r, path, out, "reversed")


@cap("What musical note a recording is playing, and how far out of tune.", "A4", path=A)
def audio_note(path: str):
    import numpy as np
    x, r = rd(path)
    m = x.mean(axis=1)
    c = len(m) // 2
    m = m[max(0, c - r // 2):c + r // 2]
    m = m - m.mean()
    f = np.fft.irfft(np.abs(np.fft.rfft(m, 2 * len(m)))**2)[:len(m)]
    lo, hi = r // 1500, min(len(f) - 2, r // 50)
    k = lo + int(np.argmax(f[lo:hi]))
    if f[0] <= 0 or f[k] / f[0] < .3:
        return "no clear single note"
    d = (f[k - 1] - f[k + 1]) / (2 * (f[k - 1] - 2 * f[k] + f[k + 1]) or 1)
    q = r / (k + d)
    n = 69 + 12 * math.log2(q / 440)
    s = round(n)
    return f"{'C C# D D# E F F# G G# A A# B'.split()[s % 12]}{s // 12 - 1}, {q:.1f} Hz, {(n - s) * 100:+.0f} cents"


@cap("The loudness of a recording drawn along time.", "0.0s", path=A)
def audio_waveform(path: str, width: int = 60):
    import numpy as np
    x, r = rd(path)
    v = [np.abs(c).max() if len(c) else 0 for c in np.array_split(x.mean(axis=1), width)]
    m = max(v) or 1
    return "".join(" ▁▂▃▄▅▆▇█"[int(k / m * 8)] for k in v) + f"\n0.0s{' ' * (width - 10)}{len(x) / r:.1f}s"


@cap("A metronome or test tone as a sound file.", OK("2.00 s"), bpm=120, seconds=2, out=lambda: str(Path(A()).parent / "m.wav"), _tier="write")
def make_metronome(bpm: float = 120, seconds: float = 30, beats: int = 4, tone_hz: float = 0, out: str = ""):
    import numpy as np
    r = 44100
    n = int(min(seconds, 900) * r)
    if tone_hz:
        x = .3 * np.sin(2 * np.pi * tone_hz * np.arange(n) / r)
    else:
        x = np.zeros(n)
        t = np.arange(int(.05 * r)) / r
        for i in range(int(seconds * bpm / 60) + 1):
            s = int(i * 60 / bpm * r)
            c = .7 * np.sin(2 * np.pi * (1500 if i % beats == 0 else 1000) * t) * np.exp(-t * 90)
            x[s:s + len(c)] += c[:max(0, n - s)]
    return wr(x[:, None], r, str(Path.home() / "Music" / "metronome.wav"), out, "click")


# -------------------------------------------------------------------- PDF
def pdf(path, password=""):
    import pypdf
    try:
        r = pypdf.PdfReader(P(path))
        if r.is_encrypted and not r.decrypt(password):
            raise Bad("it is locked; give the password")
        return r
    except pypdf.errors.PdfReadError as e:
        raise Bad(f"that PDF is damaged: {e}") from None


def pages(spec, n):
    o = []
    for x in str(spec).replace(" ", "").split(","):
        m = re.fullmatch(r"(\d+)?(-)?(\d+)?", x)
        if not m or not x:
            raise Bad(f"I cannot read {x!r}; try 1-3,5")
        a = int(m[1] or 1)
        b = int(m[3] or n) if m[2] else a
        if not (1 <= a <= n and 1 <= b <= n):
            raise Bad(f"it has {n} page{'s' * (n != 1)}")
        o += range(a - 1, b) if b >= a else range(a - 1, b - 2, -1)
    return o


def wp(w, path, out, tag):
    q = free(Path(out).expanduser() if out else Path(path).with_name(f"{Path(path).stem}-{tag}.pdf"))
    with open(q, "wb") as f:
        w.write(f)
    return f"{len(w.pages)} pages, {size(q.stat().st_size)} -> {q}"


@cap("Pages, size, title, author and whether a PDF has real text.", "3 pages", path=F)
def pdf_info(path: str):
    r = pdf(path)
    m = r.metadata or {}
    b = r.pages[0].mediabox
    t = sum(len(p.extract_text() or "") for p in r.pages[:5])
    return f"{len(r.pages)} pages, {float(b.width) / 72 * 25.4:.0f} x {float(b.height) / 72 * 25.4:.0f} mm, {size(P(path).stat().st_size)}\ntitle {m.get('/Title') or '-'}, author {m.get('/Author') or '-'}\n" + ("has real text" if t > 20 else "no text layer: it is pictures of pages, so it needs text recognition")


@cap("Turn PDF pages round.", OK("3 pages"), path=F, degrees=90, _tier="write")
def pdf_rotate(path: str, degrees: int = 90, which: str = "1-", out: str = ""):
    import pypdf
    r = pdf(path)
    w, s = pypdf.PdfWriter(), set(pages(which, len(r.pages)))
    for i, p in enumerate(r.pages):
        w.add_page(p.rotate(degrees) if i in s else p)
    return wp(w, path, out, "turned")


@cap("Remove pages from a PDF.", OK("2 pages"), path=F, which="2", _tier="write")
def pdf_delete_pages(path: str, which: str, out: str = ""):
    import pypdf
    r = pdf(path)
    s, w = set(pages(which, len(r.pages))), pypdf.PdfWriter()
    for i, p in enumerate(r.pages):
        if i not in s:
            w.add_page(p)
    if not len(w.pages):
        raise Bad("that would remove every page")
    return wp(w, path, out, "shorter")


@cap("Put PDF pages in a new order, or repeat or reverse them: '3,1-2' or '3-1'.", OK("3 pages"), path=F, order="3-1", _tier="write")
def pdf_reorder(path: str, order: str, out: str = ""):
    import pypdf
    r, w = pdf(path), pypdf.PdfWriter()
    for i in pages(order, len(r.pages)):
        w.add_page(r.pages[i])
    return wp(w, path, out, "reordered")


@cap("Two PDF pages on each sheet, to save paper.", OK("2 pages"), path=F, _tier="write")
def pdf_two_per_sheet(path: str, out: str = ""):
    import pypdf
    from pypdf import PageObject, Transformation as T
    r, w = pdf(path), pypdf.PdfWriter()
    for i in range(0, len(r.pages), 2):
        s = PageObject.create_blank_page(width=842, height=595)
        for k, p in enumerate(r.pages[i:i + 2]):
            z = min(411 / float(p.mediabox.width), 575 / float(p.mediabox.height))
            s.merge_transformed_page(p, T().scale(z).translate(10 + k * 411 + (411 - float(p.mediabox.width) * z) / 2 - 5, 10))
        w.add_page(s)
    return wp(w, path, out, "2up")


@cap("Lock a PDF with a password.", OK("3 pages"), path=F, password="open sesame", _tier="write")
def pdf_lock(path: str, password: str, out: str = ""):
    import pypdf
    if len(password) < 6:
        raise Bad("use six characters or more")
    w = pypdf.PdfWriter(clone_from=pdf(path))
    try:
        w.encrypt(password, algorithm="AES-256")
    except Exception:
        w.encrypt(password, algorithm="RC4-128")
    return wp(w, path, out, "locked")


@cap("Remove the password from a PDF you can open.", OK("3 pages"), path=F, password="", _tier="write")
def pdf_unlock(path: str, password: str, out: str = ""):
    import pypdf
    w = pypdf.PdfWriter()
    for p in pdf(path, password).pages:
        w.add_page(p)
    return wp(w, path, out, "unlocked")


@cap("Save every picture inside a PDF.", lambda g: "3 pictures" in g, path=F, _tier="write")
def pdf_pictures(path: str):
    d = Path(path).with_name(Path(path).stem + "-pictures")
    d.mkdir(exist_ok=True)
    n = 0
    for i, p in enumerate(pdf(path).pages, 1):
        for m in p.images:
            n += 1
            (d / f"page{i}-{n}{Path(m.name).suffix or '.png'}").write_bytes(m.data)
    return f"{n} pictures in {d}"


@cap("Make a PDF smaller by re-packing it and shrinking its pictures.", lambda g: "->" in g, path=F, _tier="write")
def pdf_shrink(path: str, quality: int = 60, out: str = ""):
    import pypdf
    w = pypdf.PdfWriter(clone_from=pdf(path))
    for p in w.pages:
        for m in p.images:
            try:
                if m.image.width * m.image.height > 40000:
                    m.replace(m.image.convert("RGB"), quality=quality)
            except Exception:
                continue
        p.compress_content_streams()
    w.compress_identical_objects()
    return wp(w, path, out, "smaller") + f"\nwas {size(P(path).stat().st_size)}"


@cap("Plain text or notes as a PDF.", OK("1 page"), text="Hello\n\nWorld", out=lambda: str(Path(F()).parent / "t.pdf"), _tier="write")
def text_to_pdf(text: str, title: str = "", out: str = ""):
    if not text.strip():
        raise Bad("there is no text to put in it")
    import html
    q = free(Path(out).expanduser() if out else Path.home() / "Documents" / f"{re.sub(r'[^A-Za-z0-9 _-]', '', title) or 'text'}.pdf")
    try:                                       # through the browser: real text, so it can be searched and copied, Hindi too
        from .library import printed
        n = printed(q, (f"<h1>{html.escape(title)}</h1>" if title else "") + f"<pre style='background:none;padding:0;font:inherit;white-space:pre-wrap'>{html.escape(text)}</pre>", title or "Text")
        return f"{n} page{'s' * (n > 1)}, {size(q.stat().st_size)} -> {q}"
    except (Bad, OSError):
        return _drawn_pdf(text, title, q)


def _drawn_pdf(text, title, q):
    """Without a browser: a picture of the text."""
    import textwrap
    from PIL import Image, ImageDraw
    f, b, W, H = font(30), font(46), 1240, 1754
    ls = [(title, b)] + [("", f)] if title else []
    for l in text.splitlines():
        ls += [(x, f) for x in (textwrap.wrap(l, 68) or [""])]
    pg, y, d = [], H, None
    for t, k in ls:
        if y > H - 130:
            pg.append(Image.new("RGB", (W, H), "white"))
            d, y = ImageDraw.Draw(pg[-1]), 110
        d.text((110, y), t, font=k, fill="#111")
        y += 70 if k is b else 44
    pg[0].save(q, save_all=True, append_images=pg[1:], resolution=150)
    return f"{len(pg)} page{'s' if len(pg) > 1 else ''}, {size(q.stat().st_size)} -> {q}"
