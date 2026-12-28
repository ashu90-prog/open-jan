---
name: ambient-occlusion
description: >-
  Build ambient occlusion into a video, 3D scene or shader - soft dark in corners and where things touch, because less light gets in there. It is what makes things stand instead of float. Use for every 3D shot that needs it, and whenever the request says AO, contact shadow, dark corners, contact shadows, objects look like floating, soft corner shadow. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Ambient occlusion

Soft dark in corners and where things touch, because less light gets in there. It is what makes things stand instead of float.

**Use it on:** Every 3D shot: feet on the ground, furniture at the wall, under roofs, between bricks and in folds.
**It works when:** Cover the main shadow with a hand: there is still a soft dark line where the object meets the floor.

## Blender (kit of `/blender-film`)

```python
box((3,.3,2.2),(0,1,1.1),material("#d8cbb8",ao=.8,ao_size=.6))
ball(.6,(0,.2,.6),material("#c96a4a",ao=.8,ao_size=.4))
box((.8,.8,.8),(1,.35,.4),material("#5a86a8",ao=.8,ao_size=.4),bevel=.03)
ground(12,material("#cfc6b8",ao=.8,ao_size=.6),at=(0,0,.002))   # both sides of a contact need it
```

`ao` is the strength (.6 is always on, skin .3), `ao_size` how wide it reaches in metres: .05 rings and buttons, .25 people and furniture, .8 houses.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. 

```js
// a soft dark spot on the floor under each object; works in every version (GTAOPass is gone from three 0.188)
const dark = (x, z, r, strength = .75) => {
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -2, uniforms: { k: { value: strength } }, vertexShader: "varying vec2 u;void main(){u=uv*2.-1.;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}", fragmentShader: "varying vec2 u;uniform float k;void main(){float d=1.-min(1.,length(u));gl_FragColor=vec4(0.,0.,0.,k*d*d*d*(d*(d*6.-15.)+10.));}" });
  const o = new THREE.Mesh(new THREE.PlaneGeometry(r * 2, r * 2), m); o.rotation.x = -Math.PI / 2; o.position.set(x, .004, z); scene.add(o);
};
dark(ball.position.x, ball.position.z, 1.1); dark(box.position.x, box.position.z, 1.2);
```

## GLSL

```glsl
float ao(vec3 p,vec3 n){float o=0.,s=1.;for(int i=1;i<=5;i++){float d=.09*float(i);o+=(d-map(p+n*d))*s;s*=.72;}return clamp(1.-1.1*o,0.,1.);}
// use:
occ=ao(p,n);
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `occ` multiplies the sky light, and half of the rest. Your scene supplies `map(p)`. More ready functions: `/shader-art-coding`.

## Goes wrong when

- Black outlines around everything: strength over .8 or too wide.
- Only the object has it and the floor does not: it still floats.
- Taking it for the shadow: it needs the main light's shadow as well.

Goes with: `/soft-directional-shadow`. How all twelve work together: `code-video/LOOK.md`.
