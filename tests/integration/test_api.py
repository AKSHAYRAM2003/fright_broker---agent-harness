import sqlite3
import threading

import pytest
from fastapi.testclient import TestClient

from harness.api.app import create_app
from harness.api.worker import AlreadyRunning
from harness.channels.simulated import SimulatedWhatsApp
from harness.memory.directory import add_transporter
from harness.policy.limits import Limits
from harness.model.practice import PracticeModel
from tests.conftest import FULL, PATIL, SHARMA, SHIPPER

PASSWORD = "a-long-password"


class Service:
    """The real app and its background workers. `restart` stops it and starts it again on the same files."""

    def __init__(self, path, clock):
        self.path, self.clock, self.channel, self.model, self.app = path, clock, SimulatedWhatsApp(), PracticeModel, None
        self.restart()

    def restart(self):
        self.stop()
        self.app = self.app_for(channel=self.channel, practice=True, limits=Limits(price_wait_minutes=0))
        self.runner = TestClient(self.app)
        self.runner.__enter__()

    def app_for(self, **kw):
        return create_app(self.path, lambda: self.model(), self.clock, **kw)

    def stop(self):
        if self.app:
            self.runner.__exit__(None, None, None)
            self.app = None

    def browser(self, cookies=None):
        return TestClient(self.app, headers={"X-HappyFreight": "1"}, cookies=cookies)

    def settle(self):
        for w in self.app.state.workers.all():
            w.settle()


class Person:
    def __init__(self, service, email, business=None):
        self.service, self.http = service, service.browser()
        if business:
            assert self.post("/signup", business=business, name=email.split("@")[0].title(), email=email, password=PASSWORD).status_code == 200

    def post(self, path, **body):
        r = self.http.post("/api" + path, json=body)
        if self.service.app.state.workers.all():
            self.service.settle()
        return r

    def patch(self, path, **body):
        return self.http.patch("/api" + path, json=body)

    def hire(self, name, email):
        """The owner adds a dispatcher, who chooses a password with the link and signs in."""
        link = self.post("/team", name=name, email=email).json()["path"]
        them = Person(self.service, email)
        assert them.post("/password", token=link.partition("#")[2], password=PASSWORD).status_code == 200
        assert them.post("/login", email=email, password=PASSWORD).status_code == 200
        return them

    def get(self, path):
        r = self.http.get("/api" + path)
        assert r.status_code == 200, r.text
        return r.json()

    def reconnect(self):
        self.http = self.service.browser(dict(self.http.cookies))


@pytest.fixture
def service(tmp_path, clock):
    s = Service(tmp_path, clock)
    yield s
    s.stop()


@pytest.fixture
def asha(service):
    p = Person(service, "asha@example.com", "Asha Freight")
    for phone, name, contact in ((SHARMA, "Sharma Road Carriers", "Ramesh"), (PATIL, "Patil Freightways", "Sunil")):
        assert p.post("/transporters", phone=phone, name=name, contact=contact, lanes=["BLR-BHW"]).status_code == 200
    return p


def quoted(p, price="46k final, tolls included"):
    p.post("/simulate", phone=SHIPPER, name="Meera", text=FULL)
    p.post("/simulate", phone=SHARMA, text=price)
    return p.get("/desk")["approvals"][0]


# --- a whole load -------------------------------------------------------
def test_a_load_is_booked_through_the_api_alone(service, asha):
    card = quoted(asha)
    assert card["facts"]["amount"] == 46000 and card["facts"]["margin"] == 6000 and card["load_id"] == "L1"
    assert [(m["name"], m["text"]) for m in card["sources"]][0] == ("Sharma Road Carriers", "46k final, tolls included")
    assert {m["name"] for m in card["facts"]["messages"]} == {"Sharma Road Carriers", "Meera"}
    sent = len(service.channel.sent)
    assert asha.post(f"/approvals/{card['id']}/decision", approve=True).status_code == 200
    load = asha.get("/loads/L1")
    assert load["status"] == "BOOKED" and load["trip"]["amount"] == 46000 and len(service.channel.sent) == sent + 2
    desk = asha.get("/desk")
    assert desk["totals"]["margin"] == 6000 and not desk["approvals"]


