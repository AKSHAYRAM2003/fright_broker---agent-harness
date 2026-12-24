"""The stop switch, the daily limit and deletion, on loads that are already booked."""
from harness.runtime import delivery
from harness.model.scripted import call, say
from harness.policy.limits import Limits
from tests.integration.test_erase import desk, everything
from tests.integration.test_trips import alerts, assigned, booked, later, stage, hear

ASK = call("follow_up_transporter", transporter_id="TR_01", text="Please share the vehicle details ji.")


def test_nobody_is_blamed_for_not_answering_a_question_that_was_never_sent(make, clock):
    h = booked(make, ASK, say("w"))
    h.pause_all()
    later(h, clock, hours=2)
    later(h, clock, hours=3)
    assert not alerts(h, "trip_silent")
    h.resume_all()
    h.run()
    assert not alerts(h, "trip_silent") and h.channel.sent[-1]["text"] == "Please share the vehicle details ji."
    later(h, clock, hours=2)
    assert alerts(h, "trip_silent")


def test_a_pause_after_the_question_was_due_still_gives_time_to_answer(make, clock):
    h = booked(make, ASK, say("w"))
    later(h, clock, hours=2)
    h.pause_all()
    later(h, clock, hours=3)
    assert not alerts(h, "trip_silent")
    h.resume_all()
    h.run()
    assert not alerts(h, "trip_silent")
    later(h, clock, hours=2)
    assert alerts(h, "trip_silent")


def test_the_daily_limit_does_not_look_like_silence(make, clock):
    h = booked(make, ASK, say("w"))
    h.limits = Limits(price_wait_minutes=0, tokens_per_day=0)
    later(h, clock, hours=2)
    later(h, clock, hours=3)
    assert not alerts(h, "trip_silent")


def test_a_late_trip_is_still_reported_while_paused(make, clock):
    h = booked(make)
    h.pause_all()
    later(h, clock, hours=30)
    assert alerts(h, "trip_late")


def test_deleting_a_transporter_also_removes_their_driver_and_truck(make):
    h = assigned(make, stage("loaded"), say("w"), stage("on_the_way", "M10"), say("w"), stage("delivered", "M11"), say("w"))
    for text in ("Truck is loaded", "Truck has left", "Delivered"):
        hear(h, text)
    assert h.store.load("L1")["status"] == "DELIVERED"
    assert all(x in everything(h.store) for x in ("Raju", "9886055555", "KA01AB1234"))
    delivery.close(h, "L1", "Settled by phone")
    desk(h).delete_person("TR_01")
    h.run()
    left = everything(h.store)
    assert not [x for x in ("Raju", "9886055555", "98860 55555", "KA01AB1234", "Sharma") if x in left]


def test_a_trip_without_a_driver_yet_does_not_disturb_other_messages(make):
    """No number and no name saved: nothing may match, instead of everything."""
    h = booked(make)
    before = h.store.message("M1")["text"]
    h.cancel_load("L1")
    desk(h).delete_person("TR_01")
    h.run()
    assert h.store.contact("TR_01")["deleted_at"] and h.store.message("M1")["text"] == before
