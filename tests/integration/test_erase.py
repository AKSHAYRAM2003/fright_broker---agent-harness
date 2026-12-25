"""When someone asks to be deleted, nothing that identifies them stays, and nothing else in the audit log changes."""
import json
import sqlite3

import pytest

from harness.cli import command
from harness.domain.schemas import LoadStatus
from harness.domain.stages import move
from harness.memory import erase, stops
from harness.memory.directory import edit_transporter, seed_transporters
from harness.memory.store import Store
from harness.model.base import Media
from harness.model.scripted import call, say
from harness.policy.permissions import PERMISSIONS, Permission, permission_for
from harness.runtime.harness import Harness
from harness.tools.freight import TOOLS
from tests.conftest import FULL, PATIL, SHARMA, SHIPPER
from tests.integration.test_media import VOICE
from tests.integration.test_safety import BOOK, SOURCED, quoted

OWNER = {"id": "U1", "name": "Asha", "role": "owner"}
SECRETS = ["Ramesh", "Sharma", "9845012345", "98450 12345", "46k final", "46K FINAL", "my cousin will drive"]
TO_DELIVERED = [LoadStatus.DRIVER_ASSIGNED, LoadStatus.LOADING_COMPLETED, LoadStatus.IN_TRANSIT, LoadStatus.DELIVERED, LoadStatus.CLOSED]


def desk(h, actor=OWNER):
    return Harness(Store(h.store.path, h.clock, actor=actor), None, None, h.clock, worker=False)


def everything(store):
    """Every row of every table, as text."""
    tables = [r["name"] for r in store.rows("SELECT name FROM sqlite_master WHERE type='table'")]
    shown = store.vault.unseal if store.vault else lambda v: v
    return "\n".join(f"{t}: {tuple(map(shown, r))}" for t in tables for r in store.db.execute(f"SELECT * FROM {t}"))


def raw_bytes(h):
    folder = h.store.path.parent
    found = b"".join(f.read_bytes() for f in folder.iterdir() if f.is_file())
    return found + everything(h.store).encode() if h.store.vault else found  # encrypted text has to be looked at decrypted too


def busy_life(make, *more):
    """A booked and delivered load with Sharma, whose details are by now in many places."""
    h, load = quoted(make, call("escalate_to_broker", reason="Ramesh says my cousin will drive"), BOOK, say("Sharma is the cheapest"), *more,
                     text="46k final, my cousin will drive. Call 98450 12345")
    h.add_note("Ramesh Sharma (+91 98450 12345) always loads on time")
    h.tell_agent(load, "tell Ramesh to hurry")
    h.receive(SHARMA, "", media=Media("voice", "audio/ogg", b"RECORDING-OF-RAMESH"), external_id="wamid.SHARMA")
    h.store.update("media", "message_id", h.store.row("SELECT * FROM media")["message_id"], status="read", readings=["46k final ok", "46k final ok"])
    h.receive(PATIL, "Ramesh Sharma told me about this")
    h.store.db.execute("UPDATE approvals SET status='pending' WHERE id='AP1'")
    h.store.event(load, "approval_rejected", approval_id="AP1", note="Ramesh is always late")
    return h, load


def finish(h, load, book=True):
    for status in [LoadStatus.BOOKED, *TO_DELIVERED]:
        if status == LoadStatus.BOOKED:
            h.store.update("loads", "id", load, status=status.value)
            card = h.store.row("SELECT * FROM approvals WHERE id='AP1'")
            h.store.insert("trips", id="TRIP1", load_id=load, transporter_id="TR_01", approval_id="AP1", amount=46000, customer_rate=52000, terms=card["facts"], created_at=h.store.now())
        else:
            move(h.store, load, status)


