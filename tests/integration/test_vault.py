"""Encrypted data: nobody who only has the file can read a name, number or message, and the app works as before."""
import re
import sqlite3

import pytest

from harness.api.app import create_app
from harness.memory import erase, vault
from harness.memory.store import Store
from harness.settings import ROOT
from harness.memory.vault import SEALED, Vault, VaultError, new_key
from tests.conftest import SHARMA, SHIPPER
from tests.integration.test_api import Person, Service

SECRETS = ("Meera", "Sharma Road Carriers", "9000011111", "9845012345", "Bhiwandi tomorrow")


class Sealed(Service):
    def __init__(self, path, clock, key):
        self.key = key
        super().__init__(path, clock)

    def app_for(self, **kw):
        return create_app(self.path, lambda: self.model(), self.clock, vault=self.key and Vault(self.key), **kw)


def raw(folder):
    return b"".join(f.read_bytes() for f in folder.rglob("*") if f.is_file() and not f.name.startswith("accounts.db"))


def talk(service, email="asha@example.com"):
    p = Person(service, email, "Asha Freight")
    p.post("/transporters", phone=SHARMA, name="Sharma Road Carriers", contact="Ramesh", lanes=["BLR-BHW"])
    p.post("/simulate", phone=SHIPPER, name="Meera", text="Need 32ft MXL from Peenya to Bhiwandi tomorrow 2 PM, 14 MT pharma. Rate 52k.")
    p.post("/simulate", phone=SHARMA, name="", text="46000 all in, toll included")
    return p


def test_values_come_back_and_equal_values_can_be_looked_up():
    v = Vault(new_key())
    for value in ("+919000011111", "नमस्ते", b"\xff\xd8photo"):
        sealed = v.seal(value)
        assert sealed != value and v.seal(value) == sealed and v.unseal(sealed) == value
    for value in (None, "", b"", 7, "never sealed"):
        assert v.unseal(value) == value
    assert v.seal("") == "" and v.seal(None) is None and v.seal(7) == 7


def test_a_wrong_key_or_changed_value_is_refused():
    sealed = Vault(new_key()).seal("+919000011111")
    with pytest.raises(VaultError):
        Vault(new_key()).unseal(sealed)
    for key in ("", "short", "x" * 88):
        with pytest.raises(VaultError):
            Vault(key)


def test_text_that_looks_encrypted_is_only_text(tmp_path, clock):
    s = Store(tmp_path / "b.db", clock, vault=Vault(new_key()))
    s.insert("notes", id="N1", text=vault.TEXT + "abc", created_at=s.now())
    assert s.notes()[0]["text"] == vault.TEXT + "abc"


def test_the_file_shows_nobody(tmp_path, clock):
    service = Sealed(tmp_path, clock, new_key())
    try:
        p = talk(service)
        assert {t["phone"] for t in p.get("/transporters")} == {SHARMA}
        found = p.get("/desk")["loads"]
        assert len(found) == 1
        for secret in SECRETS:
            assert secret.encode() not in raw(tmp_path / "brokers"), secret
    finally:
        service.stop()
    for secret in SECRETS:
        assert secret.encode() not in raw(tmp_path / "brokers"), secret


def test_plain_data_is_encrypted_at_the_next_start_and_nothing_is_lost(tmp_path, clock):
    service = Sealed(tmp_path, clock, None)
    p = talk(service)
    before = p.get("/desk")["loads"], p.get("/transporters"), p.get("/messages")
    service.stop()
    assert b"Meera" in raw(tmp_path / "brokers")
    service.key = new_key()
    service.restart()
    p.reconnect()
    try:
        assert (p.get("/desk")["loads"], p.get("/transporters"), p.get("/messages")) == before
        for secret in SECRETS:
            assert secret.encode() not in raw(tmp_path / "brokers"), secret
        p.post("/simulate", phone=SHIPPER, name="Meera", text="kab tak?")
        assert len([c for c in p.get("/people") if c["kind"] == "shipper"]) == 1  # the same person, not a new one
    finally:
        service.stop()


