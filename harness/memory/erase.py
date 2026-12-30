"""Deletes one person's data when they ask for it. Only the owner can start it; it is not a tool, so the model never can.

A request is saved, and the worker carries it out between two steps of the agent. So no answer or message in progress can bring the
person back. What stays is not about them: amounts, places, dates, our own ids such as TR_1, and the fact that a deletion happened.

This and vault.py, which encrypts old entries once, are the only code that may change the audit log. It does so inside one transaction that takes the lock off and puts it back, so
nobody else ever sees the log unlocked, and an error undoes everything including the unlocking.
"""
import json
import logging
import re
from typing import Optional

from ..domain.schemas import LoadStatus
from ..domain.stages import AFTER, OPEN
from ..sensors.lexicon import VERNACULAR_DIGITS_MAP

SCHEMA = """
CREATE TABLE IF NOT EXISTS deletions(seq INTEGER PRIMARY KEY, contact_id TEXT NOT NULL, asked_by TEXT NOT NULL, asked_by_id TEXT, asked_at TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'waiting', done_at TEXT);
"""
# Every table is in one of these. A test fails when a new table is in neither.
CLEANED = {"contacts", "loads", "messages", "media", "approvals", "trips", "wakeups", "transcript", "alerts", "events", "inbox", "notes", "trip_facts", "proofs", "damage_notes", "payments"}
NOT_PERSONAL = {"counters", "quotes", "model_calls", "pauses", "deletions", "vault"}

GONE, NAME = "[deleted]", "Deleted person"
ON_THE_WAY = {s.value for s in (LoadStatus.BOOKED, LoadStatus.DRIVER_ASSIGNED, LoadStatus.LOADING_COMPLETED, LoadStatus.IN_TRANSIT)} | AFTER  # not closed yet: a receipt or money may still be open
ID = re.compile(r"\b(?:SH_|TR_|M|Q|AP)\d+\b")
CONTACT = re.compile(r"(?:SH|TR)_\d+")
WHO = ("sender", "to", "transporter_id", "contact_id")  # says whom a record, or a part of one, is about
# In a record about the person, text under any other name is removed. So a kind of record added later is cleaned too, not missed.
KEEP = {"message_id", "approval_id", "quote_id", "note_id", "transporter_id", "shipper_id", "contact_id", "sender", "to", "from", "tool", "alert", "media", "message_kind",
        "kind", "send_after", "vehicle", "origin", "destination", "material", "pickup", "rate_basis", "line", "paid_on"}
STAFF = {"by", "by_id"}  # who on the broker's team did it: the record would be worthless without this

log = logging.getLogger("harness.erase")


class Finder:
    """Finds one person's names and number in any text, however the number is written."""

    def __init__(self, contact: dict, old_names: tuple = ()):
        self.id = contact.get("id")
        digits = re.sub(r"\D", "", contact["phone"])
        digits = digits[2:] if digits.startswith("91") and len(digits) == 12 else digits
        any_script = {d: f"[{d}{''.join(k for k, v in VERNACULAR_DIGITS_MAP.items() if v == d)}]" for d in "0123456789"}
        gap = r"[\s().-]{0,3}"
        self.phone = re.compile(rf"(?<!\d)(?:\+?{any_script['9']}{any_script['1']}{gap}|\+|{any_script['0']})?{gap.join(any_script[d] for d in digits)}(?!\d)") if digits else re.compile(r"(?!)")  # without a number, nothing matches
        person, business = contact["contact_name"] or "", contact["business_name"] or ""
        self.names = self._pattern([business, person, *old_names])
        # Close to the person, a first or last name alone is enough. Elsewhere it could be somebody else.
        self.near = self._pattern([business, person, *old_names, *(person.split() if person != business else [])])

    @staticmethod
    def _pattern(names: list[str]) -> Optional[re.Pattern]:
        names = {n.strip() for n in names if len(n.strip()) > 2}
        names |= {json.dumps(n, ensure_ascii=False)[1:-1] for n in names}  # as it looks inside saved JSON
        return re.compile("|".join(rf"(?<!\w){re.escape(n)}(?!\w)" for n in sorted(names, key=len, reverse=True)), re.I) if names else None

    def scrub(self, text: Optional[str], near: bool = False) -> Optional[str]:
        names = self.near if near else self.names
        text = text and self.phone.sub(GONE, text)
        return names.sub(GONE, text) if text and names else text

    def clean(self, v, about_them: bool, near: bool, key: str = ""):
        """The same record without the person. Numbers and ids stay; free text stays only in the parts that are about somebody else."""
        if isinstance(v, dict):
            who = next((v[k] for k in WHO if isinstance(v.get(k), str) and CONTACT.fullmatch(v[k])), None)
            about_them = about_them if who is None else who == self.id
            return {k: self.clean(x, about_them, near, k) for k, x in v.items()}
        if isinstance(v, list):
            return [self.clean(x, about_them, near, key) for x in v]
        if not isinstance(v, str) or key in STAFF:
            return v
        if key == "args":  # a tool's arguments, saved exactly as the model wrote them
            try:
                return json.dumps(self.clean(json.loads(v), about_them, near), ensure_ascii=False)
            except ValueError:
                pass
        if about_them and key not in KEEP and not ID.fullmatch(v):
            return GONE
        return self.scrub(v, near and key not in KEEP)


