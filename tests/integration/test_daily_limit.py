"""One broker can spend only so much on AI per Indian day. Work then waits; it is not lost."""
import dataclasses


from harness.memory import stops
from harness.model.base import ModelError, Usage
from harness.model.scripted import call, say
from harness.policy.limits import Limits
from tests.conftest import FULL, SHARMA, SHIPPER
from tests.integration.test_media import VOICE
from tests.integration.test_safety import SOURCED

LOW = Limits(price_wait_minutes=0, tokens_per_day=200)  # a scripted answer counts as 100 tokens


def told(h):
    return h.store.rows("SELECT * FROM alerts WHERE kind='daily_limit'")


def test_work_stops_at_the_limit_and_carries_on_the_next_day(make, clock):
    h = make(*SOURCED, limits=LOW)
    load = h.receive(SHIPPER, FULL)
    h.run()
    h.run()
    assert h.model.calls == 2 and h.store.load(load)["held"] is None and h.store.load(load)["failures"] == 0
    assert len(told(h)) == 1 and "limit" in told(h)[0]["reason"]
    assert len(h.channel.sent) == 2  # what was already decided still goes out
    h.receive(SHARMA, "46k final")
    h.run()
    assert h.model.calls == 2 and h.store.message("M4")["text"] == "46k final"
    clock.forward(hours=13, minutes=1)  # past midnight in India, still the same day in UTC
    h.run()
    assert h.model.calls > 2 and told(h)[0]["status"] == "resolved"


def test_the_day_is_the_indian_day(make, clock):
    h = make(limits=LOW)
    clock.forward(hours=12, minutes=59)  # 23:59 IST
    h.receive(SHIPPER, FULL)
    h.store.model_used("L1", "agent", Usage(150))
    assert stops.used_today(h.store)["tokens"] == 150
    clock.forward(minutes=1)
    assert stops.used_today(h.store)["tokens"] == 0


def test_dollars_count_too_and_free_models_are_stopped_by_tokens(make):
    h = make(say("a"), limits=dataclasses.replace(LOW, dollars_per_day=1.0))
    h.receive(SHIPPER, FULL)
    h.store.model_used("L1", "agent", Usage(1, cost=1.0))
    h.run()
    assert h.model.calls == 0
    free = make(say("a"), limits=dataclasses.replace(LOW, tokens_per_day=1, dollars_per_day=100.0))
    free.run()
    assert free.model.calls == 0


def test_the_broker_is_told_once_a_day_even_after_closing_the_alert(make, clock):
    h = make(limits=LOW)
    h.receive(SHIPPER, FULL)
    for day in (1, 2):
        h.store.model_used("L1", "agent", Usage(500))
        h.run()
        assert h.close_alert(h.alerts()[-1]["seq"])
        h.run()
        assert len(told(h)) == day
        clock.forward(days=1)


def test_readers_stop_at_the_limit_and_the_note_is_read_the_next_day(make, clock):
    h = make(say("ok"), limits=dataclasses.replace(LOW, tokens_per_day=100))
    h.model.readings = ["Need a truck", "Need a truck"]
    h.receive(SHIPPER, "", media=VOICE)
    h.run()
    assert len(h.model.readings) == 1 and h.store.media("M1")["status"] == "waiting" and h.model.calls == 0
    clock.forward(days=1)
    h.run()
    assert h.model.readings == [] and h.store.media("M1")["status"] == "read"


def test_one_limit_covers_all_of_a_brokers_loads(make):
    h = make(say("a"), say("b"), say("c"), limits=LOW)
    for i in range(3):
        h.receive(f"+9190000222{i}0", FULL)
    h.run()
    assert h.model.calls == 2


def test_letting_a_load_continue_does_not_lift_the_daily_limit(make):
    h = make(say("a"), limits=LOW)
    load = h.receive(SHIPPER, FULL)
    h.store.model_used(load, "agent", Usage(500))
    h.resume_load(load)
    h.run()
    assert h.model.calls == 0


def test_answers_that_were_paid_for_but_thrown_away_count(make):
    def cut_off(messages):
        raise ModelError("cut off", wasted=[Usage(90, model="a", cost=0.5)])

    def after_a_bad_one(messages):
        return "fine"
    h = make(cut_off, after_a_bad_one)
    h.receive(SHIPPER, FULL)
    h.run()
    used = stops.used_today(h.store)
    assert (used["tokens"], used["cost"]) == (90, 0.5) and h.store.load("L1")["tokens_used"] == 90


def test_a_restart_does_not_reset_the_day(make):
    h = make(say("a"), limits=LOW)
    h.receive(SHIPPER, FULL)
    h.store.model_used("L1", "agent", Usage(500))
    h.store.close()
    h2 = make(say("a"), limits=LOW)
    h2.run()
    assert h2.model.calls == 0
