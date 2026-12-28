"""Watching the PC and the network. Ideas from btop, procs, sniffnet, Angry IP
Scanner, TrafficMonitor, ActivityWatch, Process Lasso-like tools and
Sysinternals. Reading is free; stopping or pausing things asks first."""
import json
import os
import re
import socket
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta
from pathlib import Path

import psutil

from . import trackers as T
from .core import TRIAL, Bad, cap, group, items, num
from .files import P, free, size
from .fixtures import made, room
from .windows import exe, ps, q, rows

group("watching the PC")
HAS = lambda g: len(str(g)) > 3
W = {"_tier": "write"}
E = {"_tier": "exec"}
on = lambda: getattr(TRIAL, "on", False)
CORE = {"system", "registry", "smss.exe", "csrss.exe", "wininit.exe", "services.exe", "lsass.exe", "winlogon.exe", "svchost.exe", "dwm.exe", "explorer.exe", "fontdrvhost.exe", "memory compression", "system idle process", "msmpeng.exe", "sihost.exe", "ntoskrnl.exe", "audiodg.exe", "spoolsv.exe", "ctfmon.exe", "secure system"}


def procs(name):
    n = str(name).lower().removesuffix(".exe").strip()
    if not n:
        raise Bad("say which program")
    if n.isdigit():
        try:
            return [psutil.Process(int(n))]
        except psutil.Error:
            raise Bad(f"no process has the number {n}") from None
    r = [p for p in psutil.process_iter(["name"]) if n in (p.info["name"] or "").lower()]
    if not r:
        raise Bad(f"{name} is not running")
    return r


def mine(r):
    """Leave Windows itself, and Jan, alone."""
    if any((p.name() or "").lower() in CORE for p in r):
        raise Bad("that belongs to Windows; stopping or pausing it could crash the PC")
    if any(p.pid == os.getpid() for p in r):
        raise Bad("that is me")
    return r


@cap("Memory used by each program with all its helper processes added up (a browser is many processes), biggest first.", "MB")
def memory_by_program(count: int = 15):
    g = defaultdict(lambda: [0, 0])
    for p in psutil.process_iter(["name", "memory_info"]):
        m = p.info["memory_info"]
        if m:
            k = g[p.info["name"] or "?"]
            k[0] += getattr(m, "private", m.rss)
            k[1] += 1
    v = psutil.virtual_memory()
    KNOWN = {"Code.exe": "VS Code", "msedge.exe": "Microsoft Edge", "chrome.exe": "Google Chrome", "msedgewebview2.exe": "web windows inside other apps", "assistant.exe": "Jan", "node.exe": "Node.js", "explorer.exe": "File Explorer and taskbar"}
    WIN = {"svchost.exe": "Windows services", "MsMpEng.exe": "Windows antivirus", "MemCompression": "Windows' own squeezed memory", "dwm.exe": "Windows drawing the screen", "Registry": "Windows registry", "System": "Windows"}
    top = sorted(g.items(), key=lambda x: -x[1][0])
    row = lambda n, b, c: f"{b / 1048576:7.0f} MB  {KNOWN.get(n) or WIN.get(n) or n}" + (f" ({n})" if n in KNOWN or n in WIN else "") + (f", {c} processes" if c > 1 else "")
    apps = [row(n, *x) for n, x in top if n not in WIN][:max(5, count)]
    win = [row(n, *x) for n, x in top if n in WIN and x[0] > 50e6]
    return f"{v.percent:.0f}% of {size(v.total)} in use\nprograms you can close\n" + "\n".join(apps) + ("\nWindows itself (leave alone)\n" + "\n".join(win) if win else "")


@cap("Watch one program for some seconds: processor, memory, disk and whether its memory keeps growing (a leak).", "memory", program="python", seconds=2)
def program_watch(program: str, seconds: int = 15):
    r, s = procs(program), []
    n = max(2, min(seconds, 60))
    for p in r:
        try:
            p.cpu_percent()
        except psutil.Error:
            pass
    io = lambda: sum(x.read_bytes + x.write_bytes for p in r if (x := safe(p.io_counters)))
    a = io()
    for _ in range(n):
        time.sleep(1)
        s.append((sum(safe(p.cpu_percent) or 0 for p in r) / psutil.cpu_count(), sum(m.rss for p in r if (m := safe(p.memory_info)))))
    d = s[-1][1] - s[0][1]
    return f"{r[0].name()}, {len(r)} processes over {n} s\nprocessor {sum(x[0] for x in s) / n:.1f}% (most {max(x[0] for x in s):.1f}%)\nmemory {size(s[-1][1])}, " + (f"growing {size(d / n * 60)} a minute" if d > 2e6 else "steady") + f"\ndisk {size((io() - a) / n)} a second"


