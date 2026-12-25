"""Backups that make themselves, and problems the owner is told about."""
import logging
import os
import shutil
from datetime import datetime, timedelta, timezone

import pytest

from harness import autobackup, backup
from harness.api import system
from harness.autobackup import AutoBackup
from harness.errors import ErrorLog
from harness.memory.store import Store
from harness.memory.vault import Vault, new_key
from tests.integration.test_api import Person, Service


@pytest.fixture
def data(tmp_path, clock):
    s = Store(tmp_path / "app" / "brokers" / "b.db", clock)
    s.insert("notes", id="N1", text="hello", created_at=s.now())
    s.close()
    return tmp_path / "app"


class Now:
    def __init__(self):
        self.t = datetime.now(timezone.utc)

    def __call__(self):
        return self.t


def made(folder):
    return backup.listed(folder)


def test_one_a_day_also_right_after_a_start(data):
    now = Now()
    a = AutoBackup(data, now=now)
    a.look()
    a.look()
    assert len(made(data / "backups")) == 1 and not a.problems()
    now.t += timedelta(hours=23)
    a.look()
    assert len(made(data / "backups")) == 1
    now.t += timedelta(hours=2)
    AutoBackup(data, now=now).look()  # the app was started again
    assert len(made(data / "backups")) == 2


def test_the_second_copy_can_be_restored(data, tmp_path):
    other = tmp_path / "disk"
    other.mkdir()
    a = AutoBackup(data, other, now=Now())
    a.look()
    a.look()
    assert [b.name for b in made(other)] == [b.name for b in made(data / "backups")] and not backup.check(made(other)[0])
    assert made(other)[0].stat().st_mode & 0o777 == 0o700 and not list(other.glob(".partial-*"))
    name = made(other)[0].name
    shutil.rmtree(data / "brokers")
    backup.restore(data, name, other)
    assert (data / "brokers" / "b.db").exists()


def test_a_missing_disk_is_reported_and_never_created(data, tmp_path):
    other = tmp_path / "not plugged in"
    a = AutoBackup(data, other, now=Now())
    a.look()
    assert not other.exists() and len(made(data / "backups")) == 1  # the first copy is made all the same
    assert a.problems() == ["The second backup copy could not be saved: the folder in BACKUP_TO is not there. Is the disk plugged in?"]
    other.mkdir()
    a.look()
    assert not a.problems() and len(made(other)) == 1


def test_a_copy_damaged_on_the_way_is_not_kept(data, tmp_path, monkeypatch):
    other = tmp_path / "disk"
    other.mkdir()
    a = AutoBackup(data, other, now=Now())
    with monkeypatch.context() as m:
        m.setattr(autobackup.backup, "check", lambda made: ["b.db has changed since it was made"])
        a.look()
        assert a.problems() and not made(other)
    a.look()
    assert not a.problems() and len(made(other)) == 1


@pytest.mark.skipif("TEST_ENCRYPTED" in os.environ, reason="starts from a file that is not encrypted")
def test_turning_encryption_on_makes_a_new_backup_at_once_and_never_copies_the_plain_one(data, tmp_path, clock):
    other, now = tmp_path / "disk", Now()
    AutoBackup(data, now=now).look()
    other.mkdir()
    Store(data / "brokers" / "b.db", clock, vault=Vault(new_key())).close()
    a = AutoBackup(data, other, now=now, encrypted=True)
    a.look()
    a.look()
    assert len(made(data / "backups")) == 2 and len(made(other)) == 1 and not a.problems()
    assert b"hello" not in (made(other)[0] / "brokers" / "b.db").read_bytes()


def test_a_second_folder_that_is_the_first_is_refused(data):
    (data / "backups").mkdir()
    a = AutoBackup(data, data / "backups", now=Now())
    a.look()
    assert "same folder" in " ".join(a.problems())


def test_only_the_newest_are_kept_in_both_places(data, tmp_path, monkeypatch):
    monkeypatch.setattr(autobackup, "KEEP", 2)
    other, now = tmp_path / "disk", Now()
    other.mkdir()
    (other / "holiday photos").mkdir()
    a = AutoBackup(data, other, now=now)
    for _ in range(4):
        a.look()
        now.t += timedelta(days=1, minutes=1)
    assert len(made(data / "backups")) == len(made(other)) == 2 and (other / "holiday photos").exists()


