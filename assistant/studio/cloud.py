"""Free computers that render a part of a film while this PC renders the rest: Kaggle and Google Colab.

The maker of a film writes cloud/ask.json into the film's folder and goes on with its own shots. Jan (never the maker, it sees
no key) packs those shots, shares them out, brings the finished ones back to cloud/done/ and writes cloud/answer.json. What does
not come back in time the maker renders itself, so a film never depends on somebody else's computer.
Both are used with their own official command-line tools, on the owner's own account, within its free limits.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

from ..kernel.jsonstate import load, save

KEY = "KAGGLE_API_TOKEN"
NAMES = {"kaggle": "Kaggle", "colab": "Google Colab"}
WORKER = Path(__file__).with_name("cloud_worker.py")
KIT = Path.home() / ".claude" / "skills" / "blender-film"
MOST = 95 * 1024 * 1024
PRIVATE = re.compile(r"(?i)(?:^|/)(?:\.env[^/]*|[^/]*(?:secret|token|password|credential)[^/]*|id_(?:rsa|ed25519)[^/]*|\.git)(?:/|$)")

ASK = """
FREE COMPUTERS HELP: {who} can render a part of this film at the same time as this PC. {can}
1. When every shot is tested with a still, split them. The shots marked "RENDERED BY A FREE COMPUTER" in PLAN.md are given away; without such marks render about {mine} of the seconds here and give away the rest.
2. Put what those shots need into cloud/pack/ (scene scripts, pictures, models; under 80 MB, no voice, no finished pictures), all paths relative to that folder. Then write cloud/ask.json LAST, when the pack is complete:
{{"engine": "blender" or "web", "minutes": <longest time it may take>, "shots": [{{"id": "s05", "run": ["python", "{{blend}}", "scene.py", "--from", "8", "--to", "12", "--movie", "s05.mp4"], "file": "s05.mp4"}}]}}
   {{blend}} stands for the blend.py of the blender-film skill. For "web": ["npx", "--yes", "hyperframes", "render", ...]. Each shot runs in its own copy of the pack; write exactly the file you name.
