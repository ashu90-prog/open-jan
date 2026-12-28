---
name: water-caustics
description: >-
  Water caustics for videos and 3D pictures. Thin nets of light that moving water throws on walls, boats and the bottom.
triggers: water caustics, caustics, light on the pool floor, dancing water light, light patterns under water, underwater light
tools: make_video, change_video
category: Video look
---

Thin nets of light that moving water throws on walls, boats and the bottom.

Good on: Only near water or glass with strong light: pool, fountain, pond, bridge, ship, under water. Also use planar reflection there.
How to see it: Bright thin lines with dark, uneven gaps that slide slowly, strongest at the water and gone a metre or two away.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/water-caustics/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Caustics without water in the shot.
- A thick, even net: it looks like cracked tiles or marble. Thin lines, patchy, slow.
- The same strength up the whole wall.
