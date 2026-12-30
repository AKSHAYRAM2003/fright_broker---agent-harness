"""Getting in, and keeping others out: links instead of shared passwords, limits, and the second step."""
import base64
import re
import struct
import hashlib
import hmac
from datetime import timedelta

import pytest

from harness.api import accounts as acc
from harness.api.accounts import Accounts
from harness.api.app import create_app
from harness.api.twostep import code_at
from tests.integration.test_api import PASSWORD, Person, Service

NEW = "another-long-password"


class Mailing(Service):
    def __init__(self, path, clock):
        self.mails = []
        super().__init__(path, clock)

    def app_for(self, **kw):
        return create_app(self.path, lambda: self.model(), self.clock, mail=lambda *m: self.mails.append(m), site="https://hf.example", demo_to="sales@hf.example", **kw)


@pytest.fixture
def service(tmp_path, clock):
    s = Mailing(tmp_path, clock)
    yield s
    s.stop()


@pytest.fixture
def asha(service):
    return Person(service, "asha@example.com", "Asha Freight")


def token(link):
    return link.partition("#")[2]


def login(service, email="asha@example.com", password=PASSWORD, address=None, **more):
    p = Person(service, email)
    if address:
        p.http.headers["X-Forwarded-For"] = address
    return p, p.post("/login", email=email, password=password, **more)


# --- a dispatcher chooses their own password --------------------------------------
def test_a_dispatcher_sets_their_own_password_with_a_link(service, asha):
    made = asha.post("/team", name="Dev", email="dev@example.com").json()
    assert made["path"].startswith("/password#") and asha.get("/team")[1]["joined"] is False
    assert login(service, "dev@example.com", "")[1].status_code == 401
    guest = service.browser()
    assert guest.post("/api/password", json={"token": token(made["path"]), "password": NEW}).status_code == 200
    dev, r = login(service, "dev@example.com", NEW)
    assert r.status_code == 200 and dev.get("/me")["role"] == "dispatcher" and asha.get("/team")[1]["joined"] is True
    assert guest.post("/api/password", json={"token": token(made["path"]), "password": PASSWORD}).status_code == 400  # once only


def test_a_short_password_does_not_use_up_the_link(service, asha):
    link = asha.post("/team", name="Dev", email="dev@example.com").json()["path"]
    guest = service.browser()
    assert guest.post("/api/password", json={"token": token(link), "password": "short"}).status_code == 400
    assert guest.post("/api/password", json={"token": token(link), "password": NEW}).status_code == 200


def test_links_end_and_a_newer_one_replaces_the_older(service, asha, clock):
    made = asha.post("/team", name="Dev", email="dev@example.com").json()
    newer = asha.post(f"/team/{made['id']}/link").json()["path"]
    use = lambda link: service.browser().post("/api/password", json={"token": token(link), "password": NEW}).status_code
    assert use(made["path"]) == 400
    clock.forward(days=8)
    assert use(newer) == 400 and use("/password#nonsense") == 400


def test_an_owner_cannot_make_links_for_others_or_for_themselves(service, asha):
    ravi = Person(service, "ravi@example.com", "Ravi Roadlines")
    assert ravi.post(f"/team/{asha.get('/me')['id']}/link").status_code == 404
    assert asha.post(f"/team/{asha.get('/me')['id']}/link").status_code == 404  # an open screen must not be enough to take the account over


def test_a_removed_persons_link_stops_working(service, asha):
    made = asha.post("/team", name="Dev", email="dev@example.com").json()
    asha.http.delete(f"/api/team/{made['id']}")
    assert service.browser().post("/api/password", json={"token": token(made["path"]), "password": NEW}).status_code == 400


# --- a forgotten or changed password -------------------------------------------------
def test_forgotten_password_by_email(service, asha):
    assert service.browser().post("/api/password/forgot", json={"email": "Asha@example.com "}).json() == {"ok": True, "mail": True}
    to, subject, text = service.mails[-1]
    link = re.search(r"https://hf\.example/password#\S+", text)[0]
    assert to == "asha@example.com" and service.browser().post("/api/password", json={"token": token(link), "password": NEW}).status_code == 200
    assert asha.http.get("/api/me").status_code == 401  # signed out everywhere
    assert login(service, password=NEW)[1].status_code == 200 and login(service)[1].status_code == 401


