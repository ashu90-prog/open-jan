---
name: emissive-bloom
description: >-
  Emissive bloom for videos and 3D pictures. Things that really shine, such as flames, lamps, neon and screens, spill light around them.
triggers: emissive bloom, glow effect, neon glow
tools: make_video, change_video
category: Video look
---

Things that really shine, such as flames, lamps, neon and screens, spill light around them.

Good on: Night, evening, fire, neon, magic, stars, the sun on water. Nothing else glows.
How to see it: The lamp's middle is almost white, its halo has the lamp's colour and fades smoothly, and it lights what stands near it.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/emissive-bloom/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Threshold under 1: white shirts and walls glow and the picture gets milky.
- A stepped, blocky halo: work in half float and blur in several sizes.
- Glow without light on the surroundings: it looks pasted on.
