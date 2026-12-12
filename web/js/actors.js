// The bus, the roadside receivers, the schools, and the files moving between them.
import * as THREE from "../vendor/three.module.min.js";
import { ease, hash } from "./data.js";
import { canvasTexture } from "./land.js";

export const CLASS_COLOR = { exam: 0xe8603c, notice: 0xe8603c, core: 0x3d7fe8, enrichment: 0x12b5a0 };
const lambert = (color, extra = {}) => new THREE.MeshLambertMaterial({ color, ...extra });
const box = (w, h, d, mat, x = 0, y = 0, z = 0) => {
  const m = new THREE.Mesh(new THREE.BoxGeometry(w, h, d), mat);
  m.position.set(x, y, z);
  return m;
};
const shadows = (g) => { g.traverse((o) => { if (o.isMesh) o.castShadow = o.receiveShadow = true; }); return g; };

/** An interstate coach, 12 m long, in molue yellow with the two black stripes. Faces +x. */
export function buildBus() {
  const g = new THREE.Group(), L = 12, H = 3.1, W = 2.5, base = 0.45;
  const yellow = new THREE.MeshStandardMaterial({ color: 0xf2b40c, roughness: 0.34, metalness: 0.05 });
  const glass = new THREE.MeshStandardMaterial({ color: 0x1c2a33, roughness: 0.06, metalness: 0.75 });
  const black = lambert(0x1a1815), grey = lambert(0x8d8f8e);
  const s = new THREE.Shape();
  s.moveTo(-L / 2 + 0.25, 0); s.lineTo(L / 2 - 0.1, 0); s.quadraticCurveTo(L / 2, 0, L / 2, 0.2);
  s.lineTo(L / 2 - 0.02, 1.15); s.lineTo(L / 2 - 0.45, H - 0.35); s.quadraticCurveTo(L / 2 - 0.55, H, L / 2 - 1.0, H);
  s.lineTo(-L / 2 + 0.4, H); s.quadraticCurveTo(-L / 2, H, -L / 2, H - 0.4); s.lineTo(-L / 2, 0.25); s.quadraticCurveTo(-L / 2, 0, -L / 2 + 0.25, 0);
  const body = new THREE.Mesh(new THREE.ExtrudeGeometry(s, { depth: W - 0.16, bevelSize: 0.08, bevelThickness: 0.08, bevelSegments: 3, curveSegments: 8 }), yellow);
  body.position.set(0, base, -W / 2 + 0.08);
  g.add(body);
  const sign = canvasTexture(1024, 128, (c, w, h) => {
    c.fillStyle = "#f2b40c"; c.fillRect(0, 0, w, h);
    c.fillStyle = "#1a1815"; c.fillRect(0, 8, w, 20); c.fillRect(0, 100, w, 20);
    c.font = "800 66px Overpass, sans-serif"; c.textAlign = "center"; c.textBaseline = "middle";
    c.fillText("MOLUE     LAGOS – OGBOMOSO", w / 2, 67);
  });
  for (const side of [1, -1]) {
    const z = side * (W / 2 + 0.012);
    const band = new THREE.Mesh(new THREE.PlaneGeometry(L - 1.2, 0.95), glass);
    band.position.set(-0.35, base + 2.1, z); if (side < 0) band.rotation.y = Math.PI;
    const strip = new THREE.Mesh(new THREE.PlaneGeometry(L - 0.5, 1.15), new THREE.MeshStandardMaterial({ map: sign, roughness: 0.4 }));
    strip.position.set(0, base + 0.98, z); if (side < 0) strip.rotation.y = Math.PI;
    g.add(band, strip);
    for (let i = 0; i < 7; i++) g.add(box(0.1, 0.97, 0.02, yellow, -5 + i * 1.55, base + 2.1, side * (W / 2 + 0.02)));
    g.add(box(0.12, 0.45, 0.28, black, L / 2 + 0.1, base + 2.0, side * (W / 2 + 0.2)));
  }
  const shield = new THREE.Mesh(new THREE.PlaneGeometry(W - 0.25, 1.5), glass);
  shield.position.set(L / 2 - 0.2, base + 1.93, 0); shield.rotation.set(0, Math.PI / 2, 0); shield.rotateX(-0.222);
  const rear = new THREE.Mesh(new THREE.PlaneGeometry(W - 0.5, 0.9), glass);
  rear.position.set(-L / 2 - 0.09, base + 2.1, 0); rear.rotation.y = -Math.PI / 2;
  g.add(shield, rear, box(0.16, 0.32, W, black, L / 2 + 0.02, base + 0.18, 0), box(0.16, 0.32, W, black, -L / 2 - 0.02, base + 0.18, 0));
  g.userData.lamps = [];
  for (const z of [-0.95, 0.95]) {
    const lamp = box(0.08, 0.2, 0.42, new THREE.MeshBasicMaterial({ color: 0xfff4cf }), L / 2 + 0.05, base + 0.62, z);
    g.userData.lamps.push(lamp);
    g.add(lamp, box(0.08, 0.3, 0.2, new THREE.MeshBasicMaterial({ color: 0xb3261c }), -L / 2 - 0.1, base + 0.75, z));
  }
  const tyre = new THREE.CylinderGeometry(0.5, 0.5, 0.32, 20).rotateX(Math.PI / 2), hub = new THREE.CylinderGeometry(0.24, 0.24, 0.34, 8).rotateX(Math.PI / 2);
  g.userData.wheels = [];
  for (const x of [3.9, -2.7, -4.0]) for (const z of [-1.1, 1.1]) {
    const w = new THREE.Group();
    w.add(new THREE.Mesh(tyre, black), new THREE.Mesh(hub, grey));
    w.renderOrder = 8; w.position.set(x, 0.5, z);
    g.userData.wheels.push(w); g.add(w);
  }
  // Roof: luggage rack, and the storage box with its Wi-Fi antenna.
  g.add(box(5.4, 0.12, 1.9, grey, -2.4, base + H + 0.2, 0), box(1.3, 0.5, 0.95, lambert(0xe9e7df), 2.4, base + H + 0.34, 0));
  const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.05, 1.3, 6), black);
  mast.position.set(2.8, base + H + 1.15, 0);
  g.add(mast);
  g.userData.antenna = new THREE.Vector3(2.8, base + H + 1.7, 0);
  return shadows(g);
}

