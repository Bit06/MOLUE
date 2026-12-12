"""What Oshodi learns from delivery receipts, for exams and notices, over the 30 evaluation worlds.

    python receipts_news.py      # writes results/receipts_news.json
"""
from __future__ import annotations

import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

from experiments import TROUBLE
from molue.config import Config
from molue.engine import simulate
from molue.metrics import news
from molue.world import build_world

CASES = {"Nothing extra": {}, **{f"{name}, {b}": y for name, (a, x, b, y) in TROUBLE.items()}}


def job(task):
    case, seed = task
    world = build_world(Config(seed=seed, **CASES[case]))
    return case, news(world, simulate(world))


if __name__ == "__main__":
    rows: dict[str, list] = {c: [] for c in CASES}
    with ProcessPoolExecutor(4) as pool:
        for case, r in pool.map(job, [(c, s) for c in CASES for s in range(30)]):
            rows[case].append(r)
    out = {}
    for case, rs in rows.items():
        total = {k: sum(r[k] for r in rs) for k in ("urgent", "missed", "listed")}
        right = sum(r["list_right"] * r["listed"] for r in rs if r["listed"])
        out[case] = {
            "median_news_hours": float(np.nanmedian([r["median_news_hours"] for r in rs])),
            "known_by_deadline": float(np.mean([r["known_by_deadline"] for r in rs])),
            **total,
            "list_right": right / total["listed"] if total["listed"] else None,
            "misses_listed": right / total["missed"] if total["missed"] else None,
        }
        print(case, {k: round(v, 3) if isinstance(v, float) else v for k, v in out[case].items()})
    Path("results/receipts_news.json").write_text(json.dumps(out, indent=1))
