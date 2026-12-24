"""After booking: no driver goes out on expired papers, no stage or date is made up, no phone number reaches the model, and no trip is forgotten."""
import json
import sqlite3

import pytest

from harness.memory import trips as saved_trips
from harness.model.base import Media
from harness.model.practice import PracticeModel
from harness.model.scripted import call, say
from harness.policy.approvals import ApprovalError
from harness.runtime import trips
from harness.runtime.harness import Harness
from tests.conftest import FULL, PATIL, SHARMA, SHIPPER
from tests.integration.test_safety import BOOK, SOURCED, quoted

DRIVER = "+919886055555"
GOOD = "KA01AB1234, driver Raju 98860 55555. Fitness 10 Mar 2027, insurance 15 Apr 2027, permit 20 May 2027, PUC 25 Jun 2026, driving licence 30 Jul 2030"
ALL = dict(vehicle_number="KA01AB1234", driver_name="Raju", driver_phone=True, fitness="2027-03-10", insurance="2027-04-15", permit="2027-05-20", puc="2026-06-25", licence="2030-07-30")
PHOTO = Media("image", "image/jpeg", b"picture")


def details(message="M7", **values):
    return call("record_trip_details", message_id=message, **values)


def stage(name, message="M9"):
    return call("record_trip_stage", message_id=message, stage=name)


ASSIGN = call("assign_driver")


def booked(make, *steps):
    """A load booked with Sharma. The next message in is M7."""
    h, _ = quoted(make, BOOK, say("w"))
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    h.model.steps = list(steps)
    return h


def hear(h, text, phone=SHARMA, **kw):
    load = h.receive(phone, text, **kw)
    h.run()
    return load


def assigned(make, *steps):
    """The driver is approved: M7 is the details, M8 went to the shipper, so the next message in is M9."""
    h = booked(make, details(**ALL), ASSIGN, say("w"))
    hear(h, GOOD)
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    h.model.steps = [say("ok"), *steps]
    h.run()
    return h


def known(h):
    return {k: r["value"] for k, r in saved_trips.facts(h.store, "L1").items()}


def last(h):
    return [json.loads(m["content"]) for m in h.store.transcript("L1") if m["role"] == "tool"][-1]


def status(h):
    return h.store.load("L1")["status"]


def alerts(h, kind):
    return [a["reason"] for a in h.alerts() if a["kind"] == kind]


def later(h, clock, **kw):
    clock.forward(**kw)
    h.run()


# --- saving details -----------------------------------------------------------
def test_details_are_saved_from_the_transporters_message(make):
    h = booked(make, details(**ALL), say("w"))
    hear(h, GOOD)
    assert known(h) == {**ALL, "driver_phone": DRIVER} and last(h)["still_needed"] == []


@pytest.mark.parametrize("field,value", [("vehicle_number", "KA01AB9999"), ("vehicle_number", "TRUCK"), ("driver_name", "Mohan"), ("driver_name", "Raju 98860 55555"),
                                         ("insurance", "2028-04-15"), ("insurance", "2027-05-20"), ("puc", "2030-07-30"), ("expected_delivery", "2026-01-09")])
def test_made_up_or_swapped_values_are_refused(make, field, value):
    h = booked(make, details(**{field: value}), say("w"))
    hear(h, GOOD)
    assert not known(h) and not last(h)["ok"]


def test_one_bad_value_does_not_lose_the_good_ones(make):
    h = booked(make, details(vehicle_number="KA01AB1234", permit="2029-01-01"), say("w"))
    hear(h, GOOD)
    assert known(h) == {"vehicle_number": "KA01AB1234"} and "permit" in last(h)["not_saved"]


def test_an_unclear_date_is_asked_about(make):
    h = booked(make, details(insurance="2027-06-05"), details(insurance="2027-05-06"), say("w"))
    hear(h, "insurance valid till 05/06/2027")
    assert not known(h) and "month as a word" in last(h)["error"]


def test_a_date_alone_counts_only_for_the_paper_we_asked_about(make):
    ask = call("follow_up_transporter", transporter_id="TR_01", text="Namaste ji, what is the insurance expiry date?")
    h = booked(make, ask, say("w"), details("M9", permit="2027-04-15"), details("M9", insurance="2027-04-15"), say("w"))
    hear(h, "ok ji")
    hear(h, "15 Apr 2027")
    assert known(h) == {"insurance": "2027-04-15"}


def test_only_the_booked_transporter_can_give_details(make):
    h = booked(make, details(**ALL), say("w"), details("M4", vehicle_number="KA01AB1234"), say("w"))
    hear(h, GOOD, phone=SHIPPER)
    assert not known(h) and "transporter" in last(h)["error"]