# --- asking ---------------------------------------------------------------
def _loads(store, contact_id: str) -> list[dict]:
    return store.rows("SELECT * FROM loads WHERE shipper_id=?1 OR id IN (SELECT load_id FROM messages WHERE contact_id=?1 UNION SELECT load_id FROM quotes WHERE transporter_id=?1 "
                      "UNION SELECT load_id FROM trips WHERE transporter_id=?1) ORDER BY rowid", contact_id)


def why_not(store, contact_id: str) -> Optional[str]:
    for load in _loads(store, contact_id):
        if load["status"] in OPEN:
            return f"They are part of load {load['id']}, which is still open. Finish or cancel it first."
        trip = store.trip(load["id"])
        if load["status"] in ON_THE_WAY and contact_id in (load["shipper_id"], trip and trip["transporter_id"]):
            return (f"The trip for load {load['id']} is delivered, but its receipt or payments are still open. Close the load first; you can do that by hand with a reason." if load["status"] in AFTER else
                    f"The trip for load {load['id']} is not finished. Wait until it is delivered, or cancel it.")
    return None


def people(store) -> list[dict]:
    """Everyone the broker has data about, and whether they can be deleted now."""
    from . import erase_driver
    waiting = {d["contact_id"] for d in store.rows("SELECT contact_id FROM deletions WHERE status='waiting'")}
    return [{"id": c["id"], "kind": c["kind"], "name": c["business_name"] or c["contact_name"] or "No name", "phone": c["phone"], "deleting": c["id"] in waiting,
             "why_not": why_not(store, c["id"])} for c in store.rows("SELECT * FROM contacts WHERE deleted_at IS NULL ORDER BY rowid DESC")] + erase_driver.people(store)


def exists(store, id_: str) -> bool:
    from . import erase_driver
    return erase_driver.exists(store, id_) or bool(store.row("SELECT 1 FROM contacts WHERE id=? AND deleted_at IS NULL", id_))


def request(store, contact_id: str):
    who = store.actor
    if who and who.get("role") != "owner":
        raise PermissionError("Only the owner can delete a person's data.")
    with store.tx():
        if not exists(store, contact_id):
            raise ValueError("There is no such person.")
        if reason := _rules(contact_id)[0](store, contact_id):
            raise ValueError(reason)
        if not store.row("SELECT 1 FROM deletions WHERE contact_id=? AND status='waiting'", contact_id):
            store.insert("deletions", contact_id=contact_id, asked_by=who["name"] if who else "the terminal", asked_by_id=who and who["id"], asked_at=store.now())


# --- doing it, in the worker ------------------------------------------------
def _rules(id_: str):
    """(why not, how) for a contact or for a driver."""
    from . import erase_driver
    return (erase_driver.why_not, erase_driver.erase_driver) if id_.startswith(erase_driver.PREFIX) else (why_not, _erase)


def process(store):
    """Carries out what was asked for. One that fails changes nothing, and the broker is told."""
    for d in store.rows("SELECT * FROM deletions WHERE status='waiting' ORDER BY seq"):
        try:
            with store.tx():
                refused, carry_out = _rules(d["contact_id"])
                reason = refused(store, d["contact_id"])  # something may have started since
                if not reason:
                    carry_out(store, d)
                    continue
        except Exception as e:
            log.error("deleting %s failed: %s", d["contact_id"], type(e).__name__)  # no details: they could hold the person's data
            reason = f"Something went wrong inside the app ({type(e).__name__})."
        with store.tx():
            store.update("deletions", "seq", d["seq"], status="refused")
            store.alert(None, "deletion", f"{d['contact_id']} was not deleted, and nothing was changed. {reason} Ask again after that.")
    # SQLite keeps old text in a side file until it is written back. Repeated until that worked, also after a crash.
    if store.row("SELECT 1 FROM deletions WHERE status='erased'") and not store.db.execute("PRAGMA wal_checkpoint(TRUNCATE)").fetchone()[0]:
        store.db.execute("UPDATE deletions SET status='done' WHERE status='erased'")


