// The report: how each method did, day by day and stop by stop. It only counts what the
// simulator recorded in the replay file.
import { clamp } from "./data.js";
import { clock } from "./hud.js";

const DAY = 86400, $ = (s, root = document) => root.querySelector(s);
const TYPES = [["exam", "Exams"], ["notice", "Notices"], ["core", "Lessons"], ["enrichment", "Videos"]];
export const METHODS = { naive: "Simplest method", priority: "Important files first", molue: "MOLUE" };
const pct = (v) => (v === null || Number.isNaN(v) ? "–" : `${(v * 100).toFixed(v > 0.995 && v < 1 ? 1 : 0)}%`);
const onTime = (r) => r[4] !== null && r[4] <= r[3];
const when = (t) => `day ${Math.floor(t / DAY) + 1}, ${clock(t)}`;
const school = (id) => `School ${id.replace("school-", "").toUpperCase()}`;

export class Report {
  constructor({ getReplay, setDesign, watch }) {
    Object.assign(this, { getReplay, setDesign, watch, type: "all", day: 8 });
    this.box = $("#report");
    this.box.addEventListener("click", (e) => {
      const b = e.target.closest("[data-do]");
      if (!b) return;
      const [what, value] = b.dataset.do.split(":");
      if (what === "design") this.setDesign(value).then(() => this.draw());
      if (what === "watch") { this.box.close(); this.watch(this.getReplay().passes[+value]); }
      if (what === "csv") this.save(value);
      if (what === "print") print();
      if (what === "close") this.box.close();
    });
    this.box.addEventListener("change", (e) => {
      if (e.target.id === "r-type") { this.type = e.target.value; this.chart(); }
      if (e.target.id === "r-day") { this.day = +e.target.value; this.stops(); this.chart(); }
    });
  }

  open(day) { this.day = day; this.draw(); this.box.showModal(); this.chart(); }

  draw() {
    const r = this.getReplay(), first = r.design === "first", best = (k) => Math.max(...r.table.map((x) => x[k]));
    const cols = [["value", "Overall value"], ["on_time_exam", "Exams"], ["on_time_notice", "Notices"], ["on_time_core", "Lessons"], ["on_time_enrichment", "Videos"], ["worst_school", "Worst-served school"]];
    const schools = r.schools.map(([id, , receiver]) => ({ id, receiver, n: 0, ok: Object.fromEntries(Object.keys(METHODS).map((m) => [m, 0])) })), at = Object.fromEntries(schools.map((s) => [s.id, s]));
    for (const m of Object.keys(METHODS)) for (const d of r.methods[m].due) { if (m === "molue") at[d[0]].n++; at[d[0]].ok[m] += onTime(d); }
    this.box.innerHTML = `
      <header><h2>Report: ${first ? "first" : "improved"} design</h2>
        <div class="group"><button data-do="design:first" aria-pressed="${first}">First design</button><button data-do="design:improved" aria-pressed="${!first}">Improved design</button></div>
        <button class="close" data-do="close" aria-label="Close the report">Close</button></header>
      <section><h3>Share delivered on time, average of 30 simulated runs</h3>
        <div class="scroll"><table class="wide"><thead><tr><th>Method</th>${cols.map(([, n]) => `<th class="n">${n}</th>`).join("")}</tr></thead>
        <tbody>${r.table.map((x) => `<tr${x.key === "molue" ? ' class="us"' : ""}><th>${x.name}</th>${cols.map(([k]) => `<td class="n">${x[k] >= best(k) - 0.0005 ? `<b>${(x[k] * 100).toFixed(1)}%</b>` : `${(x[k] * 100).toFixed(1)}%`}</td>`).join("")}</tr>`).join("")}</tbody></table></div>
        <p>Best in each column is bold. Overall value counts an exam or notice as 10, a lesson as 3 and a video as 1. Those weights are my choice. Everything below is the single run the map is showing.</p></section>
      <section><div class="head"><h3>Day by day: files that arrived on time, out of those due that day</h3>
        <label>Type <select id="r-type"><option value="all">All files</option>${TYPES.map(([k, n]) => `<option value="${k}"${k === this.type ? " selected" : ""}>${n}</option>`).join("")}</select></label></div>
        <div id="r-chart"></div></section>
      <section><div class="head"><h3>Every time the bus met a receiver</h3>
        <label>Day <select id="r-day">${Array.from({ length: r.days }, (_, i) => `<option value="${i}"${i === this.day ? " selected" : ""}>${i + 1}${r.lost.includes(i) ? " (no bus)" : ""}</option>`).join("")}</select></label></div>
        <div id="r-stops" class="scroll"></div></section>
      <section><h3>When things go wrong, average of 30 simulated runs of the improved design</h3><div id="r-trouble" class="scroll"></div>
        <p>Each problem was added on top of the normal weak signal, skipped stops and breakdowns. How often each one happens is my guess, set harsh on purpose. These are stress tests; they don't predict real rates, and the map does not show them.</p></section>
      <section><h3>Each school, all three weeks</h3><div class="scroll"><table><thead><tr><th>School</th><th>Served by</th><th class="n">Files due</th>${Object.values(METHODS).map((n) => `<th class="n">${n}</th>`).join("")}</tr></thead>
        <tbody>${schools.map((s) => `<tr><th>${school(s.id)}</th><td>${s.receiver.replace("receiver-", "Receiver ")}</td><td class="n">${s.n}</td>${Object.keys(METHODS).map((m) => `<td class="n">${pct(s.n ? s.ok[m] / s.n : null)}</td>`).join("")}</tr>`).join("")}</tbody></table></div></section>
      <footer><button data-do="csv:files">Download every file (CSV)</button><button data-do="csv:stops">Download every stop (CSV)</button><button data-do="print">Print or save as PDF</button>
        <p>Simulated run, seed ${r.seed}. Nothing here was measured on real equipment.</p></footer>`;
    this.chart(); this.stops(); this.trouble();
  }

