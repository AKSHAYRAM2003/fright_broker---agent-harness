"""Writing to somebody who has not written for a day: WhatsApp then takes only templates that Meta approved."""
import json

import httpx
import pytest

from harness.channels import templates
from harness.channels import whatsapp as wa
from harness.model.scripted import call, say
from tests.conftest import FULL, SHARMA, SHIPPER
from tests.integration.test_media import START, errors, last_event
from tests.integration.test_whatsapp import ALLOWED, NUMBER, Meta, deliver, msg, status

DETAILS = START[0]
QUOTE_SHIPPER = [DETAILS, call("send_customer_quote", amount=52000), say("waiting")]


@pytest.fixture
def meta():
    return Meta()


@pytest.fixture
def channel(meta):
    return wa.WhatsApp("token", NUMBER, ALLOWED, transport=httpx.MockTransport(meta), business="Asha Freight", templates=True)


def sent(meta):
    return [(m["type"], m["template"]["name"] if m["type"] == "template" else m["text"]["body"]) for m in meta.sent]


def out(h, kind=None):
    return [m for m in h.store.rows("SELECT * FROM messages WHERE direction='out' ORDER BY seq") if kind in (None, m["kind"])]


def quoted_late(make, clock, *more):
    """The broker approves a price for the shipper a day after the shipper last wrote."""
    def _go(channel):
        h = make(*QUOTE_SHIPPER, *more, channel=channel)
        deliver(h, msg(SHIPPER, FULL))
        clock.forward(hours=25)
        h.decide("AP1", True)
        return h
    return _go


def test_a_rate_request_goes_out_as_a_template_with_the_same_words(make, channel, meta):
    h = make(*START, channel=channel)
    deliver(h, msg(SHIPPER, FULL))
    body = meta.sent[0]["template"]
    assert meta.sent[0]["type"] == "template" and body["name"] == templates.RATE_REQUEST and body["language"] == {"code": "en"}
    params = [p["text"] for p in body["components"][0]["parameters"]]
    assert templates.render(templates.RATE_REQUEST, params) == out(h)[0]["text"] and "Peenya" in params and out(h)[0]["status"] == "sent"
    assert not [a for a in h.alerts() if a["kind"] == "send_failed"]


