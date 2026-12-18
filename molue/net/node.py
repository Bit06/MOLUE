"""One device: the depot at Oshodi, the bus, a roadside receiver, a school, or an intruder.

    python -m molue.net.node --name receiver-1 --plan plan/

Each device listens for files on port 9000 and reports what it holds on port 8001. When a
window in the plan opens and this device is the sender, it connects to the other device,
learns what that device already has, and sends the most valuable missing pieces, slowed to
the simulated Wi-Fi speed. When the window closes, the connection is cut, wherever it is.

Receipts travel the other way. When a school finishes a file it writes a receipt, and each
device hands the receipts it holds to the device upstream whenever they meet: school, receiver,
bus, then Oshodi. They ride on replies the devices send anyway.

Every file has a manifest signed before the network started. A device keeps a manifest only if
the signature is good, and a piece only if its SHA-256 matches the manifest. Exams travel
sealed, and open only at their own school, once Oshodi sends the release code on exam morning
(see seal.py).

Only registered devices are let in. The device that is called first sends a random challenge;
the caller signs its greeting, challenge included, with its own key, and the reply is signed the
same way over the caller's own challenge. So a greeting cannot be played back, nor its contents
changed, and no clock is needed. A device that fails is turned away, and an address that keeps
failing is blocked for a minute. Oshodi can withdraw a school's keys; the signed list travels
with every greeting.
"""
from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import random
import time
from collections import Counter, defaultdict, deque
from pathlib import Path

from cryptography.exceptions import InvalidSignature
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey

from ..config import DAY
from ..policies import POLICIES, Candidate, LinkView
from .common import (CHALLENGE, CHUNK, DONE, HELLO, MANIFEST, PIECE, POLL, RECEIPTS, REJECT, RELEASE, RESULT, Clock, Curve,
                     demand, frame, get_json, js, receive, serve_http)
from . import seal
from .plan import canonical, chunk_bytes

PORT, STATUS_PORT = 9000, 8001
GREETING_S = 5.0          # an unknown connection must greet within this many real seconds
IDLE_S = 60.0             # a session that sends nothing for this long is closed
STRIKES, BLOCK_S = 3, 60.0    # failed greetings from one address before it is blocked, and for how long
MAX_WAITING = 16          # connections allowed to wait at the door at once


class Store:
    """Signed manifests and pieces on disk. Pieces are stored by hash, so a piece that two
    versions share is kept once and never sent twice: that is how only changes travel."""

    def __init__(self, root: Path):
        self.root = root
        (root / "pieces").mkdir(parents=True, exist_ok=True)
        (root / "manifests").mkdir(exist_ok=True)
        self.held = {p.name for p in (root / "pieces").iterdir()}
        self.manifests: dict[str, dict[int, dict]] = defaultdict(dict)
        for p in (root / "manifests").glob("*.json"):
            self.add_manifest(json.loads(p.read_text()), save=False)

    def add_manifest(self, m, save=True):
        if m["version"] in self.manifests[m["item"]]:
            return
        self.manifests[m["item"]][m["version"]] = m
        if save:
            (self.root / "manifests" / f"{m['item']}.{m['version']}.json").write_text(json.dumps(m))

    def put(self, h: str, data: bytes):
        tmp = self.root / "pieces" / f".{h}"
        tmp.write_bytes(data)
        tmp.replace(self.root / "pieces" / h)
        self.held.add(h)

    def get(self, h: str) -> bytes:
        return (self.root / "pieces" / h).read_bytes()

    def has(self, h: str) -> bool:
        return h in self.held

    def newest(self, item: str) -> int:
        """Newest version this device has the manifest for, so can at least partly pass on."""
        return max(self.manifests.get(item, {0: None}))

    def complete(self, item: str) -> int:
        return max([v for v, m in self.manifests.get(item, {}).items() if all(h in self.held for h in m["chunks"])],
                   default=0)

    def summary(self):
        """What this device holds: each file's newest whole version and its pieces' short names."""
        out = {}
        for item, versions in self.manifests.items():
            hs = {h for m in versions.values() for h in m["chunks"] if h in self.held}
            out[item] = {"v": self.complete(item), "h": sorted(h[:12] for h in hs)}
        return out


