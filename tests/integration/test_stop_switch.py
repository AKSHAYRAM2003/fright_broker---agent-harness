"""While sending is paused nothing goes out and no AI runs; nothing is lost and nothing goes out twice."""
import json


from harness.cli import command
from harness.memory import stops
from harness.model.base import Reading
from harness.model.scripted import call, say
from harness.runtime.harness import Harness
from tests.conftest import FULL, SHIPPER
from tests.integration.test_media import VOICE
from tests.integration.test_safety import BOOK, SOURCED, quoted

ASK = call("ask_shipper", text="Which truck type do you need?")


def desk(h):
    """The dashboard: another connection to the same data, which never sends."""
    return Harness(h.store, None, None, h.clock, worker=False)


def kinds(h):
    return [e["kind"] for e in h.store.rows("SELECT * FROM events ORDER BY seq")]


def test_nothing_is_sent_while_paused_and_everything_goes_once_after(make):
    h, load = quoted(make, BOOK, say("w"))
    sent = len(h.channel.sent)
    h.pause_all()
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    h.run()
    assert len(h.channel.sent) == sent and h.store.load(load)["status"] == "BOOKED"
    h.resume_all()
    h.run()
    h.run()
    keys = [m["key"] for m in h.channel.sent]
    assert len(keys) == sent + 2 and len(set(keys)) == len(keys)


def test_the_ai_does_not_run_while_paused_but_messages_are_kept(make):
    h = make(*SOURCED)
    h.pause_all()
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert h.model.calls == 0 and h.store.message("M1")["text"] == FULL and h.store.load(load)["held"] is None
    h.resume_all()
    h.run()
    assert h.store.load(load)["status"] == "RFQ_DISPATCHED"


def test_photos_and_voice_notes_are_not_read_while_paused(make):
    h = make(say("ok"))
    h.model.readings = ["Need a truck", "Need a truck"]
    h.pause_all()
    h.receive(SHIPPER, "", media=VOICE)
    h.run()
    assert len(h.model.readings) == 2
    h.resume_all()
    h.run()
    assert h.model.readings == [] and h.store.message("M1")["text"] == "Need a truck"


def test_pausing_between_two_readings_stops_the_second(make):
    h = make(say("ok"))

    def read(media, attempt=0):
        h.pause_all()
        return Reading("Need a truck", 100, model="scripted")
    h.model.readings, h.model.read = ["x"], read
    h.receive(SHIPPER, "", media=VOICE)
    h.run()
    assert h.store.media("M1")["readings"] == ["Need a truck"] and h.store.media("M1")["status"] == "waiting"


def test_pausing_while_the_model_is_thinking_does_nothing_it_decided(make):
    def paused_meanwhile(messages):
        desk(h).pause_all()
        return ASK
    h = make(paused_meanwhile, say("w"))
    load = h.receive(SHIPPER, "need truck")
    h.run()
    assert h.model.calls == 1 and not h.channel.sent and not h.store.row("SELECT 1 FROM messages WHERE direction='out'")
    h.resume_all()
    h.run()
    assert [m["text"] for m in h.channel.sent] == ["Which truck type do you need?"] and h.store.load(load)["held"] is None


def test_pausing_in_the_middle_of_sending_stops_the_rest(make):
    h = make(*SOURCED)
    send, sent = h.channel.send, h.channel.sent

    def pause_after_first(phone, text, key):
        desk(h).pause_all()
        return send(phone, text, key)
    h.channel.send = pause_after_first
    h.receive(SHIPPER, FULL)
    h.run()
    assert len(sent) == 1
    h.channel.send = send
    h.resume_all()
    h.run()
    assert len(sent) == 2 and len({m["key"] for m in sent}) == 2


def test_a_pause_survives_a_restart(make):
    h = make()
    h.pause_all()
    h.receive(SHIPPER, FULL)
    h.store.queue_message("L1", "SH_1", "hello", "approved", h.store.now())
    h.store.close()
    h2 = make(say("w"))
    h2.run()
    assert not h2.channel.sent and h2.model.calls == 0 and stops.paused(h2.store)


def test_resuming_at_night_waits_for_the_morning(make, clock):
    h = make(ASK, say("w"))
    h.receive(SHIPPER, "need truck")
    h.model.complete, think = (lambda m, t: (desk(h).pause_all(), think(m, t))[1]), h.model.complete
    h.run()
    h.model.complete = think
    desk(h).resume_all()
    h._finish_tool_calls("L1")  # the question is now saved to be sent
    h.pause_all()
    clock.forward(hours=11)  # 22:00 IST
    h.resume_all()
    h.run()
    assert not h.channel.sent
    clock.forward(hours=10, minutes=1)
    h.run()
    assert len(h.channel.sent) == 1


def test_a_message_overdue_after_the_app_was_off_also_waits_for_the_morning(make, clock):
    h = make()
    h.receive(SHIPPER, FULL)
    h.store.queue_message("L1", "SH_1", "hello", "chat", h.store.now())
    clock.forward(hours=11)
    h._flush()
    assert not h.channel.sent and h.store.message("M2")["send_after"].startswith("2026-01-06T02:30")


def test_the_wait_for_other_prices_starts_when_the_request_really_goes_out(make, clock):
    h = make()
    h.receive(SHIPPER, FULL)
    h.pause_all()
    h.store.queue_message("L1", "TR_01", "rate?", "request", h.store.now())
    clock.forward(hours=2)
    h.resume_all()
    assert h.store.message("M2")["send_after"] == h.store.now()


def test_cancelling_a_load_while_paused_also_drops_its_approved_messages(make):
    h, load = quoted(make, BOOK, say("w"))
    sent = len(h.channel.sent)
    h.pause_all()
    h.decide(h.pending_approvals()[0]["id"], approve=True)
    h.cancel_load(load)
    h.resume_all()
    h.run()
    assert len(h.channel.sent) == sent


def test_who_paused_and_when_is_on_record_once(make):
    h = make()
    h.store.actor = {"id": "U1", "name": "Asha"}
    h.pause_all()
    h.pause_all()
    assert stops.paused(h.store)["by"] == "Asha"
    h.resume_all()
    h.resume_all()
    assert kinds(h).count("sending_paused") == kinds(h).count("sending_resumed") == 1
    e = h.store.row("SELECT * FROM events WHERE kind='sending_resumed'")
    assert e["data"]["by"] == "Asha" and e["created_at"]


def test_terminal_commands(make, capsys):
    h = make()
    load = h.receive(SHIPPER, FULL)
    h.hold(load, "test")
    command(h, "pause", "help")
    assert stops.paused(h.store)["by"] == "the terminal"
    command(h, f"resume {load}", "help")
    assert h.store.load(load)["held"] is None and stops.paused(h.store)
    command(h, "resume-all", "help")
    assert not stops.paused(h.store)


def test_the_model_cannot_pause_or_resume(make):
    h = make(call("resume_all"), call("pause_all"), say("w"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert not any(json.loads(m["content"])["ok"] for m in h.store.transcript(load) if m["role"] == "tool")
