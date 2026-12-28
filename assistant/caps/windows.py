"""Seeing and changing how this PC is set up.

Switches take state "on", "off", or nothing to just report. They only touch
the owner's own user settings, never the machine-wide ones, so none of them
needs administrator rights and all of them can be flipped back.
"""
import json
import re
import subprocess
import time

from .core import Bad, cap, group, num
from .files import size

group("windows")
SOME = lambda g: bool(str(g).strip()) if not isinstance(g, list) else bool(g)
ADV = r"Software\Microsoft\Windows\CurrentVersion\Explorer\Advanced"


def ps(script: str, timeout: float = 40) -> str:
    """Run fixed PowerShell. Values from outside go in through q(), never raw."""
    try:
        r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command",
                            "[Console]::OutputEncoding=[Text.Encoding]::UTF8;$ProgressPreference='SilentlyContinue';" + script],
                           capture_output=True, timeout=timeout, creationflags=0x08000000)
    except subprocess.TimeoutExpired:
        raise Bad("Windows did not answer in time") from None
    o = r.stdout.decode("utf-8", "replace").strip()
    if r.returncode and not o:
        e = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise Bad("Windows refused: " + (e[0][:200] if e else "no reason given"))
    return o


def rows(script: str, timeout: float = 40) -> list:
    o = ps(f"{script} | ConvertTo-Json -Compress -Depth 3", timeout)
    if not o:
        return []
    d = json.loads(o)
    return d if isinstance(d, list) else [d]


def q(v) -> str:
    from ..kernel.shellsafe import ps_literal
    return ps_literal(v)


def exe(*a, timeout=40) -> str:
    try:
        r = subprocess.run(list(a), capture_output=True, timeout=timeout, creationflags=0x08000000)
    except FileNotFoundError:
        raise Bad(f"{a[0]} is not on this PC") from None
    except subprocess.TimeoutExpired:
        raise Bad(f"{a[0]} did not answer in time") from None
    return r.stdout.decode("utf-8", "replace")


def reg(path, name, value=None, default=None):
    import winreg as w
    if value is None:
        try:
            with w.OpenKey(w.HKEY_CURRENT_USER, path) as k:
                return w.QueryValueEx(k, name)[0]
        except OSError:
            return default
    with w.CreateKeyEx(w.HKEY_CURRENT_USER, path, 0, w.KEY_SET_VALUE) as k:
        w.SetValueEx(k, name, 0, w.REG_DWORD if isinstance(value, int) else w.REG_SZ, value)


def ready(note=""):
    """Tell Explorer to re-read its settings, which saves restarting it."""
    import ctypes
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x1A, 0, "TraySettings", 2, 800, None)
    ctypes.windll.shell32.SHChangeNotify(0x8000000, 0, None, None)
    return note


SWITCHES = {}


def switch(name, about, path, key, on, off, default, note=""):
    def run(state: str = ""):
        s = state.lower().strip()
        if s in ("on", "off", "true", "false", "yes", "no"):
            v = on if s in ("on", "true", "yes") else off
            reg(path, key, v)
            ready()
            return f"{about.lower()}: {'on' if v == on else 'off'}" + (f" ({note})" if note else "")
        if s:
            raise Bad("state is on, off, or nothing to see how it is now")
        return f"{about.lower()}: {'on' if reg(path, key, default=default) == on else 'off'}"
    run.__name__ = name
    SWITCHES[name] = run
    cap(f"{about}: turn it on or off, or see how it is set.", ": o", _tier="instant")(run)


