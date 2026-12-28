---
name: planar-reflection
description: >-
  Build planar reflection into a video, 3D scene or shader - a flat floor, lake or mirror shows the real scene upside down. Use for every 3D shot that needs it, and whenever the request says floor reflection, mirror floor, water reflection, wet floor, reflective floor, lake reflection, mirror reflection. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Planar reflection

A flat floor, lake or mirror shows the real scene upside down.

**Use it on:** Calm water, wet streets, polished floors, mirrors, table tops. At most one per shot, it is costly.
**It works when:** Follow a post down to its foot: its mirror image starts exactly there and goes down.

## Blender (kit of `/blender-film`)

```python
ground(12,material("#2b3038",rough=.12,rough_map=.05),at=(0,0,.002)); mirror(12,(0,0,.004))   # polished floor
ball(.5,(-.4,.2,.5),plastic("#d8452e")); box((.5,.5,1.3),(.7,.6,.65),material("#e0b04a"),bevel=.03)
```

`water(size, waves=.2, shallow="#3f8f8c")` mirrors by itself; `shallow` keeps a pond or fountain from looking like a black hole. For floors `rough` under .2 and `mirror()` just above. A camera low over the surface shows most.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. `import { Reflector } from 'three/addons/objects/Reflector.js'`.

```js
// a true mirror under a slightly see-through floor: the floor keeps its own colour
const mirror = new Reflector(floor.geometry.clone(), { textureWidth: 1024, textureHeight: 1024, clipBias: .003 });
mirror.rotation.copy(floor.rotation); mirror.position.copy(floor.position); mirror.position.y -= .01; scene.add(mirror);
floor.material.transparent = true; floor.material.opacity = .72; floor.material.needsUpdate = true;
```

## GLSL

```glsl
float hitScene(vec3 o,vec3 d){float t=.02;for(int i=0;i<70;i++){float h=mapObjects(o+d*t);if(h<.002)return t;t+=h;if(t>12.)break;}return -1.;}
// use:
if(floorHit){vec3 r=reflect(-v,n);float t2=hitScene(p,r);vec3 q=p+r*max(t2,0.);vec3 m=t2>0.?shadeAt(q,l):skyCol(r);float f=.08+.92*pow(1.-max(dot(n,v),0.),5.);extra+=m*mix(.25,1.,f);alb*=.35;}
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `extra` light added at the end, `alb` surface colour. Your scene supplies `mapObjects(p)`, `shadeAt(p, l)`, `skyCol(d)`. More ready functions: `/shader-art-coding`.

## Goes wrong when

- A mirror on a rough floor: stone and grass do not reflect.
- A perfect mirror with no unevenness: add a little `rough_map` or waves.
- Black water: nothing bright stands behind it. Put sky, a lamp or a lit wall there.

Goes with: `/roughness-map`, `/water-caustics`. How all twelve work together: `code-video/LOOK.md`.