def test_template_values_cannot_break_metas_rules(make, channel, meta):
    h = make(call("record_load_details", message_id="M1", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL", material="pharma\n\nin     boxes"),
             START[1], say("ok"), channel=channel)
    deliver(h, msg(SHIPPER, FULL))
    assert "pharma in boxes" in [p["text"] for p in meta.sent[0]["template"]["components"][0]["parameters"]]


def test_inside_the_day_the_same_request_is_an_ordinary_message(make, channel, meta):
    h = make(call("record_load_details", message_id="M2", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL"), *START[1:], channel=channel)
    deliver(h, msg(SHARMA, "hello", id="in0"))
    deliver(h, msg(SHIPPER, FULL))
    assert meta.sent[0]["type"] == "text"


def test_anything_else_waits_until_they_answer_and_is_then_sent_exactly(make, channel, meta, clock):
    h = quoted_late(make, clock, say("noted"))(channel)
    assert sent(meta) == [("template", templates.MESSAGE_WAITING)]
    waiting = out(h, "approved")[0]
    assert waiting["status"] == "waiting" and any(a["kind"] == "waiting_reply" for a in h.alerts())
    deliver(h, msg(SHIPPER, "OK", id="in2"))
    assert sent(meta)[1] == ("text", waiting["text"]) and h.store.message(waiting["id"])["status"] == "sent"
    assert not any(a["kind"] == "waiting_reply" for a in h.alerts())


def test_the_agent_is_told_that_ok_is_not_an_answer(make, channel, clock):
    h = quoted_late(make, clock, say("noted"))(channel)
    deliver(h, msg(SHIPPER, "OK", id="in2"))
    assert "not an answer" in last_event(h)["note"] and out(h, "approved")[0]["id"] in last_event(h)["note"]


def test_ok_to_open_the_chat_never_accepts_a_price_they_had_not_seen(make, channel, clock):
    book = call("book_transporter", quote_id="Q1")
    h = make(DETAILS, call("send_rate_request", transporter_ids=["TR_01"]), say("waiting"), call("record_quote", message_id="M3", amount=46000), call("send_customer_quote", amount=52000), say("waiting"),
             book, say("must wait"), book, say("waiting"), channel=channel)
    deliver(h, msg(SHIPPER, FULL))
    deliver(h, msg(SHARMA, "46000 final", id="in9"))
    clock.forward(hours=25)
    h.decide("AP1", True)
    deliver(h, msg(SHIPPER, "OK", id="in2"))
    assert not h.pending_approvals() and "had not seen" in errors(h)[-1]
    deliver(h, msg(SHIPPER, "yes, 52000 is fine", id="in3"))
    assert h.pending_approvals()[0]["tool"] == "book_transporter"


def test_they_are_asked_only_once_however_much_is_waiting(make, channel, meta, clock):
    h = quoted_late(make, clock)(channel)
    h.store.queue_message("L1", "SH_1", "Another thing", "approved", h.store.now())
    h.run()
    clock.forward(hours=20)
    h.run()
    assert len(meta.sent) == 1 and [m["status"] for m in out(h, "approved")] == ["waiting", "waiting"]


def test_someone_who_never_answers_is_asked_twice_at_most(make, channel, meta, clock):
    h = quoted_late(make, clock)(channel)
    for _ in range(4):
        clock.forward(hours=25)
        h.store.queue_message("L1", "SH_1", f"More at {clock()}", "approved", h.store.now())
        h.run()
    assert len(meta.sent) == 2


def test_a_cancelled_load_sends_nothing_that_was_waiting(make, channel, meta, clock):
    h = quoted_late(make, clock, say("ok"))(channel)
    h.cancel_load("L1")
    deliver(h, msg(SHIPPER, "OK", id="in2"))
    assert out(h, "approved")[0]["status"] == "cancelled" and len(meta.sent) == 1


def test_a_waiting_message_survives_a_restart(make, channel, meta, clock):
    h = quoted_late(make, clock)(channel)
    h = make(say("noted"), channel=channel)
    h.run()
    assert len(meta.sent) == 1
    deliver(h, msg(SHIPPER, "OK", id="in2"))
    assert len(meta.sent) == 2


def test_when_the_first_template_fails_the_message_does_not_wait_silently(make, channel, meta, clock):
    h = make(*QUOTE_SHIPPER, channel=channel)
    deliver(h, msg(SHIPPER, FULL))
    clock.forward(hours=25)
    meta.answer = httpx.Response(400, json={"error": {"code": 132001}})
    h.decide("AP1", True)
    assert "template" in next(a for a in h.alerts() if a["kind"] == "send_failed")["reason"]


def test_a_trip_question_they_had_not_seen_is_not_answered_by_ok(make, channel, clock):
    from harness.tools.registry import Context
    from harness.tools.trip import last_question
    h = quoted_late(make, clock, say("noted"))(channel)
    deliver(h, msg(SHIPPER, "OK", id="in2"))
    m = h.store.row("SELECT * FROM messages WHERE external_id=seal('in2')")
    assert "52,000" not in last_question(Context(h.store, "L1", h.limits), m)


# --- stop -----------------------------------------------------------------
@pytest.mark.parametrize("word", ["STOP", " stop. ", "Unsubscribe", "opt out"])
def test_stop_ends_all_messages_to_them(make, channel, meta, clock, word):
    h = quoted_late(make, clock, say("ok"))(channel)
    deliver(h, msg(SHIPPER, word, id="in2"))
    assert len(meta.sent) == 1 and out(h, "approved")[0]["status"] == "cancelled" and any(a["kind"] == "opted_out" for a in h.alerts())
    h.store.queue_message("L1", "SH_1", "One more", "approved", h.store.now())
    h.run()
    assert len(meta.sent) == 1 and "asked not to be contacted" in h.alerts()[-1]["reason"]


def test_stop_inside_a_sentence_is_an_ordinary_message(make, channel):
    h = make(say("ok"), channel=channel)
    deliver(h, msg(SHIPPER, "truck will stop at Hubli"))
    assert not any(a["kind"] == "opted_out" for a in h.alerts())


def test_start_allows_messages_again(make, channel):
    h = make(say("a"), say("b"), channel=channel)
    deliver(h, msg(SHIPPER, "stop"))
    deliver(h, msg(SHIPPER, "START", id="in2"))
    assert not h.store.contact("SH_1")["opted_out"] and not any(a["kind"] == "opted_out" for a in h.alerts())


def test_a_transporter_who_said_stop_is_not_asked_for_rates(make, channel, meta):
    h = make(call("record_load_details", message_id="M2", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL"),
             call("find_transporters"), *START[1:], channel=channel)
    deliver(h, msg(SHARMA, "stop", id="in0"))
    deliver(h, msg(SHIPPER, FULL))
    assert not meta.sent and "not to be contacted" in errors(h)[0]
    found = next(json.loads(m["content"]) for m in h.store.transcript("L1") if m["role"] == "tool" and "transporters" in m["content"])
    assert "TR_01" not in str(found)


# --- setting them up at Meta --------------------------------------------------
def test_templates_follow_metas_rules():
    for t in templates.ALL.values():
        assert not t.body.startswith("{{") and not t.body.endswith("}}") and len(t.body) <= 1024
        assert [f"{{{{{i + 1}}}}}" in t.body for i in range(len(t.examples))] == [True] * len(t.examples) and f"{{{{{len(t.examples) + 1}}}}}" not in t.body


def test_delivery_reports_count_for_templates_too(make, channel):
    h = make(*START, channel=channel)
    deliver(h, msg(SHIPPER, FULL))
    deliver(h, statuses=[status("read")])
    assert out(h)[0]["status"] == "read"
