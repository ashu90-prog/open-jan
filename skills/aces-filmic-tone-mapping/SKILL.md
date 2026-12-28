---
name: aces-filmic-tone-mapping
description: >-
  ACES filmic tone mapping for videos and 3D pictures. Very bright light rolls off softly like on film instead of burning out to flat white, and dark parts keep their depth.
triggers: aces filmic tone mapping, tone mapping, tonemapping, filmic look, blown out highlights, HDR to SDR
tools: make_video, change_video
category: Video look
---

Very bright light rolls off softly like on film instead of burning out to flat white, and dark parts keep their depth.

Good on: Every 3D shot and every shader with light. Once, as the last step. Not on text, charts and captions, they lie on top.
How to see it: In the brightest place there is still a shape and a little colour; the darkest place is nearly black, not grey.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/aces-filmic-tone-mapping/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Mapping twice (renderer and composer, or shader and video filter): grey, flat picture.
- Fixing darkness by making the sky or lamps wrong instead of the exposure.
- Colours of a logo or text sent through it: they change. Put them on top afterwards.
