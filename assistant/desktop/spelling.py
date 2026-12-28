"""The spelling checker that comes with Windows: offline, no download, about 1 MB while used."""
from __future__ import annotations

import ctypes
from ctypes import HRESULT, POINTER, c_int, c_ulong, c_wchar_p, c_void_p, byref

import comtypes
from comtypes import COMMETHOD, GUID, IUnknown


class _Strings(IUnknown):
    _iid_ = GUID("{00000101-0000-0000-C000-000000000046}")
    _methods_ = [COMMETHOD([], HRESULT, "Next", (["in"], c_ulong), (["in"], POINTER(c_void_p)), (["in"], POINTER(c_ulong)))]


class _Error(IUnknown):
    _iid_ = GUID("{B7C82D61-FBE8-4B47-9B27-6C0D2E0DE0A3}")
    _methods_ = [COMMETHOD(["propget"], HRESULT, "StartIndex", (["out", "retval"], POINTER(c_ulong))),
                 COMMETHOD(["propget"], HRESULT, "Length", (["out", "retval"], POINTER(c_ulong)))]


class _Errors(IUnknown):
    _iid_ = GUID("{803E3BD4-2828-4410-8290-418D1D73C762}")
    _methods_ = [COMMETHOD([], HRESULT, "Next", (["in"], POINTER(POINTER(_Error))))]


class _Checker(IUnknown):
    _iid_ = GUID("{B6FD0B71-E2BC-4653-8D05-F197E412770B}")
    _methods_ = [COMMETHOD(["propget"], HRESULT, "LanguageTag", (["in"], POINTER(c_void_p))),
                 COMMETHOD([], HRESULT, "Check", (["in"], c_wchar_p), (["out", "retval"], POINTER(POINTER(_Errors)))),
                 COMMETHOD([], HRESULT, "Suggest", (["in"], c_wchar_p), (["out", "retval"], POINTER(POINTER(_Strings))))]


class _Factory(IUnknown):
    _iid_ = GUID("{8E018A9D-2415-4677-BF08-794EA61F94BB}")
    _methods_ = [COMMETHOD(["propget"], HRESULT, "SupportedLanguages", (["in"], POINTER(c_void_p))),
                 COMMETHOD([], HRESULT, "IsSupported", (["in"], c_wchar_p), (["out", "retval"], POINTER(c_int))),
                 COMMETHOD([], HRESULT, "CreateSpellChecker", (["in"], c_wchar_p), (["out", "retval"], POINTER(POINTER(_Checker))))]


def check(text: str, languages=("en-GB", "en-IN", "en-US")) -> list[tuple[str, list[str]]] | None:
    """Each misspelt word with up to four suggestions; None when Windows has no English checker."""
    comtypes.CoInitialize()
    try:
        f = comtypes.CoCreateInstance(GUID("{7AB36653-1796-484B-BDFA-E74F1DB7C1DC}"), _Factory)
        # A word fine in any English is fine: colour and color both pass.
        all_ = [f.CreateSpellChecker(tag) for tag in languages if f.IsSupported(tag)]
        if not all_:
            return None

        def wrong(c, s):
            out, errs = [], c.Check(s)
            while True:
                e = POINTER(_Error)()
                errs.Next(byref(e))
                if not e:
                    return out
                out.append(s[e.StartIndex:e.StartIndex + e.Length])

        found = []
        for w in dict.fromkeys(wrong(all_[0], text)):
            if any(not wrong(c, w) for c in all_[1:]):
                continue
            hints, them = [], all_[0].Suggest(w)
            while len(hints) < 4:
                p, n = c_void_p(), c_ulong()
                them.Next(1, byref(p), byref(n))
                if not n.value:
                    break
                hints.append(ctypes.wstring_at(p.value))
                ctypes.windll.ole32.CoTaskMemFree(p)
            found.append((w, hints))
        return found
    except (OSError, comtypes.COMError):
        return None
