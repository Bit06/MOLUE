"""Run every device in one Python process, without Docker. For testing, or a laptop without Docker.

    python -m molue.net.local                 # 3 days, then open http://localhost:8080
    python -m molue.net.local --fast --days 1 # a quick check

Each device still has its own port, its own folder and its own connections.
"""
from __future__ import annotations

import argparse
import asyncio
import shutil
import tempfile
from pathlib import Path

from .common import serve_http
from .dashboard import Dashboard
from .node import Node, own_key
from ..config import HOUR
from .plan import SPEED, make_plan, parse_withdraw, write

FAST = {"pass": 60, "load": 2000, "idle": 20000}


def addresses(plan, base=19000):
    names = ["depot", "bus", *(r["id"] for r in plan["receivers"]), *(s["id"] for s in plan["schools"]),
             "intruder"]
    files = {n: f"127.0.0.1:{base + i}" for i, n in enumerate(names)}
    status = {n: f"127.0.0.1:{base + 100 + i}" for i, n in enumerate(names)}
    return files, status


async def run(days=3, seed=2, fast=False, port=8080, folder=None, damage=0.0, intruder=True, policy="molue",
              until_end=False, start_in=3.0, base=19000, every=15.0, release_lead=None, withdraw=()):
    folder = Path(folder or tempfile.mkdtemp(prefix="molue-net-"))
    extra = {} if release_lead is None else {"release_lead": release_lead}
    plan, manifests, keys, oshodi = make_plan(seed, days, speed=FAST if fast else SPEED, start_in=start_in,
                                              withdraw=withdraw, **extra)
    write(folder, plan, manifests, keys, oshodi)
    files, status = addresses(plan, base)
    nodes = [Node(n, plan, folder if n == "depot" else folder / "data", files, policy=policy, damage=damage,
                  keys=own_key(folder, n))
             for n in files if n != "intruder" or intruder]
    servers = []
    for node in nodes:
        host, p = files[node.name].split(":")
        servers.append(await asyncio.start_server(node.incoming, host, int(p), limit=2 ** 20))
        host, p = status[node.name].split(":")
        servers.append(await serve_http(host, int(p), node.http))
    if port:
        servers.append(await serve_http("127.0.0.1", port, Dashboard(plan, status).handle))
    tasks = [asyncio.ensure_future(n.window(c)) for n in nodes for c in n.contacts]
    tasks += [asyncio.ensure_future(job) for n in nodes for job in n.background(every)]
    clock = nodes[0].clock
    try:
        if until_end:
            await clock.sleep_until(plan["end"])
            await asyncio.sleep(0.5)
        else:
            await asyncio.Future()
    finally:
        for t in tasks:
            t.cancel()
        for s in servers:
            s.close()
    return plan, {n.name: n for n in nodes}, folder


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--days", type=int, default=3)
    ap.add_argument("--seed", type=int, default=2)
    ap.add_argument("--fast", action="store_true")
    ap.add_argument("--port", type=int, default=8080)
    ap.add_argument("--damage", type=float, default=0.0)
    ap.add_argument("--release-hours", type=float, default=2.0,
                    help="hours before an exam's deadline that its release code is sent")
    ap.add_argument("--withdraw", default="", help="e.g. school-3b@2.5: withdraw its keys on day 2 at 12:00")
    a = ap.parse_args()
    print(f"dashboard on http://localhost:{a.port}  (Ctrl+C to stop)", flush=True)
    try:
        asyncio.run(run(a.days, a.seed, a.fast, a.port, damage=a.damage, release_lead=a.release_hours * HOUR,
                        withdraw=parse_withdraw(a.withdraw)))
    except KeyboardInterrupt:
        pass
