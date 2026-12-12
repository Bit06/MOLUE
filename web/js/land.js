// The land: sky, terrain, roads, buildings and trees. Everything close to the bus is built
// as it moves, from real elevation and OpenStreetMap data. Trees are the one invention.
import * as THREE from "../vendor/three.module.min.js";
import { NODE, clamp, ease, hash, mix } from "./data.js";

const V = new THREE.Vector3(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), M = new THREE.Matrix4();
const UP = new THREE.Vector3(0, 1, 0), C = new THREE.Color();

export function canvasTexture(w, h, draw, repeat = false) {
  const c = document.createElement("canvas");
  c.width = w; c.height = h;
  draw(c.getContext("2d"), w, h);
  const t = new THREE.CanvasTexture(c);
  t.colorSpace = THREE.SRGBColorSpace;
  t.anisotropy = 8;
  if (repeat) t.wrapS = t.wrapT = THREE.RepeatWrapping;
  return t;
}

function speckle(g, w, h, n, spread, seed) {
  for (let i = 0; i < n; i++) {
    const v = hash(i, seed), r = 0.5 + 2.2 * hash(i, seed + 1);
    g.fillStyle = v > 0.5 ? `rgba(255,255,255,${spread * hash(i, seed + 4)})` : `rgba(0,0,0,${spread * hash(i, seed + 4)})`;
    g.fillRect(hash(i, seed + 2) * w, hash(i, seed + 3) * h, r, r);
  }
}

function noise(x, y) {
  const i = Math.floor(x), j = Math.floor(y), u = ease(0, 1, x - i), v = ease(0, 1, y - j);
  return mix(mix(hash(i, j), hash(i + 1, j), u), mix(hash(i, j + 1), hash(i + 1, j + 1), u), v);
}

const RGB = [0, 0, 0];
/** Colour of the ground near the bus: the satellite image, with finer patches of grass and red soil. */
function soil(geo, x, north, out) {
  const a = noise(x / 170, north / 170) * 0.6 + noise(x / 60, north / 60) * 0.4, [r, g, b] = geo.tint(x, north, RGB);
  out.setRGB(r, g, b, THREE.SRGBColorSpace);
  C.setRGB(0.36, 0.45, 0.2, THREE.SRGBColorSpace); out.lerp(C, 0.35 + 0.4 * ease(0.62, 0.25, a));
  C.setRGB(0.66, 0.44, 0.28, THREE.SRGBColorSpace); out.lerp(C, 0.42 * ease(0.62, 0.9, a));
  return out.multiplyScalar(0.92 + 0.25 * a);
}

// --- sky and light ----------------------------------------------------------
const SKY = [   // sun height, zenith, horizon, sunlight, sun strength, ambient strength
  [-0.25, 0x0b1430, 0x27304f, 0x6f86c9, 0.35, 0.9],
  [-0.04, 0x34508a, 0xe0a077, 0xffa468, 1.0, 1.7],
  [0.12, 0x5089c4, 0xf4d0a6, 0xffcf96, 2.6, 1.7],
  [0.38, 0x4b93d4, 0xd3e3ea, 0xfff0d6, 3.1, 1.5],
  [1.0, 0x3f8bd2, 0xcfe1ea, 0xfffaf0, 3.4, 1.6]];

export class Sky {
  constructor(scene) {
    this.scene = scene;
    this.sun = new THREE.DirectionalLight(0xffffff, 3);
    this.sun.castShadow = true;
    this.sun.shadow.mapSize.set(2048, 2048);
    this.sun.shadow.bias = -0.0004;
    this.sun.shadow.normalBias = 0.15;
    this.fill = new THREE.HemisphereLight(0xffffff, 0x8a7a58, 1.4);
    this.uniforms = { zenith: { value: new THREE.Color() }, horizon: { value: new THREE.Color() },
      sun: { value: new THREE.Vector3() }, glow: { value: new THREE.Color() }, drift: { value: 0 } };
    this.dome = new THREE.Mesh(new THREE.SphereGeometry(1, 32, 20), new THREE.ShaderMaterial({
      uniforms: this.uniforms, side: THREE.BackSide, depthWrite: false, depthTest: false, fog: false,
      vertexShader: "varying vec3 d; void main(){ d = position; gl_Position = projectionMatrix * vec4(mat3(modelViewMatrix) * position, 1.0); gl_Position.z = 0.0; }",
      fragmentShader: `uniform vec3 zenith, horizon, sun, glow; uniform float drift; varying vec3 d;
        float h2(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
        float n2(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
          return mix(mix(h2(i), h2(i + vec2(1, 0)), f.x), mix(h2(i + vec2(0, 1)), h2(i + vec2(1, 1)), f.x), f.y); }
        float fbm(vec2 p){ float a = 0.5, s = 0.0; for (int i = 0; i < 5; i++) { s += a * n2(p); p = p * 2.07 + 17.3; a *= 0.5; } return s; }
        void main(){ vec3 n = normalize(d); float h = max(n.y, 0.0);
          vec3 c = mix(horizon, zenith, pow(smoothstep(0.0, 0.75, h), 0.6));
          float s = max(dot(n, sun), 0.0);
          c += glow * (0.35 * pow(s, 8.0) * (1.0 - h) + 0.9 * smoothstep(0.9993, 0.9997, s) + 0.25 * pow(s, 220.0));
          if (n.y > 0.015) {                                   // fair-weather cloud, decoration only
            vec2 p = n.xz / (n.y + 0.12) * 1.5 + vec2(drift, drift * 0.4);
            float q = fbm(p), thick = smoothstep(0.5, 0.78, q), under = smoothstep(0.5, 0.95, fbm(p + sun.xz * 0.18));
            vec3 lit = mix(vec3(1.0), glow, 0.35) * mix(1.0, 0.74, under) * (0.35 + 0.65 * smoothstep(-0.05, 0.3, sun.y));
            c = mix(c, lit, thick * 0.85 * smoothstep(0.015, 0.16, n.y));
          }
          gl_FragColor = vec4(c, 1.0);
          #include <colorspace_fragment>
        }` }));
    this.dome.frustumCulled = false;
    this.dome.renderOrder = -10;
    this.fog = scene.fog = new THREE.FogExp2(0xffffff, 1e-4);
    scene.add(this.sun, this.sun.target, this.fill, this.dome);
  }

