"""Save one simulated three weeks for the 3D map: web/data/replay_*.json.

    python export_replay.py

The map only plays these files back. It computes no results of its own.

Which run to show: the seed whose scores sit closest to the 30-run averages, for both
methods and both designs. It is picked by that rule, not by how good it looks.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

import numpy as np

from experiments import TROUBLE, VARIANTS
from molue.config import DAY, FIRST_DESIGN, Config
from molue.engine import simulate
from molue.metrics import score
from molue.world import build_world

HERE = Path(__file__).parent
DESIGNS = {"first": ("first design", FIRST_DESIGN), "improved": ("default", {})}
RULE = ("naive", "molue")                       # the run is picked on these two
METHODS = ("naive", "priority", "molue")
TABLE = {"naive": "Whole files, oldest first", "smallest": "Smallest file first", "priority": "Important files first",
         "molue": "MOLUE"}
METRICS = ("value", "on_time_exam", "on_time_notice", "on_time_core", "on_time_enrichment", "worst_school")
NEAR_S = 90.0        # within this long of a pass, the bus moves exactly as the radio model assumes


def typical_seed() -> int:
    table = defaultdict(list)
    for r in json.loads((HERE / "results" / "scores.json").read_text()):
        if r["condition"] in [c for c, _ in DESIGNS.values()] and r["variant"] in RULE:
            table[r["seed"]] += [r[m] for m in METRICS]
    seeds = sorted(table)
    x = np.array([table[s] for s in seeds])
    z = (x - x.mean(0)) / np.maximum(x.std(0), 1e-9)
    return seeds[int(np.argmin((z ** 2).sum(1)))]


def keyframes(world, length):
    """(time, metres along the road), with real braking and acceleration at stops."""
    passes = {(p.receiver, p.arrive): p for p in world.passes}
    where = {r.chainage_m: r.id for r in world.receivers}
    out, skip = [], None
    for i, (t, m) in enumerate(world.track):
        if (t, m) == skip:
            continue
        p = passes.get((where.get(m), t))
        if p is None:
            out.append((t, m))
            continue
        sign = 1 if m > out[-1][1] else -1
        ramp = p.speed / world.cfg.accel if p.dwell else 0.0

        def gone(gap):                      # metres from the pole, `gap` seconds away
            return 0.5 * world.cfg.accel * gap ** 2 if gap < ramp else p.speed * (gap - ramp / 2)
        gaps = [NEAR_S, *[g for g in np.linspace(ramp, 0, int(ramp) + 1) if 0 < g < NEAR_S]]
        before = [(t - g, m - sign * gone(g)) for g in gaps]
        after = [(t + p.dwell + g, m + sign * gone(g)) for g in reversed(gaps)]
        middle = [(t, m), (t + p.dwell, m)] if p.dwell else [(t, m)]
        out += before + middle + after
        if p.dwell:
            skip = world.track[i + 1]
    out = [(t, min(max(m, 0.0), length)) for t, m in out]
    assert all(b[0] >= a[0] for a, b in zip(out, out[1:]))
    return out


def export(name, settings, seed, table):
    world = build_world(Config(seed=seed, **settings))
    length = world.track[0][1] if world.track[0][1] else max(m for _, m in world.track)
    data = {
        "design": name, "seed": seed, "days": world.cfg.days, "table": table,
        "lost": world.lost_days, "spare": world.spare_days, "chunk": world.cfg.chunk_bytes,
        "receivers": [[r.id, round(r.chainage_m, 1), round(r.offset_m, 1), r.at_stop] for r in world.receivers],
        "schools": [[s.id, s.parent, s.receiver, round(s.bearing_deg, 1), round(s.distance_km, 3)]
                    for s in world.schools],
        "track": [[round(t, 2), round(m, 1)] for t, m in keyframes(world, length)],
        # Each window: receiver, start, end, stopped, then Mbps second by second.
        "passes": [[c.dst, c.link.start, c.link.end, c.stopped, [round(x / 1e6) for x in c.link.rate]]
                   for c in world.contacts if c.kind == "pass"],
        "items": {i.id: i.cls for i in world.items.values()},
        "methods": {}}
    for m in METHODS:
        r = simulate(world, **VARIANTS[m])
        flows = {"load": [], "pass": [], "relay": []}
        for f in r.flows:
            flows[f.kind].append([f.src, f.dst, f.item, f.version, round(f.start, 2), round(f.end, 2),
                                  f.bytes, int(f.finished), int(f.resumed)])
        data["methods"][m] = {
            "score": {k: round(v, 4) for k, v in score(r, world.horizon).items()},
            "flows": flows,
            # One row per file a school needs: school, class, published, deadline, arrival or null, file, version.
            "due": [[d.school, d.cls, round(d.published), round(d.deadline), None if d.at is None else round(d.at),
                     d.item, d.version]
                    for d in r.deliveries if d.deadline <= world.horizon]}
    out = HERE / "web" / "data" / f"replay_{name}.json"
    out.write_text(json.dumps(data, separators=(",", ":")))
    print(out.name, f"{out.stat().st_size / 1e6:.1f} MB", {m: d["score"]["value"] for m, d in data["methods"].items()},
          {m: {k: len(v) for k, v in d["flows"].items()} for m, d in data["methods"].items()})


def export_trouble(rows):
    """30-run averages for the report's table of things going wrong."""
    def line(name, level, condition):
        part = {m: [r for r in rows if r["condition"] == condition and r["variant"] == m] for m in METHODS}
        return {"name": name, "level": level, "methods": {
            m: {k: round(float(np.mean([r[k] for r in part[m]])), 6) for k in METRICS} for m in METHODS}}

    plain = {"bad": "the milder rates", "very bad": "the harsher rates"}
    out = [line("Nothing extra", "", "default")]
    for name, (a, _, b, _) in TROUBLE.items():
        out += [line(name, plain.get(how, how), f"trouble: {name}, {how}") for how in (a, b)]
    out += [line("First design, all five at once", plain[how], f"trouble, first design: All five at once, {how}")
            for how in plain]
    (HERE / "web" / "data" / "trouble.json").write_text(json.dumps(out, separators=(",", ":")))


if __name__ == "__main__":
    seed = typical_seed()
    print("seed", seed)
    rows = json.loads((HERE / "results" / "scores.json").read_text())
    export_trouble(rows)
    for name, (condition, settings) in DESIGNS.items():
        table = [{"key": m, "name": label, **{k: round(float(np.mean([r[k] for r in rows if r["condition"] == condition
                                                                        and r["variant"] == m])), 6) for k in METRICS}}
                 for m, label in TABLE.items()]
        export(name, settings, seed, table)
