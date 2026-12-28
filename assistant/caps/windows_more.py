"""More about this PC, and fixes for things that go wrong with it."""
import itertools
import os
import re
import time
from pathlib import Path

from .core import TRIAL, Bad, cap, group, items, num
from .files import P, size
from .fixtures import made, room
from .windows import exe, ps, q, reg, rows

group("Windows")
HAS = lambda g: len(str(g)) > 3
E = {"_tier": "exec"}
W = {"_tier": "write"}


@cap("What is wrong with this PC right now: disk space, memory, failed drivers, restart due, protection. One check.", HAS)
def pc_checkup():
    import psutil
    o = []
    for d in psutil.disk_partitions():
        if "fixed" in d.opts:
            u = psutil.disk_usage(d.mountpoint)
            if u.free < 20e9 or u.percent > 90:
                o.append(f"{d.mountpoint} has only {size(u.free)} free")
    m = psutil.virtual_memory()
    if m.percent > 88:
        o.append(f"memory is {m.percent:.0f}% full")
    b = psutil.sensors_battery()
    if b and b.percent < 25 and not b.power_plugged:
        o.append(f"battery {b.percent:.0f}%, not charging")
    if time.time() - psutil.boot_time() > 7 * 86400:
        o.append(f"not restarted for {(time.time() - psutil.boot_time()) / 86400:.0f} days")
    t = ps("$d=@(Get-CimInstance Win32_PnPEntity -Filter 'ConfigManagerErrorCode<>0 and ConfigManagerErrorCode<>22');'drivers='+(($d|%{$_.Name}) -join ', ');'restart='+(Test-Path 'HKLM:\\SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\WindowsUpdate\\Auto Update\\RebootRequired');$p=Get-MpComputerStatus -EA SilentlyContinue;'protect='+$p.RealTimeProtectionEnabled;'age='+$p.AntivirusSignatureAge")
    k = dict(x.split("=", 1) for x in t.splitlines() if "=" in x)
    if k.get("drivers"):
        o.append("devices with a driver problem: " + k["drivers"])
    if k.get("restart") == "True":
        o.append("Windows is waiting for a restart to finish updating")
    if k.get("protect") == "False":
        o.append("Defender real-time protection is off (normal if you use another antivirus)")
    if (k.get("age") or "0").isdigit() and int(k.get("age") or 0) > 7:
        o.append(f"virus definitions are {k['age']} days old")
    return "\n".join("- " + x for x in o) or "nothing is wrong: disk, memory, drivers, updates and protection are all fine"


@cap("Which files and folders in your home folder use the most space, by top folder.", HAS, seconds=4)
def home_space(seconds: int = 20):
    from ..desktop.sizes import count
    r, whole = count(Path.home(), max(3, min(seconds, 60)))
    return "\n".join(f"{size(t):>9}  {n}" for t, _f, n in r[:15]) + ("" if whole else "\nit was still counting when the time ran out, so these are at least this big")


@cap("Recycle bin: how many things are in it and how big.", HAS)
def recycle_bin_size():
    import ctypes

    class I(ctypes.Structure):
        _fields_ = [("cb", ctypes.c_uint32), ("size", ctypes.c_int64), ("n", ctypes.c_int64)]
    i = I(ctypes.sizeof(I))
    if ctypes.windll.shell32.SHQueryRecycleBinW(None, ctypes.byref(i)):
        raise Bad("Windows did not give the size")
    return f"{i.n} things, {size(i.size)}"


