"""The network version: real connections between separate devices, on this computer."""
import asyncio
import hashlib
import json

import pytest

from molue.net.common import CHUNK, DONE, HELLO, MANIFEST, PIECE, REJECT, RESULT, Clock, frame, js, receive
from molue.net.local import run
from molue.net.node import Node, own_key
from molue.net.plan import canonical, make_plan, write

DAY = 86400
WITHDRAWN, WITHDRAWN_AT = "school-3b", 1.5 * DAY


@pytest.fixture(scope="module")
def short_run():
    # Three days at the quick speed. The first is skipped; receipts from the second reach Oshodi
    # on the third morning. Exam codes are sent 60 hours before each deadline, so some exams open
    # during the run and some stay sealed. One school's keys are withdrawn halfway.
    return asyncio.run(run(days=2, fast=True, port=0, until_end=True, start_in=1.5, base=23000, damage=0.01,
                           every=2.0, release_lead=60 * 3600, withdraw=[(WITHDRAWN, WITHDRAWN_AT)]))


def setup(tmp_path, **kw):
    plan, manifests, keys, oshodi = make_plan(2, 1, start_in=0, **kw)
    write(tmp_path, plan, manifests, keys, oshodi)
    return plan, manifests, oshodi


def device(name, plan, folder):
    return Node(name, plan, folder / "data", keys=own_key(folder, name))


def deliveries(plan, nodes):
    # Deliveries to the withdrawn school after its withdrawal are not expected to happen.
    expected = {(s, i, v): a for s, i, v, a in plan["expected"] if a is not None and a <= plan["end"]
                and not (s == WITHDRAWN and a >= WITHDRAWN_AT)}
    got = {(n.name, i, v): a for n in nodes.values() if n.role == "school"
           for i, vs in n.arrived.items() for v, a in vs.items()
           if not (n.name == WITHDRAWN and a >= WITHDRAWN_AT)}
    return expected, got


def test_files_reach_schools_as_the_simulator_predicts(short_run):
    plan, nodes, _ = short_run
    expected, got = deliveries(plan, nodes)
    assert expected
    # At the quick test speed Python cannot always keep up, so allow a few misses.
    assert len(set(expected) & set(got)) >= 0.8 * len(expected)
    extra = {k: round(got[k] / 86400, 3) for k in set(got) - set(expected)}
    assert not extra, extra                             # nothing the simulator thinks impossible


def test_every_piece_held_matches_its_signed_hash(short_run):
    plan, nodes, _ = short_run
    for n in nodes.values():
        if n.role in ("receiver", "school", "bus"):
            for h in n.store.held:
                assert hashlib.sha256(n.store.get(h)).hexdigest() == h


def test_damaged_pieces_are_caught_and_resent(short_run):
    plan, nodes, _ = short_run
    assert sum(n.count["damaged"] for n in nodes.values()) > 0
    assert all(n.count["errors"] == 0 for n in nodes.values())


def test_intruder_is_turned_away_at_the_door_and_its_flood_is_not_served(short_run):
    plan, nodes, _ = short_run
    bad = nodes["intruder"]
    assert bad.count["turned away"] > 0 and bad.count["accepted"] == 0
    assert bad.count["flood sent"] > 0 and bad.count["flood served"] == 0
    assert nodes["receiver-1"].count["refused at door"] >= bad.count["turned away"]
    for n in nodes.values():
        assert not any(i.startswith("exam-fake") for i in n.store.manifests)


