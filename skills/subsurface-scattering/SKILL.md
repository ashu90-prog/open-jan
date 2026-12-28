---
name: subsurface-scattering
description: >-
  Subsurface scattering for videos and 3D pictures. Light goes into a soft thing and comes out next to it: warm skin, wax, leaves, marble, milk, fruit.
triggers: subsurface scattering, skin shader, translucent skin, light through leaves, translucency
tools: make_video, change_video
category: Video look
---

Light goes into a soft thing and comes out next to it: warm skin, wax, leaves, marble, milk, fruit.

Good on: Faces and hands, candles, petals and leaves with the sun behind them, marble, jelly. Never metal, wood or cloth.
How to see it: The edge between light and shadow on skin is warm and reddish, not grey. Thin parts with light behind them glow.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/subsurface-scattering/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Too much: people look like candles.
- Expecting it with light from the front: put the light to the side or behind.
- Grey or green skin: the base colour must be warm, `#d99a78` light, `#9a6a4a` middle, `#5a3826` dark.