  update(seconds, focus, camera, dist) {
    // Seen from far above, always show the land in clear morning light.
    const h = mix((seconds % 86400) / 3600, 9.3, ease(35000, 90000, dist)), a = Math.PI * (h - 6.35) / 12.3, height = Math.sin(a);
    let i = 0;
    while (i < SKY.length - 2 && height > SKY[i + 1][0]) i++;
    const p = SKY[i], q = SKY[i + 1], t = clamp((height - p[0]) / (q[0] - p[0]), 0, 1);
    const u = this.uniforms;
    u.zenith.value.setHex(p[1]).lerp(C.setHex(q[1]), t);
    u.horizon.value.setHex(p[2]).lerp(C.setHex(q[2]), t);
    u.glow.value.setHex(p[3]).lerp(C.setHex(q[3]), t);
    const lift = Math.max(0.09, height);
    u.sun.value.set(Math.cos(a), Math.max(height, -0.2), 0.25).normalize();
    V.set(Math.cos(a), lift, 0.25).normalize();
    this.sun.color.copy(u.glow.value);
    this.sun.intensity = mix(p[4], q[4], t);
    this.fill.intensity = mix(p[5], q[5], t) * 1.15;
    this.fill.color.copy(u.zenith.value).lerp(C.set(0xffffff), 0.55);
    const r = clamp(dist * 1.5, 60, 900);
    // Move the shadow in whole steps of its own pixels, or its edges shimmer as the bus drives.
    const step = r / 1024, side = new THREE.Vector3(V.z, 0, -V.x).normalize(), over = new THREE.Vector3().crossVectors(V, side);
    const at = this.sun.target.position.copy(focus);
    at.addScaledVector(side, Math.round(focus.dot(side) / step) * step - focus.dot(side)).addScaledVector(over, Math.round(focus.dot(over) / step) * step - focus.dot(over));
    this.sun.position.copy(at).addScaledVector(V, 2500);
    u.drift.value = seconds / 9000;
    this.sun.castShadow = dist < 1400;
    const cam = this.sun.shadow.camera;
    if (Math.abs(cam.right - r) > r * 0.04) {
      cam.left = cam.bottom = -r; cam.right = cam.top = r; cam.near = 500; cam.far = 4500;
      cam.updateProjectionMatrix();
    }
    this.fog.color.copy(u.horizon.value);
    this.fog.density = 1 / Math.max(5200, dist * 5.5);
    this.dome.position.copy(camera.position);
    this.daylight = clamp((height + 0.04) / 0.2, 0, 1);
  }
}

// --- terrain -----------------------------------------------------------------
const CHUNK = 1000, REACH = 3100;

export class Land {
  constructor(scene, geo) {
    this.geo = geo;
    this.near = new THREE.Group();
    this.far = new THREE.Group();
    scene.add(this.near, this.far);
    this.chunks = new Map();
    this.busAt = { value: new THREE.Vector3(0, 0, -1) };       // the bus as the camera sees it
    this.hole = { value: new THREE.Vector4(0, 0, 0, 0) };       // x, z, radius drawn in detail
    this.grain = canvasTexture(512, 512, (g, w, h) => {
      g.fillStyle = "#e9e9e9"; g.fillRect(0, 0, w, h);
      speckle(g, w, h, 16000, 0.22, 3);
      for (let i = 0; i < 240; i++) {
        g.fillStyle = `rgba(${hash(i, 8) > 0.5 ? "40,70,20" : "90,50,20"},${0.05 + 0.1 * hash(i, 9)})`;
        g.beginPath(); g.arc(hash(i, 10) * w, hash(i, 11) * h, 4 + 18 * hash(i, 12), 0, 7); g.fill();
      }
    }, true);
    this.ground = new THREE.MeshLambertMaterial({ vertexColors: true, map: this.grain });
    this._far();
    this._road();
    this._sideRoads();
    this._buildings();
    this._trees();
    this._poles();
  }

  /** A material for land seen from a distance. It leaves a hole where the detailed ground is. */
  _photo(map, extra, uniforms = {}, options = {}) {
    const mat = new THREE.MeshLambertMaterial({ map, ...options });
    mat.onBeforeCompile = (s) => {
      Object.assign(s.uniforms, { hole: this.hole, squares: { value: this.squares }, midMap: { value: this.midMap } }, uniforms);
      s.vertexShader = s.vertexShader.replace("#include <common>", "#include <common>\nvarying vec2 flat2;")
        .replace("#include <begin_vertex>", "#include <begin_vertex>\nflat2 = position.xz;");
      s.fragmentShader = s.fragmentShader
        .replace("#include <common>", `#include <common>
          varying vec2 flat2; uniform vec4 hole; uniform sampler2D squares, midMap; uniform float shown;
          const vec4 box = ${this.box};`)
        .replace("void main() {", "void main() {\nif (distance(flat2, hole.xy) < hole.z) discard;")
        .replace("#include <map_fragment>", `#include <map_fragment>\n${extra.colour ?? ""}`)
        .replace("#include <dithering_fragment>", `#include <dithering_fragment>\n${extra.end ?? ""}`);
    };
    mat.customProgramCacheKey = () => extra.key;
    return mat;
  }

