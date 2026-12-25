"""Deletes one driver's details when he asks. A driver is not a contact: we know him only through a transporter's messages.

He is named by where he was found, such as "driver:AP5" (a card) or "driver:L1" (a load), so no address or record of ours holds his number.
Goes: name, phone, licence date, and the vehicle number on his trips. Stays: places, dates, prices, and what the transporter wrote besides.
"""
import re
from typing import Optional

from ..domain.stages import IN_PROGRESS
from ..sensors.documents import _found
from ..sensors.lexicon import normalize_script_digits
from . import erase
from .store import normalize_phone

PREFIX = "driver:"
FIELDS = ("driver_name", "driver_phone", "vehicle_number", "licence")


def _given(store) -> list[dict]:
    """Every driver named for a trip, also one who was replaced."""
    cards = [{"id": c["id"], "load_id": c["load_id"], **{f: c["facts"].get(f) for f in FIELDS[:3]}, "licence": (c["facts"].get("papers") or {}).get("licence")}
             for c in store.rows("SELECT id, load_id, facts FROM approvals WHERE tool='assign_driver' ORDER BY rowid")]
    by_load: dict[str, dict] = {}
    for r in store.rows(f"SELECT load_id, field, value FROM trip_facts WHERE field IN ({','.join('?' * len(FIELDS))}) ORDER BY load_id", *FIELDS):
        by_load.setdefault(r["load_id"], {"id": r["load_id"], "load_id": r["load_id"], **dict.fromkeys(FIELDS)})[r["field"]] = r["value"]
    known = lambda v: v if v and v != erase.GONE else None
    found = [{**g, **{f: known(g[f]) for f in FIELDS}} for g in (*cards, *by_load.values())]
    return [g for g in found if g["driver_name"] or g["driver_phone"]]


def _key(g: dict) -> str:
    return normalize_phone(g["driver_phone"]) if g["driver_phone"] else " ".join(g["driver_name"].casefold().split())


def _records(store, id_: str) -> list[dict]:
    """All records of the same person: the same number, or without a number the same name on the same load."""
    given = _given(store)
    me = next((g for g in given if PREFIX + g["id"] == id_), None)
    if not me:
        return []
    mine = [g for g in given if _key(g) == _key(me)]
    names = {(g["load_id"], (g["driver_name"] or "").casefold()) for g in mine}
    return [g for g in given if g in mine or not g["driver_phone"] and (g["load_id"], (g["driver_name"] or "").casefold()) in names]


def why_not(store, id_: str) -> Optional[str]:
    mine = _records(store, id_)
    if not mine:
        return "There is no such driver any more."
    for load_id in dict.fromkeys(g["load_id"] for g in mine):
        if store.load(load_id)["status"] in IN_PROGRESS:
            return f"Load {load_id} is still on its way with this driver. Wait until it is delivered, or cancel it."
    phones = {normalize_phone(g["driver_phone"]) for g in mine if g["driver_phone"]}
    for c in store.rows("SELECT id, phone FROM contacts WHERE deleted_at IS NULL"):
        if c["phone"] in phones:
            return f"This number also belongs to {c['id']}, who writes to you. Delete {c['id']} instead."
    return None


def people(store) -> list[dict]:
    waiting, seen, out = {d["contact_id"] for d in store.rows("SELECT contact_id FROM deletions WHERE status='waiting'")}, set(), []
    for g in _given(store):
        if _key(g) in seen:
            continue
        mine = _records(store, PREFIX + g["id"])
        seen |= {_key(m) for m in mine}
        ids = {PREFIX + m["id"] for m in mine}
        out.append({"id": PREFIX + g["id"], "kind": "driver", "name": next((m["driver_name"] for m in reversed(mine) if m["driver_name"]), "No name"),
                    "phone": next((m["driver_phone"] for m in mine if m["driver_phone"]), ""), "deleting": bool(ids & waiting), "why_not": why_not(store, PREFIX + g["id"])})
    return out[::-1]


def exists(store, id_: str) -> bool:
    return id_.startswith(PREFIX) and bool(_records(store, id_))


def _without_days(text: str, days: set[str]) -> str:
    plain = normalize_script_digits(text)
    if len(plain) != len(text):
        return text
    for at, day, raw in reversed(_found(plain)):
        if day and day.isoformat() in days:
            text = text[:at] + erase.GONE + text[at + len(raw):]
    return text