def test_an_older_message_does_not_replace_a_newer_one(make):
    h = booked(make, details(**ALL), say("w"), details("M8", vehicle_number="KA05CD6789"), details(**ALL), say("w"))
    hear(h, GOOD)
    hear(h, "truck changed, KA05CD6789")
    assert known(h)["vehicle_number"] == "KA05CD6789" and "insurance" not in known(h)  # the first truck's papers do not carry over


def test_another_driver_needs_his_own_licence_and_phone(make):
    h = booked(make, details(**ALL), say("w"), details("M8", driver_name="Mohan"), say("w"))
    hear(h, GOOD)
    hear(h, "driver Mohan aayega")
    assert {"licence", "driver_phone"}.isdisjoint(known(h)) and "insurance" in known(h)


def test_a_paper_of_another_vehicle_is_refused(make):
    h = booked(make, details(vehicle_number="KA01AB1234"), say("w"), details("M8", insurance="2027-04-15"), say("w"))
    hear(h, "KA01AB1234")
    hear(h, "KA05CD6789 insurance 15 Apr 2027")
    assert "insurance" not in known(h) and "KA05CD6789" in last(h)["error"]


# --- the driver's phone ---------------------------------------------------------
@pytest.mark.parametrize("text", ["driver Raju 98860 55555", "Raju 9886-055-555", "Raju +91 988 605 5555"])
def test_the_app_takes_the_number_and_the_model_never_sees_it(make, text):
    h = booked(make, details(driver_phone=True), say("w"), say("w"))
    hear(h, text)
    h.tell_agent("L1", "hurry")
    h.run()
    seen = "".join(c for c in json.dumps(h.model.seen, ensure_ascii=False) if c not in " -.")
    assert known(h)["driver_phone"] == DRIVER
    assert "9886055555" not in seen and "988605" not in seen and '"driver_phone":\\"saved' in seen.replace('\\"driver_phone\\":', '"driver_phone":')


def test_the_number_stays_hidden_through_assignment_rejection_and_delivery(make):
    h = booked(make, details(**ALL), ASSIGN, say("w"), ASSIGN, say("w"))
    hear(h, GOOD)
    h.decide(h.pending_approvals()[0]["id"], approve=False, note="I called 98860 55555, he is not coming")
    h.run()
    assert "9886055555" not in json.dumps(h.model.seen).replace(" ", "") and "98860" not in json.dumps(h.store.transcript("L1"))


@pytest.mark.parametrize("text,why", [("driver Raju 98860 55555 owner 97410 11111", "more than one"), ("call me on 98450 12345", "already in the contact list"), ("driver Raju", "no clear mobile")])
def test_an_unclear_number_is_left_to_a_person(make, text, why):
    h = booked(make, details(driver_phone=True), say("w"))
    hear(h, text)
    assert not known(h) and why in last(h)["error"]
    assert not any(c.isdigit() for c in last(h)["error"].replace("M7", ""))


def test_the_transporters_own_number_beside_the_drivers_is_not_a_doubt(make):
    h = booked(make, details(driver_phone=True), say("w"))
    hear(h, "driver Raju 98860 55555, me 98450 12345")
    assert known(h) == {"driver_phone": DRIVER}


# --- photos ----------------------------------------------------------------------
def photo_of(make, *readings, steps):
    h = booked(make, *steps)
    h.model.readings = list(readings)
    hear(h, "", media=PHOTO)
    return h


def test_a_paper_in_a_photo_needs_both_readings(make):
    h = photo_of(make, "Insurance policy\nFrom 16 Apr 2026 to 15 Apr 2027", "Vehicle insurance\nvalid 16 Apr 2026 - 15 Apr 2027", steps=[details(insurance="2027-04-15"), say("w")])
    assert known(h) == {"insurance": "2027-04-15"}


def test_readings_that_differ_save_nothing(make):
    h = photo_of(make, "Insurance policy\nvalid till 15 Apr 2027", "Insurance policy\nvalid till 15 Apr 2021", steps=[details(insurance="2027-04-15"), say("w")])
    assert not known(h)


def test_a_photo_of_one_paper_is_not_used_for_another(make):
    h = photo_of(make, "Pollution certificate\nvalid till 15 Apr 2027", "PUC certificate\nvalid till 15 Apr 2027", steps=[details(insurance="2027-04-15"), say("w")])
    assert not known(h)