CV = r"Software\Microsoft\Windows\CurrentVersion"
for a in (
    ("show_file_extensions", "Show file extensions", ADV, "HideFileExt", 0, 1, 1),
    ("show_hidden_files", "Show hidden files", ADV, "Hidden", 1, 2, 2),
    ("explorer_opens_this_pc", "File Explorer opens on This PC", ADV, "LaunchTo", 1, 2, 2),
    ("explorer_check_boxes", "Tick boxes on files", ADV, "AutoCheckSelect", 1, 0, 0),
    ("explorer_compact_view", "Compact spacing in File Explorer", ADV, "UseCompactMode", 1, 0, 0),
    ("explorer_restore_folders", "Reopen folder windows at sign-in", ADV, "PersistBrowsers", 1, 0, 0),
    ("taskbar_centred", "Taskbar icons in the centre", ADV, "TaskbarAl", 1, 0, 1),
    ("taskbar_on_all_monitors", "Taskbar on every monitor", ADV, "MMTaskbarEnabled", 1, 0, 1),
    ("taskbar_widgets", "Widgets button on the taskbar", ADV, "TaskbarDa", 1, 0, 1),
    ("taskbar_task_view", "Task View button on the taskbar", ADV, "ShowTaskViewButton", 1, 0, 1),
    ("taskbar_clock_seconds", "Seconds on the taskbar clock", ADV, "ShowSecondsInSystemClock", 1, 0, 0),
    ("start_recommendations", "Tips and suggestions in Start", ADV, "Start_IrisRecommendations", 1, 0, 1),
    ("start_recent_files", "Recently opened files in Start", ADV, "Start_TrackDocs", 1, 0, 1),
    ("snap_suggestions", "Snap layout suggestions", ADV, "SnapAssist", 1, 0, 1),
    ("shake_to_minimise", "Shake a window to minimise the rest", ADV, "DisallowShaking", 0, 1, 1),
    ("dark_apps", "Dark theme in apps", CV + r"\Themes\Personalize", "AppsUseLightTheme", 0, 1, 1),
    ("dark_taskbar", "Dark taskbar and Start", CV + r"\Themes\Personalize", "SystemUsesLightTheme", 0, 1, 1),
    ("window_transparency", "See-through effects", CV + r"\Themes\Personalize", "EnableTransparency", 1, 0, 1),
    ("clipboard_history_setting", "Clipboard history (Win+V)", r"Software\Microsoft\Clipboard", "EnableClipboardHistory", 1, 0, 0),
    ("web_results_in_start", "Web results in Start search", r"Software\Policies\Microsoft\Windows\Explorer", "DisableSearchBoxSuggestions", 0, 1, 0, "after signing in again"),
    ("lock_screen_tips", "Tips and adverts on the lock screen", CV + r"\ContentDeliveryManager", "RotatingLockScreenOverlayEnabled", 1, 0, 1),
    ("suggested_apps", "Windows installing suggested apps", CV + r"\ContentDeliveryManager", "SilentInstalledAppsEnabled", 1, 0, 1),
    ("settings_suggestions", "Suggestions inside Settings", CV + r"\ContentDeliveryManager", "SubscribedContent-338393Enabled", 1, 0, 1),
    ("advertising_id", "Advertising ID", CV + r"\AdvertisingInfo", "Enabled", 1, 0, 1),
    ("tailored_experiences", "Tips based on your diagnostic data", CV + r"\Privacy", "TailoredExperiencesWithDiagnosticDataEnabled", 1, 0, 1),
    ("game_bar", "Xbox Game Bar capture", r"System\GameConfigStore", "GameDVR_Enabled", 1, 0, 1),
    ("game_mode", "Game Mode", r"Software\Microsoft\GameBar", "AutoGameModeEnabled", 1, 0, 1),
    ("sticky_keys_shortcut", "Sticky Keys from five shifts", r"Control Panel\Accessibility\StickyKeys", "Flags", "510", "506", "510", "after signing in again"),
    ("num_lock_at_start", "Num Lock on at sign-in", r"Control Panel\Keyboard", "InitialKeyboardIndicators", "2", "0", "0"),
    ("toast_notifications", "Notifications from every app", CV + r"\PushNotifications", "ToastEnabled", 1, 0, 1),
):
    switch(*a)


@cap("Screen brightness of a laptop's own screen: read it, or set 0 to 100.", lambda g: "%" in g or "monitor" in g, _tier="instant")
def screen_brightness(percent: int = -1):
    o = ps("(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction SilentlyContinue).CurrentBrightness")
    if not o:
        return "only a laptop's own screen can be read this way; an outside monitor uses its own buttons"
    if percent < 0:
        return f"brightness {o.split()[0]}%"
    n = max(0, min(100, int(percent)))
    ps(f"Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{{Timeout=1;Brightness={n}}} | Out-Null")
    return f"brightness was {o.split()[0]}%, now {n}%"


@cap("Power plans: list them, or switch to one by name.", "*", _tier="instant")
def power_plan(use: str = ""):
    p = [(m[1], m[2], bool(m[3])) for m in re.finditer(r"([0-9a-f-]{36})\s+\((.+?)\)(\s*\*)?", exe("powercfg", "/list"))]
    if use:
        h = next((x for x in p if use.lower() in x[1].lower()), None)
        if not h:
            raise Bad("plans: " + ", ".join(x[1] for x in p))
        exe("powercfg", "/setactive", h[0])
        return f"now using {h[1]}"
    return "\n".join(f"{'*' if c else ' '} {n}" for _, n, c in p)


