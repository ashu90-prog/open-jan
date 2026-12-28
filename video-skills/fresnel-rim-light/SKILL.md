---
name: fresnel-rim-light
description: >-
  Build Fresnel rim light into a video, 3D scene or shader - edges turned away from the eye catch light, so the figure stands out from the background. Use for every 3D shot that needs it, and whenever the request says rim light, fresnel, edge light, back light, backlight, bright edge, outline light. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Fresnel rim light

Edges turned away from the eye catch light, so the figure stands out from the background.

**Use it on:** People and hero objects in front of something dark or of the same colour; evening, night, stage, product.
**It works when:** A thin bright line on the shoulder, hair or edge on the side of the back light, and nothing on surfaces facing the camera.

## Blender (kit of `/blender-film`)

```python
sky("night")
ball(.6,(-.4,0,.9),material("#33384a",rough=.5,rim=.5,rim_color="#ffc890"))
box((.5,.5,1.3),(.7,.2,.65),material("#4a3038",rough=.5,rim=.3,rim_color="#ffc890"),bevel=.08,turn=30)
light("AREA",(-3,-4,3),60,"#9fb4ff",2,to=(0,0,.8))          # weak front light
light("AREA",(2.2,3,2.6),420,"#ffb870",1,to=(0,0,.9))        # the real reason for the bright edge
```

First a real `light()` behind the figure, out of the picture, 2 to 6 times the front light. `rim` .2 to .5 only helps on round things; flat boxes need the light and a `bevel`.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. 

```js
ball.material.onBeforeCompile = s => { s.fragmentShader = s.fragmentShader.replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\ntotalEmissiveRadiance += vec3( 1., .74, .45 ) * 2.2 * pow( 1. - saturate( dot( normal, normalize( vViewPosition ) ) ), 3. ) * saturate( dot( normal, normalize( ( viewMatrix * vec4( 3., 3., -4., 0. ) ).xyz ) ) + .15 );   // only on the side of the back light"); };
ball.material.needsUpdate = true;
const back = new THREE.DirectionalLight("#ffb870", 1.4); back.position.set(3, 3, -4); scene.add(back);
```

## GLSL

```glsl
vec3 rim(vec3 n,vec3 v,vec3 back){float f=pow(1.-max(dot(n,v),0.),3.);return vec3(1.,.74,.45)*f*2.4*max(dot(n,back)+.1,0.);}
// use:
if(!floorHit)extra+=rim(n,v,normalize(vec3(.6,.5,-.7)));
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `extra` light added at the end. More ready functions: `/shader-art-coding`.

## Goes wrong when

- The same bright line all around, like a sticker. It belongs on the side of the back light.
- On floors and walls: they glow at the horizon.
- White light: take the colour of the lamp, sun or sky behind.

Goes with: `/subsurface-scattering`, `/emissive-bloom`. How all twelve work together: `code-video/LOOK.md`.
