"""The one public address an outside monitor looks at. It says only whether everything is well, never what is wrong."""
import time

from harness.api import system, worker
from tests.integration.test_api import FULL, SHIPPER, Service, Person, service  # noqa: F401


def test_all_is_well(service):
    Person(service, "asha@example.com", "Asha Freight")
    r = service.browser().get("/api/status")
    assert (r.status_code, r.json()) == (200, {"ok": True})


def test_a_broken_agent_shows(service):
    asha = Person(service, "asha@example.com", "Asha Freight")
    w = service.app.state.workers.all()[0]
    w.harness.run = lambda: 1 / 0
    service.settle()
    r = service.browser().get("/api/status")
    assert (r.status_code, r.json()) == (503, {"ok": False}) and "ZeroDivisionError" in asha.get("/desk")["agent"]["problem"]


def test_a_full_disk_shows(service, monkeypatch):
    monkeypatch.setattr(system, "ROOM", 10**18)
    assert service.browser().get("/api/status").status_code == 503


def test_an_agent_that_hangs_shows(service, monkeypatch):
    Person(service, "asha@example.com", "Asha Freight")
    w, go = service.app.state.workers.all()[0], []
    w.harness.run = lambda: [time.sleep(0.01) for _ in iter(lambda: bool(go), True)]
    w.wake()
    time.sleep(0.1)
    assert w.trouble() is None
    monkeypatch.setattr(worker, "STUCK", 0.05)
    assert "busy" in w.trouble()
    go.append(1)