@cap("How long until the screen and PC sleep, on battery and plugged in; or set it in minutes.", "screen", _tier="instant")
def sleep_timers(screen_minutes: int = -1, sleep_minutes: int = -1, on_battery: bool = False):
    w = "dc" if on_battery else "ac"
    if screen_minutes >= 0:
        exe("powercfg", "/change", f"monitor-timeout-{w}", str(int(screen_minutes)))
    if sleep_minutes >= 0:
        exe("powercfg", "/change", f"standby-timeout-{w}", str(int(sleep_minutes)))
    o = []
    for n, s, k in (("screen", "SUB_VIDEO", "VIDEOIDLE"), ("sleep", "SUB_SLEEP", "STANDBYIDLE")):
        v = [int(x, 16) // 60 for x in re.findall(r"Setting Index:\s*(0x[0-9a-f]+)", exe("powercfg", "/query", "SCHEME_CURRENT", s, k))]
        if len(v) == 2:
            o.append(f"{n}: plugged in {v[0] or 'never'}, on battery {v[1] or 'never'}")
    return "\n".join(o).replace(" 0", " never") + "\n(minutes)" if o else "screen timers could not be read"


@cap("What is stopping the PC from sleeping.", SOME)
def what_keeps_it_awake():
    r = rows("Get-Process | Where-Object {$_.MainWindowTitle -and $_.CPU -gt 30} | Sort-Object CPU -Descending | Select-Object -First 5 Name,MainWindowTitle")
    o = exe("powercfg", "/requests")
    if "administrator" in o.lower() or not o.strip():
        return "Windows only gives the full answer to an administrator. Busiest open windows, which are the usual cause: " + (", ".join(x["Name"] for x in r) or "none")
    return "\n".join(l for l in o.splitlines() if l.strip() and l.strip() != "None.") or "nothing"


@cap("Why the PC last woke up.", SOME)
def last_wake_reason():
    return "\n".join(x.strip() for x in exe("powercfg", "/lastwake").splitlines() if x.strip()) or "Windows has no record"


@cap("Which sleep states this PC supports.", SOME)
def sleep_states():
    return exe("powercfg", "/a").strip()


@cap("Recent shutdowns, restarts and crashes, with the reason.", SOME)
def shutdown_history(count: int = 12):
    r = rows(f"Get-WinEvent -FilterHashtable @{{LogName='System';Id=1074,6008,41,6005,6006}} -MaxEvents {max(1, min(int(count) * 2, 100))} -ErrorAction SilentlyContinue | Select-Object @{{n='t';e={{$_.TimeCreated.ToString('ddd dd MMM HH:mm')}}}},Id,@{{n='m';e={{($_.Message -split \"`n\")[0]}}}}")
    w = {6008: "UNEXPECTED: it stopped without shutting down", 41: "UNEXPECTED: power loss or freeze", 6005: "started", 6006: "shut down cleanly"}
    return [f"{x['t']}  {w.get(x['Id']) or x['m'][:150]}" for x in r[:count]] or "nothing recorded"


@cap("Programs that crashed lately, commonest first.", SOME)
def app_crashes(days: int = 14):
    from collections import Counter
    r = rows(f"Get-WinEvent -FilterHashtable @{{LogName='Application';ProviderName='Application Error','Application Hang';StartTime=(Get-Date).AddDays(-{max(1, min(int(days), 365))})}} -ErrorAction SilentlyContinue | Select-Object @{{n='a';e={{$_.Properties[0].Value}}}},@{{n='m';e={{$_.Properties[3].Value}}}}")
    c = Counter((x["a"], x.get("m") or "") for x in r)
    return [f"{n}x {a} (in {m})" if m else f"{n}x {a} stopped answering" for (a, m), n in c.most_common(15)] or f"no crashes in {days} days"


@cap("Health of the disks: type, wear, errors.", SOME)
def disk_health():
    r = rows("Get-PhysicalDisk | Select-Object FriendlyName,MediaType,HealthStatus,OperationalStatus,Size")
    return [f"{x['FriendlyName']}: {x['MediaType']}, {size(x['Size'] or 0)}, {x['HealthStatus']}" + ("" if x["HealthStatus"] == "Healthy" else " - BACK UP NOW") for x in r] or "could not be read"


@cap("Memory sticks: size, speed, slots free.", SOME)
def ram_sticks():
    r = rows("Get-CimInstance Win32_PhysicalMemory | Select-Object Capacity,ConfiguredClockSpeed,Manufacturer,DeviceLocator,PartNumber")
    s = ps("(Get-CimInstance Win32_PhysicalMemoryArray | Measure-Object MemoryDevices -Sum).Sum")
    return "\n".join(f"{x['DeviceLocator']}: {size(int(x['Capacity']))} at {x['ConfiguredClockSpeed']} MT/s, {(x['Manufacturer'] or '').strip()} {(x['PartNumber'] or '').strip()}" for x in r) + f"\n{len(r)} of {s} slots used"


@cap("Processor details: cores, speeds, cache.", SOME)
def cpu_details():
    x = rows("Get-CimInstance Win32_Processor | Select-Object Name,NumberOfCores,NumberOfLogicalProcessors,MaxClockSpeed,CurrentClockSpeed,L3CacheSize,LoadPercentage")[0]
    return f"{x['Name'].strip()}\n{x['NumberOfCores']} cores, {x['NumberOfLogicalProcessors']} threads, {x['MaxClockSpeed']} MHz, {x['L3CacheSize'] // 1024} MB L3 cache, {x['LoadPercentage']}% busy"


@cap("Motherboard, BIOS version and its age.", SOME)
def bios_info():
    x = rows("Get-CimInstance Win32_BIOS | Select-Object Manufacturer,SMBIOSBIOSVersion,@{n='d';e={$_.ReleaseDate.ToString('yyyy-MM-dd')}}")[0]
    b = rows("Get-CimInstance Win32_BaseBoard | Select-Object Manufacturer,Product")[0]
    return f"{b['Manufacturer']} {b['Product']}\nBIOS {x['SMBIOSBIOSVersion']} from {x['Manufacturer']}, dated {x['d']}"


@cap("Devices with driver problems.", SOME)
def driver_problems():
    r = rows("Get-CimInstance Win32_PnPEntity | Where-Object {$_.ConfigManagerErrorCode -and $_.ConfigManagerErrorCode -ne 45} | Select-Object Name,ConfigManagerErrorCode")
    w = {28: "no driver installed", 22: "switched off", 10: "could not start", 43: "reported a fault", 31: "not working properly"}
    return [f"{x['Name']}: {w.get(x['ConfigManagerErrorCode'], 'error ' + str(x['ConfigManagerErrorCode']))}" for x in r] or "every device is working"


@cap("Bluetooth devices known to this PC and which are connected.", SOME)
def bluetooth_devices():
    r = rows("Get-PnpDevice -Class Bluetooth -ErrorAction SilentlyContinue | Where-Object {$_.InstanceId -like 'BTHENUM\\DEV*' -or $_.InstanceId -like 'BTHLE\\DEV*'} | Select-Object FriendlyName,Status")
    return sorted({f"{x['FriendlyName']}: {'ready' if x['Status'] == 'OK' else 'not connected'}" for x in r}) or "none paired"


@cap("Cameras and microphones, and which apps used them last.", SOME)
def camera_mic_use():
    r = rows(r"&{foreach($k in 'webcam','microphone'){Get-ChildItem \"HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\$k\",\"HKCU:\Software\Microsoft\Windows\CurrentVersion\CapabilityAccessManager\ConsentStore\$k\NonPackaged\" -ErrorAction SilentlyContinue | ForEach-Object {$p=Get-ItemProperty $_.PSPath; if($p.LastUsedTimeStart){[pscustomobject]@{k=$k;a=$_.PSChildName;t=[DateTime]::FromFileTime($p.LastUsedTimeStart).ToString('yyyy-MM-dd HH:mm');now=($p.LastUsedTimeStop -eq 0)}}}}}".replace('\\"', '"'))
    r.sort(key=lambda x: x["t"], reverse=True)
    return [f"{x['t']}  {x['k']}  {x['a'].split('#')[-1].split('_')[0]}{'  IN USE NOW' if x['now'] else ''}" for x in r[:20]] or "no record of any use"


@cap("Software updates waiting, through winget.", SOME)
def apps_with_updates():
    o = exe("winget", "upgrade", "--accept-source-agreements", "--disable-interactivity", timeout=90)
    l = [re.sub(r"\s{2,}", "  ", x) for x in o.splitlines() if re.search(r"\d+\.\d+", x)]
    return l[:60] or "everything is up to date"


@cap("Search for an app to install, through winget.", SOME, name="7zip")
def find_app(name: str):
    if name.startswith("-"):
        raise Bad("give an app's name")
    o = exe("winget", "search", name, "--accept-source-agreements", "--disable-interactivity", timeout=60)
    return [re.sub(r"\s{2,}", "  ", x) for x in o.splitlines() if re.search(r"\S+\.\S+", x) and "---" not in x][:25] or "nothing found"


@cap("Install an app by its winget id.", "give the exact id", app_id="", _tier="dangerous")
def install_app(app_id: str):
    if not re.fullmatch(r"[A-Za-z0-9][\w.+-]*", app_id or ""):
        return "give the exact id from find_app, such as 7zip.7zip"
    o = exe("winget", "install", "--id", app_id, "--exact", "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity", timeout=900)
    return [x for x in o.splitlines() if re.search(r"success|fail|error|already|no package", x, re.I)][-3:] or o[-400:]


@cap("Update one app, or everything, through winget.", "give the exact id", app_id="", _tier="dangerous")
def update_app(app_id: str):
    if not app_id:
        return "give the exact id from apps_with_updates, or 'all'"
    if not re.fullmatch(r"[A-Za-z0-9][\w.+-]*", app_id):
        raise Bad("that is not an app id")
    o = exe("winget", "upgrade", *(["--all"] if app_id == "all" else ["--id", app_id, "--exact"]), "--silent", "--accept-package-agreements", "--accept-source-agreements", "--disable-interactivity", timeout=1800)
    return [x for x in o.splitlines() if re.search(r"success|fail|error|no (?:applicable|installed)", x, re.I)][-12:] or o[-400:]


@cap("Windows updates installed lately.", SOME)
def windows_update_history(count: int = 12):
    r = rows(f"Get-HotFix | Where-Object InstalledOn | Sort-Object InstalledOn -Descending | Select-Object -First {max(1, min(int(count), 60))} HotFixID,Description,@{{n='d';e={{$_.InstalledOn.ToString('dd MMM yyyy')}}}}")
    return [f"{x['d']}  {x['HotFixID']}  {x['Description']}" for x in r] or "no record"


@cap("Fonts installed, optionally by name.", "Arial", contains="arial")
def installed_fonts(contains: str = ""):
    r = ps("(Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Windows NT\\CurrentVersion\\Fonts').PSObject.Properties.Name").splitlines()
    v = sorted({re.sub(r"\s*\((?:TrueType|OpenType)\)", "", x) for x in r if not x.startswith("PS") and contains.lower() in x.lower()})
    return v[:200] or f"no font called {contains}"


@cap("The firewall: whether it is on for each kind of network.", "Public")
def firewall_status():
    return "\n".join(f"{x['Name']}: {'on' if x['Enabled'] in (True, 1) else 'OFF'}" for x in rows("Get-NetFirewallProfile | Select-Object Name,Enabled"))


@cap("Programs the firewall lets other computers connect to.", SOME)
def firewall_openings():
    r = rows("Get-NetFirewallRule -Direction Inbound -Enabled True -Action Allow | Where-Object {$_.Profile -match 'Public|Any' -and -not $_.Group} | Select-Object -First 60 DisplayName,@{n='p';e={\"$($_.Profile)\"}}", 60)
    return sorted({f"{x['DisplayName']} ({x['p']})" for x in r}) or "nothing beyond what Windows itself uses"


@cap("Whether this network is treated as public or private.", SOME)
def network_profile():
    return [f"{x['Name']} on {x['InterfaceAlias']}: {['public', 'private', 'domain'][x['NetworkCategory']] if isinstance(x['NetworkCategory'], int) else x['NetworkCategory']}" for x in rows("Get-NetConnectionProfile | Select-Object Name,InterfaceAlias,NetworkCategory")] or "not connected"


@cap("The hosts file: any names redirected on this PC.", SOME)
def hosts_file():
    t = open(r"C:\Windows\System32\drivers\etc\hosts", encoding="utf-8", errors="replace").read()
    return [l.strip() for l in t.splitlines() if l.strip() and not l.strip().startswith("#")] or "nothing is redirected"


@cap("Whether a proxy is set, a common cause of 'no internet' after malware or a VPN.", SOME)
def proxy_settings():
    p = CV + r"\Internet Settings"
    return f"proxy {'ON: ' + str(reg(p, 'ProxyServer', default='')) if reg(p, 'ProxyEnable', default=0) else 'off'}" + (f"\nautomatic script {reg(p, 'AutoConfigURL')}" if reg(p, "AutoConfigURL") else "")


@cap("DNS servers in use and what they are.", SOME)
def dns_servers():
    k = {"1.1.1.1": "Cloudflare", "1.0.0.1": "Cloudflare", "8.8.8.8": "Google", "8.8.4.4": "Google", "9.9.9.9": "Quad9", "208.67.222.222": "OpenDNS"}
    r = rows("Get-DnsClientServerAddress -AddressFamily IPv4 | Where-Object ServerAddresses | Select-Object InterfaceAlias,ServerAddresses")
    return [f"{x['InterfaceAlias']}: " + ", ".join(f"{a}{' (' + k[a] + ')' if a in k else ' (your router)' if a.startswith(('192.168.', '10.', '172.')) else ''}" for a in (x["ServerAddresses"] if isinstance(x["ServerAddresses"], list) else x["ServerAddresses"].get("value", []))) for x in r] or "none"


@cap("Clear remembered DNS answers, for a site that will not open after it moved.", "cleared", _tier="instant")
def flush_dns():
    ps("Clear-DnsClientCache")
    return "cleared"


@cap("Which DNS server answers fastest from here.", "ms")
def fastest_dns(domain: str = "example.com"):
    import random
    import socket
    import struct
    o = []
    for n, a in (("Cloudflare", "1.1.1.1"), ("Google", "8.8.8.8"), ("Quad9", "9.9.9.9"), ("OpenDNS", "208.67.222.222")):
        t = []
        for _ in range(4):
            p = struct.pack(">HHHHHH", random.randrange(65536), 256, 1, 0, 0, 0) + b"".join(bytes([len(x)]) + x.encode("idna") for x in domain.split(".")) + b"\0\0\1\0\1"
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.settimeout(1.5)
                b = time.perf_counter()
                try:
                    s.sendto(p, (a, 53))
                    s.recv(512)
                    t.append((time.perf_counter() - b) * 1000)
                except OSError:
                    pass
        o.append((sorted(t)[len(t) // 2] if t else 9999, n, a))
    return "\n".join(f"{n} {a}: {f'{t:.0f} ms' if t < 9999 else 'no answer'}" for t, n, a in sorted(o)) + "\n(ms, middle of four tries)"


@cap("Shared folders other computers could open.", SOME)
def shared_folders():
    return [f"{x['Name']} -> {x['Path']}" for x in rows("Get-SmbShare | Where-Object {-not $_.Special} | Select-Object Name,Path")] or "nothing is shared"


@cap("Accounts on this PC, and which are administrators.", SOME)
def user_accounts():
    a = ps("(Get-LocalGroupMember -SID S-1-5-32-544 -ErrorAction SilentlyContinue).Name").lower()
    return [f"{x['Name']}: {'on' if x['Enabled'] else 'switched off'}{', administrator' if chr(92) + x['Name'].lower() in a else ''}" for x in rows("Get-LocalUser | Select-Object Name,Enabled")]


@cap("Failed sign-in attempts on this PC.", SOME)
def failed_logins(days: int = 7):
    o = ps(f"try{{(Get-WinEvent -FilterHashtable @{{LogName='Security';Id=4625;StartTime=(Get-Date).AddDays(-{max(1, min(int(days), 90))})}} -ErrorAction Stop | Measure-Object).Count}}catch{{if($_.FullyQualifiedErrorId -match 'NoMatching'){{0}}else{{'admin'}}}}")
    return "Windows only shows this to an administrator" if o == "admin" else f"{o} in {days} days"


@cap("Disk encryption, secure boot and security chip at a glance.", SOME)
def security_hardware():
    o = ps("$b=try{(Confirm-SecureBootUEFI)}catch{'needs admin to tell'};$t=try{(Get-CimInstance -Namespace root/cimv2/Security/MicrosoftTpm -ClassName Win32_Tpm -ErrorAction Stop).IsEnabled_InitialValue}catch{'needs admin to tell'};$d=(New-Object -ComObject Shell.Application).NameSpace('C:').Self.ExtendedProperty('System.Volume.BitLockerProtection');\"$b|$t|$d\"").split("|")
    return f"secure boot: {o[0]}\nTPM: {o[1]}\ndrive C encrypted: {({'1': 'yes', '2': 'NO', '3': 'encrypting now', '5': 'paused', '6': 'yes, locked'}).get(o[2], 'not reported')}"


@cap("Restore points that Windows could go back to.", SOME)
def restore_points():
    o = ps("try{Get-ComputerRestorePoint -ErrorAction Stop | ForEach-Object {\"$($_.ConvertToDateTime($_.CreationTime).ToString('dd MMM yyyy HH:mm'))  $($_.Description)\"}}catch{'Windows only shows these to an administrator'}")
    return o or "there are none; turn on System Protection to get them"


@cap("Default apps for the web, PDFs, pictures and more.", "http")
def default_apps():
    o = {}
    for k in ("http", ".pdf", ".html", ".jpg", ".png", ".mp4", ".mp3", ".txt", ".zip", "mailto"):
        b = "FileExts" if k[0] == "." else ""
        p = CV + rf"\Explorer\FileExts\{k}\UserChoice" if b else rf"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\{k}\UserChoice"
        o[k] = reg(p, "ProgId", default="Windows default")
    return o


@cap("Current sound volume as a number.", lambda g: "%" in g)
def volume_level():
    # The endpoint interface is COM; PowerShell can compile the few lines it needs.
    c = r"""Add-Type -TypeDefinition 'using System;using System.Runtime.InteropServices;[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]interface IV{int a();int b();int c();int d();int SetL(float f,Guid g);int e();int GetL(out float f);int h();int i();int j();int k();int SetM([MarshalAs(UnmanagedType.Bool)]bool m,Guid g);int GetM(out bool m);}[Guid("D666063F-1587-4E43-81F1-B948E807363F"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]interface ID{int Activate(ref Guid i,int c,IntPtr p,[MarshalAs(UnmanagedType.IUnknown)]out object o);}[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"),InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]interface IE{int a();int Get(int f,int r,out ID d);}[ComImport,Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]class E{}public class A{public static string V(){ID d;((IE)new E()).Get(0,1,out d);var g=typeof(IV).GUID;object o;d.Activate(ref g,23,IntPtr.Zero,out o);float f;bool m;((IV)o).GetL(out f);((IV)o).GetM(out m);return Math.Round(f*100)+"%"+(m?" (muted)":"");}}';[A]::V()"""
    return ps(c)


@cap("Which app each sound and camera setting page belongs to: open the right Settings page by topic.", "ms-settings:", topic="mouse", look_only=True, _tier="instant")
def settings_page(topic: str, look_only: bool = False):
    p = dict(x.split("=") for x in "display=display night light=nightlight sound=sound volume=apps-volume notifications=notifications focus=quiethours power=powersleep battery=batterysaver storage=storagesense multitasking=multitasking projecting=project about=about clipboard=clipboard remote=remotedesktop bluetooth=bluetooth printers=printers mouse=mousetouchpad touchpad=devices-touchpad typing=typing autoplay=autoplay usb=usb phone=mobile-devices wifi=network-wifi ethernet=network-ethernet vpn=network-vpn hotspot=network-mobilehotspot airplane=network-airplanemode proxy=network-proxy background=personalization-background colours=personalization-colors lock=lockscreen themes=themes fonts=fonts start=personalization-start taskbar=taskbar apps=appsfeatures defaults=defaultapps startup=startupapps account=yourinfo signin=signinoptions family=otherusers sync=sync date=dateandtime language=regionlanguage region=regionformatting speech=speech text=easeofaccess-display magnifier=easeofaccess-magnifier contrast=easeofaccess-highcontrast narrator=easeofaccess-narrator captions=easeofaccess-closedcaptioning keyboard=easeofaccess-keyboard privacy=privacy location=privacy-location camera=privacy-webcam microphone=privacy-microphone update=windowsupdate history=windowsupdate-history recovery=recovery troubleshoot=troubleshoot developers=developers game=gaming-gamebar security=windowsdefender activation=activation".replace("night light", "nightlight").split())
    t = topic.lower().replace(" ", "").replace("-", "")
    k = next((x for x in p if x == t), None) or next((x for x in p if x in t or t in x), None)
    if not k:
        raise Bad("topics: " + ", ".join(p))
    if not look_only:
        import os
        os.startfile(f"ms-settings:{p[k]}")
    return f"ms-settings:{p[k]}"


@cap("God-mode style list of old Control Panel tools, or open one.", "sysdm.cpl", name="system", look_only=True, _tier="instant")
def control_panel(name: str, look_only: bool = False):
    p = {"system": "sysdm.cpl", "programs": "appwiz.cpl", "network": "ncpa.cpl", "sound": "mmsys.cpl", "mouse": "main.cpl", "power": "powercfg.cpl", "firewall": "firewall.cpl", "date": "timedate.cpl", "internet": "inetcpl.cpl", "device manager": "devmgmt.msc", "disks": "diskmgmt.msc", "services": "services.msc", "events": "eventvwr.msc", "tasks": "taskschd.msc", "registry": "regedit.exe", "resources": "resmon.exe", "performance": "perfmon.exe", "system info": "msinfo32.exe", "directx": "dxdiag.exe", "startup folder": "shell:startup", "environment": "sysdm.cpl"}
    k = name.lower()
    if k not in p:
        raise Bad("tools: " + ", ".join(p))
    if not look_only:
        import os
        os.startfile(p[k])
    return p[k]


@cap("Environment variables that look broken: missing folders, repeats, a PATH near its limit.", SOME)
def check_environment():
    import os
    from collections import Counter
    v = [x for x in os.environ.get("PATH", "").split(";") if x.strip()]
    o = [f"missing: {x}" for x in v if not os.path.isdir(os.path.expandvars(x))]
    o += [f"{n} times: {k}" for k, n in Counter(x.lower().rstrip("\\") for x in v).items() if n > 1]
    return o + [f"PATH has {len(v)} folders, {sum(map(len, v))} characters"]


@cap("Add a folder to your own PATH, so its programs can be run by name.", "already", folder="C:\\Windows\\System32", _tier="write")
def add_to_path(folder: str):
    import os
    import winreg as w
    f = os.path.abspath(os.path.expandvars(folder))
    if not os.path.isdir(f) or ";" in f:
        raise Bad(f"there is no folder {f}")
    if f.lower() in [os.path.expandvars(x).lower().rstrip("\\") for x in os.environ.get("PATH", "").split(";")]:
        return "it is already on PATH"
    with w.OpenKey(w.HKEY_CURRENT_USER, "Environment", 0, w.KEY_ALL_ACCESS) as k:
        try:
            old, kind = w.QueryValueEx(k, "Path")
        except OSError:
            old, kind = "", w.REG_EXPAND_SZ
        w.SetValueEx(k, "Path", 0, kind, (old.rstrip(";") + ";" if old else "") + f)
    ready()
    return f"added {f}. Programs already open will not notice until they restart"


@cap("Everything about this PC on one page, to paste when asking for help. No serial numbers.", "Windows")
def pc_spec_sheet():
    x = rows("$c=Get-CimInstance Win32_ComputerSystem;$o=Get-CimInstance Win32_OperatingSystem;[pscustomobject]@{m=\"$($c.Manufacturer) $($c.Model)\";w=\"$($o.Caption) $($o.BuildNumber)\";r=$c.TotalPhysicalMemory;p=(Get-CimInstance Win32_Processor).Name;g=((Get-CimInstance Win32_VideoController).Name -join ', ')}")[0]
    import shutil
    d = shutil.disk_usage("C:/")
    return f"{x['m']}\n{x['w'].replace('Microsoft ', '')}\n{x['p'].strip()}\n{size(x['r'])} memory\n{x['g']}\nC: {size(d.free)} free of {size(d.total)}"


@cap("How a program was started: its full command, parent and start time.", "python", name="python")
def process_details(name: str):
    import psutil
    o = []
    for p in psutil.process_iter(["name", "pid", "ppid", "create_time", "cmdline"]):
        i = p.info
        if name.lower() in (i["name"] or "").lower() or str(i["pid"]) == name:
            try:
                a = psutil.Process(i["ppid"]).name()
            except psutil.Error:
                a = "gone"
            c = re.sub(r"(?i)((?:token|key|password|secret)[=: ]\s*)\S+", r"\1(hidden)", " ".join(i["cmdline"] or []))
            o.append(f"{i['name']} ({i['pid']}), started by {a} at {time.strftime('%d %b %H:%M', time.localtime(i['create_time']))}\n   {c[:300]}")
    return o[:25] or f"nothing called {name} is running"


@cap("Battery now: charge, time left, and whether it is charging.", SOME)
def battery_now():
    import psutil
    b = psutil.sensors_battery()
    if not b:
        return "this PC has no battery"
    s = b.secsleft
    return f"{b.percent:.0f}%, {'plugged in' if b.power_plugged else 'on battery'}" + (f", about {s // 3600} h {s % 3600 // 60} min left" if not b.power_plugged and 0 < s < 200000 else "")


@cap("How fast data is moving on the network right now.", "down")
def network_speed_now(seconds: float = 2):
    import psutil
    a = psutil.net_io_counters()
    t = max(.5, min(float(seconds), 20))
    time.sleep(t)
    b = psutil.net_io_counters()
    return f"down {(b.bytes_recv - a.bytes_recv) * 8 / t / 1e6:.2f} Mbps, up {(b.bytes_sent - a.bytes_sent) * 8 / t / 1e6:.2f} Mbps\nsince starting: {size(b.bytes_recv)} down, {size(b.bytes_sent)} up"


@cap("Which programs are reading and writing the disk most.", SOME)
def disk_activity(seconds: float = 2):
    import psutil

    def s():
        d = {}
        for p in psutil.process_iter(["name", "pid"]):
            try:
                i = p.io_counters()
                d[p.info["pid"]] = (p.info["name"], i.read_bytes + i.write_bytes)
            except (psutil.Error, OSError):
                pass
        return d
    a = s()
    t = max(.5, min(float(seconds), 20))
    time.sleep(t)
    b = s()
    g = {}
    for k, v in b.items():
        if k in a:
            g[v[0]] = g.get(v[0], 0) + v[1] - a[k][1]
    r = sorted(((x, n) for n, x in g.items()), reverse=True)[:8]
    return [f"{n}: {size(x / t)}/s" for x, n in r if x > 0] or "the disk is idle"
