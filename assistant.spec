# PyInstaller spec for the assistant.
#
# One-folder, not one-file: a one-file build unpacks ~60 MB to a temp directory
# on every launch, which for a program meant to sit in the tray from login is
# both slow and pointless. The folder also lets config/, vault/ and workflows/
# live next to the exe where the owner can read and edit them -- which is the
# whole point of a markdown vault.
#
# Build:  .\.venv\Scripts\pyinstaller.exe assistant.spec --noconfirm

import sys
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, collect_data_files

ROOT = Path(SPECPATH)

datas = [
    (str(ROOT / "assistant" / "ui" / "web"), "assistant/ui/web"),
    (str(ROOT / "assistant" / "studio" / "cloud_worker.py"), "assistant/studio"),
    (str(ROOT / "assistant" / "studio" / "song_worker.py"), "assistant/studio"),
    (str(ROOT / "licenses"), "licenses"),
    # The OCR helper is a .ps1 run by path at runtime, so PyInstaller cannot
    # see it as an import and it must be shipped explicitly.
    (str(ROOT / "assistant" / "desktop" / "helpers"), "assistant/desktop/helpers"),
    (str(ROOT / "assistant" / "jobs"), "assistant/jobs"),
    (str(ROOT / "assistant" / "workbench"), "assistant/workbench"),
    (str(ROOT / "config" / "agents.yaml"), "config"),
    (str(ROOT / "config" / "presets"), "config/presets"),
]
# Without its pronunciation data the speaking voice ends the whole program, silently.
datas += collect_data_files("piper_tts")
datas += collect_data_files("webview", includes=["**/*.dll", "**/*.js", "**/*.html"])

hiddenimports = [
    # Imported lazily by name, so PyInstaller cannot see them statically.
    "assistant.brain.providers.openai_compat",
    "assistant.brain.providers.anthropic_p",
    "assistant.brain.providers.gemini",
    "assistant.brain.providers.cli_agent",
    "assistant.tools.builtin.browser",
    "assistant.tools.builtin.compute",
    "assistant.tools.builtin.missions_tools",
    "assistant.voice.stt", "assistant.voice.tts",
    "assistant.voice.wake", "assistant.voice.speaker_id",
    "clr_loader", "pythonnet",
]
# Vosk and the audio stack are loaded lazily by name, so PyInstaller cannot
# see them. Without these, listening silently fails in the built app with
# "No module named ..." -- which is exactly what the event log showed.
hiddenimports += ["vosk", "sounddevice", "soundfile", "numpy",
                  "assistant.desktop.fast_ui", "assistant.desktop.labels",
                  "assistant.desktop.ocr", "assistant.brain.persona",
                  "assistant.brain.deliberate", "assistant.memory.failures",
                  "terminator"]
try:
    datas += collect_data_files("vosk")
except Exception:
    pass
# The capability packs are imported by name, and a missing one would only show
# up as a feature that is not there.
hiddenimports += collect_submodules("assistant.caps") + collect_submodules("assistant.skills_sys")
hiddenimports += ["yaml", "openpyxl", "pypdf", "qrcode", "PIL.ImageDraw", "PIL.ImageFont",
                  "PIL.ImageOps", "PIL.ImageFilter", "PIL.ImageChops", "PIL.ImageEnhance",
                  "PIL.ImageSequence"]
# Used inside functions by the capability packs; playwright brings its own driver.
hiddenimports += ["av", "av.audio.resampler", "soundfile", "mss", "mss.windows", "pygments.lexers",
                  "sympy", "mpmath", "cryptography.fernet", "bs4", "certifi", "psutil",
                  "playwright.async_api", "win32api", "win32con"]
hiddenimports += collect_submodules("assistant.brain") + collect_submodules("assistant.kernel") + collect_submodules("assistant.missions")
hiddenimports += collect_submodules("assistant.studio") + collect_submodules("assistant.scheduler") + ["assistant.telegram"]
hiddenimports += collect_submodules("assistant.tools") + collect_submodules("pygments.lexers")
hiddenimports += collect_submodules("webview")
# Speech recognition and voice detection, with their own DLLs.
from PyInstaller.utils.hooks import collect_dynamic_libs
hiddenimports += ["sherpa_onnx", "assistant.voice.ears", "assistant.voice.manager"]
speech_dlls = collect_dynamic_libs("sherpa_onnx") + collect_dynamic_libs("pypdfium2_raw")   # the second draws PDF pages
datas += collect_data_files("pypdfium2") + collect_data_files("pypdfium2_raw")
hiddenimports += ["pypdfium2", "pypdfium2_raw", "comtypes.stream", "uiautomation"]
hiddenimports += collect_submodules("pystray")
# what plays on this PC (desktop/media.py)
hiddenimports += collect_submodules("winrt") + ["pycaw.pycaw", "winrt.windows.media.control", "winrt.windows.media", "winrt.windows.foundation",
                  "winrt.windows.foundation.collections", "winrt.windows.storage.streams"]

a = Analysis(
    ["run_assistant.py"],
    pathex=[str(ROOT)],
    binaries=speech_dlls,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    excludes=[
        # Keep the build small: these are optional and installed separately by
        # anyone who turns voice on.
        # faster-whisper stays excluded: ctranslate2 segfaults on this machine
        # and Vosk is the engine actually in use.
        # win32ui crashes the whole program if first loaded while other threads run.
        "win32ui", "dde",
        "torch", "tensorflow", "faster_whisper", "ctranslate2",
        "openwakeword", "resemblyzer",
        "matplotlib", "scipy", "pandas", "notebook", "IPython", "tkinter",
    ],
    noarchive=False,
)
pyz = PYZ(a.pure)

# TWO executables from one analysis, because one cannot do both jobs:
#
#   assistant.exe      console=False  -- the desktop app. No console window
#                                        flashing at login, lives in the tray.
#   assistant-cli.exe  console=True   -- the CLI. A windowed build has no
#                                        stdout, so `assistant doctor` or
#                                        `ask "..."` would print into the void.
#
# They share every byte of the bundle, so the second one costs ~1 MB.
exe_gui = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="assistant",
    debug=False, strip=False, upx=False,
    console=False,
    disable_windowed_traceback=False,
)
exe_cli = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="assistant-cli",
    debug=False, strip=False, upx=False,
    console=True,
)
coll = COLLECT(
    exe_gui, exe_cli, a.binaries, a.datas,
    strip=False, upx=False, name="assistant",
)