def _change(store, table: str, key: str, row: dict, **values):
    """Writes only what is different, so other people's records and large files are left alone."""
    if values := {k: v for k, v in values.items() if v != row[k]}:
        store.update(table, key, row[key], **values)


def _old_names(store, contact_id: str) -> tuple:
    """A transporter may have been renamed. Lists shown to the agent, and past cards, still have the name from that time."""
    listed = re.compile(rf'{contact_id}\\*", \\*"name\\*": \\*"(.+?)\\*"')
    return (*{n for t in store.rows("SELECT message FROM transcript") for n in listed.findall(t["message"])},
            *{c["facts"]["transporter"] for c in store.rows("SELECT facts FROM approvals") if c["facts"].get("transporter_id") == contact_id})


def _drivers(store, contact_id: str) -> list[Finder]:
    """The drivers and trucks a transporter gave us, also ones that were replaced. We know them only through this person, so they go too."""
    given = [c["facts"] for c in store.rows("SELECT facts FROM approvals WHERE tool='assign_driver'") if c["facts"].get("transporter_id") == contact_id]
    for t in store.rows("SELECT load_id FROM trips WHERE transporter_id=?", contact_id):
        given.append({f["field"]: f["value"] for f in store.rows("SELECT field, value FROM trip_facts WHERE load_id=?", t["load_id"])})
    return [Finder({"phone": g.get("driver_phone") or "", "contact_name": g.get("driver_name"), "business_name": g.get("vehicle_number")}) for g in given]


