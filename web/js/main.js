// Plays back the engine's results on the real road. Nothing here decides what arrives.
import * as THREE from "../vendor/three.module.min.js";
import { Geo, Replay, clamp, ease, mix } from "./data.js";
import { Land, Sky } from "./land.js";
import { Packets, ScreenLine, Traffic, skyReflection, buildBus, buildReceiver, buildRipple, buildSchool } from "./actors.js";
import { Hud, clock } from "./hud.js";
import { Report } from "./report.js";

const DAY = 86400, LANE = 9.8, $ = (s) => document.querySelector(s);
const params = new URLSearchParams(location.search);
const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
document.body.classList.add("waiting");

const renderer = new THREE.WebGLRenderer({ canvas: $("#scene"), antialias: true, powerPreference: "high-performance" });
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
let ratio = Math.min(devicePixelRatio, 1.75);
const scene = new THREE.Scene(), camera = new THREE.PerspectiveCamera(40, 1, 0.5, 1e6), sky = new Sky(scene);
const replays = {};
const state = { t: 0, playing: false, speed: "auto", mode: "route", method: "molue", design: params.get("design") === "improved" ? "improved" : "first",
  rate: 1, userAz: 0, userEl: 0, zoom: 1, zoomTo: 1, started: false };
const focus = new THREE.Vector3(), tmp = new THREE.Vector3(), tmp2 = new THREE.Vector3();

const geo = await Geo.load().catch((e) => { $("#start").textContent = "The map files did not load"; throw e; });
await document.fonts.load("800 20px Overpass").catch(() => {});
const land = new Land(scene, geo), hud = new Hud(geo), packets = new Packets(scene);
const bus = buildBus(), ripple = buildRipple(), sites = new THREE.Group();
bus.rotation.order = "YZX";
const traffic = new Traffic(scene, geo);
scene.environment = skyReflection(renderer);
scene.add(bus, ripple, sites);

const roadPoints = [];
for (let i = 0; i < geo.n; i += 8) roadPoints.push(geo.road[3 * i], geo.road[3 * i + 2] + 3, -geo.road[3 * i + 1]);
const edge = new ScreenLine(roadPoints, 0x17150f, 4.6), route = new ScreenLine(roadPoints, 0xf2b40c, 2.8);
edge.mesh.renderOrder = 5; route.mesh.renderOrder = 6;
scene.add(edge.mesh, route.mesh);

// --- labels -------------------------------------------------------------------
const labels = [];
function label(cls, html, at, range, lift = 0) {
  const el = document.createElement("div");
  el.className = `label ${cls}`;
  el.innerHTML = `<span>${html}</span>`;
  $("#labels").append(el);
  const l = { el, at, range, lift, small: el.querySelector("small") };
  labels.push(l);
  return l;
}
for (const [name, m] of [["Oshodi, Lagos", 0], ["Ibadan", 122000], ["Oyo", 178500], ["Ogbomoso", geo.meta.length]]) {
  const p = geo.at(m);
  label("town", name, new THREE.Vector3(p.x, p.y, p.z), [2500, Infinity]);
}

