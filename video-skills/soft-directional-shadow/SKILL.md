---
name: soft-directional-shadow
description: >-
  Build soft directional shadow into a video, 3D scene or shader - one main light from one direction. Its shadow is sharp at the foot of a thing and grows softer with distance. Use for every 3D shot that needs it, and whenever the request says soft shadow, soft shadows, sun shadow, directional light, main light, sunlight shadow, penumbra. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Soft directional shadow

One main light from one direction. Its shadow is sharp at the foot of a thing and grows softer with distance.

**Use it on:** Every 3D shot, first thing to set. Morning and evening: low sun, long shadows. Noon: high and hard. Clouds: very soft.
**It works when:** Follow one shadow from the foot outwards: the edge gets wider. All shadows in the picture point the same way.

## Blender (kit of `/blender-film`)

```python
sky("day",sun_from=-120,soft=4,fill=.4)            # degrees: .5 noon, 1.5 normal, 4 to 6 thin cloud
ball(.5,(-.3,0,.5),material("#d05a3a")); box((.12,.12,2.4),(.9,.3,1.2),wood())
```

`sun_from` 0 is behind the scene, 180 behind the camera; from the side (-60 or 120) gives form. `fill` 0 to 1 is how much light the sky puts into the shadows. Never darken the sky itself to get deeper shadows, that turns morning into evening.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. 

```js
renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.VSMShadowMap;
sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.radius = 7; sun.shadow.blurSamples = 20; sun.shadow.bias = -.0004; sun.shadow.normalBias = .02;
const c = sun.shadow.camera; c.left = -4; c.right = 4; c.top = 4; c.bottom = -4; c.near = 1; c.far = 20; c.updateProjectionMatrix();   // tight around the scene, or it gets blocky
for (const o of [ball, box, floor]) { o.castShadow = o !== floor; o.receiveShadow = true; }
```

## GLSL

```glsl
float softShadow(vec3 p,vec3 n,vec3 l,float k){float r=1.,t=.03;p+=n*.01;for(int i=0;i<48;i++){float h=map(p+l*t);r=min(r,k*h/t);t+=clamp(h,.02,.25);if(r<.002||t>9.)break;}r=clamp(r,0.,1.);return r*r*(3.-2.*r);}
// use:
sh=softShadow(p,n,l,9.);
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `sh` multiplies the sun. Your scene supplies `map(p)`. More ready functions: `/shader-art-coding`.

## Goes wrong when

- Two suns or shadows in two directions.
- Pure black shadows: the sky must fill them with a little blue.
- Light from the camera: flat faces and hidden shadows.

Goes with: `/ambient-occlusion`, `/aces-filmic-tone-mapping`. How all twelve work together: `code-video/LOOK.md`.
