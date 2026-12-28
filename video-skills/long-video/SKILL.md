---
name: long-video
description: Make a code-made video of any length by planning it as one film, building it in parts and joining the parts by itself. Use for any video longer than about 45 seconds (a 2, 5, 10 or 30 minute video, documentary, lecture, long explainer, full music video, episode), and when asked to split a video into parts, continue an unfinished video, redo one part, or join, stitch or merge clips into one MP4.
---

# A long film, made in parts

The parts are made with `/code-video`. This skill keeps them one film. Everything lives in one folder:

    FILM.md      the look and the story: read before every part
    parts.json   the list of parts
    shared/      code every part uses: colours, fonts, helpers, title style, sound kit
    work/NN/     the source of part NN
    parts/NN.mp4 the finished parts
    <name>.mp4   the joined film

## 1. Plan

1. Plan story, shots, light and rhythm with `/film-director`. `FILM.md`: the one idea, who watches, 3 to 5 exact colours, fonts with sizes, line and corner style, how things enter and leave, camera habits, tempo and key of the music, which instruments, what never appears. Numbers, not adjectives: whoever makes part 9 has not seen part 1.
2. `parts.json`: `[{"n": 1, "title": "...", "seconds": 30, "what": "what is seen and said, shot by shot", "starts": "first frame", "ends": "last frame"}, ...]`
   - 15 to 40 seconds each; together the length asked for.
   - Each part has its own job in the story (question, first answer, surprise, example, limit, result). No two parts do the same thing, and no part repeats the opening or says goodbye except the last.
   - `ends` of one part and `starts` of the next fit together: the same picture, the same colour, or a clear cut.
   - Facts are planned here and stay the same in every part.

## 2. Make the parts, one after another

For part NN: read `FILM.md`, its line in `parts.json`, `shared/`, and look at the last frame of the part before (`ffmpeg -sseof -0.2 -i parts/MM.mp4 -frames:v 1 work/NN/before.png`). Part 1 builds `shared/`; later parts use it and change it only by adding.

All parts have the same size and 60 fps, and sound at the same loudness (about -16 LUFS). Check each one as `/code-video` says, render it to `parts/NN.mp4`, and read it with `ffprobe`. A part that exists and reads well is finished: never make it again when continuing.

## 3. Join

    python <this skill's folder>/scripts/join.py "<name>.mp4" parts/01.mp4 parts/02.mp4 ... --size 1920x1080 --fps 60

It brings all parts to one format, adds silence where a part has no sound, softens the sound at every cut and checks the length. It leaves the parts alone, so one part can be redone and joined again.

## 4. Watch it as one film

Run `/video-critic` on the joined film; fix faults in the part they belong to. Take a frame from both sides of every joint and look at them in pairs: colours, text style and position should belong together. Redo the part that falls out, then join again.