def safe(f):
    try:
        return f()
    except (psutil.Error, OSError):
        return None


@cap("Freeze a program without closing it (it keeps its memory but stops using the processor), or wake it with resume=true.", None, program="", **E)
def program_pause(program: str, resume: bool = False):
    r = mine(procs(program))
    n = sum(1 for p in r if safe(p.resume if resume else p.suspend) is None)
    return f"{'woke' if resume else 'froze'} {n} processes of {r[0].name()}" + ("" if resume else "; say resume to wake it")


@cap("Make a background program take less power and processor (Windows efficiency mode), or give it back full speed with off=true.", None, program="", **E)
def program_eco(program: str, off: bool = False):
    import ctypes
    r = mine(procs(program))

    class S(ctypes.Structure):
        _fields_ = [("v", ctypes.c_ulong), ("c", ctypes.c_ulong), ("s", ctypes.c_ulong)]
    n = 0
    k = ctypes.windll.kernel32
    k.OpenProcess.restype = ctypes.c_void_p
    for p in r:
        h = k.OpenProcess(0x0200, False, p.pid)
        if h:
            s = S(1, 1, 0 if off else 1)
            n += bool(k.SetProcessInformation(ctypes.c_void_p(h), 4, ctypes.byref(s), ctypes.sizeof(s)))
            k.CloseHandle(ctypes.c_void_p(h))
        safe(lambda: p.nice(psutil.NORMAL_PRIORITY_CLASS if off else psutil.IDLE_PRIORITY_CLASS))
    return f"{r[0].name()}: {n} processes {'at full speed' if off else 'in efficiency mode'}"


@cap("Stop whatever program is holding a network port, for 'address already in use'. Names it first; do_it=true stops it.", "port", port=1, **E)
def port_free(port: int, do_it: bool = False):
    s = {c.pid for c in psutil.net_connections("inet") if c.laddr and c.laddr.port == port and c.status == "LISTEN" and c.pid}
    if not s:
        return f"port {port} is free"
    r = [p for x in s if (p := safe(lambda: psutil.Process(x)))]
    d = "; ".join(f"{p.name()} ({' '.join((safe(p.cmdline) or [])[:4])[:90]})" for p in r)
    if not do_it:
        return f"port {port} is held by {d}"
    mine(r)
    for p in r:
        safe(p.terminate)
    psutil.wait_procs(r, 4)
    for p in r:
        if p.is_running():
            safe(p.kill)
    return f"stopped {d}; port {port} is free now"


@cap("Every program talking to the internet now, with where: company and country of each server.", None)
def internet_talkers():
    from .webcheck import fetch
    g = defaultdict(Counter)
    for c in psutil.net_connections("inet"):
        if c.raddr and c.status == "ESTABLISHED" and not re.match(r"127\.|10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.|::1|fe80|f[cd]|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.", c.raddr.ip):
            p = safe(lambda: psutil.Process(c.pid).name()) if c.pid else "?"
            g[p or "?"][c.raddr.ip] += 1
    ips = [i for v in g.values() for i in v][:100]
    w = {}
    try:
        import httpx
        for x in httpx.post("http://ip-api.com/batch?fields=query,org,countryCode", json=ips, timeout=12).json():
            w[x["query"]] = f"{x.get('org') or '?'} {x.get('countryCode') or ''}".strip()
    except Exception:
        pass
    del fetch
    return "\n".join(f"{n}: " + ", ".join(f"{k} ({v})" for k, v in Counter(w.get(i, i) for i in c.elements()).most_common(8)) for n, c in sorted(g.items(), key=lambda x: -sum(x[1].values()))) or "nothing is connected"