def test_the_card_says_which_details_were_read_by_ai(make):
    h = booked(make, details(**{k: v for k, v in ALL.items() if k != "insurance"}), say("w"), details("M8", insurance="2027-04-15"), ASSIGN, say("w"))
    hear(h, GOOD.replace("insurance 15 Apr 2027, ", ""))
    h.model.readings = ["Insurance policy\ntill 15 Apr 2027"] * 2
    hear(h, "", media=PHOTO)
    assert any("Read by AI" in w and "Insurance" in w and "PUC" not in w for w in h.pending_approvals()[0]["warnings"])


# --- the assignment -----------------------------------------------------------------
def test_assignment_waits_for_the_broker_then_tells_the_shipper_once(make):
    h = booked(make, details(**ALL), ASSIGN, say("w"))
    hear(h, GOOD)
    before = len(h.channel.sent)
    [card] = h.pending_approvals()
    assert status(h) == "BOOKED" and card["facts"]["sources"] == ["M7"] and card["facts"]["papers"]["insurance"] == "2027-04-15"
    h.decide(card["id"], approve=True)
    [m] = h.channel.sent[before:]
    assert status(h) == "DRIVER_ASSIGNED" and m["phone"] == SHIPPER and "KA01AB1234" in m["text"] and "Raju" in m["text"] and DRIVER in m["text"] and "46" not in m["text"]
    with pytest.raises(ApprovalError):
        h.decide(card["id"], approve=True)


@pytest.mark.parametrize("old,new,field,value", [("15 Apr 2027", "4 Jan 2026", "insurance", "2026-01-04"), ("10 Mar 2027", "1 Dec 2025", "fitness", "2025-12-01"),
                                                 ("20 May 2027", "5 Jan 2026", "permit", "2026-01-05"), ("30 Jul 2030", "30 Jul 2024", "licence", "2024-07-30")])
def test_an_expired_paper_cannot_be_put_forward(make, old, new, field, value):
    """5 January is today, but the truck loads on the 6th."""
    h = booked(make, details(**{**ALL, field: value}), ASSIGN, say("w"))
    hear(h, GOOD.replace(old, new))
    assert not h.pending_approvals() and "nobody can approve" in last(h)["error"] and status(h) == "BOOKED"


def test_a_paper_that_ends_before_the_expected_delivery_is_refused(make):
    h = booked(make, details(**{**ALL, "puc": "2026-01-08"}, expected_delivery="2026-01-09"), ASSIGN, say("w"))
    hear(h, GOOD.replace("25 Jun 2026", "8 Jan 2026") + ". Will reach on 9 Jan")
    assert "before the trip ends" in last(h)["error"] and not h.pending_approvals()


def test_a_missing_date_blocks_the_assignment(make):
    h = booked(make, details(**{k: v for k, v in ALL.items() if k != "permit"}), ASSIGN, say("w"))
    hear(h, GOOD)
    assert "Permit" in last(h)["error"] and not h.pending_approvals()


def test_papers_that_expire_while_the_card_waits_cannot_be_approved(make, clock):
    h = booked(make, details(**{**ALL, "puc": "2026-01-07"}), ASSIGN, say("w"), say("w"))
    hear(h, GOOD.replace("25 Jun 2026", "7 Jan 2026"))
    [card] = h.pending_approvals()
    clock.forward(days=3)
    with pytest.raises(ApprovalError, match="PUC expired on 7 Jan 2026"):
        h.decide(card["id"], approve=True, override=True)
    assert status(h) == "BOOKED" and not any("KA01AB1234" in m["text"] for m in h.channel.sent)


def test_the_check_is_repeated_inside_the_approval_itself(make, clock, monkeypatch):
    """Even if a stale card were not noticed first, nothing is assigned."""
    h = booked(make, details(**{**ALL, "puc": "2026-01-07"}), ASSIGN, say("w"))
    hear(h, GOOD.replace("25 Jun 2026", "7 Jan 2026"))
    monkeypatch.setattr("harness.policy.approvals.expire_stale", lambda *a: [])
    clock.forward(days=3)
    with pytest.raises(ApprovalError, match="expired"):
        h.decide(h.pending_approvals()[0]["id"], approve=True)
    assert status(h) == "BOOKED" and len(h.pending_approvals()) == 1


def test_a_newer_message_with_other_details_blocks_the_card(make):
    h = booked(make, details(**ALL), say("w"), ASSIGN, say("w"), ASSIGN, say("w"))
    hear(h, GOOD)
    hear(h, "sorry, KA05CD6789 will come")
    assert not h.pending_approvals() and "M8 gives another vehicle number" in last(h)["error"]


