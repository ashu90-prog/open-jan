"""Video, sound, pictures and screen capture: the jobs that were still missing.

Ideas from LosslessCut (cutting without re-encoding), ShareX (scrolling
capture, timed captures, colour and size measuring), HandBrake, Czkawka's
video tools, MusicBrainz Picard, digiKam and Photoview. Originals stay as they
are; results are new files."""
import itertools
import json
import math
import re
import time
from collections import defaultdict
from datetime import datetime
from fractions import Fraction
from pathlib import Path

from .core import TRIAL, Bad, cap, group, items, lines, num
from .files import P, free, size, walk
from .fixtures import _LOCK, made, room
from .video import OK, V, dest, film, opened, remake, secs, writer

group("video, photos and capture")
W = {"_tier": "write"}
IM = made("img1.png")
AU = made("a.wav")
NO = itertools.count(1)
HAS = lambda g: len(str(g)) > 3
on = lambda: getattr(TRIAL, "on", False)


# --- without re-encoding: seconds instead of minutes, no loss ----------------------------------------

def steps():
    """Gives each packet a decode time. Matroska leaves the first ones out, and
    dropping those would drop the opening picture and everything built on it."""
    last: dict = {}

    def step(p) -> bool:
        if p.size == 0 or p.dts is None and p.pts is None:
            return False                       # the empty packet that ends a stream
        k = p.stream.index
        if p.dts is None:
            p.dts = min(p.pts, last[k] + 1) if k in last else p.pts
        if k in last and p.dts <= last[k]:
            p.dts = last[k] + 1
            if p.pts is not None and p.pts < p.dts:
                p.pts = p.dts
        last[k] = p.dts
        return True
    return step


def remux(path, q, start=0.0, end=None, keep=None, extra=()):
    """Copy packets as they are. Cuts land on key frames."""
    import av
    with opened(path) as c, av.open(str(q), "w") as o:
        src = [s for s in c.streams if s.type in ("video", "audio", "subtitle") and (keep is None or s.index in keep)]
        if not src:
            raise Bad("nothing would be left")
        m = {}
        for s in src:
            try:
                m[s.index] = o.add_stream_from_template(s)
            except (ValueError, av.FFmpegError):
                continue
        for k, v in c.metadata.items():
            o.metadata[k] = v
        if start:
            c.seek(int(start * 1e6), backward=True)
        zero, step = None, steps()
        for p in c.demux([s for s in src if s.index in m]):
            if not step(p):
                continue
            t = float((p.pts if p.pts is not None else p.dts) * p.time_base)
            if zero is None:
                if p.stream.type == "video" and not p.is_keyframe:
                    continue
                zero = float(p.dts * p.time_base) if start else 0.0
            if end is not None and t >= end:
                if p.stream.type == "video":
                    break
                continue
            d = round(zero / p.time_base)
            p.pts = p.pts - d if p.pts is not None else None
            p.dts -= d
            if p.dts < 0 and start:
                continue
            p.stream = m[p.stream.index]
            o.mux(p)
    return q


@cap("Cut part of a video in seconds, with no loss of quality. The start moves back to the nearest key frame; use video_trim for an exact cut.", OK, path=V, start="0", end="1", **W)
def video_cut_quick(path: str, start: str = "0", end: str = "", out: str = ""):
    q = dest(path, "cut", out, Path(path).suffix)
    remux(path, q, secs(start), secs(end) if end else None)
    with opened(q) as c:
        return f"{float(c.duration or 0) / 1e6:.1f} s, no quality lost, {size(q.stat().st_size)} -> {q}"


@cap("Change a video's container without re-encoding, such as MKV or MOV to MP4, in seconds.", OK, path=V, to="mkv", **W)
def video_change_container(path: str, to: str = "mp4", out: str = ""):
    import av
    q = dest(path, "as", out, "." + to.lower().lstrip("."))
    try:
        remux(path, q)
    except (av.FFmpegError, ValueError):
        q.unlink(missing_ok=True)
        raise Bad(f"{to} cannot hold what is inside; use video_to_mp4 to convert it") from None
    return f"no quality lost, {size(q.stat().st_size)} -> {q}"


@cap("The tracks inside a video: pictures, every sound language, every subtitle, with the numbers used by the track tools.", "audio", path=V)
def video_tracks(path: str):
    with opened(path) as c:
        return "\n".join(f"{s.index}  {s.type}  {s.codec_context.name if s.codec_context else '?'}" + (f"  {s.metadata['language']}" if "language" in s.metadata else "") + (f"  {s.metadata['title']}" if "title" in s.metadata else "") for s in c.streams)


@cap("Keep only some tracks of a video (numbers from video_tracks), for example to drop extra languages. Nothing is re-encoded.", OK, path=V, keep="0", **W)
def video_keep_tracks(path: str, keep: str, out: str = ""):
    q = dest(path, "tracks", out, Path(path).suffix)
    remux(path, q, keep={int(x) for x in re.findall(r"\d+", keep)})
    return f"{size(q.stat().st_size)} -> {q}"


@cap("Cut a video into equal pieces of so many minutes (0.5 is 30 seconds), without re-encoding. Good for WhatsApp status.", "pieces", path=V, minutes=0.02, **W)
def video_split_every(path: str, minutes: float = 1):
    with opened(path) as c:
        d = float(c.duration or 0) / 1e6
    s = max(1.0, minutes * 60)
    n = math.ceil(d / s - .02)
    if n > 200:
        raise Bad(f"that would be {n} pieces")
    o = []
    for i in range(max(1, n)):
        q = dest(path, f"part{i + 1:02}", "", Path(path).suffix)
        o.append(remux(path, q, i * s, min(d + 1, (i + 1) * s)).name)
    return f"{len(o)} pieces beside the video: " + ", ".join(o[:10])