def lockers(files):
    """Programs holding any of these files, asked of Windows' Restart Manager: [(pid, name)].

    Not psutil's open_files: on Windows it kills helper threads part way through a call, which
    can leave a lock held for ever and freeze the whole program."""
    import ctypes
    from ctypes import wintypes as t

    class Who(ctypes.Structure):
        _fields_ = [("pid", t.DWORD), ("start", t.FILETIME), ("name", t.WCHAR * 256), ("service", t.WCHAR * 64),
                    ("kind", ctypes.c_int), ("status", t.ULONG), ("session", t.DWORD), ("restartable", t.BOOL)]
    rm = ctypes.WinDLL("rstrtmgr")
    s, key = t.DWORD(), ctypes.create_unicode_buffer(33)
    if rm.RmStartSession(ctypes.byref(s), 0, key):
        raise Bad("Windows would not say who is using it")
    try:
        names = (t.LPCWSTR * len(files))(*map(str, files))
        if rm.RmRegisterResources(s, len(files), names, 0, None, 0, None):
            raise Bad("Windows would not look at that file")
        n = 16
        for _ in range(5):
            need, have, why, box = t.UINT(), t.UINT(n), t.DWORD(), (Who * n)()
            r = rm.RmGetList(s, ctypes.byref(need), ctypes.byref(have), box, ctypes.byref(why))
            if r != 234:                              # 234: more programs than there was room for
                break
            n = need.value + 8
        if r:
            raise Bad("Windows would not say who is using it")
        return [(w.pid, w.name) for w in box[:have.value]]
    finally:
        rm.RmEndSession(s)


def _held_by_us():
    f = room() / "held.txt"
    f.write_text("x")
    TRIAL.held = open(f)                              # kept open while the check runs
    return str(f)


@cap("Which program has a file or folder open, so it cannot be deleted.", lambda g: (TRIAL.held.close(), f"process {os.getpid()})" in g)[1], path=_held_by_us)
def what_locks_file(path: str):
    import psutil
    q = Path(str(path).strip().strip('"')).expanduser()
    if not q.is_dir():
        q = P(path)
    fs, more = [q], ""
    if q.is_dir():
        fs = list(itertools.islice((f for f in q.rglob("*") if f.is_file()), 3001))
        if len(fs) > 3000:
            fs, more = fs[:3000], "\n(only the first 3,000 files inside were looked at)"
    o = {pid: name for pid, name in (lockers(fs) if fs else [])}
    if q.is_dir():
        d = str(q).lower().rstrip("\\")
        for x in psutil.process_iter(["name", "pid"]):
            try:
                c = (x.cwd() or "").lower().rstrip("\\")
                if c == d or c.startswith(d + "\\"):
                    o.setdefault(x.pid, f"{x.info['name']}, working inside the folder")
            except (psutil.Error, OSError):
                pass
    return ("\n".join(f"{n} (process {i})" for i, n in o.items()) or "nothing has it open") + more


@cap("How fast each program is reading and writing the disk now, over two seconds.", HAS)
def disk_hogs():
    import psutil

    def snap():
        d = {}
        for x in psutil.process_iter(["name"]):
            try:
                c = x.io_counters()
                d[x.pid] = (x.info["name"], c.read_bytes + c.write_bytes)
            except (psutil.Error, OSError):
                pass
        return d
    a = snap()
    time.sleep(2)
    b = snap()
    r = sorted(((v[1] - a[k][1]) / 2, v[0]) for k, v in b.items() if k in a)[::-1][:8]
    return "\n".join(f"{size(v)}/s  {n}" for v, n in r if v > 1000) or "the disk is quiet"


@cap("Programs talking to the internet now and to which addresses.", HAS)
def who_uses_internet():
    import psutil
    from collections import defaultdict
    d = defaultdict(set)
    for c in psutil.net_connections("inet"):
        if c.status == "ESTABLISHED" and c.raddr and not c.raddr.ip.startswith(("127.", "::1")):
            try:
                d[psutil.Process(c.pid).name() if c.pid else "Windows"].add(c.raddr.ip)
            except psutil.Error:
                pass
    return "\n".join(f"{k}: {len(v)} addresses, such as {', '.join(sorted(v)[:3])}" for k, v in sorted(d.items(), key=lambda x: -len(x[1]))) or "nothing is connected"


