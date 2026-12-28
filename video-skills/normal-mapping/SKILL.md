---
name: normal-mapping
description: >-
  Build normal mapping into a video, 3D scene or shader - fakes small dents, pores and joints by bending the light on a flat surface, without more geometry. Use for every 3D shot that needs it, and whenever the request says normal map, bump map, bump mapping, surface dents, surface relief, fine bumps. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Normal mapping

Fakes small dents, pores and joints by bending the light on a flat surface, without more geometry.

**Use it on:** Stone, plaster, bark, roof tiles, leather, rope, ground. Weak on skin and cloth. It shows only when the light comes from the side.
**It works when:** On the lit side near the shadow edge the dents have a bright and a dark flank. The outline of the object stays smooth, that is normal.

## Blender (kit of `/blender-film`)

```python
box((2,.3,2),(0,1.2,1),material("#a9a196",bump=.45,scale=6))   # rough plaster
ball(.6,(0,-.2,.6),material("#8a5f45",bump=.6,scale=9))         # bark, clay
```

`bump` .05 skin, .15 cloth, .35 stone, .6 bark. The kit makes dents shallower by itself when `scale` is finer. Close shots of cloth: `cloth()` has a thread pattern, `weave=3` coarse wool, `6` a shirt. Image files: `picture(m, normal="stone_nor.png")`.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. Copy `scripts/noise-map.js` of the `procedural-noise` skill into the project: `import { noiseMap, toTexture } from './noise-map.js'`.

```js
const h = noiseMap(512, 10, 5, 5), N = 512, H = (x, y) => h[((y + N) % N) * N + ((x + N) % N)];
ball.material.normalMap = toTexture(THREE, h, (v, x, y) => { const dx = (H(x - 1, y) - H(x + 1, y)) * 9, dy = (H(x, y - 1) - H(x, y + 1)) * 9, l = Math.hypot(dx, dy, 1); return [dx / l * 127 + 128, dy / l * 127 + 128, 127 / l + 128]; }, { repeat: 2 });
ball.material.normalScale.set(1, 1); ball.material.needsUpdate = true;
```

## GLSL

```glsl
float hh(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
float n3(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);vec2 a=i.xy+i.z*vec2(37.,17.),b=a+vec2(37.,17.);return mix(mix(mix(hh(a),hh(a+vec2(1,0)),f.x),mix(hh(a+vec2(0,1)),hh(a+vec2(1,1)),f.x),f.y),mix(mix(hh(b),hh(b+vec2(1,0)),f.x),mix(hh(b+vec2(0,1)),hh(b+vec2(1,1)),f.x),f.y),f.z);}
float dent(vec3 p){return n3(p)*.6+n3(p*2.1)*.3+n3(p*4.3)*.1;}
vec3 bumped(vec3 p,vec3 n,float size,float deep){vec2 e=vec2(.02,0.);float h=dent(p*size);vec3 g=vec3(dent((p+e.xyy)*size),dent((p+e.yxy)*size),dent((p+e.yyx)*size))-h;g/=e.x;return normalize(n-deep*(g-n*dot(g,n)));}
// use:
n=bumped(p,n,5.,.12);
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun. More ready functions: `/shader-art-coding`.

## Goes wrong when

- Deep dents with fine grain: skin and shirts turn into crumpled paper. Fine means shallow.
- A normal map loaded as colour: every direction is wrong. It is data (`Non-Color`, `NoColorSpace`).
- In a shader: let the depth shrink with distance (`deep*exp(-t*.15)`), or the far floor flickers.
- Light straight from the camera: the relief disappears. Turn the main light 40 to 70 degrees to the side.

Goes with: `/procedural-noise`, `/soft-directional-shadow`. How all twelve work together: `code-video/LOOK.md`.
