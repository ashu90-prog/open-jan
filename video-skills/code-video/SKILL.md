---
name: code-video
description: Make a video purely with code (no AI video or image generator) and deliver an MP4. Start here for any request for a code-made video, animation, motion graphics, reel, short, intro, loop, launch film or explainer, and for its ingredients - shader, GLSL, WebGL, raymarching, SDF, procedural texture, material, noise, fractal, fluid, particles, 3D, Three.js, lighting, bloom, post-processing, kinetic typography, procedural noise, normal mapping, roughness map, ambient occlusion, soft directional shadow, subsurface scattering, planar reflection, water caustics, fresnel rim light, volumetric fog, emissive bloom, ACES filmic tone mapping, GSAP, easing, transitions, captions, charts, maps, generative art, p5, SVG, canvas, Manim, maths animation, synthesised sound. Picks the engine, routes each keyword to the right skill, and holds the quality checks.
---

# Video made of code

Every pixel and every sound comes from code you write. No AI image or video generators, no stock footage, unless the person asks.

## 1. Pick the engine

| The film is about | Engine |
| --- | --- |
| Anything not below: motion graphics, text, product, explainer, reel, chart, map | HyperFrames: read `/hyperframes`, then `/hyperframes-cli` |
| A proof, equation, graph, geometry, "like 3Blue1Brown" | Manim CE: `/manim-composer` to plan, `/manimce-best-practices` to write. Check `python -m manim --version` first; if it is missing, say so or use HyperFrames |
| One shader or generative piece as a loop | HyperFrames with a full-screen WebGL2 canvas |
| A place, building, nature, people, characters, objects in space, a product, "realistic", "like an animated film" | Blender: `/blender-film`. Prefer it to flat shapes or silhouettes whenever the film shows people or a real place |
| Several of these | Each shot in the engine that suits it, then one join; titles and captions over 3D shots in HyperFrames |

## 2. Route the keywords

`library/` is in this skill's folder. Read only what the shot needs, before writing that shot.

| Words in the request | Read |
| --- | --- |
| any of the twelve look techniques, realistic, depth, material, light | `LOOK.md` in this folder for the overview, then the skill of each technique used: `/procedural-noise`, `/normal-mapping`, `/roughness-map`, `/ambient-occlusion`, `/soft-directional-shadow`, `/subsurface-scattering`, `/planar-reflection`, `/water-caustics`, `/fresnel-rim-light`, `/volumetric-fog`, `/emissive-bloom`, `/aces-filmic-tone-mapping` |
| shader, GLSL, Shadertoy, raymarch, SDF, clouds, water, terrain, fire, fractal, noise, plasma | `/shader-art-coding` |
| texture, UV, normal map, canvas texture, environment map | `library/threejs-textures`; made from noise: `/shader-art-coding` |
| material, glass, metal, PBR, iridescent | `library/threejs-materials` |
| own shader on a 3D object | `library/threejs-shaders` |
| 3D scene, camera; shapes, instancing, particles | `library/threejs-fundamentals`; `library/threejs-geometry` |
| light, shadow, cinematic | `library/threejs-lighting` |
| bloom, depth of field, grain, vignette, chromatic aberration | `library/threejs-postprocessing` |
| 3D movement | `library/threejs-animation` |
| kinetic type, text reveal, stagger, morph, draw an SVG line | `library/gsap-core`, `library/gsap-timeline`, `library/gsap-plugins` |
| ease, timing, "feels cheap", "make it alive" | `/motion-design` |
| ready-made transition, glitch, CRT, caption style, chart, map | `/hyperframes-registry` before building it by hand |
| explainer script, lower third, name tag, infographic, chart race, talking head with B-roll, launch film of a repo or app, animation principles | `library/motion-skills/<name>/guide.md` |
| generative art, seeded pattern, flow field, p5 | `/genart` |
| cinematic, story, mood, trailer, ad, storyboard, "professional" | `/film-director` |
| music, ambience, whoosh, hit, narration, voice | `/film-sound` |
| colour grade, cut-out, transcript | `/media-use`; free local tools only |

## 3. Work order

1. **Brief in five lines** (`BRIEF.md`): who watches, the one idea, length, shape (16:9, 9:16 or 1:1), mood. Fill the gaps yourself with sensible choices.
2. **Look**: 3 to 5 exact colours, one or two fonts, one repeating visual idea taken from the subject. Avoid what every generated video has: purple gradients, floating glass cards, evenly spaced fades, text in the middle of an empty screen.
3. **Shot list** with `/film-director` (`DIRECTION.md`), with start and end in seconds. Something new happens every 2 to 4 seconds; the first second already shows something worth staying for. Text stays up long enough to be read twice.
   For every shot with depth, light or water also choose from the twelve techniques in `LOOK.md` and write down which surface or light gets which.
4. **Build** one scene per file. Each frame is a function of time: seeded random only, no clock, no network while rendering, no `requestAnimationFrame` as the time source. Shaders get time from the timeline (`uTime = tl.time()`); compile and check for errors before using them.
5. **Sound** with `/film-sound`: a bed for the place, a sound for what is seen, cuts and hits on the beat.
6. **Check** with `hyperframes check`, then take snapshots across the film, at least one per shot, and look at them as pictures. Look for overlapping or cut-off text, black or empty frames, low contrast, shader errors, two neighbouring shots that look the same. Then open at least two frames at full size, not as a small sheet: glows and shadows must fade smoothly (a stepped, blocky halo means the text texture or distance field is too small or read without linear filtering), edges must be clean, dark areas without bands. Fix and look again.
7. **Critic**: render a draft, run `/video-critic` on it, name where each planned technique of `LOOK.md` can be seen, fix every measured fault and the two or three weakest things seen. This step is never skipped.
8. **Render** to MP4 at 60 fps with the graphics card, always: `render --fps 60 --gpu --browser-gpu --workers 4 --output "<name>.mp4"` (a 45 s film takes 2 to 5 minutes). Then check with `ffprobe` that length, size and sound are as planned.

## 4. Time

The person waits, so a watchable film comes early. Make the first full render as soon as every shot exists and `check` has no errors, at the latest after about 25 minutes of work; it already goes to `<name>.mp4`. Then at most two rounds of critic, fixes and a new render; a new render replaces the old one only when it is better. Take all snapshots of a round in one command with `--browser-gpu`, look at the sheet, make all edits together, then look once more; never one snapshot per edit. Do not `sleep` for minutes: wait on the command itself.

## 5. This PC

- Windows 11, 16 GB RAM, RTX 3050 6 GB. Render with at most 4 workers so the person can go on working. `--gpu` encodes on the graphics card (NVIDIA driver 621.47, h264_nvenc tested); `--browser-gpu` draws on the graphics card.
- Start the CLI as `node ~/.claude/skills/hyperframes/scripts/plugin-cli.mjs <command>`, always with `DO_NOT_TRACK=1`. Never send usage notes or feedback reports, and never sign in, upload or use a cloud render unless the person asks.
- Everything for one film stays in one folder; the finished file is `<name>.mp4` at its top.

## 6. When nobody can answer (run by Jan or with `claude -p`)

Ask nothing and stop for no approval: decide, build, check, render. Do not open windows or a preview. End with the full path of the MP4, its length and size, and one line on anything that did not work. Never say it is finished unless the MP4 exists and `ffprobe` read it.