export function buildReceiver(atStop) {
  const g = new THREE.Group(), steel = lambert(0xb9bcba), dark = lambert(0x24211c), yellow = lambert(0xf2b40c);
  const pole = new THREE.Mesh(new THREE.CylinderGeometry(0.09, 0.15, 7, 10), steel);
  pole.position.y = 3.5;
  const base = box(0.9, 0.35, 0.9, lambert(0xa9a296), 0, 0.1, 0);
  const panel = box(0.16, 1.0, 0.38, lambert(0xf3f1ea), 0, 6.2, 0.26);
  const solar = box(1.7, 0.06, 1.1, new THREE.MeshPhongMaterial({ color: 0x17304d, shininess: 110, specular: 0x7fa6d0 }), 0, 7.15, 0);
  solar.rotation.z = -0.22;
  const dish = new THREE.Mesh(new THREE.SphereGeometry(0.42, 14, 8, 0, 6.3, 0, 1.1), lambert(0xeae8e0, { side: THREE.DoubleSide }));
  dish.position.set(0, 5.1, -0.3); dish.rotation.x = -Math.PI / 2;
  g.add(pole, base, panel, solar, dish, box(0.5, 0.75, 0.32, lambert(0xdedbd0), 0, 1.7, 0.2));
  for (let i = 0; i < 5; i++) { const b = new THREE.Mesh(new THREE.CylinderGeometry(0.155, 0.16, 0.3, 10), i % 2 ? dark : yellow); b.position.y = 0.45 + i * 0.3; g.add(b); }
  if (atStop) {     // a small shelter beside the pole
    const roof = box(5.2, 0.12, 2.3, lambert(0x8a5238), 5.2, 2.75, 0);
    roof.rotation.x = -0.08;
    g.add(roof, box(4.9, 0.12, 0.5, lambert(0x7b5a3d), 5.2, 0.55, -0.5), box(4.9, 1.5, 0.08, lambert(0xd9cfb8), 5.2, 1.35, -0.95), box(6, 0.18, 3, lambert(0xb5ac9c), 5.2, 0, 0));
    for (const [x, z] of [[2.8, -0.9], [7.6, -0.9], [2.8, 0.9], [7.6, 0.9]]) g.add(box(0.1, 2.7, 0.1, steel, x, 1.35, z));
  }
  g.userData.antenna = new THREE.Vector3(0, 6.3, 0.4);
  return shadows(g);
}

