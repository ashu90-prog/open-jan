"""Run at login, without a scheduled task or a service.

A Run-key entry in HKCU is the lightest mechanism that works for a user-level
app: no admin rights, no service account, and it starts after the desktop
session exists -- which matters, because this program needs a desktop to
control one.

Deliberately NOT a Windows service: a service runs in session 0, with no access
to the interactive desktop, so SendInput and UI Automation would both be
useless. "Background" here means the tray, not session 0.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE = "PersonalAssistant"


def _command() -> str:
    if getattr(sys, "frozen", False):
        return f'"{Path(sys.executable).with_name("assistant.exe")}" service'
    root = Path(__file__).resolve().parents[1]
    exe = root / "dist" / "assistant" / "assistant.exe"
    if exe.exists():
        return f'"{exe}" service'
    pyw = Path(sys.executable).with_name("pythonw.exe")
    runner = pyw if pyw.exists() else Path(sys.executable)
    return f'"{runner}" -m assistant service'


def autostart(state: str = "status") -> int:
    try:
        import winreg
    except ImportError:
        print("autostart is Windows-only")
        return 1

    if state == "on":
        cmd = _command()
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                            winreg.KEY_SET_VALUE) as k:
            winreg.SetValueEx(k, VALUE, 0, winreg.REG_SZ, cmd)
        print(f"Autostart enabled:\n  {cmd}")
        print("It starts in the tray at login. Ctrl+Space to ask, or open it "
              "from the tray icon.")
        return 0

    if state == "off":
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0,
                                winreg.KEY_SET_VALUE) as k:
                winreg.DeleteValue(k, VALUE)
            print("Autostart disabled.")
        except FileNotFoundError:
            print("Autostart was not enabled.")
        return 0

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            val, _ = winreg.QueryValueEx(k, VALUE)
        print(f"Autostart is ON:\n  {val}")
    except FileNotFoundError:
        print("Autostart is OFF. Enable with: assistant autostart on")
    return 0