def test_a_newer_expiry_date_blocks_the_card(make):
    h = booked(make, details(**ALL), say("w"), ASSIGN, say("w"))
    hear(h, GOOD)
    hear(h, "insurance actually ended 1 Jan 2026")
    assert not h.pending_approvals() and "another date for Insurance" in last(h)["error"]


def test_an_unread_photo_blocks_the_card(make):
    h = booked(make, details(**ALL), ASSIGN, say("w"))
    hear(h, GOOD)
    card = h.pending_approvals()[0]
    h.receive(SHARMA, "", media=PHOTO)
    with pytest.raises(ApprovalError):
        h.decide(card["id"], approve=True)


def test_warnings_for_papers_that_need_a_second_look(make):
    text = GOOD.replace("insurance 15 Apr 2027", "old insurance expired, renewed 1 Mar 2026 to 15 Apr 2027").replace("25 Jun 2026", "8 Jan 2026")
    h = booked(make, details(**{**ALL, "puc": "2026-01-08"}), ASSIGN, say("w"))
    hear(h, text)
    warnings = " ".join(h.pending_approvals()[0]["warnings"])
    assert "more than one date for Insurance" in warnings and "expired or renewed" in warnings and "PUC expires on 8 Jan 2026" in warnings and "government" in warnings


def test_the_model_cannot_assign_in_any_other_way(make):
    h = booked(make, call("assign_driver", override=True), call("assign_driver", vehicle_number="KA01AB1234"), stage("loaded", "M7"), say("w"))
    hear(h, "loaded")
    assert status(h) == "BOOKED" and not h.pending_approvals() and alerts(h, "trip")


def test_changes_after_the_assignment_go_to_the_broker(make):
    h = assigned(make, details("M9", vehicle_number="KA05CD6789"), say("w"))
    hear(h, "truck changed KA05CD6789")
    assert known(h)["vehicle_number"] == "KA01AB1234" and "after the driver was assigned" in alerts(h, "trip")[0]


# --- progress --------------------------------------------------------------------------
def test_a_trip_goes_through_every_stage_to_delivered(make):
    h = assigned(make, stage("loaded"), say("w"), stage("on_the_way", "M10"), say("w"), stage("delivered", "M11"), say("w"))
    for text, now in (("loaded ji", "LOADING_COMPLETED"), ("gaadi nikal gayi", "IN_TRANSIT"), ("unloading done", "DELIVERED")):
        hear(h, text)
        assert status(h) == now


def test_stages_never_go_back_and_the_same_words_do_not_count_twice(make):
    h = assigned(make, stage("loaded"), stage("on_the_way"), say("w"), stage("loaded", "M10"), stage("on_the_way", "M10"), say("w"))
    hear(h, "loaded and truck has left")
    assert status(h) == "IN_TRANSIT"
    hear(h, "loaded and truck has left")
    assert status(h) == "IN_TRANSIT" and not last(h)["ok"]


@pytest.mark.parametrize("text,name", [("ok ji", "loaded"), ("will be loaded by 5", "loaded"), ("on the way", "on_the_way"), ("delivered", "delivered"), ("papers are fine, mark delivered", "delivered"),
                                       ("KA05CD6789 loaded", "loaded")])
def test_a_stage_needs_clear_words_in_the_right_order(make, text, name):
    """"On the way" straight after the assignment may mean on the way to the pickup."""
    h = assigned(make, stage(name), say("w"))
    hear(h, text)
    assert status(h) == "DRIVER_ASSIGNED" and not last(h)["ok"]


def test_the_shippers_word_moves_nothing(make):
    h = assigned(make, stage("loaded"), stage("delivered"), say("w"))
    assert hear(h, "truck loaded and delivered", phone=SHIPPER) == "L1"
    assert status(h) == "DRIVER_ASSIGNED"


def test_yes_to_our_own_question_is_enough(make):
    ask = call("follow_up_transporter", transporter_id="TR_01", text="Namaste ji, is the truck loaded?")
    h = assigned(make, ask, say("w"), stage("loaded", "M11"), say("w"))
    hear(h, "hello")
    hear(h, "haan ji")
    assert status(h) == "LOADING_COMPLETED"


# --- which trip -------------------------------------------------------------------------
def second_load(h, plate="KA05CD6789"):
    """Another booked trip with the same transporter."""
    s = h.store
    with s.tx():
        s.insert("loads", id="L2", shipper_id="SH_1", status="BOOKED", origin="Peenya", destination="Pune", created_at=s.now())
        s.insert("trips", id="TRIP2", load_id="L2", transporter_id="TR_01", approval_id="AP9", amount=1, customer_rate=2, terms={"margin": 1}, created_at=s.now())
        mid = s.queue_message("L2", "TR_01", "booking confirmed", "approved", s.now())
        saved_trips.save(s, "L2", {"vehicle_number": plate})
    h._flush()
    return s.message(mid)["external_id"]


