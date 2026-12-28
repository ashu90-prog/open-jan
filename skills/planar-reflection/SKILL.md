---
name: planar-reflection
description: >-
  Planar reflection for videos and 3D pictures. A flat floor, lake or mirror shows the real scene upside down.
triggers: planar reflection, floor reflection, mirror floor, water reflection, reflective floor, lake reflection, mirror reflection
tools: make_video, change_video
category: Video look
---

A flat floor, lake or mirror shows the real scene upside down.

Good on: Calm water, wet streets, polished floors, mirrors, table tops. At most one per shot, it is costly.
How to see it: Follow a post down to its foot: its mirror image starts exactly there and goes down.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/planar-reflection/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- A mirror on a rough floor: stone and grass do not reflect.
- A perfect mirror with no unevenness: add a little `rough_map` or waves.
- Black water: nothing bright stands behind it. Put sky, a lamp or a lit wall there.