@cap("Chapters in a video, or add chapters from lines like '0:00 Start' (a new copy, nothing re-encoded).", OK, path=V, chapters="0:00 Start\n0:01 End", **W)
def video_chapters(path: str, chapters: str = "", out: str = ""):
    import av
    if not chapters.strip():
        with opened(path) as c:
            return "\n".join(f"{int(x['start'] * x['time_base']) // 60}:{int(x['start'] * x['time_base']) % 60:02} {x['metadata'].get('title', '')}" for x in c.chapters()) or "it has no chapters"
    e = [(secs(m[1]), m[2].strip()) for x in lines(chapters) if (m := re.match(r"\s*([\d:.]+)\s*[-–]?\s*(.+)", x))]
    if not e:
        raise Bad("write chapters like: 0:00 Start")
    q = dest(path, "chapters", out, Path(path).suffix)
    with opened(path) as c, av.open(str(q), "w") as o:
        d = float(c.duration or 0) / 1e6
        m = {s.index: o.add_stream_from_template(s) for s in c.streams if s.type in ("video", "audio")}
        o.set_chapters([{"id": i, "start": int(a * 1000), "end": int((e[i + 1][0] if i + 1 < len(e) else max(d, a + 1)) * 1000), "time_base": Fraction(1, 1000), "metadata": {"title": t}} for i, (a, t) in enumerate(e)])
        step = steps()
        for p in c.demux([s for s in c.streams if s.index in m]):
            if step(p):
                p.stream = m[p.stream.index]
                o.mux(p)
    return f"{len(e)} chapters -> {q}"


# --- finding things in videos --------------------------------------------------------------------------

def sound(path, rate=16000):
    """The sound of a file as small arrays, in order."""
    import av
    with opened(path) as c:
        if not c.streams.audio:
            raise Bad("that file has no sound")
        r = av.AudioResampler("s16", "mono", rate)
        for f in c.decode(audio=0):
            for g in r.resample(f):
                yield g.to_ndarray()[0]


def loud(path, step=.1):
    """Loudness (dB) for every step of time."""
    import numpy as np
    n, buf, o = int(16000 * step), np.zeros(0, "int16"), []
    for a in sound(path):
        buf = np.concatenate([buf, a])
        while len(buf) >= n:
            o.append(20 * math.log10(max(1e-5, float(np.sqrt(np.mean((buf[:n] / 32768.0) ** 2))))))
            buf = buf[n:]
    return o


T = lambda s: f"{int(s) // 60}:{s % 60:04.1f}"


@cap("The quiet stretches of a video or recording, with times: where to cut.", "0:00.0", path=AU)
def media_quiet_parts(path: str, quieter_than_db: float = -45, at_least_seconds: float = 0.2):
    v, o, a = loud(path), [], None
    for i, x in enumerate(v + [0]):
        if x < quieter_than_db and a is None:
            a = i
        elif x >= quieter_than_db and a is not None:
            if (i - a) * .1 >= at_least_seconds:
                o.append(f"{T(a * .1)} to {T(i * .1)}  ({(i - a) * .1:.1f} s)")
            a = None
    return f"{len(o)} quiet parts\n" + "\n".join(o[:80]) if o else "it is never that quiet"


@cap("The loudest moments of a video or stream, where the cheering or laughter is: good for picking clips.", "0:0", path=V)
def media_loud_moments(path: str, count: int = 8):
    v = loud(path, .5)
    s = [sum(v[max(0, i - 2):i + 3]) / len(v[max(0, i - 2):i + 3]) for i in range(len(v))]
    o = []
    for i in sorted(range(len(s)), key=lambda i: -s[i]):
        if all(abs(i - j) > 20 for j in o):
            o.append(i)
        if len(o) >= count:
            break
    return "\n".join(f"{T(i * .5)}  {s[i]:.0f} dB" for i in sorted(o))


@cap("Black or frozen stretches in a video, with times.", HAS, path=V)
def video_black_parts(path: str):
    import numpy as np
    o, st, kind, last, t = [], None, "", None, 0.0

    def end(t):
        if kind and t - st >= .5:
            o.append(f"{kind} {T(st)} to {T(t)}")
    with film(path) as c:
        fps = float(c.streams.video[0].average_rate or 25)
        for i, f in enumerate(c.decode(video=0)):
            if i % max(1, int(fps / 5)):
                continue
            t = f.time or 0
            a = f.reformat(64, 36, "gray").to_ndarray().astype("int16")
            k = "black" if a.mean() < 20 and a.std() < 8 else "still" if last is not None and np.abs(a - last).mean() < .15 else ""
            if k != kind:
                end(t)
                st, kind = t, k
            last = a
    end(t)
    return "\n".join(o[:80]) or "no black or frozen parts"


def ears():
    from ..voice.stt import SpeechToText
    return SpeechToText()                              # not kept: the model is hundreds of MB