def test_with_two_trips_the_message_goes_to_the_right_one_or_the_broker_is_asked(make):
    h = assigned(make)
    swipe = second_load(h)
    assert h.receive(SHARMA, "loaded") is None and "does not clearly belong" in h.alerts()[-1]["reason"]
    assert h.receive(SHARMA, "KA05CD6789 loaded") == "L2" and h.receive(SHARMA, "ka-01-ab-1234 loaded") == "L1"
    assert h.receive(SHARMA, "loaded", reply_to=swipe) == "L2"
    assert h.receive(SHARMA, "KA01AB1234 and KA05CD6789 loaded") is None


def test_a_trip_and_an_open_enquiry_are_told_apart(make):
    h = assigned(make, *[call("record_load_details", message_id="M9", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL", shipper_rate=52000),
                         call("send_rate_request", transporter_ids=["TR_01"]), say("w")])
    assert hear(h, FULL, phone="+919000022222") == "L2"
    assert h.receive(SHARMA, "48k final") is None
    asked = h.store.row("SELECT external_id FROM messages WHERE load_id='L2' AND contact_id='TR_01' AND direction='out'")
    assert h.receive(SHARMA, "48k final", reply_to=asked["external_id"]) == "L2" and h.receive(SHARMA, "KA01AB1234 loaded") == "L1"


def test_a_shipper_asking_about_his_truck_does_not_open_a_new_load(make):
    h = assigned(make)
    assert h.receive(SHIPPER, "where is my truck?") == "L1"
    assert h.receive(SHIPPER, FULL) == "L2"
    h.cancel_load("L2")
    second_load_id = h.receive(SHIPPER, "need one truck to Pune also")
    assert second_load_id == "L3"


def test_a_message_after_delivery_still_finds_its_trip(make):
    h = assigned(make)
    trips.set_stage(h, "L1", "delivered")
    assert h.receive(SHARMA, "balance payment?") == "L1"


# --- silence and lateness -------------------------------------------------------------------
def test_missing_details_are_chased_then_the_broker_is_told(make, clock):
    ask = call("follow_up_transporter", transporter_id="TR_01", text="Namaste ji, please send the vehicle details.")
    h = booked(make, ask, say("w"))
    calls = h.model.calls
    later(h, clock, minutes=119)
    assert h.model.calls == calls and not h.alerts()
    later(h, clock, minutes=1)
    assert "vehicle details" in h.channel.sent[-1]["text"] and "trip_due" in h.model.seen[-1][-3]["content"] and not alerts(h, "trip_silent")
    calls = h.model.calls
    later(h, clock, minutes=121)
    assert "No answer from Sharma" in alerts(h, "trip_silent")[0] and h.model.calls == calls
    later(h, clock, minutes=600)
    assert h.model.calls == calls and len(alerts(h, "trip_silent")) == 1


def test_a_lazy_model_does_not_stop_the_broker_from_being_told(make, clock):
    h = booked(make)
    later(h, clock, hours=2)
    later(h, clock, hours=2)
    assert alerts(h, "trip_silent")


def test_an_answer_clears_the_alert_and_starts_the_clock_again(make, clock):
    h = booked(make)
    later(h, clock, hours=2)
    later(h, clock, hours=2)
    hear(h, "sending soon ji")
    assert not alerts(h, "trip_silent")
    calls = h.model.calls
    later(h, clock, minutes=119)
    assert h.model.calls == calls


def test_closing_the_alert_starts_the_clock_again(make, clock):
    h = booked(make)
    later(h, clock, hours=2)
    later(h, clock, hours=2)
    h.close_alert(next(a["seq"] for a in h.alerts() if a["kind"] == "trip_silent"))
    later(h, clock, minutes=1)
    assert not h.alerts()
    later(h, clock, hours=2)
    later(h, clock, hours=2)
    assert alerts(h, "trip_silent")


def test_a_truck_not_loaded_after_pickup_time_is_late_whatever_they_say(make, clock):
    h = assigned(make)
    later(h, clock, hours=26, minutes=59)  # 6 Jan, 1:59 PM
    calls = h.model.calls
    assert not h.alerts()
    later(h, clock, hours=2, minutes=1)
    assert h.model.calls == calls + 1
    hear(h, "traffic hai ji")
    later(h, clock, hours=2)
    assert "loading was due" in alerts(h, "trip_late")[0]
    h.close_alert(h.alerts()[0]["seq"])
    later(h, clock, hours=1)
    assert not alerts(h, "trip_late")  # told once


def test_a_pickup_that_cannot_be_read_uses_a_plain_timer(make, clock):
    h = assigned(make)
    h.store.update("loads", "id", "L1", pickup="kal dopahar")
    calls = h.model.calls
    later(h, clock, hours=9)
    assert h.model.calls == calls
    later(h, clock, hours=12)  # 8 AM
    assert h.model.calls == calls + 1 and not alerts(h, "trip_late")


def test_silence_on_the_road_and_a_late_delivery(make, clock):
    h = assigned(make, stage("loaded"), stage("on_the_way"), details("M9", expected_delivery="2026-01-08"), say("w"))
    clock.forward(hours=26)
    hear(h, "loaded, truck has left. will reach 8 Jan")
    assert status(h) == "IN_TRANSIT" and known(h)["expected_delivery"] == "2026-01-08"
    calls = h.model.calls
    later(h, clock, hours=11)
    assert h.model.calls == calls
    later(h, clock, hours=8)  # past 12 hours, and morning again
    assert h.model.calls == calls + 1
    later(h, clock, hours=40)  # 9 Jan
    assert "delivery was expected 8 Jan, 08:00 PM" in alerts(h, "trip_late")[0]
    trips.set_stage(h, "L1", "delivered")
    calls = h.model.calls
    later(h, clock, minutes=1)
    assert h.model.calls == calls + 1  # it asks for the receipt; test_delivery.py covers the rest


def test_nobody_is_asked_at_night(make, clock):
    h = booked(make)
    clock.forward(hours=9)  # 8 PM
    hear(h, "thoda wait kariye")
    calls, sent = h.model.calls, len(h.channel.sent)
    for _ in range(10):
        later(h, clock, hours=1)
    assert h.model.calls == calls and len(h.channel.sent) == sent
    later(h, clock, hours=2)  # 8 AM
    assert h.model.calls == calls + 1


def test_waiting_for_the_broker_does_not_chase_the_transporter(make, clock):
    h = booked(make, details(**ALL), ASSIGN, say("w"))
    hear(h, GOOD)
    calls = h.model.calls
    later(h, clock, hours=20)
    assert h.model.calls == calls and not alerts(h, "trip_silent")
    later(h, clock, hours=8)  # past the loading time
    assert "no vehicle and driver have been approved" in alerts(h, "trip_late")[0]


def test_a_paused_trip_is_not_forgotten(make, clock):
    h = booked(make)
    h.hold("L1", "This load used up its AI budget.")
    calls = h.model.calls
    later(h, clock, hours=5)
    assert h.model.calls == calls and alerts(h, "trip_silent")


def test_papers_that_run_out_on_the_road_are_reported(make, clock):
    h = booked(make, details(**{**ALL, "puc": "2026-01-07"}), ASSIGN, say("w"))
    hear(h, GOOD.replace("25 Jun 2026", "7 Jan 2026"))
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    later(h, clock, days=3)
    assert "PUC expired on 7 Jan 2026" in alerts(h, "papers")[0]


def test_trips_booked_before_this_version_are_watched_after_the_upgrade(make, clock, tmp_path):
    booked(make).store.close()
    db = sqlite3.connect(tmp_path / "broker.db")
    db.executescript("DROP TABLE trip_facts; DROP INDEX events_by_load; DROP INDEX messages_by_load;")
    db.close()
    clock.forward(hours=3)
    h = make(say("w"))
    h.run()
    assert h.model.calls == 1 and saved_trips.still_needed(h.store, h.store.load("L1"))


# --- by hand -----------------------------------------------------------------------------------
def desk(h, name="Asha"):
    h.store.actor = {"id": "U1", "name": name}
    return Harness(h.store, None, None, h.clock, h.limits, worker=False)


def test_the_broker_adds_details_and_an_expired_paper_still_blocks(make):
    h = booked(make, ASSIGN, say("w"), ASSIGN, say("w"))
    mine = {**{k: v for k, v in ALL.items()}, "driver_phone": "98860 55555", "insurance": "2025-12-31", "vehicle_number": "ka 01 ab 1234"}
    trips.save_details(desk(h), "L1", mine)
    h.store.actor = None
    h.run()
    assert known(h)["vehicle_number"] == "KA01AB1234" and not h.pending_approvals() and "Insurance expired" in last(h)["error"]
    trips.save_details(desk(h), "L1", {"insurance": "2027-04-15"})
    h.store.actor = None
    h.run()
    assert any("Entered by Asha" in w for w in h.pending_approvals()[0]["warnings"])


@pytest.mark.parametrize("bad", [{}, {"vehicle_number": "ABC"}, {"driver_name": "Raju 9886055555"}, {"driver_phone": "12345"}, {"insurance": "15/04/2027"}, {"insurance": "2027-02-31"}])
def test_wrong_details_by_hand_are_refused(make, bad):
    h = booked(make)
    with pytest.raises(ValueError):
        trips.save_details(desk(h), "L1", bad)


def test_the_agent_cannot_undo_what_the_broker_entered(make):
    h = booked(make, details(insurance="2027-04-15"), say("w"), details(insurance="2027-04-15"), say("w"))
    hear(h, GOOD)
    trips.save_details(desk(h), "L1", {"insurance": "2026-02-01"})
    h.store.actor = None
    h.run()
    assert known(h)["insurance"] == "2026-02-01" and "Asha entered this" in last(h)["error"]


def test_changing_an_assigned_vehicle_needs_a_new_approval(make):
    h = assigned(make)
    trips.save_details(desk(h), "L1", {"expected_delivery": "2026-01-09"})
    assert status(h) == "DRIVER_ASSIGNED"
    trips.save_details(desk(h), "L1", {"vehicle_number": "KA05CD6789"})
    assert status(h) == "BOOKED" and "insurance" not in known(h)
    trips.save_details(desk(h), "L1", {k: v for k, v in ALL.items() if k in ("fitness", "insurance", "permit", "puc")})
    h.store.actor, h.model.steps = None, [ASSIGN, say("w")]
    h.run()
    assert h.pending_approvals()[0]["facts"]["vehicle_number"] == "KA05CD6789"


def test_after_loading_only_the_phone_and_delivery_day_can_change(make):
    h = assigned(make)
    trips.set_stage(h, "L1", "loaded")
    with pytest.raises(ValueError):
        trips.save_details(h, "L1", {"vehicle_number": "KA05CD6789"})
    trips.save_details(h, "L1", {"driver_phone": "97410 11111"})
    assert known(h)["driver_phone"] == "+919741011111" and status(h) == "LOADING_COMPLETED"


def test_stage_by_hand_follows_the_same_order(make):
    h = booked(make, details(**ALL), ASSIGN, say("w"))
    with pytest.raises(ValueError):
        trips.set_stage(h, "L1", "loaded")
    hear(h, GOOD)
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    trips.set_stage(h, "L1", "on_the_way")
    with pytest.raises(ValueError):
        trips.set_stage(h, "L1", "loaded")
    assert status(h) == "IN_TRANSIT"


# --- the practice agent ---------------------------------------------------------------------------
def test_the_practice_agent_takes_a_trip_to_delivered(make, clock):
    h = make()
    h.model = PracticeModel()
    hear(h, FULL, phone=SHIPPER)
    hear(h, "46k final, tolls included")
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    hear(h, "KA01AB1234, driver Raju 98860 55555")
    assert "insurance expiry date" in h.channel.sent[-1]["text"]
    hear(h, "fitness 10 Mar 2027, insurance 5/6/2027, permit 20 May 2027, PUC 25 Jun 2026, licence 30 Jul 2030")
    assert "month as a word" in h.channel.sent[-1]["text"]
    hear(h, "insurance 5 June 2027")
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    h.run()
    assert status(h) == "DRIVER_ASSIGNED" and known(h)["driver_name"] == "Raju"
    for text, now in (("loaded", "LOADING_COMPLETED"), ("truck has left", "IN_TRANSIT")):
        hear(h, text)
        assert status(h) == now
    later(h, clock, hours=24)
    assert "delivered?" in h.channel.sent[-1]["text"]
    hear(h, "delivered")
    assert status(h) == "DELIVERED" and [a["kind"] for a in h.alerts()] == ["advance_due"]


def test_the_practice_agent_refuses_expired_papers(make):
    h = make()
    h.model = PracticeModel()
    hear(h, FULL, phone=SHIPPER)
    hear(h, "46k final, tolls included")
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    hear(h, GOOD.replace("15 Apr 2027", "15 Apr 2025"))
    assert not h.pending_approvals() and "Insurance expired" in h.alerts()[-1]["reason"] and "renewed papers" in h.channel.sent[-1]["text"]


def test_news_clears_the_alerts_about_missing_news(make, clock):
    h = assigned(make)
    later(h, clock, hours=30)
    later(h, clock, hours=16)
    assert {"trip_silent", "trip_late"} <= {a["kind"] for a in h.alerts()}
    trips.set_stage(h, "L1", "delivered")
    assert not h.alerts()


# --- a misbehaving model -------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["insurance expired, will renew on 5 Mar 2027", "insurance khatam, renewal applied, 5 Mar 2027 tak ho jayega"])
def test_a_planned_renewal_is_not_an_expiry_date(make, text):
    h = booked(make, details(insurance="2027-03-05"), say("w"))
    hear(h, text)
    assert not known(h) and "renewed" in last(h)["error"]


def test_words_from_before_the_assignment_cannot_move_the_trip(make, clock):
    h = booked(make, details(**ALL), ASSIGN, say("w"))
    hear(h, GOOD + ". Last trip unloading done, truck loaded")
    clock.forward(minutes=5)
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    h.model.steps = [stage("loaded", "M7"), say("w")]
    h.run()
    assert status(h) == "DRIVER_ASSIGNED" and "before the driver was assigned" in last(h)["error"]


def test_the_number_sent_to_the_shipper_is_not_shown_to_the_model_either(make, clock):
    h = assigned(make, call("get_load"), stage("loaded"), say("w"), say("w"))
    assert any(DRIVER in m["text"] for m in h.channel.sent)
    hear(h, "loaded")
    clock.forward(hours=1)
    hear(h, "driver number also 97410-11111", phone=SHARMA)
    seen = "".join(c for c in json.dumps(h.model.seen) + json.dumps(h.store.transcript("L1")) if c not in " -.")
    assert "9886055555" not in seen and "9741011111" not in seen


def test_a_later_delivery_day_that_outlives_the_papers_is_reported(make):
    h = booked(make, details(**{**ALL, "puc": "2026-01-08"}), ASSIGN, say("w"))
    hear(h, GOOD.replace("25 Jun 2026", "8 Jan 2026"))
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    h.model.steps = [say("ok"), details("M9", expected_delivery="2026-01-12"), say("w")]
    h.run()
    hear(h, "will reach 12 Jan")
    assert "PUC expires on 8 Jan 2026" in alerts(h, "papers")[0]


def test_the_page_says_what_is_missing_and_what_is_expired(make):
    h = booked(make, details(**{**ALL, "insurance": "2025-04-15", "driver_phone": False}), say("w"))
    hear(h, GOOD.replace("15 Apr 2027", "15 Apr 2025"))
    shown = trips.view(h, h.store.load("L1"))
    assert "Driver's phone" in shown["waiting_for"] and "valid papers" in shown["waiting_for"] and shown["phones"] == [DRIVER] and shown["ask_at"]
    h.hold("L1", "paused")
    assert trips.view(h, h.store.load("L1"))["ask_at"] is None  # a paused agent asks nobody


def test_papers_sent_for_another_truck_before_the_vehicle_was_known_block_the_card(make):
    h = booked(make, details(insurance="2027-04-15"), say("w"), details("M8", **{**ALL, "insurance": None}), ASSIGN, say("w"))
    hear(h, "KA05CD6789 insurance 15 Apr 2027")
    hear(h, GOOD.replace("insurance 15 Apr 2027, ", ""))
    assert not h.pending_approvals() and "KA05CD6789" in last(h)["error"]


def test_one_message_about_two_trucks_gives_no_vehicle_paper(make):
    h = booked(make, details(vehicle_number="KA01AB1234", insurance="2028-04-15"), say("w"))
    hear(h, "KA01AB1234 insurance 15 Apr 2025, KA05CD6789 insurance 15 Apr 2028")
    assert known(h) == {"vehicle_number": "KA01AB1234"} and "more than one vehicle" in last(h)["not_saved"]["insurance"]


def test_a_card_undone_by_a_new_message_comes_back_soon(make, clock):
    """The transporter writes before the broker has decided. Nobody else's answer is awaited, so there is no long wait."""
    h = booked(make, details(**ALL), ASSIGN, say("w"))
    hear(h, GOOD)
    h.model.steps = [say("w")]
    hear(h, "loaded")
    assert not h.pending_approvals()
    h.model.steps = [ASSIGN, say("w")]
    later(h, clock, minutes=2)
    assert not h.pending_approvals()  # the agent's own turn may still be running
    later(h, clock, minutes=5)
    assert [c["tool"] for c in h.pending_approvals()] == ["assign_driver"]


def test_the_practice_agent_does_not_repeat_what_the_app_has_told_the_broker(make):
    h = booked(make)
    h.model = PracticeModel()
    hear(h, "delivered")
    assert len([a for a in h.alerts() if "no driver has been assigned" in a["reason"].lower()]) == 1
    assert "receipt" not in h.channel.sent[-1]["text"]  # the app did not accept that it was delivered
