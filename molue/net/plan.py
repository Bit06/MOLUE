"""Plan one small world for the network version, using the simulator.

    python -m molue.net.plan --out plan/ --days 3 --seed 2

The simulator decides when the bus meets each receiver, how fast the Wi-Fi is second by
second, which files are published and when. The network version then moves real bytes along
exactly those windows, so its results can be compared with the simulator's.

Two files are written:
- plan.json, which every device reads: the windows, the file list and the public key.
- manifests.json, read only by the depot: every file's signed manifest. Signing happens here,
  before the network starts, as a ministry would sign files before handing them to the depot.
  It also holds each exam's secret key, which only the depot needs, to seal the pieces.
- oshodi.json, read only by the depot: each school's own signed release code for each exam, sent
  on exam morning, and the signed lists of withdrawn school keys, with when each takes effect.
- device_keys.json: each device's private keys. Every device signs its greeting with its own key;
  schools also sign receipts with it, and have a second key for opening exams.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import time
from pathlib import Path

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from ..config import DAY, HOUR, Config
from ..engine import simulate
from ..world import build_world
from . import seal

SCALE = 50              # every file and link is 50 times smaller than in the simulator
SPEED = {"pass": 10, "load": 120, "idle": 600}   # simulated seconds per real second


def chunk_bytes(seed: int, chunk: int, size: int) -> bytes:
    """The content of one piece. Any device can check it against the signed hash."""
    return hashlib.shake_256(f"molue:{seed}:{chunk}".encode()).digest(size)


def canonical(body: dict) -> bytes:
    return json.dumps(body, sort_keys=True, separators=(",", ":")).encode()


def clock_segments(world, speed, skip=DAY):
    """(simulated start, speed) pieces: slow while the bus meets someone, fast in between.

    The first simulated day is skipped: nothing is published before its bus leaves, so the
    demo opens on the second morning, with files waiting at Oshodi.
    """
    busy = sorted((c.link.start - 60, c.link.end + 60, speed[c.kind])
                  for c in world.contacts if c.kind in ("load", "pass") and c.link.start >= skip)
    first = busy[0][0] - 240
    out, at = [], first
    for a, b, s in busy:
        if a > at:
            out.append([at, speed["idle"]])
        a = max(a, at)
        if b > a:
            out.append([a, s])
            at = b
    out.append([at, speed["idle"]])
    merged = [out[0]]
    for seg in out[1:]:
        if seg[1] != merged[-1][1]:
            merged.append(seg)
    return [[round(a, 3), s] for a, s in merged]


def make_plan(seed=2, days=3, receivers=3, scale=SCALE, speed=SPEED, start_in=25.0,
              release_lead=2 * HOUR, withdraw=()):
    """`release_lead`: how long before an exam's deadline its release code is sent.
    `withdraw`: (school, simulated time) pairs: when Oshodi withdraws that school's keys."""
    days += 1                                      # the skipped first day
    cfg = Config(seed=seed, days=days, receivers=receivers, schools_per_receiver=(2, 2), breakdown_prob=0.0)
    world = build_world(cfg)
    expected = simulate(world)
    size = cfg.chunk_bytes // scale
    key = Ed25519PrivateKey.generate()
    public = key.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()

    # Each school has its own key and signs its receipts, so no device on the way, and no one
    # holding a stolen receiver, can invent a delivery. In reality the key would be made in the
    # school and never leave it; here it is made centrally and kept in device_keys.json.
    school_keys = {s.id: Ed25519PrivateKey.generate() for s in world.schools}
    open_keys = {s.id: X25519PrivateKey.generate() for s in world.schools}     # for opening exams
    # Every other device has a key too, to sign its greeting, so only registered devices are let in.
    device_keys = {"depot": Ed25519PrivateKey.generate(), "bus": Ed25519PrivateKey.generate(),
                   **{r.id: Ed25519PrivateKey.generate() for r in world.receivers}, **school_keys}

    def raw(k):
        return k.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw).hex()

    hashes: dict[int, str] = {}

    def digest(cid, file_key=None):
        if cid not in hashes:
            data = chunk_bytes(seed, cid, size)
            hashes[cid] = hashlib.sha256(seal.seal_piece(file_key, data) if file_key else data).hexdigest()
        return hashes[cid]

    def signed(body):
        return {**body, "signature": key.sign(canonical(body)).hex()}

    items, manifests, releases = [], {}, {}
    for it in world.items.values():
        versions = []
        # Exams are sealed with one exam key. Each school's copy of it is locked with that school's
        # key and that school's own release code, sent to it alone on exam morning.
        file_key = codes = None
        if it.cls == "exam":
            file_key = seal.new_file_key()
            release_at = max(v.deadline for v in it.versions) - release_lead
            codes = {s.id: seal.new_code() for s in world.schools if it.wanted_by(s)}
            releases[it.id] = {s: signed({"item": it.id, "school": s, "code": seal.format_code(c), "at": release_at})
                               for s, c in codes.items()}
        for v in it.versions:
            order = sorted(v.chunks)
            body = {"item": it.id, "cls": it.cls, "weight": it.weight, "level": it.level, "version": v.number,
                    "published": v.published, "deadline": v.deadline, "chunk_bytes": size,
                    "chunks": [digest(c, file_key) for c in order]}
            if file_key:
                body["sealed"] = True
                body["release_at"] = release_at
                body["keys"] = {s: seal.lock(file_key, seal.public_hex(open_keys[s]), c) for s, c in codes.items()}
            manifests[f"{it.id}/{v.number}"] = {**body, "ids": order,
                                                "signature": key.sign(canonical(body)).hex(),
                                                **({"file_key": file_key.hex()} if file_key else {})}
            versions.append({"version": v.number, "published": v.published, "deadline": v.deadline,
                             "pieces": len(order)})
        items.append({"id": it.id, "cls": it.cls, "weight": it.weight, "level": it.level, "versions": versions})

    contacts = []
    for c in world.contacts:
        link = c.link
        contacts.append({"kind": c.kind, "src": c.src, "dst": c.dst, "start": link.start, "end": link.end,
                         "times": [round(t, 3) for t in link.times], "cum": [round(x) for x in link.cum]})
    # Each evening the bus is back at Oshodi. It hands over the receipts it collected, and nothing
    # else: files are loaded only in the morning, as in the simulator, so results stay comparable.
    for (t0, m0), (t1, m1) in zip(world.track, world.track[1:]):
        if m1 == 0 and m0 > 0:
            contacts.append({"kind": "report", "src": "depot", "dst": "bus", "start": t1, "end": t1 + 600,
                             "times": [t1, t1 + 600], "cum": [0, round(600 * cfg.load_mbps * 1e6 / 8)]})
    contacts.sort(key=lambda c: c["start"])
    # Withdrawn keys: each list names every school withdrawn so far, and is signed in advance.
    withdrawals, gone = [], []
    for n, (school, at) in enumerate(sorted(withdraw, key=lambda w: w[1]), 1):
        gone.append(school)
        withdrawals.append(signed({"version": n, "at": at, "schools": list(gone)}))
    plan = {
        "seed": seed, "days": days, "scale": scale, "chunk_sim": cfg.chunk_bytes, "chunk_real": size,
        "public_key": public, "start_real": time.time() + start_in,
        "devices": {name: raw(k) for name, k in device_keys.items()},
        "clock": clock_segments(world, speed), "end": days * DAY,
        "receivers": [{"id": r.id, "km": round(r.chainage_m / 1000, 1), "at_stop": r.at_stop} for r in world.receivers],
        "schools": [{"id": s.id, "parent": s.parent, "receiver": s.receiver, "levels": sorted(s.levels),
                     "km": round(s.distance_km, 1), "public_key": raw(school_keys[s.id]),
                     "open_key": seal.public_hex(open_keys[s.id])} for s in world.schools],
        "road_km": round(max(m for _, m in world.track) / 1000, 1),
        "track": [[round(t, 1), round(m)] for t, m in world.track],
        "items": items, "contacts": contacts,
        "expected": [[d.school, d.item, d.version, d.at] for d in expected.deliveries],
    }
    def private(k):
        return k.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw,
                               serialization.NoEncryption()).hex()

    keys = {name: {"sign": private(k), **({"open": private(open_keys[name])} if name in open_keys else {})}
            for name, k in device_keys.items()}
    return plan, manifests, keys, {"releases": releases, "withdrawals": withdrawals}