@cap("How much each program reads, writes and uses the processor over a few seconds: what is making the PC busy right now.", HAS, seconds=2)
def busy_now(seconds: int = 4):
    a = {}
    for p in psutil.process_iter(["name"]):
        i = safe(p.io_counters)
        safe(p.cpu_percent)
        a[p] = (i.read_bytes + i.write_bytes) if i else 0
    t = max(1, min(seconds, 20))
    time.sleep(t)
    r = []
    for p, b in a.items():
        c, i = safe(p.cpu_percent), safe(p.io_counters)
        if c is not None:
            r.append(((c or 0) / psutil.cpu_count(), ((i.read_bytes + i.write_bytes) - b) / t if i else 0, p.info["name"]))
    r = [x for x in r if x[2] != "System Idle Process"]
    return "processor\n" + "\n".join(f"  {c:5.1f}%  {n}" for c, _d, n in sorted(r, reverse=True)[:7]) + "\ndisk and network\n" + "\n".join(f"  {size(d)}/s  {n}" for _c, d, n in sorted(r, key=lambda x: -x[1])[:6] if d > 1000)


# --- the home network -----------------------------------------------------------------------------------

def lan():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        raise Bad("this PC is not on a network") from None
    finally:
        s.close()


@cap("Who is on your wifi: every device on the home network with address, name, maker's number, and what it seems to be (router, printer, phone, TV, camera). Remembers them, and points out ones not seen before.", None, **W)
def network_devices():
    from concurrent.futures import ThreadPoolExecutor, wait
    me = lan()
    b = me.rsplit(".", 1)[0]
    PT = {80: "web page", 443: "web page", 9100: "printer", 631: "printer", 554: "camera", 8009: "Chromecast or TV", 8008: "Chromecast or TV", 62078: "iPhone or iPad", 445: "Windows PC or storage", 22: "Linux box or phone server", 5555: "Android with adb", 53: "router", 3389: "PC with remote desktop", 32400: "Plex", 8123: "Home Assistant", 1883: "smart home hub"}

    # Speaking to every address makes Windows find out who answers (ARP); only those are looked at closely.
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    for turn in range(2):
        for i in range(1, 255):
            try:
                u.sendto(b"", (f"{b}.{i}", 9))
            except OSError:
                pass
        time.sleep(1.2)
    u.close()
    arp = dict(re.findall(r"(\d+\.\d+\.\d+\.\d+)\s+([0-9a-f]{2}(?:-[0-9a-f]{2}){5})", exe("arp", "-a")))
    live = sorted({me} | {a for a, m in arp.items() if a.startswith(b + ".") and not a.endswith(".255") and m not in ("ff-ff-ff-ff-ff-ff", "00-00-00-00-00-00")})

    def go(x):
        s = socket.socket()
        s.settimeout(.8)
        try:
            return x if s.connect_ex(x) == 0 else None
        except OSError:
            return None
        finally:
            s.close()

    def name(a):
        try:
            return a, socket.gethostbyaddr(a)[0]
        except OSError:
            return a, ""
    up, nm = {a: [] for a in live}, dict.fromkeys(live, "")
    ex = ThreadPoolExecutor(100)
    ns = [ex.submit(name, a) for a in live]             # some routers take many seconds to say "no name"
    for x in ex.map(go, [(a, p) for a in live for p in PT]):
        if x:
            up[x[0]].append(x[1])
    for f in wait(ns, timeout=3).done:
        nm.update([f.result()])
    ex.shutdown(wait=False, cancel_futures=True)
    old = {r["name"] for r in T.rows("network-devices")}
    o = []
    for a in sorted(live, key=lambda x: int(x.rsplit(".", 1)[1])):
        m = arp.get(a, "")
        new = m and m not in old
        if new:
            T.put("network-devices", name=m, ip=a, host=nm[a])
        k = "this PC" if a == me else ", ".join(dict.fromkeys(PT[p] for p in up[a] if PT[p] != "web page")) or ("phone hiding its address" if m[1:2] in "26ae" and m else "")
        o.append(f"{a:15} {nm[a][:28]:28} {m}  {k}" + ("  NEW" if new and old else ""))
    return f"{len(live)} devices\n" + "\n".join(o)


