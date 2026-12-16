// The live page. It asks the dashboard for every device's status once a second and draws it.
// Nothing here decides anything: the devices do the work, this only shows it.
// On the website there is no dashboard to ask, so the page plays back a recorded run instead
// (made by record_replay.py): the same states the devices reported, in the same order.
const $ = (s) => document.querySelector(s);
const DAY = 86400, NS = "http://www.w3.org/2000/svg";
const KIND = { exam: ["Exam", "var(--exam)"], notice: ["Notice", "var(--exam)"], core: ["Lesson", "var(--core)"], enrichment: ["Video", "var(--video)"] };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" })[c]);
const fileName = (id) => { const [cls, n] = id.split("-"); return `${KIND[cls]?.[0] ?? cls} ${+n}`; };
const place = (id) => id === "depot" ? "Oshodi depot" : id === "bus" ? "The bus" : id.startsWith("receiver-") ? `Receiver ${id.slice(9)}` : id.startsWith("school-") ? `School ${id.slice(7).toUpperCase()}` : id;
const two = (n) => String(Math.floor(n)).padStart(2, "0");
const clock = (t) => `${two((t % DAY) / 3600)}:${two((t % 3600) / 60)}`;
const when = (t) => `Day ${Math.floor(t / DAY) + 1}, ${clock(t)}`;
const span = (s) => { s = Math.abs(s); return s >= DAY ? `${Math.floor(s / DAY)} d ${Math.floor((s % DAY) / 3600)} h` : s >= 3600 ? `${Math.floor(s / 3600)} h ${Math.floor((s % 3600) / 60)} min` : `${Math.max(1, Math.round(s / 60))} min`; };

let plan, nodes = {}, offset = 0, tab = "network", school = null, replay = null;

// --- clock: the same piecewise clock the devices use --------------------------------
function simNow() {
  if (replay) return replay.t;
  const real = Date.now() / 1000 + offset, seg = plan.clock;
  let r = plan.start_real, i = 0;
  while (i + 1 < seg.length) { const next = r + (seg[i + 1][0] - seg[i][0]) / seg[i][1]; if (next > real) break; r = next; i++; }
  return seg[i][0] + (real - r) * seg[i][1];
}