def test_receipts_reach_oshodi_and_match_what_schools_hold(short_run):
    plan, nodes, _ = short_run
    depot = nodes["depot"]
    held = {(n.name, i, v): a for n in nodes.values() if n.role == "school"
            for i, vs in n.arrived.items() for v, a in vs.items()}
    assert depot.receipts
    for key, (school, item, version, at, learned, signature) in depot.receipts.items():
        assert signature                                  # every receipt carries the school's signature
        assert held[key] == pytest.approx(at)          # a receipt only for a real delivery, at the right time
        assert learned >= at                            # news cannot arrive before the file did
    # A delivery made at least two hours before the bus's last visit to that school's receiver
    # (before the final morning at Oshodi) has been reported by the end.
    last_load = max(c["start"] for c in plan["contacts"] if c["kind"] == "load")
    receiver = {s["id"]: s["receiver"] for s in plan["schools"]}
    last_pass = {r: max(c["start"] for c in plan["contacts"]
                        if c["kind"] == "pass" and c["dst"] == r and c["start"] < last_load) for r in set(receiver.values())}
    early = {k for k, a in held.items() if a < last_pass[receiver[k[0]]] - 7200}
    assert early and early <= set(depot.receipts)
    # Schools two hops away report through the school in between.
    far = {s["id"] for s in plan["schools"] if s["parent"] != s["receiver"]}
    assert not far or any(k[0] in far for k in depot.receipts)


def test_a_tampered_manifest_fails_the_signature_check(tmp_path):
    plan, manifests, _ = setup(tmp_path)
    node = Node("school-1a", plan, tmp_path / "data")
    m = dict(next(iter(manifests.values())))
    m.pop("ids")
    assert node.genuine(m)
    assert not node.genuine({**m, "deadline": m["deadline"] + 86400})       # a changed deadline
    assert not node.genuine({**m, "chunks": m["chunks"][:-1]})             # a piece removed


def test_receiver_keeps_good_pieces_and_names_the_bad_ones(tmp_path):
    plan, manifests, _ = setup(tmp_path)
    bus = device("bus", plan, tmp_path)
    m = dict(max(manifests.values(), key=lambda m: len(m["chunks"])))
    ids = m.pop("ids")
    from molue.net.plan import chunk_bytes

    async def go():
        node = Node("receiver-1", plan, tmp_path / "data")
        server = await asyncio.start_server(node.incoming, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        r, w = await asyncio.open_connection("127.0.0.1", port)
        w.write(frame(HELLO, js(bus.greeting("receiver-1"))))
        await receive(r)
        w.write(frame(MANIFEST, js(m)))
        for i, cid in enumerate(ids):
            data = chunk_bytes(plan["seed"], cid, plan["chunk_real"])
            if i == 1:
                data = b"x" + data[1:]
            w.write(frame(CHUNK, PIECE.pack(i) + data))
        w.write(frame(DONE, b""))
        kind, body = await receive(r)
        w.close()
        server.close()
        return node, kind, json.loads(body)

    node, kind, result = asyncio.run(go())
    assert kind == RESULT and result["bad"] == [1] and not result["whole"]
    assert sum(node.store.has(h) for h in m["chunks"]) == len(m["chunks"]) - 1


def test_a_cut_connection_keeps_what_arrived(tmp_path):
    plan, manifests, _ = setup(tmp_path)
    bus = device("bus", plan, tmp_path)
    m = dict(max(manifests.values(), key=lambda m: len(m["chunks"])))
    ids = m.pop("ids")
    from molue.net.plan import chunk_bytes

    async def go():
        node = Node("receiver-1", plan, tmp_path / "data")
        server = await asyncio.start_server(node.incoming, "127.0.0.1", 0)
        r, w = await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1])
        w.write(frame(HELLO, js(bus.greeting("receiver-1"))))
        await receive(r)
        w.write(frame(MANIFEST, js(m)))
        for i in range(3):
            w.write(frame(CHUNK, PIECE.pack(i) + chunk_bytes(plan["seed"], ids[i], plan["chunk_real"])))
        w.write(frame(CHUNK, PIECE.pack(3))[:-1])          # the bus drives away mid-piece
        await w.drain()
        w.close()
        await asyncio.sleep(0.2)
        server.close()
        return node

    node = asyncio.run(go())
    assert sum(node.store.has(h) for h in m["chunks"]) == 3
    assert any(e["what"] == "cut off" for e in node.log)


