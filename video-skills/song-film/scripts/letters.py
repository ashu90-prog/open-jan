"""Words as little blocks. Windows draws them (it joins Hindi letters the right way, Blender does not), and what comes out is a grid of 0 and 1."""
from __future__ import annotations

import ctypes
from ctypes import wintypes as w


class _Head(ctypes.Structure):
    _fields_ = [("size", w.DWORD), ("width", w.LONG), ("height", w.LONG), ("planes", w.WORD), ("bits", w.WORD), ("compression", w.DWORD), ("image", w.DWORD), ("x", w.LONG), ("y", w.LONG), ("used", w.DWORD), ("important", w.DWORD)]


def grid(text: str, high: int = 20, font: str = "Nirmala UI") -> list[str]:
    """Rows from top to bottom, cut to the word. `high` is the height of the whole font in blocks."""
    import numpy as np
    g, u, k = ctypes.windll.gdi32, ctypes.windll.user32, 4                 # drawn four times as large, then averaged
    for f, back in ((g.CreateCompatibleDC, w.HDC), (g.CreateDIBSection, w.HBITMAP), (g.CreateFontW, w.HFONT), (g.SelectObject, w.HGDIOBJ)):
        f.restype = back
    g.CreateDIBSection.argtypes = [w.HDC, ctypes.c_void_p, w.UINT, ctypes.c_void_p, w.HANDLE, w.DWORD]
    g.SelectObject.argtypes = g.DeleteObject.argtypes = None
    g.SelectObject.argtypes, g.DeleteObject.argtypes, g.DeleteDC.argtypes = [w.HDC, w.HGDIOBJ], [w.HGDIOBJ], [w.HDC]
    g.SetTextColor.argtypes, g.SetBkMode.argtypes = [w.HDC, w.COLORREF], [w.HDC, ctypes.c_int]
    u.DrawTextW.argtypes = [w.HDC, w.LPCWSTR, ctypes.c_int, ctypes.POINTER(w.RECT), w.UINT]
    wide, tall = (len(text) + 3) * high * k * 2, high * k * 2
    head, bits = _Head(ctypes.sizeof(_Head), wide, -tall, 1, 32, 0, 0, 0, 0, 0, 0), ctypes.c_void_p()
    dc = g.CreateCompatibleDC(None)
    bmp = g.CreateDIBSection(dc, ctypes.byref(head), 0, ctypes.byref(bits), None, 0)
    fnt = g.CreateFontW(-high * k, 0, 0, 0, 700, 0, 0, 0, 1, 0, 0, 3, 0, font)
    try:
        old = g.SelectObject(dc, bmp), g.SelectObject(dc, fnt)
        g.SetTextColor(dc, 0xFFFFFF)
        g.SetBkMode(dc, 1)
        r = w.RECT(high * k // 2, high * k // 4, wide, tall)
        u.DrawTextW(dc, text, -1, ctypes.byref(r), 0x20 | 0x100 | 0x800)      # one line, no clipping, & is an ordinary letter
        g.GdiFlush()
        a = np.frombuffer(ctypes.string_at(bits, wide * tall * 4), np.uint8).reshape(tall, wide, 4)[:, :, 1].astype(float)
        for o in old:
            g.SelectObject(dc, o)
    finally:
        for o in (bmp, fnt):
            g.DeleteObject(o)
        g.DeleteDC(dc)
    on = a[:tall // k * k, :wide // k * k].reshape(tall // k, k, wide // k, k).mean((1, 3)) > 105
    if not on.any():
        return []
    ys, xs = np.flatnonzero(on.any(1)), np.flatnonzero(on.any(0))
    return ["".join("1" if v else "0" for v in row) for row in on[ys[0]:ys[-1] + 1, xs[0]:xs[-1] + 1]]
