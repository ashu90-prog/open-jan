# The video engine

Jan plans a film, a coding agent builds it purely from code, and your graphics card or a free cloud computer renders it. No AI video generator is used.

## What you need

| What | Why | Where |
|---|---|---|
| ffmpeg | puts pictures and sound together | `winget install Gyan.FFmpeg` |
| Node.js 22 or later | flat films, charts and captions (HyperFrames) | `winget install OpenJS.NodeJS.LTS` |
| Blender 5.2 | 3D films | https://www.blender.org/download/, or unpack it into `%USERPROFILE%\.local\blender\` |
| Claude Code or Antigravity | builds the film | sign in with your own account |
| An NVIDIA card with 6 GB or more | renders 3D in reasonable time | a slower card works, but takes longer |

Then run `scripts\video-setup.ps1`. It fetches the voices and copies `video-skills` to where Claude Code and Antigravity look for skills.

## How a reel is made

1. `studio/writer.py` writes the story, `studio/songs.py` hears a song and finds the time of every word.
2. `studio/voice.py` speaks it.
3. `studio/director.py` plans every shot: camera, light, acting.
4. `studio/briefs.py` tells the coding agent what to build. `executors/runner.py` starts it.
5. `studio/cloud.py` gives part of the pictures to Kaggle or Colab, if you connected them.
6. `studio/shorts.py` checks the film (black or frozen pictures, sound, and `studio/motion.py` for the movement of song films).
7. `studio/buffer.py`, `insta.py` and `youtube.py` post it at the hour you set.

## Your own accounts

Everything is connected in the window, on the **Schedule** page: Buffer (YouTube and Instagram), Telegram, Kaggle and Colab. Use your own accounts and keys. They are saved in `state/` on your PC, which git ignores. Without any account the films are still made and kept in `Documents\Jan\Shorts`.

## Try it

- "Make a 20 second video about why the sky is blue"
- Schedule page, New task, "Shorts": one reel every day
- Put a song into `Documents\Jan\Songs`, then: "make a song film". A song that belongs to somebody else is published without its sound. Add the sound inside the Instagram app, where it is licensed. If the song is yours, put `(mine)` in the file name.