// --- receivers and schools ------------------------------------------------------
let places = {}, links = [], replay;
function build(design) {
  for (const l of labels.filter((x) => x.site)) { l.el.remove(); labels.splice(labels.indexOf(l), 1); }
  sites.clear(); places = {}; links = [];
  replay = replays[design];
  for (const [id, m, off, atStop] of replay.receivers) {
    const p = geo.at(m), rx = -p.dz, rz = p.dx, side = Math.max(17.5, LANE + off), g = buildReceiver(atStop);
    g.position.set(p.x + rx * side, 0, p.z + rz * side);
    g.position.y = geo.ground(g.position.x, g.position.z);
    g.rotation.y = Math.atan2(-rx, -rz);
    const l = label("receiver", `<i>${id.split("-")[1]}</i><em>${id.replace("receiver-", "Receiver ")}<small>${atStop ? "bus stop" : "bus drives past"}</small></em>`, g.position, [0, Infinity], 8.5);
    l.site = true;
    places[id] = { id, m, atStop, group: g, pos: g.position, antenna: g.userData.antenna.clone().applyEuler(g.rotation), grow: 260, label: l };
    g.traverse((o) => { if (o.isGroup) o.renderOrder = 2; }); sites.add(g);
  }
  for (const [id, parent, receiver, bearing, km] of replay.schools) {
    const a = places[parent].pos, b = bearing * Math.PI / 180, g = buildSchool(id.charCodeAt(7) * 31 + id.charCodeAt(8));
    g.position.set(a.x + Math.sin(b) * km * 1000, 0, a.z - Math.cos(b) * km * 1000);
    g.position.y = geo.ground(g.position.x, g.position.z);
    const l = label("school", `${id.replace("school-", "School ").toUpperCase().replace("SCHOOL", "School")}<small></small>`, g.position, [250, 42000], 12);
    l.site = true;
    places[id] = { id, receiver, group: g, pos: g.position, antenna: g.userData.antenna.clone(), grow: 700, label: l };
    g.traverse((o) => { if (o.isGroup) o.renderOrder = 2; }); sites.add(g);
    const from = places[parent], pts = [], n = 24, span = km * 1000;
    for (let i = 0; i <= n; i++) pts.push(mix(a.x, g.position.x, i / n), mix(a.y + 7, g.position.y + 11, i / n) + Math.sin(i / n * Math.PI) * span * 0.12, mix(a.z, g.position.z, i / n));
    const line = new ScreenLine(pts, 0xffffff, 1.1, { dash: 260 });
    line.mesh.renderOrder = 7;
    sites.add(line.mesh);
    links.push({ parent, id, line, from, to: places[id] });
  }
  hud.setReplay(replay, (id) => jump(nextVisit(id)));
}
const nextVisit = (id) => {
  const day = Math.floor(state.t / DAY), today = replay.passes.filter((p) => p.receiver === id && Math.floor(p.start / DAY) === day);
  return today.find((p) => p.start > state.t + 5) ?? today[0] ?? replay.passes.find((p) => p.receiver === id && p.start > state.t);
};
const bySchool = (p, scale, out) => out.copy(p.antenna).multiplyScalar(scale).add(p.pos);

// --- time ----------------------------------------------------------------------
const departure = (day) => (replay.dayEnds[day] ?? [day * DAY + 23400])[0] - 60;
function jump(pass) { if (pass) { state.t = pass.start - (pass.stopped ? 14 : 10); state.rate = 6; fly(); begin(); } }
function setDay(day) { state.t = departure(clamp(day, 0, replay.days - 1)); state.rate = 8; fly(); }

/** Slow down where files move, hurry along the empty road. */
function autoRate(t, b) {
  const day = Math.floor(t / DAY), ends = replay.dayEnds[day];
  if (ends && t < ends[0] + 25) return t < ends[0] ? 14 : 8;
  const p = replay.nextPass(t);
  if (!p || Math.floor(p.start / DAY) !== day) {
    const left = ends ? ends[1] - t : 0;
    return left > 0 ? clamp(left / 2.2, 40, 2400) : 1200;
  }
  if (t < p.start) return 11 + Math.min(1.7 * (p.start - t), 2600, Math.max(500, (p.start - (replay.lastPass(t)?.end ?? ends?.[0] ?? t)) / 4));
  const away = Math.abs(b.m - places[p.receiver].m);
  if (p.stopped && away < 2) return clamp((p.end - p.start) / 8, 8, 26);
  return clamp(away / 26, 2.4, 12);
}

