"""Discrete-event engine.

Events are window openings, transfer ends and wake-ups. Between them, bytes flow along the
link's cumulative capacity curve (radio.Link), so a transfer takes exactly as long as the
link allows and is cut off when the window closes.

The same protocol runs on every hop: Oshodi to bus, bus to receiver, receiver to school,
and school to school.
"""
from __future__ import annotations

import hashlib
import heapq
from bisect import bisect_right
from collections import Counter, defaultdict
from dataclasses import dataclass, replace

from .config import DAY, Config
from .policies import POLICIES, Candidate, LinkView
from .world import BUS, DEPOT, Contact, Item, World

ITEM_SUMMARY_BYTES = 100     # id, version, root hash for each catalogue entry
CHUNK_HASH_BYTES = 32        # SHA-256 for each chunk of a file being offered
RECEIPT_BYTES = 112          # school, file, version, time, and the school's signature


class Store:
    """The files one node holds, chunk by chunk."""

    def __init__(self, delta: bool):
        self.delta = delta
        self.complete: dict[str, int] = {}                 # item -> newest whole version
        self.chunks: dict[object, set[int]] = defaultdict(set)

    def _key(self, item_id: str, version: int):
        # With delta, chunks from the old version count towards the new one.
        return item_id if self.delta else (item_id, version)

    def held(self, item_id: str, version: int) -> set[int]:
        return self.chunks.get(self._key(item_id, version), set())

    def add(self, item: Item, version: int, chunk_ids) -> bool:
        """Store chunks. Returns True when they complete this version."""
        key = self._key(item.id, version)
        self.chunks[key].update(chunk_ids)
        want = item.versions[version - 1].chunks
        if self.complete.get(item.id, 0) < version and want <= self.chunks[key]:
            if not self.delta:
                for old in range(1, version):
                    self.chunks.pop((item.id, old), None)
            self.complete[item.id] = version
            self.chunks[key] &= want                       # drop outdated chunks
            return True
        return False

    def drop(self, item_id: str):
        self.complete.pop(item_id, None)
        for key in [k for k in self.chunks
                    if k == item_id or (isinstance(k, tuple) and k[0] == item_id)]:
            del self.chunks[key]

    def chunk_count(self) -> int:
        return sum(len(c) for c in self.chunks.values())


@dataclass
class Flow:
    """One file moving over one link."""
    kind: str                # "load", "pass" or "relay"
    src: str
    dst: str
    item: str
    cls: str
    version: int
    start: float
    end: float
    bytes: int
    finished: bool
    resumed: bool            # some chunks were already there


@dataclass
class Delivery:
    school: str
    receiver: str
    item: str
    cls: str
    version: int
    weight: float
    published: float
    deadline: float
    at: float | None = None

    @property
    def on_time(self) -> bool:
        return self.at is not None and self.at <= self.deadline


@dataclass
class Result:
    """Byte totals cover bus-to-receiver passes only, since that is the scarce link."""
    cfg: Config
    deliveries: list[Delivery]
    flows: list[Flow]
    bytes_sent: float
    bytes_wasted: float      # sent, then thrown away because the bus left
    capacity: float          # everything the passes could have carried
    overhead: float          # manifests and chunk hashes


@dataclass
class _Session:
    """Protocol state for one window."""
    contact: Contact
    position: float = 0.0           # point reached on the link's capacity curve
    flow: tuple | None = None
    offers: dict | None = None      # files still worth sending; None means look again
    built: float = 0.0


