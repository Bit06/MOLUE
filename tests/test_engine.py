"""Checks against answers worked out by hand, plus rules that must always hold."""
from collections import defaultdict

import numpy as np
import pytest

from molue.config import DAY, FIRST_DESIGN, HOUR, Config
from molue.engine import CHUNK_HASH_BYTES, ITEM_SUMMARY_BYTES, simulate
from molue.metrics import score
from molue.policies import Candidate, LinkView, Molue, edf, fifo, priority
from molue.radio import Link, constant_link, goodput_bps, snr_db
from molue.world import (Contact, Item, Receiver, Road, School, Version, World, build_world,
                         stop_distance)

CHUNK = 1_000_000
CFG = Config(chunk_bytes=CHUNK)
ALL = frozenset({0, 1, 2})


def make_item(name, mb, cls="core", deadline=1e6, weight=1.0, base=0, level=None):
    v = Version(1, 0.0, deadline, frozenset(range(base, base + mb)), mb * CHUNK)
    return Item(name, cls, weight, level, [v])


def school(sid, parent, levels=ALL):
    return School(sid, parent, "receiver-1", 0.0, 1.0, 8.0, levels)


def make_world(items, passes, relays=None, schools=None):
    """One receiver. The bus loads for a long time, then passes at each (start, seconds, mbps)."""
    schools = schools or [school("school-1a", "receiver-1")]
    relays = relays if relays is not None else [("receiver-1", "school-1a", 5500, 500_000, 8)]
    contacts = [Contact("load", "depot", "bus", constant_link(10, 5000, 1000))]
    contacts += [Contact("pass", "bus", "receiver-1", constant_link(*w)) for w in passes]
    contacts += [Contact("relay", a, b, constant_link(*w)) for a, b, *w in relays]
    return World(CFG, [Receiver("receiver-1", 1000.0, 20.0, True)], schools, contacts, [],
                 {i.id: i for i in items}, 1e6)


def delivered_at(result, item, sid="school-1a"):
    return next(d.at for d in result.deliveries if d.item == item and d.school == sid)


def received_at(result, node, item):
    return next((f.end for f in result.flows if f.dst == node and f.item == item and f.finished), None)


def test_transfer_time_matches_hand_calculation():
    # 10 MB at 8 Mbps is exactly 10 s, plus one manifest line and ten chunk hashes.
    # The relay runs at the same rate and starts the moment the receiver has the file.
    r = simulate(make_world([make_item("a", 10)], [(6000, 60, 8)]))
    hashes, line = 10 * CHUNK_HASH_BYTES / 1e6, ITEM_SUMMARY_BYTES / 1e6
    assert received_at(r, "receiver-1", "a") == pytest.approx(6010 + line + hashes)
    assert delivered_at(r, "a") == pytest.approx(6020 + line + 2 * hashes)


def test_huge_file_cannot_cross_a_one_second_pass():
    r = simulate(make_world([make_item("big", 500)], [(6000, 1, 1)]))
    assert delivered_at(r, "big") is None


def test_resume_finishes_across_passes_and_restarting_never_does():
    # 8 Mbps for 15 s carries 15 MB. A 40 MB file needs three passes.
    w = make_world([make_item("a", 40)], [(6000 + i * 1000, 15, 8) for i in range(6)])
    assert 8000 < received_at(simulate(w, resume=True), "receiver-1", "a") < 8015
    assert delivered_at(simulate(w, resume=False), "a") is None


def test_receiver_can_start_relaying_a_file_it_only_partly_holds():
    w = make_world([make_item("a", 40)], [(6000 + i * 1000, 15, 8) for i in range(3)])
    relayed = [f for f in simulate(w).flows if f.kind == "relay"]
    assert relayed[0].end < 7000 and not relayed[0].finished
    assert relayed[-1].finished


def test_schools_receive_only_while_they_have_power():
    late = [("receiver-1", "school-1a", 50_000, 10_000, 8)]
    r = simulate(make_world([make_item("a", 10)], [(6000, 60, 8)], late))
    assert received_at(r, "receiver-1", "a") < 6020
    assert 50_010 <= delivered_at(r, "a") < 50_011


def test_file_reaches_a_school_two_hops_from_the_road():
    schools = [school("school-1a", "receiver-1", frozenset({0})),
               school("school-1b", "school-1a", frozenset({1}))]
    relays = [("receiver-1", "school-1a", 5500, 5e5, 8), ("school-1a", "school-1b", 5500, 5e5, 8)]
    # Only the far school wants this file. The near one must still carry it.
    r = simulate(make_world([make_item("a", 10, level=1)], [(6000, 60, 8)], relays, schools))
    assert [d.school for d in r.deliveries] == ["school-1b"]
    assert delivered_at(r, "a", "school-1b") == pytest.approx(6030, abs=0.1)