def test_a_trip_runs_from_booking_to_delivered_through_the_api(service, asha):
    asha.post(f"/approvals/{quoted(asha)['id']}/decision", approve=True)
    assert asha.post("/loads/L1/stage", stage="loaded").status_code == 400  # nobody is assigned yet
    asha.post("/simulate", phone=SHARMA, text="KA01AB1234, driver Raju 98860 55555, office 97410 11111. Fitness 10 Mar 2027, insurance 15 Apr 2025, permit 20 May 2027, PUC 25 Jun 2026, licence 30 Jul 2030")
    trip = asha.get("/loads/L1")["progress"]
    assert trip["phones"] == ["+919886055555", "+919741011111"] and "Insurance expired" in trip["problems"][0] and not asha.get("/desk")["approvals"]
    assert asha.post("/loads/L1/trip", insurance="soon").status_code == 400
    assert asha.post("/loads/L1/trip", status="DELIVERED").status_code == 422
    assert asha.post("/loads/L1/trip", insurance="2027-04-15", driver_phone="98860 55555").status_code == 200
    card = asha.get("/desk")["approvals"][0]
    assert card["tool"] == "assign_driver" and "M" in card["sources"][0]["id"] and any("Entered by Asha" in w for w in card["warnings"])
    assert asha.post(f"/approvals/{card['id']}/decision", approve=True).status_code == 200
    asha.post("/simulate", phone=SHARMA, text="loaded")
    assert asha.post("/loads/L1/stage", stage="delivered").status_code == 200
    load = asha.get("/loads/L1")
    assert load["status"] == "DELIVERED" and all(s["at"] for s in load["progress"]["stages"]) and not load["in_trip"]
    by_hand = [e["by"] for e in load["events"] if e["kind"] in ("trip_reported", "trip_details_saved")]
    assert by_hand == [None, None, "Asha", None, "Asha"]  # the vehicle is saved first, then what belongs to it
    assert asha.post("/loads/L1/cancel").status_code == 400


def test_restart_midway_loses_nothing(service, asha):
    asha.post("/simulate", phone=SHIPPER, name="Meera", text=FULL)
    service.restart()
    asha.reconnect()
    asha.post("/simulate", phone=SHARMA, text="46k final")
    card = asha.get("/desk")["approvals"][0]
    service.restart()
    asha.reconnect()
    assert asha.get("/desk")["approvals"][0]["id"] == card["id"]
    asha.post(f"/approvals/{card['id']}/decision", approve=True)
    assert asha.get("/loads/L1")["status"] == "BOOKED"
    keys = [m["key"] for m in service.channel.sent]
    assert len(keys) == len(set(keys))


def test_reminders_run_without_any_request(service, asha, clock):
    asha.post("/simulate", phone=SHIPPER, name="Meera", text=FULL)
    before = len(service.channel.sent)
    clock.forward(minutes=45)
    service.settle()
    assert len(service.channel.sent) == before + 2


# --- decisions ----------------------------------------------------------
def test_low_margin_needs_an_explicit_override(asha):
    card = quoted(asha, "51000 final")
    r = asha.post(f"/approvals/{card['id']}/decision", approve=True)
    assert r.status_code == 409 and "margin" in r.json()["detail"]
    assert asha.post(f"/approvals/{card['id']}/decision", approve=True, override=True).status_code == 200


def test_two_people_pressing_approve_books_once(service, asha):
    card = quoted(asha)
    people = [service.browser(dict(asha.http.cookies)) for _ in range(6)]
    codes = []
    threads = [threading.Thread(target=lambda b=b: codes.append(b.post(f"/api/approvals/{card['id']}/decision", json={"approve": True}).status_code)) for b in people]
    [t.start() for t in threads]
    [t.join() for t in threads]
    service.settle()
    assert sorted(codes) == [200] + [409] * 5
    assert len([m for m in service.channel.sent if "booking confirmed" in m["text"]]) == 1


def test_card_from_before_a_new_message_cannot_be_approved(asha):
    card = quoted(asha)
    asha.post("/simulate", phone=SHARMA, text="sorry 49000")
    assert asha.post(f"/approvals/{card['id']}/decision", approve=True).status_code == 409
    assert asha.get("/desk")["approvals"][0]["facts"]["amount"] == 49000