3. Render your own share here meanwhile. Finished shots appear in cloud/done/<id>.mp4, and cloud/answer.json appears at the end with "done" and "bad". Look every minute at most.
4. A free computer needs about 5 minutes for each shot and works through your list from the top. When your own shots are ready, do not sit and wait: take the given-away shots that are still missing from the END of the list, one at a time, looking into cloud/done before each, until you meet. Render here also what is bad, or looks different beside its neighbours. Then write cloud/stop.txt so the free computers are let go.
"""


def exe(name: str) -> str | None:
    f = Path.home() / ".local" / "bin" / (name + (".exe" if os.name == "nt" else ""))
    return str(f) if f.is_file() else shutil.which(name)


async def call(args: list[str], seconds: float = 120, cwd: str | None = None, feed: str | None = None) -> tuple[int, str]:
    """Run one of the two tools without a window. (code, everything it said)."""
    p = await asyncio.create_subprocess_exec(*args, cwd=cwd, stdin=asyncio.subprocess.PIPE if feed is not None else asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                                             env={**os.environ, "PYTHONUTF8": "1", "NO_COLOR": "1", "BROWSER": "none"}, creationflags=0x08000000 if os.name == "nt" else 0)
    try:
        out = (await asyncio.wait_for(p.communicate(feed.encode() if feed is not None else None), seconds))[0]
    except BaseException as e:
        if p.returncode is None:
            p.kill()
            await p.wait()
        if isinstance(e, TimeoutError):
            return -1, "it took too long to answer"
        raise
    return p.returncode or 0, out.decode("utf-8", "replace")


def last(text: str) -> str:
    rows = [x.strip() for x in text.splitlines() if x.strip()]
    return (rows[-1] if rows else "no answer")[:250]


def pack(folder: Path, job: dict, to: Path) -> None:
    """The shots and what they need as one file. Nothing outside cloud/pack goes along."""
    src, size = folder.resolve(), 0
    with zipfile.ZipFile(to, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("job.json", json.dumps(job))
        z.writestr("pack/.keep", "")
        for f in sorted(src.rglob("*")) if src.is_dir() else []:
            name = f.relative_to(src).as_posix()
            if f.is_symlink() or not f.is_file() or src not in f.resolve().parents or PRIVATE.search(name):
                continue
            size += f.stat().st_size
            if size > 300 * 1024 * 1024:
                raise RuntimeError("the pack is too large")
            z.write(f, "pack/" + name)
        if job["engine"] == "blender":
            for f in sorted(KIT.rglob("*.py")):
                z.write(f, "kit/" + f.relative_to(KIT).as_posix())
    if to.stat().st_size > MOST:
        raise RuntimeError("the pack is larger than 95 MB")


# -- Kaggle ---------------------------------------------------------------------
async def kaggle_user() -> str:
    code, out = await call([exe("kaggle") or "kaggle", "config", "view"], 60)
    m = re.search(r"(?m)^-?\s*username:\s*(\S+)", out)
    if code or not m or m[1] == "None":
        raise RuntimeError("Kaggle does not accept the token")
    return m[1]


FULL = "all of Kaggle's free graphics cards are taken just now"


async def on_kaggle(job: dict, folder: Path, out: Path, got) -> dict:
    """A private data set with the pack, a private script that renders it."""
    k, user = exe("kaggle") or "kaggle", await kaggle_user()
    tag = time.strftime("%m%d%H%M%S")
    with tempfile.TemporaryDirectory(prefix="jan-kaggle-", ignore_cleanup_errors=True) as d:
        data, code_ = Path(d) / "data", Path(d) / "code"
        data.mkdir()
        code_.mkdir()
        await asyncio.to_thread(pack, folder, job, data / "pack.bin")
        ds, kn = f"{user}/jan-pack-{tag}", f"{user}/jan-render-{tag}"
        (data / "dataset-metadata.json").write_text(json.dumps({"title": f"jan-pack-{tag}", "id": ds, "licenses": [{"name": "other"}]}), "utf-8")
        try:
            c, said = await call([k, "datasets", "create", "-p", str(data), "-q"], 900)
            if c or re.search(r"(?i)\berror\b", said):
                raise RuntimeError("Kaggle did not take the pack: " + last(said))
            for _ in range(60):
                c, said = await call([k, "datasets", "status", ds], 60)
                if "ready" in said.lower():
                    break
                await asyncio.sleep(5)
            shutil.copyfile(WORKER, code_ / "worker.py")
            (code_ / "kernel-metadata.json").write_text(json.dumps({"id": kn, "title": f"jan-render-{tag}", "code_file": "worker.py", "language": "python", "kernel_type": "script", "is_private": "true", "enable_gpu": "true", "enable_internet": "true",
                                                                    "dataset_sources": [ds], "competition_sources": [], "kernel_sources": [], "model_sources": []}), "utf-8")
            c, said = await call([k, "kernels", "push", "-p", str(code_), "-t", str(int(job["minutes"] * 60 + 600)), "--accelerator", "NvidiaTeslaT4"], 180)
            if c or re.search(r"(?i)\berror\b|not valid|verif", said):
                raise RuntimeError("Kaggle did not start it: " + last(said))
            line = time.time() + job.get("queue", 12 * 60)      # its free graphics cards are often all taken: a film does not wait long in that line
            end = line + job["minutes"] * 60 + 1200
            while time.time() < end:
                await asyncio.sleep(20)
                c, said = await call([k, "kernels", "status", kn], 60)
                s = said.lower()
                if "queued" in s and time.time() > line:
                    raise RuntimeError(FULL)
                if c == 0 and any(w in s for w in ("complete", "error", "cancel")):
                    break
            else:
                raise RuntimeError("Kaggle took too long")
            await call([k, "kernels", "output", kn, "-p", str(Path(d) / "back"), "-o", "-q"], 900)
            rep = next(iter((Path(d) / "back").rglob("report.json")), None)
            if rep is None:
                raise RuntimeError("nothing came back from Kaggle: " + last(said))
            for f in rep.parent.glob("*.mp4"):
                shutil.copyfile(f, out / f.name)
                got(f.stem)
            return json.loads(rep.read_text("utf-8"))
        finally:
            # Only what this job made itself, by its own name. (Deleting a script that still runs ends it as well.)
            for what, name in (("kernels", kn), ("datasets", ds)):
                with contextlib.suppress(Exception):
                    await asyncio.shield(call([k, what, "delete", name, "-y"], 60))


# -- Colab ------------------------------------------------------------------------
async def colab_signed_in() -> bool:
    """Looked up in Windows' own store of passwords (only whether it is there). Asking the tool would open a browser."""
    if os.name != "nt":
        return True
    code, out = await call(["cmdkey", "/list"], 20)
    return code == 0 and "google-colab-cli" in out


