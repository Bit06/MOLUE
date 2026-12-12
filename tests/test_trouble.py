"""Things going wrong: each problem does what it says, and only that."""
import pytest

from molue.config import DAY, HOUR, Config
from molue.engine import Engine, simulate
from molue.metrics import score
from molue.world import build_world
from test_engine import CHUNK, delivered_at, make_item, make_world, received_at

CALM = dict(breakdown_prob=0.0)


def world(seed=4, **changes):
    return build_world(Config(seed=seed, **{**CALM, **changes}))


def by_day(passes):
    days = {}
    for p in passes:
        days.setdefault(int(p.arrive // DAY), []).append(p)
    return days


def test_bus_dying_halfway_keeps_the_first_part_of_the_day_and_no_other_day_changes():
    good, bad = world(), world(halfway_prob=0.4)
    assert bad.halfway_days and not good.halfway_days
    before, after = by_day(good.passes), by_day(bad.passes)
    for day, passes in before.items():
        got = after.get(day, [])
        assert got == passes[:len(got)]
        assert (len(got) == len(passes)) or day in bad.halfway_days
    assert any(0 < len(after.get(d, [])) < len(before[d]) for d in bad.halfway_days)


def test_halfway_breakdown_works_when_the_bus_returns_next_day():
    w = world(halfway_prob=0.4, same_day_return=False)
    assert w.halfway_days
    assert all(a[0] <= b[0] for a, b in zip(w.track, w.track[1:]))


def test_files_on_the_bus_survive_a_halfway_breakdown():
    # The bus only meets the receiver on the second trip. Nothing was lost in between.
    r = simulate(make_world([make_item("a", 10)], [(2 * DAY, 60, 8)]))
    assert received_at(r, "receiver-1", "a") == pytest.approx(2 * DAY + 10, abs=0.1)


def test_hold_up_only_ever_delays_and_days_never_overlap():
    for same_day in (True, False):
        good = world(same_day_return=same_day)
        bad = world(jam_prob=1.0, jam_h=(5.0, 5.0), spare_cover=1.0, same_day_return=same_day)
        late = [b.arrive - a.arrive for a, b in zip(good.passes, bad.passes, strict=True)]
        assert all(any(abs(x - n * 5 * HOUR) < 1 for n in (0, 1, 2)) for x in late)
        assert max(late) > 4 * HOUR
        assert all(a[0] <= b[0] for a, b in zip(bad.track, bad.track[1:]))


def test_dead_receiver_has_no_windows_that_day():
    good, bad = world(), world(receiver_down_prob=0.3)
    key = lambda c: (c.kind, c.src, c.dst, c.link.start)
    kept = {key(c) for c in bad.contacts}
    ids = {r.id for r in bad.receivers}
    state = {}
    for c in good.contacts:
        for node in {c.src, c.dst} & ids:
            state.setdefault((node, int(c.link.start // DAY)), set()).add(key(c) in kept)
    assert kept <= {key(c) for c in good.contacts}
    assert all(len(s) == 1 for s in state.values())     # all of its windows that day, or none
    assert {False} in state.values() and {True} in state.values()


def test_stolen_receiver_goes_quiet_for_a_week_and_comes_back():
    w = world(receivers_stolen=1)
    (at, name), = w.wipes
    starts = [c.link.start for c in w.contacts if name in (c.src, c.dst)]
    assert starts and not any(at <= t < at + 7 * DAY for t in starts)
    assert any(t < at for t in starts)


def test_replacement_receiver_starts_empty_and_is_filled_again():
    w = make_world([make_item("a", 10)], [(6000, 60, 8), (9000, 60, 8)], relays=[("receiver-1", "school-1a", 9500, 60, 8)])
    w.wipes = [(7000.0, "receiver-1")]
    r = simulate(w)
    assert [f.bytes for f in r.flows if f.kind == "pass"] == [10 * CHUNK] * 2
    assert delivered_at(r, "a") == pytest.approx(9510, abs=0.1)


def test_damaged_pieces_are_never_stored_and_are_sent_again():
    w = make_world([make_item("a", 40)], [(6000, 600, 8)])
    r = simulate(w, damaged_chunk_prob=0.2)
    sent = [f for f in r.flows if f.kind == "pass"]
    assert sum(f.bytes for f in sent) > 40 * CHUNK and r.bytes_wasted > 0
    assert sum(f.bytes for f in sent) - r.bytes_wasted == pytest.approx(40 * CHUNK)
    assert delivered_at(r, "a") is not None


def test_damage_happens_at_the_stated_rate():
    for p in (0.001, 0.01, 0.2):
        e = Engine(make_world([make_item("a", 1)], []), Config(damaged_chunk_prob=p))
        bad = sum(not e._intact("bus", i) for i in range(50_000)) / 50_000
        assert bad == pytest.approx(p, rel=0.35)


def test_if_every_piece_is_damaged_nothing_is_ever_accepted():
    w = make_world([make_item("a", 4)], [(6000, 60, 8)])
    for resume in (True, False):
        e = Engine(w, Config(chunk_bytes=CHUNK, damaged_chunk_prob=1.0, resume=resume))
        # The depot link is very fast, so this also checks that retrying for ever still ends.
        r = e.run()
        assert not any(s.complete or any(s.chunks.values()) for s in e.store.values())
        assert all(d.at is None for d in r.deliveries)


def test_trouble_switched_off_changes_nothing_and_everything_at_once_still_runs():
    assert world().wipes == [] and world().halfway_days == []
    bad = dict(halfway_prob=0.2, jam_prob=0.4, receiver_down_prob=0.2, receivers_stolen=3, damaged_chunk_prob=0.01)
    good, worse = (score(simulate(world(days=12, **c)), 12 * DAY)["value"] for c in ({}, bad))
    assert 0 < worse < good


@pytest.mark.parametrize("policy", ["fifo", "priority", "molue"])
@pytest.mark.parametrize("resume", [True, False])
def test_physical_rules_hold_with_everything_wrong_at_once(policy, resume):
    w = world(seed=3, days=12, halfway_prob=0.3, jam_prob=0.4, receiver_down_prob=0.2, receivers_stolen=3,
              damaged_chunk_prob=0.02, signature_bytes=64)
    r = simulate(w, policy=policy, resume=resume)
    assert r.bytes_sent + r.overhead <= r.capacity + 1
    assert 0 <= r.bytes_wasted <= r.bytes_sent
    assert any(d.at for d in r.deliveries)
    assert all(d.at is None or d.at > d.published for d in r.deliveries)
    links = {}
    for c in w.contacts:
        links.setdefault((c.src, c.dst), []).append(c.link)
    stolen = dict((name, at) for at, name in w.wipes)
    for f in r.flows:
        link = next(x for x in links[f.src, f.dst] if x.start <= f.start <= x.end)      # a real window
        assert f.end <= link.end
        assert f.bytes <= link.bytes_by(f.end) - link.bytes_by(f.start) + 1
        for node in (f.src, f.dst):                      # nothing moves through a stolen receiver
            if node in stolen:
                assert not stolen[node] <= f.start < stolen[node] + w.cfg.replace_days * DAY
    for (t0, m0), (t1, m1) in zip(w.track, w.track[1:]):
        towed = int(t0 // DAY) in w.halfway_days and t1 // DAY > t0 // DAY
        assert t1 >= t0 and (towed or abs(m1 - m0) <= 25 * (t1 - t0) + 1e-6)