def test_the_audit_log_is_locked_again_after_encrypting(tmp_path, clock):
    s = Store(tmp_path / "b.db", clock)
    s.event(None, "note", text="Meera")
    s.close()
    s = Store(tmp_path / "b.db", clock, vault=Vault(new_key()))
    assert s.rows("SELECT data FROM events")[0]["data"] == {"text": "Meera"}
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        s.db.execute("UPDATE events SET kind='x'")


def test_a_crash_while_encrypting_changes_nothing(tmp_path, clock, monkeypatch):
    s = Store(tmp_path / "b.db", clock)
    s.insert("notes", id="N1", text="Meera pays late", created_at=s.now())
    s.event(None, "note", text="Meera")
    s.close()
    v = Vault(new_key())
    with monkeypatch.context() as m:
        m.setattr(vault, "_mark", lambda *a: (_ for _ in ()).throw(RuntimeError("power cut")))
        with pytest.raises(RuntimeError):
            Store(tmp_path / "b.db", clock, vault=v)
    s = Store(tmp_path / "b.db", clock)
    assert s.notes()[0]["text"] == "Meera pays late"
    s.close()
    assert Store(tmp_path / "b.db", clock, vault=v).notes()[0]["text"] == "Meera pays late"


@pytest.mark.parametrize("key", [None, new_key()])
def test_encrypted_data_does_not_open_without_its_key(tmp_path, clock, key):
    Store(tmp_path / "b.db", clock, vault=Vault(new_key())).close()
    with pytest.raises(VaultError, match="DATA_KEY"):
        Store(tmp_path / "b.db", clock, vault=key and Vault(key))


def test_every_table_with_people_in_it_is_covered():
    plain = {"loads"}  # places, goods and dates; only the reason for a hold is text
    assert erase.CLEANED - plain <= SEALED.keys()
    assert "held" in SEALED["loads"]


def test_a_deleted_person_is_gone_from_encrypted_data_too(tmp_path, clock):
    service = Sealed(tmp_path, clock, new_key())
    try:
        p = talk(service)
        load = p.get("/desk")["loads"][0]["id"]
        p.post(f"/loads/{load}/cancel", note="not needed")
        shipper = next(c for c in p.get("/people") if c["kind"] == "shipper")
        assert p.http.delete(f"/api/people/{shipper['id']}").status_code == 200
        service.settle()
        assert not [c for c in p.get("/people") if c["kind"] == "shipper"]
    finally:
        service.stop()
    s = Store(next((tmp_path / "brokers").glob("*.db")), clock, vault=Vault(service.key))
    everything = "".join(str(s.rows(f"SELECT * FROM {t['name']}")) for t in s.rows("SELECT name FROM sqlite_master WHERE type='table'"))
    assert "Meera" not in everything and "9000011111" not in everything and "Sharma" in everything


def test_the_key_is_made_once_and_never_shown(tmp_path, capsys, monkeypatch):
    env = tmp_path / ".env"
    env.write_text("OTHER=1\n")
    monkeypatch.setattr(vault, "ENV", env)
    monkeypatch.delenv("DATA_KEY", raising=False)
    vault.main(["new"])
    key = env.read_text().split("DATA_KEY=")[1].strip()
    Vault(key)
    assert "OTHER=1" in env.read_text() and env.stat().st_mode & 0o777 == 0o600
    with pytest.raises(SystemExit):
        vault.main(["new"])  # a second key would make the data unreadable
    assert env.read_text().count("DATA_KEY=") == 1 and key in env.read_text()
    out = capsys.readouterr()
    assert key not in out.out + out.err


def test_no_query_compares_an_encrypted_column_with_a_plain_value():
    """`reason=?` finds nothing in an encrypted file, silently. It has to be `reason=seal(?)`. This once made payment reminders come back at every start."""
    column = "|".join(sorted(vault.NAMES))
    plain = re.compile(rf"\b({column})\b\s*(=|!=|<>|IS|IS NOT|IN|LIKE)\s*\(?\?|json_extract\(\s*({column})\b")
    found = []
    for path in (ROOT / "harness").rglob("*.py"):
        if "baseline" not in path.parts:
            for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if plain.search(line) and "SET text=?" not in line:  # erasing writes the fixed word "[deleted]"
                    found.append(f"{path.name}:{i}")
    assert not found