@cap("Which doors (ports) are open on one device of your own network, and what each is for.", "ports", device="127.0.0.1")
def device_ports(device: str):
    from concurrent.futures import ThreadPoolExecutor
    from ipaddress import ip_address
    try:
        a = socket.gethostbyname(device)
    except OSError:
        raise Bad(f"{device} was not found") from None
    if not ip_address(a).is_private:
        raise Bad("only devices on your own network")
    PS = [21, 22, 23, 25, 53, 80, 110, 135, 139, 143, 443, 445, 515, 548, 554, 631, 1433, 1883, 1900, 2222, 3000, 3306, 3389, 4200, 5000, 5173, 5432, 5555, 5900, 6379, 7000, 8000, 8008, 8009, 8022, 8080, 8081, 8123, 8443, 8787, 8888, 9000, 9090, 9100, 11434, 20128, 27017, 32400, 62078]

    def go(p):
        s = socket.socket()
        s.settimeout(.8)
        try:
            if s.connect_ex((a, p)):
                return None
            try:
                n = socket.getservbyport(p)
            except OSError:
                n = {5173: "Vite", 8022: "Termux ssh", 11434: "Ollama", 5555: "adb", 8787: "Jan", 27017: "MongoDB", 6379: "Redis", 5432: "PostgreSQL", 20128: "9Router"}.get(p, "")
            return f"{p}  {n}"
        except OSError:
            return None
        finally:
            s.close()
    with ThreadPoolExecutor(50) as ex:
        r = [x for x in ex.map(go, PS) if x]
    return f"{len(r)} open ports on {a}\n" + "\n".join(r) if r else f"no usual ports are open on {a}"


@cap("Is the slowness at home or with the internet company? Pings your router, a nearby server and a far one over some seconds.", HAS, seconds=3)
def internet_quality(seconds: int = 10):
    import statistics
    from concurrent.futures import ThreadPoolExecutor
    gw = re.search(r"0\.0\.0\.0\s+0\.0\.0\.0\s+(\d+\.\d+\.\d+\.\d+)", exe("route", "print", "-4", "0.0.0.0"))
    n = max(3, min(seconds, 30))

    def go(x):
        t = [float(v) for v in re.findall(r"[=<](\d+)\s*ms", exe("ping", "-n", str(n), "-w", "1000", x[1], timeout=n * 2 + 8))][:n]
        return x[0], t
    with ThreadPoolExecutor(3) as ex:
        r = dict(ex.map(go, [("your router", gw[1] if gw else "192.168.1.1"), ("Cloudflare", "1.1.1.1"), ("Google", "8.8.8.8")]))
    o = [f"{k}: " + (f"{statistics.median(t):.0f} ms, varies by {statistics.pstdev(t):.0f}, lost {100 * max(0, n - len(t)) // n}%" if t else "no answer") for k, t in r.items()]
    a, b = r["your router"], r["Cloudflare"] + r["Google"]
    v = "no internet at all; the router answers, so the fault is outside" if a and not b else "neither the router nor the internet answers: check the Wi-Fi" if not a and not b else "the trouble is at home: Wi-Fi or router" if a and (statistics.median(a) > 25 or len(a) < n * .9) else "home is fine, but the internet line is slow or losing data" if statistics.median(b) > 120 or len(b) < 2 * n * .92 else "all good"
    return "\n".join(o) + f"\n{v}"


@cap("Watch the internet for a while and note every drop with its time, as proof for the internet company.", HAS, minutes=0.05)
def internet_drops(minutes: float = 5):
    end, d, o, n = time.time() + max(3, min(minutes * 60, 1700)), None, [], 0
    while time.time() < end:
        ok = False
        for h in ("1.1.1.1", "8.8.8.8"):
            try:
                socket.create_connection((h, 443), 1.5).close()
                ok = True
                break
            except OSError:
                pass
        n += 1
        if not ok and d is None:
            d = datetime.now()
        if ok and d:
            o.append(f"{d:%H:%M:%S} down for {(datetime.now() - d).seconds} s")
            d = None
        time.sleep(1)
    if d:
        o.append(f"{d:%H:%M:%S} down and still down")
    return f"{len(o)} drops in {n} checks\n" + "\n".join(o) if o else f"no drops in {n} checks"


# --- remembering how the PC does --------------------------------------------------------------------------

