---
name: ambient-occlusion
description: >-
  Ambient occlusion for videos and 3D pictures. Soft dark in corners and where things touch, because less light gets in there. It is what makes things stand instead of float.
triggers: ambient occlusion, contact shadow, contact shadows, objects look like floating, soft corner shadow
tools: make_video, change_video
category: Video look
---

Soft dark in corners and where things touch, because less light gets in there. It is what makes things stand instead of float.

Good on: Every 3D shot: feet on the ground, furniture at the wall, under roofs, between bricks and in folds.
How to see it: Cover the main shadow with a hand: there is still a soft dark line where the object meets the floor.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/ambient-occlusion/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- Black outlines around everything: strength over .8 or too wide.
- Only the object has it and the floor does not: it still floats.
- Taking it for the shadow: it needs the main light's shadow as well.
