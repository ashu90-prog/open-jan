import ast as _ast, base64 as _b64, builtins as _bi, contextlib as _cl, io as _io, os as _os, runpy as _rp, shlex as _sh, subprocess as _sp, sys as _sys, traceback as _tb
_spaces = {}
_os.chdir("/work")
_sys.executable = "python"
_sys.dont_write_bytecode = True
_BASE = set(_sys.modules)


def _tree():
    out = {}
    for d, sub, fs in _os.walk("/work"):
        sub[:] = [s for s in sub if s not in ("__pycache__", ".pytest_cache", ".config", ".cache")]
        for f in fs:
            p = _os.path.join(d, f)
            with _cl.suppress(OSError):
                s = _os.stat(p); out[p[6:]] = (s.st_mtime_ns, s.st_size)
    return out


def _all_code():
    """Imports of the scripts lying here, so what they need is loaded before they run."""
    out = []
    for f in _tree():
        if f.endswith(".py"):
            with _cl.suppress(OSError):
                out += [l for l in open("/work/" + f, encoding="utf-8", errors="replace") if l.lstrip().startswith(("import ", "from "))]
    return "\n".join(l.strip() for l in out)[:20000]


def _own(name):
    """Modules that lie in /work are read again each time: they may have been changed."""
    m = _sys.modules.get(name)
    return str(getattr(m, "__file__", "") or "").startswith("/work")


def _python(argv, cwd=None, stdin=""):
    """python file.py ..., python -m x ..., python -c ... without a second process."""
    out, err, code = _io.StringIO(), _io.StringIO(), 0
    keep = (_sys.argv, _os.getcwd(), list(_sys.path), _sys.stdin)
    for n in [n for n in _sys.modules if _own(n)]:
        del _sys.modules[n]
    argv = [a for a in map(str, argv) if a not in ("-u", "-B", "-I", "-s", "-E")]
    try:
        if cwd:
            _os.chdir(cwd)
        _sys.stdin = _io.StringIO(stdin or "")
        with _cl.redirect_stdout(out), _cl.redirect_stderr(err):
            try:
                if argv[:1] == ["-c"]:
                    _sys.argv = ["-c", *argv[2:]]; _sys.path.insert(0, _os.getcwd()); exec(compile(argv[1], "<string>", "exec"), {"__name__": "__main__"})
                elif argv[:1] == ["-m"]:
                    _sys.argv = argv[1:]; _sys.path.insert(0, _os.getcwd())
                    _rp.run_module(argv[1] + (".__main__" if argv[1] in ("unittest", "pytest") else ""), run_name="__main__", alter_sys=False)
                elif argv:
                    _sys.argv = argv; _sys.path.insert(0, _os.path.dirname(_os.path.abspath(argv[0]))); _rp.run_path(argv[0], run_name="__main__")
            except SystemExit as e:
                code = e.code if isinstance(e.code, int) else 0 if e.code is None else (print(e.code, file=_sys.stderr), 1)[1]
            except BaseException:
                _tb.print_exc(); code = 1
    finally:
        _sys.argv, d, _sys.path[:], _sys.stdin = keep; _os.chdir(d)
        for n in [n for n in _sys.modules if _own(n)]:
            del _sys.modules[n]
    return code, out.getvalue(), err.getvalue()


def _run_shim(args, cwd=None, input=None, capture_output=False, text=None, check=False, stdout=None, stderr=None, shell=False, encoding=None, universal_newlines=None, **_):
    argv = _sh.split(args) if isinstance(args, str) else [str(a) for a in args]
    if not argv or _os.path.basename(argv[0]).lower().removesuffix(".exe") not in ("python", "python3", "py"):
        raise FileNotFoundError(f"only python can be run in the workbench, not {argv[0] if argv else ''!r}")
    txt = bool(text or encoding or universal_newlines)
    code, o, e = _python(argv[1:], cwd, input.decode() if isinstance(input, bytes) else input)
    if stderr == _sp.STDOUT:
        o, e = o + e, ""
    if not (capture_output or stdout is not None):
        print(o, end="")
    if not (capture_output or stderr is not None):
        print(e, end="", file=_sys.stderr)
    r = _sp.CompletedProcess(args, code, o if txt else o.encode(), e if txt else e.encode())
    if check and code:
        raise _sp.CalledProcessError(code, args, r.stdout, r.stderr)
    return r


class _Popen:
    def __init__(self, args, **k):
        k.pop("stdin", None); k["capture_output"] = True; k.pop("stdout", None); k.pop("stderr", None); self._a, self._k, self.returncode = args, k, None

    def communicate(self, input=None, timeout=None):
        r = _run_shim(self._a, input=input, **self._k); self.returncode = r.returncode; return r.stdout, r.stderr

    def wait(self, timeout=None):
        return self.communicate() and self.returncode


_sp.run, _sp.Popen = _run_shim, _Popen
_sp.check_output = lambda a, **k: _run_shim(a, **{**k, "stdout": -1, "check": True}).stdout
_sp.call = lambda a, **k: _run_shim(a, **k).returncode
_sp.check_call = lambda a, **k: _run_shim(a, **{**k, "check": True}).returncode
_os.system = lambda c: _run_shim(c).returncode


