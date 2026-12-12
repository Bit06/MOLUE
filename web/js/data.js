// Loads the files written by build_geo.py and export_replay.py.
// Scene coordinates: x east, y up, z south, in metres from Oshodi terminal.

async function bin(name, Type) {
  const r = await fetch(`data/${name}`);
  if (!r.ok) throw new Error(`${name}: ${r.status}`);
  const body = r.body.pipeThrough(new DecompressionStream("gzip"));
  return new Type(await new Response(body).arrayBuffer());
}
const json = async (name) => {
  const r = await fetch(`data/${name}`);
  if (!r.ok) throw new Error(`${name}: ${r.status}`);
  return r.json();
};

const picture = async (name) => {
  const i = new Image();
  await new Promise((ok, no) => { i.onload = ok; i.onerror = () => no(new Error(name)); i.src = `data/photo/${name}`; });
  return i;
};

export const NODE = 25;            // metres between ground points near the bus
export const hash = (a, b = 0) => {
  let h = Math.imul(a ^ 0x9e3779b9, 374761393) ^ Math.imul(b ^ 0x85ebca6b, 668265263);
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
};
export const clamp = (x, a, b) => Math.min(b, Math.max(a, x));
export const mix = (a, b, t) => a + (b - a) * t;
export const ease = (a, b, x) => { const t = clamp((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t); };

export class Geo {
  static async load() {
    const g = new Geo();
    [g.photo, g.wide, g.midImage, g.wideImage, g.meta, g.road, g.terrain, g.buildings, g.lines, g.lineIndex] = await Promise.all([
      json("photo.json"), bin("wide.bin", Int16Array), picture("mid.jpg"), picture("wide.jpg"),
      json("geo.json"), bin("road.bin", Float32Array), bin("terrain.bin", Int16Array),
      bin("buildings.bin", Float32Array), bin("lines.bin", Float32Array), bin("lines_index.bin", Int32Array)]);
    g.n = g.meta.samples;
    g.step = g.meta.length / (g.n - 1);
    g.cells = new Map();           // road samples by 400 m square, to find the nearest quickly
    for (let i = 0; i < g.n; i++) {
      const k = Math.floor(g.road[3 * i] / 400) * 4096 + Math.floor(g.road[3 * i + 1] / 400);
      if (!g.cells.has(k)) g.cells.set(k, []);
      g.cells.get(k).push(i);
    }
    g.nodes = new Map();
    const c = document.createElement("canvas"), m = g.meta;
    c.width = 1024; c.height = Math.round(g.midImage.height / 2);
    const ctx = c.getContext("2d", { willReadFrequently: true });
    ctx.drawImage(g.midImage, 0, 0, c.width, c.height);
    g.pixels = { w: c.width, h: c.height, d: ctx.getImageData(0, 0, c.width, c.height).data,
      sx: c.width / ((m.cols - 1) * m.grid), sy: c.height / ((m.rows - 1) * m.grid) };
    return g;
  }

  /** Real colour of the land here, from the satellite image, as red, green, blue from 0 to 1. */
  tint(x, north, out) {
    const { w, h, d, sx, sy } = this.pixels, fx = clamp((x - this.meta.west) * sx - 0.5, 0, w - 1.001), fy = clamp(h - (north - this.meta.south) * sy - 0.5, 0, h - 1.001);
    const j = Math.floor(fx), i = Math.floor(fy), u = fx - j, v = fy - i, k = 4 * (i * w + j);
    for (let c = 0; c < 3; c++) out[c] = mix(mix(d[k + c], d[k + 4 + c], u), mix(d[k + 4 * w + c], d[k + 4 * w + 4 + c], u), v) / 255;
    return out;
  }

  /** Position and unit direction of travel at a distance along the road. */
  at(metres, out = {}) {
    const f = clamp(metres / this.step, 0, this.n - 1.001), i = Math.floor(f), t = f - i, r = this.road;
    out.x = mix(r[3 * i], r[3 * i + 3], t);
    out.y = mix(r[3 * i + 2], r[3 * i + 5], t);
    out.z = -mix(r[3 * i + 1], r[3 * i + 4], t);
    // Blend the direction between samples so the bus turns smoothly.
    const d = (k) => {
      const a = clamp(k - 1, 0, this.n - 1), b = clamp(k + 1, 0, this.n - 1);
      return [r[3 * b] - r[3 * a], -(r[3 * b + 1] - r[3 * a + 1]), r[3 * b + 2] - r[3 * a + 2]];
    };
    const p = d(i), q = d(i + 1);
    let dx = mix(p[0], q[0], t), dz = mix(p[1], q[1], t), dy = mix(p[2], q[2], t);
    const len = Math.hypot(dx, dz) || 1;
    out.dx = dx / len; out.dz = dz / len; out.slope = dy / len;
    return out;
  }

  /** Raw elevation, with north-positive y. */
  dem(x, north) {
    const m = this.meta, fx = clamp((x - m.west) / m.grid, 0, m.cols - 1.001), fy = clamp((north - m.south) / m.grid, 0, m.rows - 1.001);
    const i = Math.floor(fy), j = Math.floor(fx), u = fx - j, v = fy - i, t = this.terrain, k = i * m.cols + j;
    return mix(mix(t[k], t[k + 1], u), mix(t[k + m.cols], t[k + m.cols + 1], u), v) / 10;
  }

  nearestRoad(x, north) {
    const cx = Math.floor(x / 400), cy = Math.floor(north / 400), r = this.road;
    let best = -1, d2 = Infinity;
    for (let a = cx - 1; a <= cx + 1; a++) for (let b = cy - 1; b <= cy + 1; b++) {
      const list = this.cells.get(a * 4096 + b);
      if (list) for (const i of list) {
        const d = (r[3 * i] - x) ** 2 + (r[3 * i + 1] - north) ** 2;
        if (d < d2) { d2 = d; best = i; }
      }
    }
    return [best, Math.sqrt(d2)];
  }

  /** Ground height at a grid point: level beside the road, real elevation further out. */
  node(i, j) {
    const key = i * 65536 + j;
    let h = this.nodes.get(key);
    if (h === undefined) {
      const x = i * NODE, north = j * NODE, [k, d] = this.nearestRoad(x, north);
      h = this.dem(x, north);
      if (k >= 0) h = mix(this.road[3 * k + 2] - 0.35, h, ease(70, 320, d));
      if (this.nodes.size > 400000) this.nodes.clear();
      this.nodes.set(key, h);
    }
    return h;
  }

  /** Height of the drawn ground surface, matching its triangles exactly. */
  ground(x, z) {
    const fx = x / NODE, fy = -z / NODE, i = Math.floor(fx), j = Math.floor(fy), u = fx - i, v = fy - j;
    const a = this.node(i, j), b = this.node(i + 1, j), c = this.node(i, j + 1), d = this.node(i + 1, j + 1);
    return u + v < 1 ? a + (b - a) * u + (c - a) * v : d + (c - d) * (1 - u) + (b - d) * (1 - v);
  }
}

const DAY = 86400;

export class Replay {
  static async load(design) {
    const d = await json(`replay_${design}.json`);
    return new Replay(d);
  }

  constructor(d) {
    Object.assign(this, d);
    this.length = Math.max(...d.track.map((p) => p[1]));
    this.passes = d.passes.map(([receiver, start, end, stopped, mbps], i) => {
      const cum = [0];
      for (const r of mbps) cum.push(cum.at(-1) + r / 8);       // megabytes by each second
      return { i, receiver, start, end, stopped, mbps, cum };
    }).sort((a, b) => a.start - b.start);
    for (const m of Object.values(d.methods)) {
      const read = ([src, dst, item, version, start, end, bytes, finished, resumed]) =>
        ({ src, dst, item, cls: d.items[item], version, start, end, mb: bytes / 1e6, finished, resumed });
      for (const kind of Object.keys(m.flows)) m.flows[kind] = m.flows[kind].map(read).sort((a, b) => a.start - b.start);
      m.byPass = new Map(this.passes.map((p) => [p, []]));
      let k = 0;
      for (const f of m.flows.pass) {
        while (!(this.passes[k].receiver === f.dst && f.start <= this.passes[k].end + 0.02)) k++;
        m.byPass.get(this.passes[k]).push(f);
      }
      const onTime = (r) => r[4] !== null && r[4] <= r[3], up = (a, b) => a - b;
      m.sent = m.due.map((r) => r[2]).sort(up);
      m.arrived = m.due.filter(onTime).map((r) => r[4]).sort(up);
      m.missed = m.due.filter((r) => !onTime(r)).map((r) => r[3]).sort(up);
      m.received = {};                                          // finished files by school
      for (const f of m.flows.relay) if (f.finished) (m.received[f.dst] ??= []).push(f.end);
    }
    this.dayEnds = Array.from({ length: d.days }, (_, day) => {
      const pts = d.track.filter((p) => Math.floor(p[0] / DAY) === day);
      return pts.length ? [pts[0][0], pts.at(-1)[0]] : null;    // left Oshodi, came back
    });
  }

  /** Distance along the road at time t, and whether the bus is heading away from Lagos. */
  bus(t) {
    const tr = this.track;
    let a = 0, b = tr.length - 1;
    if (t <= tr[0][0]) return { m: tr[0][1], up: true, speed: 0 };
    if (t >= tr[b][0]) return { m: tr[b][1], up: false, speed: 0 };
    while (b - a > 1) { const c = (a + b) >> 1; if (tr[c][0] <= t) a = c; else b = c; }
    const [t0, m0] = tr[a], [t1, m1] = tr[b];
    let k = a;
    while (k > 0 && tr[k][1] === tr[k + 1][1]) k--;              // parked: keep facing the same way
    const up = tr[a][1] !== tr[b][1] ? m1 > m0 : (m0 < 1 ? true : tr[k + 1][1] > tr[k][1]);
    return { m: t1 > t0 ? mix(m0, m1, (t - t0) / (t1 - t0)) : m1, up, speed: t1 > t0 ? Math.abs(m1 - m0) / (t1 - t0) : 0 };
  }

  passAt(t) { return this.passes.find((p) => t >= p.start && t <= p.end); }
  nextPass(t) { return this.passes.find((p) => p.end > t); }
  lastPass(t) { return this.passes.findLast((p) => p.start <= t); }

  /** Megabytes the link has carried by time t in this window. */
  static carried(p, t) {
    const s = clamp(t - p.start, 0, p.cum.length - 1), i = Math.min(Math.floor(s), p.cum.length - 2);
    return mix(p.cum[i], p.cum[i + 1], s - i);
  }

  static progress(p, f, t) {
    if (t <= f.start) return 0;
    if (t >= f.end) return 1;
    const a = Replay.carried(p, f.start), b = Replay.carried(p, f.end);
    return b > a ? (Replay.carried(p, t) - a) / (b - a) : 1;
  }
}

export const countUpTo = (sorted, t) => {
  let a = 0, b = sorted.length;
  while (a < b) { const c = (a + b) >> 1; if (sorted[c] <= t) a = c + 1; else b = c; }
  return a;
};
