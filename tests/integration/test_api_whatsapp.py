"""Real WhatsApp in the dashboard: each broker connects their own number, and one webhook serves them all."""
import json
import secrets

import httpx
import pytest

from harness.api.app import create_app
from harness.api.whatsapp import MetaApp
from harness.channels import templates
from harness.memory.vault import Vault, new_key
from harness.model.practice import PracticeModel
from harness.policy.limits import Limits
from tests.conftest import FULL, PATIL, SHARMA, SHIPPER
from tests.integration.test_api import PASSWORD, Person, Service
from tests.integration.test_whatsapp import msg, payload, sign, status

SECRET, VERIFY = "app-secret", "verify-me"
HOOK = "/webhooks/whatsapp"


class Meta:
    """WhatsApp's servers for two brokers. A token opens only its own number and account."""

    def __init__(self):
        self.owns = {"token-a": ("111", "911"), "token-b": ("222", "922")}
        self.sent, self.templates, self.subscribed, self.made = [], {"911": {}, "922": {}}, [], []

    def approve(self, account="911"):
        self.templates[account] = {name: "APPROVED" for name in templates.ALL}

    def __call__(self, r):
        number, account = self.owns.get(r.headers["authorization"].removeprefix("Bearer "), (None, None))
        path = r.url.path.split("/")[2:]
        if not number:
            return httpx.Response(401, json={"error": {"code": 190}})
        if path[0] not in (number, account):
            return httpx.Response(400, json={"error": {"code": 100}})
        if path == [number, "messages"]:
            self.sent.append((number, json.loads(r.content)))
            return httpx.Response(200, json={"messages": [{"id": f"wamid.{len(self.sent)}"}]})
        if path == [number]:
            return httpx.Response(200, json={"id": number, "display_phone_number": f"+91 80000 00{number}", "verified_name": "Asha Freight"})
        if path == [account, "phone_numbers"]:
            return httpx.Response(200, json={"data": [{"id": number}]})
        if path == [account, "subscribed_apps"]:
            self.subscribed.append(account)
            return httpx.Response(200, json={"success": True})
        if path == [account, "message_templates"] and r.method == "GET":
            return httpx.Response(200, json={"data": [{"name": n, "status": s, "language": "en"} for n, s in self.templates[account].items()]})
        if path == [account, "message_templates"]:
            body = json.loads(r.content)
            self.made.append(body)
            self.templates[account][body["name"]] = "PENDING"
            return httpx.Response(200, json={"id": "1", "status": "PENDING"})
        return httpx.Response(404, json={"error": {"code": 100}})


class Live(Service):
    def __init__(self, path, clock, meta, vault=True):
        self.meta, self.key = meta, Vault(new_key()) if vault else None
        super().__init__(path, clock)

    def app_for(self, **kw):
        return create_app(self.path, lambda: self.model(), self.clock, limits=Limits(price_wait_minutes=0), vault=self.key,
                          whatsapp=MetaApp(SECRET, VERIFY, transport=httpx.MockTransport(self.meta)))

    def invite(self):
        from datetime import timedelta

        from harness.api.accounts import Accounts
        return Accounts(self.path / "accounts.db", self.clock).new_invite(timedelta(days=1))

    def hook(self, body, secret=SECRET, raw=None):
        raw = raw if raw is not None else json.dumps(body).encode()
        r = self.browser().post(HOOK, content=raw, headers={"X-Hub-Signature-256": sign(raw, secret), "X-HappyFreight": ""})
        self.settle()
        return r


class Owner(Person):
    def __init__(self, service, email, business):
        super().__init__(service, email)
        assert self.post("/signup", business=business, name="Asha", email=email, password=PASSWORD, invite=service.invite()).status_code == 200

    def connect(self, token="token-a", number="111", account="911", **more):
        return self.post("/whatsapp", token=token, number_id=number, account_id=account, **more)


@pytest.fixture
def meta():
    return Meta()


@pytest.fixture
def service(tmp_path, clock, meta):
    s = Live(tmp_path, clock, meta)
    yield s
    s.stop()


@pytest.fixture
def asha(service):
    return Owner(service, "asha@example.com", "Asha Freight")


@pytest.fixture
def ravi(service):
    return Owner(service, "ravi@example.com", "Ravi Roadlines")


