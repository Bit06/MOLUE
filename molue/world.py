"""The physical world: the road, the bus, roadside receivers, schools and content.

    Oshodi depot --load--> bus --pass--> receiver --relay--> school --relay--> school

The bus never leaves the highway. It hands files to receivers as it stops beside them or
drives past, and fixed wireless links carry the files on to schools.

Everything random is drawn here, before any protocol runs. Each scheduler therefore faces
exactly the same trips, signal and files, and differences come only from the protocol.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .config import DAY, HOUR, MB, Config
from .radio import Link, constant_link, goodput_bps, snr_db

DEPOT, BUS = "depot", "bus"


class Road:
    """The real Oshodi to Ogbomoso road, measured in metres from Oshodi."""

    def __init__(self, path=Path(__file__).resolve().parents[1] / "data" / "road.json"):
        self.lon_lat = np.array(json.loads(path.read_text(encoding="utf-8"))["lon_lat"])
        rad = np.radians(self.lon_lat)
        dlon, dlat = np.diff(rad[:, 0]), np.diff(rad[:, 1])
        a = (np.sin(dlat / 2) ** 2
             + np.cos(rad[:-1, 1]) * np.cos(rad[1:, 1]) * np.sin(dlon / 2) ** 2)
        step = 2 * 6_371_000 * np.arcsin(np.sqrt(a))
        self.at = np.concatenate([[0.0], np.cumsum(step)])
        self.length = float(self.at[-1])

    def position(self, metres):
        """(lon, lat) at a distance along the road."""
        return (np.interp(metres, self.at, self.lon_lat[:, 0]),
                np.interp(metres, self.at, self.lon_lat[:, 1]))


@dataclass(frozen=True)
class Receiver:
    id: str
    chainage_m: float      # distance along the road from Oshodi
    offset_m: float        # distance from the road to the pole
    at_stop: bool


@dataclass(frozen=True)
class School:
    """Schools are invented. Real ones are deliberately not named or located."""
    id: str
    parent: str            # the receiver or school that feeds it
    receiver: str
    bearing_deg: float
    distance_km: float     # from its parent
    link_mbps: float
    levels: frozenset[int]


@dataclass(frozen=True)
class Version:
    number: int
    published: float
    deadline: float
    chunks: frozenset[int]   # globally unique chunk ids; updates share unchanged ones
    size: int


@dataclass
class Item:
    id: str
    cls: str
    weight: float
    level: int | None        # None means every school needs it
    versions: list[Version] = field(default_factory=list)

    def wanted_by(self, school: School) -> bool:
        return self.level is None or self.level in school.levels


@dataclass(frozen=True)
class Contact:
    """A window in which `src` can send to `dst`."""
    kind: str                # "load", "pass" or "relay"
    src: str
    dst: str
    link: Link
    stopped: bool = True


@dataclass(frozen=True)
class Pass:
    """The bus going by one receiver: when, for how long it stops, and how fast it travels."""
    receiver: str
    arrive: float
    dwell: float
    speed: float


@dataclass
class World:
    cfg: Config
    receivers: list[Receiver]
    schools: list[School]
    contacts: list[Contact]
    passes: list[Pass]
    items: dict[str, Item]
    horizon: float
    track: list[tuple[float, float]] = field(default_factory=list)  # (time, metres along road)
    lost_days: list[int] = field(default_factory=list)
    spare_days: list[int] = field(default_factory=list)
    halfway_days: list[int] = field(default_factory=list)
    wipes: list[tuple[float, str]] = field(default_factory=list)    # (time, receiver stolen)


def stop_distance(t, arrive: float, dwell: float, speed: float, accel: float):
    """Metres along the road between the bus and the stop, at time(s) t."""
    t = np.asarray(t, float)
    if dwell <= 0:                                  # drives straight past
        return speed * np.abs(t - arrive)
    gap = np.maximum(np.maximum(arrive - t, t - (arrive + dwell)), 0.0)
    ramp = speed / accel
    return np.where(gap < ramp, 0.5 * accel * gap ** 2,
                    speed ** 2 / (2 * accel) + speed * (gap - ramp))


def make_link(p: Pass, site: Receiver, cfg: Config, rng) -> Link | None:
    """Second-by-second signal as the bus approaches, stops and leaves."""
    r = cfg.radio
    t = np.arange(p.arrive - 120.0, p.arrive + p.dwell + 121.0)
    road = stop_distance(t[:-1] + 0.5, p.arrive, p.dwell, p.speed, cfg.accel)
    noise = np.empty(len(t) - 1)
    x = rng.normal(0, r.shadow_fast_db)
    steps = rng.normal(0, r.shadow_fast_db * np.sqrt(1 - r.shadow_corr ** 2), len(noise))
    for i, step in enumerate(steps):
        x = r.shadow_corr * x + step
        noise[i] = x
    snr = snr_db(np.hypot(road, site.offset_m), r) + rng.normal(0, r.shadow_pass_db) + noise
    setup = rng.uniform(*r.associate_s)
    usable = np.flatnonzero(snr >= r.connect_snr_db)
    if len(usable) == 0:
        return None
    first = usable[0] + int(np.ceil(setup))
    alive = np.flatnonzero(goodput_bps(snr, r) > 0)
    last = alive[-1]
    if first > last:
        return None
    return Link(t[first:last + 2], goodput_bps(snr[first:last + 1], r))


def _build_sites(cfg: Config, rng, road: Road):
    """Receivers spread along the rural stretch, each feeding a small tree of schools."""
    n, gap = cfg.receivers, cfg.receiver_gap_km * 1000
    start, end = cfg.rural_from_km * 1000, road.length - 3000
    slack = end - start - gap * (n - 1)
    if slack < 0:
        raise ValueError("too many receivers for this stretch of road")
    at = start + np.sort(rng.uniform(0, slack, n)) + gap * np.arange(n)
    receivers, schools = [], []
    for i, metres in enumerate(at, 1):
        r = Receiver(f"receiver-{i}", float(metres), float(rng.uniform(*cfg.pole_offset_m)),
                     bool(rng.random() < cfg.bus_stop_share))
        receivers.append(r)
        here: list[str] = []
        lo, hi = cfg.schools_per_receiver
        for k in range(int(rng.integers(lo, hi + 1))):
            parent = r.id
            if here and rng.random() < cfg.second_hop_prob:
                parent = here[int(rng.integers(len(here)))]
            levels = frozenset(rng.choice(3, size=int(rng.integers(1, 4)), replace=False).tolist())
            s = School(f"school-{i}{chr(97 + k)}", parent, r.id, float(rng.uniform(0, 360)),
                       float(rng.uniform(*cfg.school_km)), float(rng.uniform(*cfg.relay_mbps)), levels)
            schools.append(s)
            here.append(s.id)
    return receivers, schools


def _build_movement(cfg: Config, rng, trouble, road: Road, receivers):
    """The bus, day by day.

    A hold-up or a breakdown beside a receiver would in reality lengthen that window. Here it
    does not, which errs on the side of too little Wi-Fi.
    """
    contacts, passes, track, lost, spare, halfway = [], [], [], [], [], []
    mu = np.log(cfg.dwell_mean_s) - cfg.dwell_sigma ** 2 / 2
    at_oshodi = True
    for day in range(cfg.days):
        # Draw the whole day even if it is lost, so changing the breakdown rate
        # does not reshuffle every later day.
        luck = rng.random()
        draws = {d: [(rng.normal(), rng.normal(), rng.random(), rng.lognormal(mu, cfg.dwell_sigma),
                      rng.integers(2 ** 31)) for _ in range(len(receivers) + 1)] for d in (1, -1)}
        dies, dies_at = trouble.random() < cfg.halfway_prob, trouble.uniform(0, 2 * road.length)
        jams = {d: (trouble.random() < cfg.jam_prob, trouble.uniform(0, road.length),
                    trouble.uniform(*cfg.jam_h) * HOUR) for d in (1, -1)}
        if luck < cfg.breakdown_prob * (1 - cfg.spare_cover):
            lost.append(day)
            continue
        now = day * DAY + cfg.leave_h * HOUR
        if luck < cfg.breakdown_prob:
            spare.append(day)
            now += cfg.spare_delay_h * HOUR
        directions = (1, -1) if cfg.same_day_return else ((1,) if at_oshodi else (-1,))

        def drive(now, at, to, speed, direction):
            """Go from `at` to `to`. Returns the time, and whether the bus got there."""
            stuck, jam_at, wait = jams[direction]
            lo, hi = min(at, to), max(at, to)
            gone = dies_at if direction == 1 else 2 * road.length - dies_at
            broke = dies and (dies_at < road.length) == (direction == 1) and lo <= gone < hi
            goal = gone if broke else to
            if stuck and min(at, goal) <= jam_at < max(at, goal):
                now += abs(jam_at - at) / speed
                track.append((now, jam_at))
                now += wait
                track.append((now, jam_at))
                at = jam_at
            return now + abs(goal - at) / speed, not broke

        running = True
        for direction in directions:
            if not running:
                break
            if direction == 1:
                contacts.append(Contact("load", DEPOT, BUS, constant_link(
                    now - cfg.load_s, cfg.load_s, cfg.load_mbps)))
            order = receivers if direction == 1 else receivers[::-1]
            at, end = (0.0, road.length) if direction == 1 else (road.length, 0.0)
            track.append((now, at))
            for r, (v1, v2, p, dwell, sub) in zip(order, draws[direction]):
                travel = float(np.clip(cfg.travel_mps + cfg.travel_sigma * v1, 8, 25))
                speed = float(np.clip(cfg.pass_mps + cfg.pass_sigma * v2, 5, 30))
                now, running = drive(now, at, r.chainage_m, travel, direction)
                if not running:
                    break
                stops = r.at_stop and p >= cfg.skip_stop_prob
                trip = Pass(r.id, now, float(dwell) if stops else 0.0, speed)
                passes.append(trip)
                link = make_link(trip, r, cfg, np.random.default_rng(int(sub)))
                if link is not None:
                    contacts.append(Contact("pass", BUS, r.id, link, stops))
                track.append((now, r.chainage_m))
                now += trip.dwell
                if stops:
                    track.append((now, r.chainage_m))
                at = r.chainage_m
            if running:
                now, running = drive(now, at, end, cfg.travel_mps, direction)
            if not running:                            # towed home overnight, files still on board
                halfway.append(day)
                track.append((now, dies_at if direction == 1 else 2 * road.length - dies_at))
                at_oshodi = True
                break
            track.append((now, end))
            at_oshodi = direction == -1
            now += cfg.turnaround_s
    return contacts, passes, track, lost, spare, halfway


def _receiver_trouble(cfg: Config, rng, receivers, contacts):
    """Take away the windows of receivers that are dead or stolen, and list the thefts."""
    down = {(day, r.id) for day in range(cfg.days) for r in receivers if rng.random() < cfg.receiver_down_prob}
    order, days = rng.permutation(len(receivers)), rng.integers(2, max(3, cfg.days - 3), len(receivers))
    # Thieves come at 04:00, when no window is open.
    stolen = {receivers[i].id: (int(days[i]) * DAY + 4 * HOUR) for i in order[:cfg.receivers_stolen]}

    def works(c):
        for node in (c.src, c.dst):
            gone = stolen.get(node)
            if (int(c.link.start // DAY), node) in down:
                return False
            if gone is not None and c.link.end > gone and c.link.start < gone + cfg.replace_days * DAY:
                return False
        return True
    return [c for c in contacts if works(c)], sorted((t, r) for r, t in stolen.items())


def _build_relays(cfg: Config, rng, schools):
    """Daily windows on the fixed links. A sender shares its radio equally among its children."""
    children: dict[str, int] = {}
    for s in schools:
        children[s.parent] = children.get(s.parent, 0) + 1
    contacts = []
    on, off = cfg.power_h
    for day in range(cfg.days):
        for s in schools:
            if rng.random() >= cfg.relay_outage_prob:
                contacts.append(Contact("relay", s.parent, s.id, constant_link(
                    day * DAY + on * HOUR, (off - on) * HOUR, s.link_mbps / children[s.parent])))
    return contacts


def _build_content(cfg: Config, rng) -> dict[str, Item]:
    items: dict[str, Item] = {}
    next_chunk = 0

    def fresh(n):
        nonlocal next_chunk
        ids = range(next_chunk, next_chunk + n)
        next_chunk += n
        return ids

    def office_hours(day):
        return day * DAY + rng.uniform(8, 17) * HOUR

    pending = []
    for day in range(cfg.days):
        for c in cfg.classes:
            for _ in range(rng.poisson(c.per_day * cfg.load)):
                pending.append((office_hours(day), c))
    pending.sort(key=lambda p: p[0])
    updates = sorted(office_hours(d) for d in range(cfg.days)
                     for _ in range(rng.poisson(cfg.updates_per_day * cfg.load)))
    by_name = {c.name: c for c in cfg.classes}
    live: list[Item] = []

    def publish(t, c):
        size = max(50_000, c.median_mb * MB * rng.lognormal(0, c.sigma))
        n = max(1, int(round(size / cfg.chunk_bytes)))
        level = None if rng.random() < 0.25 else int(rng.integers(3))
        it = Item(f"{c.name}-{len(items):03d}", c.name, c.weight, level)
        it.versions.append(Version(1, t, t + c.deadline_h * HOUR,
                                   frozenset(fresh(n)), n * cfg.chunk_bytes))
        items[it.id] = it
        live.append(it)

    def update(t):
        recent = live[-40:]
        if not recent:
            return
        it = recent[int(rng.integers(len(recent)))]
        c, old = by_name[it.cls], it.versions[-1]
        n = len(old.chunks)
        k = min(n, max(1, int(round(rng.uniform(*c.change) * n))))
        keep = rng.permutation(sorted(old.chunks))[k:].tolist()
        it.versions.append(Version(old.number + 1, t, t + c.deadline_h * HOUR,
                                   frozenset(keep) | frozenset(fresh(k)), old.size))

    while pending or updates:
        if pending and (not updates or pending[0][0] <= updates[0]):
            publish(*pending.pop(0))
        else:
            update(updates.pop(0))
    return items


def build_world(cfg: Config) -> World:
    # Separate streams: changing the workload does not change the trips, or vice versa.
    geo, move, content, relay = (np.random.default_rng([cfg.seed, k]) for k in range(4))
    road = Road()
    receivers, schools = _build_sites(cfg, geo, road)
    # Trouble has its own two streams too, so switching it on leaves everything else as it was.
    trip_trouble, site_trouble = (np.random.default_rng([cfg.seed, k]) for k in (4, 5))
    contacts, passes, track, lost, spare, halfway = _build_movement(cfg, move, trip_trouble, road, receivers)
    contacts += _build_relays(cfg, relay, schools)
    contacts, wipes = _receiver_trouble(cfg, site_trouble, receivers, contacts)
    contacts.sort(key=lambda c: (c.link.start, c.kind, c.dst))
    return World(cfg, receivers, schools, contacts, passes, _build_content(cfg, content),
                 cfg.days * DAY, track, lost, spare, halfway, wipes)