function tick(dt, b) {
  if (!state.playing) return;
  const want = state.speed === "auto" ? autoRate(state.t, b) : +state.speed;
  state.rate = state.speed !== "auto" ? want : want < state.rate ? Math.max(want, state.rate * Math.exp(-6 * dt)) : Math.min(want, state.rate * Math.exp(1.9 * dt));
  let step = state.rate * dt;
  if (flight && state.speed === "auto") step *= ease(0.6, 1, flight.t);       // wait for the camera to land
  const p = replay.nextPass(state.t);
  if (state.speed === "auto" && p && state.t < p.start) step = Math.min(step, Math.max(0.02, p.start - state.t + 0.01));   // never skip into a pass
  state.t += step;
  const day = Math.floor(state.t / DAY), ends = replay.dayEnds[day], over = !ends || state.t > ends[1] + 240;
  if (over && state.speed !== 1) {
    if (day + 1 < replay.days) setDay(day + 1); else { state.t = Math.min(state.t, replay.days * DAY - 1); setPlaying(false); }
  }
}

// --- camera ---------------------------------------------------------------------
const turn = (a, b) => { let d = (b - a) % (2 * Math.PI); if (d > Math.PI) d -= 2 * Math.PI; if (d < -Math.PI) d += 2 * Math.PI; return d; };
const centre = geo.at(geo.meta.length * 0.52), ends = [geo.at(0), geo.at(geo.meta.length)];
const roadAngle = Math.atan2(ends[1].z - ends[0].z, ends[1].x - ends[0].x);
const pose = { at: new THREE.Vector3(), dist: 190000, el: 1, az: 0 };       // where the camera wants to be
const shown = { at: new THREE.Vector3(), dist: 190000, el: 1, az: 0 };      // where it is
let flight = null, subject = "";

/** Leave from exactly what is on screen now and fly to wherever the new view wants to be. */
function fly() {
  if (!state.snap) flight = { from: { at: shown.at.clone(), dist: shown.dist, el: shown.el, az: shown.az }, t: 0, length: 0 };
  state.userAz = state.userEl = 0; state.zoom = state.zoomTo = 1; state.fresh = true;
}

/** Smooth zoom and pan after van Wijk and Nuij (2003): pull back, cross over, come down. */
function path(d, w0, w1) {
  const R = 1.25;
  if (d < 1) { const S = Math.log(w1 / w0) / R; return { S: Math.abs(S), at: (f) => [f, w0 * Math.exp(R * S * f)] }; }
  const b = (w, sign) => (w1 * w1 - w0 * w0 + sign * R ** 4 * d * d) / (2 * w * R * R * d), r = (x) => -Math.asinh(x);
  const r0 = r(b(w0, 1)), S = (r(b(w1, -1)) - r0) / R;
  return { S, at: (f) => [clamp(w0 / (R * R * d) * (Math.cosh(r0) * Math.tanh(R * S * f + r0) - Math.sinh(r0)), 0, 1), w0 * Math.cosh(r0) / Math.cosh(R * S * f + r0)] };
}
const glide = (t) => t * t * t * (t * (6 * t - 15) + 10);

