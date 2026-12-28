---
name: normal-mapping
description: >-
  Normal mapping for videos and 3D pictures. Fakes small dents, pores and joints by bending the light on a flat surface, without more geometry.
triggers: normal mapping, normal map, bump map, bump mapping, surface dents, surface relief, fine bumps
tools: make_video, change_video
category: Video look
---

Fakes small dents, pores and joints by bending the light on a flat surface, without more geometry.

Good on: Stone, plaster, bark, roof tiles, leather, rope, ground. Weak on skin and cloth. It shows only when the light comes from the side.
How to see it: On the lit side near the shadow edge the dents have a bright and a dark flank. The outline of the object stays smooth, that is normal.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/normal-mapping/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Deep dents with fine grain: skin and shirts turn into crumpled paper. Fine means shallow.
- A normal map loaded as colour: every direction is wrong. It is data (`Non-Color`, `NoColorSpace`).
- In a shader: let the depth shrink with distance (`deep*exp(-t*.15)`), or the far floor flickers.
- Light straight from the camera: the relief disappears. Turn the main light 40 to 70 degrees to the side.
