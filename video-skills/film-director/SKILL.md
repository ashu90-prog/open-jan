---
name: film-director
description: Direct a video before and while it is built - story, shot list, camera, framing, lens, light, colour, editing, rhythm and sound decisions - so it looks like a film and not like a slideshow. Use for any video with a place, people, a mood or a story, for "cinematic", "make it look professional", storyboard, shot list, script, trailer, ad, documentary, music video or short film, and when a finished video feels flat, empty, cheap or boring. Works with every engine (HyperFrames, Three.js, shaders, Blender, Manim, Roblox).
---

# Film director

The engine draws; this skill decides what is worth drawing. Write the result to `DIRECTION.md` in the film's folder and build from it.

## 1. Say the film in one sentence

Who or what, where, what changes, what the viewer should feel at the end. If nothing changes, find the change first: dark to lit, empty to full, far to near, silence to sound, question to answer. A film without a change is wallpaper.

Shape, also for 15 seconds: **hook** (the strangest or most beautiful true thing, in the first second) → **build** (each shot adds something new) → **peak** (the biggest image, about 70 % in) → **rest** (one held image).

## 2. Know the real thing

Before drawing a real place, person, object or custom, write 8 to 12 concrete facts that can be seen: shapes, materials, colours, sizes, what people wear and hold, what is on the ground, what is in the air. Three of them must be things a stranger would not think of. A generic temple, city or face is the most common failure. Do not invent facts; leave out what you are unsure of.

## 3. Shot list

One row per shot, every column filled:

| # | time | size | lens and height | camera from → to | foreground / middle / background | light source, direction, warm or cold | movement of the subject | sound | why this shot |

- **Size**: extreme wide, wide, medium, close, detail. Neighbours differ by at least two steps, or by angle of 30° or more. Never three medium shots in a row. A film has at least one real close-up and one real wide.
- **Depth**: every wide or medium shot has three layers, and the nearest one is large, dark or soft, and cut by the frame. This cures an empty picture more than any effect.
- **Fill**: the subject covers a third or more of the frame in at least half of the shots. Small shapes in the middle of a large empty picture read as a mock-up.
- **Lens**: 24 mm for space and drama, 35 to 50 mm for natural, 85 mm and more to press layers together and blur the background. To come closer, move the camera; zooming only enlarges.
- **Camera**: every move has a start frame and an end frame that would each work as a still, and a reason: push in = importance, pull out = leaving or revealing, sideways = discovering, low angle rising = awe. Ease in and out; one move per shot; hold still when the subject moves much.
- **Side of the line**: people and vehicles keep their screen direction across cuts.

## 4. Light and colour

- Name the light source in the story (sun, lamp, window, fire, screen). The key light comes from there, 30 to 60° to the side of the camera or from behind; never flat from the front.
- Contrast between the bright and dark side: about 1:4 for friendly, 1:8 for cinematic. The brightest spot is where the viewer should look. Keep detail in the darks; pure black over half the picture is an error unless it is meant.
- Separate the subject from the background by brightness first, then colour, then blur.
- One colour family for 80 % of the picture, one opposite accent for 5 to 10 %. Warm light against cold shadow is the safest pair. The accent belongs to the subject.
- Things in the air (haze, dust, smoke, rain, sparks) make light visible and give depth. Use them thinly.

## 5. Life

Nothing real stands perfectly still or moves perfectly evenly. Give each shot three speeds of movement: one large and slow (camera, cloud, water), one middle (subject), one small and quick (flicker, dust, cloth, blink). Repeated objects differ in size, angle, colour and timing by 10 to 30 %. Crowds and lamps are never in step.

People as shapes: head 1/7 to 1/8 of the height, shoulders two to three heads wide, elbows at the waist, hands at mid-thigh, weight on one leg. Arms have two bones and bend. Clothes break the outline. A figure of one blob and one stick is a failure; use a better one, go closer to the hands or the face, show it from behind, or let the light hide it.

## 6. Cut

- Cut on movement, on a sound, or when the shot has said its thing. Typical length: 1 to 2.5 s in a fast film, 3 to 6 s in a calm one; vary them, and shorten towards the peak.
- Prefer a hard cut or a match (same shape, direction, colour or place in the frame). Dissolves only for time passing. One kind of special transition per film at the most.
- Meaning comes from neighbours: ask what the viewer thinks when shot B follows shot A.

## 7. Sound (made with `/film-sound`)

Decide per shot: what is heard, what is only heard and not seen, and where it is silent. A place needs a bed (air, water, room), a spot sound for each visible action, and music that starts late or stops before the peak. Half a second of silence before the biggest moment works better than more volume.

## 8. Words on screen

At most seven words at a time, once per idea, never over the busiest part of the picture. Text sits in space the shot left free for it, and it says what the picture cannot.

## 9. Before building, and again after the first pictures

Answer each with the shot number: Which shot would someone screenshot? Which one is weakest, and can it go? Where is the picture empty? Which two neighbours look alike? Where does the light come from? Would someone from that place recognise it? Change the plan, not only the pixels.

## Go deeper

The `reference/` files are in Chinese (MIT, see SOURCE.txt); read the one that fits, not all.

| Question | File |
| --- | --- |
| Framing, composition | `reference/cinematography-method/framing-and-composition.md` |
| Lens, depth of field | `reference/cinematography-method/lenses-and-optics.md` |
| Light, colour | `reference/cinematography-method/lighting-and-color.md` |
| Camera movement, the line | `reference/audiovisual-language/camera-and-axis.md` |
| Cutting, transitions | `reference/audiovisual-language/editing-and-montage.md` |
| Sound against picture | `reference/audiovisual-language/sound-design.md` |
| Story, scenes, dialogue | `reference/screenwriting-method/structure-and-beats.md`, `character-and-dialogue.md` |