function aim(dt, b, p, pass) {
  const s = b.up ? 1 : -1, rush = b.speed * (state.playing ? state.rate : 4), narrow = innerWidth <= 900;
  let dist, el, az, key = state.mode;
  const target = tmp.set(bus.position.x, bus.position.y + 2, bus.position.z);
  if (state.mode === "route") {
    dist = narrow ? clamp(330000 / camera.aspect, 200000, 720000) : clamp((state.started ? 392000 : 246000) / Math.max(0.6, camera.aspect * 0.78), 150000, 660000); el = 0.98; az = roadAngle + Math.PI / 2 + 0.1;
    target.set(centre.x, 300, centre.z);
  } else if (state.mode === "above") {
    const r = pass ? places[pass.receiver] : Object.values(places).filter((q) => q.atStop !== undefined).sort((q, w) => Math.abs(q.m - b.m) - Math.abs(w.m - b.m))[0];
    dist = 13500; el = 0.85; az = roadAngle + Math.PI / 2 + 0.35; target.copy(r.pos); key += r.id;
  } else {
    dist = clamp(27 + rush * 0.62, 30, 17000) * (narrow ? 1.7 : 1);
    const town = dist < 400 ? land.crowded(bus.position.x, bus.position.z) : 0;      // look over the roofs
    el = Math.max(mix(0.2, 0.95, ease(Math.log(60), Math.log(12000), Math.log(dist))), 0.52 * town); dist *= 1 + 0.25 * town;
    const r = pass && places[pass.receiver], along = r ? clamp((state.t - pass.start) / (pass.end - pass.start), 0, 1) : 0;
    // Face along the stretch of road in view, not every small bend in it.
    const L = clamp(pose.dist * 0.6, 8, 12000), q0 = geo.at(b.m - L), q1 = geo.at(b.m + L);
    az = Math.atan2((q1.z - q0.z) * s, (q1.x - q0.x) * s) + Math.PI + s * (r ? mix(0.42, mix(1.45, 0.9, town), ease(0, 1, along)) : mix(0.5, 0.22, town));
    if (r) target.lerp(tmp2.copy(r.pos).setY(r.pos.y + 3), 0.32 * ease(90, 20, Math.abs(b.m - r.m)));
  }
  if (subject && key !== subject) fly();
  subject = key;
  const k = state.snap || state.fresh ? 1 : 1 - Math.exp(-dt * 2.4), log = Math.log(pose.dist);
  pose.at.copy(target);
  pose.dist = Math.exp(log + (Math.log(dist) - log) * k);
  pose.el += (el - pose.el) * k;
  pose.az += turn(pose.az, az) * k * (state.mode === "follow" && k < 1 ? 0.7 : 1);
  if (state.snap) flight = null;
  state.snap = state.fresh = false;
  state.zoom *= Math.exp(Math.log(state.zoomTo / state.zoom) * (1 - Math.exp(-dt * 9)));

  shown.at.copy(pose.at); shown.dist = pose.dist * state.zoom; shown.az = pose.az + state.userAz;
  shown.el = clamp(pose.el + state.userEl, shown.dist > 60000 ? 0.7 : 0.03, 1.52);
  if (flight) {
    const f = flight, way = path(Math.hypot(pose.at.x - f.from.at.x, pose.at.z - f.from.at.z), f.from.dist, shown.dist);
    f.length ||= calm ? 0.01 : clamp(0.9 + 0.23 * way.S, 1.2, 3.6);
    f.t += dt / f.length;
    if (f.t >= 1) flight = null;
    else {
      const e = glide(f.t), [u, w] = way.at(e);
      shown.at.lerpVectors(f.from.at, pose.at, u); shown.dist = w;
      shown.el = mix(f.from.el, shown.el, e); shown.az = f.from.az + turn(f.from.az, shown.az) * e;
    }
  }
  const D = shown.dist, e = shown.el, a = shown.az, up = exaggeration(D);
  focus.copy(shown.at);
  camera.position.set(focus.x + Math.cos(a) * Math.cos(e) * D, focus.y * up + Math.sin(e) * D, focus.z + Math.sin(a) * Math.cos(e) * D);
  const floor = (D < 5500 ? geo.ground(camera.position.x, camera.position.z) : geo.dem(camera.position.x, -camera.position.z)) * up + 1.6;
  camera.position.y = Math.max(camera.position.y, floor);
  camera.lookAt(focus.x, focus.y * up, focus.z);
  camera.near = Math.max(0.4, D * 0.02); camera.far = Math.max(60000, D * 7);
  // Ease the picture aside as the panels come and go.
  for (const i of [0, 1]) view[i] = mix(view[i], viewTo[i], state.settled ? 1 - Math.exp(-dt * 3) : 1);
  state.settled = true;
  camera.setViewOffset(innerWidth, innerHeight, view[0], view[1], innerWidth, innerHeight);
  camera.updateMatrixWorld();
  return D;
}
const view = [0, 0], viewTo = [0, 0];
const exaggeration = (d) => mix(1, 9, ease(Math.log(7000), Math.log(160000), Math.log(d)));