def test_after_a_rejection_the_agent_says_what_happens_next(asha):
    card = quoted(asha)
    asha.post(f"/approvals/{card['id']}/decision", approve=False, note="too expensive")
    desk = asha.get("/desk")
    assert not desk["approvals"] and "rejected" in desk["alerts"][0]["reason"]
    asha.post("/simulate", phone=PATIL, text="44000 final")
    assert asha.get("/desk")["approvals"][0]["facts"]["amount"] == 44000


def test_every_decision_has_a_name_on_it(service, asha):
    dev = asha.hire("Dev", "dev@example.com")
    card = quoted(asha)
    dev.post(f"/approvals/{card['id']}/decision", approve=True)
    load = asha.get("/loads/L1")
    assert load["approvals"][0]["decided_by"] == "Dev"
    assert next(e for e in load["events"] if e["kind"] == "approval_executed")["by"] == "Dev"
    assert next(e for e in load["events"] if e["kind"] == "approval_requested")["by"] is None


def test_cancel_resume_and_instructions(asha):
    quoted(asha)
    asha.post("/loads/L1/tell", text="please hurry")
    assert any(e["kind"] == "broker_message" and e["by"] == "Asha" for e in asha.get("/loads/L1")["events"])
    assert asha.post("/loads/L1/cancel", note="shipper changed plans").status_code == 200
    desk = asha.get("/desk")
    assert not desk["approvals"] and not [a for a in desk["alerts"] if a["load_id"]]
    assert asha.post("/loads/L1/resume").status_code == 400 and asha.post("/loads/L9/tell", text="hello").status_code == 404


def test_alert_can_be_closed_and_unclear_message_can_be_placed(asha):
    asha.post("/simulate", phone=SHIPPER, name="Meera", text=FULL)
    asha.post("/simulate", phone="+919000022222", name="Zoya", text=FULL)
    asha.post("/simulate", phone=SHARMA, text="46000 final")
    lost = [m for m in asha.get("/messages") if m["load_id"] is None][0]
    assert asha.post(f"/messages/{lost['id']}/place", load_id="L2").status_code == 200
    assert asha.get("/loads/L2")["quotes"][0]["amount"] == 46000 and not asha.get("/loads/L1")["quotes"]
    assert asha.post(f"/messages/{lost['id']}/place", load_id="L1").status_code == 400
    assert not [a for a in asha.get("/desk")["alerts"] if a["kind"] == "unmatched_message"]
    asha.post("/loads/L1/tell", text="please hurry")
    alert = asha.get("/desk")["alerts"][0]
    assert asha.post(f"/alerts/{alert['seq']}/close").status_code == 200
    assert alert["seq"] not in [a["seq"] for a in asha.get("/desk")["alerts"]]
    assert asha.post("/alerts/999/close").status_code == 404


def test_transporters_can_be_edited_and_paused(service, asha):
    t = asha.get("/transporters")[0]
    assert asha.patch(f"/transporters/{t['id']}", name="Sharma & Sons", contact="Ramesh", lanes=["BLR-BHW", "BLR-PUN"], active=False).status_code == 200
    assert asha.get("/transporters")[0]["business_name"] == "Sharma & Sons"
    asha.post("/simulate", phone=SHIPPER, name="Meera", text=FULL)
    assert {m["phone"] for m in service.channel.sent} == {PATIL}
    assert asha.patch("/transporters/SH_1", name="x y", contact="", lanes=["BLR-BHW"], active=True).status_code == 404
    assert asha.post("/transporters", phone="12", name="Bad", contact="", lanes=["BLR-BHW"]).status_code == 400


def test_missing_contact_name_is_never_sent_as_none(make):
    store = make().store
    id_ = add_transporter(store, "+919886099999", "New Carriers", ["BLR-HYD"])
    assert store.contact(id_)["contact_name"] == "New Carriers"