  async trouble() {
    const p = (v) => `${(v * 100).toFixed(1)}%`;
    this.problems ??= await fetch("data/trouble.json").then((r) => { if (!r.ok) throw new Error(r.status); return r.json(); }).catch(() => null);
    $("#r-trouble").innerHTML = !this.problems ? "<p>This table could not be loaded.</p>" : `<table class="wide"><thead><tr><th>Problem</th><th>How bad</th><th class="n">MOLUE, overall</th><th class="n">MOLUE, exams</th><th class="n">MOLUE, worst school</th><th class="n">Important first, overall</th><th class="n">Simplest, overall</th></tr></thead>
      <tbody>${this.problems.map(({ name, level, methods: m }) => `<tr><th>${name}</th><td>${level}</td><td class="n"><b>${p(m.molue.value)}</b></td><td class="n">${p(m.molue.on_time_exam)}</td><td class="n">${p(m.molue.worst_school)}</td><td class="n">${p(m.priority.value)}</td><td class="n">${p(m.naive.value)}</td></tr>`).join("")}</tbody></table>`;
  }

  /** Share on time for each day, by when the files were due. */
  series(method) {
    const r = this.getReplay(), ok = Array(r.days).fill(0), all = Array(r.days).fill(0);
    for (const d of r.methods[method].due) {
      if (this.type !== "all" && d[1] !== this.type) continue;
      const day = Math.min(r.days - 1, Math.floor(d[3] / DAY));
      all[day]++; ok[day] += onTime(d);
    }
    return all.map((n, i) => ({ n, ok: ok[i], v: n ? ok[i] / n : null }));
  }

