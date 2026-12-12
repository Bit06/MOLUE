"""Run every experiment and save raw scores to results/scores.json.

    python experiments.py            # 30 seeds
    python experiments.py --seeds 3  # quick check
    python experiments.py --only trouble   # just the things that go wrong

Seeds 0-29 are for evaluation only. The scheduler was tuned, and the improved design chosen,
on seeds 1000-1009.
"""
from __future__ import annotations

import argparse
import json
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from pathlib import Path

from molue.config import CLASSES, FIRST_DESIGN, Config, RadioConfig
from molue.engine import simulate
from molue.metrics import score
from molue.world import build_world

NAIVE = dict(policy="fifo", resume=False, delta=False)
VARIANTS = {
    "naive": NAIVE,
    "naive + resume": {**NAIVE, "resume": True},
    "naive + delta": {**NAIVE, "delta": True},
    "naive + scheduler": {**NAIVE, "policy": "molue"},
    "molue": {},
    "molue + receipts": dict(receipts=True),
    "molue - resume": dict(resume=False),
    "molue - delta": dict(delta=False),
    "fifo": dict(policy="fifo"),
    "edf": dict(policy="edf"),
    "smallest": dict(policy="smallest"),
    "priority": dict(policy="priority"),
    "density": dict(policy="density"),
}
MAIN = ("naive", "fifo", "edf", "smallest", "priority", "density", "molue")
FEW = ("naive", "smallest", "priority", "molue")


def classes(**scale):
    """CLASSES with some fields multiplied, for example classes(median_mb=2)."""
    return tuple(replace(c, **{k: getattr(c, k) * x for k, x in scale.items()}) for c in CLASSES)


def weights(*values):
    return tuple(replace(c, weight=w) for c, w in zip(CLASSES, values))


def changes(lo, hi):
    """How much of a file an update rewrites. Videos are always re-encoded whole."""
    return tuple(c if c.name == "enrichment" else replace(c, change=(lo, hi)) for c in CLASSES)


# How each improvement does on its own, starting from the first design.
_first = FIRST_DESIGN["classes"]
STEPS = {
    "first design": {},
    "first + better placement": dict(bus_stop_share=Config.bus_stop_share),
    "first + smaller videos": dict(classes=(*_first[:3], CLASSES[3])),
    "first + exams released earlier": dict(classes=(CLASSES[0], *_first[1:])),
    "first + spare bus": dict(spare_cover=Config.spare_cover),
}
# Every estimate that could change the conclusions, at a low and a high value.
ASSUMPTIONS = {
    "File sizes, half / double": (dict(classes=classes(median_mb=0.5)), dict(classes=classes(median_mb=2))),
    "Files published, half / double": (dict(load=0.5), dict(load=2.0)),
    "Deadlines, -25% / +50%": (dict(classes=classes(deadline_h=0.75)), dict(classes=classes(deadline_h=1.5))),
    "Update size, 2-15% / 30-80%": (dict(classes=changes(0.02, 0.15)), dict(classes=changes(0.3, 0.8))),
    "Class weights, all equal / 30:5:1": (dict(classes=weights(1, 1, 1, 1)), dict(classes=weights(30, 30, 5, 1))),
    "Receivers at bus stops, none / all": (dict(bus_stop_share=0.0), dict(bus_stop_share=1.0)),
    "Stop length, 45 s / 180 s": (dict(dwell_mean_s=45.0), dict(dwell_mean_s=180.0)),
    "Stops skipped, 40% / 5%": (dict(skip_stop_prob=0.4), dict(skip_stop_prob=0.05)),
    "Passing speed, 90 / 43 km/h": (dict(pass_mps=25.0), dict(pass_mps=12.0)),
    "Radio range, poor / good": (dict(radio=RadioConfig(path_loss_exp=3.3)), dict(radio=RadioConfig(path_loss_exp=2.6))),
    "Wi-Fi efficiency, 35% / 70%": (dict(radio=RadioConfig(mac_efficiency=0.35)), dict(radio=RadioConfig(mac_efficiency=0.7))),
    "School links, 2-6 / 15-50 Mbps": (dict(relay_mbps=(2.0, 6.0)), dict(relay_mbps=(15.0, 50.0))),
    "School power, 3 h / 24 h": (dict(power_h=(10.0, 13.0)), dict(power_h=(0.0, 24.0))),
    "School link outages, 20% / none": (dict(relay_outage_prob=0.2), dict(relay_outage_prob=0.0)),
    "Breakdowns, 25% / none": (dict(breakdown_prob=0.25), dict(breakdown_prob=0.0)),
    "Spare bus, never / always": (dict(spare_cover=0.0), dict(spare_cover=1.0)),
    "Bus returns next day / same day": (dict(same_day_return=False), {}),
}
# Things going wrong, each at a bad and a very bad level. These rates are my own guesses,
# chosen to be harsh; they are stress tests, not forecasts.
TROUBLE = {
    "Bus dies halfway": ("1 day in 20", dict(halfway_prob=0.05), "1 day in 5", dict(halfway_prob=0.2)),
    "Long traffic hold-ups, 1 to 5 hours": ("1 trip in 10", dict(jam_prob=0.1), "4 trips in 10", dict(jam_prob=0.4)),
    "Receiver without power all day": ("1 day in 20", dict(receiver_down_prob=0.05),
                                       "1 day in 5", dict(receiver_down_prob=0.2)),
    "Receivers stolen, empty replacement after a week": ("1 of 8", dict(receivers_stolen=1),
                                                         "3 of 8", dict(receivers_stolen=3)),
    "Pieces arriving damaged": ("1 in 1,000", dict(damaged_chunk_prob=0.001),
                                "1 in 100", dict(damaged_chunk_prob=0.01)),
}


