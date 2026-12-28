# Jan

A personal assistant for Windows that you type or talk to. It controls the PC, does work in the background, runs tasks on a schedule, and keeps its own notebook as memory. It works with many AI models, also with ones on your own computer.

> **Early version.** It was made for one laptop first. Expect rough edges.

## What it can do

- **Control the PC:** open programs, click, type, read the screen, manage files
- **Browse** in its own browser, and collect facts from pages
- **Schedule:** "every day at 7 am tell me the news", also from Telegram
- **Hand big jobs** to Claude Code, Codex, Antigravity or other coding agents, and report back
- **Make videos by code:** reels, story series, explainers and song films, planned, spoken, rendered, checked and posted on a schedule. See [the video engine](docs/VIDEO.md)
- **Study help, notes, reminders,** and about 3,000 written skills
- **Understands** English, Hindi and Hinglish

## Start

You need Windows 10 or 11 and Python 3.12.

```powershell
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
.\.venv\Scripts\python.exe -m assistant setup     # name, AI model, permissions
powershell -ExecutionPolicy Bypass -File scripts\video-setup.ps1   # voices, hearing, video skills (about 900 MB)
.\.venv\Scripts\python.exe -m assistant doctor    # says what is missing
.\.venv\Scripts\python.exe -m assistant gui       # the window
```

Speech models and voices are not in this repository, because they are large: `video-setup.ps1` fetches them.

**No keys are included.** Use your own AI key in `setup`, and connect your own accounts on the Schedule page.

## Before you use it

This program can click, type, delete files and run commands. Keep approvals on until you trust it, and read [SECURITY.md](SECURITY.md).

Your keys, notes and logs stay on your PC, in `config/`, `vault/`, `state/` and `logs/`. Git ignores these folders. Text you send to an online AI model goes to that model's company.

## More

- [How it is built](docs/DESIGN.md)
- [The video engine](docs/VIDEO.md)
- [Other people's work in it](THIRD-PARTY.md)

Licence: [AGPL-3.0](LICENSE)