# --- who may see what ---------------------------------------------------
PRIVATE = [("GET", "/desk"), ("GET", "/loads/L1"), ("GET", "/messages"), ("GET", "/transporters"), ("GET", "/notes"), ("GET", "/team"), ("GET", "/system"), ("GET", "/media/M1"), ("GET", "/me"),
           ("POST", "/approvals/AP1/decision"), ("POST", "/alerts/1/close"), ("POST", "/loads/L1/tell"), ("POST", "/loads/L1/resume"), ("POST", "/loads/L1/cancel"),
           ("POST", "/loads/L1/trip"), ("POST", "/loads/L1/stage"), ("POST", "/messages/M1/place"), ("POST", "/transporters"), ("PATCH", "/transporters/TR_1"), ("POST", "/notes"), ("DELETE", "/notes/N1"), ("POST", "/team"),
           ("DELETE", "/team/U1"), ("POST", "/simulate"), ("GET", "/safety"), ("POST", "/pause"), ("POST", "/resume"), ("GET", "/people"), ("DELETE", "/people/SH_1"),
           ("POST", "/loads/L1/receipt/accept"), ("POST", "/loads/L1/receipt/again"), ("POST", "/loads/L1/payments"), ("POST", "/loads/L1/payments/PAY1/remove"), ("POST", "/loads/L1/close"),
           ("POST", "/loads/L1/practice-receipt"), ("GET", "/analytics"),
           ("GET", "/whatsapp"), ("POST", "/whatsapp"), ("PATCH", "/whatsapp"), ("POST", "/whatsapp/check"), ("DELETE", "/whatsapp"), ("POST", "/team/U1/link"),
           ("POST", "/password/change"), ("POST", "/two-step/start"), ("POST", "/two-step/on"), ("POST", "/two-step/off")]
OPEN = {("POST", "/password"), ("POST", "/password/forgot"), ("POST", "/confirm"), ("POST", "/demo"), ("POST", "/signup"), ("POST", "/login"), ("POST", "/logout"), ("GET", "/health"), ("GET", "/status")}


def test_every_address_needs_sign_in(service, asha):
    listed = service.app.state.addresses
    assert len(listed) == len(PRIVATE) + len(OPEN)  # a new address must be added to one of the two lists
    for method, path in PRIVATE:
        assert service.browser().request(method, "/api" + path, json={}).status_code == 401, path


def test_one_broker_cannot_see_or_approve_anothers_load(service, asha):
    card = quoted(asha)
    other = Person(service, "ravi@example.com", "Ravi Logistics")
    assert not any(other.get("/desk")[k] for k in ("loads", "approvals", "alerts"))
    assert other.get("/messages") == other.get("/transporters") == []
    assert other.post(f"/approvals/{card['id']}/decision", approve=True).status_code == 409
    assert other.http.get("/api/loads/L1").status_code == 404
    assert other.post("/loads/L1/cancel").status_code == 404
    assert asha.get("/desk")["approvals"][0]["id"] == card["id"]
    assert [u["name"] for u in other.get("/team")] == ["Ravi"]
    assert other.http.delete(f"/api/team/{asha.get('/me')['id']}").status_code == 404


def test_only_the_owner_manages_people(service, asha):
    dev = asha.hire("Dev", "dev@example.com")
    assert dev.post("/login", email="DEV@example.com ", password=PASSWORD).status_code == 200
    assert dev.post("/team", name="X", email="x@example.com").status_code == 403
    me = dev.get("/me")
    assert me["role"] == "dispatcher" and asha.http.delete(f"/api/team/{me['id']}").status_code == 200
    assert dev.http.get("/api/desk").status_code == 401 and dev.post("/login", email="dev@example.com", password=PASSWORD).status_code == 401
    assert asha.http.delete(f"/api/team/{asha.get('/me')['id']}").status_code == 400


def test_sessions_end(service, asha, clock):
    copy = service.browser(dict(asha.http.cookies))
    asha.post("/logout")
    assert copy.get("/api/me").status_code == 401
    asha.post("/login", email="asha@example.com", password=PASSWORD)
    clock.forward(hours=13)
    assert asha.http.get("/api/me").status_code == 401
    asha.post("/login", email="asha@example.com", password=PASSWORD, remember=True)
    clock.forward(days=29)
    assert asha.http.get("/api/me").status_code == 200


def test_guessing_a_password_is_slowed_down(service, asha, clock):
    p = Person(service, "asha@example.com")
    codes = [p.post("/login", email="asha@example.com", password=f"wrong-password-{i}").status_code for i in range(6)]
    assert codes == [401] * 5 + [429] and p.post("/login", email="asha@example.com", password=PASSWORD).status_code == 429
    clock.forward(minutes=16)
    assert p.post("/login", email="asha@example.com", password=PASSWORD).status_code == 200