def test_clock_runs_slowly_near_receivers_and_fast_between():
    plan, *_ = make_plan(2, 1, start_in=0)
    c = Clock(plan["clock"], 1000.0)
    for real in (1000.0, 1100.5, 1234.0):
        assert c.real_at(c.now(real)) == pytest.approx(real)
    passes = [x for x in plan["contacts"] if x["kind"] == "pass" and x["start"] >= 86400]
    assert c.speed_at(passes[0]["start"] + 1) == 10 and c.speed_at(passes[0]["start"] - 1.5 * 3600) == 600


def test_receipts_must_carry_the_schools_own_signature(tmp_path):
    from molue.net.node import Node, own_key, receipt_body
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    plan, manifests, _ = setup(tmp_path)
    school = plan["schools"][0]["id"]
    me = device(school, plan, tmp_path)
    bus = Node("bus", plan, tmp_path / "data")
    sig = me.signer.sign(receipt_body(school, "exam-001", 1, 5000.0)).hex()
    forged = Ed25519PrivateKey.generate().sign(receipt_body(school, "exam-002", 1, 5000.0)).hex()
    assert bus.learn([[school, "exam-001", 1, 5000.0, sig],          # genuine
                      [school, "exam-001", 2, 5000.0, sig],          # someone changed the version
                      [school, "exam-002", 1, 5000.0, forged],       # signed with another key
                      ["school-x", "exam-001", 1, 5000.0, sig],      # a school that does not exist
                      [school, "exam-003", 1, 5000.0, ""]], "receiver-1") == 1
    assert list(bus.receipts) == [(school, "exam-001", 1)]
    assert bus.count["fake receipts"] == 4


def test_exams_are_sealed_on_the_road_and_opened_only_at_their_school(short_run):
    plan, nodes, folder = short_run
    from molue.net.plan import chunk_bytes
    depot = nodes["depot"]
    exams = [m for vs in depot.store.manifests.values() for m in vs.values() if m.get("sealed")]
    assert exams
    plain = {chunk_bytes(plan["seed"], depot.store.by_hash[h][0], plan["chunk_real"]) for m in exams for h in m["chunks"]}
    for n in nodes.values():
        if n.role in ("bus", "receiver"):
            held = [n.store.get(h) for m in exams for h in m["chunks"] if n.store.has(h)]
            assert held and not plain & set(held)            # carried, but never readable
    opened = waiting = 0
    for n in nodes.values():
        if n.role == "school":
            assert not n.count["exams not opened"]
            for item in {m["item"] for m in exams if n.store.complete(m["item"])}:
                # Open once the exam-morning code has come, and sealed until then.
                assert item in (n.opened if item in n.codes else n.waiting)
            opened += len(n.opened)
            waiting += len(n.waiting)
    assert opened and waiting


def test_a_school_cannot_open_another_schools_copy_or_swap_keys(tmp_path):
    from cryptography.exceptions import InvalidTag
    from molue.net.node import Node, own_key
    from molue.net import seal
    plan, manifests, _ = setup(tmp_path)
    m = dict(next(m for m in manifests.values() if m.get("sealed")))
    m.pop("ids"), m.pop("file_key")
    a, b = sorted(m["keys"])[:2]
    other = device(b, plan, tmp_path)
    with pytest.raises(InvalidTag):
        seal.unlock(m["keys"][a], other.opener)               # b's key does not open a's copy
    assert other.genuine(m)
    swapped = {**m, "keys": {**m["keys"], b: m["keys"][a]}}
    assert not other.genuine(swapped)                       # the locked keys are signed