  chart() {
    const r = this.getReplay(), host = $("#r-chart"), W = Math.max(300, host.clientWidth || 900), H = 230, L = 44, R = W < 560 ? 14 : 150, T = 12, B = 28;
    const x = (i) => L + (i / (r.days - 1)) * (W - L - R), y = (v) => T + (1 - v) * (H - T - B), data = Object.keys(METHODS).map((m) => [m, this.series(m)]);
    const line = (s) => { let out = "", pen = "M"; s.forEach((p, i) => { if (p.v === null) return; out += `${pen}${x(i).toFixed(1)},${y(p.v).toFixed(1)}`; pen = "L"; }); return out; };
    // Labels at the right-hand end, pushed apart where lines finish close together.
    const tags = data.map(([m, s]) => ({ m, y: y(s.findLast((p) => p.v !== null)?.v ?? 0) })).sort((a, b) => a.y - b.y);
    tags.forEach((t, i) => { if (i) t.y = Math.max(t.y, tags[i - 1].y + 17); });
    const over = tags.length ? Math.max(0, tags.at(-1).y - (H - B)) : 0;
    tags.forEach((t) => { t.y -= over; });
    host.innerHTML = `<p class="legend">${Object.entries(METHODS).map(([m, n]) => `<span><i class="${m}"></i>${n}</span>`).join("")}</p>
      <svg viewBox="0 0 ${W} ${H}" width="${W}" height="${H}" role="img" aria-label="Line chart of the share of files on time each day, for three methods">
      ${[0, 0.25, 0.5, 0.75, 1].map((v) => `<line class="grid" x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}"/><text x="${L - 8}" y="${y(v) + 5}" text-anchor="end">${v * 100}%</text>`).join("")}
      ${Array.from({ length: r.days }, (_, i) => (i % (W < 560 ? 5 : 2) === 0 ? `<text x="${x(i)}" y="${H - 6}" text-anchor="middle">${i + 1}</text>` : "")).join("")}
      <line class="pick" x1="${x(this.day)}" x2="${x(this.day)}" y1="${T}" y2="${H - B}"/>
      ${data.map(([m, s]) => `<path class="${m}" d="${line(s)}"/>`).join("")}
      ${R > 100 ? tags.map((t) => `<text class="tag" x="${W - R + 10}" y="${t.y + 5}">${METHODS[t.m]}</text>`).join("") : ""}
      <g class="dots"></g></svg><div class="tip" hidden></div>`;
    const svg = $("svg", host), tip = $(".tip", host), dots = $(".dots", svg);
    const day = (e) => { const b = svg.getBoundingClientRect(); return clamp(Math.round(((e.clientX - b.left) * W / b.width - L) / (W - L - R) * (r.days - 1)), 0, r.days - 1); };
    svg.onpointermove = (e) => {
      const i = day(e);
      dots.innerHTML = `<line class="cross" x1="${x(i)}" x2="${x(i)}" y1="${T}" y2="${H - B}"/>${data.map(([m, s]) => (s[i].v === null ? "" : `<circle class="${m}" cx="${x(i)}" cy="${y(s[i].v)}" r="4.5"/>`)).join("")}`;
      tip.hidden = false;
      tip.innerHTML = `<b>Day ${i + 1}</b>${data.map(([m, s]) => `<span><i class="${m}"></i>${METHODS[m]}<em>${s[i].n ? `${s[i].ok} of ${s[i].n}` : "nothing due"}</em></span>`).join("")}`;
      tip.style.left = `${clamp(x(i) + 14, 0, W - 250)}px`;
    };
    svg.onpointerleave = () => { tip.hidden = true; dots.innerHTML = ""; };
    svg.onclick = (e) => { this.day = day(e); $("#r-day").value = this.day; this.stops(); this.chart(); };
  }

  rows() {
    const r = this.getReplay();
    return r.passes.map((p) => ({ p, day: Math.floor(p.start / DAY), per: Object.fromEntries(Object.keys(METHODS).map((m) => {
      const f = r.methods[m].byPass.get(p);
      return [m, { whole: f.filter((q) => q.finished).length, cut: f.filter((q) => !q.finished).length, mb: f.reduce((a, q) => a + q.mb, 0) }];
    })) }));
  }

  stops() {
    const r = this.getReplay(), rows = this.rows().filter((q) => q.day === this.day);
    $("#r-stops").innerHTML = !rows.length ? `<p>The bus broke down on day ${this.day + 1} and no spare was available, so it met no receivers.</p>`
      : `<table><thead><tr><th>Time</th><th>Receiver</th><th>Bus</th><th class="n">In range</th><th class="n">Room for</th>${Object.values(METHODS).map((n) => `<th class="n">${n}</th>`).join("")}<th></th></tr></thead><tbody>${rows.map(({ p, per }) => `<tr>
        <td>${clock(p.start)}</td><th>${p.receiver.replace("receiver-", "Receiver ")}</th><td>${p.stopped ? "stops" : "drives past"}</td><td class="n">${Math.round(p.end - p.start)} s</td><td class="n">${Math.round(p.cum.at(-1))} MB</td>
        ${Object.keys(METHODS).map((m) => `<td class="n">${per[m].whole} files${per[m].cut ? `<small>${per[m].cut} cut off</small>` : ""}</td>`).join("")}
        <td><button data-do="watch:${r.passes.indexOf(p)}">Watch</button></td></tr>`).join("")}</tbody></table>`;
  }

  save(kind) {
    const r = this.getReplay(), out = [];
    if (kind === "files") {
      out.push(["design", "method", "school", "type", "file", "version", "sent_out", "deadline", "arrived", "on_time", "hours_taken"]);
      for (const [m, n] of Object.entries(METHODS)) for (const d of r.methods[m].due)
        out.push([r.design, n, school(d[0]), TYPES.find((t) => t[0] === d[1])[1], d[5], d[6], when(d[2]), when(d[3]), d[4] === null ? "never" : when(d[4]), onTime(d) ? "yes" : "no", d[4] === null ? "" : ((d[4] - d[2]) / 3600).toFixed(1)]);
    } else {
      out.push(["design", "day", "time", "receiver", "bus_stopped", "seconds_in_range", "room_mb", ...Object.keys(METHODS).flatMap((m) => [`${m}_files`, `${m}_cut_off`, `${m}_mb`])]);
      for (const { p, day, per } of this.rows()) out.push([r.design, day + 1, clock(p.start), p.receiver, p.stopped ? "yes" : "no", Math.round(p.end - p.start), Math.round(p.cum.at(-1)), ...Object.keys(METHODS).flatMap((m) => [per[m].whole, per[m].cut, per[m].mb.toFixed(1)])]);
    }
    const a = document.createElement("a");
    a.href = URL.createObjectURL(new Blob([out.map((l) => l.map((v) => (/[",]/.test(v) ? `"${String(v).replace(/"/g, '""')}"` : v)).join(",")).join("\n")], { type: "text/csv" }));
    a.download = `molue-${r.design}-${kind}.csv`;
    a.click();
    setTimeout(() => URL.revokeObjectURL(a.href), 5000);
  }
}
