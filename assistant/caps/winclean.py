"""Cleaning up and tuning Windows. Ideas from winutil, Win11Debloat, Bulk Crap
Uninstaller, ContextMenuManager, Autoruns, PowerToys and O&O-style switches.

The switches touch only the owner's own settings (no administrator needed) and
each one can be turned back the same way.
"""
import json
import os
import re
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

from .core import TRIAL, Bad, cap, group, items, num
from .files import size
from .windows import ADV, CV, exe, ps, q, ready, reg, rows, switch

group("Windows clean-up")
HAS = lambda g: len(str(g)) > 3
W = {"_tier": "write"}
E = {"_tier": "exec"}
on = lambda: getattr(TRIAL, "on", False)
DESK = r"Control Panel\Desktop"
RE = "shows after you sign in again"

for a in (
    ("taskbar_end_task", "End task in the taskbar right-click menu", ADV + r"\TaskbarDeveloperSettings", "TaskbarEndTask", 1, 0, 0),
    ("taskbar_last_active_click", "Clicking a taskbar icon opens its last used window", ADV, "LastActiveClick", 1, 0, 0),
    ("taskbar_labels", "Taskbar buttons with names, never grouped", ADV, "TaskbarGlomLevel", 2, 0, 0),
    ("taskbar_small_buttons", "Smaller taskbar buttons", ADV, "IconSizePreference", 0, 2, 2),
    ("taskbar_badges", "Unread counts on taskbar icons", ADV, "TaskbarBadges", 1, 0, 1),
    ("taskbar_flashing", "Taskbar icons flash for attention", ADV, "TaskbarFlashing", 1, 0, 1),
    ("taskbar_accent_colour", "Accent colour on the taskbar and Start", CV + r"\Themes\Personalize", "ColorPrevalence", 1, 0, 0),
    ("taskbar_battery_percent", "Battery percentage in the corner of the taskbar", ADV, "IsBatteryPercentageEnabled", 1, 0, 0),
    ("show_desktop_corner", "Far corner of the taskbar shows the desktop", ADV, "TaskbarSd", 1, 0, 1),
    ("explorer_recent_files", "Recent files in File Explorer", CV + r"\Explorer", "ShowRecent", 1, 0, 1),
    ("explorer_frequent_folders", "Often used folders in File Explorer", CV + r"\Explorer", "ShowFrequent", 1, 0, 1),
    ("explorer_cloud_files", "Office.com files in File Explorer", CV + r"\Explorer", "ShowCloudFilesInQuickAccess", 1, 0, 1),
    ("explorer_full_path", "Full folder path in the title of File Explorer", CV + r"\Explorer\CabinetState", "FullPath", 1, 0, 0),
    ("explorer_status_bar", "Status bar at the bottom of File Explorer", ADV, "ShowStatusBar", 1, 0, 1),
    ("explorer_separate_process", "Each folder window in its own process, so one crash does not close all", ADV, "SeparateProcess", 1, 0, 0),
    ("explorer_coloured_files", "Compressed and encrypted files in colour", ADV, "ShowEncryptCompressedColor", 1, 0, 0),
    ("explorer_sync_ads", "OneDrive adverts in File Explorer", ADV, "ShowSyncProviderNotifications", 1, 0, 1),
    ("explorer_folder_sizes_in_tips", "Folder size when pointing at a folder", ADV, "FolderContentsInfoTip", 1, 0, 1),
    ("explorer_opens_to_current_folder", "Folder list on the left follows the open folder", ADV, "NavPaneExpandToCurrentFolder", 1, 0, 0),
    ("explorer_system_files", "Protected system files in File Explorer", ADV, "ShowSuperHidden", 1, 0, 0),
    ("explorer_preview_handlers", "Preview pane handlers in File Explorer", ADV, "ShowPreviewHandlers", 1, 0, 1),
    ("desktop_icons", "Icons on the desktop", ADV, "HideIcons", 0, 1, 0, RE),
    ("snap_flyout", "Snap layouts when pointing at the maximise button", ADV, "EnableSnapAssistFlyout", 1, 0, 1),
    ("snap_groups", "Snap groups in Alt+Tab and the taskbar", ADV, "EnableTaskGroups", 1, 0, 1),
    ("snap_bar", "Snap layouts at the top when dragging a window", ADV, "EnableSnapBar", 1, 0, 1),
    ("alt_tab_browser_tabs", "Browser tabs in Alt+Tab", ADV, "MultiTaskingAltTabFilter", 0, 3, 3),
    ("app_launch_tracking", "Windows keeps track of the apps you start", ADV, "Start_TrackProgs", 1, 0, 1),
    ("start_account_notices", "Microsoft account notices in Start", ADV, "Start_AccountNotifications", 1, 0, 1),
    ("startup_delay_off", "Start-up apps start at once instead of waiting", CV + r"\Explorer\Serialize", "StartupDelayInMSec", 0, 10000, 10000),
    ("scrollbars_always", "Scroll bars always visible", r"Control Panel\Accessibility", "DynamicScrollbars", 0, 1, 1),
    ("autoplay", "AutoPlay when a disk or phone is plugged in", CV + r"\Explorer\AutoplayHandlers", "DisableAutoplay", 0, 1, 0),
    ("online_speech_recognition", "Voice data sent to Microsoft for speech recognition", r"Software\Microsoft\Speech_OneCore\Settings\OnlineSpeechPrivacy", "HasAccepted", 1, 0, 0),
    ("typing_personalisation", "Windows learns from what you type and write", r"Software\Microsoft\InputPersonalization", "RestrictImplicitTextCollection", 0, 1, 0),
    ("feedback_requests", "Windows asks for feedback", r"Software\Microsoft\Siuf\Rules", "NumberOfSIUFInPeriod", 1, 0, 1),
    ("search_highlights", "Pictures and trends in the search box", CV + r"\SearchSettings", "IsDynamicSearchBoxEnabled", 1, 0, 1),
    ("search_history_device", "Search history kept on this device", CV + r"\SearchSettings", "IsDeviceSearchHistoryEnabled", 1, 0, 1),
    ("search_cloud_content", "Cloud content in Windows search", CV + r"\SearchSettings", "IsMSACloudSearchEnabled", 1, 0, 1),
    ("welcome_after_updates", "Welcome screen after Windows updates", CV + r"\ContentDeliveryManager", "SubscribedContent-310093Enabled", 1, 0, 1),
    ("apps_installed_silently", "Suggested apps installed without asking", CV + r"\ContentDeliveryManager", "SilentInstalledAppsEnabled", 1, 0, 1),
    ("finish_setup_nags", "'Finish setting up your PC' reminders", CV + r"\UserProfileEngagement", "ScoobeSystemSettingEnabled", 1, 0, 1),
    ("wallpaper_full_quality", "Wallpaper kept at full quality instead of squeezed", DESK, "JPEGImportQuality", 100, 85, 85),
    ("game_recording", "Background recording of games", r"System\GameConfigStore", "GameDVR_Enabled", 1, 0, 1),
    ("reopen_apps_after_restart", "Windows opens your last apps after a restart", r"Software\Microsoft\Windows NT\CurrentVersion\Winlogon", "RestartApps", 1, 0, 0),
    ("default_printer_by_windows", "Windows changes the default printer by itself", r"Software\Microsoft\Windows NT\CurrentVersion\Windows", "LegacyDefaultPrinterMode", 0, 1, 0),
    ("colour_filter", "Colour filter for the whole screen (greyscale by default)", r"Software\Microsoft\ColorFiltering", "Active", 1, 0, 0, RE),
):
    switch(*a)


