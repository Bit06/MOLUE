// Everything on the page around the 3D view. It only displays what the engine recorded.
import { Replay, clamp, countUpTo } from "./data.js";

const $ = (s, root = document) => root.querySelector(s);
const NAMES = { exam: "Exam", notice: "Notice", core: "Lesson", enrichment: "Video" };
const DAY = 86400;
export const clock = (t) => {
  const s = Math.floor(((t % DAY) + DAY) % DAY);
  return `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor(s / 60) % 60).padStart(2, "0")}`;
};
const fileName = (f) => `${NAMES[f.cls]} ${+f.item.split("-")[1]}${f.version > 1 ? " update" : ""}`;
const receiverName = (id) => `Receiver ${id.split("-")[1]}`;
const RIVALS = { naive: ["Simplest method", "Oldest first, whole files only", "Simplest"], priority: ["Important first", "By type of file, resumes, sends changes only", "Important"] };
const set = (el, text) => { if (el.textContent !== text) el.textContent = text; };
const plural = (n, word) => `${n} ${word}${n === 1 ? "" : "s"}`;

export class Hud {
  constructor(geo) {
    this.geo = geo;
    this.left = [$("#panel section"), $(".score .row")];
    this.setRival("naive");
  }

  /** Which method MOLUE is shown against. */
  setRival(m) {
    this.rival = m; this.shownPass = undefined;
    const [section, row] = this.left, [name, how, short] = RIVALS[m];
    section.dataset.method = row.dataset.method = m;
    set($(".pick b", section), name); set($(".pick span", section), how); set($("span", row), short);
    this.sections = Object.fromEntries([...document.querySelectorAll("#panel section")].map((s) => [s.dataset.method, s]));
    this.rows = Object.fromEntries([...document.querySelectorAll(".score .row")].map((s) => [s.dataset.method, s]));
    if (this.replay) this._final();
  }

  _final() {
    const { replay, rival } = this, share = (x) => `${(x * 100).toFixed(1)}%`, mean = (m) => share(replay.table.find((x) => x.key === m).value);
    const own = (m) => share(replay.methods[m].score.value);
    $("#final").innerHTML = `Value on time after all three weeks: <b>${own(rival)}</b> for ${rival === "naive" ? "the simplest method" : "important files first"}, <b>${own("molue")}</b> for MOLUE. Averages over 30 runs: ${mean(rival)} and ${mean("molue")}.`;
  }

  setReplay(replay, onJump) {
    this.replay = replay;
    this.shownPass = undefined;
    this._final();
    const days = $("#days");
    const now = days.value;
    days.replaceChildren(...Array.from({ length: replay.days }, (_, i) => new Option(i + 1 + (replay.lost.includes(i) ? " (no bus)" : ""), i)));
    if (now) days.value = now;
    this._strip(onJump);
  }