// --- the road diagram ------------------------------------------------------------------
const W = 1000, H = 400, X0 = 50, BEND = 230;
const el = (name, attrs, parent) => { const e = document.createElementNS(NS, name); for (const k in attrs) e.setAttribute(k, attrs[k]); parent?.append(e); return e; };
let layout;
function roadX(km) {          // the long urban stretch is squeezed so the rural receivers have room
  const end = plan.road_km, bend = 130;
  return km <= bend ? X0 + (km / bend) * (BEND - X0) : BEND + ((km - bend) / (end - bend)) * (W - 40 - BEND);
}
function buildRoad() {
  const svg = $("#road"); svg.setAttribute("viewBox", `0 0 ${W} ${H}`); svg.textContent = "";
  const y = 62, boxes = {}, edges = [];
  el("path", { class: "roadline", d: `M${X0} ${y}H${W - 40}` }, svg); el("path", { class: "roadmid", d: `M${X0} ${y}H${W - 40}` }, svg);
  el("text", { x: X0 - 6, y: y + 28, "text-anchor": "start" }, svg).textContent = "Oshodi, Lagos";
  el("text", { x: W - 34, y: y + 28, "text-anchor": "end" }, svg).textContent = "Ogbomoso";
  el("text", { x: BEND, y: y + 28, "text-anchor": "middle", class: "soft" }, svg).textContent = "km 130, road squeezed to the left";
  const box = (id, cx, cy, w = 118) => {
    const g = el("g", {}, svg), r = el("rect", { class: "box", x: cx - w / 2, y: cy - 22, width: w, height: 44, rx: 6 }, g);
    el("text", { x: cx, y: cy - 3, "text-anchor": "middle" }, g).textContent = place(id);
    const t = el("text", { x: cx, y: cy + 14, "text-anchor": "middle", class: "soft small" }, g);
    boxes[id] = { cx, cy, r, t };
  };
  box("depot", X0 + 64, 144, 128);
  const n = plan.receivers.length, kids = (p) => plan.schools.filter((s) => s.parent === p);
  plan.receivers.forEach((r, i) => {
    const cx = 330 + (i + 0.5) * ((W - 360) / n), px = roadX(r.km);
    el("circle", { class: "pin", cx: px, cy: y, r: 7 }, svg);
    el("text", { x: px, y: y + 26 + (i % 2) * 15, "text-anchor": "middle", class: "soft" }, svg).textContent = `km ${Math.round(r.km)}${r.at_stop ? ", stop" : ""}`;
    edges.push({ a: r.id, from: [px, y + 7], to: [cx, 122], bus: true });
    box(r.id, cx, 144);
    const row = kids(r.id), wcol = (W - 360) / n;
    row.forEach((s, k) => {
      const sx = cx + (k - (row.length - 1) / 2) * Math.min(130, wcol / Math.max(1, row.length) + 10);
      box(s.id, sx, 250, 108); edges.push({ a: r.id, b: s.id });
      kids(s.id).forEach((g, j) => { box(g.id, sx + j * 12, 350, 108); edges.push({ a: s.id, b: g.id }); });
    });
  });
  for (const e of edges) {
    const [x1, y1] = e.from ?? [boxes[e.a].cx, boxes[e.a].cy + 22], [x2, y2] = e.to ?? [boxes[e.b].cx, boxes[e.b].cy - 22];
    e.path = el("path", { class: "edge", d: `M${x1} ${y1}C${x1} ${(y1 + y2) / 2} ${x2} ${(y1 + y2) / 2} ${x2} ${y2}` }, svg);
    svg.prepend(e.path);
  }
  const depotEdge = el("path", { class: "edge", d: `M${boxes.depot.cx} ${boxes.depot.cy - 22}V${y + 10}` }, svg); svg.prepend(depotEdge);
  const bus = el("g", {}, svg);
  el("rect", { x: -20, y: -11, width: 40, height: 22, rx: 5, fill: "var(--yellow)" }, bus);
  el("text", { x: 0, y: 5, "text-anchor": "middle", fill: "var(--ink)", style: "fill:var(--ink);font-size:11px" }, bus).textContent = "BUS";
  const carrying = el("text", { x: 0, y: -18, "text-anchor": "middle", class: "soft" }, bus);
  layout = { boxes, edges, bus, depotEdge, y, carrying };
}

function busKm(t) {
  const tr = plan.track;
  if (!tr.length || t <= tr[0][0]) return 0;
  for (let i = 1; i < tr.length; i++) {
    if (tr[i][0] >= t) {
      const [t0, m0] = tr[i - 1], [t1, m1] = tr[i];
      if (Math.floor(t0 / DAY) !== Math.floor(t1 / DAY) && t - t0 > 3600) return m1 / 1000;
      return (m0 + (m1 - m0) * ((t - t0) / Math.max(1, t1 - t0))) / 1000;
    }
  }
  return tr[tr.length - 1][1] / 1000;
}

function drawRoad(now) {
  if (!layout) return;
  const { boxes, edges, bus, depotEdge, y, carrying } = layout, live = new Set();
  const load = Object.values(nodes.bus?.files ?? {});
  carrying.textContent = nodes.bus ? `carrying ${load.filter((f) => f.whole >= f.newest).length} files` : "";
  for (const [name, s] of Object.entries(nodes)) for (const l of s?.live ?? []) live.add(`${l.from ?? name}>${l.to ?? name}`);
  bus.setAttribute("transform", `translate(${roadX(busKm(now))} ${y})`);
  for (const e of edges) e.path.classList.toggle("on", live.has(e.bus ? `bus>${e.a}` : `${e.a}>${e.b}`));
  depotEdge.classList.toggle("on", live.has("depot>bus"));
  for (const [id, b] of Object.entries(boxes)) {
    const s = nodes[id], files = s ? Object.values(s.files) : [];
    const whole = files.filter((f) => f.whole >= f.newest).length;
    b.t.textContent = !s ? "not answering" : id === "depot" ? `${files.length} files published` : `${whole} files${files.length > whole ? `, ${files.length - whole} partial` : ""}`;
    b.r.classList.toggle("on", [...live].some((k) => k.endsWith(`>${id}`)));
  }
}

