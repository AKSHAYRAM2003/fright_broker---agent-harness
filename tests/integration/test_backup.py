"""A backup is only worth something if it can be restored, so every test here ends by reading the data back."""
import os
import sqlite3
import stat
import subprocess
import sys
import threading
from datetime import timedelta

import pytest

from harness import backup
from harness.api.accounts import Accounts
from harness.api.app import create_app
from harness.memory import erase
from harness.memory.directory import seed_transporters
from harness.memory.lock import AlreadyRunning, only_one
from harness.memory.store import Store
from harness.settings import ROOT
from tests.conftest import SHIPPER
from tests.integration.test_api import PASSWORD, Person, Service, quoted


@pytest.fixture
def service(tmp_path, clock):
    s = Service(tmp_path / "app", clock)
    yield s
    s.stop()


@pytest.fixture
def data(tmp_path):
    return tmp_path / "app"


def content(data):
    """Every row of every database, except what a restore clears on purpose."""
    out = {}
    for path in [data / "accounts.db", *sorted((data / "brokers").glob("*.db"))]:
        db = sqlite3.connect(path)
        tables = [r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")]
        out[path.name] = {t: db.execute(f"SELECT * FROM {t}").fetchall() for t in tables if t not in ("sessions", "invites")}
        db.close()
    return out


def loads(data):
    return [r for name, tables in content(data).items() if "loads" in tables for r in tables["loads"]]


def test_round_trip_while_the_app_is_running(service, data):
    asha, ravi = Person(service, "asha@example.com", "Asha Freight"), Person(service, "ravi@example.com", "Ravi Logistics")
    asha.post("/simulate", phone=SHIPPER, name="Meera", text="need a truck")
    ravi.post("/simulate", phone=SHIPPER, name="Zoya", text="need a truck too")
    before = content(data)
    made = backup.create(data)
    asha.post("/simulate", phone="+919000033333", name="Later", text="written after the backup")
    service.stop()
    after = content(data)
    assert after != before
    result = backup.restore(data, made.name)
    assert content(data) == before
    backup.restore(data, result.saved.name)  # and the way back
    assert content(data) == after
    service.restart()
    asha.reconnect()
    assert asha.post("/login", email="asha@example.com", password=PASSWORD).status_code == 200
    assert len(asha.get("/desk")["loads"]) == 2


def test_the_copy_is_consistent_while_someone_writes(tmp_path, clock, data):
    path = data / "brokers" / "b.db"
    Store(path, clock).close()
    stop = threading.Event()

    def write():
        s = Store(path, clock)
        while not stop.is_set():
            with s.tx():  # always two rows together
                for _ in range(2):
                    s.insert("notes", id=s.next_id("N"), text="x" * 500, created_at=s.now())
        s.close()
    t = threading.Thread(target=write)
    t.start()
    try:
        made = [backup.create(data, keep=50) for _ in range(10)]
    finally:
        stop.set()
        t.join()
    for b in made:
        assert not backup.check(b)
        db = sqlite3.connect(b / "brokers" / "b.db")
        rows, counter = db.execute("SELECT COUNT(*) FROM notes").fetchone()[0], db.execute("SELECT COALESCE(MAX(n),0) FROM counters WHERE name='N'").fetchone()[0]
        db.close()
        assert rows == counter and rows % 2 == 0


def test_restore_is_refused_while_the_app_runs(service, data):
    asha = Person(service, "asha@example.com", "Asha Freight")
    made = backup.create(data)
    with pytest.raises(AlreadyRunning):
        backup.restore(data, made.name)
    assert asha.get("/desk")


def test_restore_is_refused_even_when_the_running_app_has_no_brokers(service, data):
    made = backup.create(data)
    with pytest.raises(AlreadyRunning):
        backup.restore(data, made.name)


def test_restore_is_refused_while_the_whatsapp_program_runs(tmp_path, clock):
    Store(tmp_path / "whatsapp.db", clock).close()
    made = backup.create(tmp_path)
    with only_one(tmp_path / "whatsapp.db"), pytest.raises(AlreadyRunning):
        backup.restore(tmp_path, made.name)
    backup.restore(tmp_path, made.name)


def test_the_app_cannot_start_during_a_restore(service, data, monkeypatch):
    made, tried = backup.create(data), []
    service.stop()
    swap = backup._swap

    def start_now(*a):
        with pytest.raises(AlreadyRunning):
            service.restart()
        service.app = None
        tried.append(1)
        return swap(*a)
    monkeypatch.setattr(backup, "_swap", start_now)
    backup.restore(data, made.name)
    assert tried


def test_a_damaged_backup_is_noticed_and_not_restored(service, data):
    Person(service, "asha@example.com", "Asha Freight")
    made = backup.create(data)
    service.stop()
    before = content(data)
    file = next((made / "brokers").glob("*.db"))
    raw = bytearray(file.read_bytes())
    raw[len(raw) // 2] ^= 0xFF
    file.write_bytes(raw)
    assert backup.check(made)
    with pytest.raises(backup.BackupError):
        backup.restore(data, made.name)
    file.unlink()
    assert backup.check(made)
    assert content(data) == before


def test_restoring_over_damaged_data_keeps_the_damaged_files(service, data):
    Person(service, "asha@example.com", "Asha Freight")
    before, made = content(data), backup.create(data)
    service.stop()
    file = next((data / "brokers").glob("*.db"))
    broken = b"not a database at all" * 100
    file.write_bytes(broken)
    result = backup.restore(data, made.name)
    assert content(data) == before
    assert (result.saved / "brokers" / file.name).read_bytes() == broken and backup.check(result.saved)


def test_one_damaged_database_does_not_stop_the_others_or_push_out_good_backups(service, data, clock):
    Person(service, "asha@example.com", "Asha Freight")
    good = [backup.create(data, keep=2) for _ in range(2)]
    service.stop()
    next((data / "brokers").glob("*.db")).write_bytes(b"broken" * 1000)
    bad = backup.create(data, keep=2)
    assert backup.damaged(bad) and all(g.exists() for g in good) and (bad / "accounts.db").exists()


def test_an_interrupted_restore_can_be_run_again_and_the_app_will_not_start_on_half_of_it(service, data, monkeypatch):
    Person(service, "asha@example.com", "Asha Freight")
    before, made = content(data), backup.create(data)
    service.stop()
    replace, n = os.replace, []

    def dies(a, b):
        n.append(b)
        if len(n) == 2:
            raise KeyboardInterrupt
        replace(a, b)
    monkeypatch.setattr(backup.os, "replace", dies)
    with pytest.raises(KeyboardInterrupt):
        backup.restore(data, made.name)
    monkeypatch.setattr(backup.os, "replace", replace)
    with pytest.raises(backup.BackupError, match="restore"):
        service.restart()
    service.app = None
    backup.restore(data, made.name)
    assert content(data) == before
    service.restart()


def test_an_interrupted_backup_is_never_listed(service, data, monkeypatch):
    monkeypatch.setattr(backup, "_copy", lambda *a: (_ for _ in ()).throw(KeyboardInterrupt))
    with pytest.raises(KeyboardInterrupt):
        backup.create(data)
    assert backup.listed(data / "backups") == []


def test_only_the_newest_backups_are_kept(service, data):
    made = [backup.create(data, keep=3) for _ in range(5)]
    assert backup.listed(data / "backups") == made[2:]


def test_restoring_never_deletes_the_backup_it_restores_or_the_saved_copy(service, data):
    made = [backup.create(data, keep=2) for _ in range(2)]
    service.stop()
    result = backup.restore(data, made[0].name)
    assert made[0].exists() and result.saved.exists()


def test_files_are_private(service, data):
    Person(service, "asha@example.com", "Asha Freight")
    made = backup.create(data)
    for p in [data / "backups", made, *made.rglob("*")]:
        assert stat.S_IMODE(p.stat().st_mode) == (0o700 if p.is_dir() else 0o600), p
    service.stop()
    backup.restore(data, made.name)
    for p in [data / "accounts.db", *(data / "brokers").glob("*.db")]:
        assert stat.S_IMODE(p.stat().st_mode) == 0o600


def test_everyone_signs_in_again_and_old_invites_are_void_after_a_restore(service, data, clock):
    asha = Person(service, "asha@example.com", "Asha Freight")
    accounts = Accounts(data / "accounts.db", clock)
    code = accounts.new_invite(timedelta(days=7))
    made = backup.create(data)
    service.stop()
    backup.restore(data, made.name)
    assert accounts.user(asha.http.cookies["hf_session"]) is None
    with pytest.raises(ValueError, match="invite"):
        accounts.sign_up("B Freight", "B", "b@example.com", PASSWORD, code)


def test_a_business_that_joined_after_the_backup_is_saved_before_it_goes(service, data):
    Person(service, "asha@example.com", "Asha Freight")
    made = backup.create(data)
    Person(service, "ravi@example.com", "Ravi Logistics")
    service.stop()
    result = backup.restore(data, made.name)
    assert len(list((data / "brokers").glob("*.db"))) == 1
    assert len(list((result.saved / "brokers").glob("*.db"))) == 2


def test_names_that_are_not_backups_are_refused(service, data):
    service.stop()
    for name in ("../../etc", "", ".", "nothing"):
        with pytest.raises(backup.BackupError):
            backup.restore(data, name)
    with pytest.raises(backup.BackupError):
        backup.create(data.parent / "empty")
    assert not (data.parent / "empty").exists()


def test_the_commands(service, data):
    Person(service, "asha@example.com", "Asha Freight")

    def run(*args):
        return subprocess.run([sys.executable, "-m", "harness.backup", *args, "--data", str(data)], cwd=ROOT, capture_output=True, text=True)
    assert run("create").returncode == 0
    name = backup.listed(data / "backups")[0].name
    assert name in run("list").stdout
    assert run("check").returncode == 0 and run("check", name).returncode == 0
    refused = run("restore", name)
    assert refused.returncode == 2 and "running" in refused.stderr
    service.stop()
    done = run("restore", name)
    assert done.returncode == 0 and "saved" in done.stdout
    next((data / "backups" / name / "brokers").glob("*.db")).write_bytes(b"x")
    assert run("check").returncode == 1


def test_the_whatsapp_program_does_not_start_twice_on_one_file(tmp_path):
    env = {**os.environ, "OPENROUTER_API_KEY": "x", "MODEL_NAME": "openrouter:x", "WHATSAPP_TOKEN": "x", "WHATSAPP_PHONE_NUMBER_ID": "1", "WHATSAPP_APP_SECRET": "x",
           "WHATSAPP_VERIFY_TOKEN": "x", "WHATSAPP_ALLOWED_NUMBERS": SHIPPER}
    with only_one(tmp_path / "w.db"):
        r = subprocess.run([sys.executable, "-m", "harness.serve", "--port", "0", "--db", str(tmp_path / "w.db")], cwd=ROOT, env=env, capture_output=True, text=True, timeout=30)
    assert r.returncode == 2 and "already running" in r.stderr and not (tmp_path / "w.db").exists()


def test_a_restore_says_who_has_to_be_deleted_again(tmp_path, clock, capsys):
    s = Store(tmp_path / "whatsapp.db", clock)
    seed_transporters(s)
    made = backup.create(tmp_path)
    erase.request(s, "TR_01")
    erase.process(s)
    s.close()
    backup.main(["restore", made.name, "--data", str(tmp_path)])
    assert "TR_01 in whatsapp.db" in capsys.readouterr().out