@cap("Note how the PC is now (free disk, memory, battery wear, programs, start-up items) so pc_trend can show what is getting worse.", "noted", **W)
def pc_note():
    d = psutil.disk_usage(os.environ.get("SystemDrive", "C:") + "\\")
    from .winclean import programs
    T.put("pc-notes", name=f"{datetime.now():%Y-%m-%d %H:%M}", free=d.free, mem=psutil.virtual_memory().percent, procs=len(psutil.pids()), programs=len(programs()), up=int(time.time() - psutil.boot_time()))
    return f"noted: {size(d.free)} free, memory {psutil.virtual_memory().percent:.0f}%"


@cap("How this PC has changed over your notes: free disk space, memory, number of programs, and when the disk will be full at this rate.", "free", _=lambda: (pc_note(), pc_note()))
def pc_trend(_=None):
    r = T.rows("pc-notes")
    if len(r) < 2:
        raise Bad("there are not enough notes yet; use pc_note now and again (a routine can do it)")
    a, b = r[0], r[-1]
    f = lambda x: datetime.strptime(x["name"], "%Y-%m-%d %H:%M")
    d = max((f(b) - f(a)).total_seconds() / 86400, .01)
    s = (a["free"] - b["free"]) / d
    return f"{a['name']} to {b['name']}\nfree space {size(a['free'])} to {size(b['free'])}" + (f"; full in about {b['free'] / s:.0f} days at this rate" if s > 5e7 and d > 2 else "") + f"\nmemory {a['mem']:.0f}% to {b['mem']:.0f}%\nprograms {a['programs']} to {b['programs']}\nprocesses {a['procs']} to {b['procs']}"


@cap("How fast this PC is: processor, memory and disk in a few seconds, compared with your own earlier results.", "processor", seconds=1, **W)
def pc_speed_score(seconds: int = 3):
    import hashlib
    s = max(1, min(seconds, 10)) / 3
    b = os.urandom(1 << 20)
    t, n = time.perf_counter() + s, 0
    while time.perf_counter() < t:
        hashlib.sha256(b).digest()
        n += 1
    c = n / s
    t, n = time.perf_counter() + s, 0
    x = bytearray(16 << 20)
    while time.perf_counter() < t:
        bytes(x)
        n += 16
    m = n / s / 1024
    p, n = room() / "speed.bin", 0
    t0 = time.perf_counter()
    with open(p, "wb", 0) as f:
        while time.perf_counter() - t0 < s:
            f.write(b)
            n += 1
        os.fsync(f.fileno())
    d = n / (time.perf_counter() - t0)
    p.unlink()
    r = T.rows("speed-scores")
    T.put("speed-scores", name=f"{datetime.now():%Y-%m-%d %H:%M}", cpu=c, mem=m, disk=d)
    k = lambda v, key: f" ({100 * v / (sum(x[key] for x in r) / len(r)):.0f}% of your usual)" if r else ""
    return f"processor {c:.0f} MB/s of hashing, one core{k(c, 'cpu')}\nmemory {m:.1f} GB/s{k(m, 'mem')}\ndisk writes {d:.0f} MB/s{k(d, 'disk')}" + ("\nplugged out: laptops run slower on battery" if (z := psutil.sensors_battery()) and not z.power_plugged else "")


@cap("What woke, slept, locked or restarted this PC lately, so you can see if someone used it while you were away.", HAS)
def pc_comings_and_goings(days: int = 2):
    r = rows(f"Get-WinEvent -FilterHashtable @{{LogName='System';StartTime=(Get-Date).AddDays(-{max(1, min(days, 30))});Id=1,42,107,506,507,6005,6006,6008,1074,41}} -MaxEvents 80 -EA SilentlyContinue | ?{{$_.ProviderName -match 'Power|EventLog|User32|Kernel'}} | select @{{n='t';e={{$_.TimeCreated.ToString('dd MMM HH:mm')}}}},Id,@{{n='m';e={{($_.Message -split \"`n\")[0]}}}}")
    k = {1: "woke up", 42: "went to sleep", 107: "woke from sleep", 506: "screen off or resting", 507: "back in use", 6005: "started", 6006: "shut down", 6008: "was switched off suddenly", 1074: "restart or shutdown asked for", 41: "lost power or crashed"}
    return "\n".join(f"{x['t']}  {k.get(x['Id'], x['m'][:60])}" for x in r) or "nothing on record"