export function buildSchool(seed) {
  const g = new THREE.Group(), wall = lambert([0xe9d9b0, 0xd9e2d4, 0xe8cfae][Math.floor(hash(seed) * 3)]), roofMat = lambert([0x7c4a33, 0x3f6a8a, 0x8d9294][Math.floor(hash(seed, 2) * 3)], { side: THREE.DoubleSide });
  const block = (w, d, x, z, turn) => {
    const b = new THREE.Group();
    b.add(box(w, 3.2, d, wall, 0, 1.6, 0));
    const r = new THREE.Mesh(new THREE.CylinderGeometry(0.01, d * 0.75, 2, 4, 1).rotateY(Math.PI / 4), roofMat);
    r.scale.set((w + 1.4) / (d * 1.06), 1, 1); r.position.y = 4.15;
    b.add(r);
    for (let i = 0; i < Math.floor(w / 4); i++) b.add(box(1.5, 1.2, 0.06, lambert(0x3c4a4e), -w / 2 + 2.2 + i * 4, 1.9, d / 2 + 0.02), box(1, 2.2, 0.06, lambert(0x5b3f2d), -w / 2 + 3.9 + i * 4, 1.1, d / 2 + 0.02));
    b.position.set(x, 0, z); b.rotation.y = turn;
    return b;
  };
  g.add(block(34, 8, 0, -14, 0), block(24, 8, -20, 6, Math.PI / 2), box(58, 0.1, 44, lambert(0xb08358), 0, 0, 0));
  const mast = new THREE.Mesh(new THREE.CylinderGeometry(0.08, 0.14, 11, 8), lambert(0xb9bcba));
  mast.position.set(12, 5.5, -8);
  const flag = box(2.4, 1.3, 0.05, lambert(0x1d7a45), 5.3, 7.2, 6);
  const staff = new THREE.Mesh(new THREE.CylinderGeometry(0.05, 0.07, 8, 6), lambert(0xe6e6e0));
  staff.position.set(4, 4, 6);
  g.add(mast, staff, flag);
  g.userData.antenna = new THREE.Vector3(12, 10.8, -8);
  return shadows(g);
}

