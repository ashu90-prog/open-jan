---
name: procedural-noise
description: >-
  Procedural noise for videos and 3D pictures. A formula makes patches, grain, dirt or clouds instead of an image, so nothing is one flat colour.
triggers: procedural noise, noise texture, procedural texture, surface grain, fbm noise, perlin noise
tools: make_video, change_video
category: Video look
---

A formula makes patches, grain, dirt or clouds instead of an image, so nothing is one flat colour.

Good on: Every surface in every 3D shot: walls, ground, cloth, skin, wood, metal, sky. Not on text, charts or clean screens.
How to see it: Look at one wall or floor: two sizes of variation, large soft patches and fine grain, and no repeating tiles.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/procedural-noise/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- One noise at one size on everything: it looks like clay. Give each material its own `scale` and strength.
- Strong variation on faces and clothes: at most .06 to .15.
- Noise that changes with time on a solid surface: it boils. Only clouds, water and smoke move.
