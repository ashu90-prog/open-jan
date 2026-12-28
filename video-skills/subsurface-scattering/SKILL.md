---
name: subsurface-scattering
description: >-
  Build subsurface scattering into a video, 3D scene or shader - light goes into a soft thing and comes out next to it: warm skin, wax, leaves, marble, milk, fruit. Use for every 3D shot that needs it, and whenever the request says SSS, skin shader, translucent skin, glowing skin, wax, light through leaves, translucency, warm skin. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Subsurface scattering

Light goes into a soft thing and comes out next to it: warm skin, wax, leaves, marble, milk, fruit.

**Use it on:** Faces and hands, candles, petals and leaves with the sun behind them, marble, jelly. Never metal, wood or cloth.
**It works when:** The edge between light and shadow on skin is warm and reddish, not grey. Thin parts with light behind them glow.

## Blender (kit of `/blender-film`)

```python
sky("golden",sun_from=-50,fill=.5)                     # light from behind and the side shows it best
ball(.7,(-.3,0,.7),skin("#d99a78",skin=.8,skin_size=.09))     # big head, wax
box((.5,.05,1.2),(.9,.1,.7),material("#7fa04a",skin=.7,skin_size=.05),turn=10)   # leaf
```

`skin()` has .35 for people of real size; .5 to .8 for wax, petals and leaves. `skin_size` is how far the light travels in metres: .012 a real face, about a tenth of the thickness for big blocky Roblox heads, wax and leaves; without it nothing is seen on large things. If a face turns to wax, go down to .2.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. 

```js
// the light wraps around the edge, red further than green and blue
ball.material.onBeforeCompile = s => {
  const a = "vec3 irradiance = dotNL * directLight.color;", chunk = THREE.ShaderChunk.lights_physical_pars_fragment;
  if (!chunk.includes(a)) throw new Error("three changed: look for the irradiance line in lights_physical_pars_fragment");
  s.fragmentShader = s.fragmentShader.replace("#include <lights_physical_pars_fragment>", chunk.replace(a, "float wrapN = dot( geometryNormal, directLight.direction ); vec3 W = vec3( .55, .22, .12 ); vec3 soft = saturate( ( wrapN + W ) / ( 1. + W ) ); vec3 irradiance = soft * soft * directLight.color;"));
};
ball.material.needsUpdate = true;
```

## GLSL

```glsl
vec3 through(vec3 n,vec3 l,vec3 v){vec3 w=vec3(.55,.22,.12);vec3 d=clamp((dot(n,l)+w)/(1.+w),0.,1.);float back=pow(max(dot(v,-normalize(l+n*.35)),0.),3.);return d*d+back*vec3(.9,.28,.12)*.7;}
// use:
diff=through(n,l,v);
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `diff` replaces max(dot(n,l),0.). More ready functions: `/shader-art-coding`.

## Goes wrong when

- Too much: people look like candles.
- Expecting it with light from the front: put the light to the side or behind.
- Grey or green skin: the base colour must be warm, `#d99a78` light, `#9a6a4a` middle, `#5a3826` dark.

Goes with: `/fresnel-rim-light`, `/soft-directional-shadow`. How all twelve work together: `code-video/LOOK.md`.