// --- side cards -----------------------------------------------------------------------
function drawLive() {
  const rows = [];
  for (const [name, s] of Object.entries(nodes)) for (const l of s?.live ?? []) if (l.to) {
    const it = plan.items.find((i) => i.id === l.item), c = KIND[it?.cls]?.[1];
    rows.push(`<li><b>${place(name)}</b> to <b>${place(l.to)}</b>: ${fileName(l.item)}${l.version > 1 ? ` v${l.version}` : ""}<div class="bar" style="--c:${c}"><i style="width:${(100 * l.sent / Math.max(1, l.pieces)).toFixed(0)}%"></i></div></li>`);
  }
  $("#live").innerHTML = rows.join("") || `<li class="empty">Nothing is moving. The bus is on the road between receivers, or the schools have no power.</li>`;
  const sum = (k) => Object.values(nodes).reduce((a, s) => a + (s?.count?.[k] ?? 0), 0);
  const cuts = Object.values(nodes).reduce((a, s) => a + (s?.log ?? []).filter((e) => e.what === "cut off").length, 0);
  const sealed = Object.values(nodes).reduce((a, s) => a + Object.keys(s?.waiting ?? {}).length, 0);
  const gone = nodes.depot?.withdrawn ?? [];
  $("#guard").innerHTML = `<dt>Unknown devices turned away at the door</dt><dd>${sum("refused at door")}</dd><dt>Junk connections blocked</dt><dd>${sum("blocked")}</dd>
    <dt>Fake files refused (bad signature)</dt><dd>${sum("rejected")}</dd><dt>Fake files accepted</dt><dd>${sum("accepted")}</dd>
    <dt>Exams at schools, still sealed until exam morning</dt><dd>${sealed}</dd><dt>Exams opened on exam morning</dt><dd>${sum("exams opened")}</dd>
    <dt>Exam codes sent by Oshodi</dt><dd>${sum("codes sent")}</dd><dt>Schools with keys withdrawn</dt><dd>${gone.length ? gone.map(place).join(", ") : "none"}</dd>${sum("codes held back") ? `<dt>Exam codes held back from them</dt><dd>${sum("codes held back")}</dd>` : ""}
    <dt>Fake delivery receipts refused</dt><dd>${sum("fake receipts")}</dd>${sum("withdrawn receipts") ? `<dt>Receipts refused from withdrawn schools</dt><dd>${sum("withdrawn receipts")}</dd>` : ""}<dt>Damaged pieces caught and sent again</dt><dd>${sum("damaged")}</dd><dt>Files cut off by the bus leaving, recently</dt><dd>${cuts}</dd>${sum("errors") ? `<dt>Device errors</dt><dd>${sum("errors")}</dd>` : ""}`;
}

function arrivals() {
  const got = new Map();
  for (const s of plan.schools) for (const [item, vs] of Object.entries(nodes[s.id]?.arrived ?? {})) for (const [v, t] of Object.entries(vs)) got.set(`${s.id}|${item}|${v}`, t);
  return got;
}