@cap("Make subtitles for a video or recording from what is said in it (.srt), on this PC. Timing follows the pauses.", None, path=V, **W)
def video_make_subtitles(path: str, out: str = ""):
    import numpy as np
    x = np.concatenate(list(sound(path)))
    v = loud(path)
    base = sorted(v)[len(v) // 5] if v else -60
    gate = min(-28, base + 9)
    seg, a = [], None
    for i, d in enumerate(v + [-99] * 5):
        if d > gate:
            a = i if a is None else a
        elif a is not None and all(z <= gate for z in v[i:i + 4]) or a is not None and i - a > 60:
            seg.append((max(0, a * .1 - .15), i * .1 + .15))
            a = None
    m, o = ears(), []
    for a, b in seg:
        if b - a < .4:
            continue
        t = m.transcribe(x[int(a * 16000):int(b * 16000)].tobytes(), 16000).strip()
        if t:
            o.append((a, b, t))
    if not o:
        raise Bad("no speech was heard in it")
    f = lambda s: f"{int(s // 3600):02}:{int(s // 60 % 60):02}:{int(s % 60):02},{int(s % 1 * 1000):03}"
    q = free(Path(out).expanduser() if out else P(path).with_suffix(".srt"))
    q.write_text("\n".join(f"{i}\n{f(a)} --> {f(b)}\n{t}\n" for i, (a, b, t) in enumerate(o, 1)), encoding="utf-8")
    return f"{len(o)} lines -> {q}"


# --- putting videos together ---------------------------------------------------------------------------

@cap("Play a video backwards (up to 60 seconds; the sound is left out).", OK, path=V, **W)
def video_backwards(path: str, out: str = ""):
    import io

    import av
    from PIL import Image
    fr = []
    with film(path) as c:
        s = c.streams.video[0]
        r = Fraction(s.average_rate or 25)
        for f in c.decode(video=0):
            if (f.time or 0) > 60:
                break
            b = io.BytesIO()
            f.to_image().save(b, "JPEG", quality=92)       # squeezed, or a minute of film fills the memory
            fr.append(b)
            w, h = f.width, f.height
    q = dest(path, "backwards", out)
    o, v = writer(q, w, h, r)
    with o:
        for i, b in enumerate(reversed(fr)):
            f = av.VideoFrame.from_image(Image.open(b).crop((0, 0, v.width, v.height))).reformat(format="yuv420p")
            f.pts, f.time_base = i, 1 / r
            o.mux(v.encode(f))
        o.mux(v.encode())
    return f"{len(fr)} pictures -> {q}"


@cap("Repeat a short video several times in one file.", OK, path=V, times=2, **W)
def video_loop(path: str, times: int = 3, out: str = ""):
    from .video import video_join
    if not 2 <= times <= 50:
        raise Bad("times is 2 to 50")
    return video_join("\n".join([str(P(path))] * times), out=str(dest(path, "loop", out)))


def both(path):
    """The frames of a second video by time, holding the last one."""
    c = film(path)
    g = c.decode(video=0)
    st = {"f": next(g), "n": next(g, None)}

    def at(t):
        while st["n"] is not None and (st["n"].time or 0) <= t:
            st["f"], st["n"] = st["n"], next(g, None)
            st.pop("im", None)
        if "im" not in st:
            st["im"] = st["f"].to_image()
        return st["im"]
    return c, at


@cap("Put two videos next to each other in one picture, for comparing or reactions. The first one's sound is kept.", OK, left=V, right=V, **W)
def video_side_by_side(left: str, right: str, out: str = ""):
    from PIL import Image
    c, at = both(right)

    def go(im, t):
        b = at(t)
        b = b.resize((max(2, int(b.width * im.height / b.height)), im.height))
        n = Image.new("RGB", ((im.width + b.width) // 2 * 2, im.height))
        n.paste(im, (0, 0))
        n.paste(b, (im.width, 0))
        return n
    try:
        return remake(left, "side-by-side", out, go)
    finally:
        c.close()


@cap("Put a small video (a face camera) in the corner of a big one.", OK, path=V, small=V, corner="bottom right", **W)
def video_in_corner(path: str, small: str, corner: str = "bottom right", width_percent: float = 25, out: str = ""):
    c, at = both(small)

    def go(im, t):
        b = at(t)
        w = max(8, int(im.width * width_percent / 100))
        b = b.resize((w, max(8, int(b.height * w / b.width))))
        g = int(im.width * .02)
        im.paste(b, (g if "left" in corner else im.width - w - g, g if "top" in corner else im.height - b.height - g))
        return im
    try:
        return remake(path, "corner", out, go)
    finally:
        c.close()


@cap("Blur one area of a video all the way through, such as a face, number plate or password. Percent of width and height.", OK, path=V, left=10, top=10, right=50, bottom=50, **W)
def video_blur_area(path: str, left: float, top: float, right: float, bottom: float, start: str = "0", end: str = "", out: str = ""):
    from PIL import ImageFilter
    a, z = secs(start), secs(end) if end else 1e9

    def go(im, t):
        if a <= t <= z:
            b = tuple(int(x) for x in (im.width * left / 100, im.height * top / 100, im.width * right / 100, im.height * bottom / 100))
            if b[2] - b[0] > 2 and b[3] - b[1] > 2:
                k = im.crop(b)
                im.paste(k.resize((max(1, k.width // 16), max(1, k.height // 16))).resize(k.size).filter(ImageFilter.GaussianBlur(6)), b)
        return im
    return remake(path, "blurred", out, go)


@cap("Make a video fit under a size in MB, such as 16 for WhatsApp or 25 for email, picking the quality for you.", OK, path=V, megabytes=1, **W)
def video_under_size(path: str, megabytes: float = 16, out: str = ""):
    p = P(path)
    if p.stat().st_size <= megabytes * 1048576:
        film(path).close()                     # a damaged file is not "small enough already"
        q = dest(path, "small", out, p.suffix)
        import shutil
        shutil.copy2(p, q)
        return f"it was small enough already, {size(p.stat().st_size)} -> {q}"
    with film(path) as c:
        s = c.streams.video[0]
        w, h, d = s.width, s.height, float(c.duration or 0) / 1e6
    rate = megabytes * 8 * 1048576 * .93 / max(.5, d) - 130000
    if rate < 60000:
        raise Bad(f"{d / 60:.0f} minutes will not fit in {megabytes:g} MB; cut it shorter first")
    k = min(1, math.sqrt(rate / (w * h * 25 * .06)))
    for crf in (24, 28, 32, 37):
        r = remake(path, "small", out, scale=(max(2, int(w * k) // 2 * 2), max(2, int(h * k) // 2 * 2)), crf=crf)
        q = Path(r.split(" -> ")[-1])
        if q.stat().st_size <= megabytes * 1048576:
            return r
        q.unlink()
        k *= .85
    raise Bad("it could not be made that small and still be watchable")


@cap("Turn a long video into a time-lapse of so many seconds.", OK, path=V, seconds=1, **W)
def video_timelapse(path: str, seconds: float = 20, out: str = ""):
    with film(path) as c:
        d = float(c.duration or 0) / 1e6
    return remake(path, "timelapse", out, speed=max(1.01, d / max(.5, seconds)), sound=False)


@cap("Save a picture from a video every so many seconds, into a folder.", "pictures", path=V, every=1, folder=lambda: str(room() / "fr"), **W)
def video_frames(path: str, every: float = 5, folder: str = ""):
    d = Path(folder).expanduser() if folder else P(path).with_suffix("")
    d.mkdir(parents=True, exist_ok=True)
    n, nxt = 0, 0.0
    with film(path) as c:
        for f in c.decode(video=0):
            t = f.time or 0
            if t >= nxt and n < 2000:
                f.to_image().save(d / f"{int(t) // 60:03}m{t % 60:04.1f}s.jpg", quality=90)
                n, nxt = n + 1, nxt + max(.05, every)
    return f"{n} pictures in {d}"


@cap("Pull the slides out of a lecture or meeting video: one picture each time the slide changes, as a PDF.", OK, path=V, **W)
def video_to_slides(path: str, out: str = ""):
    import numpy as np
    keep, last = [], None
    with film(path) as c:
        fps = float(c.streams.video[0].average_rate or 25)
        for i, f in enumerate(c.decode(video=0)):
            if i % max(1, int(fps)) and i:
                continue
            a = f.reformat(96, 54, "gray").to_ndarray().astype("int16")
            if last is None or (np.abs(a - last) > 24).mean() > .06:
                if len(keep) < 300:
                    im = f.to_image()
                    im.thumbnail((1600, 1600))
                    keep.append(im)
            last = a
    q = dest(path, "slides", out, ".pdf")
    keep[0].save(q, save_all=True, append_images=keep[1:], resolution=110)
    return f"{len(keep)} slides -> {q}"


# --- screen --------------------------------------------------------------------------------------------

@cap("Capture a long page or list that does not fit on the screen: scrolls the window under the mouse and joins the pictures. Put the mouse over it first.", None, pages=2, _tier="exec")
def scrolling_picture(pages: int = 10, out: str = "", window: str = ""):
    import mss
    import numpy as np
    from PIL import Image

    from ..desktop.input_win import cursor_pos, move, scroll
    from . import window_control as wc
    h = wc.find(window)
    l, t, r, b = wc.G()[0].GetWindowRect(h)
    if window:
        move((l + r) // 2, (t + b) // 2)
    del cursor_pos
    box = {"left": l + 8, "top": t + 8, "width": r - l - 16, "height": b - t - 16}
    im = []
    with mss.mss() as m:
        for _ in range(max(1, min(pages, 60))):
            g = m.grab(box)
            a = np.asarray(Image.frombytes("RGB", g.size, g.rgb))
            if im and np.abs(a.astype("int16") - im[-1]).mean() < .4:
                break                                  # it no longer moves: the end
            im.append(a)
            scroll(-3)
            time.sleep(.45)
    full = join_scrolled(im)
    q = free(Path(out).expanduser() if out else Path.home() / "Pictures" / f"long-{datetime.now():%Y%m%d-%H%M%S}.png")
    Image.fromarray(full).save(q)
    return f"{full.shape[1]} x {full.shape[0]} from {len(im)} screens -> {q}"


def join_scrolled(im):
    """Join pictures of one window that scrolled: find how far each moved, keep only what is new."""
    import numpy as np
    if len(im) == 1:
        return im[0]
    H = im[0].shape[0]
    row = [a[:, ::7].astype("int16").reshape(H, -1) for a in im]
    same = lambda a, b: np.abs(a - b).mean(1) < 2
    top = bot = 0                                      # bars that never move
    s = np.all([same(row[0], x) for x in row[1:]], 0)
    while top < H // 2 and s[top]:
        top += 1
    while bot < H // 2 and s[H - 1 - bot]:
        bot += 1
    out, body = [im[0][:H - bot]], H - top - bot
    for i in range(1, len(im)):
        a, b = row[i - 1][top:H - bot], row[i][top:H - bot]
        k = max(20, body // 6)
        best = min(range(1, body - k), key=lambda d: np.abs(a[d:d + k] - b[:k]).mean(), default=0)
        if np.abs(a[best:best + k] - b[:k]).mean() > 12:
            best = body
        out.append(im[i][H - bot - best:H - bot])
    out.append(im[-1][H - bot:])
    return np.concatenate(out)


def _scrolled():
    import numpy as np
    page = np.random.default_rng(1).integers(0, 255, (900, 80, 3)).astype("uint8")
    v = [np.concatenate([np.full((20, 80, 3), 200, "uint8"), page[y:y + 300]]) for y in (0, 130, 260)]
    d = room() / "scr"
    d.mkdir(exist_ok=True)
    from PIL import Image
    for i, a in enumerate(v):
        Image.fromarray(a).save(d / f"{i}.png")
    return "\n".join(str(d / f"{i}.png") for i in range(3))


@cap("Join screenshots of one page taken while scrolling into a single long picture. It finds the overlap itself.", "80 x 580", pictures=_scrolled, out=lambda: str(room() / "joined.png"), **W)
def join_screenshots(pictures: str, out: str = ""):
    import numpy as np
    from PIL import Image
    im = [np.asarray(Image.open(P(x)).convert("RGB")) for x in items(pictures)]
    if len(im) < 2 or len({a.shape for a in im}) > 1:
        raise Bad("give two or more screenshots of the same size, in order")
    a = join_scrolled(im)
    q = free(Path(out).expanduser() if out else P(items(pictures)[0]).with_name("joined.png"))
    Image.fromarray(a).save(q)
    return f"{a.shape[1]} x {a.shape[0]} -> {q}"


@cap("Take a screenshot after some seconds (to open a menu first), or one every few seconds for a while.", "taken", delay=0, times=1, folder=lambda: str(room() / "st"), **W)
def screenshots_timed(delay: float = 3, times: int = 1, every: float = 10, monitor: int = 1, folder: str = ""):
    import mss
    import mss.tools
    d = Path(folder).expanduser() if folder else Path.home() / "Pictures" / "Screenshots"
    d.mkdir(parents=True, exist_ok=True)
    if delay + (times - 1) * every > 900:
        raise Bad("that would take more than 15 minutes; use a routine for it")
    time.sleep(max(0, delay))
    with mss.mss() as m:
        if not 0 <= monitor < len(m.monitors):
            raise Bad(f"there are {len(m.monitors) - 1} monitors")
        for i in range(max(1, times)):
            if i:
                time.sleep(max(.2, every))
            g = m.grab(m.monitors[monitor])
            q = free(d / f"screen {datetime.now():%Y-%m-%d %H%M%S}.png")
            mss.tools.to_png(g.rgb, g.size, output=str(q))
    return f"taken {times}, last -> {q}"


@cap("Measure something on the screen: how wide and high the box of one colour or panel around the mouse (or a point) is, in pixels.", "wide", x=5, y=5)
def screen_measure(x: int = -1, y: int = -1, tolerance: int = 12):
    import mss
    import numpy as np

    from ..desktop.input_win import cursor_pos
    if x < 0:
        x, y = cursor_pos()
    with mss.mss() as m:
        b = next((k for k in m.monitors[1:] if k["left"] <= x < k["left"] + k["width"] and k["top"] <= y < k["top"] + k["height"]), m.monitors[1])
        g = m.grab(b)
    a = np.frombuffer(g.rgb, "uint8").reshape(g.height, g.width, 3).astype("int16")
    i, j = min(g.height - 1, max(0, y - b["top"])), min(g.width - 1, max(0, x - b["left"]))
    ok = np.abs(a - a[i, j]).max(2) <= tolerance

    def run(v, k):
        s = e = k
        while s and v[s - 1]:
            s -= 1
        while e < len(v) - 1 and v[e + 1]:
            e += 1
        return s, e
    (l, r), (t, d) = run(ok[i], j), run(ok[:, j], i)
    c = a[i, j]
    return f"{r - l + 1} wide, {d - t + 1} high, from {l + b['left']},{t + b['top']} to {r + b['left']},{d + b['top']}; colour #{c[0]:02x}{c[1]:02x}{c[2]:02x}"


@cap("Record the screen as a GIF for a few seconds, for showing a bug or a how-to in chat.", OK, seconds=1, monitor=1, out=lambda: str(room() / "scr.gif"), _tier="exec")
def record_gif(seconds: float = 6, monitor: int = 1, width: int = 900, fps: int = 8, out: str = ""):
    import mss
    from PIL import Image
    s, r, fr = max(1, min(seconds, 30)), max(2, min(fps, 15)), []
    q = free(Path(out).expanduser() if out else Path.home() / "Pictures" / f"screen-{datetime.now():%Y%m%d-%H%M%S}.gif")
    with mss.mss() as m:
        if not 0 <= monitor < len(m.monitors):
            raise Bad(f"there are {len(m.monitors) - 1} monitors")
        b, t = m.monitors[monitor], time.perf_counter()
        while time.perf_counter() - t < s:
            g = m.grab(b)
            im = Image.frombytes("RGB", g.size, g.rgb)
            im.thumbnail((width, width))
            fr.append(im.quantize(96))
            time.sleep(max(0, len(fr) / r - (time.perf_counter() - t)))
    fr[0].save(q, save_all=True, append_images=fr[1:], duration=int(1000 * s / len(fr)), loop=0)
    return f"{len(fr)} pictures, {size(q.stat().st_size)} -> {q}"


# --- photos --------------------------------------------------------------------------------------------

def PH():
    p = room() / "shot.jpg"
    with _LOCK:
        if not p.exists():
            from PIL import Image
            im = Image.new("RGB", (60, 40), "teal")
            e = im.getexif()
            e[271], e[272] = "Canon", "R5"
            e.get_ifd(0x8769)[36867] = "2026:03:04 10:20:30"
            g = e.get_ifd(0x8825)
            g[1], g[2], g[3], g[4] = "N", (26.0, 50.0, 48.0), "E", (80.0, 56.0, 46.0)
            im.save(p, exif=e)
    return str(p)


def PHD():
    import shutil
    with _LOCK:
        d = room() / f"ph{next(NO)}"
        d.mkdir()
        shutil.copy(PH(), d / "IMG_1.jpg")
    return str(d)


def exif(p):
    from PIL import Image
    with Image.open(p) as im:
        e = im.getexif()
        x, g = e.get_ifd(0x8769), e.get_ifd(0x8825)
        t = x.get(36867) or e.get(306)
        try:
            t = datetime.strptime(str(t).strip("\0 "), "%Y:%m:%d %H:%M:%S")
        except ValueError:
            t = None
        w = None
        try:
            f = lambda v: float(v[0]) + float(v[1]) / 60 + float(v[2]) / 3600
            w = (round(f(g[2]) * (-1 if g[1] == "S" else 1), 5), round(f(g[4]) * (-1 if g[3] == "W" else 1), 5))
        except (KeyError, TypeError, ValueError, ZeroDivisionError, IndexError):
            pass
        return {"taken": t, "camera": f"{e.get(271, '')} {e.get(272, '')}".strip("\0 "), "where": w, "size": im.size}


PIC = (".jpg", ".jpeg", ".png", ".webp", ".heic", ".tif", ".tiff")


@cap("Rename photos by the day and time they were taken, such as 2026-03-04 10.20.30.jpg. Undo with file_moves_undo.", "2026-03-04 10.20.30", folder=PHD, **W)
def photos_name_by_date(folder: str, preview: bool = False):
    from .filecare import moves_save
    mv = []
    for p in sorted(P(folder, True).iterdir()):
        if p.suffix.lower() in PIC:
            try:
                t = exif(p)["taken"]
            except OSError:
                continue
            if t and not p.name.startswith(f"{t:%Y-%m-%d %H.%M.%S}"):
                mv.append((p, free(p.with_name(f"{t:%Y-%m-%d %H.%M.%S}{p.suffix.lower()}"))))
                if not preview:
                    mv[-1] = (p, free(mv[-1][1]))
                    p.rename(mv[-1][1])
    if mv and not preview:
        moves_save(mv)
    return f"{'would rename' if preview else 'renamed'} {len(mv)}\n" + "\n".join(f"{a.name} -> {b.name}" for a, b in mv[:40]) if mv else "no photo there says when it was taken, or all are named already"


@cap("Where photos were taken: groups a folder of pictures by place, with a map link for each.", "maps", folder=PHD)
def photos_by_place(folder: str):
    g, no = defaultdict(list), 0
    for p, _s in walk(folder):
        if p.suffix.lower() in PIC:
            try:
                w = exif(p)["where"]
            except OSError:
                continue
            if w:
                g[(round(w[0], 2), round(w[1], 2))].append((p.name, w))
            else:
                no += 1
    return "\n".join(f"{len(v)} photos near {k[0]}, {k[1]}: https://www.google.com/maps?q={v[0][1][0]},{v[0][1][1]}\n   {', '.join(n for n, _w in v[:5])}" for k, v in sorted(g.items(), key=lambda x: -len(x[1]))[:40]) + (f"\n{no} photos do not say where" if no else "") if g else "none of the photos says where it was taken"


@cap("Set when a photo was taken (and the camera or a caption), for scans or wrongly set cameras. Makes a copy.", OK, path=PH, taken="2020-01-02 03:04", caption="Diwali", **W)
def photo_set_details(path: str, taken: str = "", caption: str = "", artist: str = "", out: str = ""):
    from PIL import Image
    im = Image.open(P(path))
    e = im.getexif()
    if taken:
        for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d", "%d/%m/%Y"):
            try:
                t = f"{datetime.strptime(taken.strip(), f):%Y:%m:%d %H:%M:%S}"
                break
            except ValueError:
                continue
        else:
            raise Bad("write the date like 2020-01-31 18:30")
        e[306] = t
        e.get_ifd(0x8769)[36867] = t
    if caption:
        e[270] = caption
    if artist:
        e[315] = artist
    q = free(Path(out).expanduser() if out else P(path).with_name(f"{P(path).stem}-dated{P(path).suffix}"))
    im.save(q, exif=e, **({"quality": "keep"} if im.format == "JPEG" else {}))
    return f"set -> {q}"


@cap("Shift the time on a whole folder of photos, for a camera whose clock was wrong. Hours can be like -5.5. Makes copies in a new folder.", "1 photos", folder=PHD, hours=1, **W)
def photos_shift_time(folder: str, hours: float):
    from datetime import timedelta
    d = P(folder, True)
    o, n = free(d.with_name(d.name + " time fixed")), 0
    o.mkdir()
    for p in d.iterdir():
        if p.suffix.lower() in PIC and (t := exif(p)["taken"]):
            photo_set_details(str(p), f"{t + timedelta(hours=hours):%Y-%m-%d %H:%M:%S}", out=str(o / p.name))
            n += 1
    return f"{n} photos in {o}"


@cap("Remove place, camera and other hidden details from every picture in a folder before sharing. Copies go to a new folder.", "1 pictures", folder=PHD, **W)
def photos_clean_details(folder: str):
    from PIL import Image, ImageOps
    d = P(folder, True)
    o, n = free(d.with_name(d.name + " to share")), 0
    o.mkdir()
    for p in d.iterdir():
        if p.suffix.lower() in PIC:
            try:
                im = ImageOps.exif_transpose(Image.open(p))
                c = Image.new(im.mode, im.size)
                c.paste(im)
                c.save(o / p.name, **({"quality": 93} if p.suffix.lower() in (".jpg", ".jpeg", ".webp") else {}))
                n += 1
            except OSError:
                continue
    return f"{n} pictures in {o}"


@cap("Find where a small picture appears inside a bigger one or on the screen (leave big empty), such as an icon to click.", "at 50, 30", small=lambda: (lambda p: (__import__("PIL.Image", fromlist=["x"]).open(IM()).crop((50, 30, 110, 80)).save(p), str(p))[1])(room() / "bit.png"), big=IM)
def picture_find(small: str, big: str = ""):
    import numpy as np
    from PIL import Image
    s = Image.open(P(small)).convert("L")
    if big:
        b, ox, oy = Image.open(P(big)).convert("L"), 0, 0
    else:
        import mss
        with mss.mss() as m:
            g = m.grab(m.monitors[0])
            b, ox, oy = Image.frombytes("RGB", g.size, g.rgb).convert("L"), m.monitors[0]["left"], m.monitors[0]["top"]
    if s.width > b.width or s.height > b.height:
        raise Bad("the small picture is bigger than the big one")
    A, B = np.asarray(b, "float32"), np.asarray(s, "float32")
    B0 = B - B.mean()
    if B0.std() < 1:
        raise Bad("the small picture is one plain colour, so it could be anywhere")
    F = np.fft.rfft2(A) * np.conj(np.fft.rfft2(B0, A.shape))
    c = np.fft.irfft2(F, A.shape)[:A.shape[0] - B.shape[0] + 1, :A.shape[1] - B.shape[1] + 1]
    I = lambda x: np.pad(np.cumsum(np.cumsum(x.astype("float64"), 0), 1), ((1, 0), (1, 0)))
    h, w = B.shape
    S = lambda i: i[h:, w:] - i[:-h, w:] - i[h:, :-w] + i[:-h, :-w]
    v = np.sqrt(np.maximum(S(I(A * A)) - S(I(A)) ** 2 / (h * w), 1)) * np.sqrt((B0 ** 2).sum())
    r = c / v
    y, x = np.unravel_index(int(r.argmax()), r.shape)
    if r[y, x] < .8:
        return f"not found (nearest match {r[y, x] * 100:.0f}%)"
    return f"at {x + ox}, {y + oy}, centre {x + ox + w // 2}, {y + oy + h // 2}, match {r[y, x] * 100:.0f}%"


@cap("Trace a logo or drawing into an SVG that stays sharp at any size. Best with few flat colours.", OK, path=IM, colours=4, **W)
def picture_to_svg(path: str, colours: int = 6, out: str = ""):
    import numpy as np
    from PIL import Image
    im = Image.open(P(path)).convert("RGBA")
    im.thumbnail((700, 700))
    bg = Image.new("RGB", im.size, "white")
    bg.paste(im, mask=im.getchannel("A"))
    q = bg.quantize(max(2, min(colours, 24)), dither=Image.Dither.NONE)
    a, pal = np.asarray(q), q.getpalette()
    o = []
    for c in np.bincount(a.ravel()).argsort()[::-1]:
        m = np.pad((a == c), 1)
        if not m.any():
            continue
        E = {}                                         # walk the edges of the region, inside on the right
        for y, x in zip(*np.nonzero(m[1:, 1:-1] != m[:-1, 1:-1])):
            s = (x, y), (x + 1, y)
            E.setdefault(*((s[0], []) if m[y + 1, x + 1] else (s[1], []))).append(s[1] if m[y + 1, x + 1] else s[0])
        for y, x in zip(*np.nonzero(m[1:-1, 1:] != m[1:-1, :-1])):
            s = (x, y + 1), (x, y)
            E.setdefault(*((s[0], []) if m[y + 1, x + 1] else (s[1], []))).append(s[1] if m[y + 1, x + 1] else s[0])
        d = []
        while E:
            p = st = next(iter(E))
            pts = [p]
            while True:
                n = E[p].pop()
                if not E[p]:
                    del E[p]
                if n == st:
                    break
                pts.append(n)
                p = n
                if p not in E:
                    break
            k = simple(pts, 1.1)
            if len(k) > 2:
                d.append("M" + "L".join(f"{x} {y}" for x, y in k) + "Z")
        if d:
            r = pal[c * 3:c * 3 + 3]
            o.append(f'<path fill="#{r[0]:02x}{r[1]:02x}{r[2]:02x}" fill-rule="evenodd" d="{"".join(d)}"/>')
    f = free(Path(out).expanduser() if out else P(path).with_suffix(".svg"))
    f.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {im.width} {im.height}">{"".join(o)}</svg>', encoding="utf-8")
    return f"{len(o)} colours, {size(f.stat().st_size)} -> {f}"


def simple(p, e):
    """Drop points that lie within e of a straight line."""
    if len(p) < 5:
        return p
    keep, st = {0, len(p) - 1}, [(0, len(p) - 1)]
    while st:
        a, b = st.pop()
        (x1, y1), (x2, y2) = p[a], p[b]
        L = math.hypot(x2 - x1, y2 - y1)
        best, at = e, None
        for i in range(a + 1, b):
            d = abs((x2 - x1) * (y1 - p[i][1]) - (x1 - p[i][0]) * (y2 - y1)) / L if L else math.hypot(p[i][0] - x1, p[i][1] - y1)
            if d > best:
                best, at = d, i
        if at:
            keep.add(at)
            st += [(a, at), (at, b)]
    return [p[i] for i in sorted(keep)]


@cap("Pull the icon out of a program or file as a PNG.", OK, path=r"C:\Windows\notepad.exe", out=lambda: str(room() / "ic.png"), **W)
def program_icon(path: str, out: str = ""):
    from .windows import ps, q
    f = free(Path(out).expanduser() if out else Path.home() / "Pictures" / f"{Path(path).stem} icon.png")
    ps(f"Add-Type -AssemblyName System.Drawing;$i=[Drawing.Icon]::ExtractAssociatedIcon({q(str(P(path)))});$b=$i.ToBitmap();$b.Save({q(str(f))})")
    if not f.exists():
        raise Bad("that file has no icon")
    return f"{size(f.stat().st_size)} -> {f}"


# --- music ---------------------------------------------------------------------------------------------

def MP():
    import av
    import numpy as np
    with _LOCK:
        p = room() / f"song{next(NO)}.mp3"
        with av.open(str(p), "w") as o:
            s = o.add_stream("mp3", 44100)
            o.metadata.update(title="Rain", artist="Ada", album="Sky", track="3")
            f = av.AudioFrame.from_ndarray((np.sin(np.arange(44100) * .05) * 9000).astype("int16")[None], "s16", "mono")
            f.rate = 44100
            for g in av.AudioResampler(s.format, s.layout, 44100).resample(f):
                o.mux(s.encode(g))
            o.mux(s.encode())
    return str(p)


def MPD():
    d = room() / f"mu{next(NO)}"
    d.mkdir()
    Path(MP()).rename(d / "x.mp3")
    return str(d)


def tags(p):
    import av
    with av.open(str(p)) as c:
        m = {k.lower(): v for k, v in {**(c.streams[0].metadata if c.streams else {}), **c.metadata}.items()}
        return m, float(c.duration or 0) / 1e6


@cap("The tags inside a music file: title, artist, album, year and so on.", "Rain", path=MP)
def music_tags(path: str):
    m, d = tags(P(path))
    return {**{k: v for k, v in m.items() if len(str(v)) < 200}, "length": f"{int(d) // 60}:{int(d) % 60:02}"}


@cap("Set a music file's title, artist, album, year or track without touching the sound. Makes a copy.", OK, path=MP, title="Storm", **W)
def music_set_tags(path: str, title: str = "", artist: str = "", album: str = "", year: str = "", track: str = "", out: str = ""):
    import av
    q = free(Path(out).expanduser() if out else P(path).with_name(f"{P(path).stem}-tagged{P(path).suffix}"))
    n = {k: v for k, v in (("title", title), ("artist", artist), ("album", album), ("date", year), ("track", track)) if v}
    if not n:
        raise Bad("say what to set: title, artist, album, year or track")
    with av.open(str(P(path))) as c, av.open(str(q), "w") as o:
        s = c.streams.audio[0]
        t = o.add_stream_from_template(s)
        o.metadata.update({**dict(c.metadata), **n})
        for p in c.demux(s):
            if p.dts is not None:
                p.stream = t
                o.mux(p)
    return f"{', '.join(f'{k} {v}' for k, v in n.items())} -> {q}"


@cap("Tidy a music folder: files become Artist/Album/03 Title.mp3 from their tags. preview shows first. Undo with file_moves_undo.", "Ada", folder=MPD, preview=False, **W)
def music_tidy(folder: str, preview: bool = True):
    from .filecare import moves_save
    d, mv = P(folder, True), []
    ok = lambda s: re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", str(s)).strip(" .")[:80] or "Unknown"
    for p, _s in walk(folder):
        if p.suffix.lower() in (".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wma"):
            try:
                m, _d = tags(p)
            except Exception:
                continue
            if m.get("title"):
                n = re.match(r"\d+", m.get("track", ""))
                q = d / ok(m.get("album_artist") or m.get("artist") or "Unknown") / ok(m.get("album") or "Singles") / f"{f'{int(n[0]):02} ' if n else ''}{ok(m['title'])}{p.suffix.lower()}"
                if q != p:
                    mv.append((p, q))
    if not preview:
        done = []
        for a, b in mv:
            b.parent.mkdir(parents=True, exist_ok=True)
            b = free(b)
            a.rename(b)
            done.append((a, b))
        mv = done
        if mv:
            moves_save(mv)
    return f"{'would move' if preview else 'moved'} {len(mv)}\n" + "\n".join(f"{a.name} -> {b.relative_to(d)}" for a, b in mv[:40])


@cap("Make a playlist file (M3U) of all music in a folder, shuffled if you like.", "songs", folder=MPD, **W)
def music_playlist(folder: str, shuffle: bool = False, out: str = ""):
    import random
    f = [p for p, _s in walk(folder) if p.suffix.lower() in (".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav", ".wma")]
    if not f:
        raise Bad("there is no music there")
    random.shuffle(f) if shuffle else f.sort()
    q = free(Path(out).expanduser() if out else P(folder, True) / "playlist.m3u8")
    q.write_text("#EXTM3U\n" + "\n".join(map(str, f)), encoding="utf-8")
    return f"{len(f)} songs -> {q}"


@cap("Record the microphone for some seconds to a WAV file.", None, seconds=2, _tier="exec")
def record_microphone(seconds: float = 30, out: str = ""):
    import sounddevice as sd
    import soundfile as sf
    n = max(1, min(seconds, 3600))
    q = free(Path(out).expanduser() if out else Path.home() / "Music" / f"recording {datetime.now():%Y-%m-%d %H%M%S}.wav")
    with sf.SoundFile(q, "w", 16000, 1) as f, sd.InputStream(16000, channels=1, dtype="int16") as s:
        for _ in range(int(n * 10)):
            f.write(s.read(1600)[0])
    return f"{n:g} s -> {q}"


@cap("Write out what is said in any video or sound file (mp4, mp3, m4a, wav ...), on this PC. Saves the text beside it if it is long.", None, path=AU, **W)
def media_to_text(path: str):
    import numpy as np
    m, o, buf, n = ears(), [], [], 0
    for a in sound(path):
        buf.append(a)
        n += len(a)
        if n >= 16000 * 55:
            x = np.concatenate(buf)
            w = 1600                                   # cut at the quietest tenth of a second near the end
            t = x[-16000 * 10:]
            k = min(range(0, len(t) - w, w), key=lambda i: float(np.abs(t[i:i + w].astype("int32")).mean()))
            cut = len(x) - len(t) + k
            o.append(m.transcribe(x[:cut].tobytes(), 16000).strip())
            buf, n = [x[cut:]], len(x) - cut
    if n > 4000:
        o.append(m.transcribe(np.concatenate(buf).tobytes(), 16000).strip())
    t = " ".join(x for x in o if x)
    if not t:
        raise Bad("no speech was heard in it")
    if len(t) > 3000:
        q = free(P(path).with_suffix(".txt"))
        q.write_text(t, encoding="utf-8")
        return f"{len(t.split())} words -> {q}\n{t[:1500]} ..."
    return t
