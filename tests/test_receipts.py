"""Receipts in the simulator: what Oshodi learns, and planning the load with it."""
import pytest

from molue.config import Config
from molue.engine import simulate
from molue.metrics import news
from molue.world import build_world


@pytest.fixture(scope="module")
def stolen():
    world = build_world(Config(seed=1000, days=10, receivers_stolen=3))
    return world, simulate(world), simulate(world, receipts=True)


def test_news_arrives_after_the_delivery_and_the_list_is_sound(stolen):
    world, plain, _ = stolen
    n = news(world, plain)
    assert n["median_news_hours"] > 0                    # news cannot beat the file
    assert 0 < n["known_by_deadline"] <= 1
    assert n["listed"] == 0 or 0 <= n["list_right"] <= 1


def test_receipts_never_send_more_and_never_lose_an_exam(stolen):
    _, plain, informed = stolen
    assert informed.bytes_sent <= plain.bytes_sent
    late = lambda r: {(d.school, d.item, d.version) for d in r.deliveries if d.cls == "exam" and not d.on_time}
    assert late(informed) <= late(plain)
