---
name: volumetric-fog
description: >-
  Build volumetric fog into a video, 3D scene or shader - air with substance: far things get paler, light becomes visible as rays, the ground lies in mist. Use for every 3D shot that needs it, and whenever the request says fog, mist, haze, god rays, light rays, light shafts, morning fog, smoke in the air, atmosphere depth. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Volumetric fog

Air with substance: far things get paler, light becomes visible as rays, the ground lies in mist.

**Use it on:** Morning, forest, night street, stage, big halls, anything that should look large. Thin by default.
**It works when:** Far houses are paler than near ones, and the nearest dark thing is still nearly black.

## Blender (kit of `/blender-film`)

```python
sky("golden",sun_from=20,fill=.6)                    # light from behind the scene makes the air glow
for i in range(6): box((.5,.5,3.2),((-1)**i*(1+.5*i),1+3*i,1.6),wood("#4a3626"))
ball(.4,(0,-.3,.4),material("#8a3a2a"))
haze(.02,(70,70,8),(0,12,4),"#ffe2c0",patchy=.3)     # density, box, middle of the box, colour, uneven
```

.002 to .006 a clear morning in a town, .02 clear mist, .05 smoke. The box must hold the camera and the whole scene. It thins out towards its top and sides, so give it twice the height the fog should have. `film(exposure=)` a little up when the picture gets dull.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. Copy `scripts/noise-map.js` of the `procedural-noise` skill into the project: `import { noiseMap, toTexture } from './noise-map.js'`. `tick(t)` is called for every frame with the time of the timeline.

```js
scene.fog = new THREE.FogExp2("#cdbfae", .09); scene.background = new THREE.Color("#cdbfae");
// moving mist: soft noise sheets one behind the other, none of them through an object (a cut line would show)
const mist = [], h = noiseMap(256, 4, 5, 2);
for (const [i, z] of [-4.5, -3.4, -2.3, -1.5, 1.7, 2.6].entries()) {
  const m = new THREE.ShaderMaterial({ transparent: true, depthWrite: false, uniforms: { map: { value: toTexture(THREE, h, v => [v * 255, 0, 0]) }, off: { value: i * .37 } }, vertexShader: "varying vec2 u;void main(){u=uv;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}", fragmentShader: "varying vec2 u;uniform sampler2D map;uniform float off;void main(){float n=texture2D(map,vec2(u.x*1.5+off,u.y*.6+off*.3)).r;float e=smoothstep(0.,.25,u.x)*smoothstep(1.,.75,u.x)*smoothstep(0.,.18,u.y)*pow(1.-u.y,1.6);gl_FragColor=vec4(.86,.80,.73,.5*e*smoothstep(.3,.75,n));\n#include <tonemapping_fragment>\n#include <colorspace_fragment>\n}" });
  const o = new THREE.Mesh(new THREE.PlaneGeometry(14, 2.4), m); o.position.set(0, 1.2, z); scene.add(o); mist.push(m);
}
tick = t => mist.forEach((m, i) => { m.uniforms.off.value = i * .37 + t * .02; });
```

## GLSL

```glsl
float hf(vec3 p){return fract(sin(dot(p,vec3(12.9,78.2,37.7)))*43758.5);}
float nf(vec3 p){vec3 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(mix(hf(i),hf(i+vec3(1,0,0)),f.x),mix(hf(i+vec3(0,1,0)),hf(i+vec3(1,1,0)),f.x),f.y),mix(mix(hf(i+vec3(0,0,1)),hf(i+vec3(1,0,1)),f.x),mix(hf(i+vec3(0,1,1)),hf(i+vec3(1,1,1)),f.x),f.y),f.z);}
vec4 fog(vec3 o,vec3 d,float end,float dither){float T=1.,ds=end/20.;vec3 c=vec3(0.);for(int i=0;i<20;i++){vec3 q=o+d*ds*(float(i)+dither);float k=.35*exp(-max(q.y,0.)*1.4)*smoothstep(.25,.75,nf(q*1.1+vec3(iTime*.1,0.,0.)));float a=exp(-k*ds);c+=T*(1.-a)*vec3(.95,.86,.74);T*=a;}return vec4(c,T);}
// use:
vec4 F = fog(ro, rd, min(t, 14.), dither);  col = col * F.a + F.rgb;      // dither: hash of gl_FragCoord.xy
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun. More ready functions: `/shader-art-coding`.

## Goes wrong when

- So much that black turns grey everywhere: halve it.
- An even grey curtain: use `patchy`, thickest at the ground.
- Fog together with strong bloom: both take contrast away.

Goes with: `/emissive-bloom`, `/soft-directional-shadow`. How all twelve work together: `code-video/LOOK.md`.