def together(k):
    return {key: v for level in TROUBLE.values() for key, v in level[k].items()}


TROUBLE["All five at once"] = ("bad", together(1), "very bad", together(3))
CONDITIONS = {"default": ({}, tuple(VARIANTS))}
CONDITIONS |= {name: ({**FIRST_DESIGN, **c}, MAIN) for name, c in STEPS.items()}
CONDITIONS |= {f"first, breakdown={p}": ({**FIRST_DESIGN, "breakdown_prob": p}, ("molue",)) for p in (0.0, 0.1, 0.25)}
CONDITIONS |= {"breakdown=0.1": (dict(breakdown_prob=0.1), FEW), "load=3": (dict(load=3.0), FEW)}
CONDITIONS |= {f"{name} | {end}": (c, FEW) for name, pair in ASSUMPTIONS.items()
               for end, c in zip(("low", "high"), pair) if c}
CONDITIONS |= {f"trouble: {name}, {how}": (c, FEW) for name, (a, x, b, y) in TROUBLE.items()
               for how, c in ((a, x), (b, y))}
CONDITIONS |= {f"trouble, first design: All five at once, {how}": ({**FIRST_DESIGN, **together(k)}, FEW)
               for k, how in ((1, "bad"), (3, "very bad"))}
CONDITIONS |= {"trouble: Every file signed": (dict(signature_bytes=64), FEW)}
# Receipts: the same troubles, with schools reporting back and loading using the reports.
WITH_RECEIPTS = (*FEW, "molue + receipts")
CONDITIONS |= {f"receipts: {name}, {b}": (y, WITH_RECEIPTS) for name, (a, x, b, y) in TROUBLE.items()}
# How much one bus can carry: the daily amount published, from half to six times today's.
VOLUME = (0.5, 1, 2, 3, 4, 6)
CONDITIONS |= {f"volume: x{k}": (dict(load=float(k)), FEW) for k in VOLUME}
# Slower Wi-Fi than assumed, on top of the radio model: half and a quarter of the usable speed.
CONDITIONS |= {f"wifi: x{f}": (dict(radio=RadioConfig(mac_efficiency=RadioConfig.mac_efficiency * f)), FEW)
               for f in (0.25, 0.5)}


def job(task):
    condition, seed = task
    settings, names = CONDITIONS[condition]
    world = build_world(Config(seed=seed, **settings))
    return [{"condition": condition, "seed": seed, "variant": n,
             **score(simulate(world, **VARIANTS[n]), world.horizon)} for n in names]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=30)
    ap.add_argument("--workers", type=int, default=7)
    ap.add_argument("--only", default="", help="run only conditions starting with this, and keep the other saved scores")
    args = ap.parse_args()
    chosen = [c for c in CONDITIONS if c.startswith(args.only)]
    tasks = [(c, s) for s in range(args.seeds) for c in chosen]
    rows, began = [], time.time()
    with ProcessPoolExecutor(args.workers) as pool:
        for i, part in enumerate(pool.map(job, tasks), 1):
            rows += part
            if i % 20 == 0:
                print(f"{i}/{len(tasks)} worlds, {time.time() - began:.0f} s", flush=True)
    out = Path(__file__).parent / "results" / "scores.json"
    out.parent.mkdir(exist_ok=True)
    if args.only:
        rows = [r for r in json.loads(out.read_text()) if r["condition"] not in chosen] + rows
    out.write_text(json.dumps(rows))
    print(f"saved {len(rows)} runs to {out}")