function drawCheck(now) {
  // A school whose keys were withdrawn is cut off on purpose, so its missing deliveries are left out.
  const gone = new Set(nodes.depot?.withdrawn ?? []), got = arrivals();
  const due = plan.expected.filter((e) => e[3] !== null && e[3] <= now && !(gone.has(e[0]) && !got.has(`${e[0]}|${e[1]}|${e[2]}`)));
  const same = due.filter((e) => got.has(`${e[0]}|${e[1]}|${e[2]}`)), extra = [...got.keys()].filter((k) => !plan.expected.some((e) => `${e[0]}|${e[1]}|${e[2]}` === k && e[3] !== null));
  const gaps = same.map((e) => Math.abs(got.get(`${e[0]}|${e[1]}|${e[2]}`) - e[3]) / 60).sort((a, b) => a - b);
  const mid = gaps.length ? gaps[Math.floor(gaps.length / 2)] : null;
  $("#check").innerHTML = `<table><tr><td>Deliveries the simulator expected by now</td><td class="n">${due.length}</td></tr>
    <tr><td>Of those, made by the network</td><td class="n">${same.length}</td></tr>
    <tr><td>Made by the network but not by the simulator</td><td class="n">${extra.length}</td></tr>
    <tr><td>Typical difference in arrival time</td><td class="n">${mid === null ? "–" : mid < 1 ? "under 1 min" : `${mid.toFixed(0)} min`}</td></tr></table>
    <p class="sub" style="margin-top:8px">Both used the same trips, files and method. Small differences come from real connection delays.${gone.size ? " Deliveries a withdrawn school did not get are left out." : ""}</p>`;
}

function drawReports(now) {
  const got = arrivals(), rows = nodes.depot?.reports ?? [], known = new Map(rows.map((r) => [`${r[0]}|${r[1]}|${r[2]}`, r]));
  const lag = rows.map((r) => r[4] - r[3]).sort((a, b) => a - b), mid = lag.length ? lag[Math.floor(lag.length / 2)] : null;
  const body = plan.schools.map((s) => {
    const mine = [...got.keys()].filter((k) => k.startsWith(`${s.id}|`)), told = mine.filter((k) => known.has(k));
    const last = Math.max(-1, ...rows.filter((r) => r[0] === s.id).map((r) => r[4]));
    return `<tr><td>${place(s.id)}</td><td class="n">${mine.length}</td><td class="n">${told.length}</td><td class="n">${mine.length - told.length}</td><td>${last < 0 ? "no news yet" : when(last)}</td></tr>`;
  }).join("");
  $("#reports").innerHTML = `<p style="margin:4px 0 10px">Oshodi has receipts for <b>${known.size}</b> of <b>${got.size}</b> files delivered so far.${mid === null ? "" : ` News of a delivery typically reaches Oshodi <b>${span(mid)}</b> after the file arrived.`}</p>
    <table><thead><tr><th>School</th><th class="n">Files received</th><th class="n">Reported to Oshodi</th><th class="n">Not reported yet</th><th>Latest news reached Oshodi</th></tr></thead><tbody>${body}</tbody></table>`;
}

function drawFeed() {
  const rows = [];
  for (const [name, s] of Object.entries(nodes)) for (const e of s?.log ?? []) {
    if (e.what === "sent") continue;                  // shown by the receiving side
    const f = e.item ? `${fileName(e.item)}${e.version > 1 ? ` v${e.version}` : ""}` : "";
    const text = e.what === "complete" ? `${place(name)} received ${f} from ${place(e.peer)}`
      : e.what === "cut off" ? `${place(e.peer)} left ${place(name)} in range too soon: ${f} stopped at ${e.kept} of ${e.pieces} pieces, kept for next time`
      : e.what === "receipts" ? `Oshodi received ${e.n} delivery receipt${e.n === 1 ? "" : "s"} from ${place(e.peer).toLowerCase()}`
      : e.what === "rejected" ? `${place(name)} refused a fake file (bad signature)`
      : e.what === "refused" && name !== "intruder" ? `${place(name)} turned away a connection at the door (${esc(e.why)})`
      : e.what === "blocked" ? `${place(name)} blocked an address that kept failing, for a minute`
      : e.what === "flood" ? `An intruder opened ${e.sent} junk connections to ${place(e.peer)}; ${e.served ? `${e.served} were served` : "none were served"}`
      : e.what === "opened" ? `${place(name)} opened ${f} with its own key and the exam-morning code`
      : e.what === "held back" ? `Oshodi held back the code for ${f} from ${place(e.peer)}: its keys are withdrawn`
      : e.what === "withdrawn" ? `${place(name)} learned that ${e.schools.map(place).join(", ")} ${e.schools.length > 1 ? "have" : "has"} had keys withdrawn`
      : e.what === "error" ? `${place(name)}: problem sending to ${place(e.peer)} (${esc(e.why)})` : null;
    if (text) rows.push([e.t, text, e.what]);
  }
  rows.sort((a, b) => b[0] - a[0]);
  // Repeated attacks: show only the latest of each kind; the Protection card counts them all.
  const seen = new Set();
  for (let i = 0; i < rows.length; i++) {
    const k = rows[i][2];
    if (!["refused", "blocked", "flood", "rejected"].includes(k)) continue;
    if (seen.has(k)) rows.splice(i--, 1); else seen.add(k);
  }
  $("#feed").innerHTML = rows.slice(0, 16).map(([t, x]) => `<li><span class="when">${when(t)}</span>${x}</li>`).join("") || `<li class="empty">Nothing yet.</li>`;
}

