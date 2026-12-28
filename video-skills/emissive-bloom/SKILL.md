---
name: emissive-bloom
description: >-
  Build emissive bloom into a video, 3D scene or shader - things that really shine, such as flames, lamps, neon and screens, spill light around them. Use for every 3D shot that needs it, and whenever the request says bloom, glow effect, glowing lights, neon glow, light glow, glowing lamp, emissive. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Emissive bloom

Things that really shine, such as flames, lamps, neon and screens, spill light around them.

**Use it on:** Night, evening, fire, neon, magic, stars, the sun on water. Nothing else glows.
**It works when:** The lamp's middle is almost white, its halo has the lamp's colour and fades smoothly, and it lights what stands near it.

## Blender (kit of `/blender-film`)

```python
sky("night"); box((2.6,.2,2.4),(0,1,1.2),stone())
ball(.22,(-.5,0,1.3),shine("#ffb347",8)); light("POINT",(-.5,-.3,1.3),60,"#ffb347",.2)     # lamp: glow and real light
box((1.2,.06,.06),(.6,.4,1.7),shine("#38e0ff",10)); light("AREA",(.6,.2,1.7),25,"#38e0ff",1,to=(.6,1,1.2))
glow(.5)
```

`shine(colour, power)` 5 to 12, `flame()` for fire, then `glow(.3 to .5)` once. Put a real `light()` of the same colour at the lamp, the glow alone lights nothing. Too white: lower the power, not the glow.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. `EffectComposer`, `RenderPass`, `UnrealBloomPass`, `OutputPass` come from `three/addons/postprocessing/`.

```js
ball.material.emissive.set("#ff9a30"); ball.material.emissiveIntensity = 2.6; ball.material.color.set("#000");
const lamp = new THREE.PointLight("#ff9a30", 9, 8); lamp.position.copy(ball.position).add(new THREE.Vector3(0, .9, .6)); scene.add(lamp);
sun.intensity = .15; ambient.intensity = .12; scene.background = new THREE.Color("#05070d");
composer = new EffectComposer(renderer); composer.addPass(new RenderPass(scene, camera)); composer.addPass(new UnrealBloomPass(new THREE.Vector2(W, H), .28, .45, 1)); composer.addPass(new OutputPass());   // strength, radius, threshold 1: only what is brighter than white
```

## GLSL

```glsl
vec3 lampGlow(vec3 o,vec3 d,vec3 c,vec3 col){float b=length(cross(c-o,d));return col*(.018/(b*b+.006)+.10*exp(-b*2.2));}
// use:
col += lampGlow(ro, rd, lampPos, vec3(1., .5, .15));      // before tone mapping, one per lamp
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun. More ready functions: `/shader-art-coding`.

## Goes wrong when

- Threshold under 1: white shirts and walls glow and the picture gets milky.
- A stepped, blocky halo: work in half float and blur in several sizes.
- Glow without light on the surroundings: it looks pasted on.

Goes with: `/volumetric-fog`, `/aces-filmic-tone-mapping`. How all twelve work together: `code-video/LOOK.md`.
