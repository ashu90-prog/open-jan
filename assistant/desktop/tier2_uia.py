"""Tier 2: the accessibility tree — the fast path.

This is what makes interaction feel instant. Asking Windows where the controls
are takes ~100 ms and costs nothing; taking a screenshot and asking a vision
model costs 10-20 seconds and real tokens. Opensky is quick for exactly this
reason: it matches locally first and only falls back to a model when the local
answer is empty.

An earlier version of this file returned ZERO controls for Spotify and was
quietly useless, which is why everything fell through to vision and every task
took twenty seconds. Two mistakes caused it:

* it walked from `GetForegroundControl()`, which is not reliably the window you
  mean -- walk from `ControlFromHandle(hwnd)` instead;
* it stopped at depth 7, and Electron/Chromium apps bury their real controls
  far deeper than that. Spotify's tree is 14 levels down.

With both fixed, the same window yields ~190 nodes in 0.1 s including every
button, tab and slider. Cheap enough to do before *every* action.
"""

from __future__ import annotations

import time
from collections import deque
from dataclasses import dataclass, field

from .uia_thread import on_uia

# Taken from how Opensky filters its own UI Automation walk (app/controls/
# windows.js). Three things it does that are worth copying exactly:
#   * skip anything IsOffscreen -- a control scrolled out of view still has a
#     rectangle, and clicking it hits whatever is actually in that spot now;
#   * skip IsPassword subtrees entirely, not just the focused field;
#   * leave Window/Pane out of the clickable set, since they are containers
#     whose centre is rarely a thing you meant to press.
CLICKABLE = {"Button", "MenuItem", "ListItem", "TabItem", "Hyperlink", "CheckBox",
             "RadioButton", "SplitButton", "TreeItem", "Text", "Image",
             "Document", "DataItem", "Custom", "Group", "ToolBar", "Slider",
             "Tab", "Header", "HeaderItem", "Thumb"}

# Typing targets, kept separate: useful to know about, wrong to click blindly.
EDITABLE = {"Edit", "ComboBox", "Spinner"}

MAX_DEPTH = 16
MAX_NODES = 1200
DEADLINE_S = 2.5

_MOD = None
_TRIED = 0.0             # when loading it last failed: tried again later, never given up for good
_cache: dict[int, tuple[float, list]] = {}
CACHE_TTL = 1.2          # a UI does not change meaningfully faster than this


@on_uia(default=lambda: None)
def _uia():
    global _MOD, _TRIED
    if _MOD is None and (not _TRIED or time.time() - _TRIED > 5):
        _TRIED = time.time()
        try:
            import uiautomation as auto
            auto.SetGlobalSearchTimeout(1.0)
            _MOD = auto
        except Exception:
            _MOD = None
    return _MOD


@on_uia(default=lambda: False)
def warm() -> bool:
    """Load the library and make its client on the UI Automation thread. Loaded first on any other thread, it fails for the whole program."""
    if _uia() is None:
        return False
    try:
        _client()
    except Exception:
        return False
    return True


def available() -> bool:
    return _uia() is not None


INSTALL_HINT = "pip install uiautomation   (enables instant clicking by name)"