// --- school office --------------------------------------------------------------------
function drawSchool(now) {
  const s = plan.schools.find((x) => x.id === school), me = nodes[school];
  const levels = s.levels.map((l) => ["primary", "junior secondary", "senior secondary"][l]).join(", ");
  $("#school-note").textContent = `${levels}. Reached through ${place(s.parent)}${s.parent !== s.receiver ? `, which is fed by ${place(s.receiver)}` : ""}, ${s.km} km away. ${me ? "" : "This school's device is not answering."}`;
  const arrived = me?.arrived ?? {}, held = me?.files ?? {};
  const told = new Set((nodes.depot?.reports ?? []).filter((r) => r[0] === school).map((r) => `${r[1]}|${r[2]}`));
  const coming = [], received = [], updated = [];
  for (const it of plan.items) {
    if (!(it.level === null || s.levels.includes(it.level))) continue;
    const out = it.versions.filter((v) => v.published <= now);
    if (!out.length) continue;
    const newest = out[out.length - 1], have = Object.keys(arrived[it.id] ?? {}).map(Number), top = have.length ? Math.max(...have) : 0;
    const [label, colour] = KIND[it.cls];
    if (top) {
      const v = it.versions[top - 1], at = arrived[it.id][top], ok = at <= v.deadline;
      const row = `<li style="--c:${colour}"><i class="dot"></i><b>${fileName(it.id)}${top > 1 ? `, version ${top}` : ""}</b><span class="tag ${ok ? "ok" : "late"}">${ok ? "on time" : "late"}</span><span class="meta">${when(at)}, ${label.toLowerCase()}, signature checked.${me?.opened?.[it.id] ? " Sealed on the way; opened with this school's own key and the exam-morning code." : me?.waiting?.[it.id] !== undefined ? ` Sealed until exam morning: the code is due ${when(me.waiting[it.id])}.` : ""} ${told.has(`${it.id}|${top}`) ? "Reported to Oshodi." : "Receipt on its way to Oshodi."}</span></li>`;
      received.push([at, row]);
      if (top > 1) {
        const before = Math.min(...Object.values(arrived[it.id])) < at;   // it had an older version first
        updated.push([at, `<li style="--c:${colour}"><i class="dot"></i><b>${fileName(it.id)}</b><span class="tag new">version ${top}</span><span class="meta">${before ? `Updated ${when(at)}. Only the changed pieces travelled.` : `Arrived ${when(at)} already updated, so the older version was never needed.`}</span></li>`]);
      }
    }
    if (newest.version > top) {
      const f = held[it.id], part = f && f.newest === newest.version ? f.held / f.pieces : 0, left = newest.deadline - now;
      coming.push([newest.deadline, `<li style="--c:${colour}"><i class="dot"></i><b>${fileName(it.id)}${newest.version > 1 ? `, version ${newest.version}` : ""}</b><span class="tag ${left < 0 ? "late" : ""}">${left < 0 ? `late by ${span(left)}` : `due in ${span(left)}`}</span>
        <span class="meta">${top ? "Newer version published at Oshodi" : "Published at Oshodi"} ${when(newest.published)}${part ? `, ${Math.round(part * 100)}% here` : ""}</span>${part ? `<div class="bar"><i style="width:${part * 100}%"></i></div>` : ""}</li>`]);
    }
  }
  const list = (id, rows, empty, order = 1) => { $(id).innerHTML = rows.sort((a, b) => order * (a[0] - b[0])).map((r) => r[1]).join("") || `<li class="empty">${empty}</li>`; };
  list("#coming", coming, "Nothing waiting. Everything published so far is here.");
  list("#received", received, "Nothing yet.", -1);
  list("#updated", updated, "No file has been updated yet.", -1);
  const pass = plan.windows.find((w) => w[0] === "pass" && w[2] === s.receiver && w[3] > now);
  const link = plan.windows.find((w) => w[0] === "relay" && w[2] === s.id && w[4] > now);
  const linkOpen = link && link[3] <= now;
  $("#next").innerHTML = pass ? `<p class="big">${when(pass[3])}</p><p>The bus passes ${place(s.receiver)} in ${span(pass[3] - now)}. It has about ${span(pass[4] - pass[3])} in range.</p>` : `<p class="big">No more buses in this run</p>`;
  $("#next").innerHTML += link ? `<p class="sub">${linkOpen ? `This school's link is up now, until ${clock(link[4])}.` : `This school's link comes up ${when(link[3])}, when its power comes on.`}</p>` : "";
}

