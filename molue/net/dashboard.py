"""The page people open: the network live, and each school's own view.

    python -m molue.net.dashboard --plan plan/      # then open http://localhost:8080

It only asks each device what it holds, over that device's status port, and shows the answers.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import os
import time
from pathlib import Path

from .common import get_json, js, serve_http
from .node import STATUS_PORT, wait_for_plan

WEB = Path(__file__).parent / "web"
TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript", ".css": "text/css",
         ".svg": "image/svg+xml", ".woff2": "font/woff2", ".txt": "text/plain; charset=utf-8"}


class Dashboard:
    def __init__(self, plan, addresses=None):
        self.plan = {k: v for k, v in plan.items() if k != "contacts"}
        # The page needs every window's times but not the second-by-second speeds.
        self.plan["windows"] = [[c["kind"], c["src"], c["dst"], c["start"], c["end"], c["cum"][-1]]
                                for c in plan["contacts"]]
        self.addresses = addresses or {}
        self.names = ["depot", "bus", *(r["id"] for r in plan["receivers"]), *(s["id"] for s in plan["schools"]),
                      "intruder"]
        self.plan_bytes = js(self.plan)

    def where(self, name):
        host, _, port = self.addresses.get(name, f"{name}:{STATUS_PORT}").partition(":")
        return host, int(port or STATUS_PORT)

    async def state(self):
        async def ask(name):
            try:
                return name, await get_json(*self.where(name), "/status")
            except (OSError, asyncio.TimeoutError, ValueError, IndexError):
                return name, None
        return {name: s for name, s in await asyncio.gather(*(ask(n) for n in self.names))}

    async def handle(self, path):
        path = path.split("?")[0]
        if path == "/api/plan":
            return "200 OK", "application/json", self.plan_bytes
        if path == "/api/state":
            return "200 OK", "application/json", js({"server_time": time.time(), "nodes": await self.state()})
        name = "index.html" if path in ("/", "") else path.lstrip("/")
        file = (WEB / name).resolve()
        if WEB.resolve() not in file.parents or not file.is_file():
            return "404 Not Found", "text/plain", b"not found"
        return "200 OK", TYPES.get(file.suffix, "application/octet-stream"), file.read_bytes()


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--plan", default=os.environ.get("MOLUE_PLAN", "plan"))
    ap.add_argument("--port", type=int, default=int(os.environ.get("MOLUE_PORT", "8080")))
    a = ap.parse_args()
    board = Dashboard(await wait_for_plan(Path(a.plan)))
    await serve_http("0.0.0.0", a.port, board.handle)
    print(f"dashboard on http://localhost:{a.port}", flush=True)
    await asyncio.Future()


if __name__ == "__main__":
    asyncio.run(main())
