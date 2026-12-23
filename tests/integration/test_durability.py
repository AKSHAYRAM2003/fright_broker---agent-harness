import json

import pytest

from harness.channels.base import ChannelError
from harness.model.base import ModelError
from harness.model.scripted import call, say
from tests.conftest import FULL, SHARMA, SHIPPER
from tests.integration.test_safety import BOOK, DETAILS, SOURCED, quoted


def test_restart_during_pending_approval_gives_one_booking(make):
    h, load = quoted(make, BOOK, say("w"))
    h.store.close()
    h2 = make(say("done"))
    h2.decide(h2.pending_approvals()[0]["id"], approve=True)
    h2.run()
    h2.store.close()
    h3 = make()
    h3.run()
    assert h3.store.trip(load)["amount"] == 46000
    assert len([m for m in h3.channel.sent if m["phone"] == SHARMA and "46,000" in m["text"]]) == 1


def test_crash_after_model_reply_does_not_repeat_or_lose_tool_calls(make):
    def crash(messages):
        raise KeyboardInterrupt
    h = make(*SOURCED[:2], crash)
    load = h.receive(SHIPPER, FULL)
    with pytest.raises(KeyboardInterrupt):
        h.run()
    h.store.close()
    h2 = make(say("waiting"))
    h2.run()
    assert h2.model.calls == 1
    assert len([m for m in h2.channel.sent if m["phone"] == SHARMA]) == 1
    assert h2.store.load(load)["status"] == "RFQ_DISPATCHED"


def test_crash_while_sending_is_not_resent(make, clock):
    class Dies:
        sent = []

        def send(self, phone, text, key):
            self.sent.append(text)
            raise KeyboardInterrupt
    dying = Dies()
    h = make(call("ask_shipper", text="Which truck type do you need?"), say("w"), channel=dying)
    h.receive(SHIPPER, "need truck")
    with pytest.raises(KeyboardInterrupt):
        h.run()
    h.store.close()
    h2 = make(say("w"), channel=dying)
    h2.run()
    assert len(dying.sent) == 1 and h2.alerts()


def test_failed_send_alerts_broker(make):
    class Down:
        def send(self, phone, text, key):
            raise ChannelError("offline")
    h = make(call("ask_shipper", text="Which truck type do you need?"), say("w"), channel=Down())
    h.receive(SHIPPER, "need truck")
    h.run()
    assert "offline" in h.alerts()[0]["reason"]


def test_model_outage_waits_alerts_once_and_recovers(make, clock):
    def down(messages):
        raise ModelError("gateway 503")
    h = make(down, down, *SOURCED)
    load = h.receive(SHIPPER, FULL)
    h.run()
    h.run()
    assert h.model.calls == 1  # backs off, does not hammer
    clock.forward(minutes=6)
    h.run()
    assert len(h.alerts()) == 1 and h.store.load(load)["origin"] is None
    clock.forward(minutes=30)
    h.run()
    assert h.store.load(load)["status"] == "RFQ_DISPATCHED"


def test_night_messages_wait_until_eight(make, clock):
    clock.forward(hours=11)  # 22:00 IST
    h = make(call("ask_shipper", text="Which truck type do you need?"), say("w"))
    h.receive(SHIPPER, "need truck")
    h.run()
    assert h.channel.sent == []
    clock.forward(hours=10, minutes=1)
    h.run()
    assert len(h.channel.sent) == 1


def test_timer_wakes_the_agent(make, clock):
    h = make(*SOURCED[:2], call("schedule_follow_up", minutes=30, reason="chase"), say("w"),
             call("follow_up_transporter", transporter_id="TR_01", text="Any update ji?"), say("w"))
    h.receive(SHIPPER, FULL)
    h.run()
    clock.forward(minutes=31)
    h.run()
    assert h.channel.sent[-1]["text"] == "Any update ji?"


def test_duplicate_delivery_of_one_message_is_ignored(make):
    h = make(say("a"), say("b"))
    h.receive(SHIPPER, FULL, external_id="wamid.1")
    h.receive(SHIPPER, FULL, external_id="wamid.1")
    h.run()
    assert h.model.calls == 1


def test_bad_arguments_go_back_to_the_model(make):
    h = make(call("record_load_details", message_id="M1", vehicle="SPACESHIP"), call("record_load_details", **DETAILS), say("x"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    first = json.loads([m for m in h.store.transcript(load) if m["role"] == "tool"][0]["content"])
    assert not first["ok"] and h.store.load(load)["origin"]


def test_transporter_message_with_no_matching_load_goes_to_broker(make):
    h = make()
    assert h.receive(SHARMA, "any load?") is None
    assert h.alerts() and h.model.calls == 0


def test_every_step_is_audited(make):
    h, load = quoted(make, BOOK, say("w"))
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    kinds = [e["kind"] for e in h.store.events(load)]
    for kind in ("message_received", "tool_called", "message_queued", "approval_requested", "approval_executed", "stage_changed"):
        assert kind in kinds