async def on_colab(job: dict, folder: Path, out: Path, got) -> dict:
    if not await colab_signed_in():
        raise RuntimeError("not signed in yet: press Sign in first")
    c_, s = exe("colab") or "colab", "jan-" + time.strftime("%H%M%S")
    with tempfile.TemporaryDirectory(prefix="jan-colab-", ignore_cleanup_errors=True) as d:
        await asyncio.to_thread(pack, folder, job, Path(d) / "pack.bin")
        try:
            c, said = await call([c_, "new", "-s", s, "--gpu", "T4"], 240)
            if c:
                raise RuntimeError("Colab gave no computer: " + last(said))
            for f, to in ((Path(d) / "pack.bin", "/content/pack.bin"), (WORKER, "/content/worker.py")):
                c, said = await call([c_, "upload", "-s", s, str(f), to], 900)
                if c:
                    raise RuntimeError("Colab did not take the pack: " + last(said))
            await call([c_, "exec", "-s", s], 90, feed="import subprocess, sys\nsubprocess.Popen([sys.executable, '/content/worker.py'], stdout=open('/content/log.txt', 'w'), stderr=subprocess.STDOUT)\nprint('started')\n")
            end, rep, have, silent = time.time() + job["minutes"] * 60 + 900, {}, set(), 0
            while time.time() < end:
                await asyncio.sleep(20)
                c, said = await call([c_, "exec", "-s", s], 90, feed="p='/content/out/report.json'\nimport os\nprint('REPORT', open(p).read() if os.path.exists(p) else '{}')\n")
                m = re.search(r"REPORT (\{.*\})", said)
                silent = 0 if m else silent + 1
                if silent >= 6:
                    raise RuntimeError("Colab does not answer any more: " + last(said))
                rep = json.loads(m[1]) if m else rep
                for name in set(rep.get("done") or []) - have:
                    c, said = await call([c_, "download", "-s", s, f"/content/out/{name}.mp4", str(out / f"{name}.mp4")], 600)
                    if c == 0 and (out / f"{name}.mp4").is_file():
                        have.add(name)
                        got(name)
                if rep.get("state") in ("done", "failed") and not set(rep.get("done") or []) - have:
                    return rep
            raise RuntimeError("Colab took too long")
        finally:
            with contextlib.suppress(Exception):
                await asyncio.shield(call([c_, "stop", "-s", s], 90))


RUN = {"kaggle": on_kaggle, "colab": on_colab}


