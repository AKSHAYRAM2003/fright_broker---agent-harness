"""The AI limits stop a runaway load, never a normal one."""
from harness.memory import stops
from harness.model.base import Usage
from harness.model.scripted import say
from harness.policy.limits import Limits
from tests.conftest import FULL, SHIPPER

NORMAL_LOAD = 258_000  # the most a whole load used on real AI, first message to closed (30 December 2026)
AVERAGE_LOAD = 202_000  # over ten such loads


def started(make, *steps):
    h = make(*steps, limits=Limits(price_wait_minutes=0))
    load = h.receive(SHIPPER, FULL)
    return h, load


def test_a_load_twice_as_long_as_normal_is_not_stopped(make):
    h, load = started(make, say("ok"))
    h.store.model_used(load, "agent", Usage(2 * NORMAL_LOAD))
    h.run()
    assert h.model.calls == 1 and h.store.load(load)["held"] is None


def test_a_runaway_load_is_still_stopped(make):
    h, load = started(make, say("ok"))
    h.store.model_used(load, "agent", Usage(3 * NORMAL_LOAD))
    h.run()
    assert h.model.calls == 0 and "AI budget" in h.store.load(load)["held"]


def test_letting_a_stopped_load_continue_gives_it_enough_for_a_whole_load(make):
    h, load = started(make, say("ok"))
    h.store.model_used(load, "agent", Usage(3 * NORMAL_LOAD))
    h.run()
    h.resume_load(load)
    h.store.model_used(load, "agent", Usage(NORMAL_LOAD))
    h.run()
    assert h.model.calls == 1 and h.store.load(load)["held"] is None


def test_a_busy_day_of_forty_loads_fits(make):
    h, _ = started(make)
    for _ in range(40):
        h.store.model_used("L1", "agent", Usage(AVERAGE_LOAD, cost=0.01))
    assert not stops.limit_reached(h.store, Limits())