function resize() {
  const w = innerWidth, h = innerHeight;
  renderer.setPixelRatio(ratio); renderer.setSize(w, h, false);
  camera.aspect = w / h;
  makeRoom();
  for (const l of [edge, route, ...links.map((x) => x.line)]) l.uniforms.view.value.set(w / 2, h / 2);
  if (replay) hud.setReplay(replay, (id) => jump(nextVisit(id)));
}
/** Centre the action in the space the panels leave free. */
function makeRoom() {
  const h = innerHeight, wide = innerWidth > 900;
  const right = wide && state.started ? 412 : wide ? -90 : 0, bottom = !wide ? h * 0.6 : state.started ? 150 : 420;
  viewTo[0] = right / 2; viewTo[1] = bottom / 2 - (wide ? 20 : 0);
  document.body.dataset.view = state.mode;
  // On a narrow screen the whole road needs the gap between the credits and the panel.
  if (!wide && state.started && state.mode === "route") viewTo[1] = h / 2 - ($("#credit").getBoundingClientRect().bottom + $("#panel").getBoundingClientRect().top) / 2;
}

// --- one frame -------------------------------------------------------------------
let last = performance.now(), slow = 0, hudAt = 0;
function frame(now) { draw(now); requestAnimationFrame(frame); }
/** Step the film by hand, for testing and for recording video at a steady rate. */
function advance(seconds, fps = 30) { for (let i = 0; i < seconds * fps; i++) draw(last + 1000 / fps); }
function draw(now) {
  const real = Math.max(0, now - last) / 1000, dt = Math.min(0.1, real);
  last = now;
  tick(dt, replay.bus(state.t));
  const { t } = state, b = replay.bus(t), p = geo.at(clamp(b.m, 9, geo.meta.length - 9)), s = b.up ? 1 : -1, pass = replay.passAt(t), time = now / 1000;
  const r = pass && places[pass.receiver];
  const pull = r && pass.stopped && b.up ? 1 - ease(6, 70, Math.abs(b.m - r.m)) : 0;
  const lane = (LANE + 3.1 * pull) * s;
  bus.position.set(p.x - p.dz * lane, p.y + 0.05, p.z + p.dx * lane);
  bus.rotation.set(0, -Math.atan2(p.dz * s, p.dx * s), Math.atan(p.slope * s));
  for (const w of bus.userData.wheels) w.rotation.z = -(b.m * s / 0.5) % (2 * Math.PI);

  const D = aim(dt, b, p, pass), up = exaggeration(D);
  sky.update(t, focus, camera, D);
  // Hold the old surroundings until the camera is well on its way to the new ones.
  land.update(focus, b.m, D, up, { at: pose.at, dist: pose.dist * state.zoom, hold: !!flight && flight.t < 0.42 }, dt);
  const grow = Math.max(1, D / 190);
  bus.scale.setScalar(grow); bus.position.y *= up;
  for (const q of Object.values(places)) {
    const g = Math.max(1, D / q.grow) * (1 - ease(48000, 70000, D));
    q.group.scale.setScalar(g); q.group.position.y = (q.y ??= q.pos.y) * up;
    q.group.visible = D < 69900;
  }
  scene.environmentIntensity = mix(0.25, 0.8, sky.daylight);
  traffic.update(dt, state.playing ? state.rate : 0, b, D);
  const wide = ease(1800, 5200, D);
  for (const l of [edge, route]) { l.mesh.visible = wide > 0.01; l.uniforms.opacity.value = wide; l.mesh.scale.y = up; }
  bus.renderOrder = 8;

  packets.begin();
  if (pass && D < 60000) {
    const f = replay.methods[state.method].byPass.get(pass).find((x) => t >= x.start && t < x.end);
    const mbps = pass.mbps[clamp(Math.floor(t - pass.start), 0, pass.mbps.length - 1)];
    const from = tmp.copy(bus.userData.antenna).multiplyScalar(grow).applyEuler(bus.rotation).add(bus.position);
    const to = bySchool(r, Math.max(1, D / r.grow), tmp2);
    if (f) packets.stream(from, to, f.cls, time, { count: 6 + Math.round(mbps / 3), size: clamp(D / 130, 0.3, 60), arc: Math.min(0.12, 9 * grow / from.distanceTo(to)), speed: 0.75 });
    ripple.visible = true;
    ripple.position.copy(r.pos); ripple.position.y += 0.3;
    ripple.scale.setScalar(Math.max(140, D * 0.25));
    ripple.userData.uniforms.t.value = time; ripple.userData.uniforms.strength.value = clamp(mbps / 35, 0.25, 1);
  } else ripple.visible = false;
  const active = new Map();
  const flows = replay.methods[state.method].flows.relay;
  if (D < 60000) {
    let a = 0, z = flows.length;
    while (a < z) { const c = (a + z) >> 1; if (flows[c].start <= t) a = c + 1; else z = c; }
    for (let i = a - 1; i >= 0 && flows[i].start > t - 30000; i--) if (flows[i].end > t) active.set(flows[i].dst, flows[i]);
  }
  links.forEach((l, i) => {
    const f = active.get(l.id);
    l.line.mesh.visible = D > 120 && D < 42000;
    l.line.uniforms.opacity.value = (f ? 0.95 : 0.4) * ease(120, 500, D) * (1 - ease(32000, 42000, D)); l.line.uniforms.width.value = f ? 1.7 : 1;
    if (f) packets.stream(bySchool(l.from, Math.max(1, D / l.from.grow), tmp), bySchool(l.to, Math.max(1, D / l.to.grow), tmp2), f.cls, time, { count: 14, size: clamp(D / 110, 0.8, 130), arc: 0.12, speed: 0.4, seed: i * 0.13 });
  });
  packets.end();
  land.busAt.value.copy(bus.position).setY(bus.position.y + 1.8 * grow).applyMatrix4(camera.matrixWorldInverse);
  renderer.render(scene, camera);
  placeLabels(D, up, t);

  if (Math.abs(now - hudAt) > 60) { hudAt = now; hud.update({ t, bus: b, pass, status: status(t, b, pass) }); }
  if (real < 0.15) slow = mix(slow, real, 0.03);      // drop resolution on slower machines, but not for a tab in the background
  if (slow > 0.04 && ratio > 0.8 && state.started && now > 8000) { ratio *= 0.8; slow = 0.02; resize(); }
}

