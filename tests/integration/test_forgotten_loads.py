"""An open load must never be left with nothing planned and nobody told."""
from harness.model.scripted import call, say

from tests.conftest import FULL, SHARMA, SHIPPER

ASK = call("ask_shipper", text="Namaste ji, please confirm the pickup time.")


def checks(h):
    return h.store.rows("SELECT * FROM wakeups WHERE kind='nothing_planned' AND status='pending'")


def forgotten(h):
    return [a for a in h.alerts() if a["kind"] == "forgotten"]


def later(h, clock, **kw):
    clock.forward(**kw)
    h.run()


def arrive(h, text=FULL):
    h.receive(SHIPPER, text)
    h.run()


def test_an_agent_that_does_nothing_is_asked_again_then_the_broker_is_told(make, clock):
    h = make(say("ok"), say("still nothing"))
    arrive(h)
    assert len(checks(h)) == 1 and not h.alerts()
    later(h, clock, minutes=31)
    assert h.model.calls == 2 and "nothing_planned" in h.model.seen[1][-1]["content"]
    assert [a["load_id"] for a in forgotten(h)] == ["L1"]
    later(h, clock, days=5)
    assert h.model.calls == 2 and len(forgotten(h)) == 1  # told once, and no more AI calls are spent


def test_a_person_who_never_answers_is_noticed(make, clock):
    h = make(ASK, say("waiting"), call("ask_shipper", text="Any update ji?"), say("waiting"), say("waiting"))
    arrive(h)
    later(h, clock, minutes=31)
    assert len(h.channel.sent) == 2 and not forgotten(h)  # it chased them, so it gets another check
    later(h, clock, minutes=31)
    assert forgotten(h)


def test_a_reminder_or_an_alert_from_the_agent_is_a_plan(make, clock):
    for load_id, step in (("L1", call("schedule_follow_up", minutes=60, reason="wait for reply")), ("L2", call("escalate_to_broker", reason="Please call them"))):
        h = make(step, say("done"))
        arrive(h)
        assert not checks(h) and not forgotten(h)
        h.cancel_load(load_id)


def test_a_later_plan_cancels_the_check_and_closes_the_alert(make, clock):
    h = make(say("ok"), say("ok"), call("schedule_follow_up", minutes=600, reason="call back"), say("done"))
    arrive(h)
    later(h, clock, minutes=31)
    assert forgotten(h)
    arrive(h, "Any update?")
    assert not forgotten(h) and not checks(h)


def test_the_check_survives_a_restart(make, clock):
    h = make(say("ok"))
    arrive(h)
    h.store.close()
    h = make(say("ok"))
    later(h, clock, minutes=31)
    assert forgotten(h)


def test_no_check_on_a_cancelled_load_and_a_booked_one_is_watched_as_a_trip(make, clock):
    h = make(say("ok"))
    arrive(h)
    h.cancel_load("L1")
    later(h, clock, days=1)
    assert h.model.calls == 1 and not h.alerts()

    h = make(call("record_load_details", message_id="M2", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL",
                  material="Pharma", pickup="6 Jan, 2 PM", shipper_rate=52000),
             call("send_rate_request", transporter_ids=["TR_01"]), say("w"),
             lambda _: call("record_quote", message_id=h.store.row("SELECT id FROM messages WHERE direction='in' ORDER BY seq DESC")["id"], amount=46000, tolls_included=True),
             call("book_transporter", quote_id="Q1"), say("w"))
    clock.forward(hours=-1)
    arrive(h)
    h.receive(SHARMA, "46000 final, tolls included")
    h.run()
    assert not checks(h)  # a card is waiting for the broker
    h.decide(h.pending_approvals()[0]["id"], approve=True, override=True)
    calls = h.model.calls
    later(h, clock, days=1)
    # The app asked once about the missing vehicle details (test_trips.py covers what follows).
    assert h.store.row("SELECT * FROM trips") and h.model.calls == calls + 1 and not checks(h)
    assert "trip_due" in h.model.seen[-1][-1]["content"]


def test_the_check_waits_until_morning(make, clock):
    clock.forward(hours=9, minutes=50)  # 8:50 pm IST
    h = make(ASK, say("waiting"), say("ok"))
    arrive(h)
    later(h, clock, hours=2)
    assert h.model.calls == 2
    later(h, clock, hours=10)
    assert h.model.calls == 3 and forgotten(h)
