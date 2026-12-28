"""Video work with the FFmpeg that comes inside PyAV, so nothing has to be installed.

Frames are handled one at a time: a long video does not fill the memory.
Originals are never changed.
"""
from __future__ import annotations

import time
from fractions import Fraction
from pathlib import Path

from .core import Bad, cap, group, items, lines, num
from .files import P, free, size
from .fixtures import _LOCK, made, room

group("video")
W = {"_tier": "write"}
OK = lambda g: " -> " in g and Path(g.split(" -> ")[-1].split("\n")[0]).stat().st_size > 200


def V():
    """A two second film with sound, made once, for the examples."""
    with _LOCK:
        p = room() / "film.mp4"
        if not p.exists():
            import av
            import numpy as np
            from PIL import Image, ImageDraw
            with av.open(str(p), "w") as o:
                v = o.add_stream("libx264", 12)
                v.width, v.height, v.pix_fmt = 160, 120, "yuv420p"
                a = o.add_stream("aac", 44100)
                for i in range(24):
                    im = Image.new("RGB", (160, 120), "navy" if i < 12 else "orange")
                    ImageDraw.Draw(im).ellipse((i * 5, 40, i * 5 + 30, 70), fill="white")
                    o.mux(v.encode(av.VideoFrame.from_image(im)))
                x = (np.sin(np.arange(88200) * .06) * 9000).astype("int16")[None]
                f = av.AudioFrame.from_ndarray(x, "s16", "mono")
                f.rate = 44100
                for g in av.AudioResampler("fltp", "stereo", 44100).resample(f):
                    o.mux(a.encode(g))
                o.mux(v.encode())
                o.mux(a.encode())
    return str(p)


def opened(path):
    import av
    try:
        c = av.open(str(P(path)))
    except (av.FFmpegError, OSError):
        raise Bad("that is not a video or sound file I can open") from None
    return c


def film(path):
    c = opened(path)
    if not c.streams.video:
        c.close()
        raise Bad("that file has no picture in it")
    return c


def secs(t) -> float:
    """12, 1:30 or 1:02:03 as seconds."""
    try:
        v = 0.0
        for x in str(t).split(":"):
            v = v * 60 + float(x)
        return v
    except ValueError:
        raise Bad(f"{t!r} is not a time; write 90 or 1:30") from None


def dest(path, tag, out="", ext=".mp4"):
    p = Path(path)
    q = free(Path(out).expanduser() if out else p.with_name(f"{p.stem}-{tag}{ext}"))
    q.parent.mkdir(parents=True, exist_ok=True)
    return q