def test_nobody_learns_who_has_an_account(service, asha):
    n = len(service.mails)
    known = service.browser().post("/api/password/forgot", json={"email": "asha@example.com"}).json()
    assert service.browser().post("/api/password/forgot", json={"email": "nobody@example.com"}).json() == known and len(service.mails) == n + 1


def test_reset_mails_cannot_be_used_to_flood_someone(service, asha):
    n = len(service.mails)
    for _ in range(6):
        service.browser().post("/api/password/forgot", json={"email": "asha@example.com"})
    assert len(service.mails) == n + 1


def test_without_mail_the_page_says_so(tmp_path, clock):
    s = Service(tmp_path, clock)
    try:
        assert s.browser().post("/api/password/forgot", json={"email": "a@example.com"}).json() == {"ok": True, "mail": False}
    finally:
        s.stop()


def test_changing_the_password_needs_the_old_one_and_signs_out_the_others(service, asha):
    other, _ = login(service)
    assert asha.post("/password/change", old="wrong-password", new=NEW).status_code == 400
    assert asha.post("/password/change", old=PASSWORD, new=NEW).status_code == 200
    assert asha.get("/me") and other.http.get("/api/me").status_code == 401


def test_guessing_the_old_password_is_limited(service, asha):
    codes = [asha.post("/password/change", old="wrong-password", new=NEW).status_code for _ in range(6)]
    assert codes[-1] == 429


# --- confirming the email ---------------------------------------------------------------
def test_a_new_owner_confirms_their_email(service, asha):
    assert asha.get("/me")["email_confirmed"] is False
    link = re.search(r"https://hf\.example/confirm#\S+", service.mails[0][2])[0]
    assert service.browser().post("/api/password", json={"token": token(link), "password": NEW}).status_code == 400  # not the same kind of link
    assert service.browser().post("/api/confirm", json={"token": token(link)}).status_code == 200
    assert asha.get("/me")["email_confirmed"] is True


# --- limits ---------------------------------------------------------------------------------
def test_one_address_cannot_try_many_accounts(service, asha):
    codes = [login(service, f"u{i}@example.com", "wrong-password", address="203.0.113.7")[1].status_code for i in range(acc.ADDRESS_TRIES + 1)]
    assert codes[0] == 401 and codes[-1] == 429
    assert login(service, address="203.0.113.7")[1].status_code == 429 and login(service, address="203.0.113.8")[1].status_code == 200


def test_a_made_up_address_in_front_does_not_help(service):
    codes = [login(service, f"u{i}@example.com", "wrong-password", address=f"10.0.0.{i}, 203.0.113.7")[1].status_code for i in range(acc.ADDRESS_TRIES + 1)]
    assert codes[-1] == 429


def test_signing_in_correctly_is_not_counted(service, asha):
    for _ in range(acc.ADDRESS_TRIES + 2):
        assert login(service, address="203.0.113.7")[1].status_code == 200


def test_invite_codes_cannot_be_guessed_forever(tmp_path, clock):
    s = Service(tmp_path, clock)
    s.app_for = lambda **kw: create_app(s.path, lambda: s.model(), s.clock)
    s.restart()
    try:
        form = dict(business="X Freight", name="X", email="x@example.com", password=PASSWORD, invite="guess")
        codes = [s.browser().post("/api/signup", json=form).status_code for _ in range(acc.ADDRESS_TRIES + 1)]
        assert codes[0] == 400 and codes[-1] == 429
    finally:
        s.stop()


# --- the second step ---------------------------------------------------------------------------
def turn_on(person, clock):
    started = person.post("/two-step/start", password=PASSWORD).json()
    r = person.post("/two-step/on", code=code_at(started["key"], clock()))
    return started["key"], r.json()["recovery"]


def test_codes_match_the_standard():
    key = base64.b32encode(b"12345678901234567890").decode()  # RFC 6238, appendix B
    from datetime import datetime, timezone
    for seconds, digits in ((59, "287082"), (1111111109, "081804"), (20000000000, "353130")):
        assert code_at(key, datetime.fromtimestamp(seconds, timezone.utc)) == digits


