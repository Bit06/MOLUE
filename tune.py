"""Choose the scheduler's three settings, using seeds 1000-1009 only.

The experiments use seeds 0-29, so nothing reported was seen while tuning.
"""
from concurrent.futures import ProcessPoolExecutor
from itertools import product

import numpy as np

from molue.config import FIRST_DESIGN, Config
from molue.engine import simulate
from molue.metrics import score
from molue.policies import Molue
from molue.world import build_world

WORLDS = {"default": {}, "first design": FIRST_DESIGN, "double content": dict(load=2),
          "never stops": dict(bus_stop_share=0.0), "breakdowns": dict(breakdown_prob=0.25, spare_cover=0.0)}
GRID = list(product((2, 4, 6, 10, 16), (0.02, 0.1), (0.5, 1.0)))
RIVALS = ("priority", "density")


def job(task):
    name, seed = task
    w = build_world(Config(seed=seed, **WORLDS[name]))
    keys = ("value", "on_time_core", "on_time_enrichment", "worst_school")
    out = {g: simulate(w, Molue(*g)) for g in GRID} | {r: simulate(w, policy=r) for r in RIVALS}
    return name, {k: [score(r, w.horizon)[m] for m in keys] for k, r in out.items()}


if __name__ == "__main__":
    got = {}
    with ProcessPoolExecutor(7) as pool:
        for name, res in pool.map(job, [(n, s) for n in WORLDS for s in range(1000, 1010)]):
            for k, v in res.items():
                got.setdefault((k, name), []).append(v)
    print(f"{'patience, late, partial':<26}{'mean':>7}  " + "  ".join(f"{n:>14}" for n in WORLDS)
          + "   core  video  worst school")
    rows = []
    for k in [*GRID, *RIVALS]:
        per = [np.mean(got[k, n], axis=0) for n in WORLDS]
        rows.append((np.mean([p[0] for p in per]), k, per))
    for mean, k, per in sorted(rows, key=lambda r: -r[0]):
        rest = np.mean(per, axis=0)[1:]
        print(f"{str(k):<26}{mean:7.4f}  " + "  ".join(f"{p[0]:14.4f}" for p in per)
              + "  " + "  ".join(f"{x:.3f}" for x in rest))