@cap("Right-click menu like Windows 10 (all items at once, no 'Show more options'): turn it on or off, or see how it is set.", ": o", _tier="instant")
def classic_right_click_menu(state: str = ""):
    import winreg as w
    k = r"Software\Classes\CLSID\{86ca1aa0-34aa-4e8b-a509-50c905bae2a2}"
    if state.lower() in ("on", "yes", "true"):
        with w.CreateKeyEx(w.HKEY_CURRENT_USER, k + r"\InprocServer32", 0, w.KEY_SET_VALUE) as h:
            w.SetValueEx(h, "", 0, w.REG_SZ, "")
        return "right-click menu like Windows 10: on (restart Explorer to see it)"
    if state.lower() in ("off", "no", "false"):
        for x in (k + r"\InprocServer32", k):
            try:
                w.DeleteKey(w.HKEY_CURRENT_USER, x)
            except OSError:
                pass
        return "right-click menu like Windows 10: off (restart Explorer to see it)"
    try:
        w.CloseKey(w.OpenKey(w.HKEY_CURRENT_USER, k + r"\InprocServer32"))
        return "right-click menu like Windows 10: on"
    except OSError:
        return "right-click menu like Windows 10: off"


@cap("Mouse acceleration (pointer precision): turn it on or off, or see how it is set. Off suits games.", ": o", _tier="instant")
def mouse_acceleration(state: str = ""):
    k = r"Control Panel\Mouse"
    s = state.lower()
    if s in ("on", "off"):
        for n, v in zip(("MouseSpeed", "MouseThreshold1", "MouseThreshold2"), ("1", "6", "10") if s == "on" else ("0", "0", "0")):
            reg(k, n, v)
        import ctypes
        a = (ctypes.c_int * 3)(*((6, 10, 1) if s == "on" else (0, 0, 0)))
        ctypes.windll.user32.SystemParametersInfoW(4, 0, a, 3)
    return "mouse acceleration: " + ("on" if str(reg(k, "MouseSpeed", default="1")) != "0" else "off")