def erase_driver(store, d: dict) -> None:
    mine = _records(store, d["contact_id"])
    loads = {i: store.load(i) for i in dict.fromkeys(g["load_id"] for g in mine)}
    finders = [erase.Finder({"phone": g["driver_phone"] or "", "contact_name": g["driver_name"], "business_name": g["vehicle_number"]}) for g in mine]
    days = {g["licence"] for g in mine if g["licence"]}
    plates = {re.sub(r"\W", "", g["vehicle_number"]).upper() for g in mine if g["vehicle_number"]}
    spaced = [re.compile(r"(?<!\w)" + r"[\s.-]?".join(map(re.escape, p)) + r"(?!\w)", re.I) for p in plates]

    def scrub(text: Optional[str], on_load: bool) -> Optional[str]:
        """On his trips everything goes. Elsewhere only his number, and his name beside it: another Raju is somebody else."""
        if not text:
            return text
        near = on_load or any(f.phone.search(text) for f in finders)
        for f in finders:
            text = f.scrub(text, near=True) if near else f.phone.sub(erase.GONE, text)
        if near:
            for plate in spaced:
                text = plate.sub(erase.GONE, text)
            text = _without_days(text, days)
        return text

    def clean(v, load_id):
        if isinstance(v, dict):
            return {k: (x if k in erase.STAFF else clean(x, load_id)) for k, x in v.items()}
        if isinstance(v, list):
            return [clean(x, load_id) for x in v]
        return scrub(v, load_id in loads) if isinstance(v, str) else v

    change, on = erase._change, lambda row: row["load_id"] in loads
    for c in store.rows("SELECT * FROM approvals"):
        change(store, "approvals", "id", c, **{k: clean(c[k], c["load_id"]) for k in ("args", "facts", "warnings", "note")})
    for t in store.rows("SELECT * FROM trips"):
        change(store, "trips", "id", t, terms=clean(t["terms"], t["load_id"]))
    for w in store.rows("SELECT * FROM wakeups"):
        change(store, "wakeups", "seq", w, data=clean(w["data"], w["load_id"]))
    for load_id in loads:
        store.db.execute(f"DELETE FROM trip_facts WHERE load_id=? AND field IN ({','.join('?' * len(FIELDS))})", (load_id, *FIELDS))
    erase._transcripts(store, finders[0], loads)
    for t in store.rows("SELECT * FROM transcript"):
        change(store, "transcript", "seq", t, message=scrub(t["message"], False))
    for a in store.rows("SELECT * FROM alerts"):
        change(store, "alerts", "seq", a, reason=scrub(a["reason"], on(a)))
    erase._events(store, clean)
    for m in store.rows("SELECT * FROM messages"):
        change(store, "messages", "id", m, text=scrub(m["text"], on(m)))
    for m in store.rows("SELECT message_id, load_id, caption, readings, status FROM media"):
        caption, readings = scrub(m["caption"], on(m)), [scrub(r, on(m)) for r in m["readings"]]
        if (caption, readings) != (m["caption"], m["readings"]) or on(m) and not m["readings"]:  # the picture shows him, or nobody could read whether it does
            store.db.execute("UPDATE media SET content=X'' WHERE message_id=?", (m["message_id"],))
        change(store, "media", "message_id", m, caption=caption, readings=readings)
    for p in store.rows("SELECT * FROM proofs"):
        change(store, "proofs", "message_id", p, problems=clean(p["problems"], p["load_id"]), note=scrub(p["note"], on(p)))
    for n in store.rows("SELECT rowid AS seq, load_id, note FROM damage_notes"):
        store.db.execute("UPDATE damage_notes SET note=seal(?) WHERE rowid=?", (scrub(n["note"], on(n)), n["seq"]))
    for p in store.rows("SELECT * FROM payments"):
        change(store, "payments", "id", p, note=scrub(p["note"], on(p)), removed_why=scrub(p["removed_why"], on(p)))
    for l in store.rows("SELECT * FROM loads"):
        change(store, "loads", "id", l, held=scrub(l["held"], l["id"] in loads))
    for n in store.rows("SELECT * FROM notes"):
        change(store, "notes", "id", n, text=scrub(n["text"], False))
    for i in store.rows("SELECT * FROM inbox WHERE status!='waiting'"):
        if any(f.phone.search(i["raw"]) for f in finders):
            store.db.execute("DELETE FROM inbox WHERE seq=?", (i["seq"],))
    store.event(None, "driver_deleted", contact_id=d["contact_id"], loads=list(loads), by=d["asked_by"], by_id=d["asked_by_id"])
    store.update("deletions", "seq", d["seq"], status="erased", done_at=store.now())