/** Lines that keep a constant width on screen. `points` is a flat list of x, y, z. */
export class ScreenLine {
  constructor(points, color, width, { dash = 0, depthTest = false } = {}) {
    const n = points.length / 3 - 1, a = new Float32Array(n * 12), b = new Float32Array(n * 12), k = new Float32Array(n * 12), idx = new Uint32Array(n * 6);
    let run = 0;
    for (let i = 0; i < n; i++) {
      const p = points.slice(3 * i, 3 * i + 3), q = points.slice(3 * i + 3, 3 * i + 6);
      const len = Math.hypot(q[0] - p[0], q[1] - p[1], q[2] - p[2]);
      for (let c = 0; c < 4; c++) {
        a.set(p, i * 12 + c * 3); b.set(q, i * 12 + c * 3);
        k.set([c & 1 ? 1 : -1, c >> 1, run + (c >> 1) * len], i * 12 + c * 3);
      }
      run += len;
      const v = i * 4;
      idx.set([v, v + 1, v + 2, v + 1, v + 3, v + 2], i * 6);
    }
    const g = new THREE.BufferGeometry();
    g.setAttribute("position", new THREE.BufferAttribute(a, 3));
    g.setAttribute("other", new THREE.BufferAttribute(b, 3));
    g.setAttribute("corner", new THREE.BufferAttribute(k, 3));
    g.setIndex(new THREE.BufferAttribute(idx, 1));
    this.uniforms = { color: { value: new THREE.Color(color) }, opacity: { value: 1 }, width: { value: width },
      view: { value: new THREE.Vector2(1, 1) }, dash: { value: dash } };
    this.mesh = new THREE.Mesh(g, new THREE.ShaderMaterial({
      uniforms: this.uniforms, transparent: true, depthTest, depthWrite: false, side: THREE.DoubleSide,
      vertexShader: `attribute vec3 other, corner; uniform vec2 view; uniform float width; varying float run;
        void main(){ vec4 a = projectionMatrix * modelViewMatrix * vec4(position, 1.0), b = projectionMatrix * modelViewMatrix * vec4(other, 1.0);
          float near = 0.1; run = corner.z;
          if (a.w < near && b.w < near) { gl_Position = vec4(2.0, 2.0, 2.0, 1.0); return; }
          if (a.w < near) a = mix(a, b, (near - a.w) / (b.w - a.w)); else if (b.w < near) b = mix(b, a, (near - b.w) / (a.w - b.w));
          vec2 d = (b.xy / b.w - a.xy / a.w) * view; d = length(d) > 1e-5 ? normalize(d) : vec2(1.0, 0.0);
          vec4 p = corner.y < 0.5 ? a : b;
          vec2 o = vec2(-d.y, d.x) * corner.x * width + d * (corner.y * 2.0 - 1.0) * width * 0.4;
          p.xy += o / view * p.w; gl_Position = p; }`,
      fragmentShader: `uniform vec3 color; uniform float opacity, dash; varying float run;
        void main(){ if (dash > 0.0 && fract(run / dash) > 0.55) discard; gl_FragColor = vec4(color, opacity);
          #include <colorspace_fragment>
        }` }));
    this.mesh.frustumCulled = false;
  }
}

const WHITE = new THREE.Color(0xffffff), P = new THREE.Vector3(), M = new THREE.Matrix4(), Q = new THREE.Quaternion(), S = new THREE.Vector3(), E = new THREE.Euler(), C = new THREE.Color();

/** Files in flight, drawn as small blocks hopping from one antenna to the other. */
export class Packets {
  constructor(scene, max = 700) {
    const mat = new THREE.MeshBasicMaterial({ fog: false });
    this.mesh = new THREE.InstancedMesh(new THREE.BoxGeometry(1, 1, 1), mat, max);
    this.mesh.frustumCulled = false; this.mesh.setColorAt(0, C.set(0xffffff));
    this.max = max; this.n = 0;
    scene.add(this.mesh);
  }
  begin() { this.n = 0; }
  stream(from, to, cls, time, { count = 12, size = 0.4, arc = 0.15, speed = 0.6, seed = 0 } = {}) {
    const span = from.distanceTo(to), base = C.set(CLASS_COLOR[cls]).getHex();
    for (let i = 0; i < count && this.n < this.max; i++) {
      const t = (time * speed + i / count + seed) % 1;
      P.lerpVectors(from, to, t);
      P.y += Math.sin(t * Math.PI) * span * arc;
      const r = size * ease(0, 0.06, t) * ease(1, 0.94, t);
      E.set(time * 2 + i, time * 1.4 + i * 2, 0);
      this.mesh.setMatrixAt(this.n, M.compose(P, Q.setFromEuler(E), S.setScalar(r)));
      this.mesh.setColorAt(this.n++, C.setHex(base).lerp(WHITE, 0.1 * (i % 2)));
    }
  }
  end() {
    this.mesh.count = this.n;
    this.mesh.instanceMatrix.needsUpdate = true;
    this.mesh.instanceColor.needsUpdate = true;
  }
}