def _loud():
    """Values that are thrown away in silence are how a wrong total gets called done: say so."""
    pd = _sys.modules.get("pandas")
    if pd is None or getattr(pd, "_jan_loud", False):
        return
    pd._jan_loud = True

    def wrap(name):
        real = getattr(pd, name)

        def f(arg, *a, **k):
            res = real(arg, *a, **k)
            if name == "to_datetime" and k.get("dayfirst") and hasattr(arg, "str") and hasattr(res, "where"):
                with _cl.suppress(Exception):           # day first also turns 2026-01-02 round, which nobody means
                    iso = arg.astype(str).str.strip().str.fullmatch(r"\d{4}-\d{2}-\d{2}([ T].*)?")
                    right = real(arg.where(iso).str.strip(), errors="coerce", format="ISO8601")
                    if (iso & right.notna() & (right != res)).any():
                        res = res.where(~(iso & right.notna()), right)
                        print("[note] dates written YYYY-MM-DD were kept as they are; dayfirst was used only for the others.")
            if k.get("errors") == "coerce" and hasattr(arg, "isna") and hasattr(res, "isna"):
                lost = res.isna() & arg.notna() & (arg.astype(str).str.strip() != "")
                if lost.any():
                    eg = ", ".join(repr(x) for x in list(dict.fromkeys(arg[lost].astype(str)))[:4])
                    print(f"[WARNING] {name}: {int(lost.sum())} of {len(arg)} values could NOT be read and became empty, e.g. {eg}. "
                          + ("Mixed ways of writing dates: use format='mixed', dayfirst=... or read each form by itself, and check day and month." if name == "to_datetime" else "Clean these first.")
                          + " Do not go on with rows lost like this.")
            return res
        setattr(pd, name, f)
    wrap("to_datetime"); wrap("to_numeric")
    merge = pd.DataFrame.merge

    def loud_merge(self, right, *a, **k):
        res = merge(self, right, *a, **k)
        if len(res) > len(self) and k.get("how", "inner") in ("inner", "left"):
            print(f"[note] merge made {len(res)} rows out of {len(self)}: some keys occur more than once on the right.")
        return res
    pd.DataFrame.merge = loud_merge


def _run(code, space):
    if "pandas" in code:
        with _cl.suppress(Exception):
            import pandas
    _loud()
    ns = _spaces.setdefault(space, {"__name__": "__main__", "__builtins__": _bi, "run": lambda c, **k: _run_shim(c, **{"text": True, "capture_output": True, **k})})
    _os.chdir("/work"); _sys.path[:0] = [] if "/work" in _sys.path else ["/work"]
    for n in [n for n in _sys.modules if _own(n)]:
        del _sys.modules[n]
    before, out, ok = _tree(), _io.StringIO(), True
    with _cl.redirect_stdout(out), _cl.redirect_stderr(out):
        try:
            tree = _ast.parse(code, "work.py"); last = None
            if tree.body and isinstance(tree.body[-1], _ast.Expr):
                last = _ast.Expression(tree.body.pop().value)
            exec(compile(tree, "work.py", "exec"), ns)
            if last is not None:
                v = eval(compile(last, "work.py", "eval"), ns)
                if v is not None:
                    print(v if isinstance(v, str) else repr(v) if not hasattr(v, "to_string") else v)
        except SystemExit as e:
            ok = not e.code
            if e.code: print("exit code", e.code)
        except BaseException as e:
            ok = False
            lines, tb = code.splitlines(), [f for f in _tb.extract_tb(e.__traceback__) if f.filename == "work.py" or f.filename.startswith("/work")]
            for f in tb[-4:]:
                src = lines[f.lineno - 1].strip() if f.filename == "work.py" and f.lineno and f.lineno <= len(lines) else f.line
                print(f"  {f.filename}, line {f.lineno}: {src}")
            print("".join(_tb.format_exception_only(e)).strip()[-1200:])
    with _cl.suppress(Exception):
        if "matplotlib.pyplot" in _sys.modules:
            plt = _sys.modules["matplotlib.pyplot"]
            if plt.get_fignums() and not any(f.endswith((".png", ".svg", ".pdf")) for f in set(_tree()) - set(before)):
                plt.savefig("/work/chart.png", dpi=130, bbox_inches="tight")
            plt.close("all")
    after, files = _tree(), []
    for f, st in after.items():
        if before.get(f) != st:
            with open("/work/" + f, "rb") as h:
                files.append({"name": f, "size": st[1], "b64": _b64.b64encode(h.read()).decode() if st[1] <= 30_000_000 else ""})
    return _to_js({"ok": ok, "out": out.getvalue()[-60000:], "files": files, "gone": [f for f in before if f not in after]})


from pyodide.ffi import to_js as _tj
import js as _js
_to_js = lambda o: _tj(o, dict_converter=_js.Object.fromEntries)
