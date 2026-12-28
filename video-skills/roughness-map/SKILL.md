---
name: roughness-map
description: >-
  Build roughness map into a video, 3D scene or shader - shine that differs from spot to spot: worn, wet, greasy or dusty places on the same surface. Use for every 3D shot that needs it, and whenever the request says roughness, glossiness, specular map, wet spots, worn shine, shine variation. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Roughness map

Shine that differs from spot to spot: worn, wet, greasy or dusty places on the same surface.

**Use it on:** Floors, metal, painted wood, wet stone, leather. The eye takes a surface with equal shine everywhere for plastic.
**It works when:** In the highlight or reflection: it breaks into brighter and duller patches instead of one clean spot.

## Blender (kit of `/blender-film`)

```python
ground(12,material("#5b5148",rough=.38,rough_map=.3,scale=2,vary=.1),at=(0,0,.002))  # damp stone floor
ball(.6,(0,-.2,.6),material("#9a6a3a",rough=.4,metal=1,rough_map=.25,scale=5))   # worn brass
light("AREA",(1.5,3,2.2),260,"#fff2dd",1.2,to=(0,-.5,0))                                  # something to reflect
```

The shine wanders between `rough - rough_map` and `rough + rough_map`. .12 is always on; wet stone `rough=.38, rough_map=.3`; worn metal `.4, .25`; clean glass 0. Image files: `picture(m, roughness=)`.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. Copy `scripts/noise-map.js` of the `procedural-noise` skill into the project: `import { noiseMap, toTexture } from './noise-map.js'`.

```js
const h = noiseMap(512, 5, 5, 9);
for (const o of [floor, ball]) { o.material.roughnessMap = toTexture(THREE, h, v => [0, Math.min(1, Math.max(.12, (v - .3) * 2.2)) * 255, 0], { repeat: 2 }); o.material.roughness = 1; o.material.needsUpdate = true; }   // green channel is roughness
```

## GLSL

```glsl
float hr(vec2 p){return fract(sin(dot(p,vec2(41.3,289.1)))*43758.5453);}
float nr(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hr(i),hr(i+vec2(1,0)),f.x),mix(hr(i+vec2(0,1)),hr(i+vec2(1,1)),f.x),f.y);}
float roughAt(vec3 p){vec2 q=p.xz+p.y*.7;return clamp(.12+1.3*(nr(q*3.)*.65+nr(q*7.)*.35-.25),.08,1.);}
float ggx(vec3 n,vec3 h,float r){float a=r*r*r*r,d=max(dot(n,h),0.);d=d*d*(a-1.)+1.;return a/(3.1416*d*d);}
// use:
extra+=vec3(1.,.93,.82)*ggx(n,normalize(l+v),roughAt(p))*.25*max(dot(n,l),0.);
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `extra` light added at the end. More ready functions: `/shader-art-coding`.

## Goes wrong when

- Nothing to reflect: shine needs a bright window, sky or lamp opposite the camera.
- Colour noise and shine noise in the same pattern: use another scale, as the kit does.
- Loading the map as colour. It is data.

Goes with: `/procedural-noise`, `/planar-reflection`. How all twelve work together: `code-video/LOOK.md`.
