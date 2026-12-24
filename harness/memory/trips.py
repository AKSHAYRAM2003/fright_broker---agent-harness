"""What is known about a booked trip: vehicle, driver, papers and expected delivery, each with the message or person it came from."""
from datetime import date, datetime, time
from typing import Optional

from ..domain.papers import NEEDED, PAPERS, VEHICLE_PAPERS, plate_key, problems
from ..domain.schemas import LoadStatus
from ..domain.stages import HAS_TRIP
from . import proofs
from ..policy.limits import IST
from ..sensors.documents import pickup_moment
from ..sensors.evidence import versions

TRIP_SCHEMA = """
CREATE TABLE IF NOT EXISTS trip_facts(load_id TEXT NOT NULL REFERENCES loads(id), field TEXT NOT NULL, value TEXT NOT NULL, message_id TEXT REFERENCES messages(id),
  entered_by TEXT, seq INTEGER NOT NULL, created_at TEXT NOT NULL, PRIMARY KEY(load_id, field));
CREATE INDEX IF NOT EXISTS events_by_load ON events(load_id, kind);
CREATE INDEX IF NOT EXISTS messages_by_load ON messages(load_id, contact_id);
"""
DATES = {*PAPERS, "expected_delivery"}


def said(store, message: dict) -> list[tuple[str, bool]]:
    """Every version of what a message says, and whether it is a photo. A value counts only if all versions contain it."""
    media = store.media(message["id"])
    if not media:
        return [(message["text"], False)]
    return [(t, media["kind"] == "image") for t in versions(media["caption"], media["readings"] if media["status"] == "read" else [])]


def facts(store, load_id: str) -> dict[str, dict]:
    return {r["field"]: r for r in store.rows("SELECT * FROM trip_facts WHERE load_id=?", load_id)}


def values(store, load_id: str) -> dict:
    return {f: date.fromisoformat(r["value"]) if f in DATES else r["value"] for f, r in facts(store, load_id).items()}


def _same_driver(a: str, b: str) -> bool:
    a, b = set(a.casefold().split()), set(b.casefold().split())
    return a <= b or b <= a


def save(store, load_id: str, new: dict, message: Optional[dict] = None):
    """Another vehicle needs its own papers and another driver his own licence and phone, so the old ones are dropped."""
    old, stale = facts(store, load_id), set()
    if "vehicle_number" in new and "vehicle_number" in old and plate_key(old["vehicle_number"]["value"]) != plate_key(new["vehicle_number"]):
        stale |= {*VEHICLE_PAPERS}
    if "driver_name" in new and "driver_name" in old and not _same_driver(old["driver_name"]["value"], new["driver_name"]):
        stale |= {"licence", "driver_phone"}
    for field in stale - new.keys():
        store.db.execute("DELETE FROM trip_facts WHERE load_id=? AND field=?", (load_id, field))
    seq = message["seq"] if message else store.row("SELECT MAX(seq) AS seq FROM messages")["seq"] or 0
    for field, value in new.items():
        store.db.execute("DELETE FROM trip_facts WHERE load_id=? AND field=?", (load_id, field))
        store.insert("trip_facts", load_id=load_id, field=field, value=str(value), message_id=message and message["id"],
                     entered_by=None if message else (store.actor or {}).get("name", "the broker"), seq=seq, created_at=store.now())
    store.event(load_id, "trip_details_saved", message_id=message and message["id"], removed=sorted(stale - new.keys() & old.keys()),
                values={f: f"number ending {v[-4:]}" if f == "driver_phone" else str(v) for f, v in new.items()})


def pickup(store, load: dict) -> Optional[tuple[date, Optional[time]]]:
    return pickup_moment(load["pickup"], datetime.fromisoformat(load["created_at"]).astimezone(IST))


def last_day(store, load: dict) -> Optional[date]:
    """The last day the papers are known to be needed: expected delivery, or at least the loading day."""
    loading, delivery = pickup(store, load), values(store, load["id"]).get("expected_delivery")
    return max((d for d in (loading and loading[0], delivery) if d), default=None)


def still_needed(store, load: dict) -> list[str]:
    have = facts(store, load["id"])
    return [f for f in NEEDED if f not in have]


def paper_problems(store, load: dict) -> list[str]:
    today = store.clock().astimezone(IST).date()
    return problems(values(store, load["id"]), today, last_day(store, load), load["weight_tonnes"], load["vehicle"])


def for_model(store, load: dict) -> dict:
    """The trip as the agent may see it. The driver's phone is only "saved" or not."""
    trip = store.trip(load["id"])
    if not trip or load["status"] not in HAS_TRIP:
        return {}
    have = {f: r["value"] for f, r in facts(store, load["id"]).items()}
    if "driver_phone" in have:
        have["driver_phone"] = "saved"
    waiting = {"still_needed": still_needed(store, load), "problems": paper_problems(store, load)} if load["status"] == LoadStatus.BOOKED.value else {}
    return {"trip": {"transporter_id": trip["transporter_id"], "saved": have, **waiting, **proofs.for_model(store, load)}}
