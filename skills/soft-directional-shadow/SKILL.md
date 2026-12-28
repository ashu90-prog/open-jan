---
name: soft-directional-shadow
description: >-
  Soft directional shadow for videos and 3D pictures. One main light from one direction. Its shadow is sharp at the foot of a thing and grows softer with distance.
triggers: soft directional shadow, soft shadow, soft shadows, sun shadow, sunlight shadow, penumbra
tools: make_video, change_video
category: Video look
---

One main light from one direction. Its shadow is sharp at the foot of a thing and grows softer with distance.

Good on: Every 3D shot, first thing to set. Morning and evening: low sun, long shadows. Noon: high and hard. Clouds: very soft.
How to see it: Follow one shadow from the foot outwards: the edge gets wider. All shadows in the picture point the same way.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/soft-directional-shadow/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Two suns or shadows in two directions.
- Pure black shadows: the sky must fill them with a little blue.
- Light from the camera: flat faces and hidden shadows.
