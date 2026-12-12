"""Try the simulator yourself, in plain language.

    python try_it.py                        default three weeks
    python try_it.py --speed 90             the bus passes receivers at 90 km/h
    python try_it.py --content 3            three times as many files
    python try_it.py --breakdown 0.25       the bus breaks down one day in four
    python try_it.py --first-design         the design before it was improved
    python try_it.py --seed 7               a different random three weeks
    python try_it.py --diary receiver-1     follow one receiver and its schools for a day
"""
from __future__ import annotations

import argparse

from molue.config import DAY, FIRST_DESIGN, Config
from molue.engine import simulate
from molue.metrics import score
from molue.world import build_world

METHODS = {
    "Oldest first, no resume": dict(policy="fifo", resume=False, delta=False),
    "Oldest first": dict(policy="fifo"),
    "Earliest deadline": dict(policy="edf"),
    "Strict priority": dict(policy="priority"),
    "Our method": {},
}


def clock(t: float) -> str:
    s = int(t % DAY)
    return f"{s // 3600:02d}:{s // 60 % 60:02d}:{s % 60:02d}"


def show(f):
    state = "complete" if f.finished else "cut off, continues later"
    if f.resumed:
        state += " (part was already there)"
    print(f"   {clock(f.start)}  {f.item:<15} v{f.version}  {f.bytes / 1e6:6.1f} MB  "
          f"{f.end - f.start:6.1f} s  {state}")


def diary(world, receiver: str, day: int):
    result = simulate(world)
    place = next(r for r in world.receivers if r.id == receiver)
    print(f"\n{receiver}, {place.chainage_m / 1000:.0f} km from Oshodi, day {day}, using our method")
    if day - 1 in world.lost_days:
        print("\nThe bus broke down and did not run today.")
    if day - 1 in world.spare_days:
        print("\nThe bus broke down. The spare bus left two hours late.")
    for c in world.contacts:
        if c.kind == "pass" and c.dst == receiver and int(c.link.start // DAY) == day - 1:
            kind = "stops here" if c.stopped else "drives past"
            print(f"\n{clock(c.link.start)}  The bus {kind}: {c.link.end - c.link.start:.0f} s of Wi-Fi, "
                  f"room for {c.link.capacity / 1e6:.0f} MB")
            for f in result.flows:
                if f.dst == receiver and c.link.start <= f.start <= c.link.end:
                    show(f)
    for s in world.schools:
        if s.receiver == receiver:
            print(f"\n{s.id}, fed by {s.parent} over {s.distance_km:.1f} km")
            got = [f for f in result.flows if f.dst == s.id and int(f.start // DAY) == day - 1]
            for f in got:
                show(f)
            if not got:
                print("   nothing arrived today")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--speed", type=float, default=61, help="km/h past receivers")
    ap.add_argument("--content", type=float, default=1, help="amount of content, 1 = normal")
    ap.add_argument("--breakdown", type=float, default=0.03, help="chance of a breakdown each day, 0 to 1")
    ap.add_argument("--first-design", action="store_true")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--diary", metavar="RECEIVER", help="for example receiver-1")
    ap.add_argument("--day", type=int, default=3, help="day shown by --diary, 1 to 21")
    a = ap.parse_args()
    if not 18 <= a.speed <= 108 or a.content <= 0 or not 0 <= a.breakdown < 1:
        ap.error("--speed must be 18 to 108, --content above 0, --breakdown from 0 to below 1")
    world = build_world(Config(seed=a.seed, pass_mps=a.speed / 3.6, load=a.content,
                               breakdown_prob=a.breakdown, **(FIRST_DESIGN if a.first_design else {})))
    if a.diary:
        names = [r.id for r in world.receivers]
        if a.diary not in names:
            ap.error(f"unknown receiver. Choose from: {', '.join(names)}")
        if not 1 <= a.day <= world.cfg.days:
            ap.error(f"--day must be 1 to {world.cfg.days}")
        diary(world, a.diary, a.day)
    else:
        print(f"\nOne bus, {len(world.receivers)} receivers, {len(world.schools)} schools, "
              f"{world.cfg.days} days ({len(world.lost_days)} lost, {len(world.spare_days)} on the spare bus), "
              f"{len(world.items)} files\n")
        print(f"{'Delivered on time':<26}{'Exams':>8}{'Notices':>9}{'Lessons':>9}{'Videos':>8}{'Wasted data':>13}")
        for name, settings in METHODS.items():
            m = score(simulate(world, **settings), world.horizon)
            print(f"{name:<26}{m['on_time_exam']:>8.0%}{m['on_time_notice']:>9.0%}{m['on_time_core']:>9.0%}"
                  f"{m['on_time_enrichment']:>8.0%}{m['wasted']:>13.0%}")
        print("\nOne random run. See results/summary.md for averages over 30.")