def test_nothing_that_identifies_the_person_is_left_but_the_figures_are(make):
    h, load = busy_life(make)
    finish(h, load)
    assert all(s in everything(h.store) for s in ("Ramesh", "9845012345", "46k final", "RECORDING-OF-RAMESH"))
    h.delete_person("TR_01")
    left = everything(h.store)
    for s in [*SECRETS, "RECORDING", "wamid.SHARMA"]:
        assert s not in left, s
    trip = h.store.trip(load)
    assert trip["amount"] == trip["terms"]["amount"] == 46000 and trip["terms"]["margin"] == 6000 and h.store.quotes(load)[0]["amount"] == 46000
    assert h.store.contact("TR_01")["contact_name"] == "Deleted person" and not h.store.contact("TR_01")["verified"]


def test_it_is_gone_from_the_files_too(make):
    h, load = busy_life(make)
    finish(h, load)
    assert b"my cousin will drive" in raw_bytes(h)
    h.delete_person("TR_01")
    found = raw_bytes(h)
    for s in ("Ramesh", "9845012345", "my cousin will drive", "RECORDING-OF-RAMESH"):
        assert s.encode() not in found, s


def test_other_people_and_other_records_stay_as_they_were(make):
    h, load = busy_life(make)
    finish(h, load)
    before = h.store.rows("SELECT * FROM events ORDER BY seq")
    h.delete_person("TR_01")
    after = h.store.rows("SELECT * FROM events ORDER BY seq")
    assert [(e["seq"], e["load_id"], e["kind"], e["created_at"]) for e in before] == [(e["seq"], e["load_id"], e["kind"], e["created_at"]) for e in after[:len(before)]]
    assert h.store.message("M1")["text"] == FULL and next(e for e in after if e["data"].get("message_id") == "M1")["data"]["text"] == FULL
    assert h.store.contact("TR_03")["contact_name"] == "Sunil Patil"
    patil = h.store.row("SELECT * FROM messages WHERE contact_id='TR_03' AND direction='in'")
    assert "told me about this" in patil["text"] and "Ramesh" not in patil["text"]


def test_a_shipper_can_be_deleted_too(make):
    h, load = quoted(make, BOOK, say("w"))
    h.store.update("contacts", "id", "SH_1", contact_name="Meera Textiles")
    h.cancel_load(load)
    h.delete_person("SH_1")
    left = everything(h.store)
    assert "Meera" not in left and "9000011111" not in left and FULL not in left and "Need 32ft" not in left
    assert h.store.load(load)["customer_rate"] == 52000 and h.store.load(load)["origin"]
    assert "46k final" in left and h.store.contact("TR_01")["contact_name"] == "Ramesh Sharma"  # the other side did not ask
    assert h.store.row("SELECT * FROM approvals")["facts"]["transporter"] == "Sharma Road Carriers"


def test_who_deleted_whom_and_when_stays_on_record_without_the_name(make):
    h, load = busy_life(make)
    finish(h, load)
    desk(h).delete_person("TR_01")
    h.run()
    e = h.store.row("SELECT * FROM events WHERE kind='person_deleted'")
    assert e["data"] == {"contact_id": "TR_01", "contact_kind": "transporter", "by": "Asha", "by_id": "U1"} and e["created_at"]
    assert stops.history(h.store)[0]["kind"] == "person_deleted"


@pytest.mark.parametrize("setup,words", [
    (lambda h, load: None, "still open"),
    (lambda h, load: h.store.update("loads", "id", load, status="IN_TRANSIT"), "trip"),
    (lambda h, load: h.store.update("loads", "id", load, status="DELIVERED"), "receipt or payments"),
    (lambda h, load: h.store.update("loads", "id", load, status="POD_VERIFIED"), "receipt or payments"),
])
@pytest.mark.parametrize("who", ["TR_01", "SH_1"])
def test_refused_while_a_load_or_trip_is_going_on(make, setup, words, who):
    h, load = busy_life(make)
    if words != "still open":
        finish(h, load)
    setup(h, load)
    before = everything(h.store)
    with pytest.raises(ValueError, match=words):
        h.delete_person(who)
    assert everything(h.store) == before