def test_an_exam_waits_for_its_code_and_a_forged_code_is_refused(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    plan, manifests, oshodi = setup(tmp_path)
    m = dict(next(m for m in manifests.values() if m.get("sealed")))
    m.pop("ids"), m.pop("file_key")
    school = sorted(m["keys"])[0]
    me = device(school, plan, tmp_path)
    for i, h in enumerate(m["chunks"]):                     # the exam arrives, scrambled
        cid = manifests[f"{m['item']}/{m['version']}"]["ids"][i]
        from molue.net import seal
        from molue.net.plan import chunk_bytes
        key = bytes.fromhex(manifests[f"{m['item']}/{m['version']}"]["file_key"])
        me.store.put(h, seal.seal_piece(key, cid, chunk_bytes(plan["seed"], cid, plan["chunk_real"])))
    me.store.add_manifest(m)
    me.finished(m, "receiver-1")
    assert m["item"] in me.waiting and m["item"] not in me.opened
    real = oshodi["releases"][m["item"]]
    forged = {**real, "code": seal.format_code(seal.new_code())}
    forged["signature"] = Ed25519PrivateKey.generate().sign(
        canonical({k: forged[k] for k in ("item", "code", "at")})).hex()
    me.take_code(forged)
    assert me.count["fake codes"] == 1 and m["item"] not in me.opened
    me.take_code(real)
    assert me.opened[m["item"]] == m["version"] and not me.waiting


def test_unknown_devices_are_turned_away_and_a_failing_address_is_blocked(tmp_path):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    plan, _, _ = setup(tmp_path)
    receiver, bus = device("receiver-1", plan, tmp_path), device("bus", plan, tmp_path)
    assert receiver.genuine_greeting(bus.greeting("receiver-1"))
    assert not receiver.genuine_greeting(bus.greeting("receiver-2"))           # meant for another device
    old = {**bus.greeting("receiver-1"), "t": 0}
    assert not receiver.genuine_greeting(old)                                    # too old: a replay
    fake = {"from": "bus", "to": "receiver-1", "t": __import__("time").time()}
    fake["sig"] = Ed25519PrivateKey.generate().sign(canonical(fake)).hex()
    assert not receiver.genuine_greeting(fake)                                   # the wrong key
    for _ in range(3):
        receiver.strike("10.0.0.9")
        receiver.strike("127.0.0.1")
    assert receiver.is_blocked("10.0.0.9") and not receiver.is_blocked("127.0.0.1")


def test_withdrawn_keys_spread_and_shut_the_school_out(short_run):
    plan, nodes, _ = short_run
    depot = nodes["depot"]
    assert depot.count["codes held back"] > 0
    for n in nodes.values():
        if n.role in ("bus", "receiver"):
            assert n.withdrawn and WITHDRAWN in n.withdrawn["schools"]
    gone = nodes[WITHDRAWN]
    released = {r["item"]: r["at"] for r in depot.releases.values()}
    assert all(released[item] < WITHDRAWN_AT for item in gone.codes)            # no codes after it
    # Once the device that feeds it has the list, the school gets nothing more (one file already
    # on its way may finish).
    parent = nodes[plan_parent(plan, WITHDRAWN)]
    late = [a for vs in gone.arrived.values() for a in vs.values() if a > parent.withdrawn_since + 3600]
    assert parent.withdrawn_since is not None and not late


def test_a_bus_with_the_list_refuses_new_receipts_from_a_withdrawn_school(tmp_path):
    plan, _, oshodi = setup(tmp_path, withdraw=[("school-1a", 0.0)])
    bus, school = device("bus", plan, tmp_path), device("school-1a", plan, tmp_path)
    from molue.net.node import receipt_body
    sig = school.signer.sign(receipt_body("school-1a", "exam-001", 1, 5000.0)).hex()
    fake_list = {**oshodi["withdrawals"][0], "schools": ["school-2a"]}           # changed after signing
    bus.adopt(fake_list, "depot")
    assert bus.withdrawn is None and bus.count["fake withdrawal lists"] == 1
    bus.adopt(oshodi["withdrawals"][0], "depot")
    assert bus.learn([["school-1a", "exam-001", 1, 5000.0, sig]], "receiver-1") == 0


def plan_receiver(plan, school):
    return next(s["receiver"] for s in plan["schools"] if s["id"] == school)


def plan_parent(plan, school):
    return next(s["parent"] for s in plan["schools"] if s["id"] == school)