@cap("How fast menus open: give milliseconds (0 is at once, 400 is normal), or nothing to see it.", "ms", _tier="instant")
def menu_speed(milliseconds: int = -1):
    if milliseconds >= 0:
        reg(DESK, "MenuShowDelay", str(min(4000, milliseconds)))
    return f"menus open after {reg(DESK, 'MenuShowDelay', default='400')} ms" + ("; from the next sign-in" if milliseconds >= 0 else "")


@cap("Which private things Windows is set to collect or show you, in one list, with the switch that turns each off.", "advertising", )
def privacy_report():
    from .windows import SWITCHES
    o = []
    for n in ("advertising_id", "tailored_experiences", "app_launch_tracking", "online_speech_recognition", "typing_personalisation", "feedback_requests", "search_history_device", "search_cloud_content",
              "web_results_in_start", "suggested_apps", "settings_suggestions", "apps_installed_silently", "explorer_sync_ads", "lock_screen_tips", "finish_setup_nags", "search_highlights"):
        if n in SWITCHES:
            t = SWITCHES[n]()
            o.append(("ON   " if t.endswith(": on") else "off  ") + n)
    return f"{sum(x.startswith('ON') for x in o)} of {len(o)} are on\n" + "\n".join(sorted(o)) + "\nturn all of them off with privacy_tighten"


@cap("Turn off every private-data and advert setting that privacy_report lists, and note what was changed so privacy_undo can put it back.", None, **W)
def privacy_tighten():
    from . import trackers as T
    from .windows import SWITCHES
    was = [x.split()[1] for x in privacy_report().splitlines() if x.startswith("ON ")]
    for n in was:
        SWITCHES[n]("off")
    if was:
        T.put("privacy-changes", names=was)
    return "turned off: " + ", ".join(was) if was else "they were all off already"


@cap("Put back what privacy_tighten changed last.", "nothing", **W)
def privacy_undo():
    from . import trackers as T
    from .windows import SWITCHES
    r = T.rows("privacy-changes")
    if not r:
        return "nothing to put back"
    for n in r[-1]["names"]:
        SWITCHES[n]("on")
    T.edit("privacy-changes", r[-1]["id"], lambda x: None)
    return "turned back on: " + ", ".join(r[-1]["names"])


# --- programs -------------------------------------------------------------------------------------

UN = r"Software\Microsoft\Windows\CurrentVersion\Uninstall"


def programs():
    import winreg as w
    o = {}
    for root, path in ((w.HKEY_LOCAL_MACHINE, UN), (w.HKEY_LOCAL_MACHINE, UN.replace("Software", r"Software\WOW6432Node", 1)), (w.HKEY_CURRENT_USER, UN)):
        try:
            k = w.OpenKey(root, path)
        except OSError:
            continue
        for i in range(w.QueryInfoKey(k)[0]):
            try:
                with w.OpenKey(k, w.EnumKey(k, i)) as s:
                    d = {}
                    for j in range(w.QueryInfoKey(s)[1]):
                        n, v, _t = w.EnumValue(s, j)
                        d[n] = v
            except OSError:
                continue
            if d.get("DisplayName") and not d.get("SystemComponent") and not d.get("ParentKeyName"):
                o.setdefault((d["DisplayName"], d.get("DisplayVersion")), d)
    return list(o.values())


@cap("Installed programs by size, biggest first, with the day each was installed.", HAS)
def programs_by_size(count: int = 25):
    r = sorted(programs(), key=lambda d: -(d.get("EstimatedSize") or 0))
    f = lambda s: f"{s[6:8]}/{s[4:6]}/{s[:4]}" if re.fullmatch(r"\d{8}", str(s)) else ""
    return "\n".join(f"{size((d.get('EstimatedSize') or 0) * 1024):>9}  {f(d.get('InstallDate')):10}  {d['DisplayName'][:60]}" for d in r[:count]) + f"\n{len(r)} programs"