/** Ripples on the ground while a receiver and the bus are in range. */
export function buildRipple() {
  const u = { t: { value: 0 }, strength: { value: 0 } };
  const m = new THREE.Mesh(new THREE.CircleGeometry(1, 64).rotateX(-Math.PI / 2), new THREE.ShaderMaterial({
    uniforms: u, depthWrite: false, depthTest: false,
    blending: THREE.CustomBlending, blendSrc: THREE.SrcAlphaFactor, blendDst: THREE.OneMinusSrcAlphaFactor,   // blended, yet painted before the bus and trees
    vertexShader: "varying vec2 p; void main(){ p = position.xz; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `uniform float t, strength; varying vec2 p; void main(){ float r = length(p);
      float w = fract(r * 3.0 - t * 0.7); float ring = smoothstep(0.82, 0.97, w) * (1.0 - smoothstep(0.97, 1.0, w));
      gl_FragColor = vec4(1.0, 0.86, 0.35, ring * strength * (1.0 - r) * 0.8); }` }));
  m.userData.uniforms = u; m.renderOrder = 1;
  return m;
}

/** Other vehicles, for scale and life. Decoration only: no simulated result depends on them. */
export class Traffic {
  constructor(scene, geo) {
    this.geo = geo; this.time = 0;
    const merge = (parts) => {
      const pos = [], nor = [], col = [];
      for (const [w, h, d, x, y, z, c, taper = 0] of parts) {
        const g = new THREE.BoxGeometry(w, h, d).toNonIndexed(), p = g.attributes.position;
        for (let i = 0; i < p.count; i++) if (taper && p.getY(i) > 0) { p.setX(i, p.getX(i) * (1 - taper)); p.setZ(i, p.getZ(i) * (1 - taper * 0.5)); }
        g.computeVertexNormals();
        C.set(c);
        for (let i = 0; i < p.count; i++) { pos.push(p.getX(i) + x, p.getY(i) + y, p.getZ(i) + z); nor.push(g.attributes.normal.getX(i), g.attributes.normal.getY(i), g.attributes.normal.getZ(i)); col.push(C.r, C.g, C.b); }
      }
      const g = new THREE.BufferGeometry();
      g.setAttribute("position", new THREE.Float32BufferAttribute(pos, 3));
      g.setAttribute("normal", new THREE.Float32BufferAttribute(nor, 3));
      g.setAttribute("color", new THREE.Float32BufferAttribute(col, 3));
      return g;
    };
    const wheels = (r, w, ...xs) => xs.flatMap((x) => [-1, 1].map((s) => [2 * r, 2 * r, 0.25, x, r, s * (w / 2 - 0.1), 0x151515]));
    const ends = (l, w, y) => [-1, 1].flatMap((s) => [[0.06, 0.16, 0.34, l / 2 + 0.01, y, s * (w / 2 - 0.3), 0xfff3cf], [0.06, 0.16, 0.34, -l / 2 - 0.01, y, s * (w / 2 - 0.3), 0xa01d14]]);
    const car = merge([[4.3, 0.65, 1.75, 0, 0.68, 0, 0xffffff], [2.5, 0.62, 1.6, -0.2, 1.3, 0, 0x1b252b, 0.26], [1.75, 0.06, 1.3, -0.2, 1.62, 0, 0xffffff], ...wheels(0.33, 1.75, 1.35, -1.35), ...ends(4.3, 1.75, 0.78)]);
    const van = merge([[4.6, 1.05, 1.8, 0, 0.95, 0, 0xffffff], [4.4, 0.62, 1.74, -0.05, 1.75, 0, 0x1b252b, 0.06], [4.2, 0.12, 1.7, -0.08, 2.1, 0, 0xffffff], [4.62, 0.1, 1.82, 0, 1.0, 0, 0x1a1815], [4.62, 0.1, 1.82, 0, 1.22, 0, 0x1a1815], ...wheels(0.34, 1.8, 1.5, -1.5), ...ends(4.6, 1.8, 0.75)]);
    const lorry = merge([[2.2, 2.3, 2.4, 4.3, 1.75, 0, 0xffffff], [0.08, 0.8, 2.1, 5.41, 2.2, 0, 0x1b252b], [8.2, 2.7, 2.5, -1.1, 2.45, 0, 0xd8d4c8], [10.6, 0.3, 1.2, 0, 0.8, 0, 0x2a2825], ...wheels(0.5, 2.5, 4.2, -2.4, -3.7, -4.8), ...ends(10.8, 2.4, 0.9)]);
    this.kinds = [[car, [0xd9dcdc, 0x8d9498, 0x2b3036, 0x8e2b22, 0x28476b, 0xc9c2ae, 0x5c6a55]], [van, [0xf2b40c, 0xf2b40c, 0xe9e7df]], [lorry, [0x2c5c8c, 0xa63a28, 0xdfdcd2, 0x3c6b4a]]].map(([g, paint]) => {
      const m = new THREE.InstancedMesh(g, new THREE.MeshStandardMaterial({ vertexColors: true, roughness: 0.45, metalness: 0.1 }), 60);
      m.castShadow = true; m.receiveShadow = true; m.frustumCulled = false; m.renderOrder = 2; m.setColorAt(0, C.set(0xffffff));
      scene.add(m);
      return { m, paint };
    });
  }

  /** The bus keeps the outer lane on its own side; others use the three lanes left. */
  update(dt, rate, bus, dist) {
    this.time += dt * Math.min(rate, 2.2);        // never so fast that they blur
    const s = bus.up ? 1 : -1, n = [0, 0, 0], show = dist < 1500 ? 1 - ease(900, 1500, dist) : 0, gap = 115, reach = 520;
    if (show) for (const [lane, off, v] of [[1, 4.6 * s, 23 * s], [2, -4.6 * s, -23 * s], [3, -9.8 * s, -17 * s]]) {
      const shift = v * this.time, first = Math.floor((bus.m - reach - shift) / gap), last = Math.ceil((bus.m + reach - shift) / gap);
      for (let i = first; i <= last; i++) {
        const roll = hash(i, lane + 60);
        if (roll < 0.3) continue;
        const m = i * gap + hash(i, lane + 70) * 70 + shift;
        if (m < 60 || m > this.geo.meta.length - 60) continue;
        const kind = roll < 0.66 ? 0 : roll < 0.86 ? 1 : 2, { m: mesh, paint } = this.kinds[kind], d = v > 0 ? 1 : -1;
        if (n[kind] >= 60) continue;
        const p = this.geo.at(m);
        E.set(0, -Math.atan2(p.dz * d, p.dx * d), Math.atan(p.slope * d), "YZX");
        const size = show * ease(reach, reach - 60, Math.abs(m - bus.m));
        mesh.setMatrixAt(n[kind], M.compose(P.set(p.x - p.dz * off, p.y + 0.04, p.z + p.dx * off), Q.setFromEuler(E), S.setScalar(Math.max(size, 0.001))));
        mesh.setColorAt(n[kind]++, C.set(paint[Math.floor(hash(i, lane + 80) * paint.length)]));
      }
    }
    this.kinds.forEach(({ m }, i) => { m.count = n[i]; m.visible = n[i] > 0; m.instanceMatrix.needsUpdate = m.instanceColor.needsUpdate = true; });
    E.order = "XYZ";
  }
}

/** Light for shiny surfaces: a small painted sky and ground to reflect. */
export function skyReflection(renderer) {
  const scene = new THREE.Scene();
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(10, 24, 16), new THREE.ShaderMaterial({ side: THREE.BackSide,
    vertexShader: "varying vec3 d; void main(){ d = position; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }",
    fragmentShader: `varying vec3 d; void main(){ float h = normalize(d).y;
      vec3 sky = mix(vec3(0.78, 0.86, 0.9), vec3(0.2, 0.42, 0.72), smoothstep(0.0, 0.7, h)), land = mix(vec3(0.3, 0.3, 0.2), vec3(0.14, 0.13, 0.1), smoothstep(0.0, -0.5, h));
      gl_FragColor = vec4(mix(land, sky, smoothstep(-0.02, 0.02, h)), 1.0); }` })));
  const maker = new THREE.PMREMGenerator(renderer), t = maker.fromScene(scene).texture;
  maker.dispose();
  return t;
}