def write(out: Path, plan, manifests, keys=None, oshodi=None):
    out.mkdir(parents=True, exist_ok=True)
    (out / "device_keys.json").write_text(json.dumps(keys or {}))
    (out / "oshodi.json").write_text(json.dumps(oshodi or {"releases": {}, "withdrawals": []}))
    (out / "manifests.json").write_text(json.dumps(manifests))
    tmp = out / "plan.json.tmp"                    # devices wait for plan.json to appear whole
    tmp.write_text(json.dumps(plan))
    tmp.replace(out / "plan.json")


def parse_withdraw(text: str):
    """"school-3b@2.5,school-1a@3" -> [("school-3b", 2.5 days), ("school-1a", 3 days)], in seconds."""
    out = []
    for part in filter(None, (p.strip() for p in text.split(","))):
        school, _, day = part.partition("@")
        out.append((school, float(day) * DAY))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="plan")
    ap.add_argument("--seed", type=int, default=2)
    ap.add_argument("--days", type=int, default=3, help="days shown, after a first day with nothing to send")
    ap.add_argument("--start-in", type=float, default=25.0, help="seconds before the first simulated minute")
    ap.add_argument("--release-hours", type=float, default=float(os.environ.get("MOLUE_RELEASE_HOURS") or 2),
                    help="hours before an exam's deadline that its release code is sent")
    ap.add_argument("--withdraw", default=os.environ.get("MOLUE_WITHDRAW", ""),
                    help="schools whose keys Oshodi withdraws, and when, e.g. school-3b@2.5 (day 2, 12:00)")
    a = ap.parse_args()
    plan, manifests, keys, oshodi = make_plan(a.seed, a.days, start_in=a.start_in, release_lead=a.release_hours * HOUR,
                                              withdraw=parse_withdraw(a.withdraw))
    write(Path(a.out), plan, manifests, keys, oshodi)
    real = sum(1 for _ in plan["contacts"])
    print(f"planned {a.days} days after the first: {len(plan['receivers'])} receivers, {len(plan['schools'])} schools, "
          f"{len(plan['items'])} files, {real} windows")