// --- main loop ------------------------------------------------------------------------
function draw() {
  if (!plan) return;
  const now = simNow(), end = plan.end, started = now >= plan.clock[0][0];
  $("#when").textContent = started ? when(Math.min(now, end)) : "Starting…";
  const up = Object.values(nodes).filter(Boolean).length;
  const policy = Object.values(nodes).find((s) => s?.policy)?.policy ?? "molue";
  $("#state").textContent = !started ? `Devices starting: ${up} answering.` : now >= end ? `Finished: ${plan.days - 1} simulated days with files to carry. ${up} devices answering.` : `Running ${policy === "molue" ? "MOLUE" : policy}. ${up} devices answering. Simulated time runs slowly while the bus is near a receiver and fast in between.`;
  if (tab === "network") { drawRoad(now); drawLive(); drawCheck(now); drawReports(now); drawFeed(); } else drawSchool(now);
}

async function poll() {
  try {
    const r = await fetch("api/state"), d = await r.json();
    offset = d.server_time - Date.now() / 1000; nodes = d.nodes;
  } catch { /* the dashboard is restarting; try again */ }
  draw();
  setTimeout(poll, 1000);
}

// --- playing back a recorded run ---------------------------------------------------------
const SPEEDS = [1, 4, 16];
function speedAt(t) {                     // the run's own pace: slow near a receiver, fast in between
  let v = plan.clock[0][1];
  for (const [at, speed] of plan.clock) { if (at > t) break; v = speed; }
  return v;
}
function applyFrames() {
  const f = replay.frames;
  let lo = 0, hi = f.length - 1;          // the last frame at or before the replay time
  while (lo < hi) { const mid = (lo + hi + 1) >> 1; if (f[mid][0] <= replay.t) lo = mid; else hi = mid - 1; }
  if (lo < replay.applied) { nodes = {}; replay.applied = -1; }
  for (let i = replay.applied + 1; i <= lo; i++) Object.assign(nodes, f[i][1]);
  const changed = lo !== replay.applied;
  replay.applied = lo;
  return changed;
}
function replayTick() {
  const now = performance.now() / 1000, dt = Math.min(0.5, now - replay.last);
  replay.last = now;
  if (replay.playing) replay.t = Math.min(plan.end, replay.t + dt * speedAt(replay.t) * replay.speed);
  if (replay.t >= plan.end) replay.playing = false;
  if (applyFrames() || now - replay.drawn > 1) { replay.drawn = now; draw(); }
  $("#rp-play").textContent = replay.playing ? "Pause" : replay.t >= plan.end ? "Play again" : "Play";
  if (document.activeElement !== $("#rp-seek")) $("#rp-seek").value = replay.t;
  requestAnimationFrame(replayTick);
}
function startReplay(data) {
  const set = data.settings, f = data.frames, first = Math.max(f[0][0], plan.clock[0][0]);
  replay = { frames: f, t: first, first, applied: -1, playing: true, speed: 4, last: performance.now() / 1000, drawn: 0 };
  document.title = "MOLUE network: recorded run";
  const [who, day] = (set.withdraw || "").split("@");
  const gone = who ? ` ${place(who)}'s keys are withdrawn on ${when(parseFloat(day) * DAY)}, as if its device were stolen.` : "";
  const bar = document.createElement("div");
  bar.id = "replay";
  bar.innerHTML = `<b>Recorded run</b>
    <button id="rp-play">Pause</button>
    <span class="speeds" role="group" aria-label="Playback speed">${SPEEDS.map((v) => `<button data-v="${v}" aria-pressed="${v === 4}">${v}×</button>`).join("")}</span>
    <input id="rp-seek" type="range" min="${first}" max="${plan.end}" step="60" value="${first}" aria-label="Jump to a time in the run">
    <p class="sub">A recording of the network version running on one computer: every device a separate program, files crossing real connections, an intruder attacking. Exam codes were sent ${set.release_hours} hours before each exam so you can watch exams open.${gone} <a href="https://github.com/Bit06/MOLUE">Run it live yourself</a>.</p>`;
  $("#top").after(bar);
  $("#rp-play").onclick = () => {
    if (replay.t >= plan.end) replay.t = replay.first;
    replay.playing = !replay.playing;
  };
  for (const b of bar.querySelectorAll(".speeds button")) b.onclick = () => {
    replay.speed = +b.dataset.v;
    for (const x of bar.querySelectorAll(".speeds button")) x.setAttribute("aria-pressed", x === b);
  };
  $("#rp-seek").oninput = (e) => { replay.t = +e.target.value; };
  requestAnimationFrame(replayTick);
}

