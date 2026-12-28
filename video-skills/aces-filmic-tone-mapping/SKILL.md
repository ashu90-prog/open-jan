---
name: aces-filmic-tone-mapping
description: >-
  Build ACES filmic tone mapping into a video, 3D scene or shader - very bright light rolls off softly like on film instead of burning out to flat white, and dark parts keep their depth. Use for every 3D shot that needs it, and whenever the request says ACES, tone mapping, tonemapping, filmic look, film colours, blown out highlights, washed out picture, HDR to SDR. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# ACES filmic tone mapping

Very bright light rolls off softly like on film instead of burning out to flat white, and dark parts keep their depth.

**Use it on:** Every 3D shot and every shader with light. Once, as the last step. Not on text, charts and captions, they lie on top.
**It works when:** In the brightest place there is still a shape and a little colour; the darkest place is nearly black, not grey.

## Blender (kit of `/blender-film`)

```python
film(2,size=(1080, 1920),tone="ACES 2.0",exposure=0)          # already the standard in film(); first line of the scene
sky("day",sun_from=-70); ball(.6,(-.5,0,.6),material("#e8e0d0")); box((.7,.7,1.1),(.7,.3,.55),material("#d0452e"),bevel=.03)
light("POINT",(-.9,-1,1.6),260,"#ffd9a0",.2); ground(30)
```

Picture too dark or too bright: `film(exposure=)` in steps of .3 before touching any lamp. Sunny morning: 0 to .2, evening 0 to .4. If shadows are too heavy raise `sky(fill=)`; `film(tone="AgX")` is softer and paler.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. 

```js
renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 1.0; renderer.outputColorSpace = THREE.SRGBColorSpace;
sun.intensity = 9; ambient.intensity = 1.4;   // strong light is what shows it
// with an EffectComposer: OutputPass last does both, never map twice
```

## GLSL

```glsl
vec3 aces(vec3 x){return clamp((x*(2.51*x+.03))/(x*(2.43*x+.59)+.14),0.,1.);}
vec3 toSRGB(vec3 c){return mix(12.92*c,1.055*pow(c,vec3(1./2.4))-.055,step(.0031308,c));}
// use:
fragColor = vec4(toSRGB(aces(col * exposure)), 1.);      // the very last line
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun. More ready functions: `/shader-art-coding`.

## Goes wrong when

- Mapping twice (renderer and composer, or shader and video filter): grey, flat picture.
- Fixing darkness by making the sky or lamps wrong instead of the exposure.
- Colours of a logo or text sent through it: they change. Put them on top afterwards.

Goes with: `/emissive-bloom`. How all twelve work together: `code-video/LOOK.md`.