@cap("Files a running program has open, and the folder it works in.", "works in", program=lambda: str(os.getpid()))
def program_open_files(program: str):
    ps_ = procs(program)[:12]
    # Asked in a process of its own: on Windows this question can freeze whoever asks it.
    me = Path(sys.executable)
    cmd = [str(me.with_name("assistant-cli.exe"))] if getattr(sys, "frozen", False) else [str(me), "-m", "assistant"]
    try:
        r = subprocess.run([*cmd, "open-files", *(str(p.pid) for p in ps_)], capture_output=True, text=True, encoding="utf-8", timeout=40,
                           creationflags=0x08000000, cwd=None if getattr(sys, "frozen", False) else str(Path(__file__).parents[2]))
        f = json.loads(r.stdout.strip().splitlines()[-1])
    except (subprocess.TimeoutExpired, ValueError, IndexError, OSError):
        raise Bad("Windows did not answer about that program's files; try again, or close some programs first") from None
    o = []
    for p in ps_:
        o += [f"{safe(p.name)} ({p.pid}) works in {safe(p.cwd) or '?'}"] + [f"   {x}" for x in f.get(str(p.pid), [])[:25]]
    return "\n".join(o)


@cap("The whole story of a running program: who started it, when, from which file, whether it is signed, what it talks to and what it started. For finding out if something strange is safe.", "started", program=lambda: str(os.getpid()))
def program_story(program: str):
    p = procs(program)[0]
    e = safe(p.exe) or ""
    par = safe(p.parent)
    c = safe(lambda: p.net_connections("inet")) or []
    o = [f"{p.name()} ({p.pid}), started {datetime.fromtimestamp(p.create_time()):%d %b %H:%M} by {par.name() if par else 'something that has closed'}", f"file {e or '(Windows will not say)'}", "command " + " ".join(safe(p.cmdline) or [])[:200]]
    if e:
        s = ps(f"$s=Get-AuthenticodeSignature -LiteralPath {q(e)};\"$($s.Status)|$($s.SignerCertificate.Subject)\"")
        a, _x, b = s.partition("|")
        o.append("signed by " + (re.search(r"O=\"?([^,\"]+)", b) or ["", b])[1] if a == "Valid" else "NOT signed" if a == "NotSigned" else f"signature problem: {a}")
        if re.search(r"(?i)\\(temp|appdata\\local\\temp|public|programdata)\\[^\\]*\.exe$|\\recycle", e):
            o.append("CAREFUL: it runs from a place where bad programs often hide")
    r = {f"{x.raddr.ip}:{x.raddr.port}" for x in c if x.raddr}
    o.append("talks to " + (", ".join(sorted(r)[:10]) or "nobody") + (f"; listens on {', '.join(str(x.laddr.port) for x in c if x.status == 'LISTEN')}" if any(x.status == "LISTEN" for x in c) else ""))
    k = safe(p.children) or []
    return "\n".join(o + (["started " + ", ".join(x.name() for x in k[:10])] if k else []))


@cap("Wait until a program closes, a download finishes or the processor goes quiet, then say so (up to 25 minutes). what is program, file or quiet.", "done", what="file", name=made("t.csv"), minutes=0.2)
def wait_until_done(what: str, name: str = "", minutes: float = 10):
    end, last, same = time.time() + min(minutes, 25) * 60, None, 0
    while time.time() < end:
        if what == "program":
            if not any(name.lower() in (p.info["name"] or "").lower() for p in psutil.process_iter(["name"])):
                return f"done: {name} has closed"
        elif what == "file":
            f = Path(name).expanduser()
            k = f.stat().st_size if f.exists() else None
            part = any(f.with_name(f.name + s).exists() for s in (".crdownload", ".part", ".tmp"))
            same = same + 1 if k is not None and k == last and not part else 0
            last = k
            if same >= 3:
                return f"done: {f.name} is complete, {size(k)}"
        elif what == "quiet":
            same = same + 1 if psutil.cpu_percent(1) < 15 else 0
            if same >= 5:
                return "done: the PC is quiet"
        else:
            raise Bad("what is program, file or quiet")
        time.sleep(1)
    return f"still not done after {minutes:g} minutes"