@cap("How much data this PC has sent and received since it started, by network adapter.", HAS)
def data_used():
    import psutil
    return "\n".join(f"{k}: received {size(v.bytes_recv)}, sent {size(v.bytes_sent)}" for k, v in psutil.net_io_counters(pernic=True).items() if v.bytes_recv + v.bytes_sent > 1e6) or "almost nothing"


@cap("Find why the internet is not working: adapter, router, internet, DNS, in order.", HAS)
def why_no_internet():
    import socket
    import psutil
    up = [k for k, v in psutil.net_if_stats().items() if v.isup and "loopback" not in k.lower() and any(a.family == socket.AF_INET and not a.address.startswith("169.254") for a in psutil.net_if_addrs().get(k, []))]
    if not up:
        return "no network is connected with an address: check Wi-Fi is on and joined, or the cable. If it is joined, restart the router."

    def tcp(h, p):
        try:
            socket.create_connection((h, p), 3).close()
            return True
        except OSError:
            return False
    gw = re.findall(r"0\.0\.0\.0\s+0\.0\.0\.0\s+([\d.]+)", exe("route", "print", "-4", "0.0.0.0"))
    g = bool(gw) and "TTL=" in exe("ping", "-n", "1", "-w", "1500", gw[0])
    net = tcp("1.1.1.1", 443) or tcp("8.8.8.8", 443)
    try:
        socket.getaddrinfo("example.com", 443)
        dns = True
    except OSError:
        dns = False
    o = [f"connected through {', '.join(up)}", f"router {gw[0] if gw else 'not found'}: {'answers' if g else 'does not answer a ping (some never do)'}", f"internet: {'reachable' if net else 'NOT reachable'}", f"names (DNS): {'working' if dns else 'NOT working'}"]
    o.append("Everything works." if net and dns else "The names service is down: flush DNS, or change DNS to 1.1.1.1." if net else "The router has no internet: restart it, then call the provider." if g else "This PC cannot get past the router: rejoin the Wi-Fi or restart the router.")
    return "\n".join(o)


@cap("Wi-Fi strength, speed, channel and band of the network you are on.", HAS)
def wifi_signal():
    t = exe("netsh", "wlan", "show", "interfaces")
    k = {m[1].strip().lower(): m[2].strip() for m in re.finditer(r"^\s*([^:\n]+?)\s*:\s(.+)$", t, re.M)}
    if "signal" not in k:
        return "this PC is not on Wi-Fi (or location is off, which hides Wi-Fi details)"
    s = int(re.sub(r"\D", "", k["signal"]) or 0)
    return "\n".join(f"{a}: {k[b]}" for a, b in (("network", "ssid"), ("signal", "signal"), ("band", "band"), ("channel", "channel"), ("receive Mbps", "receive rate (mbps)"), ("send Mbps", "transmit rate (mbps)"), ("security", "authentication")) if b in k) + ("\nWeak: move closer or use 2.4 GHz." if s < 50 else "")


@cap("Wi-Fi networks nearby by channel, and the least crowded channel.", HAS)
def wifi_channels():
    from collections import Counter
    c = Counter(int(x) for x in re.findall(r"^\s*Channel\s*:\s*(\d+)", exe("netsh", "wlan", "show", "networks", "mode=bssid"), re.M))
    if not c:
        return "no networks were seen (Wi-Fi or location may be off)"
    lo = {k: sum(v for x, v in c.items() if abs(x - k) < 5 and x <= 14) for k in (1, 6, 11)}
    return ", ".join(f"channel {k}: {v}" for k, v in sorted(c.items())) + f"\nfor 2.4 GHz use channel {min(lo, key=lo.get)}"


@cap("Saved Wi-Fi networks on this PC. Names only.", HAS)
def saved_wifi():
    return ", ".join(x.strip() for x in re.findall(r"User Profile\s*:\s*(.+)", exe("netsh", "wlan", "show", "profiles"))) or "none are saved"


