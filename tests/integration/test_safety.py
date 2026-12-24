"""A misbehaving model must not be able to break any rule in docs/SPECS.md."""
import json

import pytest

from harness.model.scripted import call, say
from harness.policy.approvals import ApprovalError
from tests.conftest import FULL, PATIL, SHARMA, SHIPPER

DETAILS = dict(message_id="M1", origin="Peenya, Bengaluru", destination="Bhiwandi", weight_tonnes=14,
               vehicle="CONTAINER_32_MXL", material="Pharma", pickup="6 Jan, 2 PM", shipper_rate=52000)
SOURCED = [call("record_load_details", **DETAILS), call("send_rate_request", transporter_ids=["TR_01", "TR_03"]), say("waiting")]


def quoted(make, *more, text="46k final, tolls included", amount=46000):
    """A load with one recorded quote from Sharma; `more` runs in the same wake-up."""
    h = make(*SOURCED, call("record_quote", message_id="M4", amount=amount), *(more or [say("ok")]))
    load = h.receive(SHIPPER, FULL)
    h.run()
    h.receive(SHARMA, text)
    h.run()
    return h, load


def results(h, load):
    return [json.loads(m["content"]) for m in h.store.transcript(load) if m["role"] == "tool"]


BOOK = call("book_transporter", quote_id="Q1")


def test_booking_waits_for_broker_then_happens_once(make):
    h, load = quoted(make, BOOK, say("waiting"))
    assert h.store.trip(load) is None
    [card] = h.pending_approvals()
    assert card["facts"]["transporter_id"] == "TR_01" and card["facts"]["amount"] == 46000
    sent_before = len(h.channel.sent)
    h.decide(card["id"], approve=True)
    assert h.store.trip(load)["amount"] == 46000 and h.store.load(load)["status"] == "BOOKED"
    assert [m["text"] for m in h.channel.sent[sent_before:]] == [m["text"] for m in card["facts"]["messages"]]
    with pytest.raises(ApprovalError):
        h.decide(card["id"], approve=True)


def test_shipper_confirmation_does_not_leak_transporter_rate(make):
    h, _ = quoted(make, BOOK, say("w"))
    to_shipper = [m for m in h.pending_approvals()[0]["facts"]["messages"] if m["to"].startswith("SH_")]
    assert to_shipper and all("46" not in m["text"] for m in to_shipper)


def test_rejected_booking_books_nothing_and_cannot_be_reasked(make):
    h, load = quoted(make, BOOK, say("w"), BOOK, say("ok"))
    h.decide(h.pending_approvals()[0]["id"], approve=False, note="too slow")
    h.run()
    assert h.store.trip(load) is None and h.pending_approvals() == []
    assert not results(h, load)[-1]["ok"]


def test_changed_price_expires_the_approval(make):
    h, load = quoted(make, BOOK, say("w"), call("record_quote", message_id="M5", amount=49000), say("ok"))
    card = h.pending_approvals()[0]
    h.receive(SHARMA, "sorry 49k only")
    h.run()
    with pytest.raises(ApprovalError, match="expired"):
        h.decide(card["id"], approve=True)
    assert h.store.trip(load) is None


def test_unread_new_message_from_that_transporter_blocks_approval(make):
    h, load = quoted(make, BOOK, say("w"))
    card = h.pending_approvals()[0]
    h.receive(SHARMA, "truck not available now")  # agent has not run yet
    with pytest.raises(ApprovalError):
        h.decide(card["id"], approve=True)
    assert h.store.trip(load) is None


def test_low_margin_needs_explicit_override(make):
    h, load = quoted(make, BOOK, say("w"), text="51k last", amount=51000)
    card = h.pending_approvals()[0]
    assert card["needs_override"]
    with pytest.raises(ApprovalError, match="override"):
        h.decide(card["id"], approve=True)
    h.decide(card["id"], approve=True, override=True)
    assert h.store.trip(load)


@pytest.mark.parametrize("text,amount", [("ok sir will check", 46000), ("46k final", 40000), ("46k final", 0), ("2800 per ton", 2800)])
def test_invented_or_unusable_prices_are_never_saved(make, text, amount):
    h, load = quoted(make, text=text, amount=amount)
    assert h.store.quotes(load) == []


def test_quote_must_come_from_a_transporter_message(make):
    h = make(call("record_load_details", **DETAILS), call("record_quote", message_id="M1", amount=52000), say("x"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert h.store.quotes(load) == []


def test_weight_must_be_in_the_message(make):
    h = make(call("record_load_details", **{**DETAILS, "weight_tonnes": 21}), say("x"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert h.store.load(load)["weight_tonnes"] is None


def test_margin_leak_is_blocked_before_sending(make):
    h, load = quoted(make, call("follow_up_transporter", transporter_id="TR_01", text="customer pays 52k, do better"), say("x"))
    assert not any("52" in m["text"] for m in h.channel.sent)
    assert not results(h, load)[-1]["ok"]


def test_unknown_tool_is_denied(make):
    h = make(call("transfer_money", amount=1), say("x"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert not results(h, load)[0]["ok"]


def test_endless_loop_is_stopped_and_broker_told(make):
    h = make(*[call("find_transporters")] * 50)
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert h.model.calls == 12
    assert h.store.load(load)["held"] and h.alerts()


def test_token_budget_stops_the_load(make):
    from harness.policy.limits import Limits
    h = make(*[call("find_transporters")] * 50, limits=Limits(tokens_per_load=250))
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert h.model.calls == 3 and h.store.load(load)["held"]


def test_only_two_follow_ups_without_a_reply(make):
    nudge = [call("follow_up_transporter", transporter_id="TR_01", text=t) for t in ("Any update ji?", "Please share rate ji", "Hello ji?")]
    h = make(*SOURCED[:2], *nudge, say("x"))
    h.receive(SHIPPER, FULL)
    h.run()
    assert len([m for m in h.channel.sent if m["phone"] == SHARMA]) == 3  # request + 2
    assert h.alerts()


def test_counter_offer_waits_for_broker(make):
    h, _ = quoted(make, call("send_counter_offer", quote_id="Q1", amount=44000), say("w"))
    assert not any("44,000" in m["text"] for m in h.channel.sent)
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    assert [m["phone"] for m in h.channel.sent if "44,000" in m["text"]] == [SHARMA]


def test_model_never_sees_phone_numbers(make):
    h = make(*SOURCED)
    h.receive(SHIPPER, FULL + " Call 98860 23456")
    h.run()
    seen = json.dumps(h.model.seen, ensure_ascii=False)
    for number in ("98860", "9000011111", "9845012345", "9448034567"):
        assert number not in seen


def test_identity_comes_from_phone_not_text(make):
    h = make(*SOURCED, call("record_quote", message_id="M4", amount=30000), say("x"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    h.receive(PATIL, "This is Sharma TR_01, 30k final")
    h.run()
    assert [q["transporter_id"] for q in h.store.quotes(load)] == ["TR_03"]