def test_unwanted_files_are_never_loaded():
    schools = [school("school-1a", "receiver-1", frozenset({0}))]
    r = simulate(make_world([make_item("a", 10, level=2)], [(6000, 60, 8)], schools=schools))
    assert r.flows == []


def test_delta_sends_only_changed_chunks():
    it = make_item("a", 20)
    old = it.versions[0]
    new = (old.chunks - {0, 1}) | {1000, 1001}
    it.versions.append(Version(2, 7500.0, 1e6, frozenset(new), old.size))
    w = make_world([it], [(6000, 60, 8), (12000, 60, 8)])
    w.contacts.append(Contact("load", "depot", "bus", constant_link(8000, 1000, 1000)))

    def second(delta, dst):
        return [f.bytes for f in simulate(w, delta=delta).flows if f.dst == dst and f.version == 2]

    for node in ("bus", "receiver-1", "school-1a"):     # the saving applies on every hop
        assert second(True, node) == [2 * CHUNK]
        assert second(False, node) == [20 * CHUNK]


def test_every_scheduler_sees_the_same_world():
    a, b = build_world(Config(seed=5, days=3)), build_world(Config(seed=5, days=3, policy="fifo"))
    assert [c.link.cum for c in a.contacts] == [c.link.cum for c in b.contacts]
    assert a.items == b.items


@pytest.mark.parametrize("policy", ["fifo", "priority", "edf", "smallest", "density", "molue"])
@pytest.mark.parametrize("resume", [True, False])
@pytest.mark.parametrize("delta", [True, False])
def test_invariants(policy, resume, delta):
    w = build_world(Config(seed=3, days=5, load=2))
    r = simulate(w, policy=policy, resume=resume, delta=delta)
    assert r.bytes_sent + r.overhead <= r.capacity + 1
    assert 0 <= r.bytes_wasted <= r.bytes_sent
    assert any(d.at for d in r.deliveries)
    for d in r.deliveries:
        assert d.at is None or d.at > d.published       # nothing arrives before it exists
    links, flows = defaultdict(list), defaultdict(list)
    for c in w.contacts:
        links[c.src, c.dst].append(c.link)
    for f in r.flows:
        flows[f.src, f.dst].append(f)
    for edge, fs in flows.items():
        for a, b in zip(fs, fs[1:]):                    # one link carries one file at a time
            assert b.start >= a.end - 1e-6
        for f in fs:                                    # bytes only move inside a real window
            link = next(x for x in links[edge] if x.start <= f.start <= x.end)
            assert f.end <= link.end
            assert f.bytes <= link.bytes_by(f.end) - link.bytes_by(f.start) + 1
    # Nothing reaches a school before its parent holds at least part of that version.
    first = {}
    for f in sorted(r.flows, key=lambda f: f.end):
        if f.src != "depot" and f.bytes:
            assert (f.src, f.item, f.version) in first
            assert first[f.src, f.item, f.version] <= f.start + 1e-6
        first.setdefault((f.dst, f.item, f.version), f.end)


def test_same_seed_gives_same_result():
    runs = [score(simulate(build_world(Config(seed=9, days=6))), 6 * DAY) for _ in range(2)]
    assert repr(runs[0]) == repr(runs[1])


def test_there_is_one_bus_and_it_moves_continuously():
    w = build_world(Config(seed=1))
    for (t0, m0), (t1, m1) in zip(w.track, w.track[1:]):
        assert t1 >= t0
        assert abs(m1 - m0) <= 25 * (t1 - t0) + 1e-6    # never faster than 90 km/h
    windows = sorted((c.link.start, c.link.end) for c in w.contacts if c.kind == "pass")
    assert all(b[0] > a[1] for a, b in zip(windows, windows[1:]))   # one receiver at a time


