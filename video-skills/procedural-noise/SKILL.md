---
name: procedural-noise
description: >-
  Build procedural noise into a video, 3D scene or shader - a formula makes patches, grain, dirt or clouds instead of an image, so nothing is one flat colour. Use for every 3D shot that needs it, and whenever the request says noise texture, procedural texture, surface grain, fbm noise, perlin noise, uneven colour. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Procedural noise

A formula makes patches, grain, dirt or clouds instead of an image, so nothing is one flat colour.

**Use it on:** Every surface in every 3D shot: walls, ground, cloth, skin, wood, metal, sky. Not on text, charts or clean screens.
**It works when:** Look at one wall or floor: two sizes of variation, large soft patches and fine grain, and no repeating tiles.

## Blender (kit of `/blender-film`)

```python
box((2,.3,2),(0,1.2,1),material("#b98a5e",vary=.35,scale=3))      # wall: large patches
ball(.6,(0,-.2,.6),material("#6f9a5a",vary=.45,scale=9))       # small thing: finer
```

`vary` is how far the colour wanders (.1 clean paint, .2 plaster, .35 old stone, .5 grass), `scale` how fine it is (3 a house wall, 6 a wall near the camera, 14 cloth, 26 grass). `material()` does it by itself; only `vary=0` turns it off.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. Copy `scripts/noise-map.js` of the `procedural-noise` skill into the project: `import { noiseMap, toTexture } from './noise-map.js'`.

```js
const h = noiseMap(512, 6, 6, 3), mix = (a, b, t) => a + (b - a) * t;
ball.material.map = toTexture(THREE, h, v => { const t = Math.min(1, Math.max(0, (v - .3) * 2.5)); return [mix(120, 205, t), mix(84, 160, t), mix(52, 112, t)]; }, { color: true, repeat: 2 });
ball.material.color.set("#fff"); ball.material.needsUpdate = true;
```

## GLSL

```glsl
float hash(vec3 p){p=fract(p*.3183099+.1);p*=17.;return fract(p.x*p.y*p.z*(p.x+p.y+p.z));}
float vn(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(hash(i),hash(i+vec3(1,0,0)),f.x),mix(hash(i+vec3(0,1,0)),hash(i+vec3(1,1,0)),f.x),f.y),mix(mix(hash(i+vec3(0,0,1)),hash(i+vec3(1,0,1)),f.x),mix(hash(i+vec3(0,1,1)),hash(i+vec3(1,1,1)),f.x),f.y),f.z);}
float fbm(vec3 p){float a=.5,s=0.;for(int i=0;i<5;i++){s+=a*vn(p);p=p*2.03+7.1;a*=.5;}return s;}
// use:
float k=fbm(p*1.6+.8*fbm(p*1.1)); alb*=mix(.55,1.35,smoothstep(.25,.75,k));
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `alb` surface colour. More ready functions: `/shader-art-coding`.

## Goes wrong when

- One noise at one size on everything: it looks like clay. Give each material its own `scale` and strength.
- Strong variation on faces and clothes: at most .06 to .15.
- Noise that changes with time on a solid surface: it boils. Only clouds, water and smoke move.

Goes with: `/normal-mapping`, `/roughness-map`. How all twelve work together: `code-video/LOOK.md`.