@cap("Forget a saved Wi-Fi network.", None, **E, name="Old Network")
def forget_wifi(name: str):
    if not re.fullmatch(r"[^\"\r\n]{1,64}", name):
        raise Bad("that is not a network name")
    t = exe("netsh", "wlan", "delete", "profile", f"name={name}")
    if "deleted" not in t.lower():
        raise Bad("there is no saved network with that name")
    return f"{name} is forgotten"


@cap("Every key and its value in a part of the registry. Reading only.", "CurrentVersion", path=r"HKCU\Software\Microsoft\Windows")
def registry_read(path: str):
    import winreg as w
    R = {"HKCU": w.HKEY_CURRENT_USER, "HKLM": w.HKEY_LOCAL_MACHINE, "HKCR": w.HKEY_CLASSES_ROOT, "HKEY_CURRENT_USER": w.HKEY_CURRENT_USER, "HKEY_LOCAL_MACHINE": w.HKEY_LOCAL_MACHINE}
    a, _, b = path.replace("/", "\\").replace(":", "").partition("\\")
    if a.upper() not in R:
        raise Bad("start with HKCU or HKLM")
    try:
        with w.OpenKey(R[a.upper()], b) as k:
            n = w.QueryInfoKey(k)
            v = [w.EnumValue(k, i) for i in range(min(n[1], 60))]
            s = [w.EnumKey(k, i) for i in range(min(n[0], 80))]
    except OSError:
        raise Bad("that key is not there, or needs administrator rights") from None
    return "\n".join([f"{x[0] or '(default)'} = {str(x[1])[:120]}" for x in v] + [f"[{x}]" for x in s]) or "it is empty"


@cap("Programs that open by themselves at sign-in, and where each is started from.", HAS)
def startup_sources():
    r = rows("Get-CimInstance Win32_StartupCommand | Select Name,Command,Location")
    return "\n".join(f"{x['Name']}: {str(x['Command'])[:100]}  [{x['Location']}]" for x in r) or "none"


@cap("Slow start-up: which programs and drivers Windows says delayed it.", HAS)
def slow_startup():
    t = ps("Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational';Id=100,101,102,103} -MaxEvents 12 -EA SilentlyContinue | %{ $_.TimeCreated.ToString('yyyy-MM-dd HH:mm')+'  '+(($_.Message -split \"`n\")[0..3] -join ' ').Trim() }; exit 0")
    return t[:3000] or "Windows has no record of a slow start (or the log needs administrator rights)"


@cap("Restart the sound service when sound stops working. Asks Windows for permission.", None, **E)
def fix_sound():
    ps("Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList '-NoProfile -Command Restart-Service Audiosrv,AudioEndpointBuilder -Force'", 60)
    return "the sound service was restarted; play something to check"


@cap("Clear stuck print jobs. Asks Windows for permission.", None, **E)
def fix_printer():
    ps("Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList '-NoProfile -Command Stop-Service Spooler -Force; Remove-Item $env:windir\\System32\\spool\\PRINTERS\\* -Force; Start-Service Spooler'", 60)
    return "the print queue was emptied and the service restarted"


@cap("Documents waiting to print.", HAS)
def print_queue():
    r = rows("Get-Printer | %{Get-PrintJob -PrinterName $_.Name -EA SilentlyContinue} | Select DocumentName,PrinterName,@{n='S';e={\"$($_.JobStatus)\"}}")
    return "\n".join(f"{x['DocumentName']} on {x['PrinterName']}: {x['S']}" for x in r) or "nothing is waiting"


@cap("Rebuild the icon cache when icons look wrong or blank.", None, **E)
def fix_icons():
    exe("ie4uinit.exe", "-show")
    return "icons were refreshed; sign out and in if some are still wrong"


@cap("Check Windows system files for damage and repair them. Asks for permission and takes 10 to 30 minutes in its own window.", None, **E)
def repair_windows():
    ps("Start-Process cmd -Verb RunAs -ArgumentList '/k DISM /Online /Cleanup-Image /RestoreHealth && sfc /scannow'", 60)
    return "a window is checking Windows now; it says at the end if anything was repaired"