def _erase(store, d: dict):
    me = store.contact(d["contact_id"])
    find, loads = Finder(me, _old_names(store, me["id"])), {l["id"]: l for l in _loads(store, me["id"])}
    mine = {me["id"], *(r["id"] for r in store.rows("SELECT id FROM messages WHERE contact_id=?", me["id"])), *(q["id"] for q in store.rows("SELECT id FROM quotes WHERE transporter_id=?", me["id"]))}
    ids = lambda data: set(ID.findall(json.dumps(data, ensure_ascii=False)))
    cards, drivers = store.rows("SELECT * FROM approvals"), _drivers(store, me["id"])
    mine |= {c["id"] for c in cards if ids([c["args"], c["facts"]]) & mine}

    def clean(data, load_id, about=()):
        """Theirs if it names them, or names nobody and is on one of their loads."""
        seen = ids([data, *about])
        data = find.clean(data, bool(seen & mine) or (load_id in loads and not seen), load_id in loads)
        for driver in drivers if load_id in loads else ():
            data = driver.clean(data, False, True)
        return data

    for c in cards:
        _change(store, "approvals", "id", c, **{k: clean(c[k], c["load_id"], [c["id"]]) for k in ("args", "facts", "warnings", "note")})
    for t in store.rows("SELECT * FROM trips"):
        _change(store, "trips", "id", t, terms=clean(t["terms"], t["load_id"]))
    for w in store.rows("SELECT * FROM wakeups"):
        dropped = {"status": "cancelled"} if w["status"] == "pending" and ids(w["data"]) & mine else {}
        _change(store, "wakeups", "seq", w, data=clean(w["data"], w["load_id"]), **dropped)
    store.db.execute("DELETE FROM trip_facts WHERE load_id IN (SELECT load_id FROM trips WHERE transporter_id=?)", (me["id"],))
    _transcripts(store, find, loads)
    _alerts(store, clean, loads, lambda a: bool(ids(a["reason"]) & mine))
    _events(store, clean)
    for m in store.rows("SELECT * FROM messages WHERE contact_id!=?", me["id"]):
        text = find.scrub(m["text"], m["load_id"] in loads)
        for driver in drivers if m["load_id"] in loads else ():
            text = driver.scrub(text, near=True)
        _change(store, "messages", "id", m, text=text)
    for m in store.rows("SELECT d.message_id, d.load_id, d.caption, d.readings FROM media d JOIN messages m ON m.id=d.message_id WHERE m.contact_id!=?", me["id"]):
        near = m["load_id"] in loads
        _change(store, "media", "message_id", m, caption=find.scrub(m["caption"], near), readings=[find.scrub(r, near) for r in m["readings"]])
    for load_id in loads:  # a receipt shows names, stamps and signatures that cannot be taken out of a picture. That it was accepted, when and by whom stays
        store.db.execute("UPDATE media SET content=X'', caption='', readings='[]' WHERE message_id IN (SELECT message_id FROM proofs WHERE load_id=?)", (load_id,))
        store.db.execute("UPDATE messages SET text=? WHERE id IN (SELECT message_id FROM proofs WHERE load_id=?)", (GONE, load_id))
    for p in store.rows("SELECT * FROM proofs"):
        _change(store, "proofs", "message_id", p, **{k: clean(p[k], p["load_id"]) for k in ("problems", "note")})
    for n in store.rows("SELECT rowid AS seq, load_id, note FROM damage_notes"):
        store.db.execute("UPDATE damage_notes SET note=seal(?) WHERE rowid=?", (clean(n["note"], n["load_id"]), n["seq"]))
    for p in store.rows("SELECT * FROM payments"):
        _change(store, "payments", "id", p, **{k: clean(p[k], p["load_id"]) for k in ("note", "removed_why")})
    store.db.execute("DELETE FROM media WHERE message_id IN (SELECT id FROM messages WHERE contact_id=?)", (me["id"],))
    # WhatsApp's own message id has the phone number inside it.
    store.db.execute("UPDATE messages SET text=?, external_id=NULL, template='null', status=CASE WHEN status IN ('queued','waiting') THEN 'cancelled' ELSE status END WHERE contact_id=?", (GONE, me["id"]))
    for l in store.rows("SELECT * FROM loads"):
        _change(store, "loads", "id", l, **{k: find.scrub(l[k]) for k in ("origin", "destination", "material", "pickup", "held")})
    for n in store.rows("SELECT * FROM notes"):
        _change(store, "notes", "id", n, text=find.scrub(n["text"]))
    for i in store.rows("SELECT * FROM inbox WHERE status!='waiting'"):
        if find.phone.search(i["raw"]):
            store.db.execute("DELETE FROM inbox WHERE seq=?", (i["seq"],))
    store.update("contacts", "id", me["id"], phone=f"deleted:{me['id']}", business_name=NAME, contact_name=NAME, lanes=[], reliability=0, verified=0, deleted_at=store.now())
    store.event(None, "person_deleted", contact_id=me["id"], contact_kind=me["kind"], by=d["asked_by"], by_id=d["asked_by_id"])
    store.update("deletions", "seq", d["seq"], status="erased", done_at=store.now())


def _transcripts(store, find: Finder, loads: dict):
    """The agent's own history. On the person's loads all of it goes; the load itself, its quotes and messages are saved elsewhere."""
    for load_id, load in loads.items():
        last = (store.transcript(load_id) or [{}])[-1]
        stopped_halfway = last and (last["role"] != "assistant" or last.get("tool_calls"))
        store.db.execute("DELETE FROM transcript WHERE load_id=?", (load_id,))
        if stopped_halfway and not load["held"] and load["status"] in ON_THE_WAY:
            store.wake(load_id, "history_removed", {"reason": "Your earlier notes on this load were deleted at a person's request. Look at the state and carry on."})
    for t in store.rows("SELECT * FROM transcript"):
        _change(store, "transcript", "seq", t, message=find.scrub(t["message"]))


def _alerts(store, clean, loads: dict, names_them):
    for a in store.rows("SELECT * FROM alerts"):
        still_needed = a["status"] == "open" and not names_them(a) and not (a["load_id"] in loads and loads[a["load_id"]]["status"] not in ON_THE_WAY)
        reason = clean({"reason": a["reason"]}, None if still_needed else a["load_id"])["reason"]
        _change(store, "alerts", "seq", a, reason=reason, status=a["status"] if still_needed or a["status"] != "open" else "resolved")


def _events(store, clean):
    """The one place where the audit log changes. Always inside the caller's transaction."""
    if not store.db.in_transaction:
        raise RuntimeError("The audit log can only be opened inside a transaction.")
    lock = store.row("SELECT sql FROM sqlite_master WHERE type='trigger' AND name='events_no_update'")["sql"]
    store.db.execute("DROP TRIGGER events_no_update")
    for e in store.rows("SELECT * FROM events"):
        _change(store, "events", "seq", e, data=clean(e["data"], e["load_id"]))
    store.db.execute(lock)
