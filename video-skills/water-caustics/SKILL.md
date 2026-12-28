---
name: water-caustics
description: >-
  Build water caustics into a video, 3D scene or shader - thin nets of light that moving water throws on walls, boats and the bottom. Use for every 3D shot that needs it, and whenever the request says caustics, light on the pool floor, dancing water light, light patterns under water, water light, underwater light. Tested code for Blender (filmkit), Three.js / HyperFrames and GLSL, plus how to see that it works and what goes wrong.
---

# Water caustics

Thin nets of light that moving water throws on walls, boats and the bottom.

**Use it on:** Only near water or glass with strong light: pool, fountain, pond, bridge, ship, under water. Also use planar reflection there.
**It works when:** Bright thin lines with dark, uneven gaps that slide slowly, strongest at the water and gone a metre or two away.

## Blender (kit of `/blender-film`)

```python
wall_=box((3,.3,2.2),(0,1.2,1.1),stone("#a89c88"))
water(5,(0,-1,.05),waves=.3,shallow="#3f8f8c")
caustics(wall_,.55,3.2,level=.05,reach=1.6)      # object, strength, fineness, height of the water, how far up it goes
```

Always give `level` and `reach`, else the net covers the whole object and looks like veins in marble. Fineness 1.6 a harbour wall, 3 a pond, 5 a small basin. Strength .3 to .5 on a sunny day, .12 in the evening with `color="#ffcf96"` (it takes the colour of the sun), 0 at night without a lamp. Put it on what the water can throw light at: walls above it, the inner side of a basin, a bridge from below; not on the outside of a fountain.

## Three.js (HyperFrames)

`floor`, `ball`, `box` are meshes with `MeshStandardMaterial`, `sun` a `DirectionalLight`, `ambient` a `HemisphereLight`. `tick(t)` is called for every frame with the time of the timeline.

```js
// two sliding cell nets on the floor; time comes from the timeline
const uT = { value: 0 }; tick = t => { uT.value = t; };
floor.material.onBeforeCompile = s => {
  s.uniforms.uT = uT;
  s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec3 vW;").replace("#include <begin_vertex>", "#include <begin_vertex>\nvW = ( modelMatrix * vec4( position, 1. ) ).xyz;");
  s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
varying vec3 vW; uniform float uT;
float net( vec2 p, float t ) { vec2 i = floor( p ), f = fract( p ); float a = 9., b = 9.; for ( int y = -1; y <= 1; y ++ ) for ( int x = -1; x <= 1; x ++ ) { vec2 g = vec2( x, y ), h = fract( sin( vec2( dot( i + g, vec2( 127.1, 311.7 ) ), dot( i + g, vec2( 269.5, 183.3 ) ) ) ) * 43758.5 ); float d = length( g + .5 + .42 * sin( t + 6.28 * h ) - f ); if ( d < a ) { b = a; a = d; } else if ( d < b ) b = d; } return pow( 1. - smoothstep( 0., .32, b - a ), 3. ); }`)
    .replace("#include <emissivemap_fragment>", "#include <emissivemap_fragment>\n{ vec2 q = vW.xz + .22 * sin( vW.zx * 2.3 + uT * .7 ); float patchy = smoothstep( -.25, .7, sin( q.x * 1.3 + uT * .3 ) * sin( q.y * 1.7 - uT * .2 ) + .25 * sin( q.x * 3.1 ) ); totalEmissiveRadiance += vec3( .85, .97, 1. ) * .8 * patchy * net( q * 1.7, uT ) * ( net( q * 2.3 + 4., - uT * .8 ) * 1.5 + .3 ); }");
};
floor.material.needsUpdate = true;
```

## GLSL

```glsl
float net(vec2 p,float t){vec2 i=floor(p),f=fract(p);float a=9.,b=9.;for(int y=-1;y<=1;y++)for(int x=-1;x<=1;x++){vec2 g=vec2(x,y),h=fract(sin(vec2(dot(i+g,vec2(127.1,311.7)),dot(i+g,vec2(269.5,183.3))))*43758.5);float d=length(g+.5+.42*sin(t+6.28*h)-f);if(d<a){b=a;a=d;}else if(d<b)b=d;}return pow(1.-smoothstep(0.,.32,b-a),3.);}
float caust(vec2 p,float t){p+=.22*sin(p.yx*2.3+t*.7);float patchy=smoothstep(-.25,.7,sin(p.x*1.3+t*.3)*sin(p.y*1.7-t*.2)+.25*sin(p.x*3.1));return patchy*net(p*1.7,t)*(net(p*2.3+4.,-t*.8)*1.5+.3);}
// use:
extra+=alb*vec3(.85,.97,1.)*2.6*caust(p.xz+p.y*.6,iTime)*max(n.y,.25);
```

`p` point, `n` normal, `v` towards the camera, `l` towards the sun, `extra` light added at the end. More ready functions: `/shader-art-coding`.

## Goes wrong when

- Caustics without water in the shot.
- A thick, even net: it looks like cracked tiles or marble. Thin lines, patchy, slow.
- The same strength up the whole wall.

Goes with: `/planar-reflection`. How all twelve work together: `code-video/LOOK.md`.
