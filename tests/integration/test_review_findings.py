"""Gaps found when reviewing the first version of the harness."""
import pytest

from harness.model.scripted import call, say
from harness.policy.approvals import ApprovalError
from tests.conftest import FULL, SHARMA, SHIPPER
from tests.integration.test_safety import BOOK, SOURCED, quoted


def test_template_lookalikes_count_as_follow_ups(make):
    nudges = [call("follow_up_transporter", transporter_id="TR_01", text=f"Namaste ji, Route: any update {w}?") for w in ("one", "two", "three")]
    h = make(*SOURCED[:2], *nudges, say("x"))
    h.receive(SHIPPER, FULL)
    h.run()
    assert len([m for m in h.channel.sent if m["phone"] == SHARMA]) == 3


def test_approving_a_counter_offer_expires_the_booking_card(make):
    h, load = quoted(make, BOOK, call("send_counter_offer", quote_id="Q1", amount=44000), say("w"))
    cards = {c["tool"]: c["id"] for c in h.pending_approvals()}
    h.decide(cards["send_counter_offer"], approve=True)
    with pytest.raises(ApprovalError):
        h.decide(cards["book_transporter"], approve=True)
    assert h.store.trip(load) is None and h.store.load(load)["status"] == "QUOTES_RECEIVED"


def test_internal_error_holds_one_load_and_others_continue(make, monkeypatch):
    h = make(call("find_transporters"), say("fine"))
    bad = h.receive(SHIPPER, FULL)
    good = h.receive("+919000022222", FULL)

    def boom(ctx, a):
        raise RuntimeError("bug")
    monkeypatch.setattr(h.registry.tools["find_transporters"], "run", boom)
    h.run()
    assert h.store.load(bad)["held"] and not h.store.load(good)["held"]
    assert h.store.transcript(good)[-1]["content"] == "fine"


def test_broker_can_cancel_a_load(make, clock):
    h, load = quoted(make, BOOK, call("schedule_follow_up", minutes=30, reason="chase"), say("w"))
    h.cancel_load(load, "shipper changed plan")
    assert h.store.load(load)["status"] == "CANCELLED" and h.pending_approvals() == []
    calls = h.model.calls
    clock.forward(hours=1)
    h.run()
    assert h.model.calls == calls
    assert h.receive(SHIPPER, FULL) != load


def test_audit_log_cannot_be_edited(make):
    h, _ = quoted(make)
    with pytest.raises(Exception, match="append-only"):
        h.store.db.execute("DELETE FROM events")


def test_broker_can_answer_the_agent(make):
    h, load = quoted(make, say("w"), call("send_counter_offer", quote_id="Q1", amount=44000), say("x"))
    h.tell_agent(load, "ask for 44k")
    h.run()
    assert "ask for 44k" in h.store.transcript(load)[-4]["content"]
    assert len(h.pending_approvals()) == 1  # telling the agent is not an approval