class Cloud:
    """Which helpers there are, what they proved they can do, and the shots of one film."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.path = Path(str(cfg.get("paths.logs"))).parent / "state" / "cloud.json"
        self.d = load(self.path, {}) or {}
        self.busy: dict[str, str] = {}
        self._tasks: set[asyncio.Task] = set()

    def keep(self) -> None:
        save(self.path, self.d)

    def ready(self, name: str) -> bool:
        t = self.d.get(name) or {}
        return bool(t.get("on") and any(t.get(e) for e in ("eevee", "cycles", "web")))

    def helpers(self) -> list[str]:
        return [n for n in NAMES if self.ready(n) and time.time() > (self.d[n].get("rest") or 0)]

    def view(self) -> list[dict]:
        out = []
        for n, title in NAMES.items():
            t = self.d.get(n) or {}
            can = [w for e, w in (("eevee", "EEVEE"), ("cycles", "Cycles"), ("web", "web films")) if t.get(e)]
            out.append({"id": n, "name": title, "installed": bool(exe(n)), "on": bool(t.get("on")), "busy": self.busy.get(n, ""), "can": can, "why": t.get("why", ""), "rest": max(0, (t.get("rest") or 0) - time.time())})
        return out

    def brief(self) -> str:
        """For the maker. '' when nobody can help."""
        who = self.helpers()
        if not who:
            return ""
        can = {e for n in who for e in ("eevee", "cycles", "web") if self.d[n].get(e)}
        words = [w for e, w in (("eevee", "Blender with EEVEE"), ("cycles", "Blender with Cycles"), ("web", "HyperFrames (no graphics card there, so only light shots)")) if e in can]
        return ASK.format(who=" and ".join(NAMES[n] for n in who), can="They can do: " + ", ".join(words) + ". Nothing else; if your film needs something else, render all of it here.", mine="a quarter")

    # -- first meeting ----------------------------------------------------------
    async def test(self, name: str) -> dict:
        """Render a few pictures there and remember what works. A helper is used only for what it has shown."""
        if self.busy.get(name):
            raise ValueError("a test is running already")
        self.busy[name] = "being tested, this takes about ten minutes" + (", or hours when its free graphics cards are all taken" if name == "kaggle" else "")
        try:
            with tempfile.TemporaryDirectory(prefix="jan-test-", ignore_cleanup_errors=True) as d:
                rep = await RUN[name]({"engine": "test", "minutes": 15, "shots": [], "queue": 4 * 3600}, Path(d) / "none", Path(d), lambda _n: None)
            t = rep.get("test") or {}
            self.d[name] = {"on": True, **t, "at": time.time(), "why": "" if any(t.get(e) for e in ("eevee", "cycles", "web")) else str(rep.get("why") or t.get("eevee_why") or "it cannot render")[:300]}
        except Exception as e:                            # noqa: BLE001 - said in the window
            self.d[name] = {**(self.d.get(name) or {}), "on": True, "why": str(e)[:300]}
        finally:
            self.busy.pop(name, None)
            self.keep()
        return self.d[name]

    def test_soon(self, name: str) -> None:
        t = asyncio.create_task(self.test(name), name=f"cloud-test-{name}")
        self._tasks.add(t)
        t.add_done_callback(self._tasks.discard)

    def off(self, name: str) -> None:
        self.d.pop(name, None)
        self.keep()

    async def stop(self) -> None:
        for t in list(self._tasks):
            t.cancel()
        await asyncio.gather(*self._tasks, return_exceptions=True)

    # -- one film ----------------------------------------------------------------
    @staticmethod
    def check(ask, home: Path) -> dict:
        """The maker's wish list, or ValueError in words it understands."""
        if not isinstance(ask, dict) or ask.get("engine") not in ("blender", "web") or not isinstance(ask.get("shots"), list) or not 1 <= len(ask["shots"]) <= 60:
            raise ValueError("ask.json needs engine (blender or web) and 1 to 60 shots")
        shots = []
        for s in ask["shots"]:
            if not isinstance(s, dict) or not re.fullmatch(r"[\w-]{1,40}", str(s.get("id"))) or not isinstance(s.get("run"), list) or not s["run"] or s["run"][0] not in ("python", "python3", "npx", "node"):
                raise ValueError("every shot needs an id (letters and digits) and run, a list that begins with python, npx or node")
            if not re.fullmatch(r"[\w][\w./-]{0,120}\.mp4", str(s.get("file"))) or ".." in s["file"]:
                raise ValueError("every shot needs file, the mp4 it writes inside the pack")
            shots.append({"id": s["id"], "run": [str(x) for x in s["run"]], "file": s["file"]})
        if len({s["id"] for s in shots}) != len(shots):
            raise ValueError("two shots have the same id")
        if not (home / "cloud" / "pack").is_dir():
            raise ValueError("cloud/pack is missing")
        return {"engine": ask["engine"], "minutes": max(5, min(90, max(float(ask.get("minutes") or 40), 10 + 6 * len(shots)))), "shots": shots}

    async def serve(self, home: Path) -> None:
        """Beside the maker, for as long as it works on this film: answer each ask.json once."""
        box = home / "cloud"
        while True:
            await asyncio.sleep(3)
            f = box / "ask.json"
            if not f.is_file():
                continue
            try:
                raw = f.read_text("utf-8")
                f.replace(box / "asked.json")
                (box / "answer.json").unlink(missing_ok=True)
                (box / "stop.txt").unlink(missing_ok=True)
                job = self.check(json.loads(raw), home)
            except (ValueError, OSError) as e:
                save(box / "answer.json", {"done": [], "bad": {}, "why": str(e)[:300]})
                continue
            work = asyncio.create_task(self._share(job, box))
            try:
                while not work.done() and not (box / "stop.txt").is_file():
                    await asyncio.sleep(2)
            finally:
                if not work.done():
                    work.cancel()
                await asyncio.gather(work, return_exceptions=True)

    async def _share(self, job: dict, box: Path) -> None:
        need = ("web",) if job["engine"] == "web" else ("eevee", "cycles")
        who, out, done, bad = [n for n in self.helpers() if any(self.d[n].get(e) for e in need)], box / "done", [], {}
        out.mkdir(exist_ok=True)

        async def one(name: str, shots: list[dict]) -> None:
            self.busy[name] = f"rendering {len(shots)} shots"
            try:
                rep = await RUN[name]({**job, "shots": shots}, box / "pack", out, done.append)
                bad.update(rep.get("bad") or {})
                if rep.get("state") == "failed":
                    bad.update({s["id"]: rep.get("why", "") for s in shots if s["id"] not in done})
            except Exception as e:                       # noqa: BLE001 - the PC renders those itself
                why = str(e)[:300]
                bad.update({s["id"]: why for s in shots if s["id"] not in done})
                if re.search(r"(?i)quota|limit|unavailable|no computer|did not start", why):      # its free hours are used up: leave it alone for a while
                    self.d[name].update(rest=time.time() + 6 * 3600, why=why)
                    self.keep()
            finally:
                self.busy.pop(name, None)
        shares = [(n, job["shots"][i::len(who)]) for i, n in enumerate(who)] if who else []
        await asyncio.gather(*(one(n, s) for n, s in shares if s))
        left, free = [s for s in job["shots"] if bad.get(s["id"]) == FULL], [n for n in who if any(s["id"] in done for m, x in shares if m == n for s in x)]
        if left and free:                                # the other one has shown today that it works: it takes these too
            for s in left:
                bad.pop(s["id"])
            await one(free[0], left)
        if not who:
            bad = {s["id"]: "no free computer can help just now" for s in job["shots"]}
        save(box / "answer.json", {"done": sorted(set(done)), "bad": bad})