# --- connecting ---------------------------------------------------------------
def test_connecting_checks_the_number_with_meta_and_asks_for_the_templates(asha, meta):
    assert asha.get("/whatsapp")["state"] == "simulated"
    assert asha.connect().status_code == 200
    seen = asha.get("/whatsapp")
    assert (seen["state"], seen["number"], seen["name"]) == ("connected", "+91 80000 00111", "Asha Freight")
    assert meta.subscribed == ["911"] and {t["name"] for t in meta.made} == set(templates.ALL) and {t["status"] for t in seen["templates"]} == {"PENDING"}
    made = next(t for t in meta.made if t["name"] == templates.RATE_REQUEST)
    assert made["category"] == "UTILITY" and made["components"][0]["example"]["body_text"] == [list(templates.ALL[templates.RATE_REQUEST].examples)]


def test_a_wrong_token_or_number_connects_nothing(asha, meta):
    assert "access token" in asha.connect(token="nonsense").json()["detail"]
    assert asha.connect(number="222").status_code == 400
    assert asha.connect(account="922").status_code == 400
    assert asha.connect(number="111/../x").status_code == 400
    assert asha.get("/whatsapp")["state"] == "simulated" and not meta.subscribed


def test_the_token_is_never_shown_and_never_saved_readably(service, asha):
    asha.connect()
    assert "token-a" not in json.dumps(asha.get("/whatsapp"))
    assert not [p for p in service.path.rglob("*") if p.is_file() and b"token-a" in p.read_bytes()]


def test_connecting_needs_encryption(tmp_path, clock, meta):
    s = Live(tmp_path, clock, meta, vault=False)
    try:
        r = Owner(s, "asha@example.com", "Asha Freight").connect()
        assert r.status_code == 400 and "DATA_KEY" in r.json()["detail"]
    finally:
        s.stop()


def test_only_the_owner_can_connect_or_disconnect(service, asha):
    dev = asha.hire("Dev", "dev@example.com")
    assert dev.post("/whatsapp", token="token-a", number_id="111", account_id="911").status_code == 403
    assert dev.http.delete("/api/whatsapp").status_code == 403 and dev.get("/whatsapp")["state"] == "simulated"


def test_a_number_belongs_to_one_broker(asha, ravi):
    asha.connect()
    r = ravi.connect()
    assert r.status_code == 400 and "another account" in r.json()["detail"]


def test_test_loads_must_be_closed_first_so_they_never_reach_real_people(service, asha, meta):
    asha.post("/transporters", phone=SHARMA, name="Sharma", lanes=["BLR-BHW"])
    asha.post("/simulate", phone=SHIPPER, text=FULL)
    r = asha.connect()
    assert r.status_code == 400 and "test load" in r.json()["detail"]
    asha.post("/loads/L1/cancel")
    assert asha.connect().status_code == 200 and not meta.sent


def test_nothing_can_be_simulated_on_a_real_number(asha):
    asha.connect()
    assert asha.post("/simulate", phone=SHIPPER, text=FULL).status_code == 409
    asha.http.delete("/api/whatsapp")
    assert asha.post("/simulate", phone=SHIPPER, text=FULL).status_code == 409


# --- a load over real WhatsApp ---------------------------------------------------
def working(asha, meta):
    meta.approve()
    asha.connect()
    asha.post("/transporters", phone=SHARMA, name="Sharma Road Carriers", contact="Ramesh", lanes=["BLR-BHW"])


def test_a_whole_load_from_message_to_booking(service, asha, meta):
    working(asha, meta)
    assert service.hook(payload(msg(SHIPPER, FULL), number="111")).status_code == 200
    assert meta.sent[0][0] == "111" and meta.sent[0][1]["template"]["name"] == templates.RATE_REQUEST
    service.hook(payload(msg(SHARMA, "46000 final, toll included", id="in2"), number="111"))
    card = asha.get("/desk")["approvals"][0]
    assert asha.post(f"/approvals/{card['id']}/decision", approve=True, override=card["needs_override"]).status_code == 200
    assert asha.get("/loads/L1")["status"] == "BOOKED" and "booking confirmed" in meta.sent[-2][1]["text"]["body"]


def test_brokers_never_see_each_others_messages(service, asha, ravi, meta):
    working(asha, meta)
    ravi.connect("token-b", "222", "922")
    both = payload(msg(SHIPPER, FULL), number="111")
    both["entry"] += payload(msg(PATIL, "Need truck Pune to Delhi", id="in7"), number="222")["entry"]
    service.hook(both)
    assert [m["text"] for m in asha.get("/messages") if m["direction"] == "in"] == [FULL]
    assert [m["text"] for m in ravi.get("/messages") if m["direction"] == "in"] == ["Need truck Pune to Delhi"]
    assert {n for n, _ in meta.sent} <= {"111", "222"} and all(b["to"] != SHARMA.strip("+") for n, b in meta.sent if n == "222")