def _even(v):
    return max(2, int(v) // 2 * 2)


def remake(path, tag, out="", change=None, start=0.0, end=None, speed=1.0, sound=True, crf=21, fps=None, scale=None, max_minutes=180):
    """Re-encode, passing each picture through change(PIL image, seconds) if it is given."""
    import av
    q = dest(path, tag, out)
    n = 0
    with film(path) as c:
        vs = c.streams.video[0]
        vs.thread_type = "AUTO"
        dur = float(c.duration or 0) / 1e6
        end = min(end, dur) if end and dur else end or dur or 1e9
        if start >= end:
            raise Bad(f"the start is at or after the end; the video is {dur:.1f} seconds long")
        if (end - start) / speed > max_minutes * 60:
            raise Bad(f"that is longer than {max_minutes} minutes")
        rate = Fraction(fps or vs.average_rate or 25).limit_denominator(1001)
        with av.open(str(q), "w", options={"movflags": "faststart"}) as o:
            v, a, rs, k = None, None, None, 0
            has = sound and c.streams.audio
            if has:
                a = o.add_stream("aac", 44100)
                a.layout = "stereo"
                rs = av.AudioResampler("fltp", "stereo", 44100)
            if start:
                c.seek(int(start * 1e6))
            done_v = False
            held = []

            def put(pks):                              # every track must exist before the first write
                held.extend(pks)
                if v is not None:
                    o.mux(held)
                    held.clear()
            at = 0                                     # sound samples written so far
            for pk in c.demux([vs] + ([c.streams.audio[0]] if has else [])):
                for f in pk.decode():
                    t = f.time
                    if t is None or t < start - 1e-3:
                        continue
                    if t >= end:
                        done_v = done_v or isinstance(f, av.VideoFrame)
                        continue
                    if isinstance(f, av.VideoFrame):
                        want = int((t - start) / speed * rate + .5)
                        if want < k and n:
                            continue                   # faster than the output rate: skip
                        if change or scale:
                            im = f.to_image()
                            if change:
                                im = change(im, t)
                            if scale:
                                im = im.resize(scale)
                            if im.width % 2 or im.height % 2:
                                im = im.crop((0, 0, _even(im.width), _even(im.height)))
                            f = av.VideoFrame.from_image(im)
                        elif f.width % 2 or f.height % 2:
                            f = f.reformat(_even(f.width), _even(f.height))
                        if v is None:
                            v = o.add_stream("libx264", rate)
                            v.width, v.height, v.pix_fmt = f.width, f.height, "yuv420p"
                            v.options = {"crf": str(crf), "preset": "veryfast"}
                        f = f.reformat(format="yuv420p")
                        f.pts, f.time_base = max(want, k), 1 / rate
                        o.mux(v.encode(f))
                        k, n = max(want, k) + 1, n + 1
                    elif speed == 1:
                        f.pts = None
                        for g in rs.resample(f):
                            g.pts, g.time_base = at, Fraction(1, 44100)
                            at += g.samples
                            put(a.encode(g))
                    else:
                        import numpy as np
                        for g in rs.resample(f):
                            x = g.to_ndarray()
                            i = np.linspace(0, x.shape[1] - 1, max(1, int(x.shape[1] / speed)))
                            y = np.stack([np.interp(i, np.arange(x.shape[1]), r) for r in x]).astype("float32")
                            h = av.AudioFrame.from_ndarray(y, "fltp", "stereo")
                            h.rate, h.pts, h.time_base = 44100, at, Fraction(1, 44100)
                            at += h.samples
                            put(a.encode(h))
                if done_v:
                    break
            if v is None:
                raise Bad("there is no picture in that part")
            o.mux(v.encode())
            if a:
                put(a.encode())
    return f"{k / rate:.1f} s, {size(q.stat().st_size)} (was {size(Path(path).stat().st_size)}) -> {q}"


def writer(q, w, h, fps, crf=21):
    import av
    o = av.open(str(q), "w", options={"movflags": "faststart"})
    v = o.add_stream("libx264", Fraction(fps).limit_denominator(1001))
    v.width, v.height, v.pix_fmt = _even(w), _even(h), "yuv420p"
    v.options = {"crf": str(crf), "preset": "veryfast"}
    return o, v


@cap("What a video or sound file is: length, size, codec, frame rate, sound.", "160 x 120", path=V)
def video_info(path: str):
    with opened(path) as c:
        o = [f"{float(c.duration or 0) / 1e6:.1f} s, {size(P(path).stat().st_size)}, {c.format.long_name}"]
        for s in c.streams:
            if s.type == "video":
                o.append(f"picture: {s.width} x {s.height}, {float(s.average_rate or 0):.3g} a second, {s.codec_context.name}")
            elif s.type == "audio":
                o.append(f"sound: {s.codec_context.name}, {s.rate} Hz, {s.channels} channels")
            else:
                o.append(s.type)
        return "\n".join(o)


@cap("Cut a part out of a video. Times like 90 or 1:30.", OK, **W, path=V, start="0.5", end="1.5")
def video_trim(path: str, start: str = "0", end: str = "", out: str = ""):
    return remake(path, "cut", out, start=secs(start), end=secs(end) if end else None)


@cap("Make a video file smaller. Level: light, medium or strong.", OK, **W, path=V, level="medium")
def video_compress(path: str, level: str = "medium", out: str = ""):
    k = {"light": (24, 1920), "medium": (28, 1280), "strong": (32, 854)}.get(level)
    if not k:
        raise Bad("level is light, medium or strong")
    with film(path) as c:
        s = c.streams.video[0]
        w, h = s.width, s.height
    m = min(1, k[1] / max(w, h))
    return remake(path, "small", out, crf=k[0], scale=(_even(w * m), _even(h * m)) if m < 1 else None)


@cap("Change a video's size by width, keeping its shape.", OK, **W, path=V, width=80)
def video_resize(path: str, width: int, out: str = ""):
    with film(path) as c:
        s = c.streams.video[0]
        w, h = s.width, s.height
    n = _even(max(16, min(width, 7680)))
    return remake(path, f"{n}w", out, scale=(n, _even(h * n / w)))


@cap("Turn any video into an MP4 that plays everywhere.", OK, **W, path=V)
def video_to_mp4(path: str, out: str = ""):
    return remake(path, "mp4", out)


@cap("Speed a video up or slow it down. 2 is twice as fast. The pitch of the sound changes too.", OK, **W, path=V, times=2)
def video_speed(path: str, times: float, keep_sound: bool = True, out: str = ""):
    if not .1 <= times <= 100:
        raise Bad("times is between 0.1 and 100")
    return remake(path, f"{times:g}x", out, speed=times, sound=keep_sound and times <= 4)


@cap("Remove the sound from a video.", OK, **W, path=V)
def video_mute(path: str, out: str = ""):
    return remake(path, "silent", out, sound=False)


@cap("Turn a video by 90, 180 or 270 degrees.", OK, **W, path=V, degrees=90)
def video_rotate(path: str, degrees: int = 90, out: str = ""):
    if degrees % 360 not in (90, 180, 270):
        raise Bad("degrees is 90, 180 or 270")
    return remake(path, f"turned{degrees}", out, change=lambda im, t: im.rotate(-degrees, expand=True))


@cap("Change a video's shape for phones or posts: 9:16, 1:1, 4:5 or 16:9. Fills with a blurred copy, or crops.", OK, **W, path=V, shape="9:16")
def video_shape(path: str, shape: str = "9:16", crop: bool = False, out: str = ""):
    from PIL import ImageFilter, ImageOps
    try:
        a, b = (int(x) for x in shape.split(":"))
    except ValueError:
        raise Bad("write the shape like 9:16") from None

    def go(im, _):
        w, h = im.size
        if crop:
            s = (min(w, h * a // b), min(h, w * b // a))
            return ImageOps.fit(im, (_even(s[0]), _even(s[1])))
        s = (_even(max(w, h * a / b)), _even(max(h, w * b / a)))
        bg = ImageOps.fit(im.resize((max(2, w // 8), max(2, h // 8))), (max(2, s[0] // 8), max(2, s[1] // 8))).filter(ImageFilter.GaussianBlur(6)).resize(s)
        bg.paste(im, ((s[0] - w) // 2, (s[1] - h) // 2))
        return bg
    return remake(path, shape.replace(":", "x"), out, change=go)


@cap("Keep only part of the picture. Numbers are percent of width and height.", OK, **W, path=V, left=10, top=10, right=90, bottom=90)
def video_crop(path: str, left: float, top: float, right: float, bottom: float, out: str = ""):
    if not (0 <= left < right <= 100 and 0 <= top < bottom <= 100):
        raise Bad("the numbers go from 0 to 100, left before right and top before bottom")
    return remake(path, "crop", out, change=lambda im, t: im.crop((int(im.width * left / 100), int(im.height * top / 100), int(im.width * right / 100), int(im.height * bottom / 100))))


def _text(im, text, where="bottom", percent=7):
    from PIL import ImageDraw
    from .images_more import fnt
    d = ImageDraw.Draw(im)
    s = im.height * percent / 100
    f = fnt(s, True)
    while d.textlength(max(text.split("\n"), key=len), font=f) > im.width * .94 and s > 9:
        s *= .9
        f = fnt(s, True)
    y, a = {"top": (im.height * .05, "ma"), "middle": (im.height / 2, "mm")}.get(where, (im.height * .94, "md"))
    d.multiline_text((im.width / 2, y), text, font=f, fill="white", anchor=a, align="center", stroke_width=max(1, int(s / 12)), stroke_fill="black")
    return im


@cap("Write words on a video, for all of it or between two times.", OK, **W, path=V, text="Hello", start="0", end="1")
def video_add_text(path: str, text: str, position: str = "bottom", start: str = "0", end: str = "", out: str = ""):
    a, b = secs(start), secs(end) if end else 1e9
    return remake(path, "text", out, change=lambda im, t: _text(im, text, position) if a <= t < b else im)


def _srt(p):
    import re
    o = []
    for m in re.finditer(r"([\d:]+[,.]\d+)\s*-->\s*([\d:]+[,.]\d+)[^\n]*\n(.*?)(?=\n\s*\n|\Z)", P(p).read_text("utf-8-sig").replace("\r", ""), re.S):
        o.append((secs(m[1].replace(",", ".")), secs(m[2].replace(",", ".")), re.sub(r"<[^>]+>", "", m[3]).strip()))
    if not o:
        raise Bad("there are no subtitles in that file; it should be .srt or .vtt")
    return o


def _sub():
    p = room() / "s.srt"
    p.write_text("1\n00:00:00,200 --> 00:00:01,000\nHi there\n", encoding="utf-8")
    return str(p)


@cap("Put subtitles from an .srt or .vtt file into the picture, so they always show.", OK, **W, path=V, subtitles=_sub)
def video_burn_subtitles(path: str, subtitles: str, out: str = ""):
    s = _srt(subtitles)
    return remake(path, "subtitled", out, change=lambda im, t: next((_text(im, x, percent=6) for a, b, x in s if a <= t <= b), im))


@cap("Put a logo or picture in a corner of a video.", OK, **W, path=V, logo=made("img1.png"), corner="top right")
def video_logo(path: str, logo: str, corner: str = "bottom right", width_percent: float = 15, out: str = ""):
    from PIL import Image
    lg = Image.open(P(logo)).convert("RGBA")
    kept = {}

    def go(im, _):
        w = max(8, int(im.width * max(2, min(width_percent, 100)) / 100))
        s = kept.setdefault(w, lg.resize((w, max(1, lg.height * w // lg.width))))
        m = im.width // 40
        im.paste(s, (m if "left" in corner else im.width - w - m, m if "top" in corner else im.height - s.height - m), s)
        return im
    return remake(path, "logo", out, change=go)


@cap("Fade a video in from black and out to black.", OK, **W, path=V, seconds=0.5)
def video_fade(path: str, seconds: float = 1, out: str = ""):
    from PIL import ImageEnhance
    with film(path) as c:
        d = float(c.duration or 0) / 1e6
    s = max(.1, min(seconds, d / 2 or 1))
    return remake(path, "fade", out, change=lambda im, t: ImageEnhance.Brightness(im).enhance(max(0, min(1, t / s, (d - t) / s))) if t < s or t > d - s else im)


@cap("Take the sound (audio track) out of a video such as an mp4 or lecture and save it as a WAV file.", OK, **W, path=V)
def video_get_sound(path: str, out: str = ""):
    import av
    import numpy as np
    import soundfile as sf
    q = dest(path, "sound", out, ".wav")
    with opened(path) as c:
        if not c.streams.audio:
            raise Bad("that video has no sound")
        rs = av.AudioResampler("s16", "stereo", 44100)
        with sf.SoundFile(q, "w", 44100, 2) as w:
            n = 0
            for f in c.decode(audio=0):
                f.pts = None
                for g in rs.resample(f):
                    w.write(np.asarray(g.to_ndarray()).reshape(-1, 2))
                    n += g.samples
    return f"{n / 44100:.1f} s, {size(q.stat().st_size)} -> {q}"


@cap("Put a different sound on a video, such as music or a voice. It stops when the video does.", OK, **W, path=V, sound=made("a.wav"))
def video_replace_sound(path: str, sound: str, out: str = ""):
    import av
    q = dest(path, "newsound", out)
    with film(path) as c, opened(sound) as s, av.open(str(q), "w", options={"movflags": "faststart"}) as o:
        if not s.streams.audio:
            raise Bad("there is no sound in the second file")
        vs = c.streams.video[0]
        v = o.add_stream("libx264", vs.average_rate or 25)
        v.width, v.height, v.pix_fmt = _even(vs.width), _even(vs.height), "yuv420p"
        v.options = {"crf": "20", "preset": "veryfast"}
        a = o.add_stream("aac", 44100)
        a.layout = "stereo"
        d = 0
        r = v.codec_context.framerate or Fraction(25)
        k = 0
        for f in c.decode(vs):
            d = f.time or d
            f = f.reformat(v.width, v.height, "yuv420p")
            f.pts, f.time_base = k, 1 / r
            k += 1
            o.mux(v.encode(f))
        o.mux(v.encode())
        rs, at = av.AudioResampler("fltp", "stereo", 44100), 0
        for f in s.decode(audio=0):
            f.pts = None
            for g in rs.resample(f):
                g.pts, g.time_base = at, Fraction(1, 44100)
                at += g.samples
                o.mux(a.encode(g))
            if at / 44100 >= d:
                break
        o.mux(a.encode())
    return f"{d:.1f} s, {size(q.stat().st_size)} -> {q}"


@cap("Save one picture from a video at a time.", lambda g: OK(g) and "160 x 120" in g, **W, path=V, at="1")
def video_picture(path: str, at: str = "0", out: str = ""):
    with film(path) as c:
        t = secs(at)
        c.seek(int(t * 1e6))
        f = next((f for f in c.decode(video=0) if f.time is not None and f.time >= t - 1e-3), None)
        if f is None:
            raise Bad("the video is shorter than that")
        q = dest(path, f"at{t:g}", out, ".png")
        f.to_image().save(q)
        return f"{f.width} x {f.height}, {size(q.stat().st_size)} -> {q}"


@cap("One picture showing moments across a whole video, with their times.", OK, **W, path=V, pictures=4)
def video_overview(path: str, pictures: int = 12, out: str = ""):
    from PIL import Image
    n = max(2, min(pictures, 48))
    ims = []
    with film(path) as c:
        d = float(c.duration or 0) / 1e6
        for i in range(n):
            t = d * (i + .5) / n
            c.seek(int(t * 1e6))
            f = None
            for f in c.decode(video=0):            # a seek stops at a key picture before the time
                if (f.time or 0) >= t - 1e-3:
                    break
            if f:
                im = f.to_image()
                ims.append(_text(im.resize((320, max(1, im.height * 320 // im.width))), f"{int(t // 60)}:{t % 60:04.1f}", percent=10))
    if not ims:
        raise Bad("no picture could be read")
    k = min(4, len(ims))
    h = ims[0].height
    s = Image.new("RGB", (k * 326 + 6, -(-len(ims) // k) * (h + 6) + 6), "#14161c")
    for i, im in enumerate(ims):
        s.paste(im, (6 + i % k * 326, 6 + i // k * (h + 6)))
    q = dest(path, "overview", out, ".jpg")
    s.save(q, quality=88)
    return f"{len(ims)} pictures, {size(q.stat().st_size)} -> {q}"


@cap("Turn part of a video into a GIF.", OK, **W, path=V, start="0", seconds=1, width=120)
def video_to_gif(path: str, start: str = "0", seconds: float = 4, width: int = 420, fps: int = 10, out: str = ""):
    a, L, nxt = secs(start), [], 0.0
    s, w, r = max(.2, min(seconds, 20)), max(40, min(width, 900)), max(2, min(fps, 25))
    with film(path) as c:
        c.seek(int(a * 1e6))
        for f in c.decode(video=0):
            t = (f.time or 0) - a
            if t < -1e-3:
                continue
            if t >= s:
                break
            if t >= nxt - 1e-6:
                im = f.to_image()
                L.append(im.resize((w, max(1, im.height * w // im.width))).quantize(128))
                nxt += 1 / r
    if not L:
        raise Bad("the video is shorter than that")
    q = dest(path, "clip", out, ".gif")
    L[0].save(q, save_all=True, append_images=L[1:], duration=int(1000 / r), loop=0, optimize=True)
    return f"{len(L)} pictures, {size(q.stat().st_size)} -> {q}"


@cap("Join videos one after another. They take the size of the first; sound is kept.", OK, **W, paths=lambda: f"{V()}\n{V()}", out=lambda: str(room() / "joined.mp4"))
def video_join(paths: str, out: str = ""):
    import av
    from PIL import ImageOps
    L = [str(P(x)) for x in items(paths)]
    if len(L) < 2:
        raise Bad("give at least two videos, one on each line")
    with film(L[0]) as c:
        s = c.streams.video[0]
        w, h, r = _even(s.width), _even(s.height), Fraction(s.average_rate or 25).limit_denominator(1001)
    q = dest(L[0], "joined", out)
    o, v = writer(q, w, h, r)
    a = o.add_stream("aac", 44100)
    a.layout = "stereo"
    k = at = 0
    with o:
        for p in L:
            base = k
            with film(p) as c:
                rs = av.AudioResampler("fltp", "stereo", 44100)
                sa = max(at, int(base / r * 44100))
                for f in c.decode(*([c.streams.video[0]] + ([c.streams.audio[0]] if c.streams.audio else []))):
                    if isinstance(f, av.VideoFrame):
                        want = base + int((f.time or 0) * r + .5)
                        if want < k:
                            continue
                        f = f.reformat(w, h, "yuv420p") if (f.width, f.height) == (w, h) else av.VideoFrame.from_image(ImageOps.pad(f.to_image(), (w, h))).reformat(format="yuv420p")
                        f.pts, f.time_base = want, 1 / r
                        k = want + 1
                        o.mux(v.encode(f))
                    else:
                        f.pts = None
                        for g in rs.resample(f):
                            g.pts, g.time_base = sa, Fraction(1, 44100)
                            sa += g.samples
                            o.mux(a.encode(g))
                at = sa
        o.mux(v.encode())
        o.mux(a.encode())
    return f"{len(L)} videos, {k / r:.1f} s, {size(q.stat().st_size)} -> {q}"


@cap("Make a video from pictures, with music if you give it.", OK, **W, pictures=lambda: f"{made('img1.png')()}\n{made('img2.png')()}", seconds_each=0.5, out=lambda: str(room() / "show.mp4"))
def pictures_to_video(pictures: str, seconds_each: float = 3, width: int = 1280, height: int = 720, music: str = "", out: str = ""):
    import av
    from PIL import Image, ImageOps
    L = [P(x) for x in items(pictures)][:300]
    w, h = _even(max(64, min(width, 3840))), _even(max(64, min(height, 2160)))
    q = dest(L[0], "show", out)
    o, v = writer(q, w, h, 12)
    n = max(1, int(12 * max(.2, min(seconds_each, 60))))
    k, last = 0, None
    with o:
        for p in L:
            im = ImageOps.pad(ImageOps.exif_transpose(Image.open(p)).convert("RGB"), (w, h))
            for i in range(n):
                g = Image.blend(last, im, (i + 1) / 5) if last and i < 4 else im
                f = av.VideoFrame.from_image(g).reformat(format="yuv420p")
                f.pts, f.time_base = k, Fraction(1, 12)
                k += 1
                o.mux(v.encode(f))
            last = im
        o.mux(v.encode())
    r = f"{len(L)} pictures, {k / 12:.1f} s, {size(q.stat().st_size)} -> {q}"
    return video_replace_sound(str(q), music) if music else r


@cap("Find where the scene changes in a video, for cutting or notes.", "1.0", path=V)
def video_scenes(path: str, sensitivity: float = 50):
    import numpy as np
    o, last, th = ["0:00.0"], None, 60 * (1 - max(1, min(sensitivity, 95)) / 100)
    end = time.monotonic() + 90
    with film(path) as c:
        c.streams.video[0].thread_type = "AUTO"
        for f in c.decode(video=0):
            x = f.reformat(48, 27, "rgb24").to_ndarray().astype("int16")
            if last is not None and np.abs(x - last).mean() > th:
                o.append(f"{int(f.time // 60)}:{f.time % 60:04.1f}")
            last = x
            if time.monotonic() > end:
                o.append(f"stopped at {f.time:.0f} s; the video is long")
                break
    return f"{len(o)} scenes start at\n" + "\n".join(o[:200])


@cap("Remove still, silent-looking parts: keeps only where the picture moves. Good for screen recordings.", OK, **W, path=V)
def video_skip_still(path: str, out: str = "", still_seconds: float = 1.0):
    import av
    import numpy as np
    q = dest(path, "moving", out)
    with film(path) as c:
        s = c.streams.video[0]
        r = Fraction(s.average_rate or 25).limit_denominator(1001)
        o, v = writer(q, s.width, s.height, r)
        k, last, calm, n = 0, None, 0, 0
        with o:
            for f in c.decode(s):
                x = f.reformat(64, 36, "gray").to_ndarray().astype("int16")
                calm = calm + 1 if last is not None and np.abs(x - last).max() < 6 else 0
                last, n = x, n + 1
                if calm <= still_seconds * r:
                    f = f.reformat(v.width, v.height, "yuv420p")
                    f.pts, f.time_base = k, 1 / r
                    k += 1
                    o.mux(v.encode(f))
            o.mux(v.encode())
    return f"{n / r:.1f} s became {k / r:.1f} s, no sound, {size(q.stat().st_size)} -> {q}"


@cap("Record the screen to a video for some seconds. Monitor 0 is all of them.", lambda g: "recorded" in g, _tier="exec", seconds=1, monitor=1, out=lambda: str(room() / "screen.mp4"))
def record_screen(seconds: float = 15, monitor: int = 1, fps: int = 10, width: int = 1600, out: str = ""):
    import av
    import mss
    from PIL import Image
    s, r = max(1, min(seconds, 600)), max(2, min(fps, 24))
    q = free(Path(out).expanduser() if out else Path.home() / "Videos" / f"screen-{time.strftime('%Y%m%d-%H%M%S')}.mp4")
    q.parent.mkdir(parents=True, exist_ok=True)
    with mss.mss() as m:
        if not 0 <= monitor < len(m.monitors):
            raise Bad(f"there are {len(m.monitors) - 1} monitors")
        b = m.monitors[monitor]
        k = min(1, width / b["width"])
        w, h = _even(b["width"] * k), _even(b["height"] * k)
        o, v = writer(q, w, h, r, 24)
        t0, last = time.perf_counter(), -1
        with o:
            while (t := time.perf_counter() - t0) < s:
                i = int(t * r)
                if i == last:
                    time.sleep(.004)
                    continue
                g = m.grab(b)
                f = av.VideoFrame.from_image(Image.frombytes("RGB", g.size, g.rgb).resize((w, h))).reformat(format="yuv420p")
                f.pts, f.time_base, last = i, Fraction(1, r), i
                o.mux(v.encode(f))
            o.mux(v.encode())
    return f"recorded {s:g} s of monitor {monitor}, {size(q.stat().st_size)} -> {q}"
