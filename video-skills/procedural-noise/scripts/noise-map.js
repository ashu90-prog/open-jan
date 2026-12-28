// Seamless noise as a height field, and as a texture. Deterministic: same seed, same picture.
export function noiseMap(size = 512, cells = 8, octaves = 5, seed = 1) {
  const out = new Float32Array(size * size), h = (x, y, p) => { let n = (((x % p) + p) % p) * 374761393 + (((y % p) + p) % p) * 668265263 + seed * 144665; n = Math.imul(n ^ (n >>> 13), 1274126177); return ((n ^ (n >>> 16)) >>> 0) / 4294967295; };
  let amp = 1, sum = 0;
  for (let o = 0, p = cells; o < octaves; o++, p *= 2, amp *= .5) {
    sum += amp;
    for (let y = 0; y < size; y++) for (let x = 0; x < size; x++) {
      const u = x / size * p, v = y / size * p, i = Math.floor(u), j = Math.floor(v); let a = u - i, b = v - j; a = a * a * (3 - 2 * a); b = b * b * (3 - 2 * b);
      out[y * size + x] += amp * ((h(i, j, p) * (1 - a) + h(i + 1, j, p) * a) * (1 - b) + (h(i, j + 1, p) * (1 - a) + h(i + 1, j + 1, p) * a) * b);
    }
  }
  return out.map(x => x / sum);
}
// paint(value 0..1, x, y) returns [r, g, b] 0..255. color: true for a colour map, false for normal, roughness and height data.
export function toTexture(THREE, map, paint, { color = false, repeat = 1 } = {}) {
  const size = Math.sqrt(map.length), d = new Uint8Array(size * size * 4);
  for (let i = 0; i < map.length; i++) { const c = paint(map[i], i % size, Math.floor(i / size)); d[i * 4] = c[0]; d[i * 4 + 1] = c[1]; d[i * 4 + 2] = c[2]; d[i * 4 + 3] = 255; }
  const t = new THREE.DataTexture(d, size, size); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.repeat.set(repeat, repeat); t.magFilter = THREE.LinearFilter; t.minFilter = THREE.LinearMipmapLinearFilter;
  t.generateMipmaps = true; t.anisotropy = 8; t.colorSpace = color ? THREE.SRGBColorSpace : THREE.NoColorSpace; t.needsUpdate = true; return t;
}
