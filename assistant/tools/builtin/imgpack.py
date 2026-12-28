"""Pictures: looking at them, shrinking them, converting them, combining them.

All local, through Pillow. No upload, no service, no model.
"""

from __future__ import annotations

import asyncio
from datetime import datetime
from pathlib import Path

from ..registry import Registry, Tier, ToolResult

STR = {"type": "string"}
INT = {"type": "integer"}
BOOL = {"type": "boolean"}

IMG_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tiff", ".heic"}


def _obj(props: dict, required: list[str] | None = None) -> dict:
    return {"type": "object", "properties": props, "required": required or []}


def _out_path(src: Path, suffix: str, ext: str = "") -> Path:
    return src.with_name(f"{src.stem}{suffix}{ext or src.suffix}")


def register_images(reg: Registry, ctx) -> None:
    HOME = Path.home()

    # ---- 7 -------------------------------------------------------------
    @reg.tool("image_info",
              "What a picture is: size, format, colour mode, file size, and any camera "
              "or date information it carries.",
              _obj({"path": STR}, ["path"]), Tier.SAFE)
    def image_info(path: str) -> ToolResult:
        from PIL import Image, ExifTags
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        try:
            with Image.open(p) as im:
                body = [f"{p.name}",
                        f"  {im.width} x {im.height} pixels "
                        f"({im.width * im.height / 1e6:.1f} megapixels)",
                        f"  format: {im.format}, mode: {im.mode}",
                        f"  file size: {p.stat().st_size / 1024:.0f} KB"]
                exif = getattr(im, "_getexif", lambda: None)() or {}
                if exif:
                    named = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
                    for key in ("Make", "Model", "DateTimeOriginal", "LensModel",
                                "FNumber", "ISOSpeedRatings", "ExposureTime"):
                        if key in named:
                            body.append(f"  {key}: {named[key]}")
        except Exception as e:
            return ToolResult(False, f"{p.name} is not a picture I can read." if "identify" in str(e) else f"could not read {p.name}: {e}")
        return ToolResult(True, "\n".join(body))

    # ---- 8 -------------------------------------------------------------
    @reg.tool("resize_image",
              "Make a picture smaller (or larger), keeping its proportions. Give a width, "
              "a height, or a percentage.",
              _obj({"path": STR, "width": INT, "height": INT, "percent": INT,
                    "out": STR}, ["path"]), Tier.WRITE)
    async def resize_image(path: str, width: int = 0, height: int = 0,
                           percent: int = 0, out: str = "") -> ToolResult:
        from PIL import Image
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        if not (width or height or percent):
            return ToolResult(False, "give a width, a height, or a percent.")

        def _do():
            with Image.open(p) as im:
                w, h = im.size
                if percent:
                    nw, nh = int(w * percent / 100), int(h * percent / 100)
                elif width and height:
                    nw, nh = int(width), int(height)
                elif width:
                    nw = int(width); nh = int(h * nw / w)
                else:
                    nh = int(height); nw = int(w * nh / h)
                nw, nh = max(1, nw), max(1, nh)
                dest = Path(out) if out else _out_path(p, f"-{nw}x{nh}")
                im.resize((nw, nh), Image.LANCZOS).save(dest)
                return (w, h), (nw, nh), dest

        try:
            old, new, dest = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not resize: {e}")
        return ToolResult(True, f"{old[0]}x{old[1]} -> {new[0]}x{new[1]}\n"
                                f"  saved to {dest} "
                                f"({dest.stat().st_size / 1024:.0f} KB, was "
                                f"{p.stat().st_size / 1024:.0f} KB)")

    # ---- 9 -------------------------------------------------------------
    @reg.tool("convert_image",
              "Change a picture's format -- to jpg, png or webp. Useful when something "
              "will not accept the format a phone produced.",
              _obj({"path": STR, "to": STR, "quality": INT}, ["path", "to"]), Tier.WRITE)
    async def convert_image(path: str, to: str, quality: int = 88) -> ToolResult:
        from PIL import Image
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")
        fmt = to.lower().lstrip(".")
        if fmt == "jpg":
            fmt = "jpeg"
        if fmt not in ("jpeg", "png", "webp", "bmp", "tiff", "gif"):
            return ToolResult(False, f"cannot convert to {to!r}.")

        def _do():
            with Image.open(p) as im:
                # jpeg has no transparency: flatten rather than fail.
                if fmt == "jpeg" and im.mode in ("RGBA", "LA", "P"):
                    bg = Image.new("RGB", im.size, (255, 255, 255))
                    conv = im.convert("RGBA")
                    bg.paste(conv, mask=conv.split()[-1])
                    im = bg
                dest = p.with_suffix("." + ("jpg" if fmt == "jpeg" else fmt))
                kw = {"quality": max(1, min(int(quality), 100))} \
                    if fmt in ("jpeg", "webp") else {}
                im.save(dest, **kw)
                return dest

        try:
            dest = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, "that is not a picture I can read." if "identify" in str(e) else f"could not convert: {e}")
        before, after = p.stat().st_size, dest.stat().st_size
        return ToolResult(True, f"{p.name} -> {dest.name}\n"
                                f"  {before / 1024:.0f} KB -> {after / 1024:.0f} KB"
                                f" ({100 - after * 100 // max(before, 1)}% smaller)")

    # ---- 10 ------------------------------------------------------------
    @reg.tool("compress_images",
              "Shrink every picture in a folder so they are small enough to send, without "
              "visibly spoiling them. Writes copies; the originals are untouched.",
              _obj({"folder": STR, "max_edge": INT, "quality": INT}, ["folder"]),
              Tier.WRITE)
    async def compress_images(folder: str, max_edge: int = 1600,
                              quality: int = 82) -> ToolResult:
        from PIL import Image
        src = Path(folder)
        if not src.is_dir():
            return ToolResult(False, f"no such folder: {src}")
        pics = [p for p in src.iterdir()
                if p.is_file() and p.suffix.lower() in IMG_EXT
                and "-small" not in p.stem]
        if not pics:
            return ToolResult(False, f"no pictures in {src}.")
        dest_dir = src / "compressed"

        def _do():
            dest_dir.mkdir(exist_ok=True)
            before = after = 0
            done, failed = 0, 0
            for p in pics:
                try:
                    before += p.stat().st_size
                    with Image.open(p) as im:
                        im = im.convert("RGB") if im.mode in ("RGBA", "P", "LA") else im
                        edge = max(im.size)
                        if edge > max_edge:
                            scale = max_edge / edge
                            im = im.resize((int(im.width * scale),
                                            int(im.height * scale)), Image.LANCZOS)
                        out = dest_dir / (p.stem + ".jpg")
                        im.save(out, quality=max(1, min(int(quality), 100)),
                                optimize=True)
                        after += out.stat().st_size
                        done += 1
                except Exception:
                    failed += 1
            return done, failed, before, after

        done, failed, before, after = await asyncio.to_thread(_do)
        if not done:
            return ToolResult(False, "none of the pictures could be compressed.")
        return ToolResult(True,
                          f"compressed {done} picture(s) into {dest_dir}\n"
                          f"  {before / 1024**2:.1f} MB -> {after / 1024**2:.1f} MB "
                          f"({100 - after * 100 // max(before, 1)}% smaller)"
                          + (f"\n  {failed} could not be read" if failed else "")
                          + "\n  the originals are untouched.")

    # ---- 11 ------------------------------------------------------------
    @reg.tool("images_to_pdf",
              "Put pictures together into one PDF, in name order -- for handing in scanned "
              "pages or photographed notes as a single file.",
              _obj({"folder": STR, "out": STR}, ["folder"]), Tier.WRITE)
    async def images_to_pdf(folder: str, out: str = "") -> ToolResult:
        from PIL import Image
        src = Path(folder)
        if not src.is_dir():
            return ToolResult(False, f"no such folder: {src}")
        pics = sorted(p for p in src.iterdir()
                      if p.is_file() and p.suffix.lower() in IMG_EXT)
        if not pics:
            return ToolResult(False, f"no pictures in {src}.")
        dest = Path(out) if out else src / f"{src.name}.pdf"

        def _do():
            frames = []
            for p in pics:
                im = Image.open(p)
                frames.append(im.convert("RGB"))
            first, rest = frames[0], frames[1:]
            first.save(dest, save_all=bool(rest), append_images=rest)
            for f in frames:
                f.close()
            return dest

        try:
            dest = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not build the PDF: {e}")
        return ToolResult(True, f"{len(pics)} page(s) -> {dest} "
                                f"({dest.stat().st_size / 1024:.0f} KB)\n"
                          + "\n".join(f"  {i}. {p.name}"
                                      for i, p in enumerate(pics[:10], 1)))

    # ---- 12 ------------------------------------------------------------
    @reg.tool("crop_image",
              "Cut a picture down -- to a box, or to a side such as left/top/centre.",
              _obj({"path": STR, "box": STR, "side": STR, "out": STR}, ["path"]),
              Tier.WRITE)
    async def crop_image(path: str, box: str = "", side: str = "",
                         out: str = "") -> ToolResult:
        from PIL import Image
        p = Path(path)
        if not p.is_file():
            return ToolResult(False, f"no such file: {p}")

        def _do():
            with Image.open(p) as im:
                w, h = im.size
                if box:
                    nums = [int(x) for x in box.replace(",", " ").split()]
                    if len(nums) != 4:
                        raise ValueError("box needs four numbers: left top right bottom")
                    area = tuple(nums)
                else:
                    s = (side or "centre").lower()
                    halves = {
                        "left": (0, 0, w // 2, h), "right": (w // 2, 0, w, h),
                        "top": (0, 0, w, h // 2), "bottom": (0, h // 2, w, h),
                        "centre": (w // 4, h // 4, 3 * w // 4, 3 * h // 4),
                        "center": (w // 4, h // 4, 3 * w // 4, 3 * h // 4),
                    }
                    if s not in halves:
                        raise ValueError(f"unknown side {side!r}")
                    area = halves[s]
                dest = Path(out) if out else _out_path(p, "-crop")
                im.crop(area).save(dest)
                return area, dest

        try:
            area, dest = await asyncio.to_thread(_do)
        except Exception as e:
            return ToolResult(False, f"could not crop: {e}")
        return ToolResult(True, f"cropped to {area} -> {dest}")

    # ---- 13 ------------------------------------------------------------
    @reg.tool("find_screenshots",
              "Every screenshot on this machine, newest first, wherever Windows and the "
              "apps have scattered them.",
              _obj({"limit": INT}), Tier.SAFE)
    async def find_screenshots(limit: int = 20) -> ToolResult:
        places = [HOME / "Pictures" / "Screenshots", HOME / "Pictures",
                  HOME / "OneDrive" / "Pictures" / "Screenshots",
                  HOME / "Desktop", HOME / "Downloads"]

        def _find():
            rows = []
            for d in places:
                if not d.is_dir():
                    continue
                for p in d.glob("*"):
                    if p.suffix.lower() not in IMG_EXT:
                        continue
                    low = p.stem.lower()
                    if d.name == "Screenshots" or "screenshot" in low \
                            or low.startswith(("jan-", "screen", "capture")):
                        try:
                            rows.append((p.stat().st_mtime, p))
                        except OSError:
                            continue
            return sorted(rows, reverse=True)

        rows = await asyncio.to_thread(_find)
        if not rows:
            return ToolResult(True, "no screenshots found in the usual places.")
        n = max(1, min(int(limit), 80))
        body = [f"{len(rows)} screenshot(s):"]
        for mtime, p in rows[:n]:
            body.append(f"  {datetime.fromtimestamp(mtime):%Y-%m-%d %H:%M}  "
                        f"{p.stat().st_size // 1024:6}KB  {p}")
        return ToolResult(True, "\n".join(body))