class DepotStore(Store):
    """Oshodi holds every file from the moment it is published, and makes pieces on request."""

    def __init__(self, root: Path, plan, manifests, clock):
        self.plan, self.all, self.clock = plan, manifests, clock
        self.by_hash = {}
        for m in manifests.values():
            file_key = bytes.fromhex(m.pop("file_key")) if "file_key" in m else None
            for cid, h in zip(m.pop("ids"), m["chunks"]):
                self.by_hash[h] = (cid, file_key)
        self.manifests, self.held = defaultdict(dict), set(self.by_hash)

    def refresh(self):
        now = self.clock.now()
        for key, m in self.all.items():
            if m["published"] <= now:
                self.manifests[m["item"]][m["version"]] = m

    def get(self, h):
        cid, file_key = self.by_hash[h]
        data = chunk_bytes(self.plan["seed"], cid, self.plan["chunk_real"])
        return seal.seal_piece(file_key, data) if file_key else data


class Node:
    def __init__(self, name, plan, data: Path, addresses=None, policy="molue", damage=0.0, clock=None,
                 keys: dict | None = None):
        self.name, self.plan = name, plan
        self.clock = clock or Clock(plan["clock"], plan["start_real"])
        self.addresses = addresses or {}
        self.policy = POLICIES[policy]
        self.policy_name = policy
        self.damage = damage
        self.rng = random.Random(f"{plan['seed']}:{name}")
        self.key = Ed25519PublicKey.from_public_bytes(bytes.fromhex(plan["public_key"]))
        self.items = {it["id"]: it for it in plan["items"]}
        self.schools = {s["id"]: s for s in plan["schools"]}
        self.school_keys = {s["id"]: Ed25519PublicKey.from_public_bytes(bytes.fromhex(s["public_key"]))
                            for s in plan["schools"]}
        # This device's own private keys. "sign" signs its greeting (and a school's receipts);
        # a school also has "open", which unlocks its copy of each exam's arrival half.
        self.signer = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(keys["sign"])) if keys else None
        self.opener = (X25519PrivateKey.from_private_bytes(bytes.fromhex(keys["open"]))
                       if keys and "open" in keys else None)
        self.devices = {n: Ed25519PublicKey.from_public_bytes(bytes.fromhex(k)) for n, k in plan["devices"].items()}
        # Who may knock: the devices that send to this one in the plan, and Oshodi with exam codes.
        self.allowed = {c["src"] for c in plan["contacts"] if c["dst"] == name} | {"depot"}
        self.opened: dict[str, int] = {}                # exams this school has opened: item -> version
        self.codes: dict[str, bytes] = {}               # this school's release codes received: item -> code
        self.waiting: dict[str, float] = {}             # exams held sealed: item -> when the code is due
        self.withdrawn: dict | None = None              # the newest signed list of withdrawn schools
        self.withdrawn_since = None                     # when this device learned of it
        self.strikes: dict[str, list[float]] = defaultdict(list)    # address -> failed greeting times
        self.blocked: dict[str, float] = {}             # address -> blocked until (real time)
        self.at_door = 0
        self.receivers = [r["id"] for r in plan["receivers"]]
        self.role = ("depot" if name == "depot" else "bus" if name == "bus" else "intruder" if name == "intruder"
                     else "receiver" if name in self.receivers else "school")
        if self.role == "depot":
            self.store = DepotStore(data, plan, json.loads((data / "manifests.json").read_text()), self.clock)
            extra = json.loads((data / "oshodi.json").read_text()) if (data / "oshodi.json").exists() else {}
            self.releases = extra.get("releases", {})
            self.withdrawals = extra.get("withdrawals", [])
        else:
            self.store = Store(data / name)
        self.demand = demand(plan)
        self.contacts = [c for c in plan["contacts"] if c["src"] == name]
        self.seen: dict[str, dict[str, int]] = {r: {} for r in self.receivers}   # what the bus last saw
        self.bus_seen = {}                                                       # what the depot was told
        self.visits: dict[str, list[tuple[float, float]]] = defaultdict(list)     # (time, capacity)
        self.arrived: dict[str, dict[int, float]] = defaultdict(dict)            # item -> version -> time
        self.log = deque(maxlen=60)
        self.live: dict[str, dict] = {}
        self.count = Counter()
        self.changed = asyncio.Event()                     # replaced each time new pieces arrive
        # Receipts: (school, file, version) -> [school, file, version, arrived, learned here, signature]
        self.receipts: dict[tuple, list] = {}

    # --- addresses -----------------------------------------------------------------
    def where(self, name):
        host, _, port = self.addresses.get(name, f"{name}:{PORT}").partition(":")
        return host, int(port or PORT)

    # --- who is who --------------------------------------------------------------------
    def greeting(self, to, echo, **extra):
        """A greeting for `to` only, answering its challenge `echo`. Everything in it is signed with
        this device's key, so it cannot be played back to another session or changed on the way."""
        body = {"from": self.name, "to": to, "echo": echo, "withdrawn": self.current_withdrawn(), **extra}
        sig = self.signer.sign(canonical(body)).hex() if self.signer else ""
        return {**body, "sig": sig}

    def genuine_greeting(self, h, echo, expect=None) -> bool:
        """Signed by the registered device it names, meant for this device, and answering `echo`."""
        try:
            if h["to"] != self.name or h["echo"] != echo or (expect and h["from"] != expect):
                return False
            body = {k: v for k, v in h.items() if k != "sig"}
            self.devices[h["from"]].verify(bytes.fromhex(h["sig"]), canonical(body))
            return True
        except (KeyError, ValueError, TypeError, AttributeError, InvalidSignature):
            return False

    @staticmethod
    def challenge() -> str:
        return os.urandom(16).hex()

    async def handshake(self, reader, writer, dst, send=None, **extra):
        """The calling side: answer `dst`'s challenge with a signed greeting carrying our own, and
        check the signed reply answers it. Returns the reply, or None if `dst` is not who it should be.
        `send(kind, body)` writes a message; by default at once, but a window paces it."""
        async def direct(kind, body):
            writer.write(frame(kind, body))
            await writer.drain()
            return True
        send = send or direct
        try:
            kind, body = await asyncio.wait_for(receive(reader, limit=1024), GREETING_S)
            theirs = json.loads(body).get("n") if kind == CHALLENGE else None
            if not isinstance(theirs, str) or len(theirs) != 32:
                self.count["no challenge"] += 1
                self.note(what="refused", peer=dst, why="no challenge")
                return None
            ours = self.challenge()
            if not await send(HELLO, js(self.greeting(dst, theirs, n=ours, **extra))):
                return None
            kind, body = await receive(reader)
            reply = json.loads(body)
        except (json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            reply = None
        if kind != HELLO or not isinstance(reply, dict) or not self.genuine_greeting(reply, ours, expect=dst):
            self.count["refused at door"] += 1               # not the device it claims to be
            self.note(what="refused", peer=dst, why="bad greeting")
            return None
        self.adopt(reply.get("withdrawn"), dst)
        return reply

    def current_withdrawn(self):
        if self.role == "depot":
            live = [w for w in self.withdrawals if w["at"] <= self.clock.now()]
            return live[-1] if live else None
        return self.withdrawn

    def adopt(self, w, peer):
        """Keep a newer list of withdrawn schools, if Oshodi signed it."""
        if not w or self.role == "depot":
            return
        try:
            self.key.verify(bytes.fromhex(w["signature"]),
                            canonical({"version": w["version"], "at": w["at"], "schools": w["schools"]}))
        except (KeyError, ValueError, TypeError, InvalidSignature):
            self.count["fake withdrawal lists"] += 1
            return
        if not self.withdrawn or w["version"] > self.withdrawn["version"]:
            self.withdrawn = w
            self.withdrawn_since = self.clock.now()
            self.note(what="withdrawn", peer=peer, schools=w["schools"])

    def is_withdrawn(self, name) -> bool:
        w = self.current_withdrawn()
        return bool(w) and name in w["schools"]

    # --- flood limits --------------------------------------------------------------------
    def is_blocked(self, ip) -> bool:
        return self.blocked.get(ip, 0) > time.time()

    def strike(self, ip):
        """One more failed greeting from this address. Loopback is never blocked: when every device
        runs on one computer (local.py), they all share it."""
        now = time.time()
        recent = [t for t in self.strikes[ip] if now - t < BLOCK_S] + [now]
        self.strikes[ip] = recent
        if len(recent) >= STRIKES and not ip.startswith("127.") and ip != "::1":
            self.blocked[ip] = now + BLOCK_S
            self.note(what="blocked", peer=ip)

    async def door(self, reader, writer):
        """Let in only a registered device with a fresh, signed greeting. Returns it, or None."""
        ip = str((writer.get_extra_info("peername") or ("?",))[0])
        if self.is_blocked(ip) or self.at_door >= MAX_WAITING:
            self.count["blocked"] += 1
            return None
        self.at_door += 1
        try:
            mine = self.challenge()
            writer.write(frame(CHALLENGE, js({"n": mine})))
            await writer.drain()
            kind, body = await asyncio.wait_for(receive(reader, limit=16_384), GREETING_S)
            hello = json.loads(body)
            who = str(hello.get("from", "?"))[:24]
            if (kind != HELLO or who not in self.allowed or not isinstance(hello.get("n"), str)
                    or len(hello["n"]) != 32 or not self.genuine_greeting(hello, mine)):
                why = "unknown device" if who not in self.devices else "bad greeting"
            elif self.is_withdrawn(who):
                why = "withdrawn key"
            else:
                self.adopt(hello.get("withdrawn"), who)
                return hello
        except (asyncio.TimeoutError, asyncio.IncompleteReadError, ConnectionError, OSError,
                json.JSONDecodeError, UnicodeDecodeError, AttributeError):
            who, why = "?", "junk"
        finally:
            self.at_door -= 1
        self.strike(ip)
        self.count["refused at door"] += 1
        self.note(what="refused", peer=who, why=why)
        return None

    def learn(self, rows, peer):
        """Keep receipts from downstream. Returns how many were new."""
        now, new = self.clock.now(), 0
        for row in rows or ():
            try:
                school, item, version, at, signature = row
                key = (school, item, int(version))
                if key not in self.receipts and self.is_withdrawn(school):
                    self.count["withdrawn receipts"] += 1   # its key may be in a thief's hands
                    continue
                self.school_keys[school].verify(bytes.fromhex(signature), receipt_body(school, item, version, at))
            except (ValueError, TypeError, KeyError, InvalidSignature):
                self.count["fake receipts"] += 1
                self.note(what="fake receipt", peer=peer, item=str(row[1]) if len(row) > 1 else "?")
                continue
            if key not in self.receipts:
                self.receipts[key] = [school, item, int(version), at, now, signature]
                new += 1
        if new:
            self.count["receipts"] += new
            if self.role == "depot":
                self.note(what="receipts", peer=peer, n=new)
        return new

    def note(self, **event):
        event["t"] = round(self.clock.now())
        self.log.append(event)

    # --- receiving -----------------------------------------------------------------
    async def incoming(self, reader, writer):
        peer, current, bad, given = "?", None, [], set()

        def receipts():
            """Receipts this side has not yet handed over in this session."""
            rows = [[*r[:4], r[5]] for k, r in self.receipts.items() if k not in given]
            given.update(self.receipts)
            return rows

        try:
            hello = await self.door(reader, writer)
            if hello is None:
                return
            peer = hello["from"]
            extra = {"seen": self.seen} if self.role == "bus" else {}
            reply = self.greeting(peer, hello["n"], have=self.store.summary(), receipts=receipts(), **extra)
            writer.write(frame(HELLO, js(reply)))
            await writer.drain()
            while True:
                kind, body = await asyncio.wait_for(receive(reader), IDLE_S)
                if kind == RELEASE and peer == "depot":
                    self.take_code(json.loads(body))
                elif kind == MANIFEST:
                    m = json.loads(body)
                    if not self.genuine(m):
                        self.count["rejected"] += 1
                        self.note(what="rejected", peer=peer, item=m.get("item"), why="bad signature")
                        writer.write(frame(REJECT, js({"item": m.get("item")})))
                        await writer.drain()
                        return
                    self.store.add_manifest(m)
                    current, bad = m, []
                    self.live[peer] = {"from": peer, "item": m["item"], "version": m["version"], "got": 0,
                                       "pieces": len(m["chunks"])}
                elif kind == CHUNK and current:
                    i = PIECE.unpack_from(body)[0]
                    data = body[PIECE.size:]
                    h = hashlib.sha256(data).hexdigest()
                    if i < len(current["chunks"]) and h == current["chunks"][i]:
                        self.store.put(h, data)
                        self.live[peer]["got"] += 1
                        self.changed.set()
                        self.changed = asyncio.Event()
                    else:
                        bad.append(i)
                        self.count["damaged"] += 1
                elif kind == POLL:
                    writer.write(frame(RECEIPTS, js({"receipts": receipts()})))
                    await writer.drain()
                elif kind == DONE and current:
                    whole = self.store.complete(current["item"]) >= current["version"]
                    if whole:
                        self.finished(current, peer)
                    writer.write(frame(RESULT, js({"item": current["item"], "version": current["version"],
                                                    "bad": bad, "whole": whole, "receipts": receipts()})))
                    await writer.drain()
                    current = None
                    self.live.pop(peer, None)
        except (asyncio.IncompleteReadError, ConnectionError, OSError, asyncio.TimeoutError):
            if current:                                      # the window closed in the middle of a file
                self.note(what="cut off", peer=peer, item=current["item"], version=current["version"],
                          kept=self.live.get(peer, {}).get("got", 0), pieces=len(current["chunks"]))
        except json.JSONDecodeError:
            self.count["rejected"] += 1
        finally:
            self.live.pop(peer, None)
            writer.close()

    def genuine(self, m) -> bool:
        try:
            body = {k: m[k] for k in ("item", "cls", "weight", "level", "version", "published", "deadline",
                                      "chunk_bytes", "chunks")}
            if m.get("sealed"):                      # the locked halves and release time are signed too
                body |= {"sealed": True, "keys": m["keys"], "release_at": m["release_at"]}
            self.key.verify(bytes.fromhex(m["signature"]), canonical(body))
            return True
        except (KeyError, ValueError, TypeError, InvalidSignature):
            return False

    def finished(self, m, peer):
        now = self.clock.now()
        self.note(what="complete", peer=peer, item=m["item"], version=m["version"])
        if self.role == "school" and m.get("sealed"):
            self.unseal(m)
        if self.role == "school":
            for v in range(1, m["version"] + 1):           # a newer version also covers older ones
                if v not in self.arrived[m["item"]]:
                    self.arrived[m["item"]][v] = now
                    signature = self.signer.sign(receipt_body(self.name, m["item"], v, now)).hex() if self.signer else ""
                    self.receipts[(self.name, m["item"], v)] = [self.name, m["item"], v, now, now, signature]

    def unseal(self, m):
        """Open a sealed exam: this school's private key and its own release code, sent on exam
        morning, together unlock its copy of the exam key. Before the code comes, it stays sealed."""
        item = m["item"]
        if item not in self.codes:
            self.waiting[item] = m["release_at"]
            return
        try:
            file_key = seal.unlock(m["keys"][self.name], self.opener, self.codes[item])
            for h in m["chunks"]:
                seal.open_piece(file_key, self.store.get(h))
            self.opened[item] = max(self.opened.get(item, 0), m["version"])
            self.waiting.pop(item, None)
            self.count["exams opened"] += 1
            self.note(what="opened", item=item, version=m["version"])
        except (KeyError, TypeError, AttributeError, ValueError, InvalidTag):
            self.count["exams not opened"] += 1
            self.note(what="not opened", item=item)

    def take_code(self, r):
        """This school's release code for an exam, from Oshodi: check Oshodi signed it for this
        school, then open the exam if it is here."""
        try:
            self.key.verify(bytes.fromhex(r["signature"]),
                            canonical({"item": r["item"], "school": r["school"], "code": r["code"], "at": r["at"]}))
            if r["school"] != self.name:
                raise ValueError("another school's code")
            code = seal.parse_code(r["code"])
        except (KeyError, ValueError, TypeError, InvalidSignature):
            self.count["fake codes"] += 1
            return
        self.codes[r["item"]] = code
        self.count["codes received"] += 1
        versions = self.store.manifests.get(r["item"], {})
        whole = self.store.complete(r["item"])
        if whole:
            self.unseal(versions[whole])

    async def send_codes(self):
        """Oshodi, on each exam's morning: send its release code to every school that needs it,
        except schools whose keys were withdrawn. In reality this would be an SMS; here it is a
        direct message, not carried by the bus."""
        for codes in sorted(self.releases.values(), key=lambda c: min(r["at"] for r in c.values())):
            at = min(r["at"] for r in codes.values())
            if at > self.plan["end"]:                       # after the demo ends
                break
            await self.clock.sleep_until(at)
            for school, r in sorted(codes.items()):
                if self.is_withdrawn(school):
                    self.count["codes held back"] += 1
                    self.note(what="held back", peer=school, item=r["item"])
                    continue
                try:
                    reader, writer = await asyncio.wait_for(asyncio.open_connection(*self.where(school)), 5)
                    if await asyncio.wait_for(self.handshake(reader, writer, school), 10):
                        writer.write(frame(RELEASE, js(r)))
                        await writer.drain()
                        self.count["codes sent"] += 1
                    writer.close()
                except (OSError, asyncio.TimeoutError, asyncio.IncompleteReadError, json.JSONDecodeError):
                    self.count["codes failed"] += 1

    # --- sending -------------------------------------------------------------------
    async def window(self, c):
        await self.clock.sleep_until(c["start"])
        end = self.clock.real_at(c["end"])
        task = asyncio.ensure_future(self.send(c))
        try:
            await asyncio.wait_for(task, max(0.0, end - time.time()))
        except (asyncio.TimeoutError, ConnectionError, OSError, asyncio.IncompleteReadError):
            pass
        except Exception as e:                               # keep the device running, but say why
            self.count["errors"] += 1
            self.note(what="error", peer=c["dst"], why=f"{type(e).__name__}: {e}")
        finally:
            if c["kind"] == "pass":
                self.visits[c["dst"]].append((c["start"], c["cum"][-1]))
            self.live.pop(c["dst"], None)

    async def connect(self, c):
        host, port = self.where(c["dst"])
        while True:
            try:
                return await asyncio.open_connection(host, port)
            except OSError:
                await asyncio.sleep(0.2)

    async def send(self, c):
        curve, scale = Curve(c), self.plan["scale"]
        reader, writer = await self.connect(c)
        sent = 0

        async def put(kind, body) -> bool:
            """Write one message once the simulated link has had time to carry it."""
            nonlocal sent
            data = frame(kind, body)
            at = curve.time_for((sent + len(data)) * scale)
            if at is None:
                return False
            await self.clock.sleep_until(at)
            writer.write(data)
            await writer.drain()
            sent += len(data)
            return True

        try:
            if isinstance(self.store, DepotStore):
                self.store.refresh()
            if self.is_withdrawn(c["dst"]):                 # its keys may be in a thief's hands
                self.count["withdrawn skipped"] += 1
                return
            peer = await self.handshake(reader, writer, c["dst"], send=put)
            if peer is None:
                return
            self.learn(peer.get("receipts"), c["dst"])
            if c["kind"] == "report":                       # the evening stop is for receipts only
                return
            have = {i: {"v": s["v"], "h": set(s["h"])} for i, s in peer["have"].items()}
            if c["kind"] == "pass":
                self.seen[c["dst"]] = {i: s["v"] for i, s in have.items()}
            if c["kind"] == "load":
                self.bus_seen = peer.get("seen", {})
            for _ in range(10_000):
                if isinstance(self.store, DepotStore):
                    self.store.refresh()
                if self.is_withdrawn(c["dst"]):             # learned of it while the link was open
                    self.count["withdrawn skipped"] += 1
                    return
                pick = self.choose(c, have, sent * scale)
                if not pick:
                    if c["kind"] == "pass":                  # the bus carries nothing new mid-pass
                        return
                    # Keep the link up until there is more to send. Every 10 simulated minutes,
                    # ask for receipts and look again for newly published files.
                    every = min(2.0, max(0.2, 600 / self.clock.speed_at(self.clock.now())))
                    try:
                        await asyncio.wait_for(self.changed.wait(), every)
                    except asyncio.TimeoutError:
                        if not await put(POLL, b""):
                            return
                        kind, body = await receive(reader)
                        if kind == RECEIPTS:
                            self.learn(json.loads(body).get("receipts"), c["dst"])
                    continue
                m, missing = pick
                self.live[c["dst"]] = {"to": c["dst"], "item": m["item"], "version": m["version"],
                                       "sent": 0, "pieces": len(missing)}
                for attempt in range(4):
                    if not await put(MANIFEST, js(m)):
                        return
                    for i in missing:
                        data = self.store.get(m["chunks"][i])
                        if self.damage and self.rng.random() < self.damage:
                            data = bytes([data[0] ^ 0xFF]) + data[1:]        # one flipped byte
                        if not await put(CHUNK, PIECE.pack(i) + data):
                            return
                        self.live[c["dst"]]["sent"] += 1
                    if not await put(DONE, b""):
                        return
                    kind, body = await receive(reader)
                    if kind != RESULT:
                        return
                    result = json.loads(body)
                    self.learn(result.get("receipts"), c["dst"])
                    held = have.setdefault(m["item"], {"v": 0, "h": set()})
                    held["h"] |= {m["chunks"][i][:12] for i in missing if i not in result["bad"]}
                    if result["whole"]:
                        held["v"] = max(held["v"], m["version"])
                        if c["kind"] == "pass":
                            self.seen[c["dst"]][m["item"]] = held["v"]
                        self.note(what="sent", peer=c["dst"], item=m["item"], version=m["version"],
                                  pieces=len(missing))
                    if not result["bad"]:
                        break
                    missing = result["bad"]                  # send only the damaged pieces again
                else:
                    return
        finally:
            # Stop mid-message: whatever was in the air is lost, pieces already through are kept.
            writer.close()

    def view(self, c, used) -> LinkView:
        now = self.clock.now()
        if c["kind"] != "pass":
            return LinkView(now, used, True, [c["cum"][-1]] * 3, DAY)
        past = self.visits[c["dst"]]
        when = [t for t, _ in past][-12:]
        gap = (when[-1] - when[0]) / (len(when) - 1) if len(when) > 3 else DAY / 2
        return LinkView(now, used, True, [x for _, x in past][-30:], gap)

    def choose(self, c, have, used):
        """The same choice the simulator makes: rank what the other side lacks, take the best."""
        dst, now, options = c["dst"], self.clock.now(), []
        for item_id, versions in self.store.manifests.items():
            need = self.demand[dst].get(item_id, 0) if dst in self.demand else 0
            if not need:
                continue
            version = max(versions)
            if c["kind"] == "load":
                need = sum(self.demand[r].get(item_id, 0) for r in self.receivers
                           if self.bus_seen.get(r, {}).get(item_id, 0) < version)
                if not need:
                    continue
            theirs = have.get(item_id, {"v": 0, "h": set()})
            if theirs["v"] >= version:
                continue
            m = versions[version]
            missing = [i for i, h in enumerate(m["chunks"]) if h[:12] not in theirs["h"] and self.store.has(h)]
            if not missing:
                continue
            cand = Candidate(item_id, m["cls"], m["weight"], m["published"], m["deadline"],
                             len(missing) * self.plan["chunk_sim"], need)
            options.append((cand, m, missing))
        if not options:
            return None
        v = self.view(c, used)
        cand, m, missing = min(options, key=lambda o: self.policy(o[0], v))
        return m, missing

    # --- reporting -----------------------------------------------------------------
    def status(self):
        files = {}
        for item, versions in self.store.manifests.items():
            v = max(versions)
            m = versions[v]
            files[item] = {"whole": self.store.complete(item), "newest": v,
                           "held": sum(self.store.has(h) for h in m["chunks"]), "pieces": len(m["chunks"])}
        if self.role == "depot":
            files = {i: {"whole": f["newest"], "newest": f["newest"], "held": f["pieces"], "pieces": f["pieces"]}
                     for i, f in files.items()}
        return {"name": self.name, "role": self.role, "now": self.clock.now(), "policy": self.policy_name,
                "files": files, "arrived": {i: v for i, v in self.arrived.items()}, "log": list(self.log),
                "live": list(self.live.values()), "count": dict(self.count),
                "bytes": sum(len(m["chunks"]) for vs in self.store.manifests.values() for m in vs.values()),
                "receipts": len(self.receipts), "opened": self.opened, "waiting": self.waiting,
                "withdrawn": (self.current_withdrawn() or {}).get("schools", []),
                # Oshodi shows every receipt it holds; the others only count theirs.
                "reports": [r[:5] for r in self.receipts.values()] if self.role == "depot" else []}

    async def http(self, path):
        return "200 OK", "application/json", js(self.status())

    async def run(self, host="0.0.0.0", port=PORT, status_port=STATUS_PORT):
        servers = [await asyncio.start_server(self.incoming, host, port, limit=2 ** 20)]
        if status_port:
            servers.append(await serve_http(host, status_port, self.http))
        tasks = [asyncio.ensure_future(self.window(c)) for c in self.contacts]
        tasks += [asyncio.ensure_future(job) for job in self.background()]
        try:
            await asyncio.gather(*tasks)
            await asyncio.Future()                           # keep answering status requests
        finally:
            for s in servers:
                s.close()

    def background(self, every=20.0):
        """Jobs besides the windows: Oshodi sends exam codes; the intruder attacks."""
        if self.role == "depot":
            return [self.send_codes()]
        if self.role == "intruder":
            return [self.intrude(every=every)]
        return []

    # --- an attacker, to show the defences working ------------------------------------------
    async def intrude(self, target=None, every=20.0, rounds=None):
        """Every few seconds, try to plant a fake exam on a receiver, pretending to be the bus but
        without its key: it answers the receiver's challenge, but signs with the wrong key. Every
        third round, flood the receiver with junk connections too."""
        fake_key = Ed25519PrivateKey.generate()
        target = target or self.receivers[0]
        n = 0
        while (rounds is None or n < rounds) and self.clock.now() < self.plan["end"]:
            n += 1
            await asyncio.sleep(every)
            data = b"Fake exam answers. " * 500
            body = {"item": f"exam-fake-{n}", "cls": "exam", "weight": 10.0, "level": None, "version": 1,
                    "published": self.clock.now(), "deadline": self.clock.now() + DAY,
                    "chunk_bytes": len(data), "chunks": [hashlib.sha256(data).hexdigest()]}
            m = {**body, "signature": fake_key.sign(canonical(body)).hex()}
            try:
                reader, writer = await asyncio.open_connection(*self.where(target))
                try:
                    kind, raw = await asyncio.wait_for(receive(reader, limit=1024), 10)
                    challenge = json.loads(raw).get("n") if kind == CHALLENGE else ""
                    hello = {"from": "bus", "to": target, "echo": challenge, "withdrawn": None, "n": self.challenge()}
                    hello["sig"] = fake_key.sign(canonical(hello)).hex()          # the wrong key
                    writer.write(frame(HELLO, js(hello)) + frame(MANIFEST, js(m))
                                 + frame(CHUNK, PIECE.pack(0) + data) + frame(DONE, b""))
                    await writer.drain()
                    kind, _ = await asyncio.wait_for(receive(reader), 10)
                    accepted = kind not in (REJECT,)
                except (asyncio.IncompleteReadError, ConnectionError, asyncio.TimeoutError, json.JSONDecodeError):
                    accepted = False                          # turned away at the door
                self.note(what="ACCEPTED" if accepted else "turned away", peer=target, item=body["item"])
                self.count["accepted" if accepted else "turned away"] += 1
                writer.close()
            except OSError:
                pass
            if n % 3 == 0:
                await self.flood(target)

    async def flood(self, target, connections=30):
        """Open many connections at once that send junk, to try to keep the receiver busy. A
        connection counts as served if anything comes back after the junk, past the challenge."""
        async def one():
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(*self.where(target)), 5)
                writer.write(b"\x00\x00\x00\x10Hjunk junk junk!")
                await writer.drain()
                try:
                    kind, _ = await asyncio.wait_for(receive(reader, limit=1024), 8)
                except asyncio.IncompleteReadError:
                    kind = None                               # closed at once, without a challenge
                served = kind == CHALLENGE and await asyncio.wait_for(reader.read(1), 8)
                writer.close()
                return bool(served)
            except (OSError, asyncio.TimeoutError):
                return False
        served = await asyncio.gather(*(one() for _ in range(connections)))
        self.count["flood served"] += sum(served)
        self.count["flood sent"] += connections
        self.note(what="flood", peer=target, sent=connections, served=sum(served))