@cap("Programs installed in the last days, newest first. Good for finding what broke the PC.", HAS)
def programs_new(days: int = 30):
    n = datetime.now()
    r = []
    for d in programs():
        s = str(d.get("InstallDate") or "")
        if re.fullmatch(r"\d{8}", s):
            try:
                t = datetime.strptime(s, "%Y%m%d")
            except ValueError:
                continue
            if (n - t).days <= days:
                r.append((t, d["DisplayName"], d.get("Publisher", "")))
    return "\n".join(f"{t:%d %b %Y}  {a}  ({b})" for t, a, b in sorted(r, reverse=True)[:60]) or f"nothing was installed in the last {days} days"


@cap("Open a program's own uninstaller. It asks you to confirm in its own window.", None, name="", **E)
def program_uninstall(name: str):
    import subprocess
    m = [d for d in programs() if name.lower() in d["DisplayName"].lower() and d.get("UninstallString")]
    if len(m) != 1:
        raise Bad("which one: " + "; ".join(d["DisplayName"] for d in m[:10]) if m else f"no installed program is called {name}")
    subprocess.Popen(m[0]["UninstallString"], shell=False, creationflags=0x10)
    return f"the uninstaller of {m[0]['DisplayName']} is open; finish it there, then run uninstall_leftovers"


@cap("Folders left behind by programs that are gone: in Program Files, ProgramData and AppData, with size and age. Only a guess; look before deleting.", HAS, seconds=6)
def uninstall_leftovers(seconds: int = 25):
    from .filecare import total
    have = " ".join(f"{d['DisplayName']} {d.get('Publisher', '')} {d.get('InstallLocation', '')}" for d in programs()).lower()
    try:
        have += " " + ps("(Get-AppxPackage | %{$_.Name}) -join ' '").lower()
    except Bad:
        pass
    import psutil
    have += " " + " ".join((p.info["name"] or "").lower() for p in psutil.process_iter(["name"]))
    keep = "microsoft windows common files packages temp programs intel nvidia amd realtek google mozilla package cache internet explorer usoshared usoprivate ssh regid softwaredistribution connecteddevicesplatform virtualstore comms d3dscache pip npm cache crashdumps history history python peerdistrepub placeholdertilelogofolder publishers elevateddiagnostics diagnostics".split()
    end, o = time.time() + max(4, min(seconds, 90)), []
    for v in ("%ProgramFiles%", "%ProgramFiles(x86)%", "%ProgramData%", "%LOCALAPPDATA%", "%APPDATA%"):
        d = Path(os.path.expandvars(v))
        try:
            subs = [x for x in d.iterdir() if x.is_dir()]
        except OSError:
            continue
        for x in subs:
            w = [k for k in re.findall(r"[a-z0-9]{3,}", re.sub(r"([a-z])([A-Z])", r"\1 \2", x.name).lower())]
            if not w or any(k in have for k in w + [re.sub(r"\W", "", x.name.lower())]) or any(k in keep for k in w) or x.name.startswith("."):
                continue
            try:
                age = (time.time() - max([x.stat().st_mtime] + [y.stat().st_mtime for y in list(x.iterdir())[:50]])) / 86400
            except OSError:
                continue
            if age > 30 and time.time() < end:
                o.append((total(x, min(end, time.time() + 2))[0], age, x))
    return "\n".join(f"{size(t):>9}  {a:5.0f} days  {p}" for t, a, p in sorted(o, reverse=True)[:40]) or "no leftovers found"


@cap("Apps that came with Windows or the Store and can be removed, with size-free names to use in store_app_remove.", HAS)
def store_apps():
    r = rows("Get-AppxPackage | ?{!$_.IsFramework -and !$_.NonRemovable -and $_.SignatureKind -ne 'System'} | select Name,Version")
    return "\n".join(sorted(f"{x['Name']}" for x in r)) or "none can be removed"


@cap("Remove a Store or built-in app for this user. It can be installed again from the Microsoft Store.", None, name="", **E)
def store_app_remove(name: str):
    if len(name.strip()) < 4:
        raise Bad("give the app's name from store_apps")
    m = rows(f"Get-AppxPackage | ?{{!$_.IsFramework -and !$_.NonRemovable -and $_.Name -like ('*'+{q(name.strip())}+'*')}} | select Name,PackageFullName")
    if len(m) != 1:
        raise Bad("which one: " + ", ".join(x["Name"] for x in m[:10]) if m else f"no removable app is called {name}")
    ps(f"Remove-AppxPackage -Package {q(m[0]['PackageFullName'])} -ErrorAction Stop", 120)
    return f"removed {m[0]['Name']}"


