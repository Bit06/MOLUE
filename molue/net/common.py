"""Pieces every device shares: the clock, the link speed curve, message framing and a tiny web server."""
from __future__ import annotations

import asyncio
import json
import struct
import time
from bisect import bisect_left, bisect_right
from collections import Counter

# --- time --------------------------------------------------------------------------
class Clock:
    """Simulated time, run fast between bus visits and slowly while the bus is in range.

    Every device builds the same clock from the plan, so they agree without talking.
    """

    def __init__(self, segments, start_real: float):
        self.sim = [a for a, _ in segments]
        self.speed = [s for _, s in segments]
        self.real = [start_real]
        for i in range(1, len(segments)):
            self.real.append(self.real[-1] + (self.sim[i] - self.sim[i - 1]) / self.speed[i - 1])

    def now(self, real: float | None = None) -> float:
        real = time.time() if real is None else real
        i = max(0, bisect_right(self.real, real) - 1)
        return self.sim[i] + (real - self.real[i]) * self.speed[i]

    def real_at(self, sim: float) -> float:
        i = max(0, bisect_right(self.sim, sim) - 1)
        return self.real[i] + (sim - self.sim[i]) / self.speed[i]

    def speed_at(self, sim: float) -> float:
        return self.speed[max(0, bisect_right(self.sim, sim) - 1)]

    async def sleep_until(self, sim: float):
        wait = self.real_at(sim) - time.time()
        if wait > 0:
            await asyncio.sleep(wait)


class Curve:
    """How many bytes a window can carry by each moment, in simulator bytes. From the simulator."""

    def __init__(self, contact):
        self.times, self.cum = contact["times"], contact["cum"]
        self.start, self.end, self.capacity = self.times[0], self.times[-1], self.cum[-1]

    def time_for(self, total: float) -> float | None:
        if total > self.capacity:
            return None
        i = bisect_left(self.cum, total)
        if i == 0:
            return self.start
        before, after = self.cum[i - 1], self.cum[i]
        f = (total - before) / (after - before) if after > before else 1.0
        return self.times[i - 1] + f * (self.times[i] - self.times[i - 1])


# --- messages ----------------------------------------------------------------------
HEAD = struct.Struct("!IB")
HELLO, MANIFEST, CHUNK, DONE, RESULT, REJECT, POLL, RECEIPTS, RELEASE, CHALLENGE = (ord(c) for c in "HMCDRXPTSN")
LIMIT = 4_000_000          # largest message after the greeting: a piece, a manifest or a list of receipts
PIECE = struct.Struct("!I")


def frame(kind: int, body: bytes) -> bytes:
    return HEAD.pack(len(body), kind) + body


def js(obj) -> bytes:
    return json.dumps(obj, separators=(",", ":")).encode()


async def receive(reader: asyncio.StreamReader, limit=LIMIT):
    n, kind = HEAD.unpack(await reader.readexactly(HEAD.size))
    if n > limit:
        raise ConnectionError("message too large")
    return kind, await reader.readexactly(n)


# --- who needs what ------------------------------------------------------------------
def wanted(item, school) -> bool:
    return item["level"] is None or item["level"] in school["levels"]


def demand(plan) -> dict[str, Counter]:
    """How many schools at or beyond each device need each file. Same rule as the simulator."""
    schools = {s["id"]: s for s in plan["schools"]}
    out = {n: Counter() for n in ["bus", *(r["id"] for r in plan["receivers"]), *schools]}
    for s in plan["schools"]:
        want = [it["id"] for it in plan["items"] if wanted(it, s)]
        node = s["id"]
        while node in schools:
            out[node].update(want)
            node = schools[node]["parent"]
        out[node].update(want)
        out["bus"].update(want)
    return out


# --- a very small web server and client, so no extra packages are needed -------------------
async def serve_http(host, port, handler):
    """`handler(path)` returns (status, content type, body bytes)."""

    async def one(reader, writer):
        try:
            line = (await reader.readline()).decode("latin-1").split()
            while (await reader.readline()) not in (b"\r\n", b"\n", b""):
                pass
            path = line[1] if len(line) > 1 else "/"
            status, kind, body = await handler(path)
            writer.write(f"HTTP/1.1 {status}\r\nContent-Type: {kind}\r\nContent-Length: {len(body)}\r\n"
                         f"Cache-Control: no-store\r\nConnection: close\r\n\r\n".encode() + body)
            await writer.drain()
        except Exception:                                   # a broken request must not stop the device
            pass
        finally:
            writer.close()

    return await asyncio.start_server(one, host, port)


async def get_json(host, port, path, timeout=2.0):
    reader, writer = await asyncio.wait_for(asyncio.open_connection(host, port), timeout)
    try:
        writer.write(f"GET {path} HTTP/1.0\r\nHost: {host}\r\n\r\n".encode())
        await writer.drain()
        raw = await asyncio.wait_for(reader.read(), timeout)
    finally:
        writer.close()
    return json.loads(raw.split(b"\r\n\r\n", 1)[1])
