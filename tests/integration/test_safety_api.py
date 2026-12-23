"""The stop switch, the daily limit and deletion through the dashboard's API."""
from tests.conftest import FULL, SHARMA, SHIPPER
from tests.integration.test_api import PASSWORD, Person, asha, quoted, service  # noqa: F401 (fixtures)


def dispatcher(service, asha):
    asha.post("/team", name="Dev", email="dev@example.com", password=PASSWORD)
    dev = Person(service, "dev@example.com")
    dev.post("/login", email="dev@example.com", password=PASSWORD)
    return dev


def test_a_dispatcher_can_pause_and_the_owner_resume(service, asha):
    dev, card = dispatcher(service, asha), quoted(asha)
    sent = len(service.channel.sent)
    assert dev.post("/pause").status_code == 200
    assert asha.get("/desk")["paused"]["by"] == "Dev"
    assert asha.post(f"/approvals/{card['id']}/decision", approve=True).status_code == 200
    asha.post("/simulate", phone="+919000022222", name="Zoya", text=FULL)
    assert len(service.channel.sent) == sent and asha.get("/loads/L2")["status"] == "INQUIRY_RECEIVED"
    service.restart()
    asha.reconnect()
    service.settle()
    assert len(service.channel.sent) == sent and asha.get("/desk")["paused"]
    asha.post("/resume")
    keys = [m["key"] for m in service.channel.sent]
    assert len(keys) > sent + 2 and len(set(keys)) == len(keys) and asha.get("/desk")["paused"] is None
    assert [(e["kind"], e["by"]) for e in asha.get("/safety")["history"]] == [("sending_resumed", "Asha"), ("sending_paused", "Dev")]


def test_one_broker_pausing_does_not_stop_another(service, asha):
    ravi = Person(service, "ravi@example.com", "Ravi Logistics")
    asha.post("/pause")
    assert ravi.get("/desk")["paused"] is None
    ravi.post("/simulate", phone=SHIPPER, name="Zoya", text="need a truck")
    assert service.channel.sent


def test_todays_use_and_the_limit_are_shown(asha):
    s = asha.get("/safety")
    assert s["used"] == {"tokens": 0, "cost": 0} and s["limit"]["tokens"] > 0 and s["limit"]["cost"] > 0 and not s["limit_reached"]


def test_the_owner_deletes_a_person(service, asha):
    dev = dispatcher(service, asha)
    quoted(asha)
    people = {p["id"]: p for p in asha.get("/people")}
    assert people["SH_1"]["name"] == "Meera" and "still open" in people["SH_1"]["why_not"]
    assert asha.http.delete("/api/people/SH_1").status_code == 400
    asha.post("/loads/L1/cancel")
    assert dev.http.get("/api/people").status_code == 403 and dev.http.delete("/api/people/SH_1").status_code == 403
    assert asha.http.delete("/api/people/SH_1").status_code == 200
    service.settle()
    assert "SH_1" not in [p["id"] for p in asha.get("/people")] and asha.http.delete("/api/people/SH_99").status_code == 404
    load = asha.get("/loads/L1")
    assert "Meera" not in str(load) and load["customer_rate"] == 52000 and FULL not in str(asha.get("/messages"))
    assert asha.get("/safety")["history"][0] == {**asha.get("/safety")["history"][0], "kind": "person_deleted", "by": "Asha", "contact": "SH_1"}
    asha.http.delete("/api/people/TR_1")
    service.settle()
    assert "TR_1" not in [t["id"] for t in asha.get("/transporters")]


def test_nobody_can_delete_or_see_another_brokers_people(service, asha):
    quoted(asha)
    asha.post("/loads/L1/cancel")
    ravi = Person(service, "ravi@example.com", "Ravi Logistics")
    assert ravi.get("/people") == [] and ravi.http.delete("/api/people/SH_1").status_code == 404
    service.settle()
    assert [p for p in asha.get("/people") if p["phone"] == SHARMA]