@cap("Programs you have not opened for a long time, from Windows' own start records.", HAS)
def programs_unused(days: int = 90):
    import codecs
    import struct
    import winreg as w
    o = {}
    b = CV + r"\Explorer\UserAssist"
    try:
        k = w.OpenKey(w.HKEY_CURRENT_USER, b)
    except OSError:
        raise Bad("Windows is not keeping start records on this PC") from None
    for i in range(w.QueryInfoKey(k)[0]):
        try:
            c = w.OpenKey(w.HKEY_CURRENT_USER, f"{b}\\{w.EnumKey(k, i)}\\Count")
        except OSError:
            continue
        for j in range(w.QueryInfoKey(c)[1]):
            n, v, _t = w.EnumValue(c, j)
            n = codecs.decode(n, "rot13")
            if isinstance(v, bytes) and len(v) >= 68 and n.lower().endswith((".exe", ".lnk")):
                t = struct.unpack_from("<Q", v, 60)[0]
                if t:
                    s = re.sub(r"\.(exe|lnk)$", "", n.split("\\")[-1], flags=re.I)
                    o[s] = max(o.get(s, 0), t / 1e7 - 11644473600)
    r = sorted((t, s) for s, t in o.items() if time.time() - t > days * 86400)
    return "\n".join(f"{datetime.fromtimestamp(t):%d %b %Y}  {s}" for t, s in r[:50]) or f"every program on record was opened in the last {days} days"


# --- what starts by itself ------------------------------------------------------------------------------

RUN = CV + r"\Run"


@cap("Make a program or script start when you sign in.", "will start", name="jan-check", command="cmd /c exit", **W)
def startup_add(name: str, command: str):
    if on():
        return f"{name} will start with Windows"
    reg(RUN, name, command)
    return f"{name} will start with Windows; startup_remove takes it off"


@cap("Stop a program from starting when you sign in (only entries of your own user).", "not in", name="jan-check-none", **W)
def startup_remove(name: str):
    import winreg as w
    with w.OpenKey(w.HKEY_CURRENT_USER, RUN, 0, w.KEY_READ | w.KEY_SET_VALUE) as k:
        ns = [w.EnumValue(k, i)[0] for i in range(w.QueryInfoKey(k)[1])]
        m = [n for n in ns if name.lower() in n.lower()]
        if len(m) != 1:
            return f"{name} is not in your start-up list; there: {', '.join(ns) or 'nothing'}" if not m else f"which one: {', '.join(m)}"
        old = w.QueryValueEx(k, m[0])[0]
        w.DeleteValue(k, m[0])
    return f"{m[0]} no longer starts with Windows. It was: {old}"


@cap("Background services that do not belong to Windows, with their state and the company behind them.", HAS)
def services_not_windows():
    r = rows("Get-CimInstance Win32_Service | ?{$_.PathName -and $_.PathName -notmatch 'svchost|\\\\Windows\\\\'} | select DisplayName,State,StartMode,PathName")
    return "\n".join(sorted(f"{x['State']:8} {x['StartMode']:8} {x['DisplayName']}  ({Path(re.sub(r'^.?([A-Z]:.*?exe).*', r'\\1', x['PathName'], flags=re.I)).parent.name})" for x in r)) or "there are none"


@cap("Scheduled tasks that do not belong to Windows: what each runs, when it last ran and whether it failed.", HAS)
def tasks_not_windows():
    r = rows("Get-ScheduledTask | ?{$_.TaskPath -notlike '\\Microsoft*' -and $_.State -ne 'Disabled'} | %{$i=$_|Get-ScheduledTaskInfo -EA SilentlyContinue;[pscustomobject]@{n=$_.TaskName;c=($_.Actions|%{$_.Execute}) -join '; ';l=\"$($i.LastRunTime)\";r=$i.LastTaskResult}}", 60)
    return "\n".join(f"{x['n']}: {(x['c'] or 'a Windows component')[:90]}; last {x['l'] or 'never'}" + (f", ended with code {x['r']}" if x["r"] not in (0, None, 267009, 267011) else "") for x in r) or "there are none"


@cap("Extra items that programs added to the right-click menu of files and folders, so you can see who put them there.", HAS)
def right_click_items():
    import winreg as w
    o = []
    for where, n in ((r"*\shell", "files"), (r"*\shellex\ContextMenuHandlers", "files"), (r"Directory\shell", "folders"), (r"Directory\shellex\ContextMenuHandlers", "folders"),
                     (r"Directory\Background\shell", "empty space"), (r"Directory\Background\shellex\ContextMenuHandlers", "empty space")):
        try:
            with w.OpenKey(w.HKEY_CLASSES_ROOT, where) as k:
                for i in range(w.QueryInfoKey(k)[0]):
                    s = w.EnumKey(k, i)
                    t = ""
                    try:
                        t = w.QueryValue(w.HKEY_CLASSES_ROOT, f"{where}\\{s}\\command")
                    except OSError:
                        pass
                    o.append(f"{n}: {s}" + (f"  ->  {t[:90]}" if t else ""))
        except OSError:
            continue
    return "\n".join(o) or "nothing extra"