def test_delivery_reports_reach_the_dashboard(service, asha, meta):
    working(asha, meta)
    service.hook(payload(msg(SHIPPER, FULL), number="111"))
    service.hook(payload(statuses=[status("read")], number="111"))
    assert next(m for m in asha.get("/loads/L1")["messages"] if m["direction"] == "out")["status"] == "read"


def test_the_same_delivery_twice_is_one_message(service, asha, meta):
    working(asha, meta)
    for _ in range(2):
        service.hook(payload(msg(SHIPPER, FULL), number="111"))
    assert len(asha.get("/desk")["loads"]) == 1 and len(meta.sent) == 1


def test_everything_continues_after_a_restart(service, asha, meta):
    working(asha, meta)
    service.hook(payload(msg(SHIPPER, FULL), number="111"))
    service.restart()
    asha.reconnect()
    service.hook(payload(msg(SHARMA, "46000 final", id="in2"), number="111"))
    assert asha.get("/whatsapp")["state"] == "connected" and asha.get("/desk")["approvals"]


def test_a_test_list_keeps_everyone_else_out(service, asha, meta):
    meta.approve()
    asha.connect(only=[SHIPPER])
    asha.post("/transporters", phone=SHARMA, name="Sharma", lanes=["BLR-BHW"])
    service.hook(payload(msg(PATIL, FULL, id="in5"), number="111"))
    assert not asha.get("/desk")["loads"] and any(a["kind"] == "stranger" for a in asha.get("/desk")["alerts"])
    service.hook(payload(msg(SHIPPER, FULL), number="111"))
    assert not meta.sent and any("test list" in a["reason"] for a in asha.get("/desk")["alerts"])
    asha.http.patch("/api/whatsapp", json={"only": []})
    service.hook(payload(msg(PATIL, FULL, id="in6"), number="111"))
    assert len(asha.get("/desk")["loads"]) == 2


def test_disconnecting_forgets_the_token_and_stops_sending(service, asha, meta):
    working(asha, meta)
    service.hook(payload(msg(SHIPPER, FULL), number="111"))
    before = len(meta.sent)
    assert asha.http.delete("/api/whatsapp").status_code == 200
    service.hook(payload(msg(SHARMA, "46000 final", id="in2"), number="111"))
    assert asha.get("/whatsapp")["state"] == "disconnected" and len(meta.sent) == before and not asha.get("/desk")["approvals"]
    assert asha.connect().status_code == 200  # with real loads still open: they belong to these people
    service.hook(payload(msg(SHARMA, "46000 final", id="in3"), number="111"))
    assert asha.get("/desk")["approvals"]


def test_a_new_approval_at_meta_is_picked_up_by_checking_again(asha, meta):
    asha.connect()
    meta.approve()
    assert asha.post("/whatsapp/check").status_code == 200
    assert {t["status"] for t in asha.get("/whatsapp")["templates"]} == {"APPROVED"}


# --- the webhook ------------------------------------------------------------------
def test_meta_can_confirm_the_address(service):
    ask = lambda token: service.browser().get(HOOK, params={"hub.mode": "subscribe", "hub.verify_token": token, "hub.challenge": "42"})
    assert (ask(VERIFY).status_code, ask(VERIFY).text) == (200, "42") and ask("wrong").status_code == 403


def test_only_meta_can_post(service, asha, meta):
    working(asha, meta)
    assert service.hook(payload(msg(SHIPPER, FULL), number="111"), secret="other").status_code == 401
    assert service.browser().post(HOOK, content=b"{}").status_code == 401
    assert not asha.get("/desk")["loads"]


def test_large_unknown_and_broken_posts(service, asha):
    assert service.hook(None, raw=b"x" * (4 * 1024 * 1024 + 1)).status_code == 413
    assert service.hook(payload(msg(SHIPPER, FULL), number="999")).status_code == 200
    for raw in (b"not json", b"[]", b'{"entry": 3}', b'{"entry": [{"changes": [{"field": "messages", "value": null}]}]}', b"\xff\xfe"):
        assert service.hook(None, raw=raw).status_code == 200
    long = payload(msg(SHIPPER, "a" * 100_000), number="999")
    assert service.hook(long).status_code == 200  # larger than a dashboard request may be


def test_without_whatsapp_settings_there_is_no_webhook(tmp_path, clock):
    s = Service(tmp_path / secrets.token_hex(3), clock)
    try:
        assert s.browser().get(HOOK).status_code == 404
        owner = Person(s, "a@example.com", "A Freight")
        assert owner.get("/whatsapp") == {"state": "simulated", "possible": False}
        assert owner.post("/whatsapp", token="t", number_id="1", account_id="2").status_code == 400
    finally:
        s.stop()
