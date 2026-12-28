---
name: roughness-map
description: >-
  Roughness map for videos and 3D pictures. Shine that differs from spot to spot: worn, wet, greasy or dusty places on the same surface.
triggers: roughness map, specular map, shine variation
tools: make_video, change_video
category: Video look
---

Shine that differs from spot to spot: worn, wet, greasy or dusty places on the same surface.

Good on: Floors, metal, painted wood, wet stone, leather. The eye takes a surface with equal shine everywhere for plastic.
How to see it: In the highlight or reflection: it breaks into brighter and duller patches instead of one clean spot.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/roughness-map/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Nothing to reflect: shine needs a bright window, sky or lamp opposite the camera.
- Colour noise and shine noise in the same pattern: use another scale, as the kit does.
- Loading the map as colour. It is data.
