# The look: twelve techniques, always considered

These are the owner's fixed wishes for every video with depth, objects, light or water. They are not words to put in a prompt or on the screen; each one is something to build. Before building, write in `DIRECTION.md` for every shot which of them it uses and on what ("floor: roughness map + planar reflection"). A 3D shot has at least seven of them, and always 1, 3, 4, 5 and 12. Flat text or chart shots need only those that fit (soft shadow, a little noise, bloom on one accent, tone mapping).

| # | Technique | What it is and what the eye sees | Blender kit | Three.js / HyperFrames | Shader |
| --- | --- | --- | --- | --- | --- |
| 1 | Procedural noise `/procedural-noise` | A formula instead of an image: patches, grain, clouds. Nothing is one flat colour | automatic: `material(vary=, scale=)` | canvas or shader noise as `map` | `fbm(p)`, 4 to 6 octaves, warp the input once |
| 2 | Normal mapping `/normal-mapping` | Fakes small dents by bending the light, without more geometry. Shows only when light grazes the surface | `material(bump=.1 to .5)`; files: `picture(m, normal=)` | `normalMap` + `normalScale`, or `bumpMap` | gradient of the noise added to the normal |
| 3 | Roughness map `/roughness-map` | Shine that differs from place to place: worn, wet or dusty spots | automatic: `rough_map=.12`; wet stone `rough=.35, rough_map=.25` | `roughnessMap` (green channel), `roughness: 1` | noise mixes specular power |
| 4 | Ambient occlusion `/ambient-occlusion` | Soft dark in corners and where things touch, so nothing floats | automatic: `ao=.6`, width `ao_size=.25` | a soft dark spot under each object (`GTAOPass` is gone from three 0.188), or `aoMap` | 5 distance samples along the normal |
| 5 | Soft directional shadow `/soft-directional-shadow` | One main light from one direction; the shadow is sharp at the foot and wider far away | `sky(kind, sun_from, soft=1.5, fill=.5)`, soft 6 for thin cloud | `DirectionalLight.castShadow`, `VSMShadowMap`, map 2048, `radius` 4 to 8, tight shadow camera | `min(k*h/t)` along the light ray, k 8 to 16 |
| 6 | Subsurface scattering `/subsurface-scattering` | Light goes in and comes out again: warm skin, wax, leaves, marble, fruit | `skin()`, `material(skin=.2 to .6, skin_size=)`, larger for big blocky heads | `MeshPhysicalMaterial` `transmission` + `thickness` + `attenuationColor`, or wrapped light with a red edge | thickness from the distance field, back light through it |
| 7 | Planar reflection `/planar-reflection` | A flat floor, lake or mirror shows the real scene upside down | `water(shallow=)` has it; else `mirror(size, at)` over a floor of `rough<.2` | `Reflector`, or draw the mirrored scene into a target and blur it by roughness | reflect the ray at the plane and march again |
| 8 | Water caustics `/water-caustics` | Thin nets of light dancing on walls, hulls and the bottom near water. Only near water or glass | `caustics(o, .35, 3, level=, reach=)` on what stands at the water | two sliding cell patterns, added to the light, or a `SpotLight.map` | edge distance of two Voronoi layers, power 2 to 4 |
| 9 | Fresnel rim light `/fresnel-rim-light` | Edges turned away from the eye catch light; lifts the figure off a dark background | `material(rim=.3 to .8, rim_color=)` and a `light()` behind | `pow(1 - dot(n, v), 3)` in `onBeforeCompile`, plus a light behind | the same formula |
| 10 | Volumetric fog `/volumetric-fog` | Air with substance: depth, rays, smoke | `haze(.0015 to .006, size, at)` | layered noise planes or a marched volume; `FogExp2` for depth only | march with noise density and light through it |
| 11 | Emissive bloom `/emissive-bloom` | Things that really shine (flame, lamp, neon) spill light around them. Nothing else glows | `shine()` / `flame()` + `glow(.3 to .5)` | `emissiveIntensity` above 1 + `UnrealBloomPass`, threshold 1 | bright pass, two blurs, add |
| 12 | ACES filmic tone mapping `/aces-filmic-tone-mapping` | Very bright light rolls off softly like film instead of burning out to flat white | automatic: `film(tone="ACES 2.0", exposure=)` | `ACESFilmicToneMapping`, `toneMappingExposure`, `OutputPass` last | `(x*(2.51x+.03))/(x*(2.43x+.59)+.14)`, then to sRGB, last step only |

Each one has its own skill with tested code for all three engines: open the skill named in the table for every technique a shot really uses, before writing that shot.

## Rules

- Order: light and shadow (5), surfaces (1, 2, 3, 6), contact (4), water (7, 8), air (10), rim (9), glow (11), tone mapping (12). Look at a still after light, and again at the end.
- Morning must look like morning: never darken the sky to deepen the shadows, use `sky(fill=.3 to .6)`. A bright sky is not a washed-out shot; a washed-out shot has no dark parts.
- Subtle wins. If the technique is the first thing seen, halve it. Haze and bloom are the two that ruin contrast: with both, the darkest part of the picture must still be nearly black.
- Tone map once. Video, HTML text and charts lie on top of the tone-mapped picture and are not mapped again.
- One reason for each: caustics need water, a rim needs a light behind, fog needs a place.
- Normal, roughness and height images are data, not colour: load them as non-colour / `NoColorSpace`.
- Cost in frame time, most to least: marched fog, planar reflection, ambient occlusion, soft shadows, bloom. If a shot is too slow, lower their resolution first, never the frame rate.
- Prove it: in the critic step name, for one full-size frame of every 3D shot, where each planned technique can be seen. What cannot be seen is not done.