def test_a_failure_is_told_and_forgotten_once_it_works(data, monkeypatch):
    a = AutoBackup(data, now=Now())
    with monkeypatch.context() as m:
        m.setattr(autobackup.backup, "create", lambda *x, **k: (_ for _ in ()).throw(OSError(28, "No space left on device")))
        a.look()
        assert "No space left" in " ".join(a.problems())
    a.look()
    assert not a.problems()


def test_damaged_data_is_told_and_not_copied_again_and_again(data):
    file = data / "brokers" / "b.db"
    file.write_bytes(b"not a database" * 500)
    a = AutoBackup(data, now=Now())
    a.look()
    a.look()
    assert "damaged" in " ".join(a.problems()) and len(made(data / "backups")) == 1


def test_no_good_backup_for_two_days_is_told_even_if_nothing_failed(data):
    now = Now()
    a = AutoBackup(data, now=now)
    a.look()
    now.t += timedelta(days=3)
    assert "days" in " ".join(a.problems())


# --- errors -------------------------------------------------------------------
def fail(log, text):
    try:
        raise ValueError(text)
    except ValueError:
        log.exception("worker abc: %s", text)


def test_an_error_is_kept_without_what_it_was_about(tmp_path):
    now = Now()
    e = ErrorLog(tmp_path / "errors.log", now=now)
    log = logging.getLogger("harness.test_errors")
    log.addHandler(e)
    try:
        for _ in range(50):
            fail(log, "Meera +919000011111")  # the worker tries again every two seconds
        found = e.recent()
        assert len(found) == 1 and "ValueError" in found[0]["what"] and "test_autobackup.py" in found[0]["what"]
        assert "Meera" not in (tmp_path / "errors.log").read_text() and "9000011111" not in (tmp_path / "errors.log").read_text()
        assert (tmp_path / "errors.log").stat().st_mode & 0o777 == 0o600
        now.t += timedelta(hours=1)
        fail(log, "again")
        assert len(e.recent()) == 2 and ErrorLog(tmp_path / "errors.log", now=now).recent() == e.recent()
        now.t += timedelta(days=8)
        assert not e.recent()  # a week is enough
    finally:
        log.removeHandler(e)


# --- what the owner sees --------------------------------------------------------
class Watched(Service):
    backups = errors = None

    def app_for(self, **kw):
        return super().app_for(backups=self.backups, errors=self.errors, **kw)


@pytest.fixture
def service(tmp_path, clock):
    s = Watched(tmp_path / "app", clock)
    yield s
    s.stop()


def test_the_owner_sees_the_state_and_the_problems_but_a_dispatcher_does_not(service, tmp_path):
    service.stop()
    service.backups = AutoBackup(tmp_path / "app", tmp_path / "gone", now=Now())
    service.errors = ErrorLog(tmp_path / "app" / "errors.log")
    service.restart()
    p = Person(service, "asha@example.com", "Asha Freight")
    service.backups.look()
    state = p.get("/system")
    assert state["backup"]["last"] and not state["encrypted"] and "autobackup.py" in state["errors"][0]["what"] and state["problems"] == service.backups.problems() != []
    assert p.get("/desk")["system"] == state["problems"]
    p.post("/team", name="Dev", email="dev@example.com", password="a-long-password")
    dev = Person(service, "dev@example.com")
    dev.post("/login", email="dev@example.com", password="a-long-password")
    assert dev.http.get("/api/system").status_code == 403 and dev.get("/desk")["system"] == []


def test_a_nearly_full_disk_is_told(service, monkeypatch):
    p = Person(service, "asha@example.com", "Asha Freight")
    assert p.get("/desk")["system"] == []
    monkeypatch.setattr(system.shutil, "disk_usage", lambda path: shutil._ntuple_diskusage(10**12, 10**12, 5 * 10**8))
    assert "full" in p.get("/desk")["system"][0]


def test_an_agent_whose_worker_died_is_told(service, monkeypatch):
    p = Person(service, "asha@example.com", "Asha Freight")
    worker = service.app.state.workers.all()[0]
    worker.stop()
    desk = p.get("/desk")
    assert not desk["agent"]["running"] and "start the app again" in desk["agent"]["problem"]
    assert not p.get("/health")["ok"]