function status(t, b, pass) {
  const day = Math.floor(t / DAY), e = replay.dayEnds[day];
  if (!e) return "The bus broke down and did not run today";
  if (t < e[0]) return "Ready to leave Oshodi";
  if (pass) return `Passing receiver ${pass.receiver.split("-")[1]}, ${Math.round(b.m / 1000)} km from Lagos`;
  if (t >= e[1]) return "Back at Oshodi";
  if (b.speed < 0.1) return "Resting at Ogbomoso";
  const n = replay.nextPass(t), km = n && Math.floor(n.start / DAY) === day ? Math.abs(places[n.receiver].m - b.m) / 1000 : 0;
  return km ? `${Math.round(km)} km to receiver ${n.receiver.split("-")[1]}` : b.up ? `${Math.round((geo.meta.length - b.m) / 1000)} km to Ogbomoso` : `${Math.round(b.m / 1000)} km to Lagos`;
}

function placeLabels(D, up, t) {
  const day = Math.floor(t / DAY), got = replay.methods[state.method].received;
  for (const l of labels) {
    let on = D >= l.range[0] && D <= l.range[1];
    if (on) {
      const scale = l.site ? Math.max(1, D / (l.el.classList.contains("receiver") ? 260 : 700)) : 1;
      tmp.copy(l.at); tmp.y = (l.site ? tmp.y : tmp.y * up) + (D > 45000 ? 0 : l.lift * scale);
      tmp.project(camera);
      on = tmp.z < 1 && Math.abs(tmp.x) < 1.1 && Math.abs(tmp.y) < 1.1;
      if (on && D < 1500) on = l.at.distanceTo(camera.position) < (l.el.classList.contains("receiver") ? 2500 : 5000);
      if (tmp.z < 1) l.el.style.transform = `translate(${((tmp.x + 1) / 2 * innerWidth).toFixed(1)}px, ${((1 - tmp.y) / 2 * innerHeight).toFixed(1)}px)`;
    }
    if (l.range[0] === 0) l.el.classList.toggle("mini", D > 45000);
    if (l.on !== on) { l.on = on; l.el.classList.toggle("off", !on); }
  }
  for (const q of Object.values(places)) if (q.receiver) {
    const n = (got[q.id] ?? []).filter((e) => e <= t && Math.floor(e / DAY) === day).length, text = n ? `${n} file${n > 1 ? "s" : ""} today` : "waiting";
    if (q.label.small.textContent !== text) q.label.small.textContent = text;
  }
}