  /** Slope of the real land, so light falls the same way on every piece. */
  _normal(x, north, out, k) {
    const g = this.geo, r = 260, dx = (g.dem(x + r, north) - g.dem(x - r, north)) / (2 * r), dn = (g.dem(x, north + r) - g.dem(x, north - r)) / (2 * r);
    V.set(-dx, 1, dn).normalize().toArray(out, k);
  }

  _far() {
    const { geo } = this, m = geo.meta, skip = 3, w = Math.floor((m.cols - 1) / skip) + 1, h = Math.floor((m.rows - 1) / skip) + 1;
    const texture = (image) => {
      const t = new THREE.Texture(image);
      t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; t.needsUpdate = true;
      return t;
    };
    this.texture = texture;
    this.midMap = texture(geo.midImage);
    this.box = `vec4(${[m.west, -(m.south + (m.rows - 1) * m.grid), m.west + (m.cols - 1) * m.grid, -m.south].map((v) => v.toFixed(1)).join(", ")})`;
    // Which sharp squares are loaded, so the softer image steps aside under them.
    const xs = geo.photo.tiles.map((t) => t[0]), ys = geo.photo.tiles.map((t) => t[1]);
    this.first = [Math.min(...xs) - 1, Math.min(...ys) - 1];
    const cols = Math.max(...xs) - this.first[0] + 2, rows = Math.max(...ys) - this.first[1] + 2;
    this.squares = new THREE.DataTexture(new Uint8Array(cols * rows), cols, rows, THREE.RedFormat);
    this.squares.needsUpdate = true;

    this._wide();
    const pos = new Float32Array(w * h * 3), uv = new Float32Array(w * h * 2), nor = new Float32Array(pos.length), block = 40, blocks = new Map();
    for (let i = 0, k = 0, n = 0; i < h; i++) for (let j = 0; j < w; j++, k += 3, n += 2) {
      const x = m.west + j * skip * m.grid, north = m.south + i * skip * m.grid;
      pos[k] = x; pos[k + 1] = geo.terrain[i * skip * m.cols + j * skip] / 10 - 4; pos[k + 2] = -north;
      uv[n] = j * skip / (m.cols - 1); uv[n + 1] = i * skip / (m.rows - 1);
      this._normal(x, north, nor, k);
      if (i < h - 1 && j < w - 1) {
        const a = i * w + j, key = Math.floor(i / block) * 1000 + Math.floor(j / block);
        if (!blocks.has(key)) blocks.set(key, []);
        blocks.get(key).push(a, a + 1, a + w, a + 1, a + w + 1, a + w);
      }
    }
    const n = 2 ** geo.photo.level;
    const mat = this._photo(this.midMap, { key: "mid",
      colour: `float lat = radians(-flat2.y / ${m.ky.toFixed(2)} + ${m.lat0.toFixed(4)});
        ivec2 cell = ivec2(floor(vec2((flat2.x / ${m.kx.toFixed(4)} + ${(m.lon0 + 180).toFixed(4)}) / 360.0, (1.0 - asinh(tan(lat)) / PI) * 0.5) * ${n}.0)) - ivec2(${this.first.join(", ")});
        if (cell.x >= 0 && cell.y >= 0 && cell.x < ${cols} && cell.y < ${rows} && texelFetch(squares, cell, 0).r > 0.5) discard;`,
      end: "vec2 in2 = min(flat2 - box.xy, box.zw - flat2); gl_FragColor.a *= smoothstep(0.0, 14000.0, min(in2.x, in2.y));" }, {}, { transparent: true });
    const shared = { position: new THREE.BufferAttribute(pos, 3), normal: new THREE.BufferAttribute(nor, 3), uv: new THREE.BufferAttribute(uv, 2) };
    // Drawn in blocks that share one set of points, so the ones out of view cost nothing.
    for (const list of blocks.values()) {
      const part = new THREE.BufferGeometry(), box = new THREE.Box3();
      for (const [name, a] of Object.entries(shared)) part.setAttribute(name, a);
      part.setIndex(new THREE.BufferAttribute(new Uint32Array(list), 1));
      for (const v of list) box.expandByPoint(V.fromArray(pos, 3 * v));
      part.boundingSphere = box.getBoundingSphere(new THREE.Sphere());
      this.far.add(new THREE.Mesh(part, mat));
    }
    this.sharp = new Map(); this.loading = 0;
    // Prepare the sharp squares' shader now, or the first one to load makes the picture catch.
    const [tx, ty] = geo.photo.tiles[0];
    this.warm = this._square(tx, ty, this.midMap); this.far.add(this.warm);
  }