def test_signing_in_then_needs_a_code(service, asha, clock):
    key, _ = turn_on(asha, clock)
    clock.forward(minutes=5)
    p, r = login(service)
    assert r.json() == {"ok": False, "code_needed": True} and p.http.get("/api/me").status_code == 401
    assert login(service, code="000000")[1].status_code == 401
    good = code_at(key, clock())
    assert login(service, code=good)[1].json() == {"ok": True}
    assert login(service, code=good)[1].status_code == 401  # a code seen over somebody's shoulder does not work again


def test_a_wrong_password_never_mentions_the_second_step(service, asha, clock):
    turn_on(asha, clock)
    assert "code" not in login(service, password="wrong-password")[1].text


def test_codes_cannot_be_guessed(service, asha, clock):
    key, _ = turn_on(asha, clock)
    clock.forward(minutes=5)
    codes = [login(service, code="000000")[1].status_code for _ in range(6)]
    assert codes[-1] == 429 and login(service, code=code_at(key, clock()))[1].status_code == 429


def test_a_recovery_code_works_once(service, asha, clock):
    _, recovery = turn_on(asha, clock)
    assert len(recovery) == 8
    assert login(service, code=recovery[0].upper())[1].status_code == 200 and login(service, code=recovery[0])[1].status_code == 401


def test_it_is_only_on_after_a_right_code(service, asha, clock):
    assert asha.post("/two-step/start", password="wrong-password").status_code == 400
    started = asha.post("/two-step/start", password=PASSWORD).json()
    assert started["qr"].startswith("<svg") and started["key"] in started["uri"]
    assert asha.post("/two-step/on", code="000000").status_code == 400 and asha.get("/me")["two_step"] is False
    assert login(service)[1].json() == {"ok": True}


def test_turning_it_off_needs_the_password(service, asha, clock):
    turn_on(asha, clock)
    assert asha.get("/me")["two_step"] is True and asha.post("/two-step/off", password="wrong-password").status_code == 400
    assert asha.post("/two-step/off", password=PASSWORD).status_code == 200 and login(service)[1].json() == {"ok": True}


def test_a_reset_link_does_not_skip_the_second_step(service, asha, clock):
    turn_on(asha, clock)
    service.browser().post("/api/password/forgot", json={"email": "asha@example.com"})
    link = re.search(r"/password#\S+", service.mails[-1][2])[0]
    service.browser().post("/api/password", json={"token": token(link), "password": NEW})
    assert login(service, password=NEW)[1].json() == {"ok": False, "code_needed": True}


# --- files from before, and the demo form ---------------------------------------------------------
def test_an_older_accounts_file_still_opens(tmp_path, clock):
    import sqlite3
    db = sqlite3.connect(tmp_path / "accounts.db")
    db.executescript("""CREATE TABLE brokers(id TEXT PRIMARY KEY, name TEXT NOT NULL, created_at TEXT NOT NULL);
CREATE TABLE users(id TEXT PRIMARY KEY, broker_id TEXT NOT NULL, name TEXT NOT NULL, email TEXT UNIQUE NOT NULL, role TEXT NOT NULL, password TEXT NOT NULL, removed_at TEXT);""")
    db.execute("INSERT INTO brokers VALUES('b','Old','2026-01-01')")
    db.execute("INSERT INTO users VALUES('U1','b','Old','old@example.com','owner',?,NULL)", (acc._hash(PASSWORD, b"1" * 16),))
    db.commit()
    a = Accounts(tmp_path / "accounts.db", clock)
    assert a.check("old@example.com", PASSWORD)["id"] == "U1" and a.people("b")[0]["joined"]


def test_a_demo_request_is_kept_and_passed_on(service):
    guest = service.browser()
    assert guest.post("/api/demo", json={"email": "new@example.com", "name": "Neha", "company": "Neha Transport"}).status_code == 200
    assert service.mails[-1][0] == "sales@hf.example" and "Neha Transport" in service.mails[-1][2]
    assert Accounts(service.path / "accounts.db", service.clock).demos()[0]["email"] == "new@example.com"
    assert guest.post("/api/demo", json={"email": "+91 98000 00000"}).status_code == 200
    assert guest.post("/api/demo", json={"email": "not an email"}).status_code == 400


def test_the_demo_form_cannot_be_flooded(service):
    codes = [service.browser().post("/api/demo", json={"email": f"n{i}@example.com"}).status_code for i in range(acc.DEMO_TRIES + 1)]
    assert codes[-1] == 429
