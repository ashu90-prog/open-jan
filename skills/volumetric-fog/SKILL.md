---
name: volumetric-fog
description: >-
  Volumetric fog for videos and 3D pictures. Air with substance: far things get paler, light becomes visible as rays, the ground lies in mist.
triggers: volumetric fog, god rays, light shafts, atmosphere depth
tools: make_video, change_video
category: Video look
---

Air with substance: far things get paler, light becomes visible as rays, the ground lies in mist.

Good on: Morning, forest, night street, stage, big halls, anything that should look large. Thin by default.
How to see it: Far houses are paler than near ones, and the nearest dark thing is still nearly black.

What to do:
1. Asked what it is: explain it in two simple sentences with one example from daily life. No code unless asked.
2. Asked for a new video with it: call make_video with the owner's words, and add on which thing it should be seen.
3. Asked to add it to a finished video: call change_video and name the shot and the thing. If it does not suit that shot, say so and name one that does.
4. Asked for code: give the short snippet for their engine from ~/.claude/skills/volumetric-fog/SKILL.md, do not write one from memory.
The video maker has the same skill with tested code, so do not describe the method in the order, only the wish.

Goes wrong when:
- So much that black turns grey everywhere: halve it.
- An even grey curtain: use `patchy`, thickest at the ground.
- Fog together with strong bloom: both take contrast away.