  /** The rest of the country and the sea, so the land never just stops. */
  _wide() {
    const { geo } = this, { cx, cy, half, grid, n } = geo.photo.wide, pos = new Float32Array(n * n * 3), uv = new Float32Array(n * n * 2), idx = new Uint32Array((n - 1) ** 2 * 6);
    for (let i = 0, k = 0, t = 0; i < n; i++) for (let j = 0; j < n; j++, k++) {
      pos.set([cx - half + j * grid, geo.wide[k] - 30, -(cy - half + i * grid)], 3 * k);
      uv.set([j / (n - 1), i / (n - 1)], 2 * k);
      if (i < n - 1 && j < n - 1) { idx.set([k, k + 1, k + n, k + 1, k + n + 1, k + n], t); t += 6; }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    g.setIndex(new THREE.BufferAttribute(idx, 1));
    g.computeVertexNormals();
    const mesh = new THREE.Mesh(g, this._photo(this.texture(geo.wideImage), { key: "wide",
      end: `float out2 = distance(flat2, vec2(${cx.toFixed(1)}, ${(-cy).toFixed(1)})); gl_FragColor.rgb = mix(gl_FragColor.rgb, fogColor, smoothstep(${(half * 0.62).toFixed(1)}, ${(half * 0.97).toFixed(1)}, out2));` },
      {}, { depthWrite: false }));
    mesh.renderOrder = -5; mesh.frustumCulled = false;      // painted first; everything nearer goes on top
    this.far.add(mesh);
  }

  /** One sharp square of the satellite image, faded in over the softer one. */
  _square(tx, ty, map) {
    const { geo } = this, m = geo.meta, n = 2 ** geo.photo.level, N = 33, pos = new Float32Array(N * N * 3), nor = new Float32Array(pos.length), uv = new Float32Array(N * N * 2), idx = [];
    for (let i = 0, k = 0; i < N; i++) for (let j = 0; j < N; j++, k++) {
      const u = j / (N - 1), v = i / (N - 1), x = ((tx + u) / n * 360 - 180 - m.lon0) * m.kx;
      const north = (Math.atan(Math.sinh(Math.PI * (1 - 2 * (ty + v) / n))) * 180 / Math.PI - m.lat0) * m.ky;
      pos.set([x, geo.dem(x, north) - 4, -north], 3 * k); uv.set([u, 1 - v], 2 * k);
      this._normal(x, north, nor, 3 * k);
      if (i < N - 1 && j < N - 1) idx.push(k, k + N, k + 1, k + 1, k + N, k + N + 1);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("normal", new THREE.BufferAttribute(nor, 3));
    g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    g.setIndex(idx);
    const shown = { value: 0 };
    const mesh = new THREE.Mesh(g, this._photo(map, { key: "square", colour: `
      vec2 at = (flat2 - box.xy) / (box.zw - box.xy);
      diffuseColor.rgb = mix(texture2D(midMap, vec2(at.x, 1.0 - at.y)).rgb, diffuseColor.rgb, shown);` }, { shown }));
    mesh.userData.shown = shown;
    return mesh;
  }

  _sharpen(x, z, dist, dt) {
    const { geo } = this, m = geo.meta, n = 2 ** geo.photo.level, reach = Math.max(9000, dist * 0.95);
    if (dist < 60000 && this.loading < 3) {
      let best = null, near = reach;
      for (const [tx, ty] of geo.photo.tiles) {
        if (this.sharp.has(`${tx},${ty}`)) continue;
        const px = ((tx + 0.5) / n * 360 - 180 - m.lon0) * m.kx, pn = (Math.atan(Math.sinh(Math.PI * (1 - 2 * (ty + 0.5) / n))) * 180 / Math.PI - m.lat0) * m.ky;
        const d = Math.hypot(px - x, -pn - z);
        if (d < near) { near = d; best = [tx, ty, px, -pn]; }
      }
      if (best) {
        const [tx, ty, px, pz] = best, key = `${tx},${ty}`, entry = { px, pz, cell: (ty - this.first[1]) * this.squares.image.width + tx - this.first[0] }, image = new Image();
        this.sharp.set(key, entry); this.loading++;
        image.src = `data/photo/${geo.photo.level}_${tx}_${ty}.jpg`;
        image.decode().then(() => {
          entry.mesh = this._square(tx, ty, this.texture(image)); this.far.add(entry.mesh);
          this.squares.image.data[entry.cell] = 255; this.squares.needsUpdate = true;
        }, () => setTimeout(() => this.sharp.delete(key), 5000)).finally(() => this.loading--);
      }
    }
    for (const [key, e] of this.sharp) {
      if (!e.mesh) continue;
      const s = e.mesh.userData.shown; s.value = Math.min(1, s.value + dt * 1.6);
      if (this.sharp.size > 110 && Math.hypot(e.px - x, e.pz - z) > reach * 1.5 + 8000) {
        this.far.remove(e.mesh); e.mesh.geometry.dispose(); e.mesh.material.map.dispose(); e.mesh.material.dispose();
        this.squares.image.data[e.cell] = 0; this.squares.needsUpdate = true; this.sharp.delete(key);
      }
    }
  }

  _chunk(a, b) {
    const n = CHUNK / NODE, pos = new Float32Array((n + 1) ** 2 * 3), col = new Float32Array(pos.length), uv = new Float32Array((n + 1) ** 2 * 2);
    const idx = new Uint16Array(n * n * 6), c = new THREE.Color();
    let k = 0, t = 0;
    for (let i = 0; i <= n; i++) for (let j = 0; j <= n; j++, k++) {
      const gi = a * n + j, gj = b * n + i, h = this.geo.node(gi, gj);
      pos.set([j * NODE, h, -i * NODE], k * 3);
      uv.set([j * NODE / 45, i * NODE / 45], k * 2);
      soil(this.geo, gi * NODE, gj * NODE, c).toArray(col, k * 3);
      if (i < n && j < n) { const v = k, r = n + 1; idx.set([v, v + 1, v + r, v + 1, v + r + 1, v + r], t); t += 6; }
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.BufferAttribute(col, 3));
    g.setAttribute("uv", new THREE.BufferAttribute(uv, 2));
    g.setIndex(new THREE.BufferAttribute(idx, 1));
    g.computeVertexNormals();
    const mesh = new THREE.Mesh(g, this.ground);
    mesh.position.set(a * CHUNK, 0, -b * CHUNK);
    mesh.receiveShadow = true;
    return mesh;
  }

  // --- roads ---------------------------------------------------------------
  _road() {
    // Cross-section across 30 m: shoulder, two lanes, median, two lanes, shoulder.
    const tex = canvasTexture(512, 512, (g, w, h) => {
      const m = w / 30;
      g.fillStyle = "#a06b45"; g.fillRect(0, 0, w, h);
      speckle(g, w, h, 5000, 0.25, 21);
      for (const x of [2.5, 17]) { g.fillStyle = "#4d4c4b"; g.fillRect(x * m, 0, 10.5 * m, h); }
      g.fillStyle = "#77804a"; g.fillRect(13.4 * m, 0, 3.2 * m, h);
      speckle(g, w, h, 9000, 0.12, 31);
      g.fillStyle = "#e8c33c"; g.fillRect(12.5 * m, 0, 0.16 * m, h); g.fillRect(17.35 * m, 0, 0.16 * m, h);
      g.fillStyle = "#ece9e0"; g.fillRect(3 * m, 0, 0.16 * m, h); g.fillRect(26.85 * m, 0, 0.16 * m, h);
      for (const x of [7.7, 22.15]) for (const y of [0, 0.5]) g.fillRect(x * m, y * h, 0.16 * m, h * 0.22);
    }, true);
    const mat = new THREE.MeshLambertMaterial({ map: tex, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 });
    const { geo } = this, r = geo.road, per = 100;
    for (let s = 0; s < geo.n - 1; s += per) {
      const e = Math.min(geo.n - 1, s + per), ox = r[3 * s], oz = -r[3 * s + 1];
      const pos = [], uv = [], idx = [], nor = [];
      for (let i = s; i <= e; i++) {
        const p = geo.at(i * geo.step), px = -p.dz, pz = p.dx;   // to the right of travel
        for (const side of [-15, 15]) {
          pos.push(p.x + px * side - ox, p.y, p.z + pz * side - oz);
          uv.push(side < 0 ? 0 : 1, (i - s) * geo.step / 24); nor.push(0, 1, 0);
        }
        if (i < e) { const v = (i - s) * 2; idx.push(v, v + 1, v + 2, v + 1, v + 3, v + 2); }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
      g.setAttribute("uv", new THREE.Float32BufferAttribute(uv, 2));
      g.setIndex(idx);
      const mesh = new THREE.Mesh(g, mat);
      mesh.position.set(ox, 0.02, oz);
      mesh.receiveShadow = true;
      mesh.userData.sample = (s + e) / 2;
      this.near.add(mesh);
      (this.roadMeshes ??= []).push(mesh);
    }
  }

  _sideRoads() {
    this.sideStart = [];
    let k = 0;
    for (let i = 0; i < this.geo.lineIndex.length; i += 3) { this.sideStart.push(k); k += this.geo.lineIndex[i]; }
    this.sideTiles = new Map();      // built in groups of 100 road samples, as they come near
    this.sideGroups = new Map();
    for (let q = 0; q < this.sideStart.length; q++) {
      const key = Math.floor(this.geo.lineIndex[3 * q + 2] / 100);
      if (!this.sideGroups.has(key)) this.sideGroups.set(key, []);
      this.sideGroups.get(key).push(q);
    }
    this.sideMat = new THREE.MeshLambertMaterial({ vertexColors: true, polygonOffset: true, polygonOffsetFactor: -1, polygonOffsetUnits: -1 });
  }

  _sideTile(key) {
    const { geo } = this, pos = [], col = [], idx = [], o = geo.at(key * 100 * geo.step);
    const look = [[8, 0x565351], [7, 0x5d5a57], [6, 0x6a6560], [4.5, 0xa4724d], [3, 0xa87a56]].map(([w, c]) => [w / 2, new THREE.Color(c)]);
    for (const q of this.sideGroups.get(key) ?? []) {
      const [half, c] = look[geo.lineIndex[3 * q + 1]], n = geo.lineIndex[3 * q], s = this.sideStart[q] * 2;
      let first = true;
      for (let i = 0; i < n - 1; i++) {
        const ax = geo.lines[s + 2 * i], an = geo.lines[s + 2 * i + 1], bx = geo.lines[s + 2 * i + 2], bn = geo.lines[s + 2 * i + 3];
        const len = Math.hypot(bx - ax, bn - an), nx = -(bn - an) / (len || 1), nn = (bx - ax) / (len || 1), parts = Math.max(1, Math.ceil(len / 14));
        for (let j = first ? 0 : 1; j <= parts; j++) {
          const x = mix(ax, bx, j / parts), north = mix(an, bn, j / parts), v = pos.length / 3;
          for (const w of [-half, half]) {
            const X = x + nx * w, N = north + nn * w;
            pos.push(X - o.x, geo.ground(X, -N) + 0.12, -N - o.z); col.push(c.r, c.g, c.b);
          }
          if (!first || j > 0) idx.push(v - 2, v - 1, v, v - 1, v + 1, v);
        }
        first = false;
      }
    }
    if (!idx.length) return null;
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
    g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
    const up = new Float32Array(pos.length);
    for (let i = 1; i < up.length; i += 3) up[i] = 1;
    g.setAttribute("normal", new THREE.BufferAttribute(up, 3));
    g.setIndex(idx);
    const m = new THREE.Mesh(g, this.sideMat);
    m.material.side = THREE.DoubleSide;
    m.position.set(o.x, 0, o.z);
    m.receiveShadow = true;
    return m;
  }

  /** Let the camera see the bus through anything that stands in between. */
  _seeThrough(mat) {
    mat.onBeforeCompile = (s) => {
      s.uniforms.busAt = this.busAt;
      s.fragmentShader = s.fragmentShader.replace("#include <common>", `#include <common>
uniform vec3 busAt;`)
        .replace("void main() {", `void main() {
          float along = dot(-vViewPosition, busAt) / dot(busAt, busAt), off = length(-vViewPosition - busAt * along);
          if (along > 0.0 && along < 0.93 && off < 11.0) {
            float keep = smoothstep(6.5, 11.0, off), grain = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
            if (grain >= keep) discard;
          }`);
    };
    mat.customProgramCacheKey = () => "see-through";
    return mat;
  }

  // --- buildings -------------------------------------------------------------
  _buildings() {
    const wall = new THREE.BoxGeometry(1, 1, 1).translate(0, 0.5, 0);
    // A gable roof with small eaves, ridge along the longer side.
    const roof = new THREE.BufferGeometry(), a = 0.54, b = 0.56;
    const P = { A: [-a, 0, b], B: [a, 0, b], C: [a, 0, -b], D: [-a, 0, -b], E: [-a, 1, 0], F: [a, 1, 0] };
    roof.setAttribute("position", new THREE.Float32BufferAttribute("ABF AFE CDE CEF BCF DAE".replace(/ /g, "").split("").flatMap((k) => P[k]), 3));
    roof.computeVertexNormals();
    const max = this.maxBuildings = 14000;
    const windows = canvasTexture(128, 64, (g, w, h) => {
      g.fillStyle = "#fff"; g.fillRect(0, 0, w, h);
      speckle(g, w, h, 600, 0.12, 41);
      g.fillStyle = "#4a4f52";
      for (const x of [14, 48, 100]) g.fillRect(x, 20, 15, 17);
      g.fillStyle = "#5a4334"; g.fillRect(74, 22, 13, 42);
      g.fillStyle = "rgba(120,70,40,.35)"; g.fillRect(0, 57, w, 7);
    });
    this.walls = new THREE.InstancedMesh(wall, this._seeThrough(new THREE.MeshLambertMaterial({ map: windows })), max);
    this.roofs = new THREE.InstancedMesh(roof, this._seeThrough(new THREE.MeshLambertMaterial({ side: THREE.DoubleSide })), max);
    for (const m of [this.walls, this.roofs]) {
      m.castShadow = m.receiveShadow = true; m.count = 0; m.frustumCulled = false; m.renderOrder = 2;
      m.setColorAt(0, C.set(0xffffff));
      this.near.add(m);
    }
    this.wallTint = [0xe6d9bd, 0xd8c8a6, 0xeee7d8, 0xc9b393, 0xd9b48c, 0xbfc7bd, 0xe8dcc8, 0xc4a98a].map((c) => new THREE.Color(c));
    this.roofTint = [0x7c4a33, 0x8a5238, 0x6b4231, 0x95603f, 0x9aa0a2, 0x86898a, 0x7d3b2f, 0x4f6f88, 0xa5a9a8, 0x74503c].map((c) => new THREE.Color(c));
    this.occupied = new Set();
  }

  *_fillBuildings(sample) {
    const b = this.geo.buildings, rows = b.length / 8;
    let lo = 0, hi = rows;
    while (lo < hi) { const c = (lo + hi) >> 1; if (b[8 * c + 7] < sample - 130) lo = c + 1; else hi = c; }
    // In dense cities keep an even sample rather than cutting off one end.
    let end = lo;
    while (end < rows && b[8 * end + 7] < sample + 130) end++;
    const stride = Math.max(1, (end - lo) / this.maxBuildings);
    let n = 0;
    const occupied = new Set();
    for (let f = lo; f < end && n < this.maxBuildings; f += stride) {
      const i = Math.floor(f), x = b[8 * i], north = b[8 * i + 1], w = b[8 * i + 2], d = b[8 * i + 3], angle = b[8 * i + 4], tag = b[8 * i + 5];
      const area = w * d, big = area > 350, storeys = big ? 1 + Math.floor(hash(i, 1) * 3) : hash(i, 1) > 0.85 && area > 90 ? 2 : 1;
      const h = tag > 6 ? tag : 3.1 * storeys + 0.4 * hash(i, 2), y = this.geo.ground(x, -north) - 0.4;
      Q.setFromAxisAngle(UP, angle);
      this.walls.setMatrixAt(n, M.compose(V.set(x, y, -north), Q, S.set(w, h + 0.4, d)));
      this.walls.setColorAt(n, C.copy(this.wallTint[Math.floor(hash(i, 3) * 8)]).multiplyScalar(0.85 + 0.2 * hash(i, 4)));
      const rise = Math.min(Math.min(w, d) * 0.24, 4);
      if (w < d) Q.setFromAxisAngle(UP, angle + Math.PI / 2);
      this.roofs.setMatrixAt(n, M.compose(V.set(x, y + h + 0.38, -north), Q, S.set(Math.max(w, d), rise, Math.min(w, d))));
      this.roofs.setColorAt(n, C.copy(this.roofTint[Math.floor(hash(i, 5) * 10)]).multiplyScalar(0.8 + 0.35 * hash(i, 6)));
      n++;
      if (n % 150 === 0) yield;
      const r = Math.max(w, d) / 2 + 4;
      for (let p = x - r; p <= x + r + 11; p += 12) for (let q = north - r; q <= north + r + 11; q += 12) occupied.add(Math.floor(p / 12) * 65536 + Math.floor(q / 12));
    }
    this.occupied = occupied;
    for (const m of [this.walls, this.roofs]) { m.count = n; m.instanceMatrix.needsUpdate = m.instanceColor.needsUpdate = true; }
  }

  // --- trees -----------------------------------------------------------------
  _trees() {
    const blob = (r, x, y, z, s, detail = 0) => {
      const g = new THREE.IcosahedronGeometry(r, detail), p = g.attributes.position;
      for (let i = 0; i < p.count; i++) {
        const k = 0.82 + 0.36 * hash(Math.round(p.getX(i) * 90) + Math.round(p.getY(i) * 50) * 7, Math.round(p.getZ(i) * 90) + s);
        p.setXYZ(i, p.getX(i) * k + x, p.getY(i) * k * 0.78 + y, p.getZ(i) * k + z);
      }
      return g;
    };
    const join = (parts) => {                       // [geometry, colour] pairs into one
      const pos = [], col = [];
      for (const [g0, c0, shade] of parts) {
        const g = g0.index ? g0.toNonIndexed() : g0, p = g.attributes.position, c = new THREE.Color(c0);
        g.computeBoundingBox();
        const { min, max } = g.boundingBox;
        for (let i = 0; i < p.count; i++) {
          const k = shade ? mix(0.62, 1.12, (p.getY(i) - min.y) / (max.y - min.y)) : 1;
          pos.push(p.getX(i), p.getY(i), p.getZ(i)); col.push(c.r * k, c.g * k, c.b * k);
        }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
      g.computeVertexNormals();
      return g;
    };
    const trunk = (r, h) => new THREE.CylinderGeometry(r * 0.6, r, h, 5).translate(0, h / 2, 0);
    const broad = join([[trunk(0.32, 4), 0x5b4634], [blob(2.9, 0, 5.8, 0, 1, 1), 0x4f7332, 1], [blob(2.1, 1.9, 4.9, 0.7, 2), 0x456a2d, 1], [blob(2, -1.6, 5.2, -1.1, 3), 0x58793a, 1]]);
    const fronds = [];
    for (let i = 0; i < 11; i++) {
      const g = new THREE.BufferGeometry(), L = 3.6, w = 0.42;
      const pt = (t, s) => [L * t * (1 - 0.18 * t), 0.9 * t - 2.4 * t * t, s * w * (1 - t * 0.85)];
      const v = [];
      for (const [t0, t1] of [[0, 0.4], [0.4, 0.75], [0.75, 1]]) for (const p of [[t0, -1], [t1, -1], [t0, 1], [t0, 1], [t1, -1], [t1, 1]]) v.push(...pt(...p));
      g.setAttribute("position", new THREE.Float32BufferAttribute(v, 3));
      g.rotateZ(hash(i, 77) * 0.5 - 0.1).rotateY(i * 2.39).translate(0, 8, 0);
      fronds.push([g, i % 2 ? 0x5d8038 : 0x4c7030]);
    }
    const palm = join([[trunk(0.24, 8.1), 0x76624a], ...fronds]);
    const shrub = join([[blob(1.1, 0, 0.6, 0, 5, 1), 0x63803d, 1], [blob(0.8, 0.9, 0.4, 0.3, 6), 0x728643, 1]]);
    this.trees = [broad, palm, shrub].map((g, i) => {
      const m = new THREE.InstancedMesh(g, this._seeThrough(new THREE.MeshLambertMaterial({ vertexColors: true, side: i === 1 ? THREE.DoubleSide : THREE.FrontSide })), 5000);
      m.castShadow = true; m.receiveShadow = i === 2; m.count = 0; m.frustumCulled = false; m.renderOrder = 2;
      m.setColorAt(0, C.set(0xffffff));
      this.near.add(m);
      return m;
    });
  }

  // --- power line --------------------------------------------------------------
  _poles() {
    const pole = new THREE.CylinderGeometry(0.11, 0.17, 9, 6).translate(0, 4.5, 0).toNonIndexed(), arm = new THREE.BoxGeometry(0.12, 0.14, 2.2).translate(0, 8.5, 0).toNonIndexed(), g = new THREE.BufferGeometry();
    for (const k of ["position", "normal"]) g.setAttribute(k, new THREE.Float32BufferAttribute([...pole.attributes[k].array, ...arm.attributes[k].array], 3));
    this.poles = new THREE.InstancedMesh(g, new THREE.MeshLambertMaterial({ color: 0x8b8274 }), 60);
    this.poles.castShadow = true; this.poles.frustumCulled = false; this.poles.count = 0; this.poles.renderOrder = 2;
    this.wires = new THREE.LineSegments(new THREE.BufferGeometry(), new THREE.LineBasicMaterial({ color: 0x2b2a28, transparent: true, opacity: 0.55 }));
    this.wires.frustumCulled = false;
    this.near.add(this.poles, this.wires);
  }

  _fillPoles(sample) {
    const { geo } = this, gap = 55, mid = Math.round(sample * geo.step / gap), v = [];
    let n = 0, last = null;
    for (let i = mid - 18; i <= mid + 18; i++) {
      const m = i * gap;
      if (m < 0 || m > geo.meta.length) { last = null; continue; }
      const p = geo.at(m), x = p.x + p.dz * 21, z = p.z - p.dx * 21;
      if (this.occupied.has(Math.floor(x / 12) * 65536 + Math.floor(-z / 12))) { last = null; continue; }
      const y = geo.ground(x, z) - 0.3;
      this.poles.setMatrixAt(n++, M.compose(V.set(x, y, z), Q.setFromAxisAngle(UP, -Math.atan2(p.dz, p.dx)), S.setScalar(1)));
      const tops = [-0.95, 0, 0.95].map((o) => [x - p.dz * o, y + 8.6, z + p.dx * o]);
      if (last) tops.forEach((b, w) => {
        const a = last[w], at = (t) => [mix(a[0], b[0], t), mix(a[1], b[1], t) - 3.2 * t * (1 - t), mix(a[2], b[2], t)];
        for (let k = 0; k < 6; k++) v.push(...at(k / 6), ...at((k + 1) / 6));
      });
      last = tops;
    }
    this.poles.count = n; this.poles.instanceMatrix.needsUpdate = true;
    this.wires.geometry.dispose();
    this.wires.geometry = new THREE.BufferGeometry().setAttribute("position", new THREE.Float32BufferAttribute(v, 3));
  }

  /** How built-up it is around a point, from 0 to 1. */
  crowded(x, z) {
    let n = 0;
    for (let i = 0; i < 24; i++) { const a = i * 2.4, r = 16 + i * 1.5; n += this.occupied.has(Math.floor((x + Math.cos(a) * r) / 12) * 65536 + Math.floor((-z + Math.sin(a) * r) / 12)); }
    return Math.min(1, n / 7);
  }

  *_fillTrees(x, z) {
    const { geo } = this, cell = 19, R = 1000, ci = Math.round(x / cell), cj = Math.round(-z / cell), n = Math.floor(R / cell), count = [0, 0, 0];
    for (let a = -n; a <= n; a++) for (let b = -n; b <= n; b++) {
      if (b === -n && a % 3 === 0) yield;
      const i = ci + a, j = cj + b, roll = hash(i, j), d = Math.hypot(a, b) * cell;
      if (d > R || (d > 480 && roll > 0.5)) continue;
      const X = (i + hash(i, j + 9999) * 0.9) * cell, N = (j + hash(i + 9999, j) * 0.9) * cell;
      const thick = 0.5 + 0.5 * Math.sin(X / 170 + Math.sin(N / 120)) * Math.sin(N / 210 + 1);
      if (roll > 0.12 + 0.6 * thick * thick) continue;
      if (this.occupied.has(Math.floor(X / 12) * 65536 + Math.floor(N / 12))) continue;
      const [k, road] = geo.nearestRoad(X, N);
      if (k >= 0 && road < 25) continue;
      const pick = hash(i + 5, j + 7), type = pick < 0.42 ? 0 : pick < 0.6 ? 1 : 2, m = this.trees[type];
      if (count[type] >= 5000) continue;
      const s = (0.65 + 0.75 * hash(i + 1, j + 3)) * (1 - ease(R * 0.8, R, d) * 0.6);
      Q.setFromAxisAngle(UP, hash(i, j + 1) * 6.28);
      m.setMatrixAt(count[type], M.compose(V.set(X, geo.ground(X, -N) - 0.15, -N), Q, S.set(s, s * (0.9 + 0.3 * hash(i + 2, j)), s)));
      m.setColorAt(count[type]++, C.setScalar(0.8 + 0.35 * hash(i + 4, j)));
    }
    this.trees.forEach((m, i) => { m.count = count[i]; m.instanceMatrix.needsUpdate = m.instanceColor.needsUpdate = true; });
  }

  // --- keep the detail around the bus ---------------------------------------
  /** `goal` is where the camera is heading, so the ground is ready before it lands. */
  update(focus, metres, dist, exaggerate, goal, dt) {
    this.far.scale.y = exaggerate;
    this._sharpen(goal.at.x, goal.at.z, Math.max(dist, goal.dist), dt);
    this.near.visible = dist < 5500;
    if (Math.min(dist, goal.dist) >= 5500) { this.hole.value.z = 0; return; }
    const { x, z } = goal.hold ? focus : goal.at, ci = Math.floor(x / CHUNK), cj = Math.floor(-z / CHUNK);
    let missing = REACH, built = 0;
    const want = [];
    for (let a = ci - 4; a <= ci + 4; a++) for (let b = cj - 4; b <= cj + 4; b++) {
      const d = Math.hypot((a + 0.5) * CHUNK - x, (b + 0.5) * CHUNK + z);
      if (d < REACH + 300) want.push([d, a, b]);
    }
    want.sort((p, q) => p[0] - q[0]);
    const began = performance.now(), keep = new Set();
    for (const [d, a, b] of want) {
      const key = `${a},${b}`;
      keep.add(key);
      if (this.chunks.has(key)) continue;
      if (built && performance.now() - began > 4) { missing = Math.min(missing, d - 720); continue; }
      const mesh = this._chunk(a, b);
      this.chunks.set(key, mesh); this.near.add(mesh); built++;
    }
    for (const [key, mesh] of this.chunks) if (!keep.has(key)) { this.near.remove(mesh); mesh.geometry.dispose(); this.chunks.delete(key); }
    this.hole.value.set(x, z, this.near.visible ? Math.max(0, Math.min(missing, REACH - 450)) : 0, 0);
    if (goal.hold) return;

    const sample = metres / this.geo.step, tile = Math.floor(sample / 100);
    for (const m of this.roadMeshes) m.visible = Math.abs(m.userData.sample - sample) < 500;
    for (let k = tile - 2; k <= tile + 2; k++) if (!this.sideTiles.has(k) && performance.now() - began < 6) {
      const m = this._sideTile(k); this.sideTiles.set(k, m); if (m) this.near.add(m);
    }
    for (const [k, m] of this.sideTiles) if (Math.abs(k - tile) > 3) { if (m) { this.near.remove(m); m.geometry.dispose(); } this.sideTiles.delete(k); }
    // Buildings and trees are placed a few at a time, so no single frame has to wait for them.
    const trees = dist < 1600;
    for (const m of [...this.trees, this.poles, this.wires]) m.visible = trees;
    if (!this.job) {
      if (this.builtAt === undefined || Math.abs(this.builtAt - sample) > 25) { this.builtAt = sample; this.job = this._fillBuildings(sample); this.treesAt = null; }
      else if (Math.min(dist, goal.dist) < 1600 && (!this.treesAt || Math.hypot(this.treesAt[0] - x, this.treesAt[1] - z) > 220)) { this.treesAt = [x, z]; this._fillPoles(sample); this.job = this._fillTrees(x, z); }
    }
    while (this.job && performance.now() - began < 8) if (this.job.next().done) this.job = null;
  }
}
