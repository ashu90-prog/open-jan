---
name: film-sound
description: Make the whole sound of a video on this PC, free and offline - music, ambience, effects, foley, drums, bells, whoosh, boom, riser, reverb, narration or voiceover with a local voice, ducking, mixing and loudness. Use for every video that should have sound, for "add music", "add a voice", narrator, sound effects, soundtrack, score, beat, and when the sound of a finished video is thin, too quiet, too loud or annoying. No samples, accounts or credits needed.
---

# Film sound

`scripts/soundkit.py` (numpy) makes everything from numbers. Copy it into the film's `tools/` folder, write `tools/score.py` next to it, run `python tools/score.py`, and use the WAV in the film.

```python
from soundkit import *
s = Score(24)
s.add(water(24), 0, -32).add(wind(24), 0, -36)              # the place, all the way through
s.add(room(bell("C#4"), 4, .4), 1.2, -14)                   # spot sounds, on the picture's own time
s.add(room(pad("C#2 G#2 E3", 12), 3), 4, -21, fade=2)       # music starts late
s.silence(15.4, 16.0).add(boom(), 16.0, -8)                 # quiet before the peak
s.duck(voice("line1.wav"), 6)                               # the rest steps back under a voice
s.save("assets/audio/score.wav")
```

| For | Makers |
| --- | --- |
| Places | `air wind water waves rain fire city birds` (seconds) |
| Moves and hits | `whoosh boom riser click pop step` |
| Instruments | `pluck piano bell flute pad drone` (note, seconds), notes as "C#4" |
| Rhythm | `kick snare hat drum(note)` |
| Space, place in the picture | `room(x, size, wet)`, `pan(x, -1..1)`, `band(x, low, high)` |

## How to write it

1. Take the shot list. For each shot write: bed, spot sounds with exact second, music or none. Everything that visibly hits, opens, lands or passes gets a sound within 0.04 s of its picture.
2. **Levels**: voice -3, main hits -8 to -12, spot sounds -14 to -20, music -18 to -24, bed -30 to -36 dB. When in doubt make the music quieter.
3. **Music**: one scale. Calm: a pad chord every 4 to 8 s and a few plucks from the same scale. Tense: drone plus slow low drum. Happy: plucks on the beat, major, 100 to 120 a minute. Indian evening: drone on C#, scale C# D F F# G# A C, bells, `drum` in 8. Vary time by ±15 ms and level by ±2 dB so it does not sound like a machine. The last note rings out past the last cut.
4. Repeat no effect more than three times unchanged: change note, level and side.
5. Put cuts on beats: with `bpm`, one beat is `60 / bpm` s; move the cut, not the beat.

## A voice

`node ~/.claude/skills/hyperframes/scripts/plugin-cli.mjs tts "text" --voice am_michael --speed 0.95 -o line1.wav` speaks with Kokoro on this PC (first use downloads the voice, a few hundred MB; when that fails, make the film without a voice and say so). Calm story: `bm_george`, `af_heart`; explaining: `am_michael`, `af_nova`; Hindi: `--lang hi` with a voice from `--list` that starts with `h`.

- Write for the ear: sentences under 14 words, one idea each, about 2.3 words a second including pauses. Numbers and short forms written out as words.
- One WAV per sentence. Measure each (`ffprobe`), then fit the pictures to the voice, not the other way round. Leave 0.3 to 0.6 s between sentences.
- Never copy the voice of a real person.

## Check

You cannot hear it, so measure: `python ~/.claude/skills/video-critic/scripts/review.py film.mp4` gives loudness (aim -14 to -16 LUFS, peak below -1 dB) and unwanted silences. Say in the end that it was measured, not listened to.