for (const b of document.querySelectorAll(".tabs button")) b.onclick = () => {
  tab = b.dataset.tab;
  for (const x of document.querySelectorAll(".tabs button")) x.setAttribute("aria-pressed", x === b);
  for (const v of document.querySelectorAll(".view")) v.hidden = v.id !== tab;
  draw();
};
$("#pick").onchange = (e) => { school = e.target.value; draw(); };

(async () => {
  // A recording next to the page means this is the website copy: play it back.
  const recorded = await fetch("replay/plan.json").then((r) => r.ok ? r.json() : null).catch(() => null);
  if (recorded) plan = recorded;
  else for (;;) { try { plan = await (await fetch("api/plan")).json(); break; } catch { await new Promise((r) => setTimeout(r, 1000)); } }
  $("#pick").innerHTML = plan.schools.map((s) => `<option value="${s.id}">${place(s.id)}</option>`).join("");
  school = plan.schools[0].id;
  document.querySelector(".road-card .sub").textContent = `One bus, ${plan.receivers.length} receivers beside the road, ${plan.schools.length} schools. Each box is its own device on the network; a line lights up while files cross it.`;
  buildRoad();
  if (recorded) {                         // stored compressed; unpacked here
    const packed = await fetch("replay/frames.json.gz");
    startReplay(await new Response(packed.body.pipeThrough(new DecompressionStream("gzip"))).json());
  }
  else poll();
  setInterval(() => { if (plan && tab === "network") drawRoad(simNow()); }, 100);   // smooth bus between polls
})();