@dataclass
class Control:
    index: int
    name: str
    role: str
    rect: tuple[int, int, int, int]
    enabled: bool = True
    depth: int = 0
    children: list = field(default_factory=list)
    el: object = field(default=None, repr=False, compare=False)      # the live thing behind it

    @property
    def center(self) -> tuple[int, int]:
        l, t, r, b = self.rect
        return ((l + r) // 2, (t + b) // 2)

    @property
    def area(self) -> int:
        l, t, r, b = self.rect
        return max(0, r - l) * max(0, b - t)

    def label(self) -> str:
        return f"[{self.index}] {self.role}: {self.name or '(unnamed)'} @{self.center}"


# UI Automation numbers its control types; the ones a person can use or read.
ROLES = {50000: "Button", 50001: "Calendar", 50002: "CheckBox", 50003: "ComboBox", 50004: "Edit", 50005: "Hyperlink",
         50006: "Image", 50007: "ListItem", 50009: "Menu", 50011: "MenuItem", 50013: "RadioButton", 50015: "Slider",
         50016: "Spinner", 50018: "Tab", 50019: "TabItem", 50020: "Text", 50021: "ToolBar", 50022: "ToolTip",
         50024: "TreeItem", 50025: "Custom", 50026: "Group", 50027: "Thumb", 50029: "DataItem", 50030: "Document",
         50031: "SplitButton", 50034: "Header", 50035: "HeaderItem"}
_raw = None                       # (client, what to fetch, which ones), made once on the UI Automation thread
_els: dict[int, list] = {}        # window -> the live elements behind the last list, same order


def _client():
    global _raw
    if _raw is None:
        from uiautomation import uiautomation as ua
        u = ua._AutomationClient.instance().IUIAutomation
        cr = u.CreateCacheRequest()
        for prop in (30005, 30003, 30001, 30010, 30019):      # name, kind, rectangle, enabled, password
            cr.AddProperty(prop)
        shown = u.CreateAndCondition(u.CreatePropertyCondition(30022, False), u.CreatePropertyCondition(30016, True))
        _raw = (u, cr, shown)
    return _raw


def _popups(hwnd: int) -> list[int]:
    """Menus and dialogs that belong to a window are windows of their own."""
    from . import stage
    out = []

    def cb(h, _):
        if h != hwnd and stage.user32.IsWindowVisible(h) and stage.user32.GetWindow(stage.wintypes.HWND(h), 4) == hwnd:
            out.append(int(h))
        return len(out) < 4
    stage.user32.EnumWindows(stage._ENUM(cb), 0)
    return out


def _bulk(hwnd: int, max_items: int, named_only: bool) -> list[Control] | None:
    """The whole window in one call, about ten times faster than walking it. None = use the walk."""
    try:
        u, cr, shown = _client()
        out, els = [], []
        for h in [*_popups(hwnd), hwnd]:                      # what lies on top is what can be used now
            found = u.ElementFromHandle(h).FindAllBuildCache(4, shown, cr)
            for i in range(found.Length):
                e = found.GetElement(i)
                role = ROLES.get(e.CachedControlType)
                if role is None or e.CachedIsPassword:
                    continue
                name = (e.CachedName or "").strip()
                r = e.CachedBoundingRectangle
                if r.right - r.left <= 2 or r.bottom - r.top <= 2 or not (name or not named_only or role in EDITABLE):
                    continue
                els.append(e)
                out.append(Control(len(out) + 1, name, role, (r.left, r.top, r.right, r.bottom), bool(e.CachedIsEnabled), el=e))
                if len(out) >= max_items:
                    break
        if not out:
            return None
        _els.pop(hwnd, None)
        _els[hwnd] = els
        while len(_els) > 3:
            _els.pop(next(iter(_els)))
        return out
    except Exception:
        return None


@on_uia(default=list)
def enumerate_controls(max_items: int = 200, max_depth: int = MAX_DEPTH,
                       named_only: bool = True, hwnd: int | None = None,
                       use_cache: bool = True) -> list[Control]:
    """Every usable control in a window, breadth-first and bounded.

    Bounded because a Chromium window can expose tens of thousands of nodes and
    an unbounded walk is how naive UIA code freezes. Cached briefly because the
    operator asks for this before every action.
    """
    auto = _uia()
    if auto is None:
        return []

    if hwnd is None:
        from .stage import target_window
        hwnd = target_window()
    if not hwnd:
        return []

    if use_cache:
        hit = _cache.get(hwnd)
        if hit and time.time() - hit[0] < CACHE_TTL:
            return hit[1][:max_items]
    quick = _bulk(hwnd, max(max_items, 400), named_only)
    if quick is not None:
        if use_cache:
            _cache[hwnd] = (time.time(), quick)
            if len(_cache) > 12:
                _cache.pop(next(iter(_cache)))
        return quick[:max_items]
    _els.pop(hwnd, None)

    try:
        root = auto.ControlFromHandle(hwnd)
    except Exception:
        root = None
    if root is None:
        return []

    out: list[Control] = []
    queue: deque = deque([(root, 0)])
    idx = 1
    nodes = 0
    deadline = time.time() + DEADLINE_S

    while queue and len(out) < max_items and nodes < MAX_NODES:
        if time.time() > deadline:
            break
        node, depth = queue.popleft()
        try:
            children = node.GetChildren()
        except Exception:
            children = []
        for ch in children:
            nodes += 1
            if len(out) >= max_items or nodes >= MAX_NODES:
                break
            try:
                # A password subtree is never walked into, let alone clicked.
                if bool(getattr(ch, "IsPassword", False)):
                    continue
                offscreen = bool(getattr(ch, "IsOffscreen", False))
                name = (ch.Name or "").strip()
                role = ch.ControlTypeName.replace("Control", "")
                rect = ch.BoundingRectangle
                box = (rect.left, rect.top, rect.right, rect.bottom)
                visible = (box[2] - box[0]) > 2 and (box[3] - box[1]) > 2
                usable = role in CLICKABLE or (role in EDITABLE and not named_only)
                if visible and not offscreen and usable and (name or not named_only):
                    out.append(Control(index=idx, name=name, role=role, rect=box,
                                       enabled=bool(ch.IsEnabled), depth=depth))
                    idx += 1
                if depth + 1 < max_depth and not offscreen:
                    queue.append((ch, depth + 1))
            except Exception:
                continue

    if use_cache:
        _cache[hwnd] = (time.time(), out)
        if len(_cache) > 12:
            for k in list(_cache)[:6]:
                _cache.pop(k, None)
    return out


def _score(name: str, query: str) -> float:
    """How well a control name answers a query. 0 = no match."""
    n, q = name.lower().strip(), query.lower().strip()
    if not n or not q:
        return 0.0
    if n == q:
        return 1.0
    # Prefix matches are only strong when the two are of comparable length.
    # Without this guard the control "Play" scores 0.86 against the query
    # "playlist" purely because it is a prefix of it, and the assistant hits
    # the play button instead of opening a playlist.
    if n.startswith(q) or q.startswith(n):
        shorter, longer = sorted((len(n), len(q)))
        ratio = shorter / max(longer, 1)
        if ratio >= 0.6:
            return 0.9 - min(abs(len(n) - len(q)) / 100, 0.2)
        return 0.45 * ratio
    if q in n:
        return 0.75 - min((len(n) - len(q)) / 200, 0.25)
    if n in q:
        return 0.6
    qw = [w for w in q.split() if len(w) > 2]
    if qw:
        hits = sum(1 for w in qw if w in n)
        if hits:
            return 0.3 + 0.3 * (hits / len(qw))
    return 0.0


def find(query: str, controls: list[Control] | None = None,
         hwnd: int | None = None, threshold: float = 0.45) -> Control | None:
    """Best control matching a name. Scored rather than first-wins, so
    'Play' does not grab 'Playlists' when a real 'Play' button exists."""
    items = controls if controls is not None else enumerate_controls(hwnd=hwnd)
    if not items:
        return None
    best, best_score = None, 0.0
    for c in items:
        sc = _score(c.name, query)
        if sc and c.role in ("Text", "Image", "Group", "Document", *EDITABLE):
            sc -= 0.02                    # its label or its box, when a real button has the same name
        if sc > best_score or (sc == best_score and best and c.area < best.area):
            best, best_score = c, sc
    return best if best_score >= threshold else None


def find_all(query: str, hwnd: int | None = None, limit: int = 6) -> list[Control]:
    items = enumerate_controls(hwnd=hwnd)
    scored = [(c, _score(c.name, query)) for c in items]
    scored = [(c, s) for c, s in scored if s >= 0.4]
    scored.sort(key=lambda t: -t[1])
    return [c for c, _ in scored[:limit]]


def click_named(query: str, button: str = "left",
                hwnd: int | None = None) -> tuple[bool, str, tuple[int, int] | None]:
    """Click a control by its accessible name. Instant: no model, no screenshot."""
    if not available():
        return False, f"uiautomation not installed. {INSTALL_HINT}", None
    ctrl = find(query, hwnd=hwnd)
    if ctrl is None:
        names = ", ".join(c.name for c in enumerate_controls(hwnd=hwnd)[:14] if c.name)
        return False, (f"no control named {query!r}. Visible: {names or 'none'}"), None
    if not ctrl.enabled:
        return False, f"{ctrl.name!r} is disabled", ctrl.center
    # Prefer the control's own Invoke pattern for a plain left click: it does
    # not move the pointer, works when the window is partly covered, and
    # cannot miss. Fall back to a real click when there is no pattern -- which
    # is exactly how Opensky orders it.
    how = use(ctrl, hwnd, button)
    return True, f"{how} {ctrl.role} {ctrl.name!r} at {ctrl.center}", ctrl.center


def use(ctrl: Control, hwnd: int | None = None, button: str = "left", count: int = 1) -> str:
    """Press a control: without the mouse where the app allows it, else with a real click."""
    from . import input_win as win
    from . import stage
    hwnd = hwnd or stage.target_window()
    if button == "left" and ctrl.role not in EDITABLE:
        with stage.quietly(hwnd):
            if press_control(hwnd, ctrl.index, ctrl.name, count, ctrl.el):
                invalidate(hwnd)
                return "pressed"
    if stage.sharing() and hwnd:
        stage.reveal(hwnd)
        # Revealing may have moved the window, and with it the control.
        invalidate(hwnd)
        ctrl = next((c for c in enumerate_controls(hwnd=hwnd, max_items=400) if (c.name, c.role) == (ctrl.name, ctrl.role)), ctrl)
    win.click(*ctrl.center, button=button, count=count)
    invalidate(hwnd)
    return "clicked"


def _live(hwnd: int, index: int, name: str, el=None):
    """The live control behind a listed one, or None when the list is out of date."""
    els = _els.get(hwnd) or []
    if el is None and not 0 < index <= len(els):
        return None
    e = el if el is not None else els[index - 1]
    if (e.CurrentName or "").strip() != name:
        return None
    return _uia().Control.CreateControlFromElement(e)


INVOKE, SELECT, TOGGLE, EXPAND, LEGACY = 10000, 10010, 10015, 10005, 10018


@on_uia(default=lambda: True, timeout=6.0)        # no answer = it opened a dialog and waits for it
def press_control(hwnd: int, index: int, name: str, count: int = 1, el=None) -> bool:
    """Press through UI Automation: no pointer, no focus, works on a covered window. False = it cannot."""
    try:
        node = _live(hwnd, index, name, el)
        if node is None:
            return False
        role = node.ControlTypeName.replace("Control", "")
        picks = role in ("ListItem", "TreeItem", "DataItem", "TabItem", "RadioButton")
        order = [INVOKE] if count == 2 else [SELECT, INVOKE] if picks else [INVOKE, TOGGLE, SELECT, EXPAND]
        for up in range(3):                      # a label inside a button: the button is what gets pressed
            for pid in order if not up else [INVOKE]:
                p = node.GetPattern(pid)
                if p is None:
                    continue
                if pid == EXPAND:
                    p.Collapse(0) if p.ExpandCollapseState == 1 else p.Expand(0)      # 0: the library would wait half a second
                else:
                    getattr(p, {INVOKE: "Invoke", TOGGLE: "Toggle", SELECT: "Select"}[pid])(0)
                return True
            if not up and count == 1 and role not in ("Text", "Image", "Group", "Document", "Custom"):
                p = node.GetPattern(LEGACY)
                if p is not None and p.DefaultAction:
                    p.DoDefaultAction(0)
                    return True
            if role not in ("Text", "Image") or count == 2:
                return False
            node = node.GetParentControl()
            if node is None:
                return False
    except Exception:
        pass
    return False


@on_uia(default=lambda: False, timeout=4.0)
def set_text(hwnd: int, index: int, name: str, text: str, add: bool = False, el=None) -> bool:
    """Put text in a field without the keyboard, and check it arrived. False = type it for real."""
    try:
        node = _live(hwnd, index, name, el)
        if node is None or node.IsPassword:
            return False
        p = node.GetPattern(10002)
        if p is None or p.IsReadOnly:
            return False
        want = (p.Value or "") + text if add else text
        p.SetValue(want, 0)
        flat = lambda s: " ".join((s or "").split())
        end = time.time() + 0.25
        while time.time() < end:
            if flat(p.Value) == flat(want):
                return True
            time.sleep(0.01)
    except Exception:
        pass
    return False


@on_uia(default=str, timeout=4.0)
def field_text(hwnd: int, index: int, name: str) -> str:
    """What is already in a field."""
    try:
        node = _live(hwnd, index, name)
        p = node.GetPattern(10002)
        if p is not None:
            return p.Value or ""
        p = node.GetPattern(10014)
        return p.DocumentRange.GetText(2000) if p is not None else ""
    except Exception:
        return ""


@on_uia(default=lambda: False, timeout=4.0)
def scroll_window(hwnd: int, amount: int) -> bool:
    """Scroll the largest scrollable part of a window without the wheel. Negative = down."""
    try:
        u, _, _ = _client()
        found = u.ElementFromHandle(hwnd).FindAll(4, u.CreateAndCondition(
            u.CreatePropertyCondition(30037, True), u.CreatePropertyCondition(30022, False)))   # can scroll up and down
        best, size = None, 0
        for i in range(min(found.Length, 40)):
            r = found.GetElement(i).CurrentBoundingRectangle
            if (r.right - r.left) * (r.bottom - r.top) > size:
                best, size = found.GetElement(i), (r.right - r.left) * (r.bottom - r.top)
        if best is None:
            return False
        p = _uia().Control.CreateControlFromElement(best).GetPattern(10004)
        was = p.VerticalScrollPercent
        for _ in range(max(1, min(abs(amount), 30))):
            p.Scroll(2, 4 if amount < 0 else 1, 0)          # one wheel notch is about one small step
        return p.VerticalScrollPercent != was or was in (0, 100)
    except Exception:
        return False


@on_uia(default=lambda: (True, "asked it to press, but the window has not answered yet (it may be showing a dialog); look at the screen before pressing again"), timeout=6.0)
def invoke_named(query: str, hwnd: int | None = None) -> tuple[bool, str]:
    """Activate a control through UI Automation itself, without moving the mouse.

    More reliable than clicking for items that are scrolled out of view or
    behind another window, and it does not disturb the pointer.
    """
    auto = _uia()
    if auto is None:
        return False, INSTALL_HINT
    ctrl = find(query, hwnd=hwnd)
    if ctrl is None:
        return False, f"no control named {query!r}"
    try:
        node = auto.ControlFromPoint(*ctrl.center)
        if node is None:
            return False, "could not resolve the control"
        for pattern in ("GetInvokePattern", "GetTogglePattern",
                        "GetSelectionItemPattern", "GetExpandCollapsePattern"):
            getter = getattr(node, pattern, None)
            if getter is None:
                continue
            try:
                p = getter()
            except Exception:
                continue
            if p is None:
                continue
            for method in ("Invoke", "Toggle", "Select", "Expand"):
                fn = getattr(p, method, None)
                if fn:
                    fn()
                    return True, f"invoked {ctrl.name!r} via {pattern[3:-7]}"
    except Exception as e:
        return False, f"invoke failed: {e}"
    return False, f"{ctrl.name!r} has no invokable pattern — click it instead"


@on_uia(default=lambda: False, timeout=4.0)
def _press_point(x: int, y: int) -> bool:
    try:
        node = _uia().ControlFromPoint(x, y)
        for _ in range(3):
            r = node.BoundingRectangle
            if (r.right - r.left) * (r.bottom - r.top) > 400_000:       # a page or a panel, not a button
                return False
            p = node.GetPattern(INVOKE) if node.ControlTypeName != "ListItemControl" else None
            if p is not None:
                p.Invoke(0)
                return True
            node = node.GetParentControl()
    except Exception:
        pass
    return False


def tap(x: int, y: int, button: str = "left", count: int = 1) -> str:
    """Click a place on screen, without the mouse if a button there can be pressed directly."""
    from . import input_win as win
    from . import stage
    if button == "left" and count == 1 and stage.sharing():
        with stage.quietly(stage.root(stage.user32.WindowFromPoint(stage.wintypes.POINT(int(x), int(y))))):
            if _press_point(int(x), int(y)):
                invalidate()
                return "pressed"
    win.click(int(x), int(y), button=button, count=count)
    invalidate()
    return "clicked"


def wheel(amount: int, hwnd: int = 0) -> None:
    """Scroll the window being worked on, without the mouse where the app allows it."""
    from . import input_win as win
    from . import stage
    h = hwnd or stage.target_window()
    if stage.sharing() and h:
        if scroll_window(h, int(amount)):
            invalidate(h)
            return
        stage.reveal(h)
        l, t, r, b = stage._rect(h)
        win.glide((l + r) // 2, (t + b) // 2)
    win.scroll(int(amount))
    invalidate(h)


def write(text: str, ctrl: Control | None = None, hwnd: int = 0, add: bool = False) -> str:
    """Type into a field (or wherever the caret of the working window is). Raises ValueError if that is no place to type."""
    from . import input_win as win
    from . import stage
    from .operator import _typing_target_ok
    h = hwnd or stage.target_window()
    if ctrl is not None:
        if _SECRET_NAME.search(ctrl.name or ""):
            raise ValueError("that is a password or card field; I leave those to you")
        with stage.quietly(h):
            if set_text(h, ctrl.index, ctrl.name, text, add, ctrl.el):
                invalidate(h)
                return f"{ctrl.role} {ctrl.name!r}"
        use(ctrl, h)
        time.sleep(0.05)
    elif stage.sharing():
        stage.work_on(h)
    stage.need()                         # brings the working window in front before looking where the caret is
    if h and not stage._direct.get():
        from .reflex import aim
        aim(h)                           # and makes sure it is THAT program that has the keyboard
    ok, where = _typing_target_ok()
    if not ok:
        raise ValueError(f"not typing: focus is on {where}, not a text field. Click the field first.")
    if ctrl is not None and not add:
        win.press("ctrl+a")
    win.type_text(text)
    invalidate(h)
    return where


@on_uia(default=dict, timeout=4.0)
def focused_field() -> dict:
    auto = _uia()
    if auto is None:
        return {}
    try:
        f = auto.GetFocusedControl()
        if f is None:
            return {}
        return {"name": (f.Name or "").strip(),
                "role": f.ControlTypeName.replace("Control", ""),
                "is_password": bool(getattr(f, "IsPassword", False))}
    except Exception:
        return {}


# Whole words only. Substring matching looked safe and was not: "pin" is
# inside "shopping", so on any shopping site a field called "Shopping bag"
# counted as a password field and blocked ALL typing. That is what killed a
# real 7-step task with "stopped: a password field has focus".
_SECRET_NAME = __import__("re").compile(
    r"(?i)(?:^|\b)(password|passwd|passcode|pass\s*code|pin|otp|cvv|cvc|"
    r"security\s*code|secret|card\s*number)(?:\b|$)")


def has_password_field() -> bool:
    """True only when the FOCUSED control is genuinely a secret field."""
    info = focused_field()
    if info.get("is_password"):
        return True                      # the control says so itself: definitive
    return bool(_SECRET_NAME.search(info.get("name") or ""))


def invalidate(hwnd: int | None = None) -> None:
    """Drop the cache after an action that changes the screen."""
    if hwnd is None:
        _cache.clear()
    else:
        _cache.pop(hwnd, None)
