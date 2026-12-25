"""Waiting costs nothing: the agent sets one reminder or asks the broker, and its turn is over."""
import json

import pytest

from harness.model.base import Media
from harness.model.scripted import call, say
from harness.policy.limits import Limits
from harness.tools.freight import TOOLS
from harness.tools.registry import ToolRegistry

from tests.conftest import FULL, SHARMA, SHIPPER
from tests.integration.test_safety import SOURCED

ASK = call("ask_shipper", text="Namaste ji, please confirm the pickup time.")
LOOK = call("get_load")


def remind(minutes, reason="wait for them"):
    return call("schedule_follow_up", minutes=minutes, reason=reason)


def arrive(h, text=FULL):
    h.receive(SHIPPER, text)
    h.run()


def reminders(h):
    return [w["data"]["reason"] for w in h.store.rows("SELECT * FROM wakeups WHERE kind='timer' AND status='pending'")]


def test_setting_a_reminder_ends_the_turn(make):
    h = make(ASK, remind(30), LOOK)
    arrive(h)
    assert h.model.calls == 2 and h.store.transcript("L1")[-1]["role"] == "assistant"
    h.run()
    assert h.model.calls == 2  # the turn counts as finished


def test_a_failed_action_beside_the_reminder_is_shown_first(make):
    h = make([call("record_quote", message_id="M9", amount=46000), remind(30)], say("noted"))
    arrive(h)
    assert h.model.calls == 2


def test_a_new_reminder_replaces_the_old_one(make):
    h = make(remind(600, "first"), remind(30, "second"))
    arrive(h)
    arrive(h, "Any update?")
    assert reminders(h) == ["second"]


def test_the_agent_can_see_its_reminder(make):
    h = make(ASK, remind(30, "wait for the pickup time"), say("ok"))
    arrive(h)
    arrive(h, "Any update?")
    assert "wait for the pickup time" in h.model.seen[-1][-1]["content"]


def test_looking_twice_at_the_same_thing_ends_the_turn(make):
    h = make(ASK, *[LOOK] * 20)
    arrive(h)
    assert h.model.calls == 3 and not h.store.load("L1")["held"]


def test_looking_once_does_not_end_the_turn(make):
    h = make(LOOK, ASK, LOOK, say("done"))
    arrive(h)
    assert h.model.calls == 4 and len(h.channel.sent) == 1


def test_after_booking_the_app_keeps_the_time():
    offered = lambda status: {t["function"]["name"] for t in ToolRegistry(TOOLS, Limits()).schemas(status)}
    assert "schedule_follow_up" in offered("RFQ_DISPATCHED")
    assert all("schedule_follow_up" not in offered(s) for s in ("BOOKED", "DRIVER_ASSIGNED", "IN_TRANSIT", "DELIVERED"))


# --- the amounts the app read are given to the model, so it does not ask again for a clear price ---
def heard(h):
    [event] = json.loads(h.model.seen[-1][-1]["content"])["events"]
    return event.get("amounts")


@pytest.mark.parametrize("text,amounts", [("46 hazaar total lagega", [46000]), ("1 lakh 46 hazaar total lagega", [146000]), ("46k final", [46000]),
                                          ("2800 per ton lagega", None), ("45-46k", None), ("ok bhai gaadi hai", None), ("chhiyalis hazaar", None)])
def test_the_model_is_told_which_amounts_the_app_read(make, text, amounts):
    h = make(*SOURCED[:2], say("w"), say("w"))
    arrive(h)
    h.receive(SHARMA, text)
    h.run()
    assert heard(h) == amounts


def test_an_amount_two_readings_disagree_on_is_not_given(make):
    h = make(*SOURCED[:2], say("w"), say("w"))
    arrive(h)
    h.model.readings = ["46000 final", "48000 final"]
    h.receive(SHARMA, "", media=Media("image", "image/jpeg", b"photo"))
    h.run()
    assert heard(h) is None


NUDGE = call("follow_up_transporter", transporter_id="TR_01", text="Namaste ji, please share the total in digits.")


def replied(make, text, *steps):
    h = make(*SOURCED[:2], say("w"), *steps)
    arrive(h)
    h.receive(SHARMA, text)
    h.run()
    return h


def asked(h):
    return sum(m["text"].startswith("Namaste ji, please share the total") for m in h.channel.sent)


def test_a_clear_price_is_saved_before_anyone_is_asked_again(make):
    h = replied(make, "1 lakh 46 hazaar total", NUDGE, call("record_quote", message_id="M4", amount=146000), say("ok"))
    assert "146000" in h.model.seen[-2][-1]["content"] and asked(h) == 0
    assert [q["amount"] for q in h.store.quotes("L1")] == [146000]


def test_the_agent_may_still_ask_when_the_number_was_not_a_price(make):
    assert asked(replied(make, "party 52000 de rahi hai kya?", NUDGE, NUDGE, say("ok"))) == 1


def test_asking_after_the_price_was_saved_is_fine(make):
    assert asked(replied(make, "46000", call("record_quote", message_id="M4", amount=46000), NUDGE, say("ok"))) == 1


@pytest.mark.parametrize("text", ["2800 per ton", "45-46k", "46k ya 48k", "ok bhai"])
def test_an_unclear_price_may_be_asked_about_at_once(make, text):
    assert asked(replied(make, text, NUDGE, say("ok"))) == 1
