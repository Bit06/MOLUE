"""Scores for one run."""
from __future__ import annotations

import numpy as np

from .engine import Result


def score(result: Result, horizon: float) -> dict[str, float]:
    """Only files whose deadline falls inside the run are counted, so files published
    too late to have had a fair chance do not drag the numbers down."""
    due = [d for d in result.deliveries if d.deadline <= horizon]
    out: dict[str, float] = {}

    def ratio(rows, weight=lambda d: 1.0):
        total = sum(weight(d) for d in rows)
        return sum(weight(d) for d in rows if d.on_time) / total if total else float("nan")

    out["value"] = ratio(due, lambda d: d.weight)    # headline: share of value on time
    out["on_time"] = ratio(due)
    for cls in ("exam", "notice", "core", "enrichment"):
        rows = [d for d in due if d.cls == cls]
        out[f"on_time_{cls}"] = ratio(rows)
        got = [d.at - d.published for d in rows if d.at is not None]
        out[f"median_hours_{cls}"] = float(np.median(got)) / 3600 if got else float("nan")
    by_school: dict[str, list] = {}
    for d in due:
        by_school.setdefault(d.school, []).append(d)
    # Fairness: how the worst-served school did, not just the average.
    out["worst_school"] = min(ratio(rows) for rows in by_school.values())
    out["gb_sent"] = result.bytes_sent / 1e9
    out["wasted"] = result.bytes_wasted / max(result.bytes_sent, 1)
    out["used"] = result.bytes_sent / max(result.capacity, 1)
    out["overhead"] = result.overhead / max(result.capacity, 1)
    return out


def news(world, result: Result, classes=("exam", "notice")) -> dict[str, float]:
    """What Oshodi knows from receipts, for the urgent files.

    A school reports a delivery up its own link at once. The report waits at the receiver for
    the next pass of the bus, then rides back to Oshodi. When the bus is back on the evening
    after a file's deadline, Oshodi lists the schools it has no receipt from: some truly lack
    the file, the rest received it but have not reported yet.
    """
    from bisect import bisect_left
    passes: dict[str, list[float]] = {}
    for c in world.contacts:
        if c.kind == "pass":
            passes.setdefault(c.dst, []).append(c.link.start)
    for times in passes.values():
        times.sort()
    home = [t1 for (_, m0), (t1, m1) in zip(world.track, world.track[1:]) if m1 == 0 and m0 > 0]

    def reported(d):
        if d.at is None:
            return None
        times = passes.get(d.receiver, [])
        i = bisect_left(times, d.at)
        if i == len(times):
            return None
        j = bisect_left(home, times[i])
        return home[j] if j < len(home) else None

    due = [d for d in result.deliveries if d.cls in classes and d.deadline <= world.horizon]
    known = [(d, reported(d)) for d in due]
    lag = [r - d.at for d, r in known if r is not None]
    missing = [d for d, _ in known if not d.on_time]
    def check(d):                                   # the bus's first return after the deadline
        j = bisect_left(home, d.deadline)
        return home[j] if j < len(home) else float("inf")

    listed = [d for d, r in known if r is None or r > check(d)]
    return {
        "urgent": len(due),
        "median_news_hours": float(np.median(lag)) / 3600 if lag else float("nan"),
        "known_by_deadline": sum(1 for d, r in known if d.on_time and r is not None and r <= d.deadline)
                             / max(1, sum(d.on_time for d in due)),
        "missed": len(missing),
        "listed": len(listed),
        # Of the schools on that list, the share that really missed the deadline.
        "list_right": sum(not d.on_time for d in listed) / len(listed) if listed else float("nan"),
        # Of the schools that missed the deadline, the share on the list. The rest received the
        # file late but before the check, and reported it.
        "misses_listed": sum(not d.on_time for d in listed) / len(missing) if missing else float("nan"),
    }