def receipt_body(school, item, version, at) -> bytes:
    """What a school signs: which school, which file and version, and when it arrived."""
    return canonical({"school": school, "item": item, "version": int(version), "at": at})


def own_key(folder: Path, name: str) -> dict | None:
    """This device's private keys, from device_keys.json. In a real rollout each device makes its
    own keys when it is installed and sends only the public half to Oshodi."""
    keys = folder / "device_keys.json"
    return json.loads(keys.read_text()).get(name) if keys.exists() else None


async def wait_for_plan(folder: Path) -> dict:
    while not (folder / "plan.json").exists():
        await asyncio.sleep(0.5)
    return json.loads((folder / "plan.json").read_text())


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--name", default=os.environ.get("MOLUE_NAME"))
    ap.add_argument("--plan", default=os.environ.get("MOLUE_PLAN", "plan"))
    ap.add_argument("--data", default=os.environ.get("MOLUE_DATA", "data"))
    ap.add_argument("--policy", default=os.environ.get("MOLUE_POLICY", "molue"))
    ap.add_argument("--damage", type=float, default=float(os.environ.get("MOLUE_DAMAGE", "0")))
    a = ap.parse_args()
    folder = Path(a.plan)
    plan = await wait_for_plan(folder)
    # A fresh folder for each plan, so restarting with a new plan never mixes in old files.
    data = folder if a.name == "depot" else Path(a.data) / str(int(plan["start_real"]))
    node = Node(a.name, plan, data, policy=a.policy, damage=a.damage, keys=own_key(folder, a.name))
    print(f"{a.name}: {node.role}, {len(node.contacts)} windows to send in", flush=True)
    await node.run()


if __name__ == "__main__":
    asyncio.run(main())