@cap("Add your own item to the right-click menu of files, folders or empty space: a name and the command to run, with %1 for the thing clicked.", "added", name="jan-check", command="notepad %1", _=None, **W)
def right_click_add(name: str, command: str, on_: str = "files", _=None):
    import winreg as w
    k = {"files": "*", "folders": "Directory", "empty space": r"Directory\Background"}.get(on_)
    if not k:
        raise Bad("on_ is files, folders or empty space")
    if on():
        return "added (check)"
    n = re.sub(r"[\\/]", "-", name)
    if "%1" not in command and "%V" not in command and k != r"Directory\Background":
        command += ' "%1"'
    with w.CreateKey(w.HKEY_CURRENT_USER, rf"Software\Classes\{k}\shell\Jan {n}") as h:
        w.SetValueEx(h, "", 0, w.REG_SZ, name)
        with w.CreateKey(h, "command") as c:
            w.SetValueEx(c, "", 0, w.REG_SZ, re.sub(r'(?<!")%1(?!")', '"%1"', command))
    return f"added {name}; it is under 'Show more options' in Windows 11"


@cap("Remove a right-click item that was added with right_click_add.", "no item", name="jan-check-none", **W)
def right_click_remove(name: str):
    import winreg as w
    d = []
    for k in ("*", "Directory", r"Directory\Background"):
        for x in (rf"Software\Classes\{k}\shell\Jan {name}\command", rf"Software\Classes\{k}\shell\Jan {name}"):
            try:
                w.DeleteKey(w.HKEY_CURRENT_USER, x)
                d.append(k)
            except OSError:
                pass
    return f"removed {name}" if d else f"no item called {name} was added by Jan"


def browsers():
    L, A = os.environ.get("LOCALAPPDATA", ""), os.environ.get("APPDATA", "")
    for n, d in (("Chrome", rf"{L}\Google\Chrome\User Data"), ("Edge", rf"{L}\Microsoft\Edge\User Data"), ("Brave", rf"{L}\BraveSoftware\Brave-Browser\User Data"), ("Vivaldi", rf"{L}\Vivaldi\User Data"), ("Opera", rf"{A}\Opera Software\Opera Stable")):
        for p in [Path(d)] + (sorted(Path(d).glob("Profile *")) + [Path(d) / "Default"] if Path(d).is_dir() else []):
            if (p / "Preferences").exists():
                yield n, p


@cap("Every extension in your browsers with what it is allowed to do, riskiest first (those that can read all sites).", HAS)
def browser_extensions():
    o = []
    for b, p in browsers():
        for m in (p / "Extensions").glob("*/*/manifest.json"):
            try:
                j = json.loads(m.read_text(encoding="utf-8-sig"))
                n = j.get("name", "?")
                if n.startswith("__MSG_"):
                    lc = m.parent / "_locales" / j.get("default_locale", "en") / "messages.json"
                    n = next((v["message"] for k, v in json.loads(lc.read_text(encoding="utf-8-sig")).items() if k.lower() == n[6:-2].lower()), m.parent.parent.name)
            except (OSError, ValueError, KeyError):
                continue
            pm = [x for x in j.get("permissions", []) + j.get("host_permissions", []) if isinstance(x, str)]
            pm += [x for c in j.get("content_scripts", []) for x in c.get("matches", [])]
            every = any(x in ("<all_urls>", "*://*/*", "http://*/*", "https://*/*") for x in pm)
            risky = [x for x in ("cookies", "history", "webRequest", "clipboardRead", "nativeMessaging", "debugger", "proxy", "downloads", "management", "tabs") if x in pm]
            o.append((-(3 * every + len(risky)), f"{b}: {n} {j.get('version', '')}" + (" - reads every site" if every else "") + (f"; can use {', '.join(risky)}" if risky else "")))
    return "\n".join(x[1] for x in sorted(set(o))) or "no extensions found"