// --- controls ----------------------------------------------------------------------
function press(group, value) { for (const x of document.querySelectorAll(`${group} button`)) x.setAttribute("aria-pressed", x.dataset.v === String(value)); }
function setPlaying(on) { state.playing = on; $("#play").textContent = on ? "❚❚" : "▶"; $("#play").setAttribute("aria-label", on ? "Pause" : "Play"); }
function setMode(m) { if (m !== state.mode || state.zoomTo !== 1 || state.userAz || state.userEl) fly(); state.mode = m; subject = ""; press("#camera", m); makeRoom(); }
function setMethod(m) { state.method = m; for (const x of document.querySelectorAll("#panel section")) x.querySelector(".pick").setAttribute("aria-pressed", x.dataset.method === m); }
async function setDesign(d) {
  replays[d] ??= await Replay.load(d);
  state.design = d; build(d); press("#design", d); resize();
  if (state.started) note(d === "first" ? "First design: 1 in 3 receivers at bus stops, 200 MB videos, exams 2 days ahead, no spare bus."
    : "Improved design: 2 in 3 receivers at bus stops, 60 MB videos, exams 4 days ahead, and a spare bus.");
}
function begin() {
  if (state.started) { setPlaying(true); return; }
  state.started = true;
  document.body.classList.remove("waiting");
  $("#intro").classList.add("gone");
  if (state.mode === "route") setMode("follow");
  if (calm) state.snap = true;
  resize(); setPlaying(true);
}
$("#start").onclick = begin;
$("#play").onclick = () => (state.started ? setPlaying(!state.playing) : begin());
const sideways = (d) => {
  const day = replay.passes, i = day.findIndex((p) => p.end > state.t);
  jump(d > 0 ? day.find((p) => p.start > state.t + 20) : day[Math.max(0, (i < 0 ? day.length : i) - (day[i] && state.t > day[i].start + 15 ? 0 : 1))]);
};
$("#next").onclick = () => sideways(1);
$("#prev").onclick = () => sideways(-1);
for (const x of document.querySelectorAll("#speed button")) x.onclick = () => { state.speed = x.dataset.v === "auto" ? "auto" : +x.dataset.v; press("#speed", x.dataset.v); };
for (const x of document.querySelectorAll("#camera button")) x.onclick = () => { if (!state.started) begin(); setMode(x.dataset.v); };
for (const x of document.querySelectorAll("#design button")) x.onclick = () => setDesign(x.dataset.v);
for (const x of document.querySelectorAll(".pick")) x.onclick = () => setMethod(x.parentElement.dataset.method);
let noteTimer;
function note(text) { const n = $("#note"); n.textContent = text; n.classList.add("on"); clearTimeout(noteTimer); noteTimer = setTimeout(() => n.classList.remove("on"), 7000); }
$("#rival").onchange = (e) => { hud.setRival(e.target.value); setMethod(state.method === "molue" ? "molue" : e.target.value); e.target.blur(); };
const report = new Report({ getReplay: () => replay, setDesign, watch: (p) => { state.speed = "auto"; press("#speed", "auto"); if (state.mode !== "follow") setMode("follow"); jump(p); } });
const pausing = (box, show) => { const was = state.playing && state.started; setPlaying(false); show(); box.addEventListener("close", () => { if (was) setPlaying(true); }, { once: true }); };
$("#open-report").onclick = () => pausing($("#report"), () => report.open(clamp(Math.floor(state.t / DAY), 0, replay.days - 1)));
$("#open-guide").onclick = () => pausing($("#guide"), () => $("#guide").showModal());
$("#close-guide").onclick = () => $("#guide").close();
$("#days").onchange = (e) => { setDay(+e.target.value); e.target.blur(); begin(); };
addEventListener("keydown", (e) => {
  if (document.querySelector("dialog[open]") || e.target.matches("select, input") || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === " " && !e.target.matches("button, .stop")) { e.preventDefault(); $("#play").click(); }
  if (e.key === "ArrowRight") sideways(1);
  if (e.key === "ArrowLeft") sideways(-1);
  const mode = { 1: "follow", 2: "above", 3: "route" }[e.key];
  if (mode && state.started) setMode(mode);
});
const canvas = $("#scene"), held = new Map();
const zoomBy = (f) => { state.zoomTo = clamp(state.zoomTo * f, Math.max(0.2, 14 / pose.dist), Math.min(12, 470000 / pose.dist)); };
canvas.addEventListener("pointerdown", (e) => { held.set(e.pointerId, [e.clientX, e.clientY]); canvas.setPointerCapture(e.pointerId); });
canvas.addEventListener("pointermove", (e) => {
  const q = held.get(e.pointerId);
  if (!q) return;
  if (held.size === 1) { state.userAz += (e.clientX - q[0]) * 0.005; state.userEl = clamp(state.userEl + (e.clientY - q[1]) * 0.004, -1.3, 1.4); }
  else { const o = [...held].find(([id]) => id !== e.pointerId)[1], a = Math.hypot(q[0] - o[0], q[1] - o[1]), c = Math.hypot(e.clientX - o[0], e.clientY - o[1]); if (c > 5) zoomBy(a / c); }
  held.set(e.pointerId, [e.clientX, e.clientY]);
});
for (const n of ["pointerup", "pointercancel"]) canvas.addEventListener(n, (e) => held.delete(e.pointerId));
canvas.addEventListener("wheel", (e) => { e.preventDefault(); zoomBy(Math.exp(e.deltaY * 0.0012)); }, { passive: false });
addEventListener("resize", resize);

// --- start ---------------------------------------------------------------------------
// Links can open a moment directly: ?design=first&day=3&at=09:31&view=above
await setDesign(state.design);
setDay(params.has("day") ? +params.get("day") - 1 : 8);
if (params.has("at")) { const [h, m, s = 0] = params.get("at").split(":").map(Number); state.t = Math.floor(state.t / DAY) * DAY + h * 3600 + m * 60 + s; }
state.snap = true;
if (params.has("view")) { begin(); setMode(params.get("view")); state.snap = true; }
if (params.has("paused")) setPlaying(false);
window.molue = { state, advance, setMode, setDesign, setDay, geo, land, renderer, camera, scene, get replay() { return replay; }, clock };
renderer.compile(scene, camera); land.far.remove(land.warm);
$("#start").disabled = false;
$("#start").textContent = "Follow the bus";
set0();
function set0() { hud.update({ t: state.t, bus: replay.bus(state.t), pass: null, status: status(state.t, replay.bus(state.t)) }); }
requestAnimationFrame(frame);
