"""Attacks found in the security review (HOW_IT_WORKS.md, section 8), each tried for real.

Every test here failed against the code before the review's fixes, except where it says so.
"""
import asyncio
import json
from unittest import mock

import pytest
from cryptography.exceptions import InvalidTag

from molue.net import seal
from molue.net.common import CHALLENGE, HELLO, LIMIT, frame, js, receive
from molue.net.node import Node, own_key
from molue.net.plan import chunk_bytes, make_plan, write


@pytest.fixture
def world(tmp_path):
    plan, manifests, keys, oshodi = make_plan(2, 1, start_in=0)
    write(tmp_path, plan, manifests, keys, oshodi)

    def device(name):
        return Node(name, plan, tmp_path / "data", keys=own_key(tmp_path, name))
    return plan, manifests, oshodi, device


async def listening(node):
    server = await asyncio.start_server(node.incoming, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


def exam_with_two_schools(manifests):
    full = next(m for m in manifests.values() if m.get("sealed") and len(m["keys"]) >= 2)
    return full, {k: v for k, v in full.items() if k not in ("ids", "file_key")}


def deliver_sealed(node, full, m, plan):
    key = bytes.fromhex(full["file_key"])
    for cid, h in zip(full["ids"], m["chunks"]):
        node.store.put(h, seal.seal_piece(key, chunk_bytes(plan["seed"], cid, plan["chunk_real"])))
    node.store.add_manifest(m)
    node.finished(m, "receiver")


# --- 1. One school's code opened every school's copy ----------------------------------------
def test_a_stolen_school_device_cannot_use_another_schools_code(world):
    plan, manifests, oshodi, device = world
    full, m = exam_with_two_schools(manifests)
    honest, stolen = sorted(m["keys"])[:2]
    thief = device(stolen)
    deliver_sealed(thief, full, m, plan)
    thief.take_code(oshodi["releases"][m["item"]][honest])     # the SMS sent to the honest school
    assert m["item"] not in thief.opened and thief.count["fake codes"] == 1
    # Even with the code's signature stripped, the other school's code does not fit the lock.
    code = seal.parse_code(oshodi["releases"][m["item"]][honest]["code"])
    with pytest.raises(InvalidTag):
        seal.unlock(m["keys"][stolen], thief.opener, code)
    # Its own code still works: the fix did not break honest schools.
    thief.take_code(oshodi["releases"][m["item"]][stolen])
    assert thief.opened[m["item"]] == m["version"]


def test_every_school_gets_its_own_code(world):
    _, _, oshodi, _ = world
    for codes in oshodi["releases"].values():
        assert len({r["code"] for r in codes.values()}) == len(codes)


# --- 2. Greetings could be played back, and their contents changed --------------------------
def test_a_recorded_greeting_played_back_is_refused(world):
    plan, _, _, device = world

    async def go():
        receiver, bus = device("receiver-1"), device("bus")
        server, port = await listening(receiver)
        recorded = []

        r, w = await asyncio.open_connection("127.0.0.1", port)
        async def record(kind, body):                     # everything the real bus sends
            recorded.append(frame(kind, body))
            w.write(recorded[-1])
            await w.drain()
            return True
        assert await bus.handshake(r, w, "receiver-1", send=record)
        w.close()

        r, w = await asyncio.open_connection("127.0.0.1", port)   # the attacker plays it back
        kind, _ = await receive(r)
        assert kind == CHALLENGE
        w.write(b"".join(recorded))
        await w.drain()
        with pytest.raises((asyncio.IncompleteReadError, ConnectionError)):
            await asyncio.wait_for(receive(r), 5)          # closed, no reply: turned away
        w.close()
        server.close()
        return receiver
    receiver = asyncio.run(go())
    assert receiver.count["refused at door"] == 1


def test_a_reply_changed_on_the_way_is_refused(world):
    _, _, _, device = world
    receiver, bus = device("receiver-1"), device("bus")
    n = bus.challenge()
    reply = receiver.greeting("bus", n, have={})
    assert bus.genuine_greeting(reply, n, expect="receiver-1")
    claims_everything = {**reply, "have": {it: {"v": 99, "h": []} for it in receiver.items}}
    assert not bus.genuine_greeting(claims_everything, n, expect="receiver-1")
    assert not bus.genuine_greeting({**reply, "receipts": [["school-1a", "x", 1, 0, ""]]}, n, expect="receiver-1")


def test_an_impostor_receiver_is_refused_by_the_bus(world):
    """Someone puts up a fake receiver and replays the real one's old reply."""
    _, _, _, device = world
    receiver, bus = device("receiver-1"), device("bus")
    old_reply = receiver.greeting("bus", bus.challenge(), have={})

    async def go():
        async def impostor(reader, writer):
            writer.write(frame(CHALLENGE, js({"n": Node.challenge()})))
            await receive(reader)
            writer.write(frame(HELLO, js(old_reply)))
            await writer.drain()
        server = await asyncio.start_server(impostor, "127.0.0.1", 0)
        r, w = await asyncio.open_connection("127.0.0.1", server.sockets[0].getsockname()[1])
        got = await bus.handshake(r, w, "receiver-1")
        w.close()
        server.close()
        return got
    assert asyncio.run(go()) is None and bus.count["refused at door"] == 1


# --- 3. The door depended on every device's clock -------------------------------------------
def test_devices_whose_clocks_disagree_still_let_each_other_in(world):
    _, _, _, device = world
    receiver, bus = device("receiver-1"), device("bus")

    async def go():
        server, port = await listening(receiver)
        r, w = await asyncio.open_connection("127.0.0.1", port)
        with mock.patch("time.time", return_value=4_000_000_000.0):   # the bus thinks it is 2096
            got = await bus.handshake(r, w, "receiver-1")
        w.close()
        server.close()
        return got
    assert asyncio.run(go())


# --- 4. Two different pieces could share a nonce ----------------------------------------------
def test_different_pieces_never_share_a_nonce_and_equal_ones_seal_alike():
    k = seal.new_file_key()
    a, b = b"Question 1: answer A", b"Question 1: answer C"
    assert seal.seal_piece(k, a)[:12] != seal.seal_piece(k, b)[:12]
    assert seal.seal_piece(k, a) == seal.seal_piece(k, a)            # still sent only once
    assert seal.open_piece(k, seal.seal_piece(k, b)) == b


# --- 7. Very large messages -------------------------------------------------------------------
def test_a_message_larger_than_any_real_one_is_refused():
    async def go():
        reader = asyncio.StreamReader()
        reader.feed_data((LIMIT + 1).to_bytes(4, "big") + b"H")   # claims a 4 MB+ message
        await receive(reader)
    with pytest.raises(ConnectionError):
        asyncio.run(go())
    assert LIMIT < 64_000_000


# --- Checks that already held before the review, kept so they keep holding --------------------
def test_a_code_for_another_exam_or_a_changed_code_is_refused(world):
    plan, manifests, oshodi, device = world
    full, m = exam_with_two_schools(manifests)
    school = sorted(m["keys"])[0]
    me = device(school)
    deliver_sealed(me, full, m, plan)
    other_exam = next(i for i, c in oshodi["releases"].items() if i != m["item"] and school in c)
    me.take_code({**oshodi["releases"][other_exam][school], "item": m["item"]})
    assert m["item"] not in me.opened and me.count["fake codes"] == 1


def test_a_withdrawal_list_cannot_be_rolled_back(tmp_path):
    plan, _, _, oshodi = make_plan(2, 1, start_in=0, withdraw=[("school-1a", 0.0), ("school-2a", 10.0)])
    bus = Node("bus", plan, tmp_path)
    older, newer = oshodi["withdrawals"]
    bus.adopt(newer, "depot")
    bus.adopt(older, "depot")                              # an old list, played back
    assert bus.withdrawn["version"] == 2 and bus.is_withdrawn("school-2a")
