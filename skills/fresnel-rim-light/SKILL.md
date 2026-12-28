---
name: fresnel-rim-light
description: >-
  Fresnel rim light for videos and 3D pictures. Edges turned away from the eye catch light, so the figure stands out from the background.
triggers: fresnel rim light, rim light, fresnel, edge light, outline light
tools: make_video, change_video
category: Video look
---

Edges turned away from the eye catch light, so the figure stands out from the background.

Good on: People and hero objects in front of something dark or of the same colour; evening, night, stage, product.
How to see it: A thin bright line on the shoulder, hair or edge on the side of the back light, and nothing on surfaces facing the camera.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/fresnel-rim-light/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- The same bright line all around, like a sticker. It belongs on the side of the back light.
- On floors and walls: they glow at the horizon.
- White light: take the colour of the lamp, sun or sky behind.
