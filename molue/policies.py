"""Schedulers: which file should go next over this link?

A scheduler only sees what a real bus computer would know: its own files, the
receiver's manifest, the clock, and how past visits went. It never sees how
long the current window will actually last.
"""
from __future__ import annotations

import math
from bisect import bisect_left
from dataclasses import dataclass, field

from .config import HOUR

CLASS_RANK = {"exam": 0, "notice": 0, "core": 1, "enrichment": 2}


@dataclass
class Candidate:
    item_id: str
    cls: str
    weight: float
    published: float
    deadline: float
    remaining: int          # bytes still missing, after delta and resume
    demand: int             # schools this copy can still serve


@dataclass
class LinkView:
    now: float
    used: float             # bytes already sent in this contact
    resume: bool
    history: list[float] = field(default_factory=list)  # bytes carried on past visits here
    gap: float = 6 * HOUR   # typical time between visits here

    def __post_init__(self):
        self.mean_visit = sum(self.history) / len(self.history) if self.history else 100e6
        self._past = sorted(self.history)
        self._alive = len(self._past) - bisect_left(self._past, self.used)

    def chance_to_finish(self, remaining: float) -> float:
        """Share of past visits, at least this long so far, that had room for this file."""
        need = self.used + remaining
        if self._alive < 3:
            return min(1.0, self.mean_visit / need)
        return (len(self._past) - bisect_left(self._past, need)) / self._alive


def fifo(c: Candidate, v: LinkView):
    return (c.published, c.item_id)


def priority(c: Candidate, v: LinkView):
    """Strict class order, smallest first. This is the scheduler from the first prototype."""
    return (CLASS_RANK[c.cls], c.remaining, c.item_id)


def edf(c: Candidate, v: LinkView):
    """Earliest deadline first, with files that are already late moved to the back."""
    return (c.deadline < v.now, c.deadline, c.item_id)


def smallest(c: Candidate, v: LinkView):
    return (c.remaining, c.item_id)


def density(c: Candidate, v: LinkView):
    """Value per byte, ignoring deadlines and windows. The strongest simple rule."""
    return (-c.weight * c.demand / c.remaining, c.item_id)


@dataclass(frozen=True)
class Molue:
    """Value per byte, adjusted for how many visits are left before the deadline.

    Adapts the Apparent Tardiness Cost rule from machine scheduling
    (Vepsalainen and Morton, 1987). Time is counted in bus visits rather than
    seconds, because between visits nothing can be sent.
    """
    patience: float = 6.0      # visits of slack at which urgency has dropped to 1/e
    late_value: float = 0.02   # what a file is still worth after its deadline
    partial_credit: float = 0.5  # worth of an unfinished transfer that can be resumed

    def __call__(self, c: Candidate, v: LinkView):
        visits_needed = c.remaining / v.mean_visit
        visits_left = max(0.0, c.deadline - v.now) / v.gap
        p = v.chance_to_finish(c.remaining)
        credit = self.partial_credit if v.resume else 0.0
        if c.deadline < v.now or (p == 0 and visits_needed > 1 + visits_left):
            urgency = self.late_value
        else:
            slack = max(0.0, visits_left - visits_needed)
            urgency = max(self.late_value, math.exp(-slack / self.patience))
        value = c.weight * c.demand * urgency * (p + (1 - p) * credit)
        return (-value / c.remaining, c.item_id)


POLICIES = {"fifo": fifo, "priority": priority, "edf": edf,
            "smallest": smallest, "density": density,
            "molue": Molue()}