def test_someone_who_lost_the_booking_can_be_deleted_during_the_trip(make):
    h, load = busy_life(make)
    finish(h, load)
    h.store.update("loads", "id", load, status="IN_TRANSIT")
    h.delete_person("TR_03")
    assert "Patil" not in everything(h.store) and h.store.trip(load)["terms"]["transporter"] == "Sharma Road Carriers"


def test_the_audit_log_is_locked_again_even_after_an_error(make, monkeypatch):
    h, load = busy_life(make)
    finish(h, load)
    before = everything(h.store).replace("deletions", "")
    clean = erase._events

    def breaks(*a):
        clean(*a)
        raise RuntimeError("halfway")
    monkeypatch.setattr(erase, "_events", breaks)
    h.delete_person("TR_01")
    assert "Ramesh" in everything(h.store) and h.store.contact("TR_01")["contact_name"] == "Ramesh Sharma"
    assert [l for l in before.splitlines() if l.startswith("events")] == [l for l in everything(h.store).splitlines() if l.startswith("events")][:before.count("\nevents")]
    assert any(a["kind"] == "deletion" for a in h.alerts())
    monkeypatch.setattr(erase, "_events", clean)
    h.delete_person("TR_01")
    for sql in ("UPDATE events SET kind='x'", "DELETE FROM events"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            h.store.db.execute(sql)
    assert "Ramesh" not in everything(h.store)


def test_another_connection_never_finds_the_log_open(make, monkeypatch):
    h, load = busy_life(make)
    finish(h, load)
    clean = erase._events

    def meanwhile(*a):
        other = sqlite3.connect(h.store.path, timeout=0)
        with pytest.raises((sqlite3.OperationalError, sqlite3.IntegrityError)):
            other.execute("UPDATE events SET kind='x'")
        assert other.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger'").fetchone()[0] == 2
        other.close()
        return clean(*a)
    monkeypatch.setattr(erase, "_events", meanwhile)
    h.delete_person("TR_01")
    assert "Ramesh" not in everything(h.store)


def test_only_the_owner_may_ask(make):
    h, load = busy_life(make)
    finish(h, load)
    with pytest.raises(PermissionError):
        desk(h, {"id": "U2", "name": "Dev", "role": "dispatcher"}).delete_person("TR_01")


def test_the_model_cannot_reach_it(make):
    assert permission_for("delete_person") == Permission.DENY and not [t for t in [*PERMISSIONS, *(t.name for t in TOOLS)] if "delete" in t or "erase" in t]
    h = make(call("delete_person", contact_id="TR_01"), say("w"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    assert not json.loads(h.store.transcript(load)[2]["content"])["ok"] and h.store.contact("TR_01")["contact_name"] == "Ramesh Sharma"


def test_asking_while_the_model_is_thinking_leaves_nothing_behind(make):
    """The worker deletes between two steps of the agent, so an answer in progress cannot bring the name back."""
    h, load = busy_life(make)
    finish(h, load)

    def deleted_meanwhile(messages):
        desk(h).delete_person("TR_01")
        return "I could also ask Sharma Road Carriers, Ramesh Sharma"
    h.model.steps = [deleted_meanwhile]
    h.receive("+919000077777", "need a truck")
    h.run()
    assert not [s for s in SECRETS if s in everything(h.store)]


def test_a_new_load_that_starts_before_the_deletion_stops_it(make):
    h = make(say("w"))
    h.receive(SHIPPER, "hello", name="Meera")
    h.cancel_load("L1")
    desk(h).delete_person("SH_1")
    h.receive(SHIPPER, FULL)
    h.run()
    assert h.store.contact("SH_1")["contact_name"] == "Meera" and any("SH_1" in a["reason"] for a in h.alerts())


def test_deleting_works_while_everything_is_paused(make):
    h, load = busy_life(make)
    finish(h, load)
    h.pause_all()
    desk(h).delete_person("TR_01")
    h.run()
    assert "Ramesh" not in everything(h.store)


def test_someone_who_writes_again_later_is_a_new_person(make):
    h, load = busy_life(make)
    finish(h, load)
    h.delete_person("TR_01")
    new = h.receive(SHARMA, "hello again")
    assert h.store.load(new)["shipper_id"] not in ("TR_01", "SH_1")
    assert not edit_transporter(h.store, "TR_01", "Back again", ["BLR-BHW"], "", True)
    seed_transporters(h.store)
    assert h.store.contact("TR_01")["contact_name"] == "Deleted person"
    with pytest.raises(ValueError):
        h.delete_person("TR_01")
    with pytest.raises(ValueError):
        h.delete_person("TR_99")


def test_an_unread_voice_note_and_failed_deliveries_go_too(make):
    h = make(say("w"))
    h.receive(SHARMA, "", media=VOICE)  # fits no load
    h.receive(SHARMA, "please call me")
    h.store.insert("inbox", raw='{"from": "919845012345", "text": "please call me"}', status="failed", created_at=h.store.now())
    h.delete_person("TR_01")
    assert not h.store.rows("SELECT * FROM media") and "please call me" not in everything(h.store)
    assert not [a for a in h.alerts() if a["kind"] == "unmatched_message"]


def test_open_loads_carry_on_with_the_name_removed_from_the_agents_history(make):
    h = make(*SOURCED[:1], call("find_transporters"), call("send_rate_request", transporter_ids=["TR_03"]), say("w"), say("ok"))
    load = h.receive(SHIPPER, FULL)
    h.run()
    edit_transporter(h.store, "TR_01", "New Name Carriers", ["BLR-BHW"], "Ramesh Sharma", True)
    h.delete_person("TR_01")
    assert not [n for n in ("Sharma Road", "New Name") if n in everything(h.store)] and h.store.transcript(load)
    h.receive(PATIL, "44000 final")
    h.run()
    assert h.store.load(load)["held"] is None and "Sharma Road" not in json.dumps(h.model.seen[-1])


def test_numbers_written_in_other_ways_are_found():
    find = erase.Finder({"phone": "+919845012345", "contact_name": "Ramesh Sharma", "business_name": "Sharma Road Carriers"})
    for text in ("9845012345", "+91 98450 12345", "98450-12345", "09845012345", "९८४५०१२३४५", "೯೮೪೫೦೧೨೩೪೫", "919845012345", "call ramesh SHARMA"):
        assert "[deleted]" in find.scrub(text) and not any(c.isdigit() for c in find.scrub(text)), text
    assert find.scrub("pay 46000 for 14 tonnes to Peenya on 98450123456789") == "pay 46000 for 14 tonnes to Peenya on 98450123456789"


def test_every_table_has_been_thought_about(make):
    """A new table fails here until someone decides what deleting a person does to it, in harness/memory/erase.py."""
    tables = {r["name"] for r in make().store.rows("SELECT name FROM sqlite_master WHERE type='table'")}
    assert tables == erase.CLEANED | erase.NOT_PERSONAL


def test_an_older_file_can_be_opened_and_used(make):
    h = make()
    h.store.db.executescript("DROP TABLE deletions; DROP TABLE pauses; ALTER TABLE contacts DROP COLUMN deleted_at")
    h.store.close()
    h2 = make()
    h2.delete_person("TR_01")
    assert h2.store.contact("TR_01")["deleted_at"]


def test_terminal_command_takes_a_phone_number_and_asks_first(make, capsys):
    h = make()
    command(h, "delete-person +91 98450 12345", "help")
    assert "TR_01" in capsys.readouterr().out and h.store.contact("TR_01")["contact_name"] == "Ramesh Sharma"
    command(h, "delete-person TR_01 yes", "help")
    assert h.store.contact("TR_01")["contact_name"] == "Deleted person"
