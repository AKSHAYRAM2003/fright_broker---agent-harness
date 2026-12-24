import json

import pytest

from harness.model.base import Media, ModelError
from harness.model.scripted import ScriptedModel, call, say
from tests.conftest import FULL, SHARMA, SHIPPER

VOICE = Media("voice", "audio/ogg; codecs=opus", b"sound")
PHOTO = Media("image", "image/jpeg", b"picture")
START = [call("record_load_details", message_id="M1", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL", shipper_rate=52000),
         call("send_rate_request", transporter_ids=["TR_01"]), say("waiting")]


def quoting(make, *readings, media=VOICE, amount=46000, more=(), caption=""):
    h = make(*START, call("record_quote", message_id="M3", amount=amount), *more, say("done"))
    h.model.readings = list(readings)
    h.receive(SHIPPER, FULL)
    h.run()
    h.receive(SHARMA, caption, media=media)
    h.run()
    return h


def last_event(h):
    return next(json.loads(m["content"]) for m in reversed(h.store.transcript("L1")) if m["role"] == "user")["events"][-1]


def errors(h):
    return [e["data"]["error"] for e in h.store.events("L1") if e["kind"] == "tool_called" and e["data"]["error"]]


def test_price_in_a_voice_note_is_saved_when_both_readings_agree(make):
    h = quoting(make, "46000 final, toll included", "46,000 final toll included")
    assert [q["amount"] for q in h.store.quotes("L1")] == [46000]
    assert last_event(h)["source"] == "voice note, written down by AI" and h.usage("L1")["calls"] >= 6


def test_price_is_refused_when_the_two_readings_differ(make):
    h = quoting(make, "46000 final", "64000 final")
    assert not h.store.quotes("L1") and "two readings" in errors(h)[0]
    assert last_event(h)["unclear_numbers"] == [46000, 64000]


def test_number_next_to_an_unclear_word_is_not_trusted(make):
    h = quoting(make, "1 lakh [unclear] 46000", "1 lakh [unclear] 46000")
    assert not h.store.quotes("L1")


def test_booking_card_tells_the_broker_to_listen(make):
    h = quoting(make, "46000 final", "46000 final", more=[call("book_transporter", quote_id="Q1")])
    assert any("voice note" in w and "Listen" in w for w in h.pending_approvals()[0]["warnings"])


def test_photo_with_a_caption(make):
    h = quoting(make, "Rate slip\nRs 46,000", "Handwritten note\n46000/-", media=PHOTO, caption="total rate ji")
    assert h.store.quotes("L1") and last_event(h)["message_text"].startswith("total rate ji\nRate slip")


def test_phone_numbers_in_a_reading_do_not_reach_the_agent(make):
    quoted = quoting(make, "46000, call 98450 12345", "46000, call 98450 12345")
    assert "98450" not in json.dumps(quoted.model.seen)


@pytest.mark.parametrize("readings", [["UNREADABLE", "UNREADABLE"], ["46000", "UNREADABLE"]])
def test_unreadable_note_wakes_the_agent_to_ask_for_text(make, readings):
    h = quoting(make, *readings)
    assert "could not be read" in last_event(h)["message_text"] and not h.store.quotes("L1")


def test_reader_outage_is_retried_then_the_sender_is_asked_to_type(make, clock):
    h = quoting(make, *[ModelError("down")] * 3)
    assert last_event(h)["kind"] == "message" and "voice" not in json.dumps(last_event(h)), "nothing new until it is read"
    for _ in range(2):
        clock.forward(minutes=10)
        h.run()
    assert "could not be read" in last_event(h)["message_text"] and any(a["kind"] == "media" for a in h.alerts())


def test_first_reading_is_not_paid_for_twice(make, clock):
    h = quoting(make, "46000 final", ModelError("down"), "46000 final")
    assert not h.store.quotes("L1")
    clock.forward(minutes=10)
    h.run()
    assert h.store.quotes("L1") and h.model.readings == []


def test_without_a_reader_the_sender_is_asked_to_type(make):
    h = quoting(make)
    assert "could not be read" in last_event(h)["message_text"] and any(a["kind"] == "media" for a in h.alerts())


@pytest.mark.parametrize("media", [Media("voice", "application/x-msdownload", b"x"), Media("image", "image/png", b"x" * (16 * 1024 * 1024 + 1)), Media("image", "image/png", b"")])
def test_wrong_type_or_size_is_never_sent_to_a_model(make, media):
    h = quoting(make, "46000", "46000", media=media)
    assert len(h.model.readings) == 2 and "could not be read" in last_event(h)["message_text"]


def test_unheard_voice_note_blocks_booking(make, clock):
    h = make(*START, call("record_quote", message_id="M3", amount=46000), say("ok"), call("book_transporter", quote_id="Q1"), say("ok"))
    h.model.readings = [ModelError("down")]
    h.receive(SHIPPER, FULL)
    h.run()
    h.receive(SHARMA, "46k final")
    h.run()
    h.receive(SHARMA, "", media=VOICE)
    h.tell_agent("L1", "book it")
    h.run()
    assert not h.pending_approvals() and "not been read yet" in errors(h)[0]


def test_held_load_does_not_spend_on_readings(make):
    h = make(*START, say("x"))
    h.model.readings = ["46000", "46000"]
    h.receive(SHIPPER, FULL)
    h.run()
    h.hold("L1", "stop")
    h.receive(SHARMA, "", media=VOICE)
    h.run()
    assert len(h.model.readings) == 2


def test_media_waiting_survives_a_restart(make):
    h = make(*START)
    h.receive(SHIPPER, FULL)
    h.run()
    h.receive(SHARMA, "", media=VOICE)
    h2 = make(call("record_quote", message_id="M3", amount=46000), say("ok"))
    h2.model.readings = ["46000 final", "46000 final"]
    h2.run()
    assert h2.store.quotes("L1")


def test_one_reading_alone_proves_nothing(make):
    h = quoting(make, "46000 final", ModelError("down"))
    assert h.store.evidence(h.store.message("M3")).money == set()


def test_a_bug_while_reading_stops_only_that_load(make):
    h = quoting(make)
    h.model.readings, h.model.read = ["x"], lambda *a: 1 / 0
    h.receive("+919000022222", "", media=PHOTO)
    h.receive("+919000033333", FULL)
    h.run()
    assert "ZeroDivisionError" in h.store.load("L2")["held"] and h.store.transcript("L3")
