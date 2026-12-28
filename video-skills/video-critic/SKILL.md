---
name: video-critic
description: Judge a rendered video or its frames like a strict editor and get the weak parts fixed before the person sees it. Use at the end of every video, before delivering an MP4, and when asked to check, review, rate, improve, fix or polish a video, or told that it looks bad, boring, cheap, empty, blurry, too dark or like AI. Measures black, frozen, flat and repeated shots, cuts and loudness, then looks at the pictures.
---

# Video critic

```
python ~/.claude/skills/video-critic/scripts/review.py film.mp4 [folder]
```

It prints measured faults and writes `review/`: `sheet.jpg` (the whole film), `cuts.jpg` (last and first picture at each cut), `big_busy.png` and `big_dark.png` (full size), `report.json`. **Open the pictures**; numbers do not see ugliness.

Run it on a draft first (`--quality draft` or half size), so that mistakes cost a minute and not a full render.

## Judge

Look as someone who did not make it, and who has scrolled past a thousand videos today. Give 1 to 5 for each, with the shot and the visible reason:

1. **First second**: would they stay?
2. **Recognisable**: is each thing clearly what it should be, without the title? Cover the text and name what you see.
3. **Fullness and depth**: near, middle and far; no large dead areas; the subject big enough.
4. **Light**: a clear source, shape on things, detail in darks and brights.
5. **People and objects**: right proportions, joints, contact with the ground, no sticks and blobs.
6. **Movement**: weight, easing, small life everywhere; nothing slides, nothing is frozen.
7. **Difference**: every shot adds something, no two alike.
8. **Text**: readable on a phone, long enough, not over busy parts.
9. **Clean**: at full size no blocky glow, bands, jagged edges, flicker, cut-off things.
10. **Sound**: fits cuts and actions, loudness right.

**Look**: for a 3D shot compare a full-size frame with the plan in `DIRECTION.md` and `code-video/LOOK.md` and say where each planned technique can be seen; what cannot be seen is a fault. For a vertical story short in the style of Rick's Clips also use `/ricks-clips-check`.

## Fix

- All measured faults, then every score of 3 or less, worst first. Say what is seen, why, and the change: "Shot 3: the lamps have no hands under them, because the arm is one bar. Add forearm and hand, move the camera to 60 mm." Never "make it more cinematic".
- Repair the plan when the shot is wrong (size, angle, light), not the decoration.
- Two rounds at the most, on drafts; then the full render once and one last run of the script on the final file. Keep a round only if it is better than the one before.
- Write `REVIEW.md`: scores before and after, what changed, what is still weak. Be honest in the last point.