@cap("Make a Windows restore point before a risky change. Asks for permission.", None, **E, name="Before update")
def make_restore_point(name: str = "Made by Jan"):
    n = re.sub(r"[^\w -]", "", name)[:60] or "Made by Jan"
    ps(f"Start-Process powershell -Verb RunAs -WindowStyle Hidden -Wait -ArgumentList '-NoProfile -Command Checkpoint-Computer -Description \"\"\"{n}\"\"\" -RestorePointType MODIFY_SETTINGS'", 180)
    return "asked Windows for a restore point. It makes at most one a day; see restore_points to confirm it is there."


@cap("Make a shortcut to a program, file or web page on the desktop or in a folder.", ".lnk", **W, target=made("a.wav"), name="My sound", folder=lambda: str(room()))
def make_shortcut(target: str, name: str = "", folder: str = ""):
    d = P(folder, True) if folder else Path(ps("[Environment]::GetFolderPath('Desktop')"))
    n = re.sub(r'[<>:"/\\|?*]', "", name or Path(target).stem or "shortcut")
    if re.match(r"https?://", target):
        p = d / f"{n}.url"
        p.write_text(f"[InternetShortcut]\nURL={target}\n", encoding="utf-8")
        return f"shortcut -> {p}"
    p = d / f"{n}.lnk"
    ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(str(p))});$s.TargetPath={q(str(P(target)))};$s.Save()")
    if not p.is_file():
        raise Bad("Windows did not make the shortcut")
    return f"shortcut -> {p}"


