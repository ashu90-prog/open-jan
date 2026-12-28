# Jan

Jan is a personal assistant that lives on your Windows PC. You type or talk to it in English, Hindi or Hinglish. It works the PC for you, finishes long jobs in the background, keeps to a schedule, makes videos, and gets to know how you work.

It is a program on your own computer, not a website. Its memory, notes and logs are files on your disk that you can open, change and delete.

> **Early version.** It was built for one laptop first. Expect rough edges.

**Contents:** [Try saying](#try-saying) · [How it adapts](#how-it-adapts) · [Controls your PC](#it-controls-your-pc) · [Talking](#talking-to-it) · [Big jobs](#big-jobs-in-the-background) · [Schedule](#schedule-and-automations) · [Telegram](#from-your-phone) · [Videos](#the-video-studio) · [Web and research](#web-and-research) · [Study](#study) · [Files and tools](#files-documents-and-everyday-tools) · [Memory](#memory-and-notes) · [AI models](#ai-models) · [Safety](#safety-and-privacy) · [Install](#install) · [Limits](#known-limits)

## Try saying

| You say | What happens |
|---|---|
| "Close Brave and open Spotify" | Done at once, without asking an AI model |
| "YouTube kholo" | The same, in Hinglish |
| "Play Believer on Spotify" | It plays the song, instead of only searching for it |
| "Find the export button" | It looks through every window, menu and scrolled-away part until it is found, or tells you where it looked |
| "Every day at 7 am tell me the news" | A scheduled task |
| "Tell me when my battery is below 20" | An automation |
| "Research which laptop is best for Blender under 80,000 and check the facts" | Works in the background and reports with sources |
| "Teach me refraction step by step" | A lesson that asks questions and waits for your answers |
| "Turn this chapter into a study pack" | Revision notes, memory cards and a quiz |
| "Make a 20 second video about why the sky is blue" | Planned, spoken, animated and checked |
| "Undo the last file change" | The old version comes back |

## How it adapts

Most assistants are the same on day 100 as on day 1. Jan changes with use.

- **It learns what worked.** A job that took several steps is kept as a recipe, and similar requests start from it. A plain PC job you repeat in the same words runs straight away, without an AI model. Anything that sends, pays or deletes is never stored this way.
- **It remembers what failed.** If a click or a route did not work in some program, Jan knows that next time and tries something else. Old failures fade, because programs change.
- **It learns about you.** It picks up lasting facts from normal talk, and only when it can quote your own words for them. Ask "what do you remember about me", or say "forget ...".
- **It learns your style.** Short or long answers, your own names for things, what you corrected. This is a plain text note that you can edit.
- **It chooses how to do each job.** It goes from the fastest way to the most thorough: a direct command first, then the list of buttons Windows provides, and only then a look at the screen with a vision model.
- **It changes models by itself.** When an AI service is down, slow or out of credit, the next one takes over. A model that cannot see is never sent a picture.
- **It picks the right tools.** Out of about 3,900 features it offers the model only the few that fit your request. That keeps it quick, and small models can cope.
- **It carries on after trouble.** Research, films and scheduled tasks are saved step by step, so a restart goes on where it stopped. A task missed because the PC was off is made up the same day.
- **Its videos improve.** Views, likes and your comments become rules for the next script. Each film tries out one new thing.
- **It can improve its own code.** Once a day it may look for one weak spot, let a coding agent fix it in a *copy*, and run the tests. It then tells you what changed, and **nothing is installed without your yes**. It may not touch the code for approvals or keys, and if the new version does not start, the old one comes back.

You can shape it too: name, tone (warm, playful or straight), voice, models, permissions, and your own skills and workflows.

## It controls your PC

- Open, close, move, hide and arrange windows, on several monitors
- Click, type, scroll and fill in forms, by button name instead of guessed positions
- Read the screen with the text recognition built into Windows
- **Works beside you.** It opens its things on its own screen and leaves your mouse alone where it can. If it needs the mouse, it shows a message, waits until your hands are off, and lets go when you touch anything.
- Volume, brightness, power, settings, clean-up, startup programs, disk space, network and health checks
- Music and videos: play, stop, next, in English and Hinglish
- **Stop it any time:** press `Esc` twice

## Talking to it

- **`Ctrl+Space`** opens a small ask bar over any program
- **Voice** is off until you switch it on. Then call it by its name. For a few seconds after a reply you do not need the name.
- Hearing and speaking can run offline on your PC. The speech models are loaded only when needed and freed again when it is quiet.
- **Speaker lock:** it can listen to your voice only, so the TV cannot give orders
- It learns the unusual names you use, so they are not written down wrongly
- Keep talking while it works: ask how a job is going, correct it, add the next job, or stop it
- After an answer it may offer one useful next step. A plain "yes" starts it.
- Answers can be tables, charts, pictures, videos and sound, not only text

## Big jobs in the background

- **Goals:** give it a big aim. It cuts it into steps, each with a clear "done when", and works through them.
- **A second check:** for hard jobs another model tests the result against what you asked for. What fails goes back to be repaired.
- **Coding agents:** it can start Claude Code, Codex, OpenCode, Antigravity or Gemini CLI, follow the work and report back. You install and sign in to them yourself.
- **A sealed workbench:** it can run Python on copies of your files, with no internet and no access to the PC
- **Workflows:** save a series of steps under a name and run it again
- **Google Colab:** run Python on Google's computers, in your own notebook

## Schedule and automations

- Tasks once, daily or on chosen days. The Schedule page shows what will happen next, what is running and how far it is.
- Automations: **when** a file appears, a program opens or closes, the battery is low, the disk is nearly full, a website goes down, the PC goes offline, or you have been away for a while, **then** say something, run a feature or workflow, or ask Jan
- A calendar, reminders, timers and to-do lists that need no account
- If a one-time film fails, it is tried again once. If it still fails, Jan says "did not work" and never calls it finished.

## From your phone

Connect your own Telegram bot on the Schedule page. Then you can:

- chat with Jan, and give it tasks
- get a screenshot, picture, video or file from your PC
- hear when a task starts and finishes

Only the one chat you paired is answered. Please read the Telegram note under [Safety](#safety-and-privacy) before you connect it.

## The video studio

Videos are made **purely from code**, without an AI video generator. Jan plans, a coding agent builds, and your graphics card renders.

- **Reels and story series** in parts, with a narrator, captions and sound
- **Explainers**
- **Song films:** it hears when every word is sung, and builds the words as big 3D blocks in a small world that the camera travels through
- **Long films**, made in parts and joined
- **Checks before you see it:** black or frozen pictures, sound, and the movement in song films
- **Free extra computers:** part of the pictures can be rendered on your own Kaggle or Colab account
- **Posting** to YouTube and Instagram at the hour you choose, through official ways only
- **"Where is my video?"** gives you the place on the PC and the links

It comes with 29 video skills for coding agents: Blender films, shaders, light, fog, water, maths animation, film directing, sound and more. How to set it up: [docs/VIDEO.md](docs/VIDEO.md).

## Web and research

- **Its own browser**, separate from yours, for reading pages and collecting facts
- **Deep research:** it searches, reads, calculates and keeps facts together with their quotes. A second mind then tries to break the answer. It goes on until the answer holds or nothing new turns up, and the report says which.
- **Website data as a table,** taken the way the page itself loads it
- Save pages, follow feeds, watch a page for changes, and check whether a site is up
- Live information from free public services

Jan does not get around logins, CAPTCHAs or blocks. When a site refuses, it says so.

## Study

- **Lessons** with one idea and one question at a time, followed by memory cards
- **Study pack, quiz page, mind map and audio lesson** from a chapter, PDF, web page or recording
- **Test papers** with a marking scheme, and marking of your answers, also from a photo of your handwriting
- **Photo of a question:** a hint, the full working, or the mistake in your own working
- **Exam pattern** from past papers, and a day-by-day study plan
- **Hundreds of formulas** in maths, physics, chemistry and money, worked out exactly with the steps shown (ICSE Class 10 first, then beyond)
- **Focus mode** that notices when you drift away

## Files, documents and everyday tools

About 3,900 features in all. Many are small and exact, such as the formulas, and need no AI model. Some of the groups:

| Group | Examples |
|---|---|
| Documents | Excel, Word, PowerPoint and PDF: make, merge, split, convert, search |
| Pictures, sound, video | crop, convert, cut, join, record the screen |
| Files | find doubles, sort folders, rename many, back up, check for damage |
| Data | clean tables, compare, statistics, charts |
| Development | git, tests, logs, ports, web requests, code search, starter code |
| Websites | speed, links, search engines, security headers |
| Security | find keys left in files, encrypt, make passphrases |
| Phone and PC | send files over your own Wi-Fi with a QR code, no app needed |
| Life | money, habits, recipes, travel, projects, contacts |
| Money in India | tax, GST, loans and savings sums |
| Fun | games, puzzles, ciphers |

There are also about 3,000 **skills**: written instructions for a kind of work. Jan loads one when it fits. To add your own, put a folder with a `SKILL.md` file into `skills/`.

The Features page in the window lists everything and has a search.

## Memory and notes

- The memory is a **notebook of plain text files** that also opens in Obsidian
- Jan searches it when needed, instead of loading everything, so it stays light
- It keeps coming events in mind and asks once how they went
- It has small, honest moods that come from real events. You can turn them off. They never change what it does for you.
- When it is idle, it gives memory back to Windows

## AI models

Choose one in `setup`, and more later on the Models page:

- **With a key:** Claude, OpenAI, Gemini, OpenRouter, Groq, DeepSeek
- **On your own PC:** Ollama, free and without a key
- **Any gateway** that speaks the OpenAI format, such as 9Router
- **Free services:** 16 are built in as backups, some without an account. Limits change often.

**Two minds:** with a 9Router gateway that has the matching model groups, a quick model talks to you while a stronger one thinks. With other set-ups one model does both.

Simple sums, dates, battery, time and many PC commands need no model at all.

## Safety and privacy

- **It asks first** before it changes files, runs commands, sends or deletes. Single small steps, like opening a program or pressing a button, run without asking.
- **The Auto button** switches the questions off. Use it only while you watch.
- **Telegram:** in this version "Always allow" for Telegram is **on** by default. Whatever the paired chat asks for then runs without a question on the PC. Press "Ask me here again" on the Schedule page if you want to be asked.
- **Undo:** a copy of a file is kept before a tool changes it (files up to 25 MB)
- **Keys** stay in files that git ignores. Secrets it recognises are blanked out before text goes to an online model.
- **What leaves your PC:** text, and sometimes pictures or speech, goes to the AI services you use. If your main model fails, that can be one of the free backup services. Those known to keep what you send stay off until you switch them on. You choose on the Models page.
- **To keep the AI on your PC**, use Ollama with the `local` preset
- **Looking at your screen by itself** is off unless you turn it on

More in [SECURITY.md](SECURITY.md).

## Install

You need Windows 10 or 11 and [Python 3.12](https://www.python.org/downloads/). For videos you also need the programs listed in [docs/VIDEO.md](docs/VIDEO.md).

```powershell
git clone https://github.com/ashu90-prog/open-jan.git
cd open-jan
powershell -ExecutionPolicy Bypass -File scripts\install.ps1
.\.venv\Scripts\python.exe -m assistant setup     # name, AI model, permissions
.\.venv\Scripts\python.exe -m assistant doctor    # says what is missing
.\.venv\Scripts\python.exe -m assistant gui       # opens the window
```

For voices, hearing and the video skills (about 900 MB):

```powershell
powershell -ExecutionPolicy Bypass -File scripts\video-setup.ps1
```

**No keys are included.** Use your own AI key, and connect your own accounts on the Schedule page.

### Other ways to use it

Put `.\.venv\Scripts\python.exe -m assistant` in front of:

| Command | What it does |
|---|---|
| `cli` | a plain prompt in the terminal |
| `tui` | a full-screen terminal view |
| `ask "..."` | one question, one answer |
| `mission "..."` | starts a big goal in the background |
| `service` | runs in the tray without a window |
| `autostart on` | starts with Windows |
| `enrol-voice` | teaches it your voice for the speaker lock |
| `check-features` | tests every feature with its own example |

### Make it yours

Your settings are in `config/config.yaml`, which `setup` creates. Some useful ones:

| Setting | Choices |
|---|---|
| `identity.name` | any name you like |
| `identity.tone` | `warm`, `playful`, `straight` |
| `identity.feelings` | `full`, `quiet`, `off` |
| `gui.hotkey` | for example `ctrl+alt+space` |
| `permissions.write_files`, `permissions.run_commands` | `ask`, `true`, `false` |
| `growth.daily` | `false` stops the daily look at its own code |

## Known limits

- Windows only
- A weak or free model makes more mistakes than a strong one. Check important results.
- 3D films need a good graphics card, or a lot of patience
- Some features need another program or your own account. `doctor` tells you what is missing.
- The light browser is not included. Without it Jan uses a bigger one: [docs/OBSCURA.md](docs/OBSCURA.md)
- Self-improvement needs a coding agent, and installing the result needs the packed `.exe` version

## More

- [How it is built](docs/DESIGN.md)
- [The video engine](docs/VIDEO.md)
- [A long list of features](docs/NEW-FEATURES-2.md) and [an earlier one](docs/NEW-FEATURES.md)
- [Other people's work in it](THIRD-PARTY.md)

Licence: [AGPL-3.0](LICENSE). You may use, change and share it. If you share a changed version or offer it over a network, share its source too.
