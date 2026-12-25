"""Delivered to closed through the dashboard's API, with the practice agent and no AI at all."""
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from harness.api.accounts import Accounts
from harness.api.app import create_app
from harness.channels.simulated import SimulatedWhatsApp
from harness.memory.analytics import figures
from harness.model import practice_receipt
from harness.model.base import Media
from harness.model.practice import PracticeModel
from tests.conftest import SHARMA
from tests.integration.test_api import Person, asha, quoted, service  # noqa: F401 (fixtures)

DETAILS = "KA01AB1234, driver Raju 98860 55555. Fitness 10 Mar 2027, insurance 15 Apr 2027, permit 20 May 2027, PUC 25 Jun 2026, licence 30 Jul 2030"


def delivered(p, clock):
    p.post(f"/approvals/{quoted(p)['id']}/decision", approve=True)
    p.post("/simulate", phone=SHARMA, text=DETAILS)
    p.post(f"/approvals/{p.get('/desk')['approvals'][0]['id']}/decision", approve=True)
    clock.forward(hours=2)
    for text in ("loaded", "truck has left", "delivered"):
        p.post("/simulate", phone=SHARMA, text=text)
    load = p.get("/loads/L1")
    assert load["status"] == "DELIVERED" and load["to_close"] and "delivery receipt" in load["messages"][-1]["text"]


def money(p):
    return {l["line"]: l for l in p.get("/loads/L1")["settlement"]["money"]}


def pay(p, line, amount, **kw):
    return p.post("/loads/L1/payments", **{"line": line, "amount": amount, "paid_on": "2026-01-05", "paid_before": money(p)[line]["paid"], **kw})


def test_a_load_is_taken_to_closed_without_ai(asha, clock):
    delivered(asha, clock)
    assert asha.post("/loads/L1/practice-receipt", kind="clean").status_code == 200
    load = asha.get("/loads/L1")
    assert load["status"] == "POD_VERIFIED" and load["settlement"]["proofs"][0]["status"] == "verified" and load["progress"]["stages"][-1]["at"]
    for line in ("advance", "balance", "shipper"):
        assert pay(asha, line, money(asha)[line]["left"]).status_code == 200
    load = asha.get("/loads/L1")
    assert load["status"] == "CLOSED" and load["settlement"]["closed"]["by_hand"] is False and not load["alerts"]
    assert {e["by"] for e in load["events"] if e["kind"] == "payment_recorded"} == {"Asha"}


@pytest.mark.parametrize("kind,word", [("damaged", "damage"), ("unclear", "not clear")])
def test_the_broker_decides_on_a_doubtful_receipt(asha, clock, kind, word):
    delivered(asha, clock)
    asha.post("/loads/L1/practice-receipt", kind=kind)
    load = asha.get("/loads/L1")
    [p] = load["settlement"]["proofs"]
    assert load["status"] == "DELIVERED" and load["receipt_waiting"] and word in " ".join(p["problems"]) and p["message"]["has_file"]
    assert asha.http.get(f"/api/media/{p['message_id']}").headers["content-type"] == "image/png"
    assert asha.post("/loads/L1/receipt/again", message_id=p["message_id"], note="Take it in daylight").status_code == 200
    assert "Please send a clear photo" in asha.get("/loads/L1")["messages"][-1]["text"]
    asha.post("/loads/L1/practice-receipt", kind=kind)
    load = asha.get("/loads/L1")
    newest, seen = load["settlement"]["proofs"][-1]["message_id"], [d["message_id"] for d in load["settlement"]["damage"] if not d["decided_at"]]
    assert asha.post("/loads/L1/receipt/accept", message_id=newest, note="", damage_seen=seen).status_code == 400
    if seen:
        assert asha.post("/loads/L1/receipt/accept", message_id=newest, note="Agreed", damage_seen=[]).status_code == 400
    assert asha.post("/loads/L1/receipt/accept", message_id=newest, note="Agreed with the shipper", damage_seen=seen).status_code == 200
    load = asha.get("/loads/L1")
    assert load["status"] == "POD_VERIFIED" and load["settlement"]["proofs"][-1]["decided_by"] == "Asha"


def test_the_load_list_shows_the_booked_price_not_a_losing_one(asha):
    card = quoted(asha)
    assert asha.get("/desk")["loads"][0]["booked"] is None
    asha.post(f"/approvals/{card['id']}/decision", approve=True)
    [load] = [l for l in asha.get("/desk")["loads"] if l["id"] == "L1"]
    trip = asha.get("/loads/L1")["trip"]
    assert load["booked"] == {k: trip[k] for k in ("name", "amount", "margin")}