def test_sign_up_rules(service, asha):
    p = Person(service, "x@example.com")
    good = dict(business="B Freight", name="B", email="b@example.com", password=PASSWORD)
    for bad in ({"password": "short"}, {"email": "not-an-email"}, {"business": " "}, {"email": "ASHA@example.com"}):
        assert p.post("/signup", **{**good, **bad}).status_code in (400, 422), bad


def test_passwords_and_session_keys_are_not_stored(service, asha, tmp_path):
    raw = b"".join(f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())
    assert PASSWORD.encode() not in raw and asha.http.cookies["hf_session"].encode() not in raw


def test_other_websites_cannot_act_for_the_broker(service, asha):
    card = quoted(asha)
    b = TestClient(service.app, cookies=dict(asha.http.cookies))
    assert b.post(f"/api/approvals/{card['id']}/decision", json={"approve": True}).status_code == 403
    r = Person(service, "asha@example.com").post("/login", email="asha@example.com", password=PASSWORD)
    assert "secure" not in r.headers["set-cookie"].lower()  # this computer only, over http
    https = service.browser().post("/api/login", json={"email": "asha@example.com", "password": PASSWORD}, headers={"X-Forwarded-Proto": "https"})
    assert "secure" in https.headers["set-cookie"].lower()
    assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()


def test_two_services_cannot_run_the_same_data(service, asha, tmp_path, clock):
    with pytest.raises(AlreadyRunning), TestClient(create_app(tmp_path, PracticeModel, clock, channel=SimulatedWhatsApp(), practice=True)):
        pass


def test_a_worker_that_breaks_is_reported_and_recovers(service, asha, monkeypatch):
    worker = service.app.state.workers.all()[0]
    good = worker.harness.run
    monkeypatch.setattr(worker.harness, "run", lambda: (_ for _ in ()).throw(sqlite3.OperationalError("disk full")))
    worker.settle()
    assert not asha.get("/desk")["agent"]["running"]
    monkeypatch.setattr(worker.harness, "run", good)
    worker.settle()
    assert asha.get("/desk")["agent"]["running"]


def test_older_database_gets_the_new_columns(tmp_path, make):
    make().store.close()
    db = sqlite3.connect(tmp_path / "broker.db")
    db.execute("ALTER TABLE approvals DROP COLUMN decided_by")
    db.commit()
    db.close()
    assert "decided_by" in [r["name"] for r in make().store.rows("PRAGMA table_info(approvals)")]


# --- the desk and the worker share one database ---------------------------
def test_cancelling_while_the_agent_is_thinking_stops_it(make):
    from harness.model.scripted import call, say
    from harness.runtime.harness import Harness

    def cancel_now(messages):
        Harness(h.store, None, None, h.clock, worker=False).cancel_load("L1")
        return call("ask_shipper", text="Which truck do you need?")
    h = make(cancel_now, say("done"))
    h.receive(SHIPPER, FULL)
    h.run()
    assert h.model.calls == 1 and not h.channel.sent and h.store.load("L1")["held"] == "Cancelled by the broker."


def test_the_desk_never_sends_by_itself(make):
    from harness.runtime.harness import Harness
    h = make()
    h.receive(SHIPPER, FULL)
    h.store.queue_message("L1", "SH_1", "hello", "chat", h.store.now())
    h.store.db.execute("UPDATE messages SET status='sending' WHERE direction='out'")
    desk = Harness(h.store, None, None, h.clock, worker=False)
    desk.tell_agent("L1", "hurry")
    assert h.store.row("SELECT * FROM messages WHERE direction='out'")["status"] == "sending" and not h.channel.sent


def test_cancelling_while_the_ai_is_failing_leaves_no_alert(make):
    from harness.model.base import ModelError

    class Failing:
        def complete(self, messages, tools):
            h.cancel_load("L1")
            raise ModelError("down")
    h = make()
    h.model = Failing()
    h.receive(SHIPPER, FULL)
    h.run()
    assert not h.alerts() and h.store.load("L1")["retry_at"] is None
