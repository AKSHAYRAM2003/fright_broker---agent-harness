"""A new business can join only with an invite code made on this computer."""
import re
import sqlite3
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from harness import invite
from harness.api.accounts import Accounts
from harness.api.app import create_app
from harness.channels.simulated import SimulatedWhatsApp
from harness.model.practice import PracticeModel

PASSWORD = "a-long-password"


@pytest.fixture
def accounts(tmp_path, clock):
    return Accounts(tmp_path / "accounts.db", clock)


@pytest.fixture
def real(tmp_path, clock):
    """The service as it runs with a real model: invites are needed."""
    with TestClient(create_app(tmp_path, PracticeModel, clock, channel=SimulatedWhatsApp()), headers={"X-HappyFreight": "1"}) as http:
        yield http


def form(email="a@example.com", **more):
    return dict(business="Asha Freight", name="Asha", email=email, password=PASSWORD, **more)


def test_no_business_can_join_without_a_code(real, accounts):
    assert real.get("/api/health").json()["invite_needed"]
    for bad in ({}, {"invite": ""}, {"invite": "guess"}):
        r = real.post("/api/signup", json=form(**bad))
        assert r.status_code == 400 and "invite" in r.json()["detail"]
    assert accounts.brokers() == []


def test_a_code_works_once(real, accounts):
    code = accounts.new_invite(timedelta(days=7))
    assert real.post("/api/signup", json=form(invite=f" {code} ")).status_code == 200
    assert real.post("/api/signup", json=form("b@example.com", invite=code)).status_code == 400
    assert len(accounts.brokers()) == 1


def test_a_code_expires(accounts, clock):
    code = accounts.new_invite(timedelta(days=7))
    clock.forward(days=7, seconds=1)
    with pytest.raises(ValueError, match="invite"):
        accounts.sign_up(**form(), invite=code)


def test_a_mistake_in_the_form_does_not_use_up_the_code(accounts):
    code = accounts.new_invite(timedelta(days=7))
    with pytest.raises(ValueError, match="password"):
        accounts.sign_up(**{**form(), "password": "short"}, invite=code)
    assert accounts.sign_up(**form(), invite=code)


def test_two_people_using_one_code_at_once_make_one_business(accounts):
    code, done = accounts.new_invite(timedelta(days=7)), []

    def join(i):
        try:
            done.append(accounts.sign_up(**form(f"p{i}@example.com"), invite=code))
        except ValueError:
            pass
    threads = [threading.Thread(target=join, args=(i,)) for i in range(6)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert len(done) == len(accounts.brokers()) == 1


def test_the_code_itself_is_not_stored(accounts, tmp_path):
    code = accounts.new_invite(timedelta(days=7))
    assert code.encode() not in b"".join(f.read_bytes() for f in tmp_path.rglob("*") if f.is_file())


def test_without_a_code_nobody_learns_who_has_an_account(real, accounts):
    real.post("/api/signup", json=form(invite=accounts.new_invite(timedelta(days=7))))
    assert "account" not in real.post("/api/signup", json=form()).json()["detail"]


def test_practice_mode_needs_no_code(tmp_path, clock):
    with TestClient(create_app(tmp_path, PracticeModel, clock, channel=SimulatedWhatsApp(), practice=True), headers={"X-HappyFreight": "1"}) as http:
        assert not http.get("/api/health").json()["invite_needed"]
        assert http.post("/api/signup", json=form()).status_code == 200


def test_the_command_makes_a_code_that_works(tmp_path, capsys):
    invite.main(["--data", str(tmp_path), "--days", "2"])
    code = re.search(r"^  (\S+)$", capsys.readouterr().out, re.M)[1]
    from datetime import datetime, timezone
    assert Accounts(tmp_path / "accounts.db", lambda: datetime.now(timezone.utc)).sign_up(**form(), invite=code)
    for days in ("0", "-1", "1000"):
        with pytest.raises(SystemExit):
            invite.main(["--data", str(tmp_path), "--days", days])


def test_an_older_accounts_file_still_opens(tmp_path, clock):
    Accounts(tmp_path / "accounts.db", clock)
    db = sqlite3.connect(tmp_path / "accounts.db")
    db.execute("DROP TABLE invites")
    db.commit()
    db.close()
    assert Accounts(tmp_path / "accounts.db", clock).new_invite(timedelta(days=1))