class Engine:
    def __init__(self, world: World, cfg: Config | None = None, policy=None):
        self.world = world
        self.cfg = cfg or world.cfg
        self.policy = policy or POLICIES[self.cfg.policy]
        self.receivers = [r.id for r in world.receivers]
        self.schools = {s.id: s for s in world.schools}
        nodes = [BUS, *self.receivers, *self.schools]
        self.store = {n: Store(self.cfg.delta) for n in nodes}
        self.catalogue: dict[str, dict[str, int]] = {n: {} for n in nodes}

        # How many schools at or beyond each node need each file.
        self.demand: dict[str, Counter] = {n: Counter() for n in nodes}
        for school in world.schools:
            wanted = [it.id for it in world.items.values() if it.wanted_by(school)]
            node = school.id
            while node in self.schools:
                self.demand[node].update(wanted)
                node = self.schools[node].parent
            self.demand[node].update(wanted)
            self.demand[BUS].update(wanted)

        # What the bus last saw each receiver holding. It carries this back to Oshodi and
        # uses it to decide what to load, so it can be out of date, as in reality.
        self.seen: dict[str, dict[str, int]] = {r: {} for r in self.receivers}
        # With receipts, the bus also learns what each school holds. Schools report each
        # delivery back up their own link at once; the bus picks the reports up as it passes
        # the receiver, and carries them back to Oshodi.
        self.under = {r: [s.id for s in world.schools if s.receiver == r] for r in self.receivers}
        self.known: dict[str, dict[str, int]] = {s: {} for s in self.schools}
        self.history: dict[str, list[float]] = defaultdict(list)
        self.visits: dict[str, list[float]] = defaultdict(list)
        self.incoming: dict[str, set[str]] = defaultdict(set)
        self.open: dict[str, list[_Session]] = defaultdict(list)   # windows by sender
        self.tries: Counter = Counter()                  # (node, chunk) -> times sent there
        self.published = sorted(v.published for it in world.items.values() for v in it.versions)
        self.flows: list[Flow] = []
        self.sent = self.wasted = self.capacity = self.overhead = 0.0
        self.deliveries: dict[tuple[str, str], list[Delivery]] = defaultdict(list)
        for school in world.schools:
            for it in world.items.values():
                if it.wanted_by(school):
                    self.deliveries[school.id, it.id] = [
                        Delivery(school.id, school.receiver, it.id, it.cls, v.number, it.weight,
                                 v.published, v.deadline) for v in it.versions]

    def run(self) -> Result:
        self.queue: list = []
        self.order = 0
        for c in self.world.contacts:
            self._push(c.link.start, "open", _Session(c))
            self._push(c.link.end, "close", None)
        for at, receiver in self.world.wipes:
            self._push(at, "wipe", receiver)
        while self.queue:
            now, _, kind, s = heapq.heappop(self.queue)
            if kind == "wipe":                        # stolen: its replacement starts empty
                self.store[s] = Store(self.cfg.delta)
                self.catalogue[s] = {}
                continue
            if kind == "close":
                for sender in self.open.values():
                    sender[:] = [x for x in sender if x.contact.link.end > now or x.flow]
                continue
            if kind == "open":
                self._open(s)
            elif kind == "flow":
                self._finish_flow(s, now)
            elif s.flow is not None or now >= s.contact.link.end:
                continue                              # woken while busy, or too late
            if kind == "wake":
                s.position = max(s.position, s.contact.link.bytes_by(now))
            ends = self._next_flow(s)
            if ends is not None:
                self._push(ends, "flow", s)
        return Result(self.cfg, [d for ds in self.deliveries.values() for d in ds], self.flows,
                      self.sent, self.wasted, self.capacity, self.overhead)

    def _push(self, at: float, kind: str, session):
        self.order += 1
        # At equal times, finish transfers before opening or waking anything.
        rank = {"flow": 0, "close": 1, "wipe": 1, "open": 2, "wake": 3}[kind]
        heapq.heappush(self.queue, (at, (rank, self.order), kind, session))

    # --- windows -----------------------------------------------------------
    def _open(self, s: _Session):
        c = s.contact
        self.open[c.src].append(s)
        if c.kind == "load":
            return
        # Manifest exchange: one summary line per catalogue entry, each way. It is real
        # traffic and uses up part of the window.
        cost = (ITEM_SUMMARY_BYTES + self.cfg.signature_bytes) * (len(self.catalogue[c.src]) + len(self.store[c.dst].complete))
        s.position = min(cost, c.link.capacity)
        if c.kind == "pass" and self.cfg.receipts:
            new = 0
            for school in self.under[c.dst]:
                held = self.store[school].complete
                new += sum(v - self.known[school].get(i, 0) for i, v in held.items())
                self.known[school] = dict(held)
            s.position = min(s.position + new * RECEIPT_BYTES, c.link.capacity)
        if c.kind == "pass":
            self.overhead += s.position
            self.capacity += c.link.capacity
            self.seen[c.dst] = dict(self.store[c.dst].complete)
            self.visits[c.dst].append(c.link.start)
            self.history[c.dst].append(c.link.capacity)

    def _view(self, s: _Session, now: float) -> LinkView:
        c = s.contact
        if c.kind != "pass":                          # timetabled, so the end is known
            return LinkView(now, s.position, self.cfg.resume, [c.link.capacity] * 3, DAY)
        # Windows beside the road are not known in advance, only remembered. The current
        # one is added to the history when it opens but hidden from this view.
        past = [h for t, h in zip(self.visits[c.dst], self.history[c.dst]) if t < c.link.start]
        when = [t for t in self.visits[c.dst] if t < c.link.start][-12:]
        gap = (when[-1] - when[0]) / (len(when) - 1) if len(when) > 3 else DAY / 2
        return LinkView(now, s.position, self.cfg.resume, past[-30:], gap)

    # --- choosing and moving files -----------------------------------------
    def _unreported(self, receiver: str, item_id: str, version: int) -> int:
        """Schools behind this receiver that need the file and have not reported having it."""
        return sum((school, item_id) in self.deliveries and self.known[school].get(item_id, 0) < version
                   for school in self.under[receiver])

    def _offer(self, s: _Session, now: float, it: Item):
        """What this window could usefully carry of one file, or None."""
        c = s.contact
        demand = self.demand[c.dst].get(it.id, 0)
        if not demand or it.id in self.incoming[c.dst]:
            return None
        if c.kind == "load":
            version = sum(v.published <= now for v in it.versions)
            if self.cfg.receipts:
                demand = sum(self._unreported(r, it.id, version) for r in self.receivers
                             if self.seen[r].get(it.id, 0) < version)
            else:
                demand = sum(self.demand[r].get(it.id, 0) for r in self.receivers
                             if self.seen[r].get(it.id, 0) < version)
            if not demand:
                return None
        else:
            version = self.catalogue[c.src].get(it.id, 0)
            if c.kind == "pass" and self.cfg.receipts and version:
                demand = self._unreported(c.dst, it.id, version)
                if not demand:                        # every school behind it already has it
                    return None
        if not version or self.store[c.dst].complete.get(it.id, 0) >= version:
            return None
        v = it.versions[version - 1]
        have = self.store[c.dst].held(it.id, version)
        missing = v.chunks - have
        if c.kind != "load":
            if not self.cfg.resume and self.store[c.src].complete.get(it.id, 0) < version:
                return None                           # only whole files can be passed on
            missing = missing & self.store[c.src].held(it.id, version)
        if not missing:
            return None
        return (Candidate(it.id, it.cls, it.weight, v.published, v.deadline,
                          len(missing) * self.cfg.chunk_bytes, demand),
                version, sorted(missing), bool(have))

    def _room_on_bus(self, need: int) -> bool:
        limit = self.cfg.bus_storage_mb * 1e6
        store = self.store[BUS]
        if store.chunk_count() * self.cfg.chunk_bytes + need <= limit:
            return True
        # Make room by deleting files every receiver that needs them was seen holding.
        for item_id, version in list(store.complete.items()):
            if all(self.seen[r].get(item_id, 0) >= version
                   or (self.cfg.receipts and not self._unreported(r, item_id, version))
                   for r in self.receivers if self.demand[r].get(item_id)):
                store.drop(item_id)
                self.catalogue[BUS].pop(item_id, None)
        return store.chunk_count() * self.cfg.chunk_bytes + need <= limit

    def _next_flow(self, s: _Session) -> float | None:
        """Start the best file on this link. Returns when it finishes or is cut off."""
        c, link = s.contact, s.contact.link
        now = link.time_for(s.position)
        if now is None or s.position >= link.capacity:
            return None
        items = self.world.items
        new = bisect_right(self.published, now) > bisect_right(self.published, s.built)
        if s.offers is None or (c.kind == "load" and new):
            s.offers = {i: o for i, it in items.items() if (o := self._offer(s, now, it))}
            s.built = now
        view = self._view(s, now)
        for cand, *_ in sorted(s.offers.values(), key=lambda o: self.policy(o[0], view)):
            fresh = self._offer(s, now, items[cand.item_id])
            if fresh is None:
                continue
            cand, version, missing, resumed = fresh
            if c.kind == "load" and not self._room_on_bus(cand.remaining):
                continue
            hashes = min(CHUNK_HASH_BYTES * len(items[cand.item_id].versions[version - 1].chunks),
                         link.capacity - s.position)
            s.position += hashes
            if c.kind == "pass":
                self.overhead += hashes
            end = link.time_for(s.position + cand.remaining)
            s.flow = (cand, version, missing, resumed, now)
            self.incoming[c.dst].add(cand.item_id)
            return link.end if end is None else end
        return None

    def _intact(self, node: str, chunk: int) -> bool:
        """Did this chunk pass its hash check? The nth try of a chunk at a node goes the same
        way for every method, so no method is luckier than another."""
        self.tries[node, chunk] += 1
        name = f"{self.cfg.seed}:{node}:{chunk}:{self.tries[node, chunk]}".encode()
        roll = int.from_bytes(hashlib.blake2b(name, digest_size=8).digest(), "big") / 2 ** 64
        return roll >= self.cfg.damaged_chunk_prob

    def _finish_flow(self, s: _Session, now: float):
        cand, version, missing, resumed, began = s.flow
        s.flow = None
        c = s.contact
        moved = min(cand.remaining, c.link.capacity - s.position)
        s.position += moved
        done = moved >= cand.remaining
        chunks = len(missing) if done else int(moved // self.cfg.chunk_bytes)
        if not done and not self.cfg.resume:
            chunks = 0                                # an unfinished file is thrown away
        good = missing[:chunks]
        if self.cfg.damaged_chunk_prob:
            good = [x for x in good if self._intact(c.dst, x)]
            if len(good) < chunks and not self.cfg.resume:
                good = []                             # it only checks, and only keeps, whole files
        damaged = len(good) < chunks
        if c.kind == "pass":
            self.sent += moved
            self.wasted += moved - len(good) * self.cfg.chunk_bytes
        self.incoming[c.dst].discard(cand.item_id)
        if s.offers is not None and not damaged:      # damaged pieces may be sent again at once
            s.offers.pop(cand.item_id, None)
        item = self.world.items[cand.item_id]
        finished = False
        if good:
            self.catalogue[c.dst][item.id] = version
            finished = self.store[c.dst].add(item, version, good)
            for other in self.open[c.dst]:            # the receiving node now has more to pass on
                other.offers = None
                if other.flow is None:
                    self._push(now, "wake", other)
        if finished and c.kind == "pass":
            self.seen[c.dst][item.id] = version
        for d in self.deliveries.get((c.dst, item.id), ()) if finished else ():
            if d.version <= version and d.at is None:
                d.at = now                            # a newer version also satisfies older ones
        self.flows.append(Flow(c.kind, c.src, c.dst, item.id, item.cls, version,
                               began, now, int(moved), finished, resumed))


def simulate(world: World, scheduler=None, **changes) -> Result:
    """Run one protocol variant on a fixed world.

    `changes` overrides protocol settings (policy, resume, delta, bus_storage_mb).
    `scheduler` passes a scheduling function directly, for tuning.
    """
    return Engine(world, replace(world.cfg, **changes), scheduler).run()
