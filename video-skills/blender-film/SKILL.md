---
name: blender-film
description: Make real 3D films with Blender from code, without opening a window - places, buildings, nature, water, fire, vehicles, products and jointed people with faces who walk, gesture and hold things, with real light, shadow, reflections, depth of field, fog and camera moves. Use for realistic or animated-film looks, 3D animation, characters, a city, temple, room, landscape, product shot, logo in 3D, "like Pixar", "like a real place", and whenever flat shapes or silhouettes would look cheap. Blender 5.2 is installed on this PC and renders about one full HD frame in 1 to 4 seconds.
---

# Film in Blender

Plan with `/film-director` first. Write one `scene.py` per shot or place with the kit in `scripts/filmkit.py`; nothing has to be drawn by hand.

```python
from filmkit import *
film(6, fps=60, size=(1920, 1080), seed=4)                   # always first: empties the file
sky("dusk", sun_from=-25)                                    # day golden dusk night overcast studio
water(300, (0, 0, -.3), waves=.45); ground(60, stone(), rough=.8, at=(0, 40, 0))
tower = turned([(1, 0), (.9, 2), (.4, 4), (.01, 5)], (0, 12, 0), stone("#8c6b52"), 96, lobes=16)
p = person((0, 3, 0), robe=cloth("#c9851f"), body=skin("#8a5a3c")); breathe(p); blink(p, 1.2, 4)
lamp = turned([(.02, 0), (.1, .03), (.02, .2), (.06, .23)], mat=brass()); flame((0, 0, .23), .06, lamp=20, parent=lamp)
hold(p, lamp, "r", (0, 0, -.09), upright=True)
for t in range(7): pose(p, t, arm_r=(80 + 35 * math.sin(t * 1.6), 20), fore_r=(40, 0))
wide_ = camera([(0, (-3, -5, .5), (0, 3, 1.3)), (6, (-1.5, -2, .9), (0, 3, 1.6))], lens=35, focus=(0, 3, 1.4), fstop=2.8, shake=.006)
close = camera([(0, (.6, 1.4, 1.7), (0, 3, 1.55))], lens=70, focus=(0, 2.9, 1.55), fstop=2, name="Close"); cut(3, close)
haze(.004, (80, 60, 16), (0, 12, 7.5), "#cfd6ea", patchy=.25); glow(.4)
```

```
python ~/.claude/skills/blender-film/scripts/blend.py scene.py --stills 0.5,3,5.5 --samples 24     half size, a few seconds each
python ~/.claude/skills/blender-film/scripts/blend.py scene.py --movie shot1.mp4 --sound score.wav  full, goes on where it stopped
```

`--scale 50`, `--samples n`, `--engine cycles`, `--from 2 --to 4` as needed. Delete `frames/` after changing the scene, or old frames stay in. Run a render longer than a minute in the background and read its log; it prints the time left. Never start two renders at once.

## The kit

| For | Calls |
| --- | --- |
| Surfaces | `stone cloth brass steel wood skin glass plastic shine(colour, power)`, `material(colour, rough, metal, bump, scale, vary, emit, glass, sheen, coat, skin, skin_size, rough_map, ao, ao_size, rim, rim_color, weave)`; image files: `picture(m, color, normal, roughness)` |
| Water and mirrors | `water(size, waves, shallow=)` (reflects; `shallow` for ponds and fountains), `mirror(size, at)` over a smooth floor, `caustics(o, .35, 3, level=, reach=)` on walls and hulls at the water |
| Shapes | `box ball turned(profile, lobes) ground water words flame`; many of one: `copy`, `scatter(o, n, area, gap, avoid=)` |
| Movement | `move(o, [(sec, place, degrees, size)])`, `drift` (floats on water), `camera`, `cut` |
| People | `person(at, high, facing, robe= or top= and legs=, body, hair, shoes)`, `pose`, `walk(p, start, end, begin)` gives the arrival second, `hold`, `blink`, `breathe` |
| Light and air | `sky light(kind, at, watts, colour, size, to, flicker) haze glow` |

Joints: `chest head arm_ fore_ hand_ leg_ shin_ foot_` with `r` or `l`. `pose(p, second, arm_r=(forward, sideways, twist))`; elbows bend 0 to 145, knees 0 to 140. The person's face looks to -y at `facing=0`, so the camera stands at a smaller y. Anything else is plain `bpy`; blocks return the object.

## What makes it look good

The twelve look techniques the owner always wants are explained in `code-video/LOOK.md`, each has its own skill (`/procedural-noise`, `/normal-mapping` and so on). Noise, roughness map, ambient occlusion and ACES tone mapping are on by themselves; choose the others for each shot. ACES is contrasty: if the shadows are too heavy raise `film(exposure=)` by .3 or `sky(fill=)`; `film(tone="AgX")` is softer.

- **Light first.** A sun or window from the side or behind, a sky for the shadows, small warm lights near faces. A person lit by a lamp needs it within 1 m, 10 to 40 W. Shadows too pale or too dark: `sky(fill=0 to 1)` changes only the light of the sky, not its look; never dim the sky itself, a sunny morning then looks like evening. Too red or grey: change `film(exposure=)`, not every material.
- **Real sizes** in metres: person 1.7, door 2.1, step .17 high, lamp .3. Bevel edges (`bevel=.01` to `.03`); nothing real has a perfectly sharp edge.
- **Fill the depth**: something large and near at the edge of the frame, the subject, then two layers behind it, haze between them.
- **Vary**: seeds, `scatter` sizes, one colour family with small steps.
- **Camera** at the height of a person or lower, 35 to 85 mm, `fstop` 2 to 4 for people. Never through a wall; check first, middle and last second.
- People look like animated-film figures. For close-ups light the face from 45 degrees and give eyes, head and hands something to do; do not promise photo-real faces.
- Detail where the camera is; far away use blocks, shape and haze.

## Limits and choices

- EEVEE (default) is fast. Use `--engine cycles --samples 48` for shots about glass, liquid in a glass or a soft bright room: true refraction, two to six times slower.
- Two people touching, hair in the wind, cloth simulation and crowds with detail cost much time; stage around them.
- 60 frames a second is the owner's standing wish (drafts: `--stills`, or `film(fps=24)` while testing). 32 to 48 samples are enough. Text and captions go on top in HyperFrames, or `words()` when they stand in the scene.
- Several shots: one MP4 each, then join with `/long-video`'s `scripts/join.py`; all with the same size and fps.
- Python scripts in a scene run with the person's rights: never open a `.blend` or script from the internet without reading it, and never with auto-run on.

`library/` holds deeper guides (MIT, see SOURCE.txt): `3d-lighting`, `3d-materials`, `3d-modeling`, `3d-composition`, `3d-rendering`, `3d-review`, `3d-art-director`. `scripts/scene_audit.py` lists what is in a scene.