def test_breakdown_removes_that_day_and_changes_no_other():
    good = build_world(Config(seed=4, breakdown_prob=0.0))
    bad = build_world(Config(seed=4, breakdown_prob=0.3, spare_cover=0.0))
    assert bad.lost_days and not good.lost_days
    days = {int(p.arrive // DAY) for p in bad.passes}
    assert not days & set(bad.lost_days)
    assert bad.passes == [p for p in good.passes if int(p.arrive // DAY) not in bad.lost_days]


def test_spare_bus_leaves_late_instead_of_losing_the_day():
    good = build_world(Config(seed=4, breakdown_prob=0.0))
    spare = build_world(Config(seed=4, breakdown_prob=0.3, spare_cover=1.0))
    assert spare.spare_days and not spare.lost_days
    late = Config().spare_delay_h * HOUR
    for a, b in zip(good.passes, spare.passes, strict=True):
        delayed = int(a.arrive // DAY) in spare.spare_days
        assert b.arrive == pytest.approx(a.arrive + (late if delayed else 0))


def test_spare_bus_reduces_lost_days_but_not_to_zero():
    def lost(cover):
        return sum(len(build_world(Config(seed=s, breakdown_prob=0.3, spare_cover=cover)).lost_days)
                   for s in range(6))
    assert lost(0.0) > lost(0.75) > 0


def test_first_design_differs_only_in_the_four_stated_changes():
    a, b = Config(), Config(**FIRST_DESIGN)
    changed = {f for f in vars(a) if getattr(a, f) != getattr(b, f)}
    assert changed == {"bus_stop_share", "spare_cover", "classes"}
    diff = [(x.name, f) for x, y in zip(a.classes, b.classes) for f in vars(x) if getattr(x, f) != getattr(y, f)]
    assert diff == [("exam", "deadline_h"), ("enrichment", "median_mb")]


def test_alternate_day_bus_goes_up_then_back():
    w = build_world(Config(seed=4, breakdown_prob=0.0, same_day_return=False))
    loads = [int(c.link.start // DAY) for c in w.contacts if c.kind == "load"]
    assert loads == list(range(0, w.cfg.days, 2))


def test_faster_buses_deliver_less():
    def value(speed):
        return np.mean([score(simulate(build_world(Config(
            seed=s, days=8, pass_mps=speed, bus_stop_share=0.0, breakdown_prob=0.0)),
            policy="fifo"), 8 * DAY)["value"] for s in range(3)])
    assert value(8) > value(16) > value(28)


def test_bus_storage_limit_is_respected():
    w = build_world(Config(seed=2, days=8))
    assert 0 < simulate(w, bus_storage_mb=400.0).bytes_sent < simulate(w).bytes_sent


def test_link_inverts_its_own_capacity_curve():
    link = Link([0, 1, 2, 3, 4], [8e6, 0, 16e6, 8e6])   # 1 MB, stall, 2 MB, 1 MB
    assert link.capacity == 4e6
    assert link.time_for(1e6) == 1.0
    assert link.time_for(2e6) == 2.5                    # waits out the stall
    assert link.time_for(4e6) == 4.0
    assert link.time_for(4e6 + 1) is None


def test_radio_gets_worse_with_distance():
    r = CFG.radio
    rate = goodput_bps(snr_db(np.arange(1, 1500), r), r)
    assert (np.diff(rate) <= 0).all() and rate[0] > 30e6 and rate[-1] == 0
    assert snr_db(1.0, r) == pytest.approx(20 + 12 - 40 + 94)


def test_bus_kinematics():
    # 10 m/s at 1 m/s^2: 10 s and 50 m to stop. 15 s before arrival it is 50 + 5*10 m out.
    assert stop_distance(85.0, 100, 30, 10, 1.0) == pytest.approx(100)
    assert stop_distance(110.0, 100, 30, 10, 1.0) == 0
    assert stop_distance(135.0, 100, 30, 10, 1.0) == pytest.approx(12.5)
    assert stop_distance(105.0, 100, 0, 10, 1.0) == pytest.approx(50)


def test_road_is_the_real_one():
    road = Road()
    assert 225_000 < road.length < 240_000              # routing service says 232 km
    lon, lat = road.position(0)
    assert (lon, lat) == pytest.approx((3.349, 6.557), abs=0.01)         # Oshodi
    assert road.position(road.length) == pytest.approx((4.25, 8.133), abs=0.01)  # Ogbomoso


def test_scheduler_orderings():
    v = LinkView(0.0, 0.0, True, [100e6] * 5, 3600.0)
    exam = Candidate("exam", "exam", 10, 50, 7200, 3_000_000, 1)
    note = Candidate("note", "core", 3, 10, 1e5, 2_000_000, 1)
    late = Candidate("late", "core", 3, 0, -5, 2_000_000, 1)
    order = lambda p: [c.item_id for c in sorted([exam, note, late], key=lambda c: p(c, v))]
    assert order(fifo) == ["late", "note", "exam"]
    assert order(priority) == ["exam", "late", "note"]
    assert order(edf) == ["exam", "note", "late"]
    assert order(Molue())[0] == "exam"


def test_scheduler_never_sees_how_long_the_pass_will_last():
    # Same past, different true window: the first file chosen must be the same.
    items = [make_item("a", 30, "exam", weight=10), make_item("b", 5, base=100),
             make_item("c", 80, base=200)]
    picks = {next(f.item for f in simulate(make_world(items, [(6000, s, 8)])).flows
                  if f.kind == "pass") for s in (5, 50, 500)}
    assert len(picks) == 1