@cap("Dead entries in your PATH: folders that no longer exist or are listed twice. fix=true removes them from your own PATH and keeps a copy.", HAS, **W)
def path_cleanup(fix: bool = False):
    import winreg as w
    with w.OpenKey(w.HKEY_CURRENT_USER, "Environment") as k:
        try:
            v, t = w.QueryValueEx(k, "Path")
        except OSError:
            return "your user has no PATH of its own"
    good, bad, seen = [], [], set()
    for x in v.split(";"):
        if not x.strip():
            continue
        r = os.path.expandvars(x.strip()).rstrip("\\").lower()
        (bad if r in seen or not os.path.isdir(r) else good).append(x)
        seen.add(r)
    if not bad:
        return f"all {len(good)} folders in your PATH exist, none twice"
    if fix and not on():
        from .filecare import state
        state(f"path-before-{int(time.time())}.txt").write_text(v, encoding="utf-8")
        with w.OpenKey(w.HKEY_CURRENT_USER, "Environment", 0, w.KEY_SET_VALUE) as k:
            w.SetValueEx(k, "Path", 0, t, ";".join(good))
        ready()
        return "removed: " + "; ".join(bad) + "\nthe old PATH is kept in Jan's state folder"
    return "dead or repeated:\n" + "\n".join(bad)


@cap("Read a .reg file in plain words before you run it: what it adds, changes and deletes, and which lines are risky.", "deletes", path=lambda: REG())
def reg_file_explain(path: str):
    from .files import P
    b = P(path).read_bytes()
    t = b.decode("utf-16") if b[:2] in (b"\xff\xfe", b"\xfe\xff") else b.decode("utf-8-sig", "replace")
    o, k = [], ""
    for ln in re.sub(r"\\\r?\n\s*", "", t).splitlines():
        ln = ln.strip()
        if m := re.fullmatch(r"\[(-?)(.+)\]", ln):
            k = m[2]
            if m[1]:
                o.append(f"deletes the whole key {k}")
        elif m := re.match(r'(@|"(?:[^"\\]|\\.)*")\s*=\s*(.*)', ln):
            n = "(default)" if m[1] == "@" else m[1].strip('"')
            v = m[2]
            now = ""
            if k.startswith("HKEY_CURRENT_USER"):
                c = reg(k.partition("\\")[2], "" if n == "(default)" else n)
                now = f" (now {c})" if c is not None else " (new)"
            v = str(int(v[6:], 16)) if re.fullmatch(r"dword:[0-9a-fA-F]{1,8}", v) else v
            o.append(f"deletes {n} from {k}" if v == "-" else f"sets {n} = {v[:80]} in {k}{now}")
    r = [x for x in o if re.search(r"(?i)\\Run\b|\\RunOnce|Winlogon|Image File Execution|Policies\\.*Defender|DisableAntiSpyware|\\shell\\open\\command|EnableLUA", x)]
    return "\n".join(o[:80]) + ("\nLOOK HARD AT:\n" + "\n".join(r) if r else "") or "it does nothing"


def REG():
    from .fixtures import room
    p = room() / "a.reg"
    p.write_text('Windows Registry Editor Version 5.00\n\n[HKEY_CURRENT_USER\\Software\\JanCheck]\n"A"=dword:00000005\n"B"=-\n', encoding="utf-8")
    return str(p)


@cap("Save a branch of the registry to a .reg file before changing it. Double-click that file to undo.", "saved", key=r"HKEY_CURRENT_USER\Environment", to=lambda: str(__import__("pathlib").Path(REG()).with_name("env.reg")), **W)
def registry_backup(key: str, to: str = ""):
    d = Path(to).expanduser() if to else Path.home() / "Documents" / f"registry {re.sub(r'[^A-Za-z0-9]+', '-', key)[-40:]} {datetime.now():%Y-%m-%d %H%M}.reg"
    exe("reg", "export", key, str(d), "/y")
    if not d.exists():
        raise Bad(f"there is no registry key {key}")
    return f"saved {size(d.stat().st_size)} -> {d}"


@cap("Save all your environment variables to a file, or compare them with a saved file (compare_with) to see what changed.", "variables", to=lambda: str(__import__("pathlib").Path(REG()).with_name("env.json")), **W)
def environment_backup(to: str = "", compare_with: str = ""):
    import winreg as w
    v = {}
    with w.OpenKey(w.HKEY_CURRENT_USER, "Environment") as k:
        for i in range(w.QueryInfoKey(k)[1]):
            n, x, _t = w.EnumValue(k, i)
            v[n] = x
    if compare_with:
        a = json.loads(Path(compare_with).read_text(encoding="utf-8"))
        return "\n".join([f"added {n}" for n in v if n not in a] + [f"changed {n}" for n in v if n in a and a[n] != v[n]] + [f"removed {n}" for n in a if n not in v]) or "nothing has changed"
    d = Path(to).expanduser() if to else Path.home() / "Documents" / f"environment {datetime.now():%Y-%m-%d}.json"
    d.write_text(json.dumps(v, indent=1), encoding="utf-8")
    return f"{len(v)} variables saved -> {d}. It can hold keys, so keep it private"