  _strip(onJump) {
    const svg = $("#strip"), { geo, replay } = this, W = svg.clientWidth || 1000, H = 58, ground = 38;
    const x = (m) => 6 + (m / geo.meta.length) * (W - 12);
    let top = 0;
    const pts = [];
    for (let i = 0; i <= 240; i++) { const h = geo.road[3 * Math.round(i / 240 * (geo.n - 1)) + 2]; top = Math.max(top, h); pts.push([x(i / 240 * geo.meta.length), h]); }
    const path = `M${pts.map(([a, h]) => `${a.toFixed(1)},${(ground - 3 - 27 * h / top).toFixed(1)}`).join("L")}L${x(geo.meta.length)},${ground}L6,${ground}Z`;
    const towns = [["Oshodi, Lagos", 0, "start"], ["Ibadan", 122000, "middle"], ["Oyo", 178500, "middle"], ["Ogbomoso", geo.meta.length, "end"]];
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.innerHTML = `<defs><clipPath id="done"><rect x="0" y="0" width="0" height="${H}"/></clipPath></defs>
      <path class="hill" d="${path}"/><path class="gone" d="${path}" clip-path="url(#done)"/>
      ${towns.map(([n, m, a]) => `<text x="${x(m)}" y="${H - 3}" text-anchor="${a}">${n}</text>`).join("")}
      ${replay.receivers.map(([id, m, , stop]) => `<g class="stop" data-id="${id}" tabindex="0" role="button" aria-label="${receiverName(id)}, kilometre ${Math.round(m / 1000)}${stop ? ", at a bus stop" : ""}"><title>${receiverName(id)}, km ${Math.round(m / 1000)}${stop ? ", at a bus stop" : ", the bus drives past"}</title><rect x="${x(m) - 12}" y="0" width="24" height="46" fill="transparent"/><circle cx="${x(m)}" cy="${ground}" r="6"/><text x="${x(m)}" y="${ground - 12}" text-anchor="middle">${id.split("-")[1]}</text></g>`).join("")}
      <path class="bus" d="M-9,-6h15q4,0 4,5v5h-19z"/>`;
    for (const g of svg.querySelectorAll(".stop")) {
      g.addEventListener("click", () => onJump(g.dataset.id));
      g.addEventListener("keydown", (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); onJump(g.dataset.id); } });
    }
    this.stripX = x; this.stripGround = ground;
    this.stripBus = $(".bus", svg); this.stripDone = $("#done rect", svg);
  }

  _buildPass(pass) {
    this.shownPass = pass;
    const peak = Math.max(...pass.mbps, 1), n = pass.mbps.length, W = 360, H = 44;
    const line = pass.mbps.map((r, i) => `${(i / n * W).toFixed(1)},${(H - r / peak * H).toFixed(1)}L${((i + 1) / n * W).toFixed(1)},${(H - r / peak * H).toFixed(1)}`).join("L");
    const d = `M0,${H}L${line}L${W},${H}Z`;
    $("#signal-area").setAttribute("d", d); $("#signal-done").setAttribute("d", d);
    this.items = {};
    for (const [m, section] of Object.entries(this.sections)) {
      const flows = this.replay.methods[m].byPass.get(pass);
      this.items[m] = flows.map((f) => {
        const li = document.createElement("li");
        li.className = f.cls;
        li.innerHTML = `<div class="top"><span>${fileName(f)}</span><span>${f.mb < 10 ? f.mb.toFixed(1) : Math.round(f.mb)} MB</span></div><div class="track"><i style="width:0"></i></div><span class="note"></span>`;
        li.hidden = true;
        return { f, li, bar: $("i", li), note: $(".note", li) };
      });
      $(".files", section).replaceChildren(...this.items[m].map((x) => x.li));
    }
  }

  update(s) {
    const { replay } = this, { t, bus } = s, day = Math.floor(t / DAY);
    set($("#day"), `Day ${day + 1}`); set($("#clock"), clock(t)); set($("#status"), s.status);
    const days = $("#days");
    if (document.activeElement !== days) days.value = String(clamp(day, 0, replay.days - 1));

    this.stripBus.setAttribute("transform", `translate(${this.stripX(bus.m)} ${this.stripGround - 6}) scale(${bus.up ? 1 : -1} 1)`);
    this.stripDone.setAttribute("width", this.stripX(bus.m));
    const pass = s.pass ?? replay.lastPass(t), today = pass && Math.floor(pass.start / DAY) === day;
    for (const g of document.querySelectorAll("#strip .stop")) g.classList.toggle("now", !!s.pass && g.dataset.id === s.pass.receiver);

    $("#panel").classList.toggle("idle", !today);
    if (!today) {
      const load = replay.methods.molue.flows.load, loaded = load.filter((f) => f.end <= t && Math.floor(f.end / DAY) === day && f.finished).length;
      set($("#place"), "Loaded at Oshodi terminal");
      set($("#place-note"), loaded ? `${plural(loaded, "new file")} copied to the bus over Wi-Fi this morning` : "No new files this morning");
      if (this.shownPass !== null) {
        this.shownPass = null;
        for (const sec of Object.values(this.sections)) { $(".files", sec).replaceChildren(); set($(".tally", sec), ""); }
        $("#signal-area").setAttribute("d", ""); $("#signal-done").setAttribute("d", "");
      }
    } else {
      if (this.shownPass !== pass || t < this.shownAt) this._buildPass(pass);
      this.shownAt = t;
      const live = t <= pass.end, left = pass.end - t, at = clamp(Math.floor(t - pass.start), 0, pass.mbps.length - 1);
      set($("#place"), `${receiverName(pass.receiver)}${live ? "" : `, ${clock(pass.start)}`}`);
      set($("#place-note"), live ? `${pass.stopped ? "The bus stops here" : "The bus drives past"}. ${pass.mbps[at]} Mbps, ${Math.max(0, Math.round(left))} s of Wi-Fi left`
        : `In range for ${Math.round(pass.end - pass.start)} s, room for ${Math.round(pass.cum.at(-1))} MB`);
      $("#signal-done").style.clipPath = `inset(0 ${100 - 100 * clamp((t - pass.start) / (pass.end - pass.start), 0, 1)}% 0 0)`;
      for (const [m, items] of Object.entries(this.items)) {
        let whole = 0, cut = 0, shown = 0;
        for (const x of items) {
          const on = t >= x.f.start, over = t >= x.f.end;
          if (x.li.hidden === on) x.li.hidden = !on;
          if (!on) continue;
          shown++;
          x.bar.style.width = `${100 * Replay.progress(pass, x.f, t)}%`;
          if (over && x.f.finished) whole++;
          const lost = over && !x.f.finished && m === "naive", kept = over && !x.f.finished && m !== "naive";
          if (lost || kept) cut++;
          x.li.classList.toggle("lost", lost); x.li.classList.toggle("kept", kept);
          set(x.note, lost ? "Cut off, thrown away" : kept ? "Cut off, kept for next time" : x.f.resumed && x.f.version === 1 ? "Continued from before" : "");
        }
        // Keep the newest files in view: older ones step aside.
        const list = $(".files", this.sections[m]);
        for (const x of items) {
          if (list.scrollHeight <= list.clientHeight + 1) break;
          x.li.classList.add("old");
        }
        set($(".tally", this.sections[m]), live ? (shown ? `${plural(whole, "file")} complete` : "Connecting…")
          : `${plural(whole, "file")} complete${cut ? `, ${cut} cut off` : ""}${items.length ? "" : ". Nothing to send"}`);
      }
    }
    for (const [m, row] of Object.entries(this.rows)) {
      const q = replay.methods[m], ok = countUpTo(q.arrived, t), bad = countUpTo(q.missed, t), all = Math.max(1, countUpTo(q.sent, t));
      $("i", row).style.width = `${100 * ok / all}%`; $("u", row).style.width = `${100 * bad / all}%`;
      set($("#owed"), String(countUpTo(q.sent, t)));
      set($("b", row), `${ok}${bad ? `, ${bad} late` : ""}`);
    }
  }
}
