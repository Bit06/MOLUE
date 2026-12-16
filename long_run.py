"""Run the network version for many simulated days and check it still agrees with the simulator.

    python long_run.py                 # 10 days, about 50 minutes; writes results/long_run.json

The devices run as one program on this computer (molue.net.local), at the normal speed, with the
intruder attacking and a few pieces damaged on purpose. Exam codes are sent two hours before each
exam, as in a real rollout. At the end it compares every delivery with the simulator's, day by
day, so any slow drift over a long run would show.
"""
import argparse
import asyncio
import json
import statistics
import time
from pathlib import Path

from molue.net.local import run

DAY = 86400
ROOT = Path(__file__).resolve().parent


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=10)
    ap.add_argument("--damage", type=float, default=0.002)
    a = ap.parse_args()
    t0 = time.time()
    plan, nodes, _ = asyncio.run(run(days=a.days, port=0, until_end=True, damage=a.damage, base=24000))
    minutes = (time.time() - t0) / 60
    expected = {(s, i, v): t for s, i, v, t in plan["expected"] if t is not None and t <= plan["end"]}
    got = {(n.name, i, v): t for n in nodes.values() if n.role == "school"
           for i, vs in n.arrived.items() for v, t in vs.items()}
    made = set(expected) & set(got)
    gaps = sorted(abs(got[k] - expected[k]) / 60 for k in made)
    days = []
    for d in range(int(plan["end"] // DAY) + 1):
        due = [k for k, t in expected.items() if d * DAY <= t < (d + 1) * DAY]
        if due:
            late = [abs(got[k] - expected[k]) / 60 for k in due if k in got]
            days.append({"day": d + 1, "expected": len(due), "made": len(late),
                         "median_gap_min": round(statistics.median(late), 2) if late else None})
    depot = nodes["depot"]
    news = sorted((r[4] - r[3]) / 3600 for r in depot.receipts.values())
    count = lambda k: sum(n.count[k] for n in nodes.values())
    exams = {k for k in expected if k[1].startswith("exam")}
    result = {
        "simulated_days": a.days, "real_minutes": round(minutes, 1),
        "expected": len(expected), "made": len(made), "extra": len(set(got) - set(expected)),
        "median_gap_min": round(statistics.median(gaps), 2), "max_gap_min": round(max(gaps), 2),
        "receipts_at_oshodi": sum(1 for k in got if k in depot.receipts), "median_news_hours": round(statistics.median(news), 2),
        "exams_delivered": len(exams & set(got)), "exams_opened": count("exams opened"),
        "exams_not_opened": count("exams not opened"), "codes_sent": count("codes sent"),
        "intruder_turned_away": nodes["intruder"].count["turned away"], "intruder_accepted": nodes["intruder"].count["accepted"],
        "flood_sent": nodes["intruder"].count["flood sent"], "flood_served": nodes["intruder"].count["flood served"],
        "damaged_caught": count("damaged"), "errors": count("errors"), "by_day": days,
    }
    out = ROOT / "results" / "long_run.json"
    out.write_text(json.dumps(result, indent=1), encoding="utf-8")
    for k, v in result.items():
        if k != "by_day":
            print(f"{k}: {v}")
    for d in days:
        print(d)


if __name__ == "__main__":
    main()
