import hashlib
import hmac
import json
import threading
from http.client import HTTPConnection

import httpx
import pytest

from harness import serve
from harness.channels import whatsapp as wa
from harness.channels.base import ChannelError, DownloadError, MaybeSent
from harness.memory.directory import add_transporter
from harness.model.scripted import call, say
from harness.runtime import inbox
from tests.conftest import FULL, PATIL, SHARMA, SHIPPER
from tests.integration.test_media import START, last_event

SECRET, NUMBER = "app-secret", "555"
AFTER_HELLO = [call("record_load_details", message_id="M2", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL", shipper_rate=52000), *START[1:]]
ALLOWED = {SHIPPER, SHARMA, PATIL}


class Meta:
    """Stands in for WhatsApp's servers."""

    def __init__(self):
        self.sent, self.answer, self.media = [], None, {"77": ("audio/ogg", b"sound")}
        self.host = "https://lookaside.fbsbx.com/x"

    def __call__(self, request):
        assert request.headers["authorization"] == "Bearer token"
        if request.method == "POST":
            self.sent.append(json.loads(request.content))
            if isinstance(self.answer, Exception):
                raise self.answer
            return self.answer or httpx.Response(200, json={"messages": [{"id": f"wamid.{len(self.sent)}"}]})
        if request.url.host == "graph.facebook.com":
            media = self.media.get(request.url.path.split("/")[-1])
            return httpx.Response(200, json={"url": self.host, "mime_type": media[0]}) if media else httpx.Response(404, json={})
        return httpx.Response(200, content=next(iter(self.media.values()))[1])


@pytest.fixture
def meta():
    return Meta()


@pytest.fixture
def channel(meta):
    return wa.WhatsApp("token", NUMBER, ALLOWED, transport=httpx.MockTransport(meta))


def payload(*messages, statuses=(), number=NUMBER):
    value = {"messaging_product": "whatsapp", "metadata": {"phone_number_id": number},
             "contacts": [{"wa_id": m["from"], "profile": {"name": "Someone"}} for m in messages if "from" in m]}
    return {"entry": [{"id": "1", "changes": [{"field": "messages", "value": {**value, "messages": list(messages), "statuses": list(statuses)}}]}]}


def msg(phone, body=None, id="in1", **more):
    return {"id": id, "from": phone.strip("+"), "timestamp": "1", "type": "text", **({"text": {"body": body}} if body is not None else {}), **more}


def deliver(h, *messages, **kw):
    inbox.save(h.store, json.dumps(payload(*messages, **kw)))
    inbox.process(h)
    h.run()


def status(name, id="wamid.1", **more):
    return {"id": id, "status": name, "timestamp": "2", "recipient_id": SHARMA.strip("+"), **more}


def quoting(make, channel, *more):
    h = make(*AFTER_HELLO, *more, channel=channel)
    deliver(h, msg(SHARMA, "hello", id="in0"))  # opens the 24 hour window
    deliver(h, msg(SHIPPER, FULL))
    return h


# --- webhook ------------------------------------------------------------
def sign(raw, secret=SECRET):
    return "sha256=" + hmac.new(secret.encode(), raw, hashlib.sha256).hexdigest()


def test_only_meta_signed_requests_are_accepted():
    assert wa.signed(b"x", sign(b"x"), "old," + SECRET)
    for header in (sign(b"y"), sign(b"x", "other"), "", None, "sha256=", "sha256=é"):
        assert not wa.signed(b"x", header, SECRET)
    assert not wa.signed(b"x", sign(b"x", ""), "")


@pytest.fixture
def server(tmp_path, make):
    make().store.close()
    s = serve.webhook(0, tmp_path / "broker.db", SECRET, "verify-me")
    threading.Thread(target=s.serve_forever, daemon=True).start()
    yield s
    s.shutdown()
    s.server_close()


def ask(server, method, path, body=None, headers={}):
    c = HTTPConnection("127.0.0.1", server.server_port, timeout=5)
    c.request(method, path, body, headers)
    r = c.getresponse()
    return r.status, r.read()


def test_webhook_saves_before_answering_and_refuses_everything_else(server, make, channel):
    raw = json.dumps(payload(msg(SHIPPER, FULL))).encode()
    path = "/webhooks/whatsapp"
    assert ask(server, "GET", path + "?hub.mode=subscribe&hub.verify_token=verify-me&hub.challenge=42") == (200, b"42")
    assert ask(server, "GET", path + "?hub.mode=subscribe&hub.verify_token=wrong&hub.challenge=42")[0] == 403
    assert ask(server, "POST", path, raw, {"X-Hub-Signature-256": sign(raw, "bad")})[0] == 401
    assert ask(server, "POST", "/other", raw, {"X-Hub-Signature-256": sign(raw)})[0] == 404
    assert ask(server, "POST", path, b"", {"Content-Length": str(10**9)})[0] == 413
    h = make(channel=channel)
    assert not h.store.rows("SELECT * FROM inbox")
    assert ask(server, "POST", path, raw, {"X-Hub-Signature-256": sign(raw)})[0] == 200
    assert len(h.store.rows("SELECT * FROM inbox")) == 1
    inbox.process(h)
    assert h.store.load("L1") and not h.store.rows("SELECT * FROM inbox")


def test_webhook_only_listens_on_this_machine(server):
    assert server.server_address[0] == "127.0.0.1"


# --- receiving ----------------------------------------------------------
def test_repeated_delivery_is_one_message(make, channel):
    h = make(say("ok"), channel=channel)
    deliver(h, msg(SHIPPER, FULL))
    deliver(h, msg(SHIPPER, FULL))
    assert len(h.store.rows("SELECT * FROM messages")) == 1


def test_strangers_and_other_business_numbers_are_ignored(make, channel):
    h = make(channel=channel)
    deliver(h, msg("+919111111111", "secret text"))
    deliver(h, msg(SHIPPER, FULL), number="999")
    assert not h.store.rows("SELECT * FROM messages") and len(h.alerts()) == 1
    assert "secret text" not in str(h.store.rows("SELECT * FROM events")) and "9111111111" not in h.alerts()[0]["reason"]


def test_sender_without_a_phone_number_is_reported(make, channel):
    h = make(channel=channel)
    deliver(h, {"id": "x", "from_user_id": "IN.1", "timestamp": "1", "type": "text", "text": {"body": "hi"}})
    assert not h.store.rows("SELECT * FROM messages") and "phone number" in h.alerts()[0]["reason"]


@pytest.mark.parametrize("message,text", [
    (msg(SHIPPER, type="button", button={"text": "Yes"}), "Yes"),
    (msg(SHIPPER, type="interactive", interactive={"type": "button_reply", "button_reply": {"id": "1", "title": "Yes"}}), "Yes"),
    (msg(SHIPPER, type="location", location={"latitude": 12.97, "longitude": 77.59, "name": "Peenya"}), "[shared a location: Peenya]"),
    (msg(SHIPPER, type="document", document={"id": "9", "mime_type": "application/pdf", "caption": "rate 52000"}), "rate 52000\n[sent a document that the app cannot open]"),
    (msg(SHIPPER, type="unsupported", errors=[{"code": 131051}]), "[sent a message that the app cannot open]")])
def test_other_kinds_of_message_become_honest_text(make, channel, message, text):
    h = make(say("ok"), channel=channel)
    deliver(h, message)
    assert h.store.message("M1")["text"] == text


def test_a_thumbs_up_is_not_a_message(make, channel):
    h = make(channel=channel)
    deliver(h, msg(SHIPPER, type="reaction", reaction={"message_id": "wamid.1", "emoji": "👍"}))
    assert not h.store.rows("SELECT * FROM messages")


def test_one_broken_item_does_not_lose_the_others(make, channel):
    h = make(say("ok"), channel=channel)
    inbox.save(h.store, "not json")
    inbox.save(h.store, json.dumps({"entry": [{"changes": [{"field": "messages", "value": 5}]}]}))
    deliver(h, msg(SHIPPER, FULL))
    assert h.store.message("M1") and [a["kind"] for a in h.alerts()] == ["inbox"]
    assert len(h.store.rows("SELECT * FROM inbox WHERE status='failed'")) == 2


def test_voice_note_is_downloaded_then_read(make, channel):
    h = quoting(make, channel, call("record_quote", message_id="M4", amount=46000), say("done"))
    h.model.readings = ["46000 final", "46000 final"]
    deliver(h, msg(SHARMA, id="in2", type="audio", audio={"id": "77", "mime_type": "audio/ogg; codecs=opus", "voice": True}))
    assert [q["amount"] for q in h.store.quotes("L1")] == [46000] and h.store.media("M4")["content"] == b"sound"


def test_failed_download_blocks_booking_then_the_agent_asks_to_type(make, channel, meta, clock):
    h = quoting(make, channel, say("asked"))
    meta.media = {}
    deliver(h, msg(SHARMA, id="in2", type="audio", audio={"id": "77", "mime_type": "audio/ogg"}))
    assert h.store.unread_media("L1", "TR_01")
    for _ in range(2):
        clock.forward(minutes=5)
        h.run()
    assert not h.store.unread_media("L1", "TR_01") and "could not be read" in last_event(h)["message_text"]


@pytest.mark.parametrize("host", ["https://evil.com/x", "http://lookaside.fbsbx.com/x", "https://fbsbx.com.evil.com/x", "https://a@evil.com/.fbsbx.com"])
def test_the_token_is_sent_only_to_meta(channel, meta, host):
    meta.host = host
    with pytest.raises(DownloadError):
        channel.download("77")


def test_too_large_or_strange_media_is_refused(channel, meta, monkeypatch):
    monkeypatch.setattr(wa, "MAX_BYTES", 3)
    with pytest.raises(DownloadError):
        channel.download("77")
    with pytest.raises(DownloadError):
        channel.download("../me")


# --- sending ------------------------------------------------------------
def test_message_is_sent_with_our_own_id(channel, meta):
    assert channel.send(SHARMA, "hi", "M5") == "wamid.1"
    assert meta.sent[0]["to"] == "919845012345" and meta.sent[0]["biz_opaque_callback_data"] == "M5" and meta.sent[0]["text"]["body"] == "hi"


def test_nobody_outside_the_test_list_is_ever_messaged(channel, meta):
    with pytest.raises(ChannelError, match="test list"):
        channel.send("+919111111111", "hi", "M5")
    assert not meta.sent


@pytest.mark.parametrize("answer,error", [
    (httpx.Response(400, json={"error": {"code": 131047, "message": "x"}}), ChannelError), (httpx.Response(401, json={"error": {"code": 190}}), ChannelError),
    (httpx.ConnectError("no"), ChannelError), (httpx.ReadTimeout("slow"), MaybeSent), (httpx.Response(500), MaybeSent), (httpx.Response(200, text="?"), MaybeSent)])
def test_certain_and_uncertain_failures_are_told_apart(channel, meta, answer, error):
    meta.answer = answer
    with pytest.raises(error) as e:
        channel.send(SHARMA, "hi", "M5")
    assert "token" not in str(e.value).lower() or "access" in str(e.value)


def test_uncertain_send_is_not_repeated_and_is_settled_by_the_delivery_report(make, channel, meta):
    h = make(*AFTER_HELLO, channel=channel)
    deliver(h, msg(SHARMA, "hello", id="in0"))
    meta.answer = httpx.ReadTimeout("slow")
    deliver(h, msg(SHIPPER, FULL))
    out = h.store.row("SELECT * FROM messages WHERE direction='out'")
    assert out["status"] == "unknown" and any(a["kind"] == "send_unknown" for a in h.alerts())
    h.run()
    assert len(meta.sent) == 1
    deliver(h, statuses=[status("delivered", id="wamid.z", biz_opaque_callback_data=out["id"])])
    assert h.store.message(out["id"])["status"] == "delivered" and not any(a["kind"] == "send_unknown" for a in h.alerts())


def test_delivery_reports_only_move_forward(make, channel):
    h = quoting(make, channel)
    out = h.store.row("SELECT * FROM messages WHERE direction='out'")["id"]
    for name, now in [("read", "read"), ("delivered", "read"), ("failed", "read"), ("nonsense", "read")]:
        deliver(h, statuses=[status(name)])
        assert h.store.message(out)["status"] == now


def test_failed_delivery_is_explained_to_the_broker(make, channel):
    h = quoting(make, channel)
    deliver(h, statuses=[status("failed", errors=[{"code": 131047, "title": "x"}])])
    assert h.store.row("SELECT * FROM messages WHERE direction='out'")["status"] == "failed"
    assert "24 hours" in h.alerts()[-1]["reason"]


def test_report_for_another_person_is_ignored(make, channel):
    h = quoting(make, channel)
    out = h.store.row("SELECT * FROM messages WHERE direction='out'")["id"]
    deliver(h, statuses=[{**status("read", id="wamid.other", biz_opaque_callback_data=out), "recipient_id": "919111111111"}])
    assert h.store.message(out)["status"] == "sent"


def test_people_who_have_not_written_for_a_day_are_not_messaged(make, channel, meta):
    h = make(*START, channel=channel)
    deliver(h, msg(SHIPPER, FULL))
    assert not meta.sent and "24 hours" in h.alerts()[-1]["reason"]


# --- replies ------------------------------------------------------------
def test_reply_to_a_message_finds_its_load(make, channel):
    other = "+919000033333"
    channel.allowed.add(other)
    h = make(*AFTER_HELLO, call("record_load_details", message_id="M4", origin="Peenya", destination="Bhiwandi", weight_tonnes=14, vehicle="CONTAINER_32_MXL"),
             call("send_rate_request", transporter_ids=["TR_01"]), say("waiting"), say("noted"), channel=channel)
    deliver(h, msg(SHARMA, "hello", id="in0"))
    deliver(h, msg(SHIPPER, FULL))
    deliver(h, msg(other, FULL, id="in5"))
    assert [m["load_id"] for m in h.store.rows("SELECT * FROM messages WHERE direction='out' ORDER BY seq")] == ["L1", "L2"]
    deliver(h, msg(SHARMA, "46000", id="in6"))
    assert h.store.row("SELECT * FROM messages WHERE external_id=seal('in6')")["load_id"] is None
    deliver(h, msg(SHARMA, "46000", id="in7", context={"id": "wamid.2"}))
    assert h.store.row("SELECT * FROM messages WHERE external_id=seal('in7')")["load_id"] == "L2"


# --- setup --------------------------------------------------------------
def test_settings_are_all_required():
    env = {"WHATSAPP_TOKEN": "t", "WHATSAPP_PHONE_NUMBER_ID": "5", "WHATSAPP_APP_SECRET": "s", "WHATSAPP_VERIFY_TOKEN": "v", "WHATSAPP_ALLOWED_NUMBERS": "+91 90000 11111"}
    assert wa.from_env(env).allowed == {SHIPPER}
    for k in env:
        with pytest.raises(ValueError, match=k):
            wa.from_env({**env, k: ""})


def test_adding_a_transporter(make):
    s = make().store
    id_ = add_transporter(s, "98860 99999", "New Carriers", ["BLR-HYD"])
    assert s.contact(id_)["kind"] == "transporter" and s.contact(id_)["phone"] == "+919886099999"
    with pytest.raises(ValueError, match="already"):
        add_transporter(s, "+919886099999", "Again", ["BLR-HYD"])
    with pytest.raises(ValueError, match="BLR-BHW"):
        add_transporter(s, "+919886099998", "Bad lane", ["Bengaluru"])


def test_a_whole_booking_over_whatsapp(server, make, channel, meta, capsys):
    """Meta's signed posts in, the broker typing in the terminal, real WhatsApp requests out."""
    h = make(*AFTER_HELLO, call("record_quote", message_id="M4", amount=46000, tolls_included=True), call("book_transporter", quote_id="Q1"), say("waiting"), say("booked"),
             channel=channel)

    def post(*messages):
        raw = json.dumps(payload(*messages)).encode()
        assert ask(server, "POST", serve.PATH, raw, {"X-Hub-Signature-256": sign(raw)})[0] == 200

    class Typed:
        """Each step runs once the loop has dealt with the one before."""
        steps = iter([lambda: post(msg(SHARMA, "hello", id="a")), lambda: post(msg(SHIPPER, FULL, id="b")),
                      lambda: post(msg(SHARMA, "46000 final, tolls included", id="c")), lambda: "approve AP1", lambda: "", lambda: "status", lambda: "quit"])

        def get(self, timeout):
            return next(self.steps)()
    serve.run(h, Typed())
    out = capsys.readouterr().out
    assert h.store.load("L1")["status"] == "BOOKED" and "NEEDS YOUR APPROVAL" in out and "L1 BOOKED" in out
    assert [m["to"] for m in meta.sent][:2] == ["919845012345"] * 2 and all(m["status"] != "queued" for m in h.store.rows("SELECT * FROM messages"))