@cap("Where a shortcut really points.", "a.wav", path=lambda: make_shortcut(made("a.wav")(), "Where", str(room())).split("-> ")[1])
def shortcut_target(path: str):
    return ps(f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut({q(str(P(path)))});$s.TargetPath+' '+$s.Arguments") or "it points nowhere"


@cap("Who made a program and is its signature valid?", "Valid", path=r"C:\Windows\System32\notepad.exe")
def program_signature(path: str):
    r = rows(f"$s=Get-AuthenticodeSignature -LiteralPath {q(str(P(path)))};$v=(Get-Item -LiteralPath {q(str(P(path)))}).VersionInfo;[pscustomobject]@{{S=\"$($s.Status)\";By=\"$($s.SignerCertificate.Subject)\";V=$v.FileVersion;C=$v.CompanyName}}")[0]
    return f"signature: {r['S']}\nsigned by: {r['By'] or 'nobody'}\ncompany: {r['C']}\nversion: {r['V']}" + ("" if r["S"] == "Valid" else "\nNot properly signed; only run it if you trust where it came from.")


@cap("Was a file downloaded from the internet, and from where?", HAS, path=made("a.wav"))
def downloaded_from(path: str):
    try:
        t = Path(str(P(path)) + ":Zone.Identifier").read_text("utf-8", "ignore")
    except OSError:
        return "Windows has no mark that it was downloaded"
    k = dict(x.split("=", 1) for x in t.splitlines() if "=" in x)
    return f"downloaded from {k.get('HostUrl') or 'an address that was not kept'}" + (f"\non the page {k['ReferrerUrl']}" if k.get("ReferrerUrl") else "")


@cap("Remove the 'downloaded from the internet' block from a file you trust.", "unblocked", **W, path=made("a.wav"))
def unblock_file(path: str):
    ps(f"Unblock-File -LiteralPath {q(str(P(path)))}")
    return "unblocked"


@cap("Give a file or folder properties: hidden, read-only, or normal again.", "read-only", **W, path=lambda: _w("attr.txt"), make="read-only")
def file_attributes(path: str, make: str):
    A = {"hidden": "+H", "visible": "-H", "read-only": "+R", "writable": "-R"}
    if make not in A:
        raise Bad("make is hidden, visible, read-only or writable")
    exe("attrib", A[make], str(P(path)) if Path(path).is_file() else str(P(path, True)))
    return f"{Path(path).name} is now {make}"


def _w(n):
    p = room() / n
    if not p.exists():
        p.write_text("x")
    return str(p)


@cap("Change when a file says it was modified.", "2024-05-06", **W, path=lambda: _w("when.txt"), when="2024-05-06 10:00")
def set_file_date(path: str, when: str):
    from datetime import datetime
    try:
        t = datetime.fromisoformat(when)
    except ValueError:
        raise Bad("write the date like 2024-05-06 10:00") from None
    os.utime(P(path), (t.timestamp(),) * 2)
    return f"{Path(path).name} now says {t:%Y-%m-%d %H:%M}"


@cap("Your own environment variables: set or remove one for new programs.", None, **E, name="MY_VAR", value="1")
def set_env_var(name: str, value: str = ""):
    if not re.fullmatch(r"[A-Za-z_]\w*", name):
        raise Bad("a name has only letters, digits and _")
    if name.upper() in ("PATH", "TEMP", "TMP", "PATHEXT", "SYSTEMROOT"):
        raise Bad("changing that one can break programs; use add_to_path for PATH")
    old = reg("Environment", name)
    ps(f"[Environment]::SetEnvironmentVariable({q(name)},{q(value) if value else '$null'},'User')")
    return f"{name} {'set' if value else 'removed'} for programs opened from now on" + (f"; it was {old}" if old and not re.search("key|token|secret|pass", name, re.I) else "")


@cap("Mouse speed, double-click time and wheel lines; give a number to change one.", HAS, _tier="instant")
def mouse_settings(speed: int = 0, wheel_lines: int = 0, double_click_ms: int = 0):
    import ctypes
    u = ctypes.windll.user32
    if speed:
        u.SystemParametersInfoW(0x71, 0, max(1, min(speed, 20)), 3)
    if wheel_lines:
        u.SystemParametersInfoW(0x69, max(1, min(wheel_lines, 50)), None, 3)
    if double_click_ms:
        u.SystemParametersInfoW(0x20, max(200, min(double_click_ms, 900)), None, 3)
    a, b = ctypes.c_int(), ctypes.c_int()
    u.SystemParametersInfoW(0x70, 0, ctypes.byref(a), 0)
    u.SystemParametersInfoW(0x68, 0, ctypes.byref(b), 0)
    return f"speed {a.value} of 20, wheel {b.value} lines, double click {u.GetDoubleClickTime()} ms"


@cap("Every monitor: size, position, scale and refresh rate.", HAS)
def monitor_details():
    import ctypes
    import win32api
    import win32con
    o = []
    for i, (h, _, r) in enumerate(win32api.EnumDisplayMonitors(), 1):
        d = win32api.GetMonitorInfo(h)["Device"]
        s = win32api.EnumDisplaySettings(d, win32con.ENUM_CURRENT_SETTINGS)
        x, y = ctypes.c_uint(), ctypes.c_uint()
        try:
            ctypes.windll.shcore.GetDpiForMonitor(int(h), 0, ctypes.byref(x), ctypes.byref(y))
        except OSError:
            x.value = 96
        o.append(f"{i}: {s.PelsWidth} x {s.PelsHeight} at {s.DisplayFrequency} Hz, scale {x.value * 100 // 96}%, placed at {r[0]}, {r[1]}")
    return "\n".join(o)


@cap("What this graphics card is doing: use, memory, heat, and which programs are on it.", HAS)
def gpu_now():
    t = exe("nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total,temperature.gpu,power.draw", "--format=csv,noheader,nounits").strip()
    if not t:
        raise Bad("no NVIDIA card answered")
    n, u, a, b, c, w = [x.strip() for x in t.splitlines()[0].split(",")]
    p = [x.split(",") for x in exe("nvidia-smi", "--query-compute-apps=process_name,used_memory", "--format=csv,noheader").splitlines() if x]
    return f"{n}: {u}% busy, {a} of {b} MB, {c}°C, {w} W" + "".join(f"\n- {Path(x[0]).name}" for x in p[:10])


@cap("Turn the PC's network adapters list into plain words: address, speed, maker's number.", HAS)
def network_adapters():
    import psutil
    s = psutil.net_if_stats()
    return "\n".join(f"{k}: {'on' if s[k].isup else 'off'}, {s[k].speed} Mbps, " + ", ".join(a.address for a in v if a.address)[:120] for k, v in psutil.net_if_addrs().items() if k in s)


@cap("Close every window of an app politely, so it can ask to save.", None, **E, app="notepad")
def close_all_of(app: str):
    n = re.sub(r"\.exe$", "", app.strip(), flags=re.I)
    if not re.fullmatch(r"[\w .+-]{2,60}", n) or n.lower() in ("explorer", "winlogon", "csrss", "lsass", "svchost", "dwm"):
        raise Bad("I will not close that one")
    r = ps(f"$p=@(Get-Process -Name {q(n)} -EA SilentlyContinue | ?{{$_.MainWindowHandle -ne 0}});$p|%{{[void]$_.CloseMainWindow()}};$p.Count")
    return f"asked {r} windows of {n} to close" if r != "0" else f"{n} has no window open"


@cap("Give a running program more or less of the processor: high, normal, low.", None, **E, app="notepad", level="low")
def program_priority(app: str, level: str = "normal"):
    import psutil
    L = {"high": psutil.HIGH_PRIORITY_CLASS, "normal": psutil.NORMAL_PRIORITY_CLASS, "low": psutil.BELOW_NORMAL_PRIORITY_CLASS}
    if level not in L:
        raise Bad("level is high, normal or low")
    n = 0
    for x in psutil.process_iter(["name"]):
        if (x.info["name"] or "").lower().removesuffix(".exe") == app.lower().removesuffix(".exe"):
            try:
                x.nice(L[level])
                n += 1
            except psutil.Error:
                pass
    if not n:
        raise Bad(f"{app} is not running, or Windows did not allow it")
    return f"{n} {app} processes are now {level} priority until they close"


@cap("How long each program has been open today.", HAS)
def open_since():
    import psutil
    d = {}
    for x in psutil.process_iter(["name", "create_time", "username"]):
        if x.info["username"] and "SYSTEM" not in x.info["username"] and "SERVICE" not in x.info["username"]:
            n = x.info["name"]
            d[n] = min(d.get(n, 9e18), x.info["create_time"])
    return "\n".join(f"{(time.time() - t) / 3600:6.1f} h  {n}" for n, t in sorted(d.items(), key=lambda x: x[1])[:25])


@cap("Is a port open on another computer or website?", "open", host="example.com", port=443)
def check_port(host: str, port: int):
    import socket
    t = time.perf_counter()
    try:
        socket.create_connection((host.strip(), port), 4).close()
        return f"port {port} on {host} is open, {1000 * (time.perf_counter() - t):.0f} ms"
    except socket.gaierror:
        raise Bad(f"there is no computer called {host}") from None
    except ConnectionRefusedError:
        return f"{host} is there, but nothing listens on port {port}"
    except OSError:
        return f"port {port} on {host} did not answer: closed, blocked, or the computer is off"


@cap("Wake a sleeping computer on your network by its hardware address.", None, **E, mac="00:11:22:33:44:55")
def wake_computer(mac: str):
    import socket
    m = re.sub(r"[^0-9A-Fa-f]", "", mac)
    if len(m) != 12:
        raise Bad("the address looks like 00:11:22:33:44:55")
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        s.sendto(b"\xff" * 6 + bytes.fromhex(m) * 16, ("255.255.255.255", 9))
    return "wake signal sent; it must have Wake on LAN turned on"