def test_payments_are_checked_corrected_and_the_load_closed_by_hand(asha, clock):
    delivered(asha, clock)
    assert pay(asha, "advance", 40000).status_code == 400 and pay(asha, "advance", 0).status_code == 422
    assert pay(asha, "advance", 100, note="a/c 50100123456789").status_code == 400
    assert pay(asha, "advance", 32200, by="Someone else").status_code == 422
    assert pay(asha, "advance", 32200, note="NEFT").status_code == 200
    assert asha.post("/loads/L1/payments/PAY1/remove", note="Not sent yet").status_code == 200 and money(asha)["advance"]["left"] == 32200
    assert asha.post("/loads/L1/close", note="").status_code == 400
    assert asha.post("/loads/L1/close", note="Settled outside").status_code == 200
    closed = asha.get("/loads/L1")["settlement"]["closed"]
    assert closed["by"] == "Asha" and closed["unpaid"]["shipper"] == 52000


def test_another_broker_sees_and_changes_nothing(service, asha, clock):
    delivered(asha, clock)
    ravi = Person(service, "ravi@example.com", "Ravi Logistics")
    assert ravi.post("/loads/L1/close", note="mine now").status_code == 404 and ravi.post("/loads/L1/practice-receipt", kind="clean").status_code == 404
    assert ravi.get("/analytics")["loads"] == 0


def test_the_pretend_receipt_exists_only_in_practice(tmp_path, clock):
    app = create_app(tmp_path, PracticeModel, clock, channel=SimulatedWhatsApp())
    code = Accounts(tmp_path / "accounts.db", clock).new_invite(timedelta(days=1))
    with TestClient(app, headers={"X-HappyFreight": "1"}) as http:
        assert http.post("/api/signup", json={"business": "Asha Freight", "name": "Asha", "email": "a@example.com", "password": "a-long-password", "invite": code}).status_code == 200
        assert http.post("/api/loads/L1/practice-receipt", json={"kind": "clean"}).status_code == 404


def test_the_practice_reader_reads_nothing_else():
    media = practice_receipt.make("clean", {"origin": "Peenya", "destination": "Bhiwandi"}, "KA01AB1234", "8 Jan 2026")
    assert "KA01AB1234" in PracticeModel().read(media).text and media.content.startswith(b"\x89PNG")
    assert PracticeModel().read(Media("image", "image/png", b"\x89PNG something else")).text == "UNREADABLE"


# --- the figures -----------------------------------------------------------------------------------
def test_figures_are_empty_then_counted_and_never_guessed(asha, clock):
    empty = asha.get("/analytics")
    assert empty["loads"] == empty["booked"] == empty["revenue"] == 0 and empty["margin_pct"] is None and empty["first_price"] == {"loads": 0, "minutes": None}
    delivered(asha, clock)
    one = asha.get("/analytics")
    assert (one["loads"], one["booked"], one["revenue"], one["cost"], one["margin"], one["margin_pct"]) == (1, 1, 52000, 46000, 6000, None)
    assert one["lanes"] == {"best": [], "too_few": 1} and one["first_price"]["loads"] == 1 and one["now"]["receipt_missing"] == 1
    assert one["now"]["shippers"] == {"due": 0, "later": 52000, "loads": 1} and one["now"]["transporters"] == {"due": 32200, "later": 13340, "loads": 1}
    assert asha.get("/analytics?since=2026-01-05&until=2026-01-05")["loads"] == 1 and asha.get("/analytics?since=2026-01-06")["loads"] == 0
    assert asha.http.get("/api/analytics?since=2026-01-06&until=2026-01-01").status_code == 400 and asha.http.get("/api/analytics?since=soon").status_code == 422


def test_averages_appear_once_there_are_enough_loads(make, clock):
    h = make()
    s = h.store
    for i in range(1, 5):
        s.insert("loads", id=f"L{i}", shipper_id="TR_01", status="CLOSED" if i < 4 else "CANCELLED", origin="Peenya" if i % 2 else "Bangalore", destination="Bhiwandi", created_at=s.now())
        s.insert("trips", id=f"T{i}", load_id=f"L{i}", transporter_id="TR_01", approval_id=f"AP{i}", amount=40000, customer_rate=50000, terms={"charges": 1000}, created_at=(clock().replace(hour=6 + i)).isoformat(timespec="seconds"))
    f = figures(s, h.limits)
    assert (f["booked"], f["closed"], f["cancelled"], f["margin"], f["margin_pct"]) == (3, 3, 1, 27000, 18.0) and f["to_booking"] == {"loads": 3, "minutes": 180}
    assert f["lanes"]["best"][0] | {"name": ""} == {"name": "", "loads": 3, "revenue": 150000, "margin": 27000} and f["transporters"]["best"][0]["name"] == "Sharma Road Carriers"


def test_the_loads_page_and_the_figures_agree_when_a_booking_is_cancelled(asha):
    asha.post(f"/approvals/{quoted(asha)['id']}/decision", approve=True)
    assert asha.get("/desk")["totals"]["margin"] == asha.get("/analytics")["margin"] == 6000
    asha.post("/loads/L1/cancel")
    assert asha.get("/loads/L1")["status"] == "CANCELLED"
    assert asha.get("/desk")["totals"] == {"open": 0, "booked": 0, "margin": 0} and asha.get("/analytics")["booked"] == 0
