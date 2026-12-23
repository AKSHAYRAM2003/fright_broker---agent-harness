"""The broker's rule: give the other transporters time to answer, then propose the best price."""
import json

from harness.model.practice import PracticeModel
from harness.model.scripted import call, say
from harness.policy.limits import Limits
from tests.conftest import FULL, PATIL, SHARMA, SHIPPER
from tests.integration.test_safety import BOOK, SOURCED

WAIT = Limits()
SHARMA_PRICE, PATIL_PRICE = call("record_quote", message_id="M4", amount=46000), call("record_quote", message_id="M5", amount=45000)


def first_price(make, *more):
    h = make(*SOURCED, SHARMA_PRICE, *more, limits=WAIT)
    h.receive(SHIPPER, FULL)
    h.run()
    h.receive(SHARMA, "46k final")
    h.run()
    return h


def due(h):
    return h.store.rows("SELECT * FROM wakeups WHERE kind='prices_due' AND status='pending'")


def last_error(h):
    return [r for m in h.store.transcript("L1") if m["role"] == "tool" and not (r := json.loads(m["content"]))["ok"]][-1]["error"]


def later(h, clock, **kw):
    clock.forward(**kw)
    h.run()


def test_no_booking_card_while_others_may_still_answer(make):
    h = first_price(make, BOOK, say("waiting"))
    assert not h.pending_approvals() and "TR_03" in last_error(h) and "11:30 AM" in last_error(h)


def test_the_app_wakes_the_agent_when_the_wait_is_over_even_if_it_set_a_long_reminder(make, clock):
    h = first_price(make, call("schedule_follow_up", minutes=120, reason="chase"), say("waiting"), BOOK, say("sent"))
    later(h, clock, minutes=29)
    assert not h.pending_approvals()
    later(h, clock, minutes=1)
    [card] = h.pending_approvals()
    assert card["facts"]["amount"] == 46000 and not due(h)


def test_no_wait_once_everyone_has_given_a_price(make):
    h = first_price(make, say("waiting"), PATIL_PRICE, call("book_transporter", quote_id="Q2"), say("sent"))
    h.receive(PATIL, "45000 total")
    h.run()
    assert h.pending_approvals()[0]["facts"]["amount"] == 45000 and not due(h)


def test_a_reply_without_a_price_still_counts_as_waiting(make):
    h = first_price(make, say("waiting"), BOOK, say("waiting"))
    h.receive(PATIL, "ok ji will check and tell")
    h.run()
    assert not h.pending_approvals() and len(due(h)) == 1


def test_asking_one_more_transporter_moves_the_wait(make, clock):
    h = first_price(make, say("waiting"), call("send_rate_request", transporter_ids=["TR_04"]), say("waiting"), BOOK, say("sent"))
    clock.forward(minutes=20)
    h.tell_agent("L1", "Ask TR_04 too")
    h.run()
    later(h, clock, minutes=15)
    assert not h.pending_approvals() and len(due(h)) == 1
    later(h, clock, minutes=15)
    assert len(h.pending_approvals()) == 1


def test_the_broker_can_end_the_wait(make):
    h = first_price(make, say("waiting"), BOOK, say("sent"))
    h.tell_agent("L1", "Do not wait, go with Sharma")
    h.run()
    assert len(h.pending_approvals()) == 1


def test_a_card_stays_open_when_another_transporter_is_asked(make):
    h = first_price(make, say("waiting"), BOOK, say("sent"), call("send_rate_request", transporter_ids=["TR_04"]), say("ok"))
    for text in ("Go with Sharma", "Ask TR_04 as well"):
        h.tell_agent("L1", text)
        h.run()
    assert len(h.pending_approvals()) == 1


def test_the_card_says_when_a_cheaper_price_is_open(make):
    h = first_price(make, say("waiting"), PATIL_PRICE, BOOK, say("sent"))
    h.receive(PATIL, "45000 total")
    h.run()
    assert any("cheaper" in w and "45,000" in w for w in h.pending_approvals()[0]["warnings"])


def test_booking_cancels_the_waiting_time(make):
    h = first_price(make, say("waiting"), BOOK, say("sent"))
    h.tell_agent("L1", "Go with Sharma")
    h.run()
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    assert not due(h)


def test_the_practice_agent_waits_too(make, clock):
    h = make(limits=WAIT)
    h.model = PracticeModel()
    for phone, text in ((SHIPPER, FULL), (SHARMA, "46k final")):
        h.receive(phone, text)
        h.run()
    assert not h.pending_approvals()
    later(h, clock, minutes=31)
    assert h.pending_approvals()[0]["facts"]["amount"] == 46000