@cap("How long Windows took to start on recent days, and what it says slowed it down.", HAS)
def boot_times():
    try:
        r = rows("Get-WinEvent -FilterHashtable @{LogName='Microsoft-Windows-Diagnostics-Performance/Operational';Id=100} -MaxEvents 10 -EA Stop | %{$x=[xml]$_.ToXml();[pscustomobject]@{t=\"$($_.TimeCreated)\";ms=($x.Event.EventData.Data|?{$_.Name -eq 'BootTime'}).'#text'}}")
        if r:
            return "\n".join(f"{x['t']}: {int(x['ms']) / 1000:.0f} s" for x in r)
    except Bad:
        pass
    r = rows("Get-WinEvent -FilterHashtable @{LogName='System';ProviderName='Microsoft-Windows-Kernel-Boot';Id=27} -MaxEvents 10 -EA SilentlyContinue | %{[pscustomobject]@{t=\"$($_.TimeCreated)\"}}")
    return "Windows keeps start-up times where only an administrator can read them. Recent starts:\n" + "\n".join(x["t"] for x in r) if r else "no records of start-up times"


@cap("What happened on this PC around a time (such as 15:30 or 2026-12-23 15:30): errors, installs, sleep, sign-ins, crashes, in order.", HAS, when="12:00")
def pc_timeline(when: str = "", minutes: int = 15):
    n = datetime.now()
    t = n
    for f in ("%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M", "%H:%M", "%I:%M %p", "%I %p", "%I%p"):
        try:
            t = datetime.strptime(when.strip(), f)
            t = t if t.year > 1900 else n.replace(hour=t.hour, minute=t.minute)
            break
        except ValueError:
            continue
    else:
        if when.strip():
            raise Bad("write the time like 15:30 or 2026-12-23 15:30")
    m = max(1, min(minutes, 240))
    r = rows(f"Get-WinEvent -FilterHashtable @{{LogName='System','Application';StartTime=([datetime]'{t:%Y-%m-%d %H:%M}').AddMinutes(-{m});EndTime=([datetime]'{t:%Y-%m-%d %H:%M}').AddMinutes({m})}} -MaxEvents 300 -EA SilentlyContinue | select @{{n='t';e={{$_.TimeCreated.ToString('HH:mm:ss')}}}},LevelDisplayName,ProviderName,@{{n='m';e={{($_.Message -split \"`n\")[0]}}}}")
    o, last = [], ""
    for x in reversed(r):
        s = f"{x['ProviderName'].replace('Microsoft-Windows-', '')}: {(x['m'] or '')[:130].strip()}"
        if s != last:
            o.append(f"{x['t']} {'! ' if x['LevelDisplayName'] in ('Error', 'Critical') else '  '}{s}")
        last = s
    return "\n".join(o[-70:]) or f"nothing was logged within {m} minutes of {t:%H:%M}"


@cap("USB sticks and drives that have ever been plugged into this PC.", HAS)
def usb_history():
    r = rows("Get-ChildItem 'HKLM:\\SYSTEM\\CurrentControlSet\\Enum\\USBSTOR' -EA SilentlyContinue | %{Get-ChildItem $_.PSPath} | %{(Get-ItemProperty $_.PSPath).FriendlyName} | sort -Unique | %{[pscustomobject]@{n=$_}}")
    return "\n".join(x["n"] for x in r) or "no USB drives on record"


@cap("How a battery has worn since new, from Windows' own report: design size, size now, and how long it lasts on a charge lately.", HAS)
def battery_wear():
    from .fixtures import room
    p = room() / "battery.xml"
    exe("powercfg", "/batteryreport", "/xml", "/output", str(p), timeout=30)
    if not p.exists():
        raise Bad("this PC has no battery, or Windows would not report on it")
    t = p.read_text(encoding="utf-8", errors="replace")
    g = lambda n: int((re.search(rf"<{n}>(\d+)<", t) or [0, 0])[1])
    a, b = g("DesignCapacity"), g("FullChargeCapacity")
    if not a:
        raise Bad("this PC has no battery")
    h = re.findall(r'FullChargeCapacity="(\d+)"[^>]*?', t)
    return f"made for {a / 1000:.1f} Wh, holds {b / 1000:.1f} Wh now: {b / a * 100:.0f}% of new" + (f"\n{g('CycleCount')} charge cycles" if g("CycleCount") else "") + (f"\nearliest on record {int(h[0]) / 1000:.1f} Wh" if h else "")
